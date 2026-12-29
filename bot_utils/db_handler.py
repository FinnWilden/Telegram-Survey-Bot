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
"""
from __future__ import annotations

import logging
import random
import sqlite3

from collections.abc import Sequence
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import TypedDict

from bot_utils.bot_enums import DeliveryState, SurveyType
from bot_utils.conditions import generate_code
from bot_utils.config import MAX_PARTICIPANT_NUMBER_DIGITS
from bot_utils.db_migration import SubscribersConversion, has_old_table
from bot_utils.message_types import DAILY, START
from bot_utils.participant_changes import TIME_ZONE, WAKEUP_TIME, WORK_START, WORKING_DAYS, MovedPrompt
from bot_utils.prompts import FIRST_PROMPT_ID, LAST_PROMPT_ID, REQUEST, SURVEY_DATE_FORMAT, Clock, Prompt
from bot_utils.randomisation import draw_within
from bot_utils.sql_statements import *
from bot_utils.weekdays import format_weekdays, parse_weekdays

from bot_utils.logging_strings import *

DB_FILE = Path("db") / "userIdDb.db"

# Format of messages.sent_at and messages.delete_at; sorts like the time it describes.
MESSAGE_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"

# (chat id, message id, sent at or None for entries from older versions)
TrackedMessage = tuple[int, int, "datetime | None"]

# Up to this range size the free participant numbers are listed and one is chosen;
# for larger ranges random numbers are drawn until a free one is found.
FREE_NUMBER_ENUMERATION_LIMIT = 100_000

# Tables that keep their rows when a new survey is started: the messages the bot still has
# to delete, so links of the closed survey disappear as planned (they are forgotten after 48 hours,
# see forget_former_participants), and the generated codes, because
# the links in the survey tool stay the same.
SURVEY_RESET_KEPT_TABLES = {"messages", "link_codes"}


class DashboardSummary(TypedDict):
    total_participants: int
    active_participants: int
    finished_participants: int
    unsubscribed_participants: int
    first_registration: str | None
    last_registration: str | None
    message_counts: dict[str, int]


class ParticipantOverview(TypedDict):
    chat_id: int
    first_registered_at: str | None
    last_registered_at: str | None
    is_active: bool
    status: str
    condition: int | None
    wakeup_time: str | None
    working_days: str | None
    work_start: str | None
    time_offset: int | None
    participant_number: str | None
    message_count: int
    last_message_at: str | None


class OutboundMessageOverview(TypedDict):
    chat_id: int
    message_type: str
    sent_at: str


class DbHandler:
    """
    A class for all interactions to the SQLite Database,
    which stores the chat-ids, message-ids and other information to address the users.
    """
    logger: logging.Logger

    def __init__(self) -> None:
        """
        Creates a connection to the SQLite Database-file and
        create, if not exist, all needed tables.
        """
        self.logger = logging.getLogger(__name__)
        DB_FILE.parent.mkdir(parents=True, exist_ok=True)

        self._save_copy_before_conversion()
        with self.create_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")  # a conversion happens completely or not at all
            self.create_table(connection, CREATE_TABLE_PROMPTS)
            self.create_table(connection, CREATE_TABLE_PROBLEM_REPORTS)
            self.create_table(connection, CREATE_TABLE_PROBLEM_REPORT_MESSAGES)
            self.create_table(connection, CREATE_TABLE_PROBLEM_REPORT_ANSWERS)
            self.create_table(connection, CREATE_TABLE_SUBSCRIPTIONS)
            for statement in CREATE_INDEXES_PROMPTS:
                self.create_table(connection, statement)
            self.create_table(connection, CREATE_TABLE_MESSAGES)
            self.create_table(connection, CREATE_TABLE_OFFSETS)
            self.create_table(connection, CREATE_TABLE_PARTICIPANT_CHANGES)
            self.create_table(connection, CREATE_TABLE_STATUS_UPDATES)
            self.create_table(connection, CREATE_TABLE_PARTICIPANTS)
            self.create_table(connection, CREATE_TABLE_OUTBOUND_MESSAGES)
            self.create_table(connection, CREATE_TABLE_PARTICIPANT_NUMBERS)
            self.create_table(connection, CREATE_TABLE_CONDITION_ASSIGNMENTS)
            self.create_table(connection, CREATE_TABLE_LINK_CODES)
            self.create_table(connection, CREATE_INDEX_OUTBOUND_MESSAGES_CHAT_ID)
            self._migrate_participants_table(connection)
            self._add_missing_columns(connection, "messages", MESSAGE_MIGRATION_COLUMNS)
            self._add_missing_columns(connection, "prompts", PROMPT_MIGRATION_COLUMNS)
            if has_old_table(connection):
                SubscribersConversion(
                    connection, SURVEY_DATE_FORMAT, lambda: self._new_prompt_id(connection)).run()
            connection.execute(BACKFILL_PARTICIPANTS)
            connection.execute(BACKFILL_PARTICIPANT_CONDITIONS)
            connection.commit()

    @staticmethod
    def _add_missing_columns(connection: sqlite3.Connection, table: str, columns: dict[str, str]) -> None:
        """
        Add columns that were introduced after a table was first created.
        """
        existing_columns = {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}
        for column, statement in columns.items():
            if column not in existing_columns:
                connection.execute(statement)

    def _save_copy_before_conversion(self) -> None:
        """
        Save a copy of a database of an older version before it is converted, so nothing is lost
        if someone wants to go back to that version.
        """
        if not DB_FILE.exists():
            return
        connection = self.create_connection()
        try:
            if not has_old_table(connection):
                return
            label = f"before_update_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}"
            copy = sqlite3.connect(self.archive_file(label))
            try:
                connection.backup(copy)
            finally:
                copy.close()
        finally:
            connection.close()
        self.logger.info(DB_CONVERTED.format(self.archive_file(label)))

    @staticmethod
    def _migrate_participants_table(connection: sqlite3.Connection) -> None:
        """
        Add columns introduced after the participants table was first created.
        """
        existing_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(participants)")
        }
        for column, statement in PARTICIPANT_MIGRATION_COLUMNS.items():
            if column not in existing_columns:
                connection.execute(statement)

    @staticmethod
    def create_connection() -> sqlite3.Connection:
        """
        Creates a connection to the SQLite Database-file.

        :return: the Connection instance
        """
        conn = sqlite3.connect(DB_FILE, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def create_table(self, conn: sqlite3.Connection, command: str) -> None:
        """
        Creates a new table if it not already exists.

        :param conn: The database Connection instance
        :param command: The SQL-command string
        :return: None
        """
        try:
            conn.execute(command)
        except sqlite3.Error:
            self.logger.exception("Could not create database table")
            raise

    # ------------------------------------------------------------------
    # Subscriptions
    # ------------------------------------------------------------------

    def _running_subscription(self, connection: sqlite3.Connection, chat_id: int, condition: int) -> int:
        """
        The number of the participant's running subscription; a new one begins if there is none.
        """
        row = connection.execute(SELECT_LAST_SUBSCRIPTION, (chat_id,)).fetchone()
        if row is not None and row["unsubscribed_at"] is None:
            return row["number"]
        number = 1 if row is None else row["number"] + 1
        connection.execute(INSERT_SUBSCRIPTION, (chat_id, number, condition, None))
        return number

    def is_already_subscribed(self, chat_id: int) -> bool:
        """
        Returns if the given chat id is already subscribed.

        :param chat_id: The chat id to check
        :return: if the chat id is already subscribed (bool)
        """
        with self.create_connection() as connection:
            row = connection.execute(SELECT_LAST_SUBSCRIPTION, (chat_id,)).fetchone()
        return row is not None and row["unsubscribed_at"] is None

    def get_condition(self, chat_id: int) -> int:
        """
        Returns the condition of a participant who is subscribed.

        :param chat_id: The chat id
        :raises LookupError: when nobody with this chat id is subscribed
        :return: The condition (int)
        """
        with self.create_connection() as connection:
            row = connection.execute(SELECT_LAST_SUBSCRIPTION, (chat_id,)).fetchone()
        if row is None or row["unsubscribed_at"] is not None:
            raise LookupError(f"No subscriber found for chat_id={chat_id}")
        return row["condition"]

    def unsubscribe(self, chat_id: int) -> None:
        """
        Ends the subscription of a participant. Nothing is deleted from the delivery protocol:
        prompts and reminders that are still to come are marked as cancelled.

        :param chat_id: The chat id
        :return: None
        """
        now = self._timestamp_now()
        with self.create_connection() as connection:
            connection.execute(MARK_PARTICIPANT_UNSUBSCRIBED, (now, chat_id))
            connection.execute(END_SUBSCRIPTION, (now, chat_id))
            connection.execute(CANCEL_PROMPTS + OF_CHAT, (chat_id,))
            connection.execute(CANCEL_REMINDERS + OF_CHAT, (chat_id,))
            connection.execute(DELETE_MESSAGE, (chat_id,))
            connection.commit()

    def remove_participant(self, chat_id: int) -> bool:
        """
        Ends the subscription of a participant on behalf of the study team. The person cannot subscribe
        again until unblock_participant().

        :return: False if the person was not subscribed; then nothing changes
        """
        if not self.is_already_subscribed(chat_id):
            return False
        self.unsubscribe(chat_id)
        with self.create_connection() as connection:
            connection.execute(MARK_PARTICIPANT_REMOVED, (self._timestamp_now(), chat_id))
            connection.commit()
        return True

    def is_blocked(self, chat_id: int) -> bool:
        """
        True if the study team ended the subscription and has not allowed a new one.
        """
        with self.create_connection() as connection:
            return connection.execute(SELECT_IS_BLOCKED, (chat_id,)).fetchone() is not None

    def unblock_participant(self, chat_id: int) -> bool:
        """
        :return: False if the person was not blocked
        """
        with self.create_connection() as connection:
            changed = connection.execute(UNBLOCK_PARTICIPANT, (chat_id,)).rowcount > 0
            connection.commit()
        return changed

    def unsubscribe_all(self) -> None:
        """
        Ends the subscriptions of all participants, like unsubscribe().

        :return: None
        """
        now = self._timestamp_now()
        with self.create_connection() as connection:
            connection.execute(MARK_ALL_PARTICIPANTS_UNSUBSCRIBED, (now,))
            connection.execute(END_ALL_SUBSCRIPTIONS, (now,))
            connection.execute(CANCEL_PROMPTS)
            connection.execute(CANCEL_REMINDERS)
            connection.commit()

    # ------------------------------------------------------------------
    # Prompts (delivery protocol)
    # ------------------------------------------------------------------

    @staticmethod
    def _new_prompt_id(connection: sqlite3.Connection) -> int:
        """
        A random prompt ID that no other prompt has. Call it inside of a transaction.
        """
        while True:
            prompt = random.randint(FIRST_PROMPT_ID, LAST_PROMPT_ID)
            if connection.execute(SELECT_PROMPT_EXISTS, (prompt,)).fetchone() is None:
                return prompt

    def _insert_prompts(
        self,
        chat_id: int,
        kind: str,
        entries: list[tuple[str, str, DeliveryState]],
        condition: int,
    ) -> list[Prompt]:
        """
        Add prompts to the running subscription of a participant. A date a survey already has is
        not added a second time.

        :param entries: (survey name, date, state) of each prompt
        """
        with self.create_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            prompts = self._add_prompts(connection, chat_id, kind, entries, condition)
            connection.commit()
        return prompts

    def _add_prompts(self, connection: sqlite3.Connection, chat_id: int, kind: str,
                     entries: list[tuple[str, str, DeliveryState]], condition: int) -> list[Prompt]:
        prompts = []
        subscription = self._running_subscription(connection, chat_id, condition)
        known: dict[str, set[str]] = {}
        for survey_name, date_str, state in entries:
            if kind != REQUEST:
                if survey_name not in known:
                    rows = connection.execute(SELECT_PROMPT_DATES, (chat_id, subscription, kind, survey_name))
                    known[survey_name] = {row["date"] for row in rows}
                if date_str in known[survey_name]:
                    continue
                known[survey_name].add(date_str)
            prompt = Prompt(self._new_prompt_id(connection), chat_id, kind, survey_name, condition, date_str)
            connection.execute(INSERT_PROMPT, (
                prompt.id, chat_id, subscription, kind, survey_name, condition, date_str, state.value))
            prompts.append(prompt)
        return prompts

    def insert_survey_dates(
        self,
        chat_id: int,
        survey_type: SurveyType,
        survey_name: str,
        date_list: list[datetime],
        condition: int,
        skip_until: datetime | None = None,
    ) -> None:
        """
        Inserts the planned dates of a daily or end survey for a participant.

        :param chat_id: The chat id of the new subscriber
        :param survey_type: DAILY or END
        :param survey_name: The name of the survey in the config
        :param date_list: The dates and times of the survey
        :param condition: The condition number
        :param skip_until: Dates up to this time are stored as skipped and never sent; used for
            dates that are already over when the participant subscribes
        :return: None
        """
        self.logger.debug(DB_INSERT_SUBSCRIBER_ENTRY)

        entries = []
        for moment in date_list:
            date_str = moment.strftime(SURVEY_DATE_FORMAT)
            self.logger.debug(DB_INSERT_SUBSCRIBER_ENTRY_DATA.format(chat_id, date_str, survey_name, condition))
            skipped = skip_until is not None and moment <= skip_until
            entries.append((survey_name, date_str, DeliveryState.SKIPPED if skipped else DeliveryState.OPEN))
        self._insert_prompts(chat_id, survey_type.name, entries, condition)

    def add_start_prompts(self, chat_id: int, survey_names: list[str], condition: int) -> list[Prompt]:
        """
        Adds the start surveys of a new subscriber, which are sent right away.
        """
        now = self._survey_date_now()
        return self._insert_prompts(
            chat_id, START, [(name, now, DeliveryState.OPEN) for name in survey_names], condition)

    def add_requested_prompt(self, chat_id: int, survey_name: str, condition: int) -> Prompt:
        """
        Adds a link that a participant requested with /survey. It counts as failed until
        set_prompt_sent() is called, because it is not sent later if this does not work.
        """
        [prompt] = self._insert_prompts(
            chat_id, REQUEST, [(survey_name, self._survey_date_now(), DeliveryState.FAILED)], condition)
        return prompt

    def query_open_prompts(self, date_str: str, survey_type: SurveyType, survey_name: str) -> list[Prompt]:
        """
        Query the prompts of a survey at a planned date that are still to be sent.

        :param date_str: The date string ("%Y-%m-%d-%H:%M")
        :param survey_type: DAILY or END
        :param survey_name: The name of the survey
        :return: one prompt per participant
        """
        with self.create_connection() as connection:
            rows = connection.execute(
                SELECT_OPEN_PROMPTS_AT, (date_str, survey_type.name, survey_name)).fetchall()
        return [Prompt.from_row(row) for row in rows]

    def query_open_start_prompts(self, chat_id: int | None = None) -> list[Prompt]:
        """
        Query the start links that are still to be sent, in the order of the config.

        :param chat_id: only those of this participant (default: of everyone)
        """
        with self.create_connection() as connection:
            rows = connection.execute(SELECT_OPEN_START_PROMPTS).fetchall()
        return [Prompt.from_row(row) for row in rows if chat_id is None or row["chat_id"] == chat_id]

    def query_survey_dates(self) -> list[tuple[datetime, str]]:
        """
        Query all dates of daily and end surveys that are still to be sent, to reschedule them
        after a restart.

        :return: list of (date, survey name), each pair once
        """
        with self.create_connection() as connection:
            rows = connection.execute(SELECT_OPEN_SURVEY_DATES).fetchall()
        return [(datetime.strptime(row["date"], SURVEY_DATE_FORMAT), row["survey"]) for row in rows]

    def draw_within(self, prompt: Prompt, probability: float, seed: int | None = None) -> tuple[Prompt, bool]:
        """
        Draw w for a prompt and store it. A prompt that already has a result keeps it, e.g. when the
        link is tried again after a network problem or a restart.

        :param probability: the probability of w = 1
        :param seed: see randomisation.draw_within()
        :return: the prompt with its result, True if it was drawn just now
        """
        with self.create_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(SELECT_DRAW, (prompt.id,)).fetchone()
            if row["draw"] is not None:
                return replace(prompt, within=row["draw"], probability=row["probability"]), False
            within = draw_within(probability, seed, connection.execute(COUNT_DRAWS).fetchone()["count"])
            connection.execute(SET_DRAW, (within, probability, self._timestamp_now(), prompt.id))
            connection.commit()
        return replace(prompt, within=within, probability=probability), True

    def set_prompt_url(self, prompt_id: int, url: str | None) -> None:
        """
        Store the complete link of a prompt, right before it is sent.
        """
        self._execute(SET_PROMPT_URL, (url, prompt_id))

    def set_prompt_sent(self, prompt_id: int, message_id: int, survey_name: str) -> None:
        """
        :param message_id: the Telegram message with the link
        :param survey_name: the survey whose link was sent
        """
        self._execute(SET_PROMPT_SENT, (self._timestamp_now(), message_id, survey_name, prompt_id))

    def set_prompt_state(self, prompt_ids: list[int], state: DeliveryState, error: str | None = None) -> None:
        """
        Store what happened to prompts that were not sent. Without an error text, an earlier one
        is kept.
        """
        now = self._timestamp_now()
        self._execute_many(SET_PROMPT_STATE, [(state.value, error, now, prompt_id) for prompt_id in prompt_ids])

    def set_unknown_surveys_missed(self, known_surveys: list[str], date_str: str) -> None:
        """
        Mark open prompts and reminders up to a date as missed if their survey is not one of the
        known ones, i.e. not in the config any more.
        """
        with self.create_connection() as connection:
            for row in connection.execute(SELECT_OPEN_SURVEYS).fetchall():
                if row["survey"] not in known_surveys:
                    values = (self._timestamp_now(), row["survey"], date_str)
                    connection.execute(SET_OPEN_PROMPTS_MISSED, values)
                    connection.execute(SET_OPEN_REMINDERS_MISSED, values)
            connection.commit()

    def set_prompt_resent(self, prompt_id: int, message_id: int) -> None:
        """
        Store that the link of a prompt was sent again after "No" to its reminder.
        """
        self._execute(SET_PROMPT_RESENT, (self._timestamp_now(), message_id, prompt_id))

    def set_link_deleted(self, chat_id: int, message_id: int) -> None:
        """
        Store that a message was deleted from the chat, if it contained the link of a prompt.
        """
        self._execute(SET_LINK_DELETED, (self._timestamp_now(), chat_id, message_id))

    def _execute(self, statement: str, values: tuple) -> None:
        self._execute_many(statement, [values])

    def _execute_many(self, statement: str, values: list[tuple]) -> None:
        with self.create_connection() as connection:
            connection.executemany(statement, values)
            connection.commit()

    # ------------------------------------------------------------------
    # Reminders of prompts
    # ------------------------------------------------------------------

    def plan_reminders(self, prompt_ids: list[int], date_str: str) -> None:
        """
        Plan the reminder of prompts whose link was sent.

        :param date_str: The reminder date ("%Y-%m-%d-%H:%M")
        """
        self._execute_many(SET_REMINDER_PLANNED, [(date_str, prompt_id) for prompt_id in prompt_ids])

    def query_reminders(self) -> dict[tuple[datetime, str], list[int]]:
        """
        Query all reminders that are still to be sent, to reschedule them after a restart.

        :return: (reminder date, survey name) -> prompt IDs
        """
        with self.create_connection() as connection:
            rows = connection.execute(SELECT_OPEN_REMINDERS).fetchall()

        reminders: dict[tuple[datetime, str], list[int]] = {}
        for row in rows:
            key = (datetime.strptime(row["reminder_date"], SURVEY_DATE_FORMAT), row["survey"])
            reminders.setdefault(key, []).append(row["prompt"])
        return reminders

    def query_open_reminders(self, prompt_ids: list[int]) -> list[Prompt]:
        """
        Those of the given prompts whose reminder is still to be sent. The reminders of participants
        who unsubscribed after the link are not included.
        """
        wanted = set(prompt_ids)
        with self.create_connection() as connection:
            rows = connection.execute(SELECT_OPEN_REMINDERS).fetchall()
        return [Prompt.from_row(row) for row in rows if row["prompt"] in wanted]

    def set_reminder_state(self, prompt_ids: list[int], state: DeliveryState) -> None:
        """
        Store what happened to the reminders of some prompts.
        """
        now = self._timestamp_now()
        if state == DeliveryState.SENT:
            self._execute_many(SET_REMINDER_SENT, [(now, prompt_id) for prompt_id in prompt_ids])
        else:
            self._execute_many(SET_REMINDER_STATE, [(state.value, now, prompt_id) for prompt_id in prompt_ids])

    def set_reminder_answer(self, chat_id: int, prompt_id: int, answer: str) -> None:
        """
        :param answer: "yes" or "no"
        """
        self._execute(SET_REMINDER_ANSWER, (answer, self._timestamp_now(), prompt_id, chat_id))

    def get_prompt_of_running_subscription(self, chat_id: int, prompt_id: int) -> Prompt:
        """
        Returns a prompt, for the "No" button of its reminder.

        :raises LookupError: when the participant has unsubscribed since then, or a new survey was started
        """
        return self._running_prompt(chat_id, "AND prompts.prompt=?", (prompt_id,))

    def get_prompt_by_reminder(self, chat_id: int, date_str: str, survey_name: str) -> Prompt:
        """
        Returns the prompt of a reminder question sent by v3.0.0, whose buttons name the reminder
        date and the survey instead of the prompt ID.

        :raises LookupError: see get_prompt_of_running_subscription
        """
        return self._running_prompt(
            chat_id, "AND prompts.reminder_date=? AND prompts.survey=?", (date_str, survey_name))

    def _running_prompt(self, chat_id: int, condition: str, values: tuple) -> Prompt:
        with self.create_connection() as connection:
            row = connection.execute(
                SELECT_PROMPT_OF_RUNNING_SUBSCRIPTION + condition, (chat_id, *values)).fetchone()
        if row is None:
            raise LookupError(f"No prompt of a running subscription found for chat_id={chat_id}: {values}")
        return Prompt.from_row(row)

    # ------------------------------------------------------------------
    # Starting a new survey
    # ------------------------------------------------------------------

    @staticmethod
    def archive_file(label: str) -> Path:
        """
        Where the database of a closed survey is saved, e.g. db/userIdDb_closed_2026-11-23_10-45.db.
        """
        return DB_FILE.with_name(f"{DB_FILE.stem}_{label}{DB_FILE.suffix}")

    def archive_and_reset(self, archive_file: Path) -> None:
        """
        Close the running survey: save a complete copy of the database as archive_file and empty
        it for a new survey with the same config.

        The remembered messages are kept, so links of the old survey are still deleted as planned;
        forget_former_participants removes them later.
        The copy is made with SQLite's backup function and compared with the original before
        anything is removed; if that fails, the database stays unchanged.

        :param archive_file: the file for the copy; must not exist yet
        """
        if archive_file.exists():
            raise FileExistsError(f"{archive_file} already exists")
        archive_file.parent.mkdir(parents=True, exist_ok=True)

        connection = self.create_connection()
        try:
            tables = [
                row["name"]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
                )
            ]

            # The bot calls this in its event loop without awaiting, so no participant data
            # can change between the copy and the reset.
            archive = sqlite3.connect(archive_file)
            try:
                connection.backup(archive)
                for table in tables:
                    original = connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
                    copied = archive.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
                    if original != copied:
                        raise sqlite3.DatabaseError(
                            f"copy of table {table} is incomplete ({copied} of {original} rows)"
                        )
            except Exception:
                connection.rollback()
                archive.close()
                archive_file.unlink(missing_ok=True)
                raise
            archive.close()

            for table in tables:
                if table not in SURVEY_RESET_KEPT_TABLES:
                    connection.execute(f'DELETE FROM "{table}"')
            if connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'sqlite_sequence'"
            ).fetchone():
                connection.execute("DELETE FROM sqlite_sequence")
            connection.commit()
        finally:
            connection.close()

        self.logger.info(DB_SURVEY_ARCHIVED.format(archive_file))

    def draw_condition(
        self,
        chat_id: int,
        count: int,
        block_size: int | None,
        rng: random.Random | None = None,
    ) -> tuple[int, int | None, bool]:
        """
        Return the condition of a participant in a study with the block 'conditions'; it is drawn
        when they subscribe for the first time and stays the same afterwards.

        With a block size, the condition is drawn among the places that are still free in the
        current block, so every complete block contains each condition equally often. Nobody can
        take the place of someone who unsubscribed. Without a block size, every condition has the
        same chance each time.

        :return: condition (from 0), block (from 1) or None, True if it was drawn just now
        """
        rng = rng or random
        with self.create_connection() as connection:
            # Lock the database so two subscriptions cannot take the same place.
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(SELECT_CONDITION_ASSIGNMENT, (chat_id,)).fetchone()
            if row is not None and row["condition"] < count:
                return row["condition"], row["block"], False

            condition, block, is_new = None, None, True
            earlier = connection.execute(SELECT_LAST_SUBSCRIPTION, (chat_id,)).fetchone()
            if row is None and earlier is not None and earlier["condition"] < count:
                # subscribed before the study got its block 'conditions'
                condition, is_new = earlier["condition"], False
            elif block_size is None:
                condition = rng.randrange(count)
            else:
                rows = connection.execute(SELECT_LAST_BLOCK).fetchall()
                block = rows[0]["block"] if rows else 1
                taken = {row["condition"]: row["participants"] for row in rows}
                places = self._free_places(taken, count, block_size)
                if not places:
                    block, places = block + 1, self._free_places({}, count, block_size)
                condition = rng.choice(places)
            connection.execute(UPSERT_CONDITION_ASSIGNMENT, (chat_id, condition, block, self._timestamp_now()))
            connection.commit()
        return condition, block, is_new

    @staticmethod
    def _free_places(taken: dict[int, int], count: int, block_size: int) -> list[int]:
        """
        The conditions of the free places of a block, e.g. [0, 1, 1].
        """
        return [
            condition for condition in range(count)
            for _ in range(block_size // count - taken.get(condition, 0))
        ]

    def complete_link_codes(self, kind: str, codes: dict[int, str | None]) -> dict[int, str]:
        """
        Fill in missing codes: with those generated earlier, or with new ones that are stored.

        :param kind: what the codes stand for, e.g. "condition"
        :param codes: value -> code of the config, or None if the bot is to generate it
        """
        used = {code for code in codes.values() if code is not None}
        result: dict[int, str] = {}
        created = False
        with self.create_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            stored = {row["value"]: row["code"] for row in connection.execute(SELECT_LINK_CODES, (kind,))}
            for value, code in codes.items():
                if code is None:
                    code = stored.get(value)
                    if code is None or code in used:  # the config uses it for another value now
                        code = generate_code(used | set(stored.values()))
                        connection.execute(UPSERT_LINK_CODE, (kind, value, code, self._timestamp_now()))
                        created = True
                    used.add(code)
                result[value] = code
            connection.commit()
        if created:
            self.logger.info(LINK_CODES_CREATED.format(kind))
        return result

    def is_participant(self, chat_id: int) -> bool:
        """
        True if this person has ever subscribed, also when they have unsubscribed since then.
        """
        with self.create_connection() as connection:
            return connection.execute(SELECT_IS_PARTICIPANT, (chat_id,)).fetchone() is not None

    def count_other_participants(self, chat_id: int) -> int:
        """
        How many other people have ever subscribed.
        """
        with self.create_connection() as connection:
            return connection.execute(COUNT_OTHER_PARTICIPANTS, (chat_id,)).fetchone()["count"]

    @staticmethod
    def _timestamp_now() -> str:
        return datetime.now().astimezone().isoformat(timespec="seconds")

    @staticmethod
    def _survey_date_now() -> str:
        """
        The current time in the format of the stored survey dates.
        """
        return datetime.now().strftime(SURVEY_DATE_FORMAT)

    @staticmethod
    def _participant_status(is_active: bool, has_open_survey_dates: bool, is_removed: bool = False) -> str:
        """
        "active": subscribed and still has survey dates ahead,
        "finished": subscribed, but all survey dates (incl. end reminders) are over,
        "unsubscribed": sent /unsubscribe or was unsubscribed by the operator,
        "removed": unsubscribed by the study team, see remove_participant().

        Finished participants still count as subscribed, so they cannot subscribe again.
        """
        if not is_active:
            return "removed" if is_removed else "unsubscribed"
        return "active" if has_open_survey_dates else "finished"

    def register_participant(
        self,
        chat_id: int,
        condition: int | None = None,
        wakeup_time: str | None = None,
        working_days: str | None = None,
        work_start: str | None = None,
    ) -> None:
        """
        Record a completed subscription while retaining the participant's history.

        :param chat_id: The chat id
        :param condition: The condition the participant was assigned to
        :param wakeup_time: The wake-up time entered by the participant (HH:MM)
        :param working_days: The working days the participant chose, e.g. "Mon,Tue,Fri"
        :param work_start: The usual start of work entered by the participant (HH:MM)
        """
        timestamp = self._timestamp_now()
        with self.create_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            number = self._running_subscription(connection, chat_id, 0 if condition is None else condition)
            connection.execute(COMPLETE_SUBSCRIPTION, (condition, timestamp, chat_id, number))
            connection.execute(
                UPSERT_PARTICIPANT,
                (chat_id, timestamp, timestamp, condition, wakeup_time, working_days, work_start),
            )
            connection.commit()

    def get_participant_number(self, chat_id: int) -> str | None:
        """
        Return the participant number of a chat id as used in links, or None if none was assigned yet.
        """
        with self.create_connection() as connection:
            row = connection.execute(SELECT_PARTICIPANT_NUMBER, (chat_id,)).fetchone()

        return None if row is None else row["code"]

    def find_participant(self, number: str) -> tuple[int, str] | None:
        """
        The participant with this number, however it is typed, e.g. "p42" for "P00042".

        :return: (chat ID, participant number as in the links), or None if nobody has the number
        """
        digits = int(number) if number.isascii() and number.isdigit() and len(number) < 19 else None
        with self.create_connection() as connection:
            row = connection.execute(SELECT_PARTICIPANT_WITH_NUMBER, {"text": number, "number": digits}).fetchone()
        return None if row is None else (row["chat_id"], row["code"])

    def count_participant_numbers(self) -> int:
        """
        Return how many participant numbers have been assigned.
        """
        with self.create_connection() as connection:
            row = connection.execute(COUNT_PARTICIPANT_NUMBERS).fetchone()

        return row["used_count"]

    def assign_participant_number(
        self,
        chat_id: int,
        digits: int,
        rng: random.Random | None = None,
        start: int | None = None,
        prefix: str = "",
    ) -> str:
        """
        Return the participant's permanent number, assigning a new one if necessary.

        Without 'start', a new number is drawn at random among the numbers with 'digits' digits
        (leading zeros included, e.g. 00042) that no other participant has. When all of them are
        taken, the number gets one more digit, so the number of participants is unlimited. With
        'start', participants get the numbers from there on, one after the other, filled with
        leading zeros up to 'digits' digits.

        The number is stored exactly as it appears in the links and never released, so it stays
        the same after unsubscribing, re-subscribing, restarts and changes of the settings.

        :param prefix: text in front of the number, e.g. "P" for P00042
        :return: The participant number as used in the links
        """
        rng = rng or random
        with self.create_connection() as connection:
            # Lock the database so two subscriptions cannot get the same number.
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(SELECT_PARTICIPANT_NUMBER, (chat_id,)).fetchone()
            if row is not None:
                return row["code"]

            while True:
                if start is None:
                    number = self._random_number(connection, digits, rng)
                else:
                    number = connection.execute(SELECT_NEXT_PARTICIPANT_NUMBER, {"start": start}).fetchone()["number"]
                code = prefix + str(number).zfill(digits)
                # after a change of the prefix, different numbers can look the same, e.g. "1" + "23"
                if connection.execute(SELECT_PARTICIPANT_NUMBER_CODE, (code,)).fetchone() is None:
                    break
                start = None if start is None else number + 1
            connection.execute(INSERT_PARTICIPANT_NUMBER, (chat_id, number, code, self._timestamp_now()))
            connection.commit()

        logging.info(PARTICIPANT_NUMBER_ASSIGNED.format(chat_id, code))
        return code

    def _random_number(self, connection: sqlite3.Connection, digits: int, rng: random.Random) -> int:
        """
        A random number with at least 'digits' digits that nobody has.
        """
        for length in range(digits, MAX_PARTICIPANT_NUMBER_DIGITS + 1):
            # the first length also covers the numbers that need leading zeros
            min_number = 1 if length == digits else 10 ** (length - 1)
            max_number = 10 ** length - 1
            used_numbers = {
                used_row["number"]
                for used_row in connection.execute(SELECT_PARTICIPANT_NUMBERS_IN_RANGE, (min_number, max_number))
            }
            number = self._draw_free_number(used_numbers, min_number, max_number, rng)
            if number is not None:
                return number
            logging.warning(PARTICIPANT_NUMBERS_LENGTH_FULL.format(length, length + 1))
        raise RuntimeError("No participant number with up to %d digits left" % MAX_PARTICIPANT_NUMBER_DIGITS)

    def assign_missing_participant_numbers(self, digits: int, start: int | None = None, prefix: str = "") -> None:
        """
        Give a number to participants who have none yet, because they subscribed with an older
        version and the links of their study do not contain the number. The analysis files need it.
        """
        with self.create_connection() as connection:
            chat_ids = [row["chat_id"] for row in connection.execute(SELECT_CHATS_WITHOUT_NUMBER)]
        for chat_id in chat_ids:
            self.assign_participant_number(chat_id, digits, start=start, prefix=prefix)

    @staticmethod
    def _draw_free_number(
        used_numbers: set[int],
        min_number: int,
        max_number: int,
        rng: random.Random,
    ) -> int | None:
        range_size = max_number - min_number + 1
        if len(used_numbers) >= range_size:
            return None

        if range_size <= FREE_NUMBER_ENUMERATION_LIMIT:
            free_numbers = [number for number in range(min_number, max_number + 1) if number not in used_numbers]
            return rng.choice(free_numbers)

        while True:
            number = rng.randint(min_number, max_number)
            if number not in used_numbers:
                return number

    def record_outbound_message(self, chat_id: int, message_id: int, message_type: str) -> None:
        """
        Keep a permanent record of a successfully sent bot message.
        """
        with self.create_connection() as connection:
            connection.execute(
                INSERT_OUTBOUND_MESSAGE,
                (chat_id, message_id, message_type, self._timestamp_now()),
            )
            connection.commit()

    def get_dashboard_summary(self) -> DashboardSummary:
        """
        Return persistent participant and outbound-message counts for the console.
        """
        with self.create_connection() as connection:
            summary_row = connection.execute(SELECT_PARTICIPANT_SUMMARY, {"now": self._survey_date_now()}).fetchone()
            message_rows = connection.execute(SELECT_OUTBOUND_MESSAGE_COUNTS).fetchall()

        return {
            "total_participants": summary_row["total_participants"],
            "active_participants": summary_row["active_participants"],
            "finished_participants": summary_row["finished_participants"],
            "unsubscribed_participants": summary_row["unsubscribed_participants"],
            "first_registration": summary_row["first_registration"],
            "last_registration": summary_row["last_registration"],
            "message_counts": {
                row["message_type"]: row["message_count"]
                for row in message_rows
            },
        }

    def get_participant_overview(self) -> list[ParticipantOverview]:
        """
        Return all known participants with their message totals and latest delivery.
        """
        with self.create_connection() as connection:
            rows = connection.execute(SELECT_PARTICIPANT_OVERVIEW, {"now": self._survey_date_now()}).fetchall()

        return [
            {
                "chat_id": row["chat_id"],
                "first_registered_at": row["first_registered_at"],
                "last_registered_at": row["last_registered_at"],
                "is_active": bool(row["is_active"]),
                "status": self._participant_status(bool(row["is_active"]), bool(row["has_open_survey_dates"])),
                "condition": row["condition"],
                "wakeup_time": row["wakeup_time"],
                "working_days": row["working_days"],
                "work_start": row["work_start"],
                "time_offset": row["time_offset"],
                "participant_number": row["participant_number"],
                "message_count": row["message_count"],
                "last_message_at": row["last_message_at"],
            }
            for row in rows
        ]

    def get_analysis_data(self) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
        """
        Return all participants, all prompts, all problem reports and all changes by participants for the
        files for the data analysis, as they are at the same moment. Participants need a number, see assign_missing_participant_numbers().
        """
        with self.create_connection() as connection:
            connection.execute("BEGIN")  # both queries see the same state of the database
            participants = connection.execute(
                SELECT_ANALYSIS_PARTICIPANTS, {"now": self._survey_date_now()}).fetchall()
            prompts = connection.execute(SELECT_ANALYSIS_PROMPTS).fetchall()
            reports = connection.execute(SELECT_PROBLEM_REPORTS + ORDER_OF_PROBLEM_REPORTS).fetchall()
            answers = connection.execute(SELECT_PROBLEM_REPORT_ANSWERS).fetchall()
            changes = connection.execute(SELECT_PARTICIPANT_CHANGES).fetchall()
            connection.commit()
        return [
            {**row, "status": self._participant_status(
                bool(row["is_active"]), bool(row["has_open_survey_dates"]), row["removed_at"] is not None)}
            for row in map(dict, participants)
        ], [dict(row) for row in prompts], [
            {**dict(row), "answers": [answer["answer"] for answer in answers if answer["report"] == row["number"]]}
            for row in reports
        ], [dict(row) for row in changes]

    def add_problem_report(self, chat_id: int, description: str, photo: str | None = None) -> int:
        """
        Stores the report of a technical problem.

        :param photo: Telegram's ID of the screenshot
        :return: the number of the report
        """
        with self.create_connection() as connection:
            return connection.execute(
                INSERT_PROBLEM_REPORT, (chat_id, self._timestamp_now(), chat_id, description, photo)).lastrowid

    def count_problem_reports(self, chat_id: int, day: date) -> int:
        """
        How many problems a person reported on a day of the computer's calendar.
        """
        with self.create_connection() as connection:
            rows = connection.execute(SELECT_PROBLEM_REPORT_TIMES, (chat_id,)).fetchall()
        return sum(datetime.fromisoformat(row["reported_at"]).astimezone().date() == day for row in rows)

    def get_open_problem_reports(self) -> list[dict]:
        """
        The reports that were not sent to the group of the study team yet, oldest first.
        """
        with self.create_connection() as connection:
            rows = connection.execute(
                SELECT_PROBLEM_REPORTS + IS_OPEN_PROBLEM_REPORT + ORDER_OF_PROBLEM_REPORTS).fetchall()
        return [dict(row) for row in rows]

    def get_recent_links(self, chat_id: int, until: str, limit: int) -> list[dict]:
        """
        The last survey links a person got before a time, newest first, with 'survey' and 'sent_at'.
        """
        with self.create_connection() as connection:
            return [dict(row) for row in connection.execute(SELECT_RECENT_LINKS, (chat_id, until, limit))]

    def set_problem_report_forwarded(self, number: int, group_id: int, message_ids: list[int]) -> None:
        """
        Stores that a report was sent to the group, and which messages belong to it.
        """
        with self.create_connection() as connection:
            connection.execute(SET_PROBLEM_REPORT_FORWARDED, (self._timestamp_now(), number))
            connection.executemany(
                INSERT_PROBLEM_REPORT_MESSAGE, [(group_id, message_id, number) for message_id in message_ids])

    def find_problem_report(self, group_id: int, message_id: int) -> dict | None:
        """
        The report a message in the group belongs to, with 'number' and 'chat_id'.
        """
        with self.create_connection() as connection:
            row = connection.execute(SELECT_PROBLEM_REPORT_BY_MESSAGE, (group_id, message_id)).fetchone()
        return None if row is None else dict(row)

    def add_problem_report_answer(self, number: int, answer: str) -> None:
        """
        Stores an answer that reached the person who sent the report.
        """
        with self.create_connection() as connection:
            connection.execute(INSERT_PROBLEM_REPORT_ANSWER, (number, self._timestamp_now(), answer))

    # ------------------------------------------------------------------
    # Status updates for the study team
    # ------------------------------------------------------------------

    def get_status_time(self, kind: str) -> datetime | None:
        """
        Until when everything of a kind was reported to the group, or None before the first time.
        """
        with self.create_connection() as connection:
            row = connection.execute(SELECT_STATUS_TIME, (kind,)).fetchone()
        return None if row is None else datetime.fromisoformat(row["reported_until"]).astimezone().replace(tzinfo=None)

    def set_status_time(self, kind: str, until: datetime) -> None:
        self._execute(SET_STATUS_TIME, (kind, self._with_time_zone(until)))

    @staticmethod
    def _with_time_zone(value: datetime) -> str:
        """
        A time on the computer's clock, in the format of _timestamp_now()
        """
        return value.astimezone().isoformat(timespec="seconds")

    def _period(self, since: datetime, until: datetime) -> dict[str, str]:
        return {"since": self._with_time_zone(since), "until": self._with_time_zone(until)}

    def get_study_events(self, since: datetime, until: datetime) -> dict:
        """
        How often something happened after 'since' and not later than 'until'.

        :return: "subscribed" and "unsubscribed" (numbers), "links" (one dict per survey, in the order in
            which they were sent), and "not_delivered", "withheld", "reminders" (survey -> number) and
            "changes" (setting -> number)
        """
        period = self._period(since, until)
        with self.create_connection() as connection:
            events = dict(connection.execute(COUNT_SUBSCRIPTIONS_IN_PERIOD, period).fetchone())
            events["links"] = [dict(row) for row in connection.execute(COUNT_LINKS_IN_PERIOD, period)]
            for name, statement in COUNT_IN_PERIOD.items():
                events[name] = dict(tuple(row) for row in connection.execute(statement, period))
        return events

    def get_undelivered(self, since: datetime, until: datetime) -> list[dict]:
        """
        The links and reminders that failed or were missed in a period.
        """
        with self.create_connection() as connection:
            return [dict(row) for row in connection.execute(SELECT_UNDELIVERED, self._period(since, until))]

    def query_all_coming_prompts(self, now: datetime) -> list[Prompt]:
        """
        The planned links of all participants whose date is still to come, the next one first.
        """
        with self.create_connection() as connection:
            rows = connection.execute(SELECT_ALL_COMING_PROMPTS, (now.strftime(SURVEY_DATE_FORMAT),)).fetchall()
        return [Prompt.from_row(row) for row in rows]

    def query_daily_prompts(self, start: datetime, end: datetime, now: datetime) -> list[Prompt]:
        """
        The planned daily links of a period, also those of today that were already skipped.
        """
        with self.create_connection() as connection:
            rows = connection.execute(SELECT_DAILY_PROMPTS_IN_PERIOD, {
                name: moment.strftime(SURVEY_DATE_FORMAT) for name, moment in
                (("start", start), ("end", end), ("now", now))}).fetchall()
        return [Prompt.from_row(row) for row in rows]

    def get_recipients(self, message_type: str) -> set[int]:
        """
        The participants who got a message of this type.
        """
        with self.create_connection() as connection:
            return {row["chat_id"] for row in connection.execute(SELECT_RECIPIENTS, (message_type,))}

    def get_clocks(self) -> dict[int, Clock]:
        """
        The time zone offset, wake-up time and start of work of every participant.
        """
        with self.create_connection() as connection:
            rows = connection.execute(SELECT_CLOCKS).fetchall()
        return {row["chat_id"]: Clock(
            row["offset"] or 0,
            *(datetime.strptime(row[name], "%H:%M").time() if row[name] else None for name in ("wakeup_time", "work_start")),
        ) for row in rows}

    def get_outbound_messages(self) -> list[dict]:
        """
        Return every sent bot message, oldest first, with the participant number if there is one.
        """
        with self.create_connection() as connection:
            rows = connection.execute(SELECT_ALL_OUTBOUND_MESSAGES).fetchall()

        return [
            {
                "sent_at": row["sent_at"],
                "chat_id": row["chat_id"],
                "participant_number": row["participant_number"],
                "message_type": row["message_type"],
            }
            for row in rows
        ]

    def get_recent_outbound_messages(self) -> list[OutboundMessageOverview]:
        """
        Return the 100 most recently sent bot messages.
        """
        with self.create_connection() as connection:
            rows = connection.execute(SELECT_RECENT_OUTBOUND_MESSAGES).fetchall()

        return [
            {
                "chat_id": row["chat_id"],
                "message_type": row["message_type"],
                "sent_at": row["sent_at"],
            }
            for row in rows
        ]

    def insert_message_id(
        self,
        chat_id: int,
        message_id: int,
        message_type: SurveyType | str,
        delete_at: datetime | None = None,
        sent_at: datetime | None = None,
    ) -> None:
        """
        Remembers a message so it can be deleted later.

        :param chat_id: The chat id
        :param message_id: The message id
        :param message_type: The message type, e.g. the link type of a survey ("DAILY:morning")
        :param delete_at: When to delete it; None = only when the next link of this type is sent
        :param sent_at: When it was sent (default: now)
        :return: None
        """
        type_name = message_type.name if isinstance(message_type, SurveyType) else message_type
        with self.create_connection() as connection:
            connection.execute(
                INSERT_MESSAGE,
                (
                    chat_id,
                    message_id,
                    type_name,
                    self._message_time(sent_at or datetime.now()),
                    None if delete_at is None else self._message_time(delete_at),
                ),
            )
            connection.commit()

    @staticmethod
    def _message_time(value: datetime) -> str:
        return value.strftime(MESSAGE_TIME_FORMAT)

    @staticmethod
    def parse_message_time(value: str | None) -> datetime | None:
        return None if value is None else datetime.strptime(value, MESSAGE_TIME_FORMAT)

    def get_tracked_messages(self, chat_ids: list[int], message_type: SurveyType | str) -> list[TrackedMessage]:
        """
        Return the remembered messages of a type for the given chats (without removing them).
        """
        type_name = message_type.name if isinstance(message_type, SurveyType) else message_type
        with self.create_connection() as connection:
            rows = [
                row
                for chat_id in chat_ids
                for row in connection.execute(SELECT_TRACKED_MESSAGES, (chat_id, type_name)).fetchall()
            ]
        return [(row["chat_id"], row["message_id"], self.parse_message_time(row["sent_at"])) for row in rows]

    def get_due_message_deletions(self, now: datetime) -> list[TrackedMessage]:
        """
        Return all messages whose planned deletion time has come, including those that became
        due while the bot was not running.
        """
        with self.create_connection() as connection:
            rows = connection.execute(SELECT_DUE_MESSAGE_DELETIONS, (self._message_time(now),)).fetchall()
        return [(row["chat_id"], row["message_id"], self.parse_message_time(row["sent_at"])) for row in rows]

    def remove_tracked_message(self, chat_id: int, message_id: int) -> str | None:
        """
        Forget a message after it was deleted or can no longer be deleted.

        :return: the type of the message, e.g. "DAILY:morning"; None if it was not remembered
        """
        with self.create_connection() as connection:
            row = connection.execute(SELECT_TRACKED_MESSAGE_TYPE, (chat_id, message_id)).fetchone()
            connection.execute(DELETE_TRACKED_MESSAGE, (chat_id, message_id))
            connection.commit()
        return None if row is None else row["type"]

    def forget_former_participants(self, sent_until: datetime) -> int:
        """
        Forget the old messages of people who took part only in a closed survey, so their
        Telegram IDs do not stay in the database.

        :param sent_until: messages sent until then can no longer be deleted
        :return: number of removed messages
        """
        with self.create_connection() as connection:
            cursor = connection.execute(
                DELETE_OLD_MESSAGES_OF_FORMER_PARTICIPANTS, (self._message_time(sent_until),))
            connection.commit()
            return cursor.rowcount

    def schedule_deletion_for_type(self, message_type: SurveyType | str, delete_at: datetime) -> int:
        """
        Plan the deletion of all remembered messages of a type that have no deletion time yet.

        :return: number of messages that got a deletion time
        """
        type_name = message_type.name if isinstance(message_type, SurveyType) else message_type
        with self.create_connection() as connection:
            cursor = connection.execute(SET_DELETE_AT_FOR_UNSCHEDULED_TYPE, (self._message_time(delete_at), type_name))
            connection.commit()
            return cursor.rowcount

    # ------------------------------------------------------------------
    # Changes by participants
    # ------------------------------------------------------------------

    def query_coming_prompts(self, chat_id: int, now: datetime,
                             state: DeliveryState = DeliveryState.OPEN) -> list[Prompt]:
        """
        The planned links of a participant whose date is still to come. A link that is due but could not
        be sent yet is not one of them.
        """
        with self.create_connection() as connection:
            rows = connection.execute(
                SELECT_COMING_PROMPTS, (state.value, chat_id, now.strftime(SURVEY_DATE_FORMAT))).fetchall()
        return [Prompt.from_row(row) for row in rows]

    def _get_answer(self, chat_id: int, column: str) -> str | None:
        with self.create_connection() as connection:
            row = connection.execute(SELECT_ANSWERS, (chat_id,)).fetchone()
        return row[column] or None if row else None

    def get_wakeup_time(self, chat_id: int) -> time | None:
        answer = self._get_answer(chat_id, "wakeup_time")
        return answer and datetime.strptime(answer, "%H:%M").time()

    def get_work_start(self, chat_id: int) -> time | None:
        answer = self._get_answer(chat_id, "work_start")
        return answer and datetime.strptime(answer, "%H:%M").time()

    def get_working_days(self, chat_id: int) -> list[int] | None:
        """
        The working days of a participant (0 = Monday), or None if they were not asked.
        """
        answer = self._get_answer(chat_id, "working_days")
        return answer and parse_weekdays(answer)

    def get_subscription_day(self, chat_id: int) -> datetime | None:
        """
        When the running subscription began, on the participant's clock at that time. Day 0 of the study.
        """
        with self.create_connection() as connection:
            row = connection.execute(SELECT_SUBSCRIPTION_START, (chat_id,)).fetchone()
        if row is None or row["subscribed_at"] is None:
            return None
        offset = self.get_time_offset(chat_id) if row["former_offset"] is None else int(row["former_offset"]) * 60
        return datetime.fromisoformat(row["subscribed_at"]).astimezone().replace(tzinfo=None) + timedelta(seconds=offset)

    def change_wakeup_time(self, chat_id: int, old: time | None, new: time, moved: list[MovedPrompt]) -> None:
        """
        Store a new wake-up time together with the new dates of the links.
        """
        self._store_change(
            chat_id, WAKEUP_TIME, old and old.strftime("%H:%M"), new.strftime("%H:%M"), moved,
            SET_WAKEUP_TIME, (new.strftime("%H:%M"), chat_id))

    def change_work_start(self, chat_id: int, old: time | None, new: time, moved: list[MovedPrompt]) -> None:
        """
        Store a new start of work together with the new dates of the links.
        """
        self._store_change(
            chat_id, WORK_START, old and old.strftime("%H:%M"), new.strftime("%H:%M"), moved,
            SET_WORK_START, (new.strftime("%H:%M"), chat_id))

    def change_working_days(self, chat_id: int, old: list[int] | None, new: list[int], moved: list[MovedPrompt],
                            added: dict[str, list[datetime]]) -> None:
        """
        Store new working days together with the new dates of the links.

        :param added: the dates that need a new prompt, for each daily survey
        """
        self._store_change(
            chat_id, WORKING_DAYS, old and format_weekdays(old), format_weekdays(new), moved,
            SET_WORKING_DAYS, (format_weekdays(new), chat_id), [
                (survey, moment.strftime(SURVEY_DATE_FORMAT), DeliveryState.OPEN)
                for survey, moments in added.items() for moment in moments])

    def change_time_offset(self, chat_id: int, old: int, new: int, moved: list[MovedPrompt]) -> None:
        """
        Store a new time zone offset (in seconds) together with the new dates of the links.
        """
        self._store_change(
            chat_id, TIME_ZONE, str(round(old / 60)), str(round(new / 60)), moved,
            INSERT_OFFSET, (chat_id, new))

    def _store_change(self, chat_id: int, setting: str, old: str | None, new: str, moved: list[MovedPrompt],
                      statement: str, values: tuple, added: Sequence[tuple[str, str, DeliveryState]] = ()) -> None:
        condition = self.get_condition(chat_id) if added else 0
        with self.create_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(statement, values)
            connection.executemany(MOVE_PROMPT, [
                (entry.date.strftime(SURVEY_DATE_FORMAT),
                 (DeliveryState.SKIPPED if entry.is_skipped else DeliveryState.OPEN).value, entry.prompt.id)
                for entry in moved])
            if added:
                self._add_prompts(connection, chat_id, DAILY, list(added), condition)
            connection.execute(
                INSERT_PARTICIPANT_CHANGE, (chat_id, self._timestamp_now(), setting, old, new))
            connection.commit()

    def insert_time_offset(self, chat_id: int, offset: int) -> None:
        """
        Insert the time zone offset for a specific chat id.

        :param chat_id: the chat id
        :param offset: the timezone offset
        :return: None
        """
        with self.create_connection() as connection:
            cursor = connection.cursor()
            cursor.execute(INSERT_OFFSET, (chat_id, offset))
            connection.commit()

    def get_time_offset(self, chat_id: int) -> int:
        """
        Return the time zone offset for a specific chat id.\n
        Return 0 if no time zone offset is stored for the chat id.

        :param chat_id: the chat id
        :return: the time zone offset (int)
        """
        with self.create_connection() as connection:
            cursor = connection.cursor()
            cursor.execute(SELECT_OFFSET, (chat_id,))
            row = cursor.fetchone()

        if row is None:
            return 0

        return row["offset"]
