"""
Dates without daily surveys, e.g. public holidays, and the message about them ('excludedDates').
"""
import logging
from datetime import date, datetime, time, timedelta
from unittest.mock import Mock

import pytest
from telegram.error import Forbidden, NetworkError

import bot
from bot_utils.analysis_export import PROMPTS_FILE, AnalysisExporter
from bot_utils.config import Config, find_unknown_settings
from bot_utils.config_validator import ConfigValidationException
from bot_utils.config_warnings import find_warnings
from bot_utils.console_dashboard import message_type_label
from bot_utils.db_handler import SURVEY_DATE_FORMAT
from bot_utils.emergency_start import EmergencyStart
from bot_utils.excluded_dates import ExcludedDates
from bot_utils.message_types import excluded_date_type, split_message_type
from bot_utils.operator_texts import OPERATOR_TEXTS
from test_participant_changes import ChangeStudy, rows, surveys
from test_participant_number_flow import DAILY_URL
from test_problem_reports import PERSON

HOLIDAY = date(2027, 5, 1)
TEXT = "Tomorrow is a holiday, so there are no surveys."


# -- the setting --------------------------------------------------------------------------------------


def excluded(config_dict, **block):
    return Config(**config_dict(excludedDates={"dates": ["2027-05-01"], **block})).excludedDates


def test_the_setting(config_dict):
    assert Config(**config_dict()).excludedDates == ExcludedDates()
    assert excluded(config_dict) == ExcludedDates((HOLIDAY,), "", 1, None)
    # sorted, without duplicates, and YAML reads dates without quotes itself
    dates = excluded(config_dict, dates=[date(2027, 12, 25), "2027-12-24", "2027-12-25"]).dates
    assert dates == (date(2027, 12, 24), date(2027, 12, 25))
    settings = excluded(config_dict, message=f"{TEXT}\n", messageDaysBefore=0, messageTime="7:30")
    assert settings == ExcludedDates((HOLIDAY,), TEXT, 0, time(7, 30))


@pytest.mark.parametrize("value, code", [
    ("2027-05-01", "E206"), (["2027-05-01"], "E206"), ({"message": "x"}, "E229"), ({"dates": []}, "E229"),
    ({"dates": "2027-05-01"}, "E229"), ({"dates": ["01.05.2027"]}, "E236"), ({"dates": ["2027-02-30"]}, "E236"),
    ({"dates": ["2027-05-01"], "message": 5}, "E205"), ({"dates": ["2027-05-01"], "messageDaysBefore": 8}, "E237"),
    ({"dates": ["2027-05-01"], "messageDaysBefore": "1"}, "E237"),
    ({"dates": ["2027-05-01"], "messageTime": 1080}, "E238"),
])
def test_wrong_settings(config_dict, value, code):
    with pytest.raises(ConfigValidationException) as error:
        Config(**config_dict(excludedDates=value))
    assert [problem.code for problem in error.value.message_list] == [code]


def test_misspelled_settings_and_settings_without_effect(config_dict):
    assert find_unknown_settings({"excludedDates": {"date": ["2027-05-01"]}}) == {"excludedDates.date": "excludedDates.dates"}

    def codes(**block):
        found = find_warnings(Config(**config_dict(excludedDates={"dates": ["2027-05-01"], **block})))
        return [warning.code for warning in found if warning.code == "W308"]

    assert codes(messageTime="10:00", messageDaysBefore=2) == ["W308", "W308"]
    assert codes() == codes(message="x", messageTime="10:00", messageDaysBefore=2) == []


@pytest.mark.parametrize("settings, at", [
    ({}, "2027-04-30 18:00"), ({"messageDaysBefore": 0}, "2027-05-01 08:00"),
    ({"messageDaysBefore": 3, "messageTime": time(12, 15)}, "2027-04-28 12:15"),
])
def test_time_of_the_message(settings, at):
    dates, planned = ExcludedDates((HOLIDAY,), TEXT, **settings), datetime.fromisoformat(at)
    assert dates.message_at(HOLIDAY) == planned
    midnight = datetime.combine(planned.date() + timedelta(days=1), time())
    assert [dates.message_is_due(HOLIDAY, moment) for moment in (
        planned - timedelta(minutes=1), planned, midnight - timedelta(minutes=1), midnight)] == [False, True, True, False]


# -- the running bot ----------------------------------------------------------------------------------


class HolidayStudy(ChangeStudy):
    """
    The person of the tests is subscribed, with a survey after waking up, one in the evening and an end
    survey on day 5. now is the time for everything that depends on excluded dates.
    """

    def __init__(self, tmp_path, config_dict, monkeypatch, day=1, **overrides):
        self.holiday = date.today() + timedelta(days=day)
        block = {"dates": [str(self.holiday)], "message": TEXT, **overrides.pop("excludedDates", {})}
        super().__init__(tmp_path, config_dict, monkeypatch, excludedDates=block, **overrides)
        bot.told_about_excluded_dates.clear()

    def planned(self, survey, day):
        """The stored date of a survey on this day, on the clock of the computer."""
        [found] = [row["date"] for row in self.prompts().values()
                   if row["survey"] == survey and row["date"].startswith(str(day))]
        return found

    async def due(self, survey, day):
        planned = self.planned(survey, day)
        await self.send(survey, planned)
        return next(row["state"] for row in self.prompts().values() if (row["survey"], row["date"]) == (survey, planned))

    async def tell(self, at, monkeypatch, day=None):
        """The check for messages at this time ("HH:MM") of a day (today)."""
        now = datetime.combine(day or date.today(), time.fromisoformat(at))
        original = self.schedule_util.due_excluded_date_messages
        with monkeypatch.context() as patch:
            patch.setattr(self.schedule_util, "due_excluded_date_messages", lambda _: original(now))
            await bot.tell_about_excluded_dates_async()

    @property
    def told(self):
        return [message.chat_id for message in self.telegram.sent if message.text == TEXT]


@pytest.fixture
def make(tmp_path, config_dict, monkeypatch):
    return lambda **settings: HolidayStudy(tmp_path, config_dict, monkeypatch, **settings)


@pytest.mark.asyncio
async def test_no_daily_surveys_on_an_excluded_date(make, caplog):
    caplog.set_level(logging.INFO)
    study = make(day=2)
    await study.subscribe_person()
    day = timedelta(days=1)
    assert await study.due("morning", study.holiday) == "skipped"
    assert await study.due("evening", study.holiday) == "skipped"
    assert study.telegram.sent == []
    assert f"because of the excluded date {study.holiday}" in caplog.text
    assert await study.due("evening", study.holiday - day) == "sent"
    assert await study.due("morning", study.holiday + day) == "sent"
    files = AnalysisExporter(study.db_handler, study.config_handler.config).contents()
    assert [row["status"] for row in rows(files[PROMPTS_FILE])].count("skipped") >= 2


@pytest.mark.asyncio
async def test_the_end_survey_is_sent_anyway(make):
    study = make(day=5)
    await study.subscribe_person()
    assert await study.due("end", study.holiday) == "sent"


@pytest.mark.asyncio
async def test_a_date_that_is_not_excluded_any_more_is_sent(make):
    study = make(day=2)
    await study.subscribe_person()
    study.config_handler.config.excludedDates = ExcludedDates()   # another config after a restart
    assert await study.due("morning", study.holiday) == "sent"


@pytest.mark.asyncio
@pytest.mark.parametrize("hours, state", [(0, "skipped"), (9, "sent"), (-9, "skipped")])
async def test_the_clock_of_the_participant_decides(make, hours, state):
    """At 20:00 for the computer, it is already the next day for somebody who is 9 hours ahead."""
    study = make(day=2)
    await study.subscribe_person()
    study.db_handler.change_time_offset(PERSON, 0, hours * 3600, [])
    assert await study.due("evening", study.holiday) == state


@pytest.mark.asyncio
async def test_a_survey_after_midnight_belongs_to_the_night_shift(make):
    study = make(day=2, surveys={
        **surveys(), "daily": [{"name": "morning", "url": DAILY_URL, "message": "x", "schedule": {
            "surveyDays": "1-4", "delayMinutesAfterWakeup": [180]}}]})
    await study.subscribe_person(wakeup="22:00")
    assert await study.due("morning", study.holiday) == "sent"   # 01:00, the shift began on the day before
    assert await study.due("morning", study.holiday + timedelta(days=1)) == "skipped"


@pytest.mark.asyncio
async def test_after_a_restart_excluded_links_are_not_missed(make, caplog):
    study = make(day=2)
    await study.subscribe_person()
    long_ago = datetime.now() - timedelta(days=3)
    study.config_handler.config.excludedDates = ExcludedDates((long_ago.date(),))
    with study.db_handler.create_connection() as connection:
        connection.execute("UPDATE prompts SET date=? WHERE survey='morning'", (long_ago.strftime(SURVEY_DATE_FORMAT),))
        connection.commit()
    starter = EmergencyStart.__new__(EmergencyStart)
    starter.schedule_util, starter.db_handler, starter.logger = study.schedule_util, study.db_handler, Mock()
    starter.mark_missed()
    assert {row["state"] for row in study.prompts().values() if row["survey"] == "morning"} == {"skipped"}
    starter.logger.warning.assert_not_called()


# -- the message --------------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_message_comes_once(make, monkeypatch, caplog):
    caplog.set_level(logging.INFO)
    study = make()
    await study.subscribe_person()
    await study.tell("17:59", monkeypatch)
    assert study.told == []
    await study.tell("18:00", monkeypatch)
    await study.tell("18:01", monkeypatch)
    assert study.told == [PERSON]
    assert f"Told 1 participant(s) about the excluded date {study.holiday}" in caplog.text
    bot.told_about_excluded_dates.clear()   # also after a restart
    await study.tell("18:02", monkeypatch)
    assert study.told == [PERSON]
    sent = study.db_handler.get_recent_outbound_messages()[0]
    assert split_message_type(sent["message_type"]) == ("EXCLUDED_DATE", str(study.holiday))


@pytest.mark.asyncio
async def test_not_after_midnight(make, monkeypatch):
    study = make()
    await study.subscribe_person()
    await study.tell("00:00", monkeypatch, study.holiday)
    assert study.told == []


@pytest.mark.asyncio
async def test_on_the_day_itself_also_after_the_first_survey(make, monkeypatch):
    study = make(day=2, excludedDates={"messageDaysBefore": 0, "messageTime": "09:00"})
    await study.subscribe_person()
    assert await study.due("morning", study.holiday) == "skipped"   # at 08:00
    assert await study.due("evening", study.holiday) == "skipped"
    await study.tell("21:00", monkeypatch, study.holiday)
    assert study.told == [PERSON]


@pytest.mark.asyncio
@pytest.mark.parametrize("hours, before, after", [(9, "08:59", "09:00"), (-5, "22:59", "23:00")])
async def test_the_message_comes_on_the_clock_of_the_participant(make, monkeypatch, hours, before, after):
    study = make()
    await study.subscribe_person()
    study.db_handler.change_time_offset(PERSON, 0, hours * 3600, [])
    await study.tell(before, monkeypatch)
    assert study.told == []
    await study.tell(after, monkeypatch)
    assert study.told == [PERSON]


@pytest.mark.asyncio
@pytest.mark.parametrize("reason", ["no survey", "only the end survey", "unsubscribed", "no message"])
async def test_who_does_not_get_the_message(make, monkeypatch, reason):
    study = make(day={"no survey": 9, "only the end survey": 5}.get(reason, 1),
                 excludedDates={"message": ""} if reason == "no message" else {})
    await study.subscribe_person()
    if reason == "unsubscribed":
        await study.write("/unsubscribe")
    await study.tell("20:00", monkeypatch, study.holiday - timedelta(days=1))
    assert study.told == []


@pytest.mark.asyncio
@pytest.mark.parametrize("error, attempts", [(NetworkError("down"), 2), (Forbidden("blocked"), 1)])
async def test_problems_while_sending(make, monkeypatch, error, attempts):
    study = make()
    await study.subscribe_person()
    repair = study.fail(PERSON, error)
    await study.tell("18:00", monkeypatch)
    assert study.telegram.send_message.await_count == 1
    failing = study.telegram.send_message
    await study.tell("18:01", monkeypatch)
    assert failing.await_count == attempts
    repair()
    await study.tell("18:02", monkeypatch)
    assert study.told == ([PERSON] if attempts == 2 else [])


@pytest.mark.asyncio
async def test_not_again_when_the_database_did_not_store_it(make, monkeypatch):
    study = make()
    await study.subscribe_person()
    monkeypatch.setattr(study.db_handler, "record_outbound_message", Mock(side_effect=bot.sqlite3.Error))
    await study.tell("18:00", monkeypatch)
    await study.tell("18:01", monkeypatch)
    assert study.told == [PERSON]


def test_the_check_runs_only_with_a_message(make, monkeypatch):
    for message in (TEXT, ""):
        make(excludedDates={"message": message})
        scheduler = Mock()
        monkeypatch.setattr(bot, "scheduler", scheduler)
        bot.schedule_notifications()
        jobs = {call.kwargs["id"] for call in scheduler.add_job.call_args_list}
        assert (bot.EXCLUDED_DATES_JOB_ID in jobs) == bool(message)


# -- the study team -----------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_status_without_the_surveys_of_excluded_dates(make):
    study = make(day=1, studyGroup=True)
    await study.subscribe_person()
    now = datetime.combine(study.holiday, time(6))
    study.db_handler.insert_survey_dates(PERSON + 1, bot.SurveyType.DAILY, "evening",
                                         [datetime.combine(study.holiday + timedelta(days=1), time(20))], 0)
    coming = bot.study_group.coming_surveys(now)
    assert study.holiday not in {row["first"].date() for row in coming}
    assert coming[0] == {"survey": "morning", "people": 1, "first": datetime.combine(study.holiday + timedelta(days=1), time(8))}
    assert coming[1] == {"survey": "evening", "people": 2, "first": datetime.combine(study.holiday + timedelta(days=1), time(20))}
    assert "excluded date" not in (await study.write_in_group("/status"))[0]
    study.config_handler.config.excludedDates = ExcludedDates((date.today(),))
    [answer] = await study.write_in_group("/status")
    assert "Today is an excluded date: no daily surveys." in answer


@pytest.mark.parametrize("language, label", [
    ("en", "Message about an excluded date (2027-05-01)"), ("de", "Nachricht zu einem ausgeschlossenen Tag (2027-05-01)")])
def test_the_message_in_the_operator_console(language, label):
    assert message_type_label(excluded_date_type(HOLIDAY), OPERATOR_TEXTS[language]) == label
