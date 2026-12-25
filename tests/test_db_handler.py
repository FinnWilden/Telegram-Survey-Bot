import random
import sqlite3
import threading
from datetime import datetime, timedelta

import pytest

import bot_utils.db_handler as db_module
from conftest import plan_reminder
from bot_utils.bot_enums import DeliveryState, SurveyType
from bot_utils.db_handler import DbHandler


@pytest.fixture
def db_handler(tmp_path, monkeypatch):
    test_db_file = tmp_path / "test_userIdDb.db"
    monkeypatch.setattr(db_module, "DB_FILE", test_db_file)

    return DbHandler()


def test_initializes_database_tables(db_handler):
    with db_handler.create_connection() as connection:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type='table'
            """
        )
        table_names = {row["name"] for row in cursor.fetchall()}

    assert {"prompts", "subscriptions", "messages", "offsets", "conditions"} <= table_names
    assert "subscribers" not in table_names  # the table of older versions


def add_dates(db_handler, chat_id, dates, condition=0, survey_type=SurveyType.DAILY, survey_name="daily"):
    db_handler.insert_survey_dates(chat_id, survey_type, survey_name, list(dates), condition)


def test_insert_survey_dates_and_is_already_subscribed(db_handler):
    add_dates(db_handler, 123, [datetime(2026, 5, 15, 9, 0), datetime(2026, 5, 16, 9, 0)], condition=2)

    assert db_handler.is_already_subscribed(123) is True
    assert db_handler.is_already_subscribed(999) is False


def test_get_condition(db_handler):
    add_dates(db_handler, 123, [datetime(2026, 5, 15, 9, 0)], condition=2)

    assert db_handler.get_condition(123) == 2


def test_get_condition_raises_for_unknown_subscriber(db_handler):
    with pytest.raises(LookupError):
        db_handler.get_condition(999)


def open_prompts(db_handler, date_str, survey_type, survey_name):
    return [(prompt.chat_id, prompt.condition)
            for prompt in db_handler.query_open_prompts(date_str, survey_type, survey_name)]


def test_query_open_prompts(db_handler):
    add_dates(db_handler, 123, [datetime(2026, 5, 15, 9, 0)], condition=2, survey_name="morning")
    add_dates(db_handler, 456, [datetime(2026, 5, 15, 9, 0)], condition=1, survey_name="morning")
    add_dates(db_handler, 789, [datetime(2026, 5, 15, 9, 0)], condition=1, survey_name="evening")

    assert open_prompts(db_handler, "2026-05-15-09:00", SurveyType.DAILY, "morning") == [
        (123, 2),
        (456, 1),
    ]
    assert open_prompts(db_handler, "2026-05-15-09:00", SurveyType.END, "morning") == []


def test_two_surveys_at_the_same_time_are_both_stored(db_handler):
    add_dates(db_handler, 123, [datetime(2026, 5, 15, 9, 0)], survey_name="morning")
    add_dates(db_handler, 123, [datetime(2026, 5, 15, 9, 0)], survey_name="mood")

    assert sorted(db_handler.query_survey_dates()) == [
        (datetime(2026, 5, 15, 9, 0), "mood"),
        (datetime(2026, 5, 15, 9, 0), "morning"),
    ]


def test_same_survey_date_is_stored_once(db_handler):
    add_dates(db_handler, 123, [datetime(2026, 5, 15, 9, 0), datetime(2026, 5, 15, 9, 0)])

    assert open_prompts(db_handler, "2026-05-15-09:00", SurveyType.DAILY, "daily") == [(123, 0)]


def test_reminders_belong_to_their_prompt(db_handler):
    date_str = "2099-05-15-18:00"
    ids = [*plan_reminder(db_handler, [111], date_str, "final", condition=0),
           *plan_reminder(db_handler, [222], date_str, "final", condition=1)]

    assert [(p.id, p.chat_id, p.condition) for p in db_handler.query_open_reminders(ids)] == [
        (ids[0], 111, 0), (ids[1], 222, 1)]
    assert [p.id for p in db_handler.query_open_reminders([ids[1]])] == [ids[1]]
    # reminders are not survey dates: a broadcast of the survey at that time must not find them
    assert open_prompts(db_handler, date_str, SurveyType.END, "final") == []


def test_prompt_of_a_reminder_answer(db_handler):
    date_str = "2099-05-15-18:00"
    [prompt_id] = plan_reminder(db_handler, [123], date_str, "final")

    assert db_handler.get_prompt_of_running_subscription(123, prompt_id).survey == "final"
    # the buttons of questions sent by v3.0.0 contain the reminder date and the survey
    assert db_handler.get_prompt_by_reminder(123, date_str, "final").id == prompt_id
    for chat_id, survey_name in ((999, "final"), (123, "other")):
        with pytest.raises(LookupError):
            db_handler.get_prompt_by_reminder(chat_id, date_str, survey_name)
    with pytest.raises(LookupError):
        db_handler.get_prompt_of_running_subscription(999, prompt_id)  # prompt of someone else

    db_handler.unsubscribe(123)
    with pytest.raises(LookupError):
        db_handler.get_prompt_of_running_subscription(123, prompt_id)


def test_query_survey_dates(db_handler):
    add_dates(db_handler, 123, [datetime(2026, 5, 15, 9, 0)], condition=2)
    add_dates(db_handler, 456, [datetime(2026, 5, 15, 9, 0)], condition=2)

    assert db_handler.query_survey_dates() == [(datetime(2026, 5, 15, 9, 0), "daily")]


def test_unsubscribe_all(db_handler):
    add_dates(db_handler, 123, [datetime(2026, 5, 15, 9, 0)], condition=2)
    add_dates(db_handler, 456, [datetime(2026, 5, 15, 9, 0)], condition=2)
    db_handler.set_condition(456, 2)

    db_handler.unsubscribe_all()

    assert db_handler.is_already_subscribed(123) is False
    assert db_handler.is_already_subscribed(456) is False
    assert db_handler.query_survey_dates() == []
    assert db_handler.get_used_conditions() == []


def test_set_and_get_used_condition(db_handler):
    db_handler.set_condition(chat_id=123, condition=2)

    assert db_handler.get_used_condition(123) == 2


def test_get_used_condition_raises_for_unknown_chat_id(db_handler):
    with pytest.raises(LookupError):
        db_handler.get_used_condition(999)


def test_get_used_conditions(db_handler):
    db_handler.set_condition(chat_id=111, condition=0)
    db_handler.set_condition(chat_id=222, condition=2)

    assert sorted(db_handler.get_used_conditions()) == [0, 2]


def test_unsubscribe_ends_the_subscription_and_frees_the_condition(db_handler):
    chat_id = 123

    add_dates(db_handler, chat_id, [datetime(2026, 5, 15, 9, 0)], condition=2)
    db_handler.insert_message_id(chat_id, 555, "DAILY:daily")
    db_handler.set_condition(chat_id, 2)

    db_handler.unsubscribe(chat_id)

    assert db_handler.is_already_subscribed(chat_id) is False
    assert db_handler.get_tracked_messages([chat_id], "DAILY:daily") == []

    with pytest.raises(LookupError):
        db_handler.get_used_condition(chat_id)


def test_subscribers_table_from_before_named_surveys_is_migrated(tmp_path, monkeypatch):
    db_file = tmp_path / "old.db"
    with sqlite3.connect(db_file) as connection:
        connection.execute(
            "CREATE TABLE subscribers (chat_id INTEGER NOT NULL, date TEXT NOT NULL, type TEXT NOT NULL, "
            "condition INTEGER NOT NULL, end_index INTEGER NOT NULL, PRIMARY KEY (chat_id, date, type))"
        )
        connection.execute("INSERT INTO subscribers VALUES (1, '2099-01-01-09:00', 'DAILY', 1, -1)")
        connection.execute("INSERT INTO subscribers VALUES (1, '2099-01-02-10:00', 'END_REMINDER', 1, 0)")
    monkeypatch.setattr(db_module, "DB_FILE", db_file)

    migrated = DbHandler()

    # the old dates belong to no survey of the config any more, but the participant stays subscribed
    assert migrated.query_survey_dates() == [(datetime(2099, 1, 1, 9, 0), "")]
    [((reminder_date, name), prompt_ids)] = migrated.query_reminders().items()
    assert (reminder_date, name) == (datetime(2099, 1, 2, 10, 0), "")
    assert [prompt.chat_id for prompt in migrated.query_open_reminders(prompt_ids)] == [1]
    assert migrated.is_already_subscribed(1) is True
    assert migrated.get_condition(1) == 1
    migrated.insert_survey_dates(1, SurveyType.DAILY, "morning", [datetime(2099, 1, 1, 9, 0)], 1)
    assert sorted(migrated.query_survey_dates()) == [
        (datetime(2099, 1, 1, 9, 0), ""),
        (datetime(2099, 1, 1, 9, 0), "morning"),
    ]
    # a second start does not migrate again
    assert len(DbHandler().query_survey_dates()) == 2


def test_insert_and_get_time_offset(db_handler):
    db_handler.insert_time_offset(chat_id=123, offset=3600)

    assert db_handler.get_time_offset(123) == 3600


def test_get_time_offset_returns_zero_if_missing(db_handler):
    assert db_handler.get_time_offset(999) == 0


def test_participant_history_and_outbound_messages_are_persistent(db_handler, monkeypatch):
    timestamps = iter([
        "2026-11-11T10:00:00+01:00",
        "2026-11-11T10:00:00+01:00",
        "2026-11-11T10:05:00+01:00",
        "2026-11-11T10:10:00+01:00",
        "2026-11-11T10:15:00+01:00",
    ])
    monkeypatch.setattr(db_handler, "_timestamp_now", lambda: next(timestamps))

    db_handler.insert_time_offset(123, -3600)
    add_dates(db_handler, 123, [datetime(2099, 1, 1, 9, 0)], condition=1)
    db_handler.register_participant(123, 2)
    db_handler.record_outbound_message(123, 10, "SUBSCRIBE")
    db_handler.register_participant(123, 1, "07:30")
    db_handler.record_outbound_message(123, 11, "DAILY")

    summary = db_handler.get_dashboard_summary()
    participant = db_handler.get_participant_overview()[0]

    assert summary == {
        "total_participants": 1,
        "active_participants": 1,
        "finished_participants": 0,
        "unsubscribed_participants": 0,
        "first_registration": "2026-11-11T10:00:00+01:00",
        "last_registration": "2026-11-11T10:05:00+01:00",
        "message_counts": {"DAILY": 1, "SUBSCRIBE": 1},
    }
    assert participant == {
        "chat_id": 123,
        "first_registered_at": "2026-11-11T10:00:00+01:00",
        "last_registered_at": "2026-11-11T10:05:00+01:00",
        "is_active": True,
        "status": "active",
        "condition": 1,
        "wakeup_time": "07:30",
        "working_days": None,
        "work_start": None,
        "time_offset": -3600,
        "participant_number": None,
        "message_count": 2,
        "last_message_at": "2026-11-11T10:10:00+01:00",
    }
    assert db_handler.get_recent_outbound_messages() == [
        {
            "chat_id": 123,
            "message_type": "DAILY",
            "sent_at": "2026-11-11T10:10:00+01:00",
        },
        {
            "chat_id": 123,
            "message_type": "SUBSCRIBE",
            "sent_at": "2026-11-11T10:00:00+01:00",
        },
    ]

    db_handler.unsubscribe(123)

    participant = db_handler.get_participant_overview()[0]
    assert participant["is_active"] is False
    assert participant["message_count"] == 2
    assert db_handler.get_dashboard_summary()["total_participants"] == 1
    assert db_handler.get_dashboard_summary()["active_participants"] == 0


def test_backfills_existing_subscriber_without_inventing_registration_time(db_handler):
    add_dates(db_handler, 456, [datetime(2026, 11, 12, 9, 0)], condition=0)

    with db_handler.create_connection() as connection:
        connection.execute("DELETE FROM participants WHERE chat_id=?", (456,))
        connection.commit()

    migrated_db_handler = DbHandler()

    participant = migrated_db_handler.get_participant_overview()[0]
    assert participant["chat_id"] == 456
    assert participant["first_registered_at"] is None
    assert participant["condition"] == 0


def test_migrates_participants_table_created_without_parameter_columns(tmp_path, monkeypatch):
    db_file = tmp_path / "old.db"
    monkeypatch.setattr(db_module, "DB_FILE", db_file)
    connection = sqlite3.connect(db_file)
    connection.execute(
        "CREATE TABLE participants (chat_id INTEGER PRIMARY KEY, first_registered_at TEXT, "
        "last_registered_at TEXT, is_active INTEGER NOT NULL DEFAULT 1, unsubscribed_at TEXT)"
    )
    connection.execute("INSERT INTO participants VALUES (789, '2026-11-01T08:00:00+01:00', NULL, 1, NULL)")
    connection.commit()
    connection.close()

    migrated_db_handler = DbHandler()
    migrated_db_handler.register_participant(790, 3, "06:45")

    participants = {p["chat_id"]: p for p in migrated_db_handler.get_participant_overview()}
    assert participants[789]["condition"] is None
    assert participants[789]["first_registered_at"] == "2026-11-01T08:00:00+01:00"
    assert participants[790]["condition"] == 3
    assert participants[790]["wakeup_time"] == "06:45"


# ---------------------------------------------------------------------------
# Participant numbers
# ---------------------------------------------------------------------------


def test_assign_participant_number_has_the_configured_length(db_handler):
    number = db_handler.assign_participant_number(123, 5)

    assert len(number) == 5
    assert number.isdigit()
    assert number != "00000"
    assert db_handler.get_participant_number(123) == number


def test_numbers_are_unique_and_overflow_to_more_digits_instead_of_running_out(db_handler):
    # one digit gives the nine numbers 1-9; participant ten and later get two digits
    numbers = [db_handler.assign_participant_number(chat_id, 1) for chat_id in range(25)]

    assert sorted(numbers[:9]) == [str(n) for n in range(1, 10)]
    assert all(len(number) == 2 and 10 <= int(number) <= 99 for number in numbers[9:])
    assert len(set(numbers)) == 25
    assert db_handler.count_participant_numbers() == 25


def test_leading_zeros_are_kept(db_handler):
    class Always:
        def choice(self, numbers):
            return 42

    assert db_handler.assign_participant_number(123, 5, Always()) == "00042"


def test_assign_participant_number_is_random(db_handler):
    numbers = [db_handler.assign_participant_number(chat_id, 4) for chat_id in range(30)]

    # ascending numbers would mean the number is not drawn at random
    assert numbers != sorted(numbers)


def test_assign_participant_number_uses_given_random_source(db_handler):
    expected = random.Random(42).choice(list(range(1, 1000)))

    assert db_handler.assign_participant_number(123, 3, random.Random(42)) == f"{expected:03d}"


def test_participant_keeps_number_across_calls_unsubscribe_and_restart(db_handler):
    number = db_handler.assign_participant_number(123, 5)

    assert db_handler.assign_participant_number(123, 5) == number
    db_handler.unsubscribe(123)
    db_handler.unsubscribe_all()
    assert db_handler.get_participant_number(123) == number

    restarted_db_handler = DbHandler()
    assert restarted_db_handler.assign_participant_number(123, 5) == number


def test_existing_number_is_kept_when_digits_change(db_handler):
    number = db_handler.assign_participant_number(123, 3)

    assert db_handler.assign_participant_number(123, 6) == number
    assert len(db_handler.assign_participant_number(456, 6)) == 6


def test_shorter_numbers_from_an_old_setting_are_not_given_out_twice(db_handler):
    class Fixed:
        def __init__(self, value):
            self.value = value

        def choice(self, numbers):
            return self.value if self.value in numbers else numbers[0]

    db_handler.assign_participant_number(1, 2, Fixed(42))  # stored as 42, link "42"

    # with 4 digits 42 would be "0042"; the same value must not be reused
    assert db_handler.assign_participant_number(2, 4, Fixed(42)) != "0042"


def test_many_digits_draw_without_listing_every_number(db_handler, monkeypatch):
    monkeypatch.setattr(db_module, "FREE_NUMBER_ENUMERATION_LIMIT", 10)
    numbers = {db_handler.assign_participant_number(chat_id, 12) for chat_id in range(50)}

    assert len(numbers) == 50
    assert all(len(number) == 12 for number in numbers)


def test_many_digits_skip_numbers_already_taken(db_handler, monkeypatch):
    monkeypatch.setattr(db_module, "FREE_NUMBER_ENUMERATION_LIMIT", 1)

    class Draws:
        def __init__(self, values):
            self.values = iter(values)

        def randint(self, low, high):
            return next(self.values)

    assert db_handler.assign_participant_number(1, 2, Draws([7])) == "07"
    assert db_handler.assign_participant_number(2, 2, Draws([7, 7, 8])) == "08"


def test_concurrent_assignments_never_share_a_number(db_handler):
    results = []
    errors = []

    def assign(chat_id):
        try:
            results.append(DbHandler().assign_participant_number(chat_id, 1))
        except Exception as err:  # reported below
            errors.append(err)

    threads = [threading.Thread(target=assign, args=(chat_id,)) for chat_id in range(40)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert len(set(results)) == 40
    assert sorted(int(number) for number in results if len(number) == 1) == list(range(1, 10))


def test_participant_overview_contains_participant_number(db_handler):
    number = db_handler.assign_participant_number(123, 5)
    db_handler.register_participant(123, 0)

    assert db_handler.get_participant_overview()[0]["participant_number"] == number


# ---------------------------------------------------------------------------
# Participant status: active / finished / unsubscribed
# ---------------------------------------------------------------------------


def subscribe(db_handler, chat_id, *dates):
    add_dates(db_handler, chat_id, dates)
    db_handler.register_participant(chat_id, 0)


def status_of(db_handler, chat_id):
    return {p["chat_id"]: p["status"] for p in db_handler.get_participant_overview()}[chat_id]


def test_participant_with_survey_dates_ahead_is_active(db_handler):
    subscribe(db_handler, 1, datetime(2020, 1, 1, 9, 0), datetime(2099, 1, 1, 9, 0))

    assert status_of(db_handler, 1) == "active"


def test_participant_whose_dates_are_all_over_is_finished_but_still_subscribed(db_handler):
    subscribe(db_handler, 1, datetime(2020, 1, 1, 9, 0), datetime(2020, 1, 2, 9, 0))

    assert status_of(db_handler, 1) == "finished"
    # finished participants cannot subscribe a second time
    assert db_handler.is_already_subscribed(1) is True


def test_pending_reminder_keeps_a_participant_active(db_handler):
    subscribe(db_handler, 1, datetime(2020, 1, 1, 9, 0))
    plan_reminder(db_handler, [1], "2099-01-01-10:00", "final")

    assert status_of(db_handler, 1) == "active"


def test_unsubscribed_participant_is_unsubscribed(db_handler):
    subscribe(db_handler, 1, datetime(2099, 1, 1, 9, 0))
    db_handler.unsubscribe(1)

    assert status_of(db_handler, 1) == "unsubscribed"


def test_participant_becomes_finished_once_the_last_date_has_passed(db_handler, monkeypatch):
    subscribe(db_handler, 1, datetime(2030, 6, 1, 9, 0))

    monkeypatch.setattr(db_handler, "_survey_date_now", lambda: "2030-06-01-08:59")
    assert status_of(db_handler, 1) == "active"
    monkeypatch.setattr(db_handler, "_survey_date_now", lambda: "2030-06-01-09:00")
    assert status_of(db_handler, 1) == "finished"


def test_summary_counts_active_finished_and_unsubscribed(db_handler):
    subscribe(db_handler, 1, datetime(2099, 1, 1, 9, 0))
    subscribe(db_handler, 2, datetime(2099, 1, 1, 9, 0))
    subscribe(db_handler, 3, datetime(2020, 1, 1, 9, 0))
    subscribe(db_handler, 4, datetime(2099, 1, 1, 9, 0))
    db_handler.unsubscribe(4)

    summary = db_handler.get_dashboard_summary()

    assert summary["total_participants"] == 4
    assert summary["active_participants"] == 2
    assert summary["finished_participants"] == 1
    assert summary["unsubscribed_participants"] == 1


# ---------------------------------------------------------------------------
# Reminders after a restart
# ---------------------------------------------------------------------------


def test_survey_date_query_does_not_return_reminders_as_surveys(db_handler):
    add_dates(db_handler, 1, [datetime(2099, 1, 1, 9, 0)], survey_type=SurveyType.END, survey_name="final")
    plan_reminder(db_handler, [1], "2099-01-01-10:00", "final")

    assert db_handler.query_survey_dates() == [(datetime(2099, 1, 1, 9, 0), "final")]


def test_query_reminders_groups_prompts_by_date_and_survey(db_handler):
    second, first = plan_reminder(db_handler, [2, 1], "2099-01-01-10:00", "final")
    start = plan_reminder(db_handler, [5], "2099-01-01-10:00", "start")
    later = plan_reminder(db_handler, [3], "2099-01-01-11:30", "final")
    add_dates(db_handler, 4, [datetime(2099, 1, 1, 10, 0)], survey_type=SurveyType.END, survey_name="final")

    assert db_handler.query_reminders() == {
        (datetime(2099, 1, 1, 10, 0), "final"): [first, second],
        (datetime(2099, 1, 1, 10, 0), "start"): start,
        (datetime(2099, 1, 1, 11, 30), "final"): later,
    }


def test_unsubscribe_cancels_pending_reminders(db_handler):
    first, second = plan_reminder(db_handler, [1, 2], "2099-01-01-10:00", "final")

    db_handler.unsubscribe(1)

    assert [prompt.id for prompt in db_handler.query_open_reminders([first, second])] == [second]
    assert db_handler.query_reminders() == {(datetime(2099, 1, 1, 10, 0), "final"): [second]}


# ---------------------------------------------------------------------------
# Delivery protocol
# ---------------------------------------------------------------------------


def rows(db_handler, table="prompts"):
    with db_handler.create_connection() as connection:
        return [dict(row) for row in connection.execute(f"SELECT * FROM {table}")]


def test_every_prompt_has_its_own_id_with_eight_digits(db_handler):
    dates = [datetime(2099, 1, 1) + timedelta(days=day) for day in range(200)]
    add_dates(db_handler, 1, dates)
    add_dates(db_handler, 2, dates)

    ids = [row["prompt"] for row in rows(db_handler)]
    assert len(set(ids)) == 400
    assert all(len(str(prompt_id)) == 8 for prompt_id in ids)
    assert ids != sorted(ids)  # drawn at random


def test_a_prompt_id_that_is_taken_is_drawn_again(db_handler, monkeypatch):
    drawn = iter([10000001, 10000001, 10000002])
    monkeypatch.setattr(db_module.random, "randint", lambda low, high: next(drawn))

    add_dates(db_handler, 1, [datetime(2099, 1, 1), datetime(2099, 1, 2)])

    assert [row["prompt"] for row in rows(db_handler)] == [10000001, 10000002]


def test_unsubscribing_deletes_nothing_and_a_new_subscription_is_kept_apart(db_handler):
    sent_date, open_date = datetime(2099, 1, 1, 9, 0), datetime(2099, 1, 2, 9, 0)
    db_handler.register_participant(1, 0)
    add_dates(db_handler, 1, [sent_date, open_date])
    [prompt] = db_handler.query_open_prompts("2099-01-01-09:00", SurveyType.DAILY, "daily")
    db_handler.set_prompt_url(prompt.id, "https://example.com/daily")
    db_handler.set_prompt_sent(prompt.id, 77, "daily")

    db_handler.unsubscribe(1)

    first, second = rows(db_handler)
    assert (first["state"], first["url"], first["message_id"]) == ("sent", "https://example.com/daily", 77)
    assert second["state"] == "cancelled"
    [subscription] = rows(db_handler, "subscriptions")
    assert subscription["unsubscribed_at"] is not None

    db_handler.register_participant(1, 1)
    add_dates(db_handler, 1, [sent_date, open_date], condition=1)

    assert [(row["subscription"], row["condition"], row["state"]) for row in rows(db_handler)] == [
        (1, 0, "sent"), (1, 0, "cancelled"), (2, 1, "open"), (2, 1, "open")]
    assert db_handler.get_condition(1) == 1
    assert [row["unsubscribed_at"] is None for row in rows(db_handler, "subscriptions")] == [False, True]


def test_a_failed_attempt_keeps_the_error_text(db_handler):
    add_dates(db_handler, 1, [datetime(2099, 1, 1, 9, 0)])
    [prompt] = db_handler.query_open_prompts("2099-01-01-09:00", SurveyType.DAILY, "daily")

    db_handler.set_prompt_state([prompt.id], DeliveryState.OPEN, "NetworkError: offline")
    db_handler.set_prompt_state([prompt.id], DeliveryState.MISSED)

    [row] = rows(db_handler)
    assert (row["state"], row["error"]) == ("missed", "NetworkError: offline")


def test_the_deletion_of_a_link_is_stored_with_its_prompt(db_handler):
    add_dates(db_handler, 1, [datetime(2099, 1, 1, 9, 0)])
    [prompt] = db_handler.query_open_prompts("2099-01-01-09:00", SurveyType.DAILY, "daily")
    db_handler.set_prompt_sent(prompt.id, 77, "daily")

    db_handler.set_link_deleted(1, 78)  # another message
    assert rows(db_handler)[0]["link_deleted_at"] is None
    db_handler.set_link_deleted(1, 77)
    assert rows(db_handler)[0]["link_deleted_at"] is not None

    db_handler.set_prompt_resent(prompt.id, 79)  # visible again
    [row] = rows(db_handler)
    assert (row["link_deleted_at"], row["message_id"], row["resent_count"]) == (None, 79, 1)


# ---------------------------------------------------------------------------
# Remembered messages and planned deletions
# ---------------------------------------------------------------------------


def test_tracked_messages_are_returned_by_chat_and_type(db_handler):
    sent = datetime(2026, 5, 15, 9, 0, 0)
    db_handler.insert_message_id(111, 10, SurveyType.DAILY, sent_at=sent)
    db_handler.insert_message_id(111, 11, SurveyType.DAILY, sent_at=sent)
    db_handler.insert_message_id(222, 12, SurveyType.DAILY, sent_at=sent)
    db_handler.insert_message_id(111, 13, SurveyType.END, sent_at=sent)
    db_handler.insert_message_id(111, 14, "START_LINK", sent_at=sent)

    assert sorted(db_handler.get_tracked_messages([111], SurveyType.DAILY)) == [(111, 10, sent), (111, 11, sent)]
    assert db_handler.get_tracked_messages([111, 222], SurveyType.END) == [(111, 13, sent)]
    assert db_handler.get_tracked_messages([111], "START_LINK") == [(111, 14, sent)]
    # reading does not remove them; only remove_tracked_message does
    assert len(db_handler.get_tracked_messages([111], SurveyType.DAILY)) == 2


def test_due_deletions_include_everything_that_became_due_meanwhile(db_handler):
    now = datetime(2026, 5, 15, 12, 0, 0)
    db_handler.insert_message_id(1, 10, SurveyType.DAILY, delete_at=now - timedelta(hours=5))  # due during downtime
    db_handler.insert_message_id(1, 11, SurveyType.DAILY, delete_at=now)
    db_handler.insert_message_id(1, 12, SurveyType.DAILY, delete_at=now + timedelta(seconds=1))
    db_handler.insert_message_id(1, 13, SurveyType.DAILY)  # no timer

    due = db_handler.get_due_message_deletions(now)

    assert [message_id for _, message_id, _ in due] == [10, 11]


def test_planned_deletion_survives_a_restart(db_handler):
    delete_at = datetime(2026, 5, 15, 12, 0, 0)
    db_handler.insert_message_id(1, 10, SurveyType.END, delete_at=delete_at)

    restarted = DbHandler()

    assert [m for _, m, _ in restarted.get_due_message_deletions(delete_at)] == [10]


def test_remove_tracked_message(db_handler):
    db_handler.insert_message_id(1, 10, SurveyType.DAILY, delete_at=datetime(2020, 1, 1))

    db_handler.remove_tracked_message(1, 10)

    assert db_handler.get_due_message_deletions(datetime(2030, 1, 1)) == []
    assert db_handler.get_tracked_messages([1], SurveyType.DAILY) == []


def test_planned_deletions_are_kept_when_unsubscribing(db_handler):
    db_handler.insert_message_id(1, 10, SurveyType.DAILY, delete_at=datetime(2026, 5, 15, 12, 0))
    db_handler.insert_message_id(1, 11, SurveyType.DAILY)  # would only be deleted at the next link

    db_handler.unsubscribe(1)

    assert [m for _, m, _ in db_handler.get_tracked_messages([1], SurveyType.DAILY)] == [10]


def test_schedule_deletion_for_type_only_sets_missing_times(db_handler):
    deadline = datetime(2026, 5, 20, 20, 0)
    earlier = datetime(2026, 5, 16, 9, 0)
    db_handler.insert_message_id(1, 10, SurveyType.SUBSCRIBE)
    db_handler.insert_message_id(1, 11, SurveyType.SUBSCRIBE, delete_at=earlier)
    db_handler.insert_message_id(1, 12, SurveyType.DAILY)

    assert db_handler.schedule_deletion_for_type(SurveyType.SUBSCRIBE, deadline) == 1
    due = db_handler.get_due_message_deletions(deadline)
    assert sorted(m for _, m, _ in due) == [10, 11]


def test_messages_table_from_an_older_version_is_migrated(tmp_path, monkeypatch):
    db_file = tmp_path / "old.db"
    monkeypatch.setattr(db_module, "DB_FILE", db_file)
    connection = sqlite3.connect(db_file)
    connection.execute(
        "CREATE TABLE messages (chat_id INTEGER NOT NULL, message_id INTEGER NOT NULL, type TEXT NOT NULL, "
        "PRIMARY KEY (chat_id, message_id, type))"
    )
    connection.execute("INSERT INTO messages VALUES (1, 10, 'SUBSCRIBE')")
    connection.commit()
    connection.close()

    migrated = DbHandler()

    # the old entry has no send time; it can still be planned and deleted
    assert migrated.get_tracked_messages([1], SurveyType.SUBSCRIBE) == [(1, 10, None)]
    migrated.schedule_deletion_for_type(SurveyType.SUBSCRIBE, datetime(2026, 5, 20, 20, 0))
    assert migrated.get_due_message_deletions(datetime(2026, 5, 21)) == [(1, 10, None)]
