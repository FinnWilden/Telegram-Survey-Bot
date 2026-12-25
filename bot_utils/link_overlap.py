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

Finds survey links that are still shown in the chat when the next survey link arrives,
because their deletion settings only remove them later.

The links of one example participant are calculated from the config. When the bot asks for
the wake-up time (a survey uses useTimeCalculation), the participant subscribes at the
wake-up time they enter, which is how a test run works and the earliest a participant
usually subscribes. Otherwise the subscription time is not known in advance, so the start
links are not checked.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta

from bot_utils.bot_enums import SurveyType
from bot_utils.config import Config, Survey
from bot_utils.default_texts import DEFAULT_LANGUAGE
from bot_utils.schedule_check import EXAMPLE_WORKING_DAYS
from bot_utils.time_util import TimeUtil

EXAMPLE_WAKEUP_TIME = time(8, 0)
EXAMPLE_WORK_START = time(9, 0)


@dataclass(frozen=True)
class LinkOverlap:
    link: str                    # the survey of the first link, e.g. "daily survey 'morning'"
    next_link: str               # the survey of the next link
    next_link_after: timedelta   # time between the two links
    deleted_after: timedelta     # when the first link is deleted, counted from its sending

    def describe(self, language: str = DEFAULT_LANGUAGE) -> str:
        text = {
            "en": "%s -> %s: the link is deleted %s after sending, the next link comes after %s",
            "de": "%s -> %s: der Link wird %s nach dem Senden gelöscht, der nächste kommt nach %s",
        }[language]
        return text % (self.link, self.next_link, _minutes(self.deleted_after, language),
                       _minutes(self.next_link_after, language))


def _minutes(value: timedelta, language: str) -> str:
    minutes = round(value.total_seconds() / 60)
    if minutes >= 60 * 24 and minutes % (60 * 24) == 0:
        return f"{minutes // (60 * 24)} {'Tag(e)' if language == 'de' else 'day(s)'}"
    if minutes >= 60 and minutes % 60 == 0:
        return f"{minutes // 60} h"
    return f"{minutes} min"


def example_links(config: Config, today: datetime | None = None) -> list[tuple[datetime, Survey]]:
    """
    The survey links of the example participant in sending order, as (time, survey).
    """
    today = (today or datetime.now()).replace(hour=0, minute=0, second=0, microsecond=0)
    if any(survey.schedule.filters_days for survey in config.surveys.scheduled()):
        today -= timedelta(days=today.weekday())  # Monday, so the result does not depend on today
    links: list[tuple[datetime, Survey]] = []
    for survey in config.surveys.scheduled():
        links += [
            (moment, survey)
            for moment in TimeUtil.survey_date_times(
                survey.schedule, EXAMPLE_WAKEUP_TIME, today=today, work_start=EXAMPLE_WORK_START,
                working_days=EXAMPLE_WORKING_DAYS)
        ]
    if config.asks_wakeup_time:
        subscribed_at = TimeUtil.get_date_time(today, EXAMPLE_WAKEUP_TIME)
        links += [(subscribed_at, survey) for survey in config.surveys.start]

    order = {survey.name: position for position, survey in enumerate(config.surveys.all())}
    return sorted(links, key=lambda link: (link[0], order[link[1].name]))


def _deletion_time(config: Config, links: list[tuple[datetime, Survey]], index: int) -> datetime | None:
    """
    When the link at index is deleted according to the settings, or None if never.
    """
    sent_at, survey = links[index]
    deletion = survey.linkDeletion
    candidates: list[datetime] = []

    if deletion.deleteDelayMinutes:
        candidates.append(sent_at + timedelta(minutes=deletion.deleteDelayMinutes))
    if deletion.deleteAtSubscriptionDeadline:
        candidates.append(max(sent_at, config.subscription_deadline))
    if deletion.deleteAtNewLink:
        candidates += [moment for moment, other in links[index + 1:] if other.name == survey.name][:1]

    return min(candidates) if candidates else None


def find_link_overlaps(config: Config, today: datetime | None = None,
                       language: str = DEFAULT_LANGUAGE) -> list[LinkOverlap]:
    """
    Every survey whose link is deleted only after the next link arrived, once per pair of
    surveys with the largest overlap. Empty when deleteOldLinksBeforeNewLink is on, because
    then each link is deleted right before the next one is sent.

    Links that are never deleted are not reported: keeping them is a choice, not an overlap.
    Start links that are sent together at the subscription are not reported either.

    :param language: of the names of the surveys in the result
    """
    if config.deleteOldLinksBeforeNewLink:
        return []

    links = example_links(config, today)
    overlaps: dict[tuple[str, str], LinkOverlap] = {}
    for index, (sent_at, survey) in enumerate(links):
        # start links sent together are not followed by each other, but by the next other link
        following = [
            link for link in links[index + 1:]
            if not survey.survey_type == link[1].survey_type == SurveyType.SUBSCRIBE
        ]
        if not following:
            continue
        next_at, next_survey = following[0]
        deleted_at = _deletion_time(config, links, index)
        if deleted_at is None or deleted_at <= next_at:
            continue

        overlap = LinkOverlap(
            survey.describe(language), next_survey.describe(language), next_at - sent_at, deleted_at - sent_at)
        key = (survey.name, next_survey.name)
        known = overlaps.get(key)
        if known is None or overlap.deleted_after - overlap.next_link_after > known.deleted_after - known.next_link_after:
            overlaps[key] = overlap

    return list(overlaps.values())
