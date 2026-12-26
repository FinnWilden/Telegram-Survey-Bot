"""
The block 'conditions': number of groups, block or simple randomisation, codes for the links.
"""
import random
from collections import Counter
from io import StringIO

import pytest
import yaml
from rich.console import Console

import bot
import bot_utils.db_handler as db_module
from bot_utils.analysis_export import CODEBOOK_FILE, PARTICIPANTS_FILE, PROMPTS_FILE, AnalysisExporter
from bot_utils.conditions import Conditions, generate_code, parse_conditions
from bot_utils.config import Config
from bot_utils.config_rules import RULES
from bot_utils.config_validator import ConfigValidationException, ConfigValidator
from bot_utils.console_dashboard import ConsoleDashboard
from bot_utils.db_handler import DbHandler
from bot_utils.link_codes import complete_link_codes
from bot_utils.overview_export import OverviewExporter
from test_analysis_export import read
from test_participant_number_flow import Study

URL = "https://survey.example/{name}?r={{participant}}&c={{condition}}"
WITH_CONDITION = {name: {"url": URL.format(name=name)} for name in ("start", "daily", "end")}


@pytest.fixture
def db_handler(tmp_path, monkeypatch):
    monkeypatch.setattr(db_module, "DB_FILE", tmp_path / "test.db")
    return DbHandler()


def parse(block):
    errors = []
    return parse_conditions(block, errors), errors


def errors_of(config_dict, **settings):
    try:
        ConfigValidator.validate_config(Config(**config_dict(**settings)))
    except ConfigValidationException as err:
        return err.message_list
    return []


# -- config -------------------------------------------------------------------


def test_the_block_is_optional_and_only_needs_the_number_of_conditions():
    assert parse(None) == (None, [])
    assert parse({"count": 2}) == (Conditions(count=2), [])
    assert parse({"count": 3, "blockSize": 6}) == (Conditions(count=3, blockSize=6), [])


@pytest.mark.parametrize("codes, expected", [
    ("random", {0: None, 1: None, 2: None}),
    (["X4", "K9", "b_2"], {0: "X4", 1: "K9", 2: "b_2"}),
    ({1: "X4", 3: "K9"}, {0: "X4", 1: None, 2: "K9"}),
    ({"2": "X4"}, {0: None, 1: "X4", 2: None}),  # JSON
])
def test_codes_can_be_given_generated_or_mixed(codes, expected):
    conditions, errors = parse({"count": 3, "codes": codes})
    assert (conditions.codes, errors) == (expected, [])


@pytest.mark.parametrize("block, expected", [
    ("2", "'conditions' must consist of settings"),
    ({}, "'conditions.count' must be a whole number of at least 2"),
    ({"count": 1}, "'conditions.count' must be"),
    ({"count": True}, "'conditions.count' must be"),
    ({"count": 2, "blockSize": 3}, "'conditions.blockSize' must be a multiple of the number of conditions (2), e.g. 4"),
    ({"count": 2, "blockSize": 0}, "'conditions.blockSize' must be a multiple"),
    ({"count": 2, "codes": ["X4"]}, "a list with 2 codes (for 1, 2)"),
    ({"count": 2, "codes": {0: "X4"}}, "Allowed numbers: 1, 2."),
    ({"count": 2, "codes": "X4"}, "'conditions.codes' must be \"random\""),
    ({"count": 2, "codes": ["X4", 17]}, "may only contain texts in quotes"),
    ({"count": 2, "codes": ["X4", "a&b"]}, "may only contain texts in quotes"),
    ({"count": 2, "codes": ["X4", "X4"]}, "contains a code more than once"),
])
def test_wrong_settings_are_explained(block, expected):
    _, [error] = parse(block)
    assert expected in error


def test_a_misspelled_setting_is_reported():
    from bot_utils.config import find_unknown_settings
    assert find_unknown_settings({"conditions": {"count": 2, "blocksize": 4}}) == {
        "conditions.blocksize": "conditions.blockSize"}
    assert find_unknown_settings({"blockSize": 4}) == {"blockSize": "conditions.blockSize"}


def test_url_lists_must_fit_the_number_of_conditions(config_dict):
    assert errors_of(config_dict, conditions={"count": 2}) == []  # two urls per survey in this config
    errors = errors_of(config_dict, conditions={"count": 3})
    assert errors[0].startswith("Survey 'start' has 2 urls, but 'conditions.count' is 3.")
    assert len(errors) == 3


def test_the_condition_in_a_url_needs_several_conditions(config_dict):
    surveys = config_dict()["surveys"]
    for section in surveys.values():
        section[0]["url"] = "https://survey.example/?c={condition}"

    [error] = errors_of(config_dict, surveys=surveys)

    assert "contains '{condition}', but the study has only one condition" in error
    assert errors_of(config_dict, surveys=surveys, conditions={"count": 2}) == []


def test_conditions_count_from_1_only_with_the_block(config_dict):
    old, new = Config(**config_dict()), Config(**config_dict(conditions={"count": 2}))
    assert [old.condition_number(number) for number in (0, 1, None)] == [0, 1, None]
    assert [new.condition_number(number) for number in (0, 1, None)] == [1, 2, None]


# -- randomisation ------------------------------------------------------------


@pytest.mark.parametrize("count, block_size", [(2, 2), (2, 6), (3, 6), (4, 4)])
def test_every_block_contains_each_condition_equally_often(db_handler, count, block_size):
    drawn = [db_handler.draw_condition(chat_id, count, block_size) for chat_id in range(5 * block_size)]

    for number in range(5):
        block = drawn[number * block_size:(number + 1) * block_size]
        assert {entry[1] for entry in block} == {number + 1}
        assert Counter(entry[0] for entry in block) == {c: block_size // count for c in range(count)}


def test_the_order_within_the_blocks_is_random(db_handler):
    rng = random.Random(1)
    drawn = [db_handler.draw_condition(chat_id, 2, 4, rng)[0] for chat_id in range(2400)]
    orders = Counter(tuple(drawn[start:start + 4]) for start in range(0, 2400, 4))

    # 6 possible orders, each expected 100 times
    assert len(orders) == 6
    assert all(65 <= times <= 135 for times in orders.values())


def test_simple_randomisation_draws_independently(db_handler):
    rng = random.Random(1)
    drawn = [db_handler.draw_condition(chat_id, 2, None, rng) for chat_id in range(1000)]

    assert 440 <= sum(condition for condition, _, _ in drawn) <= 560
    assert {block for _, block, _ in drawn} == {None}


def test_a_participant_keeps_condition_and_block(db_handler):
    first = db_handler.draw_condition(1, 2, 2)
    for chat_id in range(2, 8):
        db_handler.draw_condition(chat_id, 2, 2)

    assert first[2] is True
    assert db_handler.draw_condition(1, 2, 2) == (*first[:2], False)


def test_blocks_continue_after_a_restart_and_a_new_block_size(db_handler):
    db_handler.draw_condition(1, 2, 2)
    restarted = DbHandler()
    second = restarted.draw_condition(2, 2, 2)
    assert second[1] == 1
    assert {restarted.draw_condition(1, 2, 2)[0], second[0]} == {0, 1}

    # the current block (2 participants) is filled up to the new size, then the next one begins
    blocks = [restarted.draw_condition(chat_id, 2, 4)[1] for chat_id in range(3, 9)]
    assert blocks == [1, 1, 2, 2, 2, 2]


def test_a_condition_that_no_longer_exists_is_drawn_again(db_handler):
    conditions = [db_handler.draw_condition(chat_id, 3, 3)[0] for chat_id in range(3)]
    chat_id = conditions.index(2)
    condition, _, is_new = db_handler.draw_condition(chat_id, 2, None)
    assert condition in (0, 1)
    assert is_new


# -- codes --------------------------------------------------------------------


def test_generated_codes_are_short_and_different():
    used = set()
    for _ in range(300):
        code = generate_code(used)
        assert RULES["conditions.codes"].accepts(code)
        used.add(code)
    assert len(used) == 300
    assert len(generate_code(set())) == 2


def test_missing_codes_are_generated_once_and_logged(db_handler, config_dict, caplog):
    caplog.set_level("INFO")
    settings = {"count": 3, "codes": {2: "K9"}}
    first, second = (Config(**config_dict(conditions=dict(settings))) for _ in range(2))

    complete_link_codes(first, db_handler)
    complete_link_codes(second, DbHandler())

    codes = first.conditions.codes
    assert codes == second.conditions.codes
    assert codes[1] == "K9"
    assert len(set(codes.values())) == 3
    assert f"1 = {codes[0]}, 2 = K9, 3 = {codes[2]}" in caplog.text


def test_a_generated_code_gives_way_to_the_same_code_in_the_config(db_handler):
    generated = db_handler.complete_link_codes("condition", {0: None, 1: None})
    codes = db_handler.complete_link_codes("condition", {0: generated[1], 1: None})
    assert codes[0] == generated[1] != codes[1]


# -- the running bot ----------------------------------------------------------


@pytest.fixture
def make_study(tmp_path, config_dict, monkeypatch):
    def make(**settings):
        study = Study(tmp_path, config_dict, monkeypatch, survey_settings=WITH_CONDITION, **settings)
        complete_link_codes(study.config_handler.config, study.db_handler)
        return study
    return make


def assignments(study):
    with study.db_handler.create_connection() as connection:
        return {row["chat_id"]: dict(row) for row in connection.execute("SELECT * FROM condition_assignments")}


@pytest.mark.asyncio
async def test_links_contain_the_code_of_the_condition(make_study):
    study = make_study(conditions={"count": 2, "blockSize": 2, "codes": ["X4", "K9"]})
    for chat_id in (101, 102):
        await study.subscribe(chat_id)
    await study.send_daily()

    codes = {}
    for chat_id in (101, 102):
        found = {url.split("c=")[1] for url in study.telegram.urls_for(chat_id)}
        assert len(found) == 1
        codes[chat_id] = found.pop()
        assert codes[chat_id] == ["X4", "K9"][study.condition(chat_id)]
    assert set(codes.values()) == {"X4", "K9"}


@pytest.mark.asyncio
async def test_links_never_show_the_condition_without_codes_in_the_config(make_study):
    study = make_study(conditions={"count": 2, "blockSize": 2})
    for chat_id in (101, 102):
        await study.subscribe(chat_id)

    codes = study.config_handler.config.conditions.codes
    for chat_id in (101, 102):
        assert study.telegram.urls_for(chat_id)[0].endswith(f"&c={codes[study.condition(chat_id)]}")
    assert not {"0", "1", "2"} & set(codes.values()) and len(set(codes.values())) == 2


@pytest.mark.asyncio
async def test_numbers_in_the_links_must_be_written_as_codes(make_study):
    study = make_study(conditions={"count": 2, "blockSize": 2, "codes": ["1", "2"]})
    for chat_id in (101, 102):
        await study.subscribe(chat_id)

    assert sorted(study.telegram.urls_for(chat_id)[0].split("c=")[1] for chat_id in (101, 102)) == ["1", "2"]


def test_no_codes_are_generated_if_no_link_needs_them(config_dict, db_handler, caplog):
    caplog.set_level("INFO")
    config = Config(**config_dict(conditions={"count": 2}))
    complete_link_codes(config, db_handler)
    assert (config.conditions.codes, config.withinCodes) == (None, None)
    assert "odes" not in caplog.text


def test_the_log_shows_the_line_for_the_config_only_for_generated_codes(make_study, caplog):
    caplog.set_level("INFO")
    study = make_study(conditions={"count": 2})
    codes = study.config_handler.config.conditions.codes
    line = f'codes: {{1: "{codes[0]}", 2: "{codes[1]}"}}'
    assert caplog.text.count(line) == 1

    # with this line, a new database leads to the same links
    block = yaml.safe_load(line)
    caplog.clear()
    with study.db_handler.create_connection() as connection:
        connection.execute("DELETE FROM link_codes")
    assert make_study(conditions={"count": 2, **block}).config_handler.config.conditions.codes == codes
    assert "invented" not in caplog.text


@pytest.mark.asyncio
async def test_unsubscribing_frees_no_place_and_the_condition_stays(make_study):
    study = make_study(conditions={"count": 2, "blockSize": 2})
    await study.subscribe(101)
    condition = study.condition(101)
    await bot.unsubscribe(study.update(101, "/unsubscribe"), study.context())

    await study.subscribe(102)
    await study.subscribe(103)
    await study.subscribe(101)

    assert study.condition(101) == condition != study.condition(102)
    rows = assignments(study)
    assert [rows[chat_id]["block"] for chat_id in (101, 102, 103)] == [1, 1, 2]
    assert all(rows[chat_id]["assigned_at"] for chat_id in rows)


@pytest.mark.asyncio
async def test_nobody_uses_up_a_place_by_starting_to_subscribe(tmp_path, config_dict, monkeypatch):
    study = Study(tmp_path, config_dict, monkeypatch, conditions={"count": 2, "blockSize": 2},
                  useTimeZoneCalculation=True)
    await study.subscribe(101)  # does not answer the question
    assert assignments(study) == {}


@pytest.mark.asyncio
async def test_a_study_that_gets_the_block_later_keeps_the_earlier_conditions(tmp_path, config_dict, monkeypatch):
    lists = {name: {"url": [f"https://survey.example/{name}{i}?r={{participant}}" for i in (0, 1)]}
             for name in ("start", "daily", "end")}
    before = Study(tmp_path, config_dict, monkeypatch, survey_settings=lists)
    chat_ids = range(101, 113)
    for chat_id in chat_ids:
        await before.subscribe(chat_id)
    conditions = {chat_id: before.condition(chat_id) for chat_id in chat_ids}

    study = Study(tmp_path, config_dict, monkeypatch, survey_settings=lists, conditions={"count": 2, "blockSize": 4})
    for chat_id in chat_ids:
        await bot.unsubscribe(study.update(chat_id, "/unsubscribe"), study.context())
        await study.subscribe(chat_id)

    assert {chat_id: study.condition(chat_id) for chat_id in chat_ids} == conditions
    assert {row["block"] for row in assignments(study).values()} == {None}
    await study.subscribe(201)
    assert assignments(study)[201]["block"] == 1


@pytest.mark.asyncio
async def test_the_analysis_files_contain_condition_code_and_block(make_study):
    study = make_study(language="de", conditions={"count": 2, "blockSize": 2, "codes": ["X4", "K9"]})
    for chat_id in (101, 102):
        await study.subscribe(chat_id)

    files = AnalysisExporter(study.db_handler, study.config_handler.config).contents()

    rows = read(files[PARTICIPANTS_FILE])
    assert {(row["condition"], row["condition_code"]) for row in rows} == {("1", "X4"), ("2", "K9")}
    assert {row["condition_block"] for row in rows} == {"1"}
    assert all("T" in row["condition_assigned_at"] for row in rows)
    assert {row["condition"] for row in read(files[PROMPTS_FILE])} == {"1", "2"}
    values = {row["column"]: row["values"] for row in read(files[CODEBOOK_FILE]) if row["file"] == PARTICIPANTS_FILE}
    assert values["condition"] == "1, 2"
    assert values["condition_code"] == "X4 = Bedingung 1 | K9 = Bedingung 2"


@pytest.mark.asyncio
async def test_console_and_overview_show_the_number_from_1(make_study, tmp_path):
    study = make_study(conditions={"count": 2, "blockSize": 2})
    for chat_id in (101, 102):
        await study.subscribe(chat_id)

    OverviewExporter(study.db_handler, folder=tmp_path / "export", **bot.overview_settings()).export()
    rows = read((tmp_path / "export" / "participants.csv").read_bytes())
    assert sorted(row["condition"] for row in rows) == ["1", "2"]

    console = Console(file=StringIO(), width=220)
    dashboard = ConsoleDashboard(study.db_handler, console, **bot.overview_settings())
    console.print(dashboard._render_participants())
    shown = [line for line in console.file.getvalue().splitlines() if " 101 " in line or " 102 " in line]
    assert sorted(line.split("│")[6].strip() for line in shown) == ["1", "2"]


@pytest.mark.asyncio
async def test_codes_stay_when_a_new_survey_is_started(make_study, tmp_path):
    study = make_study(conditions={"count": 2, "codes": "random"})
    codes = dict(study.config_handler.config.conditions.codes)
    await study.subscribe(101)

    study.db_handler.archive_and_reset(tmp_path / "closed.db")

    assert assignments(study) == {}
    assert study.db_handler.complete_link_codes("condition", {0: None, 1: None}) == codes
