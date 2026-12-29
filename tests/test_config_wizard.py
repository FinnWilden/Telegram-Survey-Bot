"""
The config wizard: its logic (wizard/core.js) has to come to the same results as the bot.

The JavaScript runs in Node.js, which is installed on the computers of GitHub Actions. Without it,
these tests are skipped.
"""
import copy
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest
import yaml

from bot_utils.config import Config, ConfigValidationException
from bot_utils.config_handler import ConfigFileException, ConfigHandler
from bot_utils.config_warnings import find_warnings
from bot_utils.startup_errors import StartupError, check_api_token
from bot_utils.time_util import TimeUtil

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from build_config_wizard import PAGE, SOURCE, build, wizard_data  # noqa: E402

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None and not os.environ.get("CI"), reason="Node.js is not installed")

# Runs every case: read the file, check it, write it, read the result again
RUNNER = """
const [corePath, yamlPath] = process.argv.slice(1);
const input = JSON.parse(require("fs").readFileSync(0, "utf-8"));
const wizard = require(corePath).create(input.data, require(yamlPath));
const day = wizard.moment("2027-03-03");
const person = { day, wakeup: 450, workStart: 555, workingDays: [0, 1, 3], subscribedAt: day };
console.log(JSON.stringify(input.cases.map((text) => {
  const { config, notes, problem } = wizard.read(text, input.file);
  if (problem) return { problem };
  const result = { config, notes, problems: wizard.check(config), written: wizard.write(config, "de") };
  result.again = wizard.read(result.written).config;
  result.texts = result.problems.map((item) => wizard.describe(item, "de"));
  if (!result.problems.some((item) => item.code[0] === "E" && item.code[1] !== "1")) {
    if (config.excludedDates) result.days = wizard.timeline(config, person).map((event) => `${wizard.formatMoment(event.time).slice(0, 10)} ${event.section}`);
    result.dates = [...config.surveys.daily, ...config.surveys.end].map(
      (survey) => wizard.dateTimes(survey.schedule, person).map(wizard.formatMoment));
    result.links = wizard.allSurveys(config).map(({ survey }) =>
      Array.from({ length: wizard.conditionCount(config) }, (_, condition) => wizard.link(config, survey, condition,
        { participant: "P7", prompt: 12345678, within: survey.randomisation ? 1 : undefined, probability: survey.randomisation ? 0.5 : undefined })));
  }
  return result;
})));
"""


def run_wizard(texts: list[str], file: str = "config.yml") -> list[dict]:
    process = subprocess.run(
        [NODE or "node", "-e", RUNNER, str(SOURCE / "core.js"), str(SOURCE / "vendor" / "js-yaml.min.js")],
        input=json.dumps({"data": wizard_data(), "cases": texts, "file": file}), capture_output=True, encoding="utf-8", timeout=60)
    assert process.returncode == 0, process.stderr
    return json.loads(process.stdout)


def bot_reads(path: Path, text: str) -> tuple[Config | None, set[tuple[str, str]]]:
    """
    What the bot says about a config: the errors, or the warnings the wizard knows as well.
    """
    path.write_text(text, encoding="utf-8")
    try:
        handler = ConfigHandler(config_file=path)
        config, token = handler.config, handler.config.api_token
        problems = [problem for problem in find_warnings(config) if problem.code not in ("W202", "W203", "W302")]
    except ConfigFileException as err:
        config, token, problems = None, err.api_token, err.message_list
    except StartupError as err:
        return None, {(err.code, "")}
    result = {(problem.code, ".".join(map(str, problem.path))) for problem in problems}
    try:
        check_api_token(token, path)
    except StartupError as err:
        result.add((err.code, "api_token"))
    return config, result


# -- configs ------------------------------------------------------------------------------------------


TOKEN = "123456:abc-DEF"


def base(**changes) -> dict:
    data = {
        "api_token": TOKEN,
        "subscription_start_date": "2027-03-01 08:00",
        "subscription_deadline": "2027-03-14 20:00",
        "surveys": {
            "start": [{"name": "start", "url": "https://e.com/s", "message": "Hi"}],
            "daily": [{"name": "daily", "url": "https://e.com/d", "message": "Hi",
                       "schedule": {"surveyDays": "1-7", "times": ["10:00"]}}],
            "end": [{"name": "end", "url": "https://e.com/e", "message": "Hi",
                     "schedule": {"surveyDays": [8], "times": ["18:00"]}}],
        },
    }
    data.update(changes)
    return {key: value for key, value in data.items() if value != "REMOVE"}


def daily(**changes) -> dict:
    data = base()
    survey = {**data["surveys"]["daily"][0], **changes}
    data["surveys"]["daily"] = [{key: value for key, value in survey.items() if value != "REMOVE"}]
    return data


def schedule(**settings) -> dict:
    return daily(schedule=settings)


def with_urls(start="https://e.com/s", day="https://e.com/d", end="https://e.com/e", **changes) -> dict:
    data = base(**changes)
    for section, url in (("start", start), ("daily", day), ("end", end)):
        data["surveys"][section][0]["url"] = url
        if url is None:
            del data["surveys"][section][0]["url"]
    return data


def draws(alternative=None, conditions=None, url="https://e.com/d", **settings) -> dict:
    data = daily(randomisation=settings, url=url)
    if alternative:
        data["surveys"]["alternative"] = [{"name": alternative, "url": "https://e.com/a", "message": "Hi"}]
    if conditions:
        data["conditions"] = {"count": conditions}
    return data


DAYS, TIMES = {"surveyDays": "1-7"}, {"times": ["10:00", "16:30"]}
CONFIGS = [
    base(), base(language="de"), base(language="fr"), base(api_token=""), base(api_token="YOUR_TELEGRAM_BOT_TOKEN"),
    base(api_token="abc"), base(subscription_start_date="2027-04-01 08:00"), base(subscription_deadline="01.03.2027"),
    base(subscription_deadline="REMOVE"), base(subscription_deadline="2027-02-30 08:00"),
    *(base(maxParticipants=value) for value in (1, 0, 2.5, "5", True)),
    *(base(maxSendDelayMinutes=value) for value in (60, 0)),
    *(base(participantNumberStart=value) for value in (1, 0, 10 ** 12, 10 ** 12 + 1)),
    *(base(participantNumberPrefix=value) for value in ("P", "P-_9", "Pä", "x" * 11, 5)),
    base(randomisationSeed=5), base(randomisationSeed="x"), base(useTimeZoneCalculation=True),
    base(useTimeZoneCalculation="ja"), base(deleteOldLinksBeforeNewLink=False, deleteSubscriptionSetupMessages=True),
    base(linkDeletionSettings={"deleteOldLinksBeforeNewLink": True, "deleteSubscriptionSetupMessages": False}),
    base(texts={"welcome": "Hallo 😀\nZeile 2: \"x\" # y \u2028 ü"}), base(texts={"welcome": 5}), base(texts=None),
    base(help={"helpEnabled": False}), base(help={"helpEnabled": "no"}),
    base(problemReports=True), base(problemReports=False), base(problemReports="x"), base(problemReports={}),
    base(problemReports={"groupId": -5}), base(problemReports={"groupId": 5}),
    base(problemReports={"groupId": -5, "allowScreenshots": True}), base(problemReports={"allowScreenshots": True}),
    base(problemReports={"allowScreenshots": "x"}), base(problemReports=True, help={"helpEnabled": False}),
    base(studyGroup=True), base(studyGroup=False), base(studyGroup={}), base(studyGroup="x"),
    *(base(studyGroup={"groupId": -5, **more}) for more in (
        {}, {"statusMinutes": 15}, {"statusMinutes": 0}, {"statusMinutes": "x"}, {"statusMinutes": 30, "errors": True},
        {"errors": False}, {"surveys": "x", "changes": 1}, {"subscriptions": False, "startAndStop": False})),
    base(studyGroup={"groupId": -5, "unsubscribeParticipants": True}), base(studyGroup={"groupId": -5, "unsubscribeParticipants": "x"}),
    base(studyGroup={"groupId": -5, "unsubscribeParticipants": False}),
    base(studyGroup={"groupId": 5}), base(studyGroup={"groupId": "x", "surveys": False}), base(studyGroup={"errors": False}),
    base(studyGroup=True, problemReports={"groupId": -5}), base(studyGroup=True, problemReports=True),
    base(studyGroup={"errors": False}, problemReports={"groupId": -5, "allowScreenshots": True}),
    base(studyGroup={"groupId": -5}, problemReports={"allowScreenshots": True}),
    base(studyGroup={"groupId": 5}, problemReports={"allowScreenshots": True}),
    base(studyGroup=True, problemReports={"groupId": 5}), base(studyGroup={"groupId": -6}, problemReports={"groupId": -5}),
    *(base(participantChanges=value) for value in (
        None, {}, {"wakeupTime": True}, {"timeZone": True}, {"wakeupTime": False, "timeZone": False},
        {"timeZone": "x"}, {"wakeupTime": True, "timeZone": True}, {"wakeupTime": "x", "timeZone": True})),
    {**schedule(**DAYS, delayMinutesAfterWakeup=[30]), "participantChanges": {"wakeupTime": True}},
    base(participantChanges={"workingDays": True, "workStart": True}), base(participantChanges={"workStart": "x"}),
    {**schedule(**DAYS, weekdays="workingDays", times=["10:00"]), "participantChanges": {"workingDays": True, "workStart": True}},
    {**schedule(**DAYS, delayMinutesAfterWorkStart=5), "participantChanges": {"workingDays": True, "workStart": True}},
    # messages without a link
    *(base(**{"surveys": {**base()["surveys"], "daily": [{**base()["surveys"]["daily"][0], "url": False, **more}]}, **general})
      for more, general in (
          ({}, {}), ({"surveyCommand": True}, {}), ({"randomisation": {"mode": "send_or_skip", "probability": 0.5}}, {}),
          ({"randomisation": {"mode": "parameter_only", "probability": 0.5}, "surveyCommand": True}, {}),
          ({}, {"urlTemplate": "https://example.com/{survey}"}), ({}, {"conditions": {"count": 2}}))),
    # excluded dates
    *(base(excludedDates=value) for value in (
        {}, [], "x", ["2027-05-01"], {"dates": []}, {"dates": "2027-05-01"}, {"dates": ["2027-05-01", "2027-05-01"]},
        {"dates": ["2027-5-1"], "message": "Holiday"}, {"dates": ["1.5.2027"]}, {"dates": ["2027-02-30", 5]}, {"message": "Holiday"},
        {"dates": ["2027-05-01"], "message": 5, "messageDaysBefore": 8, "messageTime": "25:00"},
        {"dates": ["2027-05-01"], "message": "Holiday", "messageDaysBefore": 0, "messageTime": "07:30"},
        {"dates": ["2027-05-01"], "messageDaysBefore": 2, "messageTime": "07:30"}, {"dates": ["2027-05-01"], "messageDaysBefore": 1},
        {"dates": ["2027-05-01"], "message": " ", "messageDaysBefore": 0}, {"dates": ["2027-05-01"], "messageDaysBefore": "1"})),
    base(analysisExport={"dailyTime": "03:00", "separator": ",", "adminIds": [5]}),
    base(analysisExport={"excel": True}), base(analysisExport={"excel": "x"}),
    base(studyGroup={"groupId": -5, "dataExport": True}), base(studyGroup={"groupId": -5, "dataExport": 1}),
    base(analysisExport={"dailyTime": "3", "separator": "|", "adminIds": [-5]}), base(analysisExport={"adminIds": 5}),
    # conditions
    *(base(conditions=value) for value in (
        {"count": 2}, {"count": 1}, {"count": "2"}, {"count": 2, "blockSize": 4}, {"count": 3, "blockSize": 4},
        {"count": 3, "blockSize": 0}, {"count": 2, "codes": "random"}, {"count": 2, "codes": ["A", "B"]},
        {"count": 2, "codes": ["A", "A"]}, {"count": 2, "codes": ["A"]}, {"count": 2, "codes": ["A", "ä"]},
        {"count": 2, "codes": {2: "X4"}})),
    base(withinCodes="random"), base(withinCodes=["a", "b"]), base(withinCodes=["a", "a"]), base(withinCodes={1: "x"}),
    base(withinCodes=["a"]),
    # links
    with_urls(day=["https://e.com/1", "https://e.com/2"]),
    with_urls(day=["https://e.com/1", "https://e.com/2"], end=["a", "b", "c"]),
    with_urls(day=["https://e.com/1", "https://e.com/2"], conditions={"count": 2}),
    with_urls(day=["https://e.com/1", "https://e.com/2"], conditions={"count": 3}),
    with_urls(day=["https://e.com/1"]), with_urls(day=[]), with_urls(day=" "), with_urls(day=5),
    with_urls(day=["https://e.com/1", 5]), with_urls(day=None),
    with_urls(None, None, None, urlTemplate="https://e.com/?q={survey}"),
    with_urls(None, None, None, urlTemplate="https://e.com/"), with_urls(None, None, None, urlTemplate=" "),
    with_urls(*(f"https://e.com/{name}?r={{participant}}&p={{prompt}}" for name in "sde")),
    with_urls("https://e.com/?r={participant}", "https://e.com/d"),
    with_urls(*(f"https://e.com/{name}?r={{participant}}" for name in "sde"), participantNumberDigits=0),
    with_urls(*(f"https://e.com/{name}?r={{participant}}" for name in "sde"), participantNumberDigits=0,
              participantNumberStart=5),
    with_urls(*(f"https://e.com/{name}?r={{participant}}" for name in "sde"), participantNumberDigits=19),
    *(with_urls(day=f"https://e.com/?x={written}") for written in (
        "{particpant}", "{Participant}", "{participants}", "{ participant }", "{participant", "participant}", "{partcipant_id}",
        "{promt}", "{prompts}", "{surveys}", "{sruvey}", "{conditon}", "{wthin}", "{withn}", "{probabilty}", "{name}", "{x}",
        "{user}", "{token}", "{part}", "{number}", "{serve}", "{province}")),
    with_urls(day="https://e.com/?p={prompt}"), with_urls(day="https://e.com/?c={condition}"),
    with_urls(day="https://e.com/?c={condition}&s={survey}", conditions={"count": 2, "codes": ["A", "B"]}),
    with_urls(day="https://e.com/?c={condition}", conditions={"count": 3}),
    with_urls(day="https://e.com/?c={condition}", conditions={"count": 3, "codes": {2: "X4"}}),
    with_urls(day="https://e.com/?w={within}"), with_urls(day="https://e.com/?w={probability}"),
    # randomisation within the person
    draws(mode="send_or_skip", probability=0.5), draws(mode="send_or_skip"), draws(mode="x", probability=0.5),
    draws(mode="send_or_skip", probability=1.5), draws(mode="send_or_skip", probability=[0.5, 0.2]),
    draws(mode="send_or_skip", probability=[0.5, 0.2], conditions=2),
    draws(mode="send_or_skip", probability=[0.5, 2], conditions=2),
    draws(mode="send_or_skip", probability={1: 0.5, 2: 0.2}, conditions=2),
    draws(mode="send_or_skip", probability=0.5, alternative="other"),
    draws(mode="choose", probability=0.5, alternative="other"),
    {**draws(mode="choose", probability=0.5, alternative="other"), "withinCodes": ["n", "y"]},
    draws(mode="parameter_only", probability=0.5),
    draws(mode="parameter_only", probability=0.5, url="https://e.com/?w={within}&p={probability}"),
    daily(randomisation=5), daily(randomisation={"mode": "send_or_skip", "probability": 0.5}, surveyCommand=True),
    daily(randomisation={"mode": "choose", "probability": 0.5, "alternative": "x"}),
    # surveys
    daily(name="REMOVE"), daily(name="ä"), daily(name="x" * 41), daily(name="start"), daily(message="REMOVE"),
    daily(message=" "), daily(message=5), daily(schedule="REMOVE"), daily(surveyCommand=True), daily(surveyCommand="x"),
    base(surveys={"start": [], "daily": [], "end": []}),
    base(surveys={**base()["surveys"], "end": []}), base(surveys={**base()["surveys"], "start": []}),
    base(surveys={**base()["surveys"], "start": [{**base()["surveys"]["start"][0], "schedule": {**DAYS, **TIMES},
                                                  "surveyCommand": True, "linkDeletion": {"deleteAtNewLink": True}}]}),
    base(surveys={**base()["surveys"], "start": [{**base()["surveys"]["start"][0],
                                                  "linkDeletion": {"deleteAtSubscriptionDeadline": True}}]}),
    base(surveys={**base()["surveys"], "daily": [
        {**base()["surveys"]["daily"][0], "name": name, "surveyCommand": True} for name in ("a", "b")]}),
    *(daily(linkDeletion=value) for value in (
        {"deleteAtNewLink": True}, {"deleteDelayMinutes": 60}, {"deleteDelayMinutes": -1}, {"deleteDelayMinutes": 2880},
        {"deleteTimer": True, "deleteDelayMinutes": 5}, {"deleteTimer": False, "deleteDelayMinutes": 5}, {"deleteAtNewLink": 1},
        {"deleteAtSubscriptionDeadline": True})),
    *(daily(reminder=value) for value in (
        {"delayHours": 3}, {"delayHours": 0}, {"message": "x"}, {"delayHours": 3, "message": " "},
        {"enabled": False, "delayHours": 0}, {"enabled": True, "delayHours": 2, "message": "Done?"},
        {}, 5, {"enabled": True}, {"delayMinutes": 5}, {"delayMinutes": 0}, {"delayMinutes": "5"}, {"delayHours": 1, "delayMinutes": 30},
        {"delayHours": 1, "delayMinutes": 0}, {"enabled": False, "delayMinutes": 0})),
    # schedules
    schedule(), schedule(**DAYS), schedule(**TIMES), schedule(**DAYS, **TIMES, dates=["2027-03-05"]),
    schedule(**DAYS, **TIMES, delayMinutesAfterWakeup=[5]), schedule(**DAYS, **TIMES, delayMinutesAfterWorkStart=[5]),
    *(schedule(surveyDays=value, **TIMES) for value in (
        [], [1, 2, 3, 5, 9, 10], [3, 1, 2], [0, 1], "1-3, 5", "3-1", "x", [1, 1], "1-3, 2", 5, -1, 1.5, "1-3651", "", "4–6")),
    *(schedule(dates=value, **TIMES) for value in (
        ["2027-03-05", "2027-03-28"], [], ["05.03.2027"], ["2027-02-30"], ["2027-03-05", "2027-03-05"], "2027-03-05")),
    *(schedule(**DAYS, times=value) for value in (
        ["9:05", "10:00"], ["10:00", "9:05"], [], ["24:00"], ["10.00"], [630], ["10:00", "10:00"], ["9:00", "09:00"], "10:00")),
    *(schedule(**DAYS, delayMinutesAfterWakeup=value) for value in (30, [30, 150], [150, 30], [], [0], ["x"], [5, 5], [1200])),
    schedule(**DAYS, delayMinutesAfterWakeup=30, surveysPerDay=3, delayMinutesBetweenSurveys=100),
    schedule(useDayCalculation=True, **DAYS, useTimeCalculation=False, **TIMES),
    schedule(useDayCalculation=False, dates=["2027-03-05"], useTimeCalculation=True, delayMinutesAfterWakeup=30),
    *(schedule(**DAYS, delayMinutesAfterWorkStart=value) for value in (0, [0, 240], [1440], [-1], [], [5, 5])),
    *(schedule(**DAYS, **TIMES, weekdays=value) for value in (
        "Mon-Fri", ["Mo", "mittwoch", "SUN"], "Fri-Mon", "workingDays", "x", [], "Mon, Mon", 5, ["Mon", 5], "Do.")),
    schedule(**DAYS, **TIMES, weekdays="workingDays", countOnlyMatchingDays=True),
    schedule(**DAYS, **TIMES, countOnlyMatchingDays=True),
    schedule(dates=["2027-03-05"], **TIMES, weekdays="Mon-Fri", countOnlyMatchingDays=True),
    schedule(dates=["2027-03-06"], **TIMES, weekdays="Mon-Fri"),
    *(schedule(**DAYS, randomTimeShiftMinutes=shift, **settings) for shift, settings in (
        (0, TIMES), (-1, TIMES), (15, TIMES), (195, TIMES), (194, TIMES), (15, {"times": ["00:10"]}),
        (15, {"times": ["00:10"], "weekdays": "Mon"}), (15, {"times": ["23:50"], "weekdays": "Mon"}),
        (194, {**TIMES, "weekdays": "Mon"}), (195, {**TIMES, "weekdays": "Mon"}),
        (10, {"delayMinutesAfterWorkStart": [5]}), (10, {"delayMinutesAfterWorkStart": [10, 40]}),
        (10, {"delayMinutesAfterWorkStart": [40, 10, 25]}), (10, {"delayMinutesAfterWakeup": [5], "weekdays": "Mon"}))),
    {**schedule(**DAYS, **TIMES, weekdays="workingDays"), "texts": {"weekday_names": "a, b"}},
    # settings that no longer exist
    base(uniqueConditions=True, conditions={"count": 2}), base(participantsEnterCondition=False),
    base(texts={"subscribe_condition": "Condition?"}),
]
TEMPLATES = [ROOT / "config" / "config.yml", *sorted((ROOT / "config" / "field-tests").glob("*.yml"))]
FILES = [yaml.safe_dump(data, allow_unicode=True, sort_keys=False) for data in CONFIGS] + [
    path.read_text(encoding="utf-8") for path in TEMPLATES] + ["", "a: [", "urls: []\nx: 1"]


@pytest.fixture(scope="module")
def results():
    return run_wizard(FILES)


def names(index: int) -> str:
    if index < len(CONFIGS):
        return str(index)
    return TEMPLATES[index - len(CONFIGS)].stem if index < len(CONFIGS) + len(TEMPLATES) else FILES[index][:5]


every_file = pytest.mark.parametrize("index", range(len(FILES)), ids=names)


@needs_node
@every_file
def test_the_wizard_finds_the_same_problems_as_the_bot(results, tmp_path, index):
    result = results[index]
    _, expected = bot_reads(tmp_path / "config.yml", FILES[index])
    if "problem" in result:
        assert {(result["problem"]["code"], "")} == expected
        return
    found = {(problem["code"], ".".join(map(str, problem["path"]))) for problem in result["problems"]}
    left_out = [note["setting"] for note in result["notes"]]
    if left_out:   # the wizard cannot show them, the bot reports them
        assert expected != set(), left_out
        return
    assert found == expected
    assert not any(re.search(r"%\w+%|undefined", text["problem"] + text["fix"]) for text in result["texts"])


def comparable(config: Config) -> dict:
    config = copy.deepcopy(config)
    for survey in config.surveys.all():
        if survey.schedule is not None:   # the wizard writes the days in their order, too, but as text
            survey.schedule.delayMinutesAfterWakeup.sort()
        if survey.randomisation is not None:
            survey.randomisation.probability = None   # as written; 'probabilities' counts
    return vars(config)


@needs_node
@every_file
def test_the_file_of_the_wizard_means_the_same_for_the_bot(results, tmp_path, index):
    result = results[index]
    if "problem" in result:
        return
    assert result["again"] == result["config"]   # nothing is lost when the wizard reads its own file
    config, problems = bot_reads(tmp_path / "config.yml", FILES[index])
    written, problems_written = bot_reads(tmp_path / "written.yml", result["written"])
    if config is None:
        assert result["notes"] or problems_written == problems
    else:
        assert written is not None, problems_written
        assert comparable(written) == comparable(config)


@needs_node
@every_file
def test_example_dates_and_links_are_those_of_the_bot(results, tmp_path, index):
    result = results[index]
    if "dates" not in result:
        return
    config, _ = bot_reads(tmp_path / "config.yml", result["written"])
    moment = datetime(2027, 3, 3)
    assert result["dates"] == [
        [date.strftime("%Y-%m-%d %H:%M") for date in TimeUtil.survey_date_times(
            survey.schedule, (moment + timedelta(minutes=450)).time(), today=moment,
            work_start=(moment + timedelta(minutes=555)).time(), working_days=[0, 1, 3])]
        for survey in config.surveys.scheduled()]

    handler = ConfigHandler.__new__(ConfigHandler)
    handler.config = config
    # not generated yet; the wizard shows CODE1 instead
    for codes, first in ((config.conditions and config.conditions.codes, 1), (config.withinCodes, 0)):
        for value in [value for value, code in (codes or {}).items() if code is None]:
            codes[value] = f"CODE{value + first}"
    assert result["links"] == [
        [handler.get_url(survey, condition, "P7", 12345678, *((1, 0.5) if survey.randomisation else ()))
         for condition in range(config.condition_count)]
        for survey in config.surveys.all()]


@needs_node
def test_the_example_leaves_out_daily_surveys_on_excluded_dates():
    config = {**schedule(surveyDays="1-3", times=["10:00"]), "excludedDates": {"dates": ["2027-03-05", "2027-03-07"]}}
    config["surveys"]["end"] = [{**config["surveys"]["daily"][0], "name": "end", "schedule": {"surveyDays": [4], "times": ["10:00"]}}]
    [result] = run_wizard([yaml.safe_dump(config)])   # the example person subscribes on 2027-03-03
    assert not result["problems"]
    assert result["days"] == ["2027-03-03 start", "2027-03-04 daily", "2027-03-06 daily", "2027-03-07 end"]


@needs_node
def test_the_wizard_reads_json_files():
    # tabs are allowed in JSON, but not in YAML
    good, bad = run_wizard([json.dumps(base(), indent="\t"), '{"a": 1,}'], "config.json")
    assert good["config"] == run_wizard([FILES[0]])[0]["config"] and not good["problems"]
    assert bad["problem"]["code"] == "E102"


# -- the page ---------------------------------------------------------------------------------------------


def test_the_page_is_up_to_date():
    # after changing the bot's messages, rules or texts, or the wizard: python tools/build_config_wizard.py
    assert PAGE.read_text(encoding="utf-8") == build()


def test_the_page_cannot_contact_anybody():
    page = PAGE.read_text(encoding="utf-8")
    policy = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', page).group(1)
    assert "default-src 'none'" in policy and "form-action 'none'" in policy
    assert "connect-src" not in policy and "http" not in policy and "'unsafe-inline'" not in policy.split("script-src")[1]
    for source in ("core.js", "page.js", "page.html", "style.css"):
        text = (SOURCE / source).read_text(encoding="utf-8")
        assert not re.search(r"fetch\(|XMLHttpRequest|WebSocket|sendBeacon|localStorage|sessionStorage|document\.cookie"
                             r"|@import|url\(|<link|src=", text), source


def test_configs_for_these_tests_can_be_read():
    assert ConfigValidationException and len(CONFIGS) > 150
