-- Database written by the release v3.0.0: the bot of that version ran against a local test server.
-- Dates that were still to come at that time are moved to the year 2099, so they stay in the future.
BEGIN TRANSACTION;
CREATE TABLE conditions (
    chat_id INTEGER PRIMARY KEY,
    condition INTEGER NOT NULL
);
CREATE TABLE messages (
    chat_id INTEGER NOT NULL,
    message_id INTEGER NOT NULL,
    type TEXT NOT NULL, sent_at TEXT, delete_at TEXT,
    PRIMARY KEY (chat_id, message_id, type)
);
INSERT INTO "messages" VALUES(101,1001,'SUBSCRIBE','2026-12-25 20:56:00',NULL);
INSERT INTO "messages" VALUES(101,1002,'SUBSCRIBE','2026-12-25 20:56:00',NULL);
INSERT INTO "messages" VALUES(102,1005,'SUBSCRIBE','2026-12-25 20:56:00',NULL);
INSERT INTO "messages" VALUES(102,1006,'SUBSCRIBE','2026-12-25 20:56:00',NULL);
INSERT INTO "messages" VALUES(101,1014,'DAILY:daily','2026-12-25 20:57:00',NULL);
INSERT INTO "messages" VALUES(102,1015,'DAILY:daily','2026-12-25 20:57:00',NULL);
INSERT INTO "messages" VALUES(102,1017,'DAILY:daily','2026-12-25 20:57:01',NULL);
CREATE TABLE offsets (
    chat_id INTEGER PRIMARY KEY,
    offset INTEGER NOT NULL
);
CREATE TABLE outbound_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL,
    message_id INTEGER NOT NULL,
    message_type TEXT NOT NULL,
    sent_at TEXT NOT NULL
);
INSERT INTO "outbound_messages" VALUES(1,101,1001,'MESSAGE','2026-12-25T20:56:00+00:00');
INSERT INTO "outbound_messages" VALUES(2,101,1003,'START:start','2026-12-25T20:56:00+00:00');
INSERT INTO "outbound_messages" VALUES(3,102,1005,'MESSAGE','2026-12-25T20:56:00+00:00');
INSERT INTO "outbound_messages" VALUES(4,102,1007,'START:start','2026-12-25T20:56:00+00:00');
INSERT INTO "outbound_messages" VALUES(5,103,1009,'MESSAGE','2026-12-25T20:56:00+00:00');
INSERT INTO "outbound_messages" VALUES(6,103,1011,'START:start','2026-12-25T20:56:00+00:00');
INSERT INTO "outbound_messages" VALUES(7,103,1013,'MESSAGE','2026-12-25T20:56:00+00:00');
INSERT INTO "outbound_messages" VALUES(8,101,1014,'DAILY:daily','2026-12-25T20:57:00+00:00');
INSERT INTO "outbound_messages" VALUES(9,102,1015,'DAILY:daily','2026-12-25T20:57:00+00:00');
INSERT INTO "outbound_messages" VALUES(10,102,1017,'DAILY:daily','2026-12-25T20:57:01+00:00');
CREATE TABLE participant_numbers (
    chat_id INTEGER PRIMARY KEY,
    number INTEGER NOT NULL UNIQUE,
    code TEXT NOT NULL,
    assigned_at TEXT NOT NULL
);
INSERT INTO "participant_numbers" VALUES(101,69924,'69924','2026-12-25T20:56:00+00:00');
INSERT INTO "participant_numbers" VALUES(102,2558,'02558','2026-12-25T20:56:00+00:00');
INSERT INTO "participant_numbers" VALUES(103,87844,'87844','2026-12-25T20:56:00+00:00');
CREATE TABLE participants (
    chat_id INTEGER PRIMARY KEY,
    first_registered_at TEXT,
    last_registered_at TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    unsubscribed_at TEXT,
    condition INTEGER,
    wakeup_time TEXT
);
INSERT INTO "participants" VALUES(101,'2026-12-25T20:56:00+00:00','2026-12-25T20:56:00+00:00',1,NULL,1,'20:56');
INSERT INTO "participants" VALUES(102,'2026-12-25T20:56:00+00:00','2026-12-25T20:56:00+00:00',1,NULL,1,'20:56');
INSERT INTO "participants" VALUES(103,'2026-12-25T20:56:00+00:00','2026-12-25T20:56:00+00:00',0,'2026-12-25T20:56:00+00:00',1,'20:56');
CREATE TABLE subscribers (
    chat_id INTEGER NOT NULL,
    date TEXT NOT NULL,
    type TEXT NOT NULL,
    survey TEXT NOT NULL,
    condition INTEGER NOT NULL,
    state TEXT NOT NULL DEFAULT 'open',
    PRIMARY KEY (chat_id, date, type, survey)
);
INSERT INTO "subscribers" VALUES(101,'2026-12-25-20:57','DAILY','daily',1,'sent');
INSERT INTO "subscribers" VALUES(101,'2099-12-26-06:56','DAILY','daily',1,'open');
INSERT INTO "subscribers" VALUES(101,'2099-12-26-20:57','DAILY','daily',1,'open');
INSERT INTO "subscribers" VALUES(101,'2099-12-27-06:56','DAILY','daily',1,'open');
INSERT INTO "subscribers" VALUES(101,'2099-12-27-20:57','DAILY','daily',1,'open');
INSERT INTO "subscribers" VALUES(101,'2099-12-28-06:56','DAILY','daily',1,'open');
INSERT INTO "subscribers" VALUES(101,'2099-12-28-18:00','END','end',1,'open');
INSERT INTO "subscribers" VALUES(101,'2099-12-25-22:56','REMINDER','start',1,'open');
INSERT INTO "subscribers" VALUES(102,'2026-12-25-20:57','DAILY','daily',1,'sent');
INSERT INTO "subscribers" VALUES(102,'2099-12-26-06:56','DAILY','daily',1,'open');
INSERT INTO "subscribers" VALUES(102,'2099-12-26-20:57','DAILY','daily',1,'open');
INSERT INTO "subscribers" VALUES(102,'2099-12-27-06:56','DAILY','daily',1,'open');
INSERT INTO "subscribers" VALUES(102,'2099-12-27-20:57','DAILY','daily',1,'open');
INSERT INTO "subscribers" VALUES(102,'2099-12-28-06:56','DAILY','daily',1,'open');
INSERT INTO "subscribers" VALUES(102,'2099-12-28-18:00','END','end',1,'open');
INSERT INTO "subscribers" VALUES(102,'2099-12-25-22:56','REMINDER','start',1,'open');
INSERT INTO "subscribers" VALUES(101,'2099-12-25-21:57','REMINDER','daily',1,'open');
INSERT INTO "subscribers" VALUES(102,'2099-12-25-21:57','REMINDER','daily',1,'open');
CREATE INDEX idx_outbound_messages_chat_id
ON outbound_messages (chat_id);
DELETE FROM "sqlite_sequence";
INSERT INTO "sqlite_sequence" VALUES('outbound_messages',10);
COMMIT;
