"""
Participants change their working days and their start of work during the study: the commands
/workingdays and /workstart.
"""
import logging
from datetime import date, datetime, time, timedelta

import pytest

import bot
from bot_utils.analysis_export import CHANGES_FILE, AnalysisExporter
from bot_utils.bot_enums import DeliveryState
from bot_utils.config_warnings import find_warnings
from bot_utils.message_types import DAILY
from bot_utils.participant_changes import day_of, move_to_working_days, replan_days
from bot_utils.prompts import SURVEY_DATE_FORMAT, Prompt
from bot_utils.time_util import TimeUtil
from test_participant_changes import ChangeStudy, at, rows, shown
from test_participant_number_flow import DAILY_URL, END_URL, START_URL
from test_problem_reports import PERSON

MON, TUE, WED, THU, FRI, SAT, SUN = range(7)
NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
ALL_ON = {"workingDays": True, "workStart": True, "wakeupTime": True, "timeZone": True}
WORK_QUESTION = ("At what time do you usually start work? Please answer in the format (HH:MM)\n"
                 "If you start work at 9 o'clock, for example, please write 09:00.")


# -- the new dates (2027-03-01 is a Monday) -----------------------------------------------------------


def prompts_on(*days):
    return {Prompt(number, PERSON, DAILY, "work", 0, f"2027-03-{day:02}-10:00"): date(2027, 3, day)
            for number, day in enumerate(days)}


@pytest.mark.parametrize("old, new, first, before, after", [
    # Monday to Friday -> Monday, Wednesday, Friday; changed on Tuesday the 2nd
    ([MON, TUE, WED, THU, FRI], [MON, WED, FRI], 3, [2, 3, 4, 5, 8, 9], [3, 5, 8, 10, 12]),
    # more days than before
    ([MON], range(7), 3, [1, 8, 15, 22], [3, 4, 5]),
    # only the 1st, 3rd and 5th working day has a survey: the gaps stay
    ([MON, TUE, WED, THU, FRI], [SAT, SUN], 2, [2, 4, 8], [6, 13, 20]),
    # the same days: nothing moves
    ([TUE], [TUE], 1, [2, 9], [2, 9]),
])
def test_counted_working_days_move_to_the_next_ones(old, new, first, before, after):
    moved = move_to_working_days(prompts_on(*before), old, new, date(2027, 3, first))
    assert [entry.date for entry in moved] == [datetime(2027, 3, day, 10) for day in after]
    assert not any(entry.is_skipped for entry in moved)


def test_days_of_the_study_are_skipped_and_added():
    skipped = prompts_on(6)
    times = lambda day: [datetime(day.year, day.month, day.day, hour) for hour in (11, 15)]
    changed, added = replan_days(prompts_on(2, 3, 4), skipped, [date(2027, 3, day) for day in (1, 2, 4, 5, 6)],
                                 times, date(2027, 3, 3))
    assert [(entry.date.day, entry.date.hour, entry.is_skipped) for entry in changed] == [(3, 10, True), (6, 11, False)]
    assert changed[1].prompt in skipped   # the same prompt ID as before the first change
    assert added == [datetime(2027, 3, 5, 11), datetime(2027, 3, 5, 15), datetime(2027, 3, 6, 15)]


@pytest.mark.parametrize("moment, start, offset, day", [
    ("2027-03-02-23:59", None, 0, 2), ("2027-03-02-23:59", None, 60, 3), ("2027-03-03-01:00", time(22), 0, 2),
    ("2027-03-02-22:00", time(22), 0, 2), ("2027-03-02-20:00", time(5), 9 * 3600, 3),
])
def test_a_survey_after_midnight_belongs_to_the_shift(moment, start, offset, day):
    prompt = Prompt(1, PERSON, DAILY, "work", 0, moment)
    assert day_of(prompt, start, offset) == date(2027, 3, day)


# -- the running bot ----------------------------------------------------------------------------------


def surveys(count=False, **times):
    """A survey on the working days among days 1 to 14, one every day, and an end survey."""
    work = {"weekdays": "workingDays", **({"countOnlyMatchingDays": True} if count else {})}
    return {
        "start": [{"name": "start", "url": START_URL, "message": "Start"}],
        "daily": [
            {"name": "work", "url": DAILY_URL, "message": "Work",
             "schedule": {"surveyDays": "1-14", **work, **(times or {"delayMinutesAfterWorkStart": [60, 240]})}},
            {"name": "daily", "url": DAILY_URL, "message": "Day", "schedule": {"surveyDays": "1-14", "times": ["20:00"]}},
        ],
        "end": [{"name": "end", "url": END_URL, "message": "End",
                 "schedule": {"surveyDays": [15], "times": ["18:00"], **work}}],
    }


class WorkStudy(ChangeStudy):
    def __init__(self, tmp_path, config_dict, monkeypatch, settings=None, **overrides):
        super().__init__(tmp_path, config_dict, monkeypatch, settings or ALL_ON, **{"surveys": surveys(), **overrides})

    async def tap_days(self, *days):
        for day in days:
            await self.press(f"WORKDAY_{day}")
        await self.press("WORKDAY_done")

    async def subscribe_person(self, days=(MON, TUE), start="09:00"):
        await self.write("/subscribe")
        await self.tap_days(*days)
        if self.config_handler.config.surveys.uses_work_start:
            await self.write(start)
        assert self.db_handler.is_already_subscribed(PERSON)
        self.telegram.clear()
        self.schedule_util.scheduler.reset_mock()

    async def change_days(self, *days):
        """Choose these days, whichever have a check mark."""
        await self.write("/workingdays")
        await self.tap_days(*set(days) ^ set(self.db_handler.get_working_days(PERSON)))

    def dates(self, survey, state="open"):
        return sorted(at(row["date"]) for row in self.prompts().values() if row["survey"] == survey and row["state"] == state)

    def expected(self, survey, days, work_start=time(9), today=None):
        schedule = self.config_handler.config.surveys.get(survey).schedule
        return TimeUtil.survey_date_times(schedule, None, 0, today, work_start, list(days))

    def weeks_ago(self, days):
        """The person subscribed this many days ago."""
        with self.db_handler.create_connection() as connection:
            for row in connection.execute("SELECT prompt, date FROM prompts").fetchall():
                moment = at(row["date"]) - timedelta(days=days)
                connection.execute("UPDATE prompts SET date=?, state=CASE WHEN ? THEN 'sent' ELSE state END WHERE prompt=?", (
                    moment.strftime(SURVEY_DATE_FORMAT), moment < datetime.now(), row["prompt"]))
            [row] = connection.execute("SELECT subscribed_at FROM subscriptions").fetchall()
            connection.execute("UPDATE subscriptions SET subscribed_at=?", (
                (datetime.fromisoformat(row["subscribed_at"]) - timedelta(days=days)).isoformat(timespec="seconds"),))
            connection.commit()


@pytest.fixture
def study(tmp_path, config_dict, monkeypatch):
    return WorkStudy(tmp_path, config_dict, monkeypatch)


@pytest.mark.asyncio
async def test_change_of_the_working_days(study, caplog):
    caplog.set_level(logging.INFO)
    await study.subscribe_person((MON, TUE))
    before = study.prompts()
    await study.write("/workingdays")
    assert study.last.text == "On which days do you usually work? Tap all of these days, then tap Done."
    assert list(study.buttons()) == ["✅ Mon", "✅ Tue", "Wed", "Thu", "Fri", "Sat", "Sun", "Done", "Cancel"]
    assert study.prompts() == before
    await study.tap_days(MON, WED, SUN)

    assert study.last.text == "Your new working days have been saved. They apply from tomorrow on.\nTue, Wed, Sun"
    assert study.dates("work") == study.expected("work", [TUE, WED, SUN])
    assert all(moment.weekday() == MON for moment in study.dates("work", "skipped"))
    assert study.dates("daily") == study.expected("daily", [])
    assert {f"{moment:{SURVEY_DATE_FORMAT}} work" for moment in study.dates("work") if moment.weekday() != TUE} == study.job_ids()
    assert study.db_handler.get_participant_overview()[0]["working_days"] == "Tue,Wed,Sun"
    assert "changed the working days from Mon,Tue to Tue,Wed,Sun: moved or added 8 planned survey link(s), skipped 4" in caplog.text
    assert study.user_data[PERSON] == {}
    # an end survey on a fixed day of the study stays
    assert study.dates("end") == [at(row["date"]) for row in before.values() if row["survey"] == "end"]


@pytest.mark.asyncio
async def test_back_to_the_former_days_with_the_same_prompt_ids(study):
    await study.subscribe_person((MON, TUE))
    before = study.prompts()
    await study.change_days(WED)
    await study.write("/workstart")
    await study.write("10:30")   # skipped links do not have the old time when they come back
    await study.change_days(MON, TUE)
    after = {key: row for key, row in study.prompts().items() if row["state"] == "open"}
    assert after.keys() == before.keys()
    assert study.dates("work") == study.expected("work", [MON, TUE], time(10, 30))


@pytest.mark.asyncio
@pytest.mark.parametrize("days", [0, 5])
async def test_counted_days_keep_all_surveys(tmp_path, config_dict, monkeypatch, days):
    study = WorkStudy(tmp_path, config_dict, monkeypatch, surveys=surveys(count=True))
    await study.subscribe_person(range(7))
    study.weeks_ago(days)
    before = {key: row["date"] for key, row in study.prompts().items()}
    await study.change_days(MON, THU)
    after = study.prompts()
    assert after.keys() == before.keys() and not study.dates("work", "skipped")
    tomorrow = datetime.combine(date.today(), time()) + timedelta(days=1)
    work = [moment for moment in study.dates("work") if moment >= tomorrow]
    assert len(work) == 2 * (14 - days) and {moment.weekday() for moment in work} == {MON, THU}
    if not days:
        assert work == study.expected("work", [MON, THU])
    [end] = study.dates("end")
    assert end > max(work) and end.weekday() in (MON, THU)


@pytest.mark.asyncio
async def test_in_the_middle_of_the_study_the_past_stays(study):
    await study.subscribe_person((MON, TUE, WED, THU, FRI, SAT, SUN))
    study.weeks_ago(6)
    sent = study.dates("work", "sent")
    today = [moment for moment in study.dates("work") if moment.date() == date.today()]
    await study.change_days(WED, SAT)
    assert study.dates("work", "sent") == sent
    expected = study.expected("work", [WED, SAT], today=datetime.now() - timedelta(days=6))
    assert study.dates("work") == today + [moment for moment in expected if moment.date() > date.today()]


@pytest.mark.asyncio
async def test_the_study_begins_on_the_day_of_the_subscription_after_a_change_of_the_time_zone(study):
    await study.subscribe_person((MON, TUE))
    day = study.db_handler.get_subscription_day(PERSON)
    await study.write("/timezone")
    await study.press(study.buttons()["No"])
    await study.write(shown(11))
    assert study.db_handler.get_subscription_day(PERSON) == day
    assert day.date() == date.today()


@pytest.mark.asyncio
async def test_change_of_the_start_of_work(study, caplog):
    caplog.set_level(logging.INFO)
    await study.subscribe_person(range(7))
    before = study.prompts()
    await study.write("/workstart")
    assert study.last.text == WORK_QUESTION and list(study.buttons()) == ["Cancel"]
    await study.write("07:15")
    assert study.last.text == "Your new start of work has been saved. It applies from the next time you start work.\n07:15"
    assert study.moved_minutes(before) == {("work", -105), ("daily", 0), ("end", 0)}
    assert study.db_handler.get_participant_overview()[0]["work_start"] == "07:15"
    assert "changed the start of work from 09:00 to 07:15" in caplog.text


@pytest.mark.asyncio
async def test_cancel_and_the_same_days_change_nothing(study):
    await study.subscribe_person((MON, TUE))
    before = study.prompts()
    await study.write("/workingdays")
    await study.press("WORKDAY_5")
    await study.press(study.buttons()["Cancel"])
    assert study.user_data[PERSON] == {}
    await study.write("/workingdays")
    assert "Sat" in study.buttons()   # without a check mark
    await study.press("WORKDAY_done")
    assert study.prompts() == before
    assert study.last.text.startswith("Your new working days have been saved.")


@pytest.mark.asyncio
async def test_at_least_one_day(study):
    await study.subscribe_person((MON,))
    study.telegram.answer_callback_query.reset_mock()
    await study.write("/workingdays")
    await study.tap_days(MON)
    assert study.telegram.answer_callback_query.await_args.kwargs["text"] == "Please choose at least one day."
    assert study.db_handler.get_working_days(PERSON) == [MON]


@pytest.mark.asyncio
async def test_a_question_from_before_a_restart_is_asked_again(study, monkeypatch):
    await study.subscribe_person((MON,))
    await study.write("/workingdays")
    study.app.handlers.clear()
    study.user_data.clear()
    bot.init_handlers(study.app)
    study.telegram.clear()
    monkeypatch.setattr(bot, "BOT_STARTED_AT", datetime.now() + timedelta(seconds=2))
    await study.press("WORKDAY_2")
    assert "✅ Mon" in study.buttons() and "Wed" in study.buttons()
    await study.press(study.buttons()["Cancel"])

    study.telegram.clear()
    monkeypatch.setattr(bot, "BOT_STARTED_AT", datetime.now() - timedelta(minutes=1))
    await study.press("WORKDAY_done")   # only tapped twice
    assert study.telegram.sent == []


@pytest.mark.asyncio
async def test_changes_are_in_the_files_and_in_the_summary(study):
    await study.subscribe_person((MON, TUE))
    await study.change_days(MON)
    await study.write("/workstart")
    await study.write("8:00")
    files = AnalysisExporter(study.db_handler, study.config_handler.config).contents()
    assert [(row["setting"], row["old_value"], row["new_value"]) for row in rows(files[CHANGES_FILE])] == [
        ("working_days", "Mon,Tue", "Mon"), ("work_start", "09:00", "08:00")]


@pytest.mark.parametrize("schedule, commands, warnings", [
    ({"times": ["10:00"]}, ["workingdays"], ["W305", "W307"]),
    (None, ["workingdays", "workstart"], ["W305"]),
])
def test_commands_only_for_what_the_surveys_use(tmp_path, config_dict, monkeypatch, schedule, commands, warnings):
    study = WorkStudy(tmp_path, config_dict, monkeypatch, surveys=surveys(**schedule or {}))
    assert [name for name in bot.available_commands() if name.startswith("work")] == commands
    codes = [warning.code for warning in find_warnings(study.config_handler.config)]
    assert [code for code in codes if code in ("W305", "W306", "W307")] == warnings


@pytest.mark.asyncio
async def test_off_by_default(tmp_path, config_dict, monkeypatch):
    study = WorkStudy(tmp_path, config_dict, monkeypatch, settings={"timeZone": True})
    await study.subscribe_person((MON,))
    for command in ("/workingdays", "/workstart"):
        await study.write(command)
        assert study.last.text == study.config_handler.config.texts.unknown_message
    assert not study.db_handler.query_coming_prompts(PERSON, datetime.now(), DeliveryState.SKIPPED)
