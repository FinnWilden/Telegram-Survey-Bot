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
The Telegram group of the study team: the setting 'studyGroup'.

The bot tells the group how the study is going, so nobody has to sit at the computer: problems at once,
everything else as a summary with at least 'statusMinutes' between two of them. If nothing happened, it
stays silent. The command /status shows the current state at any time.

Everything comes from the database, so nothing gets lost when the connection is interrupted or the bot is
restarted. The messages contain participant numbers, never names or Telegram IDs.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from telegram import Bot, BotCommand, BotCommandScopeChat, Update
from telegram.error import ChatMigrated, TelegramError
from telegram.ext import Application, CommandHandler, ContextTypes, filters

from bot_utils.bot_enums import DeliveryState
from bot_utils.config_messages import ConfigProblem
from bot_utils.config_rules import RULES
from bot_utils.connection import is_connection_error
from bot_utils.logging_strings import (
    STUDY_GROUP_BOT_ADDED,
    STUDY_GROUP_MIGRATED,
    STUDY_GROUP_NOT_REACHED,
)
from bot_utils.operator_texts import STUDY_GROUP_TEXTS
from bot_utils.participant_changes import TIME_ZONE, WAKEUP_TIME
from bot_utils.prompts import SURVEY_DATE_FORMAT
from bot_utils.telegram_text import split_text

if TYPE_CHECKING:
    from bot_utils.config import Config
    from bot_utils.db_handler import DbHandler

STATUS_COMMAND = "status"

# What was already reported (column 'kind' of the table status_updates)
SUMMARY = "summary"
ERRORS = "errors"

SENDING_PAUSE = timedelta(minutes=1)      # a summary waits until no link was sent for this long ...
LONGEST_WAIT = timedelta(minutes=5)       # ... but not longer than this
WRITING_TIME = timedelta(seconds=5)       # events of the last seconds may not be in the database yet
MIN_INTERRUPTION = timedelta(minutes=5)   # shorter ones have no effect on the study
LOG_ERRORS_PAUSE = timedelta(minutes=10)  # between two hints about errors in the log
MAX_LISTED_PEOPLE = 20

# For errors in the log that the group is told about in another way: logging.error(..., extra=TOLD_TO_GROUP)
TOLD_TO_GROUP = {"told_to_group": True}


# -----------------------------------------------------------------------------
# Config
# -----------------------------------------------------------------------------


@dataclass
class StudyGroupSettings:
    groupId: int | None = None    # None: the group of 'problemReports'
    statusMinutes: int = 30       # at least this long between two summaries
    # what the summary contains
    subscriptions: bool = True    # who subscribed and unsubscribed (only how many)
    surveys: bool = True          # sent links and reminders
    changes: bool = True          # changed wake-up times and time zones
    # sent at once
    errors: bool = True           # links that did not arrive, interruptions, errors in the log
    startAndStop: bool = True     # the bot was started or stopped

    @property
    def has_summary(self) -> bool:
        return self.subscriptions or self.surveys or self.changes


def parse_study_group(value: object, errors: list[ConfigProblem]) -> StudyGroupSettings | None:
    """
    Read the setting 'studyGroup': true, or a block with the settings above.

    :return: None when the bot tells the study team nothing
    """
    if value is None or value is False:
        return None
    if value is True:
        return StudyGroupSettings()
    if not isinstance(value, dict):
        errors.append(ConfigProblem("E226", "studyGroup"))
        return None

    result = asdict(StudyGroupSettings())
    for setting in fields(StudyGroupSettings):
        name = setting.name
        if value.get(name) is None:
            continue
        rule = RULES.get(f"studyGroup.{name}", RULES["studyGroup.*"])
        if rule.accepts(value[name]):
            result[name] = value[name]
        else:
            errors.append(ConfigProblem(rule.code, ("studyGroup", name), setting=f"studyGroup.{name}", default="true"))
    return StudyGroupSettings(**result)


def group_id_of(block: object) -> int | None:
    """
    The 'groupId' of a block of the config file, if it is there and correct.
    """
    group_id = block.get("groupId") if isinstance(block, dict) else None
    return group_id if RULES["studyGroup.groupId"].accepts(group_id) else None


# -----------------------------------------------------------------------------
# Errors in the log
# -----------------------------------------------------------------------------


class LogErrorCounter(logging.Handler):
    """
    Counts errors in the log. The group is only told that there are some, because their text can
    contain Telegram IDs or messages of participants.
    """

    def __init__(self) -> None:
        super().__init__(logging.ERROR)
        self.count = 0
        self.first_at: datetime | None = None

    def emit(self, record: logging.LogRecord) -> None:
        if getattr(record, "told_to_group", False):
            return
        if self.first_at is None:
            self.first_at = datetime.now()
        self.count += 1

    def forget(self, count: int) -> None:
        self.count -= count
        self.first_at = datetime.now() if self.count else None


# -----------------------------------------------------------------------------
# The group
# -----------------------------------------------------------------------------


class StudyGroup:
    def __init__(self, settings: StudyGroupSettings, config: Config, db_handler: DbHandler) -> None:
        self.settings = settings
        self.config = config
        self.db_handler = db_handler
        self.group_id = settings.groupId
        self.texts = STUDY_GROUP_TEXTS[config.language]
        self.log_errors = LogErrorCounter()
        self.log_file: str | None = None
        self.started_at = datetime.now()
        self._open_messages: list[str] = []       # sent at once, or as soon as there is a connection
        self._log_errors_told_at: datetime | None = None
        self._waiting_since: datetime | None = None   # a summary is due, but links are being sent
        self._lock = asyncio.Lock()
        self._last_problem: str | None = None     # why the group could not be reached, to log it only once

    def register(self, app: Application) -> None:
        app.add_handler(CommandHandler(STATUS_COMMAND, self.answer_status, filters=self.from_group))

    @property
    def from_group(self) -> filters.BaseFilter:
        """
        Only new messages in the group of the study team.
        """
        return filters.UpdateType.MESSAGE & _InGroup(self)

    def commands(self) -> list[BotCommand]:
        """
        The menu of the group.
        """
        return [BotCommand(STATUS_COMMAND, self.texts["command_status"])]

    async def start(self, bot: Bot, log_file: str | None = None) -> None:
        """
        Called when the bot has logged in.

        :param log_file: the name of the log file, for hints about errors
        """
        self.log_file = log_file
        self.started_at = datetime.now()
        logging.getLogger().addHandler(self.log_errors)
        for kind in (SUMMARY, ERRORS):
            self._reported_until(kind)
        if self.settings.startAndStop:
            self._open_messages.append(f"{self.texts['started']}\n\n{self.state()}")
        try:
            await bot.set_my_commands(self.commands(), scope=BotCommandScopeChat(self.group_id))
        except TelegramError as err:   # the commands also work without the menu
            logging.debug("Could not register the commands of the group: %s", err)

    async def stop(self, bot: Bot) -> None:
        """
        Called before the bot logs out.
        """
        logging.getLogger().removeHandler(self.log_errors)
        if not self.settings.startAndStop:
            return
        try:
            await self._send(bot, self.texts["stopped"])
        except TelegramError as err:
            logging.debug("Could not tell the group that the bot stops: %s", err)

    def connection_is_back(self, lost_at: datetime, back_at: datetime) -> None:
        if self.settings.errors and back_at - lost_at >= MIN_INTERRUPTION:
            self._open_messages.append(self.texts["interruption"].format(
                self._moment(lost_at), self._moment(back_at), self.config.maxSendDelayMinutes))

    # -- what is sent --------------------------------------------------------

    async def catch_up(self, bot: Bot) -> None:
        """
        Send everything that is due. Called regularly.
        """
        async with self._lock:
            try:
                while self._open_messages:
                    await self._send(bot, self._open_messages[0])
                    del self._open_messages[0]
                if self.settings.errors:
                    await self._send_errors(bot)
                    await self._send_hint_to_log(bot)
                if self.settings.has_summary:
                    await self._send_summary(bot)
            except TelegramError as err:   # tried again at the next call
                if is_connection_error(err):
                    logging.debug("Could not write to the group of the study team: %s", err)
                    return
                if str(err) != self._last_problem:
                    logging.error(STUDY_GROUP_NOT_REACHED.format(self.group_id, err), extra=TOLD_TO_GROUP)
                self._last_problem = str(err)

    async def _send(self, bot: Bot, text: str, **settings: object) -> None:
        for part in split_text(text):
            try:
                await bot.send_message(chat_id=self.group_id, text=part, **settings)
            except ChatMigrated as err:   # Telegram gives a group a new ID, e.g. when it becomes public
                logging.warning(STUDY_GROUP_MIGRATED.format(self.group_id, err.new_chat_id))
                self.group_id = err.new_chat_id
                await bot.send_message(chat_id=self.group_id, text=part, **settings)
        self._last_problem = None

    def _reported_until(self, kind: str) -> datetime:
        """
        Until when everything of this kind was reported. The first time, this is now: what happened
        before the setting was switched on is not reported.
        """
        until = self.db_handler.get_status_time(kind)
        if until is None:
            until = datetime.now() - timedelta(seconds=1)
            self.db_handler.set_status_time(kind, until)
        return until

    async def _send_errors(self, bot: Bot) -> None:
        since, until = self._reported_until(ERRORS), datetime.now() - WRITING_TIME
        text = self.describe_undelivered(self.db_handler.get_undelivered(since, until))
        if text:
            await self._send(bot, text)
            self.db_handler.set_status_time(ERRORS, until)

    async def _send_hint_to_log(self, bot: Bot) -> None:
        count, now = self.log_errors.count, datetime.now()
        if not count or self._log_errors_told_at is not None and now - self._log_errors_told_at < LOG_ERRORS_PAUSE:
            return
        await self._send(bot, self.texts["log_errors"].format(
            self._count(count, "errors"), self._moment(self.log_errors.first_at or now), self.log_file or "log"))
        self.log_errors.forget(count)
        self._log_errors_told_at = now

    async def _send_summary(self, bot: Bot) -> None:
        since, now = self._reported_until(SUMMARY), datetime.now()
        if now - since < timedelta(minutes=self.settings.statusMinutes):
            return
        # not in the middle of sending, so one survey does not appear in two summaries
        if self.db_handler.get_study_events(now - SENDING_PAUSE, now)["links"]:
            self._waiting_since = self._waiting_since or now
            if now - self._waiting_since < LONGEST_WAIT:
                return
        until = now - WRITING_TIME
        text = self.summary(since, until)
        if text:   # without a sound; problems are reported separately
            await self._send(bot, text, disable_notification=True)
            self.db_handler.set_status_time(SUMMARY, until)
        self._waiting_since = None

    async def answer_status(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """
        Handles /status in the group.
        """
        await update.message.reply_text(self.state())

    # -- texts ---------------------------------------------------------------

    def _count(self, number: int, what: str) -> str:
        """
        "1 person", "3 people"
        """
        one, many = self.texts[what].split("|")
        return f"{number} {one if number == 1 else many}"

    def _moment(self, value: datetime) -> str:
        """
        The time, with the date if it is not today.
        """
        return value.strftime(self.texts["time" if value.date() == datetime.now().date() else "date_time"])

    def summary(self, since: datetime, until: datetime) -> str | None:
        """
        What happened in a period, or None if nothing happened.
        """
        texts, settings = self.texts, self.settings
        events = self.db_handler.get_study_events(since, until)
        lines = []
        if settings.subscriptions:
            active = self.db_handler.get_dashboard_summary()["active_participants"]
            if events["subscribed"]:
                lines.append(texts["subscribed"].format(self._count(events["subscribed"], "people"), active))
            if events["unsubscribed"]:
                lines.append(texts["unsubscribed"].format(self._count(events["unsubscribed"], "people")))
        if settings.surveys:
            lines += self.describe_links(events["links"], events["not_delivered"])
            lines += [texts["withheld"].format(survey, self._count(count, "times"))
                      for survey, count in events["withheld"].items()]
            lines += [texts["reminders"].format(survey, self._count(count, "people"))
                      for survey, count in events["reminders"].items()]
        if settings.changes:
            lines += [texts[f"changed_{setting}"].format(self._count(count, "people"))
                      for setting in (WAKEUP_TIME, TIME_ZONE) if (count := events["changes"].get(setting))]
        if not lines:
            return None
        return "\n".join([texts["summary"].format(self._moment(until), self._moment(since)), *lines])

    def describe_links(self, links: list[dict], not_delivered: dict[str, int]) -> list[str]:
        """
        One line per survey: how many links were sent and how many did not arrive.
        """
        lines, not_delivered = [], dict(not_delivered)
        for row in links:
            people = self._count(row["people"], "people")
            text = (self.texts["sent"].format(row["survey"], people) if row["links"] == row["people"] else
                    self.texts["sent_several"].format(row["survey"], self._count(row["links"], "links"), people))
            failed = not_delivered.pop(row["survey"], 0)
            lines.append(f"{text}, {self.texts['failed'].format(failed) if failed else self.texts['no_errors']}")
        lines += [f"{self.texts['survey'].format(survey)}: {self.texts['failed'].format(count)}"
                  for survey, count in not_delivered.items()]
        return lines

    def describe_undelivered(self, prompts: list[dict]) -> str | None:
        """
        The message about links and reminders that did not arrive. Of a person who cannot be reached at
        all, e.g. because they blocked the bot, only the first one is reported.
        """
        groups: dict[tuple[str, str, str, str], list[str]] = {}
        for row in prompts:
            if row["state"] == DeliveryState.FAILED.value and row["failed_before"]:
                continue
            number = row["participant_number"] or "?"
            reason = self._reason(row["state"], (row["error"] or "").replace(str(row["chat_id"]), number))
            groups.setdefault((row["what"], row["survey"], row["date"], reason), []).append(number)
        blocks = []
        for (what, survey, date, reason), numbers in groups.items():
            shown = ", ".join(numbers[:MAX_LISTED_PEOPLE])
            if len(numbers) > MAX_LISTED_PEOPLE:
                shown += " " + self.texts["and_more"].format(len(numbers) - MAX_LISTED_PEOPLE)
            planned = self._moment(datetime.strptime(date, SURVEY_DATE_FORMAT))
            blocks.append(self.texts[f"undelivered_{what}"].format(
                survey, planned, self._count(len(numbers), "people"), shown) + f"\n{reason}")
        return "\n\n".join([f"⚠️ {self.texts['undelivered']}", *blocks]) if blocks else None

    def _reason(self, state: str, error: str) -> str:
        if state == DeliveryState.MISSED.value:
            return self.texts["reason_missed"].format(self.config.maxSendDelayMinutes)
        if error.startswith("Forbidden"):
            return self.texts["reason_blocked"]
        return self.texts["reason_other"].format(error or "-")

    def state(self) -> str:
        """
        The answer to /status.
        """
        texts, now = self.texts, datetime.now()
        people = self.db_handler.get_dashboard_summary()
        midnight = datetime.combine(now.date(), datetime.min.time())
        today = self.db_handler.get_study_events(midnight - timedelta(seconds=1), now)
        coming = self.db_handler.get_coming_surveys(now)
        lines = [
            texts["state"].format(now.strftime(texts["date_time"])),
            texts["running_since"].format(self._moment(self.started_at)),
            texts["people_state"].format(
                people["active_participants"], people["finished_participants"], people["unsubscribed_participants"]),
        ]
        sent = self.describe_links(today["links"], today["not_delivered"])
        lines += ["", texts["today"], *(f"- {line}" for line in sent)] if sent else ["", texts["nothing_today"]]

        planned = [row for row in coming if row["first"].date() == now.date()]
        if planned:
            lines += ["", texts["planned_today"]]
            for row in planned:
                lines.append("- " + texts["planned"].format(
                    row["survey"], self._count(row["people"], "people"), row["first"].strftime(texts["time"])))
        elif coming:
            lines += ["", texts["next"].format(coming[0]["survey"], coming[0]["first"].strftime(texts["date_time"]))]
        return "\n".join(lines)


class _InGroup(filters.MessageFilter):
    """
    Messages in the group of the study team, whose ID can change.
    """

    def __init__(self, group: StudyGroup) -> None:
        super().__init__()
        self._group = group

    def filter(self, message) -> bool:
        return message.chat_id == self._group.group_id


async def log_group_id(update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Shows the ID of a group to which the bot was added, because the setting 'groupId' needs it.
    """
    chat = update.effective_chat
    if chat.type in (chat.GROUP, chat.SUPERGROUP) and update.my_chat_member.new_chat_member.status in (
            "member", "administrator"):
        logging.info(STUDY_GROUP_BOT_ADDED.format(chat.title, chat.id))
