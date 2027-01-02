from datetime import datetime, timedelta
from unittest.mock import AsyncMock, Mock

import pytest

import bot_utils.db_handler as db_module
from conftest import plan_reminder, survey_entry

from bot_utils.bot_enums import DeliveryState, SurveyType
from bot_utils.config import Config
from bot_utils.db_handler import DbHandler
from bot_utils.emergency_start import EmergencyStart


def broadcast(*args):
    pass


def reminder(*args):
    pass


def start_links(*args):
    pass


@pytest.fixture
def db_handler(tmp_path, monkeypatch):
    monkeypatch.setattr(db_module, "DB_FILE", tmp_path / "restart.db")
    return DbHandler()


@pytest.fixture
def answers(monkeypatch):
    """
    Answers typed in the terminal, in order. Records the questions that were asked.
    """
    given = []
    asked = []

    def fake_input(prompt=""):
        asked.append(prompt)
        return given.pop(0)

    monkeypatch.setattr("builtins.input", fake_input)
    return SimpleAnswers(given, asked)


class SimpleAnswers:
    def __init__(self, given, asked):
        self.given = given
        self.asked = asked

    def set(self, *values):
        self.given.extend(values)


def minutes(delta):
    """A future time without seconds, like the dates stored in the database."""
    return (datetime.now() + timedelta(minutes=delta)).replace(second=0, microsecond=0)


@pytest.fixture
def schedule_util(config_dict):
    """
    A mocked schedule util with a config of a daily survey 'daily' and an end survey 'end'
    with an enabled reminder.
    """
    config = Config(**config_dict(surveys={
        "start": [survey_entry("start", "start")],
        "daily": [survey_entry("daily")],
        "end": [survey_entry("end", "end", reminder={"enabled": True, "delayHours": 1, "message": "Done?"})],
    }))
    util = Mock()
    util.skip_excluded.side_effect = lambda prompts, *_: prompts
    util.config = config
    return util


def survey(schedule_util, name):
    return schedule_util.config.surveys.get(name)


def add_survey(db_handler, chat_id, date, survey_type=SurveyType.DAILY, name=None):
    name = name or survey_type.name.lower()
    db_handler.insert_survey_dates(chat_id, survey_type, name, [date], 0)


def add_reminder(db_handler, chat_ids, date, name="end"):
    """Plans the reminder of a link that was already sent; returns the prompt IDs."""
    return plan_reminder(db_handler, chat_ids, date.strftime("%Y-%m-%d-%H:%M"), name)


def test_yes_reschedules_surveys_and_reminders_as_reminders(db_handler, answers, schedule_util):
    end_date, reminder_date = minutes(30), minutes(90)
    add_survey(db_handler, 1, end_date, SurveyType.END)
    add_survey(db_handler, 2, end_date, SurveyType.END)
    prompt_ids = add_reminder(db_handler, [1, 2], reminder_date)
    answers.set("y")

    EmergencyStart(schedule_util, db_handler, broadcast, reminder, start_links)

    schedule_util.add_job.assert_called_once_with(end_date, broadcast, survey(schedule_util, "end"))
    schedule_util.schedule_reminder_at.assert_called_once_with(
        reminder, reminder_date, prompt_ids, survey(schedule_util, "end"))


def test_each_survey_at_the_same_time_is_rescheduled(db_handler, answers, schedule_util):
    date = minutes(30)
    add_survey(db_handler, 1, date, SurveyType.DAILY)
    add_survey(db_handler, 1, date, SurveyType.END)
    add_survey(db_handler, 2, date, SurveyType.END)
    answers.set("y")

    EmergencyStart(schedule_util, db_handler, broadcast, reminder, start_links)

    assert sorted(call.args[2].name for call in schedule_util.add_job.call_args_list) == ["daily", "end"]


def test_reminder_is_never_rescheduled_as_a_survey(db_handler, answers, schedule_util):
    add_reminder(db_handler, [1], minutes(90))
    answers.set("y")

    EmergencyStart(schedule_util, db_handler, broadcast, reminder, start_links)

    schedule_util.add_job.assert_not_called()


def test_only_pending_reminders_still_ask_and_get_rescheduled(db_handler, answers, schedule_util):
    add_reminder(db_handler, [1], minutes(90))
    answers.set("y")

    EmergencyStart(schedule_util, db_handler, broadcast, reminder, start_links)

    assert len(answers.asked) == 1
    schedule_util.schedule_reminder_at.assert_called_once()


def test_past_dates_and_reminders_are_ignored_without_asking(db_handler, answers, schedule_util):
    add_survey(db_handler, 1, minutes(-30))
    add_reminder(db_handler, [1], minutes(-30))

    EmergencyStart(schedule_util, db_handler, broadcast, reminder, start_links)

    assert answers.asked == []
    schedule_util.add_job.assert_not_called()
    schedule_util.schedule_reminder_at.assert_not_called()


def test_dates_that_are_only_a_little_late_are_rescheduled(db_handler, answers, schedule_util):
    late_survey, late_reminder = minutes(-10), minutes(-5)
    add_survey(db_handler, 1, late_survey)
    prompt_ids = add_reminder(db_handler, [1], late_reminder)
    answers.set("y")

    EmergencyStart(schedule_util, db_handler, broadcast, reminder, start_links)

    schedule_util.add_job.assert_called_once_with(late_survey, broadcast, survey(schedule_util, "daily"))
    schedule_util.schedule_reminder_at.assert_called_once_with(
        reminder, late_reminder, prompt_ids, survey(schedule_util, "end"))


def test_dates_that_are_too_late_are_reported_once_as_missed(db_handler, answers, schedule_util, caplog):
    for chat_id in (1, 2):
        add_survey(db_handler, chat_id, minutes(-30))
    add_reminder(db_handler, [1], minutes(-30))

    EmergencyStart(schedule_util, db_handler, broadcast, reminder, start_links)

    [warning] = [r.getMessage() for r in caplog.records if "While the bot was not running" in r.getMessage()]
    assert "link of 'daily' (2)" in warning
    assert "reminder of 'end' (1)" in warning
    assert db_handler.query_survey_dates() == []
    assert db_handler.is_already_subscribed(1)

    caplog.clear()
    EmergencyStart(schedule_util, db_handler, broadcast, reminder, start_links)  # the next restart
    assert caplog.records == []


def test_dates_that_were_already_sent_are_not_rescheduled(db_handler, answers, schedule_util):
    date = minutes(5)  # sent early because of the random time shift
    add_survey(db_handler, 1, date)
    [prompt] = db_handler.query_open_prompts(date.strftime("%Y-%m-%d-%H:%M"), SurveyType.DAILY, "daily")
    db_handler.set_prompt_state([prompt.id], DeliveryState.SENT)

    EmergencyStart(schedule_util, db_handler, broadcast, reminder, start_links)

    assert answers.asked == []
    schedule_util.add_job.assert_not_called()


def test_reminders_are_skipped_when_the_survey_has_no_reminder(db_handler, answers, schedule_util):
    add_survey(db_handler, 1, minutes(30))
    add_reminder(db_handler, [1], minutes(90), name="daily")
    answers.set("y")

    EmergencyStart(schedule_util, db_handler, broadcast, reminder, start_links)

    schedule_util.add_job.assert_called_once()
    schedule_util.schedule_reminder_at.assert_not_called()


def test_dates_of_surveys_that_are_not_in_the_config_are_reported_and_skipped(
        db_handler, answers, schedule_util, caplog):
    renamed, daily = minutes(30), minutes(40)  # once, because the minute can change during the test
    add_survey(db_handler, 1, renamed, name="renamed")
    add_survey(db_handler, 2, renamed, name="renamed")
    add_reminder(db_handler, [1], minutes(90), name="")
    add_survey(db_handler, 1, daily)
    answers.set("y")

    EmergencyStart(schedule_util, db_handler, broadcast, reminder, start_links)

    schedule_util.add_job.assert_called_once_with(daily, broadcast, survey(schedule_util, "daily"))
    schedule_util.schedule_reminder_at.assert_not_called()
    warning = next(record.getMessage() for record in caplog.records if "not in the config" in record.getMessage())
    assert warning.startswith("2 stored survey date(s) or reminder(s) belong to surveys that are not in the config")
    assert "'renamed' (1)" in warning
    assert "from an older version of the bot (1)" in warning


def test_only_unknown_surveys_ask_nothing(db_handler, answers, schedule_util):
    add_survey(db_handler, 1, minutes(30), name="renamed")

    EmergencyStart(schedule_util, db_handler, broadcast, reminder, start_links)

    assert answers.asked == []
    schedule_util.add_job.assert_not_called()


def test_no_then_yes_unsubscribes_everyone_including_reminders(db_handler, answers, schedule_util):
    add_survey(db_handler, 1, minutes(30))
    add_reminder(db_handler, [2], minutes(90))
    answers.set("n", "y")

    EmergencyStart(schedule_util, db_handler, broadcast, reminder, start_links)

    assert len(answers.asked) == 2
    assert not db_handler.is_already_subscribed(1)
    assert not db_handler.is_already_subscribed(2)
    schedule_util.add_job.assert_not_called()


def test_no_then_no_keeps_entries_but_schedules_nothing(db_handler, answers, schedule_util):
    add_survey(db_handler, 1, minutes(30))
    add_reminder(db_handler, [1], minutes(90))
    answers.set("n", "n")

    EmergencyStart(schedule_util, db_handler, broadcast, reminder, start_links)

    assert db_handler.is_already_subscribed(1)
    schedule_util.add_job.assert_not_called()
    schedule_util.schedule_reminder_at.assert_not_called()


def test_invalid_answer_is_asked_again(db_handler, answers, schedule_util):
    add_survey(db_handler, 1, minutes(30))
    answers.set("maybe", "yes")

    EmergencyStart(schedule_util, db_handler, broadcast, reminder, start_links)

    assert len(answers.asked) == 2
    schedule_util.add_job.assert_called_once()


def test_start_links_that_did_not_arrive_are_sent_after_the_restart(db_handler, answers, schedule_util):
    db_handler.add_start_prompts(1, ["start"], 0)
    db_handler.add_start_prompts(2, ["start"], 0)
    answers.set("y")

    EmergencyStart(schedule_util, db_handler, broadcast, reminder, start_links)

    assert [call.args[:3] for call in schedule_util.schedule_retry.call_args_list] == [
        (start_links, 0, [1]), (start_links, 0, [2])]


def test_start_links_that_are_too_late_are_missed(db_handler, answers, schedule_util, monkeypatch, caplog):
    monkeypatch.setattr(db_handler, "_survey_date_now", lambda: minutes(-30).strftime("%Y-%m-%d-%H:%M"))
    db_handler.add_start_prompts(1, ["start"], 0)

    EmergencyStart(schedule_util, db_handler, broadcast, reminder, start_links)

    assert "link of 'start' (1)" in caplog.text
    assert db_handler.query_open_start_prompts() == []
    schedule_util.schedule_retry.assert_not_called()


@pytest.mark.asyncio
async def test_bot_start_passes_the_functions_and_the_language(monkeypatch):
    from types import SimpleNamespace

    import bot

    config = SimpleNamespace(useParticipantNumbers=False, language="de", first_condition=0,
                             surveys=SimpleNamespace(uses_working_days=False, uses_work_start=False))
    monkeypatch.setattr(bot, "config_handler", SimpleNamespace(config=config), raising=False)
    monkeypatch.setattr(bot, "db_handler", Mock(), raising=False)
    monkeypatch.setattr(bot, "schedule_util", Mock(), raising=False)
    monkeypatch.setattr(bot, "scheduler", Mock(), raising=False)
    monkeypatch.setattr(bot, "schedule_notifications", Mock())
    monkeypatch.setattr(bot, "register_commands", AsyncMock())
    dashboard = Mock(return_value=Mock(is_available=Mock(return_value=False)))
    monkeypatch.setattr(bot, "ConsoleDashboard", dashboard)
    emergency_start = Mock()
    monkeypatch.setattr(bot, "EmergencyStart", emergency_start)

    await bot.post_init(Mock())

    args = emergency_start.call_args.args
    assert args[2] is bot.send_notification_broadcast
    assert args[3] is bot.send_survey_reminder
    assert args[4] is bot.send_start_links
    assert dashboard.call_args.kwargs["language"] == "de"


def test_without_a_terminal_open_dates_are_rescheduled_instead_of_crashing(db_handler, monkeypatch, schedule_util):
    add_survey(db_handler, 1, minutes(30))
    add_reminder(db_handler, [1], minutes(90))

    def no_terminal(prompt=""):
        raise EOFError  # what input() does when the bot runs as a background service

    monkeypatch.setattr("builtins.input", no_terminal)

    EmergencyStart(schedule_util, db_handler, broadcast, reminder, start_links)

    schedule_util.add_job.assert_called_once()
    schedule_util.schedule_reminder_at.assert_called_once()
    assert db_handler.is_already_subscribed(1)


def test_database_cleanup_is_never_answered_automatically(db_handler, monkeypatch, schedule_util):
    add_survey(db_handler, 1, minutes(30))
    answers = iter(["n"])

    def answer_then_no_terminal(prompt=""):
        try:
            return next(answers)
        except StopIteration:
            raise EOFError

    monkeypatch.setattr("builtins.input", answer_then_no_terminal)

    EmergencyStart(schedule_util, db_handler, broadcast, reminder, start_links)

    assert db_handler.is_already_subscribed(1)  # nothing deleted without an explicit "y"
