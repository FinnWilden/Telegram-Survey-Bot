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
from bot_utils.db_handler import DbHandler
from bot_utils.logging_strings import *
from bot_utils.schedule_util import ScheduleUtil


class EmergencyStart:
    """
    Class for the Emergency-Start: reschedules the planned survey dates and reminders that
    are stored in the database when the bot starts again.
    """
    schedule_util: ScheduleUtil
    db_handler: DbHandler
    logger: logging.Logger

    def __init__(self,
                 schedule_util: ScheduleUtil,
                 db_handler: DbHandler,
                 exec_function: Callable,
                 reminder_function: Callable) -> None:
        """
        Constructor.\n
        After initializing all fields, this constructor will automatically run the check, if an emergency-start
        is possible.

        :param schedule_util: the schedule util instance
        :param db_handler: the database handler instance
        :param exec_function: the send notification broadcast function of the bot main file
        :param reminder_function: the send survey reminder function of the bot main file
        """
        self.schedule_util = schedule_util
        self.db_handler = db_handler
        self.logger = logging.getLogger(__name__)
        self.progress(exec_function, reminder_function)

    def _survey(self, name: str) -> Survey | None:
        return self.schedule_util.config.surveys.get(name)

    def progress(self, exec_function: Callable, reminder_function: Callable) -> None:
        """
        Handles the whole emergency-start progress.

        :param exec_function: the send notification broadcast function of the bot main file
        :param reminder_function: the send survey reminder function of the bot main file
        :return: None
        """
        future_dates = self.get_future_survey_dates()
        future_reminders = self.get_future_reminders()
        self.report_unknown_surveys(future_dates, future_reminders)

        known_dates = [(date, survey) for date, name in future_dates if (survey := self._survey(name)) is not None]
        known_reminders = [
            (date, survey, chat_ids)
            for (date, name), chat_ids in future_reminders.items()
            if (survey := self._survey(name)) is not None and survey.reminder.enabled
        ]

        count = len(known_dates) + len(known_reminders)
        if count:
            if self.ask_for_emergency_start(count):
                self.restore_scheduler_entries(known_dates, exec_function)
                self.restore_reminders(known_reminders, reminder_function)
            else:
                if self.ask_for_database_cleanup():
                    self.db_handler.delete_all_subscribers()
                    self.logger.info(EMERGENCY_DATES_IGNORE_DELETE.format(count))
                else:
                    self.logger.info(EMERGENCY_DATES_IGNORE.format(count))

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
        Queries the stored reminders that are still ahead.

        :return: (reminder date, survey name) -> chat ids to remind
        """
        datetime_now = datetime.now()
        return {
            key: chat_ids
            for key, chat_ids in self.db_handler.query_reminders().items()
            if datetime_now < key[0]
        }

    def restore_reminders(self,
                          future_reminders: list[tuple[datetime, Survey, list[int]]],
                          reminder_function: Callable) -> None:
        """
        Reschedules stored reminders as reminders (question with Yes/No buttons).

        :param future_reminders: (reminder date, survey, chat ids to remind)
        :param reminder_function: the send survey reminder function of the bot main file
        :return: None
        """
        if not future_reminders:
            return
        self.logger.info(EMERGENCY_REMINDERS_RESCHEDULE.format(len(future_reminders)))
        for reminder_date, survey, chat_ids in future_reminders:
            self.schedule_util.schedule_reminder_at(reminder_function, reminder_date, chat_ids, survey)

    def get_future_survey_dates(self) -> list[tuple[datetime, str]]:
        """
        Queries all survey dates in the database and picks the future dates out to reschedule them.

        :return: list of future dates (datetime, survey name)
        """
        datetime_now = datetime.now()
        return [(date, name) for date, name in self.db_handler.query_survey_dates() if datetime_now < date]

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
