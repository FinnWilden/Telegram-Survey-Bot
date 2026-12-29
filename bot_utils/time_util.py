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

import re
from datetime import date, datetime, timedelta, time
from typing import TYPE_CHECKING

from bot_utils.bot_utils import TimeSettings

if TYPE_CHECKING:
    from bot_utils.config import SurveySchedule

SAME_TIME_ZONE_SECONDS = 300   # clocks that differ by up to 5 minutes are in the same time zone
MAX_TIME_OFFSET_SECONDS = 26 * 60 * 60 + SAME_TIME_ZONE_SECONDS   # time zones range from UTC-12 to UTC+14
LOCAL_TIME = re.compile(
    r"(?P<date>\d{4}\.\d{1,2}\.\d{1,2}|\d{1,2}\.\d{1,2}\.(?:\d{4}|\d{2}))[\s,-]+"
    r"(?P<hour>\d{1,2})[:.](?P<minute>\d{2})(?:\s*Uhr)?", re.IGNORECASE)
TELEGRAM_DELETE_LIMIT = timedelta(hours=48)   # bots cannot delete older messages
TIME_PATTERN = re.compile(r"^(\d{1,2}):(\d{2})$")


def parse_time(value: object) -> time | None:
    """
    A time of the config ("HH:MM" in quotes), or None if the value is no such time.
    """
    match = TIME_PATTERN.match(value) if isinstance(value, str) else None
    if match is None or int(match.group(1)) > 23 or int(match.group(2)) > 59:
        return None
    return time(int(match.group(1)), int(match.group(2)))


def parse_date(value: object) -> datetime | None:
    """
    A date of the config ("YYYY-MM-DD", with or without quotes) at midnight, or None if the value is no date.
    """
    if isinstance(value, date):   # YAML reads dates without quotes itself
        return datetime(value.year, value.month, value.day)
    try:
        return datetime.strptime(str(value), "%Y-%m-%d")
    except ValueError:
        return None


class TimeUtil:
    """
    Helper class for time calculations and parsing.
    """

    @staticmethod
    def get_time_from_str(time_str: str) -> time:
        """
        Converts an string with the format "HH:MM" or "H:MM" to a time instance

        :param time_str: The time string
        :return: The time instance
        """
        return time.fromisoformat(time_str.zfill(5))

    @staticmethod
    def get_date_time(date: datetime, clock_time: time) -> datetime:
        """
        Combines a datetime and a time instance to one datetime instance.
        Therefore the time from the time instance and the year, month and day values from the date are used.

        :param date: The date
        :param clock_time: The time
        :return: The combined datetime
        """
        return datetime.combine(date.date(), clock_time)
    
    @staticmethod
    def generate_date_list(day_list: list[int], today: datetime | None = None) -> list[datetime]:
        """
        Generates a date list from a list of day offsets.

        Example:
        day_list = [0, 1, 2]
        means today, tomorrow, and the day after tomorrow.
        """
        today = today or datetime.now()

        return [
            today + timedelta(days=day_delta)
            for day_delta in day_list
        ]

    @staticmethod
    def generate_matching_date_list(day_list: list[int], today: datetime, weekdays: list[int]) -> list[datetime]:
        """
        Like generate_date_list, but counts only days with one of the given weekdays: 1 is the next
        such day after today, 2 the one after that, and so on. 0 is still today.
        """
        dates = {0: today}
        date = today
        for number in range(1, max(day_list, default=0) + 1):
            date += timedelta(days=1)
            while date.weekday() not in weekdays:
                date += timedelta(days=1)
            dates[number] = date
        return [dates[day] for day in day_list]

    @staticmethod
    def apply_time_offset(date_time: datetime, offset: int) -> datetime:
        """
        Converts a time on the participant's clock to the same moment on the server's clock.
        A participant who is one hour ahead (offset 3600) gets a survey for 09:00 at 08:00
        server time.

        :param date_time: the date and time on the participant's clock
        :param offset: the time zone offset of the participant (see get_time_offset)
        :return: the date and time on the server's clock
        """
        return date_time - timedelta(seconds=offset)

    @staticmethod
    def participant_now(offset: int = 0) -> datetime:
        """
        The current date and time on the participant's clock.

        :param offset: the time zone offset of the participant (see get_time_offset)
        :return: the participant's current date and time
        """
        return datetime.now() + timedelta(seconds=offset)

    @staticmethod
    def get_date_time_in(
        start_time: datetime | None = None,
        hours: int = 0,
        minutes: int = 0,
        seconds: int = 0,
    ) -> datetime:
        """
        Calculates the datetime in a specific future from a specific time-point.

        :param start_time: The start time point (default: datetime.now())
        :param hours: The hours in future (default: 0)
        :param seconds: The minutes in future (default: 0)
        :param minutes: The seconds in future (default: 0)
        :return: datetime in specific future
        """
        if start_time is None:
            start_time = datetime.now()
        return start_time + timedelta(hours=hours, minutes=minutes, seconds=seconds)

    @staticmethod
    def generate_date_time_list(
        dates: list[datetime],
        times: list[list[time]] | TimeSettings,
        offset: int = 0,
    ) -> list[datetime]:
        """
        Generates a list of datetime instances from a list of date-strings and a list of time-strings.

        :param dates: the list of date-strings
        :param times: the list of time-strings
        :param offset: the time offset
        :return: the list of datetime instances
        """

        if isinstance(times, list) and len(times) != len(dates):
            raise ValueError(
                f"Expected {len(dates)} time lists, got {len(times)}."
            )

        date_times: list[datetime] = []

        for i, date in enumerate(dates):

            if isinstance(times, TimeSettings):

                wakeup = TimeUtil.get_date_time(date, times.wakeup_time)
                date_times += [wakeup + timedelta(minutes=delay) for delay in times.delays_minutes_after_wakeup]

            else:
                for survey_time in times[i]:
                    date_times.append(
                        TimeUtil.get_date_time(date, survey_time)
                    )

        if offset:
            date_times = [
                TimeUtil.apply_time_offset(dt, offset)
                for dt in date_times
            ]

        return date_times

    @staticmethod
    def survey_date_times(
        schedule: SurveySchedule,
        wakeup_time: time | None = None,
        offset: int = 0,
        today: datetime | None = None,
        work_start: time | None = None,
        working_days: list[int] | None = None,
    ) -> list[datetime]:
        """
        All dates and times at which a daily or end survey is sent to a participant who
        subscribes today, in chronological order.

        The schedule's days and times are on the participant's clock; the returned datetimes
        are on the server's clock.

        :param schedule: the survey's schedule
        :param wakeup_time: the participant's wake-up time; required with useTimeCalculation
        :param offset: the participant's time zone offset in seconds
        :param today: the day of subscription (default: today on the participant's clock)
        :param work_start: the participant's usual start of work; required with
            delayMinutesAfterWorkStart
        :param working_days: the participant's working days; required with weekdays: "workingDays"
        :return: the list of datetimes
        """
        dates = TimeUtil.survey_days(schedule, today or TimeUtil.participant_now(offset), working_days)
        return TimeUtil.survey_times_on(schedule, dates, wakeup_time, offset, work_start)

    @staticmethod
    def survey_days(schedule: SurveySchedule, today: datetime, working_days: list[int] | None = None) -> list[datetime]:
        """
        The days of a daily or end survey for a participant who subscribes today, on their clock.
        """
        weekdays = working_days if schedule.workingDays else schedule.weekdays
        if schedule.workingDays and weekdays is None:
            raise ValueError("The working days are required with weekdays: \"workingDays\".")

        if schedule.useDayCalculation:
            if schedule.countOnlyMatchingDays:
                dates = TimeUtil.generate_matching_date_list(schedule.surveyDays, today, weekdays)
            else:
                dates = TimeUtil.generate_date_list(schedule.surveyDays, today)
        else:
            dates = list(schedule.dates)
        # The day decides, not the time: a survey after midnight still belongs to the day before if
        # its wake-up time or start of work was on that day.
        if weekdays is not None:
            dates = [date for date in dates if date.weekday() in weekdays]
        return dates

    @staticmethod
    def survey_times_on(schedule: SurveySchedule, dates: list[datetime], wakeup_time: time | None = None, offset: int = 0,
                        work_start: time | None = None) -> list[datetime]:
        """
        When a survey is sent on these days, on the server's clock and in chronological order.
        """
        if schedule.uses_work_start:
            if work_start is None:
                raise ValueError("The start of work is required with delayMinutesAfterWorkStart.")
            times: list[list[time]] | TimeSettings = TimeSettings(work_start, schedule.delayMinutesAfterWorkStart)
        elif schedule.useTimeCalculation:
            if wakeup_time is None:
                raise ValueError("A wake-up time is required when useTimeCalculation is enabled.")
            times = TimeSettings(wakeup_time, schedule.delayMinutesAfterWakeup)
        else:
            times = [list(schedule.times) for _ in dates]

        return sorted(TimeUtil.generate_date_time_list(dates, times, offset))

    @staticmethod
    def add_dates(
        date: datetime,
        time_settings: TimeSettings,
    ) -> list[datetime]:
        """
        Generates a datetime list from a specific date and timesettings.

        :param date: The date
        :param time_settings: The time settings.
        :return: list of all datetimes
        """
        return TimeUtil.generate_date_time_list(
            [date],
            time_settings,
        )

    @staticmethod
    def format_local_time(moment: datetime) -> str:
        """
        The date and time as participants see and type it, e.g. "29.12.2026 12:00".
        """
        return moment.strftime("%d.%m.%Y %H:%M")

    @staticmethod
    def parse_local_time(text: str) -> datetime | None:
        """
        Reads the date and time a participant typed: "29.12.2026 12:00", also with a year of two
        digits, a comma or "-" in between, or "Uhr" at the end. The bot asked for "2026.12.29-12:00" up to v3.0.0, and
        the texts of a config may still say so.

        :return: the date and time, or None if the text is something else
        """
        match = LOCAL_TIME.fullmatch(text.strip())
        if match is None:
            return None
        date_text = match["date"]
        date_format = "%Y.%m.%d" if date_text.index(".") == 4 else "%d.%m.%Y" if date_text[-3] != "." else "%d.%m.%y"
        try:
            return datetime.strptime(f"{date_text} {match['hour']}:{match['minute']}", f"{date_format} %H:%M")
        except ValueError:   # e.g. 31.02.2027 or 25:00
            return None

    @staticmethod
    def get_time_offset(participant_datetime: datetime) -> int:
        """
        Calculates the time zone offset with the given datetime: how many seconds the
        participant's clock is ahead of the server's clock (negative if it is behind).

        :param participant_datetime: the datetime of the participant
        :return: the time zone offset (int)
        """
        datetime_now = datetime.now().replace(second=0, microsecond=0)

        delta_seconds = int(
            (participant_datetime - datetime_now).total_seconds()
        )

        if -SAME_TIME_ZONE_SECONDS <= delta_seconds <= SAME_TIME_ZONE_SECONDS:
            return 0

        return delta_seconds
