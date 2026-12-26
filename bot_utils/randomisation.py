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


def _is_probability(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 1


def read_probabilities(value: object, condition_numbers: list[int]) -> tuple[list[float], str | None]:
    """
    The probability of every condition: one number for all, a list with one number per condition,
    or numbers by condition such as {1: 0.3, 2: 0.6}.

    :param condition_numbers: the numbers of the conditions as people see them
    :return: the probabilities, and what is wrong with the value or None
    """
    count = len(condition_numbers)
    if _is_probability(value):
        return [float(value)] * count, None
    if isinstance(value, dict):
        # JSON only allows texts as names
        given = {int(key) if isinstance(key, str) and key.isdigit() else key: item for key, item in value.items()}
        missing = [number for number in condition_numbers if number not in given]
        unknown = [key for key in given if key not in condition_numbers]
        if missing:
            return [], f"has no value for condition {', '.join(map(str, missing))}. Every condition needs one."
        if unknown:
            return [], (f"contains the condition {', '.join(map(str, unknown))}, but the conditions of this study are "
                        f"{', '.join(map(str, condition_numbers))}.")
        value = [given[number] for number in condition_numbers]
    if isinstance(value, list) and len(value) != count:
        return [], f"has {len(value)} values, but the study has {count} condition{'s' if count > 1 else ''}."
    if not isinstance(value, list) or not all(_is_probability(item) for item in value):
        return [], ("must be a number from 0 to 1, written with a point, e.g. 0.5, or one such number per condition, "
                    "e.g. {1: 0.3, 2: 0.6}. It is the probability of w = 1.")
    return [float(item) for item in value], None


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
