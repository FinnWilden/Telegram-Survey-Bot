import json
from pathlib import Path
import yaml

import pytest

from conftest import survey_entry

from bot_utils.config_handler import ConfigHandler
from bot_utils.config_validator import ConfigValidationException
from bot_utils.startup_errors import StartupError

@pytest.fixture
def config_handler(tmp_path, config_dict):
    config_file = tmp_path / "config.json"

    config_file.write_text(
        json.dumps(config_dict()),
        encoding="utf-8",
    )

    return ConfigHandler(config_file=config_file)


def test_invalid_config_raises(tmp_path, config_dict):
    config_file = tmp_path / "config.json"

    invalid_config = config_dict(
        subscription_start_date="2026-05-21 08:00",
        subscription_deadline="2026-05-20 20:00",
    )

    config_file.write_text(
        json.dumps(invalid_config),
        encoding="utf-8",
    )

    with pytest.raises(Exception):
        ConfigHandler(config_file=config_file)


def test_loads_config_file(config_handler):
    assert config_handler.config.api_token == "dummy-token"
    assert config_handler.config.texts.welcome == "Welcome"


def test_get_condition_count(config_handler):
    assert config_handler.get_condition_count() == 2


def test_get_condition_returns_valid_condition_index(config_handler):
    for _ in range(100):
        condition = config_handler.get_condition()
        assert condition in (0, 1)


def survey(handler, name):
    return handler.config.surveys.get(name)


@pytest.mark.parametrize("name, url", [
    ("start", "https://example.com/start-b"),
    ("daily", "https://example.com/daily-b"),
    ("end", "https://example.com/end-b"),
])
def test_get_url_of_each_survey_for_a_condition(config_handler, name, url):
    assert config_handler.get_url(survey(config_handler, name), condition=1) == url


def test_each_survey_keeps_its_message(config_handler):
    assert [s.message for s in config_handler.config.surveys.all()] == ["Subscribe", "Daily reminder", "End reminder"]


def test_loads_yaml_config_file(tmp_path, config_dict):
    config_file = tmp_path / "config.yml"
    config_file.write_text(
        yaml.safe_dump(config_dict(), sort_keys=False),
        encoding="utf-8",
    )

    handler = ConfigHandler(config_file=config_file)

    assert handler.config_file == config_file
    assert handler.config.api_token == "dummy-token"
    assert handler.config.texts.welcome == "Welcome"


def test_prefers_yml_over_yaml_and_json(tmp_path, monkeypatch, config_dict):
    config_dir = tmp_path / "config"
    config_dir.mkdir()

    json_config = config_dict(api_token="json-token")
    yaml_config = config_dict(api_token="yaml-token")
    yml_config = config_dict(api_token="yml-token")

    (config_dir / "config.json").write_text(
        json.dumps(json_config),
        encoding="utf-8",
    )
    (config_dir / "config.yaml").write_text(
        yaml.safe_dump(yaml_config, sort_keys=False),
        encoding="utf-8",
    )
    (config_dir / "config.yml").write_text(
        yaml.safe_dump(yml_config, sort_keys=False),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        "bot_utils.config_handler.CONFIG_FILES",
        [
            config_dir / "config.yml",
            config_dir / "config.yaml",
            config_dir / "config.json",
        ],
    )

    handler = ConfigHandler()

    assert handler.config_file == config_dir / "config.yml"
    assert handler.config.api_token == "yml-token"


# ---------------------------------------------------------------------------
# Participant numbers
# ---------------------------------------------------------------------------


def make_participant_number_handler(tmp_path, config_dict, **overrides):
    data = config_dict(
        useParticipantNumbers=True,
        surveys={
            "start": [survey_entry("start", "start", url="https://example.com/start?id={participant}&lang=de")],
            "daily": [survey_entry("daily", url="https://example.com/daily/{participant}")],
            "end": [survey_entry("end", "end", url="https://example.com/end/{participant}/done")],
        },
        **overrides,
    )
    config_file = tmp_path / "config.yml"
    config_file.write_text(yaml.safe_dump(data), encoding="utf-8")
    return ConfigHandler(config_file=config_file)


def test_participant_number_replaces_placeholder_in_every_survey(tmp_path, config_dict):
    handler = make_participant_number_handler(tmp_path, config_dict)

    assert handler.get_url(survey(handler, "start"), 0, participant_number="04711") == \
        "https://example.com/start?id=04711&lang=de"
    assert handler.get_url(survey(handler, "daily"), 0, participant_number="04711") == \
        "https://example.com/daily/04711"
    assert handler.get_url(survey(handler, "end"), 0, participant_number="04711") == \
        "https://example.com/end/04711/done"


def test_prompt_id_replaces_its_placeholder_with_and_without_participant_numbers(tmp_path, config_dict):
    data = config_dict()
    data["surveys"]["daily"][0]["url"] = "https://example.com/daily?p={prompt}&again={prompt}"
    config_file = tmp_path / "prompt.yml"
    config_file.write_text(yaml.safe_dump(data), encoding="utf-8")
    handler = ConfigHandler(config_file=config_file)

    assert handler.get_url(survey(handler, "daily"), 0, prompt_id=12345678) == \
        "https://example.com/daily?p=12345678&again=12345678"
    assert handler.get_url(survey(handler, "end"), 0, prompt_id=12345678) == "https://example.com/end-a"
    with pytest.raises(ValueError):
        handler.get_url(survey(handler, "daily"), 0)


def test_participant_number_required_when_enabled(tmp_path, config_dict):
    handler = make_participant_number_handler(tmp_path, config_dict)

    with pytest.raises(ValueError):
        handler.get_url(survey(handler, "daily"), 0)


def test_links_unchanged_when_participant_numbers_disabled(config_handler):
    assert config_handler.get_url(survey(config_handler, "daily"), 0, participant_number="04711") == \
        "https://example.com/daily-a"


def test_url_without_placeholder_is_rejected_at_startup(tmp_path, config_dict):
    data = config_dict(useParticipantNumbers=True)  # default test urls have no placeholder
    config_file = tmp_path / "config.yml"
    config_file.write_text(yaml.safe_dump(data), encoding="utf-8")

    with pytest.raises(ConfigValidationException) as exc_info:
        ConfigHandler(config_file=config_file)

    assert "Url 'https://example.com/start-a' must contain '{participant}'" in exc_info.value.message_list[0]


def test_handwritten_yaml_surveys_load(tmp_path, config_dict):
    base = config_dict()
    base.pop("surveys")
    config_file = tmp_path / "config.yml"
    config_file.write_text(
        yaml.safe_dump(base)
        + "useParticipantNumbers: true\n"
        + "participantNumberDigits: 4\n"
        + "surveys:\n"
        + "  start:\n"
        + "    - name: consent\n"
        + "      url: \"https://example.com/start?id={participant}&src=bot\"\n"
        + "      message: \"Welcome!\"\n"
        + "  daily:\n"
        + "    - name: morning\n"
        + "      url: \"https://example.com/daily/{participant}\"\n"
        + "      message: \"Good morning\"\n"
        + "      schedule:\n"
        + "        useDayCalculation: true\n"
        + "        surveyDays: [1, 2]\n"
        + "        useTimeCalculation: false\n"
        + "        times: [\"08:30\", \"12:00\"]\n"
        + "  end:\n"
        + "    - name: final\n"
        + "      url: \"https://example.com/end?id={participant}\"\n"
        + "      message: \"Thank you\"\n"
        + "      schedule:\n"
        + "        useDayCalculation: false\n"
        + "        dates: [2026-05-18]\n"
        + "        useTimeCalculation: false\n"
        + "        times: [\"18:00\"]\n"
        + "      reminder:\n"
        + "        enabled: true\n"
        + "        delayHours: 24\n"
        + "        message: \"Done?\"\n",
        encoding="utf-8",
    )

    handler = ConfigHandler(config_file=config_file)

    assert handler.config.participantNumberDigits == 4
    assert [s.name for s in handler.config.surveys.all()] == ["consent", "morning", "final"]
    assert handler.get_url(survey(handler, "final"), 0, participant_number="0042") == "https://example.com/end?id=0042"
    assert survey(handler, "final").reminder.delayHours == 24
    assert [t.strftime("%H:%M") for t in survey(handler, "morning").schedule.times] == ["08:30", "12:00"]


@pytest.mark.parametrize("old_settings, expected", [
    ({"urls": {"start_url": ["https://example.com/start"]}}, "urls"),
    ({"daily_times": [["09:00"]], "endSurveyReminderEnabled": False}, "daily_times, endSurveyReminderEnabled"),
    ({"linkDeletionSettings": {"deleteSubscriptionSetupMessages": False, "daily_DeleteLinkTimer": True}},
     "linkDeletionSettings.daily_DeleteLinkTimer"),
    ({"texts": {"subscribe": "Hi", "end_reminder": "Bye"}}, "texts.subscribe, texts.end_reminder"),
])
def test_config_in_the_old_format_is_rejected_with_a_clear_message(tmp_path, config_dict, old_settings, expected):
    data = config_dict()
    for key, value in old_settings.items():
        if isinstance(value, dict) and isinstance(data.get(key), dict):
            data[key] = dict(data[key], **value)
        else:
            data[key] = value
    config_file = tmp_path / "config.yml"
    config_file.write_text(yaml.safe_dump(data), encoding="utf-8")

    with pytest.raises(StartupError) as exc_info:
        ConfigHandler(config_file=config_file)

    message = exc_info.value.describe()
    assert f"These settings no longer exist: {expected}." in message
    assert "'surveys'" in message


def test_old_config_without_surveys_names_the_old_settings_not_the_missing_section(tmp_path, config_dict):
    data = config_dict()
    data.pop("surveys")
    data["urls"] = {"start_url": ["https://example.com/start"]}
    config_file = tmp_path / "config.yml"
    config_file.write_text(yaml.safe_dump(data), encoding="utf-8")

    with pytest.raises(StartupError, match="old format"):
        ConfigHandler(config_file=config_file)


CONFIG_FOLDER = Path(__file__).parent.parent / "config"


@pytest.mark.parametrize("config_name, uses_participant_numbers", [
    ("config.yml", True),
    ("test.yml", True),
    ("field-tests/1-first-steps.yml", True),
    ("field-tests/2-several-surveys-a-day.yml", True),
    ("field-tests/3-deleting-links.yml", True),
    ("field-tests/4-conditions.yml", True),
    ("field-tests/5-time-zones-and-fixed-dates.yml", False),
    ("field-tests/6-connection-problems.yml", True),
    ("field-tests/7-data-export.yml", True),
    ("field-tests/8-groups-and-codes.yml", True),
    ("field-tests/9-randomisation-within.yml", True),
    ("field-tests/10-working-days.yml", True),
    ("field-tests/12-changing-times.yml", True),
    ("field-tests/11-problem-reports.yml", True),
    ("field-tests/13-study-group.yml", True),
    ("field-tests/14-days-off.yml", True),
])
def test_shipped_config_templates_are_valid(config_name, uses_participant_numbers):
    # config.yml is packaged with every precompiled release
    handler = ConfigHandler(config_file=CONFIG_FOLDER / config_name)

    assert handler.config.useParticipantNumbers is uses_participant_numbers
