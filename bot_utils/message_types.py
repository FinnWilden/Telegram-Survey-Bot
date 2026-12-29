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

Types of the messages the bot sent, as recorded for the operator console and the export files.

Survey links are recorded as "<kind>:<survey name>", e.g. "DAILY:morning", reminders as
"REMINDER:<survey name>". Older versions recorded only the kind: "SUBSCRIBE" for start links,
"DAILY", "END" and "END_REMINDER".
"""
from __future__ import annotations

from datetime import date

START = "START"
DAILY = "DAILY"
END = "END"
REMINDER = "REMINDER"
MESSAGE = "MESSAGE"
EXCLUDED_DATE = "EXCLUDED_DATE"   # with the date instead of a survey, e.g. "EXCLUDED_DATE:2027-12-24"

SURVEY_LINK_KINDS = (START, DAILY, END)

_LEGACY_KINDS = {
    "SUBSCRIBE": START,
    "DAILY": DAILY,
    "END": END,
    "END_REMINDER": REMINDER,
}


def split_message_type(message_type: str) -> tuple[str, str | None]:
    """
    The kind of a recorded message type and the name of its survey (None if it has none),
    e.g. "DAILY:morning" -> ("DAILY", "morning"), "SUBSCRIBE" -> ("START", None).
    """
    if message_type in _LEGACY_KINDS:
        return _LEGACY_KINDS[message_type], None
    kind, separator, name = message_type.partition(":")
    if separator and kind in (*SURVEY_LINK_KINDS, REMINDER, EXCLUDED_DATE):
        return kind, name
    return message_type, None


def counts_by_kind(counts: dict[str, int]) -> dict[str, int]:
    """
    Message counts per kind (START, DAILY, END, REMINDER, MESSAGE, ...).
    """
    result: dict[str, int] = {}
    for message_type, count in counts.items():
        kind, _ = split_message_type(message_type)
        result[kind] = result.get(kind, 0) + count
    return result


def survey_link_count(counts: dict[str, int]) -> int:
    by_kind = counts_by_kind(counts)
    return sum(by_kind.get(kind, 0) for kind in SURVEY_LINK_KINDS)


def counts_by_survey(counts: dict[str, int], kind: str) -> dict[str, int]:
    """
    Link counts of one kind per survey name, sorted by name. Links of older versions, which
    have no survey name, are not included.
    """
    result: dict[str, int] = {}
    for message_type, count in counts.items():
        message_kind, name = split_message_type(message_type)
        if message_kind == kind and name is not None:
            result[name] = result.get(name, 0) + count
    return dict(sorted(result.items()))


def excluded_date_type(day: date) -> str:
    """
    The type of the message that tells participants about an excluded date.
    """
    return f"{EXCLUDED_DATE}:{day.isoformat()}"
