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

Texts the bot sends to participants when the config does not contain them.

The setting 'language' chooses the language. Every single text can be replaced in the 'texts'
and 'help' blocks of the config or in the 'reminder' of a survey.
"""
from __future__ import annotations

DEFAULT_LANGUAGE = "en"

# The bot adds the expected format to subscribe_wakeup_time, subscribe_work_start and
# subscribe_timezone, e.g. " (HH:MM)", its own date and time to subscribe_timezone_confirm, and the
# new values to wakeup_time_changed, working_days_changed, work_start_changed and time_zone_changed.
# weekday_names are the buttons below subscribe_working_days, from Monday to Sunday.
DEFAULT_TEXTS: dict[str, dict[str, str]] = {
    "en": {
        "welcome": "Welcome to the survey bot.",
        "subscribe_early": "Sorry, the survey has not started yet.",
        "subscribe_late": "Sorry, the survey has already started.",
        "subscribe_already": "Sorry, you are already subscribed.",
        "subscribe_max_participants": "Sorry, the maximum number of participants has been reached.",
        "subscribe_wakeup_time": "Please tell me your wakeup time in the format",
        "wakeup_time_example": "If you get up at 7 o'clock, for example, please write 07:00.",
        "subscribe_working_days": "On which days do you usually work? Tap all of these days, then tap Done.",
        "working_days_done": "Done",
        "working_days_missing": "Please choose at least one day.",
        "weekday_names": "Mon, Tue, Wed, Thu, Fri, Sat, Sun",
        "subscribe_work_start": "At what time do you usually start work? Please answer in the format",
        "work_start_example": "If you start work at 9 o'clock, for example, please write 09:00.",
        "subscribe_timezone_confirm": "Is this the date and time on your clock right now?",
        "timezone_yes": "Yes",
        "timezone_no": "No",
        "subscribe_timezone": "Please tell me your current date and time in the format",
        "wakeup_time_changed": "Your new wake-up time has been saved. It applies from the next time you wake up.",
        "working_days_changed": "Your new working days have been saved. They apply from tomorrow on.",
        "work_start_changed": "Your new start of work has been saved. It applies from the next time you start work.",
        "time_zone_changed": "Your date and time have been saved. From now on, the surveys come at the usual times on "
                             "your clock.",
        "change_cancel": "Cancel",
        "unsubscribe": "You will no longer get reminders for surveys.",
        "unsubscribed_by_team": "The study team has ended your participation. You will not get any more surveys. "
                                "If you have questions, please contact the study team.",
        "survey_reply": "Here is your survey link.",
        "survey_not_subscribed": "You are not subscribed yet. Please send /subscribe first.",
        "unknown_message": "Sorry, I cannot do anything with this message. I am only here to send out the "
                           "questionnaires. If you have any questions, please contact the authors of the study.",
        "reminderYes": "Yes",
        "reminderNo": "No",
        "problem_button": "Report a technical problem",
        "problem_ask": "What does not work? Please describe the problem in one message. The study team receives it "
                       "with your participant number, but without your name.",
        "problem_ask_screenshot": "You can also send a screenshot. Please make sure that it shows nothing personal.",
        "problem_cancel": "Cancel",
        "problem_text_only": "Please describe the problem in words. I cannot pass on this kind of message.",
        "problem_thanks": "Thank you. Your report has been saved for the study team.",
        "problem_limit": "You have already sent several reports today. Please try again tomorrow.",
        "problem_answer": "Answer from the study team to your report:",
    },
    "de": {
        "welcome": "Willkommen beim Umfrage-Bot.",
        "subscribe_early": "Die Anmeldung ist noch nicht geöffnet.",
        "subscribe_late": "Die Anmeldung ist bereits geschlossen.",
        "subscribe_already": "Du bist bereits angemeldet.",
        "subscribe_max_participants": "Leider sind keine Plätze mehr frei.",
        "subscribe_wakeup_time": "Bitte gib deine Aufwachzeit ein, im Format",
        "wakeup_time_example": "Wenn du zum Beispiel um 7 Uhr aufstehst, schreibe bitte 07:00.",
        "subscribe_working_days": "An welchen Tagen arbeitest du normalerweise? Tippe alle diese Tage an und dann "
                                  "auf Fertig.",
        "working_days_done": "Fertig",
        "working_days_missing": "Bitte wähle mindestens einen Tag aus.",
        "weekday_names": "Mo, Di, Mi, Do, Fr, Sa, So",
        "subscribe_work_start": "Um wie viel Uhr beginnst du normalerweise mit der Arbeit? Bitte antworte im Format",
        "work_start_example": "Wenn du zum Beispiel um 9 Uhr anfängst zu arbeiten, schreibe bitte 09:00.",
        "subscribe_timezone_confirm": "Zeigt deine Uhr gerade dieses Datum und diese Uhrzeit?",
        "timezone_yes": "Ja",
        "timezone_no": "Nein",
        "subscribe_timezone": "Bitte gib dein aktuelles Datum und deine aktuelle Uhrzeit ein, im Format",
        "wakeup_time_changed": "Deine neue Aufwachzeit ist gespeichert. Sie gilt ab dem nächsten Mal, wenn du "
                               "aufwachst.",
        "working_days_changed": "Deine neuen Arbeitstage sind gespeichert. Sie gelten ab morgen.",
        "work_start_changed": "Dein neuer Arbeitsbeginn ist gespeichert. Er gilt ab dem nächsten Mal, wenn du anfängst "
                              "zu arbeiten.",
        "time_zone_changed": "Dein Datum und deine Uhrzeit sind gespeichert. Die Umfragen kommen ab jetzt zu den "
                             "gewohnten Zeiten auf deiner Uhr.",
        "change_cancel": "Abbrechen",
        "unsubscribe": "Du bist abgemeldet und bekommst keine Umfragen mehr.",
        "unsubscribed_by_team": "Das Studienteam hat deine Teilnahme beendet. Du bekommst keine Umfragen mehr. "
                                "Wenn du Fragen hast, wende dich bitte an das Studienteam.",
        "survey_reply": "Hier ist dein Umfrage-Link.",
        "survey_not_subscribed": "Du bist noch nicht angemeldet. Bitte sende zuerst /subscribe.",
        "unknown_message": "Mit dieser Nachricht kann ich leider nichts anfangen. Ich bin nur dazu da, die "
                           "Fragebögen zu verschicken. Bei Fragen wende dich bitte an die Verantwortlichen der Studie.",
        "reminderYes": "Ja",
        "reminderNo": "Nein",
        "problem_button": "Technisches Problem melden",
        "problem_ask": "Was funktioniert nicht? Bitte beschreibe das Problem in einer Nachricht. Das Studienteam "
                       "bekommt sie mit deiner Teilnehmernummer, aber ohne deinen Namen.",
        "problem_ask_screenshot": "Du kannst auch einen Screenshot schicken. Bitte achte darauf, dass darauf nichts "
                                  "Persönliches zu sehen ist.",
        "problem_cancel": "Abbrechen",
        "problem_text_only": "Bitte beschreibe das Problem in Worten. Diese Art von Nachricht kann ich nicht "
                             "weitergeben.",
        "problem_thanks": "Danke. Deine Meldung wurde für das Studienteam gespeichert.",
        "problem_limit": "Du hast heute schon mehrere Meldungen geschickt. Bitte versuche es morgen wieder.",
        "problem_answer": "Antwort des Studienteams auf deine Meldung:",
    },
}

DEFAULT_HELP_TEXTS: dict[str, dict[str, str]] = {
    "en": {
        "help_text": "Here are all available commands:\n"
                     "/subscribe - activates the reminder service\n"
                     "/unsubscribe - deactivates the reminder service",
        "surveyCommandHelp": "\n/survey - sends you a survey link",
    },
    "de": {
        "help_text": "Verfügbare Befehle:\n"
                     "/subscribe - zur Studie anmelden\n"
                     "/unsubscribe - von der Studie abmelden",
        "surveyCommandHelp": "\n/survey - Umfrage-Link anfordern",
    },
}

DEFAULT_REMINDER_MESSAGES: dict[str, str] = {
    "en": "Have you already filled out the survey?",
    "de": "Hast du die Umfrage schon ausgefüllt?",
}

LANGUAGES = tuple(DEFAULT_TEXTS)

# The format the bot adds to subscribe_timezone. {} stands for the date and time of the computer.
TIMEZONE_FORMATS: dict[str, str] = {
    "en": "(DD.MM.YYYY HH:MM, e.g. {})",
    "de": "(TT.MM.JJJJ HH:MM, z. B. {})",
}

# The answer to commands in a group. {} stands for the user name of the bot.
GROUP_COMMAND_ANSWERS: dict[str, str] = {
    "en": "This only works in a private chat with me: https://t.me/{}",
    "de": "Das geht nur im privaten Chat mit mir: https://t.me/{}",
}

# The line about /export in the answer to /help, only for the people who can use it
EXPORT_COMMAND_HELP: dict[str, str] = {
    "en": "\n/export - sends you the files for the data analysis",
    "de": "\n/export - Dateien für die Datenanalyse anfordern",
}

# The commands in the menu of Telegram, unless @BotFather has other descriptions for them.
COMMAND_DESCRIPTIONS: dict[str, dict[str, str]] = {
    "en": {
        "subscribe": "Take part in the study",
        "survey": "Get a survey link",
        "wakeup": "Change your wake-up time",
        "workingdays": "Change your working days",
        "workstart": "Change your start of work",
        "timezone": "Change your time zone",
        "problem": "Report a technical problem",
        "help": "Show all commands",
        "unsubscribe": "Leave the study",
    },
    "de": {
        "subscribe": "Zur Studie anmelden",
        "survey": "Umfrage-Link anfordern",
        "wakeup": "Aufwachzeit ändern",
        "workingdays": "Arbeitstage ändern",
        "workstart": "Arbeitsbeginn ändern",
        "timezone": "Zeitzone ändern",
        "problem": "Technisches Problem melden",
        "help": "Alle Befehle anzeigen",
        "unsubscribe": "Von der Studie abmelden",
    },
}
