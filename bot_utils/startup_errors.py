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

Readable error messages for problems that stop the bot from starting.

The people running the bot are often researchers without programming
experience, so these messages explain what went wrong and how to fix it
instead of showing a Python traceback. They never contain the bot token.
"""
from __future__ import annotations

import json
import logging
import re
import sys
import time
from collections.abc import Callable
from pathlib import Path

import yaml
from telegram.error import InvalidToken, NetworkError

from bot_utils.config_lines import ConfigLines
from bot_utils.config_messages import MESSAGES, WORDS, ConfigProblem, fill
from bot_utils.default_texts import DEFAULT_LANGUAGE


PLACEHOLDER_TOKEN = "YOUR_TELEGRAM_BOT_TOKEN"

# "<bot id>:<secret>", e.g. 123456789:AAH... (the secret uses letters, digits, '_' and '-')
TOKEN_PATTERN = re.compile(r"^\d+:[A-Za-z0-9_-]+$")


class StartupError(Exception):
    """
    A problem that stops the bot from starting, described for the person running it.
    """

    def __init__(self, title: str, causes: list[str] | None = None, fix: str | None = None,
                 code: str | None = None, language: str = DEFAULT_LANGUAGE) -> None:
        super().__init__(title)
        self.title = title
        self.causes = causes or []
        self.fix = fix
        self.code = code
        self.language = language

    @classmethod
    def from_code(cls, code: str, language: str = DEFAULT_LANGUAGE, **values: object) -> StartupError:
        """
        :param code: of the message, see config_messages.py
        :param values: for its text
        """
        text = MESSAGES[code][language]
        return cls(fill(text.problem, values), [fill(cause, values) for cause in text.causes],
                   fill(text.fix, values), code, language)

    def describe(self) -> str:
        words = WORDS[self.language]
        lines = [f"{self.code}: {self.title}" if self.code else self.title]
        if self.causes:
            lines.append("")
            lines.append(words["causes"])
            lines.extend("  - " + cause for cause in self.causes)
        if self.fix:
            lines.append("")
            lines.append(f"{words['fix']} {self.fix}")
        return "\n".join(lines)


def report(error: StartupError) -> None:
    """
    Log a startup error as one readable message, without a traceback.
    """
    logging.getLogger("bot").error("%s\n\n%s\n", WORDS[error.language]["not_started"], error.describe())


def report_problems(problems: list[ConfigProblem], config_file: Path, language: str, lines: ConfigLines) -> None:
    """
    Log all errors, or all warnings, about the config file as one readable message.
    """
    if not problems:
        return
    words = WORDS[language]
    warnings = all(problem.is_warning for problem in problems)
    text = [fill(words["contains_warnings" if warnings else "contains_errors"], {"file": config_file})]
    for problem in sorted(problems, key=lambda item: lines.find(item.path) or 0):   # as in the file
        line = lines.find(problem.path)
        where = f" ({fill(words['line'], {'line': line})})" if line else ""
        text.append(f"  - {problem.code}{where}: {problem.describe(language)}")
    logging.getLogger("bot").log(logging.WARNING if warnings else logging.ERROR, "%s", "\n".join(text))


def wait_before_window_closes() -> None:
    """
    Wait for Enter if the window would close together with the bot, so the error stays readable.

    That is the case after a double-click on Survey-Bot.exe: Windows then opens a window that
    belongs only to the bot. A bot started in a terminal or as a service never waits.
    """
    if sys.platform != "win32" or sys.stdin is None or not sys.stdin.isatty():
        return
    if _count_console_processes() == 1:
        input("Press Enter to close this window.")


def _count_console_processes() -> int:
    """
    How many programs use this console window, e.g. 2 when the bot was started in PowerShell.
    """
    import ctypes  # windll exists only on Windows

    return ctypes.windll.kernel32.GetConsoleProcessList((ctypes.c_uint * 2)(), 2)


# -----------------------------------------------------------------------------
# Bot token
# -----------------------------------------------------------------------------


def check_api_token(token: object, config_file: Path, language: str = DEFAULT_LANGUAGE) -> str:
    """
    Check the token before contacting Telegram and return it without surrounding spaces.

    :raises StartupError: when the token is missing, still the placeholder or malformed
    """
    if not isinstance(token, str) or not token.strip():
        raise StartupError.from_code("E111", language, file=config_file)

    token = token.strip()
    if token == PLACEHOLDER_TOKEN:
        raise StartupError.from_code("E112", language, file=config_file, placeholder=PLACEHOLDER_TOKEN)
    if not TOKEN_PATTERN.match(token):
        raise StartupError.from_code("E113", language, file=config_file)
    return token


def invalid_token_error(config_file: Path, language: str = DEFAULT_LANGUAGE) -> StartupError:
    return StartupError.from_code("E114", language, file=config_file)


def network_error(error: NetworkError) -> StartupError:
    return StartupError(
        "The bot could not connect to Telegram.",
        causes=[
            "This computer has no internet connection right now.",
            "A firewall, VPN or proxy (for example in a university or company network) blocks "
            "api.telegram.org.",
            "Telegram is temporarily unavailable.",
            f"Technical detail: {error.message}",
        ],
        fix="The bot keeps trying and starts as soon as the connection works. If this takes long, check the "
            "internet connection or try another network.",
    )


class ConnectionReporter:
    """
    Tells the person running the bot that it cannot reach Telegram yet and keeps trying.

    The first failed attempt is explained in detail. After that, one line per
    REPEAT_SECONDS is enough to show that the bot is still waiting.
    """
    REPEAT_SECONDS = 60

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._waiting = False
        self._last_message = 0.0

    def failed(self, error: NetworkError) -> None:
        now = self._clock()
        logger = logging.getLogger("bot")
        if not self._waiting:
            logger.warning("The bot is waiting for the connection.\n\n%s\n", network_error(error).describe())
        elif now - self._last_message >= self.REPEAT_SECONDS:
            logger.warning("Still no connection to Telegram. The bot keeps trying. (%s)", error.message)
        else:
            return
        self._waiting = True
        self._last_message = now

    def connected(self) -> None:
        if self._waiting:
            logging.getLogger("bot").info("Connected to Telegram.")
        self._waiting = False


# -----------------------------------------------------------------------------
# Config file
# -----------------------------------------------------------------------------


def config_file_not_found(error: FileNotFoundError) -> StartupError:
    return StartupError.from_code("E101", file=error.filename or "config/config.yml")


def config_syntax_error(error: yaml.YAMLError | json.JSONDecodeError, config_file: Path,
                        language: str = DEFAULT_LANGUAGE) -> StartupError:
    line = column = None
    if isinstance(error, json.JSONDecodeError):
        line, column, detail = error.lineno, error.colno, error.msg
    else:
        mark = getattr(error, "problem_mark", None)
        if mark is not None:
            line, column = mark.line + 1, mark.column + 1
        detail = getattr(error, "problem", None) or str(error)

    words = WORDS[language]
    position = "" if line is None else (
        f" ({fill(words['line'], {'line': line})}, {fill(words['column'], {'column': column})})")
    return StartupError.from_code("E102", language, file=config_file, position=position, detail=detail)


def invalid_config(error: Exception, config_file: Path, language: str = DEFAULT_LANGUAGE) -> StartupError:
    """
    For everything the checks of the config did not expect.
    """
    return StartupError.from_code("E109", language, file=config_file, detail=error)


def old_config_format(config_file: Path, old_settings: list[str], language: str = DEFAULT_LANGUAGE) -> StartupError:
    """
    The config still uses the format from before the 'surveys' section existed.
    """
    return StartupError.from_code("E106", language, file=config_file, settings=", ".join(old_settings))


# -----------------------------------------------------------------------------
# Log filter
# -----------------------------------------------------------------------------


class HideBootstrapTracebacks(logging.Filter):
    """
    Hide python-telegram-bot's own traceback when logging in to Telegram fails at startup.

    The bot reports these errors with a readable message instead. PTB's traceback would also
    print the bot token into the console and the log file.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        if not record.exc_info or "Bootstrap" not in record.getMessage():
            return True
        return not isinstance(record.exc_info[1], (InvalidToken, NetworkError))
