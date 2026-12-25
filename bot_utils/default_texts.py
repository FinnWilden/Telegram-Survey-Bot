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

# The bot adds the expected format to subscribe_wakeup_time, subscribe_work_start, subscribe_timezone
# and subscribe_condition, e.g. " (HH:MM)". weekday_names are the buttons below
# subscribe_working_days, from Monday to Sunday.
DEFAULT_TEXTS: dict[str, dict[str, str]] = {
    "en": {
        "welcome": "Welcome to the survey bot.",
        "subscribe_early": "Sorry, the survey has not started yet.",
        "subscribe_late": "Sorry, the survey has already started.",
        "subscribe_already": "Sorry, you are already subscribed.",
        "subscribe_max_participants": "Sorry, the maximum number of participants has been reached.",
        "subscribe_wakeup_time": "Please tell me your wakeup time in the format",
        "subscribe_working_days": "On which days do you usually work? Tap all of these days, then tap Done.",
        "working_days_done": "Done",
        "working_days_missing": "Please choose at least one day.",
        "weekday_names": "Mon, Tue, Wed, Thu, Fri, Sat, Sun",
        "subscribe_work_start": "At what time do you usually start work? Please answer in the format",
        "subscribe_condition": "Please enter your condition number",
        "subscribe_timezone": "Please tell me your current date and time in the format",
        "unsubscribe": "You will no longer get reminders for surveys.",
        "survey_reply": "Here is your survey link.",
        "survey_not_subscribed": "You are not subscribed yet. Please send /subscribe first.",
        "unknown_message": "Sorry, I cannot do anything with this message. I am only here to send out the "
                           "questionnaires. If you have any questions, please contact the authors of the study.",
        "reminderYes": "Yes",
        "reminderNo": "No",
    },
    "de": {
        "welcome": "Willkommen beim Umfrage-Bot.",
        "subscribe_early": "Die Anmeldung ist noch nicht geöffnet.",
        "subscribe_late": "Die Anmeldung ist bereits geschlossen.",
        "subscribe_already": "Du bist bereits angemeldet.",
        "subscribe_max_participants": "Leider sind keine Plätze mehr frei.",
        "subscribe_wakeup_time": "Bitte gib deine Aufwachzeit ein, im Format",
        "subscribe_working_days": "An welchen Tagen arbeitest du normalerweise? Tippe alle diese Tage an und dann "
                                  "auf Fertig.",
        "working_days_done": "Fertig",
        "working_days_missing": "Bitte wähle mindestens einen Tag aus.",
        "weekday_names": "Mo, Di, Mi, Do, Fr, Sa, So",
        "subscribe_work_start": "Um wie viel Uhr beginnst du normalerweise mit der Arbeit? Bitte antworte im Format",
        "subscribe_condition": "Bitte gib deine Bedingungsnummer ein",
        "subscribe_timezone": "Bitte gib dein aktuelles Datum und deine aktuelle Uhrzeit ein, im Format",
        "unsubscribe": "Du bist abgemeldet und bekommst keine Umfragen mehr.",
        "survey_reply": "Hier ist dein Umfrage-Link.",
        "survey_not_subscribed": "Du bist noch nicht angemeldet. Bitte sende zuerst /subscribe.",
        "unknown_message": "Mit dieser Nachricht kann ich leider nichts anfangen. Ich bin nur dazu da, die "
                           "Fragebögen zu verschicken. Bei Fragen wende dich bitte an die Verantwortlichen der Studie.",
        "reminderYes": "Ja",
        "reminderNo": "Nein",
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
