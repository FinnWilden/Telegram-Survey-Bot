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

Codes that stand for a value in the survey links, so participants cannot recognise their group.

Codes the config does not give are generated once. They are stored in the database and stay the
same afterwards, also when a new survey is started (key u), because the links in the survey tool
stay the same too.
"""
from __future__ import annotations

import logging

from bot_utils.config import Config
from bot_utils.db_handler import DbHandler
from bot_utils.logging_strings import LINK_CODES, LINK_CODES_GENERATED

CONDITION = "condition"
WITHIN = "within"


def complete_link_codes(config: Config, db_handler: DbHandler) -> None:
    """
    Fill in the codes the config does not give, and write all codes to the log. For generated ones,
    the log also shows the line for the config: with an empty database, e.g. on another computer, the
    bot would generate others, and the survey tool would not know them.
    """
    conditions = config.conditions
    if conditions is not None and conditions.codes is not None:
        generated = None in conditions.codes.values()
        conditions.codes = db_handler.complete_link_codes(CONDITION, conditions.codes)
        codes = {config.condition_number(condition): code for condition, code in conditions.codes.items()}
        _log("condition", codes)
        if generated:
            _log_line_for_config("codes", codes)
    if config.withinCodes is not None:
        generated = None in config.withinCodes.values()
        config.withinCodes = db_handler.complete_link_codes(WITHIN, config.withinCodes)
        _log("randomisation within the person", {f"w={within}": code for within, code in config.withinCodes.items()})
        if generated:
            _log_line_for_config("withinCodes", config.withinCodes)


def _log(what: str, codes: dict[object, str]) -> None:
    logging.info(LINK_CODES.format(what, ", ".join(f"{value} = {code}" for value, code in codes.items())))


def _log_line_for_config(setting: str, codes: dict[int, str]) -> None:
    line = ", ".join(f'{value}: "{code}"' for value, code in codes.items())
    logging.info(LINK_CODES_GENERATED.format(f"{setting}: {{{line}}}"))
