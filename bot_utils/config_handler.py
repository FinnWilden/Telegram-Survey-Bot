from __future__ import annotations

import json
import logging
from pathlib import Path
from random import randrange
from typing import Any
from urllib.parse import quote

import yaml

from bot_utils.config import (
    CONDITION_PLACEHOLDER,
    PARTICIPANT_PLACEHOLDER,
    PROBABILITY_PLACEHOLDER,
    PROMPT_PLACEHOLDER,
    REMOVED_SETTINGS,
    SURVEY_PLACEHOLDER,
    WITHIN_PLACEHOLDER,
    Config,
    ConfigValidationException,
    Survey,
    find_missing_settings,
    find_old_format_settings,
    find_unknown_settings,
    unknown_setting,
    without_unknown_settings,
)
from bot_utils.config_lines import ConfigLines, guess_language
from bot_utils.config_messages import ConfigProblem
from bot_utils.config_validator import ConfigValidator
from bot_utils.randomisation import format_probability
from bot_utils.startup_errors import StartupError, config_syntax_error, old_config_format


CONFIG_DIR = Path("config")
CONFIG_FILES = [
    CONFIG_DIR / "config.yml",
    CONFIG_DIR / "config.yaml",
    CONFIG_DIR / "config.json",
]


# Instead of missing settings, to look for more errors
PLACEHOLDER_VALUES = {
    "api_token": "",
    "subscription_start_date": "2000-01-01 00:00",
    "subscription_deadline": "2999-01-01 00:00",
    "surveys": {},
}


class ConfigFileException(ConfigValidationException):
    """
    All errors of a config file, with what is needed to describe them.
    """

    def __init__(self, message_list: list[ConfigProblem], config_file: Path, language: str, lines: ConfigLines,
                 api_token: object) -> None:
        super().__init__(message_list)
        self.config_file = config_file
        self.language = language
        self.lines = lines
        self.api_token = api_token


class ConfigHandler:
    """
    Class to parse and handle the config file.
    """

    config: Config
    config_file: Path
    logger: logging.Logger

    def __init__(self, config_file: Path | None = None) -> None:
        """
        Load and validate the config file.
        """
        self.logger = logging.getLogger(__name__)

        self.config_file = config_file or self.find_config_file()
        self.logger.info("Using config file: %s", self.config_file)

        text = self._read_text(self.config_file)
        self.language = guess_language(text)
        data = self._load_config_file(self.config_file, text, self.language)
        self.lines = ConfigLines(text)

        old_settings = find_old_format_settings(data)
        if old_settings:
            raise old_config_format(self.config_file, old_settings, self.language)

        errors, config = self._read_config(data)
        if errors:
            raise ConfigFileException(errors, self.config_file, self.language, self.lines, data.get("api_token"))
        self.config = config

    @staticmethod
    def _read_config(data: dict) -> tuple[list[ConfigProblem], Config | None]:
        """
        Read all settings and collect every error. After an error, checks that depend on the wrong
        settings are left out, because they would only lead to misleading messages.
        """
        unknown = find_unknown_settings(data)
        errors = [
            ConfigProblem("E209", name, setting=name) if name in REMOVED_SETTINGS
            else unknown_setting(tuple(name.split(".")), name, [suggestion] if suggestion else [])
            for name, suggestion in unknown.items()
        ]
        data = without_unknown_settings(data, unknown)
        missing = find_missing_settings(data)
        errors += [ConfigProblem("E203", (), setting=name) for name in missing if name != "api_token"]
        surveys_missing = "surveys" in missing
        data = {**{name: PLACEHOLDER_VALUES[name] for name in missing}, **data}

        try:
            config = Config(**data)
        except ConfigValidationException as err:
            errors += [error for error in err.message_list if not (surveys_missing and error.path[:1] == ("surveys",))]
            errors += ConfigValidator.validate_general_settings(err.config)
        else:
            errors += ConfigValidator.find_errors(config) if not surveys_missing else (
                ConfigValidator.validate_general_settings(config))
            return errors, config
        return errors, None

    @staticmethod
    def find_config_file() -> Path:
        """
        Find the first available config file.

        Priority:
        1. config/config.yml
        2. config/config.yaml
        3. config/config.json
        """
        for config_file in CONFIG_FILES:
            if config_file.exists():
                return config_file

        expected_files = ", ".join(str(path) for path in CONFIG_FILES)
        raise FileNotFoundError(
            f"No config file found. Expected one of: {expected_files}"
        )

    @staticmethod
    def _read_text(config_file: Path) -> str:
        try:
            return config_file.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as err:
            raise StartupError.from_code("E105", file=config_file) from err

    @staticmethod
    def _load_config_file(config_file: Path, text: str, language: str) -> dict[str, Any]:
        """
        Load a JSON or YAML config file.
        """
        suffix = config_file.suffix.lower()
        if suffix not in {".yml", ".yaml", ".json"}:
            raise StartupError.from_code("E104", language, file=config_file)

        try:
            data = json.loads(text) if suffix == ".json" else yaml.safe_load(text)
        except (yaml.YAMLError, json.JSONDecodeError) as err:
            raise config_syntax_error(err, config_file, language) from err
        if not isinstance(data, dict):
            raise StartupError.from_code("E103", language, file=config_file)
        return data

    def get_condition_count(self) -> int:
        return self.config.condition_count

    def get_condition(self) -> int:
        return randrange(self.get_condition_count())

    def get_url(
        self,
        survey: Survey,
        condition: int,
        participant_number: str | None = None,
        prompt_id: int | None = None,
        within: int | None = None,
        probability: float | None = None,
    ) -> str | None:
        """
        Return the link of a survey for a condition, with the values of the placeholders. Characters
        with a special meaning in links are encoded in the values. None for a message without a link.

        :param condition: the condition as stored in the database, i.e. numbered from 0
        :param participant_number: replaces {participant}, if the study uses participant numbers
        :param prompt_id: replaces {prompt}
        :param within: the result of the randomisation, whose code or number replaces {within}
        :param probability: replaces {probability}. Without a randomisation, both are empty.
        """
        url = survey.url_for(condition)
        if url is None:
            return None
        if PROMPT_PLACEHOLDER in url and prompt_id is None:
            raise ValueError("A prompt ID is required because the url contains '{prompt}'")
        if self.config.useParticipantNumbers and participant_number is None:
            raise ValueError("A participant number is required because the urls contain '{participant}'")

        values = {
            SURVEY_PLACEHOLDER: survey.name,
            CONDITION_PLACEHOLDER: self.config.condition_code(condition) or self.config.condition_number(condition),
            PROMPT_PLACEHOLDER: prompt_id,
            WITHIN_PLACEHOLDER: "" if within is None else self.config.within_code(within) or within,
            PROBABILITY_PLACEHOLDER: "" if probability is None else format_probability(probability),
        }
        if self.config.useParticipantNumbers:
            values[PARTICIPANT_PLACEHOLDER] = participant_number
        for placeholder, value in values.items():
            url = url.replace(placeholder, quote(str(value), safe=""))
        return url
