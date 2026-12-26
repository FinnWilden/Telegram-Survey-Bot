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
    SURVEY_PLACEHOLDER,
    WITHIN_PLACEHOLDER,
    Config,
    Survey,
    find_old_format_settings,
    find_unknown_settings,
)
from bot_utils.config_validator import ConfigValidator
from bot_utils.randomisation import format_probability
from bot_utils.startup_errors import old_config_format, unknown_settings


CONFIG_DIR = Path("config")
CONFIG_FILES = [
    CONFIG_DIR / "config.yml",
    CONFIG_DIR / "config.yaml",
    CONFIG_DIR / "config.json",
]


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

        data = self._load_config_file(self.config_file)

        old_settings = find_old_format_settings(data)
        if old_settings:
            raise old_config_format(self.config_file, old_settings)

        unknown = find_unknown_settings(data)
        if unknown:
            raise unknown_settings(self.config_file, unknown)

        self.config = Config(**data)
        ConfigValidator.validate_config(self.config)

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
    def _load_config_file(config_file: Path) -> dict[str, Any]:
        """
        Load a JSON or YAML config file.
        """
        suffix = config_file.suffix.lower()

        with config_file.open(encoding="utf-8") as file:
            if suffix in {".yml", ".yaml"}:
                data = yaml.safe_load(file)
            elif suffix == ".json":
                data = json.load(file)
            else:
                raise ValueError(
                    f"Unsupported config file format: {config_file.suffix}"
                )

        if data is None:
            raise ValueError(f"Config file is empty: {config_file}")

        if not isinstance(data, dict):
            raise TypeError(
                f"Config file must contain a dictionary/object at top level: {config_file}"
            )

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
    ) -> str:
        """
        Return the link of a survey for a condition, with the values of the placeholders. Characters
        with a special meaning in links are encoded in the values.

        :param condition: the condition as stored in the database, i.e. numbered from 0
        :param participant_number: replaces {participant}, if the study uses participant numbers
        :param prompt_id: replaces {prompt}
        :param within: the result of the randomisation, whose code or number replaces {within}
        :param probability: replaces {probability}. Without a randomisation, both are empty.
        """
        url = survey.url_for(condition)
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
