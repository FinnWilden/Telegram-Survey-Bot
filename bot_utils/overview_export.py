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

Readable copies of the operator console: an overview text file and CSV files with all
participants and all sent messages, so the study can be followed without opening the database.
"""
from __future__ import annotations

import csv
import io
import logging
import os
from datetime import datetime
from pathlib import Path

from bot_utils.db_handler import DbHandler
from bot_utils.default_texts import DEFAULT_LANGUAGE
from bot_utils.message_types import (
    DAILY,
    END,
    EXCLUDED_DATE,
    MESSAGE,
    REMINDER,
    START,
    counts_by_kind,
    counts_by_survey,
    split_message_type,
    survey_link_count,
)
from bot_utils.operator_texts import OPERATOR_TEXTS


EXPORT_FOLDER = Path("export")
OVERVIEW_FILE = "overview.txt"
PARTICIPANTS_FILE = "participants.csv"
DELIVERIES_FILE = "deliveries.csv"

# Semicolon and UTF-8 with BOM: a double click opens the files in Excel with separate columns
# and correct umlauts, also with German regional settings.
CSV_DELIMITER = ";"
CSV_ENCODING = "utf-8-sig"

MESSAGE_KINDS = {
    START: "start link",
    DAILY: "daily link",
    END: "end link",
    REMINDER: "reminder",
    MESSAGE: "bot message",
    EXCLUDED_DATE: "message about an excluded date",
}

PARTICIPANT_COLUMNS = [
    "telegram_id",
    "participant_number",
    "status",
    "first_registration",
    "last_registration",
    "condition",
    "wakeup_time",
    "time_offset_minutes",
    "messages_received",
    "last_message",
]
# Added after wakeup_time if the study asks for them
WORK_COLUMNS = ["working_days", "work_start"]

DELIVERY_COLUMNS = ["sent_at", "telegram_id", "participant_number", "type", "survey"]


def format_time(value: str | None) -> str:
    """
    Stored ISO time -> "YYYY-MM-DD HH:MM:SS" in local time, or "" when unknown.
    """
    if value is None:
        return ""
    try:
        return datetime.fromisoformat(value).astimezone().strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return value


def blank(value: object) -> object:
    return "" if value is None else value


class OverviewExporter:
    """
    Writes overview.txt, participants.csv and deliveries.csv into the export folder.
    """

    def __init__(
        self,
        db_handler: DbHandler,
        folder: Path = EXPORT_FOLDER,
        participant_number_digits: int | None = None,
        language: str = DEFAULT_LANGUAGE,
        first_condition: int = 0,
        shows_work: bool = False,
    ) -> None:
        """
        :param participant_number_digits: configured length of participant numbers (0: consecutive
            numbers without leading zeros), or None when links are not completed with participant numbers
        :param language: language of overview.txt, see OPERATOR_TEXTS; the CSV files are always
            in English, so scripts that read them work with every config
        :param first_condition: number shown for the first condition, see Config.first_condition
        :param shows_work: True when the study asks for the working days or the start of work
        """
        self.db_handler = db_handler
        self.folder = Path(folder)
        self.participant_number_digits = participant_number_digits
        self.first_condition = first_condition
        self.shows_work = shows_work
        self.texts = OPERATOR_TEXTS[language]
        self.logger = logging.getLogger(__name__)
        self._blocked_files: set[str] = set()

    def export(self) -> None:
        """
        Write all three files. A file that cannot be replaced (e.g. open in Excel) is skipped
        and written again at the next export.
        """
        self.folder.mkdir(parents=True, exist_ok=True)
        now = datetime.now()
        participants = self.db_handler.get_participant_overview()
        self._write(PARTICIPANTS_FILE, self._participants_csv(participants), CSV_ENCODING)
        self._write(DELIVERIES_FILE, self._deliveries_csv(self.db_handler.get_outbound_messages()), CSV_ENCODING)
        self._write(OVERVIEW_FILE, self._overview_text(now), "utf-8")

    # ------------------------------------------------------------------
    # Content
    # ------------------------------------------------------------------

    @staticmethod
    def _csv(columns: list[str], rows: list[list[object]]) -> str:
        buffer = io.StringIO()
        writer = csv.writer(buffer, delimiter=CSV_DELIMITER, lineterminator="\n")
        writer.writerow(columns)
        writer.writerows(rows)
        return buffer.getvalue()

    def _participants_csv(self, participants: list[dict]) -> str:
        rows = [
            [
                p["chat_id"],
                blank(p["participant_number"]),
                p["status"],
                format_time(p["first_registered_at"]),
                format_time(p["last_registered_at"]),
                "" if p["condition"] is None else p["condition"] + self.first_condition,
                blank(p["wakeup_time"]),
                *([blank(p[name]) for name in WORK_COLUMNS] if self.shows_work else []),
                "" if p["time_offset"] is None else round(p["time_offset"] / 60),
                p["message_count"],
                format_time(p["last_message_at"]),
            ]
            for p in participants
        ]
        columns = list(PARTICIPANT_COLUMNS)
        if self.shows_work:
            position = columns.index("wakeup_time") + 1
            columns[position:position] = WORK_COLUMNS
        return self._csv(columns, rows)

    def _deliveries_csv(self, deliveries: list[dict]) -> str:
        rows = []
        for d in deliveries:
            kind, survey_name = split_message_type(d["message_type"])
            rows.append([
                format_time(d["sent_at"]),
                d["chat_id"],
                blank(d["participant_number"]),
                MESSAGE_KINDS.get(kind, kind),
                blank(survey_name),
            ])
        return self._csv(DELIVERY_COLUMNS, rows)

    @staticmethod
    def _link_lines(counts: dict[str, int], kind: str, label: str, total: int) -> list[str]:
        """
        The count of one kind of links and, below it, the count per survey.
        """
        lines = [f"    {label + ':':<18} {total}"]
        lines += [f"      {name + ':':<16} {count}" for name, count in counts_by_survey(counts, kind).items()]
        return lines

    def _overview_text(self, now: datetime) -> str:
        summary = self.db_handler.get_dashboard_summary()
        counts = summary["message_counts"]
        by_kind = counts_by_kind(counts)
        survey_links = survey_link_count(counts)
        other = sum(counts.values()) - survey_links

        texts = self.texts

        def line(label: str, value: object) -> str:
            return f"  {label + ':':<20} {value}"

        lines = [
            texts.overview_title,
            texts.overview_updated.format(now.strftime(texts.date_time)),
            "",
            texts.overview_participants,
            line(texts.overview_total, summary["total_participants"]),
            line(texts.active, summary["active_participants"]),
            line(texts.finished, summary["finished_participants"]),
            line(texts.unsubscribed, summary["unsubscribed_participants"]),
            line(texts.first_registration, format_time(summary["first_registration"]) or texts.unknown),
            line(texts.last_registration, format_time(summary["last_registration"]) or texts.unknown),
            "",
            texts.overview_messages,
            line(texts.overview_total, sum(counts.values())),
            line(texts.survey_links, survey_links),
            *self._link_lines(counts, START, texts.start_links, by_kind.get(START, 0)),
            *self._link_lines(counts, DAILY, texts.daily_links, by_kind.get(DAILY, 0)),
            *self._link_lines(counts, END, texts.end_links, by_kind.get(END, 0)),
            line(texts.other_messages, other),
        ]
        if self.participant_number_digits is not None:
            lines += [
                "",
                texts.overview_numbers,
                line(texts.overview_assigned, self.db_handler.count_participant_numbers()),
                line(texts.overview_length, texts.number_format(self.participant_number_digits)),
            ]
        lines += ["", *texts.overview_notes]
        return "\n".join(lines) + "\n"

    # ------------------------------------------------------------------
    # Writing
    # ------------------------------------------------------------------

    def _write(self, name: str, content: str, encoding: str) -> None:
        """
        Write via a temporary file, so a reader never sees a half-written file.
        """
        target = self.folder / name
        temporary = self.folder / (name + ".tmp")
        try:
            with open(temporary, "w", encoding=encoding, newline="\r\n") as file:
                file.write(content)
            os.replace(temporary, target)
        except PermissionError:
            if name not in self._blocked_files:
                self._blocked_files.add(name)
                self.logger.warning(
                    "%s could not be updated, probably because it is open in another program "
                    "(e.g. Excel). It is updated again once it is closed.", target
                )
            try:
                temporary.unlink()
            except OSError:
                pass
            return

        if name in self._blocked_files:
            self._blocked_files.discard(name)
            self.logger.info("%s is updated again.", target)
