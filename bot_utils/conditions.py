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
from dataclasses import dataclass

from bot_utils.config_messages import ConfigProblem
from bot_utils.config_rules import RULES

RANDOM_CODES = "random"

# Characters of generated codes, without those that are easily mixed up (I, O, 0, 1)
_CODE_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ"
_CODE_DIGITS = "23456789"


@dataclass
class Conditions:
    count: int
    blockSize: int | None = None    # block randomisation; None: simple randomisation
    # Condition (from 0) -> code for the links. None as a code: the bot generates one, stores it
    # and fills it in at the start (see link_codes.py). None instead of the dict: the config has no
    # codes; if a link contains {condition}, all of them are generated (Config._use_codes_in_links).
    codes: dict[int, str | None] | None = None


def is_whole_number(value: object, minimum: int, maximum: int | None = None) -> bool:
    return (isinstance(value, int) and not isinstance(value, bool)
            and value >= minimum and (maximum is None or value <= maximum))


def parse_conditions(block: object, errors: list[ConfigProblem]) -> Conditions | None:
    """
    Read the block 'conditions' of the config. Collects an error for every wrong value.
    """
    if block is None:
        return None
    if not isinstance(block, dict):
        errors.append(ConfigProblem("E206", "conditions", setting="conditions", example="count"))
        return None

    count = block.get("count")
    if not RULES["conditions.count"].accepts(count):
        errors.append(ConfigProblem("E231", "conditions.count"))
        return None
    conditions = Conditions(count=count)

    if "blockSize" in block:
        size = block["blockSize"]
        if not is_whole_number(size, count) or size % count:
            errors.append(ConfigProblem("E232", "conditions.blockSize", count=count, example=2 * count))
        else:
            conditions.blockSize = size
    if "codes" in block:
        conditions.codes = parse_codes(
            block["codes"], "conditions.codes", {number: number - 1 for number in range(1, count + 1)}, errors)
    return conditions


def parse_codes(value: object, setting: str, numbers: dict[int, int],
                errors: list[ConfigProblem]) -> dict[int, str | None]:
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
        errors.append(ConfigProblem("E233", setting, setting=setting, count=len(numbers), numbers=shown,
                                    first=next(iter(numbers))))
        return result

    if not all(map(RULES[setting].accepts, given.values())):
        errors.append(ConfigProblem("E234", setting, setting=setting))
    elif len(set(given.values())) < len(given):
        errors.append(ConfigProblem("E235", setting, setting=setting))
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
