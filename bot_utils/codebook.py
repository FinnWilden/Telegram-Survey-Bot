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

Describes every column of the files for the data analysis (see analysis_export.py). The same
descriptions become codebook.csv, in the language of the setting 'language'.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# A text in every language of the setting 'language'
Text = dict[str, str]


def text(en: str, de: str) -> Text:
    return {"en": en, "de": de}


NUMBER = text("whole number", "ganze Zahl")
TEXT = text("text", "Text")
TIME = text(
    "date and time with time zone (ISO 8601), e.g. 2027-03-02T10:00:00+01:00",
    "Datum und Uhrzeit mit Zeitzone (ISO 8601), z. B. 2027-03-02T10:00:00+01:00",
)

CHANGE_FORMAT = text(
    "wake-up time and start of work as HH:MM; working days e.g. as Mon,Tue; time zone as minutes the participant's clock is ahead of the computer's (negative: behind)",
    "Aufwachzeit und Arbeitsbeginn als HH:MM; Arbeitstage z. B. als Mon,Tue; Zeitzone als Minuten, die die Uhr der Person der des Computers voraus ist (negativ: hinterher)",
)
PARTICIPANT_NUMBER = text(
    "Participant number, also in the survey links instead of {participant}. Key to connect the files.",
    "Teilnehmernummer, steht auch in den Umfrage-Links anstelle von {participant}. Schlüssel zum Verbinden der Dateien.",
)
PARTICIPANT_FORMAT = text(
    "text; read it as text, or leading zeros get lost (04711 becomes 4711)",
    "Text; als Text einlesen, sonst gehen führende Nullen verloren (aus 04711 wird 4711)",
)
CONDITION_WORD = text("condition", "Bedingung")
CONDITION = text("Condition the participant was assigned to", "Bedingung, der die Person zugeteilt ist")

STATUS_VALUES = {
    "sent": text("sent", "verschickt"),
    "open": text("still to come", "steht noch aus"),
    "missed": text("could not be sent in time (setting maxSendDelayMinutes), or the survey was removed from the config",
                   "konnte nicht rechtzeitig verschickt werden (Einstellung maxSendDelayMinutes), oder die Umfrage "
                   "wurde aus der Config entfernt"),
    "failed": text("refused by Telegram, e.g. because the participant blocked the bot",
                   "von Telegram abgelehnt, z. B. weil die Person den Bot blockiert hat"),
    "skipped": text("was already over when the participant subscribed or changed the time zone, or was on an "
                    "excluded date or on a day that is no longer a working day after a change",
                    "war bei der Anmeldung oder beim Ändern der Zeitzone schon vorbei, oder lag auf einem "
                    "ausgeschlossenen Tag oder einem Tag, der nach einer Änderung kein Arbeitstag mehr ist"),
    "cancelled": text("the participant unsubscribed or was unsubscribed before", "die Person war vorher schon abgemeldet"),
    "withheld": text("nothing was sent on purpose, because w = 0 was drawn (mode send_or_skip)",
                     "absichtlich nichts verschickt, weil w = 0 gezogen wurde (Modus send_or_skip)"),
    "unknown": text("not recorded by an older version of the bot",
                    "von einer älteren Version des Bots nicht festgehalten"),
}


@dataclass(frozen=True)
class Column:
    name: str
    format: Text
    meaning: Text
    values: dict[str, Text] = field(default_factory=dict)   # possible values and what they mean


PARTICIPANT_COLUMNS = [
    Column("participant", PARTICIPANT_FORMAT, PARTICIPANT_NUMBER),
    Column("status", TEXT, text("Status at the time of the export", "Status zum Zeitpunkt des Exports"), {
        "active": text("subscribed, surveys are still to come", "angemeldet, es stehen noch Umfragen aus"),
        "finished": text("subscribed, all surveys are over", "angemeldet, alle Umfragen sind vorbei"),
        "unsubscribed": text("left the study with /unsubscribe", "hat sich mit /unsubscribe abgemeldet"),
        "removed": text("was unsubscribed by the study team", "wurde vom Studienteam abgemeldet"),
    }),
    Column("subscriptions", NUMBER, text(
        "How often the participant subscribed (more than 1: unsubscribed and subscribed again)",
        "Wie oft sich die Person angemeldet hat (mehr als 1: abgemeldet und wieder angemeldet)")),
    Column("first_subscribed_at", TIME, text(
        "First subscription; empty if an older version of the bot did not record it",
        "Erste Anmeldung; leer, wenn eine ältere Version des Bots sie nicht festgehalten hat")),
    Column("last_subscribed_at", TIME, text("Latest subscription", "Letzte Anmeldung")),
    Column("unsubscribed_at", TIME, text(
        "When the participant left the study or was unsubscribed by the study team; empty while they are subscribed",
        "Zeitpunkt der Abmeldung durch die Person oder das Studienteam; leer, solange die Person angemeldet ist")),
    Column("condition", NUMBER, CONDITION),
    Column("condition_code", TEXT, text(
        "Code of the condition in the survey links instead of {condition}; empty if no link contains it",
        "Code der Bedingung in den Umfrage-Links anstelle von {condition}; leer, wenn kein Link ihn enthält")),
    Column("condition_block", NUMBER, text(
        "Block of the block randomisation the condition was drawn from, numbered from 1; empty without blocks",
        "Block der Blockrandomisierung, aus dem die Bedingung gezogen wurde, ab 1 nummeriert; leer ohne Blöcke")),
    Column("condition_assigned_at", TIME, text(
        "When the condition was assigned; empty without the block conditions in the config",
        "Wann die Bedingung zugeteilt wurde; leer ohne den Block conditions in der Config")),
    Column("wakeup_time", text("time HH:MM on the participant's clock", "Uhrzeit HH:MM auf der Uhr der Person"), text(
        "Usual wake-up time the participant entered, the latest one if it was changed (see changes.csv); empty if the "
        "study does not ask for it",
        "Übliche Aufwachzeit laut Angabe der Person, nach einer Änderung die neueste (siehe changes.csv); leer, wenn "
        "die Studie nicht danach fragt")),
    Column("working_days", text("weekdays, separated by commas", "Wochentage auf Englisch, durch Kommas getrennt"), text(
        "Days on which the participant usually works, e.g. Mon,Tue,Fri, the latest ones if they were changed (see "
        "changes.csv); empty if the study does not ask for them",
        "Tage, an denen die Person normalerweise arbeitet, z. B. Mon,Tue,Fri, nach einer Änderung die neuesten (siehe "
        "changes.csv); leer, wenn die Studie nicht danach fragt")),
    Column("work_start", text("time HH:MM on the participant's clock", "Uhrzeit HH:MM auf der Uhr der Person"), text(
        "Usual start of work the participant entered, the latest one if it was changed (see changes.csv); empty if the "
        "study does not ask for it",
        "Üblicher Arbeitsbeginn laut Angabe der Person, nach einer Änderung der neueste (siehe changes.csv); leer, wenn "
        "die Studie nicht danach fragt")),
    Column("time_offset_minutes", NUMBER, text(
        "Participant's clock minus the clock of the computer running the bot, in minutes. Add it to a time "
        "of prompts.csv to get the participant's local time. If the participant changed the time zone, this is the "
        "latest value; changes.csv has the earlier ones. Empty if the study does not ask for it.",
        "Uhr der Person minus Uhr des Computers, auf dem der Bot läuft, in Minuten. Zu einer Zeit aus prompts.csv "
        "addiert ergibt sich die Ortszeit der Person. Hat die Person die Zeitzone geändert, ist das der neueste Wert; "
        "die früheren stehen in changes.csv. Leer, wenn die Studie nicht danach fragt.")),
    Column("prompts_sent", NUMBER, text("Number of prompts whose link was sent",
                                        "Anzahl der Prompts, deren Link verschickt wurde")),
    Column("prompts_not_sent", NUMBER, text(
        "Number of prompts whose link could not be sent (status missed or failed)",
        "Anzahl der Prompts, deren Link nicht verschickt werden konnte (Status missed oder failed)")),
    Column("prompts_withheld", NUMBER, text(
        "Number of prompts without a link, because w = 0 was drawn (status withheld)",
        "Anzahl der Prompts ohne Link, weil w = 0 gezogen wurde (Status withheld)")),
    Column("prompts_open", NUMBER, text("Number of prompts still to come", "Anzahl der Prompts, die noch ausstehen")),
]

PROMPT_COLUMNS = [
    Column("prompt", NUMBER, text(
        "Prompt ID, also in the survey links instead of {prompt}. Different for every prompt; a link that is sent "
        "again after \"No\" to a reminder keeps it.",
        "Prompt-ID, steht auch in den Umfrage-Links anstelle von {prompt}. Bei jedem Prompt anders; ein Link, der "
        "nach \"Nein\" auf eine Erinnerung erneut verschickt wird, behält sie.")),
    Column("participant", PARTICIPANT_FORMAT, PARTICIPANT_NUMBER),
    Column("subscription", NUMBER, text(
        "Which subscription of the participant the prompt belongs to: 1, or higher after subscribing again",
        "Zu welcher Anmeldung der Person der Prompt gehört: 1, oder höher nach erneuter Anmeldung")),
    Column("survey", TEXT, text("Name of the survey in the config", "Name der Umfrage in der Config")),
    Column("type", TEXT, text("Kind of prompt", "Art des Prompts"), {
        "start": text("start survey, sent after the subscription", "Start-Umfrage, nach der Anmeldung verschickt"),
        "daily": text("planned date of a daily survey", "geplanter Termin einer täglichen Umfrage"),
        "end": text("planned date of an end survey", "geplanter Termin einer End-Umfrage"),
        "request": text("the participant requested the link with /survey",
                        "die Person hat den Link mit /survey angefordert"),
    }),
    Column("condition", NUMBER, CONDITION),
    Column("planned_at", TIME, text(
        "Planned time, before a random time shift (randomTimeShiftMinutes). Start surveys: time of the "
        "subscription. Type request: time of the request.",
        "Geplante Zeit, vor einer zufälligen Verschiebung (randomTimeShiftMinutes). Start-Umfragen: Zeit der "
        "Anmeldung. Typ request: Zeit der Anforderung.")),
    Column("probability", text("number from 0 to 1", "Zahl von 0 bis 1"), text(
        "Probability of w = 1 at this decision point; empty for surveys without randomisation, and if the bot "
        "never got to the draw, e.g. because it was not running",
        "Wahrscheinlichkeit von w = 1 an diesem Entscheidungspunkt; leer bei Umfragen ohne Randomisierung und wenn "
        "es nicht zur Ziehung kam, z. B. weil der Bot nicht lief")),
    Column("within", NUMBER, text(
        "Result of the randomisation within the person (w). It was drawn right before sending.",
        "Ergebnis der Randomisierung innerhalb der Person (w). Es wurde direkt vor dem Verschicken gezogen."), {
        "1": text("the survey itself", "die Umfrage selbst"),
        "0": text("the alternative survey (mode choose), no link (send_or_skip) or the other version "
                  "(parameter_only)",
                  "die alternative Umfrage (Modus choose), kein Link (send_or_skip) oder die andere Version "
                  "(parameter_only)"),
    }),
    Column("within_code", TEXT, text(
        "Code of w in the survey links instead of {within}; empty if no link contains it",
        "Code von w in den Umfrage-Links anstelle von {within}; leer, wenn kein Link ihn enthält")),
    Column("randomised_at", TIME, text(
        "When w was drawn. For the status withheld, this is the actual time of the decision point.",
        "Wann w gezogen wurde. Beim Status withheld ist das die tatsächliche Zeit des Entscheidungspunkts.")),
    Column("status", TEXT, text("What happened to the link", "Was mit dem Link geschehen ist"), STATUS_VALUES),
    Column("survey_sent", TEXT, text(
        "Name of the survey whose link was sent; another one than survey if the alternative was drawn. "
        "Empty if no link was sent.",
        "Name der Umfrage, deren Link verschickt wurde; eine andere als survey, wenn die alternative gezogen wurde. "
        "Leer, wenn kein Link verschickt wurde.")),
    Column("sent_at", TIME, text("When the link was sent; empty if it was not sent, or if an older version of the "
                                 "bot did not record it",
                                 "Wann der Link verschickt wurde; leer, wenn er nicht verschickt wurde oder eine "
                                 "ältere Version des Bots es nicht festgehalten hat")),
    Column("error", TEXT, text(
        "Latest problem while sending. With the status sent, a later attempt was successful.",
        "Letztes Problem beim Verschicken. Beim Status sent war ein späterer Versuch erfolgreich.")),
    Column("url", TEXT, text(
        "The complete link; empty for a message without a link", "Der vollständige Link; leer bei einer Nachricht ohne Link")),
    Column("link_deleted_at", TIME, text(
        "When the bot deleted the link from the chat; empty if it is still there",
        "Wann der Bot den Link aus dem Chat gelöscht hat; leer, wenn er noch da ist")),
    Column("resent_count", NUMBER, text("How often the link was sent again after \"No\" to the reminder",
                                        "Wie oft der Link nach \"Nein\" auf die Erinnerung erneut verschickt wurde")),
    Column("last_resent_at", TIME, text("When it was sent again for the last time",
                                        "Wann er zuletzt erneut verschickt wurde")),
    Column("reminder_planned_at", TIME, text("Planned time of the reminder; empty if there is none",
                                             "Geplante Zeit der Erinnerung; leer, wenn es keine gibt")),
    Column("reminder_status", TEXT, text("What happened to the reminder", "Was mit der Erinnerung geschehen ist"),
           {name: STATUS_VALUES[name] for name in ("sent", "open", "missed", "failed", "cancelled", "unknown")}),
    Column("reminder_sent_at", TIME, text("When the reminder was sent", "Wann die Erinnerung verschickt wurde")),
    Column("reminder_answer", TEXT, text(
        "Latest answer to the question of the reminder; empty if there is none",
        "Letzte Antwort auf die Frage der Erinnerung; leer, wenn es keine gibt"), {
        "yes": text("survey filled out", "Umfrage ausgefüllt"),
        "no": text("not filled out, the link was sent again", "nicht ausgefüllt, der Link wurde erneut verschickt"),
    }),
    Column("reminder_answered_at", TIME, text("When the reminder was answered",
                                              "Wann die Erinnerung beantwortet wurde")),
]

PROBLEM_REPORT_COLUMNS = [
    Column("report", NUMBER, text("Number of the report, also shown in the group of the study team",
                                  "Nummer der Meldung, steht auch in der Gruppe des Studienteams")),
    Column("participant", PARTICIPANT_FORMAT, text(
        "Participant number of the person; empty if they had not subscribed",
        "Teilnehmernummer der Person; leer, wenn sie nicht angemeldet war")),
    Column("reported_at", TIME, text("When the report arrived", "Wann die Meldung ankam")),
    Column("condition", NUMBER, CONDITION),
    Column("description", TEXT, text(
        "What the person wrote. It can contain personal data. An apostrophe in front of =, +, - or @ was added by "
        "the bot, so that Excel does not take the text for a formula.",
        "Was die Person geschrieben hat. Der Text kann persönliche Daten enthalten. Ein Apostroph vor =, +, - oder @ "
        "stammt vom Bot, damit Excel den Text nicht für eine Formel hält.")),
    Column("screenshot", TEXT, text(
        "Whether the person sent a screenshot. It is only in the group of the study team, not in the database.",
        "Ob die Person einen Screenshot geschickt hat. Er ist nur in der Gruppe des Studienteams, nicht in der "
        "Datenbank."),
        {"yes": text("yes", "ja"), "no": text("no", "nein")}),
    Column("forwarded_at", TIME, text(
        "When the report was sent to the group of the study team; empty without a group",
        "Wann die Meldung an die Gruppe des Studienteams ging; leer ohne Gruppe")),
    Column("answered_at", TIME, text("When the first answer of the study team was passed on; empty without an answer",
                                     "Wann die erste Antwort des Studienteams weitergeleitet wurde; leer ohne Antwort")),
    Column("answers", TEXT, text("All answers of the study team, one below the other",
                                 "Alle Antworten des Studienteams untereinander")),
]

CHANGE_COLUMNS = [
    Column("participant", PARTICIPANT_FORMAT, PARTICIPANT_NUMBER),
    Column("changed_at", TIME, text(
        "When the participant changed it. Links that were still to come at this moment have the new date in prompts.csv.",
        "Wann die Person es geändert hat. Links, die da noch ausstanden, haben in prompts.csv den neuen Termin.")),
    Column("setting", TEXT, text("What the participant changed", "Was die Person geändert hat"), {
        "wakeup_time": text("wake-up time (command /wakeup)", "Aufwachzeit (Befehl /wakeup)"),
        "working_days": text("working days (command /workingdays)", "Arbeitstage (Befehl /workingdays)"),
        "work_start": text("start of work (command /workstart)", "Arbeitsbeginn (Befehl /workstart)"),
        "time_zone": text("time zone (command /timezone)", "Zeitzone (Befehl /timezone)")}),
    Column("old_value", CHANGE_FORMAT, text("The value before", "Der Wert davor")),
    Column("new_value", CHANGE_FORMAT, text("The value afterwards", "Der Wert danach")),
]
