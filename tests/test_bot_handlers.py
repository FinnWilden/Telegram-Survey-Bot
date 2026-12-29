import sqlite3
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from telegram.error import BadRequest
from telegram.ext import ConversationHandler

import bot
from conftest import survey_entry
from bot_utils.bot_enums import SurveyType
from bot_utils.config import Config
from bot_utils.prompts import REQUEST, Prompt
from bot_utils.time_util import TimeUtil


def test_default_config_path_for_frozen_app_is_next_to_executable(monkeypatch, tmp_path):
    executable = tmp_path / "Survey-Bot.exe"
    monkeypatch.setattr(bot.sys, "argv", [str(executable)])
    monkeypatch.setattr(bot.sys, "executable", str(executable))
    monkeypatch.setattr(bot.sys, "frozen", True, raising=False)

    assert bot._get_config_path() == tmp_path / "config" / "config.yml"


def test_config_path_argument_takes_precedence_for_frozen_app(monkeypatch, tmp_path):
    executable = tmp_path / "Survey-Bot.exe"
    supplied_config = tmp_path / "study.yml"
    monkeypatch.setattr(bot.sys, "argv", [str(executable), str(supplied_config)])
    monkeypatch.setattr(bot.sys, "executable", str(executable))
    monkeypatch.setattr(bot.sys, "frozen", True, raising=False)

    assert bot._get_config_path() == supplied_config


@pytest.fixture
def mock_message():
    return SimpleNamespace(message_id=999)


@pytest.fixture
def context(mock_message):
    context = SimpleNamespace()
    context.bot = SimpleNamespace()
    context.bot.send_message = AsyncMock(return_value=mock_message)
    context.bot.delete_message = AsyncMock()
    context.user_data = {}
    return context


@pytest.fixture
def update():
    message = SimpleNamespace(text="06:30", message_id=555)
    return SimpleNamespace(
        effective_chat=SimpleNamespace(id=123), effective_message=message, message=message, callback_query=None)


def handler_config(config_dict, **overrides):
    """The test config, open for subscriptions right now."""
    now = datetime.now()
    data = config_dict(
        subscription_start_date=(now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M"),
        subscription_deadline=(now + timedelta(days=1)).strftime("%Y-%m-%d %H:%M"),
        help={"helpEnabled": True, "help_text": "Help", "surveyCommandHelp": " Survey help"},
    )
    data.update(overrides)
    return Config(**data)


WAKEUP_SURVEYS = {
    "start": [survey_entry("start", "start")],
    "daily": [survey_entry("daily", schedule={
        "useDayCalculation": True, "surveyDays": [1], "useTimeCalculation": True, "delayMinutesAfterWakeup": 30,
    })],
}


@pytest.fixture
def mock_config_handler(config_dict):
    handler = Mock()
    handler.config = handler_config(config_dict)
    handler.get_condition.return_value = 1
    handler.get_condition_count.return_value = 3
    handler.get_url.side_effect = lambda survey, condition, number=None, prompt_id=None, within=None, probability=None: (
        f"https://example.com/{survey.name}")
    return handler


def shown_url(call):
    """The url of the button of a sent message."""
    [[button]] = call.kwargs["reply_markup"].inline_keyboard
    return button.url


def prompt_of(chat_id, survey, kind="DAILY", condition=1, prompt_id=10000001):
    return Prompt(prompt_id, chat_id, kind, survey, condition, datetime.now().strftime("%Y-%m-%d-%H:%M"))


@pytest.fixture
def asks_wakeup_time(mock_config_handler, config_dict):
    """A config whose daily survey is sent relative to the wake-up time."""
    mock_config_handler.config = handler_config(config_dict, surveys=WAKEUP_SURVEYS)


@pytest.fixture
def mock_db_handler():
    db = Mock()
    db.remove_tracked_message.return_value = None   # the questions of reminders are not remembered
    db.is_already_subscribed.return_value = False
    db.is_blocked.return_value = False
    db.get_condition.return_value = 1
    db.add_start_prompts.side_effect = lambda chat_id, names, condition: [
        prompt_of(chat_id, name, "START", condition, 10000001 + index) for index, name in enumerate(names)]
    db.add_requested_prompt.side_effect = lambda chat_id, name, condition: prompt_of(chat_id, name, REQUEST, condition)
    db.get_tracked_messages.return_value = []
    return db


@pytest.fixture
def mock_schedule_util():
    scheduler = Mock()
    return scheduler


@pytest.fixture(autouse=True)
def patch_bot_globals(monkeypatch, mock_config_handler, mock_db_handler, mock_schedule_util):
    monkeypatch.setattr(bot, "config_handler", mock_config_handler, raising=False)
    monkeypatch.setattr(bot, "db_handler", mock_db_handler, raising=False)
    monkeypatch.setattr(bot, "schedule_util", mock_schedule_util, raising=False)


@pytest.mark.asyncio
async def test_start_sends_welcome_message(update, context):
    await bot.start(update, context)

    context.bot.send_message.assert_called_once_with(
        chat_id=123,
        text="Welcome",
    )


@pytest.mark.asyncio
async def test_unsubscribe_ends_the_subscription_and_sends_message(update, context, mock_db_handler):
    await bot.unsubscribe(update, context)

    mock_db_handler.unsubscribe.assert_called_once_with(123)
    context.bot.send_message.assert_called_once_with(
        chat_id=123,
        text="Unsubscribed",
    )


@pytest.mark.asyncio
async def test_send_help_sends_help_text(update, context):
    await bot.send_help(update, context)

    context.bot.send_message.assert_called_once_with(
        chat_id=123,
        text="Help Survey help",
    )


@pytest.mark.asyncio
async def test_send_survey_sends_daily_link(update, context, mock_db_handler):
    await bot.send_survey(update, context)

    mock_db_handler.get_condition.assert_called_once_with(123)
    [call] = context.bot.send_message.call_args_list
    assert (call.kwargs["chat_id"], call.kwargs["text"]) == (123, "Survey reply")
    assert shown_url(call) == "https://example.com/daily"
    mock_db_handler.set_prompt_url.assert_called_once_with(10000001, "https://example.com/daily")
    mock_db_handler.set_prompt_sent.assert_called_once_with(10000001, 999, "daily")
    mock_db_handler.insert_message_id.assert_called_once_with(
        123,
        999,
        "DAILY:daily",
        None,  # no deletion timer configured
    )


@pytest.mark.asyncio
async def test_help_leaves_out_the_survey_command_without_a_survey_for_it(
        update, context, mock_config_handler, config_dict):
    surveys = {"start": [survey_entry("start", "start")], "daily": [survey_entry("daily")]}
    mock_config_handler.config = handler_config(config_dict, surveys=surveys)

    await bot.send_help(update, context)

    context.bot.send_message.assert_called_once_with(chat_id=123, text="Help")


@pytest.mark.asyncio
async def test_subscribe_direct_success(update, context, mock_schedule_util):
    result = await bot.subscribe(update, context)

    assert result == ConversationHandler.END
    mock_schedule_util.add_new_subscriber.assert_called_once()
    [call] = context.bot.send_message.call_args_list
    assert (call.kwargs["chat_id"], call.kwargs["text"]) == (123, "Subscribe")
    assert shown_url(call) == "https://example.com/start"


@pytest.mark.asyncio
async def test_subscribe_sends_every_start_survey_in_order(
        update, context, mock_config_handler, mock_schedule_util, config_dict):
    surveys = {
        "start": [
            survey_entry("consent", "start", url="https://example.com/consent"),
            survey_entry("baseline", "start", url="https://example.com/baseline",
                         reminder={"enabled": True, "delayHours": 12, "message": "Baseline done?"}),
        ],
        "daily": [survey_entry("daily")],
    }
    mock_config_handler.config = handler_config(config_dict, surveys=surveys)

    await bot.subscribe(update, context)

    assert [(c.kwargs["text"], shown_url(c)) for c in context.bot.send_message.call_args_list] == [
        ("consent message", "https://example.com/consent"),
        ("baseline message", "https://example.com/baseline"),
    ]
    # only the start survey with a reminder plans one
    [reminder_call] = mock_schedule_util.schedule_reminder.call_args_list
    assert reminder_call.args[0] is bot.send_survey_reminder
    assert reminder_call.args[1].name == "baseline"
    assert reminder_call.args[2] == [10000002]


@pytest.mark.asyncio
async def test_subscribe_rejects_if_already_subscribed(update, context, mock_db_handler, mock_schedule_util):
    mock_db_handler.is_already_subscribed.return_value = True
    mock_db_handler.is_blocked.return_value = False

    result = await bot.subscribe(update, context)

    assert result == ConversationHandler.END
    context.bot.send_message.assert_called_once_with(
        chat_id=123,
        text="Already subscribed",
    )
    # the notice is deleted after a minute; the deletion time is stored, not kept in memory
    chat_id, message_id, message_type, delete_at = mock_db_handler.insert_message_id.call_args.args
    assert (chat_id, message_id, message_type) == (123, 999, bot.NOTICE_TYPE)
    assert timedelta(seconds=50) < delete_at - datetime.now() <= timedelta(minutes=1)
    mock_schedule_util.add_new_subscriber.assert_not_called()


@pytest.mark.asyncio
async def test_subscribe_asks_for_wakeup_time_when_time_calculation_enabled(
    update,
    context,
    asks_wakeup_time,
    mock_db_handler,
):
    result = await bot.subscribe(update, context)

    assert result == bot.TIME_STATE
    assert context.user_data["subscribe_state"] == bot.TIME_STATE
    context.bot.send_message.assert_called_once_with(
        chat_id=123,
        text="Wakeup time? (HH:MM)\nLike 07:00",
    )
    mock_db_handler.insert_message_id.assert_called_once_with(
        123,
        999,
        SurveyType.SUBSCRIBE,
        None,  # deletion at the subscription deadline is off
    )


@pytest.mark.asyncio
async def test_subscribe_wakeup_time_finishes_subscription(
    update,
    context,
    asks_wakeup_time,
    mock_schedule_util,
):
    await bot.subscribe(update, context)
    result = await bot.subscribe_wakeup_time(update, context)

    assert result == ConversationHandler.END
    mock_schedule_util.add_new_subscriber.assert_called_once()
    args = mock_schedule_util.add_new_subscriber.call_args.args

    assert args[0] == 123
    assert args[1] == 1
    assert args[3].hour == 6
    assert args[3].minute == 30
    bot.db_handler.register_participant.assert_called_once_with(123, 1, "06:30", None, None)
    assert context.user_data == {}


@pytest.mark.asyncio
async def test_all_questions_are_asked_before_anything_is_planned(
    update,
    context,
    mock_config_handler,
    mock_db_handler,
    mock_schedule_util,
    config_dict,
):
    mock_config_handler.config = handler_config(
        config_dict, surveys=WAKEUP_SURVEYS, useTimeZoneCalculation=True)

    assert await bot.subscribe(update, context) == bot.TIMEZONE_STATE
    asked = TimeUtil.format_local_time(datetime.now())
    update.message.text = asked
    assert await bot.subscribe_timezone(update, context) == bot.TIME_STATE
    mock_schedule_util.add_new_subscriber.assert_not_called()

    update.message.text = "06:30"
    assert await bot.subscribe_wakeup_time(update, context) == ConversationHandler.END

    mock_db_handler.register_participant.assert_called_once_with(123, 1, "06:30", None, None)
    chat_id, condition, _, wakeup_time, *_ = mock_schedule_util.add_new_subscriber.call_args.args
    assert (chat_id, condition, wakeup_time.strftime("%H:%M")) == (123, 1, "06:30")
    assert [call.kwargs["text"] for call in context.bot.send_message.call_args_list] == [
        f"Same time?\n{asked}", "Wakeup time? (HH:MM)\nLike 07:00", "start message"]


@pytest.mark.asyncio
async def test_a_wrong_answer_asks_the_same_question_again(update, context, asks_wakeup_time):
    await bot.subscribe(update, context)
    update.message.text = "half past six"

    assert await bot.subscribe_wakeup_time_fallback(update, context) == bot.TIME_STATE

    assert [call.kwargs["text"] for call in context.bot.send_message.call_args_list] == [
        "Wakeup time? (HH:MM)\nLike 07:00"] * 2


def reminder_answer(update, data):
    query = SimpleNamespace(answer=AsyncMock(), data=data, message=SimpleNamespace(message_id=777))
    update.callback_query = query
    return query


@pytest.mark.asyncio
async def test_callback_yes_only_deletes_reminder(update, context):
    query = reminder_answer(update, "ER_YES+10000001")

    await bot.handle_reminder_callback(update, context)

    query.answer.assert_called_once()
    context.bot.delete_message.assert_called_once_with(
        chat_id=123,
        message_id=777,
    )
    context.bot.send_message.assert_not_called()


@pytest.mark.asyncio
async def test_an_answer_counts_when_the_connection_was_interrupted_after_the_tap(update, context):
    query = reminder_answer(update, "ER_YES+10000001")
    query.answer.side_effect = BadRequest("Query is too old and response timeout expired")

    await bot.handle_reminder_callback(update, context)

    context.bot.delete_message.assert_called_once()


@pytest.mark.parametrize("data", [
    "ER_NO+10000001",
    "ER_NO+2026-05-15-18:00+end",  # question sent by v3.0.0
])
@pytest.mark.asyncio
async def test_callback_no_sends_the_link_of_the_prompt_again(update, context, mock_db_handler, data):
    reminder_answer(update, data)
    prompt = prompt_of(123, "end", "END")
    mock_db_handler.get_prompt_of_running_subscription.return_value = prompt
    mock_db_handler.get_prompt_by_reminder.return_value = prompt

    await bot.handle_reminder_callback(update, context)

    if data == "ER_NO+10000001":
        mock_db_handler.get_prompt_of_running_subscription.assert_called_once_with(123, 10000001)
    else:
        mock_db_handler.get_prompt_by_reminder.assert_called_once_with(123, "2026-05-15-18:00", "end")
    context.bot.delete_message.assert_called_once_with(chat_id=123, message_id=777)
    [call] = context.bot.send_message.call_args_list
    assert (call.kwargs["text"], shown_url(call)) == ("End reminder", "https://example.com/end")
    mock_db_handler.set_reminder_answer.assert_called_once_with(123, 10000001, "no")
    mock_db_handler.set_prompt_resent.assert_called_once_with(10000001, 999)
    mock_db_handler.set_prompt_sent.assert_not_called()  # the first sending time stays


@pytest.mark.parametrize("data", [
    "ER_NO+2026-05-15-18:00",          # reminder of an even older version, without survey name
    "ER_NO+2026-05-15-18:00+renamed",  # survey no longer in the config
    "ER_NO+10000001",
    "ER_NO",
])
@pytest.mark.asyncio
async def test_callback_no_of_an_unknown_survey_only_removes_the_question(update, context, mock_db_handler, data):
    reminder_answer(update, data)
    mock_db_handler.get_prompt_by_reminder.return_value = prompt_of(123, "renamed", "END")
    mock_db_handler.get_prompt_of_running_subscription.side_effect = LookupError

    await bot.handle_reminder_callback(update, context)

    context.bot.delete_message.assert_called_once_with(chat_id=123, message_id=777)
    context.bot.send_message.assert_not_called()


@pytest.mark.asyncio
async def test_reminder_question_names_the_prompt_in_its_buttons(
        mock_config_handler, mock_db_handler, config_dict, monkeypatch):
    mock_db_handler.query_open_reminders.return_value = [prompt_of(123, "daily")]
    surveys = {
        "start": [survey_entry("start", "start")],
        "daily": [survey_entry("daily", reminder={"enabled": True, "delayHours": 2, "message": "Did you do it?"})],
    }
    mock_config_handler.config = handler_config(config_dict, surveys=surveys)
    telegram = SimpleNamespace(send_message=AsyncMock(return_value=SimpleNamespace(message_id=5)))
    monkeypatch.setattr(bot, "application", SimpleNamespace(bot=telegram), raising=False)

    await bot.send_survey_reminder_async([10000001], "2099-05-15-11:00", "daily")

    call = telegram.send_message.call_args
    assert call.kwargs["text"] == "Did you do it?"
    buttons = [row[0] for row in call.kwargs["reply_markup"].inline_keyboard]
    assert [(b.text, b.callback_data) for b in buttons] == [
        ("Yes", "ER_YES+10000001"),
        ("No", "ER_NO+10000001"),
    ]
    bot.db_handler.record_outbound_message.assert_called_once_with(123, 5, "REMINDER:daily")


@pytest.mark.asyncio
async def test_sent_messages_are_tracked_for_the_dashboard(update, context, mock_db_handler):
    await bot.start(update, context)

    mock_db_handler.record_outbound_message.assert_called_once_with(123, 999, "MESSAGE")


@pytest.mark.asyncio
async def test_tracking_failure_does_not_break_message_delivery(update, context, mock_db_handler):
    mock_db_handler.record_outbound_message.side_effect = sqlite3.OperationalError("database is locked")

    message = await bot.send_tracked_message(context.bot, 123, "Hello")

    assert message.message_id == 999
    context.bot.send_message.assert_called_once_with(chat_id=123, text="Hello")


@pytest.mark.asyncio
async def test_subscribe_passes_participant_number_to_start_link(
    update, context, mock_config_handler, mock_db_handler
):
    mock_config_handler.config.useParticipantNumbers = True
    mock_db_handler.assign_participant_number.return_value = "04711"

    await bot.subscribe(update, context)

    mock_db_handler.assign_participant_number.assert_called_with(123, digits=5, start=None, prefix="")
    survey, condition, number, prompt_id, *_ = mock_config_handler.get_url.call_args.args
    assert (survey.name, condition, number, prompt_id) == ("start", 1, "04711", 10000001)


def test_link_number_is_none_when_feature_disabled(mock_db_handler):
    assert bot.get_link_participant_number(123) is None
    mock_db_handler.assign_participant_number.assert_not_called()


def test_link_number_uses_configured_digits(mock_config_handler, mock_db_handler):
    mock_config_handler.config.useParticipantNumbers = True
    mock_config_handler.config.participantNumberDigits = 7
    mock_db_handler.assign_participant_number.return_value = "0000042"

    assert bot.get_link_participant_number(123) == "0000042"
    mock_db_handler.assign_participant_number.assert_called_once_with(123, digits=7, start=None, prefix="")
