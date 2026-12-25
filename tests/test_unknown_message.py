"""
Messages the bot does not understand: every private message without another handler gets the
text 'unknown_message', and its content never ends up in the log.
"""
import logging
from datetime import datetime, timezone
from unittest.mock import AsyncMock, Mock

import pytest
from telegram import Chat, Message, MessageEntity, Sticker, Update, User
from telegram.error import NetworkError
from telegram.ext import Application, ConversationHandler

import bot
from bot_utils.config import Config
from bot_utils.default_texts import DEFAULT_TEXTS

PARTICIPANT = User(id=123, first_name="P", is_bot=False)


@pytest.fixture
def make_app(config_dict, monkeypatch):
    """
    The bot's real handlers; the functions that answer are replaced by mocks with their names.
    """
    def _make(**settings):
        config = Config(**config_dict(**settings))
        monkeypatch.setattr(bot, "config_handler", Mock(config=config, get_condition_count=lambda: 1), raising=False)
        for name in ("start", "subscribe", "unsubscribe", "send_help", "send_survey",
                     "subscribe_wakeup_time_fallback", "answer_unknown_message"):
            monkeypatch.setattr(bot, name, AsyncMock(name=name, return_value=None))
        app = Application.builder().token("1:x").build()
        bot.init_handlers(app)
        return app

    return _make


def update(text=None, chat_type=Chat.PRIVATE, edited=False, **content):
    entities = [MessageEntity(MessageEntity.BOT_COMMAND, 0, len(text))] if text and text.startswith("/") else []
    message = Message(message_id=1, date=datetime.now(timezone.utc), chat=Chat(id=123, type=chat_type),
                      from_user=PARTICIPANT, text=text, entities=entities, **content)
    message.set_bot(Mock(username="survey_bot"))
    return Update(update_id=1, **{"edited_message" if edited else "message": message})


def responsible(app, message) -> str | None:
    """
    The name of the function that answers this message.
    """
    for handler in app.handlers[0]:
        if handler.check_update(message) not in (None, False):
            if isinstance(handler, ConversationHandler):
                return "subscribe"
            return handler.callback._extract_mock_name()
    return None


STICKER = Sticker("id", "unique", 1, 1, False, False, Sticker.REGULAR)


@pytest.mark.parametrize("message", [
    update("Hi, I have a question"),
    update("07:15"),
    update("/unknown"),
    update(sticker=STICKER),
])
def test_messages_without_another_handler_are_answered(make_app, message):
    assert responsible(make_app(), message) == "answer_unknown_message"


@pytest.mark.parametrize("command, function", [
    ("/start", "start"), ("/help", "send_help"), ("/subscribe", "subscribe"), ("/unsubscribe", "unsubscribe"),
])
def test_commands_keep_their_own_answer(make_app, command, function):
    assert responsible(make_app(), update(command)) == function


@pytest.mark.parametrize("message", [
    update("Hi", chat_type=Chat.GROUP),
    update("Hi", edited=True),
    update(pinned_message=Message(message_id=2, date=datetime.now(timezone.utc), chat=Chat(123, Chat.PRIVATE))),
])
def test_bot_stays_silent_in_groups_and_for_edits_and_events(make_app, message):
    assert responsible(make_app(), message) is None


def test_empty_text_switches_the_answer_off(make_app):
    assert responsible(make_app(texts={"unknown_message": ""}), update("Hi")) is None


@pytest.fixture
def answer(config_dict, monkeypatch):
    """
    Lets the bot answer one message and returns the sent texts.
    """
    async def _answer(message, error=None, **settings):
        monkeypatch.setattr(bot, "config_handler", Mock(config=Config(**config_dict(**settings))), raising=False)
        monkeypatch.setattr(bot, "db_handler", Mock(), raising=False)
        send = AsyncMock(side_effect=error, return_value=Mock(message_id=7))
        await bot.answer_unknown_message(message, Mock(bot=Mock(send_message=send)))
        return [call.kwargs["text"] for call in send.call_args_list]

    return _answer


@pytest.mark.asyncio
@pytest.mark.parametrize("language", ["en", "de"])
async def test_default_answer_has_the_language_of_the_config(answer, language):
    assert await answer(update("Hi"), language=language, texts=None) == [DEFAULT_TEXTS[language]["unknown_message"]]


@pytest.mark.asyncio
async def test_answer_can_be_replaced(answer):
    assert await answer(update("Hi"), texts={"unknown_message": "Write to a@b.c"}) == ["Write to a@b.c"]


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [None, NetworkError("offline")])
async def test_the_log_does_not_contain_what_the_participant_wrote(answer, caplog, error):
    caplog.set_level(logging.DEBUG)

    await answer(update("something personal"), error=error)

    text = "\n".join(record.getMessage() for record in caplog.records)
    assert "Got a message from 123" in text
    assert "personal" not in text
    assert ("Could not answer 123: offline" in text) is (error is not None)
