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
"""
SUBSCRIPTION_REJECTED = "Subscription rejected for {} because: {}"
SUBSCRIPTION_EARLY = "Early"
SUBSCRIPTION_LATE = "Late"
SUBSCRIPTION_ALREADY_SUBSCRIBED = "Already subscribed"
SUBSCRIPTION_LIMIT_REACHED = "The study already has 'maxParticipants' participants"
CONDITION_ASSIGNED = "Assigned condition {} to {} (block {})"
CONDITION_KEPT = "{} subscribed before and keeps condition {}"
LINK_CODES = "Codes for the {} in the survey links: {}"
LINK_CODES_GENERATED = (
    "The bot invented these codes. Copy them into the config, so they stay the same with a new database or on "
    "another computer: {}"
)
LINK_CODES_CREATED = "Generated codes for the {} in the survey links and stored them in the database"
PARTICIPANT_NUMBER_ASSIGNED = "Assigned participant number to {}: {}"
PARTICIPANT_NUMBERS_LENGTH_FULL = "All {}-digit participant numbers are taken, using {} digits"
SUBSCRIPTION_HANDLE = "Handle Subscription of: {}"
SUBSCRIPTION_ASK = "Subscription ask {}: {}"
SUBSCRIPTION_TIMEZONE = "Timezone"
SUBSCRIPTION_TIME_CALC = "Wakeup time"
SUBSCRIPTION_WORKING_DAYS = "Working days"
SUBSCRIPTION_WORK_START = "Start of work"
SUBSCRIPTION_GOT_WORKING_DAYS = "Got working days for {}: {}"
SUBSCRIPTION_GOT_WORK_START = "Got start of work for {}: {}"
SU_NO_DATES = "No dates of {} for {}, because none of its days is on a matching weekday"
SUBSCRIPTION_TIMEZONE_DELTA = "Got timezone delta for {}: {}"
SUBSCRIPTION_WAKEUP_TIME = "Got wakeup time for {}: {}"
SUBSCRIPTION_FINISHED = "Send subscribe survey to {}"
UNSUBSCRIBE = "Got unsubscribe command from {}"
UNSUBSCRIBED_BY_TEAM = "The study team unsubscribed participant {} ({})"
UNSUBSCRIBED_BY_TEAM_NOT_TOLD = "Could not tell {} that the study team unsubscribed them: {}"
ALLOWED_BY_TEAM = "The study team allows participant {} ({}) to subscribe again"
SUBSCRIPTION_BLOCKED = "The study team unsubscribed this person before"
UNKNOWN_MESSAGE = "Got a message from {} that the bot does not understand"
UNKNOWN_MESSAGE_NOT_ANSWERED = "Could not answer {}: {}"
SEND_SURVEY = "Sent {} to {}"
WITHIN_DRAWN = "Randomisation of {} for {}: w={} (p={})"
EXCLUDED_DATE_SKIPPED = "No link of {} planned for {} for {} participant(s), because of the excluded date {}"
EXCLUDED_DATE_TOLD = "Told {} participant(s) about the excluded date {}"
LINK_WITHHELD = "No link of {} for {}, because w=0"
SEND_REMINDER = "Sent reminder of {} to {}"
REMINDER_NOT_NEEDED = "No reminder of {} for {} participant(s): unsubscribed after the link was sent"
SURVEY_NOT_IN_CONFIG = "Planned date {} of survey '{}' is skipped, because the config has no survey with this name."
SEND_DELAYED = (
    "The {} planned for {} could not be sent to {} of {} participant(s) yet ({}). "
    "The bot keeps trying until {}."
)
SEND_RETRY = "The {} planned for {} is still waiting for {} of {} participant(s) ({}). Trying again in {} seconds."
CONNECTION_LOST = (
    "No connection to Telegram since {}. The bot keeps trying and then sends the links and reminders that became due "
    "in the meantime, if they are not more than {} minutes late. Check the internet connection of this computer if "
    "this takes long. (Technical detail: {})"
)
CONNECTION_LOST_AGAIN = "No connection to Telegram since {} again. The bot keeps trying. ({})"
CONNECTION_STILL_LOST = "Still no connection to Telegram (since {}). The bot keeps trying."
CONNECTION_BACK = "The connection to Telegram is back after {}."
SECOND_BOT = (
    "This bot is running twice: another program uses the same bot token, so messages of participants get lost. "
    "Stop the other one. It may run in another window, on another computer or on a server. For two studies at the "
    "same time, every study needs its own bot from @BotFather. (Technical detail: {})"
)
ANSWER_NOT_SENT = "An answer to {} could not be sent, because there was no connection to Telegram: {}"
SEND_MISSED = (
    "The {} planned for {} was not sent to {} participant(s), because it could not be sent within "
    "'maxSendDelayMinutes' ({} minutes): {}"
)
SU_ADD_JOB = "Add job with id: {}"
DB_INSERT_SUBSCRIBER_ENTRY = "Insert subscriber entries:"
DB_INSERT_SUBSCRIBER_ENTRY_DATA = "chat_id: {}, date: {}, survey: {}, condition: {}"
DB_CONVERTED = (
    "The database comes from an older version of the bot and is converted now. A copy of the old database "
    "was saved as {}"
)
ANALYSIS_EXPORTED = "Wrote the files for the data analysis to {}"
ANALYSIS_EXPORT_FAILED = "The files for the data analysis could not be written: {}"
ANALYSIS_EXPORT_REQUESTED = "Send the files for the data analysis to {}, who requested them with /export"
DB_SURVEY_ARCHIVED = "Saved the database of the closed survey as {}"
NEW_SURVEY_STARTED = (
    "New survey started: the previous survey was saved as {} (overview files: {}). "
    "Removed {} planned survey date(s) and reminder(s); participants can subscribe again."
)
REMINDER_ANSWER_OUTDATED = (
    "{} answered 'No' to the reminder {}, which no longer belongs to a running survey "
    "(unsubscribed, a new survey was started or the survey is no longer in the config). No link is sent."
)
NEW_SURVEY_FAILED = "Could not start a new survey, the current survey continues unchanged: {}"
BOT_RUNNING = "Bot is running. Press Ctrl+C to stop it."
EMERGENCY_DATES_FOUND = (
    "\n"
    "--------------!!!!!!!     WARNING      !!!!!!!--------------\n\n"
    "Found {} open survey dates. Do you want to reschedule them?"
)
EMERGENCY_DATES_WARN = (
    "\n"
    "--------------!!!!!!!     WARNING      !!!!!!!--------------\n\n"
    "Should all participants be unsubscribed and their open survey dates be cancelled?\n"
    "If not, all previously subscribed users cannot subscribe to the bot again."
)
EMERGENCY_DATES_RESCHEDULE = "Reschedule {} survey dates:"
EMERGENCY_REMINDERS_RESCHEDULE = "Reschedule {} reminder dates"
EMERGENCY_MISSED = (
    "While the bot was not running, survey links or reminders became due that are now more than "
    "'maxSendDelayMinutes' ({} minutes) late. They are not sent any more: {}."
)
EMERGENCY_UNKNOWN_SURVEYS = (
    "{} stored survey date(s) or reminder(s) belong to surveys that are not in the config, so they are not "
    "sent: {}. This happens when a survey was renamed or removed, or when the database was used with an "
    "older version of the bot."
)
EMERGENCY_NO_TERMINAL = "No terminal to answer in (e.g. bot running as a background service). Answering '{}' automatically."
EMERGENCY_DATES_IGNORE = "Ignore {} survey dates"
EMERGENCY_DATES_IGNORE_DELETE = "Unsubscribed all participants and cancelled {} survey dates"
LINKS_DELETED = "Deleted {} survey link(s) from the chat: {}"
LINKS_TOO_OLD_TO_DELETE = (
    "{} message(s) could not be deleted because they were sent more than 48 hours ago. "
    "Telegram only allows bots to delete messages within 48 hours, so participants still see them."
)

WAKEUP_TIME_CHANGED = "{} changed the wake-up time from {} to {}: moved {} planned survey link(s)"
WORK_START_CHANGED = "{} changed the start of work from {} to {}: moved {} planned survey link(s)"
WORKING_DAYS_CHANGED = (
    "{} changed the working days from {} to {}: moved or added {} planned survey link(s), skipped {}"
)
TIME_ZONE_CHANGED = (
    "{} changed the time zone from {:+d} to {:+d} minutes: moved {} planned survey link(s), skipped {} whose time is "
    "already over there"
)

PROBLEM_REPORT_ARRIVED = "Problem report no. {} arrived from {}"
PROBLEM_REPORT_STORED_ONLY = (
    "To read it, write the files for the data analysis, also while the bot is running: "
    "python bot.py --export <folder>. It is in problem_reports.csv."
)
PROBLEM_REPORT_FORWARDED = "Sent problem report no. {} to the group of the study team"
PROBLEM_SCREENSHOT_LOST = "The screenshot of problem report no. {} could not be sent to the group: {}"
PROBLEM_GROUP_NOT_REACHED = (
    "The bot cannot write to the group {} of 'problemReports.groupId': {}. Add the bot to the group and check the "
    "ID. New reports are stored and sent to the group as soon as this works."
)
PROBLEM_GROUP_MIGRATED = (
    "The group {} of 'problemReports.groupId' has the new ID {}. Please write it into the config."
)
PROBLEM_ANSWER_PASSED_ON = "Passed on an answer to problem report no. {}"
PROBLEM_THANKS_DELAYED = "The confirmation of problem report no. {} could not be sent to {} yet: {}"
PROBLEM_HANDLER_FAILED = "A problem report or an answer to it could not be processed: {}"
PROBLEM_NO_CONNECTION = (
    "The bot could not finish its answer to somebody who reports a problem or to the study team, because there was "
    "no connection to Telegram: {}"
)

STUDY_GROUP_BOT_ADDED = "The bot is in the group '{}' now. Its ID for 'groupId' in the config is {}"
STUDY_GROUP_NOT_REACHED = (
    "The bot cannot write to the group {} of 'studyGroup': {}. Add the bot to the group and check the ID. The messages "
    "are sent as soon as this works."
)
STUDY_GROUP_MIGRATED = "The group {} of 'studyGroup' has the new ID {}. Please write it into the config."

COMMANDS_NOT_REGISTERED = "Could not register the commands in the Telegram menu: {}"
