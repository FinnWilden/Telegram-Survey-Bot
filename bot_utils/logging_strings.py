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
SUBSCRIPTION_CONDITIONS_FULL = "Conditions full"
SUBSCRIPTION_LIMIT_REACHED = "The study already has 'maxParticipants' participants"
CONDITION_ASSIGNED = "Assigned condition {} to {} (block {})"
CONDITION_KEPT = "{} subscribed before and keeps condition {}"
LINK_CODES = "Codes for the {} in the survey links: {}"
LINK_CODES_CREATED = "Generated codes for the {} in the survey links and stored them in the database"
PARTICIPANT_NUMBER_ASSIGNED = "Assigned participant number to {}: {}"
PARTICIPANT_NUMBERS_LENGTH_FULL = "All {}-digit participant numbers are taken, using {} digits"
SUBSCRIPTION_HANDLE = "Handle Subscription of: {}"
SUBSCRIPTION_ASK = "Subscription ask {}: {}"
SUBSCRIPTION_TIMEZONE = "Timezone"
SUBSCRIPTION_TIME_CALC = "Wakeup time"
SUBSCRIPTION_CONDITION = "Condition"
SUBSCRIPTION_WORKING_DAYS = "Working days"
SUBSCRIPTION_WORK_START = "Start of work"
SUBSCRIPTION_GOT_WORKING_DAYS = "Got working days for {}: {}"
SUBSCRIPTION_GOT_WORK_START = "Got start of work for {}: {}"
SU_NO_DATES = "No dates of {} for {}, because none of its days is on a matching weekday"
TIME_SHIFT_TOO_LARGE = (
    "'randomTimeShiftMinutes' of {} is {}, but its dates are partly only {} minutes apart. A link can therefore "
    "come before the one of an earlier date. With at most {}, this cannot happen."
)
END_BEFORE_LAST_DAILY = (
    "{} can come before the last link of {}: {} counts only matching days, which makes the study longer. "
    "Use the same 'weekdays' and 'countOnlyMatchingDays: true' for both, or a later day."
)
SUBSCRIPTION_TIMEZONE_DELTA = "Got timezone delta for {}: {}"
SUBSCRIPTION_WAKEUP_TIME = "Got wakeup time for {}: {}"
SUBSCRIPTION_GOT_CONDITION = "Got condition for {}: {}"
SUBSCRIPTION_FINISHED = "Send subscribe survey to {}"
UNSUBSCRIBE = "Got unsubscribe command from {}"
UNKNOWN_MESSAGE = "Got a message from {} that the bot does not understand"
UNKNOWN_MESSAGE_NOT_ANSWERED = "Could not answer {}: {}"
SEND_SURVEY = "Send {} to {}"
WITHIN_DRAWN = "Randomisation of {} for {}: w={} (p={})"
LINK_WITHHELD = "No link of {} for {}, because w=0"
RANDOMISATION_SEED = (
    "'randomisationSeed' is set, so the random draws can be predicted. Remove it before a real study; "
    "it is only meant for tests."
)
SEND_REMINDER = "Send reminder of {} to {}"
REMINDER_NOT_NEEDED = "No reminder of {} for {} participant(s): unsubscribed after the link was sent"
SURVEY_NOT_IN_CONFIG = "Planned date {} of survey '{}' is skipped, because the config has no survey with this name."
SEND_RETRY = "{} of {} participant(s) could not be reached yet. Trying again in {} seconds."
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
LINKS_OVERLAP = (
    "Survey links overlap: with the current 'linkDeletion' settings of the surveys, some links are still "
    "shown when the next link arrives ({}). If every link should disappear before the next one is sent, set "
    "'deleteOldLinksBeforeNewLink: true'. If the overlap is intended, ignore this "
    "warning. (Calculated for a participant who subscribes at the wake-up time they enter; random time "
    "shifts are not included.)"
)
PROMPT_ID_MISSING = (
    "Some survey links contain {{prompt}}, but not those of {}. The answers to these surveys can only be connected "
    "with the delivery protocol by participant number and time. If this is intended, ignore this warning."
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
LINKS_TOO_OLD_TO_DELETE = (
    "{} message(s) could not be deleted because they were sent more than 48 hours ago. "
    "Telegram only allows bots to delete messages within 48 hours, so participants still see them."
)
LINK_DELETE_DELAY_TOO_LONG = (
    "'linkDeletion.deleteDelayMinutes' of the {0} is {1} minutes (48 hours) or more. Telegram only allows "
    "bots to delete messages within 48 hours, so these links will not be deleted."
)
LINK_DELETE_DEADLINE_FAR = (
    "Start links sent more than 48 hours before the subscription deadline ({}) cannot be deleted at the "
    "deadline, because Telegram only allows bots to delete messages within 48 hours."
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
PROBLEM_BOT_IN_GROUP = "The bot is in the group '{}' now. Its ID for 'problemReports.groupId' is {}"
PROBLEM_ANSWER_PASSED_ON = "Passed on an answer to problem report no. {}"
PROBLEM_HANDLER_FAILED = "A problem report or an answer to it could not be processed: {}"

COMMANDS_NOT_REGISTERED = "Could not register the commands in the Telegram menu: {}"
