import sqlite3
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from telegram.ext import ConversationHandler

import bot
from conftest import survey_entry
from bot_utils.bot_enums import SurveyType
from bot_utils.config import Config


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
    return SimpleNamespace(
        effective_chat=SimpleNamespace(id=123),
        message=SimpleNamespace(text="06:30", message_id=555),
        callback_query=None,
    )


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
    return handler


@pytest.fixture
def asks_wakeup_time(mock_config_handler, config_dict):
    """A config whose daily survey is sent relative to the wake-up time."""
    mock_config_handler.config = handler_config(config_dict, surveys=WAKEUP_SURVEYS)


@pytest.fixture
def mock_db_handler():
    db = Mock()
    db.is_already_subscribed.return_value = False
    db.get_used_condition.return_value = 1
    db.get_condition.return_value = 1
    db.get_reminder_condition.return_value = 1
    db.get_tracked_messages.return_value = []
    return db


@pytest.fixture
def mock_schedule_util():
    scheduler = Mock()
    scheduler.assign_condition.return_value = True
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
async def test_unsubscribe_removes_subscriber_and_sends_message(update, context, mock_db_handler):
    await bot.unsubscribe(update, context)

    mock_db_handler.remove_subscriber.assert_called_once_with(123)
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
async def test_send_survey_sends_daily_link(update, context, mock_db_handler, monkeypatch):
    markup = Mock()
    monkeypatch.setattr(
        bot.KeyboardBuilder,
        "generate_link_markup",
        Mock(return_value=markup),
    )

    await bot.send_survey(update, context)

    mock_db_handler.get_condition.assert_called_once_with(123)
    context.bot.send_message.assert_called_once_with(
        chat_id=123,
        text="Survey reply",
        reply_markup=markup,
    )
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
async def test_subscribe_direct_success(update, context, mock_schedule_util, monkeypatch):
    markup = Mock()
    monkeypatch.setattr(
        bot.KeyboardBuilder,
        "generate_link_markup",
        Mock(return_value=markup),
    )

    result = await bot.subscribe(update, context)

    assert result == ConversationHandler.END
    mock_schedule_util.add_new_subscriber.assert_called_once()
    context.bot.send_message.assert_called_once_with(
        chat_id=123,
        text="Subscribe",
        reply_markup=markup,
    )


@pytest.mark.asyncio
async def test_subscribe_sends_every_start_survey_in_order(
        update, context, mock_config_handler, mock_schedule_util, mock_db_handler, config_dict, monkeypatch):
    surveys = {
        "start": [
            survey_entry("consent", "start", url="https://example.com/consent"),
            survey_entry("baseline", "start", url="https://example.com/baseline",
                         reminder={"enabled": True, "delayHours": 12, "message": "Baseline done?"}),
        ],
        "daily": [survey_entry("daily")],
    }
    mock_config_handler.config = handler_config(config_dict, surveys=surveys)
    generate = Mock(side_effect=lambda handler, survey, condition, number=None: survey.name)
    monkeypatch.setattr(bot.KeyboardBuilder, "generate_link_markup", generate)

    await bot.subscribe(update, context)

    assert [(c.kwargs["text"], c.kwargs["reply_markup"]) for c in context.bot.send_message.call_args_list] == [
        ("consent message", "consent"),
        ("baseline message", "baseline"),
    ]
    # only the start survey with a reminder plans one
    [reminder_call] = mock_schedule_util.schedule_reminder.call_args_list
    assert reminder_call.args[0] is bot.send_survey_reminder
    assert reminder_call.args[1].name == "baseline"
    assert reminder_call.args[2] == [(123, 1)]


@pytest.mark.asyncio
async def test_subscribe_rejects_if_already_subscribed(update, context, mock_db_handler, mock_schedule_util):
    mock_db_handler.is_already_subscribed.return_value = True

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
        text="Wakeup time? (HH:MM)",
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
    mock_schedule_util,
    monkeypatch,
):
    markup = Mock()
    monkeypatch.setattr(
        bot.KeyboardBuilder,
        "generate_link_markup",
        Mock(return_value=markup),
    )

    result = await bot.subscribe_wakeup_time(update, context)

    assert result == ConversationHandler.END
    mock_schedule_util.add_new_subscriber.assert_called_once()
    args = mock_schedule_util.add_new_subscriber.call_args.args

    assert args[0] == 123
    assert args[1] == 1
    assert args[3].hour == 6
    assert args[3].minute == 30
    bot.db_handler.register_participant.assert_called_once_with(123, 1, "06:30")
    assert "wakeup_time" not in context.user_data


@pytest.mark.asyncio
async def test_subscribe_condition_updates_condition_when_time_calculation_enabled(
    update,
    context,
    asks_wakeup_time,
    mock_db_handler,
    monkeypatch,
):
    update.message.text = "2"

    markup = Mock()
    monkeypatch.setattr(
        bot.KeyboardBuilder,
        "generate_link_markup",
        Mock(return_value=markup),
    )

    result = await bot.subscribe_condition(update, context)

    assert result == ConversationHandler.END
    mock_db_handler.update_subscriber_condition.assert_called_once_with(123, 2)


def reminder_answer(update, data):
    query = SimpleNamespace(answer=AsyncMock(), data=data, message=SimpleNamespace(message_id=777))
    update.callback_query = query
    return query


@pytest.mark.asyncio
async def test_callback_yes_only_deletes_reminder(update, context):
    query = reminder_answer(update, "ER_YES+2026-05-15-18:00+end")

    await bot.handle_reminder_callback(update, context)

    query.answer.assert_called_once()
    context.bot.delete_message.assert_called_once_with(
        chat_id=123,
        message_id=777,
    )
    context.bot.send_message.assert_not_called()


@pytest.mark.asyncio
async def test_callback_no_sends_the_link_of_the_reminded_survey(update, context, mock_db_handler, monkeypatch):
    reminder_answer(update, "ER_NO+2026-05-15-18:00+end")
    generate = Mock(return_value="markup")
    monkeypatch.setattr(bot.KeyboardBuilder, "generate_link_markup", generate)

    await bot.handle_reminder_callback(update, context)

    mock_db_handler.get_reminder_condition.assert_called_once_with(123, "2026-05-15-18:00", "end")
    assert generate.call_args.args[1].name == "end"
    context.bot.delete_message.assert_called_once_with(
        chat_id=123,
        message_id=777,
    )
    context.bot.send_message.assert_called_once_with(
        chat_id=123,
        text="End reminder",
        reply_markup="markup",
    )


@pytest.mark.parametrize("data", [
    "ER_NO+2026-05-15-18:00",          # reminder of an older version, without survey name
    "ER_NO+2026-05-15-18:00+renamed",  # survey no longer in the config
])
@pytest.mark.asyncio
async def test_callback_no_of_an_unknown_survey_only_removes_the_question(update, context, mock_db_handler, data):
    reminder_answer(update, data)

    await bot.handle_reminder_callback(update, context)

    context.bot.delete_message.assert_called_once_with(chat_id=123, message_id=777)
    context.bot.send_message.assert_not_called()
    mock_db_handler.get_reminder_condition.assert_not_called()


@pytest.mark.asyncio
async def test_reminder_question_names_the_survey_in_its_buttons(
        mock_config_handler, mock_db_handler, config_dict, monkeypatch):
    mock_db_handler.query_reminder_recipients.return_value = [123]
    surveys = {
        "start": [survey_entry("start", "start")],
        "daily": [survey_entry("daily", reminder={"enabled": True, "delayHours": 2, "message": "Did you do it?"})],
    }
    mock_config_handler.config = handler_config(config_dict, surveys=surveys)
    telegram = SimpleNamespace(send_message=AsyncMock(return_value=SimpleNamespace(message_id=5)))
    monkeypatch.setattr(bot, "application", SimpleNamespace(bot=telegram), raising=False)

    await bot.send_survey_reminder_async([123], "2099-05-15-11:00", "daily")

    call = telegram.send_message.call_args
    assert call.kwargs["text"] == "Did you do it?"
    buttons = [row[0] for row in call.kwargs["reply_markup"].inline_keyboard]
    assert [(b.text, b.callback_data) for b in buttons] == [
        ("Yes", "ER_YES+2099-05-15-11:00+daily"),
        ("No", "ER_NO+2099-05-15-11:00+daily"),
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
    update, context, mock_config_handler, mock_db_handler, monkeypatch
):
    mock_config_handler.config.useParticipantNumbers = True
    mock_db_handler.assign_participant_number.return_value = "04711"
    generate = Mock(return_value=Mock())
    monkeypatch.setattr(bot.KeyboardBuilder, "generate_link_markup", generate)

    await bot.subscribe(update, context)

    mock_db_handler.assign_participant_number.assert_called_once_with(123, 5)
    assert generate.call_args.args[3] == "04711"


def test_link_number_is_none_when_feature_disabled(mock_db_handler):
    assert bot.get_link_participant_number(123) is None
    mock_db_handler.assign_participant_number.assert_not_called()


def test_link_number_uses_configured_digits(mock_config_handler, mock_db_handler):
    mock_config_handler.config.useParticipantNumbers = True
    mock_config_handler.config.participantNumberDigits = 7
    mock_db_handler.assign_participant_number.return_value = "0000042"

    assert bot.get_link_participant_number(123) == "0000042"
    mock_db_handler.assign_participant_number.assert_called_once_with(123, 7)
