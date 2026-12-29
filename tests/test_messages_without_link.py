"""
Messages without a link ('url: false'), e.g. for studies in which the message itself is the intervention,
and both kinds of randomisation in one study.
"""
import pytest

from bot_utils.analysis_export import PROMPTS_FILE, AnalysisExporter
from bot_utils.config import Config
from bot_utils.config_validator import ConfigValidationException, ConfigValidator
from bot_utils.link_codes import complete_link_codes
from test_participant_changes import rows
from test_participant_number_flow import DAILY_URL, END_URL, START_URL, Study


def surveys(**probabilities):
    """Three kinds of decision points in one study: tip, activity and diary."""
    p = {"tip": 0.5, "activity": 0.5, "diary": 0.5, **probabilities}
    day = {"surveyDays": [1]}
    return {
        "start": [{"name": "start", "url": START_URL, "message": "Start"}],
        "daily": [
            {"name": "tip", "url": False, "message": "Take a short walk!", "schedule": {**day, "times": ["10:00"]},
             "randomisation": {"mode": "send_or_skip", "probability": p["tip"]}},
            {"name": "activity", "url": f"{DAILY_URL}&w={{within}}", "message": "Exercise", "schedule": {**day, "times": ["11:00"]},
             "randomisation": {"mode": "choose", "probability": p["activity"], "alternative": "control"}},
            {"name": "diary", "url": f"{DAILY_URL}&w={{within}}", "message": "Diary", "schedule": {**day, "times": ["12:00"]},
             "randomisation": {"mode": "parameter_only", "probability": p["diary"]}},
        ],
        "alternative": [{"name": "control", "url": False, "message": "Thanks for taking part."}],
        "end": [{"name": "end", "url": END_URL, "message": "End", "schedule": {"surveyDays": [2], "times": ["10:00"]}}],
    }


@pytest.fixture
def make_study(tmp_path, config_dict, monkeypatch):
    def make(**probabilities):
        study = Study(tmp_path, config_dict, monkeypatch, surveys=surveys(**probabilities), withinCodes=["a7", "k2"])
        complete_link_codes(study.config_handler.config, study.db_handler)
        return study
    return make


async def play_day_1(study):
    """All links of day 1 as {text: url or None}, and the rows of the delivery protocol."""
    await study.subscribe(101)
    before = len(study.telegram.sent)
    for name in ("tip", "activity", "diary"):
        [row] = study.prompts(101, survey=name)
        await study.send(name, row["date"])
    return ({message.text: message.url for message in study.telegram.sent[before:]},
            {name: study.prompts(101, survey=name)[0] for name in ("tip", "activity", "diary")})


@pytest.mark.asyncio
async def test_notification_and_content_can_be_randomised_in_one_study(make_study):
    messages, prompts = await play_day_1(make_study(tip=1, activity=0, diary=0))
    assert list(messages) == ["Take a short walk!", "Thanks for taking part.", "Diary"]
    assert messages["Take a short walk!"] is None and messages["Thanks for taking part."] is None
    assert "w=a7" in messages["Diary"]
    assert [(row["state"], row["draw"], row["sent_survey"]) for row in prompts.values()] == [
        ("sent", 1, "tip"), ("sent", 0, "control"), ("sent", 0, "diary")]
    assert prompts["tip"]["url"] is None and prompts["tip"]["message_id"]


@pytest.mark.asyncio
async def test_the_other_results(make_study):
    study = make_study(tip=0, activity=1, diary=1)
    messages, prompts = await play_day_1(study)
    assert list(messages) == ["Exercise", "Diary"]
    assert "w=k2" in messages["Exercise"] and "w=k2" in messages["Diary"]
    assert prompts["tip"]["state"] == "withheld"
    files = AnalysisExporter(study.db_handler, study.config_handler.config).contents()
    assert {row["survey"]: (row["status"], row["within"], bool(row["url"])) for row in rows(files[PROMPTS_FILE])
            if row["type"] == "daily"} == {
        "tip": ("withheld", "0", False), "activity": ("sent", "1", True), "diary": ("sent", "1", True)}


def daily(config_dict, **settings):
    data = surveys()
    data["daily"] = [{"name": "tip", "url": False, "message": "x", "schedule": {"surveyDays": [1], "times": ["10:00"]}, **settings}]
    del data["alternative"]
    return config_dict(surveys=data)


@pytest.mark.parametrize("settings, codes", [
    ({"surveyCommand": True}, ["E317"]),
    ({"randomisation": {"mode": "parameter_only", "probability": 0.5}}, ["E317"]),
    ({"url": ""}, ["E313"]), ({"url": None}, ["E312"]),
])
def test_what_needs_a_link(config_dict, settings, codes):
    with pytest.raises(ConfigValidationException) as error:
        Config(**daily(config_dict, **settings))
    assert [problem.code for problem in error.value.message_list] == codes


def test_the_other_links_are_checked_as_before(config_dict):
    config = Config(**daily(config_dict))
    assert config.useParticipantNumbers and config.condition_count == 1
    assert ConfigValidator.validate_surveys(config) == [] == ConfigValidator.validate_participant_numbers(config)
    for more in ({"urlTemplate": "https://example.com/?q={survey}&id={participant}"},
                 {"conditions": {"count": 2}, "surveys": {**daily(config_dict)["surveys"], "end": [
                     {**surveys()["end"][0], "url": [END_URL, END_URL]}]}}):
        config = Config(**{**daily(config_dict), **more})
        assert config.surveys.get("tip").url_for(1) is None
        assert ConfigValidator.validate_surveys(config) == [] == ConfigValidator.validate_url_template(config)
