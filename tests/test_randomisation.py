"""
Randomisation within the person: the block 'randomisation' of a daily survey.
"""
import math
from collections import Counter

import pytest
from telegram.error import Forbidden, NetworkError

import bot
from bot_utils.analysis_export import CODEBOOK_FILE, PARTICIPANTS_FILE, PROMPTS_FILE, AnalysisExporter
from bot_utils.config import Config
from bot_utils.config_messages import ConfigProblem
from bot_utils.config_validator import ConfigValidationException, ConfigValidator
from bot_utils.db_handler import DbHandler
from bot_utils.link_codes import complete_link_codes
from bot_utils.message_types import DAILY
from bot_utils.randomisation import draw_within, format_probability, read_probabilities
from conftest import survey_entry
from test_analysis_export import read
from test_participant_number_flow import Study
from test_reliable_sending import Outage, planned_retries

URL = "https://survey.example/{survey}?r={participant}&w={within}&p={probability}"
CONTROL = {"name": "control", "url": URL, "message": "Control message"}
REMINDER = {"reminder": {"delayHours": 1, "message": "Filled out?"}}


def randomised(mode, probability=0.5):
    """Settings of the survey 'daily'; its alternative is 'control'."""
    block = {"mode": mode, "probability": probability}
    if mode == "choose":
        block["alternative"] = "control"
    return {"url": URL, "surveyCommand": False, "randomisation": block}


@pytest.fixture
def make_study(tmp_path, config_dict, monkeypatch):
    def make(mode, probability=0.5, daily=None, **settings):
        surveys = {"daily": {**randomised(mode, probability), **(daily or {})}}
        if mode == "choose":
            surveys["alternative"] = CONTROL
        study = Study(tmp_path, config_dict, monkeypatch, survey_settings=surveys, **settings)
        complete_link_codes(study.config_handler.config, study.db_handler)
        return study
    return make


def daily_url(study, chat_id):
    """The link of the randomised date, or None."""
    return next((url for url in study.telegram.urls_for(chat_id) if "w=" in url), None)


def daily_prompt(study, chat_id):
    [row] = study.prompts(chat_id, type=DAILY)
    return row


# -- the draw -----------------------------------------------------------------


@pytest.mark.parametrize("probability", [0.1, 0.5, 0.8])
def test_w_is_1_with_the_given_probability(probability):
    draws = [draw_within(probability, seed=2027, index=index) for index in range(10_000)]
    # 4 standard errors
    assert abs(sum(draws) / 10_000 - probability) < 4 * math.sqrt(probability * (1 - probability) / 10_000)


def test_draws_are_independent_of_the_previous_one():
    draws = [draw_within(0.5, seed=7, index=index) for index in range(10_000)]
    pairs = Counter(zip(draws, draws[1:]))
    assert all(abs(times / 9_999 - 0.25) < 0.02 for times in pairs.values())


def test_probability_0_and_1_are_certain():
    assert {draw_within(0) for _ in range(500)} == {0}
    assert {draw_within(1) for _ in range(500)} == {1}


def test_only_the_seed_makes_draws_predictable():
    def sequence(seed):
        return [draw_within(0.5, seed, index) for index in range(200)]

    assert sequence(1) == sequence(1) != sequence(2)
    assert sequence(None) != sequence(None)


@pytest.mark.parametrize("value, numbers, expected", [
    (0.3, [1, 2], [0.3, 0.3]), (1, [0], [1.0]), ([0.3, 0.6], [1, 2], [0.3, 0.6]),
    ({1: 0.3, 2: 0}, [1, 2], [0.3, 0.0]), ({"2": 0.6, "1": 0.3}, [1, 2], [0.3, 0.6]), ({0: 0.1, 1: 0.2}, [0, 1], [0.1, 0.2]),
])
def test_probabilities_for_all_or_for_each_condition(value, numbers, expected):
    assert read_probabilities(value, numbers) == (expected, None, {})


@pytest.mark.parametrize("value, code, values", [
    (50, "E330", {}), (-0.1, "E330", {}), ("0,5", "E330", {}), (True, "E330", {}), (None, "E330", {}),
    ({1: 0.3, 2: "0.6"}, "E330", {}), ([0.3], "E329", {"given": 1, "count": 2}),
    ({1: 0.3}, "E327", {"conditions": "2"}), ({1: 0.3, 2: 0.6, 3: 0.9}, "E328", {"conditions": "3", "numbers": "1, 2"}),
])
def test_wrong_probabilities_are_explained(value, code, values):
    assert read_probabilities(value, [1, 2]) == ([], code, values)
    assert "randomisation.probability" in ConfigProblem(code, **values)


@pytest.mark.parametrize("probability, text", [(0.3, "0.3"), (1.0, "1"), (0.0, "0"), (1 / 3, "0.3333333333")])
def test_probability_in_the_links(probability, text):
    assert format_probability(probability) == text


# -- config -------------------------------------------------------------------


def errors_of(config_dict, daily, alternative=(), **settings):
    surveys = {"start": [survey_entry("start", "start")], "daily": daily, "alternative": list(alternative)}
    try:
        ConfigValidator.validate_config(Config(**config_dict(surveys=surveys, **settings)))
    except ConfigValidationException as err:
        return err.message_list
    return []


ALTERNATIVE = {"name": "control", "url": "https://survey.example/control", "message": "Control"}


def entry(randomisation, **settings):
    return survey_entry("daily", randomisation=randomisation, **settings)


CHOOSE = {"mode": "choose", "probability": 0.5, "alternative": "control"}


@pytest.mark.parametrize("randomisation, alternative, expected", [
    (5, (), "'randomisation' must consist of the settings"),
    ({"probability": 0.5}, (), "'randomisation.mode' must be \"choose\""),
    ({"mode": "send"}, (), "There is no default"),
    ({"mode": "send_or_skip"}, (), "'randomisation.probability' is missing"),
    ({"mode": "send_or_skip", "probability": 2}, (), "'randomisation.probability' must be a number from 0 to 1"),
    ({"mode": "send_or_skip", "probability": 0.5, "p": 1}, (), "unknown setting 'randomisation.p'"),
    ({"mode": "choose", "probability": 0.5}, (), "'randomisation.alternative' must be the name of a survey"),
    ({"mode": "send_or_skip", "probability": 0.5, "alternative": "control"}, (ALTERNATIVE,), "only used with mode"),
    (CHOOSE, (), "there is no survey 'control' in 'surveys.alternative'"),
    ({"mode": "parameter_only", "probability": 0.5}, (), "must contain '{within}'"),
])
def test_wrong_settings_are_explained(config_dict, randomisation, alternative, expected):
    errors = errors_of(config_dict, [entry(randomisation)], alternative)
    assert any(expected in error for error in errors), errors


def test_right_settings_are_accepted(config_dict):
    assert errors_of(config_dict, [entry(CHOOSE)], [ALTERNATIVE]) == []
    assert errors_of(config_dict, [entry({"mode": "send_or_skip", "probability": 0})]) == []
    assert errors_of(config_dict, [entry({"mode": "parameter_only", "probability": {1: 0.2, 2: 0.4}},
                                         url="https://survey.example/?w={within}")], conditions={"count": 2}) == []


def test_every_condition_needs_a_probability(config_dict):
    [error] = errors_of(config_dict, [entry({"mode": "send_or_skip", "probability": {1: 0.3}})],
                        conditions={"count": 2})
    assert error == ("Survey 'daily' in 'surveys.daily': 'randomisation.probability' has no value for condition 2. "
                     "Every condition needs one.")


def test_an_alternative_that_is_never_sent_is_reported(config_dict):
    [error] = errors_of(config_dict, [survey_entry("daily")], [ALTERNATIVE])
    assert "'control' in 'surveys.alternative' is never sent" in error


@pytest.mark.parametrize("key, value", [("schedule", {"times": ["10:00"]}), ("reminder", {"delayHours": 1}),
                                        ("linkDeletion", {}), ("surveyCommand", True)])
def test_an_alternative_takes_other_settings_from_the_daily_survey(config_dict, key, value):
    [error] = errors_of(config_dict, [entry(CHOOSE)], [{**ALTERNATIVE, key: value}])
    assert f"'{key}' cannot be used here" in error


def test_only_daily_surveys_can_be_randomised(config_dict):
    surveys = config_dict()["surveys"]
    surveys["end"][0]["randomisation"] = {"mode": "send_or_skip", "probability": 0.5}
    with pytest.raises(ConfigValidationException, match="only available for daily surveys"):
        Config(**config_dict(surveys=surveys))


def test_the_survey_command_would_need_a_draw_of_its_own(config_dict):
    [error] = errors_of(config_dict, [entry(CHOOSE, surveyCommand=True)], [ALTERNATIVE])
    assert "'surveyCommand' cannot be used together with 'randomisation'" in error


@pytest.mark.parametrize("placeholder", ["{within}", "{probability}"])
def test_placeholders_without_randomisation_are_reported(config_dict, placeholder):
    [error] = errors_of(config_dict, [survey_entry("daily", url=f"https://survey.example/?x={placeholder}")])
    assert f"contains '{placeholder}', but the survey has no 'randomisation'" in error


def test_the_seed_must_be_a_number(config_dict):
    [error] = errors_of(config_dict, [survey_entry("daily")], randomisationSeed="abc")
    assert "'randomisationSeed' must be a whole number" in error


def test_no_survey_of_an_old_config_is_randomised(config):
    assert config.surveys.randomised() == []


# -- the running bot ----------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("probability, survey, message", [(1, "daily", "Daily reminder"), (0, "control", "Control message")])
async def test_choose_sends_one_of_two_surveys(make_study, probability, survey, message):
    study = make_study("choose", probability)
    await study.subscribe(101)
    await study.send_daily()

    assert study.telegram.sent[-1].text == message
    code = study.config_handler.config.withinCodes[probability]
    assert daily_url(study, 101) == f"https://survey.example/{survey}?r={study.number(101)}&w={code}&p={probability}"
    row = daily_prompt(study, 101)
    assert (row["survey"], row["sent_survey"], row["state"]) == ("daily", survey, "sent")
    assert (row["draw"], row["probability"]) == (probability, probability)
    assert row["drawn_at"] <= row["sent_at"]


@pytest.mark.asyncio
async def test_send_or_skip_records_the_decision_point_without_a_link(make_study, caplog):
    caplog.set_level("INFO")
    study = make_study("send_or_skip", 0, daily=REMINDER)
    await study.subscribe(101)
    sent_before = len(study.telegram.sent)

    await study.send_daily()
    await study.send_daily()

    assert len(study.telegram.sent) == sent_before
    row = daily_prompt(study, 101)
    assert (row["state"], row["draw"], row["sent_at"], row["url"], row["sent_survey"]) == (
        "withheld", 0, None, None, None)
    assert study.reminders() == {}
    assert caplog.text.count("Randomisation of daily survey 'daily' for 101: w=0 (p=0)") == 1


@pytest.mark.asyncio
async def test_send_or_skip_with_w_1_sends_as_usual(make_study):
    study = make_study("send_or_skip", 1, daily=REMINDER)
    await study.subscribe(101)
    await study.send_daily()

    assert daily_prompt(study, 101)["state"] == "sent"
    assert len(study.reminders()) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("probability, code", [(1, "k2"), (0, "a7")])
async def test_parameter_only_always_sends_and_says_w_in_the_link(make_study, probability, code):
    study = make_study("parameter_only", probability, withinCodes=["a7", "k2"])
    await study.subscribe(101)
    await study.send_daily()

    assert f"/daily?r={study.number(101)}&w={code}&" in daily_url(study, 101)
    assert daily_prompt(study, 101)["draw"] == probability


def test_the_result_is_always_a_code_in_the_links(make_study, caplog):
    caplog.set_level("INFO")
    codes = make_study("parameter_only").config_handler.config.withinCodes
    assert len(set(codes.values()) - {"0", "1"}) == 2
    assert f'withinCodes: {{0: "{codes[0]}", 1: "{codes[1]}"}}' in caplog.text


@pytest.mark.asyncio
async def test_every_condition_has_its_own_probability(make_study):
    study = make_study("parameter_only", {1: 0, 2: 1}, conditions={"count": 2, "blockSize": 2})
    for chat_id in range(101, 109):
        await study.subscribe(chat_id)
    await study.send_daily()

    for chat_id in range(101, 109):
        assert daily_prompt(study, chat_id)["draw"] == study.condition(chat_id)


@pytest.mark.asyncio
async def test_everyone_gets_an_own_draw_and_the_seed_repeats_them(make_study, caplog):
    results = []
    for _ in range(2):
        study = make_study("parameter_only", 0.5, randomisationSeed=11)
        with study.db_handler.create_connection() as connection:
            connection.execute("DELETE FROM prompts")
            connection.execute("DELETE FROM subscriptions")
        for chat_id in range(101, 141):
            await study.subscribe(chat_id)
        await study.send_daily()
        results.append([daily_prompt(study, chat_id)["draw"] for chat_id in range(101, 141)])

    assert results[0] == results[1]
    assert 10 <= sum(results[0]) <= 30


@pytest.mark.asyncio
@pytest.mark.parametrize("probability", [0, 1])
async def test_another_attempt_or_a_restart_never_draws_again(make_study, monkeypatch, probability):
    study = make_study("choose", probability)
    await study.subscribe(101)
    outage = Outage(study)
    outage.errors["all"] = NetworkError("offline")
    await study.send("daily", soon_date := reschedule(study, 101))
    assert len(planned_retries(study)) == 1
    before = daily_prompt(study, 101)
    assert (before["draw"], before["state"]) == (probability, "open")

    # the config now says the opposite, and the bot is restarted
    survey = study.config_handler.config.surveys.get("daily")
    survey.randomisation.probabilities = [1 - probability]
    monkeypatch.setattr(bot, "db_handler", DbHandler())
    outage.errors.clear()
    await study.send("daily", soon_date)

    row = daily_prompt(study, 101)
    assert (row["draw"], row["probability"], row["drawn_at"]) == (probability, probability, before["drawn_at"])
    assert row["sent_survey"] == ("daily" if probability else "control")
    assert f"&w={study.config_handler.config.withinCodes[probability]}&p={probability}" in daily_url(study, 101)


def reschedule(study, chat_id):
    """Moves the date of the daily survey to now, so another attempt is still in time."""
    from datetime import datetime
    date_str = datetime.now().strftime("%Y-%m-%d-%H:%M")
    with study.db_handler.create_connection() as connection:
        connection.execute("UPDATE prompts SET date=? WHERE chat_id=? AND type='DAILY'", (date_str, chat_id))
    return date_str


@pytest.mark.asyncio
async def test_no_to_the_reminder_sends_the_same_link_again(make_study):
    study = make_study("choose", 0, daily=REMINDER)
    await study.subscribe(101)
    await study.send_daily()
    first = study.telegram.sent[-1]
    [((date, name), prompt_ids)] = study.reminders().items()
    await bot.send_survey_reminder_async(prompt_ids, date, name)
    assert study.telegram.sent[-1].text == "Filled out?"
    study.config_handler.config.surveys.get("daily").randomisation.probabilities = [1.0]

    await study.answer_reminder(101, prompt_ids[0])

    again = study.telegram.sent[-1]
    assert (again.url, again.text) == (first.url, "Control message")
    row = daily_prompt(study, 101)
    assert (row["draw"], row["sent_survey"], row["resent_count"]) == (0, "control", 1)


@pytest.mark.asyncio
async def test_links_of_both_surveys_replace_each_other(make_study):
    study = make_study("choose", 0, daily={"linkDeletion": {"deleteAtNewLink": True}})
    await study.subscribe(101)
    await study.send_daily()
    study.db_handler.set_prompt_state([daily_prompt(study, 101)["prompt"]], bot.DeliveryState.OPEN)
    with study.db_handler.create_connection() as connection:
        connection.execute("UPDATE prompts SET draw=1 WHERE type='DAILY'")
    study.telegram.delete_message.assert_not_called()

    await study.send_daily()

    study.telegram.delete_message.assert_called_once()
    assert study.telegram.sent[-1].text == "Daily reminder"


@pytest.mark.asyncio
async def test_a_refused_link_keeps_its_draw(make_study):
    study = make_study("send_or_skip", 1)
    await study.subscribe(101)
    study.telegram.send_message.side_effect = Forbidden("blocked")
    await study.send_daily()
    row = daily_prompt(study, 101)
    assert (row["state"], row["draw"]) == ("failed", 1)


@pytest.mark.asyncio
async def test_a_participant_without_a_probability_does_not_stop_the_others(make_study, caplog):
    study = make_study("send_or_skip", {1: 1, 2: 1}, conditions={"count": 2})
    for chat_id in (101, 102):
        await study.subscribe(chat_id)
    with study.db_handler.create_connection() as connection:
        connection.execute("UPDATE prompts SET condition=5 WHERE chat_id=101")

    await study.send_daily()

    assert daily_prompt(study, 101)["state"] == "failed"
    assert daily_prompt(study, 102)["state"] == "sent"
    assert "does not fit the config any more" in caplog.text


@pytest.mark.asyncio
async def test_a_shared_template_has_empty_values_for_other_surveys(tmp_path, config_dict, monkeypatch):
    surveys = {
        "start": [{"name": "start", "message": "Start"}],
        "daily": [{"name": "daily", "message": "Daily", "randomisation": CHOOSE,
                   "schedule": {"dates": ["2099-01-01"], "times": ["09:00"]}}],
        "alternative": [{"name": "control", "message": "Control"}],
    }
    study = Study(tmp_path, config_dict, monkeypatch, surveys=surveys, urlTemplate=URL, participantNumberDigits=3)
    await study.subscribe(101)
    await study.send("daily", "2099-01-01-09:00")

    number, row = study.number(101), daily_prompt(study, 101)
    assert study.telegram.urls_for(101) == [
        f"https://survey.example/start?r={number}&w=&p=",
        f"https://survey.example/{['control', 'daily'][row['draw']]}?r={number}&w={row['draw']}&p=0.5",
    ]


@pytest.mark.asyncio
async def test_the_analysis_files_contain_the_randomisation(make_study):
    study = make_study("choose", {1: 0, 2: 1}, conditions={"count": 2, "blockSize": 2}, withinCodes={1: "k2"})
    for chat_id in (101, 102):
        await study.subscribe(chat_id)
    await study.send_daily()

    files = AnalysisExporter(study.db_handler, study.config_handler.config).contents()

    rows = {row["within"]: row for row in read(files[PROMPTS_FILE]) if row["type"] == "daily"}
    codes = study.config_handler.config.withinCodes
    assert codes[1] == "k2" != codes[0]
    for within, survey in (("0", "control"), ("1", "daily")):
        row = rows[within]
        assert (row["survey"], row["survey_sent"], row["probability"]) == ("daily", survey, f"{within}.0")
        assert (row["condition"], row["within_code"]) == (str(int(within) + 1), codes[int(within)])
        assert row["randomised_at"] <= row["sent_at"]
    start = next(row for row in read(files[PROMPTS_FILE]) if row["type"] == "start")
    assert (start["probability"], start["within"], start["survey_sent"]) == ("", "", "start")
    codebook = {(row["file"], row["column"]): row for row in read(files[CODEBOOK_FILE])}
    assert codebook[PROMPTS_FILE, "within_code"]["values"] == f"{codes[0]} = w=0 | k2 = w=1"
    assert codebook[PROMPTS_FILE, "survey_sent"]["values"] == "start, daily, end, control"


@pytest.mark.asyncio
async def test_withheld_prompts_are_counted_separately(make_study):
    study = make_study("send_or_skip", 0)
    await study.subscribe(101)
    await study.send_daily()

    files = AnalysisExporter(study.db_handler, study.config_handler.config).contents()

    [row] = read(files[PARTICIPANTS_FILE])
    assert (row["prompts_sent"], row["prompts_withheld"], row["prompts_not_sent"], row["prompts_open"]) == (
        "1", "1", "0", "1")
    [daily] = [row for row in read(files[PROMPTS_FILE]) if row["type"] == "daily"]
    assert (daily["status"], daily["survey_sent"], daily["sent_at"]) == ("withheld", "", "")
    assert daily["randomised_at"]


def test_a_database_of_step_3_gets_the_new_column(make_study):
    study = make_study("choose")
    with study.db_handler.create_connection() as connection:
        connection.execute("ALTER TABLE prompts DROP COLUMN drawn_at")
    with DbHandler().create_connection() as connection:
        assert "drawn_at" in {row["name"] for row in connection.execute("PRAGMA table_info(prompts)")}
