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

Participants change their own times during the study: the setting 'participantChanges'.

Only links that are still to come change. A new wake-up time, start of work or time zone moves them by the
same amount of time, so the days of the study, the order of the surveys and the breaks between them stay
the same. New working days change the days on which the surveys come.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Collection
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from itertools import zip_longest

from bot_utils.message_types import END
from bot_utils.prompts import SURVEY_DATE_FORMAT, Prompt

# What was changed (column 'setting' in the database and in changes.csv)
WAKEUP_TIME = "wakeup_time"
WORKING_DAYS = "working_days"
WORK_START = "work_start"
TIME_ZONE = "time_zone"
CHANGEABLE = (WAKEUP_TIME, WORKING_DAYS, WORK_START, TIME_ZONE)

WAKEUP_COMMAND = "wakeup"
WORKING_DAYS_COMMAND = "workingdays"
WORK_START_COMMAND = "workstart"
TIMEZONE_COMMAND = "timezone"
CHANGE_COMMANDS = (WAKEUP_COMMAND, WORKING_DAYS_COMMAND, WORK_START_COMMAND, TIMEZONE_COMMAND)


@dataclass
class ParticipantChanges:
    """
    What participants can change while they take part.
    """
    wakeupTime: bool = False
    workingDays: bool = False
    workStart: bool = False
    timeZone: bool = False


@dataclass(frozen=True)
class MovedPrompt:
    prompt: Prompt
    date: datetime          # the new date, on the clock of the computer
    is_skipped: bool = False   # the link is not sent: the date is already over, or no working day any more


def move_to_day_start(prompts: list[Prompt], surveys: Collection[str], old: time, new: time, offset: int,
                        now: datetime) -> list[MovedPrompt]:
    """
    The new dates after a participant changed the wake-up time or the start of work. It counts from the
    next time they wake up or start work: a day that began with the old time, or that would have begun
    already with the new one, stays as it is. So no link gets lost or comes twice.

    :param prompts: the open prompts of the participant that are still to come
    :param surveys: the names of the surveys that depend on this time
    :param offset: the time zone offset of the participant in seconds
    :param now: the current time on the clock of the computer
    """
    local_now = now + timedelta(seconds=offset)
    day = local_now.date()
    if min(datetime.combine(day, old), datetime.combine(day, new)) <= local_now:
        day += timedelta(days=1)
    first = datetime.combine(day, old) - timedelta(seconds=offset)
    shift = datetime.combine(day, new) - datetime.combine(day, old)
    return [MovedPrompt(prompt, moment + shift) for prompt in prompts
            if prompt.survey in surveys and (moment := planned_date(prompt)) >= first]


def move_to_time_zone(prompts: list[Prompt], old_offset: int, new_offset: int, now: datetime) -> list[MovedPrompt]:
    """
    The new dates after a participant changed the time zone: every link comes at the same time as
    before, but on the new clock.

    If this time is already over there, e.g. after a flight to the east, a daily survey is skipped.
    An end survey is too important for that and comes right away.
    """
    moved = []
    for prompt in prompts:
        moment = planned_date(prompt) + timedelta(seconds=old_offset - new_offset)
        if moment <= now and prompt.kind == END:
            moment = (now + timedelta(minutes=1)).replace(second=0, microsecond=0)
        moved.append(MovedPrompt(prompt, moment, is_skipped=moment <= now))
    return moved


def day_of(prompt: Prompt, day_start: time | None, offset: int) -> date:
    """
    The day a prompt belongs to on the participant's clock. A survey after midnight belongs to the day
    before if the wake-up time or the start of work was on that day.

    :param day_start: the wake-up time or start of work, if the survey depends on it
    :param offset: the time zone offset of the participant in seconds
    """
    start = timedelta(hours=day_start.hour, minutes=day_start.minute) if day_start else timedelta(0)
    return (planned_date(prompt) + timedelta(seconds=offset) - start).date()


def move_to_working_days(prompts: dict[Prompt, date], old: Collection[int], new: Collection[int],
                         first: date) -> list[MovedPrompt]:
    """
    The new dates of a survey that counts only working days, after a participant changed them: the third
    working day from now on is still the third one, so every day of the study keeps its links.

    :param prompts: the open prompts and the day each of them belongs to
    :param old: the working days up to now (0 = Monday)
    :param first: the first day that can change
    """
    def days_from(weekdays: Collection[int], start: date):
        day = start
        while True:
            if day.weekday() in weekdays:
                yield day
            day += timedelta(days=1)

    moved = []
    for prompt, day in prompts.items():
        if day < first:
            continue
        number = sum((first + timedelta(days=step)).weekday() in old for step in range((day - first).days + 1))
        new_days = days_from(new, first)
        new_day = next(new_days)
        for _ in range(number - 1):
            new_day = next(new_days)
        moved.append(MovedPrompt(prompt, planned_date(prompt) + (new_day - day)))
    return moved


def replan_days(prompts: dict[Prompt, date], skipped: dict[Prompt, date], days: Collection[date],
                times_on: Callable[[date], list[datetime]], first: date) -> tuple[list[MovedPrompt], list[datetime]]:
    """
    The new dates of a survey that takes place on fixed days of the study if they are working days, after
    a participant changed the working days: links on other days are skipped, and days that are working
    days now get theirs.

    :param prompts: the open prompts and the day each of them belongs to
    :param skipped: the same for prompts that were skipped because of an earlier change; they are used
        again, so a day has the same prompt IDs when it becomes a working day again
    :param days: the days on which the survey takes place now
    :param times_on: when the survey is sent on a day, on the clock of the computer
    :param first: the first day that can change
    :return: the changed prompts, and the dates that need a new prompt
    """
    changed = [MovedPrompt(prompt, planned_date(prompt), is_skipped=True)
               for prompt, day in prompts.items() if day >= first and day not in days]
    unused = defaultdict(list)
    for prompt, day in skipped.items():
        unused[day].append(prompt)
    added = []
    for day in sorted(set(days) - set(prompts.values())):
        if day < first:
            continue
        for prompt, moment in zip_longest(unused[day], times_on(day)):
            if prompt is None:
                added.append(moment)
            elif moment is not None:
                changed.append(MovedPrompt(prompt, moment))
    return changed, added


def planned_date(prompt: Prompt) -> datetime:
    return datetime.strptime(prompt.date, SURVEY_DATE_FORMAT)
