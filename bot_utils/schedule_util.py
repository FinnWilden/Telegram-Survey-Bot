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

from dataclasses import replace
from datetime import date, datetime, time, timedelta
from random import uniform
from collections.abc import Callable

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.date import DateTrigger

from bot_utils.bot_enums import DeliveryState, SurveyType
from bot_utils.config import Config, Survey
from bot_utils.db_handler import SURVEY_DATE_FORMAT, DbHandler
from bot_utils.participant_changes import (
    MovedPrompt,
    day_of,
    move_to_day_start,
    move_to_time_zone,
    move_to_working_days,
    replan_days,
)
from bot_utils.excluded_dates import MAX_DAYS_APART, find_excluded
from bot_utils.message_types import excluded_date_type
from bot_utils.prompts import Clock, Prompt
from bot_utils.time_util import SAME_TIME_ZONE_SECONDS, TimeUtil
from bot_utils.weekdays import format_weekdays
from bot_utils.logging_strings import *


class BotScheduleError(Exception):
    pass


# a randomly shifted survey is planned at least this far ahead, so its job does not lie in the
# past by the time the scheduler looks at it
SHIFT_START_MARGIN = timedelta(minutes=1)


def survey_job_id(date: datetime, survey: Survey) -> str:
    """
    Id of the scheduler job that sends a survey at a date, e.g. "2027-03-02-08:30 morning".
    """
    return f"{date.strftime(SURVEY_DATE_FORMAT)} {survey.name}"


def start_links_job_id(chat_id: int) -> str:
    """
    Id of the scheduler job that tries again to send the start links to a participant.
    """
    return f"start links {chat_id} retry"


def survey_deadline(date: datetime, survey: Survey, config: Config) -> datetime:
    """
    Until when the link of a survey date may be sent: 'maxSendDelayMinutes' after the latest
    regular send time, which includes the survey's random time shift.
    """
    shift = survey.schedule.randomTimeShiftMinutes if survey.schedule else 0
    return date + timedelta(minutes=shift + config.maxSendDelayMinutes)


def reminder_deadline(date: datetime, config: Config) -> datetime:
    """
    Until when a reminder or a start link may be sent. The stored date has no seconds, so it is
    regularly sent up to one minute after it.
    """
    return date + timedelta(minutes=1 + config.maxSendDelayMinutes)


class ScheduleUtil:
    """
    Util class to schedule different jobs.
    """
    scheduler: BackgroundScheduler
    config: Config
    db_handler: DbHandler
    logger: logging.Logger

    def __init__(self, scheduler: BackgroundScheduler, config: Config, db_handler: DbHandler) -> None:
        """
        Constructor.

        :param scheduler: The BackgroundScheduler instance
        :param config: The Config instance
        :param db_handler: The DatabaseHandler instance
        """
        self.scheduler: BackgroundScheduler = scheduler
        self.config: Config = config
        self.db_handler: DbHandler = db_handler
        self.logger = logging.getLogger(__name__)

    def schedule_reminder(self,
                          exec_function: Callable,
                          survey: Survey,
                          prompt_ids: list[int]) -> None:
        """
        Schedules the reminder of a survey whose link was just sent.

        :param exec_function: The execution function to send the reminder
        :param survey: The survey whose link was sent
        :param prompt_ids: The prompts whose link was sent
        :return: None
        """
        if not prompt_ids:
            return
        run_date = TimeUtil.get_date_time_in(hours=survey.reminder.delayHours, minutes=survey.reminder.delayMinutes)
        date_str = self.schedule_reminder_at(exec_function, run_date, prompt_ids, survey)
        self.db_handler.plan_reminders(prompt_ids, date_str)

    def schedule_reminder_at(self,
                             exec_function: Callable,
                             run_date: datetime,
                             prompt_ids: list[int],
                             survey: Survey) -> str:
        """
        Schedules a reminder of a survey for the given prompts at run_date.
        Used for new reminders and to reschedule stored reminders after a restart.

        :param exec_function: The execution function to send the reminder
        :param run_date: When the reminder is sent
        :param prompt_ids: The prompts the reminder belongs to, one per participant
        :param survey: The survey the reminder belongs to
        :return: The reminder date string, which is stored with the prompts
        """
        date_str = run_date.strftime(SURVEY_DATE_FORMAT)
        self.scheduler.add_job(exec_function,
                               trigger=DateTrigger(run_date=run_date),
                               args=[prompt_ids, date_str, survey.name])
        return date_str

    def schedule_retry(self, exec_function: Callable, delay_seconds: float, args: list, job_id: str) -> None:
        """
        Schedules another attempt to send a survey or reminder that did not reach everyone.

        :param exec_function: The execution function to send it
        :param delay_seconds: When to try again
        :param args: The arguments of the execution function
        :param job_id: The id of the job; a planned attempt with the same id is replaced
        :return: None
        """
        self.scheduler.add_job(exec_function,
                               trigger=DateTrigger(run_date=datetime.now() + timedelta(seconds=delay_seconds)),
                               args=args,
                               id=job_id,
                               replace_existing=True)

    def add_jobs_from_list(self, datetime_list: list[datetime], exec_function: Callable, survey: Survey) -> None:
        """
        Add multiple jobs (one for every datetime in datetime_list) to the scheduler instance.
        Participants with the same survey date share one job.

        :param datetime_list: The datetime list
        :param exec_function: The function to run on job execution
        :param survey: The survey to send
        :return: None
        """
        for date in datetime_list:
            if self.scheduler.get_job(survey_job_id(date, survey)) is None:
                self.add_job(date, exec_function, survey)

    def add_job(self, date: datetime, exec_function: Callable, survey: Survey) -> None:
        """
        Adds a single job with an execution function. Job will be executed at the date,
        shifted randomly by up to the survey's 'randomTimeShiftMinutes' earlier or later
        (see send_window). A date that is already over (after a restart) is executed right away.

        :param date: The execution date of the job
        :param exec_function: The function to run at job execution
        :param survey: The survey to send
        :return: None
        """
        earliest, jitter = self.send_window(date, survey)
        job_id = survey_job_id(date, survey)
        self.logger.debug(SU_ADD_JOB.format(job_id))
        self.scheduler.add_job(exec_function,
                               trigger=DateTrigger(run_date=earliest + timedelta(seconds=uniform(0, jitter))),
                               args=[survey.name, job_id, date.strftime(SURVEY_DATE_FORMAT)],
                               id=job_id)

    @staticmethod
    def send_window(date: datetime, survey: Survey, now: datetime | None = None) -> tuple[datetime, int]:
        """
        When a survey date may be sent with the survey's 'randomTimeShiftMinutes': from that many
        minutes before the date to that many minutes after it.

        The window never starts in the past, so a date that is still to come is not lost: a
        survey due in 3 minutes with a shift of 10 minutes is sent between one minute from now
        and 10 minutes after the date. A date that is already over keeps its time.

        :param date: the survey date
        :param survey: the survey
        :param now: the current time (default: now)
        :return: the earliest send time and the random seconds that are added to it
        """
        shift = timedelta(minutes=survey.schedule.randomTimeShiftMinutes if survey.schedule else 0)
        if not shift:
            return date, 0
        now = (now or datetime.now()).replace(microsecond=0)
        earliest = max(date - shift, min(date, now + SHIFT_START_MARGIN))
        return earliest, int((date + shift - earliest).total_seconds())

    def add_new_subscriber(self,
                           chat_id: int,
                           condition: int,
                           exec_function: Callable,
                           wakeup_time: time | None = None,
                           work_start: time | None = None,
                           working_days: list[int] | None = None) -> None:
        """
        Plans all daily and end surveys of a new subscriber. Dates that are already over are
        stored, but never sent.

        :param chat_id: The chat id of the new subscriber
        :param condition: The condition of the new subscriber
        :param exec_function: The execution function (send_notification_broadcast)
        :param wakeup_time: The wake-up time of the new subscriber
        :param work_start: When the new subscriber usually starts work
        :param working_days: The working days of the new subscriber (0 = Monday)
        :return: None
        """
        time_offset = self.db_handler.get_time_offset(chat_id)

        now = datetime.now()
        for survey in self.config.surveys.scheduled():
            date_times = self.survey_date_times(survey, wakeup_time, time_offset, work_start, working_days)
            if not date_times:
                self.logger.warning(SU_NO_DATES.format(survey.describe(), chat_id))
            self.db_handler.insert_survey_dates(
                chat_id, survey.survey_type, survey.name, date_times, condition, skip_until=now
            )
            self.add_jobs_from_list([date for date in date_times if date > now], exec_function, survey)

    def change_wakeup_time(self, chat_id: int, new: time, exec_function: Callable) -> None:
        """
        Moves the coming surveys of a participant to a new wake-up time, see move_to_day_start().

        :param exec_function: The execution function (send_notification_broadcast)
        """
        self._change_day_start(
            chat_id, self.db_handler.get_wakeup_time(chat_id), new, self.db_handler.change_wakeup_time, WAKEUP_TIME_CHANGED,
            [survey for survey in self.config.surveys.scheduled() if survey.schedule.useTimeCalculation], exec_function)

    def change_work_start(self, chat_id: int, new: time, exec_function: Callable) -> None:
        """
        Moves the coming surveys of a participant to a new start of work, see move_to_day_start().

        :param exec_function: The execution function (send_notification_broadcast)
        """
        self._change_day_start(
            chat_id, self.db_handler.get_work_start(chat_id), new, self.db_handler.change_work_start, WORK_START_CHANGED,
            [survey for survey in self.config.surveys.scheduled() if survey.schedule.uses_work_start], exec_function)

    def _change_day_start(self, chat_id: int, old: time | None, new: time, store: Callable, log_msg: str,
                          surveys: list[Survey], exec_function: Callable) -> None:
        if new == old:
            return
        moved: list[MovedPrompt] = []
        resting: list[MovedPrompt] = []
        if old is not None:
            now = datetime.now()
            moved, resting = self._move_coming(chat_id, now, lambda prompts: move_to_day_start(
                prompts, [survey.name for survey in surveys], old, new, self.db_handler.get_time_offset(chat_id), now))
        store(chat_id, old, new, moved + resting)
        self.logger.info(log_msg.format(
            chat_id, old.strftime("%H:%M") if old else "-", new.strftime("%H:%M"), len(moved)))
        self._add_moved_jobs(moved, exec_function)

    def _move_coming(self, chat_id: int, now: datetime,
                     move: Callable[[list[Prompt]], list[MovedPrompt]]) -> tuple[list[MovedPrompt], list[MovedPrompt]]:
        """
        Move all prompts that are still to come. Those on days that are no working days any more move as
        well, but stay skipped: they are used again if the participant takes the days back.

        :return: the changes of open prompts and of skipped ones
        """
        moved = move(self.db_handler.query_coming_prompts(chat_id, now))
        resting = move(self.db_handler.query_coming_prompts(chat_id, now, DeliveryState.SKIPPED))
        return moved, [replace(entry, is_skipped=True) for entry in resting]

    def change_working_days(self, chat_id: int, new: list[int], exec_function: Callable) -> None:
        """
        Plans the coming surveys of a participant for new working days. They count from tomorrow on, on the
        participant's clock.

        :param new: The new working days (0 = Monday)
        :param exec_function: The execution function (send_notification_broadcast)
        """
        old = self.db_handler.get_working_days(chat_id)
        if new == old:
            return
        moved: list[MovedPrompt] = []
        added: dict[str, list[datetime]] = {}
        if old is not None:
            for survey in self.config.surveys.scheduled():
                if survey.schedule.workingDays:
                    changed, dates = self._replan_working_days(chat_id, survey, old, new)
                    moved += changed
                    if dates:
                        added[survey.name] = dates
        self.db_handler.change_working_days(chat_id, old, new, moved, added)
        skipped = sum(entry.is_skipped for entry in moved)
        self.logger.info(WORKING_DAYS_CHANGED.format(
            chat_id, format_weekdays(old) if old else "-", format_weekdays(new),
            len(moved) - skipped + sum(map(len, added.values())), skipped))
        self._add_moved_jobs(moved, exec_function)
        for name, dates in added.items():
            self.add_jobs_from_list(dates, exec_function, self.config.surveys.get(name))

    def _replan_working_days(self, chat_id: int, survey: Survey, old: list[int],
                             new: list[int]) -> tuple[list[MovedPrompt], list[datetime]]:
        """
        :return: the changed prompts of a survey, and the dates that need a new prompt
        """
        now = datetime.now()
        offset = self.db_handler.get_time_offset(chat_id)
        first = (now + timedelta(seconds=offset)).date() + timedelta(days=1)
        schedule = survey.schedule
        clock = Clock(offset, self.db_handler.get_wakeup_time(chat_id), self.db_handler.get_work_start(chat_id))

        def coming(state: DeliveryState) -> dict:
            return {prompt: day_of(prompt, clock.day_start(schedule), offset)
                    for prompt in self.db_handler.query_coming_prompts(chat_id, now, state) if prompt.survey == survey.name}

        if schedule.countOnlyMatchingDays:
            return move_to_working_days(coming(DeliveryState.OPEN), old, new, first), []
        subscribed_at = self.db_handler.get_subscription_day(chat_id)
        # an end survey is too important to be left out because of a change
        if survey.survey_type == SurveyType.END or subscribed_at is None and schedule.useDayCalculation:
            return [], []
        days = {day.date(): day for day in TimeUtil.survey_days(schedule, subscribed_at, new)}
        return replan_days(
            coming(DeliveryState.OPEN), coming(DeliveryState.SKIPPED), days,
            lambda day: TimeUtil.survey_times_on(schedule, [days[day]], clock.wakeup_time, offset, clock.work_start), first)

    def skip_excluded(self, prompts: list[Prompt], what: str, date_str: str) -> list[Prompt]:
        """
        Leave out the links of daily surveys on an excluded date.

        :param what: the survey and date_str: when it was planned, for the log
        :return: the prompts whose links are sent
        """
        excluded = find_excluded(prompts, self.config, self.db_handler)
        if not excluded:
            return prompts
        self.db_handler.set_prompt_state([prompt.id for prompt in excluded], DeliveryState.SKIPPED)
        self.logger.info(EXCLUDED_DATE_SKIPPED.format(
            what, date_str, len(excluded), ", ".join(sorted({day.isoformat() for day in excluded.values()}))))
        return [prompt for prompt in prompts if prompt not in excluded]

    def due_excluded_date_messages(self, now: datetime) -> dict[date, list[Prompt]]:
        """
        Who has to be told now that there are no surveys on an excluded date: everybody who would get a
        daily survey on it and does not know it yet.

        :return: excluded date -> one prompt per participant
        """
        result: dict[date, list[Prompt]] = {}
        dates = self.config.excludedDates
        for day in dates.with_message(now):
            midnight = datetime.combine(day, time())
            prompts = self.db_handler.query_daily_prompts(
                midnight - timedelta(days=MAX_DAYS_APART), midnight + timedelta(days=MAX_DAYS_APART + 1), now)
            excluded = find_excluded(prompts, self.config, self.db_handler)
            clocks = self.db_handler.get_clocks()
            told = self.db_handler.get_recipients(excluded_date_type(day))
            people = {prompt.chat_id: prompt for prompt, excluded_day in excluded.items()
                      if excluded_day == day and prompt.chat_id not in told
                      and dates.message_is_due(day, now + timedelta(seconds=clocks.get(prompt.chat_id, Clock()).offset))}
            if people:
                result[day] = list(people.values())
        return result

    def change_time_offset(self, chat_id: int, new: int, exec_function: Callable) -> None:
        """
        Moves the coming surveys of a participant to a new time zone, see move_to_time_zone().

        :param new: The new time zone offset in seconds
        :param exec_function: The execution function (send_notification_broadcast)
        """
        old = self.db_handler.get_time_offset(chat_id)
        if abs(new - old) <= SAME_TIME_ZONE_SECONDS:
            return
        now = datetime.now()
        moved, resting = self._move_coming(chat_id, now, lambda prompts: move_to_time_zone(prompts, old, new, now))
        self.db_handler.change_time_offset(chat_id, old, new, moved + resting)
        skipped = sum(entry.is_skipped for entry in moved)
        self.logger.info(TIME_ZONE_CHANGED.format(
            chat_id, round(old / 60), round(new / 60), len(moved) - skipped, skipped))
        self._add_moved_jobs(moved, exec_function)

    def _add_moved_jobs(self, moved: list[MovedPrompt], exec_function: Callable) -> None:
        """
        The jobs of the old dates stay, because other participants may have them, too. A job that finds
        nobody does nothing.
        """
        for entry in moved:
            survey = self.config.surveys.get(entry.prompt.survey)
            if survey is not None and not entry.is_skipped:
                self.add_jobs_from_list([entry.date], exec_function, survey)

    @staticmethod
    def survey_date_times(survey: Survey,
                          wakeup_time: time | None,
                          offset: int = 0,
                          work_start: time | None = None,
                          working_days: list[int] | None = None) -> list[datetime]:
        """
        The dates and times of a daily or end survey for a participant who subscribes now.

        :param survey: the survey
        :param wakeup_time: the wake-up time of the participant
        :param offset: the time zone offset of the participant
        :param work_start: when the participant usually starts work
        :param working_days: the working days of the participant
        :return: list of datetimes
        """
        if survey.schedule.useTimeCalculation and wakeup_time is None:
            raise BotScheduleError("Wakeup time is required when useTimeCalculation is enabled.")
        return TimeUtil.survey_date_times(
            survey.schedule, wakeup_time, offset, work_start=work_start, working_days=working_days)
