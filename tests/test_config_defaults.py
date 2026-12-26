"""
Settings with a default value: a short config is enough to start the bot, the full config still
works, and a misspelled setting never silently gets its default value.
"""
from dataclasses import fields
from unittest.mock import Mock

import pytest
import yaml
from telegram.ext import CommandHandler, ConversationHandler

import bot
from bot_utils.config import (
    Config,
    ConfigValidationException,
    Help,
    SurveyLinkDeletion,
    Texts,
    find_unknown_settings,
)
from bot_utils.config_handler import ConfigHandler
from bot_utils.default_texts import (
    DEFAULT_HELP_TEXTS,
    DEFAULT_REMINDER_MESSAGES,
    DEFAULT_TEXTS,
    LANGUAGES,
)

MINIMAL_CONFIG = """
api_token: "dummy-token"
subscription_start_date: "2027-03-01 08:00"
subscription_deadline: "2027-03-14 20:00"
surveys:
  start:
    - name: "start"
      url: "https://example.com/start"
      message: "Welcome!"
  daily:
    - name: "daily"
      url: "https://example.com/daily"
      message: "Time for the daily survey."
      schedule:
        surveyDays: [1, 2, 3]
        times: ["10:00", "18:00"]
"""


@pytest.fixture
def load(tmp_path):
    def _load(**settings) -> Config:
        """
        Load the minimal config with additional top-level settings.
        """
        config_file = tmp_path / "config.yml"
        data = {**yaml.safe_load(MINIMAL_CONFIG), **settings}
        config_file.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
        return ConfigHandler(config_file=config_file).config

    return _load


def surveys_with(**daily_settings) -> dict:
    """
    The surveys of the minimal config, with additional settings of the daily survey.
    """
    data = yaml.safe_load(MINIMAL_CONFIG)["surveys"]
    data["daily"][0].update(daily_settings)
    return data


def errors_of(load, **settings) -> list[str]:
    with pytest.raises(ConfigValidationException) as exc_info:
        load(**settings)
    return exc_info.value.message_list


# ---------------------------------------------------------------------------
# Default values
# ---------------------------------------------------------------------------


def test_additional_features_are_off_in_a_minimal_config(load):
    config = load()

    assert config.useTimeZoneCalculation is False
    assert config.participantsEnterCondition is False
    assert config.uniqueConditions is False
    assert config.useParticipantNumbers is False
    assert config.deleteOldLinksBeforeNewLink is False
    assert config.deleteSubscriptionSetupMessages is False
    assert config.asks_wakeup_time is False
    for survey in config.surveys.all():
        assert survey.reminder.enabled is False
        assert survey.linkDeletion == SurveyLinkDeletion()
        assert survey.surveyCommand is False


def test_other_default_values_of_a_minimal_config(load):
    config = load()

    assert config.language == "en"
    assert config.participantNumberDigits == 5
    assert config.maxSendDelayMinutes == 15
    assert config.help.helpEnabled is True
    assert config.texts == Texts(**DEFAULT_TEXTS["en"])
    assert config.help.help_text == DEFAULT_HELP_TEXTS["en"]["help_text"]


@pytest.mark.parametrize("name", ["api_token", "subscription_start_date", "subscription_deadline", "surveys"])
def test_settings_without_a_default_value_are_required(name):
    data = yaml.safe_load(MINIMAL_CONFIG)
    del data[name]

    with pytest.raises(TypeError, match=f"missing 1 required positional argument: '{name}'"):
        Config(**data)


def test_blocks_whose_settings_are_all_commented_out_have_their_default_values(load):
    # "texts:" followed only by comment lines is None in YAML
    config = load(texts=None, help=None, linkDeletionSettings=None)

    assert config == load()


def test_minimal_config_answers_the_basic_commands(load, monkeypatch):
    app = Mock()
    monkeypatch.setattr(bot, "config_handler", Mock(config=load()), raising=False)

    bot.init_handlers(app)

    handlers = [call.args[0] for call in app.add_handler.call_args_list]
    commands = {name for handler in handlers if isinstance(handler, CommandHandler) for name in handler.commands}
    assert commands == {"start", "subscribe", "unsubscribe", "help"}
    assert not any(isinstance(handler, ConversationHandler) for handler in handlers)  # no questions


# ---------------------------------------------------------------------------
# Texts and language
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_has_all_default_texts(language):
    assert set(DEFAULT_TEXTS[language]) == {setting.name for setting in fields(Texts)}
    assert {"helpEnabled", *DEFAULT_HELP_TEXTS[language]} == {setting.name for setting in fields(Help)}
    assert all(text.strip() for text in DEFAULT_TEXTS[language].values())
    assert DEFAULT_REMINDER_MESSAGES[language]


def test_german_default_texts(load):
    config = load(language="de", surveys=surveys_with(reminder={"delayHours": 2}))

    assert config.texts == Texts(**DEFAULT_TEXTS["de"])
    assert config.texts.reminderNo == "Nein"
    assert config.help.help_text == DEFAULT_HELP_TEXTS["de"]["help_text"]
    assert config.surveys.get("daily").reminder.message == "Hast du die Umfrage schon ausgefüllt?"


def test_single_texts_can_be_replaced(load):
    config = load(texts={"welcome": "Hello!"}, help={"help_text": "Send /subscribe."})

    assert config.texts == Texts(**{**DEFAULT_TEXTS["en"], "welcome": "Hello!"})
    assert config.help == Help(True, "Send /subscribe.", DEFAULT_HELP_TEXTS["en"]["surveyCommandHelp"])


@pytest.mark.parametrize("language", ["fr", "DE", None, True, ["de"]])
def test_unknown_language_is_reported(load, language):
    assert errors_of(load, language=language) == [
        "'language' must be \"en\" or \"de\". It is the language of the texts you do not write yourself."
    ]


def test_help_can_be_switched_off_with_one_line(load):
    assert load(help={"helpEnabled": False}).help.helpEnabled is False


# ---------------------------------------------------------------------------
# Schedule without useDayCalculation and useTimeCalculation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("days, use_day", [({"surveyDays": [1, 2]}, True), ({"dates": ["2027-03-25"]}, False)])
@pytest.mark.parametrize("times, use_time", [
    ({"delayMinutesAfterWakeup": 30}, True),
    ({"delayMinutesAfterWakeup": [30, 90]}, True),
    ({"delayMinutesAfterWakeup": 30, "surveysPerDay": 2, "delayMinutesBetweenSurveys": 60}, True),
    ({"times": ["09:00"]}, False),
])
def test_time_model_follows_from_the_settings_of_the_schedule(load, days, use_day, times, use_time):
    short = load(surveys=surveys_with(schedule={**days, **times}))
    full = load(surveys=surveys_with(schedule={
        "useDayCalculation": use_day, "useTimeCalculation": use_time, **days, **times,
    }))

    schedule = short.surveys.get("daily").schedule
    assert (schedule.useDayCalculation, schedule.useTimeCalculation) == (use_day, use_time)
    assert short == full


@pytest.mark.parametrize("schedule, expected", [
    ({"surveyDays": [1], "dates": ["2027-03-25"], "times": ["09:00"]},
     "'schedule.surveyDays' and 'schedule.dates' cannot be used together. Remove one of them."),
    ({"surveyDays": [1], "times": ["09:00"], "delayMinutesAfterWakeup": 30},
     "'schedule.delayMinutesAfterWakeup' and 'schedule.times' cannot be used together. Remove one of them."),
    ({"surveyDays": [1], "times": ["09:00"], "surveysPerDay": 2},
     "'schedule.surveysPerDay' and 'schedule.times' cannot be used together. Remove one of them."),
    ({"times": ["09:00"]}, "'schedule' does not say on which days the survey is sent."),
    ({"surveyDays": [1]}, "'schedule' does not say at which times the survey is sent."),
    ({"surveyDays": [1], "surveysPerDay": 2, "delayMinutesBetweenSurveys": 60},
     "'schedule.delayMinutesAfterWakeup' must contain whole numbers greater than 0"),
])
def test_unclear_schedule_is_reported(load, schedule, expected):
    errors = errors_of(load, surveys=surveys_with(schedule=schedule))

    assert len(errors) == 1
    assert errors[0].startswith(f"Survey 'daily' in 'surveys.daily': {expected}")


def schedule_of(load, **schedule):
    return load(surveys=surveys_with(schedule=schedule)).surveys.get("daily").schedule


@pytest.mark.parametrize("settings, delays", [
    ({"delayMinutesAfterWakeup": 30}, [30]),
    ({"delayMinutesAfterWakeup": [30]}, [30]),
    ({"delayMinutesAfterWakeup": [240, 30, 420]}, [30, 240, 420]),
    # the former settings give the same list
    ({"delayMinutesAfterWakeup": 240, "surveysPerDay": 3, "delayMinutesBetweenSurveys": 180}, [240, 420, 600]),
    ({"delayMinutesAfterWakeup": 240, "surveysPerDay": 1, "delayMinutesBetweenSurveys": 180}, [240]),
    ({"delayMinutesAfterWakeup": 240, "delayMinutesBetweenSurveys": 180}, [240]),
])
def test_delays_after_the_wakeup_time(load, settings, delays):
    assert schedule_of(load, surveyDays=[1], **settings).delayMinutesAfterWakeup == delays


@pytest.mark.parametrize("settings, expected", [
    ({"delayMinutesAfterWakeup": []}, "'schedule.delayMinutesAfterWakeup' must contain whole numbers greater than 0"),
    ({"delayMinutesAfterWakeup": [30, 0]}, "'schedule.delayMinutesAfterWakeup' must contain whole numbers"),
    ({"delayMinutesAfterWakeup": [30, "60"]}, "'schedule.delayMinutesAfterWakeup' must contain whole numbers"),
    ({"delayMinutesAfterWakeup": [30, 30]}, "'schedule.delayMinutesAfterWakeup' contains 30 more than once."),
    ({"delayMinutesAfterWakeup": "30"}, "'schedule.delayMinutesAfterWakeup' must contain whole numbers greater than 0"),
    ({"delayMinutesAfterWakeup": [30, 60], "surveysPerDay": 2},
     "'schedule.surveysPerDay' cannot be used when 'delayMinutesAfterWakeup' is a list."),
])
def test_invalid_delays_after_the_wakeup_time_are_reported(load, settings, expected):
    [error] = errors_of(load, surveys=surveys_with(schedule={"surveyDays": [1], **settings}))

    assert expected in error


@pytest.mark.parametrize("days, expected", [
    ("1-7", [1, 2, 3, 4, 5, 6, 7]),
    ("0 - 2", [0, 1, 2]),
    ("1–3", [1, 2, 3]),
    ("1-3, 8-9, 14", [1, 2, 3, 8, 9, 14]),
    (["1-3", 8], [1, 2, 3, 8]),
    ("8", [8]),
    (8, [8]),
    (0, [0]),
])
def test_survey_days_can_be_ranges(load, days, expected):
    assert schedule_of(load, surveyDays=days, times=["09:00"]).surveyDays == expected


def test_survey_days_need_no_quotes(load):
    # "surveyDays: 1-7" and "surveyDays: [1-5, 8]" are strings for YAML, too
    schedule = yaml.safe_load("{surveyDays: [1-5, 8], times: ['09:00']}")
    assert schedule_of(load, **schedule).surveyDays == [1, 2, 3, 4, 5, 8]
    schedule = yaml.safe_load("surveyDays: 1-5, 8\ntimes: ['09:00']")
    assert schedule_of(load, **schedule).surveyDays == [1, 2, 3, 4, 5, 8]


@pytest.mark.parametrize("days, expected", [
    ("7-1", "or ranges such as \"1-7\", but it contains '7-1'."),
    ("1-", "but it contains '1-'."),
    ("Monday", "but it contains 'Monday'."),
    (["1-3", 1.5], "but it contains 1.5."),
    (-1, "but it contains -1."),
    (True, "'schedule.surveyDays' must be a list"),
    ("", "but it contains ''."),
    ("1-3, 3-5", "'schedule.surveyDays' contains 3 more than once."),
    ("1-99999999", "Its last day must be at most 3650."),
])
def test_invalid_survey_days_are_reported(load, days, expected):
    [error] = errors_of(load, surveys=surveys_with(schedule={"surveyDays": days, "times": ["09:00"]}))

    assert expected in error


# ---------------------------------------------------------------------------
# Deleting links after a delay
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("settings, minutes", [
    ({"deleteDelayMinutes": 60}, 60),
    ({"deleteAtNewLink": True, "deleteDelayMinutes": 60}, 60),
    ({"deleteDelayMinutes": 0}, 0),
    ({"deleteAtNewLink": False}, 0),
    ({}, 0),
    # configs that still have the switch are read as before
    ({"deleteTimer": True, "deleteDelayMinutes": 60}, 60),
    ({"deleteTimer": False, "deleteDelayMinutes": 60}, 0),
    ({"deleteTimer": False}, 0),
])
def test_links_are_deleted_after_a_delay_only_if_there_is_one(load, settings, minutes):
    deletion = load(surveys=surveys_with(linkDeletion=settings)).surveys.get("daily").linkDeletion

    assert deletion.deleteDelayMinutes == minutes
    assert deletion.any is (minutes > 0 or settings.get("deleteAtNewLink", False))


@pytest.mark.parametrize("delay", [-5, "60", 1.5, None, True])
def test_invalid_deletion_delay_is_reported(load, delay):
    assert errors_of(load, surveys=surveys_with(linkDeletion={"deleteDelayMinutes": delay})) == [
        "Survey 'daily' in 'surveys.daily': 'linkDeletion.deleteDelayMinutes' must be a whole number of at least 0. "
        "It says how many minutes after sending the link is deleted."
    ]


def test_old_deletion_switch_must_be_true_or_false(load):
    assert errors_of(load, surveys=surveys_with(linkDeletion={"deleteTimer": "yes", "deleteDelayMinutes": 60})) == [
        "Survey 'daily' in 'surveys.daily': 'linkDeletion.deleteTimer' must be true or false. "
        "Remove the line to use the default value (false)."
    ]


# ---------------------------------------------------------------------------
# Reminders
# ---------------------------------------------------------------------------


def test_reminder_block_switches_the_reminder_on(load):
    reminder = load(surveys=surveys_with(reminder={"delayHours": 2})).surveys.get("daily").reminder

    assert reminder.enabled is True
    assert reminder.delayHours == 2
    assert reminder.message == "Have you already filled out the survey?"


def test_reminder_needs_its_delay(load):
    assert errors_of(load, surveys=surveys_with(reminder={"message": "Done?"})) == [
        "Survey 'daily' in 'surveys.daily': 'reminder.delayHours' must be a whole number greater than 0. "
        "It says how many hours after the link the reminder is sent."
    ]


# ---------------------------------------------------------------------------
# The former block 'linkDeletionSettings'
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["deleteOldLinksBeforeNewLink", "deleteSubscriptionSetupMessages"])
@pytest.mark.parametrize("value", [True, False])
def test_former_block_is_read_like_the_settings_without_it(load, name, value):
    config = load(linkDeletionSettings={name: value})

    assert getattr(config, name) is value
    assert config == load(**{name: value})


def test_setting_inside_and_outside_of_the_former_block_is_reported(load):
    [error] = errors_of(load, deleteOldLinksBeforeNewLink=False,
                        linkDeletionSettings={"deleteOldLinksBeforeNewLink": True})

    assert error.startswith("'deleteOldLinksBeforeNewLink' is in the config twice.")


def test_former_block_can_stay_next_to_the_other_setting(load):
    config = load(deleteOldLinksBeforeNewLink=True, linkDeletionSettings={"deleteSubscriptionSetupMessages": True})

    assert config.deleteOldLinksBeforeNewLink is True
    assert config.deleteSubscriptionSetupMessages is True


# ---------------------------------------------------------------------------
# Misspelled settings and wrong values
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("settings, unknown, suggestion", [
    ({"useTimezoneCalculation": True}, "useTimezoneCalculation", "useTimeZoneCalculation"),
    ({"maxSendDelay": 30}, "maxSendDelay", "maxSendDelayMinutes"),
    ({"texts": {"welcom": "Hi"}}, "texts.welcom", "texts.welcome"),
    ({"help": {"helpEnable": False}}, "help.helpEnable", "help.helpEnabled"),
    ({"deleteOldLinksBeforeNewLinks": True}, "deleteOldLinksBeforeNewLinks", "deleteOldLinksBeforeNewLink"),
    ({"texts": {"deleteOldLinksBeforeNewLink": True}},
     "texts.deleteOldLinksBeforeNewLink", "deleteOldLinksBeforeNewLink"),
    ({"linkDeletionSettings": {"deleteOldLinksBeforeNewLinks": True}},
     "linkDeletionSettings.deleteOldLinksBeforeNewLinks", "linkDeletionSettings.deleteOldLinksBeforeNewLink"),
    # the right name in the wrong place
    ({"helpEnabled": False}, "helpEnabled", "help.helpEnabled"),
    ({"texts": {"useParticipantNumbers": True}}, "texts.useParticipantNumbers", "useParticipantNumbers"),
    ({"analysisExport": {"dailytime": "03:00"}}, "analysisExport.dailytime", "analysisExport.dailyTime"),
    ({"adminIds": [1]}, "adminIds", "analysisExport.adminIds"),
    ({"colour": "blue"}, "colour", None),
    # settings of a survey with the wrong indentation: no similar name of another setting
    ({"times": ["09:00"]}, "times", None),
    ({"linkDeletion": {"deleteDelayMinutes": 60}}, "linkDeletion", None),
])
def test_misspelled_settings_are_reported(load, settings, unknown, suggestion):
    assert find_unknown_settings(settings) == {unknown: suggestion}
    [error] = errors_of(load, **settings)

    assert f"nknown setting '{unknown}'" in error
    assert (f"did you mean '{suggestion}'?" in error) is (suggestion is not None)
    assert error.code == ("E202" if suggestion is None else "E201")


def test_all_settings_of_the_full_config_are_known(config_dict):
    assert find_unknown_settings(config_dict()) == {}


@pytest.mark.parametrize("settings, expected", [
    ({"useTimeZoneCalculation": "yes"}, "'useTimeZoneCalculation' must be true or false."),
    ({"uniqueConditions": None}, "'uniqueConditions' must be true or false."),
    ({"useParticipantNumbers": 0}, "'useParticipantNumbers' must be true or false."),
    ({"help": {"helpEnabled": "no"}}, "'help.helpEnabled' must be true or false."),
    ({"deleteOldLinksBeforeNewLink": "yes"}, "'deleteOldLinksBeforeNewLink' must be true or false."),
    ({"deleteSubscriptionSetupMessages": 1}, "'deleteSubscriptionSetupMessages' must be true or false."),
    ({"linkDeletionSettings": True}, "'linkDeletionSettings' must consist of settings such as"),
    ({"linkDeletionSettings": {"deleteOldLinksBeforeNewLink": None}},
     "'linkDeletionSettings.deleteOldLinksBeforeNewLink' must be true or false."),
    # reminderYes: Yes without quotes is true in YAML
    ({"texts": {"reminderYes": True}}, "'texts.reminderYes' must be a text in quotes."),
    ({"texts": {"welcome": None}}, "'texts.welcome' must be a text in quotes."),
    ({"texts": "Hello"}, "'texts' must consist of settings such as 'welcome'"),
])
def test_wrong_values_are_reported(load, settings, expected):
    errors = errors_of(load, **settings)

    assert len(errors) == 1
    assert errors[0].startswith(expected)


def test_problems_of_all_blocks_are_reported_together(load):
    errors = errors_of(
        load, language="fr", texts={"welcome": 5}, surveys=surveys_with(schedule={"times": ["09:00"]}))

    assert len(errors) == 3
