"""
Survey links and reminders still arrive after a short problem: the computer was asleep, the
internet connection was interrupted, Telegram asked to slow down or the bot was restarted.
"""
import asyncio
import logging
import sqlite3
import threading
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, Mock

import pytest
from apscheduler.triggers.date import DateTrigger
from telegram.error import BadRequest, Forbidden, NetworkError, RetryAfter, TimedOut

import bot
import bot_utils.db_handler as db_module
from bot_utils.bot_enums import SurveyType
from bot_utils.db_handler import SURVEY_DATE_FORMAT, DbHandler
from bot_utils.schedule_util import reminder_deadline, survey_deadline
from conftest import plan_reminder
from test_participant_number_flow import END_REMINDER, Study


PARTICIPANTS = [101, 102, 103, 104, 105]


def minutes_ago(count):
    """A stored date; without seconds, so it is up to one minute longer ago than count."""
    return (datetime.now() - timedelta(minutes=count)).strftime(SURVEY_DATE_FORMAT)


def states(study, survey_name="daily", column="state"):
    """{chat id: state} of the prompts of a survey that belong to a running subscription."""
    return {prompt["chat_id"]: prompt[column] for prompt in study.prompts(survey=survey_name) if prompt[column]}


class Outage:
    """
    Lets the fake Telegram connection fail for some or all participants.
    """

    def __init__(self, study):
        self.errors = {}
        self.attempts = []
        original = study.telegram.send_message.side_effect

        async def send(chat_id, text, reply_markup=None):
            self.attempts.append(chat_id)
            error = self.errors.get(chat_id) or self.errors.get("all")
            if error is not None:
                raise error
            return await original(chat_id=chat_id, text=text, reply_markup=reply_markup)

        study.telegram.send_message = AsyncMock(side_effect=send)


def planned_retries(study):
    """The planned attempts: (function, seconds from now, arguments)."""
    return [
        (call.args[0],
         (call.kwargs["trigger"].run_date.replace(tzinfo=None) - datetime.now()).total_seconds(),
         call.kwargs["args"])
        for call in study.schedule_util.scheduler.add_job.call_args_list
        if call.kwargs.get("id", "").endswith("retry")
    ]


@pytest.fixture
def study(tmp_path, config_dict, monkeypatch):
    study = Study(tmp_path, config_dict, monkeypatch, survey_settings={"end": END_REMINDER})
    for chat_id in PARTICIPANTS:
        study.schedule_util.add_new_subscriber(chat_id, 0, bot.send_notification_broadcast)
    study.schedule_util.scheduler.add_job.reset_mock()
    return study


@pytest.fixture
def outage(study):
    return Outage(study)


def add_due_survey(study, date_str, survey_type=SurveyType.DAILY, name="daily", chat_ids=PARTICIPANTS):
    with study.db_handler.create_connection() as connection:
        connection.execute("DELETE FROM prompts")
    for chat_id in chat_ids:
        study.db_handler.insert_survey_dates(
            chat_id, survey_type, name, [datetime.strptime(date_str, SURVEY_DATE_FORMAT)], 0)


# ----------------------------------------------------------------------------
# Late jobs
# ----------------------------------------------------------------------------


def test_the_scheduler_runs_jobs_that_start_late():
    scheduler = bot.init_scheduler()
    ran = threading.Event()
    scheduler.add_job(ran.set, DateTrigger(run_date=datetime.now() - timedelta(minutes=5)))
    scheduler.start()
    try:
        assert ran.wait(timeout=5)
        assert scheduler.get_jobs() == []  # waits until the scheduler is done with the job
    finally:
        scheduler.shutdown(wait=False)


@pytest.mark.asyncio
async def test_a_late_survey_is_sent_within_the_limit(study):
    date = minutes_ago(10)
    add_due_survey(study, date)

    await study.send("daily", date)

    assert [message.chat_id for message in study.telegram.sent] == PARTICIPANTS
    assert set(states(study).values()) == {"sent"}


@pytest.mark.asyncio
async def test_a_survey_that_is_too_late_is_marked_as_missed(study, caplog):
    date = minutes_ago(17)
    add_due_survey(study, date)

    await study.send("daily", date)

    assert study.telegram.sent == []
    assert planned_retries(study) == []
    assert set(states(study).values()) == {"missed"}
    assert "was not sent to 5 participant(s)" in caplog.text


@pytest.mark.asyncio
async def test_the_limit_can_be_changed(study):
    study.config_handler.config.maxSendDelayMinutes = 60
    date = minutes_ago(50)
    add_due_survey(study, date)

    await study.send("daily", date)

    assert len(study.telegram.sent) == 5


def test_the_limit_starts_after_the_random_time_shift(study):
    date = datetime(2027, 3, 1, 10, 0)
    config = study.config_handler.config
    survey = config.surveys.get("daily")

    assert survey_deadline(date, survey, config) == datetime(2027, 3, 1, 10, 15)
    survey.schedule.randomTimeShiftMinutes = 10
    assert survey_deadline(date, survey, config) == datetime(2027, 3, 1, 10, 25)
    assert reminder_deadline(date, config) == datetime(2027, 3, 1, 10, 16)


# ----------------------------------------------------------------------------
# Network problems
# ----------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_only_participants_who_were_not_reached_are_tried_again(study, outage):
    outage.errors = {102: TimedOut(), 104: NetworkError("offline")}
    await study.send_daily()

    assert [message.chat_id for message in study.telegram.sent] == [101, 103, 105]
    [(function, seconds, args)] = planned_retries(study)
    assert function is bot.send_notification_broadcast
    assert 25 < seconds <= bot.SEND_RETRY_SECONDS

    outage.errors = {}
    study.telegram.clear()
    await bot.send_notification_broadcast_async(*args)

    assert [message.chat_id for message in study.telegram.sent] == [102, 104]
    assert set(states(study).values()) == {"sent"}
    assert len(planned_retries(study)) == 1


@pytest.mark.asyncio
async def test_a_round_stops_early_while_the_connection_is_down(study, outage):
    outage.errors = {"all": NetworkError("offline")}

    await study.send_daily()

    assert outage.attempts == PARTICIPANTS[:bot.NETWORK_ERRORS_BEFORE_PAUSE]
    assert set(states(study).values()) == {"open"}
    assert len(planned_retries(study)) == 1


@pytest.mark.asyncio
async def test_a_delay_is_reported_once_and_a_link_only_after_it_was_sent(study, outage, monkeypatch, caplog):
    monkeypatch.setattr(bot, "delayed_dates", set())
    caplog.set_level(logging.INFO)
    date = minutes_ago(1)
    add_due_survey(study, date)
    outage.errors = {"all": NetworkError("offline")}

    await study.send("daily", date)
    [(_, _, args)] = planned_retries(study)
    await bot.send_notification_broadcast_async(*args)
    await bot.send_notification_broadcast_async(*args)

    assert "Sent daily survey" not in caplog.text
    [delayed] = [record for record in caplog.records if record.levelno >= logging.WARNING]
    assert delayed.getMessage().startswith(
        f"The daily survey 'daily' planned for {date} could not be sent to 5 of 5 participant(s) yet "
        "(NetworkError: offline). The bot keeps trying until ")

    caplog.clear()
    outage.errors = {}
    await bot.send_notification_broadcast_async(*args)
    assert [record.getMessage() for record in caplog.records if record.getMessage().startswith("Sent")] == [
        f"Sent daily survey 'daily' to {chat_id}" for chat_id in PARTICIPANTS]


@pytest.mark.asyncio
async def test_no_further_attempt_after_the_limit(study, outage, monkeypatch):
    date = minutes_ago(10)
    add_due_survey(study, date)
    outage.errors = {"all": NetworkError("offline")}
    monkeypatch.setattr(bot, "SEND_RETRY_SECONDS", 600)  # the next attempt would be too late

    await study.send("daily", date)

    assert outage.attempts  # it was still allowed to try
    assert planned_retries(study) == []
    assert set(states(study).values()) == {"missed"}


@pytest.mark.asyncio
async def test_telegrams_rate_limit_is_respected(study, outage):
    outage.errors = {103: RetryAfter(120)}

    await study.send_daily()

    assert outage.attempts == [101, 102, 103]
    [(_, seconds, _)] = planned_retries(study)
    assert 115 < seconds <= 121


@pytest.mark.parametrize("error", [Forbidden("bot was blocked by the user"), BadRequest("Chat not found")])
@pytest.mark.asyncio
async def test_refused_messages_are_not_tried_again(study, outage, error):
    outage.errors = {102: error}

    await study.send_daily()

    assert [message.chat_id for message in study.telegram.sent] == [101, 103, 104, 105]
    assert planned_retries(study) == []
    assert states(study)[102] == "failed"


@pytest.mark.asyncio
async def test_unsubscribed_participants_are_left_out_of_the_next_attempt(study, outage):
    outage.errors = {102: TimedOut(), 104: TimedOut()}
    await study.send_daily()
    [(_, _, args)] = planned_retries(study)
    study.db_handler.unsubscribe(102)

    outage.errors = {}
    study.telegram.clear()
    await bot.send_notification_broadcast_async(*args)

    assert [message.chat_id for message in study.telegram.sent] == [104]


@pytest.mark.asyncio
async def test_a_link_that_arrived_is_not_sent_again_when_it_cannot_be_remembered(study, monkeypatch):
    monkeypatch.setattr(study.db_handler, "insert_message_id", Mock(side_effect=sqlite3.OperationalError("locked")))

    await study.send_daily()

    assert planned_retries(study) == []
    assert set(states(study).values()) == {"sent"}


@pytest.mark.asyncio
async def test_reminders_are_only_planned_for_participants_who_got_the_link(study, outage):
    outage.errors = {101: Forbidden("blocked"), 102: TimedOut()}

    await study.send_end()

    [prompt_ids] = study.reminders().values()
    assert study.chat_ids(prompt_ids) == [103, 104, 105]


@pytest.mark.asyncio
async def test_reminders_are_tried_again_as_well(study, outage):
    date = minutes_ago(1)
    prompt_ids = plan_reminder(study.db_handler, [101, 102], date)
    outage.errors = {102: TimedOut()}

    await bot.send_survey_reminder_async(prompt_ids, date, "end")
    [(function, _, args)] = planned_retries(study)
    assert function is bot.send_survey_reminder

    outage.errors = {}
    study.telegram.clear()
    await bot.send_survey_reminder_async(*args)

    assert [message.chat_id for message in study.telegram.sent] == [102]
    assert states(study, "end", "reminder_state") == {101: "sent", 102: "sent"}


@pytest.mark.asyncio
async def test_everyone_gets_the_link_once_after_an_outage_with_the_real_scheduler(study, outage, monkeypatch):
    date = minutes_ago(2)
    add_due_survey(study, date)
    outage.errors = {"all": NetworkError("offline")}
    scheduler = bot.init_scheduler()
    study.schedule_util.scheduler = scheduler
    monkeypatch.setattr(bot, "scheduler", scheduler)
    monkeypatch.setattr(bot, "application_loop", asyncio.get_running_loop())
    monkeypatch.setattr(bot, "SEND_RETRY_SECONDS", 0.2)

    async def wait_until(condition):
        for _ in range(500):  # at most 10 seconds
            if condition():
                return
            await asyncio.sleep(0.02)
        pytest.fail("timeout")

    study.schedule_util.add_job(
        datetime.strptime(date, SURVEY_DATE_FORMAT), bot.send_notification_broadcast,
        study.config_handler.config.surveys.get("daily"))
    scheduler.start()
    try:
        await wait_until(lambda: len(outage.attempts) >= 2 * bot.NETWORK_ERRORS_BEFORE_PAUSE)  # two failed rounds
        assert study.telegram.sent == []
        outage.errors = {}
        await wait_until(lambda: set(states(study).values()) == {"sent"})
        await asyncio.sleep(0.5)  # no further attempt
    finally:
        scheduler.shutdown(wait=False)

    assert [message.chat_id for message in study.telegram.sent] == PARTICIPANTS
    assert scheduler.get_jobs() == []


# ----------------------------------------------------------------------------
# Nothing is sent twice or by mistake
# ----------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_second_run_of_the_same_date_sends_nothing(study):
    await study.send_daily()
    study.telegram.clear()

    await study.send_daily()

    assert study.telegram.sent == []


@pytest.mark.asyncio
async def test_no_reminder_after_unsubscribing(study):
    await study.send_end()
    [((date, survey_name), prompt_ids)] = study.reminders().items()
    assert study.chat_ids(prompt_ids) == PARTICIPANTS
    await bot.unsubscribe(study.update(102, "/unsubscribe"), study.context())
    study.telegram.clear()

    # the job still has all prompts from when the reminder was planned
    await bot.send_survey_reminder_async(prompt_ids, date, survey_name)

    assert [message.chat_id for message in study.telegram.sent] == [101, 103, 104, 105]


@pytest.mark.asyncio
async def test_no_old_reminder_after_subscribing_again(study):
    await study.send_end()
    [((date, survey_name), prompt_ids)] = study.reminders().items()
    await bot.unsubscribe(study.update(102, "/unsubscribe"), study.context())
    await study.subscribe(102)
    study.telegram.clear()

    await bot.send_survey_reminder_async(prompt_ids, date, survey_name)

    assert study.telegram.sent and 102 not in [message.chat_id for message in study.telegram.sent]


@pytest.mark.asyncio
async def test_unsubscribed_participants_get_no_further_attempt_of_a_reminder(study, outage):
    date = minutes_ago(1)
    prompt_ids = plan_reminder(study.db_handler, [101, 102], date)
    outage.errors = {"all": NetworkError("offline")}
    await bot.send_survey_reminder_async(prompt_ids, date, "end")
    [(_, _, args)] = planned_retries(study)
    study.db_handler.unsubscribe(101)

    outage.errors = {}
    await bot.send_survey_reminder_async(*args)

    assert [message.chat_id for message in study.telegram.sent] == [102]


@pytest.mark.asyncio
async def test_dates_before_the_subscription_are_never_sent(study):
    over = datetime.now().replace(second=0, microsecond=0) - timedelta(minutes=2)
    survey = study.config_handler.config.surveys.get("daily")
    survey.schedule.dates = [over.replace(hour=0, minute=0)]
    survey.schedule.times = [over.time()]
    study.schedule_util.scheduler.get_job.return_value = None

    study.schedule_util.add_new_subscriber(201, 0, bot.send_notification_broadcast)

    planned = [call.kwargs["args"][0] for call in study.schedule_util.scheduler.add_job.call_args_list]
    assert planned == ["end"]
    await study.send("daily", over.strftime(SURVEY_DATE_FORMAT))  # e.g. another participant's late survey
    assert study.telegram.urls_for(201) == []
    assert states(study)[201] == "skipped"
    assert study.db_handler.is_already_subscribed(201)


def test_past_dates_of_an_older_database_are_not_sent_again(tmp_path, monkeypatch):
    db_file = tmp_path / "old.db"
    past = minutes_ago(3)
    with sqlite3.connect(db_file) as connection:
        connection.execute(
            "CREATE TABLE subscribers (chat_id INTEGER NOT NULL, date TEXT NOT NULL, type TEXT NOT NULL, "
            "survey TEXT NOT NULL, condition INTEGER NOT NULL, PRIMARY KEY (chat_id, date, type, survey))"
        )
        connection.executemany("INSERT INTO subscribers VALUES (1, ?, 'DAILY', 'daily', 0)",
                               [(past,), ("2099-01-01-09:00",)])
    monkeypatch.setattr(db_module, "DB_FILE", db_file)

    for _ in range(2):  # the second start must not migrate again
        db_handler = DbHandler()
        assert db_handler.query_survey_dates() == [(datetime(2099, 1, 1, 9, 0), "daily")]
        assert db_handler.is_already_subscribed(1)
