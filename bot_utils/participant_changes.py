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

Participants change their wake-up time or time zone during the study: the setting 'participantChanges'.

Only links that are still to come move, always by the same amount of time. So the days of the study,
the order of the surveys and the breaks between them stay the same.
"""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, time, timedelta

from bot_utils.message_types import END
from bot_utils.prompts import SURVEY_DATE_FORMAT, Prompt

# What was changed (column 'setting' in the database and in changes.csv)
WAKEUP_TIME = "wakeup_time"
TIME_ZONE = "time_zone"

WAKEUP_COMMAND = "wakeup"
TIMEZONE_COMMAND = "timezone"


@dataclass
class ParticipantChanges:
    """
    What participants can change while they take part. The 'notify' settings send a message to the
    group of the study team (problemReports.groupId) after every change.
    """
    wakeupTime: bool = False
    notifyWakeupTime: bool = False
    timeZone: bool = False
    notifyTimeZone: bool = False

    def notifies(self, setting: str) -> bool:
        return self.notifyWakeupTime if setting == WAKEUP_TIME else self.notifyTimeZone


@dataclass(frozen=True)
class MovedPrompt:
    prompt: Prompt
    date: datetime          # the new date, on the clock of the computer
    is_over: bool = False   # it is already over, so the link is not sent


def move_to_wakeup_time(prompts: list[Prompt], surveys: Collection[str], old: time, new: time, offset: int,
                        now: datetime) -> list[MovedPrompt]:
    """
    The new dates after a participant changed the wake-up time. It counts from the next time they wake
    up: a day that began with the old wake-up time, or that would have begun already with the new one,
    stays as it is. So no link gets lost or comes twice.

    :param prompts: the open prompts of the participant that are still to come
    :param surveys: the names of the surveys that depend on the wake-up time
    :param offset: the time zone offset of the participant in seconds
    :param now: the current time on the clock of the computer
    """
    local_now = now + timedelta(seconds=offset)
    day = local_now.date()
    if min(datetime.combine(day, old), datetime.combine(day, new)) <= local_now:
        day += timedelta(days=1)
    first = datetime.combine(day, old) - timedelta(seconds=offset)
    shift = datetime.combine(day, new) - datetime.combine(day, old)
    return [MovedPrompt(prompt, date + shift) for prompt in prompts
            if prompt.survey in surveys and (date := planned_date(prompt)) >= first]


def move_to_time_zone(prompts: list[Prompt], old_offset: int, new_offset: int, now: datetime) -> list[MovedPrompt]:
    """
    The new dates after a participant changed the time zone: every link comes at the same time as
    before, but on the new clock.

    If this time is already over there, e.g. after a flight to the east, a daily survey is skipped.
    An end survey is too important for that and comes right away.
    """
    moved = []
    for prompt in prompts:
        date = planned_date(prompt) + timedelta(seconds=old_offset - new_offset)
        if date <= now and prompt.kind == END:
            date = (now + timedelta(minutes=1)).replace(second=0, microsecond=0)
        moved.append(MovedPrompt(prompt, date, is_over=date <= now))
    return moved


def planned_date(prompt: Prompt) -> datetime:
    return datetime.strptime(prompt.date, SURVEY_DATE_FORMAT)
