"""
End-to-end tests for deleting survey links: the deletion times are stored in the database,
so links are also deleted after a restart or crash, within Telegram's 48-hour limit.

The real bot handlers run against a real config file and database (see Study); only Telegram
and the clock are replaced.
"""
import logging
from datetime import datetime, timedelta
from unittest.mock import Mock

import pytest
from telegram.error import BadRequest, Forbidden, TimedOut

import bot
from bot_utils.bot_enums import SurveyType
from bot_utils.db_handler import DbHandler
from test_participant_number_flow import Study


LINK_DELETION = {
    "start": {},
    "daily": {"deleteDelayMinutes": 60},
    "end": {"deleteDelayMinutes": 30},
}


class Clock:
    """
    Replaces datetime in bot.py, so tests can move time forward.
    """

    def __init__(self, monkeypatch):
        self.offset = timedelta()
        clock = self

        class FrozenDatetime(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime.now(tz) + clock.offset

        monkeypatch.setattr(bot, "datetime", FrozenDatetime)

    def advance(self, **kwargs):
        self.offset += timedelta(**kwargs)


def make_study(tmp_path, config_dict, monkeypatch, start=None, daily=None, end=None, survey_settings=None,
               **overrides):
    """
    A study (see Study) whose daily links are deleted 60 minutes and end links 30 minutes after
    sending. start, daily and end replace the 'linkDeletion' settings of that survey;
    survey_settings adds other settings to the surveys.
    """
    given = {"start": start, "daily": daily, "end": end}
    settings = {
        section: dict((survey_settings or {}).get(section, {}),
                      linkDeletion=given[section] if given[section] is not None else deletion)
        for section, deletion in LINK_DELETION.items()
    }
    return Study(tmp_path, config_dict, monkeypatch, survey_settings=settings, **overrides)


def deleted(study):
    return [(call.kwargs["chat_id"], call.kwargs["message_id"]) for call in study.telegram.delete_message.call_args_list]


def sent_link_ids(study, chat_id):
    """Message ids of the messages with a link, in sending order (message ids count from 1)."""
    return [index + 1 for index, message in enumerate(study.telegram.sent) if message.chat_id == chat_id and message.url]


async def restart(study, monkeypatch):
    """Simulate a crash: new database handler, nothing kept in memory."""
    monkeypatch.setattr(bot, "db_handler", DbHandler())
    study.db_handler = bot.db_handler


@pytest.fixture
def clock(monkeypatch):
    return Clock(monkeypatch)


@pytest.mark.asyncio
async def test_daily_link_is_deleted_after_its_delay_even_after_a_crash(tmp_path, config_dict, monkeypatch, clock):
    study = make_study(tmp_path, config_dict, monkeypatch)
    await study.subscribe(101)
    await study.send_daily()
    daily_link = sent_link_ids(study, 101)[-1]

    await restart(study, monkeypatch)
    clock.advance(minutes=59)
    await bot.delete_due_messages_async()
    assert deleted(study) == []

    clock.advance(minutes=2)
    await bot.delete_due_messages_async()
    assert deleted(study) == [(101, daily_link)]

    # deleted once only
    await bot.delete_due_messages_async()
    assert deleted(study) == [(101, daily_link)]


@pytest.mark.asyncio
async def test_links_that_became_due_while_the_bot_was_down_are_deleted_at_startup(
    tmp_path, config_dict, monkeypatch, clock
):
    study = make_study(tmp_path, config_dict, monkeypatch)
    await study.subscribe(101)
    await study.send_daily()
    await study.send_end()
    daily_link, end_link = sent_link_ids(study, 101)[1:]

    await restart(study, monkeypatch)
    clock.advance(hours=5)  # bot was down for 5 hours
    await bot.delete_due_messages_async()

    assert sorted(deleted(study)) == sorted([(101, daily_link), (101, end_link)])


def deletions_in_log(caplog):
    return [record.getMessage() for record in caplog.records if "from the chat" in record.getMessage()]


@pytest.mark.asyncio
async def test_log_shows_deleted_links_but_no_people(tmp_path, config_dict, monkeypatch, clock, caplog):
    study = make_study(tmp_path, config_dict, monkeypatch, daily={"deleteAtNewLink": True})
    for chat_id in (101, 102):
        await study.subscribe(chat_id)
    await study.send_daily()
    await study.send_end()
    caplog.set_level(logging.INFO)

    await bot.delete_due_messages_async()
    assert deletions_in_log(caplog) == []  # nothing was due

    await bot.send_survey(study.update(101, "/survey"), study.context())  # replaces the daily link
    assert deletions_in_log(caplog) == ["Deleted 1 survey link(s) from the chat: 'daily' (1)"]

    clock.advance(minutes=31)
    await bot.delete_due_messages_async()
    assert deletions_in_log(caplog)[1:] == ["Deleted 2 survey link(s) from the chat: 'end' (2)"]


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [TimedOut(), BadRequest("Message to delete not found"), Forbidden("blocked")])
async def test_log_does_not_show_links_that_were_not_deleted(
    tmp_path, config_dict, monkeypatch, clock, caplog, error
):
    study = make_study(tmp_path, config_dict, monkeypatch)
    await study.subscribe(101)
    await study.send_daily()
    study.telegram.delete_message.side_effect = error
    clock.advance(minutes=61)
    caplog.set_level(logging.INFO)

    await bot.delete_due_messages_async()

    assert deletions_in_log(caplog) == []


@pytest.mark.asyncio
async def test_links_older_than_48_hours_are_not_deleted_but_reported(
    tmp_path, config_dict, monkeypatch, clock, caplog
):
    study = make_study(tmp_path, config_dict, monkeypatch)
    for chat_id in (101, 102):
        await study.subscribe(chat_id)
    await study.send_daily()

    await restart(study, monkeypatch)
    clock.advance(hours=49)
    caplog.set_level(logging.WARNING)
    await bot.delete_due_messages_async()

    assert deleted(study) == []
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert warnings[0].startswith("2 message(s) could not be deleted because they were sent more than 48 hours ago")
    # not reported again at the next check
    caplog.clear()
    await bot.delete_due_messages_async()
    assert caplog.records == []


@pytest.mark.asyncio
async def test_network_error_keeps_the_deletion_for_the_next_check(tmp_path, config_dict, monkeypatch, clock):
    study = make_study(tmp_path, config_dict, monkeypatch)
    await study.subscribe(101)
    await study.send_daily()
    daily_link = sent_link_ids(study, 101)[-1]
    clock.advance(minutes=61)

    study.telegram.delete_message.side_effect = [TimedOut(), None]
    await bot.delete_due_messages_async()
    await bot.delete_due_messages_async()

    assert deleted(study) == [(101, daily_link), (101, daily_link)]
    study.telegram.delete_message.side_effect = None
    await bot.delete_due_messages_async()
    assert len(deleted(study)) == 2  # succeeded on the second try, nothing left


@pytest.mark.parametrize("error", [BadRequest("Message to delete not found"), Forbidden("bot was blocked by the user")])
@pytest.mark.asyncio
async def test_messages_that_are_gone_or_blocked_are_not_retried(tmp_path, config_dict, monkeypatch, clock, error):
    study = make_study(tmp_path, config_dict, monkeypatch)
    await study.subscribe(101)
    await study.send_daily()
    clock.advance(minutes=61)

    study.telegram.delete_message.side_effect = error
    await bot.delete_due_messages_async()
    await bot.delete_due_messages_async()

    assert len(deleted(study)) == 1


@pytest.mark.asyncio
async def test_old_entry_without_send_time_that_telegram_refuses_is_reported(
    tmp_path, config_dict, monkeypatch, clock, caplog
):
    study = make_study(tmp_path, config_dict, monkeypatch)
    with study.db_handler.create_connection() as connection:  # entry from an older version
        connection.execute("INSERT INTO messages (chat_id, message_id, type, delete_at) "
                           "VALUES (5, 50, 'SUBSCRIBE', '2000-01-01 00:00:00')")
    study.telegram.delete_message.side_effect = BadRequest("Message can't be deleted for everyone")
    caplog.set_level(logging.WARNING)

    await bot.delete_due_messages_async()

    assert deleted(study) == [(5, 50)]
    assert any("1 message(s) could not be deleted" in r.getMessage() for r in caplog.records)


@pytest.mark.asyncio
async def test_start_link_is_deleted_by_timer_or_at_the_deadline_whichever_comes_first(
    tmp_path, config_dict, monkeypatch, clock
):
    study = make_study(
        tmp_path, config_dict, monkeypatch,
        start={"deleteDelayMinutes": 240, "deleteAtSubscriptionDeadline": True},
    )
    # the deadline of the study fixture is one day ahead, so the 4-hour timer comes first
    await study.subscribe(101)
    start_link = sent_link_ids(study, 101)[0]

    await restart(study, monkeypatch)
    clock.advance(hours=3, minutes=59)
    await bot.delete_due_messages_async()
    assert deleted(study) == []
    clock.advance(minutes=2)
    await bot.delete_due_messages_async()
    assert deleted(study) == [(101, start_link)]


@pytest.mark.asyncio
async def test_start_link_and_questions_are_deleted_at_the_deadline_after_downtime(
    tmp_path, config_dict, monkeypatch, clock
):
    wakeup_schedule = {"useDayCalculation": True, "surveyDays": [1], "useTimeCalculation": True,
                       "delayMinutesAfterWakeup": 1}
    study = make_study(tmp_path, config_dict, monkeypatch, start={"deleteAtSubscriptionDeadline": True},
                       survey_settings={"daily": {"schedule": wakeup_schedule}})
    context = study.context()
    await bot.subscribe(study.update(101), context)  # asks for the wake-up time
    question = len(study.telegram.sent)
    await bot.subscribe_wakeup_time(study.update(101, "07:00", message_id=900), context)
    start_link = len(study.telegram.sent)

    await restart(study, monkeypatch)
    deadline = study.config_handler.config.subscription_deadline
    clock.advance(seconds=(deadline - datetime.now()).total_seconds() + 3600)  # deadline passed while down
    await bot.delete_due_messages_async()

    # the answer "07:00" (message 900) is deleted with the question
    assert sorted(deleted(study)) == [(101, question), (101, start_link), (101, 900)]


WAKEUP_SCHEDULE = {"useDayCalculation": True, "surveyDays": [1], "useTimeCalculation": True,
                   "delayMinutesAfterWakeup": 1}


@pytest.mark.asyncio
async def test_setup_questions_and_all_answers_are_deleted_right_after_subscribing(
    tmp_path, config_dict, monkeypatch, clock, caplog
):
    caplog.set_level(logging.INFO)
    study = make_study(tmp_path, config_dict, monkeypatch, deleteSubscriptionSetupMessages=True,
                       survey_settings={"daily": {"schedule": WAKEUP_SCHEDULE}})
    context = study.context()
    await bot.subscribe(study.update(101), context)
    await bot.subscribe_wakeup_time_fallback(study.update(101, "seven", message_id=900), context)
    questions = [(101, message_id) for message_id in range(1, len(study.telegram.sent) + 1)]
    assert deleted(study) == []

    await bot.subscribe_wakeup_time(study.update(101, "07:00", message_id=901), context)

    assert sorted(deleted(study)) == [*questions, (101, 900), (101, 901)]
    assert len(sent_link_ids(study, 101)) == 1  # the start link stays
    assert deletions_in_log(caplog) == []  # questions are no links


@pytest.mark.asyncio
async def test_setup_messages_of_every_question_are_deleted_after_the_last_answer(
    tmp_path, config_dict, monkeypatch, clock
):
    study = make_study(tmp_path, config_dict, monkeypatch, deleteSubscriptionSetupMessages=True,
                       survey_settings={"daily": {"schedule": WAKEUP_SCHEDULE}}, useTimeZoneCalculation=True)
    context = study.context()
    await bot.subscribe(study.update(101), context)
    await bot.subscribe_timezone(study.update(101, datetime.now().strftime("%Y.%m.%d-%H:%M"), 900), context)
    assert deleted(study) == []  # the question for the wake-up time is still open

    await bot.subscribe_wakeup_time(study.update(101, "07:00", message_id=901), context)

    assert sorted(deleted(study)) == [(101, 1), (101, 2), (101, 900), (101, 901)]


@pytest.mark.asyncio
async def test_time_zone_question_and_answer_are_deleted_when_it_is_the_only_question(
    tmp_path, config_dict, monkeypatch, clock
):
    study = make_study(tmp_path, config_dict, monkeypatch, deleteSubscriptionSetupMessages=True,
                       useTimeZoneCalculation=True)
    context = study.context()
    await bot.subscribe(study.update(101), context)
    await bot.subscribe_timezone(study.update(101, datetime.now().strftime("%Y.%m.%d-%H:%M"), 900), context)

    assert sorted(deleted(study)) == [(101, 1), (101, 900)]
    assert len(sent_link_ids(study, 101)) == 1


@pytest.mark.asyncio
async def test_new_link_only_deletes_previous_links_of_its_own_survey(tmp_path, config_dict, monkeypatch, clock):
    study = make_study(tmp_path, config_dict, monkeypatch, daily={}, end={"deleteAtNewLink": True})
    await study.subscribe(101)
    await bot.send_survey(study.update(101, "/survey"), study.context())  # an earlier daily link
    await study.send_daily()

    assert deleted(study) == []  # daily links are not deleted: only end links are set to "at new link"

    await study.send_end()
    first_end = sent_link_ids(study, 101)[-1]
    await study.send("end", study.end_date + "-19:00")  # nobody is scheduled then
    assert deleted(study) == []
    study.db_handler.insert_survey_dates(101, SurveyType.END, "end", [datetime.strptime(
        study.end_date + "-20:00", "%Y-%m-%d-%H:%M")], 0)
    await study.send("end", study.end_date + "-20:00")
    assert deleted(study) == [(101, first_end)]


@pytest.mark.asyncio
async def test_rejection_notice_is_deleted_after_a_minute_also_after_a_restart(
    tmp_path, config_dict, monkeypatch, clock
):
    study = make_study(tmp_path, config_dict, monkeypatch)
    await study.subscribe(101)
    await study.subscribe(101)  # "already subscribed"
    notice = len(study.telegram.sent)

    await restart(study, monkeypatch)
    clock.advance(minutes=2)
    await bot.delete_due_messages_async()

    assert deleted(study) == [(101, notice)]


@pytest.mark.asyncio
async def test_planned_deletion_still_happens_after_unsubscribing(tmp_path, config_dict, monkeypatch, clock):
    study = make_study(tmp_path, config_dict, monkeypatch)
    await study.subscribe(101)
    await study.send_daily()
    daily_link = sent_link_ids(study, 101)[-1]
    await bot.unsubscribe(study.update(101, "/unsubscribe"), study.context())

    clock.advance(minutes=61)
    await bot.delete_due_messages_async()

    assert deleted(study) == [(101, daily_link)]


@pytest.mark.asyncio
async def test_reminder_answer_works_when_the_question_can_no_longer_be_deleted(
    tmp_path, config_dict, monkeypatch, clock
):
    reminder = {"reminder": {"enabled": True, "delayHours": 1, "message": "Done?"}}
    study = make_study(tmp_path, config_dict, monkeypatch, survey_settings={"end": reminder})
    await study.subscribe(101)
    await study.send_end()
    [[prompt_id]] = study.reminders().values()
    study.telegram.clear()
    study.telegram.delete_message.side_effect = BadRequest("Message can't be deleted for everyone")

    await study.answer_reminder(101, prompt_id, message_id=77)

    assert len(study.telegram.urls_for(101)) == 1  # the end link was still sent


def test_startup_schedules_the_regular_check_and_plans_old_question_deletions(
    tmp_path, config_dict, monkeypatch, clock
):
    study = make_study(tmp_path, config_dict, monkeypatch, start={"deleteAtSubscriptionDeadline": True})
    study.db_handler.insert_message_id(5, 50, SurveyType.SUBSCRIBE)  # remembered by an older version
    scheduler = Mock()
    monkeypatch.setattr(bot, "scheduler", scheduler)

    bot.schedule_notifications()

    job = scheduler.add_job.call_args
    assert job.args[0] is bot.delete_due_messages
    assert job.kwargs["seconds"] == bot.DELETION_CHECK_SECONDS
    assert job.kwargs["next_run_time"] <= bot.datetime.now()  # first check right at startup
    deadline = study.config_handler.config.subscription_deadline
    assert study.db_handler.get_due_message_deletions(deadline) == [(5, 50, study.db_handler.get_tracked_messages(
        [5], SurveyType.SUBSCRIBE)[0][2])]


@pytest.mark.parametrize("settings, expected", [
    ({"daily": {"deleteDelayMinutes": 2880}}, "Survey 'daily' in 'surveys.daily'"),
    ({"end": {"deleteDelayMinutes": 5000}}, "Survey 'end' in 'surveys.end'"),
    ({"start": {"deleteDelayMinutes": 3000}}, "Survey 'start' in 'surveys.start'"),
])
def test_startup_warns_about_delays_beyond_telegrams_limit(
    tmp_path, config_dict, monkeypatch, caplog, settings, expected
):
    make_study(tmp_path, config_dict, monkeypatch, **settings)
    monkeypatch.setattr(bot, "scheduler", Mock())
    caplog.set_level(logging.WARNING)

    bot.schedule_notifications()

    assert any(expected in r.getMessage() for r in caplog.records)


def test_startup_warns_when_the_deadline_is_more_than_48_hours_away(tmp_path, config_dict, monkeypatch, caplog):
    study = make_study(tmp_path, config_dict, monkeypatch, start={"deleteAtSubscriptionDeadline": True})
    monkeypatch.setattr(study.config_handler.config, "subscription_deadline", datetime.now() + timedelta(days=5))
    monkeypatch.setattr(bot, "scheduler", Mock())
    caplog.set_level(logging.WARNING)

    bot.schedule_notifications()

    assert any("more than 48 hours before the subscription deadline" in r.getMessage() for r in caplog.records)


def test_no_warnings_for_settings_within_the_limit(tmp_path, config_dict, monkeypatch, caplog):
    make_study(tmp_path, config_dict, monkeypatch)
    monkeypatch.setattr(bot, "scheduler", Mock())
    caplog.set_level(logging.WARNING)

    bot.schedule_notifications()

    assert [r for r in caplog.records if r.levelno >= logging.WARNING] == []
