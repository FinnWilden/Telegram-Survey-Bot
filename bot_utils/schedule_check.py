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
Checks whether the dates of a schedule can end up in a wrong order: because of the random time
shift, or because a survey counts only some of the weekdays.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, time, timedelta

from bot_utils.config import Survey, Surveys, SurveySchedule
from bot_utils.time_util import TimeUtil

EXAMPLE_TIME = time(8, 0)               # wake-up time and start of work
EXAMPLE_WORKING_DAYS = [0, 1, 2, 3, 4]  # Monday to Friday
MONDAY = datetime(2027, 3, 1)
DAY_MINUTES = 24 * 60


def example_date_times(schedule: SurveySchedule, today: datetime = MONDAY) -> list[datetime]:
    return TimeUtil.survey_date_times(
        schedule, EXAMPLE_TIME, today=today, work_start=EXAMPLE_TIME, working_days=EXAMPLE_WORKING_DAYS)


def shortest_gap_minutes(schedule: SurveySchedule) -> int | None:
    """
    The shortest time between two dates of a survey, or None if it has only one. It is the same
    for all participants, because their wake-up time or start of work moves all dates together.
    """
    dates = example_date_times(replace(schedule, weekdays=None, workingDays=False, countOnlyMatchingDays=False))
    return min((int((later - earlier).total_seconds() // 60) for earlier, later in zip(dates, dates[1:])),
               default=None)


def largest_safe_shift(gap_minutes: int) -> int:
    """
    The largest 'randomTimeShiftMinutes' with which two dates cannot change places. One of them
    can be sent that much later, the other one that much earlier.
    """
    return max((gap_minutes - 1) // 2, 0)


def shift_overtakes(schedule: SurveySchedule) -> int | None:
    """
    The shortest time between two dates if the random time shift can change their order, or None.
    """
    gap = shortest_gap_minutes(schedule) if schedule.randomTimeShiftMinutes else None
    return gap if gap is not None and schedule.randomTimeShiftMinutes > largest_safe_shift(gap) else None


def shift_leaves_day(schedule: SurveySchedule) -> str | None:
    """
    Why the random time shift can move a date to another day, or None. With fixed times, this
    depends on midnight. Otherwise, a survey must not come before the wake-up time or the start of
    work, which can be shortly after midnight.
    """
    shift = schedule.randomTimeShiftMinutes
    for moment in schedule.times:
        minutes = moment.hour * 60 + moment.minute
        if minutes < shift or minutes + shift >= DAY_MINUTES:
            return f"the survey at {moment.strftime('%H:%M')} could be sent on the day before or after"
    for key, delays, event in (
        ("delayMinutesAfterWorkStart", schedule.delayMinutesAfterWorkStart, "start of work"),
        ("delayMinutesAfterWakeup", schedule.delayMinutesAfterWakeup, "wake-up time"),
    ):
        if delays and delays[0] < shift:
            return (f"the survey {delays[0]} minutes after the {event} could be sent before it, and even on the day "
                    f"before. The numbers in '{key}' must be at least {shift}")
    return None


def ends_too_early(surveys: Surveys) -> list[tuple[Survey, Survey]]:
    """
    End surveys that can come before the last date of a daily survey only because the daily survey
    counts matching days, as (end survey, daily survey).
    """
    result = []
    for daily in surveys.daily:
        if not daily.schedule.countOnlyMatchingDays:
            continue
        for end in surveys.end:
            if not end.schedule.useDayCalculation:
                continue
            all_days = replace(daily.schedule, countOnlyMatchingDays=False, weekdays=None, workingDays=False)
            if any(
                _starts_before_end_of(end.schedule, daily.schedule, today)
                and not _starts_before_end_of(end.schedule, all_days, today)
                for today in (MONDAY + timedelta(days=day) for day in range(7))
            ):
                result.append((end, daily))
    return result


def _starts_before_end_of(schedule: SurveySchedule, other: SurveySchedule, today: datetime) -> bool:
    dates, others = example_date_times(schedule, today), example_date_times(other, today)
    return bool(dates and others) and dates[0] < others[-1]
