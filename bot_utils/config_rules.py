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
Which values a single setting of the config may have.

These rules exist only here. The bot checks the config with them (bot_utils/config.py), and the
config wizard gets them as data (tools/build_config_wizard.py). What several settings have to do
with each other is checked in bot_utils/config_validator.py.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

from bot_utils.default_texts import LANGUAGES

# SQLite integers hold at most 19 digits; 18 keeps every number of that length storable.
MAX_PARTICIPANT_NUMBER_DIGITS = 18
MAX_PARTICIPANT_NUMBER_START = 10 ** 12

# Survey names are part of the reminder buttons' callback data, which Telegram limits to
# 64 bytes, and appear in log messages, job ids and the export files.
MAX_SURVEY_NAME_LENGTH = 40

# The start of work is one time for all days, so a later survey could belong to the next working day
MAX_WORK_START_DELAY = 24 * 60 - 1

MAX_SURVEY_DAY_IN_RANGE = 3650

MAX_DAYS_BEFORE = 7   # for the message about an excluded date

# Column separators of the files for the data analysis
EXPORT_SEPARATORS = (";", ",", "\t")

DATE_TIME_FORMAT = "%Y-%m-%d %H:%M"

INTEGER, BOOLEAN, TEXT, TIME, DATE_TIME, CHOICE, PATTERN, NUMBER = (
    "integer", "boolean", "text", "time", "datetime", "choice", "pattern", "number")

_TIME = re.compile(r"^(\d{1,2}):(\d{2})$")


@dataclass(frozen=True)
class Rule:
    """
    :ivar code: the message for a wrong value, see config_messages.py
    :ivar pattern: a regular expression that Python and JavaScript understand in the same way
    """
    code: str
    kind: str = INTEGER
    minimum: int | None = None
    maximum: int | None = None
    choices: tuple[str, ...] | None = None
    pattern: str | None = None

    def accepts(self, value: object) -> bool:
        if self.kind in (INTEGER, NUMBER):
            return (isinstance(value, int if self.kind == INTEGER else (int, float)) and not isinstance(value, bool)
                    and (self.minimum is None or value >= self.minimum)
                    and (self.maximum is None or value <= self.maximum))
        if self.kind == BOOLEAN:
            return isinstance(value, bool)
        if self.kind == DATE_TIME and isinstance(value, datetime):   # YAML reads dates with seconds itself
            return True
        if not isinstance(value, str):
            return False
        if self.kind == TIME:
            match = _TIME.match(value)
            return match is not None and int(match.group(1)) < 24 and int(match.group(2)) < 60
        if self.kind == DATE_TIME:
            try:
                return bool(datetime.strptime(value, DATE_TIME_FORMAT))
            except ValueError:
                return False
        if self.kind == CHOICE:
            return value in self.choices
        if self.kind == PATTERN:
            return re.fullmatch(self.pattern, value) is not None
        return bool(value.strip())


# Setting -> rule. For settings that can be lists, the rule is about each entry.
RULES: dict[str, Rule] = {
    "language": Rule("E210", CHOICE, choices=LANGUAGES),
    "subscription_start_date": Rule("E207", DATE_TIME),
    "subscription_deadline": Rule("E207", DATE_TIME),
    "maxSendDelayMinutes": Rule("E211", minimum=1),
    "maxParticipants": Rule("E212", minimum=1),
    "participantNumberDigits": Rule("E213", minimum=1, maximum=MAX_PARTICIPANT_NUMBER_DIGITS),
    "participantNumberStart": Rule("E214", minimum=1, maximum=MAX_PARTICIPANT_NUMBER_START),
    "participantNumberPrefix": Rule("E215", PATTERN, pattern="[A-Za-z0-9_-]{0,10}"),
    "urlTemplate": Rule("E216", TEXT),
    "randomisationSeed": Rule("E217"),
    "analysisExport.dailyTime": Rule("E221", TIME),
    "analysisExport.separator": Rule("E222", CHOICE, choices=EXPORT_SEPARATORS),
    "analysisExport.excel": Rule("E204", BOOLEAN),
    "analysisExport.adminIds": Rule("E223", minimum=1),
    "problemReports.groupId": Rule("E225", maximum=-1),
    "problemReports.allowScreenshots": Rule("E204", BOOLEAN),
    "studyGroup.groupId": Rule("E227", maximum=-1),
    "studyGroup.statusMinutes": Rule("E228", minimum=1),
    "studyGroup.*": Rule("E204", BOOLEAN),       # all other settings of this block
    "excludedDates.messageDaysBefore": Rule("E237", minimum=0, maximum=MAX_DAYS_BEFORE),
    "excludedDates.messageTime": Rule("E238", TIME),
    "conditions.count": Rule("E231", minimum=2),
    "conditions.blockSize": Rule("E232", minimum=2),       # and a multiple of the count
    "conditions.codes": Rule("E234", PATTERN, pattern="[A-Za-z0-9_-]{1,20}"),
    "withinCodes": Rule("E234", PATTERN, pattern="[A-Za-z0-9_-]{1,20}"),
    # one survey
    "name": Rule("E311", PATTERN, pattern="[A-Za-z0-9_-]{1,%d}" % MAX_SURVEY_NAME_LENGTH),
    "url": Rule("E313", TEXT),
    "message": Rule("E315", TEXT),
    "surveyCommand": Rule("E204", BOOLEAN),
    "randomisation.mode": Rule("E322", CHOICE, choices=("choose", "send_or_skip", "parameter_only")),
    "randomisation.probability": Rule("E330", NUMBER, minimum=0, maximum=1),
    "schedule.times": Rule("E353", TIME),
    "schedule.delayMinutesAfterWakeup": Rule("E356", minimum=1),
    "schedule.surveysPerDay": Rule("E357", minimum=1),
    "schedule.delayMinutesBetweenSurveys": Rule("E358", minimum=1),
    "schedule.delayMinutesAfterWorkStart": Rule("E354", minimum=0, maximum=MAX_WORK_START_DELAY),
    "schedule.randomTimeShiftMinutes": Rule("E359", minimum=0),
    "linkDeletion.deleteDelayMinutes": Rule("E373", minimum=0),
    "reminder.delayHours": Rule("E381", minimum=1),
    "reminder.delayMinutes": Rule("E382", minimum=1),
    "reminder.message": Rule("E315", TEXT),
}
