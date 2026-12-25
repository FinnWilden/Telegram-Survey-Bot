-- Database written by the release v2.0.0: the bot of that version ran against a local test server.
-- Dates that were still to come at that time are moved to the year 2099, so they stay in the future.
BEGIN TRANSACTION;
CREATE TABLE conditions (
    chat_id INTEGER PRIMARY KEY,
    condition INTEGER NOT NULL
);
CREATE TABLE messages (
    chat_id INTEGER NOT NULL,
    message_id INTEGER NOT NULL,
    type TEXT NOT NULL,
    PRIMARY KEY (chat_id, message_id, type)
);
INSERT INTO "messages" VALUES(201,1008,'DAILY');
INSERT INTO "messages" VALUES(201,1009,'END');
INSERT INTO "messages" VALUES(202,1011,'END');
INSERT INTO "messages" VALUES(202,1010,'DAILY');
CREATE TABLE offsets (
    chat_id INTEGER PRIMARY KEY,
    offset INTEGER NOT NULL
);
CREATE TABLE subscribers (
    chat_id INTEGER NOT NULL,
    date TEXT NOT NULL,
    type TEXT NOT NULL,
    condition INTEGER NOT NULL,
    end_index INTEGER NOT NULL,
    PRIMARY KEY (chat_id, date, type)
);
INSERT INTO "subscribers" VALUES(201,'2026-12-25-20:59','DAILY',0,-1);
INSERT INTO "subscribers" VALUES(201,'2099-12-26-10:00','DAILY',0,-1);
INSERT INTO "subscribers" VALUES(201,'2099-12-26-12:00','DAILY',0,-1);
INSERT INTO "subscribers" VALUES(201,'2026-12-25-20:59','END',0,0);
INSERT INTO "subscribers" VALUES(201,'2099-12-27-18:00','END',0,1);
INSERT INTO "subscribers" VALUES(202,'2026-12-25-20:59','DAILY',1,-1);
INSERT INTO "subscribers" VALUES(202,'2099-12-26-10:00','DAILY',1,-1);
INSERT INTO "subscribers" VALUES(202,'2099-12-26-12:00','DAILY',1,-1);
INSERT INTO "subscribers" VALUES(202,'2026-12-25-20:59','END',1,0);
INSERT INTO "subscribers" VALUES(202,'2099-12-27-18:00','END',1,1);
INSERT INTO "subscribers" VALUES(201,'2099-12-25-21:59','END',0,0);
INSERT INTO "subscribers" VALUES(202,'2099-12-25-21:59','END',1,0);
COMMIT;
