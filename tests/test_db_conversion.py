"""
Databases of older versions are converted to the delivery protocol (tables 'prompts' and
'subscriptions') when the bot starts, without losing anything.

The files in tests/data were written by the real releases v2.0.0 and v3.0.0.
"""
import sqlite3
from datetime import datetime
from pathlib import Path

import pytest

import bot_utils.db_handler as db_module
from bot_utils.bot_enums import SurveyType
from bot_utils.db_handler import DbHandler

DATA = Path(__file__).parent / "data"


@pytest.fixture
def open_database(tmp_path, monkeypatch):
    """Starts the bot's database class with a database of an older version."""
    monkeypatch.setattr(db_module, "DB_FILE", tmp_path / "userIdDb.db")

    def _open(version, *changes):
        connection = sqlite3.connect(db_module.DB_FILE)
        connection.executescript((DATA / f"database_{version}.sql").read_text(encoding="utf-8"))
        for statement in changes:
            connection.execute(statement)
        connection.commit()
        connection.close()
        return DbHandler()

    return _open


def rows(db_handler, statement, *values):
    with db_handler.create_connection() as connection:
        return [tuple(row) for row in connection.execute(statement, values)]


def test_v3_survey_dates_and_start_links_become_prompts(open_database):
    db_handler = open_database("v3.0.0")

    assert rows(db_handler, "SELECT type, survey, state, condition FROM prompts WHERE chat_id=101 AND type='START'") == [
        ("START", "start", "sent", 1)]
    assert rows(db_handler, "SELECT type, survey, date, state, condition FROM prompts "
                            "WHERE chat_id=101 AND type!='START' ORDER BY date") == [
        ("DAILY", "daily", "2026-12-25-20:57", "sent", 1),
        ("DAILY", "daily", "2099-12-26-06:56", "open", 1),
        ("DAILY", "daily", "2099-12-26-20:57", "open", 1),
        ("DAILY", "daily", "2099-12-27-06:56", "open", 1),
        ("DAILY", "daily", "2099-12-27-20:57", "open", 1),
        ("DAILY", "daily", "2099-12-28-06:56", "open", 1),
        ("END", "end", "2099-12-28-18:00", "open", 1),
    ]
    assert len(db_handler.query_survey_dates()) == 6
    ids = [prompt for prompt, in rows(db_handler, "SELECT prompt FROM prompts")]
    assert len(set(ids)) == len(ids) == 17


def test_v3_subscriptions_are_kept(open_database):
    db_handler = open_database("v3.0.0")

    assert [db_handler.is_already_subscribed(chat_id) for chat_id in (101, 102, 103, 104)] == [True, True, False, False]
    assert db_handler.get_condition(101) == 1
    assert rows(db_handler, "SELECT chat_id, number, subscribed_at, unsubscribed_at FROM subscriptions") == [
        (101, 1, "2026-12-25T20:56:00+00:00", None),
        (102, 1, "2026-12-25T20:56:00+00:00", None),
        (103, 1, "2026-12-25T20:56:00+00:00", "2026-12-25T20:56:00+00:00"),
    ]
    assert db_handler.get_participant_number(102) == "02558"
    assert len(rows(db_handler, "SELECT * FROM messages")) == 7
    assert len(db_handler.get_outbound_messages()) == 10


def test_v3_sending_times_are_only_taken_over_when_they_are_certain(open_database):
    db_handler = open_database("v3.0.0")

    # 102 also got a link with /survey, so it is not certain which message was the planned one
    assert rows(db_handler, "SELECT chat_id, sent_at, message_id FROM prompts "
                            "WHERE survey='daily' AND state='sent' ORDER BY chat_id") == [
        (101, "2026-12-25T20:57:00+00:00", 1014),
        (102, None, None),
    ]
    assert rows(db_handler, "SELECT chat_id, sent_at, message_id FROM prompts WHERE type='START' ORDER BY chat_id") == [
        (101, "2026-12-25T20:56:00+00:00", 1003),
        (102, "2026-12-25T20:56:00+00:00", 1007),
        (103, "2026-12-25T20:56:00+00:00", 1011),
    ]


def test_v3_reminders_stay_planned_with_the_link_they_belong_to(open_database):
    db_handler = open_database("v3.0.0")

    reminders = db_handler.query_reminders()
    assert {key: [p.chat_id for p in db_handler.query_open_reminders(ids)] for key, ids in reminders.items()} == {
        (datetime(2099, 12, 25, 21, 57), "daily"): [101, 102],
        (datetime(2099, 12, 25, 22, 56), "start"): [101, 102],
    }
    assert rows(db_handler, "SELECT type, date FROM prompts WHERE chat_id=101 AND survey='daily' "
                            "AND reminder_date IS NOT NULL") == [("DAILY", "2026-12-25-20:57")]
    # the buttons of a question that v3.0.0 has already sent still work
    assert db_handler.get_prompt_by_reminder(101, "2099-12-25-21:57", "daily").survey == "daily"


def test_v2_dates_are_kept_but_belong_to_no_survey(open_database):
    db_handler = open_database("v2.0.0")

    assert rows(db_handler, "SELECT type, survey, date, state FROM prompts WHERE chat_id=202 ORDER BY date, type") == [
        ("DAILY", "", "2026-12-25-20:59", "unknown"),
        ("END", "", "2026-12-25-20:59", "unknown"),
        ("END", "", "2099-12-25-21:59", "open"),
        ("DAILY", "", "2099-12-26-10:00", "open"),
        ("DAILY", "", "2099-12-26-12:00", "open"),
        ("END", "", "2099-12-27-18:00", "open"),
    ]
    assert [db_handler.is_already_subscribed(chat_id) for chat_id in (201, 202, 203)] == [True, True, False]
    assert [db_handler.get_condition(chat_id) for chat_id in (201, 202)] == [0, 1]
    assert {p["chat_id"]: p["first_registered_at"] for p in db_handler.get_participant_overview()} == {201: None, 202: None}


@pytest.mark.parametrize("version, subscribed, date_count", [("v2.0.0", 202, 12), ("v3.0.0", 102, 18)])
def test_the_old_database_is_saved_and_converted_once(open_database, version, subscribed, date_count):
    db_handler = open_database(version)

    [copy] = db_module.DB_FILE.parent.glob("userIdDb_before_update_*.db")
    connection = sqlite3.connect(copy)
    assert connection.execute("SELECT COUNT(*) FROM subscribers").fetchone() == (date_count,)
    connection.close()

    before = rows(db_handler, "SELECT * FROM prompts")
    assert rows(DbHandler(), "SELECT * FROM prompts") == before
    assert [copy] == list(db_module.DB_FILE.parent.glob("userIdDb_before_update_*.db"))

    # subscribing again works as usual
    db_handler.unsubscribe(subscribed)
    db_handler.register_participant(subscribed, 0)
    db_handler.insert_survey_dates(subscribed, SurveyType.DAILY, "daily", [datetime(2099, 12, 26, 10, 0)], 0)
    assert rows(db_handler, "SELECT number FROM subscriptions WHERE chat_id=?", subscribed) == [(1,), (2,)]
    assert len(rows(db_handler, "SELECT * FROM prompts")) == len(before) + 1


def test_a_failed_conversion_changes_nothing(open_database, monkeypatch):
    def fail(*args):
        raise sqlite3.OperationalError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(db_module.SubscribersConversion, "_convert_reminders", fail)
        with pytest.raises(sqlite3.OperationalError):
            open_database("v3.0.0")

    connection = sqlite3.connect(db_module.DB_FILE)
    tables = {name for name, in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "prompts" not in tables
    assert connection.execute("SELECT COUNT(*) FROM subscribers").fetchone() == (18,)
    connection.close()

    assert len(rows(DbHandler(), "SELECT * FROM prompts")) == 17  # the next start works


def test_someone_who_subscribed_twice_in_v3(open_database):
    db_handler = open_database(
        "v3.0.0", "UPDATE participants SET first_registered_at='2026-12-20T10:00:00+00:00' WHERE chat_id=101")

    # only the last subscription is known, but it is not the first one
    assert rows(db_handler, "SELECT number FROM subscriptions WHERE chat_id=101") == [(2,)]
    assert rows(db_handler, "SELECT DISTINCT subscription FROM prompts WHERE chat_id=101") == [(2,)]


def test_a_database_used_with_an_old_version_again_is_converted_again(open_database):
    db_handler = open_database("v3.0.0")
    count = len(rows(db_handler, "SELECT * FROM prompts"))
    with db_handler.create_connection() as connection:  # what v3.0.0 does when it starts with this database
        connection.execute(
            "CREATE TABLE subscribers (chat_id INTEGER NOT NULL, date TEXT NOT NULL, type TEXT NOT NULL, "
            "survey TEXT NOT NULL, condition INTEGER NOT NULL, state TEXT NOT NULL DEFAULT 'open', "
            "PRIMARY KEY (chat_id, date, type, survey))")
        connection.execute("INSERT INTO subscribers VALUES (500, '2099-01-01-10:00', 'DAILY', 'daily', 0, 'open')")

    db_handler = DbHandler()

    assert len(rows(db_handler, "SELECT * FROM prompts")) == count + 1
    assert db_handler.is_already_subscribed(500)
