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
Participants report technical problems: the setting 'problemReports'.

The button "Report a technical problem" (below /help and below the answer to unknown messages) or the
command /problem starts a report: the bot asks for a description, stores it and confirms it. With 'groupId', it also
sends the report to this Telegram group of the study team, without the name or Telegram ID of the
person. A reply to the report in the group goes to the person.

The log never contains what participants or the study team write. That is also why the errors of
all handlers are caught here: the general error handler logs the whole message.
"""
from __future__ import annotations

import asyncio
import functools
import logging
import sqlite3
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup, Message, Update
from telegram.error import BadRequest, ChatMigrated, TelegramError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    ChatMemberHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from bot_utils.config_messages import ConfigProblem
from bot_utils.config_rules import RULES
from bot_utils.connection import confirm_tap, is_connection_error
from bot_utils.logging_strings import (
    CHANGE_REPORTED,
    PROBLEM_ANSWER_PASSED_ON,
    PROBLEM_BOT_IN_GROUP,
    PROBLEM_GROUP_MIGRATED,
    PROBLEM_GROUP_NOT_REACHED,
    PROBLEM_HANDLER_FAILED,
    PROBLEM_NO_CONNECTION,
    PROBLEM_REPORT_ARRIVED,
    PROBLEM_REPORT_FORWARDED,
    PROBLEM_REPORT_STORED_ONLY,
    PROBLEM_SCREENSHOT_LOST,
    PROBLEM_THANKS_DELAYED,
)
from bot_utils.operator_texts import PROBLEM_GROUP_TEXTS

if TYPE_CHECKING:
    from bot_utils.config import Config
    from bot_utils.db_handler import DbHandler

MAX_REPORTS_PER_DAY = 5       # per person, on a day of the computer's calendar
RECENT_LINKS = 3              # survey links listed in a report
WAITING_TIME = timedelta(hours=1)   # for the description; afterwards, a message is not a report any more
MAX_MESSAGE_LENGTH = 4096     # of Telegram, counted in UTF-16 units

PROBLEM_COMMAND = "problem"

# Data of the buttons
REPORT_BUTTON = "PROBLEM"
CANCEL_BUTTON = "PROBLEM_CANCEL"


# -----------------------------------------------------------------------------
# Config
# -----------------------------------------------------------------------------


@dataclass
class ProblemReportSettings:
    groupId: int | None = None       # Telegram group of the study team; None: reports are only stored
    allowScreenshots: bool = False   # pictures are passed on to the group, but not stored


def parse_problem_reports(value: object, errors: list[ConfigProblem]) -> ProblemReportSettings | None:
    """
    Read the setting 'problemReports': true, or a block with the settings above.

    :return: None when participants cannot report problems
    """
    if value is None or value is False:
        return None
    if value is True:
        return ProblemReportSettings()
    if not isinstance(value, dict):
        errors.append(ConfigProblem("E224", "problemReports"))
        return None

    group_id = value.get("groupId")
    if group_id is not None and not RULES["problemReports.groupId"].accepts(group_id):
        errors.append(ConfigProblem("E225", "problemReports.groupId"))
    screenshots = value.get("allowScreenshots", False)
    if not isinstance(screenshots, bool):
        errors.append(ConfigProblem("E204", "problemReports.allowScreenshots",
                                    setting="problemReports.allowScreenshots", default="false"))
    elif screenshots and group_id is None:
        errors.append(ConfigProblem("E405", "problemReports.allowScreenshots"))
    return ProblemReportSettings(groupId=group_id, allowScreenshots=screenshots is True)


# -----------------------------------------------------------------------------
# Texts
# -----------------------------------------------------------------------------


def split_text(text: str, limit: int = MAX_MESSAGE_LENGTH) -> list[str]:
    """
    Split a text into parts that fit into one Telegram message each.
    """
    parts, part, length = [], [], 0
    for character in text:
        units = 2 if ord(character) > 0xFFFF else 1
        if length + units > limit:
            parts.append("".join(part))
            part, length = [], 0
        part.append(character)
        length += units
    return [*parts, "".join(part)]


def _keep_private(handler: Callable[..., Awaitable[None]]) -> Callable[..., Awaitable[None]]:
    """
    Log an error without the message that caused it.
    """
    @functools.wraps(handler)
    async def wrapper(self: ProblemReports, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        try:
            await handler(self, update, context)
        except Exception as err:
            reason = type(err).__name__
            if isinstance(err, (TelegramError, sqlite3.Error)):  # their texts do not quote any content
                reason += f": {err}"
            if is_connection_error(err):
                logging.warning(PROBLEM_NO_CONNECTION.format(reason))
            else:
                logging.error(PROBLEM_HANDLER_FAILED.format(reason))
    return wrapper


@dataclass(frozen=True)
class Question:
    """
    The question for the description of a problem, with the button "Cancel".
    """
    message_id: int
    asked_at: datetime


# -----------------------------------------------------------------------------
# Handlers
# -----------------------------------------------------------------------------


class ProblemReports:
    def __init__(
        self,
        settings: ProblemReportSettings,
        config: Config,
        db_handler: DbHandler,
        send: Callable[..., Awaitable[Message]],
        continue_subscription: Callable[[ContextTypes.DEFAULT_TYPE, int], Awaitable[object]],
    ) -> None:
        """
        :param send: sends a message to a participant: (bot, chat ID, text, reply_markup=...)
        :param continue_subscription: asks the current question of a subscription again, if there is one
        """
        self.settings = settings
        self.config = config
        self.db_handler = db_handler
        self.send = send
        self.continue_subscription = continue_subscription
        self.group_id = settings.groupId
        self.group_texts = PROBLEM_GROUP_TEXTS[config.language]
        self.waiting: dict[int, Question] = {}   # chat ID -> the question that is still to be answered
        self._old_questions: set[tuple[int, int]] = set()   # (chat ID, message ID): "Cancel" is to be removed
        self._to_thank: dict[int, int] = {}      # number of a report -> chat ID of the person to be thanked
        self._group_is_checked = False
        self._forward_lock = asyncio.Lock()
        self._last_problem: str | None = None    # why the group could not be reached, to log it only once

    def register(self, app: Application) -> None:
        """
        Add the handlers. They must come before those of the subscription, which take every message
        while a question is open.
        """
        # every command ends the report, so the next message is not mistaken for the description
        app.add_handler(MessageHandler(filters.COMMAND, self.stop_waiting), group=-1)

        app.add_handler(CommandHandler(PROBLEM_COMMAND, self.ask, filters=filters.ChatType.PRIVATE))
        app.add_handler(CallbackQueryHandler(self.ask, pattern=f"^{REPORT_BUTTON}$"))
        app.add_handler(CallbackQueryHandler(self.cancel, pattern=f"^{CANCEL_BUTTON}$"))
        private = filters.UpdateType.MESSAGE & filters.ChatType.PRIVATE & ~filters.StatusUpdate.ALL
        app.add_handler(MessageHandler(
            private & ~filters.COMMAND & _Accepted(lambda message: self.is_waiting(message.chat_id)), self.receive))

        app.add_handler(ChatMemberHandler(self.log_group_id, ChatMemberHandler.MY_CHAT_MEMBER))
        if self.group_id is not None:
            app.add_handler(MessageHandler(
                filters.UpdateType.MESSAGE & filters.REPLY & ~filters.COMMAND
                & _Accepted(lambda message: message.chat_id == self.group_id),
                self.pass_on_answer,
            ))

    def report_markup(self) -> InlineKeyboardMarkup:
        """
        The button that starts a report.
        """
        return self._button(self.config.texts.problem_button, REPORT_BUTTON)

    @staticmethod
    def _button(text: str, data: str) -> InlineKeyboardMarkup:
        return InlineKeyboardMarkup([[InlineKeyboardButton(text=text, callback_data=data)]])

    # -- the person -------------------------------------------------------

    def is_waiting(self, chat_id: int) -> bool:
        question = self.waiting.get(chat_id)
        return question is not None and datetime.now() - question.asked_at < WAITING_TIME

    def close_question(self, chat_id: int) -> None:
        question = self.waiting.pop(chat_id, None)
        if question is not None:
            self._old_questions.add((chat_id, question.message_id))

    async def remove_old_buttons(self, bot: Bot) -> None:
        """
        Remove "Cancel" below questions that are answered, given up or too old.
        """
        for chat_id in [chat_id for chat_id in self.waiting if not self.is_waiting(chat_id)]:
            self.close_question(chat_id)
        for chat_id, message_id in list(self._old_questions):
            try:
                await bot.edit_message_reply_markup(chat_id=chat_id, message_id=message_id, reply_markup=None)
            except TelegramError as err:
                logging.debug("Could not remove a button: %s", err)
                if is_connection_error(err):
                    return   # tried again later
            self._old_questions.discard((chat_id, message_id))

    @_keep_private
    async def stop_waiting(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if update.effective_chat is not None and update.effective_chat.id in self.waiting:
            self.close_question(update.effective_chat.id)
            await self.remove_old_buttons(context.bot)

    def reached_limit(self, chat_id: int) -> bool:
        return self.db_handler.count_problem_reports(chat_id, datetime.now().date()) >= MAX_REPORTS_PER_DAY

    @_keep_private
    async def ask(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """
        Handles the button "Report a technical problem" and the command /problem.
        """
        if update.callback_query is not None:
            await confirm_tap(update.callback_query)
        chat_id = update.effective_chat.id
        self.close_question(chat_id)
        await self.remove_old_buttons(context.bot)
        texts = self.config.texts
        if self.reached_limit(chat_id):
            await self.send(context.bot, chat_id, texts.problem_limit)
            return
        question = texts.problem_ask
        if self.settings.allowScreenshots:
            question = f"{question} {texts.problem_ask_screenshot}"
        message = await self.send(context.bot, chat_id, question,
                                  reply_markup=self._button(texts.problem_cancel, CANCEL_BUTTON))
        self.waiting[chat_id] = Question(message.message_id, datetime.now())

    @_keep_private
    async def cancel(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """
        Handles the button "Cancel" below the question for the description.
        """
        self.close_question(update.effective_chat.id)
        await confirm_tap(update.callback_query)
        try:
            await update.callback_query.delete_message()
        except BadRequest:   # older than 48 hours
            await update.callback_query.edit_message_reply_markup(None)
        self._old_questions.discard((update.effective_chat.id, update.callback_query.message.message_id))
        await self.remove_old_buttons(context.bot)

    @_keep_private
    async def receive(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """
        Handles the description of a problem.
        """
        message = update.message
        chat_id = message.chat_id
        texts = self.config.texts

        photo = message.photo[-1].file_id if message.photo and self.settings.allowScreenshots else None
        if photo is None and not message.text:
            await self.send(context.bot, chat_id, texts.problem_text_only)
            return   # still waiting for the description

        self.close_question(chat_id)
        if self.reached_limit(chat_id):
            await self.send(context.bot, chat_id, texts.problem_limit)
            return
        number = self.db_handler.add_problem_report(chat_id, message.text or message.caption or "", photo)
        logging.warning(PROBLEM_REPORT_ARRIVED.format(number, chat_id))
        if self.group_id is None:
            logging.warning(PROBLEM_REPORT_STORED_ONLY)

        self._to_thank[number] = chat_id
        await self.catch_up(context.bot)
        await self.continue_subscription(context, chat_id)

    async def send_thanks(self, bot: Bot) -> None:
        """
        Confirm all reports that are not confirmed yet, because the connection was interrupted.
        """
        for number, chat_id in list(self._to_thank.items()):
            if self._to_thank.pop(number, None) is None:
                continue   # sent in the meantime
            try:
                await self.send(bot, chat_id, self.config.texts.problem_thanks)
            except TelegramError as err:
                logging.warning(PROBLEM_THANKS_DELAYED.format(number, chat_id, err))
                if is_connection_error(err):
                    self._to_thank[number] = chat_id
                    return

    async def catch_up(self, bot: Bot) -> None:
        """
        Do everything that may be open: confirm reports, send them to the group and remove old buttons.
        Called after every report, and regularly, so nothing is lost during an interruption.
        """
        await self.send_thanks(bot)
        if not self._group_is_checked:
            await self.check_group(bot)
        await self.forward_open_reports(bot)
        await self.remove_old_buttons(bot)

    # -- the group --------------------------------------------------------

    async def forward_open_reports(self, bot: Bot) -> None:
        """
        Send all reports to the group that are not there yet, and what participants changed themselves
        ('participantChanges').
        """
        if self.group_id is None:
            return
        async with self._forward_lock:
            try:
                for report in self.db_handler.get_open_problem_reports():
                    message_ids = await self._forward(functools.partial(self._send_report, bot, report))
                    self.db_handler.set_problem_report_forwarded(report["number"], self.group_id, message_ids)
                    logging.info(PROBLEM_REPORT_FORWARDED.format(report["number"]))
                for change in self.db_handler.get_changes_to_report():
                    await self._forward(functools.partial(self._send_change, bot, change))
                    self.db_handler.set_change_reported(change["id"])
                    logging.info(CHANGE_REPORTED.format(change["chat_id"], change["setting"].replace("_", " ")))
            except TelegramError as err:   # the others would fail as well; tried again later
                if is_connection_error(err):
                    logging.debug("Could not send a message to the group: %s", err)
                    return
                if str(err) != self._last_problem:
                    logging.error(PROBLEM_GROUP_NOT_REACHED.format(self.group_id, err))
                self._last_problem = str(err)

    async def _forward(self, send: Callable[[], Awaitable[list[int]]]) -> list[int]:
        try:
            message_ids = await send()
        except ChatMigrated as err:   # Telegram gives a group a new ID, e.g. when it becomes public
            logging.warning(PROBLEM_GROUP_MIGRATED.format(self.group_id, err.new_chat_id))
            self.group_id = err.new_chat_id
            message_ids = await send()
        self._last_problem = None
        return message_ids

    async def _send_change(self, bot: Bot, change: dict) -> list[int]:
        text = self.group_texts[change["setting"]].format(change["participant_number"])
        return [(await bot.send_message(chat_id=self.group_id, text=text)).message_id]

    async def _send_report(self, bot: Bot, report: dict) -> list[int]:
        """
        :return: the IDs of the messages in the group
        """
        messages = []
        if report["photo"]:
            caption = self.group_texts["screenshot"].format(report["number"])
            try:
                messages.append(await bot.send_photo(chat_id=self.group_id, photo=report["photo"], caption=caption))
            except ChatMigrated:
                raise
            except BadRequest as err:   # the description is more important
                logging.warning(PROBLEM_SCREENSHOT_LOST.format(report["number"], err))
        for part in split_text(self.group_message(report)):
            messages.append(await bot.send_message(chat_id=self.group_id, text=part))
        return [message.message_id for message in messages]

    def group_message(self, report: dict) -> str:
        """
        The report as shown in the group: without the name and Telegram ID of the person.
        """
        texts = self.group_texts
        config = self.config
        links = self.db_handler.get_recent_links(report["chat_id"], report["reported_at"], RECENT_LINKS)
        lines = [
            texts["title"].format(report["number"]),
            "",
            f"{texts['participant']}: {report['participant_number'] or texts['not_subscribed']}",
        ]
        if config.condition_count > 1 and report["condition"] is not None:
            lines.append(f"{texts['condition']}: {config.condition_number(report['condition'])}")
        lines.append(f"{texts['time']}: {self._time(report['reported_at'])}")
        if links:
            lines.append(f"{texts['last_surveys']}:")
            lines += [f"- {link['survey']}, {self._time(link['sent_at'])}" for link in links]
        return "\n".join([*lines, "", report["description"] or texts["no_description"], "", texts["how_to_answer"]])

    def _time(self, value: str) -> str:
        return datetime.fromisoformat(value).astimezone().strftime(self.group_texts["date_time"])

    @_keep_private
    async def pass_on_answer(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """
        Handles a reply in the group: a reply to a report goes to the person who sent it.
        """
        message = update.message
        original = message.reply_to_message
        report = self.db_handler.find_problem_report(message.chat_id, original.message_id)
        if report is None:
            if original.from_user is not None and original.from_user.id == context.bot.id:
                await message.reply_text(self.group_texts["unknown_report"])
            return   # members of the group talk to each other
        if not message.text:
            await message.reply_text(self.group_texts["answer_text_only"])
            return

        number = report["number"]
        try:
            for part in split_text(f"{self.config.texts.problem_answer}\n\n{message.text}"):
                await self.send(context.bot, report["chat_id"], part)
        except TelegramError as err:
            await message.reply_text(self.group_texts["answer_failed"].format(err))
            return
        self.db_handler.add_problem_report_answer(number, message.text)
        logging.info(PROBLEM_ANSWER_PASSED_ON.format(number))
        await message.reply_text(self.group_texts["answer_passed_on"].format(number))

    @_keep_private
    async def log_group_id(self, update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
        """
        Shows the ID of a group to which the bot was added, because 'groupId' needs it.
        """
        chat = update.effective_chat
        if chat.type in (chat.GROUP, chat.SUPERGROUP) and update.my_chat_member.new_chat_member.status in (
                "member", "administrator"):
            logging.info(PROBLEM_BOT_IN_GROUP.format(chat.title, chat.id))

    async def check_group(self, bot: Bot) -> None:
        """
        Warn at the start of the bot if it cannot write to the group. Without a connection, this is
        checked later.
        """
        if self.group_id is None:
            return
        try:
            await bot.get_chat(self.group_id)
        except TelegramError as err:
            if is_connection_error(err):
                return
            self._last_problem = str(err)
            logging.error(PROBLEM_GROUP_NOT_REACHED.format(self.group_id, err))
        self._group_is_checked = True


class _Accepted(filters.MessageFilter):
    """
    A filter that asks a function.
    """

    def __init__(self, accepts: Callable[[Message], bool]) -> None:
        super().__init__()
        self._accepts = accepts

    def filter(self, message: Message) -> bool:
        return self._accepts(message)
