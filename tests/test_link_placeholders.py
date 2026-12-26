"""
'urlTemplate' and the placeholders {survey} and {condition}. For {participant} and {prompt} see
test_participant_number_flow.py and test_delivery_protocol.py.
"""
import pytest
import yaml

from bot_utils.config import Config
from bot_utils.config_handler import ConfigHandler
from bot_utils.config_validator import ConfigValidationException, ConfigValidator
from conftest import survey_entry
from test_participant_number_flow import Study

TEMPLATE = "https://survey.example/?q={survey}&r={participant}"


def entry(name, survey_type="daily", **settings):
    """A survey without its own url."""
    result = survey_entry(name, survey_type, **settings)
    if "url" not in settings:
        del result["url"]
    return result


def surveys(**changes):
    return {"start": [entry("start", "start")], "daily": [entry("morning"), entry("evening")], **changes}


def errors_of(config_dict, **settings):
    try:
        ConfigValidator.validate_config(Config(**config_dict(**settings)))
    except ConfigValidationException as err:
        return err.message_list
    return []


def handler_for(tmp_path, data):
    file = tmp_path / "config.yml"
    file.write_text(yaml.safe_dump(data), encoding="utf-8")
    return ConfigHandler(config_file=file)


def test_surveys_without_a_url_use_the_template(tmp_path, config_dict):
    special = entry("evening", url="https://other.example/{participant}/{survey}")
    handler = handler_for(tmp_path, config_dict(
        urlTemplate=TEMPLATE, surveys=surveys(daily=[entry("morning"), special])))

    links = [handler.get_url(survey, 0, "04711") for survey in handler.config.surveys.all()]

    assert links == [
        "https://survey.example/?q=start&r=04711",
        "https://survey.example/?q=morning&r=04711",
        "https://other.example/04711/evening",
    ]


def test_without_a_template_every_survey_still_needs_a_url(config_dict):
    errors = errors_of(config_dict, surveys=surveys())
    assert len(errors) == 3
    assert "'url' is missing" in errors[0] and "'urlTemplate'" in errors[0]


@pytest.mark.parametrize("template", ["", 5, ["https://survey.example"]])
def test_a_wrong_template_is_reported_once(config_dict, template):
    [error] = errors_of(config_dict, urlTemplate=template, surveys=surveys())
    assert "'urlTemplate' must be a link in quotes" in error


def test_a_template_for_several_surveys_needs_the_survey_name(config_dict):
    template = "https://survey.example/?r={participant}"
    [error] = errors_of(config_dict, urlTemplate=template, surveys=surveys())
    assert "'urlTemplate' must contain '{survey}'" in error
    assert "start, morning, evening" in error

    own_urls = surveys(start=[entry("start", "start", url="https://a.example/{participant}")],
                       daily=[entry("morning"), entry("evening", url="https://b.example/{participant}")])
    assert errors_of(config_dict, urlTemplate=template, surveys=own_urls) == []


@pytest.mark.parametrize("written, meant", [
    ("{Survey}", "{survey}"), ("{surveys}", "{survey}"), ("{survey", "{survey}"),
    ("{conditon}", "{condition}"), ("{Condition}", "{condition}"),
])
def test_misspelled_placeholders_are_reported_once_for_the_template(config_dict, written, meant):
    errors = errors_of(config_dict, urlTemplate=f"https://survey.example/?q={{survey}}&x={written}", surveys=surveys())
    [error] = [error for error in errors if "contains" in error]
    assert f"contains '{written}'. Write '{meant}' exactly like this" in error


@pytest.mark.parametrize("other", ["{server}", "{section}", "{session}", "{service}", "{code}", "{1}"])
def test_other_text_in_brackets_is_left_alone(config_dict, other):
    assert errors_of(config_dict, urlTemplate=f"https://survey.example/?q={{survey}}&x={other}", surveys=surveys()) == []


def test_values_are_encoded_but_not_the_rest_of_the_url(tmp_path, config_dict):
    handler = handler_for(tmp_path, config_dict(
        urlTemplate="https://survey.example/ä b/?q={survey}&r={participant}", surveys=surveys()))
    url = handler.get_url(handler.config.surveys.get("morning"), 0, "a b&c=ü/1")
    assert url == "https://survey.example/ä b/?q=morning&r=a%20b%26c%3D%C3%BC%2F1"


def test_url_lists_without_the_block_still_count_from_0(tmp_path, config_dict):
    data = config_dict()
    data["surveys"]["daily"][0]["url"] = ["https://a.example/?c={condition}", "https://b.example/?c={condition}"]
    handler = handler_for(tmp_path, data)
    daily = handler.config.surveys.get("daily")
    assert [handler.get_url(daily, number) for number in (0, 1)] == ["https://a.example/?c=0", "https://b.example/?c=1"]


@pytest.mark.asyncio
async def test_all_links_of_a_study_come_from_the_template(tmp_path, config_dict, monkeypatch):
    study = Study(tmp_path, config_dict, monkeypatch, urlTemplate=TEMPLATE + "&p={prompt}")
    data = yaml.safe_load(study.config_file.read_text(encoding="utf-8"))
    for section in data["surveys"].values():
        del section[0]["url"]
    study.config_file.write_text(yaml.safe_dump(data), encoding="utf-8")
    study.config_handler.config = ConfigHandler(config_file=study.config_file).config

    await study.subscribe(101)
    await study.send_daily()

    ids = [prompt["prompt"] for prompt in study.prompts(101, state="sent")]
    number = study.number(101)
    assert study.telegram.urls_for(101) == [
        f"https://survey.example/?q={name}&r={number}&p={prompt}" for name, prompt in zip(("start", "daily"), ids)]
