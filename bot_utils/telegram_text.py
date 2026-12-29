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
Texts that fit into Telegram messages.
"""
from __future__ import annotations

MAX_MESSAGE_LENGTH = 4096     # of Telegram, counted in UTF-16 units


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
