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
"""
from __future__ import annotations

import re
from dataclasses import InitVar, dataclass, field, fields
from datetime import date, datetime, time
from difflib import get_close_matches

from bot_utils.bot_enums import SurveyType
from bot_utils.conditions import Conditions, is_whole_number, parse_codes, parse_conditions
from bot_utils.default_texts import (
    DEFAULT_HELP_TEXTS,
    DEFAULT_LANGUAGE,
    DEFAULT_REMINDER_MESSAGES,
    DEFAULT_TEXTS,
    LANGUAGES,
)
from bot_utils.problem_reports import ProblemReportSettings, parse_problem_reports
from bot_utils.randomisation import (
    CHOOSE,
    MODES,
    PARAMETER_ONLY,
    RANDOMISATION_KEYS,
    WITHIN_VALUES,
    SurveyRandomisation,
    read_probabilities,
)
from bot_utils.weekdays import WORKING_DAYS, parse_weekdays


# Placeholder in the survey urls that is replaced by the participant's number. It may stand
# anywhere in the url and switches the participant numbers on; every url must contain it then.
PARTICIPANT_PLACEHOLDER = "{participant}"
# Replaced by the prompt ID, which is different for every link a participant gets (see
# bot_utils/prompts.py). It is optional in every url.
PROMPT_PLACEHOLDER = "{prompt}"
# Replaced by the name of the survey, e.g. for one common 'urlTemplate' of all surveys
SURVEY_PLACEHOLDER = "{survey}"
# Replaced by the condition's code, or its number without 'conditions.codes'
CONDITION_PLACEHOLDER = "{condition}"
# Replaced by the result (w) and the probability of the randomisation within the person, see
# bot_utils/randomisation.py. Empty in the links of other surveys that use 'urlTemplate'.
WITHIN_PLACEHOLDER = "{within}"
PROBABILITY_PLACEHOLDER = "{probability}"
PLACEHOLDERS = (
    PARTICIPANT_PLACEHOLDER,
    PROMPT_PLACEHOLDER,
    SURVEY_PLACEHOLDER,
    CONDITION_PLACEHOLDER,
    WITHIN_PLACEHOLDER,
    PROBABILITY_PLACEHOLDER,
)
# Text in curly brackets, also with one bracket missing: "{name}", "{name" or "name}"
_PLACEHOLDER_LIKE = re.compile(r"\{[^{}/?&=#]*\}?|[^{}/?&=#]*\}")

DEFAULT_PARTICIPANT_NUMBER_DIGITS = 5

# How late a survey link or reminder may still be sent, e.g. after an internet outage
DEFAULT_MAX_SEND_DELAY_MINUTES = 15

# Column separator of the files for the data analysis; ";" opens in Excel with a double click,
# also with German regional settings
DEFAULT_EXPORT_SEPARATOR = ";"
EXPORT_SEPARATORS = (";", ",", "\t")

# SQLite integers hold at most 19 digits; 18 keeps every number of that length storable.
MAX_PARTICIPANT_NUMBER_DIGITS = 18
MAX_PARTICIPANT_NUMBER_START = 10 ** 12
PARTICIPANT_NUMBER_PREFIX = re.compile(r"^[A-Za-z0-9_-]{1,10}$")

# Survey names are part of the reminder buttons' callback data, which Telegram limits to
# 64 bytes, and appear in log messages, job ids and the export files.
MAX_SURVEY_NAME_LENGTH = 40
SURVEY_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,%d}$" % MAX_SURVEY_NAME_LENGTH)

# Section of 'surveys' -> survey type
SURVEY_SECTIONS = {
    "start": SurveyType.SUBSCRIBE,
    "daily": SurveyType.DAILY,
    "end": SurveyType.END,
}
# Surveys that are only sent instead of a daily survey with 'randomisation: {mode: choose}'
ALTERNATIVE_SECTION = "alternative"

# Message types of survey links are "<prefix>:<survey name>", e.g. "DAILY:morning"; reminders
# are "REMINDER:<survey name>". See bot_utils/message_types.py.
LINK_TYPE_PREFIXES = {
    SurveyType.SUBSCRIBE: "START",
    SurveyType.DAILY: "DAILY",
    SurveyType.END: "END",
}
REMINDER_TYPE_PREFIX = "REMINDER"

SURVEY_KEYS = ("name", "url", "message", "schedule", "linkDeletion", "reminder", "surveyCommand",
               "randomisation")
ALTERNATIVE_SURVEY_KEYS = ("name", "url", "message")
SCHEDULE_KEYS = (
    "useDayCalculation",
    "surveyDays",
    "dates",
    "useTimeCalculation",
    "times",
    "delayMinutesAfterWakeup",
    "surveysPerDay",
    "delayMinutesBetweenSurveys",
    "randomTimeShiftMinutes",
    "delayMinutesAfterWorkStart",
    "weekdays",
    "countOnlyMatchingDays",
)
WORK_START_KEY = "delayMinutesAfterWorkStart"
# Settings of a schedule that calculates the times from the wake-up time. The last two are no
# longer needed, see _SurveyParser._wakeup_delays.
WAKEUP_TIME_KEYS = ("delayMinutesAfterWakeup", "surveysPerDay", "delayMinutesBetweenSurveys")
# 'deleteTimer' is no longer needed, see _SurveyParser._link_deletion
LINK_DELETION_KEYS = ("deleteAtNewLink", "deleteAtSubscriptionDeadline", "deleteTimer", "deleteDelayMinutes")
REMINDER_KEYS = ("enabled", "delayHours", "message")
# Older configs have these two settings in a block of their own, see Config._read_former_block
FORMER_BLOCK = "linkDeletionSettings"
FORMER_BLOCK_KEYS = ("deleteOldLinksBeforeNewLink", "deleteSubscriptionSetupMessages")

# The start of work is one time for all days, so a later survey could belong to the next working day
MAX_WORK_START_DELAY = 24 * 60 - 1

# Settings of the config format before the 'surveys' section existed. A config that still
# contains one of them is rejected with an explanation (see startup_errors.old_config_format).
OLD_TOP_LEVEL_SETTINGS = (
    "urls",
    "daily_dates",
    "daily_times",
    "end_dates",
    "end_times",
    "useDayCalculation",
    "dayCalculationSettings",
    "useTimeCalculation",
    "timeCalculationSettings",
    "randomTimeShiftSettings",
    "endSurveyReminderEnabled",
    "endSurveyReminderDelayHours",
    "surveyCommandEnabled",
)
OLD_LINK_DELETION_SETTINGS = (
    "start_DeleteLinkAtSubscriptionDeadline",
    "start_DeleteLinkTimer",
    "start_DeleteDelayMinutes",
    "daily_DeleteLinkAtNewLink",
    "daily_DeleteLinkTimer",
    "daily_DeleteDelayMinutes",
    "end_DeleteLinkAtNewLink",
    "end_DeleteLinkTimer",
    "end_DeleteDelayMinutes",
)
OLD_TEXT_SETTINGS = (
    "subscribe",
    "daily_reminder",
    "end_reminder",
    "endSurveyReminder",
    "endSurveyReminderYes",
    "endSurveyReminderNo",
)

TIME_PATTERN = re.compile(r"^(\d{1,2}):(\d{2})$")

# A day or a range of days in 'surveyDays', e.g. "8" or "1-7" (word processors turn "-" into "–")
DAYS_PATTERN = re.compile(r"^\s*(\d+)\s*(?:[-–]\s*(\d+)\s*)?$")
MAX_SURVEY_DAY_IN_RANGE = 3650


class ConfigValidationException(Exception):
    """
    Exception for config validation errors.
    """
    message_list: list[str]

    def __init__(self, message_list: list[str]) -> None:
        """
        Constructor.

        :param message_list: list with error messages
        """
        self.message_list = message_list
        super().__init__("\n".join(message_list))


def find_misspelled_placeholder(url: str) -> tuple[str, str] | None:
    """
    A misspelled placeholder in a url and the right one, e.g. ("{particpant}", "{participant}"),
    or None. Other text in curly brackets is not reported; it may belong to the survey tool.
    """
    for placeholder in PLACEHOLDERS:
        url = url.replace(placeholder, "")
    for candidate in _PLACEHOLDER_LIKE.findall(url):
        written = candidate.strip("{} ").lower()
        for placeholder in PLACEHOLDERS:
            word = placeholder.strip("{}")
            # stricter for short words, which are similar to many others
            if written.startswith(word) or get_close_matches(written, [word], cutoff=0.6 if len(word) > 10 else 0.75):
                return candidate, placeholder
    return None


def parse_time(value: object) -> time | None:
    """
    A time of the config ("HH:MM" in quotes), or None if the value is no such time.
    """
    match = TIME_PATTERN.match(value) if isinstance(value, str) else None
    if match is None or int(match.group(1)) > 23 or int(match.group(2)) > 59:
        return None
    return time(int(match.group(1)), int(match.group(2)))


def find_old_format_settings(data: dict) -> list[str]:
    """
    The settings of the old config format (before the 'surveys' section) that the config contains.
    """
    found = [key for key in OLD_TOP_LEVEL_SETTINGS if key in data]
    for section, old_keys in (("linkDeletionSettings", OLD_LINK_DELETION_SETTINGS), ("texts", OLD_TEXT_SETTINGS)):
        values = data.get(section)
        if isinstance(values, dict):
            found += [f"{section}.{key}" for key in old_keys if key in values]
    return found


# -----------------------------------------------------------------------------
# Surveys
# -----------------------------------------------------------------------------


@dataclass
class SurveySchedule:
    """
    When a daily or end survey is sent.

    Days: 'surveyDays' after the subscription (useDayCalculation) or fixed 'dates'.
    Times: after the participant's wake-up time (useTimeCalculation), after their usual start of
    work, or fixed 'times', which are the same on every day.
    'weekdays' leaves out all other days. The weekday is the one on the participant's clock.
    The config may leave out both switches; they then follow from the other settings.
    """
    useDayCalculation: bool
    useTimeCalculation: bool
    surveyDays: list[int] = field(default_factory=list)
    dates: list[datetime] = field(default_factory=list)
    times: list[time] = field(default_factory=list)
    delayMinutesAfterWakeup: list[int] = field(default_factory=list)   # one entry per survey of the day
    randomTimeShiftMinutes: int = 0
    delayMinutesAfterWorkStart: list[int] = field(default_factory=list)
    weekdays: list[int] | None = None        # 0 = Monday; None: every day
    workingDays: bool = False                # weekdays: "workingDays", the days the participant chose
    countOnlyMatchingDays: bool = False      # 'surveyDays' count only days that match 'weekdays'

    @property
    def filters_days(self) -> bool:
        return self.workingDays or self.weekdays is not None

    @property
    def uses_work_start(self) -> bool:
        return bool(self.delayMinutesAfterWorkStart)


@dataclass
class SurveyLinkDeletion:
    """
    When the links of a survey are deleted again. Without any of them, the links stay in the chat.
    """
    deleteAtNewLink: bool = False               # daily and end surveys: at the next link of this survey
    deleteAtSubscriptionDeadline: bool = False  # start surveys: at the subscription deadline
    deleteDelayMinutes: int = 0                 # this many minutes after sending; 0: not after a fixed time

    @property
    def any(self) -> bool:
        return self.deleteAtNewLink or self.deleteAtSubscriptionDeadline or self.deleteDelayMinutes > 0


@dataclass
class SurveyReminder:
    """
    The question "Have you already filled out the survey?" with Yes/No buttons, sent
    'delayHours' after the link. "No" sends the link again.

    A survey without a 'reminder' block has no reminder. With the block, the reminder is on
    unless it says 'enabled: false'.
    """
    enabled: bool = False
    delayHours: int = 0
    message: str = ""


@dataclass
class Survey:
    """
    One start, daily or end survey of the 'surveys' section, or an alternative one, which counts as
    a daily survey.
    """
    name: str
    survey_type: SurveyType
    url: list[str]                       # one url per condition, or one url for all conditions
    message: str
    schedule: SurveySchedule | None = None   # None for start surveys
    linkDeletion: SurveyLinkDeletion = field(default_factory=SurveyLinkDeletion)
    reminder: SurveyReminder = field(default_factory=SurveyReminder)
    surveyCommand: bool = False
    randomisation: SurveyRandomisation | None = None
    is_alternative: bool = False

    @property
    def section(self) -> str:
        if self.is_alternative:
            return f"surveys.{ALTERNATIVE_SECTION}"
        return "surveys." + next(name for name, kind in SURVEY_SECTIONS.items() if kind == self.survey_type)

    @property
    def link_type(self) -> str:
        """
        Message type of this survey's links in the database, e.g. "DAILY:morning".
        """
        return f"{LINK_TYPE_PREFIXES[self.survey_type]}:{self.name}"

    @property
    def reminder_type(self) -> str:
        """
        Message type of this survey's reminder questions in the database, e.g. "REMINDER:final".
        """
        return f"{REMINDER_TYPE_PREFIX}:{self.name}"

    def describe(self) -> str:
        """
        E.g. "daily survey 'morning'", for log messages.
        """
        if self.is_alternative:
            return f"alternative survey '{self.name}'"
        kind = {SurveyType.SUBSCRIBE: "start", SurveyType.DAILY: "daily", SurveyType.END: "end"}[self.survey_type]
        return f"{kind} survey '{self.name}'"

    def url_for(self, condition: int) -> str:
        """
        The url of a condition. A single url is used for every condition.
        """
        return self.url[condition] if len(self.url) > 1 else self.url[0]


@dataclass
class Surveys:
    """
    All surveys of the config, in the order in which they are written.
    """
    start: list[Survey] = field(default_factory=list)
    daily: list[Survey] = field(default_factory=list)
    end: list[Survey] = field(default_factory=list)
    alternative: list[Survey] = field(default_factory=list)

    def all(self) -> list[Survey]:
        return [*self.start, *self.daily, *self.end, *self.alternative]

    def scheduled(self) -> list[Survey]:
        """
        The daily and end surveys, which are sent at their scheduled dates.
        """
        return [*self.daily, *self.end]

    def randomised(self) -> list[Survey]:
        return [survey for survey in self.daily if survey.randomisation is not None]

    def survey_for(self, survey: Survey, within: int | None) -> Survey | None:
        """
        The survey whose link is sent at a date of the given survey after w was drawn, or None if
        nothing is sent.
        """
        randomisation = survey.randomisation
        if randomisation is None or within != 0 or randomisation.mode == PARAMETER_ONLY:
            return survey
        return self.get(randomisation.alternative) if randomisation.mode == CHOOSE else None

    def get(self, name: str) -> Survey | None:
        return next((survey for survey in self.all() if survey.name == name), None)

    @property
    def urls(self) -> list[str]:
        return [url for survey in self.all() for url in survey.url]

    @property
    def condition_count(self) -> int:
        return max((len(survey.url) for survey in self.all()), default=1)

    @property
    def survey_command(self) -> Survey | None:
        """
        The daily survey whose link /survey sends, or None when the command is off.
        """
        return next((survey for survey in self.daily if survey.surveyCommand), None)

    @property
    def uses_wakeup_time(self) -> bool:
        """
        True when the participants are asked for their wake-up time at subscription.
        """
        return any(survey.schedule.useTimeCalculation for survey in self.scheduled() if survey.schedule)

    @property
    def uses_work_start(self) -> bool:
        """
        True when the participants are asked for their usual start of work at subscription.
        """
        return any(survey.schedule.uses_work_start for survey in self.scheduled() if survey.schedule)

    @property
    def uses_working_days(self) -> bool:
        """
        True when the participants are asked for their working days at subscription.
        """
        return any(survey.schedule.workingDays for survey in self.scheduled() if survey.schedule)

    @property
    def has_reminders(self) -> bool:
        return any(survey.reminder.enabled for survey in self.all())

    @property
    def link_types(self) -> list[str]:
        return [survey.link_type for survey in self.all()]


def parse_surveys(data: object, language: str = DEFAULT_LANGUAGE, url_template: str | None = None) -> Surveys:
    """
    Read the 'surveys' section of the config.

    :param data: the value of 'surveys' in the config
    :param language: the language of the default texts
    :param url_template: the url of all surveys without one of their own
    :raises ConfigValidationException: with every problem found, each naming the survey
    """
    if not isinstance(data, dict):
        raise ConfigValidationException([
            "'surveys' must contain the sections 'start', 'daily' and 'end', each with a list of surveys "
            "(see config/config.yml that comes with the bot)."
        ])

    errors: list[str] = []
    for key in data:
        if key not in SURVEY_SECTIONS and key != ALTERNATIVE_SECTION:
            errors.append(f"'surveys' contains the unknown section '{key}'. Allowed are 'start', 'daily' and 'end', "
                          f"and '{ALTERNATIVE_SECTION}' for surveys that are sent instead of another one.")

    sections: dict[str, list[Survey]] = {}
    for section, survey_type in {**SURVEY_SECTIONS, ALTERNATIVE_SECTION: SurveyType.DAILY}.items():
        entries = data.get(section)
        if entries is None:
            entries = []
        if not isinstance(entries, list):
            errors.append(f"'surveys.{section}' must be a list of surveys, each starting with '- name: ...'.")
            entries = []
        parsed = [
            _SurveyParser(entry, section, survey_type, position, errors, language, url_template).parse()
            for position, entry in enumerate(entries, start=1)
        ]
        sections[section] = [survey for survey in parsed if survey is not None]

    if errors:
        raise ConfigValidationException(errors)
    return Surveys(**sections)


class _SurveyParser:
    """
    Reads one survey entry and collects every problem with a hint how to fix it.
    """

    def __init__(self, entry: object, section: str, survey_type: SurveyType, position: int, errors: list[str],
                 language: str = DEFAULT_LANGUAGE, url_template: str | None = None) -> None:
        self.entry = entry
        self.section = section
        self.survey_type = survey_type
        self.is_alternative = section == ALTERNATIVE_SECTION
        self.errors = errors
        self.language = language
        self.url_template = url_template
        self.failed = False
        self.label = f"Survey {position} in 'surveys.{section}'"
        if isinstance(entry, dict) and isinstance(entry.get("name"), str) and entry["name"]:
            self.label = f"Survey '{entry['name']}' in 'surveys.{section}'"

    def error(self, text: str) -> None:
        self.errors.append(f"{self.label}: {text}")
        self.failed = True

    def parse(self) -> Survey | None:
        entry = self.entry
        if not isinstance(entry, dict):
            self.error("must consist of settings such as 'name', 'url' and 'message' (see the example config).")
            return None

        if self.is_alternative:
            return self._alternative_survey(entry)

        self._unknown_keys(entry, SURVEY_KEYS, "")
        survey = Survey(
            name=self._name(entry),
            survey_type=self.survey_type,
            url=self._url(entry),
            message=self._text(entry, "message", ""),
            schedule=self._schedule(entry.get("schedule")),
            linkDeletion=self._link_deletion(entry.get("linkDeletion")),
            reminder=self._reminder(entry.get("reminder")),
            surveyCommand=self._survey_command(entry),
            randomisation=self._randomisation(entry),
        )
        return None if self.failed else survey

    def _alternative_survey(self, entry: dict) -> Survey | None:
        """
        A survey that is only sent instead of another one, so it takes everything else from there.
        """
        for key in SURVEY_KEYS:
            if key in entry and key not in ALTERNATIVE_SURVEY_KEYS:
                self.error(f"'{key}' cannot be used here. An alternative survey is sent instead of a daily survey "
                           f"with 'randomisation' and uses the settings of that survey. Remove '{key}'.")
        self._unknown_keys(entry, SURVEY_KEYS, "")
        survey = Survey(
            name=self._name(entry),
            survey_type=self.survey_type,
            url=self._url(entry),
            message=self._text(entry, "message", ""),
            is_alternative=True,
        )
        return None if self.failed else survey

    # -- single settings --------------------------------------------------

    def _unknown_keys(self, data: dict, allowed: tuple[str, ...], where: str) -> None:
        for key in data:
            if key not in allowed:
                self.error(f"unknown setting '{where}{key}'. Check the spelling (names are case-sensitive) "
                           "and the indentation.")

    def _bool(self, data: dict, key: str, where: str, default: bool | None = None) -> bool | None:
        if key not in data:
            if default is None:
                self.error(f"'{where}{key}' is missing (true or false).")
            return default
        value = data[key]
        if not isinstance(value, bool):
            self.error(f"'{where}{key}' must be true or false.")
            return default
        return value

    def _int(self, data: dict, key: str, where: str, minimum: int, default: int | None = None,
             hint: str = "") -> int:
        if key not in data:
            if default is None:
                self.error(f"'{where}{key}' is missing.{hint}")
                return minimum
            return default
        value = data[key]
        if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
            limit = "greater than 0" if minimum == 1 else f"at least {minimum}"
            self.error(f"'{where}{key}' must be a whole number {limit}.{hint}")
            return minimum
        return value

    def _text(self, data: dict, key: str, where: str, required: bool = True) -> str:
        value = data.get(key)
        if value is None:
            if required:
                self.error(f"'{where}{key}' is missing. It is the text sent to the participants.")
            return ""
        if not isinstance(value, str) or (required and not value.strip()):
            self.error(f"'{where}{key}' must be a text in quotes.")
            return ""
        return value

    def _not_used(self, data: dict, key: str, needed: str) -> None:
        if key in data:
            self.error(f"'schedule.{key}' is only used with '{needed}'. Remove it or change that setting.")

    def _name(self, entry: dict) -> str:
        name = entry.get("name")
        if name is None:
            self.error("'name' is missing. Every survey needs a unique name, e.g. name: \"morning\".")
            return ""
        if not isinstance(name, str) or not SURVEY_NAME_PATTERN.match(name):
            self.error(f"'name' must be at most {MAX_SURVEY_NAME_LENGTH} characters long and may only contain "
                       "letters (a-z, A-Z), digits, '-' and '_', e.g. name: \"morning\".")
            return str(name)
        return name

    def _url(self, entry: dict) -> list[str]:
        url = entry.get("url", self.url_template)
        if url is None:
            self.error("'url' is missing. It is the link to the survey, e.g. url: \"https://...\". Instead, you can "
                       "write one 'urlTemplate' for all surveys.")
            return []
        urls = [url] if isinstance(url, str) else url
        if not isinstance(urls, list) or not urls or not all(isinstance(item, str) and item.strip() for item in urls):
            self.error("'url' must be a link in quotes, or a list with one link per condition.")
            return []
        return urls

    def _survey_command(self, entry: dict) -> bool:
        value = self._bool(entry, "surveyCommand", "", default=False)
        if value and self.survey_type != SurveyType.DAILY:
            self.error("'surveyCommand' is only available for daily surveys.")
        return bool(value)

    # -- randomisation ----------------------------------------------------

    def _randomisation(self, entry: dict) -> SurveyRandomisation | None:
        """
        The probabilities are read later, because they depend on the conditions of the study.
        """
        value = entry.get("randomisation")
        if value is None:
            return None
        if self.survey_type != SurveyType.DAILY:
            self.error("'randomisation' is only available for daily surveys.")
            return None
        if not isinstance(value, dict):
            self.error("'randomisation' must consist of the settings 'mode' and 'probability'.")
            return None

        where = "randomisation."
        self._unknown_keys(value, RANDOMISATION_KEYS, where)
        mode = value.get("mode")
        if mode not in MODES:
            self.error("'randomisation.mode' must be \"choose\" (this survey or an alternative one), \"send_or_skip\" "
                       "(this survey or nothing) or \"parameter_only\" (always this survey, the link says which "
                       "version). There is no default, because the choice depends on the design of your study.")
        if "probability" not in value:
            self.error("'randomisation.probability' is missing. It is the probability of w = 1, a number from 0 to 1, "
                       "e.g. 0.5, or one such number per condition.")

        alternative = value.get("alternative")
        if mode == CHOOSE and not isinstance(alternative, str):
            self.error(f"'randomisation.alternative' must be the name of a survey in 'surveys.{ALTERNATIVE_SECTION}'. "
                       "It is sent instead of this one if w = 0.")
        elif mode in MODES and mode != CHOOSE and alternative is not None:
            self.error(f"'randomisation.alternative' is only used with mode: \"{CHOOSE}\". Remove it or change the "
                       "mode.")
        if entry.get("surveyCommand") is True:
            self.error("'surveyCommand' cannot be used together with 'randomisation', because /survey would send the "
                       "link without a random draw. Use another daily survey for /survey, or remove one of the two "
                       "settings.")
        return SurveyRandomisation(mode=mode, probability=value.get("probability"), alternative=alternative)

    # -- schedule ---------------------------------------------------------

    def _schedule(self, value: object) -> SurveySchedule | None:
        if self.survey_type == SurveyType.SUBSCRIBE:
            if value is not None:
                self.error("start surveys are sent right after subscribing and have no 'schedule'. Remove it, "
                           "or move the survey to 'surveys.daily' or 'surveys.end'.")
            return None
        if value is None:
            self.error("'schedule' is missing. Daily and end surveys need a schedule that says when they are sent.")
            return None
        if not isinstance(value, dict):
            self.error("'schedule' must consist of settings such as 'surveyDays' and 'times'.")
            return None

        where = "schedule."
        self._unknown_keys(value, SCHEDULE_KEYS, where)
        use_day = self._time_model(
            value, "useDayCalculation", if_true=("surveyDays",), if_false=("dates",),
            missing="'schedule' does not say on which days the survey is sent. Add 'surveyDays' (days after the "
                    "subscription, e.g. surveyDays: [1, 2, 3]) or 'dates' (e.g. dates: [\"2027-03-25\"]).",
        )
        after_work_start = WORK_START_KEY in value
        use_time = None if after_work_start else self._time_model(
            value, "useTimeCalculation", if_true=WAKEUP_TIME_KEYS, if_false=("times",),
            missing="'schedule' does not say at which times the survey is sent. Add 'times' (e.g. times: "
                    "[\"10:00\", \"18:30\"]), 'delayMinutesAfterWakeup' (minutes after the wake-up time) or "
                    f"'{WORK_START_KEY}' (minutes after the start of work).",
        )
        schedule = SurveySchedule(useDayCalculation=bool(use_day), useTimeCalculation=bool(use_time))

        if use_day is True:
            schedule.surveyDays = self._day_list(value)
            self._not_used(value, "dates", "useDayCalculation: false")
        elif use_day is False:
            schedule.dates = self._date_list(value)
            self._not_used(value, "surveyDays", "useDayCalculation: true")

        if use_time is True:
            schedule.delayMinutesAfterWakeup = self._wakeup_delays(value)
            self._not_used(value, "times", "useTimeCalculation: false")
        elif use_time is False:
            schedule.times = self._time_list(value)
            for key in WAKEUP_TIME_KEYS:
                self._not_used(value, key, "useTimeCalculation: true")

        if after_work_start:
            for key in ("useTimeCalculation", "times", *WAKEUP_TIME_KEYS):
                if key in value:
                    self.error(f"'schedule.{WORK_START_KEY}' and 'schedule.{key}' cannot be used together. "
                               "Remove one of them.")
            schedule.delayMinutesAfterWorkStart = self._work_start_delays(value[WORK_START_KEY])

        schedule.randomTimeShiftMinutes = self._int(value, "randomTimeShiftMinutes", where, minimum=0, default=0)
        self._weekday_filter(value, schedule)
        return schedule

    def _work_start_delays(self, value: object) -> list[int]:
        delays = value if isinstance(value, list) else [value]
        if not delays or not all(is_whole_number(item, 0, MAX_WORK_START_DELAY) for item in delays):
            self.error(f"'schedule.{WORK_START_KEY}' must be a whole number from 0 to {MAX_WORK_START_DELAY}, or a "
                       f"list such as {WORK_START_KEY}: [0, 240]. It says how many minutes after the usual start of "
                       "work the survey is sent.")
            return []
        self._no_duplicates(WORK_START_KEY, delays, [str(item) for item in delays])
        return sorted(delays)

    def _weekday_filter(self, data: dict, schedule: SurveySchedule) -> None:
        """
        Read 'weekdays' and 'countOnlyMatchingDays' into the schedule.
        """
        value = data.get("weekdays")
        if value == WORKING_DAYS:
            schedule.workingDays = True
        elif value is not None:
            try:
                schedule.weekdays = parse_weekdays(value)
            except ValueError as err:
                self.error(f"'schedule.weekdays' must be weekdays such as \"Mon-Fri\" or [\"Mon\", \"Wed\"], or "
                           f"\"{WORKING_DAYS}\" for the days the participant chooses when subscribing, but it "
                           f"contains {err.args[0]!r}.")
                return

        schedule.countOnlyMatchingDays = bool(self._bool(data, "countOnlyMatchingDays", "schedule.", default=False))
        if schedule.countOnlyMatchingDays and value is None:
            self.error("'schedule.countOnlyMatchingDays' is only used with 'weekdays'. Add 'weekdays', or remove it.")
        elif schedule.countOnlyMatchingDays and schedule.dates:
            self.error("'schedule.countOnlyMatchingDays' is only used with 'surveyDays', because 'dates' are not "
                       "counted. Remove it.")
        if schedule.dates and schedule.weekdays is not None and not any(
                day.weekday() in schedule.weekdays for day in schedule.dates):
            self.error("this survey is never sent, because none of the 'dates' is on one of the 'weekdays'.")

    def _time_model(self, data: dict, switch: str, if_true: tuple[str, ...], if_false: tuple[str, ...],
                    missing: str) -> bool | None:
        """
        The value of 'useDayCalculation' or 'useTimeCalculation'. Without the switch, the settings
        that are there decide: 'surveyDays' means 'useDayCalculation: true', 'dates' means false.

        :return: None after an error
        """
        if switch in data:
            return self._bool(data, switch, "schedule.")

        found_true = [key for key in if_true if key in data]
        found_false = [key for key in if_false if key in data]
        if found_true and found_false:
            self.error(f"'schedule.{found_true[0]}' and 'schedule.{found_false[0]}' cannot be used together. "
                       "Remove one of them.")
            return None
        if not found_true and not found_false:
            self.error(missing)
            return None
        return bool(found_true)

    def _wakeup_delays(self, data: dict) -> list[int]:
        """
        How many minutes after the wake-up time the survey is sent, one number per survey of the day.

        'delayMinutesAfterWakeup' is one number or a list. Older configs give the first number and
        calculate the others with 'surveysPerDay' and 'delayMinutesBetweenSurveys'.
        """
        key = "delayMinutesAfterWakeup"
        delays = data.get(key)
        if isinstance(delays, list):
            for old_key in WAKEUP_TIME_KEYS[1:]:
                if old_key in data:
                    self.error(f"'schedule.{old_key}' cannot be used when '{key}' is a list. Remove it; the list "
                               "says how often the survey is sent.")
            if not delays or not all(isinstance(item, int) and not isinstance(item, bool) and item > 0
                                     for item in delays):
                self.error(f"'schedule.{key}' must contain whole numbers greater than 0, e.g. {key}: [30, 150].")
                return []
            self._no_duplicates(key, delays, [str(item) for item in delays])
            return sorted(delays)

        first = self._int(
            data, key, "schedule.", minimum=1,
            hint=" It says how many minutes after the wake-up time the survey is sent; with a list such as "
                 "[30, 150] it is sent several times a day.",
        )
        per_day = self._int(data, "surveysPerDay", "schedule.", minimum=1, default=1)
        between = self._int(
            data, "delayMinutesBetweenSurveys", "schedule.",
            minimum=1 if per_day > 1 else 0,
            default=None if per_day > 1 else 0,
            hint=" It is needed when 'surveysPerDay' is more than 1." if per_day > 1 else "",
        )
        return [first + index * between for index in range(per_day)]

    def _list(self, data: dict, key: str, example: str) -> list:
        value = data.get(key)
        if value is None:
            self.error(f"'schedule.{key}' is missing, e.g. {key}: {example}.")
            return []
        if not isinstance(value, list) or not value:
            self.error(f"'schedule.{key}' must be a list with at least one entry, e.g. {key}: {example}.")
            return []
        return value

    def _no_duplicates(self, key: str, values: list, shown: list[str]) -> None:
        duplicates = sorted({shown[index] for index, item in enumerate(values) if values.index(item) != index})
        if duplicates:
            self.error(f"'schedule.{key}' contains {', '.join(duplicates)} more than once.")

    def _day_list(self, data: dict) -> list[int]:
        """
        The days of 'surveyDays': a list such as [1, 2, 3], a range such as "1-7", several of them
        such as "1-5, 8-12", or a single day.
        """
        value = data.get("surveyDays")
        if isinstance(value, (int, str)) and not isinstance(value, bool):
            data = {"surveyDays": [value]}

        days: list[int] = []
        for entry in self._list(data, "surveyDays", "[1, 2, 3]"):
            if isinstance(entry, int) and not isinstance(entry, bool) and entry >= 0:
                days.append(entry)
                continue
            for part in entry.split(",") if isinstance(entry, str) else [entry]:
                match = DAYS_PATTERN.match(part) if isinstance(part, str) else None
                first, last = (int(match.group(1)), int(match.group(2) or match.group(1))) if match else (1, 0)
                if first > last:
                    self.error("'schedule.surveyDays' must contain whole numbers of at least 0 (0 = day of "
                               "subscription, 1 = the day after, ...) or ranges such as \"1-7\", but it contains "
                               f"{part!r}.")
                    return []
                if last > MAX_SURVEY_DAY_IN_RANGE:
                    self.error(f"'schedule.surveyDays' contains the range {part!r}. Its last day must be at most "
                               f"{MAX_SURVEY_DAY_IN_RANGE}.")
                    return []
                days += range(first, last + 1)
        self._no_duplicates("surveyDays", days, [str(day) for day in days])
        return days

    def _date_list(self, data: dict) -> list[datetime]:
        dates: list[datetime] = []
        for value in self._list(data, "dates", '["2027-03-25"]'):
            if isinstance(value, datetime):
                dates.append(value.replace(hour=0, minute=0, second=0, microsecond=0))
            elif isinstance(value, date):
                dates.append(datetime(value.year, value.month, value.day))
            else:
                try:
                    dates.append(datetime.strptime(str(value), "%Y-%m-%d"))
                except ValueError:
                    self.error(f"'schedule.dates' contains '{value}', which is not a date in the format "
                               "\"YYYY-MM-DD\", e.g. \"2027-03-25\".")
                    return []
        self._no_duplicates("dates", dates, [day.strftime("%Y-%m-%d") for day in dates])
        return dates

    def _time_list(self, data: dict) -> list[time]:
        times: list[time] = []
        for value in self._list(data, "times", '["10:00", "18:30"]'):
            moment = parse_time(value)
            if moment is None:
                self.error(f"'schedule.times' contains {value!r}, which is not a time in the format \"HH:MM\". "
                           "Write every time in quotes, e.g. \"18:30\".")
                return []
            times.append(moment)
        self._no_duplicates("times", times, [moment.strftime("%H:%M") for moment in times])
        return sorted(times)

    # -- link deletion and reminder ----------------------------------------

    def _link_deletion(self, value: object) -> SurveyLinkDeletion:
        deletion = SurveyLinkDeletion()
        if value is None:
            return deletion
        if not isinstance(value, dict):
            self.error("'linkDeletion' must consist of settings such as 'deleteDelayMinutes'.")
            return deletion

        where = "linkDeletion."
        self._unknown_keys(value, LINK_DELETION_KEYS, where)
        if self.survey_type == SurveyType.SUBSCRIBE:
            if "deleteAtNewLink" in value:
                self.error("'linkDeletion.deleteAtNewLink' is only available for daily and end surveys, "
                           "because a start survey is sent only once.")
            deletion.deleteAtSubscriptionDeadline = bool(
                self._bool(value, "deleteAtSubscriptionDeadline", where, default=False))
        else:
            if "deleteAtSubscriptionDeadline" in value:
                self.error("'linkDeletion.deleteAtSubscriptionDeadline' is only available for start surveys.")
            deletion.deleteAtNewLink = bool(self._bool(value, "deleteAtNewLink", where, default=False))

        # The delay alone decides. Older configs also have the switch 'deleteTimer': true needs a
        # delay, and false still means that the link is not deleted after the delay.
        switch = self._bool(value, "deleteTimer", where) if "deleteTimer" in value else None
        delay = self._int(
            value, "deleteDelayMinutes", where,
            minimum=1 if switch else 0,
            default=None if switch else 0,
            hint=" It says how many minutes after sending the link is deleted.",
        )
        deletion.deleteDelayMinutes = 0 if switch is False else delay
        return deletion

    def _reminder(self, value: object) -> SurveyReminder:
        reminder = SurveyReminder()
        if value is None:
            return reminder
        if not isinstance(value, dict):
            self.error("'reminder' must consist of settings such as 'delayHours' and 'message'.")
            return reminder

        where = "reminder."
        self._unknown_keys(value, REMINDER_KEYS, where)
        reminder.enabled = bool(self._bool(value, "enabled", where, default=True))
        reminder.delayHours = self._int(
            value, "delayHours", where,
            minimum=1 if reminder.enabled else 0,
            default=None if reminder.enabled else 0,
            hint=" It says how many hours after the link the reminder is sent." if reminder.enabled else "",
        )
        if "message" in value:
            reminder.message = self._text(value, "message", where, required=reminder.enabled)
        elif reminder.enabled:
            reminder.message = DEFAULT_REMINDER_MESSAGES[self.language]
        return reminder


# -----------------------------------------------------------------------------
# Other settings
# -----------------------------------------------------------------------------


@dataclass
class Texts:
    """
    Texts sent to participants. Texts that the config leaves out come from DEFAULT_TEXTS.
    """
    welcome: str
    subscribe_early: str
    subscribe_late: str
    subscribe_already: str
    subscribe_max_participants: str
    subscribe_wakeup_time: str
    subscribe_working_days: str
    working_days_done: str
    working_days_missing: str
    weekday_names: str
    subscribe_work_start: str
    subscribe_condition: str
    subscribe_timezone: str
    unsubscribe: str
    survey_reply: str
    survey_not_subscribed: str
    unknown_message: str
    reminderYes: str
    reminderNo: str
    problem_button: str
    problem_ask: str
    problem_ask_screenshot: str
    problem_cancel: str
    problem_text_only: str
    problem_thanks: str
    problem_limit: str
    problem_answer: str


@dataclass
class Help:
    """
    The /help command. Texts that the config leaves out come from DEFAULT_HELP_TEXTS.
    """
    helpEnabled: bool
    help_text: str
    surveyCommandHelp: str


@dataclass
class AnalysisExport:
    """
    The files for the data analysis, see bot_utils/analysis_export.py. They can always be written
    with the start option --export; the settings add other ways to get them.
    """
    dailyTime: time | None = None      # time of the automatic daily export; None: no daily export
    separator: str = DEFAULT_EXPORT_SEPARATOR
    adminIds: list[int] = field(default_factory=list)   # Telegram IDs that may use /export; empty: no command


def parse_analysis_export(block: object, errors: list[str]) -> AnalysisExport:
    """
    Read the block 'analysisExport' of the config. Collects an error for every wrong value.
    """
    result = AnalysisExport()
    if block is None:
        return result
    if not isinstance(block, dict):
        errors.append("'analysisExport' must consist of settings such as 'dailyTime', indented below it.")
        return result

    if "dailyTime" in block:
        result.dailyTime = parse_time(block["dailyTime"])
        if result.dailyTime is None:
            errors.append("'analysisExport.dailyTime' must be a time in the format \"HH:MM\" in quotes, e.g. \"03:00\". "
                          "The files for the data analysis are then written every day at this time. "
                          "Remove the line if you do not need this.")
    if "separator" in block:
        result.separator = block["separator"]
        if result.separator not in EXPORT_SEPARATORS:
            errors.append("'analysisExport.separator' must be \";\", \",\" or \"\\t\" (tab). It separates the columns "
                          "of the files for the data analysis.")
    if "adminIds" in block:
        ids = block["adminIds"]
        if not isinstance(ids, list) or not all(
                isinstance(item, int) and not isinstance(item, bool) and item > 0 for item in ids):
            errors.append("'analysisExport.adminIds' must be a list of Telegram IDs, e.g. adminIds: [123456789]. "
                          "These people can request the files for the data analysis with /export.")
        else:
            result.adminIds = ids
    return result


@dataclass
class Config:
    """
    The settings of a study. Only the settings without a default value must be in the config
    file; additional features are off until the config switches them on.
    """
    api_token: str
    subscription_start_date: datetime | str
    subscription_deadline: datetime | str
    surveys: Surveys | dict
    language: str = DEFAULT_LANGUAGE          # language of the texts the config leaves out
    texts: Texts | dict | None = None
    help: Help | dict | None = None
    useTimeZoneCalculation: bool = False
    participantsEnterCondition: bool = False
    uniqueConditions: bool = False
    # Before any survey link is sent, delete all survey links of that participant that are
    # still shown, so only the newest link is ever visible. Start links sent together at the
    # subscription all stay. Each survey also has its own 'linkDeletion' settings.
    deleteOldLinksBeforeNewLink: bool | None = None       # None: false
    # Delete the subscription questions (wake-up time, condition, time zone) and the answers
    # once the subscription is complete.
    deleteSubscriptionSetupMessages: bool | None = None   # None: false
    # Without the switch, the placeholder '{participant}' in the urls decides. Older configs have it.
    useParticipantNumbers: bool | None = None
    # None: 5 for random numbers, no leading zeros (0) for consecutive ones
    participantNumberDigits: int | None = None
    maxSendDelayMinutes: int = DEFAULT_MAX_SEND_DELAY_MINUTES
    urlTemplate: str | None = None                        # url of all surveys without their own 'url'
    conditions: Conditions | dict | None = None
    participantNumberStart: int | None = None             # consecutive numbers from this one; None: random numbers
    participantNumberPrefix: str = ""                     # in front of every participant number, e.g. "P"
    maxParticipants: int | None = None                    # None: no limit
    # Codes for w ({within}) in the links: value (0 or 1) -> code; a missing one is generated like
    # those of the conditions. None: no codes.
    withinCodes: dict | list | str | None = None
    randomisationSeed: int | None = None                  # for tests: always the same random draws
    analysisExport: AnalysisExport | dict | None = None
    problemReports: ProblemReportSettings | dict | bool | None = None   # None: participants cannot report problems
    linkDeletionSettings: InitVar[dict | None] = None     # older configs, see _read_former_block

    def __post_init__(self, linkDeletionSettings: dict | None) -> None:
        """
        Convert the values of the config file and fill in the default values.

        :raises ConfigValidationException: with every problem found
        """
        if isinstance(self.subscription_start_date, str):
            self.subscription_start_date = datetime.strptime(self.subscription_start_date, "%Y-%m-%d %H:%M")

        if isinstance(self.subscription_deadline, str):
            self.subscription_deadline = datetime.strptime(self.subscription_deadline, "%Y-%m-%d %H:%M")

        errors: list[str] = []
        language = self.language
        if language not in LANGUAGES:
            allowed = " or ".join(f'"{name}"' for name in LANGUAGES)
            errors.append(f"'language' must be {allowed}. It is the language of the texts you do not write yourself.")
            language = DEFAULT_LANGUAGE

        self._read_former_block(linkDeletionSettings, errors)

        if not isinstance(self.texts, Texts):
            self.texts = Texts(**_with_defaults("texts", self.texts, DEFAULT_TEXTS[language], errors))

        if not isinstance(self.help, Help):
            defaults = {"helpEnabled": True, **DEFAULT_HELP_TEXTS[language]}
            self.help = Help(**_with_defaults("help", self.help, defaults, errors))

        if not isinstance(self.analysisExport, AnalysisExport):
            self.analysisExport = parse_analysis_export(self.analysisExport, errors)

        if not isinstance(self.problemReports, ProblemReportSettings):
            self.problemReports = parse_problem_reports(self.problemReports, errors)

        if not isinstance(self.conditions, Conditions):
            self.conditions = parse_conditions(self.conditions, errors)

        if self.withinCodes is not None:
            self.withinCodes = parse_codes(self.withinCodes, "withinCodes", WITHIN_VALUES, errors)

        url_template = self.urlTemplate
        if url_template is not None and (not isinstance(url_template, str) or not url_template.strip()):
            errors.append("'urlTemplate' must be a link in quotes. It is used for every survey without its own 'url', "
                          "e.g. urlTemplate: \"https://www.surveysite.com/?q={survey}&r={participant}\".")
            url_template = "-"  # reported here, not again for every survey

        if not isinstance(self.surveys, Surveys):
            try:
                self.surveys = parse_surveys(self.surveys, language, url_template)
            except ConfigValidationException as err:
                errors.extend(err.message_list)

        if not errors:
            self._read_probabilities(errors)
        if errors:
            raise ConfigValidationException(errors)

        if self.participantNumberDigits is None:
            self.participantNumberDigits = (
                DEFAULT_PARTICIPANT_NUMBER_DIGITS if self.participantNumberStart is None else 0)

        if self.useParticipantNumbers is None:
            self.useParticipantNumbers = any(PARTICIPANT_PLACEHOLDER in url for url in self.surveys.urls)

    def _read_probabilities(self, errors: list[str]) -> None:
        numbers = [self.condition_number(condition) for condition in range(self.condition_count)]
        for survey in self.surveys.randomised():
            survey.randomisation.probabilities, problem = read_probabilities(
                survey.randomisation.probability, numbers)
            if problem:
                errors.append(f"Survey '{survey.name}' in '{survey.section}': 'randomisation.probability' {problem}")

    def _read_former_block(self, block: object, errors: list[str]) -> None:
        """
        Older configs have two of the settings in the block 'linkDeletionSettings'. They are read
        from there, unless the config also has them outside of the block.
        """
        values = _with_defaults(FORMER_BLOCK, block, dict.fromkeys(FORMER_BLOCK_KEYS, False), errors)
        for name in FORMER_BLOCK_KEYS:
            if getattr(self, name) is None:
                setattr(self, name, values[name])
            elif isinstance(block, dict) and name in block:
                errors.append(f"'{name}' is in the config twice. Remove it from the block '{FORMER_BLOCK}'; "
                              "the block is no longer needed.")

    @property
    def number_settings(self) -> dict[str, object]:
        """
        How new participant numbers are made, see DbHandler.assign_participant_number(). Everyone
        gets a number, also when the links do not contain it; 'participantNumberDigits' is only
        checked when they do, so a wrong value is ignored here.
        """
        digits = self.participantNumberDigits
        consecutive = self.participantNumberStart is not None
        if not is_whole_number(digits, 0 if consecutive else 1, MAX_PARTICIPANT_NUMBER_DIGITS):
            digits = DEFAULT_PARTICIPANT_NUMBER_DIGITS
        return {"digits": digits, "start": self.participantNumberStart, "prefix": self.participantNumberPrefix}

    @property
    def condition_count(self) -> int:
        return self.surveys.condition_count if self.conditions is None else self.conditions.count

    @property
    def first_condition(self) -> int:
        """
        The number people see for the first condition: 1 with the block 'conditions', 0 without it.
        """
        return 0 if self.conditions is None else 1

    def condition_number(self, condition: int | None) -> int | None:
        """
        The number people see for a condition of the database, which always counts from 0.
        """
        return None if condition is None else condition + self.first_condition

    def condition_code(self, condition: int | None) -> str | None:
        """
        The code of a condition in the links, or None if the study has no codes.
        """
        if condition is None or self.conditions is None or self.conditions.codes is None:
            return None
        return self.conditions.codes.get(condition)

    def within_code(self, within: int | None) -> str | None:
        """
        The code of w in the links, or None if the study has no codes.
        """
        return None if within is None or self.withinCodes is None else self.withinCodes.get(within)

    @property
    def asks_wakeup_time(self) -> bool:
        """
        True when participants are asked for their wake-up time when subscribing.
        """
        return self.surveys.uses_wakeup_time


def _with_defaults(block: str, values: object, defaults: dict, errors: list[str]) -> dict:
    """
    The settings of a block such as 'texts', with the default value for each one that is left out.
    Collects an error for every value that has another type than its default.
    """
    if values is None:
        return dict(defaults)
    if not isinstance(values, dict):
        errors.append(f"'{block}' must consist of settings such as '{next(iter(defaults))}', "
                      "indented below it.")
        return dict(defaults)
    for key, default in defaults.items():
        if key in values and type(values[key]) is not type(default):
            expected = "true or false" if isinstance(default, bool) else "a text in quotes"
            errors.append(f"'{block}.{key}' must be {expected}. Remove the line to use the default value.")
    return {**defaults, **values}


# The settings by the block they stand in; the 'surveys' block is checked by parse_surveys
_KNOWN_SETTINGS = {
    "": [*(setting.name for setting in fields(Config)), FORMER_BLOCK],
    "texts.": [setting.name for setting in fields(Texts)],
    "help.": [setting.name for setting in fields(Help)],
    "analysisExport.": [setting.name for setting in fields(AnalysisExport)],
    "problemReports.": [setting.name for setting in fields(ProblemReportSettings)],
    "conditions.": [setting.name for setting in fields(Conditions)],
    f"{FORMER_BLOCK}.": FORMER_BLOCK_KEYS,
}
_SETTINGS_OF_A_SURVEY = {*SURVEY_KEYS, *SCHEDULE_KEYS, *LINK_DELETION_KEYS, *REMINDER_KEYS, *RANDOMISATION_KEYS}


def find_unknown_settings(data: dict) -> dict[str, str | None]:
    """
    The settings of the config that do not exist, usually because of a typo. Without this check,
    a misspelled optional setting would silently have its default value.

    Unknown settings of the 'surveys' section are reported by parse_surveys.

    :return: unknown setting -> the setting that was probably meant, or None,
             e.g. {"texts.welcom": "texts.welcome"}
    """
    result: dict[str, str | None] = {}
    for where, names in _KNOWN_SETTINGS.items():
        values = data if where == "" else data.get(where.rstrip("."))
        if not isinstance(values, dict):
            continue
        for key in values:
            if key in names:
                continue
            # the right name in the wrong place, or a similar name in the same place
            suggestions = [other + key for other, others in _KNOWN_SETTINGS.items() if key in others]
            if key not in _SETTINGS_OF_A_SURVEY:  # only the indentation is wrong, not the name
                suggestions += [where + name for name in get_close_matches(str(key), names, n=1)]
            result[f"{where}{key}"] = suggestions[0] if suggestions else None
    return result
