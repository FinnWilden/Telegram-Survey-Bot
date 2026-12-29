"""
The question for the time zone: the bot shows its own date and time, and only participants whose clock
shows something else type theirs.
"""
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from telegram.error import BadRequest
from telegram.ext import ConversationHandler

import bot
from bot_utils.time_util import TimeUtil
from test_participant_number_flow import Study


class Person:
    """Someone who subscribes: remembers the context of the conversation like PTB."""

    def __init__(self, tmp_path, config_dict, monkeypatch, **settings):
        self.study = Study(tmp_path, config_dict, monkeypatch, useTimeZoneCalculation=True, texts={}, **settings)
        self.context = self.study.context()

    async def subscribe(self):
        return await bot.subscribe(self.study.update(101), self.context)

    @property
    def question(self):
        return self.study.telegram.sent[-1]

    def buttons(self):
        return {button.text: button.callback_data for row in self.question.markup.inline_keyboard for button in row}

    async def press(self, data, handler=None, edit_error=None):
        self.query = SimpleNamespace(
            data=data, answer=AsyncMock(), message=SimpleNamespace(text=self.question.text),
            edit_message_reply_markup=AsyncMock(side_effect=edit_error),
            edit_message_text=AsyncMock(side_effect=edit_error))
        update = SimpleNamespace(effective_chat=SimpleNamespace(id=101), callback_query=self.query, message=None)
        return await (handler or bot.confirm_timezone)(update, self.context)

    async def write(self, text):
        return await bot.subscribe_timezone(self.study.update(101, text), self.context)

    def offset(self):
        return self.study.db_handler.get_participant_overview()[0]["time_offset"]


@pytest.fixture
def person(tmp_path, config_dict, monkeypatch):
    return Person(tmp_path, config_dict, monkeypatch)


def shown(hours=0.0):
    return TimeUtil.format_local_time(datetime.now() + timedelta(hours=hours))


@pytest.mark.asyncio
async def test_whoever_has_the_same_time_only_taps_yes(person):
    assert await person.subscribe() == bot.TIMEZONE_STATE
    question = person.question.text
    assert question in {f"Is this the date and time on your clock right now?\n{shown(minutes)}" for minutes in (0, -1 / 60)}
    assert list(person.buttons()) == ["Yes", "No"]

    assert await person.press(person.buttons()["Yes"]) == ConversationHandler.END
    person.query.answer.assert_awaited_once()
    person.query.edit_message_text.assert_awaited_once_with(f"{question}\n→ Yes")
    assert person.offset() == 0
    assert person.context.user_data == {}


@pytest.mark.asyncio
async def test_after_no_the_bot_asks_for_the_date_and_time_with_an_example(person):
    await person.subscribe()
    assert await person.press(person.buttons()["No"]) == bot.TIMEZONE_INPUT_STATE
    text, example = person.question.text.split("e.g. ")
    assert text == "Please tell me your current date and time in the format (DD.MM.YYYY HH:MM, "
    assert TimeUtil.parse_local_time(example.removesuffix(")")) is not None   # exactly what the bot understands
    assert person.question.markup is None

    assert await person.write("10:00") == bot.TIMEZONE_INPUT_STATE
    assert person.question.text.startswith("Please tell me your current date and time")
    assert await person.write(shown(hours=-1)) == ConversationHandler.END
    assert person.offset() in (-3600, -3660)   # the minute may change during the test


@pytest.mark.asyncio
async def test_the_question_is_german_in_a_german_study(tmp_path, config_dict, monkeypatch):
    person = Person(tmp_path, config_dict, monkeypatch, language="de")
    await person.subscribe()
    assert person.question.text.startswith("Zeigt deine Uhr gerade dieses Datum und diese Uhrzeit?\n")
    await person.press(person.buttons()["Nein"])
    assert "(TT.MM.JJJJ HH:MM, z. B. " in person.question.text


@pytest.mark.asyncio
async def test_the_date_and_time_can_be_typed_without_a_button(person):
    await person.subscribe()
    assert await person.write("yes") == bot.TIMEZONE_STATE
    assert list(person.buttons()) == ["Yes", "No"]
    assert await person.write(shown(hours=2)) == ConversationHandler.END
    assert person.offset() in (7200, 7140)


@pytest.mark.asyncio
async def test_yes_to_an_old_question_does_not_count(person, monkeypatch):
    """One hour behind, waited for one hour: the clock now shows the time of the question."""
    await person.subscribe()
    old = person.buttons()["Yes"]

    class Later(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.now(tz) + timedelta(hours=1)

    monkeypatch.setattr(bot, "datetime", Later)
    assert await person.press(old) == bot.TIMEZONE_STATE
    person.query.edit_message_reply_markup.assert_awaited_once_with(None)
    assert person.buttons()["Yes"] != old
    assert await person.press(person.buttons()["No"]) == bot.TIMEZONE_INPUT_STATE


@pytest.mark.asyncio
@pytest.mark.parametrize("hours, is_possible", [(26, True), (-26, True), (27, False), (-27, False), (365 * 24, False)])
async def test_a_time_that_no_time_zone_has_is_asked_again(person, hours, is_possible):
    await person.subscribe()
    await person.press(person.buttons()["No"])
    assert await person.write(shown(hours)) == (ConversationHandler.END if is_possible else bot.TIMEZONE_INPUT_STATE)


@pytest.mark.asyncio
async def test_a_wrong_answer_can_be_corrected_by_editing_the_message(person):
    await person.subscribe()
    await person.press(person.buttons()["No"])
    await person.write("10:00")
    update = person.study.update(101, shown(hours=1))
    update.message = None   # Telegram delivers it as 'edited_message'
    assert await bot.subscribe_timezone(update, person.context) == ConversationHandler.END


@pytest.mark.asyncio
async def test_a_message_that_cannot_be_changed_does_not_lose_the_answer(person):
    await person.subscribe()
    assert await person.press(
        person.buttons()["Yes"], edit_error=BadRequest("Message can't be edited")) == ConversationHandler.END


@pytest.mark.asyncio
async def test_buttons_tapped_twice_or_after_a_restart(person):
    await person.subscribe()
    yes = person.buttons()["Yes"]
    assert await person.press(yes, handler=bot.restart_subscription) == bot.TIMEZONE_STATE   # the bot forgot the question
    messages = len(person.study.telegram.sent)
    assert await person.press(yes, handler=bot.ignore_old_button) is None   # the question is already answered
    assert len(person.study.telegram.sent) == messages

    await person.press(person.buttons()["Yes"])
    messages = len(person.study.telegram.sent)
    assert await person.press(yes, handler=bot.restart_subscription) == ConversationHandler.END
    assert len(person.study.telegram.sent) == messages   # no "already subscribed"


@pytest.mark.parametrize("text", [
    "29.12.2026 09:05", "29.12.2026 9:05", "29.12.26 09:05", "29.12.2026, 09:05", "29.12.2026 - 09.05 Uhr",
    " 29.12.2026  09:05\n", "2026.12.29-09:05"])
def test_spellings_of_the_date_and_time(text):
    assert TimeUtil.parse_local_time(text) == datetime(2026, 12, 29, 9, 5)


@pytest.mark.parametrize("text", [
    "", "yes", "09:05", "29.12.2026", "29.12. 09:05", "12.29.2026 09:05", "31.02.2027 09:05", "29.12.2026 25:00",
    "29.12.2026 09:60", "29.12.202 09:05", "at 29.12.2026 09:05"])
def test_other_texts_are_no_date_and_time(text):
    assert TimeUtil.parse_local_time(text) is None
