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
Build the config wizard, one HTML file that works without a server and without the internet:

    python tools/build_config_wizard.py        writes config/config-wizard.html

It is put together from the files in wizard/ and from what the bot knows about the config: the
allowed values (config_rules.py), the messages (config_messages.py), the default texts and the
names of all settings. Run it again after changing any of them; a test checks this.
"""
from __future__ import annotations

import base64
import hashlib
import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bot_utils import config as settings  # noqa: E402
from bot_utils.config_messages import MESSAGES, PLACEHOLDER_MEANING, WORDS  # noqa: E402
from bot_utils.config_rules import MAX_SURVEY_DAY_IN_RANGE, MAX_SURVEY_NAME_LENGTH, RULES  # noqa: E402
from bot_utils.config_validator import SWITCHES  # noqa: E402
from bot_utils.default_texts import DEFAULT_HELP_TEXTS, DEFAULT_REMINDER_MESSAGES, DEFAULT_TEXTS  # noqa: E402
from bot_utils.startup_errors import PLACEHOLDER_TOKEN, TOKEN_PATTERN  # noqa: E402
from bot_utils.study_group import StudyGroupSettings  # noqa: E402
from bot_utils.time_util import TELEGRAM_DELETE_LIMIT  # noqa: E402
from bot_utils.weekdays import FULL_NAMES, WEEKDAYS  # noqa: E402

SOURCE = ROOT / "wizard"
PAGE = ROOT / "config" / "config-wizard.html"

# These settings are at the top of a config.yml, the others in the order of the class Config
FIRST = ("api_token", "language")

FILE_COMMENTS = {
    "en": {
        "head": ["Made with the config wizard (config-wizard.html). You can also change this file by hand;",
                 "https://github.com/FinnWilden/Telegram-Survey-Bot/wiki/Configure explains all settings."],
        "api_token": "From @BotFather in Telegram. Never publish it.",
        "subscription_start_date": "Participants can subscribe in this period.",
        "texts": "Texts that are not listed here have their default values.",
        "surveys": "start: sent right after the subscription; daily and end: according to their schedule",
        "excludedDates": "On these dates, there are no daily surveys.",
        "conditions": "The bot assigns the participants to the conditions.",
        "problemReports": "Participants can report technical problems.",
        "participantChanges": "Participants can change their own times during the study.",
        "studyGroup": "The bot tells this Telegram group of the study team how the study is going.",
        "randomisationSeed": "Only for tests! Remove this line for a real study.",
    },
    "de": {
        "head": ["Erstellt mit dem Config-Assistenten (config-wizard.html). Du kannst die Datei auch von Hand ändern;",
                 "https://github.com/FinnWilden/Telegram-Survey-Bot/wiki/Configure erklärt alle Einstellungen."],
        "api_token": "Von @BotFather in Telegram. Nie veröffentlichen.",
        "subscription_start_date": "In diesem Zeitraum können sich Teilnehmende anmelden.",
        "texts": "Texte, die hier nicht stehen, haben ihre Standardwerte.",
        "surveys": "start: direkt nach der Anmeldung; daily (täglich) und end (Ende): nach ihrem Zeitplan",
        "excludedDates": "An diesen Tagen gibt es keine täglichen Umfragen.",
        "conditions": "Der Bot teilt die Teilnehmenden den Bedingungen zu.",
        "problemReports": "Teilnehmende können technische Probleme melden.",
        "participantChanges": "Teilnehmende können ihre eigenen Zeiten während der Studie ändern.",
        "studyGroup": "Der Bot berichtet dieser Telegram-Gruppe des Studienteams, wie die Studie läuft.",
        "randomisationSeed": "Nur für Tests! Entferne diese Zeile für eine echte Studie.",
    },
}


def wizard_data() -> dict:
    """
    What the wizard has to know from the bot.
    """
    old = [*settings.OLD_TOP_LEVEL_SETTINGS]
    for block, names in ((settings.FORMER_BLOCK, settings.OLD_LINK_DELETION_SETTINGS),
                         ("texts", settings.OLD_TEXT_SETTINGS)):
        old += [f"{block}.{name}" for name in names]
    known = settings.KNOWN_SETTINGS
    return {
        "rules": {name: asdict(rule) for name, rule in RULES.items()},
        "messages": {code: {language: {"problem": text.problem, "fix": text.fix} for language, text in texts.items()}
                     for code, texts in MESSAGES.items()},
        "lineWord": {language: words["line"] for language, words in WORDS.items()},
        "placeholders": settings.PLACEHOLDERS,
        "placeholderMeaning": PLACEHOLDER_MEANING,
        "placeholderToken": PLACEHOLDER_TOKEN,
        "tokenPattern": TOKEN_PATTERN.pattern,
        # in the order in which the wizard writes them
        "settings": {where: sorted(names, key=lambda name: name not in FIRST) for where, names in known.items()},
        "surveySettings": {
            "": settings.SURVEY_KEYS, "schedule": settings.SCHEDULE_KEYS, "linkDeletion": settings.LINK_DELETION_KEYS,
            "reminder": settings.REMINDER_KEYS, "randomisation": settings.RANDOMISATION_KEYS,
        },
        "oldSettings": old,
        "switches": [name for name in SWITCHES if name != "useParticipantNumbers"],
        "removedSettings": settings.REMOVED_SETTINGS,
        "weekdays": WEEKDAYS,
        "weekdayNames": FULL_NAMES,
        "defaults": {
            "participantNumberDigits": settings.DEFAULT_PARTICIPANT_NUMBER_DIGITS,
            "maxSendDelayMinutes": settings.DEFAULT_MAX_SEND_DELAY_MINUTES,
            "separator": settings.DEFAULT_EXPORT_SEPARATOR,
        },
        "studyGroup": asdict(StudyGroupSettings()),
        "limits": {
            "surveyDay": MAX_SURVEY_DAY_IN_RANGE,
            "surveyName": MAX_SURVEY_NAME_LENGTH,
            "deleteMinutes": int(TELEGRAM_DELETE_LIMIT.total_seconds() // 60),
        },
        "texts": DEFAULT_TEXTS,
        "help": DEFAULT_HELP_TEXTS,
        "reminders": DEFAULT_REMINDER_MESSAGES,
        "fileComments": FILE_COMMENTS,
    }


def _source_hash(script: str) -> str:
    return "'sha256-" + base64.b64encode(hashlib.sha256(script.encode("utf-8")).digest()).decode() + "'"


def build() -> str:
    """
    The whole page. Its content security policy only allows exactly these scripts, and no connection
    to any other computer, so the bot token cannot leave the page.
    """
    data = json.dumps(wizard_data(), ensure_ascii=False).replace("<", "\\u003c")
    library = (SOURCE / "vendor" / "js-yaml.min.js").read_text(encoding="utf-8").strip()
    notice = (SOURCE / "vendor" / "js-yaml.LICENSE").read_text(encoding="utf-8").strip()
    scripts = [
        f"/* js-yaml, https://github.com/nodeca/js-yaml\n\n{notice}\n*/\n{library}",
        (SOURCE / "core.js").read_text(encoding="utf-8"),
        f"const WIZARD_DATA = {data};",
        (SOURCE / "page.js").read_text(encoding="utf-8"),
    ]
    if any("</script" in script.lower() for script in scripts):
        raise ValueError("A script contains '</script', which would end it too early")
    policy = "; ".join([
        "default-src 'none'", "style-src 'unsafe-inline'", "script-src " + " ".join(map(_source_hash, scripts)),
        "form-action 'none'", "base-uri 'none'",
    ])
    page = (SOURCE / "page.html").read_text(encoding="utf-8")
    for name, content in (
        ("{{policy}}", policy),
        ("{{style}}", (SOURCE / "style.css").read_text(encoding="utf-8")),
        ("{{scripts}}", "\n".join(f"<script>{script}</script>" for script in scripts)),
    ):
        page = page.replace(name, content, 1)
    return page


if __name__ == "__main__":
    PAGE.write_text(build(), encoding="utf-8", newline="\n")
    print(f"Wrote {PAGE}")
