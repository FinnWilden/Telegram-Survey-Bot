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
# ============================================================
# TABLE CREATION
# ============================================================

# The delivery protocol: one row per prompt, i.e. per planned date of a daily or end survey (type
# DAILY or END), per start survey (START) and per link requested with /survey (REQUEST). See
# bot_utils/prompts.py. Rows are never deleted, also not when a participant unsubscribes.
#
# prompt:            the prompt ID in the links
# subscription:      which subscription of the participant the prompt belongs to (1, 2, ...)
# date:              planned date, on the clock of the computer (SURVEY_DATE_FORMAT)
# state:             see DeliveryState; only open prompts are sent
# sent_at:           when the link was sent
# message_id:        the Telegram message with the newest link of the prompt
# link_deleted_at:   when this message was deleted from the chat
# url:               the complete link
# error:             the last problem while sending
# resent_count, last_resent_at:  links sent again after "No" to the reminder
# reminder_...:      the reminder of this prompt, if its survey has one
# probability, draw, drawn_at:  randomisation within the person: p, w and when w was drawn
# sent_survey:       the survey whose link was sent; another one than 'survey' if an alternative was drawn
CREATE_TABLE_PROMPTS = """
CREATE TABLE IF NOT EXISTS prompts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    prompt INTEGER NOT NULL UNIQUE,
    chat_id INTEGER NOT NULL,
    subscription INTEGER NOT NULL,
    type TEXT NOT NULL,
    survey TEXT NOT NULL,
    condition INTEGER NOT NULL,
    date TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'open',
    sent_at TEXT,
    message_id INTEGER,
    link_deleted_at TEXT,
    url TEXT,
    error TEXT,
    resent_count INTEGER NOT NULL DEFAULT 0,
    last_resent_at TEXT,
    reminder_date TEXT,
    reminder_state TEXT,
    reminder_sent_at TEXT,
    reminder_answer TEXT,
    reminder_answered_at TEXT,
    probability REAL,
    draw INTEGER,
    drawn_at TEXT,
    sent_survey TEXT,
    state_at TEXT,             -- when 'state' changed to something else than 'sent'
    reminder_state_at TEXT
);
"""

# Columns added after the table was first created
PROMPT_MIGRATION_COLUMNS = {
    "drawn_at": "ALTER TABLE prompts ADD COLUMN drawn_at TEXT",
    "state_at": "ALTER TABLE prompts ADD COLUMN state_at TEXT",
    "reminder_state_at": "ALTER TABLE prompts ADD COLUMN reminder_state_at TEXT",
}

CREATE_INDEXES_PROMPTS = [
    "CREATE INDEX IF NOT EXISTS idx_prompts_date ON prompts (date, survey, type);",
    "CREATE INDEX IF NOT EXISTS idx_prompts_chat_id ON prompts (chat_id, subscription);",
]

# One row per subscription of a participant, so the history stays complete when someone
# unsubscribes and subscribes again. A participant is subscribed while a row has no
# unsubscribed_at. subscribed_at is unknown (NULL) for subscriptions of old versions.
CREATE_TABLE_SUBSCRIPTIONS = """
CREATE TABLE IF NOT EXISTS subscriptions (
    chat_id INTEGER NOT NULL,
    number INTEGER NOT NULL,
    condition INTEGER,
    subscribed_at TEXT,
    unsubscribed_at TEXT,
    PRIMARY KEY (chat_id, number)
);
"""

# Table of the versions up to v3.0.0, which had one row per planned survey date and per planned
# reminder (type REMINDER). It is converted to 'prompts' and 'subscriptions', see db_migration.py.
CREATE_TABLE_SUBSCRIBER = """
CREATE TABLE IF NOT EXISTS subscribers (
    chat_id INTEGER NOT NULL,
    date TEXT NOT NULL,
    type TEXT NOT NULL,
    survey TEXT NOT NULL,
    condition INTEGER NOT NULL,
    state TEXT NOT NULL DEFAULT 'open',
    PRIMARY KEY (chat_id, date, type, survey)
);
"""

# Databases of versions before named surveys have no 'survey' column and a primary key without
# it, so the table is rebuilt first. Their entries get an empty survey name: they belong to no
# survey of the config and are not sent any more (the bot names them at startup).
SUBSCRIBERS_BEFORE_SURVEYS = "subscribers_before_surveys"
MIGRATE_SUBSCRIBERS_TO_SURVEYS = [
    f"ALTER TABLE subscribers RENAME TO {SUBSCRIBERS_BEFORE_SURVEYS}",
    CREATE_TABLE_SUBSCRIBER,
    f"""
    INSERT OR IGNORE INTO subscribers (chat_id, date, type, survey, condition)
    SELECT chat_id, date, CASE type WHEN 'END_REMINDER' THEN 'REMINDER' ELSE type END, '', condition
    FROM {SUBSCRIBERS_BEFORE_SURVEYS}
    """,
    f"DROP TABLE {SUBSCRIBERS_BEFORE_SURVEYS}",
]

# Added after named surveys. What happened to dates that were already over is not known, so they
# are not reported as missed or sent again.
SUBSCRIBERS_MIGRATION_COLUMNS = {
    "state": "ALTER TABLE subscribers ADD COLUMN state TEXT NOT NULL DEFAULT 'open'",
}
SET_PAST_DATES_UNKNOWN = """
UPDATE subscribers
SET state='unknown'
WHERE date<=?
"""

CREATE_TABLE_MESSAGES = """
CREATE TABLE IF NOT EXISTS messages (
    chat_id INTEGER NOT NULL,
    message_id INTEGER NOT NULL,
    type TEXT NOT NULL,
    PRIMARY KEY (chat_id, message_id, type)
);
"""

CREATE_TABLE_OFFSETS = """
CREATE TABLE IF NOT EXISTS offsets (
    chat_id INTEGER PRIMARY KEY,
    offset INTEGER NOT NULL
);
"""

# What participants changed themselves during the study, see participant_changes.py
CREATE_TABLE_PARTICIPANT_CHANGES = """
CREATE TABLE IF NOT EXISTS participant_changes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL,
    changed_at TEXT NOT NULL,
    setting TEXT NOT NULL,       -- 'wakeup_time', 'working_days', 'work_start' or 'time_zone'
    old_value TEXT,              -- "HH:MM", "Mon,Tue", or minutes the participant's clock is ahead
    new_value TEXT NOT NULL
);
"""

CREATE_TABLE_PARTICIPANTS = """
CREATE TABLE IF NOT EXISTS participants (
    chat_id INTEGER PRIMARY KEY,
    first_registered_at TEXT,
    last_registered_at TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    unsubscribed_at TEXT,
    condition INTEGER,
    wakeup_time TEXT,
    working_days TEXT,
    work_start TEXT
);
"""

PARTICIPANT_MIGRATION_COLUMNS = {
    "condition": "ALTER TABLE participants ADD COLUMN condition INTEGER",
    "wakeup_time": "ALTER TABLE participants ADD COLUMN wakeup_time TEXT",
    "working_days": "ALTER TABLE participants ADD COLUMN working_days TEXT",   # e.g. "Mon,Tue,Fri"
    "work_start": "ALTER TABLE participants ADD COLUMN work_start TEXT",
    # the study team ended the subscription; blocked: the person cannot subscribe again
    "removed_at": "ALTER TABLE participants ADD COLUMN removed_at TEXT",
    "blocked": "ALTER TABLE participants ADD COLUMN blocked INTEGER NOT NULL DEFAULT 0",
}

CREATE_TABLE_OUTBOUND_MESSAGES = """
CREATE TABLE IF NOT EXISTS outbound_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL,
    message_id INTEGER NOT NULL,
    message_type TEXT NOT NULL,
    sent_at TEXT NOT NULL
);
"""

CREATE_TABLE_PARTICIPANT_NUMBERS = """
CREATE TABLE IF NOT EXISTS participant_numbers (
    chat_id INTEGER PRIMARY KEY,
    number INTEGER NOT NULL UNIQUE,
    code TEXT NOT NULL,
    assigned_at TEXT NOT NULL
);
"""

# Conditions drawn with the block 'conditions' of the config. Rows are never removed when someone
# unsubscribes, so nobody else gets their place in the block, and they keep their condition.
CREATE_TABLE_CONDITION_ASSIGNMENTS = """
CREATE TABLE IF NOT EXISTS condition_assignments (
    chat_id INTEGER PRIMARY KEY,
    condition INTEGER NOT NULL,  -- numbered from 0, like everywhere in the database
    block INTEGER,               -- numbered from 1; NULL: not drawn from a block
    assigned_at TEXT NOT NULL
);
"""

# Codes that stand for a value in the links, see link_codes.py
CREATE_TABLE_LINK_CODES = """
CREATE TABLE IF NOT EXISTS link_codes (
    kind TEXT NOT NULL,          -- what the value is, e.g. 'condition'
    value INTEGER NOT NULL,
    code TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (kind, value)
);
"""

CREATE_INDEX_OUTBOUND_MESSAGES_CHAT_ID = """
CREATE INDEX IF NOT EXISTS idx_outbound_messages_chat_id
ON outbound_messages (chat_id);
"""

BACKFILL_PARTICIPANTS = """
INSERT OR IGNORE INTO participants (chat_id, first_registered_at, last_registered_at, is_active, condition)
SELECT chat_id, NULL, NULL, 1, condition
FROM subscriptions
WHERE unsubscribed_at IS NULL;
"""

BACKFILL_PARTICIPANT_CONDITIONS = """
UPDATE participants
SET condition=(
    SELECT subscriptions.condition
    FROM subscriptions
    WHERE subscriptions.chat_id=participants.chat_id
    ORDER BY number DESC
    LIMIT 1
)
WHERE condition IS NULL;
"""


# ============================================================
# SUBSCRIPTIONS
# ============================================================

INSERT_SUBSCRIPTION = """
INSERT INTO subscriptions (chat_id, number, condition, subscribed_at)
VALUES (?, ?, ?, ?)
"""

SELECT_LAST_SUBSCRIPTION = """
SELECT number, condition, unsubscribed_at
FROM subscriptions
WHERE chat_id=?
ORDER BY number DESC
LIMIT 1
"""

COMPLETE_SUBSCRIPTION = """
UPDATE subscriptions
SET condition=?, subscribed_at=?
WHERE chat_id=?
AND number=?
"""

END_SUBSCRIPTION = """
UPDATE subscriptions
SET unsubscribed_at=?
WHERE chat_id=?
AND unsubscribed_at IS NULL
"""

END_ALL_SUBSCRIPTIONS = """
UPDATE subscriptions
SET unsubscribed_at=?
WHERE unsubscribed_at IS NULL
"""


# ============================================================
# PROMPTS
# ============================================================

INSERT_PROMPT = """
INSERT INTO prompts (prompt, chat_id, subscription, type, survey, condition, date, state)
VALUES (?, ?, ?, ?, ?, ?, ?, ?)
"""

SELECT_PROMPT_EXISTS = """
SELECT 1
FROM prompts
WHERE prompt=?
"""

SELECT_PROMPT_DATES = """
SELECT date
FROM prompts
WHERE chat_id=?
AND subscription=?
AND type=?
AND survey=?
"""

PROMPT_COLUMNS = (
    "prompts.prompt, prompts.chat_id, prompts.type, prompts.survey, prompts.condition, prompts.date, "
    "prompts.draw, prompts.probability, prompts.sent_survey"
)

SELECT_OPEN_PROMPTS_AT = f"""
SELECT {PROMPT_COLUMNS}
FROM prompts
WHERE date=?
AND type=?
AND survey=?
AND state='open'
ORDER BY chat_id
"""

# in the order in which the start surveys were planned, which is the order of the config
SELECT_OPEN_START_PROMPTS = f"""
SELECT {PROMPT_COLUMNS}
FROM prompts
WHERE type='START'
AND state='open'
ORDER BY id
"""

SELECT_OPEN_SURVEY_DATES = """
SELECT DISTINCT date, survey
FROM prompts
WHERE type IN ('DAILY', 'END')
AND state='open'
ORDER BY date
"""

SELECT_COMING_PROMPTS = f"""
SELECT {PROMPT_COLUMNS}
FROM prompts
WHERE type IN ('DAILY', 'END')
AND state=?
AND chat_id=?
AND date>?
AND subscription=(SELECT MAX(number) FROM subscriptions WHERE subscriptions.chat_id=prompts.chat_id)
ORDER BY date
"""

# The daily links of a period on the clock of the computer, also those that were already skipped, of
# everybody who is subscribed
SELECT_DAILY_PROMPTS_IN_PERIOD = f"""
SELECT {PROMPT_COLUMNS}
FROM prompts
WHERE type='DAILY'
AND (state='open' OR state='skipped' AND date<=:now)
AND date BETWEEN :start AND :end
AND EXISTS (
    SELECT 1 FROM subscriptions
    WHERE subscriptions.chat_id=prompts.chat_id AND number=prompts.subscription AND unsubscribed_at IS NULL)
ORDER BY date
"""

SELECT_RECIPIENTS = """
SELECT DISTINCT chat_id
FROM outbound_messages
WHERE message_type=?
"""

SELECT_OPEN_REMINDERS = f"""
SELECT {PROMPT_COLUMNS}, prompts.reminder_date
FROM prompts
WHERE reminder_state='open'
ORDER BY reminder_date, chat_id
"""

# The prompt whose reminder was answered; only while the subscription it belongs to is running
SELECT_PROMPT_OF_RUNNING_SUBSCRIPTION = f"""
SELECT {PROMPT_COLUMNS}
FROM prompts
JOIN subscriptions
    ON subscriptions.chat_id=prompts.chat_id
    AND subscriptions.number=prompts.subscription
WHERE prompts.chat_id=?
AND subscriptions.unsubscribed_at IS NULL
"""

SET_PROMPT_URL = """
UPDATE prompts
SET url=?
WHERE prompt=?
"""

SET_PROMPT_STATE = """
UPDATE prompts
SET state=?, error=COALESCE(?, error), state_at=?
WHERE prompt=?
"""

MOVE_PROMPT = """
UPDATE prompts
SET date=?, state=?
WHERE prompt=?
"""

SET_PROMPT_SENT = """
UPDATE prompts
SET state='sent', sent_at=?, message_id=?, link_deleted_at=NULL, sent_survey=?
WHERE prompt=?
"""

SET_PROMPT_RESENT = """
UPDATE prompts
SET resent_count=resent_count+1, last_resent_at=?, message_id=?, link_deleted_at=NULL
WHERE prompt=?
"""

SET_LINK_DELETED = """
UPDATE prompts
SET link_deleted_at=?
WHERE chat_id=?
AND message_id=?
"""

SET_REMINDER_PLANNED = """
UPDATE prompts
SET reminder_date=?, reminder_state='open'
WHERE prompt=?
"""

SET_REMINDER_STATE = """
UPDATE prompts
SET reminder_state=?, reminder_state_at=?
WHERE prompt=?
"""

SET_REMINDER_SENT = """
UPDATE prompts
SET reminder_state='sent', reminder_sent_at=?
WHERE prompt=?
"""

SET_REMINDER_ANSWER = """
UPDATE prompts
SET reminder_answer=?, reminder_answered_at=?
WHERE prompt=?
AND chat_id=?
"""

SELECT_OPEN_SURVEYS = """
SELECT DISTINCT survey
FROM prompts
WHERE state='open'
OR reminder_state='open'
"""

SET_OPEN_PROMPTS_MISSED = """
UPDATE prompts
SET state='missed', state_at=?
WHERE state='open'
AND survey=?
AND date<=?
"""

SET_OPEN_REMINDERS_MISSED = """
UPDATE prompts
SET reminder_state='missed', reminder_state_at=?
WHERE reminder_state='open'
AND survey=?
AND reminder_date<=?
"""

CANCEL_PROMPTS = """
UPDATE prompts
SET state='cancelled'
WHERE state='open'
"""

CANCEL_REMINDERS = """
UPDATE prompts
SET reminder_state='cancelled'
WHERE reminder_state='open'
"""

OF_CHAT = "AND chat_id=?"


# ============================================================
# MESSAGES
# ============================================================

INSERT_MESSAGE = """
INSERT OR REPLACE INTO messages (chat_id, message_id, type, sent_at, delete_at)
VALUES (?, ?, ?, ?, ?)
"""

# Columns added after the first release. sent_at: when the message was sent (Telegram only
# lets bots delete messages for 48 hours); delete_at: when it is to be deleted (NULL = only
# when the next link of the same survey is sent). Both are NULL for entries from older versions.
MESSAGE_MIGRATION_COLUMNS = {
    "sent_at": "ALTER TABLE messages ADD COLUMN sent_at TEXT",
    "delete_at": "ALTER TABLE messages ADD COLUMN delete_at TEXT",
}

SELECT_TRACKED_MESSAGES = """
SELECT chat_id, message_id, sent_at
FROM messages
WHERE chat_id=?
AND type=?
"""

SELECT_DUE_MESSAGE_DELETIONS = """
SELECT chat_id, message_id, sent_at
FROM messages
WHERE delete_at IS NOT NULL
AND delete_at<=?
ORDER BY delete_at
"""

SELECT_TRACKED_MESSAGE_TYPE = """
SELECT type
FROM messages
WHERE chat_id=?
AND message_id=?
"""

DELETE_TRACKED_MESSAGE = """
DELETE FROM messages
WHERE chat_id=?
AND message_id=?
"""

# People who are no longer in the database, because a new survey was started. Entries without
# both times are from an old version; how old they are is unknown, but nothing is planned for them.
DELETE_OLD_MESSAGES_OF_FORMER_PARTICIPANTS = """
DELETE FROM messages
WHERE (sent_at<=? OR (sent_at IS NULL AND delete_at IS NULL))
AND chat_id NOT IN (SELECT chat_id FROM participants)
"""

SET_DELETE_AT_FOR_UNSCHEDULED_TYPE = """
UPDATE messages
SET delete_at=?
WHERE type=?
AND delete_at IS NULL
"""

# Keeps messages with a planned deletion, so links still disappear after unsubscribing.
DELETE_MESSAGE = """
DELETE FROM messages
WHERE chat_id=?
AND delete_at IS NULL
"""


# ============================================================
# OFFSETS
# ============================================================

# replaces the offset of an earlier subscription
INSERT_OFFSET = """
INSERT OR REPLACE INTO offsets (chat_id, offset)
VALUES (?, ?)
"""

SELECT_OFFSET = """
SELECT offset
FROM offsets
WHERE chat_id=?
"""


# ============================================================
# PARTICIPANTS
# ============================================================

INSERT_PARTICIPANT_CHANGE = """
INSERT INTO participant_changes (chat_id, changed_at, setting, old_value, new_value)
VALUES (?, ?, ?, ?, ?)
"""

SELECT_PARTICIPANT_CHANGES = """
SELECT participant_changes.*, participant_numbers.code AS participant_number
FROM participant_changes
LEFT JOIN participant_numbers ON participant_numbers.chat_id=participant_changes.chat_id
ORDER BY participant_changes.id
"""

# The answers of a participant to the questions of the subscription, the latest ones after a change
# What is needed to know which day it is for a participant
SELECT_CLOCKS = """
SELECT participants.chat_id, offset, wakeup_time, work_start
FROM participants
LEFT JOIN offsets ON offsets.chat_id=participants.chat_id
"""

SELECT_ANSWERS = """
SELECT wakeup_time, working_days, work_start
FROM participants
WHERE chat_id=?
"""

# The start of the running subscription, and how many minutes the participant's clock was ahead at that
# time, if they have changed the time zone since then
SELECT_SUBSCRIPTION_START = """
SELECT
    subscribed_at,
    (SELECT old_value FROM participant_changes
        WHERE participant_changes.chat_id=subscriptions.chat_id
        AND setting='time_zone'
        AND changed_at>=subscribed_at
        ORDER BY id
        LIMIT 1) AS former_offset
FROM subscriptions
WHERE chat_id=?
ORDER BY number DESC
LIMIT 1
"""

SET_WAKEUP_TIME = """
UPDATE participants
SET wakeup_time=?
WHERE chat_id=?
"""

SET_WORK_START = """
UPDATE participants
SET work_start=?
WHERE chat_id=?
"""

SET_WORKING_DAYS = """
UPDATE participants
SET working_days=?
WHERE chat_id=?
"""

UPSERT_PARTICIPANT = """
INSERT INTO participants (
    chat_id,
    first_registered_at,
    last_registered_at,
    is_active,
    unsubscribed_at,
    condition,
    wakeup_time,
    working_days,
    work_start
)
VALUES (?, ?, ?, 1, NULL, ?, ?, ?, ?)
ON CONFLICT(chat_id) DO UPDATE SET
    last_registered_at=excluded.last_registered_at,
    is_active=1,
    unsubscribed_at=NULL,
    condition=excluded.condition,
    wakeup_time=excluded.wakeup_time,
    working_days=excluded.working_days,
    work_start=excluded.work_start,
    removed_at=NULL,
    blocked=0
"""

MARK_PARTICIPANT_UNSUBSCRIBED = """
UPDATE participants
SET is_active=0, unsubscribed_at=?
WHERE chat_id=?
AND is_active=1
"""

# The study team ended the subscription, see study_group.py
MARK_PARTICIPANT_REMOVED = """
UPDATE participants
SET removed_at=?, blocked=1
WHERE chat_id=?
"""

UNBLOCK_PARTICIPANT = """
UPDATE participants
SET blocked=0
WHERE chat_id=?
AND blocked=1
"""

SELECT_IS_BLOCKED = """
SELECT 1
FROM participants
WHERE chat_id=?
AND blocked=1
"""

MARK_ALL_PARTICIPANTS_UNSUBSCRIBED = """
UPDATE participants
SET is_active=0, unsubscribed_at=?
WHERE is_active=1
"""

INSERT_OUTBOUND_MESSAGE = """
INSERT INTO outbound_messages (chat_id, message_id, message_type, sent_at)
VALUES (?, ?, ?, ?)
"""

# True while a participant still has a survey or reminder date after the given time
# (parameter :now in SURVEY_DATE_FORMAT, which sorts like a date).
HAS_OPEN_SURVEY_DATES = """
EXISTS (
    SELECT 1
    FROM prompts
    WHERE prompts.chat_id=participants.chat_id
    AND (
        (prompts.date>:now AND prompts.state!='cancelled')
        OR (prompts.reminder_date>:now AND prompts.reminder_state!='cancelled')
    )
)
"""

SELECT_PARTICIPANT_SUMMARY = f"""
SELECT
    COUNT(*) AS total_participants,
    COALESCE(SUM(is_active AND {HAS_OPEN_SURVEY_DATES}), 0) AS active_participants,
    COALESCE(SUM(is_active AND NOT {HAS_OPEN_SURVEY_DATES}), 0) AS finished_participants,
    COALESCE(SUM(NOT is_active), 0) AS unsubscribed_participants,
    MIN(first_registered_at) AS first_registration,
    MAX(last_registered_at) AS last_registration
FROM participants
"""

SELECT_OUTBOUND_MESSAGE_COUNTS = """
SELECT message_type, COUNT(*) AS message_count
FROM outbound_messages
GROUP BY message_type
"""

SELECT_PARTICIPANT_OVERVIEW = f"""
SELECT
    participants.chat_id,
    participants.first_registered_at,
    participants.last_registered_at,
    participants.is_active,
    {HAS_OPEN_SURVEY_DATES} AS has_open_survey_dates,
    participants.condition,
    participants.wakeup_time,
    participants.working_days,
    participants.work_start,
    offsets.offset AS time_offset,
    participant_numbers.code AS participant_number,
    COUNT(outbound_messages.id) AS message_count,
    MAX(outbound_messages.sent_at) AS last_message_at
FROM participants
LEFT JOIN offsets ON participants.chat_id=offsets.chat_id
LEFT JOIN participant_numbers ON participants.chat_id=participant_numbers.chat_id
LEFT JOIN outbound_messages ON participants.chat_id=outbound_messages.chat_id
GROUP BY participants.chat_id
ORDER BY
    participants.first_registered_at IS NULL,
    participants.first_registered_at,
    participants.chat_id
"""

# For the files for the data analysis; the chat ID is only needed to connect the tables
SELECT_ANALYSIS_PARTICIPANTS = f"""
SELECT
    participants.*,
    {HAS_OPEN_SURVEY_DATES} AS has_open_survey_dates,
    offsets.offset AS time_offset,
    participant_numbers.code AS participant_number,
    condition_assignments.block AS condition_block,
    condition_assignments.assigned_at AS condition_assigned_at,
    (SELECT COUNT(*) FROM subscriptions WHERE subscriptions.chat_id=participants.chat_id) AS subscriptions,
    (SELECT COUNT(*) FROM prompts WHERE prompts.chat_id=participants.chat_id
        AND prompts.state='sent') AS prompts_sent,
    (SELECT COUNT(*) FROM prompts WHERE prompts.chat_id=participants.chat_id
        AND prompts.state IN ('missed', 'failed')) AS prompts_not_sent,
    (SELECT COUNT(*) FROM prompts WHERE prompts.chat_id=participants.chat_id
        AND prompts.state='withheld') AS prompts_withheld,
    (SELECT COUNT(*) FROM prompts WHERE prompts.chat_id=participants.chat_id
        AND prompts.state='open') AS prompts_open
FROM participants
JOIN participant_numbers ON participants.chat_id=participant_numbers.chat_id
LEFT JOIN offsets ON participants.chat_id=offsets.chat_id
LEFT JOIN condition_assignments ON participants.chat_id=condition_assignments.chat_id
ORDER BY participant_numbers.number
"""

SELECT_ANALYSIS_PROMPTS = """
SELECT prompts.*, participant_numbers.code AS participant_number
FROM prompts
JOIN participants ON prompts.chat_id=participants.chat_id
JOIN participant_numbers ON prompts.chat_id=participant_numbers.chat_id
ORDER BY participant_numbers.number, prompts.date, prompts.id
"""

SELECT_ALL_OUTBOUND_MESSAGES = """
SELECT
    outbound_messages.sent_at,
    outbound_messages.chat_id,
    participant_numbers.code AS participant_number,
    outbound_messages.message_type
FROM outbound_messages
LEFT JOIN participant_numbers ON outbound_messages.chat_id=participant_numbers.chat_id
ORDER BY outbound_messages.id
"""

SELECT_RECENT_OUTBOUND_MESSAGES = """
SELECT chat_id, message_type, sent_at
FROM outbound_messages
ORDER BY id DESC
LIMIT 100
"""

# ============================================================
# PARTICIPANT NUMBERS
# ============================================================

SELECT_PARTICIPANT_NUMBER = """
SELECT code
FROM participant_numbers
WHERE chat_id=?
"""

SELECT_CHATS_WITHOUT_NUMBER = """
SELECT chat_id
FROM participants
WHERE chat_id NOT IN (SELECT chat_id FROM participant_numbers)
ORDER BY first_registered_at IS NULL, first_registered_at, chat_id
"""

COUNT_PARTICIPANT_NUMBERS = """
SELECT COUNT(*) AS used_count
FROM participant_numbers
"""

SELECT_PARTICIPANT_NUMBERS_IN_RANGE = """
SELECT number
FROM participant_numbers
WHERE number BETWEEN ? AND ?
"""

INSERT_PARTICIPANT_NUMBER = """
INSERT INTO participant_numbers (chat_id, number, code, assigned_at)
VALUES (?, ?, ?, ?)
"""

SELECT_PARTICIPANT_NUMBER_CODE = """
SELECT 1
FROM participant_numbers
WHERE code=?
"""

# Upper and lower case and leading zeros do not matter: people type the number
SELECT_PARTICIPANT_WITH_NUMBER = """
SELECT chat_id, code
FROM participant_numbers
WHERE LOWER(code)=LOWER(:text)
OR number=:number
ORDER BY LOWER(code)=LOWER(:text) DESC
LIMIT 1
"""

# The first number from a start value on that nobody has
SELECT_NEXT_PARTICIPANT_NUMBER = """
SELECT MIN(candidate) AS number
FROM (
    SELECT :start AS candidate
    UNION
    SELECT number + 1 FROM participant_numbers WHERE number >= :start
)
WHERE candidate NOT IN (SELECT number FROM participant_numbers)
"""

COUNT_OTHER_PARTICIPANTS = """
SELECT COUNT(*) AS count
FROM participants
WHERE chat_id!=?
"""

SELECT_IS_PARTICIPANT = """
SELECT 1
FROM participants
WHERE chat_id=?
"""

# ============================================================
# Conditions of the block 'conditions', codes in the links
# ============================================================

SELECT_CONDITION_ASSIGNMENT = """
SELECT condition, block
FROM condition_assignments
WHERE chat_id=?
"""

# The newest block and how many participants of each condition it has
SELECT_LAST_BLOCK = """
SELECT block, condition, COUNT(*) AS participants
FROM condition_assignments
WHERE block=(SELECT MAX(block) FROM condition_assignments)
GROUP BY condition
"""

UPSERT_CONDITION_ASSIGNMENT = """
INSERT INTO condition_assignments (chat_id, condition, block, assigned_at)
VALUES (?, ?, ?, ?)
ON CONFLICT(chat_id) DO UPDATE SET
    condition=excluded.condition, block=excluded.block, assigned_at=excluded.assigned_at
"""

SELECT_LINK_CODES = """
SELECT value, code
FROM link_codes
WHERE kind=?
"""

UPSERT_LINK_CODE = """
INSERT INTO link_codes (kind, value, code, created_at)
VALUES (?, ?, ?, ?)
ON CONFLICT(kind, value) DO UPDATE SET code=excluded.code, created_at=excluded.created_at
"""

# ============================================================
# Randomisation within the person
# ============================================================

SELECT_DRAW = """
SELECT draw, probability
FROM prompts
WHERE prompt=?
"""

COUNT_DRAWS = """
SELECT COUNT(draw) AS count
FROM prompts
"""

SET_DRAW = """
UPDATE prompts
SET draw=?, probability=?, drawn_at=?
WHERE prompt=?
"""

# ============================================================
# Status updates for the study team, see study_group.py
# ============================================================

# Until when everything of a kind ('summary' or 'errors') was reported to the group
CREATE_TABLE_STATUS_UPDATES = """
CREATE TABLE IF NOT EXISTS status_updates (
    kind TEXT PRIMARY KEY,
    reported_until TEXT NOT NULL
);
"""

SELECT_STATUS_TIME = "SELECT reported_until FROM status_updates WHERE kind=?"

SET_STATUS_TIME = "INSERT OR REPLACE INTO status_updates (kind, reported_until) VALUES (?, ?)"


def _in_period(column: str) -> str:
    # datetime() also compares times before and after the change to daylight saving time correctly
    return f"(datetime({column}) > datetime(:since) AND datetime({column}) <= datetime(:until))"


COUNT_SUBSCRIPTIONS_IN_PERIOD = f"""
SELECT COUNT(CASE WHEN {_in_period('subscribed_at')} THEN 1 END) AS subscribed,
    COUNT(CASE WHEN {_in_period('unsubscribed_at')} THEN 1 END) AS unsubscribed
FROM subscriptions
"""

COUNT_LINKS_IN_PERIOD = f"""
SELECT COALESCE(sent_survey, survey) AS survey, COUNT(*) AS links, COUNT(DISTINCT chat_id) AS people
FROM prompts
WHERE state='sent' AND {_in_period('sent_at')}
GROUP BY COALESCE(sent_survey, survey)
ORDER BY MIN(sent_at), MIN(id)
"""

# Each of these returns a name and a number
COUNT_IN_PERIOD = {
    "not_delivered": f"SELECT survey, COUNT(*) FROM prompts WHERE state IN ('failed', 'missed') "
                     f"AND {_in_period('state_at')} GROUP BY survey ORDER BY MIN(id)",
    "withheld": f"SELECT survey, COUNT(*) FROM prompts WHERE state='withheld' "
                f"AND {_in_period('state_at')} GROUP BY survey ORDER BY MIN(id)",
    "reminders": f"SELECT survey, COUNT(DISTINCT chat_id) FROM prompts WHERE reminder_state='sent' "
                 f"AND {_in_period('reminder_sent_at')} GROUP BY survey ORDER BY MIN(id)",
    "changes": f"SELECT setting, COUNT(DISTINCT chat_id) FROM participant_changes "
               f"WHERE {_in_period('changed_at')} GROUP BY setting",
}

# failed_before: an earlier link of the same subscription already failed, so the group knows about it
SELECT_UNDELIVERED = f"""
SELECT 'link' AS what, prompts.survey, prompts.date, prompts.state, prompts.error, prompts.chat_id,
    participant_numbers.code AS participant_number,
    EXISTS (
        SELECT 1 FROM prompts AS earlier
        WHERE earlier.chat_id=prompts.chat_id
        AND earlier.subscription=prompts.subscription
        AND earlier.state='failed'
        AND datetime(earlier.state_at) <= datetime(:since)
    ) AS failed_before
FROM prompts
LEFT JOIN participant_numbers ON prompts.chat_id=participant_numbers.chat_id
WHERE prompts.state IN ('failed', 'missed') AND {_in_period('prompts.state_at')}
UNION ALL
SELECT 'reminder', prompts.survey, prompts.reminder_date, prompts.reminder_state, NULL, prompts.chat_id,
    participant_numbers.code, 0
FROM prompts
LEFT JOIN participant_numbers ON prompts.chat_id=participant_numbers.chat_id
WHERE prompts.reminder_state IN ('failed', 'missed') AND {_in_period('prompts.reminder_state_at')}
ORDER BY 3, 2, 7
"""

SELECT_ALL_COMING_PROMPTS = f"""
SELECT {PROMPT_COLUMNS}
FROM prompts
WHERE state='open' AND type IN ('DAILY', 'END') AND date>?
ORDER BY date, survey
"""

# ============================================================
# Problem reports, see problem_reports.py
# ============================================================

# condition:     of the person at that time; NULL if they were not subscribed
# photo:         Telegram's ID of the screenshot, which is only passed on, not stored
# forwarded_at:  when the report was sent to the group of the study team
CREATE_TABLE_PROBLEM_REPORTS = """
CREATE TABLE IF NOT EXISTS problem_reports (
    number INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL,
    reported_at TEXT NOT NULL,
    condition INTEGER,
    description TEXT NOT NULL,
    photo TEXT,
    forwarded_at TEXT
);
"""

# The messages in the group that belong to a report, so replies to them can be passed on
CREATE_TABLE_PROBLEM_REPORT_MESSAGES = """
CREATE TABLE IF NOT EXISTS problem_report_messages (
    group_id INTEGER NOT NULL,
    message_id INTEGER NOT NULL,
    report INTEGER NOT NULL,
    PRIMARY KEY (group_id, message_id)
);
"""

CREATE_TABLE_PROBLEM_REPORT_ANSWERS = """
CREATE TABLE IF NOT EXISTS problem_report_answers (
    report INTEGER NOT NULL,
    answered_at TEXT NOT NULL,
    answer TEXT NOT NULL
);
"""

INSERT_PROBLEM_REPORT = """
INSERT INTO problem_reports (chat_id, reported_at, condition, description, photo)
VALUES (?, ?, (SELECT condition FROM participants WHERE chat_id=?), ?, ?)
"""

SELECT_PROBLEM_REPORT_TIMES = """
SELECT reported_at
FROM problem_reports
WHERE chat_id=?
"""

SELECT_PROBLEM_REPORTS = """
SELECT
    problem_reports.*,
    participant_numbers.code AS participant_number,
    (SELECT MIN(answered_at) FROM problem_report_answers WHERE report=problem_reports.number) AS answered_at
FROM problem_reports
LEFT JOIN participants ON problem_reports.chat_id=participants.chat_id
LEFT JOIN participant_numbers ON participants.chat_id=participant_numbers.chat_id
"""

IS_OPEN_PROBLEM_REPORT = "WHERE problem_reports.forwarded_at IS NULL "
ORDER_OF_PROBLEM_REPORTS = "ORDER BY problem_reports.number"

SELECT_PROBLEM_REPORT_ANSWERS = """
SELECT report, answer
FROM problem_report_answers
ORDER BY rowid
"""

SELECT_RECENT_LINKS = """
SELECT COALESCE(sent_survey, survey) AS survey, sent_at
FROM prompts
WHERE chat_id=?
AND state='sent'
AND sent_at<=?
ORDER BY sent_at DESC, id DESC
LIMIT ?
"""

SET_PROBLEM_REPORT_FORWARDED = """
UPDATE problem_reports
SET forwarded_at=?
WHERE number=?
"""

INSERT_PROBLEM_REPORT_MESSAGE = """
INSERT OR REPLACE INTO problem_report_messages (group_id, message_id, report)
VALUES (?, ?, ?)
"""

SELECT_PROBLEM_REPORT_BY_MESSAGE = """
SELECT problem_reports.number, problem_reports.chat_id
FROM problem_report_messages
JOIN problem_reports ON problem_reports.number=problem_report_messages.report
WHERE problem_report_messages.group_id=?
AND problem_report_messages.message_id=?
"""

INSERT_PROBLEM_REPORT_ANSWER = """
INSERT INTO problem_report_answers (report, answered_at, answer)
VALUES (?, ?, ?)
"""
