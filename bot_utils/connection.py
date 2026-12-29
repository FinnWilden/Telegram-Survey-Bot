"""
Copyright: (c) 2020, Michael Barthelmäs, Marcel Killinger, Johannes Keller
GNU General Public License v3.0 (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

This file is part of Telegram Survey Bot.

Telegram Survey Bot is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

Telegram Survey Bot is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with Telegram Survey Bot.  If not, see <http://www.gnu.org/licenses/>.

Tells the person running the bot when the connection to Telegram is interrupted and when it is back.

The bot asks Telegram for new messages all the time, so an interruption causes many failed requests.
They are nothing to worry about: the bot keeps trying. One message at the beginning and one at the
end say more than an error for every attempt.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timedelta

from telegram import CallbackQuery
from telegram.error import BadRequest, Conflict, NetworkError, TelegramError
from telegram.request import HTTPXRequest

from bot_utils.logging_strings import (
    CONNECTION_BACK,
    CONNECTION_LOST,
    CONNECTION_LOST_AGAIN,
    CONNECTION_STILL_LOST,
    SECOND_BOT,
)


def is_connection_error(error: BaseException | None) -> bool:
    """
    Whether Telegram could not be reached, so that the same request can work later.
    """
    return isinstance(error, NetworkError) and not isinstance(error, BadRequest)   # a subclass in PTB


async def confirm_tap(query: CallbackQuery, *args, **kwargs) -> None:
    """
    Tells Telegram that the tap on a button has arrived. Telegram refuses this after some seconds, e.g.
    because the connection was interrupted. The tap counts anyway.
    """
    try:
        await query.answer(*args, **kwargs)
    except TelegramError as err:
        logging.debug("Could not confirm the tap on a button: %s", err)


class SecondBotWatch:
    """
    Reports that another program uses the same bot token. Telegram then answers only one of the two.
    """
    TWICE_WITHIN = timedelta(minutes=1)    # once can also happen after a restart
    REPEAT_AFTER = timedelta(minutes=10)

    def __init__(self, now: Callable[[], datetime] = datetime.now) -> None:
        self._now = now
        self._last_at: datetime | None = None
        self._reported_at: datetime | None = None

    def conflict(self, error: Conflict) -> None:
        now = self._now()
        is_second = self._last_at is not None and now - self._last_at <= self.TWICE_WITHIN
        self._last_at = now
        if is_second and (self._reported_at is None or now - self._reported_at >= self.REPEAT_AFTER):
            logging.error(SECOND_BOT.format(error))
            self._reported_at = now
        else:
            logging.debug("Another program uses the same bot token: %s", error)


class ConnectionWatch:
    """
    Learns from every request to Telegram whether there is a connection.
    """
    REPORT_AFTER = timedelta(seconds=10)   # shorter interruptions happen often and have no effect
    REPEAT_AFTER = timedelta(minutes=10)
    EXPLAIN_AGAIN_AFTER = timedelta(hours=1)   # with an unstable connection, one explanation is enough

    def __init__(self, max_delay_minutes: int, now: Callable[[], datetime] = datetime.now,
                 on_return: Callable[[datetime, datetime], None] | None = None) -> None:
        """
        :param max_delay_minutes: how late a survey link may be sent ('maxSendDelayMinutes')
        :param on_return: called with the beginning and the end of a reported interruption
        """
        self._on_return = on_return
        self._max_delay_minutes = max_delay_minutes
        self._now = now
        self._is_running = False
        self._lost_at: datetime | None = None
        self._reported_at: datetime | None = None
        self._explained_at: datetime | None = None

    def start(self) -> None:
        """
        The bot has logged in. Until then, startup_errors.ConnectionReporter explains the problem.
        """
        self._is_running = True

    def failed(self, error: NetworkError) -> None:
        now = self._now()
        if self._lost_at is None:
            self._lost_at = now
        if not self._is_running or now - self._lost_at < self.REPORT_AFTER:
            return
        since = self._lost_at.strftime("%H:%M")
        if self._reported_at is None:
            if self._explained_at is None or now - self._explained_at >= self.EXPLAIN_AGAIN_AFTER:
                logging.warning(CONNECTION_LOST.format(since, self._max_delay_minutes, error))
                self._explained_at = now
            else:
                logging.warning(CONNECTION_LOST_AGAIN.format(since, error))
        elif now - self._reported_at >= self.REPEAT_AFTER:
            logging.warning(CONNECTION_STILL_LOST.format(since))
        else:
            return
        self._reported_at = now

    def connected(self) -> None:
        if self._lost_at is not None and self._reported_at is not None:
            now = self._now()
            logging.info(CONNECTION_BACK.format(format_duration(now - self._lost_at)))
            if self._on_return is not None:
                self._on_return(self._lost_at, now)
        self._lost_at = self._reported_at = None


def format_duration(duration: timedelta) -> str:
    """
    "45 s", "2 min 5 s" or "1 h 20 min"
    """
    minutes, seconds = divmod(max(0, round(duration.total_seconds())), 60)
    if minutes < 1:
        return f"{seconds} s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes} min" if hours else f"{minutes} min {seconds} s"


class WatchedRequest(HTTPXRequest):
    """
    Sends the requests of the bot and tells the ConnectionWatch whether Telegram answered.
    """

    def __init__(self, watch: ConnectionWatch, connection_pool_size: int) -> None:
        super().__init__(connection_pool_size=connection_pool_size)
        self._watch = watch

    async def do_request(self, *args, **kwargs) -> tuple[int, bytes]:
        try:
            answer = await super().do_request(*args, **kwargs)
        except NetworkError as err:
            self._watch.failed(err)
            raise
        self._watch.connected()   # any answer, also one that says that something is wrong
        return answer
