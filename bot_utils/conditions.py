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

The block 'conditions' of the config: how many experimental conditions a study has, how the bot
assigns participants to them, and the codes that stand for them in the survey links.

Inside of the bot and in the database, conditions are always numbered from 0. With this block,
people see numbers from 1: in the links, the operator console and the exported files. Configs
without the block keep the numbers from 0 they always had (see Config.condition_number).
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass

# Codes stand in links, so they only consist of characters that need no encoding there
CODE_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,20}$")
RANDOM_CODES = "random"

# Characters of generated codes, without those that are easily mixed up (I, O, 0, 1)
_CODE_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ"
_CODE_DIGITS = "23456789"


@dataclass
class Conditions:
    count: int
    blockSize: int | None = None    # block randomisation; None: simple randomisation
    # Condition (from 0) -> code for the links. None as a code: the bot generates one, stores it
    # and fills it in at the start (see link_codes.py). None instead of the dict: no codes.
    codes: dict[int, str | None] | None = None


def is_whole_number(value: object, minimum: int, maximum: int | None = None) -> bool:
    return (isinstance(value, int) and not isinstance(value, bool)
            and value >= minimum and (maximum is None or value <= maximum))


def parse_conditions(block: object, errors: list[str]) -> Conditions | None:
    """
    Read the block 'conditions' of the config. Collects an error for every wrong value.
    """
    if block is None:
        return None
    if not isinstance(block, dict):
        errors.append("'conditions' must consist of settings such as 'count', indented below it.")
        return None

    count = block.get("count")
    if not is_whole_number(count, 2):
        errors.append("'conditions.count' must be a whole number of at least 2. It is the number of conditions "
                      "(groups) of the study. Remove the block 'conditions' if the study has none.")
        return None
    conditions = Conditions(count=count)

    if "blockSize" in block:
        size = block["blockSize"]
        if not is_whole_number(size, count) or size % count:
            errors.append(f"'conditions.blockSize' must be a multiple of the number of conditions ({count}), e.g. "
                          f"{2 * count}. Every block of this many participants then contains each condition equally "
                          "often. Remove the line to assign everyone independently of the others.")
        else:
            conditions.blockSize = size
    if "codes" in block:
        conditions.codes = parse_codes(
            block["codes"], "conditions.codes", {number: number - 1 for number in range(1, count + 1)}, errors)
    return conditions


def parse_codes(value: object, setting: str, numbers: dict[int, int], errors: list[str]) -> dict[int, str | None]:
    """
    Read the codes of a config: "random", a list with one code per value, or codes for some of the
    values such as {1: "X4"}; the others are generated.

    :param setting: name of the setting, for error messages
    :param numbers: value as written in the config -> value inside of the bot
    :return: value inside of the bot -> code, or None if the code is to be generated
    """
    result: dict[int, str | None] = dict.fromkeys(numbers.values())
    if value == RANDOM_CODES:
        return result

    if isinstance(value, list) and len(value) == len(numbers):
        given = dict(zip(numbers, value))
    elif isinstance(value, dict):
        # JSON only allows texts as names
        given = {int(key) if isinstance(key, str) and key.isdigit() else key: code for key, code in value.items()}
    else:
        given = None
    shown = ", ".join(map(str, numbers))
    if given is None or not set(given) <= set(numbers):
        errors.append(f"'{setting}' must be \"random\", a list with {len(numbers)} codes (for {shown}), or codes with "
                      f"their number, e.g. {{{next(iter(numbers))}: \"X4\"}}. Allowed numbers: {shown}.")
        return result

    if not all(isinstance(code, str) and CODE_PATTERN.match(code) for code in given.values()):
        errors.append(f"'{setting}' may only contain texts in quotes with letters (a-z, A-Z), digits, '-' and '_', "
                      "at most 20 characters each, e.g. \"X4\".")
    elif len(set(given.values())) < len(given):
        errors.append(f"'{setting}' contains a code more than once. Every value needs its own code.")
    else:
        result.update({numbers[key]: code for key, code in given.items()})
    return result


def generate_code(used: set[str], rng: random.Random | None = None) -> str:
    """
    A short random code such as "X4" that is not used yet.
    """
    rng = rng or random.SystemRandom()
    digits = 1
    while True:
        for _ in range(100):
            code = rng.choice(_CODE_LETTERS) + "".join(rng.choice(_CODE_DIGITS) for _ in range(digits))
            if code not in used:
                return code
        digits += 1
