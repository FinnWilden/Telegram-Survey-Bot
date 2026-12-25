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

from datetime import datetime
from pathlib import Path
from typing import TypedDict

from bot_utils.bot_enums import DeliveryState, SurveyType
from bot_utils.config import MAX_PARTICIPANT_NUMBER_DIGITS
from bot_utils.sql_statements import *

from bot_utils.logging_strings import *

DB_FILE = Path("db") / "userIdDb.db"

# Format of messages.sent_at and messages.delete_at; sorts like the time it describes.
MESSAGE_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"

# (chat id, message id, sent at or None for entries from older versions)
TrackedMessage = tuple[int, int, "datetime | None"]

# Up to this range size the free participant numbers are listed and one is chosen;
# for larger ranges random numbers are drawn until a free one is found.
FREE_NUMBER_ENUMERATION_LIMIT = 100_000

# Type of the subscriber entries of scheduled reminders ("Have you already filled out the
# survey?"); their 'survey' column names the survey the reminder belongs to.
REMINDER_TYPE = "REMINDER"

# Types of the subscriber entries of planned survey dates
SURVEY_DATE_TYPES = (SurveyType.DAILY.name, SurveyType.END.name)

SURVEY_DATE_FORMAT = "%Y-%m-%d-%H:%M"

# Tables that keep their rows when a new survey is started: the messages the bot still has
# to delete, so links of the closed survey disappear as planned.
SURVEY_RESET_KEPT_TABLES = {"messages"}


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

        with self.create_connection() as connection:
            self.create_table(connection, CREATE_TABLE_SUBSCRIBER)
            self.create_table(connection, CREATE_TABLE_MESSAGES)
            self.create_table(connection, CREATE_TABLE_OFFSETS)
            self.create_table(connection, CREATE_TABLE_CONDITIONS)
            self.create_table(connection, CREATE_TABLE_PARTICIPANTS)
            self.create_table(connection, CREATE_TABLE_OUTBOUND_MESSAGES)
            self.create_table(connection, CREATE_TABLE_PARTICIPANT_NUMBERS)
            self.create_table(connection, CREATE_INDEX_OUTBOUND_MESSAGES_CHAT_ID)
            self._migrate_participants_table(connection)
            self._migrate_subscribers_table(connection)
            self._add_delivery_state(connection)
            self._add_missing_columns(connection, "messages", MESSAGE_MIGRATION_COLUMNS)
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

    @staticmethod
    def _migrate_subscribers_table(connection: sqlite3.Connection) -> None:
        """
        Rebuild the subscribers table of a database from before named surveys, which has no
        'survey' column. Its entries keep their dates but belong to no survey any more.
        """
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(subscribers)")}
        if "survey" in columns:
            return
        for statement in MIGRATE_SUBSCRIBERS_TO_SURVEYS:
            connection.execute(statement)

    @staticmethod
    def _add_delivery_state(connection: sqlite3.Connection) -> None:
        """
        Add the 'state' column to the subscribers table of a database from before it existed.
        """
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(subscribers)")}
        if "state" in columns:
            return
        DbHandler._add_missing_columns(connection, "subscribers", SUBSCRIBERS_MIGRATION_COLUMNS)
        connection.execute(SET_PAST_DATES_UNKNOWN, (DbHandler._survey_date_now(),))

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

    def insert_reminder_entries(
        self,
        survey_name: str,
        recipients: list[tuple[int, int]],
        date_str: str,
    ) -> None:
        """
        Inserts the entries of a scheduled reminder of a survey.

        They use their own type, so a restart reschedules them as reminders. The condition is
        kept for the reminder's "No" button, which sends the survey link again.

        :param survey_name: The name of the survey the reminder belongs to
        :param recipients: list of (chat id, condition)
        :param date_str: The reminder date ("%Y-%m-%d-%H:%M")
        :return: None
        """
        with self.create_connection() as connection:
            connection.executemany(
                INSERT_SUBSCRIBER,
                [
                    (chat_id, date_str, REMINDER_TYPE, survey_name, condition, DeliveryState.OPEN.value)
                    for chat_id, condition in recipients
                ],
            )
            connection.commit()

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

        rows = []
        for date in date_list:
            date_str = date.strftime(SURVEY_DATE_FORMAT)
            self.logger.debug(DB_INSERT_SUBSCRIBER_ENTRY_DATA.format(chat_id, date_str, survey_name, condition))
            skipped = skip_until is not None and date <= skip_until
            state = DeliveryState.SKIPPED if skipped else DeliveryState.OPEN
            rows.append((chat_id, date_str, survey_type.name, survey_name, condition, state.value))

        with self.create_connection() as connection:
            connection.executemany(INSERT_SUBSCRIBER, rows)
            connection.commit()

    def update_subscriber_condition(self, chat_id: int, condition: int) -> None:
        """
        Updates the condition number of one subscriber.

        :param chat_id: The chat id of the subscriber
        :param condition: The new entered condition of the subscriber
        :return: None
        """
        self.logger.debug(DB_UPDATE_CONDITION.format(chat_id, condition))

        with self.create_connection() as connection:
            cursor = connection.cursor()
            cursor.execute(UPDATE_SUBSCRIBER, (condition, chat_id))
            connection.commit()

    def is_already_subscribed(self, chat_id: int) -> bool:
        """
        Returns if the given chat id is already subscribed.

        :param chat_id: The chat id to check
        :return: if the chat id is already subscribed (bool)
        """
        with self.create_connection() as connection:
            cursor = connection.cursor()
            cursor.execute(SELECT_SUBSCRIBER_CHAT_ID, (chat_id,))
            return cursor.fetchone() is not None

    def query_subscribers_by_date_survey(
        self,
        date_str: str,
        survey_type: SurveyType,
        survey_name: str,
    ) -> list[tuple[int, int]]:
        """
        Query all participants who still have to get a survey planned for a specific date.

        :param date_str: The date string ("%Y-%m-%d-%H:%M")
        :param survey_type: DAILY or END
        :param survey_name: The name of the survey
        :return: list of (chat id, condition)
        """
        with self.create_connection() as connection:
            rows = connection.execute(
                SELECT_OPEN_SUBSCRIBERS_AT, (date_str, survey_type.name, survey_name)
            ).fetchall()
        return [(row["chat_id"], row["condition"]) for row in rows]

    def query_survey_dates(self) -> list[tuple[datetime, str]]:
        """
        Query all survey dates that are still to be sent, to reschedule them after a restart.
        Reminders are not included; see query_reminders().

        :return: list of (date, survey name), each pair once
        """
        with self.create_connection() as connection:
            rows = connection.execute(SELECT_SUBSCRIBER_EMERGENCY).fetchall()

        return [
            (datetime.strptime(row["date"], SURVEY_DATE_FORMAT), row["survey"])
            for row in rows
            if row["type"] in SURVEY_DATE_TYPES
        ]

    def query_reminders(self) -> dict[tuple[datetime, str], list[int]]:
        """
        Query all reminders that are still to be sent, to reschedule them after a restart.

        :return: (reminder date, survey name) -> chat ids of the participants to remind
        """
        with self.create_connection() as connection:
            rows = connection.execute(SELECT_OPEN_SUBSCRIBERS_BY_TYPE, (REMINDER_TYPE,)).fetchall()

        reminders: dict[tuple[datetime, str], list[int]] = {}
        for row in rows:
            key = (datetime.strptime(row["date"], SURVEY_DATE_FORMAT), row["survey"])
            reminders.setdefault(key, []).append(row["chat_id"])
        return reminders

    def query_reminder_recipients(self, date_str: str, survey_name: str) -> list[int]:
        """
        Query the participants who still have to get a planned reminder. Those who unsubscribed
        after it was planned are not included.

        :param date_str: The reminder date string ("%Y-%m-%d-%H:%M")
        :param survey_name: The name of the survey the reminder belongs to
        :return: list of chat ids
        """
        with self.create_connection() as connection:
            rows = connection.execute(
                SELECT_OPEN_SUBSCRIBERS_AT, (date_str, REMINDER_TYPE, survey_name)
            ).fetchall()
        return [row["chat_id"] for row in rows]

    def set_delivery_state(
        self,
        chat_ids: list[int],
        date_str: str,
        entry_type: str,
        survey_name: str,
        state: DeliveryState,
    ) -> None:
        """
        Store what happened to a planned survey date or reminder of some participants.

        :param chat_ids: The participants
        :param date_str: The planned date ("%Y-%m-%d-%H:%M")
        :param entry_type: "DAILY", "END" or REMINDER_TYPE
        :param survey_name: The name of the survey
        :param state: The new state
        """
        with self.create_connection() as connection:
            connection.executemany(
                SET_DELIVERY_STATE,
                [(state.value, chat_id, date_str, entry_type, survey_name) for chat_id in chat_ids],
            )
            connection.commit()

    def delete_all_subscribers(self) -> None:
        """
        Delete all subscribers from the subscribers table.

        :return: None
        """
        with self.create_connection() as connection:
            cursor = connection.cursor()
            cursor.execute(MARK_ALL_PARTICIPANTS_UNSUBSCRIBED, (self._timestamp_now(),))
            cursor.execute(DELETE_ALL_SUBSCRIBERS)
            connection.commit()

    @staticmethod
    def archive_file(label: str) -> Path:
        """
        Where the database of a closed survey is saved, e.g. db/userIdDb_abgeschlossen_2026-11-23_10-45.db.
        """
        return DB_FILE.with_name(f"{DB_FILE.stem}_{label}{DB_FILE.suffix}")

    def archive_and_reset(self, archive_file: Path) -> None:
        """
        Close the running survey: save a complete copy of the database as archive_file and empty
        it for a new survey with the same config.

        The remembered messages are kept, so links of the old survey are still deleted as planned.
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

    def get_condition(self, chat_id: int) -> int:
        """
        Returns the condition of a given chat id.

        :param chat_id: The chat id
        :return: The condition (int)
        """
        with self.create_connection() as connection:
            cursor = connection.cursor()
            cursor.execute(SELECT_SUBSCRIBER_CHAT_ID, (chat_id,))
            row = cursor.fetchone()

        if row is None:
            raise LookupError(f"No subscriber found for chat_id={chat_id}")

        return row["condition"]

    def set_condition(self, chat_id: int, condition: int) -> None:
        """
        Sets the condition of a given chat id.

        :param chat_id: The chat id
        :param condition: The condition
        :return: None
        """
        with self.create_connection() as connection:
            cursor = connection.cursor()
            cursor.execute(INSERT_CONDITION, (chat_id, condition))
            connection.commit()

    def get_used_condition(self, chat_id: int) -> int:
        """
        Returns the condition of a given chat id.

        :param chat_id: The chat id
        :return: The condition (int)
        """
        with self.create_connection() as connection:
            cursor = connection.cursor()
            cursor.execute(SELECT_CONDITION, (chat_id,))
            row = cursor.fetchone()

        if row is None:
            raise LookupError(f"No condition found for chat_id={chat_id}")

        return row["condition"]

    def get_used_conditions(self) -> list[int]:
        with self.create_connection() as connection:
            cursor = connection.cursor()
            cursor.execute(SELECT_CONDITIONS)
            rows = cursor.fetchall()

        return [row["condition"] for row in rows]

    def get_reminder_condition(self, chat_id: int, date_str: str, survey_name: str) -> int:
        """
        Returns the condition stored with a planned reminder, for the reminder's "No" button.

        :param chat_id: The chat id
        :param date_str: The reminder date string
        :param survey_name: The name of the survey the reminder belongs to
        :raises LookupError: when the reminder no longer belongs to a running survey
        :return: The condition (int)
        """
        with self.create_connection() as connection:
            row = connection.execute(
                SELECT_SUBSCRIBER_CONDITION_AT, (chat_id, date_str, REMINDER_TYPE, survey_name)
            ).fetchone()

        if row is None:
            raise LookupError(
                f"No reminder entry found for chat_id={chat_id}, date={date_str}, survey={survey_name}"
            )

        return row["condition"]

    def remove_subscriber(self, chat_id: int) -> None:
        """
        Removes a subscriber from the database.

        :param chat_id: The chat id
        :return: None
        """
        with self.create_connection() as connection:
            cursor = connection.cursor()
            cursor.execute(MARK_PARTICIPANT_UNSUBSCRIBED, (self._timestamp_now(), chat_id))
            cursor.execute(DELETE_MESSAGE, (chat_id,))
            cursor.execute(DELETE_SUBSCRIBER_CHAT_ID, (chat_id,))
            cursor.execute(DELETE_CONDITION, (chat_id,))
            connection.commit()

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
    def _participant_status(is_active: bool, has_open_survey_dates: bool) -> str:
        """
        "active": subscribed and still has survey dates ahead,
        "finished": subscribed, but all survey dates (incl. end reminders) are over,
        "unsubscribed": sent /unsubscribe or was removed.

        Finished participants still count as subscribed, so they cannot subscribe again.
        """
        if not is_active:
            return "unsubscribed"
        return "active" if has_open_survey_dates else "finished"

    def register_participant(
        self,
        chat_id: int,
        condition: int | None = None,
        wakeup_time: str | None = None,
    ) -> None:
        """
        Record a completed subscription while retaining the participant's history.

        :param chat_id: The chat id
        :param condition: The condition the participant was assigned to
        :param wakeup_time: The wake-up time entered by the participant (HH:MM)
        """
        timestamp = self._timestamp_now()
        with self.create_connection() as connection:
            connection.execute(
                UPSERT_PARTICIPANT,
                (chat_id, timestamp, timestamp, condition, wakeup_time),
            )
            connection.commit()

    def get_participant_number(self, chat_id: int) -> str | None:
        """
        Return the participant number of a chat id as used in links, or None if none was assigned yet.
        """
        with self.create_connection() as connection:
            row = connection.execute(SELECT_PARTICIPANT_NUMBER, (chat_id,)).fetchone()

        return None if row is None else row["code"]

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
    ) -> str:
        """
        Return the participant's permanent number, drawing a new one if necessary.

        A new number is drawn at random among the numbers with 'digits' digits
        (leading zeros included, e.g. 00042) that no other participant has. When
        all of them are taken, the number gets one more digit, so the number of
        participants is unlimited. The number is stored exactly as it appears in
        the links and never released, so it stays the same after unsubscribing,
        re-subscribing, restarts and changes of 'digits'.

        :return: The participant number as used in the links
        """
        rng = rng or random
        with self.create_connection() as connection:
            # Lock the database so two subscriptions cannot draw the same number.
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(SELECT_PARTICIPANT_NUMBER, (chat_id,)).fetchone()
            if row is not None:
                return row["code"]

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
                    break
                logging.warning(PARTICIPANT_NUMBERS_LENGTH_FULL.format(length, length + 1))
            else:
                raise RuntimeError("No participant number with up to %d digits left" % MAX_PARTICIPANT_NUMBER_DIGITS)

            code = str(number).zfill(digits)
            connection.execute(INSERT_PARTICIPANT_NUMBER, (chat_id, number, code, self._timestamp_now()))
            connection.commit()

        logging.info(PARTICIPANT_NUMBER_ASSIGNED.format(chat_id, code))
        return code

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
            now = self._survey_date_now()
            summary_row = connection.execute(SELECT_PARTICIPANT_SUMMARY, (now, now)).fetchone()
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
            rows = connection.execute(SELECT_PARTICIPANT_OVERVIEW, (self._survey_date_now(),)).fetchall()

        return [
            {
                "chat_id": row["chat_id"],
                "first_registered_at": row["first_registered_at"],
                "last_registered_at": row["last_registered_at"],
                "is_active": bool(row["is_active"]),
                "status": self._participant_status(bool(row["is_active"]), bool(row["has_open_survey_dates"])),
                "condition": row["condition"],
                "wakeup_time": row["wakeup_time"],
                "time_offset": row["time_offset"],
                "participant_number": row["participant_number"],
                "message_count": row["message_count"],
                "last_message_at": row["last_message_at"],
            }
            for row in rows
        ]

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

    def remove_tracked_message(self, chat_id: int, message_id: int) -> None:
        """
        Forget a message after it was deleted or can no longer be deleted.
        """
        with self.create_connection() as connection:
            connection.execute(DELETE_TRACKED_MESSAGE, (chat_id, message_id))
            connection.commit()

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
