from datetime import date, datetime, time

import pytest

from conftest import survey_entry

from bot_utils.bot_enums import SurveyType
from bot_utils.config import Config, find_old_format_settings
from bot_utils.config_validator import ConfigValidator, ConfigValidationException


def surveys(start=None, daily=None, end=None):
    return {
        "start": start if start is not None else [survey_entry("start", "start")],
        "daily": daily if daily is not None else [survey_entry("daily")],
        "end": end if end is not None else [survey_entry("end", "end")],
    }


def config_with(config_dict, **survey_sections):
    return Config(**config_dict(surveys=surveys(**survey_sections)))


def parse_errors(config_dict, **survey_sections) -> list[str]:
    with pytest.raises(ConfigValidationException) as exc_info:
        config_with(config_dict, **survey_sections)
    return exc_info.value.message_list


def validation_errors(config) -> list[str]:
    with pytest.raises(ConfigValidationException) as exc_info:
        ConfigValidator.validate_config(config)
    return exc_info.value.message_list


# ---------------------------------------------------------------------------
# General settings
# ---------------------------------------------------------------------------


def test_valid_config_has_no_errors(config_dict):
    config = Config(**config_dict())

    ConfigValidator.validate_config(config)


def test_validate_config_raises_exception_for_invalid_config(config_dict):
    config = Config(
        **config_dict(
            subscription_start_date="2026-05-21 08:00",
            subscription_deadline="2026-05-20 20:00",
        )
    )

    assert "subscription start date is after subscription deadline" in validation_errors(config)


def test_unique_conditions_and_participants_enter_condition_is_invalid(config_dict):
    config = Config(**config_dict(uniqueConditions=True, participantsEnterCondition=True))

    errors = ConfigValidator.validate_general_settings(config)

    assert "You cannot use 'uniqueConditions' and 'participantsEnterCondition' at the same time." in errors


def test_maximum_send_delay_is_optional(config_dict):
    assert Config(**config_dict()).maxSendDelayMinutes == 15

    config = Config(**config_dict(maxSendDelayMinutes=60))
    ConfigValidator.validate_config(config)
    assert config.maxSendDelayMinutes == 60


@pytest.mark.parametrize("value", [0, -5, 1.5, "15", True, None])
def test_invalid_maximum_send_delay_is_rejected(config_dict, value):
    [error] = validation_errors(Config(**config_dict(maxSendDelayMinutes=value)))

    assert "'maxSendDelayMinutes' must be a whole number of at least 1" in error


# ---------------------------------------------------------------------------
# Reading the surveys
# ---------------------------------------------------------------------------


def test_surveys_are_read_in_config_order(config_dict):
    config = config_with(
        config_dict,
        daily=[survey_entry("morning"), survey_entry("evening")],
        end=[survey_entry("final", "end"), survey_entry("followUp", "end")],
    )

    assert [survey.name for survey in config.surveys.all()] == ["start", "morning", "evening", "final", "followUp"]
    assert [survey.survey_type for survey in config.surveys.daily] == [SurveyType.DAILY, SurveyType.DAILY]
    assert config.surveys.get("final").survey_type == SurveyType.END
    assert config.surveys.get("missing") is None


def test_single_url_is_one_url_for_all_conditions(config_dict):
    config = config_with(config_dict, daily=[survey_entry("daily", url="https://example.com/x")])

    survey = config.surveys.get("daily")
    assert survey.url == ["https://example.com/x"]
    assert survey.url_for(0) == survey.url_for(1) == "https://example.com/x"


def test_url_list_gives_one_url_per_condition(config_dict):
    config = Config(**config_dict())

    survey = config.surveys.get("daily")
    assert config.surveys.condition_count == 2
    assert survey.url_for(0) == "https://example.com/daily-a"
    assert survey.url_for(1) == "https://example.com/daily-b"


def test_link_and_reminder_types_contain_the_survey_name(config_dict):
    config = Config(**config_dict())

    assert config.surveys.get("start").link_type == "START:start"
    assert config.surveys.get("daily").link_type == "DAILY:daily"
    assert config.surveys.get("end").link_type == "END:end"
    assert config.surveys.get("end").reminder_type == "REMINDER:end"
    assert config.surveys.get("daily").describe() == "daily survey 'daily'"


def test_fixed_schedule_is_read(config_dict):
    config = config_with(config_dict, daily=[survey_entry("daily", schedule={
        "useDayCalculation": False,
        "dates": ["2026-05-17", date(2026, 5, 16)],
        "useTimeCalculation": False,
        "times": ["18:30", "9:05"],
        "randomTimeShiftMinutes": 5,
    })])

    schedule = config.surveys.get("daily").schedule
    assert schedule.dates == [datetime(2026, 5, 17), datetime(2026, 5, 16)]
    assert schedule.times == [time(9, 5), time(18, 30)]
    assert schedule.randomTimeShiftMinutes == 5


def test_wakeup_schedule_is_read_with_defaults(config_dict):
    config = config_with(config_dict, daily=[survey_entry("daily", schedule={
        "useDayCalculation": True,
        "surveyDays": [1, 2],
        "useTimeCalculation": True,
        "delayMinutesAfterWakeup": 30,
    })])

    schedule = config.surveys.get("daily").schedule
    assert schedule.surveyDays == [1, 2]
    assert schedule.delayMinutesAfterWakeup == [30]
    assert schedule.randomTimeShiftMinutes == 0
    assert config.asks_wakeup_time is True


def test_wakeup_time_is_only_asked_when_a_survey_uses_it(config_dict):
    assert Config(**config_dict()).asks_wakeup_time is False


def test_optional_settings_have_defaults(config_dict):
    config = Config(**config_dict())

    survey = config.surveys.get("end")
    assert survey.linkDeletion.any is False
    assert survey.reminder.enabled is False
    assert survey.surveyCommand is False
    assert config.surveys.has_reminders is False


def test_survey_command_survey(config_dict):
    config = Config(**config_dict())

    assert config.surveys.survey_command.name == "daily"


def test_missing_surveys_section_is_reported(config_dict):
    with pytest.raises(ConfigValidationException) as exc_info:
        Config(**config_dict(surveys=None))

    assert "'surveys' must contain the sections" in exc_info.value.message_list[0]


def test_unknown_section_is_reported(config_dict):
    data = surveys()
    data["weekly"] = []

    with pytest.raises(ConfigValidationException) as exc_info:
        Config(**config_dict(surveys=data))

    assert exc_info.value.message_list == [
        "'surveys' contains the unknown section 'weekly'. Allowed are 'start', 'daily' and 'end', "
        "and 'alternative' for surveys that are sent instead of another one."
    ]


def test_missing_required_settings_are_reported_per_survey(config_dict):
    errors = parse_errors(config_dict, daily=[{"url": "https://example.com/x"}, {"name": "evening"}])

    assert "Survey 1 in 'surveys.daily': 'name' is missing. Every survey needs a unique name, e.g. name: \"morning\"." in errors
    assert any(error.startswith("Survey 1 in 'surveys.daily': 'message' is missing.") for error in errors)
    assert any(error.startswith("Survey 'evening' in 'surveys.daily': 'url' is missing.") for error in errors)
    assert any(error.startswith("Survey 'evening' in 'surveys.daily': 'schedule' is missing.") for error in errors)


def test_unknown_survey_setting_is_reported(config_dict):
    errors = parse_errors(config_dict, daily=[survey_entry("daily", urls="https://example.com/x")])

    assert errors == [
        "Survey 'daily' in 'surveys.daily': unknown setting 'urls'. Check the spelling (names are "
        "case-sensitive) and the indentation."
    ]


@pytest.mark.parametrize("name", ["morning survey", "Frühstück", "x" * 41, 5])
def test_invalid_survey_names_are_reported(config_dict, name):
    entry = survey_entry("daily")
    entry["name"] = name
    errors = parse_errors(config_dict, daily=[entry])

    assert len(errors) == 1
    assert "'name' must be at most 40 characters long" in errors[0]


def test_start_survey_must_not_have_a_schedule(config_dict):
    errors = parse_errors(config_dict, start=[survey_entry("start", "daily")])

    assert errors == [
        "Survey 'start' in 'surveys.start': start surveys are sent right after subscribing and have no "
        "'schedule'. Remove it, or move the survey to 'surveys.daily' or 'surveys.end'."
    ]


def test_schedule_settings_of_the_other_mode_are_reported(config_dict):
    errors = parse_errors(config_dict, daily=[survey_entry("daily", schedule={
        "useDayCalculation": True,
        "surveyDays": [1],
        "dates": ["2026-05-16"],
        "useTimeCalculation": False,
        "times": ["09:00"],
        "surveysPerDay": 2,
    })])

    assert errors == [
        "Survey 'daily' in 'surveys.daily': 'schedule.dates' is only used with 'useDayCalculation: false'. "
        "Remove it or change that setting.",
        "Survey 'daily' in 'surveys.daily': 'schedule.surveysPerDay' is only used with 'useTimeCalculation: true'. "
        "Remove it or change that setting.",
    ]


def test_several_surveys_per_day_need_a_delay_between_them(config_dict):
    errors = parse_errors(config_dict, daily=[survey_entry("daily", schedule={
        "useDayCalculation": True,
        "surveyDays": [1],
        "useTimeCalculation": True,
        "delayMinutesAfterWakeup": 30,
        "surveysPerDay": 2,
    })])

    assert errors == [
        "Survey 'daily' in 'surveys.daily': 'schedule.delayMinutesBetweenSurveys' is missing. "
        "It is needed when 'surveysPerDay' is more than 1."
    ]


@pytest.mark.parametrize(
    ("schedule", "expected"),
    [
        ({"useDayCalculation": True, "surveyDays": [], "useTimeCalculation": False, "times": ["09:00"]},
         "'schedule.surveyDays' must be a list with at least one entry"),
        ({"useDayCalculation": True, "surveyDays": [1, -1], "useTimeCalculation": False, "times": ["09:00"]},
         "'schedule.surveyDays' must contain whole numbers of at least 0"),
        ({"useDayCalculation": True, "surveyDays": [1, 1], "useTimeCalculation": False, "times": ["09:00"]},
         "'schedule.surveyDays' contains 1 more than once."),
        ({"useDayCalculation": False, "dates": ["25.03.2027"], "useTimeCalculation": False, "times": ["09:00"]},
         "'schedule.dates' contains '25.03.2027', which is not a date"),
        ({"useDayCalculation": True, "surveyDays": [1], "useTimeCalculation": False, "times": [1230]},
         "'schedule.times' contains 1230, which is not a time in the format \"HH:MM\". Write every time in quotes"),
        ({"useDayCalculation": True, "surveyDays": [1], "useTimeCalculation": False, "times": ["24:00"]},
         "'schedule.times' contains '24:00'"),
        ({"useDayCalculation": True, "surveyDays": [1], "useTimeCalculation": True,
          "delayMinutesAfterWakeup": 0}, "'schedule.delayMinutesAfterWakeup' must be a whole number greater than 0."),
        ({"useDayCalculation": "yes", "surveyDays": [1], "useTimeCalculation": False, "times": ["09:00"]},
         "'schedule.useDayCalculation' must be true or false."),
        ({"useDayCalculation": True, "surveyDays": [1], "useTimeCalculation": False, "times": ["09:00"],
          "randomTimeShiftMinutes": -5}, "'schedule.randomTimeShiftMinutes' must be a whole number at least 0."),
    ],
)
def test_invalid_schedule_values_are_reported(config_dict, schedule, expected):
    errors = parse_errors(config_dict, daily=[survey_entry("daily", schedule=schedule)])

    assert len(errors) == 1
    assert expected in errors[0]


def test_link_deletion_settings_depend_on_the_survey_type(config_dict):
    errors = parse_errors(
        config_dict,
        start=[survey_entry("start", "start", linkDeletion={"deleteAtNewLink": True})],
        daily=[survey_entry("daily", linkDeletion={"deleteAtSubscriptionDeadline": True})],
    )

    assert errors == [
        "Survey 'start' in 'surveys.start': 'linkDeletion.deleteAtNewLink' is only available for daily and end "
        "surveys, because a start survey is sent only once.",
        "Survey 'daily' in 'surveys.daily': 'linkDeletion.deleteAtSubscriptionDeadline' is only available for "
        "start surveys.",
    ]


def test_old_link_deletion_switch_needs_a_delay(config_dict):
    errors = parse_errors(config_dict, daily=[survey_entry("daily", linkDeletion={"deleteTimer": True})])

    assert errors == [
        "Survey 'daily' in 'surveys.daily': 'linkDeletion.deleteDelayMinutes' is missing. "
        "It says how many minutes after sending the link is deleted."
    ]


def test_link_deletion_at_the_next_link_needs_no_delay(config_dict):
    config = config_with(config_dict, daily=[survey_entry("daily", linkDeletion={"deleteAtNewLink": True})])

    deletion = config.surveys.get("daily").linkDeletion
    assert deletion.deleteAtNewLink is True
    assert deletion.deleteDelayMinutes == 0
    assert deletion.any is True


def test_enabled_reminder_needs_a_valid_delay_and_message(config_dict):
    errors = parse_errors(config_dict, end=[survey_entry("end", "end", reminder={
        "enabled": True, "delayHours": 0, "message": " ",
    })])

    assert errors == [
        "Survey 'end' in 'surveys.end': 'reminder.delayHours' must be a whole number greater than 0. "
        "It says how many hours after the link the reminder is sent.",
        "Survey 'end' in 'surveys.end': 'reminder.message' must be a text in quotes.",
    ]


def test_disabled_reminder_needs_nothing_else(config_dict):
    config = config_with(config_dict, end=[survey_entry("end", "end", reminder={"enabled": False})])

    assert config.surveys.get("end").reminder.enabled is False


def test_reminders_are_available_for_every_survey_type(config_dict):
    reminder = {"enabled": True, "delayHours": 2, "message": "Done?"}
    config = config_with(
        config_dict,
        start=[survey_entry("start", "start", reminder=reminder)],
        daily=[survey_entry("daily", reminder=reminder)],
    )

    assert config.surveys.get("start").reminder.delayHours == 2
    assert config.surveys.get("daily").reminder.message == "Done?"
    assert config.surveys.has_reminders is True


def test_survey_command_is_only_for_daily_surveys(config_dict):
    errors = parse_errors(config_dict, end=[survey_entry("end", "end", surveyCommand=True)])

    assert errors == ["Survey 'end' in 'surveys.end': 'surveyCommand' is only available for daily surveys."]


# ---------------------------------------------------------------------------
# Checks across surveys
# ---------------------------------------------------------------------------


def test_at_least_one_start_and_one_scheduled_survey_are_needed(config_dict):
    config = config_with(config_dict, start=[], daily=[], end=[])

    assert ConfigValidator.validate_surveys(config) == [
        "'surveys.start' needs at least one survey. Its link is sent right after subscribing.",
        "'surveys' needs at least one daily or end survey in 'surveys.daily' or 'surveys.end'.",
    ]


def test_daily_or_end_surveys_may_be_left_out(config_dict):
    config = config_with(config_dict, daily=[])
    data = config_dict(surveys={"start": [survey_entry("start", "start")], "end": [survey_entry("end", "end")]})

    assert ConfigValidator.validate_surveys(config) == []
    assert Config(**data).surveys.daily == []


def test_survey_names_must_be_unique(config_dict):
    config = config_with(config_dict, daily=[survey_entry("morning")], end=[survey_entry("morning", "end")])

    assert ConfigValidator.validate_surveys(config) == [
        "The survey name 'morning' is used twice (in 'surveys.daily' and 'surveys.end'). "
        "Every survey needs its own name."
    ]


def test_only_one_survey_may_answer_the_survey_command(config_dict):
    config = config_with(
        config_dict,
        daily=[survey_entry("morning", surveyCommand=True), survey_entry("evening", surveyCommand=True)],
    )

    assert ConfigValidator.validate_surveys(config) == [
        "'surveyCommand: true' is set for several daily surveys (morning, evening). "
        "/survey can only send the link of one survey."
    ]


def test_url_lists_must_have_the_same_length(config_dict):
    config = config_with(
        config_dict,
        start=[survey_entry("start", "start", url=["https://example.com/s-a", "https://example.com/s-b"])],
        daily=[survey_entry("daily", url=["https://example.com/d-a", "https://example.com/d-b", "https://example.com/d-c"])],
    )

    assert ConfigValidator.validate_urls(config) == [
        "The surveys have different numbers of urls ('start': 2, 'daily': 3). Give every survey either one url "
        "for all conditions or one url per condition, the same number in every survey."
    ]


def test_single_urls_can_be_mixed_with_url_lists(config_dict):
    config = config_with(
        config_dict,
        daily=[survey_entry("daily", url=["https://example.com/d-a", "https://example.com/d-b"])],
    )

    assert ConfigValidator.validate_urls(config) == []
    assert config.surveys.condition_count == 2


@pytest.mark.parametrize("name", ["uniqueConditions", "participantsEnterCondition"])
def test_condition_settings_need_several_conditions(config_dict, name):
    [error] = validation_errors(Config(**config_dict(surveys=surveys(), **{name: True})))
    assert error.startswith(f"'{name}: true' needs several conditions, but every survey has only one url.")

    # one survey with a url per condition is enough
    start = [survey_entry("start", "start", url=["https://example.com/a", "https://example.com/b"])]
    ConfigValidator.validate_config(Config(**config_dict(surveys=surveys(start=start), **{name: True})))


# ---------------------------------------------------------------------------
# Old config format
# ---------------------------------------------------------------------------


def test_old_format_settings_are_found(config_dict):
    data = config_dict(
        urls={"start_url": []},
        useTimeCalculation=False,
        linkDeletionSettings={"deleteSubscriptionSetupMessages": False, "daily_DeleteLinkTimer": True},
        texts={"welcome": "Hi", "subscribe": "Thanks", "endSurveyReminderYes": "Yes"},
    )

    assert find_old_format_settings(data) == [
        "urls",
        "useTimeCalculation",
        "linkDeletionSettings.daily_DeleteLinkTimer",
        "texts.subscribe",
        "texts.endSurveyReminderYes",
    ]


def test_new_format_has_no_old_settings(config_dict):
    assert find_old_format_settings(config_dict()) == []


# ---------------------------------------------------------------------------
# Participant numbers
# ---------------------------------------------------------------------------


def placeholder_surveys():
    return surveys(
        start=[survey_entry("start", "start", url="https://example.com/start?id={participant}")],
        daily=[survey_entry("daily", url="https://example.com/daily/{participant}")],
        end=[survey_entry("end", "end", url="https://example.com/end?id={participant}&x=1")],
    )


def participant_number_config(config_dict, **overrides):
    values = {"useParticipantNumbers": True, "surveys": placeholder_surveys()}
    values.update(overrides)
    return Config(**config_dict(**values))


def test_config_without_participant_number_keys_still_loads(config_dict):
    config = Config(**config_dict())

    assert config.useParticipantNumbers is False
    assert config.participantNumberDigits == 5
    assert ConfigValidator.validate_participant_numbers(config) == []


def test_valid_participant_number_config_has_no_errors(config_dict):
    config = participant_number_config(config_dict, participantNumberDigits=7)

    ConfigValidator.validate_config(config)
    assert config.participantNumberDigits == 7


def test_digits_default_to_five(config_dict):
    assert participant_number_config(config_dict).participantNumberDigits == 5


@pytest.mark.parametrize("digits", [0, -1, 19, "5", 2.5, True])
def test_invalid_digits_are_rejected(config_dict, digits):
    config = participant_number_config(config_dict, participantNumberDigits=digits)

    assert ConfigValidator.validate_participant_numbers(config) == [
        "'participantNumberDigits' must be a whole number from 1 to 18"
    ]


def test_every_url_must_contain_the_placeholder(config_dict):
    data = placeholder_surveys()
    data["daily"] = [survey_entry("daily", url="https://example.com/daily?id=")]
    data["end"] = [survey_entry("end", "end", url=["https://example.com/end-a?id={participant}", "https://example.com/end-b"])]
    config = participant_number_config(config_dict, surveys=data)

    assert ConfigValidator.validate_participant_numbers(config) == [
        "Url 'https://example.com/daily?id=' must contain '{participant}', because another url contains it.",
        "Url 'https://example.com/end-b' must contain '{participant}', because another url contains it.",
    ]


def test_switch_without_any_placeholder_is_invalid(config_dict):
    config = Config(**config_dict(useParticipantNumbers=True, surveys=surveys()))

    errors = ConfigValidator.validate_participant_numbers(config)

    assert len(errors) == len(config.surveys.urls)
    assert all("must contain '{participant}', because 'useParticipantNumbers' is true." in text for text in errors)


def test_placeholder_switches_the_participant_numbers_on(config_dict):
    config = Config(**config_dict(surveys=placeholder_surveys()))

    ConfigValidator.validate_config(config)
    assert config.useParticipantNumbers is True


def test_placeholder_missing_in_one_url_is_reported_without_the_switch(config_dict):
    data = placeholder_surveys()
    data["end"] = [survey_entry("end", "end", url="https://example.com/end")]
    config = Config(**config_dict(surveys=data))

    assert ConfigValidator.validate_participant_numbers(config) == [
        "Url 'https://example.com/end' must contain '{participant}', because another url contains it."
    ]


def test_placeholder_with_the_numbers_switched_off_is_invalid(config_dict):
    config = participant_number_config(config_dict, useParticipantNumbers=False)

    [error] = ConfigValidator.validate_participant_numbers(config)
    assert error.startswith("A url contains the placeholder '{participant}', but 'useParticipantNumbers' is false.")


@pytest.mark.parametrize("written", [
    "{particpant}", "{Participant}", "{participants}", "{ participant }", "{participant", "participant}",
    "{participantNumber}", "{partcipant_id}",
])
@pytest.mark.parametrize("switch", [{}, {"useParticipantNumbers": True}])
def test_misspelled_placeholder_is_reported_once(config_dict, written, switch):
    data = placeholder_surveys() if switch else surveys()
    data["daily"] = [survey_entry("daily", url=f"https://example.com/daily?id={written}&x=1")]
    config = Config(**config_dict(surveys=data, **switch))

    assert ConfigValidator.validate_participant_numbers(config) == [
        f"Url 'https://example.com/daily?id={written}&x=1' contains '{written}'. "
        "Write '{participant}' exactly like this to insert the participant's number."
    ]


@pytest.mark.parametrize("written", ["{promt}", "{Prompt}", "{prompts}", "{prompt_id}", "{prompt", "{promptNumber}"])
def test_misspelled_prompt_placeholder_is_reported(config_dict, written):
    config = Config(**config_dict(surveys=surveys(daily=[
        survey_entry("daily", url=f"https://example.com/daily?p={written}&x=1")])))

    [error] = ConfigValidator.validate_participant_numbers(config)
    assert f"contains '{written}'. Write '{{prompt}}' exactly like this to insert the prompt ID" in error


@pytest.mark.parametrize("url", [
    "https://example.com/participant?participant=1",
    "https://example.com/daily?item={product}",
    "https://example.com/daily?p={prompt}",
    "https://example.com/daily?lang={language}",
    "https://example.com/{id}/{}",
])
def test_other_urls_are_not_mistaken_for_a_misspelled_placeholder(config_dict, url):
    config = Config(**config_dict(surveys=surveys(daily=[survey_entry("daily", url=url)])))

    assert ConfigValidator.validate_participant_numbers(config) == []
    assert config.useParticipantNumbers is False


def test_participant_number_errors_are_reported_by_validate_config(config_dict):
    config = participant_number_config(config_dict, participantNumberDigits=0)

    assert any("participantNumberDigits" in message for message in validation_errors(config))
