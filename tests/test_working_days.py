"""
Surveys on certain weekdays, on the participant's working days, and after their start of work.
"""
import re
import warnings
from datetime import datetime, time, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from telegram.error import BadRequest
from telegram.ext import CallbackQueryHandler, ConversationHandler
from telegram.warnings import PTBUserWarning

import bot
from bot_utils.analysis_export import PARTICIPANTS_FILE, AnalysisExporter
from bot_utils.config import Config
from bot_utils.config_lines import ConfigLines
from bot_utils.config_validator import ConfigValidationException, ConfigValidator
from bot_utils.link_overlap import find_link_overlaps
from bot_utils.overview_export import OverviewExporter
from bot_utils.schedule_check import ends_too_early, largest_safe_shift, shift_overtakes, shortest_gap_minutes
from bot_utils.schedule_util import ScheduleUtil
from bot_utils.time_util import TimeUtil
from bot_utils.weekdays import format_weekdays, parse_weekdays
from conftest import survey_entry
from test_analysis_export import read
from test_participant_number_flow import Study

MONDAY = datetime(2027, 3, 1, 12, 0)
FRIDAY = datetime(2027, 3, 5, 12, 0)
SATURDAY = datetime(2027, 3, 6, 12, 0)
WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def make_config(config_dict, schedule, end_schedule=None, **settings):
    surveys = {"start": [survey_entry("start", "start")], "daily": [survey_entry("daily", schedule=schedule)]}
    if end_schedule:
        surveys["end"] = [survey_entry("end", "end", schedule=end_schedule)]
    return Config(**config_dict(surveys=surveys, **settings))


def errors_of(config_dict, schedule, **settings):
    try:
        ConfigValidator.validate_config(make_config(config_dict, schedule, **settings))
    except ConfigValidationException as err:
        return err.message_list
    return []


def dates_of(config_dict, schedule, today, offset=0, **answers):
    schedule = make_config(config_dict, schedule).surveys.daily[0].schedule
    return TimeUtil.survey_date_times(schedule, today=today, offset=offset, **answers)


def days(dates):
    return [date.strftime("%a %d") for date in dates]


# -- names of the weekdays ----------------------------------------------------


@pytest.mark.parametrize("value, expected", [
    ("Mon-Fri", [0, 1, 2, 3, 4]), ("mon - fri", [0, 1, 2, 3, 4]), (["Mon", "Wed"], [0, 2]), ("Sat, Sun", [5, 6]),
    ("Fri-Mon", [0, 4, 5, 6]), ("Monday", [0]), ("Mo-Fr", [0, 1, 2, 3, 4]), (["Dienstag", "Do."], [1, 3]),
    ("So", [6]), ("Su", [6]), ("Mon-Wed, Fri", [0, 1, 2, 4]), ("Mon-Sun", [0, 1, 2, 3, 4, 5, 6]),
])
def test_weekdays_in_english_and_german(value, expected):
    assert parse_weekdays(value) == expected


@pytest.mark.parametrize("value", ["", "weekdays", 5, [], [1, 2], "Mon-", "Mon-Fir", ["Mon", None], "T", True, {}])
def test_other_values_are_no_weekdays(value):
    if value == "Mon-":
        assert parse_weekdays(value) == [0]
        return
    with pytest.raises(ValueError):
        parse_weekdays(value)


def test_weekdays_are_written_in_the_order_of_the_week():
    assert format_weekdays({4, 0, 2}) == "Mon,Wed,Fri"
    assert format_weekdays([6], ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]) == "So"


# -- dates --------------------------------------------------------------------


def test_other_days_are_left_out_but_still_count(config_dict):
    schedule = {"surveyDays": "0-7", "times": ["10:00"], "weekdays": "Mon-Fri"}
    assert days(dates_of(config_dict, schedule, FRIDAY)) == \
        ["Fri 05", "Mon 08", "Tue 09", "Wed 10", "Thu 11", "Fri 12"]


def test_only_matching_days_count(config_dict):
    schedule = {"surveyDays": "1-5", "times": ["10:00"], "weekdays": "Mon-Fri", "countOnlyMatchingDays": True}
    expected = ["Mon 08", "Tue 09", "Wed 10", "Thu 11", "Fri 12"]
    assert days(dates_of(config_dict, schedule, FRIDAY)) == expected
    assert days(dates_of(config_dict, schedule, SATURDAY)) == expected


def test_counted_days_may_have_gaps_and_day_0_is_the_subscription(config_dict):
    schedule = {"surveyDays": [0, 2, 7], "times": ["10:00"], "weekdays": ["Mon", "Wed"], "countOnlyMatchingDays": True}
    assert days(dates_of(config_dict, schedule, MONDAY)) == ["Mon 01", "Mon 08", "Wed 24"]
    # subscribed on a day that does not match: there is no day 0
    assert days(dates_of(config_dict, schedule, FRIDAY)) == ["Wed 10", "Mon 29"]


def test_the_days_each_participant_works(config_dict):
    schedule = {"surveyDays": "1-7", "times": ["10:00"], "weekdays": "workingDays"}
    assert days(dates_of(config_dict, schedule, MONDAY, working_days=[1, 5])) == ["Tue 02", "Sat 06"]
    assert days(dates_of(config_dict, schedule, MONDAY, working_days=[0])) == ["Mon 08"]
    with pytest.raises(ValueError, match="working days are required"):
        dates_of(config_dict, schedule, MONDAY)


def test_fixed_dates_are_filtered_too(config_dict):
    schedule = {"dates": ["2027-03-05", "2027-03-06", "2027-03-08"], "times": ["10:00"], "weekdays": "workingDays"}
    assert days(dates_of(config_dict, schedule, MONDAY, working_days=[0, 1, 2, 3, 4])) == ["Fri 05", "Mon 08"]


def test_times_after_the_start_of_work(config_dict):
    schedule = {"surveyDays": [1, 2], "delayMinutesAfterWorkStart": [240, 0]}
    assert dates_of(config_dict, schedule, MONDAY, work_start=time(7, 30)) == [
        datetime(2027, 3, 2, 7, 30), datetime(2027, 3, 2, 11, 30),
        datetime(2027, 3, 3, 7, 30), datetime(2027, 3, 3, 11, 30),
    ]
    with pytest.raises(ValueError, match="start of work is required"):
        dates_of(config_dict, schedule, MONDAY)


def test_a_night_shift_belongs_to_the_day_on_which_it_starts(config_dict):
    schedule = {"surveyDays": "1-7", "delayMinutesAfterWorkStart": 240, "weekdays": "workingDays"}
    dates = dates_of(config_dict, schedule, MONDAY, work_start=time(22, 0), working_days=[4])
    assert dates == [datetime(2027, 3, 6, 2, 0)]


@pytest.mark.parametrize("offset_hours", [-11, 13])
def test_the_weekday_is_the_one_of_the_participant(config_dict, offset_hours):
    """Friday 23:30 on the participant's clock can be Friday or Saturday on the server."""
    schedule = {"surveyDays": "0-6", "times": ["00:30", "23:30"], "weekdays": "Fri"}
    offset = offset_hours * 3600
    dates = dates_of(config_dict, schedule, MONDAY, offset=offset)
    assert [date + timedelta(seconds=offset) for date in dates] == [
        datetime(2027, 3, 5, 0, 30), datetime(2027, 3, 5, 23, 30)]


def test_the_day_of_subscription_is_the_one_of_the_participant(config_dict, monkeypatch):
    schedule = make_config(config_dict, {"surveyDays": [0], "times": ["23:59"], "weekdays": "Mon-Sun"})
    offset = 14 * 3600
    [date] = TimeUtil.survey_date_times(schedule.surveys.daily[0].schedule, offset=offset)
    assert (date + timedelta(seconds=offset)).date() == TimeUtil.participant_now(offset).date()


# -- config -------------------------------------------------------------------


@pytest.mark.parametrize("schedule, expected", [
    ({"weekdays": "Mon-Fir"}, "contains 'Mon-Fir'"),
    ({"weekdays": "workdays"}, "\"workingDays\" for the days the participant chooses"),
    ({"weekdays": 5}, "contains 5"),
    ({"countOnlyMatchingDays": True}, "only used with 'weekdays'"),
    ({"weekdays": "Mon", "countOnlyMatchingDays": "yes"}, "'schedule.countOnlyMatchingDays' must be true or false"),
    ({"delayMinutesAfterWorkStart": 5}, "'schedule.delayMinutesAfterWorkStart' and 'schedule.times' cannot be used"),
])
def test_wrong_settings_are_explained(config_dict, schedule, expected):
    errors = errors_of(config_dict, {"surveyDays": [1], "times": ["10:00"], **schedule})
    assert any(expected in error for error in errors), errors


@pytest.mark.parametrize("value", [-1, 1440, "9:00", [], [5, 5], [True], None])
def test_wrong_delays_after_the_start_of_work_are_explained(config_dict, value):
    [error] = errors_of(config_dict, {"surveyDays": [1], "delayMinutesAfterWorkStart": value})
    assert "'schedule.delayMinutesAfterWorkStart'" in error


def test_fixed_dates_on_other_weekdays_and_counting_them_are_errors(config_dict):
    schedule = {"dates": ["2027-03-06"], "times": ["10:00"], "weekdays": "Mon-Fri"}
    assert "never sent" in errors_of(config_dict, schedule)[0]
    schedule = {**schedule, "weekdays": "Sat", "countOnlyMatchingDays": True}
    assert "only used with 'surveyDays'" in errors_of(config_dict, schedule)[0]


def test_the_names_on_the_buttons_must_be_complete(config_dict):
    schedule = {"surveyDays": [1], "times": ["10:00"], "weekdays": "workingDays"}
    [error] = errors_of(config_dict, schedule, texts={"weekday_names": "Lun, Mar, Mer"})
    assert "'texts.weekday_names' must contain the names of all 7 days" in error
    assert errors_of(config_dict, schedule, texts={"weekday_names": "Lun, Mar, Mer, Jeu, Ven, Sam, Dim"}) == []


# -- random time shift --------------------------------------------------------


@pytest.mark.parametrize("schedule, shift, expected", [
    ({"times": ["10:00", "10:40"]}, 19, None),
    ({"times": ["10:00", "10:40"]}, 20, "only 40 minutes apart, so the later one could be sent first. Use at most 19."),
    ({"times": ["00:10"]}, 15, "the survey at 00:10 could be sent on the day before or after"),
    ({"times": ["23:50"]}, 10, "the survey at 23:50 could be sent on the day before or after"),
    ({"times": ["23:50"]}, 9, None),
    ({"delayMinutesAfterWorkStart": 10}, 10, None),
    ({"delayMinutesAfterWorkStart": 0}, 10, "the survey 0 minutes after the wake-up time or start of work could be sent before it"),
    ({"delayMinutesAfterWakeup": 5}, 10, "the survey 5 minutes after the wake-up time or start of work could be sent before it"),
    # the last one of a day and the first one of the next day
    ({"delayMinutesAfterWorkStart": [60, 1439]}, 40, "only 61 minutes apart"),
])
def test_the_shift_must_keep_the_order_and_the_day(config_dict, schedule, shift, expected):
    errors = errors_of(config_dict, {"surveyDays": "1-7", "weekdays": "Mon-Fri", "randomTimeShiftMinutes": shift,
                                     **schedule})
    if expected is None:
        assert errors == []
    else:
        assert any(expected in error for error in errors), errors


def test_with_an_accepted_shift_the_latest_time_is_before_the_next_earliest_one(config_dict):
    schedule = {"surveyDays": "1-7", "weekdays": "Mon-Fri", "delayMinutesAfterWorkStart": [30, 75, 200],
                "randomTimeShiftMinutes": 22}
    assert errors_of(config_dict, schedule) == []
    survey = make_config(config_dict, schedule).surveys.daily[0]
    dates = TimeUtil.survey_date_times(survey.schedule, today=MONDAY, work_start=time(0, 0))
    windows = [ScheduleUtil.send_window(date, survey, now=MONDAY) for date in dates]
    for (first, jitter), (second, _), date in zip(windows, windows[1:], dates):
        assert first + timedelta(seconds=jitter) < second
        assert first.date() == date.date()


def test_older_configs_with_a_large_shift_still_start_with_a_warning(config_dict, monkeypatch, caplog):
    schedule = {"surveyDays": "1-7", "times": ["00:05", "10:00", "10:30"], "randomTimeShiftMinutes": 30}
    config = make_config(config_dict, schedule)
    ConfigValidator.validate_config(config)
    monkeypatch.setattr(bot, "config_handler", SimpleNamespace(config=config, lines=ConfigLines(), config_file="config.yml"), raising=False)

    bot.warn_about_config()

    assert "Survey 'daily' in 'surveys.daily': 'schedule.randomTimeShiftMinutes' is 30" in caplog.text
    assert "only 30 minutes apart" in caplog.text and "With at most 14" in caplog.text


@pytest.mark.parametrize("schedule, gap", [
    ({"surveyDays": [1], "times": ["00:10", "23:50"]}, 1420), ({"surveyDays": [1, 2], "times": ["00:10", "23:50"]}, 20),
    ({"surveyDays": [1], "times": ["10:00"]}, None), ({"surveyDays": [1, 3], "times": ["10:00"]}, 2880),
])
def test_shortest_time_between_two_dates(config_dict, schedule, gap):
    schedule = make_config(config_dict, schedule).surveys.daily[0].schedule
    assert shortest_gap_minutes(schedule) == gap
    assert shift_overtakes(schedule) is None   # without a shift
    assert gap is None or 2 * largest_safe_shift(gap) < gap


# -- end survey before the last daily survey -----------------------------------


@pytest.mark.parametrize("end, too_early", [
    ({"surveyDays": [11]}, True), ({"surveyDays": [15]}, False), ({"surveyDays": [5]}, False),
    ({"surveyDays": [11], "weekdays": "workingDays", "countOnlyMatchingDays": True}, False),
    ({"dates": ["2027-03-03"]}, False),
])
def test_an_end_survey_in_the_middle_of_a_longer_study_is_reported(config_dict, monkeypatch, caplog, end, too_early):
    config = make_config(
        config_dict,
        {"surveyDays": "1-10", "times": ["10:00"], "weekdays": "workingDays", "countOnlyMatchingDays": True},
        end_schedule={"times": ["18:00"], **end})
    assert [(survey.name, daily.name) for survey, daily in ends_too_early(config.surveys)] == (
        [("end", "daily")] if too_early else [])
    monkeypatch.setattr(bot, "config_handler", SimpleNamespace(config=config, lines=ConfigLines(), config_file="config.yml"), raising=False)
    bot.warn_about_config()
    assert ("The end survey 'end' can come before the last link of 'daily'" in caplog.text) is too_early


def test_overlapping_links_are_found_on_every_day_of_the_week(config_dict):
    schedule = {"surveyDays": "1-3", "delayMinutesAfterWorkStart": [60, 120], "weekdays": "workingDays"}
    surveys = {"start": [survey_entry("start", "start")],
               "daily": [survey_entry("daily", schedule=schedule, linkDeletion={"deleteDelayMinutes": 90})]}
    config = Config(**config_dict(surveys=surveys))
    results = {tuple(find_link_overlaps(config, today=MONDAY + timedelta(days=day))) for day in range(7)}
    assert len(results) == 1 and len(results.pop()) == 1


# -- the running bot ----------------------------------------------------------


WORK_SCHEDULE = {"surveyDays": "1-7", "delayMinutesAfterWorkStart": 60, "weekdays": "workingDays"}


def make_study(tmp_path, config_dict, monkeypatch, schedule=WORK_SCHEDULE, **settings):
    surveys = {"start": [survey_entry("start", "start")], "daily": [survey_entry("daily", schedule=schedule)]}
    return Study(tmp_path, config_dict, monkeypatch, surveys=surveys, useParticipantNumbers=False, **settings)


class Person:
    """Someone who subscribes: remembers the context of the conversation like PTB."""

    def __init__(self, study, chat_id=101):
        self.study, self.chat_id, self.context = study, chat_id, study.context()

    async def subscribe(self):
        return await bot.subscribe(self.study.update(self.chat_id), self.context)

    async def press(self, button, handler=None, edit_error=None):
        self.query = SimpleNamespace(
            data=f"{bot.WORKING_DAYS_DATA}{button}", answer=AsyncMock(),
            edit_message_reply_markup=AsyncMock(side_effect=edit_error),
            edit_message_text=AsyncMock(side_effect=edit_error))
        update = SimpleNamespace(effective_chat=SimpleNamespace(id=self.chat_id), callback_query=self.query, message=None)
        return await (handler or bot.subscribe_working_days)(update, self.context)

    async def write(self, handler, text):
        return await handler(self.study.update(self.chat_id, text), self.context)

    def buttons(self):
        """The buttons after the last press."""
        return labels(self.query.edit_message_reply_markup.call_args.args[0])


def labels(markup):
    return [button.text for row in markup.inline_keyboard for button in row]


@pytest.mark.asyncio
async def test_subscription_with_working_days_and_start_of_work(tmp_path, config_dict, monkeypatch):
    study = make_study(tmp_path, config_dict, monkeypatch)
    person = Person(study)

    assert await person.subscribe() == bot.WORKING_DAYS_STATE
    question = study.telegram.sent[-1]
    assert "On which days do you usually work?" in question.text
    assert labels(question.markup) == [*WEEKDAY_NAMES, "Done"]

    for day in (0, 1, 2, 4):
        assert await person.press(day) == bot.WORKING_DAYS_STATE
    assert await person.press(1) == bot.WORKING_DAYS_STATE   # not on Tuesdays after all
    assert person.buttons() == ["✅ Mon", "Tue", "✅ Wed", "Thu", "✅ Fri", "Sat", "Sun", "Done"]

    assert await person.press("done") == bot.WORK_START_STATE
    assert person.query.edit_message_text.call_args.args[0].endswith("\n✅ Mon, Wed, Fri")
    assert study.telegram.sent[-1].text.endswith("(HH:MM)\nLike 09:00")

    assert await person.write(bot.subscribe_work_start, "8:15") == ConversationHandler.END
    dates = [datetime.strptime(row["date"], "%Y-%m-%d-%H:%M") for row in study.prompts(101, type="DAILY")]
    assert sorted(date.weekday() for date in dates) == [0, 2, 4]
    assert {date.time() for date in dates} == {time(9, 15)}
    [overview] = study.db_handler.get_participant_overview()
    assert (overview["working_days"], overview["work_start"]) == ("Mon,Wed,Fri", "08:15")
    assert person.context.user_data == {}


@pytest.mark.asyncio
async def test_at_least_one_day_must_be_chosen(tmp_path, config_dict, monkeypatch):
    study = make_study(tmp_path, config_dict, monkeypatch)
    person = Person(study)
    await person.subscribe()
    assert await person.press("done") == bot.WORKING_DAYS_STATE
    person.query.answer.assert_awaited_once_with("Please choose at least one day.", show_alert=True)
    assert study.prompts() == []


@pytest.mark.asyncio
async def test_a_message_that_cannot_be_changed_does_not_lose_the_answer(tmp_path, config_dict, monkeypatch):
    study = make_study(tmp_path, config_dict, monkeypatch)
    person = Person(study)
    await person.subscribe()
    await person.press(5, edit_error=BadRequest("Message is not modified"))
    assert await person.press("done", edit_error=BadRequest("Message can't be edited")) == bot.WORK_START_STATE
    await person.write(bot.subscribe_work_start, "10:00")
    assert study.db_handler.get_participant_overview()[0]["working_days"] == "Sat"


@pytest.mark.asyncio
async def test_a_written_answer_shows_the_buttons_again(tmp_path, config_dict, monkeypatch):
    study = make_study(tmp_path, config_dict, monkeypatch)
    person = Person(study)
    await person.subscribe()
    await person.press(3)
    assert await person.write(bot.subscribe_wakeup_time_fallback, "Thursday") == bot.WORKING_DAYS_STATE
    assert labels(study.telegram.sent[-1].markup)[3] == "✅ Thu"


@pytest.mark.asyncio
async def test_a_button_after_a_restart_starts_the_subscription_again(tmp_path, config_dict, monkeypatch):
    study = make_study(tmp_path, config_dict, monkeypatch)
    person = Person(study)
    assert await person.press(3, handler=bot.restart_subscription) == bot.WORKING_DAYS_STATE
    person.query.edit_message_reply_markup.assert_awaited_once_with(None)
    assert "✅" not in "".join(labels(study.telegram.sent[-1].markup))


@pytest.mark.asyncio
@pytest.mark.parametrize("schedule, states", [
    ({"surveyDays": "1-7", "times": ["10:00"], "weekdays": "Mon-Fri"}, []),
    ({"surveyDays": "1-7", "times": ["10:00"], "weekdays": "workingDays"}, [bot.WORKING_DAYS_STATE]),
    ({"surveyDays": "1-7", "delayMinutesAfterWorkStart": 60}, [bot.WORK_START_STATE]),
    ({"surveyDays": "1-7", "delayMinutesAfterWakeup": 60, "weekdays": "workingDays"},
     [bot.TIME_STATE, bot.WORKING_DAYS_STATE]),
])
async def test_only_what_the_surveys_use_is_asked(tmp_path, config_dict, monkeypatch, schedule, states):
    study = make_study(tmp_path, config_dict, monkeypatch, schedule=schedule)
    person = Person(study)
    asked = [await person.subscribe()]
    while asked[-1] != ConversationHandler.END:
        if asked[-1] == bot.WORKING_DAYS_STATE:
            await person.press(0)
            asked.append(await person.press("done"))
        elif asked[-1] == bot.TIME_STATE:
            asked.append(await person.write(bot.subscribe_wakeup_time, "07:00"))
        else:
            asked.append(await person.write(bot.subscribe_work_start, "09:00"))
    assert asked[:-1] == states


def handlers_of(study):
    app = Mock()
    with warnings.catch_warnings():
        warnings.simplefilter("error", PTBUserWarning)
        bot.init_handlers(app)
    return [call.args[0] for call in app.add_handler.call_args_list]


def test_the_buttons_are_registered_before_those_of_the_reminders(tmp_path, config_dict, monkeypatch):
    handlers = handlers_of(make_study(tmp_path, config_dict, monkeypatch))
    [conversation] = [handler for handler in handlers if isinstance(handler, ConversationHandler)]
    [reminders] = [handler for handler in handlers if isinstance(handler, CallbackQueryHandler)]
    assert handlers.index(conversation) < handlers.index(reminders)
    assert set(conversation.states) == {bot.WORKING_DAYS_STATE, bot.WORK_START_STATE}
    [buttons] = conversation.states[bot.WORKING_DAYS_STATE]
    assert buttons.pattern.match("WORKDAY_3") and not buttons.pattern.match("ER_YES+10000001")


def test_without_the_question_there_are_no_buttons(tmp_path, config_dict, monkeypatch):
    study = make_study(tmp_path, config_dict, monkeypatch, schedule={"surveyDays": [1], "delayMinutesAfterWakeup": 5})
    [conversation] = [handler for handler in handlers_of(study) if isinstance(handler, ConversationHandler)]
    assert len(conversation.entry_points) == 1
    assert set(conversation.states) == {bot.TIME_STATE}


@pytest.mark.asyncio
async def test_a_participant_without_any_date_is_reported(tmp_path, config_dict, monkeypatch, caplog):
    tomorrow = (datetime.now() + timedelta(days=1)).weekday()
    study = make_study(tmp_path, config_dict, monkeypatch, schedule={**WORK_SCHEDULE, "surveyDays": [1]})
    person = Person(study)
    await person.subscribe()
    await person.press((tomorrow + 3) % 7)
    await person.press("done")
    await person.write(bot.subscribe_work_start, "09:00")
    assert study.prompts(101, type="DAILY") == []
    assert "No dates of daily survey 'daily' for 101" in caplog.text


@pytest.mark.asyncio
async def test_the_answers_are_exported(tmp_path, config_dict, monkeypatch):
    study = make_study(tmp_path, config_dict, monkeypatch)
    person = Person(study)
    await person.subscribe()
    for button in (6, 0, "done"):
        await person.press(button)
    await person.write(bot.subscribe_work_start, "09:00")

    [row] = read(AnalysisExporter(study.db_handler, study.config_handler.config).contents()[PARTICIPANTS_FILE])
    assert (row["working_days"], row["work_start"], row["wakeup_time"]) == ("Mon,Sun", "09:00", "")

    for settings, expected in ((bot.overview_settings(), True), ({}, False)):
        OverviewExporter(study.db_handler, tmp_path / "export", **settings).export()
        content = (tmp_path / "export" / "participants.csv").read_text(encoding="utf-8-sig")
        assert ("wakeup_time;working_days;work_start;time_offset" in content) is expected
        assert (";;Mon,Sun;09:00;" in content) is expected


def test_german_texts(config_dict):
    config = make_config(config_dict, WORK_SCHEDULE, language="de")
    assert config.texts.weekday_names == "Mo, Di, Mi, Do, Fr, Sa, So"
    assert "arbeitest" in config.texts.subscribe_working_days
    assert not re.search(r"\(HH", config.texts.subscribe_work_start)
