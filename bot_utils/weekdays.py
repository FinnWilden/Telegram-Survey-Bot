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
Weekdays: the filter 'weekdays' of a schedule, and the working days participants choose when they
subscribe.

Inside of the bot, a weekday is a number from 0 (Monday) to 6 (Sunday), as in datetime.weekday().
"""
from __future__ import annotations

from collections.abc import Iterable

# As stored in the database and written to the CSV files, which are in English with every config
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

# Names that the config understands, also shortened to at least two letters: "Mo", "Mon", "Monday"
_FULL_NAMES = (
    ("monday", "montag"),
    ("tuesday", "dienstag"),
    ("wednesday", "mittwoch"),
    ("thursday", "donnerstag"),
    ("friday", "freitag"),
    ("saturday", "samstag"),
    ("sunday", "sonntag"),
)

WORKING_DAYS = "workingDays"   # value of 'weekdays': the days the participant chose


def _weekday(name: str) -> int:
    name = name.strip().rstrip(".").lower()
    if len(name) >= 2:
        for number, full_names in enumerate(_FULL_NAMES):
            if any(full_name.startswith(name) for full_name in full_names):
                return number
    raise ValueError(name)


def parse_weekdays(value: object) -> list[int]:
    """
    Read weekdays: a list such as ["Mon", "Wed"], a range such as "Mon-Fri", or several of them
    such as "Mon-Wed, Fri". A range may continue after Sunday: "Fri-Mon".

    :raises ValueError: with the part that is not a weekday
    """
    entries = value if isinstance(value, list) else [value]
    days: set[int] = set()
    for entry in entries:
        if not isinstance(entry, str):
            raise ValueError(entry)
        for part in entry.split(","):
            first, _, last = part.partition("-")
            try:
                start, end = _weekday(first), _weekday(last or first)
            except ValueError:
                raise ValueError(part.strip()) from None
            days.update((start + step) % 7 for step in range((end - start) % 7 + 1))
    if not days:
        raise ValueError(value)
    return sorted(days)


def format_weekdays(days: Iterable[int], names: Iterable[str] = WEEKDAYS, separator: str = ",") -> str:
    """
    E.g. "Mon,Tue,Wed", in the order of the week.
    """
    names = list(names)
    return separator.join(names[day] for day in sorted(days))


def split_weekday_names(names: str) -> list[str]:
    """
    The text 'weekday_names' of the config, e.g. "Mon, Tue, Wed, Thu, Fri, Sat, Sun", as a list.
    """
    return [name.strip() for name in names.split(",") if name.strip()]
