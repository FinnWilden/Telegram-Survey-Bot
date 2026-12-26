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

from dataclasses import replace
from datetime import datetime

from bot_utils.config import (
    CONDITION_PLACEHOLDER,
    PARTICIPANT_PLACEHOLDER,
    PROBABILITY_PLACEHOLDER,
    SURVEY_PLACEHOLDER,
    WITHIN_PLACEHOLDER,
    Config,
    ConfigValidationException,
    find_misspelled_placeholder,
    survey_path,
    survey_problem,
)
from bot_utils.config_messages import ConfigProblem
from bot_utils.config_rules import RULES
from bot_utils.randomisation import CHOOSE, PARAMETER_ONLY
from bot_utils.schedule_check import largest_safe_shift, shift_leaves_day, shift_overtakes
from bot_utils.weekdays import split_weekday_names

__all__ = ["ConfigValidationException", "ConfigValidator"]

# Optional features of the whole study, all off by default
SWITCHES = (
    "useTimeZoneCalculation",
    "participantsEnterCondition",
    "uniqueConditions",
    "useParticipantNumbers",
    "deleteOldLinksBeforeNewLink",
    "deleteSubscriptionSetupMessages",
)


class ConfigValidator:
    """
    Util class for config validation.

    The settings of each single survey are checked while reading the 'surveys' section
    (see bot_utils.config.parse_surveys); this class checks what depends on several
    settings or several surveys.
    """

    @staticmethod
    def validate_config(config: Config) -> None:
        """
        Validates a config instance.

        :raises ConfigValidationException: When config is not valid
        :param config: the config instance
        :return: None
        """
        error_list = ConfigValidator.find_errors(config)
        if error_list:
            raise ConfigValidationException(error_list)

    @staticmethod
    def find_errors(config: Config) -> list[ConfigProblem]:
        """
        :return: every error, in the order of the checks
        """
        error_list: list[ConfigProblem] = []
        error_list.extend(ConfigValidator.validate_general_settings(config))
        error_list.extend(ConfigValidator.validate_surveys(config))
        error_list.extend(ConfigValidator.validate_urls(config))
        error_list.extend(ConfigValidator.validate_url_template(config))
        error_list.extend(ConfigValidator.validate_randomisation(config))
        error_list.extend(ConfigValidator.validate_schedules(config))
        error_list.extend(ConfigValidator.validate_participant_numbers(config))
        return error_list

    @staticmethod
    def validate_general_settings(config: Config) -> list[ConfigProblem]:
        """
        Validates the switches, the subscription period, the condition settings and the maximum send delay.

        :param config: The config instance
        :return: The list of error messages. Empty when there are no errors
        """
        error_list: list[ConfigProblem] = [
            ConfigProblem("E204", name, setting=name, default="false")
            for name in SWITCHES if not isinstance(getattr(config, name), bool)
        ]
        start, deadline = config.subscription_start_date, config.subscription_deadline
        if isinstance(start, datetime) and isinstance(deadline, datetime) and start > deadline:
            error_list.append(ConfigProblem("E401", "subscription_deadline"))
        if config.uniqueConditions and config.participantsEnterCondition:
            error_list.append(ConfigProblem("E402", "participantsEnterCondition"))
        for name in ("uniqueConditions", "participantsEnterCondition"):
            if config.conditions is not None and getattr(config, name) is True:
                error_list.append(ConfigProblem("E403", name, setting=name))
        if config.problemReports is not None and not config.help.helpEnabled:
            error_list.append(ConfigProblem("E404", "problemReports"))
        for name in ("maxParticipants", "maxSendDelayMinutes", "participantNumberStart", "participantNumberPrefix",
                     "randomisationSeed"):
            value = getattr(config, name)
            optional = getattr(Config, name) is None
            if not (optional and value is None) and not RULES[name].accepts(value):
                error_list.append(ConfigProblem(RULES[name].code, name))
        return error_list

    @staticmethod
    def validate_surveys(config: Config) -> list[ConfigProblem]:
        """
        Validates what concerns several surveys: names, required surveys and /survey.

        :param config: The config instance
        :return: The list of error messages. Empty when there are no errors
        """
        error_list: list[ConfigProblem] = []
        surveys = config.surveys

        if not surveys.start:
            error_list.append(ConfigProblem("E411", "surveys.start"))
        if not surveys.scheduled():
            error_list.append(ConfigProblem("E412", "surveys"))

        seen: dict[str, str] = {}
        for survey in surveys.all():
            if survey.name in seen:
                error_list.append(ConfigProblem(
                    "E413", survey_path(surveys, survey, "name"), name=survey.name, first=seen[survey.name],
                    second=survey.section))
            seen.setdefault(survey.name, survey.section)

        command_surveys = [survey.name for survey in surveys.daily if survey.surveyCommand]
        if len(command_surveys) > 1:
            error_list.append(ConfigProblem("E414", "surveys.daily", names=", ".join(command_surveys)))
        return error_list

    @staticmethod
    def validate_urls(config: Config) -> list[ConfigProblem]:
        """
        Validates that all surveys have the same number of conditions, and that there are several
        conditions when a setting needs them. With a single one, 'uniqueConditions' would let only
        one participant subscribe, and 'participantsEnterCondition' would only accept the answer 0.

        :param config: The config instance
        :return: The list of error messages. Empty when there are no errors
        """
        if config.conditions is not None:
            count = config.conditions.count
            return [
                ConfigProblem("E421", survey_path(config.surveys, survey, "url"), name=survey.name, given=len(survey.url),
                              count=count)
                for survey in config.surveys.all() if len(survey.url) not in (1, count)
            ]

        counts = {len(survey.url) for survey in config.surveys.all()} - {1}
        if config.surveys.all() and not counts:
            return [
                ConfigProblem("E422", name, setting=name)
                for name in ("uniqueConditions", "participantsEnterCondition") if getattr(config, name) is True
            ]
        if len(counts) <= 1:
            return []
        details = ", ".join(
            f"'{survey.name}': {len(survey.url)}" for survey in config.surveys.all() if len(survey.url) > 1
        )
        return [ConfigProblem("E423", "surveys", details=details)]

    @staticmethod
    def validate_url_template(config: Config) -> list[ConfigProblem]:
        """
        Validates that the links of different surveys differ, and that '{condition}' has a meaning.

        :param config: The config instance
        :return: The list of error messages. Empty when there are no errors
        """
        error_list: list[ConfigProblem] = []
        template = config.urlTemplate
        if template is not None and SURVEY_PLACEHOLDER not in template:
            names = [survey.name for survey in config.surveys.all() if survey.url == [template]]
            if len(names) > 1:
                error_list.append(ConfigProblem("E424", "urlTemplate", names=", ".join(names)))
        if config.condition_count == 1 and any(CONDITION_PLACEHOLDER in url for url in config.surveys.urls):
            error_list.append(ConfigProblem("E425", _path_of_url(config, CONDITION_PLACEHOLDER)))
        return error_list

    @staticmethod
    def validate_randomisation(config: Config) -> list[ConfigProblem]:
        """
        Validates the randomisation within the person: the alternative surveys and the placeholders
        for its result.

        :param config: The config instance
        :return: The list of error messages. Empty when there are no errors
        """
        error_list: list[ConfigProblem] = []
        surveys = config.surveys
        randomised = surveys.randomised()
        names = [survey.name for survey in surveys.alternative]
        used = {survey.randomisation.alternative for survey in randomised}

        for survey in randomised:
            alternative = survey.randomisation.alternative
            if survey.randomisation.mode == CHOOSE and alternative not in names:
                error_list.append(ConfigProblem(
                    "E431", survey_path(config.surveys, survey, "randomisation.alternative"), name=survey.name,
                    alternative=alternative))
        error_list.extend(
            ConfigProblem("E432", survey_path(config.surveys, survey), name=survey.name)
            for survey in surveys.alternative if survey.name not in used
        )

        for survey in randomised:
            if survey.randomisation.mode == PARAMETER_ONLY:
                error_list.extend(
                    ConfigProblem("E433", survey_path(config.surveys, survey, "url"), name=survey.name, url=url)
                    for url in survey.url if WITHIN_PLACEHOLDER not in url
                )
        with_draw = [*randomised, *surveys.alternative]
        for survey in surveys.all():
            for placeholder in (WITHIN_PLACEHOLDER, PROBABILITY_PLACEHOLDER):
                # the template can be shared with randomised surveys; it is empty in the other links
                shared = survey.url == [config.urlTemplate] and with_draw
                if survey not in with_draw and not shared and any(placeholder in url for url in survey.url):
                    error_list.append(ConfigProblem(
                        "E434", survey_path(config.surveys, survey, "url"), name=survey.name, placeholder=placeholder))
        return error_list

    @staticmethod
    def validate_schedules(config: Config) -> list[ConfigProblem]:
        """
        Validates that the random time shift keeps the dates of a survey in order and on their day.
        Only for schedules with weekdays or the start of work: in older configs, larger shifts have
        always been possible (only a warning, see config_warnings.py).

        :param config: The config instance
        :return: The list of error messages. Empty when there are no errors
        """
        error_list: list[ConfigProblem] = []
        for survey in config.surveys.scheduled():
            schedule = survey.schedule
            if not schedule.filters_days and not schedule.uses_work_start:
                continue
            shift = schedule.randomTimeShiftMinutes
            setting = "schedule.randomTimeShiftMinutes"
            gap = shift_overtakes(schedule)
            if gap is not None:
                error_list.append(survey_problem(
                    "E441", config.surveys, survey, setting, shift=shift, gap=gap, maximum=largest_safe_shift(gap)))
            problem = shift_leaves_day(schedule)
            if problem:
                code, values = problem
                error_list.append(survey_problem(code, config.surveys, survey, setting, shift=shift, **values))

        if config.surveys.uses_working_days and len(split_weekday_names(config.texts.weekday_names)) != 7:
            error_list.append(ConfigProblem("E218", "texts.weekday_names"))
        return error_list

    @staticmethod
    def validate_participant_numbers(config: Config) -> list[ConfigProblem]:
        """
        Validates the participant number settings and the urls the numbers are inserted into.

        One url with the placeholder switches the numbers on, so a forgotten or misspelled
        placeholder in another url is reported: its answers could not be matched to a participant.

        :param config: The config instance
        :return: The list of error messages. Empty when there are no errors
        """
        error_list: list[ConfigProblem] = []
        urls = list(dict.fromkeys(config.surveys.urls))  # surveys can share one, e.g. 'urlTemplate'

        for url in urls:
            misspelled = find_misspelled_placeholder(url)
            if misspelled:
                written, meant = misspelled
                error_list.append(ConfigProblem(
                    "E451", _path_of_url(config, url), url=url, written=written, placeholder=meant))

        if not config.useParticipantNumbers:
            if any(PARTICIPANT_PLACEHOLDER in url for url in urls):
                error_list.append(ConfigProblem("E452", "useParticipantNumbers"))
            return error_list

        rule = RULES["participantNumberDigits"]
        if config.participantNumberStart is not None:   # 0: no leading zeros
            rule = replace(rule, minimum=0)
        if not rule.accepts(config.participantNumberDigits):
            error_list.append(ConfigProblem(rule.code, "participantNumberDigits", maximum=rule.maximum))

        code = "E453" if any(PARTICIPANT_PLACEHOLDER in url for url in urls) else "E454"
        error_list.extend(
            ConfigProblem(code, _path_of_url(config, url), url=url)
            for url in urls if PARTICIPANT_PLACEHOLDER not in url and not find_misspelled_placeholder(url)
        )

        return error_list


def _path_of_url(config: Config, text: str) -> tuple[str | int, ...]:
    """
    Where the first url with this text is in the config.
    """
    if config.urlTemplate is not None and text in config.urlTemplate:
        return ("urlTemplate",)
    survey = next(survey for survey in config.surveys.all() if any(text in url for url in survey.url))
    return survey_path(config.surveys, survey, "url")
