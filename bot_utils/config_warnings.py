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
Warnings about settings that are allowed, but probably do not do what is intended.
"""
from __future__ import annotations

import logging
from collections.abc import Iterator
from datetime import datetime

from bot_utils.config import PROMPT_PLACEHOLDER, Config, survey_path, survey_problem
from bot_utils.config_lines import ConfigLines
from bot_utils.config_messages import ConfigProblem
from bot_utils.excluded_dates import ExcludedDates
from bot_utils.link_overlap import find_link_overlaps
from bot_utils.schedule_check import ends_too_early, largest_safe_shift, shift_overtakes
from bot_utils.time_util import TELEGRAM_DELETE_LIMIT


def find_warnings(config: Config, lines: ConfigLines | None = None) -> list[ConfigProblem]:
    """
    :param lines: of the config file, to find settings that are there twice
    """
    warnings: list[ConfigProblem] = []
    for path, first, _ in lines.duplicates if lines else []:
        warnings.append(ConfigProblem("W101", path, setting=path[-1], other=first))
    for check in (_deletion, _overlaps, _schedules, _prompt_ids, _seed, _changes, _excluded_dates):
        try:
            warnings += check(config)
        except (ValueError, TypeError, OverflowError) as err:   # an unusual schedule must not stop the bot
            logging.debug("Could not look for warnings about the config: %s", err)
    return warnings


def _deletion(config: Config) -> Iterator[ConfigProblem]:
    """
    Telegram allows bots to delete messages only within 48 hours.
    """
    limit = int(TELEGRAM_DELETE_LIMIT.total_seconds() // 60)
    for survey in config.surveys.all():
        if survey.linkDeletion.deleteDelayMinutes >= limit:
            yield survey_problem("W201", config.surveys, survey, "linkDeletion.deleteDelayMinutes", limit=limit)

    deadline = config.subscription_deadline
    at_deadline = any(survey.linkDeletion.deleteAtSubscriptionDeadline for survey in config.surveys.start)
    if at_deadline and deadline - datetime.now() > TELEGRAM_DELETE_LIMIT:
        yield ConfigProblem("W202", "subscription_deadline", deadline=deadline.strftime("%Y-%m-%d %H:%M"))


def _overlaps(config: Config) -> Iterator[ConfigProblem]:
    """
    Links that are still in the chat after the next one arrived.
    """
    overlaps = find_link_overlaps(config, language=config.language)
    if overlaps:
        yield ConfigProblem("W203", "surveys",
                            details="; ".join(overlap.describe(config.language) for overlap in overlaps))


def _schedules(config: Config) -> Iterator[ConfigProblem]:
    """
    Dates that can come in a wrong order.
    """
    for survey in config.surveys.scheduled():
        gap = shift_overtakes(survey.schedule)
        if gap is not None:
            yield survey_problem(
                "W301", config.surveys, survey, "schedule.randomTimeShiftMinutes",
                shift=survey.schedule.randomTimeShiftMinutes, gap=gap, maximum=largest_safe_shift(gap))
    for end, daily in ends_too_early(config.surveys):
        yield ConfigProblem("W302", survey_path(config.surveys, end, "schedule"), end=end.name, daily=daily.name)


def _prompt_ids(config: Config) -> Iterator[ConfigProblem]:
    """
    Only some of the daily and end surveys have the prompt ID in their link. Start surveys are left
    out: everyone gets them once, so the participant number is enough.
    """
    surveys = [*config.surveys.scheduled(), *config.surveys.alternative]
    without = [survey.name for survey in surveys if any(PROMPT_PLACEHOLDER not in url for url in survey.url)]
    if without and any(PROMPT_PLACEHOLDER in url for survey in surveys for url in survey.url):
        yield ConfigProblem("W303", "surveys", names=", ".join(f"'{name}'" for name in without))


def _seed(config: Config) -> Iterator[ConfigProblem]:
    if config.randomisationSeed is not None:
        yield ConfigProblem("W304", "randomisationSeed")


def _changes(config: Config) -> Iterator[ConfigProblem]:
    if config.participantChanges.wakeupTime and not config.asks_wakeup_time:
        yield ConfigProblem("W305", ("participantChanges", "wakeupTime"))
    if config.participantChanges.workingDays and not config.surveys.uses_working_days:
        yield ConfigProblem("W306", ("participantChanges", "workingDays"))
    if config.participantChanges.workStart and not config.surveys.uses_work_start:
        yield ConfigProblem("W307", ("participantChanges", "workStart"))


def _excluded_dates(config: Config) -> Iterator[ConfigProblem]:
    """
    When a message is sent that has no text.
    """
    settings = config.excludedDates
    if settings.message or not settings.dates:
        return
    if settings.messageDaysBefore != ExcludedDates.messageDaysBefore:
        yield ConfigProblem("W308", ("excludedDates", "messageDaysBefore"), setting="messageDaysBefore")
    if settings.messageTime is not None:
        yield ConfigProblem("W308", ("excludedDates", "messageTime"), setting="messageTime")
