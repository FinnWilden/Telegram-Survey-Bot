"""
Participants change their wake-up time or time zone during the study: the setting 'participantChanges'
with the commands /wakeup and /timezone.
"""
import csv
import io
import logging
from datetime import datetime, time, timedelta
from unittest.mock import AsyncMock

import pytest
from telegram.error import BadRequest, TimedOut

import bot
from bot_utils.analysis_export import CHANGES_FILE, CODEBOOK_FILE, PARTICIPANTS_FILE, PROMPTS_FILE, AnalysisExporter
from bot_utils.config import Config, ConfigValidationException, find_unknown_settings
from bot_utils.config_validator import ConfigValidator
from bot_utils.config_warnings import find_warnings
from bot_utils.default_texts import DEFAULT_TEXTS
from bot_utils.message_types import DAILY, END
from bot_utils.participant_changes import ParticipantChanges, move_to_time_zone, move_to_wakeup_time
from bot_utils.prompts import SURVEY_DATE_FORMAT, Prompt
from bot_utils.time_util import TimeUtil
from test_participant_number_flow import DAILY_URL, END_URL, START_URL
from test_problem_reports import GROUP, PERSON, ProblemStudy

HOUR = 3600
WAKEUP_QUESTION = f"{DEFAULT_TEXTS['en']['subscribe_wakeup_time']} (HH:MM)"
ALL_ON = {"wakeupTime": True, "notifyWakeupTime": True, "timeZone": True, "notifyTimeZone": True}


# -- the new dates --------------------------------------------------------------------------------


def prompt(date, survey="morning", kind=DAILY):
    return Prompt(id=1, chat_id=PERSON, kind=kind, survey=survey, condition=0, date=date)


def dates(moved):
    return [entry.date.strftime(SURVEY_DATE_FORMAT) for entry in moved]


def at(text):
    return datetime.strptime(text, SURVEY_DATE_FORMAT)


@pytest.mark.parametrize("now, old, new, expected", [
    # in the night: today moves as well
    ("2027-03-02-05:00", "07:00", "08:30", ["2027-03-02-09:30", "2027-03-03-09:30"]),
    ("2027-03-02-05:00", "07:00", "05:30", ["2027-03-02-06:30", "2027-03-03-06:30"]),
    # already up: today stays as it is
    ("2027-03-02-07:30", "07:00", "08:30", ["2027-03-03-09:30"]),
    # the new time is already over today, so the link of today would get lost
    ("2027-03-02-06:30", "07:00", "05:30", ["2027-03-03-06:30"]),
    # over midnight
    ("2027-03-01-23:59", "07:00", "00:10", ["2027-03-02-01:10", "2027-03-03-01:10"]),
])
def test_a_new_wakeup_time_counts_from_the_next_time_the_person_wakes_up(now, old, new, expected):
    prompts = [prompt("2027-03-02-08:00"), prompt("2027-03-03-08:00"), prompt("2027-03-03-20:00", "evening")]
    moved = move_to_wakeup_time(prompts, ["morning"], time.fromisoformat(old), time.fromisoformat(new), 0, at(now))
    assert dates(moved) == expected
    assert not any(entry.is_over for entry in moved)


def test_the_wakeup_time_is_on_the_clock_of_the_participant():
    """The participant is 9 hours ahead: 22:30 for the computer is 07:30 on the next day for them."""
    prompts = [prompt("2027-03-01-23:00"), prompt("2027-03-02-23:00")]   # one hour after waking up at 07:00
    for now, expected in (("2027-03-01-22:30", ["2027-03-03-00:00"]),
                          ("2027-03-01-21:30", ["2027-03-02-00:00", "2027-03-03-00:00"])):
        assert dates(move_to_wakeup_time(prompts, ["morning"], time(7), time(8), 9 * HOUR, at(now))) == expected


def test_a_night_shift_keeps_the_links_of_the_running_day():
    prompts = [prompt("2027-03-03-01:00"), prompt("2027-03-04-01:00")]   # 3 hours after waking up at 22:00
    for now in ("2027-03-02-23:00", "2027-03-03-00:30"):
        moved = move_to_wakeup_time(prompts, ["morning"], time(22), time(21), 0, at(now))
        assert dates(moved) == ["2027-03-04-00:00"]


def test_in_a_new_time_zone_the_links_come_at_the_usual_times():
    prompts = [prompt("2027-03-02-20:00"), prompt("2027-03-03-10:00"), prompt("2027-03-05-18:00", "end", END)]
    now = at("2027-03-02-12:00")
    west = move_to_time_zone(prompts, 0, -6 * HOUR, now)
    assert dates(west) == ["2027-03-03-02:00", "2027-03-03-16:00", "2027-03-06-00:00"]
    back = [prompt(date, entry.prompt.survey, entry.prompt.kind) for date, entry in zip(dates(west), west)]
    assert dates(move_to_time_zone(back, -6 * HOUR, 0, now)) == [entry.date for entry in prompts]


def test_what_is_already_over_in_the_new_time_zone_is_skipped_but_not_the_end_survey():
    prompts = [prompt("2027-03-02-13:00"), prompt("2027-03-02-20:00", "end", END), prompt("2027-03-03-13:00")]
    moved = move_to_time_zone(prompts, 0, 9 * HOUR, at("2027-03-02-12:00"))
    assert [entry.is_over for entry in moved] == [True, False, False]
    assert dates(moved)[1:] == ["2027-03-02-12:01", "2027-03-03-04:00"]


# -- the settings -----------------------------------------------------------------------------------


def test_nothing_can_be_changed_by_default(config_dict):
    config = Config(**config_dict())
    assert config.participantChanges == ParticipantChanges(False, False, False, False)
    assert not config.can_change_wakeup_time


@pytest.mark.parametrize("settings, code", [
    ({"notifyWakeupTime": True}, "E406"), ({"notifyTimeZone": True}, "E406"),
    ({"timeZone": True, "notifyTimeZone": True}, "E407"),
    ({"timeZone": True, "notifyTimeZone": True, "problemReports": True}, "E407"),
    ({"timeZone": True, "notifyTimeZone": True, "problemReports": {"groupId": GROUP}}, None),
    ({"timeZone": True}, None),
])
def test_a_message_to_the_group_needs_a_group(config_dict, settings, code):
    settings = dict(settings)
    reports = settings.pop("problemReports", None)
    errors = ConfigValidator.find_errors(Config(**config_dict(participantChanges=settings, problemReports=reports)))
    assert [error.code for error in errors] == ([code] if code else [])


def test_wrong_values_and_names_are_found(config_dict):
    with pytest.raises(ConfigValidationException, match="participantChanges.timeZone"):
        Config(**config_dict(participantChanges={"timeZone": "yes"}))
    assert find_unknown_settings({"participantChanges": {"timezone": True}}) == {
        "participantChanges.timezone": "participantChanges.timeZone"}


def test_the_wakeup_time_needs_a_survey_that_depends_on_it(tmp_path, config_dict, monkeypatch):
    study = ChangeStudy(tmp_path, config_dict, monkeypatch, surveys=surveys(times=["10:00"]))
    assert "W305" in [warning.code for warning in find_warnings(study.config_handler.config)]
    assert "wakeup" not in bot.available_commands()
    assert "timezone" in bot.available_commands()


# -- the running bot ----------------------------------------------------------------------------------


def surveys(**daily):
    """A survey after waking up and a fixed one on days 1 to 4, and an end survey on day 5."""
    schedule = daily or {"delayMinutesAfterWakeup": [60]}
    return {
        "start": [{"name": "start", "url": START_URL, "message": "Start"}],
        "daily": [
            {"name": "morning", "url": DAILY_URL, "message": "Morning", "schedule": {"surveyDays": "1-4", **schedule}},
            {"name": "evening", "url": DAILY_URL, "message": "Evening",
             "schedule": {"surveyDays": "1-4", "times": ["20:00"]}},
        ],
        "end": [{"name": "end", "url": END_URL, "message": "End", "schedule": {"surveyDays": [5], "times": ["18:00"]}}],
    }


class ChangeStudy(ProblemStudy):
    def __init__(self, tmp_path, config_dict, monkeypatch, settings=None, group=True, **overrides):
        super().__init__(tmp_path, config_dict, monkeypatch, {"groupId": GROUP} if group else None, **{
            "participantChanges": ALL_ON if settings is None else settings, "surveys": surveys(), "texts": {},
            **overrides})
        self.telegram.edit_message_text = AsyncMock()
        self.schedule_util.scheduler.get_job.return_value = None

    async def subscribe_person(self, wakeup="07:00"):
        await self.write("/subscribe")
        if self.config_handler.config.asks_wakeup_time:
            await self.write(wakeup)
        assert self.db_handler.is_already_subscribed(PERSON)
        self.telegram.clear()
        self.schedule_util.scheduler.reset_mock()

    @property
    def last(self):
        return [message for message in self.telegram.sent if message.chat_id == PERSON][-1]

    def buttons(self):
        return {button.text: button.callback_data for row in self.last.markup.inline_keyboard for button in row}

    def prompts(self):
        with self.db_handler.create_connection() as connection:
            return {row["prompt"]: row for row in map(dict, connection.execute(
                "SELECT * FROM prompts WHERE type IN ('DAILY', 'END')"))}

    def moved_minutes(self, before):
        """Survey -> by how many minutes its open links moved, for those that come in more than two days."""
        later = datetime.now() + timedelta(days=2)
        after = self.prompts()
        assert after.keys() == before.keys()
        return {(row["survey"], int((at(after[key]["date"]) - at(row["date"])).total_seconds() // 60))
                for key, row in before.items() if at(row["date"]) > later}

    def job_ids(self):
        return {call.kwargs["id"] for call in self.schedule_util.scheduler.add_job.call_args_list}

    def group_messages(self):
        return [message.text for message in self.telegram.sent if message.chat_id == GROUP]


@pytest.fixture
def study(tmp_path, config_dict, monkeypatch):
    return ChangeStudy(tmp_path, config_dict, monkeypatch)


def shown(hours=0):
    return TimeUtil.format_local_time(datetime.now() + timedelta(hours=hours))


@pytest.mark.asyncio
async def test_change_of_the_wakeup_time(study, caplog):
    caplog.set_level(logging.INFO)
    await study.subscribe_person()
    before = study.prompts()

    await study.write("/wakeup")
    assert study.last.text == WAKEUP_QUESTION
    assert list(study.buttons()) == ["Cancel"]
    question = study.telegram.send_message.await_count
    await study.write("half past eight")
    assert study.last.text == WAKEUP_QUESTION
    assert study.prompts() == before
    await study.write("08:30")

    assert study.last.text == (
        "Your new wake-up time has been saved. It applies from the next time you wake up.\n08:30")
    assert study.moved_minutes(before) == {("morning", 90), ("evening", 0), ("end", 0)}
    changed = [row for key, row in study.prompts().items() if row["date"] != before[key]["date"]]
    assert {f"{row['date']} morning" for row in changed} == study.job_ids()
    assert study.db_handler.get_participant_overview()[0]["wakeup_time"] == "08:30"
    # the button of the answered question is gone
    study.telegram.edit_message_reply_markup.assert_awaited_once_with(
        chat_id=PERSON, message_id=question + 1, reply_markup=None)
    assert study.group_messages() == [f"Participant {study.number(PERSON)} has changed their wake-up time."]
    assert "changed the wake-up time from 07:00 to 08:30" in caplog.text
    assert study.user_data[PERSON] == {}

    await study.write("08:30")   # the change is over
    assert study.last.text == study.config_handler.config.texts.unknown_message


@pytest.mark.asyncio
async def test_change_of_the_time_zone(study):
    await study.subscribe_person()
    before = study.prompts()
    await study.write("/timezone")
    assert study.last.text.startswith("Is this the date and time on your clock right now?")
    assert list(study.buttons()) == ["Yes", "No", "Cancel"]
    await study.press(study.buttons()["No"])
    assert list(study.buttons()) == ["Cancel"]
    await study.write(shown(-6))

    offset = study.db_handler.get_time_offset(PERSON)
    assert offset in (-6 * HOUR, -6 * HOUR - 60)   # the minute may change during the test
    text, new_time = study.last.text.split("\n")
    assert text == ("Your date and time have been saved. From now on, the surveys come at the usual times on your "
                    "clock.")
    assert abs(TimeUtil.parse_local_time(new_time) - datetime.now() + timedelta(hours=6)) <= timedelta(minutes=2)
    assert study.moved_minutes(before) == {(name, -offset // 60) for name in ("morning", "evening", "end")}
    assert study.group_messages() == [f"Participant {study.number(PERSON)} has changed their time zone."]

    # back at home
    await study.write("/timezone")
    await study.press(study.buttons()["Yes"])
    assert study.db_handler.get_time_offset(PERSON) == 0
    assert study.moved_minutes(before) == {(name, 0) for name in ("morning", "evening", "end")}
    assert len(study.group_messages()) == 2


@pytest.mark.asyncio
async def test_the_moved_link_is_sent_once(study):
    await study.subscribe_person()
    key, row = next((key, row) for key, row in study.prompts().items() if row["survey"] == "end")
    await study.write("/timezone")
    await study.write(shown(-6))
    new_date = study.prompts()[key]["date"]
    study.telegram.clear()
    await study.send("end", row["date"])   # the job of the old date is still there
    assert study.telegram.urls_for(PERSON) == []
    await study.send("end", new_date)
    await study.send("end", new_date)
    assert study.telegram.urls_for(PERSON) == [END_URL.replace("{participant}", study.number(PERSON))]


@pytest.mark.asyncio
async def test_other_participants_keep_their_dates(study):
    await study.subscribe_person()
    await study.write("/subscribe", chat_id=2)
    await study.write("07:00", chat_id=2)
    before = {key: row for key, row in study.prompts().items() if row["chat_id"] == 2}
    await study.write("/wakeup")
    await study.write("9:15")
    after = study.prompts()
    assert before and all(after[key] == row for key, row in before.items())


@pytest.mark.asyncio
async def test_the_same_value_changes_nothing(study):
    await study.subscribe_person()
    before = study.prompts()
    await study.write("/wakeup")
    await study.write("7:00")
    assert study.last.text.endswith("\n07:00")
    await study.write("/timezone")
    await study.press(study.buttons()["Yes"])
    assert study.last.text.startswith("Your date and time have been saved.")
    assert study.prompts() == before
    assert study.group_messages() == []
    assert study.db_handler.get_analysis_data()[3] == []


@pytest.mark.asyncio
async def test_cancel(study):
    await study.subscribe_person()
    before = study.prompts()
    for command in ("/wakeup", "/timezone"):
        await study.write(command)
        await study.press(study.buttons()["Cancel"])
        study.telegram.delete_message.assert_awaited()
        assert study.user_data[PERSON] == {}
        await study.write("09:00")
        assert study.last.text == study.config_handler.config.texts.unknown_message
    await study.press(bot.CHANGE_CANCEL)   # tapped twice
    assert study.prompts() == before


@pytest.mark.asyncio
async def test_other_commands_during_a_change(study):
    await study.subscribe_person()
    await study.write("/wakeup")
    await study.write("/timezone")
    assert "Yes" in study.buttons()
    await study.write("/subscribe")
    assert study.last.text == study.config_handler.config.texts.subscribe_already
    await study.write("/timezone")
    await study.write("/wakeup")
    assert study.last.text == WAKEUP_QUESTION
    await study.write("/unsubscribe")
    await study.write("09:00")
    assert study.last.text == study.config_handler.config.texts.survey_not_subscribed
    assert study.group_messages() == []


@pytest.mark.asyncio
async def test_only_for_subscribed_people(study):
    for command in ("/wakeup", "/timezone"):
        await study.write(command)
        assert study.last.text == study.config_handler.config.texts.survey_not_subscribed
    await study.write("/subscribe")
    await study.write("/timezone")   # in the middle of the subscription
    assert study.last.text == WAKEUP_QUESTION
    assert study.last.markup is None
    await study.write("07:00")
    assert study.db_handler.is_already_subscribed(PERSON)
    assert study.db_handler.get_analysis_data()[3] == []


@pytest.mark.asyncio
async def test_commands_that_are_switched_off_do_not_exist(tmp_path, config_dict, monkeypatch):
    study = ChangeStudy(tmp_path, config_dict, monkeypatch, settings={"wakeupTime": True})
    await study.subscribe_person()
    assert bot.available_commands() == ["subscribe", "wakeup", "problem", "help", "unsubscribe"]
    await study.write("/timezone")
    assert study.last.text == study.config_handler.config.texts.unknown_message
    await study.write("/help")
    assert "\n/wakeup - Change your wake-up time" in study.last.text and "/timezone" not in study.last.text
    await study.write("/wakeup")
    await study.write("08:00")
    assert study.group_messages() == []   # notifyWakeupTime is off
    assert study.db_handler.get_changes_to_report() == []


@pytest.mark.asyncio
async def test_a_study_without_questions_at_the_subscription(tmp_path, config_dict, monkeypatch):
    study = ChangeStudy(tmp_path, config_dict, monkeypatch, settings={"timeZone": True}, group=False,
                        surveys=surveys(times=["10:00"]), language="de")
    await study.subscribe_person()
    before = study.prompts()
    await study.write("/timezone")
    assert list(study.buttons()) == ["Ja", "Nein", "Abbrechen"]
    await study.write(shown(2))
    offset = study.db_handler.get_time_offset(PERSON)
    assert study.last.text.startswith("Dein Datum und deine Uhrzeit sind gespeichert.")
    assert study.moved_minutes(before) == {(name, -offset // 60) for name in ("morning", "evening", "end")}


@pytest.mark.asyncio
async def test_the_group_gets_the_message_later_if_it_is_not_reachable(study):
    await study.subscribe_person()
    study.fail(GROUP, TimedOut())
    await study.write("/wakeup")
    await study.write("08:00")
    assert study.last.text.endswith("\n08:00")   # the participant does not notice
    assert len(study.db_handler.get_changes_to_report()) == 1
    study.fail(GROUP, BadRequest("Chat not found"))
    await study.reports.forward_open_reports(study.telegram)
    assert study.group_messages() == []
    study.telegram.send_message.side_effect = study.telegram._send_message
    for _ in range(2):
        await study.reports.forward_open_reports(study.telegram)
        assert study.group_messages() == [f"Participant {study.number(PERSON)} has changed their wake-up time."]


@pytest.mark.asyncio
async def test_yes_after_a_restart_asks_again(study, monkeypatch):
    await study.subscribe_person()
    await study.write("/timezone")
    old = study.buttons()["Yes"]
    study.app.handlers.clear()
    study.user_data.clear()
    bot.init_handlers(study.app)
    study.telegram.clear()
    monkeypatch.setattr(bot, "BOT_STARTED_AT", datetime.now() + timedelta(seconds=2))
    await study.press(old)
    assert study.last.text.startswith("Is this the date and time on your clock right now?")
    await study.press(study.buttons()["Cancel"])

    study.telegram.clear()
    monkeypatch.setattr(bot, "BOT_STARTED_AT", datetime.now() - timedelta(minutes=1))
    await study.press(old)   # only tapped twice
    assert study.telegram.sent == []


@pytest.mark.asyncio
@pytest.mark.parametrize("delete", [True, False])
async def test_questions_and_answers_are_deleted_like_those_of_the_subscription(
        tmp_path, config_dict, monkeypatch, delete):
    study = ChangeStudy(tmp_path, config_dict, monkeypatch, deleteSubscriptionSetupMessages=delete)
    await study.subscribe_person()
    study.telegram.delete_message.reset_mock()
    await study.write("/wakeup")
    await study.write("08:00")
    assert study.telegram.delete_message.await_count == (2 if delete else 0)
    assert study.telegram.edit_message_reply_markup.await_count == (0 if delete else 1)


def rows(content):
    return list(csv.DictReader(io.StringIO(content.decode("utf-8-sig")), delimiter=";"))


@pytest.mark.asyncio
async def test_changes_are_in_the_files_for_the_data_analysis(study):
    await study.subscribe_person()
    await study.write("/wakeup")
    await study.write("8:05")
    await study.write("/timezone")
    await study.write(shown(-6))
    minutes = str(study.db_handler.get_time_offset(PERSON) // 60)
    files = AnalysisExporter(study.db_handler, study.config_handler.config).contents()
    number = study.number(PERSON)
    assert [(row["participant"], row["setting"], row["old_value"], row["new_value"]) for row in
            rows(files[CHANGES_FILE])] == [(number, "wakeup_time", "07:00", "08:05"), (number, "time_zone", "0", minutes)]
    assert all(datetime.fromisoformat(row["changed_at"]).tzinfo for row in rows(files[CHANGES_FILE]))
    person = rows(files[PARTICIPANTS_FILE])[0]
    assert (person["wakeup_time"], person["time_offset_minutes"]) == ("08:05", minutes)
    assert {row["column"] for row in rows(files[CODEBOOK_FILE]) if row["file"] == CHANGES_FILE} == set(
        rows(files[CHANGES_FILE])[0])
    assert {row["planned_at"][:16].replace("T", "-") for row in rows(files[PROMPTS_FILE]) if row["type"] != "start"} == {
        row["date"] for row in study.prompts().values()}


def test_without_the_setting_there_is_no_file(tmp_path, config_dict, monkeypatch):
    study = ChangeStudy(tmp_path, config_dict, monkeypatch, settings={})
    assert CHANGES_FILE not in AnalysisExporter(study.db_handler, study.config_handler.config).contents()


@pytest.mark.asyncio
async def test_a_new_survey_starts_without_the_old_changes(study, tmp_path):
    await study.subscribe_person()
    await study.write("/wakeup")
    await study.write("08:00")
    study.db_handler.archive_and_reset(tmp_path / "closed.db")
    assert study.db_handler.get_analysis_data()[3] == []


@pytest.mark.asyncio
async def test_a_participant_of_an_older_version_without_a_wakeup_time(study):
    await study.subscribe_person()
    before = study.prompts()
    with study.db_handler.create_connection() as connection:
        connection.execute("UPDATE participants SET wakeup_time=NULL")
        connection.commit()
    await study.write("/wakeup")
    await study.write("08:00")
    assert study.last.text.endswith("\n08:00")
    assert study.prompts() == before   # by how much the links would have to move is unknown
