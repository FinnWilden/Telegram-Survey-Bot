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

from bot_utils.conditions import is_whole_number
from bot_utils.config import (
    CONDITION_PLACEHOLDER,
    MAX_PARTICIPANT_NUMBER_DIGITS,
    MAX_PARTICIPANT_NUMBER_START,
    PARTICIPANT_NUMBER_PREFIX,
    PARTICIPANT_PLACEHOLDER,
    PROBABILITY_PLACEHOLDER,
    PROMPT_PLACEHOLDER,
    SURVEY_PLACEHOLDER,
    WITHIN_PLACEHOLDER,
    Config,
    ConfigValidationException,
    find_misspelled_placeholder,
)
from bot_utils.randomisation import CHOOSE, PARAMETER_ONLY
from bot_utils.schedule_check import largest_safe_shift, shift_leaves_day, shift_overtakes
from bot_utils.weekdays import split_weekday_names

PLACEHOLDER_MEANING = {
    PARTICIPANT_PLACEHOLDER: "the participant's number",
    PROMPT_PLACEHOLDER: "the prompt ID, which is different for every link",
    SURVEY_PLACEHOLDER: "the name of the survey",
    CONDITION_PLACEHOLDER: "the participant's condition",
    WITHIN_PLACEHOLDER: "the result of the randomisation within the person",
    PROBABILITY_PLACEHOLDER: "the probability of the randomisation within the person",
}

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
        error_list: list[str] = []
        error_list.extend(ConfigValidator.validate_general_settings(config))
        error_list.extend(ConfigValidator.validate_surveys(config))
        error_list.extend(ConfigValidator.validate_urls(config))
        error_list.extend(ConfigValidator.validate_url_template(config))
        error_list.extend(ConfigValidator.validate_randomisation(config))
        error_list.extend(ConfigValidator.validate_schedules(config))
        error_list.extend(ConfigValidator.validate_participant_numbers(config))
        if error_list:
            raise ConfigValidationException(error_list)

    @staticmethod
    def validate_general_settings(config: Config) -> list[str]:
        """
        Validates the switches, the subscription period, the condition settings and the maximum send delay.

        :param config: The config instance
        :return: The list of error messages. Empty when there are no errors
        """
        error_list: list[str] = [
            f"'{name}' must be true or false. Remove the line to use the default value (false)."
            for name in SWITCHES if not isinstance(getattr(config, name), bool)
        ]
        if config.subscription_start_date > config.subscription_deadline:
            error_list.append("subscription start date is after subscription deadline")
        if config.uniqueConditions and config.participantsEnterCondition:
            error_list.append("You cannot use 'uniqueConditions' and 'participantsEnterCondition' at the same time.")
        for name in ("uniqueConditions", "participantsEnterCondition"):
            if config.conditions is not None and getattr(config, name) is True:
                error_list.append(f"'conditions' and '{name}' cannot be used together. With 'conditions', the bot "
                                  "assigns the conditions; remove one of the two settings.")
        if config.maxParticipants is not None and not is_whole_number(config.maxParticipants, 1):
            error_list.append("'maxParticipants' must be a whole number of at least 1. After this many participants, "
                              "nobody else can subscribe. Remove the line if there is no limit.")
        if config.problemReports is not None and not config.help.helpEnabled:
            error_list.append("'problemReports' needs the command /help, which shows the button for reporting a "
                              "problem. Remove 'help.helpEnabled: false' or 'problemReports'.")
        delay = config.maxSendDelayMinutes
        if not isinstance(delay, int) or isinstance(delay, bool) or delay < 1:
            error_list.append(
                "'maxSendDelayMinutes' must be a whole number of at least 1. It says how many minutes late a "
                "survey link may still be sent, e.g. after an internet outage."
            )
        return error_list

    @staticmethod
    def validate_surveys(config: Config) -> list[str]:
        """
        Validates what concerns several surveys: names, required surveys and /survey.

        :param config: The config instance
        :return: The list of error messages. Empty when there are no errors
        """
        error_list: list[str] = []
        surveys = config.surveys

        if not surveys.start:
            error_list.append("'surveys.start' needs at least one survey. Its link is sent right after subscribing.")
        if not surveys.scheduled():
            error_list.append("'surveys' needs at least one daily or end survey in 'surveys.daily' or 'surveys.end'.")

        seen: dict[str, str] = {}
        for survey in surveys.all():
            if survey.name in seen:
                error_list.append(
                    f"The survey name '{survey.name}' is used twice (in '{seen[survey.name]}' and '{survey.section}'). "
                    "Every survey needs its own name."
                )
            seen.setdefault(survey.name, survey.section)

        command_surveys = [survey.name for survey in surveys.daily if survey.surveyCommand]
        if len(command_surveys) > 1:
            error_list.append(
                "'surveyCommand: true' is set for several daily surveys (" + ", ".join(command_surveys)
                + "). /survey can only send the link of one survey."
            )
        return error_list

    @staticmethod
    def validate_urls(config: Config) -> list[str]:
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
                f"Survey '{survey.name}' has {len(survey.url)} urls, but 'conditions.count' is {count}. Give it one "
                f"url for all conditions or a list with {count} urls, one per condition."
                for survey in config.surveys.all() if len(survey.url) not in (1, count)
            ]

        counts = {len(survey.url) for survey in config.surveys.all()} - {1}
        if config.surveys.all() and not counts:
            return [
                f"'{name}: true' needs several conditions, but every survey has only one url. Give at least one "
                "survey a list with one url per condition, or remove the setting."
                for name in ("uniqueConditions", "participantsEnterCondition") if getattr(config, name) is True
            ]
        if len(counts) <= 1:
            return []
        details = ", ".join(
            f"'{survey.name}': {len(survey.url)}" for survey in config.surveys.all() if len(survey.url) > 1
        )
        return [
            "The surveys have different numbers of urls (" + details + "). Give every survey either one url "
            "for all conditions or one url per condition, the same number in every survey."
        ]

    @staticmethod
    def validate_url_template(config: Config) -> list[str]:
        """
        Validates that the links of different surveys differ, and that '{condition}' has a meaning.

        :param config: The config instance
        :return: The list of error messages. Empty when there are no errors
        """
        error_list: list[str] = []
        template = config.urlTemplate
        if template is not None and SURVEY_PLACEHOLDER not in template:
            names = [survey.name for survey in config.surveys.all() if survey.url == [template]]
            if len(names) > 1:
                error_list.append(
                    f"'urlTemplate' must contain '{SURVEY_PLACEHOLDER}', because it is used for several surveys ("
                    + ", ".join(names) + "), which would all have the same link. The bot replaces it with the name "
                    "of the survey."
                )
        if config.condition_count == 1 and any(CONDITION_PLACEHOLDER in url for url in config.surveys.urls):
            error_list.append(
                f"A url contains '{CONDITION_PLACEHOLDER}', but the study has only one condition. Remove it, or add "
                "the block 'conditions' with the number of conditions, e.g. conditions: {count: 2}."
            )
        return error_list

    @staticmethod
    def validate_randomisation(config: Config) -> list[str]:
        """
        Validates the randomisation within the person: the alternative surveys and the placeholders
        for its result.

        :param config: The config instance
        :return: The list of error messages. Empty when there are no errors
        """
        error_list: list[str] = []
        surveys = config.surveys
        randomised = surveys.randomised()
        names = [survey.name for survey in surveys.alternative]
        used = {survey.randomisation.alternative for survey in randomised}

        for survey in randomised:
            alternative = survey.randomisation.alternative
            if survey.randomisation.mode == CHOOSE and alternative not in names:
                error_list.append(
                    f"Survey '{survey.name}': there is no survey '{alternative}' in 'surveys.alternative'. Add it "
                    "there with 'name', 'url' and 'message'. It is sent if w = 0."
                )
        error_list.extend(
            f"The survey '{name}' in 'surveys.alternative' is never sent. Write its name into "
            "'randomisation.alternative' of a daily survey, or remove it."
            for name in names if name not in used
        )

        for survey in randomised:
            if survey.randomisation.mode == PARAMETER_ONLY:
                error_list.extend(
                    f"Url '{url}' of survey '{survey.name}' must contain '{WITHIN_PLACEHOLDER}', because with mode: "
                    f"\"{PARAMETER_ONLY}\" the survey tool only learns the result of the randomisation from the link."
                    for url in survey.url if WITHIN_PLACEHOLDER not in url
                )
        with_draw = [*randomised, *surveys.alternative]
        for survey in surveys.all():
            for placeholder in (WITHIN_PLACEHOLDER, PROBABILITY_PLACEHOLDER):
                # the template can be shared with randomised surveys; it is empty in the other links
                shared = survey.url == [config.urlTemplate] and with_draw
                if survey not in with_draw and not shared and any(placeholder in url for url in survey.url):
                    error_list.append(
                        f"The url of survey '{survey.name}' contains '{placeholder}', but the survey has no "
                        "'randomisation'. Remove the placeholder, or add the block 'randomisation' to the survey."
                    )

        seed = config.randomisationSeed
        if seed is not None and (not isinstance(seed, int) or isinstance(seed, bool)):
            error_list.append("'randomisationSeed' must be a whole number. It is only meant for tests: with a seed, "
                              "the random draws can be predicted. Remove the line for a real study.")
        return error_list

    @staticmethod
    def validate_schedules(config: Config) -> list[str]:
        """
        Validates that the random time shift keeps the dates of a survey in order and on their day.
        Only for schedules with weekdays or the start of work: in older configs, larger shifts have
        always been possible (the bot warns at the start, see warn_about_schedules in bot.py).

        :param config: The config instance
        :return: The list of error messages. Empty when there are no errors
        """
        error_list: list[str] = []
        for survey in config.surveys.scheduled():
            schedule = survey.schedule
            if not schedule.filters_days and not schedule.uses_work_start:
                continue
            where = (f"Survey '{survey.name}' in '{survey.section}': 'schedule.randomTimeShiftMinutes' is "
                     f"{schedule.randomTimeShiftMinutes}, but ")
            gap = shift_overtakes(schedule)
            if gap is not None:
                error_list.append(f"{where}two dates of this survey are only {gap} minutes apart, so the later one "
                                  f"could be sent first. Use at most {largest_safe_shift(gap)}.")
            problem = shift_leaves_day(schedule)
            if problem:
                error_list.append(f"{where}{problem}. Use a smaller shift or other times.")

        if config.surveys.uses_working_days and len(split_weekday_names(config.texts.weekday_names)) != 7:
            error_list.append("'texts.weekday_names' must contain the names of all 7 days from Monday to Sunday, "
                              "separated by commas, e.g. \"Mon, Tue, Wed, Thu, Fri, Sat, Sun\".")
        return error_list

    @staticmethod
    def validate_participant_numbers(config: Config) -> list[str]:
        """
        Validates the participant number settings and the urls the numbers are inserted into.

        One url with the placeholder switches the numbers on, so a forgotten or misspelled
        placeholder in another url is reported: its answers could not be matched to a participant.

        :param config: The config instance
        :return: The list of error messages. Empty when there are no errors
        """
        error_list: list[str] = []
        urls = list(dict.fromkeys(config.surveys.urls))  # surveys can share one, e.g. 'urlTemplate'

        start = config.participantNumberStart
        if start is not None and not is_whole_number(start, 1, MAX_PARTICIPANT_NUMBER_START):
            error_list.append(
                "'participantNumberStart' must be a whole number of at least 1. Participants then get consecutive "
                "numbers from this one on. Remove the line for random numbers."
            )
        prefix = config.participantNumberPrefix
        if prefix != "" and (not isinstance(prefix, str) or not PARTICIPANT_NUMBER_PREFIX.match(prefix)):
            error_list.append(
                "'participantNumberPrefix' must be a text in quotes with at most 10 characters and may only contain "
                "letters (a-z, A-Z), digits, '-' and '_', e.g. \"P\"."
            )

        for url in urls:
            misspelled = find_misspelled_placeholder(url)
            if misspelled:
                written, meant = misspelled
                error_list.append(
                    f"Url '{url}' contains '{written}'. Write '{meant}' exactly like this to "
                    f"insert {PLACEHOLDER_MEANING[meant]}."
                )

        if not config.useParticipantNumbers:
            if any(PARTICIPANT_PLACEHOLDER in url for url in urls):
                error_list.append(
                    f"A url contains the placeholder '{PARTICIPANT_PLACEHOLDER}', but 'useParticipantNumbers' is "
                    "false. Remove 'useParticipantNumbers' to use participant numbers, or remove the placeholder."
                )
            return error_list

        digits = config.participantNumberDigits
        if not is_whole_number(digits, 1 if start is None else 0, MAX_PARTICIPANT_NUMBER_DIGITS):
            error_list.append(
                "'participantNumberDigits' must be a whole number from 1 to "
                + str(MAX_PARTICIPANT_NUMBER_DIGITS)
            )

        some_url_has_it = any(PARTICIPANT_PLACEHOLDER in url for url in urls)
        reason = "another url contains it" if some_url_has_it else "'useParticipantNumbers' is true"
        error_list.extend(
            f"Url '{url}' must contain '{PARTICIPANT_PLACEHOLDER}', because {reason}."
            for url in urls if PARTICIPANT_PLACEHOLDER not in url and not find_misspelled_placeholder(url)
        )

        return error_list
