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
from dataclasses import MISSING, InitVar, asdict, dataclass, field, fields, replace
from datetime import datetime, time, timedelta
from difflib import get_close_matches

from bot_utils.bot_enums import SurveyType
from bot_utils.conditions import Conditions, is_whole_number, parse_codes, parse_conditions
from bot_utils.config_messages import SURVEY_KINDS, ConfigProblem
from bot_utils.config_rules import (
    DATE_TIME_FORMAT,
    MAX_PARTICIPANT_NUMBER_DIGITS,
    MAX_SURVEY_DAY_IN_RANGE,
    MAX_SURVEY_NAME_LENGTH,
    RULES,
)
from bot_utils.default_texts import (
    DEFAULT_HELP_TEXTS,
    DEFAULT_LANGUAGE,
    DEFAULT_REMINDER_MESSAGES,
    DEFAULT_TEXTS,
)
from bot_utils.excluded_dates import ExcludedDates, parse_excluded_dates
from bot_utils.participant_changes import ParticipantChanges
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
from bot_utils.study_group import StudyGroupSettings, group_id_of, parse_study_group
from bot_utils.time_util import parse_date, parse_time
from bot_utils.weekdays import WORKING_DAYS, parse_weekdays


# Placeholder in the survey urls that is replaced by the participant's number. It may stand
# anywhere in the url and switches the participant numbers on; every url must contain it then.
PARTICIPANT_PLACEHOLDER = "{participant}"
# Replaced by the prompt ID, which is different for every link a participant gets (see
# bot_utils/prompts.py). It is optional in every url.
PROMPT_PLACEHOLDER = "{prompt}"
# Replaced by the name of the survey, e.g. for one common 'urlTemplate' of all surveys
SURVEY_PLACEHOLDER = "{survey}"
# Replaced by the condition's code, see Config._use_codes_in_links(). Without the block
# 'conditions', it is the number of the condition.
CONDITION_PLACEHOLDER = "{condition}"
# Replaced by the code of the result (w) and by the probability of the randomisation within the person, see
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
REMINDER_KEYS = ("enabled", "delayHours", "delayMinutes", "message")
# Older configs have these two settings in a block of their own, see Config._read_former_block
FORMER_BLOCK = "linkDeletionSettings"
FORMER_BLOCK_KEYS = ("deleteOldLinksBeforeNewLink", "deleteSubscriptionSetupMessages")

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

# Other ways to assign conditions, which only existed up to v3.0.0
REMOVED_SETTINGS = ("uniqueConditions", "participantsEnterCondition", "texts.subscribe_condition")


# A day or a range of days in 'surveyDays', e.g. "8" or "1-7" (word processors turn "-" into "–")
DAYS_PATTERN = re.compile(r"^\s*(\d+)\s*(?:[-–]\s*(\d+)\s*)?$")

class ConfigValidationException(Exception):
    """
    Exception for config validation errors.
    """
    message_list: list[ConfigProblem]
    config: Config | None        # the settings that could be read, to look for more errors

    def __init__(self, message_list: list[ConfigProblem], config: Config | None = None) -> None:
        """
        Constructor.

        :param message_list: list with error messages
        """
        self.message_list = message_list
        self.config = config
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
    'delayHours' or 'delayMinutes' after the link. "No" sends the link again.

    A survey without a 'reminder' block has no reminder. With the block, the reminder is on
    unless it says 'enabled: false'.
    """
    enabled: bool = False
    delayHours: int = 0
    delayMinutes: int = 0   # instead of delayHours
    message: str = ""

    @property
    def delay(self) -> timedelta:
        return timedelta(hours=self.delayHours, minutes=self.delayMinutes)


@dataclass
class Survey:
    """
    One start, daily or end survey of the 'surveys' section, or an alternative one, which counts as
    a daily survey.
    """
    name: str
    survey_type: SurveyType
    url: list[str]                       # one url per condition, one for all conditions, or none ('url: false')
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

    def describe(self, language: str = DEFAULT_LANGUAGE) -> str:
        """
        E.g. "daily survey 'morning'", for log messages.
        """
        return SURVEY_KINDS[language][self.section.removeprefix("surveys.")] % self.name

    def url_for(self, condition: int) -> str | None:
        """
        The url of a condition. A single url is used for every condition. None: a message without a link.
        """
        if not self.url:
            return None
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
        return max([1, *(len(survey.url) for survey in self.all())])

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
        raise ConfigValidationException([ConfigProblem("E301", "surveys")])

    errors: list[ConfigProblem] = []
    for key in data:
        if key not in SURVEY_SECTIONS and key != ALTERNATIVE_SECTION:
            errors.append(ConfigProblem("E302", ("surveys", key), section=key))

    sections: dict[str, list[Survey]] = {}
    for section, survey_type in {**SURVEY_SECTIONS, ALTERNATIVE_SECTION: SurveyType.DAILY}.items():
        entries = data.get(section)
        if entries is None:
            entries = []
        if not isinstance(entries, list):
            errors.append(ConfigProblem("E303", ("surveys", section), section=section))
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

    def __init__(self, entry: object, section: str, survey_type: SurveyType, position: int, errors: list[ConfigProblem],
                 language: str = DEFAULT_LANGUAGE, url_template: str | None = None) -> None:
        self.entry = entry
        self.section = section
        self.survey_type = survey_type
        self.is_alternative = section == ALTERNATIVE_SECTION
        self.errors = errors
        self.language = language
        self.url_template = url_template
        self.failed = False
        self.path = ("surveys", section, position - 1)
        name = entry.get("name") if isinstance(entry, dict) else None
        self.name = name if isinstance(name, str) and name else str(position)

    def error(self, code: str, where: str = "", /, **values: object) -> None:
        """
        :param where: where the error is inside of the survey, e.g. "schedule.times"
        :param values: for the text of the message
        """
        path = (*self.path, *where.split(".")) if where else self.path
        self.errors.append(ConfigProblem(code, path, survey=self.name, **values))
        self.failed = True

    def parse(self) -> Survey | None:
        entry = self.entry
        if not isinstance(entry, dict):
            self.error("E304")
            return None

        if self.is_alternative:
            return self._alternative_survey(entry)

        entry = self._known_keys(entry, SURVEY_KEYS, "")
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
                self.error("E305", key, setting=key)
        entry = self._known_keys(entry, SURVEY_KEYS, "")
        survey = Survey(
            name=self._name(entry),
            survey_type=self.survey_type,
            url=self._url(entry),
            message=self._text(entry, "message", ""),
            is_alternative=True,
        )
        return None if self.failed else survey

    # -- single settings --------------------------------------------------

    def _known_keys(self, data: dict, allowed: tuple[str, ...], where: str) -> dict:
        """
        Report unknown settings.

        :return: the settings with the names that were probably meant, so a misspelled one is not
            reported as missing, too
        """
        result = {key: value for key, value in data.items() if key in allowed}
        for key in data:
            if key in allowed:
                continue
            similar = get_close_matches(str(key), allowed, n=1)
            self.errors.append(unknown_setting(
                (*self.path, *where.split(".")[:-1], key), f"{where}{key}", similar, survey=self.name))
            self.failed = True
            if similar:
                result.setdefault(similar[0], data[key])
        return result

    def _bool(self, data: dict, key: str, where: str, default: bool = False) -> bool:
        value = data.get(key, default)
        if not isinstance(value, bool):
            self.error("E204", f"{where}{key}", setting=f"{where}{key}", default=str(default).lower())
            return default
        return value

    def _number(self, data: dict, key: str, where: str, minimum: int | None = None, default: int | None = None) -> int:
        """
        A whole number according to the rule of the setting.

        :param minimum: if it is another one than in the rule
        :param default: None if the setting is required
        """
        rule = RULES[f"{where}{key}"]
        if minimum is not None:
            rule = replace(rule, minimum=minimum)
        value = data.get(key, default)
        if not rule.accepts(value):
            self.error(rule.code, f"{where}{key}", minimum=rule.minimum)
            return rule.minimum
        return value

    def _text(self, data: dict, key: str, where: str, required: bool = True) -> str:
        value = data.get(key)
        if value is None:
            if required:
                self.error("E314", f"{where}{key}", setting=f"{where}{key}")
            return ""
        if not isinstance(value, str) or (required and not value.strip()):
            self.error("E315", f"{where}{key}", setting=f"{where}{key}")
            return ""
        return value

    def _not_used(self, data: dict, key: str, needed: str) -> None:
        if key in data:
            self.error("E345", f"schedule.{key}", setting=key, needed=needed)

    def _name(self, entry: dict) -> str:
        name = entry.get("name")
        if name is None:
            self.error("E310")
            return ""
        rule = RULES["name"]
        if not rule.accepts(name):
            self.error(rule.code, "name", maximum=MAX_SURVEY_NAME_LENGTH)
            return str(name)
        return name

    def _url(self, entry: dict) -> list[str]:
        url = entry.get("url", self.url_template)
        if url is None:
            self.error("E312")
            return []
        if url is False:   # only a message, e.g. one that is itself the intervention of a study
            randomisation = entry.get("randomisation")
            if entry.get("surveyCommand") is True:
                self.error("E317", "url", setting="surveyCommand")
            if isinstance(randomisation, dict) and randomisation.get("mode") == PARAMETER_ONLY:
                self.error("E317", "url", setting="mode: parameter_only")
            return []
        urls = [url] if isinstance(url, str) else url
        if not isinstance(urls, list) or not urls or not all(map(RULES["url"].accepts, urls)):
            self.error("E313", "url")
            return []
        return urls

    def _survey_command(self, entry: dict) -> bool:
        value = self._bool(entry, "surveyCommand", "")
        if value and self.survey_type != SurveyType.DAILY:
            self.error("E316", "surveyCommand")
        return value

    # -- randomisation ----------------------------------------------------

    def _randomisation(self, entry: dict) -> SurveyRandomisation | None:
        """
        The probabilities are read later, because they depend on the conditions of the study.
        """
        value = entry.get("randomisation")
        if value is None:
            return None
        if self.survey_type != SurveyType.DAILY:
            self.error("E320", "randomisation")
            return None
        if not isinstance(value, dict):
            self.error("E321", "randomisation")
            return None

        where = "randomisation."
        value = self._known_keys(value, RANDOMISATION_KEYS, where)
        mode = value.get("mode")
        if mode not in MODES:
            self.error("E322", "randomisation.mode")
        if "probability" not in value:
            self.error("E323", "randomisation")

        alternative = value.get("alternative")
        if mode == CHOOSE and not isinstance(alternative, str):
            self.error("E324", "randomisation.alternative")
        elif mode in MODES and mode != CHOOSE and alternative is not None:
            self.error("E325", "randomisation.alternative")
        if entry.get("surveyCommand") is True:
            self.error("E326", "surveyCommand")
        return SurveyRandomisation(mode=mode, probability=value.get("probability"), alternative=alternative)

    # -- schedule ---------------------------------------------------------

    def _schedule(self, value: object) -> SurveySchedule | None:
        if self.survey_type == SurveyType.SUBSCRIBE:
            if value is not None:
                self.error("E340", "schedule")
            return None
        if value is None:
            self.error("E341")
            return None
        if not isinstance(value, dict):
            self.error("E342", "schedule")
            return None

        where = "schedule."
        value = self._known_keys(value, SCHEDULE_KEYS, where)
        use_day = self._time_model(
            value, "useDayCalculation", if_true=("surveyDays",), if_false=("dates",), missing="E343")
        after_work_start = WORK_START_KEY in value
        use_time = None if after_work_start else self._time_model(
            value, "useTimeCalculation", if_true=WAKEUP_TIME_KEYS, if_false=("times",), missing="E344")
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
                    self.error("E346", f"schedule.{key}", setting=WORK_START_KEY, other=key)
            schedule.delayMinutesAfterWorkStart = self._work_start_delays(value[WORK_START_KEY])

        schedule.randomTimeShiftMinutes = self._number(value, "randomTimeShiftMinutes", where, default=0)
        self._weekday_filter(value, schedule)
        return schedule

    def _work_start_delays(self, value: object) -> list[int]:
        delays = value if isinstance(value, list) else [value]
        rule = RULES[f"schedule.{WORK_START_KEY}"]
        if not delays or not all(map(rule.accepts, delays)):
            self.error(rule.code, f"schedule.{WORK_START_KEY}", maximum=rule.maximum)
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
                self.error("E361", "schedule.weekdays", value=repr(err.args[0]))
                return

        schedule.countOnlyMatchingDays = self._bool(data, "countOnlyMatchingDays", "schedule.")
        if schedule.countOnlyMatchingDays and value is None:
            self.error("E362", "schedule.countOnlyMatchingDays")
        elif schedule.countOnlyMatchingDays and schedule.dates:
            self.error("E363", "schedule.countOnlyMatchingDays")
        if schedule.dates and schedule.weekdays is not None and not any(
                day.weekday() in schedule.weekdays for day in schedule.dates):
            self.error("E364", "schedule.dates")

    def _time_model(self, data: dict, switch: str, if_true: tuple[str, ...], if_false: tuple[str, ...],
                    missing: str) -> bool | None:
        """
        The value of 'useDayCalculation' or 'useTimeCalculation'. Without the switch, the settings
        that are there decide: 'surveyDays' means 'useDayCalculation: true', 'dates' means false.

        :param missing: the error if there is none of these settings
        :return: None after an error
        """
        if switch in data:
            value = self._bool(data, switch, "schedule.")
            return value if isinstance(data[switch], bool) else None

        found_true = [key for key in if_true if key in data]
        found_false = [key for key in if_false if key in data]
        if found_true and found_false:
            self.error("E346", f"schedule.{found_true[0]}", setting=found_true[0], other=found_false[0])
            return None
        if not found_true and not found_false:
            self.error(missing, "schedule")
            return None
        return bool(found_true)

    def _wakeup_delays(self, data: dict) -> list[int]:
        """
        How many minutes after the wake-up time the survey is sent, one number per survey of the day.

        'delayMinutesAfterWakeup' is one number or a list. Older configs give the first number and
        calculate the others with 'surveysPerDay' and 'delayMinutesBetweenSurveys'.
        """
        key = "delayMinutesAfterWakeup"
        rule = RULES[f"schedule.{key}"]
        delays = data.get(key)
        if isinstance(delays, list):
            for old_key in WAKEUP_TIME_KEYS[1:]:
                if old_key in data:
                    self.error("E355", f"schedule.{old_key}", setting=old_key)
            if not delays or not all(map(rule.accepts, delays)):
                self.error(rule.code, f"schedule.{key}")
                return []
            self._no_duplicates(key, delays, [str(item) for item in delays])
            return sorted(delays)

        first = self._number(data, key, "schedule.")
        per_day = self._number(data, "surveysPerDay", "schedule.", default=1)
        between = self._number(data, "delayMinutesBetweenSurveys", "schedule.", minimum=1 if per_day > 1 else 0,
                               default=None if per_day > 1 else 0)
        return [first + index * between for index in range(per_day)]

    def _list(self, data: dict, key: str, example: str) -> list:
        value = data.get(key)
        if value is None:
            self.error("E347", "schedule", setting=key, example=example)
            return []
        if not isinstance(value, list) or not value:
            self.error("E348", f"schedule.{key}", setting=key, example=example)
            return []
        return value

    def _no_duplicates(self, key: str, values: list, shown: list[str]) -> None:
        duplicates = sorted({shown[index] for index, item in enumerate(values) if values.index(item) != index})
        if duplicates:
            self.error("E349", f"schedule.{key}", setting=key, values=", ".join(duplicates))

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
                    self.error("E350", "schedule.surveyDays", value=repr(part))
                    return []
                if last > MAX_SURVEY_DAY_IN_RANGE:
                    self.error("E351", "schedule.surveyDays", value=repr(part), maximum=MAX_SURVEY_DAY_IN_RANGE)
                    return []
                days += range(first, last + 1)
        self._no_duplicates("surveyDays", days, [str(day) for day in days])
        return days

    def _date_list(self, data: dict) -> list[datetime]:
        dates: list[datetime] = []
        for value in self._list(data, "dates", '["2027-03-25"]'):
            day = parse_date(value)
            if day is None:
                self.error("E352", "schedule.dates", value=value)
                return []
            dates.append(day)
        self._no_duplicates("dates", dates, [day.strftime("%Y-%m-%d") for day in dates])
        return dates

    def _time_list(self, data: dict) -> list[time]:
        times: list[time] = []
        for value in self._list(data, "times", '["10:00", "18:30"]'):
            moment = parse_time(value)
            if moment is None:
                self.error(RULES["schedule.times"].code, "schedule.times", value=repr(value))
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
            self.error("E370", "linkDeletion")
            return deletion

        where = "linkDeletion."
        value = self._known_keys(value, LINK_DELETION_KEYS, where)
        if self.survey_type == SurveyType.SUBSCRIBE:
            if "deleteAtNewLink" in value:
                self.error("E371", "linkDeletion.deleteAtNewLink")
            deletion.deleteAtSubscriptionDeadline = self._bool(value, "deleteAtSubscriptionDeadline", where)
        else:
            if "deleteAtSubscriptionDeadline" in value:
                self.error("E372", "linkDeletion.deleteAtSubscriptionDeadline")
            deletion.deleteAtNewLink = self._bool(value, "deleteAtNewLink", where)

        # The delay alone decides. Older configs also have the switch 'deleteTimer': true needs a
        # delay, and false still means that the link is not deleted after the delay.
        switch = self._bool(value, "deleteTimer", where) if "deleteTimer" in value else None
        delay = self._number(value, "deleteDelayMinutes", where, minimum=1 if switch else 0,
                             default=None if switch else 0)
        deletion.deleteDelayMinutes = 0 if switch is False else delay
        return deletion

    def _reminder(self, value: object) -> SurveyReminder:
        reminder = SurveyReminder()
        if value is None:
            return reminder
        if not isinstance(value, dict):
            self.error("E380", "reminder")
            return reminder

        where = "reminder."
        value = self._known_keys(value, REMINDER_KEYS, where)
        reminder.enabled = self._bool(value, "enabled", where, default=True)
        key = "delayMinutes" if "delayMinutes" in value else "delayHours"
        if key == "delayMinutes" and "delayHours" in value:
            self.error("E383", "reminder.delayMinutes")
        setattr(reminder, key, self._number(value, key, where, minimum=1 if reminder.enabled else 0,
                                            default=None if reminder.enabled else 0))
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
    wakeup_time_example: str      # below the question for the wake-up time; "" leaves it out
    subscribe_working_days: str
    working_days_done: str
    working_days_missing: str
    weekday_names: str
    subscribe_work_start: str
    work_start_example: str       # below the question for the start of work; "" leaves it out
    subscribe_timezone_confirm: str
    timezone_yes: str
    timezone_no: str
    subscribe_timezone: str
    wakeup_time_changed: str
    working_days_changed: str
    work_start_changed: str
    time_zone_changed: str
    change_cancel: str
    unsubscribe: str
    unsubscribed_by_team: str     # also the answer to /subscribe after that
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
    excel: bool = False                # also one Excel file with all tables
    adminIds: list[int] = field(default_factory=list)   # Telegram IDs that may use /export; empty: no command


def parse_analysis_export(block: object, errors: list[ConfigProblem]) -> AnalysisExport:
    """
    Read the block 'analysisExport' of the config. Collects an error for every wrong value.
    """
    result = AnalysisExport()
    if block is None:
        return result
    if not isinstance(block, dict):
        errors.append(ConfigProblem("E206", "analysisExport", setting="analysisExport", example="dailyTime"))
        return result

    if "dailyTime" in block:
        result.dailyTime = parse_time(block["dailyTime"])
        if result.dailyTime is None:
            errors.append(ConfigProblem("E221", "analysisExport.dailyTime"))
    if "separator" in block:
        result.separator = block["separator"]
        if not RULES["analysisExport.separator"].accepts(result.separator):
            errors.append(ConfigProblem("E222", "analysisExport.separator"))
    if "excel" in block:
        result.excel = block["excel"]
        if not RULES["analysisExport.excel"].accepts(result.excel):
            errors.append(ConfigProblem("E204", "analysisExport.excel", setting="analysisExport.excel", default="false"))
    if "adminIds" in block:
        ids = block["adminIds"]
        if not isinstance(ids, list) or not all(map(RULES["analysisExport.adminIds"].accepts, ids)):
            errors.append(ConfigProblem("E223", "analysisExport.adminIds"))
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
    # Before any survey link is sent, delete all survey links of that participant that are
    # still shown, so only the newest link is ever visible. Start links sent together at the
    # subscription all stay. Each survey also has its own 'linkDeletion' settings.
    deleteOldLinksBeforeNewLink: bool | None = None       # None: false
    # Delete the subscription questions (wake-up time, working days, time zone) and the answers
    # once the subscription is complete.
    deleteSubscriptionSetupMessages: bool | None = None   # None: false
    # Without the switch, the placeholder '{participant}' in the urls decides. Older configs have it.
    useParticipantNumbers: bool | None = None
    # None: 5 for random numbers, no leading zeros (0) for consecutive ones
    participantNumberDigits: int | None = None
    maxSendDelayMinutes: int = DEFAULT_MAX_SEND_DELAY_MINUTES
    excludedDates: ExcludedDates | dict | None = None     # dates without daily surveys, e.g. public holidays
    urlTemplate: str | None = None                        # url of all surveys without their own 'url'
    conditions: Conditions | dict | None = None
    participantNumberStart: int | None = None             # consecutive numbers from this one; None: random numbers
    participantNumberPrefix: str = ""                     # in front of every participant number, e.g. "P"
    maxParticipants: int | None = None                    # None: no limit
    # Codes for w ({within}) in the links: value (0 or 1) -> code; a missing one is generated like
    # those of the conditions. None once the config is read: no link contains {within}.
    withinCodes: dict | list | str | None = None
    randomisationSeed: int | None = None                  # for tests: always the same random draws
    analysisExport: AnalysisExport | dict | None = None
    problemReports: ProblemReportSettings | dict | bool | None = None   # None: participants cannot report problems
    participantChanges: ParticipantChanges | dict | None = None   # commands to change the own times, all off by default
    studyGroup: StudyGroupSettings | dict | bool | None = None    # None: the bot tells the study team nothing
    linkDeletionSettings: InitVar[dict | None] = None     # older configs, see _read_former_block

    def __post_init__(self, linkDeletionSettings: dict | None) -> None:
        """
        Convert the values of the config file and fill in the default values.

        :raises ConfigValidationException: with every problem found
        """
        errors: list[ConfigProblem] = []
        for name in ("subscription_start_date", "subscription_deadline"):
            value = getattr(self, name)
            if not RULES[name].accepts(value):
                errors.append(ConfigProblem(RULES[name].code, name, setting=name))
            elif isinstance(value, str):
                setattr(self, name, datetime.strptime(value, DATE_TIME_FORMAT))

        language = self.language
        if not RULES["language"].accepts(language):
            errors.append(ConfigProblem("E210", "language"))
            language = self.language = DEFAULT_LANGUAGE

        self._read_former_block(linkDeletionSettings, errors)

        if not isinstance(self.texts, Texts):
            self.texts = Texts(**_with_defaults("texts", self.texts, DEFAULT_TEXTS[language], errors))

        if not isinstance(self.help, Help):
            defaults = {"helpEnabled": True, **DEFAULT_HELP_TEXTS[language]}
            self.help = Help(**_with_defaults("help", self.help, defaults, errors))

        if not isinstance(self.analysisExport, AnalysisExport):
            self.analysisExport = parse_analysis_export(self.analysisExport, errors)

        if not isinstance(self.problemReports, ProblemReportSettings):
            self.problemReports = parse_problem_reports(self.problemReports, errors, group_id_of(self.studyGroup))

        if not isinstance(self.excludedDates, ExcludedDates):
            self.excludedDates = parse_excluded_dates(self.excludedDates, errors)

        if not isinstance(self.participantChanges, ParticipantChanges):
            self.participantChanges = ParticipantChanges(**_with_defaults(
                "participantChanges", self.participantChanges, asdict(ParticipantChanges()), errors))

        if not isinstance(self.studyGroup, StudyGroupSettings):
            self.studyGroup = parse_study_group(self.studyGroup, errors)
        if self.studyGroup is not None and self.studyGroup.groupId is None:
            self.studyGroup.groupId = self.problemReports.groupId if self.problemReports else None
            if self.studyGroup.groupId is None and not any(
                    problem.code in ("E225", "E227") for problem in errors):
                errors.append(ConfigProblem("E408", "studyGroup"))

        if not isinstance(self.conditions, Conditions):
            self.conditions = parse_conditions(self.conditions, errors)

        if self.withinCodes is not None:
            self.withinCodes = parse_codes(self.withinCodes, "withinCodes", WITHIN_VALUES, errors)

        url_template = self.urlTemplate
        if url_template is not None and not RULES["urlTemplate"].accepts(url_template):
            errors.append(ConfigProblem("E216", "urlTemplate"))
            url_template = "-"  # reported here, not again for every survey

        if not isinstance(self.surveys, Surveys):
            try:
                self.surveys = parse_surveys(self.surveys, language, url_template)
            except ConfigValidationException as err:
                errors.extend(err.message_list)

        if not errors:
            self._read_probabilities(errors)
        if errors:
            if self.useParticipantNumbers is None:
                self.useParticipantNumbers = False   # not known without the surveys
            raise ConfigValidationException(errors, self)

        if self.participantNumberDigits is None:
            self.participantNumberDigits = (
                DEFAULT_PARTICIPANT_NUMBER_DIGITS if self.participantNumberStart is None else 0)

        if self.useParticipantNumbers is None:
            self.useParticipantNumbers = any(PARTICIPANT_PLACEHOLDER in url for url in self.surveys.urls)

        self._use_codes_in_links()

    def _use_codes_in_links(self) -> None:
        """
        Participants can read their links, so the links contain a code instead of the condition and
        of w. Codes that are not in the config are generated at the start, see link_codes.py.
        """
        urls = self.surveys.urls
        if (self.conditions is not None and self.conditions.codes is None
                and any(CONDITION_PLACEHOLDER in url for url in urls)):
            self.conditions.codes = dict.fromkeys(range(self.conditions.count))
        if self.withinCodes is None and any(WITHIN_PLACEHOLDER in url for url in urls):
            self.withinCodes = dict.fromkeys(WITHIN_VALUES.values())

    def _read_probabilities(self, errors: list[ConfigProblem]) -> None:
        numbers = [self.condition_number(condition) for condition in range(self.condition_count)]
        for survey in self.surveys.randomised():
            survey.randomisation.probabilities, code, values = read_probabilities(
                survey.randomisation.probability, numbers)
            if code:
                errors.append(survey_problem(code, self.surveys, survey, "randomisation.probability", **values))

    def _read_former_block(self, block: object, errors: list[ConfigProblem]) -> None:
        """
        Older configs have two of the settings in the block 'linkDeletionSettings'. They are read
        from there, unless the config also has them outside of the block.
        """
        values = _with_defaults(FORMER_BLOCK, block, dict.fromkeys(FORMER_BLOCK_KEYS, False), errors)
        for name in FORMER_BLOCK_KEYS:
            if getattr(self, name) is None:
                setattr(self, name, values[name])
            elif isinstance(block, dict) and name in block:
                errors.append(ConfigProblem("E208", (FORMER_BLOCK, name), setting=name, block=FORMER_BLOCK))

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
        The code of a condition in the links, or None if no link needs one.
        """
        if condition is None or self.conditions is None or self.conditions.codes is None:
            return None
        return self.conditions.codes.get(condition)

    def within_code(self, within: int | None) -> str | None:
        """
        The code of w in the links, or None if no link needs one.
        """
        return None if within is None or self.withinCodes is None else self.withinCodes.get(within)

    @property
    def asks_wakeup_time(self) -> bool:
        """
        True when participants are asked for their wake-up time when subscribing.
        """
        return self.surveys.uses_wakeup_time

    @property
    def can_change_wakeup_time(self) -> bool:
        return self.participantChanges.wakeupTime and self.asks_wakeup_time

    @property
    def can_change_working_days(self) -> bool:
        return self.participantChanges.workingDays and self.surveys.uses_working_days

    @property
    def can_change_work_start(self) -> bool:
        return self.participantChanges.workStart and self.surveys.uses_work_start


def survey_path(surveys: Surveys, survey: Survey, setting: str = "") -> tuple[str | int, ...]:
    """
    Where a setting of a survey is in the config, e.g. ("surveys", "daily", 0, "schedule", "times").
    """
    section = survey.section.removeprefix("surveys.")
    position = next(index for index, other in enumerate(getattr(surveys, section)) if other is survey)
    return ("surveys", section, position, *(setting.split(".") if setting else ()))


def survey_problem(code: str, surveys: Surveys, survey: Survey, where: str = "", /,
                   **values: object) -> ConfigProblem:
    """
    An error or a warning about a survey that was already read.

    :param where: where it is inside of the survey, e.g. "schedule.times"
    :param values: for the text of the message
    """
    return ConfigProblem(code, survey_path(surveys, survey, where), survey=survey.name, **values)


def unknown_setting(path: tuple[str | int, ...], shown: str, suggestions: list[str],
                    survey: str | None = None) -> ConfigProblem:
    """
    The error for a setting that does not exist, with the setting that was probably meant.
    """
    if suggestions:
        return ConfigProblem("E201", path, survey=survey, setting=shown, suggestion=suggestions[0])
    return ConfigProblem("E202", path, survey=survey, setting=shown)


def _with_defaults(block: str, values: object, defaults: dict, errors: list[ConfigProblem]) -> dict:
    """
    The settings of a block such as 'texts', with the default value for each one that is left out.
    Collects an error for every value that has another type than its default.
    """
    if values is None:
        return dict(defaults)
    if not isinstance(values, dict):
        errors.append(ConfigProblem("E206", block, setting=block, example=next(iter(defaults))))
        return dict(defaults)
    result = {**defaults, **values}
    for key, default in defaults.items():
        if type(result[key]) is not type(default):
            errors.append(ConfigProblem("E204" if isinstance(default, bool) else "E205", (block, key),
                                        setting=f"{block}.{key}", default=str(default).lower()))
            result[key] = default
    return result


# The settings by the block they stand in; the 'surveys' block is checked by parse_surveys
KNOWN_SETTINGS = {
    "": [*(setting.name for setting in fields(Config)), FORMER_BLOCK],
    "texts.": [setting.name for setting in fields(Texts)],
    "help.": [setting.name for setting in fields(Help)],
    "analysisExport.": [setting.name for setting in fields(AnalysisExport)],
    "excludedDates.": [setting.name for setting in fields(ExcludedDates)],
    "problemReports.": [setting.name for setting in fields(ProblemReportSettings)],
    "participantChanges.": [setting.name for setting in fields(ParticipantChanges)],
    "studyGroup.": [setting.name for setting in fields(StudyGroupSettings)],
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
    for where, names in KNOWN_SETTINGS.items():
        values = data if where == "" else data.get(where.rstrip("."))
        if not isinstance(values, dict):
            continue
        for key in values:
            if key in names:
                continue
            if f"{where}{key}" in REMOVED_SETTINGS:  # not a typo, see E209
                result[f"{where}{key}"] = None
                continue
            # the right name in the wrong place, or a similar name in the same place
            suggestions = [other + key for other, others in KNOWN_SETTINGS.items() if key in others]
            if key not in _SETTINGS_OF_A_SURVEY:  # only the indentation is wrong, not the name
                suggestions += [where + name for name in get_close_matches(str(key), names, n=1)]
            result[f"{where}{key}"] = suggestions[0] if suggestions else None
    return result


def without_unknown_settings(data: dict, unknown: dict[str, str | None]) -> dict:
    """
    The config as it was probably meant, to look for more errors in it: with the right names
    instead of misspelled ones, and without other unknown settings.
    """
    data = {key: dict(value) if isinstance(value, dict) else value for key, value in data.items()}
    blocks = {where: data if where == "" else data.get(where.rstrip(".")) for where in KNOWN_SETTINGS}
    for where, block in blocks.items():
        if not isinstance(block, dict):
            continue
        for key in [key for key in block if f"{where}{key}" in unknown]:
            value, suggestion = block.pop(key), unknown[f"{where}{key}"] or ""
            name = suggestion.removeprefix(where)
            if suggestion.startswith(where) and name and "." not in name and name not in block:
                block[name] = value
    return data


def find_missing_settings(data: dict) -> list[str]:
    """
    The settings without a default value that the config does not contain.
    """
    return [setting.name for setting in fields(Config)
            if setting.default is MISSING and setting.default_factory is MISSING and setting.name not in data]
