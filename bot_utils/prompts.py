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

A prompt is one occasion on which a participant gets a survey link: a planned date of a daily or
end survey, a start survey, or a link requested with /survey. The table 'prompts' of the database
is the delivery protocol: it contains every prompt of the study and what happened to it.

Every prompt has its own prompt ID, which replaces {prompt} in the links. A link that is sent
again, after a network problem or after "No" to a reminder, belongs to the same prompt and keeps
its ID. The ID is a random number of 8 digits that never begins with 0, so it stays the same in
Excel and SPSS, does not tell the participant how many prompts there are and is unlikely to
appear again in a later study with the same questionnaire.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import time
from typing import TYPE_CHECKING

from bot_utils.message_types import DAILY, END, START

if TYPE_CHECKING:
    from bot_utils.config import SurveySchedule

# Kinds of prompts (column 'type'); links requested with /survey have no planned date
REQUEST = "REQUEST"
PROMPT_KINDS = (START, DAILY, END, REQUEST)

# Prompts that are sent at a planned date
SCHEDULED_KINDS = (DAILY, END)

SURVEY_DATE_FORMAT = "%Y-%m-%d-%H:%M"   # of planned dates

FIRST_PROMPT_ID = 10_000_000
LAST_PROMPT_ID = 99_999_999


@dataclass(frozen=True)
class Clock:
    """
    What is needed to know to which day of a participant a prompt belongs.
    """
    offset: int = 0                 # time zone offset in seconds
    wakeup_time: time | None = None
    work_start: time | None = None

    def day_start(self, schedule: SurveySchedule) -> time | None:
        """
        The wake-up time or start of work, if the survey depends on it.
        """
        if schedule.uses_work_start:
            return self.work_start
        return self.wakeup_time if schedule.useTimeCalculation else None


@dataclass(frozen=True)
class Prompt:
    """
    What is needed to send the link of a prompt.
    """
    id: int             # the prompt ID in the links
    chat_id: int
    kind: str           # see PROMPT_KINDS
    survey: str         # name of the survey in the config
    condition: int
    date: str           # planned date ("%Y-%m-%d-%H:%M"), on the clock of the computer
    # result and probability of the randomisation (see randomisation.py), None before the draw
    within: int | None = None
    probability: float | None = None
    sent_survey: str | None = None  # name of the survey whose link was sent

    @staticmethod
    def from_row(row: sqlite3.Row) -> Prompt:
        return Prompt(
            id=row["prompt"],
            chat_id=row["chat_id"],
            kind=row["type"],
            survey=row["survey"],
            condition=row["condition"],
            date=row["date"],
            within=row["draw"],
            probability=row["probability"],
            sent_survey=row["sent_survey"],
        )
