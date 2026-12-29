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
Write the page "Error Messages" for the wiki from the texts in bot_utils/config_messages.py:

    python tools/build_error_messages.py            writes docs/Error-Messages.md
    python tools/build_error_messages.py --german   shows the page in German

Copy the content of docs/Error-Messages.md into the wiki page after changing a message.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bot_utils.config_messages import MESSAGES, WORDS, MessageText  # noqa: E402

PAGE = ROOT / "docs" / "Error-Messages.md"

INTRODUCTION = {
    "en": """# Error Messages

When the bot finds a problem in your config file, it shows a message with a code such as `E353` and the line in the file. Search for the code on this page.

* **E...** is an error. The bot does not start until you correct it. It shows all errors at once.
* **W...** is a warning. The bot runs, but a setting probably does not do what you want.

The messages have the language of your config (`language`). Words *in italics* on this page stand for something from your config.
""",
    "de": """# Fehlermeldungen

Wenn der Bot ein Problem in deiner Config-Datei findet, zeigt er eine Meldung mit einem Code wie `E353` und der Zeile in der Datei. Suche den Code auf dieser Seite.

* **E...** ist ein Fehler. Der Bot startet erst, wenn du ihn behoben hast. Er zeigt alle Fehler auf einmal.
* **W...** ist eine Warnung. Der Bot läuft, aber eine Einstellung tut wahrscheinlich nicht, was du möchtest.

Die Meldungen haben die Sprache deiner Config (`language`). *Kursive* Wörter auf dieser Seite stehen für etwas aus deiner Config.
""",
}
SECTIONS = {
    "en": {"E1": "The file and the bot token", "E2": "A single setting", "E3": "The settings of a survey",
           "E4": "Settings that do not fit together", "W": "Warnings"},
    "de": {"E1": "Die Datei und der Bot-Token", "E2": "Eine einzelne Einstellung",
           "E3": "Die Einstellungen einer Umfrage", "E4": "Einstellungen, die nicht zusammenpassen",
           "W": "Warnungen"},
}


def markdown(text: str) -> str:
    """
    A text of the bot for a wiki page: links in <>, special characters escaped, values in italics.
    An address in quotes is an example for the config, so it is shown as code and not as a link.
    """
    def show_address(match: re.Match[str]) -> str:
        address = match.group(2).replace("\\", "")
        return f'`"{address}"`' if match.group(1) else f"<{address}>"

    text = re.sub(r"([*_\[\]])", r"\\\1", text)
    text = re.sub(r'("?)(https://[^\s"]+)\1', show_address, text)
    return re.sub(r"%([a-z\\_]+)%", r"*\1*", text)


def describe(code: str, text: MessageText, language: str) -> str:
    lines = [f"### {code}", "", markdown(text.problem[:1].upper() + text.problem[1:]), ""]
    if text.causes:
        lines += [WORDS[language]["causes"], "", *(f"* {markdown(cause)}" for cause in text.causes), ""]
    if text.fix:
        lines += [f"**{WORDS[language]['fix']}** {markdown(text.fix)}", ""]
    return "\n".join(lines)


def build(language: str = "en") -> str:
    parts = [INTRODUCTION[language]]
    for prefix, title in SECTIONS[language].items():
        parts.append(f"## {title}\n")
        parts += [describe(code, texts[language], language) for code, texts in MESSAGES.items()
                  if code.startswith(prefix)]
    return "\n".join(parts).rstrip() + "\n"


if __name__ == "__main__":
    if "--german" in sys.argv[1:]:
        sys.stdout.reconfigure(encoding="utf-8")
        print(build("de"))
    else:
        PAGE.write_text(build(), encoding="utf-8", newline="\n")
        print(f"Wrote {PAGE}")
