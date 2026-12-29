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

Dates without daily surveys, e.g. public holidays, and the message that tells the participants about
them ('excludedDates' in the config).

The dates stay in the database until they are due, so they can also be added or removed while a study
is running. End surveys are sent anyway.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import TYPE_CHECKING

from bot_utils.bot_enums import SurveyType
from bot_utils.config_messages import ConfigProblem
from bot_utils.config_rules import RULES
from bot_utils.participant_changes import day_of, planned_date
from bot_utils.prompts import Clock, Prompt
from bot_utils.time_util import parse_date, parse_time

if TYPE_CHECKING:
    from bot_utils.config import Config
    from bot_utils.db_handler import DbHandler

BLOCK = "excludedDates"
EVENING = time(18, 0)
MORNING = time(8, 0)
# how far the date of a link on the computer's clock can be from the day it belongs to: time zones, and
# surveys after midnight that belong to a night shift
MAX_DAYS_APART = 2


@dataclass(frozen=True)
class ExcludedDates:
    dates: tuple[date, ...] = ()
    message: str = ""               # "": the participants are not told
    messageDaysBefore: int = 1      # 0: on the date itself
    messageTime: time | None = None     # None: in the evening before, or in the morning of the date itself

    def are_near(self, moment: datetime) -> bool:
        """
        True if a link planned at this moment can belong to one of the dates.
        """
        return any(abs((moment.date() - day).days) <= MAX_DAYS_APART for day in self.dates)

    def message_at(self, day: date) -> datetime:
        """
        When the message about a date is sent, on the clock of the participant.
        """
        at = self.messageTime or (EVENING if self.messageDaysBefore else MORNING)
        return datetime.combine(day - timedelta(days=self.messageDaysBefore), at)

    def message_is_due(self, day: date, local_now: datetime) -> bool:
        """
        True from the time of the message until midnight. Later, a text such as "Tomorrow is a holiday"
        would be wrong.
        """
        planned = self.message_at(day)
        return planned <= local_now and planned.date() == local_now.date()

    def with_message(self, now: datetime) -> Iterable[date]:
        """
        The dates whose message can be due for somebody, in whatever time zone.
        """
        return [day for day in self.dates if self.message and abs(self.message_at(day) - now) <= timedelta(days=2)]


def parse_excluded_dates(value: object, errors: list[ConfigProblem]) -> ExcludedDates:
    """
    Read the block 'excludedDates' of the config file.
    """
    if value is None or value == {}:
        return ExcludedDates()

    def error(code: str, name: str = "", /, **values: object) -> None:
        errors.append(ConfigProblem(code, (BLOCK, name) if name else BLOCK, **values))

    if not isinstance(value, dict):
        error("E206", setting=BLOCK, example="dates")
        return ExcludedDates()

    result: dict[str, object] = {}
    dates = value.get("dates")
    if not isinstance(dates, list) or not dates:
        error("E229", "dates" if dates is not None else "")
    else:
        days = [parse_date(day) for day in dates]
        if None in days:
            error("E236", "dates", value=dates[days.index(None)])
        else:
            result["dates"] = tuple(sorted({day.date() for day in days}))

    if value.get("message") is not None:
        if isinstance(value["message"], str):
            result["message"] = value["message"].strip()
        else:
            error("E205", "message", setting=f"{BLOCK}.message", default="")
    for name in ("messageDaysBefore", "messageTime"):
        if value.get(name) is not None:
            rule = RULES[f"{BLOCK}.{name}"]
            if rule.accepts(value[name]):
                result[name] = parse_time(value[name]) if name == "messageTime" else value[name]
            else:
                error(rule.code, name)
    return ExcludedDates(**result)


def find_excluded(prompts: Iterable[Prompt], config: Config, db_handler: DbHandler) -> dict[Prompt, date]:
    """
    The links of daily surveys that are not sent because of 'excludedDates'. The clock of each participant
    decides, and a survey after midnight can belong to the shift of the day before (see day_of).

    :return: these prompts and the excluded date each of them belongs to
    """
    dates = config.excludedDates
    candidates = {}
    for prompt in prompts if dates.dates else ():
        survey = config.surveys.get(prompt.survey)
        if survey is not None and survey.survey_type == SurveyType.DAILY and dates.are_near(planned_date(prompt)):
            candidates[prompt] = survey.schedule
    if not candidates:
        return {}

    clocks = db_handler.get_clocks()
    result = {}
    for prompt, schedule in candidates.items():
        clock = clocks.get(prompt.chat_id, Clock())
        day = day_of(prompt, clock.day_start(schedule), clock.offset)
        if day in dates.dates:
            result[prompt] = day
    return result
