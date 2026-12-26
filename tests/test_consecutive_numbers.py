"""
'participantNumberStart', 'participantNumberPrefix' and 'maxParticipants'.
"""
import sqlite3

import pytest

import bot
import bot_utils.db_handler as db_module
from bot_utils.config import Config
from bot_utils.config_validator import ConfigValidationException, ConfigValidator
from bot_utils.db_handler import DbHandler
from bot_utils.operator_texts import OPERATOR_TEXTS
from test_participant_number_flow import Study

URL = "https://survey.example/{participant}"
WITH_NUMBER = {name: {"url": URL} for name in ("start", "daily", "end")}


@pytest.fixture
def db_handler(tmp_path, monkeypatch):
    monkeypatch.setattr(db_module, "DB_FILE", tmp_path / "test.db")
    return DbHandler()


def errors_of(config_dict, **settings):
    surveys = config_dict()["surveys"]
    for section in surveys.values():
        section[0]["url"] = URL
    try:
        ConfigValidator.validate_config(Config(**config_dict(surveys=surveys, **settings)))
    except ConfigValidationException as err:
        return err.message_list
    return []


def test_random_numbers_with_5_digits_stay_the_default(config):
    assert config.number_settings == {"digits": 5, "start": None, "prefix": ""}


@pytest.mark.parametrize("settings, expected", [
    ({"start": 1}, ["1", "2", "3"]),
    ({"start": 100}, ["100", "101", "102"]),
    ({"start": 1, "digits": 3}, ["001", "002", "003"]),
    ({"start": 9, "digits": 2, "prefix": "P"}, ["P09", "P10", "P11"]),
])
def test_consecutive_numbers_in_the_order_of_subscription(db_handler, settings, expected):
    settings = {"digits": 0, **settings}
    assert [db_handler.assign_participant_number(chat_id, **settings) for chat_id in (30, 10, 20)] == expected
    assert db_handler.assign_participant_number(30, **settings) == expected[0]


def test_a_study_can_change_to_consecutive_numbers(db_handler):
    with db_handler.create_connection() as connection:
        for chat_id, number in ((1, 2), (2, 700), (3, 3)):  # drawn at random before
            connection.execute("INSERT INTO participant_numbers VALUES (?, ?, ?, '')", (chat_id, number, str(number)))

    numbers = [db_handler.assign_participant_number(chat_id, 0, start=1) for chat_id in range(10, 14)]

    assert numbers == ["1", "4", "5", "6"]


@pytest.mark.parametrize("start", [None, 23])
def test_no_two_numbers_look_the_same_after_a_new_prefix(db_handler, start):
    with db_handler.create_connection() as connection:
        connection.execute("INSERT INTO participant_numbers VALUES (1, 5000, '123', '')")

    class Draws:
        numbers = [23, 24]

        def choice(self, _):
            return self.numbers.pop(0)

    assert db_handler.assign_participant_number(2, 2, rng=Draws(), start=start, prefix="1") == "124"


def test_two_numbers_are_never_the_same(db_handler):
    db_handler.assign_participant_number(1, 0, start=1)
    with pytest.raises(sqlite3.IntegrityError), db_handler.create_connection() as connection:
        connection.execute("INSERT INTO participant_numbers VALUES (2, 1, '1', '')")


def test_a_prefix_also_works_with_random_numbers(db_handler):
    assert db_handler.assign_participant_number(1, 5, prefix="VP-").startswith("VP-")


@pytest.mark.parametrize("settings, expected", [
    ({"participantNumberStart": 0}, "'participantNumberStart' must be a whole number of at least 1"),
    ({"participantNumberStart": "1"}, "'participantNumberStart' must be"),
    ({"participantNumberPrefix": "P 1"}, "'participantNumberPrefix' must be a text in quotes"),
    ({"participantNumberPrefix": 7}, "'participantNumberPrefix' must be"),
    ({"participantNumberPrefix": "ABCDEFGHIJK"}, "'participantNumberPrefix' must be"),
    ({"participantNumberStart": 1, "participantNumberDigits": 19}, "'participantNumberDigits' must be"),
    ({"maxParticipants": 0}, "'maxParticipants' must be a whole number of at least 1"),
    ({"maxParticipants": "60"}, "'maxParticipants' must be"),
])
def test_wrong_settings_are_explained(config_dict, settings, expected):
    [error] = errors_of(config_dict, **settings)
    assert expected in error


def test_right_settings_are_accepted(config_dict):
    assert errors_of(config_dict, participantNumberStart=1, participantNumberPrefix="P_", maxParticipants=60) == []
    assert errors_of(config_dict, participantNumberStart=1, participantNumberDigits=3) == []


def test_console_names_the_kind_of_number():
    assert OPERATOR_TEXTS["de"].number_format(0) == "fortlaufend"
    assert OPERATOR_TEXTS["en"].number_format(3) == "3 digits"


@pytest.mark.asyncio
async def test_links_contain_the_consecutive_numbers(tmp_path, config_dict, monkeypatch):
    study = Study(tmp_path, config_dict, monkeypatch, survey_settings=WITH_NUMBER,
                  participantNumberStart=1, participantNumberPrefix="P")
    for chat_id in (105, 103):
        await study.subscribe(chat_id)
    await bot.unsubscribe(study.update(105, "/unsubscribe"), study.context())
    await study.subscribe(105)

    assert study.telegram.urls_for(105) == ["https://survey.example/P001"] * 2
    assert study.telegram.urls_for(103) == ["https://survey.example/P002"]


# -- participant limit --------------------------------------------------------


@pytest.mark.asyncio
async def test_nobody_else_can_subscribe_after_the_limit(tmp_path, config_dict, monkeypatch, caplog):
    caplog.set_level("INFO")
    study = Study(tmp_path, config_dict, monkeypatch, maxParticipants=2)
    for chat_id in (101, 102, 103):
        await study.subscribe(chat_id)

    assert [message.text for message in study.telegram.sent if message.chat_id == 103] == ["Full"]
    assert not study.db_handler.is_already_subscribed(103)
    assert "Subscription rejected for 103 because: The study already has 'maxParticipants' participants" in caplog.text


@pytest.mark.asyncio
async def test_unsubscribing_frees_no_place_but_the_same_person_can_come_back(tmp_path, config_dict, monkeypatch):
    study = Study(tmp_path, config_dict, monkeypatch, maxParticipants=2)
    for chat_id in (101, 102):
        await study.subscribe(chat_id)
    await bot.unsubscribe(study.update(101, "/unsubscribe"), study.context())

    await study.subscribe(103)
    await study.subscribe(101)

    assert not study.db_handler.is_already_subscribed(103)
    assert study.db_handler.is_already_subscribed(101)


@pytest.mark.asyncio
async def test_the_last_place_goes_to_whoever_finishes_first(tmp_path, config_dict, monkeypatch):
    study = Study(tmp_path, config_dict, monkeypatch, maxParticipants=1, useTimeZoneCalculation=True)
    answer = study.config_handler.config.subscription_deadline.strftime("%Y.%m.%d-%H:%M")
    contexts = {chat_id: study.context() for chat_id in (101, 102)}
    for chat_id, context in contexts.items():
        await bot.subscribe(study.update(chat_id), context)
    for chat_id, context in contexts.items():
        await bot.subscribe_timezone(study.update(chat_id, answer), context)

    assert study.db_handler.is_already_subscribed(101)
    assert not study.db_handler.is_already_subscribed(102)
    assert study.telegram.sent[-1].text == "Full"
