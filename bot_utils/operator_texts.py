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

Texts of the operator console and of export/overview.txt, for the person running the bot.

The setting 'language' chooses the language, like for the texts sent to participants. The keys
are the same in every language. The CSV files and the log are always in English.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class OperatorTexts:
    """
    All texts in one language. A text that is missing in a language stops the bot at the import,
    so the console is never half translated.
    """
    date_time: str        # strftime formats
    short_date_time: str

    # numbers of the study: dashboard and overview.txt
    active: str
    finished: str
    unsubscribed: str
    first_registration: str
    last_registration: str
    survey_links: str
    start_links: str
    daily_links: str
    end_links: str
    other_messages: str
    digits: str
    consecutive: str
    unknown: str

    def number_format(self, digits: int) -> str:
        """
        Length of the participant numbers; 0 stands for consecutive numbers without leading zeros.
        """
        return self.digits.format(digits) if digits else self.consecutive

    # dashboard
    dashboard_title: str
    participants_total: str
    messages_total: str
    numbers_assigned: str
    number_length: str
    loading_failed: str
    retry_in: str

    # participant view
    participants_title: str
    column_telegram_id: str
    column_number: str
    column_first_registration: str
    column_last_registration: str
    column_status: str
    column_condition: str
    column_wakeup_time: str
    column_working_days: str
    column_work_start: str
    column_offset: str
    column_messages: str
    column_last_message: str
    offset_hint: str
    more_columns_hint: str
    page: str

    # delivery history
    messages_title: str
    column_sent_at: str
    column_type: str
    start_link: str
    daily_link: str
    end_link: str
    reminder: str
    bot_message: str
    excluded_date_message: str

    # key bar
    key_participants: str
    key_messages: str
    key_pages: str
    key_new_survey: str
    key_stop: str
    ctrl: str

    # new survey (key u)
    confirm_key: str
    confirm_new_survey: str
    any_other_key: str
    cancel: str
    new_survey_title: str
    new_survey_intro: str
    new_survey_database: str
    new_survey_files: str
    new_survey_empty: str
    new_survey_active: str
    new_survey_subscribe: str
    new_survey_deletions: str
    new_survey_sure: str
    archive_date: str
    new_survey_started: str
    new_survey_saved: str
    new_survey_cancelled: str
    new_survey_failed: str

    # overview.txt
    overview_title: str
    overview_updated: str
    overview_participants: str
    overview_messages: str
    overview_numbers: str
    overview_total: str
    overview_assigned: str
    overview_length: str
    overview_notes: tuple[str, ...]


OPERATOR_TEXTS: dict[str, OperatorTexts] = {
    "en": OperatorTexts(
        date_time="%Y-%m-%d %H:%M:%S",
        short_date_time="%d %b %H:%M",
        active="Active",
        finished="Finished",
        unsubscribed="Unsubscribed",
        first_registration="First registration",
        last_registration="Last registration",
        survey_links="Survey links",
        start_links="Start links",
        daily_links="Daily links",
        end_links="End links",
        other_messages="Other messages",
        digits="{} digits",
        consecutive="consecutive",
        unknown="Unknown",
        dashboard_title="Telegram Survey Bot · Live overview",
        participants_total="Participants in total",
        messages_total="Messages in total",
        numbers_assigned="Numbers assigned",
        number_length="Number length",
        loading_failed="The data could not be loaded: {}",
        retry_in="Trying again in {} seconds.",
        participants_title="Participants and their answers",
        column_telegram_id="Telegram ID",
        column_number="No.",
        column_first_registration="First reg.",
        column_last_registration="Last reg.",
        column_status="Status",
        column_condition="Cond.",
        column_wakeup_time="Wake-up",
        column_working_days="Working days",
        column_work_start="Work",
        column_offset="Offset",
        column_messages="Msgs.",
        column_last_message="Last message",
        offset_hint="Offset = participant's time minus server time",
        more_columns_hint="more columns in a wider window",
        page="Page {}/{} · {} entries",
        messages_title="Last 100 messages sent",
        column_sent_at="Sent at",
        column_type="Type",
        start_link="Start link",
        daily_link="Daily link",
        end_link="End link",
        reminder="Reminder",
        bot_message="Bot message",
        excluded_date_message="Message about an excluded date",
        key_participants="Participants",
        key_messages="Messages sent",
        key_pages="Next/previous page",
        key_new_survey="New survey",
        key_stop="Stop the bot",
        ctrl="Ctrl",
        confirm_key="y",
        confirm_new_survey="Yes, close the survey and start a new one",
        any_other_key="any other key",
        cancel="Cancel",
        new_survey_title="Start a new survey?",
        new_survey_intro="The running survey is closed, and a new one with the same config is started:",
        new_survey_database="The database is saved as",
        new_survey_files="the overview files in the folder",
        new_survey_empty="After that, the database is empty: no participants, no planned survey dates.",
        new_survey_active="{} active participant(s) will get no further links and no reminder.",
        new_survey_subscribe="Everyone can subscribe again with /subscribe; participant numbers are assigned anew.",
        new_survey_deletions="Links that are already planned for deletion are still deleted.",
        new_survey_sure="Are you sure?",
        archive_date="<date>_<time>",
        new_survey_started="New survey started, the previous one is closed. {}",
        new_survey_saved="Saved as {} (overview: {})",
        new_survey_cancelled="Cancelled, the survey continues unchanged.",
        new_survey_failed="The new survey could not be started, the current one continues unchanged: {}",
        overview_title="Telegram Survey Bot - Overview",
        overview_updated="As of {} (updated every minute while the bot is running)",
        overview_participants="PARTICIPANTS",
        overview_messages="MESSAGES",
        overview_numbers="PARTICIPANT NUMBERS",
        overview_total="Total",
        overview_assigned="Assigned",
        overview_length="Length",
        overview_notes=(
            "OTHER FILES IN THIS FOLDER (open them e.g. with Excel)",
            "  participants.csv  all participants with their answers and their status",
            "                      (active = survey dates are still to come, finished = all survey dates are over,",
            "                       unsubscribed = left the study with /unsubscribe)",
            "  deliveries.csv    every message sent, with time, type and survey",
            "",
            "These files contain Telegram IDs and are only for running the study. Files for the data analysis",
            "without Telegram IDs: python bot.py --export <folder>, or the setting analysisExport.",
            "",
            "Note: Excel shows participant numbers without leading zeros (04711 becomes 4711).",
            "The file itself and the survey links contain the complete number.",
            "",
            "The bot overwrites these files. To edit them, please make a copy.",
        ),
    ),
    "de": OperatorTexts(
        date_time="%d.%m.%Y %H:%M:%S",
        short_date_time="%d.%m. %H:%M",
        active="Aktiv",
        finished="Beendet",
        unsubscribed="Abgemeldet",
        first_registration="Erste Anmeldung",
        last_registration="Letzte Anmeldung",
        survey_links="Umfrage-Links",
        start_links="Start-Links",
        daily_links="Tages-Links",
        end_links="End-Links",
        other_messages="Andere Nachrichten",
        digits="{} Stellen",
        consecutive="fortlaufend",
        unknown="Unbekannt",
        dashboard_title="Telegram Survey Bot · Live-Übersicht",
        participants_total="Teilnehmende gesamt",
        messages_total="Nachrichten gesamt",
        numbers_assigned="Nummern vergeben",
        number_length="Nummernlänge",
        loading_failed="Daten konnten gerade nicht geladen werden: {}",
        retry_in="Neuer Versuch in {} Sekunden.",
        participants_title="Teilnehmende und ihre Angaben",
        column_telegram_id="Telegram-ID",
        column_number="Nr.",
        column_first_registration="Erste Anm.",
        column_last_registration="Letzte Anm.",
        column_status="Status",
        column_condition="Kond.",
        column_wakeup_time="Weckzeit",
        column_working_days="Arbeitstage",
        column_work_start="Arbeit",
        column_offset="Versatz",
        column_messages="Nachr.",
        column_last_message="Letzter Versand",
        offset_hint="Versatz = Uhrzeit der Person minus Serverzeit",
        more_columns_hint="weitere Spalten bei breiterem Fenster",
        page="Seite {}/{} · {} Einträge",
        messages_title="Letzte 100 versendete Nachrichten",
        column_sent_at="Versandzeit",
        column_type="Typ",
        start_link="Start-Link",
        daily_link="Tages-Link",
        end_link="End-Link",
        reminder="Erinnerung",
        bot_message="Bot-Nachricht",
        excluded_date_message="Nachricht zu einem ausgeschlossenen Tag",
        key_participants="Teilnehmende",
        key_messages="Versandverlauf",
        key_pages="Seite vor/zurück",
        key_new_survey="Neue Umfrage",
        key_stop="Bot beenden",
        ctrl="Strg",
        confirm_key="j",
        confirm_new_survey="Ja, Umfrage abschließen und neu starten",
        any_other_key="jede andere Taste",
        cancel="Abbrechen",
        new_survey_title="Neue Umfrage starten?",
        new_survey_intro="Die laufende Umfrage wird abgeschlossen und eine neue mit derselben Config gestartet:",
        new_survey_database="Die Datenbank wird gesichert als",
        new_survey_files="die Übersichtsdateien im Ordner",
        new_survey_empty="Danach ist die Datenbank leer: keine Teilnehmenden, keine geplanten Termine.",
        new_survey_active="{} aktive Teilnehmende bekommen keine weiteren Links und keine Erinnerung.",
        new_survey_subscribe="Alle können sich mit /subscribe neu anmelden; Teilnehmernummern werden neu vergeben.",
        new_survey_deletions="Bereits geplante Link-Löschungen werden weiterhin ausgeführt.",
        new_survey_sure="Bist du sicher?",
        archive_date="<Datum>_<Uhrzeit>",
        new_survey_started="Neue Umfrage gestartet, die bisherige ist abgeschlossen. {}",
        new_survey_saved="Gesichert als {} (Übersicht: {})",
        new_survey_cancelled="Abgebrochen, die Umfrage läuft unverändert weiter.",
        new_survey_failed="Neue Umfrage konnte nicht gestartet werden, die bisherige läuft unverändert weiter: {}",
        overview_title="Telegram Survey Bot - Übersicht",
        overview_updated="Stand: {} (wird jede Minute aktualisiert, solange der Bot läuft)",
        overview_participants="TEILNEHMENDE",
        overview_messages="NACHRICHTEN",
        overview_numbers="TEILNEHMERNUMMERN",
        overview_total="Gesamt",
        overview_assigned="Vergeben",
        overview_length="Länge",
        overview_notes=(
            "WEITERE DATEIEN IN DIESEM ORDNER (öffnen z. B. mit Excel)",
            "  participants.csv  alle Teilnehmenden mit ihren Angaben und ihrem Status",
            "                      (active = Termine stehen aus, finished = alle Termine vorbei,",
            "                       unsubscribed = abgemeldet)",
            "  deliveries.csv    jede verschickte Nachricht mit Zeit, Typ und Umfrage",
            "",
            "Diese Dateien enthalten Telegram-IDs und sind nur für die Durchführung der Studie. Dateien für die",
            "Auswertung ohne Telegram-IDs: python bot.py --export <Ordner>, oder die Einstellung analysisExport.",
            "",
            "Hinweis: Excel zeigt Teilnehmernummern ohne führende Nullen an (04711 wird zu 4711).",
            "In der Datei selbst und in den Umfrage-Links steht die Nummer vollständig.",
            "",
            "Die Dateien werden vom Bot überschrieben. Zum Bearbeiten bitte eine Kopie anlegen.",
        ),
    ),
}

# Messages in the group of the study team, see study_group.py. "one|several" are the words for 1 and for other numbers.
STUDY_GROUP_TEXTS: dict[str, dict[str, str]] = {
    "en": {
        "time": "%H:%M",
        "date_time": "%Y-%m-%d %H:%M",
        "people": "person|people",
        "links": "link|links",
        "times": "time|times",
        "errors": "error|errors",
        "command_status": "How the study is going",
        "started": "The bot was started.",
        "stopped": "The bot was stopped. No surveys are sent until it is started again.",
        "interruption": "The bot had no connection to Telegram from {} to {}. It sent the links of this time afterwards, "
                        "if they were not more than {} minutes late.",
        "log_errors": "⚠️ The log shows {} since {} that this group is not told about in detail. Please look into the "
                      "file {}.",
        "summary": "Status at {} (since {})",
        "subscribed": "Subscribed: {}, {} active now",
        "unsubscribed": "Unsubscribed: {}",
        "survey": "'{}'",
        "sent": "'{}' sent to {}",
        "sent_several": "'{}': {} sent to {}",
        "no_errors": "no errors",
        "failed": "{} not delivered",
        "withheld": "'{}' not sent because of the randomisation: {}",
        "reminders": "Reminder of '{}' sent to {}",
        "changed_wakeup_time": "Wake-up time changed: {}",
        "changed_working_days": "Working days changed: {}",
        "changed_work_start": "Start of work changed: {}",
        "changed_time_zone": "Time zone changed: {}",
        "undelivered": "Not delivered",
        "undelivered_link": "'{}', planned for {}, to {}: {}",
        "undelivered_reminder": "Reminder of '{}', planned for {}, to {}: {}",
        "and_more": "and {} more",
        "reason_missed": "Reason: it could not be sent within {} minutes, e.g. because the bot was not running or had no "
                         "connection.",
        "reason_blocked": "Reason: the person blocked the bot or deleted their account. Further links to this person are "
                          "not reported here one by one.",
        "reason_other": "Reason: {}",
        "state": "Status at {}",
        "running_since": "The bot has been running since {}.",
        "people_state": "Participants: {} active, {} finished, {} unsubscribed",
        "today": "Today so far:",
        "nothing_today": "No links sent today so far.",
        "planned_today": "Still planned for today:",
        "excluded_today": "Today is an excluded date: no daily surveys.",
        "planned": "'{}' to {}, from {} on",
        "next": "Next survey: '{}', {}",
        "command_unsubscribe": "Unsubscribe one participant, with their number",
        "command_allow": "Let this participant subscribe again",
        "command_export": "The study data as a ZIP file",
        "number_missing": "Please write the participant number after the command, e.g. /{} 12345",
        "number_unknown": "There is no participant with the number {}.",
        "not_subscribed": "Participant {} is not subscribed.",
        "ask_unsubscribe": "Unsubscribe participant {}?\n\nThe person gets no more surveys, and the bot tells them so. "
                           "They can only subscribe again if you allow it with /allow {}.",
        "button_unsubscribe": "Unsubscribe",
        "button_cancel": "Cancel",
        "unsubscribe_cancelled": "Cancelled. Participant {} stays subscribed.",
        "unsubscribe_too_old": "This question is too old. Please send the command again.",
        "unsubscribe_done": "Participant {} is unsubscribed, and the bot told them. To let them subscribe again: /allow {}",
        "unsubscribe_not_told": "Participant {} is unsubscribed, but the bot could not tell them ({}). To let them "
                                "subscribe again: /allow {}",
        "not_blocked": "Participant {} was not unsubscribed by the study team, so they can subscribe anyway.",
        "allowed": "Participant {} can subscribe again with /subscribe. The bot does not tell them.",
    },
    "de": {
        "time": "%H:%M",
        "date_time": "%d.%m.%Y, %H:%M",
        "people": "Person|Personen",
        "links": "Link|Links",
        "times": "Mal|Mal",
        "errors": "Fehler|Fehler",
        "command_status": "Wie die Studie läuft",
        "started": "Der Bot wurde gestartet.",
        "stopped": "Der Bot wurde beendet. Bis er wieder läuft, werden keine Umfragen verschickt.",
        "interruption": "Der Bot hatte von {} bis {} keine Verbindung zu Telegram. Links aus dieser Zeit hat er danach "
                        "verschickt, wenn sie höchstens {} Minuten zu spät waren.",
        "log_errors": "⚠️ Im Log stehen {} seit {}, über die hier nichts Genaueres steht. Bitte sieh in die Datei {}.",
        "summary": "Stand {} (seit {})",
        "subscribed": "Angemeldet: {}, jetzt {} aktiv",
        "unsubscribed": "Abgemeldet: {}",
        "survey": "„{}“",
        "sent": "„{}“ an {} verschickt",
        "sent_several": "„{}“: {} an {} verschickt",
        "no_errors": "keine Fehler",
        "failed": "{} nicht zugestellt",
        "withheld": "„{}“ wegen der Zufallsziehung nicht verschickt: {}",
        "reminders": "Erinnerung an „{}“ an {} verschickt",
        "changed_wakeup_time": "Aufwachzeit geändert: {}",
        "changed_working_days": "Arbeitstage geändert: {}",
        "changed_work_start": "Arbeitsbeginn geändert: {}",
        "changed_time_zone": "Zeitzone geändert: {}",
        "undelivered": "Nicht zugestellt",
        "undelivered_link": "„{}“, geplant für {}, an {}: {}",
        "undelivered_reminder": "Erinnerung an „{}“, geplant für {}, an {}: {}",
        "and_more": "und {} weitere",
        "reason_missed": "Grund: Es ging nicht innerhalb von {} Minuten, z. B. weil der Bot nicht lief oder keine "
                         "Verbindung hatte.",
        "reason_blocked": "Grund: Die Person hat den Bot blockiert oder ihr Konto gelöscht. Weitere Links an sie werden "
                          "hier nicht einzeln gemeldet.",
        "reason_other": "Grund: {}",
        "state": "Stand {}",
        "running_since": "Der Bot läuft seit {}.",
        "people_state": "Teilnehmende: {} aktiv, {} fertig, {} abgemeldet",
        "today": "Heute bisher:",
        "nothing_today": "Heute wurden noch keine Links verschickt.",
        "planned_today": "Heute noch geplant:",
        "excluded_today": "Heute ist ein ausgeschlossener Tag: keine täglichen Umfragen.",
        "planned": "„{}“ an {}, ab {}",
        "next": "Nächste Umfrage: „{}“, {}",
        "command_unsubscribe": "Eine Person abmelden, mit ihrer Teilnehmernummer",
        "command_allow": "Diese Person darf sich wieder anmelden",
        "command_export": "Die Studiendaten als ZIP-Datei",
        "number_missing": "Bitte schreibe die Teilnehmernummer hinter den Befehl, z. B. /{} 12345",
        "number_unknown": "Es gibt niemanden mit der Teilnehmernummer {}.",
        "not_subscribed": "Person {} ist nicht angemeldet.",
        "ask_unsubscribe": "Person {} abmelden?\n\nSie bekommt keine Umfragen mehr, und der Bot sagt ihr das. Sie kann "
                           "sich nur wieder anmelden, wenn ihr es mit /allow {} erlaubt.",
        "button_unsubscribe": "Abmelden",
        "button_cancel": "Abbrechen",
        "unsubscribe_cancelled": "Abgebrochen. Person {} bleibt angemeldet.",
        "unsubscribe_too_old": "Diese Frage ist zu alt. Bitte sende den Befehl noch einmal.",
        "unsubscribe_done": "Person {} ist abgemeldet, und der Bot hat es ihr gesagt. Damit sie sich wieder anmelden "
                            "kann: /allow {}",
        "unsubscribe_not_told": "Person {} ist abgemeldet, aber der Bot konnte es ihr nicht sagen ({}). Damit sie sich "
                                "wieder anmelden kann: /allow {}",
        "not_blocked": "Person {} wurde nicht vom Studienteam abgemeldet und kann sich ohnehin anmelden.",
        "allowed": "Person {} kann sich mit /subscribe wieder anmelden. Der Bot sagt ihr das nicht.",
    },
}

# Problem reports in the Telegram group of the study team, see problem_reports.py
PROBLEM_GROUP_TEXTS: dict[str, dict[str, str]] = {
    "en": {
        "title": "Technical problem no. {}",
        "participant": "Participant",
        "not_subscribed": "not subscribed",
        "condition": "Condition",
        "time": "Time",
        "date_time": "%Y-%m-%d %H:%M",
        "last_surveys": "Last survey links",
        "no_description": "(screenshot without a description)",
        "screenshot": "Screenshot of problem no. {}",
        "how_to_answer": "To answer this person, reply to this message. Your name is not passed on.",
        "answer_passed_on": "Passed on to the person who sent report no. {}.",
        "answer_failed": "This answer did not reach the person: {}",
        "answer_text_only": "This answer was not passed on. Only text is possible.",
        "unknown_report": "This was not passed on. To answer a person, reply to the message with the report. "
                          "Reports of an earlier study can no longer be answered.",
    },
    "de": {
        "title": "Technisches Problem Nr. {}",
        "participant": "Person",
        "not_subscribed": "nicht angemeldet",
        "condition": "Bedingung",
        "time": "Zeit",
        "date_time": "%d.%m.%Y, %H:%M",
        "last_surveys": "Letzte Umfrage-Links",
        "no_description": "(Screenshot ohne Beschreibung)",
        "screenshot": "Screenshot zu Problem Nr. {}",
        "how_to_answer": "Um der Person zu antworten, antworte auf diese Nachricht. Dein Name wird nicht "
                         "weitergegeben.",
        "answer_passed_on": "Weitergeleitet an die Person, von der Meldung Nr. {} stammt.",
        "answer_failed": "Diese Antwort hat die Person nicht erreicht: {}",
        "answer_text_only": "Diese Antwort wurde nicht weitergeleitet. Es ist nur Text möglich.",
        "unknown_report": "Das wurde nicht weitergeleitet. Um einer Person zu antworten, antworte auf die Nachricht "
                          "mit der Meldung. Meldungen einer früheren Studie können nicht mehr beantwortet werden.",
    },
}
