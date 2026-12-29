"""
An interruption of the connection to Telegram is reported once at the beginning and once at the
end, not at every failed attempt.
"""
import logging
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from telegram import Update
from telegram.error import Conflict, NetworkError, TimedOut
from telegram.request import HTTPXRequest

import bot
from bot_utils.connection import ConnectionWatch, SecondBotWatch, WatchedRequest, format_duration


@pytest.fixture
def clock():
    return SimpleNamespace(now=datetime(2027, 3, 1, 17, 18, 57))


@pytest.fixture
def watch(clock, caplog):
    caplog.set_level(logging.INFO)
    watch = ConnectionWatch(max_delay_minutes=15, now=lambda: clock.now)
    watch.start()
    return watch


def messages(caplog):
    return [(record.levelname, record.getMessage()) for record in caplog.records]


def test_an_interruption_is_reported_at_the_beginning_and_at_the_end(watch, clock, caplog):
    for seconds in (0, 1, 5, 12, 40, 153):
        clock.now = datetime(2027, 3, 1, 17, 18, 57) + timedelta(seconds=seconds)
        watch.failed(NetworkError("offline"))
    watch.connected()
    watch.connected()

    (level, lost), back = messages(caplog)
    assert level == "WARNING"
    assert lost.startswith("No connection to Telegram since 17:18.") and "15 minutes late" in lost and "offline" in lost
    assert back == ("INFO", "The connection to Telegram is back after 2 min 33 s.")


def test_a_short_interruption_is_not_reported(watch, clock, caplog):
    for _ in range(3):
        watch.failed(TimedOut())
        clock.now += timedelta(seconds=9)
        watch.connected()

    assert messages(caplog) == []


def test_a_long_interruption_is_repeated_every_ten_minutes(watch, clock, caplog):
    for _ in range(60):
        watch.failed(NetworkError("offline"))
        clock.now += timedelta(seconds=30)

    assert [text.split(".")[0] for _, text in messages(caplog)] == [
        "No connection to Telegram since 17:18", *["Still no connection to Telegram (since 17:18)"] * 2]


def test_an_unstable_connection_is_explained_once_per_hour(watch, clock, caplog):
    for _ in range(3):
        for seconds in (0, 15, 30):
            clock.now += timedelta(seconds=seconds)
            watch.failed(TimedOut())
        watch.connected()
        clock.now += timedelta(minutes=40)

    lost = [text for level, text in messages(caplog) if level == "WARNING"]
    assert ["Check the internet connection" in text for text in lost] == [True, False, True]
    assert lost[1] == "No connection to Telegram since 17:59 again. The bot keeps trying. (Timed out)"


def test_before_the_login_only_the_reporter_of_the_start_writes(clock, caplog):
    watch = ConnectionWatch(max_delay_minutes=15, now=lambda: clock.now)
    watch.failed(NetworkError("offline"))
    clock.now += timedelta(minutes=5)
    watch.failed(NetworkError("offline"))
    watch.connected()

    assert messages(caplog) == []


@pytest.mark.parametrize("seconds, expected", [(45, "45 s"), (125, "2 min 5 s"), (4800, "1 h 20 min")])
def test_duration(seconds, expected):
    assert format_duration(timedelta(seconds=seconds)) == expected


@pytest.mark.asyncio
async def test_every_request_tells_whether_telegram_answered(monkeypatch):
    watch = Mock()
    request = WatchedRequest(watch, connection_pool_size=1)
    error = TimedOut()
    monkeypatch.setattr(HTTPXRequest, "do_request", AsyncMock(side_effect=[error, (502, b"")]))

    with pytest.raises(TimedOut):
        await request.do_request("url", "POST")
    watch.failed.assert_called_once_with(error)
    watch.connected.assert_not_called()

    assert await request.do_request("url", "POST") == (502, b"")
    watch.connected.assert_called_once_with()


@pytest.mark.asyncio
async def test_failed_requests_for_new_messages_are_no_errors(caplog):
    caplog.set_level(logging.INFO)

    await bot.error(None, SimpleNamespace(error=NetworkError("offline")))
    assert messages(caplog) == []

    await bot.error(None, SimpleNamespace(error=ValueError("something else")))
    [(level, text)] = messages(caplog)
    assert level == "ERROR" and "something else" in text


@pytest.mark.asyncio
async def test_a_second_bot_with_the_same_token_is_explained(clock, caplog, monkeypatch):
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(bot, "second_bot_watch", SecondBotWatch(now=lambda: clock.now))

    async def conflict_after(seconds):
        clock.now += timedelta(seconds=seconds)
        await bot.error(None, SimpleNamespace(error=Conflict("terminated by other getUpdates request")))

    await conflict_after(0)     # once can also happen after a restart
    await conflict_after(90)
    assert messages(caplog) == []
    for _ in range(25):   # 12 minutes
        await conflict_after(30)
    found = messages(caplog)
    assert [level for level, _ in found] == ["ERROR", "ERROR"]
    assert found[0][1].startswith("This bot is running twice") and "terminated by other" in found[0][1]


@pytest.mark.asyncio
async def test_an_answer_that_was_not_sent_is_reported_without_the_message(caplog):
    update = Mock(spec=Update, effective_chat=SimpleNamespace(id=101), message=SimpleNamespace(text="private words"))

    await bot.error(update, SimpleNamespace(error=TimedOut()))

    assert messages(caplog) == [
        ("WARNING", "An answer to 101 could not be sent, because there was no connection to Telegram: Timed out")]
