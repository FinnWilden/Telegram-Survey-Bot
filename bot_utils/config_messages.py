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
All error messages and warnings about the config file, with their codes, in English and German.

Every message has a fixed code: E... stops the bot, W... is only a warning. A code never gets
another meaning, so people can search for it; a new message gets a new code. The numbers:

    E1xx  the file itself and the bot token
    E2xx  a single setting
    E3xx  a setting of one survey
    E4xx  settings that do not fit together
    W1xx  the file itself
    W2xx  the deletion of links
    W3xx  schedules, links and the randomisation

A text consists of what is wrong and how to fix it, some also of possible causes. '%name%' is
replaced by a value. The wiki page "Error Messages" (docs/Error-Messages.md) and the config wizard
are made from these texts, see tools/.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from bot_utils.default_texts import DEFAULT_LANGUAGE

WIKI = "https://github.com/FinnWilden/Telegram-Survey-Bot/wiki/"

_GET_TOKEN = (
    "In Telegram, open @BotFather, send /mybots, choose your bot and press 'API Token'. Copy the token into "
    "'api_token' (keep the quotes) and save the file. Guide: " + WIKI + "Create-and-Configure-Telegram-Bot",
    "Öffne in Telegram @BotFather, sende /mybots, wähle deinen Bot und tippe auf 'API Token'. Kopiere den Token nach "
    "'api_token' (die Anführungszeichen bleiben) und speichere die Datei. Anleitung: "
    + WIKI + "Create-and-Configure-Telegram-Bot",
)


@dataclass(frozen=True)
class MessageText:
    problem: str
    fix: str = ""
    causes: tuple[str, ...] = ()


def _message(en: tuple[str, str], de: tuple[str, str], causes_en: tuple[str, ...] = (),
             causes_de: tuple[str, ...] = ()) -> dict[str, MessageText]:
    return {"en": MessageText(*en, causes_en), "de": MessageText(*de, causes_de)}


# A code never gets a new meaning: E402, E403, E406, E407 and E422 were used for settings that no longer exist.
MESSAGES: dict[str, dict[str, MessageText]] = {
    # -- the file and the bot token -------------------------------------------------------------
    "E101": _message(
        ("The config file '%file%' was not found.",
         "Start the bot without a file name to use config/config.yml, or give the correct path, e.g. "
         "'python bot.py config/test.yml'."),
        ("Die Config-Datei '%file%' wurde nicht gefunden.",
         "Starte den Bot ohne Dateinamen, um config/config.yml zu verwenden, oder gib den richtigen Pfad an, z. B. "
         "'python bot.py config/test.yml'."),
        ("The file name or folder was misspelled when starting the bot.",
         "The bot was started from a different folder. Start it from the folder that contains the 'config' folder.",
         "The file was renamed, moved or saved with a different extension (e.g. config.yml.txt)."),
        ("Der Dateiname oder Ordner wurde beim Start des Bots falsch geschrieben.",
         "Der Bot wurde aus einem anderen Ordner gestartet. Starte ihn aus dem Ordner, der den Ordner 'config' "
         "enthält.",
         "Die Datei wurde umbenannt, verschoben oder mit einer anderen Endung gespeichert (z. B. config.yml.txt)."),
    ),
    "E102": _message(
        ("The config file %file% could not be read because of a formatting error%position%.",
         "Open the file, look at the line mentioned above and the line before it, and compare it with the example in "
         "the wiki: " + WIKI + "Configure"),
        ("Die Config-Datei %file% konnte wegen eines Formatierungsfehlers nicht gelesen werden%position%.",
         "Öffne die Datei, sieh dir die genannte Zeile und die Zeile davor an und vergleiche sie mit dem Beispiel im "
         "Wiki: " + WIKI + "Configure"),
        ("The indentation is wrong. Settings that belong together must start at exactly the same position; use "
         "spaces, not tabs.",
         "A text with special characters such as ':' or '#' is not in quotes.",
         "A quote, bracket or comma is missing or one too many.",
         "Technical detail: %detail%"),
        ("Die Einrückung stimmt nicht. Einstellungen, die zusammengehören, müssen an genau derselben Stelle beginnen; "
         "verwende Leerzeichen, keine Tabs.",
         "Ein Text mit Sonderzeichen wie ':' oder '#' steht nicht in Anführungszeichen.",
         "Ein Anführungszeichen, eine Klammer oder ein Komma fehlt oder ist zu viel.",
         "Technische Angabe: %detail%"),
    ),
    "E103": _message(
        ("The config file %file% contains no settings.",
         "Copy the settings from the config.yml that comes with the bot, and save the file."),
        ("Die Config-Datei %file% enthält keine Einstellungen.",
         "Kopiere die Einstellungen aus der config.yml, die mit dem Bot kommt, und speichere die Datei."),
    ),
    "E104": _message(
        ("The config file %file% has an extension the bot does not know.",
         "Save it as .yml, .yaml or .json."),
        ("Die Config-Datei %file% hat eine Endung, die der Bot nicht kennt.",
         "Speichere sie als .yml, .yaml oder .json."),
    ),
    "E105": _message(
        ("The config file %file% is not saved with the encoding UTF-8.",
         "Save it again and choose the encoding UTF-8. In Notepad, you find it in 'Save as' next to the button "
         "'Save'."),
        ("Die Config-Datei %file% ist nicht mit der Codierung UTF-8 gespeichert.",
         "Speichere sie neu und wähle die Codierung UTF-8. Im Windows-Editor steht sie bei 'Speichern unter' neben "
         "dem Knopf 'Speichern'."),
    ),
    "E106": _message(
        ("The config file %file% still uses the old format. These settings no longer exist: %settings%.",
         "Rewrite the settings in the new 'surveys' section, as in the config/config.yml that comes with the bot or in "
         "the wiki: " + WIKI + "Configure"),
        ("Die Config-Datei %file% verwendet noch das alte Format. Diese Einstellungen gibt es nicht mehr: %settings%.",
         "Schreibe die Einstellungen in den neuen Abschnitt 'surveys' um, wie in der config/config.yml, die mit dem Bot "
         "kommt, oder im Wiki: " + WIKI + "Configure"),
        ("The config file was written for an older version of the bot. Since this version, every start, daily and end "
         "survey is defined in the section 'surveys', each with its own name, url, message, schedule, link deletion "
         "and reminder.",
         "'urls', 'daily_dates', 'daily_times', 'end_dates', 'end_times', 'useDayCalculation', 'useTimeCalculation' "
         "and their settings moved into the 'schedule' of each daily and end survey; the link deletion settings per "
         "survey type moved into each survey's 'linkDeletion'; 'texts.subscribe', 'texts.daily_reminder' and "
         "'texts.end_reminder' became each survey's 'message'; the end survey reminder became each survey's "
         "'reminder'; 'surveyCommandEnabled' became 'surveyCommand: true' at one daily survey."),
        ("Die Config-Datei wurde für eine ältere Version des Bots geschrieben. Seitdem steht jede Start-, tägliche und "
         "Endumfrage im Abschnitt 'surveys', jeweils mit eigenem Namen, Link, Nachricht, Zeitplan, Löschen der Links "
         "und Erinnerung.",
         "'urls', 'daily_dates', 'daily_times', 'end_dates', 'end_times', 'useDayCalculation', 'useTimeCalculation' "
         "und ihre Einstellungen stehen jetzt im 'schedule' jeder täglichen und Endumfrage; das Löschen der Links pro "
         "Umfrageart steht bei jeder Umfrage in 'linkDeletion'; 'texts.subscribe', 'texts.daily_reminder' und "
         "'texts.end_reminder' wurden zur 'message' jeder Umfrage; die Erinnerung an die Endumfrage wurde zum "
         "'reminder' jeder Umfrage; 'surveyCommandEnabled' wurde zu 'surveyCommand: true' bei einer täglichen "
         "Umfrage."),
    ),
    "E109": _message(
        ("The config file %file% contains an invalid setting.",
         "Compare your file with the config.yml that comes with the bot or with the wiki: " + WIKI + "Configure"),
        ("Die Config-Datei %file% enthält eine ungültige Einstellung.",
         "Vergleiche deine Datei mit der config.yml, die mit dem Bot kommt, oder mit dem Wiki: " + WIKI + "Configure"),
        ("Technical detail: %detail%",), ("Technische Angabe: %detail%",),
    ),
    "E111": _message(
        ("No Telegram bot token is set in 'api_token' of %file%.", _GET_TOKEN[0]),
        ("In 'api_token' von %file% steht kein Telegram-Bot-Token.", _GET_TOKEN[1]),
    ),
    "E112": _message(
        ("The Telegram bot token in %file% is still the placeholder '%placeholder%'.", _GET_TOKEN[0]),
        ("Der Telegram-Bot-Token in %file% ist noch der Platzhalter '%placeholder%'.", _GET_TOKEN[1]),
        ("The token was not entered yet.",
         "The token was entered, but the file was not saved.",
         "The token was entered in a different file than %file%. Without a file name, the bot uses config/config.yml; "
         "another file must be given when starting, e.g. 'python bot.py config/test.yml'."),
        ("Der Token wurde noch nicht eingetragen.",
         "Der Token wurde eingetragen, aber die Datei wurde nicht gespeichert.",
         "Der Token wurde in eine andere Datei als %file% eingetragen. Ohne Dateinamen verwendet der Bot "
         "config/config.yml; eine andere Datei muss beim Start angegeben werden, z. B. 'python bot.py "
         "config/test.yml'."),
    ),
    "E113": _message(
        ("The value of 'api_token' in %file% does not look like a Telegram bot token.", _GET_TOKEN[0]),
        ("Der Wert von 'api_token' in %file% sieht nicht wie ein Telegram-Bot-Token aus.", _GET_TOKEN[1]),
        ("A bot token looks like 123456789:AAH4x... (digits, a colon, then letters, digits, '_' or '-').",
         "Only part of the token was copied, or extra characters such as spaces, line breaks, a second pair of quotes "
         "or the word 'bot' in front were copied with it."),
        ("Ein Bot-Token sieht so aus: 123456789:AAH4x... (Ziffern, ein Doppelpunkt, dann Buchstaben, Ziffern, '_' oder "
         "'-').",
         "Es wurde nur ein Teil des Tokens kopiert, oder es wurden Zeichen mitkopiert, z. B. Leerzeichen, "
         "Zeilenumbrüche, weitere Anführungszeichen oder das Wort 'bot' davor."),
    ),
    "E114": _message(
        ("Telegram rejected the bot token. The bot could not log in.", _GET_TOKEN[0]),
        ("Telegram hat den Bot-Token abgelehnt. Der Bot konnte sich nicht anmelden.", _GET_TOKEN[1]),
        ("The token in %file% was changed but the file was not saved.",
         "The token was copied incompletely or with a typo.",
         "A new token was created in @BotFather (/revoke). Old tokens stop working immediately; tokens do not expire "
         "on their own.",
         "The bot was deleted in @BotFather.",
         "The bot was started with a different config file than the one you edited (used: %file%)."),
        ("Der Token in %file% wurde geändert, aber die Datei wurde nicht gespeichert.",
         "Der Token wurde unvollständig oder mit einem Tippfehler kopiert.",
         "In @BotFather wurde ein neuer Token erstellt (/revoke). Alte Tokens funktionieren dann sofort nicht mehr; von "
         "selbst laufen Tokens nicht ab.",
         "Der Bot wurde in @BotFather gelöscht.",
         "Der Bot wurde mit einer anderen Config-Datei gestartet als der, die du bearbeitet hast (verwendet: %file%)."),
    ),

    # -- a single setting -----------------------------------------------------------------------
    "E201": _message(
        ("unknown setting '%setting%' (did you mean '%suggestion%'?).",
         "Correct the name; upper and lower case matter. If the name is right, check the indentation."),
        ("Unbekannte Einstellung '%setting%' (meintest du '%suggestion%'?).",
         "Korrigiere den Namen; Groß- und Kleinschreibung zählt. Wenn der Name stimmt, prüfe die Einrückung."),
    ),
    "E202": _message(
        ("unknown setting '%setting%'.",
         "Check the spelling (names are case-sensitive) and the indentation. Maybe the setting belongs to a newer "
         "version of the bot. All settings are in the wiki: " + WIKI + "Configure"),
        ("Unbekannte Einstellung '%setting%'.",
         "Prüfe die Schreibweise (Groß- und Kleinschreibung zählt) und die Einrückung. Vielleicht gehört die Einstellung "
         "zu einer neueren Version des Bots. Alle Einstellungen stehen im Wiki: " + WIKI + "Configure"),
    ),
    "E203": _message(
        ("the setting '%setting%' is missing.",
         "Add it as in the config.yml that comes with the bot. If it is there, check its name and its indentation."),
        ("Die Einstellung '%setting%' fehlt.",
         "Ergänze sie wie in der config.yml, die mit dem Bot kommt. Wenn sie da ist, prüfe ihren Namen und ihre "
         "Einrückung."),
    ),
    "E204": _message(
        ("'%setting%' must be true or false.", "Remove the line to use the default value (%default%)."),
        ("'%setting%' muss true oder false sein.", "Entferne die Zeile für den Standardwert (%default%)."),
    ),
    "E205": _message(
        ("'%setting%' must be a text in quotes.", "Remove the line to use the default value."),
        ("'%setting%' muss ein Text in Anführungszeichen sein.", "Entferne die Zeile für den Standardtext."),
    ),
    "E206": _message(
        ("'%setting%' must consist of settings such as '%example%', indented below it.",
         "Write one setting per line, each with the same number of spaces in front."),
        ("'%setting%' muss aus Einstellungen wie '%example%' bestehen, eingerückt darunter.",
         "Schreibe eine Einstellung pro Zeile, jede mit gleich vielen Leerzeichen davor."),
    ),
    "E207": _message(
        ("'%setting%' must be a date with a time in the format \"YYYY-MM-DD HH:MM\", in quotes.",
         "For example: %setting%: \"2027-03-01 08:00\"."),
        ("'%setting%' muss ein Datum mit Uhrzeit im Format \"JJJJ-MM-TT HH:MM\" sein, in Anführungszeichen.",
         "Zum Beispiel: %setting%: \"2027-03-01 08:00\"."),
    ),
    "E208": _message(
        ("'%setting%' is in the config twice.",
         "Remove it from the block '%block%'; the block is no longer needed."),
        ("'%setting%' steht zweimal in der Config.",
         "Entferne die Einstellung aus dem Block '%block%'; der Block wird nicht mehr gebraucht."),
    ),
    "E209": _message(
        ("the setting '%setting%' no longer exists.",
         "Delete this line. The bot now always assigns the conditions itself. For groups of the same size, add the block "
         "'conditions', e.g. conditions: {count: 2, blockSize: 4}. 'maxParticipants' limits the number of participants. "
         "More in the wiki: " + WIKI + "Configure#conditions"),
        ("Die Einstellung '%setting%' gibt es nicht mehr.",
         "Lösche diese Zeile. Der Bot teilt die Bedingungen jetzt immer selbst zu. Für gleich große Gruppen ergänze den "
         "Block 'conditions', z. B. conditions: {count: 2, blockSize: 4}. 'maxParticipants' begrenzt die Zahl der "
         "Teilnehmenden. Mehr im Wiki: " + WIKI + "Configure#conditions"),
        ("Up to v3.0.0, participants could enter their condition themselves ('participantsEnterCondition'), or every "
         "condition was given to one person only ('uniqueConditions').",
         "Your study needs one of these: then keep using v3.0.0. Never change the version during a study."),
        ("Bis v3.0.0 konnten Teilnehmende ihre Bedingung selbst eingeben ('participantsEnterCondition'), oder jede "
         "Bedingung wurde nur an eine Person vergeben ('uniqueConditions').",
         "Deine Studie braucht eines davon: Dann verwende weiter v3.0.0. Wechsle die Version nie während einer Studie."),
    ),
    "E210": _message(
        ("'language' must be \"en\" or \"de\".", "It is the language of the texts you do not write yourself."),
        ("'language' muss \"en\" oder \"de\" sein.", "Das ist die Sprache der Texte, die du nicht selbst schreibst."),
    ),
    "E211": _message(
        ("'maxSendDelayMinutes' must be a whole number of at least 1.",
         "It says how many minutes late a survey link may still be sent, e.g. after an internet outage."),
        ("'maxSendDelayMinutes' muss eine ganze Zahl ab 1 sein.",
         "Sie sagt, wie viele Minuten zu spät ein Umfrage-Link noch gesendet werden darf, z. B. nach einem "
         "Internetausfall."),
    ),
    "E212": _message(
        ("'maxParticipants' must be a whole number of at least 1.",
         "After this many participants, nobody else can subscribe. Remove the line if there is no limit."),
        ("'maxParticipants' muss eine ganze Zahl ab 1 sein.",
         "Nach so vielen Teilnehmenden kann sich niemand mehr anmelden. Entferne die Zeile, wenn es keine Grenze "
         "gibt."),
    ),
    "E213": _message(
        ("'participantNumberDigits' must be a whole number from 1 to %maximum%.",
         "It is the number of digits of the participant numbers. Remove the line to use the default value."),
        ("'participantNumberDigits' muss eine ganze Zahl von 1 bis %maximum% sein.",
         "Das ist die Anzahl der Ziffern der Teilnehmernummern. Entferne die Zeile für den Standardwert."),
    ),
    "E214": _message(
        ("'participantNumberStart' must be a whole number of at least 1.",
         "Participants then get consecutive numbers from this one on. Remove the line for random numbers."),
        ("'participantNumberStart' muss eine ganze Zahl ab 1 sein.",
         "Teilnehmende bekommen dann fortlaufende Nummern ab dieser Zahl. Entferne die Zeile für zufällige Nummern."),
    ),
    "E215": _message(
        ("'participantNumberPrefix' must be a text in quotes with at most 10 characters and may only contain letters "
         "(a-z, A-Z), digits, '-' and '_'.", "For example: participantNumberPrefix: \"P\"."),
        ("'participantNumberPrefix' muss ein Text in Anführungszeichen mit höchstens 10 Zeichen sein und darf nur "
         "Buchstaben (a-z, A-Z), Ziffern, '-' und '_' enthalten.", "Zum Beispiel: participantNumberPrefix: \"P\"."),
    ),
    "E216": _message(
        ("'urlTemplate' must be a link in quotes.",
         "It is used for every survey without its own 'url', e.g. urlTemplate: "
         "\"https://www.surveysite.com/?q={survey}&r={participant}\"."),
        ("'urlTemplate' muss ein Link in Anführungszeichen sein.",
         "Er gilt für jede Umfrage ohne eigene 'url', z. B. urlTemplate: "
         "\"https://www.surveysite.com/?q={survey}&r={participant}\"."),
    ),
    "E217": _message(
        ("'randomisationSeed' must be a whole number.",
         "It is only meant for tests: with a seed, the random draws can be predicted. Remove the line for a real "
         "study."),
        ("'randomisationSeed' muss eine ganze Zahl sein.",
         "Sie ist nur für Tests gedacht: Mit ihr sind die Zufallsziehungen vorhersagbar. Entferne die Zeile für eine "
         "echte Studie."),
    ),
    "E218": _message(
        ("'texts.weekday_names' must contain the names of all 7 days from Monday to Sunday, separated by commas.",
         "For example: \"Mon, Tue, Wed, Thu, Fri, Sat, Sun\"."),
        ("'texts.weekday_names' muss die Namen aller 7 Tage von Montag bis Sonntag enthalten, durch Kommas getrennt.",
         "Zum Beispiel: \"Mo, Di, Mi, Do, Fr, Sa, So\"."),
    ),
    "E221": _message(
        ("'analysisExport.dailyTime' must be a time in the format \"HH:MM\" in quotes, e.g. \"03:00\".",
         "The files for the data analysis are then written every day at this time. Remove the line if you do not need "
         "this."),
        ("'analysisExport.dailyTime' muss eine Uhrzeit im Format \"HH:MM\" in Anführungszeichen sein, z. B. \"03:00\".",
         "Die Dateien für die Datenauswertung werden dann jeden Tag zu dieser Zeit geschrieben. Entferne die Zeile, "
         "wenn du das nicht brauchst."),
    ),
    "E222": _message(
        ("'analysisExport.separator' must be \";\", \",\" or \"\\t\" (tab).",
         "It separates the columns of the files for the data analysis."),
        ("'analysisExport.separator' muss \";\", \",\" oder \"\\t\" (Tabulator) sein.",
         "Das Zeichen trennt die Spalten der Dateien für die Datenauswertung."),
    ),
    "E223": _message(
        ("'analysisExport.adminIds' must be a list of Telegram IDs, e.g. adminIds: [123456789].",
         "These people can request the files for the data analysis with /export."),
        ("'analysisExport.adminIds' muss eine Liste von Telegram-IDs sein, z. B. adminIds: [123456789].",
         "Diese Personen können die Dateien für die Datenauswertung mit /export anfordern."),
    ),
    "E224": _message(
        ("'problemReports' must be true, or a block with the setting 'groupId', indented below it.",
         "With true, reports are only stored. With 'groupId', they are also sent to a Telegram group."),
        ("'problemReports' muss true sein oder ein Block mit der Einstellung 'groupId', eingerückt darunter.",
         "Mit true werden Meldungen nur gespeichert. Mit 'groupId' gehen sie auch an eine Telegram-Gruppe."),
    ),
    "E225": _message(
        ("'problemReports.groupId' must be the ID of a Telegram group, a negative number such as -1001234567890.",
         "To find it, start the bot without this setting and add it to the group: the log then shows the ID."),
        ("'problemReports.groupId' muss die ID einer Telegram-Gruppe sein, eine negative Zahl wie -1001234567890.",
         "Um sie zu finden, starte den Bot ohne diese Einstellung und füge ihn der Gruppe hinzu: Das Log zeigt dann "
         "die ID."),
    ),
    "E226": _message(
        ("'studyGroup' must be a block with the setting 'groupId', indented below it.",
         "The bot then tells this Telegram group of the study team how the study is going."),
        ("'studyGroup' muss ein Block mit der Einstellung 'groupId' sein, eingerückt darunter.",
         "Der Bot berichtet dieser Telegram-Gruppe des Studienteams dann, wie die Studie läuft."),
    ),
    "E227": _message(
        ("'studyGroup.groupId' must be the ID of a Telegram group, a negative number such as -1001234567890.",
         "To find it, start the bot without this setting and add it to the group: the log then shows the ID."),
        ("'studyGroup.groupId' muss die ID einer Telegram-Gruppe sein, eine negative Zahl wie -1001234567890.",
         "Um sie zu finden, starte den Bot ohne diese Einstellung und füge ihn der Gruppe hinzu: Das Log zeigt dann "
         "die ID."),
    ),
    "E228": _message(
        ("'studyGroup.statusMinutes' must be a whole number greater than 0.",
         "At least this many minutes are between two summaries in the group, e.g. 30."),
        ("'studyGroup.statusMinutes' muss eine ganze Zahl über 0 sein.",
         "Zwischen zwei Zusammenfassungen in der Gruppe liegen mindestens so viele Minuten, z. B. 30."),
    ),
    "E229": _message(
        ("'excludedDates.dates' must be a list with at least one date.",
         "For example: dates: [\"2027-12-24\", \"2027-12-25\"]. Remove 'excludedDates' if there are surveys on every date."),
        ("'excludedDates.dates' muss eine Liste mit mindestens einem Datum sein.",
         "Zum Beispiel: dates: [\"2027-12-24\", \"2027-12-25\"]. Entferne 'excludedDates', wenn kein Tag ausgeschlossen "
         "ist."),
    ),
    "E231": _message(
        ("'conditions.count' must be a whole number of at least 2.",
         "It is the number of conditions (groups) of the study. Remove the block 'conditions' if the study has none."),
        ("'conditions.count' muss eine ganze Zahl ab 2 sein.",
         "Das ist die Anzahl der Bedingungen (Gruppen) der Studie. Entferne den Block 'conditions', wenn die Studie "
         "keine hat."),
    ),
    "E232": _message(
        ("'conditions.blockSize' must be a multiple of the number of conditions (%count%), e.g. %example%.",
         "Every block of this many participants then contains each condition equally often. Remove the line to assign "
         "everyone independently of the others."),
        ("'conditions.blockSize' muss ein Vielfaches der Anzahl der Bedingungen (%count%) sein, z. B. %example%.",
         "Jeder Block aus so vielen Teilnehmenden enthält dann jede Bedingung gleich oft. Entferne die Zeile, um alle "
         "unabhängig voneinander zuzuteilen."),
    ),
    "E233": _message(
        ("'%setting%' must be \"random\", a list with %count% codes (for %numbers%), or codes with their number, e.g. "
         "{%first%: \"X4\"}.", "Allowed numbers: %numbers%."),
        ("'%setting%' muss \"random\" sein, eine Liste mit %count% Codes (für %numbers%) oder Codes mit ihrer Nummer, "
         "z. B. {%first%: \"X4\"}.", "Erlaubte Nummern: %numbers%."),
    ),
    "E234": _message(
        ("'%setting%' may only contain texts in quotes with letters (a-z, A-Z), digits, '-' and '_', at most 20 "
         "characters each.", "For example: \"X4\"."),
        ("'%setting%' darf nur Texte in Anführungszeichen mit Buchstaben (a-z, A-Z), Ziffern, '-' und '_' enthalten, "
         "jeweils höchstens 20 Zeichen.", "Zum Beispiel: \"X4\"."),
    ),
    "E235": _message(
        ("'%setting%' contains a code more than once.", "Every value needs its own code."),
        ("'%setting%' enthält einen Code mehrmals.", "Jeder Wert braucht einen eigenen Code."),
    ),

    "E236": _message(
        ("'excludedDates.dates' contains '%value%', which is not a date in the format \"YYYY-MM-DD\".",
         "For example: \"2027-12-24\"."),
        ("'excludedDates.dates' enthält '%value%'. Das ist kein Datum im Format \"JJJJ-MM-TT\".",
         "Zum Beispiel: \"2027-12-24\"."),
    ),
    "E237": _message(
        ("'excludedDates.messageDaysBefore' must be a whole number from 0 to 7.",
         "1 sends the message on the day before, 0 on the excluded date itself."),
        ("'excludedDates.messageDaysBefore' muss eine ganze Zahl von 0 bis 7 sein.",
         "1 schickt die Nachricht am Tag davor, 0 am ausgeschlossenen Tag selbst."),
    ),
    "E238": _message(
        ("'excludedDates.messageTime' must be a time in the format \"HH:MM\".",
         "Write it in quotes, e.g. \"18:00\". Without quotes, 18:00 is read as the number 1080."),
        ("'excludedDates.messageTime' muss eine Uhrzeit im Format \"HH:MM\" sein.",
         "Schreibe sie in Anführungszeichen, z. B. \"18:00\". Ohne Anführungszeichen wird 18:00 als Zahl 1080 gelesen."),
    ),

    # -- one survey -------------------------------------------------------------------------------
    "E301": _message(
        ("'surveys' must contain the sections 'start', 'daily' and 'end', each with a list of surveys.",
         "See the config/config.yml that comes with the bot."),
        ("'surveys' muss die Abschnitte 'start', 'daily' und 'end' enthalten, jeweils mit einer Liste von Umfragen.",
         "Siehe die config/config.yml, die mit dem Bot kommt."),
    ),
    "E302": _message(
        ("'surveys' contains the unknown section '%section%'.",
         "Allowed are 'start', 'daily' and 'end', and 'alternative' for surveys that are sent instead of another one."),
        ("'surveys' enthält den unbekannten Abschnitt '%section%'.",
         "Erlaubt sind 'start', 'daily' und 'end' sowie 'alternative' für Umfragen, die statt einer anderen gesendet "
         "werden."),
    ),
    "E303": _message(
        ("'surveys.%section%' must be a list of surveys, each starting with '- name: ...'.",
         "Write a hyphen and a space in front of the first setting of every survey."),
        ("'surveys.%section%' muss eine Liste von Umfragen sein, die jeweils mit '- name: ...' beginnen.",
         "Schreibe einen Bindestrich und ein Leerzeichen vor die erste Einstellung jeder Umfrage."),
    ),
    "E304": _message(
        ("must consist of settings such as 'name', 'url' and 'message'.",
         "See the config/config.yml that comes with the bot."),
        ("Eine Umfrage muss aus Einstellungen wie 'name', 'url' und 'message' bestehen.",
         "Siehe die config/config.yml, die mit dem Bot kommt."),
    ),
    "E305": _message(
        ("'%setting%' cannot be used here.",
         "An alternative survey is sent instead of a daily survey with 'randomisation' and uses the settings of that "
         "survey. Remove '%setting%'."),
        ("'%setting%' ist hier nicht möglich.",
         "Eine alternative Umfrage wird statt einer täglichen Umfrage mit 'randomisation' gesendet und verwendet deren "
         "Einstellungen. Entferne '%setting%'."),
    ),
    "E310": _message(
        ("'name' is missing.", "Every survey needs a unique name, e.g. name: \"morning\"."),
        ("'name' fehlt.", "Jede Umfrage braucht einen eigenen Namen, z. B. name: \"morgens\"."),
    ),
    "E311": _message(
        ("'name' must be at most %maximum% characters long and may only contain letters (a-z, A-Z), digits, '-' and "
         "'_'.", "For example: name: \"morning\"."),
        ("'name' darf höchstens %maximum% Zeichen lang sein und nur Buchstaben (a-z, A-Z), Ziffern, '-' und '_' "
         "enthalten.", "Zum Beispiel: name: \"morgens\"."),
    ),
    "E312": _message(
        ("'url' is missing. It is the link to the survey.",
         "For example: url: \"https://...\". Instead, you can write one 'urlTemplate' for all surveys. For a message "
         "without a link, write url: false."),
        ("'url' fehlt. Das ist der Link zur Umfrage.",
         "Zum Beispiel: url: \"https://...\". Stattdessen kannst du eine 'urlTemplate' für alle Umfragen schreiben. "
         "Für eine Nachricht ohne Link schreibe url: false."),
    ),
    "E313": _message(
        ("'url' must be a link in quotes, or a list with one link per condition.", "For example: url: \"https://...\"."),
        ("'url' muss ein Link in Anführungszeichen sein oder eine Liste mit einem Link pro Bedingung.",
         "Zum Beispiel: url: \"https://...\"."),
    ),
    "E314": _message(
        ("'%setting%' is missing. It is the text sent to the participants.",
         "For example: %setting%: \"Here is your survey:\"."),
        ("'%setting%' fehlt. Das ist der Text, den die Teilnehmenden bekommen.",
         "Zum Beispiel: %setting%: \"Hier ist deine Umfrage:\"."),
    ),
    "E315": _message(
        ("'%setting%' must be a text in quotes.", "For example: %setting%: \"Here is your survey:\"."),
        ("'%setting%' muss ein Text in Anführungszeichen sein.", "Zum Beispiel: %setting%: \"Hier ist deine Umfrage:\"."),
    ),
    "E316": _message(
        ("'surveyCommand' is only available for daily surveys.", "Remove it here."),
        ("'surveyCommand' gibt es nur für tägliche Umfragen.", "Entferne die Einstellung hier."),
    ),
    "E317": _message(
        ("With url: false, participants only get a message, but '%setting%' needs a link.",
         "Add the link as 'url', or remove '%setting%'."),
        ("Mit url: false bekommen Teilnehmende nur eine Nachricht, aber '%setting%' braucht einen Link.",
         "Ergänze den Link als 'url', oder entferne '%setting%'."),
    ),
    "E320": _message(
        ("'randomisation' is only available for daily surveys.", "Remove it here."),
        ("'randomisation' gibt es nur für tägliche Umfragen.", "Entferne die Einstellung hier."),
    ),
    "E321": _message(
        ("'randomisation' must consist of the settings 'mode' and 'probability'.",
         "For example: randomisation: {mode: \"send_or_skip\", probability: 0.5}."),
        ("'randomisation' muss aus den Einstellungen 'mode' und 'probability' bestehen.",
         "Zum Beispiel: randomisation: {mode: \"send_or_skip\", probability: 0.5}."),
    ),
    "E322": _message(
        ("'randomisation.mode' must be \"choose\" (this survey or an alternative one), \"send_or_skip\" (this survey or "
         "nothing) or \"parameter_only\" (always this survey, the link says which version).",
         "There is no default, because the choice depends on the design of your study."),
        ("'randomisation.mode' muss \"choose\" (diese oder eine alternative Umfrage), \"send_or_skip\" (diese Umfrage "
         "oder nichts) oder \"parameter_only\" (immer diese Umfrage, der Link sagt, welche Version) sein.",
         "Es gibt keinen Standardwert, weil die Wahl vom Design deiner Studie abhängt."),
    ),
    "E323": _message(
        ("'randomisation.probability' is missing. It is the probability of w = 1.",
         "Write a number from 0 to 1, e.g. 0.5, or one such number per condition."),
        ("'randomisation.probability' fehlt. Das ist die Wahrscheinlichkeit von w = 1.",
         "Schreibe eine Zahl von 0 bis 1, z. B. 0.5, oder eine solche Zahl pro Bedingung."),
    ),
    "E324": _message(
        ("'randomisation.alternative' must be the name of a survey in 'surveys.alternative'.",
         "It is sent instead of this one if w = 0."),
        ("'randomisation.alternative' muss der Name einer Umfrage in 'surveys.alternative' sein.",
         "Sie wird statt dieser Umfrage gesendet, wenn w = 0 ist."),
    ),
    "E325": _message(
        ("'randomisation.alternative' is only used with mode: \"choose\".", "Remove it or change the mode."),
        ("'randomisation.alternative' wird nur mit mode: \"choose\" verwendet.",
         "Entferne die Einstellung oder ändere den Modus."),
    ),
    "E326": _message(
        ("'surveyCommand' cannot be used together with 'randomisation', because /survey would send the link without a "
         "random draw.", "Use another daily survey for /survey, or remove one of the two settings."),
        ("'surveyCommand' und 'randomisation' passen nicht zusammen, weil /survey den Link ohne Zufallsziehung senden "
         "würde.", "Verwende eine andere tägliche Umfrage für /survey, oder entferne eine der beiden Einstellungen."),
    ),
    "E327": _message(
        ("'randomisation.probability' has no value for condition %conditions%.", "Every condition needs one."),
        ("'randomisation.probability' hat keinen Wert für Bedingung %conditions%.", "Jede Bedingung braucht einen."),
    ),
    "E328": _message(
        ("'randomisation.probability' contains the condition %conditions%.",
         "The conditions of this study are %numbers%."),
        ("'randomisation.probability' enthält die Bedingung %conditions%.",
         "Die Bedingungen dieser Studie sind %numbers%."),
    ),
    "E329": _message(
        ("'randomisation.probability' has %given% values, but the number of conditions of the study is %count%.",
         "Give one value for all conditions or one per condition."),
        ("'randomisation.probability' hat %given% Werte, aber die Anzahl der Bedingungen der Studie ist %count%.",
         "Gib einen Wert für alle Bedingungen an oder einen pro Bedingung."),
    ),
    "E330": _message(
        ("'randomisation.probability' must be a number from 0 to 1, written with a point, e.g. 0.5, or one such number "
         "per condition, e.g. {1: 0.3, 2: 0.6}.", "It is the probability of w = 1."),
        ("'randomisation.probability' muss eine Zahl von 0 bis 1 sein, mit Punkt geschrieben, z. B. 0.5, oder eine "
         "solche Zahl pro Bedingung, z. B. {1: 0.3, 2: 0.6}.", "Das ist die Wahrscheinlichkeit von w = 1."),
    ),
    "E340": _message(
        ("start surveys are sent right after subscribing and have no 'schedule'.",
         "Remove it, or move the survey to 'surveys.daily' or 'surveys.end'."),
        ("Startumfragen werden direkt nach der Anmeldung gesendet und haben keinen 'schedule'.",
         "Entferne ihn, oder verschiebe die Umfrage nach 'surveys.daily' oder 'surveys.end'."),
    ),
    "E341": _message(
        ("'schedule' is missing.", "Daily and end surveys need a schedule that says when they are sent."),
        ("'schedule' fehlt.", "Tägliche und Endumfragen brauchen einen Zeitplan, der sagt, wann sie gesendet werden."),
    ),
    "E342": _message(
        ("'schedule' must consist of settings such as 'surveyDays' and 'times'.",
         "Write one setting per line, indented below 'schedule'."),
        ("'schedule' muss aus Einstellungen wie 'surveyDays' und 'times' bestehen.",
         "Schreibe eine Einstellung pro Zeile, eingerückt unter 'schedule'."),
    ),
    "E343": _message(
        ("'schedule' does not say on which days the survey is sent.",
         "Add 'surveyDays' (days after the subscription, e.g. surveyDays: [1, 2, 3]) or 'dates' (e.g. dates: "
         "[\"2027-03-25\"])."),
        ("'schedule' sagt nicht, an welchen Tagen die Umfrage gesendet wird.",
         "Ergänze 'surveyDays' (Tage nach der Anmeldung, z. B. surveyDays: [1, 2, 3]) oder 'dates' (z. B. dates: "
         "[\"2027-03-25\"])."),
    ),
    "E344": _message(
        ("'schedule' does not say at which times the survey is sent.",
         "Add 'times' (e.g. times: [\"10:00\", \"18:30\"]), 'delayMinutesAfterWakeup' (minutes after the wake-up time) "
         "or 'delayMinutesAfterWorkStart' (minutes after the start of work)."),
        ("'schedule' sagt nicht, zu welchen Zeiten die Umfrage gesendet wird.",
         "Ergänze 'times' (z. B. times: [\"10:00\", \"18:30\"]), 'delayMinutesAfterWakeup' (Minuten nach der "
         "Aufwachzeit) oder 'delayMinutesAfterWorkStart' (Minuten nach dem Arbeitsbeginn)."),
    ),
    "E345": _message(
        ("'schedule.%setting%' is only used with '%needed%'.", "Remove it or change that setting."),
        ("'schedule.%setting%' wird nur mit '%needed%' verwendet.",
         "Entferne die Einstellung oder ändere die andere."),
    ),
    "E346": _message(
        ("'schedule.%setting%' and 'schedule.%other%' cannot be used together.", "Remove one of them."),
        ("'schedule.%setting%' und 'schedule.%other%' passen nicht zusammen.", "Entferne eine der beiden Einstellungen."),
    ),
    "E347": _message(
        ("'schedule.%setting%' is missing.", "For example: %setting%: %example%."),
        ("'schedule.%setting%' fehlt.", "Zum Beispiel: %setting%: %example%."),
    ),
    "E348": _message(
        ("'schedule.%setting%' must be a list with at least one entry.", "For example: %setting%: %example%."),
        ("'schedule.%setting%' muss eine Liste mit mindestens einem Eintrag sein.",
         "Zum Beispiel: %setting%: %example%."),
    ),
    "E349": _message(
        ("'schedule.%setting%' contains %values% more than once.", "Remove the repetition."),
        ("'schedule.%setting%' enthält %values% mehrmals.", "Entferne die Wiederholung."),
    ),
    "E350": _message(
        ("'schedule.surveyDays' must contain whole numbers of at least 0 (0 = day of subscription, 1 = the day after, "
         "...) or ranges such as \"1-7\", but it contains %value%.", "For example: surveyDays: [1, 2, 3]."),
        ("'schedule.surveyDays' muss ganze Zahlen ab 0 enthalten (0 = Tag der Anmeldung, 1 = der Tag danach, ...) oder "
         "Bereiche wie \"1-7\", aber es enthält %value%.", "Zum Beispiel: surveyDays: [1, 2, 3]."),
    ),
    "E351": _message(
        ("'schedule.surveyDays' contains the range %value%.", "Its last day must be at most %maximum%."),
        ("'schedule.surveyDays' enthält den Bereich %value%.", "Der letzte Tag darf höchstens %maximum% sein."),
    ),
    "E352": _message(
        ("'schedule.dates' contains '%value%', which is not a date in the format \"YYYY-MM-DD\".",
         "For example: \"2027-03-25\"."),
        ("'schedule.dates' enthält '%value%'. Das ist kein Datum im Format \"JJJJ-MM-TT\".",
         "Zum Beispiel: \"2027-03-25\"."),
    ),
    "E353": _message(
        ("'schedule.times' contains %value%, which is not a time in the format \"HH:MM\".",
         "Write every time in quotes, e.g. \"18:30\". Without quotes, 18:30 is read as the number 1110."),
        ("'schedule.times' enthält %value%. Das ist keine Uhrzeit im Format \"HH:MM\".",
         "Schreibe jede Uhrzeit in Anführungszeichen, z. B. \"18:30\". Ohne sie wird 18:30 als Zahl 1110 gelesen."),
    ),
    "E354": _message(
        ("'schedule.delayMinutesAfterWorkStart' must be a whole number from 0 to %maximum%, or a list such as "
         "delayMinutesAfterWorkStart: [0, 240].",
         "It says how many minutes after the usual start of work the survey is sent."),
        ("'schedule.delayMinutesAfterWorkStart' muss eine ganze Zahl von 0 bis %maximum% sein oder eine Liste wie "
         "delayMinutesAfterWorkStart: [0, 240].",
         "Sie sagt, wie viele Minuten nach dem üblichen Arbeitsbeginn die Umfrage gesendet wird."),
    ),
    "E355": _message(
        ("'schedule.%setting%' cannot be used when 'delayMinutesAfterWakeup' is a list.",
         "Remove it; the list says how often the survey is sent."),
        ("'schedule.%setting%' ist nicht möglich, wenn 'delayMinutesAfterWakeup' eine Liste ist.",
         "Entferne die Einstellung; die Liste sagt, wie oft die Umfrage gesendet wird."),
    ),
    "E356": _message(
        ("'schedule.delayMinutesAfterWakeup' must contain whole numbers greater than 0, e.g. delayMinutesAfterWakeup: "
         "[30, 150].",
         "It says how many minutes after the wake-up time the survey is sent; with a list it is sent several times a "
         "day."),
        ("'schedule.delayMinutesAfterWakeup' muss ganze Zahlen über 0 enthalten, z. B. delayMinutesAfterWakeup: "
         "[30, 150].",
         "Sie sagen, wie viele Minuten nach der Aufwachzeit die Umfrage gesendet wird; mit einer Liste kommt sie "
         "mehrmals am Tag."),
    ),
    "E357": _message(
        ("'schedule.surveysPerDay' must be a whole number greater than 0.",
         "Better: write a list, e.g. delayMinutesAfterWakeup: [30, 150], and remove 'surveysPerDay'."),
        ("'schedule.surveysPerDay' muss eine ganze Zahl über 0 sein.",
         "Besser: Schreibe eine Liste, z. B. delayMinutesAfterWakeup: [30, 150], und entferne 'surveysPerDay'."),
    ),
    "E358": _message(
        ("'schedule.delayMinutesBetweenSurveys' must be a whole number greater than 0. It is needed when "
         "'surveysPerDay' is more than 1.",
         "Better: write a list, e.g. delayMinutesAfterWakeup: [30, 150], and remove both settings."),
        ("'schedule.delayMinutesBetweenSurveys' muss eine ganze Zahl über 0 sein. Sie wird gebraucht, wenn "
         "'surveysPerDay' größer als 1 ist.",
         "Besser: Schreibe eine Liste, z. B. delayMinutesAfterWakeup: [30, 150], und entferne beide Einstellungen."),
    ),
    "E359": _message(
        ("'schedule.randomTimeShiftMinutes' must be a whole number of at least 0.",
         "It says by how many minutes a survey can be sent earlier or later at random."),
        ("'schedule.randomTimeShiftMinutes' muss eine ganze Zahl ab 0 sein.",
         "Sie sagt, um wie viele Minuten eine Umfrage zufällig früher oder später gesendet werden kann."),
    ),
    "E361": _message(
        ("'schedule.weekdays' must be weekdays such as \"Mon-Fri\" or [\"Mon\", \"Wed\"], or \"workingDays\" for the days "
         "the participant chooses when subscribing, but it contains %value%.",
         "Write the days in English or German."),
        ("'schedule.weekdays' muss Wochentage wie \"Mo-Fr\" oder [\"Mo\", \"Mi\"] enthalten, oder \"workingDays\" für die "
         "Tage, die Teilnehmende bei der Anmeldung wählen, aber es enthält %value%.",
         "Schreibe die Tage auf Deutsch oder Englisch."),
    ),
    "E362": _message(
        ("'schedule.countOnlyMatchingDays' is only used with 'weekdays'.", "Add 'weekdays', or remove it."),
        ("'schedule.countOnlyMatchingDays' wird nur mit 'weekdays' verwendet.",
         "Ergänze 'weekdays', oder entferne die Einstellung."),
    ),
    "E363": _message(
        ("'schedule.countOnlyMatchingDays' is only used with 'surveyDays', because 'dates' are not counted.",
         "Remove it."),
        ("'schedule.countOnlyMatchingDays' wird nur mit 'surveyDays' verwendet, weil 'dates' nicht gezählt werden.",
         "Entferne die Einstellung."),
    ),
    "E364": _message(
        ("this survey is never sent, because none of the 'dates' is on one of the 'weekdays'.",
         "Change the dates or the weekdays."),
        ("Diese Umfrage wird nie gesendet, weil keines der 'dates' auf einen der 'weekdays' fällt.",
         "Ändere die Daten oder die Wochentage."),
    ),
    "E370": _message(
        ("'linkDeletion' must consist of settings such as 'deleteDelayMinutes'.",
         "Write one setting per line, indented below 'linkDeletion'."),
        ("'linkDeletion' muss aus Einstellungen wie 'deleteDelayMinutes' bestehen.",
         "Schreibe eine Einstellung pro Zeile, eingerückt unter 'linkDeletion'."),
    ),
    "E371": _message(
        ("'linkDeletion.deleteAtNewLink' is only available for daily and end surveys, because a start survey is sent "
         "only once.", "Remove it here."),
        ("'linkDeletion.deleteAtNewLink' gibt es nur für tägliche und Endumfragen, weil eine Startumfrage nur einmal "
         "gesendet wird.", "Entferne die Einstellung hier."),
    ),
    "E372": _message(
        ("'linkDeletion.deleteAtSubscriptionDeadline' is only available for start surveys.", "Remove it here."),
        ("'linkDeletion.deleteAtSubscriptionDeadline' gibt es nur für Startumfragen.", "Entferne die Einstellung hier."),
    ),
    "E373": _message(
        ("'linkDeletion.deleteDelayMinutes' must be a whole number of at least %minimum%.",
         "It says how many minutes after sending the link is deleted."),
        ("'linkDeletion.deleteDelayMinutes' muss eine ganze Zahl ab %minimum% sein.",
         "Sie sagt, wie viele Minuten nach dem Senden der Link gelöscht wird."),
    ),
    "E380": _message(
        ("'reminder' must consist of settings such as 'delayHours' and 'message'.",
         "Write one setting per line, indented below 'reminder'."),
        ("'reminder' muss aus Einstellungen wie 'delayHours' und 'message' bestehen.",
         "Schreibe eine Einstellung pro Zeile, eingerückt unter 'reminder'."),
    ),
    "E381": _message(
        ("'reminder.delayHours' must be a whole number greater than 0.",
         "It says how many hours after the link the reminder is sent. For minutes, write 'delayMinutes' instead."),
        ("'reminder.delayHours' muss eine ganze Zahl über 0 sein.",
         "Sie sagt, wie viele Stunden nach dem Link die Erinnerung gesendet wird. Für Minuten schreibe stattdessen "
         "'delayMinutes'."),
    ),
    "E382": _message(
        ("'reminder.delayMinutes' must be a whole number greater than 0.",
         "It says how many minutes after the link the reminder is sent."),
        ("'reminder.delayMinutes' muss eine ganze Zahl über 0 sein.",
         "Sie sagt, wie viele Minuten nach dem Link die Erinnerung gesendet wird."),
    ),
    "E383": _message(
        ("'reminder.delayHours' and 'reminder.delayMinutes' cannot be used together.",
         "Remove one of them. For one and a half hours, write delayMinutes: 90."),
        ("'reminder.delayHours' und 'reminder.delayMinutes' passen nicht zusammen.",
         "Entferne eine der beiden Einstellungen. Für eineinhalb Stunden schreibe delayMinutes: 90."),
    ),

    # -- settings that do not fit together ----------------------------------------------------------
    "E401": _message(
        ("the subscription start date is after the subscription deadline.",
         "Correct 'subscription_start_date' or 'subscription_deadline'."),
        ("Der Beginn der Anmeldung liegt nach ihrem Ende.",
         "Korrigiere 'subscription_start_date' oder 'subscription_deadline'."),
    ),
    "E404": _message(
        ("'problemReports' needs the command /help, which shows the button for reporting a problem.",
         "Remove 'help.helpEnabled: false' or 'problemReports'."),
        ("'problemReports' braucht den Befehl /help, der den Knopf zum Melden eines Problems zeigt.",
         "Entferne 'help.helpEnabled: false' oder 'problemReports'."),
    ),
    "E405": _message(
        ("'problemReports.allowScreenshots' needs 'problemReports.groupId'.",
         "Screenshots are only passed on to the group and not stored. Add the group, or remove the setting."),
        ("'problemReports.allowScreenshots' braucht 'problemReports.groupId'.",
         "Screenshots werden nur an die Gruppe weitergegeben und nicht gespeichert. Ergänze die Gruppe, oder entferne "
         "die Einstellung."),
    ),
    "E408": _message(
        ("'studyGroup' needs the ID of the Telegram group of the study team.",
         "Add 'groupId' to the block 'studyGroup' or 'problemReports'. To find the ID, start the bot without this block "
         "and add it to the group: the log then shows it."),
        ("'studyGroup' braucht die ID der Telegram-Gruppe des Studienteams.",
         "Ergänze 'groupId' im Block 'studyGroup' oder 'problemReports'. Um die ID zu finden, starte den Bot ohne diesen "
         "Block und füge ihn der Gruppe hinzu: Das Log zeigt sie dann."),
    ),
    "E411": _message(
        ("'surveys.start' needs at least one survey.", "Its link is sent right after subscribing."),
        ("'surveys.start' braucht mindestens eine Umfrage.", "Ihr Link wird direkt nach der Anmeldung gesendet."),
    ),
    "E412": _message(
        ("'surveys' needs at least one daily or end survey in 'surveys.daily' or 'surveys.end'.",
         "Add a survey with a schedule."),
        ("'surveys' braucht mindestens eine tägliche oder Endumfrage in 'surveys.daily' oder 'surveys.end'.",
         "Ergänze eine Umfrage mit Zeitplan."),
    ),
    "E413": _message(
        ("The survey name '%name%' is used twice (in '%first%' and '%second%').", "Every survey needs its own name."),
        ("Der Umfragename '%name%' kommt zweimal vor (in '%first%' und '%second%').",
         "Jede Umfrage braucht einen eigenen Namen."),
    ),
    "E414": _message(
        ("'surveyCommand: true' is set for several daily surveys (%names%).",
         "/survey can only send the link of one survey."),
        ("'surveyCommand: true' steht bei mehreren täglichen Umfragen (%names%).",
         "/survey kann nur den Link einer Umfrage senden."),
    ),
    "E421": _message(
        ("Survey '%name%' has %given% urls, but 'conditions.count' is %count%.",
         "Give it one url for all conditions or a list with %count% urls, one per condition."),
        ("Die Umfrage '%name%' hat %given% Links, aber 'conditions.count' ist %count%.",
         "Gib ihr einen Link für alle Bedingungen oder eine Liste mit %count% Links, einen pro Bedingung."),
    ),
    "E423": _message(
        ("The surveys have different numbers of urls (%details%).",
         "Give every survey either one url for all conditions or one url per condition, the same number in every "
         "survey."),
        ("Die Umfragen haben unterschiedlich viele Links (%details%).",
         "Gib jeder Umfrage entweder einen Link für alle Bedingungen oder einen pro Bedingung, in jeder Umfrage gleich "
         "viele."),
    ),
    "E424": _message(
        ("'urlTemplate' must contain '{survey}', because it is used for several surveys (%names%), which would all have "
         "the same link.", "The bot replaces it with the name of the survey."),
        ("'urlTemplate' muss '{survey}' enthalten, weil sie für mehrere Umfragen gilt (%names%), die sonst alle "
         "denselben Link hätten.", "Der Bot ersetzt es durch den Namen der Umfrage."),
    ),
    "E425": _message(
        ("A url contains '{condition}', but the study has only one condition.",
         "Remove it, or add the block 'conditions' with the number of conditions, e.g. conditions: {count: 2}."),
        ("Ein Link enthält '{condition}', aber die Studie hat nur eine Bedingung.",
         "Entferne es, oder ergänze den Block 'conditions' mit der Anzahl der Bedingungen, z. B. conditions: "
         "{count: 2}."),
    ),
    "E431": _message(
        ("Survey '%name%': there is no survey '%alternative%' in 'surveys.alternative'.",
         "Add it there with 'name', 'url' and 'message'. It is sent if w = 0."),
        ("Umfrage '%name%': In 'surveys.alternative' gibt es keine Umfrage '%alternative%'.",
         "Ergänze sie dort mit 'name', 'url' und 'message'. Sie wird gesendet, wenn w = 0 ist."),
    ),
    "E432": _message(
        ("The survey '%name%' in 'surveys.alternative' is never sent.",
         "Write its name into 'randomisation.alternative' of a daily survey, or remove it."),
        ("Die Umfrage '%name%' in 'surveys.alternative' wird nie gesendet.",
         "Schreibe ihren Namen in 'randomisation.alternative' einer täglichen Umfrage, oder entferne sie."),
    ),
    "E433": _message(
        ("Url '%url%' of survey '%name%' must contain '{within}', because with mode: \"parameter_only\" the survey tool "
         "only learns the result of the randomisation from the link.", "Add it, e.g. &w={within}."),
        ("Der Link '%url%' der Umfrage '%name%' muss '{within}' enthalten, weil das Umfragetool mit mode: "
         "\"parameter_only\" das Ergebnis der Ziehung nur aus dem Link erfährt.", "Ergänze es, z. B. &w={within}."),
    ),
    "E434": _message(
        ("The url of survey '%name%' contains '%placeholder%', but the survey has no 'randomisation'.",
         "Remove the placeholder, or add the block 'randomisation' to the survey."),
        ("Der Link der Umfrage '%name%' enthält '%placeholder%', aber die Umfrage hat keine 'randomisation'.",
         "Entferne den Platzhalter, oder ergänze bei der Umfrage den Block 'randomisation'."),
    ),
    "E441": _message(
        ("'schedule.randomTimeShiftMinutes' is %shift%, but two dates of this survey are only %gap% minutes apart, so "
         "the later one could be sent first.", "Use at most %maximum%."),
        ("'schedule.randomTimeShiftMinutes' ist %shift%, aber zwei Termine dieser Umfrage liegen nur %gap% Minuten "
         "auseinander. Der spätere könnte also zuerst gesendet werden.", "Verwende höchstens %maximum%."),
    ),
    "E442": _message(
        ("'schedule.randomTimeShiftMinutes' is %shift%, but the survey at %time% could be sent on the day before or "
         "after.", "Use a smaller shift or other times."),
        ("'schedule.randomTimeShiftMinutes' ist %shift%, aber die Umfrage um %time% könnte dann am Tag davor oder "
         "danach gesendet werden.", "Verwende eine kleinere Verschiebung oder andere Zeiten."),
    ),
    "E443": _message(
        ("'schedule.randomTimeShiftMinutes' is %shift%, but the survey %delay% minutes after the wake-up time or start "
         "of work could be sent before it, and even on the day before. The numbers in '%setting%' must be at least "
         "%shift%.", "Use a smaller shift or other times."),
        ("'schedule.randomTimeShiftMinutes' ist %shift%, aber die Umfrage %delay% Minuten nach der Aufwachzeit oder dem "
         "Arbeitsbeginn könnte davor gesendet werden, sogar am Tag davor. Die Zahlen in '%setting%' müssen mindestens "
         "%shift% sein.", "Verwende eine kleinere Verschiebung oder andere Zeiten."),
    ),
    "E451": _message(
        ("Url '%url%' contains '%written%'.", "Write '%placeholder%' exactly like this to insert %meaning%."),
        ("Der Link '%url%' enthält '%written%'.",
         "Schreibe '%placeholder%' genau so, um %meaning% einzusetzen."),
    ),
    "E452": _message(
        ("A url contains the placeholder '{participant}', but 'useParticipantNumbers' is false.",
         "Remove 'useParticipantNumbers' to use participant numbers, or remove the placeholder."),
        ("Ein Link enthält den Platzhalter '{participant}', aber 'useParticipantNumbers' ist false.",
         "Entferne 'useParticipantNumbers', um Teilnehmernummern zu verwenden, oder entferne den Platzhalter."),
    ),
    "E453": _message(
        ("Url '%url%' must contain '{participant}', because another url contains it.",
         "Otherwise, these answers could not be matched to a participant. Add it, e.g. &r={participant}."),
        ("Der Link '%url%' muss '{participant}' enthalten, weil ein anderer Link es enthält.",
         "Sonst können diese Antworten keiner Person zugeordnet werden. Ergänze es, z. B. &r={participant}."),
    ),
    "E454": _message(
        ("Url '%url%' must contain '{participant}', because 'useParticipantNumbers' is true.",
         "Add it, e.g. &r={participant}, or remove 'useParticipantNumbers'."),
        ("Der Link '%url%' muss '{participant}' enthalten, weil 'useParticipantNumbers' true ist.",
         "Ergänze es, z. B. &r={participant}, oder entferne 'useParticipantNumbers'."),
    ),

    # -- warnings -------------------------------------------------------------------------------------
    "W101": _message(
        ("'%setting%' is in the same block twice, also in line %other%. Only the last one counts.",
         "Remove one of the two."),
        ("'%setting%' steht zweimal im selben Block, auch in Zeile %other%. Nur die letzte Angabe zählt.",
         "Entferne eine der beiden."),
    ),
    "W201": _message(
        ("'linkDeletion.deleteDelayMinutes' is %limit% minutes (48 hours) or more. Telegram only allows bots to delete "
         "messages within 48 hours, so these links will not be deleted.", "Use a smaller number."),
        ("'linkDeletion.deleteDelayMinutes' beträgt %limit% Minuten (48 Stunden) oder mehr. Bots dürfen Nachrichten in "
         "Telegram nur innerhalb von 48 Stunden löschen, diese Links werden also nicht gelöscht.",
         "Verwende eine kleinere Zahl."),
    ),
    "W202": _message(
        ("Start links sent more than 48 hours before the subscription deadline (%deadline%) cannot be deleted at the "
         "deadline, because Telegram only allows bots to delete messages within 48 hours.",
         "Use 'deleteDelayMinutes' with less than 2880 to delete them earlier."),
        ("Startlinks, die mehr als 48 Stunden vor dem Ende der Anmeldung (%deadline%) gesendet wurden, können dann nicht "
         "gelöscht werden, weil Bots Nachrichten in Telegram nur innerhalb von 48 Stunden löschen dürfen.",
         "Verwende 'deleteDelayMinutes' mit weniger als 2880, um sie früher zu löschen."),
    ),
    "W203": _message(
        ("Survey links overlap: with the current 'linkDeletion' settings of the surveys, some links are still shown when "
         "the next link arrives (%details%). (Calculated for a participant who subscribes at the wake-up time they "
         "enter; random time shifts are not included.)",
         "If every link should disappear before the next one is sent, set 'deleteOldLinksBeforeNewLink: true'. If the "
         "overlap is intended, ignore this warning."),
        ("Umfrage-Links überschneiden sich: Mit den jetzigen Einstellungen in 'linkDeletion' sind manche Links noch zu "
         "sehen, wenn der nächste kommt (%details%). (Berechnet für eine Person, die sich zu ihrer Aufwachzeit anmeldet; "
         "ohne zufällige Verschiebungen.)",
         "Wenn jeder Link verschwinden soll, bevor der nächste kommt, schreibe 'deleteOldLinksBeforeNewLink: true'. "
         "Wenn die Überschneidung gewollt ist, ignoriere diese Warnung."),
    ),
    "W301": _message(
        ("'schedule.randomTimeShiftMinutes' is %shift%, but the dates of this survey are partly only %gap% minutes "
         "apart. A link can therefore come before the one of an earlier date.",
         "With at most %maximum%, this cannot happen."),
        ("'schedule.randomTimeShiftMinutes' ist %shift%, aber die Termine dieser Umfrage liegen teilweise nur %gap% "
         "Minuten auseinander. Ein Link kann also vor dem eines früheren Termins kommen.",
         "Mit höchstens %maximum% kann das nicht passieren."),
    ),
    "W302": _message(
        ("The end survey '%end%' can come before the last link of '%daily%', because '%daily%' counts only matching "
         "days, which makes the study longer.",
         "Use the same 'weekdays' and 'countOnlyMatchingDays: true' for both, or a later day."),
        ("Die Endumfrage '%end%' kann vor dem letzten Link von '%daily%' kommen, weil '%daily%' nur passende Tage zählt "
         "und die Studie dadurch länger dauert.",
         "Verwende für beide dieselben 'weekdays' und 'countOnlyMatchingDays: true', oder einen späteren Tag."),
    ),
    "W303": _message(
        ("Some survey links contain {prompt}, but not those of %names%. The answers to these surveys can only be "
         "connected with the delivery protocol by participant number and time.",
         "Add {prompt} to these links, too. If this is intended, ignore this warning."),
        ("Manche Umfrage-Links enthalten {prompt}, aber nicht die von %names%. Die Antworten auf diese Umfragen lassen "
         "sich nur über Teilnehmernummer und Zeit mit dem Versandprotokoll verbinden.",
         "Ergänze {prompt} auch in diesen Links. Wenn es so gewollt ist, ignoriere diese Warnung."),
    ),
    "W304": _message(
        ("'randomisationSeed' is set, so the random draws can be predicted.",
         "Remove it before a real study; it is only meant for tests."),
        ("'randomisationSeed' ist gesetzt, die Zufallsziehungen sind also vorhersagbar.",
         "Entferne die Einstellung vor einer echten Studie; sie ist nur für Tests gedacht."),
    ),
    "W305": _message(
        ("'participantChanges.wakeupTime' has no effect, because no survey depends on the wake-up time.",
         "Participants do not see the command /wakeup. Remove the setting, or use 'delayMinutesAfterWakeup' in a survey."),
        ("'participantChanges.wakeupTime' hat keine Wirkung, weil keine Umfrage von der Aufwachzeit abhängt.",
         "Teilnehmende sehen den Befehl /wakeup nicht. Entferne die Einstellung, oder verwende "
         "'delayMinutesAfterWakeup' in einer Umfrage."),
    ),
    "W306": _message(
        ("'participantChanges.workingDays' has no effect, because no survey depends on the working days.",
         "Participants do not see the command /workingdays. Remove the setting, or use 'weekdays: \"workingDays\"' in a "
         "survey."),
        ("'participantChanges.workingDays' hat keine Wirkung, weil keine Umfrage von den Arbeitstagen abhängt.",
         "Teilnehmende sehen den Befehl /workingdays nicht. Entferne die Einstellung, oder verwende "
         "'weekdays: \"workingDays\"' in einer Umfrage."),
    ),
    "W307": _message(
        ("'participantChanges.workStart' has no effect, because no survey depends on the start of work.",
         "Participants do not see the command /workstart. Remove the setting, or use 'delayMinutesAfterWorkStart' in a "
         "survey."),
        ("'participantChanges.workStart' hat keine Wirkung, weil keine Umfrage vom Arbeitsbeginn abhängt.",
         "Teilnehmende sehen den Befehl /workstart nicht. Entferne die Einstellung, oder verwende "
         "'delayMinutesAfterWorkStart' in einer Umfrage."),
    ),
    "W308": _message(
        ("'excludedDates.%setting%' has no effect without 'excludedDates.message'.",
         "Add the text of the message, or remove the setting. Without a message, participants are not told about the "
         "dates."),
        ("'excludedDates.%setting%' hat ohne 'excludedDates.message' keine Wirkung.",
         "Ergänze den Text der Nachricht, oder entferne die Einstellung. Ohne Nachricht erfahren Teilnehmende nichts von "
         "den Tagen."),
    ),
}

# What the bot inserts for a placeholder in the links, for E451
PLACEHOLDER_MEANING = {
    "en": {
        "{participant}": "the participant's number",
        "{prompt}": "the prompt ID, which is different for every link",
        "{survey}": "the name of the survey",
        "{condition}": "the participant's condition",
        "{within}": "the result of the randomisation within the person",
        "{probability}": "the probability of the randomisation within the person",
    },
    "de": {
        "{participant}": "die Teilnehmernummer",
        "{prompt}": "die Prompt-ID, die bei jedem Link anders ist,",
        "{survey}": "den Namen der Umfrage",
        "{condition}": "die Bedingung der Person",
        "{within}": "das Ergebnis der Ziehung innerhalb der Person",
        "{probability}": "die Wahrscheinlichkeit der Ziehung innerhalb der Person",
    },
}

SURVEY_KINDS = {
    "en": {"start": "start survey '%s'", "daily": "daily survey '%s'", "end": "end survey '%s'",
           "alternative": "alternative survey '%s'"},
    "de": {"start": "Startumfrage '%s'", "daily": "tägliche Umfrage '%s'", "end": "Endumfrage '%s'",
           "alternative": "alternative Umfrage '%s'"},
}

# Words around the messages
WORDS = {
    "en": {
        "contains_errors": "The bot could not be started because the config file %file% contains errors:",
        "contains_warnings": "Hints about the config file %file%. The bot runs anyway:",
        "line": "line %line%",
        "column": "column %column%",
        "fix": "How to fix it:",
        "causes": "Possible causes:",
        "not_started": "The bot could not be started.",
        "survey": "Survey '%name%' in 'surveys.%section%'",
        "survey_number": "Survey %name% in 'surveys.%section%'",
    },
    "de": {
        "contains_errors": "Der Bot konnte nicht gestartet werden, weil die Config-Datei %file% Fehler enthält:",
        "contains_warnings": "Hinweise zur Config-Datei %file%. Der Bot läuft trotzdem:",
        "line": "Zeile %line%",
        "column": "Spalte %column%",
        "fix": "So behebst du es:",
        "causes": "Mögliche Ursachen:",
        "not_started": "Der Bot konnte nicht gestartet werden.",
        "survey": "Umfrage '%name%' in 'surveys.%section%'",
        "survey_number": "Umfrage %name% in 'surveys.%section%'",
    },
}

_VALUE = re.compile(r"%(\w+)%")


def fill(text: str, values: dict[str, object]) -> str:
    """
    Replace every '%name%' of a text.
    """
    return _VALUE.sub(lambda match: str(values[match.group(1)]), text)


class ConfigProblem(str):
    """
    An error or a warning about the config. As a text, it is the English message.
    """
    code: str
    path: tuple[str | int, ...]     # where it is, e.g. ("surveys", "daily", 0, "schedule", "times")
    values: dict[str, object]
    survey: str | None              # name of the survey, or its number if it has none

    def __new__(cls, code: str, path: str | tuple[str | int, ...] = (), survey: str | None = None,
                **values: object) -> ConfigProblem:
        """
        :param path: a tuple as above, or the names with points: "conditions.count"
        """
        path = tuple(path.split(".")) if isinstance(path, str) else tuple(path)
        problem = super().__new__(cls, _describe(code, path, survey, values, DEFAULT_LANGUAGE))
        problem.code, problem.path, problem.survey, problem.values = code, path, survey, values
        return problem

    def describe(self, language: str) -> str:
        """
        The message in the language of the config, without its code.
        """
        return _describe(self.code, self.path, self.survey, self.values, language)

    @property
    def is_warning(self) -> bool:
        return self.code.startswith("W")


def _describe(code: str, path: tuple, survey: str | None, values: dict[str, object], language: str) -> str:
    text = MESSAGES[code][language]
    if "placeholder" in values:
        values = {**values, "meaning": PLACEHOLDER_MEANING[language].get(values["placeholder"], "")}
    message = fill(f"{text.problem} {text.fix}".strip(), values)
    if survey is None:
        return message[:1].upper() + message[1:]
    words = WORDS[language]["survey_number" if survey.isdigit() and path[2:3] == (int(survey) - 1,) else "survey"]
    return fill(words, {"name": survey, "section": path[1]}) + ": " + message
