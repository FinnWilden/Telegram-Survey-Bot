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
import logging
from collections import Counter
from datetime import datetime
from typing import Callable

from bot_utils.config import Survey
from bot_utils.bot_enums import DeliveryState
from bot_utils.db_handler import SURVEY_DATE_FORMAT, DbHandler
from bot_utils.logging_strings import *
from bot_utils.schedule_util import ScheduleUtil, reminder_deadline, start_links_job_id, survey_deadline


class EmergencyStart:
    """
    Class for the Emergency-Start: reschedules the planned survey dates and reminders that
    are stored in the database when the bot starts again.

    Dates that became due while the bot was not running are sent right away, unless they are more
    than 'maxSendDelayMinutes' late; those are marked as missed.
    """
    schedule_util: ScheduleUtil
    db_handler: DbHandler
    logger: logging.Logger

    def __init__(self,
                 schedule_util: ScheduleUtil,
                 db_handler: DbHandler,
                 exec_function: Callable,
                 reminder_function: Callable,
                 start_links_function: Callable) -> None:
        """
        Constructor.\n
        After initializing all fields, this constructor will automatically run the check, if an emergency-start
        is possible.

        :param schedule_util: the schedule util instance
        :param db_handler: the database handler instance
        :param exec_function: the send notification broadcast function of the bot main file
        :param reminder_function: the send survey reminder function of the bot main file
        :param start_links_function: the send start links function of the bot main file
        """
        self.schedule_util = schedule_util
        self.db_handler = db_handler
        self.logger = logging.getLogger(__name__)
        self.progress(exec_function, reminder_function, start_links_function)

    def _survey(self, name: str) -> Survey | None:
        return self.schedule_util.config.surveys.get(name)

    def progress(self, exec_function: Callable, reminder_function: Callable, start_links_function: Callable) -> None:
        """
        Handles the whole emergency-start progress.

        :param exec_function: the send notification broadcast function of the bot main file
        :param reminder_function: the send survey reminder function of the bot main file
        :param start_links_function: the send start links function of the bot main file
        :return: None
        """
        self.mark_missed()
        future_dates = self.get_future_survey_dates()
        future_reminders = self.get_future_reminders()
        self.report_unknown_surveys(future_dates, future_reminders)

        known_dates = [(date, survey) for date, name in future_dates if (survey := self._survey(name)) is not None]
        known_reminders = [
            (date, survey, prompt_ids)
            for (date, name), prompt_ids in future_reminders.items()
            if (survey := self._survey(name)) is not None and survey.reminder.enabled
        ]

        # participants whose start links did not arrive before the bot was stopped
        waiting_for_start = list(dict.fromkeys(
            prompt.chat_id for prompt in self.db_handler.query_open_start_prompts()
            if self._survey(prompt.survey) is not None
        ))

        count = len(known_dates) + len(known_reminders) + len(waiting_for_start)
        if count:
            if self.ask_for_emergency_start(count):
                self.restore_start_links(waiting_for_start, start_links_function)
                self.restore_scheduler_entries(known_dates, exec_function)
                self.restore_reminders(known_reminders, reminder_function)
            else:
                if self.ask_for_database_cleanup():
                    self.db_handler.unsubscribe_all()
                    self.logger.info(EMERGENCY_DATES_IGNORE_DELETE.format(count))
                else:
                    self.logger.info(EMERGENCY_DATES_IGNORE.format(count))

    def _survey_date_is_open(self, date: datetime, name: str, now: datetime) -> bool:
        """
        True when a stored survey date can still be sent.
        """
        survey = self._survey(name)
        if survey is None:
            return now < date
        return now <= survey_deadline(date, survey, self.schedule_util.config)

    def _reminder_is_open(self, date: datetime, now: datetime) -> bool:
        return now <= reminder_deadline(date, self.schedule_util.config)

    def mark_missed(self) -> None:
        """
        Mark survey dates and reminders that are too late to be sent as missed, and report them.
        """
        now = datetime.now()
        missed: Counter[str] = Counter()

        for date, name in self.db_handler.query_survey_dates():
            survey = self._survey(name)
            if survey is None or self._survey_date_is_open(date, name, now):
                continue
            date_str = date.strftime(SURVEY_DATE_FORMAT)
            prompts = self.schedule_util.skip_excluded(
                self.db_handler.query_open_prompts(date_str, survey.survey_type, name), survey.describe(), date_str)
            if not prompts:
                continue
            self.db_handler.set_prompt_state([prompt.id for prompt in prompts], DeliveryState.MISSED)
            missed[f"link of '{name}'"] += len(prompts)

        for prompt in self.db_handler.query_open_start_prompts():
            if not self._reminder_is_open(datetime.strptime(prompt.date, SURVEY_DATE_FORMAT), now):
                self.db_handler.set_prompt_state([prompt.id], DeliveryState.MISSED)
                missed[f"link of '{prompt.survey}'"] += 1

        for (date, name), prompt_ids in self.db_handler.query_reminders().items():
            survey = self._survey(name)
            if survey is None or not survey.reminder.enabled or self._reminder_is_open(date, now):
                continue
            self.db_handler.set_reminder_state(prompt_ids, DeliveryState.MISSED)
            missed[f"reminder of '{name}'"] += len(prompt_ids)

        # dates of surveys that are not in the config are never sent; see report_unknown_surveys()
        known_names = [survey.name for survey in self.schedule_util.config.surveys.all()]
        self.db_handler.set_unknown_surveys_missed(known_names, now.strftime(SURVEY_DATE_FORMAT))

        if missed:
            details = ", ".join(f"{label} ({count})" for label, count in sorted(missed.items()))
            self.logger.warning(EMERGENCY_MISSED.format(self.schedule_util.config.maxSendDelayMinutes, details))

    def report_unknown_surveys(self,
                               future_dates: list[tuple[datetime, str]],
                               future_reminders: dict[tuple[datetime, str], list[int]]) -> None:
        """
        Warn about stored dates of surveys that are not in the config (any more): they are not sent.
        """
        unknown = Counter(name for _, name in future_dates if self._survey(name) is None)
        unknown.update(name for _, name in future_reminders if self._survey(name) is None)
        if unknown:
            names = ", ".join(
                f"'{name}' ({count})" if name else f"from an older version of the bot ({count})"
                for name, count in sorted(unknown.items())
            )
            self.logger.warning(EMERGENCY_UNKNOWN_SURVEYS.format(sum(unknown.values()), names))

    def get_future_reminders(self) -> dict[tuple[datetime, str], list[int]]:
        """
        Queries the stored reminders that are still ahead or can still be sent late.

        :return: (reminder date, survey name) -> prompt IDs
        """
        datetime_now = datetime.now()
        return {
            key: prompt_ids
            for key, prompt_ids in self.db_handler.query_reminders().items()
            if self._reminder_is_open(key[0], datetime_now)
        }

    def restore_reminders(self,
                          future_reminders: list[tuple[datetime, Survey, list[int]]],
                          reminder_function: Callable) -> None:
        """
        Reschedules stored reminders as reminders (question with Yes/No buttons).

        :param future_reminders: (reminder date, survey, prompt IDs)
        :param reminder_function: the send survey reminder function of the bot main file
        :return: None
        """
        if not future_reminders:
            return
        self.logger.info(EMERGENCY_REMINDERS_RESCHEDULE.format(len(future_reminders)))
        for reminder_date, survey, prompt_ids in future_reminders:
            self.schedule_util.schedule_reminder_at(reminder_function, reminder_date, prompt_ids, survey)

    def restore_start_links(self, chat_ids: list[int], start_links_function: Callable) -> None:
        """
        Sends the start links again that did not arrive before the bot was stopped.
        """
        for chat_id in chat_ids:
            self.schedule_util.schedule_retry(start_links_function, 0, [chat_id], start_links_job_id(chat_id))

    def get_future_survey_dates(self) -> list[tuple[datetime, str]]:
        """
        Queries the survey dates that are still ahead or can still be sent late, to reschedule them.

        :return: list of dates (datetime, survey name)
        """
        datetime_now = datetime.now()
        return sorted(
            (date, name) for date, name in self.db_handler.query_survey_dates()
            if self._survey_date_is_open(date, name, datetime_now)
        )

    def ask_yes_no(self, message: str, default: bool) -> bool:
        """
        Ask a yes/no question in the command line.

        Without a terminal to answer in (e.g. when the bot runs as a background service),
        the default is used instead of stopping the bot.
        """
        while True:
            self.logger.warning(message)
            try:
                answer = input("[y/n]: ").strip().lower()
            except EOFError:
                self.logger.warning(EMERGENCY_NO_TERMINAL.format("y" if default else "n"))
                return default

            if answer in ("y", "yes"):
                return True

            if answer in ("n", "no"):
                return False

            self.logger.warning("Please enter 'y' or 'n'.")

    def ask_for_emergency_start(self, count_future_dates: int) -> bool:
        """
        Ask whether future survey dates should be rescheduled.
        """
        return self.ask_yes_no(
            EMERGENCY_DATES_FOUND.format(count_future_dates),
            default=True,
        )

    def ask_for_database_cleanup(self) -> bool:
        """
        Ask whether all current database entries should be deleted.
        """
        # never delete data without an explicit answer
        return self.ask_yes_no(EMERGENCY_DATES_WARN, default=False)

    def restore_scheduler_entries(self,
                                  future_dates: list[tuple[datetime, Survey]],
                                  exec_function: Callable) -> None:
        """
        Reschedules all entries of the given future dates list with the send_notification_broadcast
        function (given as exec_function parameter).

        :param future_dates: the future survey dates (datetime, survey)
        :param exec_function: the send notification broadcast function of the bot main file
        :return: None
        """
        self.logger.info(EMERGENCY_DATES_RESCHEDULE.format(len(future_dates)))
        for date, survey in future_dates:
            self.schedule_util.add_job(date, exec_function, survey)
