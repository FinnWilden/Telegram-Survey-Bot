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

Files for the data analysis: one row per participant, one row per prompt, and a codebook that
explains every column.

They differ from the overview files in the folder 'export' (see overview_export.py), which are for
the person running the bot: the analysis files contain no Telegram IDs or names, only participant
numbers, so they can be given to others and connected with the answers of the survey tool.
"""
from __future__ import annotations

import csv
import io
import os
import re
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from bot_utils.bot_enums import DeliveryState
from bot_utils.codebook import (
    CHANGE_COLUMNS,
    CONDITION_WORD,
    PARTICIPANT_COLUMNS,
    PROBLEM_REPORT_COLUMNS,
    PROMPT_COLUMNS,
    Column,
)
from bot_utils.config import Config
from bot_utils.db_handler import SURVEY_DATE_FORMAT, DbHandler
from bot_utils.excel_file import excel_file
from bot_utils.message_types import DAILY, END, START
from bot_utils.overview_export import CSV_ENCODING, EXPORT_FOLDER, OVERVIEW_FILE
from bot_utils.prompts import REQUEST

ANALYSIS_FOLDER = EXPORT_FOLDER / "analysis"   # automatic exports, one folder per day
PARTICIPANTS_FILE = "participants.csv"
PROMPTS_FILE = "prompts.csv"
CODEBOOK_FILE = "codebook.csv"
PROBLEM_REPORTS_FILE = "problem_reports.csv"   # only if participants can report problems
CHANGES_FILE = "changes.csv"                   # only if participants can change their times
EXCEL_FILE = "study_data.xlsx"                 # all tables in one file, only with 'analysisExport.excel'
CODEBOOK_COLUMNS = ["file", "column", "meaning", "format", "values"]

PROMPT_TYPE_NAMES = {START: "start", DAILY: "daily", END: "end", REQUEST: "request"}

# Telegram IDs and other long numbers in an error text
_LONG_NUMBER = re.compile(r"-?\d{6,}")


class ExportError(Exception):
    """
    The files could not be written; the message says why, for the person running the bot.
    """


def iso_time(value: str | None) -> str:
    """
    A stored survey date ("2027-03-02-10:00", on the clock of the computer) or a stored ISO time
    in the format of the files: ISO 8601 with the time zone of the computer.
    """
    if not value:
        return ""
    try:
        moment = datetime.strptime(value, SURVEY_DATE_FORMAT)
    except ValueError:
        moment = datetime.fromisoformat(value)
    return moment.astimezone().isoformat(timespec="seconds")


class AnalysisExporter:
    def __init__(self, db_handler: DbHandler, config: Config) -> None:
        self.db_handler = db_handler
        self.config = config
        self.language = config.language
        self.separator = config.analysisExport.separator

    def export(self, folder: Path) -> list[Path]:
        """
        Write the files into a folder, which is created if necessary. All files show the study at
        the same moment, also while the bot is running.

        :return: the written files
        :raises ExportError: when the files cannot be written
        """
        folder = Path(folder)
        check_folder(folder)
        files = self.contents()
        temporary = {name: folder / (name + ".tmp") for name in files}
        try:
            folder.mkdir(parents=True, exist_ok=True)
            # written completely before the first old file is replaced
            for name, content in files.items():
                temporary[name].write_bytes(content)
            for name in files:
                os.replace(temporary[name], folder / name)
        except PermissionError as err:
            raise ExportError(
                f"{err.filename2 or err.filename} could not be written. If the file is open in another program, "
                "e.g. Excel, close it and try again."
            ) from err
        except OSError as err:
            raise ExportError(f"The files could not be written to {folder}: {err.strerror or err}") from err
        finally:
            for path in temporary.values():
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass
        return [folder / name for name in files]

    def contents(self) -> dict[str, bytes]:
        """
        File name -> content of the file.
        """
        # the files are connected by the participant number, so everybody needs one
        self.db_handler.assign_missing_participant_numbers(**self.config.number_settings)
        participants, prompts, reports, changes = self.db_handler.get_analysis_data()
        tables = {
            PARTICIPANTS_FILE: (PARTICIPANT_COLUMNS, [self._participant(row) for row in participants]),
            PROMPTS_FILE: (PROMPT_COLUMNS, [self._prompt(row) for row in prompts]),
        }
        if self.config.problemReports is not None or reports:
            tables[PROBLEM_REPORTS_FILE] = (PROBLEM_REPORT_COLUMNS, [self._problem_report(row) for row in reports])
        if any(asdict(self.config.participantChanges).values()) or changes:
            tables[CHANGES_FILE] = (CHANGE_COLUMNS, [self._change(row) for row in changes])
        # file -> rows, the first one with the names of the columns
        cells = {file: [[column.name for column in columns], *([row[column.name] for column in columns] for row in rows)]
                 for file, (columns, rows) in tables.items()}
        cells[CODEBOOK_FILE] = self._codebook({file: columns for file, (columns, _) in tables.items()})
        files = {file: self._csv(rows) for file, rows in cells.items()}
        if self.config.analysisExport.excel:
            files[EXCEL_FILE] = excel_file({Path(file).stem: rows for file, rows in cells.items()})
        return files

    def zip_file(self) -> bytes:
        """
        All files in one ZIP file, to send them.
        """
        buffer = io.BytesIO()
        with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
            for name, content in self.contents().items():
                archive.writestr(name, content)
        return buffer.getvalue()

    def _csv(self, rows: list[list[object]]) -> bytes:
        buffer = io.StringIO()
        # None becomes an empty cell
        csv.writer(buffer, delimiter=self.separator, lineterminator="\r\n").writerows(rows)
        return buffer.getvalue().encode(CSV_ENCODING)

    def _participant(self, row: dict) -> dict[str, object]:
        return {
            "participant": row["participant_number"],
            "status": row["status"],
            "subscriptions": row["subscriptions"],
            "first_subscribed_at": iso_time(row["first_registered_at"]),
            "last_subscribed_at": iso_time(row["last_registered_at"]),
            "unsubscribed_at": iso_time(row["unsubscribed_at"]),
            "condition": self.config.condition_number(row["condition"]),
            "condition_code": self.config.condition_code(row["condition"]),
            "condition_block": row["condition_block"],
            "condition_assigned_at": iso_time(row["condition_assigned_at"]),
            "wakeup_time": row["wakeup_time"],
            "working_days": row["working_days"],
            "work_start": row["work_start"],
            "time_offset_minutes": None if row["time_offset"] is None else round(row["time_offset"] / 60),
            "prompts_sent": row["prompts_sent"],
            "prompts_not_sent": row["prompts_not_sent"],
            "prompts_withheld": row["prompts_withheld"],
            "prompts_open": row["prompts_open"],
        }

    def _prompt(self, row: dict) -> dict[str, object]:
        return {
            "prompt": row["prompt"],
            "participant": row["participant_number"],
            "subscription": row["subscription"],
            "survey": row["survey"],
            "type": PROMPT_TYPE_NAMES.get(row["type"], row["type"]),
            "condition": self.config.condition_number(row["condition"]),
            "planned_at": iso_time(row["date"]),
            "probability": row["probability"],
            "within": row["draw"],
            "within_code": self.config.within_code(row["draw"]),
            "randomised_at": iso_time(row["drawn_at"]),
            "status": row["state"],
            "survey_sent": row["sent_survey"] if row["state"] == DeliveryState.SENT.value else None,
            "sent_at": iso_time(row["sent_at"]),
            "error": None if row["error"] is None else _LONG_NUMBER.sub("<number>", row["error"]),
            "url": row["url"],
            "link_deleted_at": iso_time(row["link_deleted_at"]),
            "resent_count": row["resent_count"],
            "last_resent_at": iso_time(row["last_resent_at"]),
            "reminder_planned_at": iso_time(row["reminder_date"]),
            "reminder_status": row["reminder_state"],
            "reminder_sent_at": iso_time(row["reminder_sent_at"]),
            "reminder_answer": row["reminder_answer"],
            "reminder_answered_at": iso_time(row["reminder_answered_at"]),
        }

    def _problem_report(self, row: dict) -> dict[str, object]:
        return {
            "report": row["number"],
            "participant": row["participant_number"],
            "reported_at": iso_time(row["reported_at"]),
            "condition": self.config.condition_number(row["condition"]),
            "description": without_formula(row["description"]),
            "screenshot": "yes" if row["photo"] else "no",
            "forwarded_at": iso_time(row["forwarded_at"]),
            "answered_at": iso_time(row["answered_at"]),
            "answers": without_formula("\n".join(row["answers"])),
        }

    @staticmethod
    def _change(row: dict) -> dict[str, object]:
        return {
            "participant": row["participant_number"],
            "changed_at": iso_time(row["changed_at"]),
            "setting": row["setting"],
            "old_value": row["old_value"],
            "new_value": row["new_value"],
        }

    def _codebook(self, tables: dict[str, list[Column]]) -> list[list[object]]:
        rows: list[list[object]] = [CODEBOOK_COLUMNS]
        for file, columns in tables.items():
            for column in columns:
                rows.append([file, column.name, column.meaning[self.language], column.format[self.language],
                             self._possible_values(column)])
        return rows

    def _possible_values(self, column: Column) -> str:
        surveys = self.config.surveys
        if column.name == "survey":
            return ", ".join(survey.name for survey in surveys.all() if not survey.is_alternative)
        if column.name == "survey_sent":
            return ", ".join(survey.name for survey in surveys.all())
        if column.name == "within_code" and self.config.withinCodes:
            return " | ".join(f"{code} = w={within}" for within, code in sorted(self.config.withinCodes.items()))
        if column.name == "condition":
            return ", ".join(str(self.config.condition_number(number)) for number in range(self.config.condition_count))
        if column.name == "condition_code" and self.config.conditions and self.config.conditions.codes:
            word = CONDITION_WORD[self.language]
            return " | ".join(f"{code} = {word} {self.config.condition_number(number)}"
                              for number, code in sorted(self.config.conditions.codes.items()))
        return " | ".join(f"{value} = {meaning[self.language]}" for value, meaning in column.values.items())


def without_formula(text: str) -> str:
    """
    A text that somebody wrote, for a CSV file. Excel would execute one that begins like a formula,
    so it gets an apostrophe in front, which Excel understands as "this is a text".
    """
    return f"'{text}" if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


def check_folder(folder: Path) -> None:
    """
    :raises ExportError: when the folder is not suitable for the files
    """
    if folder.exists() and not folder.is_dir():
        raise ExportError(f"{folder} is a file. Please name a folder for the analysis files.")
    # the overview files with Telegram IDs have partly the same names and must not be mixed up
    if folder.resolve() == EXPORT_FOLDER.resolve() or (folder / OVERVIEW_FILE).exists():
        raise ExportError(
            f"{folder} contains the overview files for the operator, which include Telegram IDs. "
            f"Please name another folder for the analysis files, e.g. {folder / 'analysis'}."
        )


def daily_folder(day: date) -> Path:
    """
    Folder of the automatic export of a day, e.g. export/analysis/2027-03-02
    """
    return ANALYSIS_FOLDER / day.isoformat()
