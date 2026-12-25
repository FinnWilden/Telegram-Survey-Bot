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
Randomisation within the person, for micro-randomised trials (MRT): the block 'randomisation' of
a daily survey.

Every planned date of such a survey is a decision point. Right before the link is sent, i.e. after
the random time shift, the bot draws w ("within"): 1 with the probability of the participant's
condition, otherwise 0. Every draw is independent of all others. It is stored before anything is
sent, so another attempt or a restart never draws again.

What w means depends on the mode:
- choose:         1: the survey itself, 0: the survey named in 'alternative'
- send_or_skip:   1: the survey itself, 0: nothing is sent (state 'withheld' in the protocol)
- parameter_only: the survey itself in both cases; the link contains w ({within})
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

from bot_utils.config_rules import RULES

CHOOSE = "choose"
SEND_OR_SKIP = "send_or_skip"
PARAMETER_ONLY = "parameter_only"
MODES = (CHOOSE, SEND_OR_SKIP, PARAMETER_ONLY)
RANDOMISATION_KEYS = ("mode", "probability", "alternative")

WITHIN_VALUES = {0: 0, 1: 1}   # as written in the config -> inside of the bot, see conditions.parse_codes


@dataclass
class SurveyRandomisation:
    mode: str
    probability: object                 # as written in the config
    alternative: str | None = None      # name of the survey for w = 0 (mode choose)
    # p of every condition, in their order; filled in by read_probabilities()
    probabilities: list[float] = field(default_factory=list)

    def probability_for(self, condition: int) -> float:
        return self.probabilities[condition]


def read_probabilities(value: object, condition_numbers: list[int]) -> tuple[list[float], str | None, dict]:
    """
    The probability of every condition: one number for all, a list with one number per condition,
    or numbers by condition such as {1: 0.3, 2: 0.6}.

    :param condition_numbers: the numbers of the conditions as people see them
    :return: the probabilities, and the code of the error or None with the values for its text
    """
    accepts = RULES["randomisation.probability"].accepts
    count = len(condition_numbers)
    if accepts(value):
        return [float(value)] * count, None, {}
    if isinstance(value, dict):
        # JSON only allows texts as names
        given = {int(key) if isinstance(key, str) and key.isdigit() else key: item for key, item in value.items()}
        missing = [number for number in condition_numbers if number not in given]
        unknown = [key for key in given if key not in condition_numbers]
        if missing:
            return [], "E327", {"conditions": ", ".join(map(str, missing))}
        if unknown:
            return [], "E328", {"conditions": ", ".join(map(str, unknown)),
                                "numbers": ", ".join(map(str, condition_numbers))}
        value = [given[number] for number in condition_numbers]
    if isinstance(value, list) and len(value) != count:
        return [], "E329", {"given": len(value), "count": count}
    if not isinstance(value, list) or not all(map(accepts, value)):
        return [], "E330", {}
    return [float(item) for item in value], None, {}


def draw_within(probability: float, seed: int | None = None, index: int = 0) -> int:
    """
    Draw w.

    :param seed: 'randomisationSeed' of the config, for tests only: the same seed always leads to
        the same sequence of draws
    :param index: number of earlier draws in the database; only used with a seed
    """
    rng = random.SystemRandom() if seed is None else random.Random(f"{seed}:within:{index}")
    return int(rng.random() < probability)


def format_probability(probability: float) -> str:
    """
    A probability as in the links, e.g. "0.3" or "1".
    """
    return f"{probability:.10g}"
