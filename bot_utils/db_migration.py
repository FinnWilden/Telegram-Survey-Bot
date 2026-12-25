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

Converts the planned survey dates of older versions (table 'subscribers') to the delivery
protocol (tables 'prompts' and 'subscriptions').

Older versions stored one row per planned date and per reminder, and deleted the rows of everyone
who unsubscribed. What they did not record stays empty in the protocol: nothing is invented.
"""
from __future__ import annotations

import sqlite3
from collections import defaultdict
from collections.abc import Callable
from datetime import datetime

from bot_utils.bot_enums import DeliveryState
from bot_utils.message_types import DAILY, END, REMINDER, START
from bot_utils.sql_statements import (
    INSERT_PROMPT,
    MIGRATE_SUBSCRIBERS_TO_SURVEYS,
    SELECT_LAST_SUBSCRIPTION,
    SET_PAST_DATES_UNKNOWN,
    SUBSCRIBERS_MIGRATION_COLUMNS,
)

OLD_TABLE = "subscribers"


def has_old_table(connection: sqlite3.Connection) -> bool:
    return connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (OLD_TABLE,)
    ).fetchone() is not None


class SubscribersConversion:
    """
    Converts one database. The caller opens the transaction, so a failure changes nothing.
    """

    def __init__(self, connection: sqlite3.Connection, date_format: str, new_prompt_id: Callable[[], int]) -> None:
        """
        :param date_format: format of the stored survey dates
        :param new_prompt_id: returns a prompt ID that is not used yet
        """
        self.connection = connection
        self.date_format = date_format
        self.new_prompt_id = new_prompt_id
        self.numbers: dict[int, int] = {}     # chat id -> number of the current subscription
        self.registered: dict[int, str] = {}  # chat id -> time of the current subscription

    def run(self) -> None:
        self._update_old_table()
        self._convert_subscriptions()
        self._convert_survey_dates()
        self._add_start_links()
        self._add_sending_times()
        self._convert_reminders()
        self.connection.execute(f"DROP TABLE {OLD_TABLE}")

    def _update_old_table(self) -> None:
        """
        Bring the table of versions before v3.0.0 to the last format it had.
        """
        columns = {row["name"] for row in self.connection.execute(f"PRAGMA table_info({OLD_TABLE})")}
        if "survey" not in columns:
            for statement in MIGRATE_SUBSCRIBERS_TO_SURVEYS:
                self.connection.execute(statement)
            columns = {row["name"] for row in self.connection.execute(f"PRAGMA table_info({OLD_TABLE})")}
            columns.discard("state")  # just created with the state 'open' for every date
        if "state" not in columns:
            self._add_missing_state()

    def _add_missing_state(self) -> None:
        existing = {row["name"] for row in self.connection.execute(f"PRAGMA table_info({OLD_TABLE})")}
        for column, statement in SUBSCRIBERS_MIGRATION_COLUMNS.items():
            if column not in existing:
                self.connection.execute(statement)
        self.connection.execute(SET_PAST_DATES_UNKNOWN, (datetime.now().strftime(self.date_format),))

    def _convert_subscriptions(self) -> None:
        """
        Whoever has rows in the old table is subscribed; everyone else in 'participants' has
        unsubscribed. Of several subscriptions, only the last one is known.
        """
        subscribed = {
            row["chat_id"]: row["condition"]
            for row in self.connection.execute(
                f"SELECT chat_id, MIN(condition) AS condition FROM {OLD_TABLE} GROUP BY chat_id")
        }
        participants = {row["chat_id"]: row for row in self.connection.execute("SELECT * FROM participants")}
        now = datetime.now().astimezone().isoformat(timespec="seconds")

        for chat_id in sorted({*subscribed, *participants}):
            participant = participants.get(chat_id)
            first = participant["first_registered_at"] if participant else None
            last = participant["last_registered_at"] if participant else None
            condition = subscribed.get(chat_id)
            if condition is None and participant is not None:
                condition = participant["condition"]
            ended = None
            if chat_id not in subscribed:
                ended = (participant["unsubscribed_at"] if participant else None) or last or now
            number = 2 if first and last and first != last else 1
            self.registered[chat_id] = last or ""

            # only if the database was already converted once and then used with an old version again
            known = self.connection.execute(SELECT_LAST_SUBSCRIPTION, (chat_id,)).fetchone()
            if known is not None:
                if chat_id not in subscribed or known["unsubscribed_at"] is None:
                    self.numbers[chat_id] = known["number"]
                    continue
                number = known["number"] + 1

            self.numbers[chat_id] = number
            self.connection.execute(
                "INSERT INTO subscriptions (chat_id, number, condition, subscribed_at, unsubscribed_at) "
                "VALUES (?, ?, ?, ?, ?)", (chat_id, number, condition, last, ended))

    def _insert_prompt(self, chat_id: int, kind: str, survey: str, condition: int, date: str, state: str) -> int:
        prompt = self.new_prompt_id()
        self.connection.execute(
            INSERT_PROMPT, (prompt, chat_id, self.numbers[chat_id], kind, survey, condition, date, state))
        return prompt

    def _convert_survey_dates(self) -> None:
        rows = self.connection.execute(
            f"SELECT * FROM {OLD_TABLE} WHERE type!=? ORDER BY date, chat_id", (REMINDER,)).fetchall()
        for row in rows:
            self._insert_prompt(row["chat_id"], row["type"], row["survey"], row["condition"], row["date"], row["state"])

    def _messages_of_current_subscription(self) -> dict[tuple[int, str], list[sqlite3.Row]]:
        """
        (chat id, message type) -> messages sent since the last subscription, oldest first
        """
        messages: dict[tuple[int, str], list[sqlite3.Row]] = defaultdict(list)
        for row in self.connection.execute("SELECT * FROM outbound_messages ORDER BY id"):
            since = self.registered.get(row["chat_id"])
            if since and datetime.fromisoformat(row["sent_at"]) >= datetime.fromisoformat(since):
                messages[(row["chat_id"], row["message_type"])].append(row)
        return messages

    def _local_date(self, sent_at: str) -> str:
        return datetime.fromisoformat(sent_at).astimezone().strftime(self.date_format)

    def _set_sent(self, prompt: int, survey: str, message: sqlite3.Row) -> None:
        self.connection.execute(
            "UPDATE prompts SET sent_at=?, message_id=?, sent_survey=? WHERE prompt=?",
            (message["sent_at"], message["message_id"], survey, prompt))

    def _add_start_links(self) -> None:
        """
        The start links were not in the old table, but in the list of sent messages. The first one
        after the subscription is the start link, later ones were sent again after a reminder.
        """
        conditions = {row["chat_id"]: row["condition"] for row in self.connection.execute("SELECT * FROM subscriptions")}
        for (chat_id, message_type), messages in self._messages_of_current_subscription().items():
            kind, _, survey = message_type.partition(":")
            # already there if the database was converted before and then used with an old version again
            known = self.connection.execute(
                "SELECT 1 FROM prompts WHERE chat_id=? AND subscription=? AND type=? AND survey=?",
                (chat_id, self.numbers[chat_id], kind, survey)).fetchone()
            if kind == START and survey and known is None:
                prompt = self._insert_prompt(chat_id, START, survey, conditions[chat_id] or 0,
                                             self._local_date(messages[0]["sent_at"]), DeliveryState.SENT.value)
                self._set_sent(prompt, survey, messages[0])

    def _add_sending_times(self) -> None:
        """
        The old table did not say when a date was sent. The list of sent messages does, but it
        does not distinguish planned links from links requested with /survey or sent again after
        a reminder. The times are therefore only taken over when the numbers match exactly.
        """
        for (chat_id, message_type), messages in self._messages_of_current_subscription().items():
            kind, _, survey = message_type.partition(":")
            if kind not in (DAILY, END) or not survey:
                continue
            prompts = self.connection.execute(
                "SELECT prompt FROM prompts WHERE chat_id=? AND type=? AND survey=? AND state='sent' ORDER BY date",
                (chat_id, kind, survey)).fetchall()
            if len(prompts) == len(messages):
                for prompt, message in zip(prompts, messages):
                    self._set_sent(prompt["prompt"], survey, message)

    def _convert_reminders(self) -> None:
        """
        A reminder belongs to a prompt now. The old table only named its survey, so the last
        reminder is given to the last link sent before it, the second to last to the link before...
        """
        reminders: dict[tuple[int, str], list[sqlite3.Row]] = defaultdict(list)
        for row in self.connection.execute(
                f"SELECT * FROM {OLD_TABLE} WHERE type=? ORDER BY date DESC", (REMINDER,)):
            reminders[(row["chat_id"], row["survey"])].append(row)

        for (chat_id, survey), rows in reminders.items():
            candidates = [
                (row["prompt"], row["date"]) for row in self.connection.execute(
                    "SELECT prompt, date FROM prompts WHERE chat_id=? AND survey=? AND state IN ('sent', 'unknown') "
                    "ORDER BY date DESC", (chat_id, survey))
            ]
            for row in rows:
                while candidates and candidates[0][1] > row["date"]:
                    candidates.pop(0)
                if candidates:
                    prompt = candidates.pop(0)[0]
                else:  # the link itself is not known, but the reminder must not get lost
                    prompt = self._insert_prompt(
                        chat_id, END, survey, row["condition"], row["date"], DeliveryState.UNKNOWN.value)
                self.connection.execute(
                    "UPDATE prompts SET reminder_date=?, reminder_state=? WHERE prompt=?",
                    (row["date"], row["state"], prompt))
