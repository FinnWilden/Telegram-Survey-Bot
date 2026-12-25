"""
The error messages and warnings about the config: codes, languages, lines, and all of them at once.
"""
import json
import logging
import re
import sys
from pathlib import Path

import pytest
import yaml

import bot
from bot_utils.config_handler import ConfigFileException, ConfigHandler
from bot_utils.config_lines import ConfigLines, guess_language
from bot_utils.config_messages import MESSAGES, PLACEHOLDER_MEANING, SURVEY_KINDS, WORDS, ConfigProblem
from bot_utils.config_rules import RULES, Rule
from bot_utils.config_warnings import find_warnings
from bot_utils.config import PLACEHOLDERS
from bot_utils.startup_errors import StartupError, report_problems

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from build_error_messages import PAGE, build  # noqa: E402

GOOD = """
api_token: "123:abc"
subscription_start_date: "2027-03-01 08:00"
subscription_deadline: "2027-03-14 20:00"
surveys:
  start:
    - name: "start"
      url: "https://example.com/start"
      message: "Welcome!"
  daily:
    - name: "daily"
      url: "https://example.com/daily"
      message: "Time for the survey."
      schedule:
        surveyDays: [1, 2, 3]
        times: ["10:00"]
"""


@pytest.fixture
def read(tmp_path):
    def _read(text, name="config.yml", encoding="utf-8"):
        path = tmp_path / name
        path.write_bytes(text.encode(encoding))
        return ConfigHandler(config_file=path)
    return _read


def found(read, text, **options) -> list[tuple[str, int | None]]:
    """The code and the line of every error."""
    with pytest.raises(ConfigFileException) as exc_info:
        read(text, **options)
    error = exc_info.value
    return [(problem.code, error.lines.find(problem.path)) for problem in error.message_list]


# -- the texts ------------------------------------------------------------------


@pytest.mark.parametrize("code", MESSAGES)
def test_every_message_says_the_same_in_both_languages(code):
    def values(text):
        return set(re.findall(r"%(\w+)%", " ".join([text.problem, text.fix, *text.causes])))

    english, german = MESSAGES[code]["en"], MESSAGES[code]["de"]
    assert re.fullmatch(r"[EW]\d{3}", code)
    assert values(english) == values(german)
    assert len(english.causes) == len(german.causes)
    assert english.fix and german.fix
    assert english.problem != german.problem


def test_all_words_exist_in_both_languages():
    assert set(WORDS["en"]) == set(WORDS["de"])
    assert set(SURVEY_KINDS["en"]) == set(SURVEY_KINDS["de"])
    assert set(PLACEHOLDER_MEANING["en"]) == set(PLACEHOLDER_MEANING["de"]) == set(PLACEHOLDERS)


def test_every_code_is_used_and_has_a_text():
    source = "\n".join(path.read_text(encoding="utf-8") for path in (ROOT / "bot_utils").glob("*.py")
                       if path.name != "config_messages.py")
    assert set(re.findall(r'"([EW]\d{3})"', source)) == set(MESSAGES)


def test_the_wiki_page_is_up_to_date():
    # after changing a message: python tools/build_error_messages.py
    assert PAGE.read_text(encoding="utf-8") == build()
    assert all(f"### {code}\n" in build("de") for code in MESSAGES)


def test_a_problem_names_the_survey():
    problem = ConfigProblem("E310", ("surveys", "daily", 1), survey="2")
    assert problem == "Survey 2 in 'surveys.daily': " + problem.split(": ", 1)[1]
    assert problem.describe("de").startswith("Umfrage 2 in 'surveys.daily': 'name' fehlt.")


# -- the rules --------------------------------------------------------------------


@pytest.mark.parametrize("rule, right, wrong", [
    (Rule("x", "integer", minimum=1, maximum=5), [1, 5], [0, 6, 2.0, "3", True, None]),
    (Rule("x", "number", minimum=0, maximum=1), [0, 0.5, 1], [-0.1, 1.1, "0.5", True, float("nan")]),
    (Rule("x", "boolean"), [True, False], [0, "true", None]),
    (Rule("x", "text"), ["a"], ["", "  ", 1, None]),
    (Rule("x", "time"), ["8:15", "08:15", "23:59"], ["24:00", "8:60", "8.15", 495, "8:5"]),
    (Rule("x", "datetime"), ["2027-03-01 08:00"], ["2027-03-01", "01.03.2027 08:00", "2027-02-30 08:00", 5]),
    (Rule("x", "choice", choices=("a", "b")), ["a"], ["c", None, ["a"]]),
    (Rule("x", "pattern", pattern="[a-z]{1,3}"), ["abc"], ["", "abcd", "ab\n", "ä", 1]),
])
def test_rules(rule, right, wrong):
    assert all(rule.accepts(value) for value in right)
    assert not any(rule.accepts(value) for value in wrong)


def test_every_rule_has_a_message():
    assert {rule.code for rule in RULES.values()} <= set(MESSAGES)


# -- all errors at once ------------------------------------------------------------


BAD = """# a comment
language: "de"
api_token: "YOUR_TELEGRAM_BOT_TOKEN"
subscription_start_date: "01.03.2027"
maxSendDelayMinute: 0
colour: "blue"
texts:
  welcome: 5
surveys:
  start:
    - name: "my start"
      url: "https://example.com/start"
      mesage: "Welcome!"
  daily:
    - name: "daily"
      url: "https://example.com/daily"
      message: "Time for the survey."
      schedule:
        surveyDays: [1, 2, 3]
        times:
          - "10:00"
          - 18:30
"""


def test_all_errors_are_reported_together_with_their_line(read):
    assert sorted(found(read, BAD), key=lambda error: error[1] or 0) == [
        ("E203", None),   # subscription_deadline
        ("E211", None),   # the value of the misspelled maxSendDelayMinute
        ("E207", 4), ("E201", 5), ("E202", 6), ("E205", 8), ("E311", 11), ("E201", 13), ("E353", 20),
    ]


def test_the_bot_shows_them_in_the_language_of_the_config(tmp_path, monkeypatch, caplog):
    path = tmp_path / "config.yml"
    path.write_text(BAD, encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["bot.py", str(path)])
    with pytest.raises(SystemExit):
        bot.load_config()

    assert "weil die Config-Datei" in caplog.text and "Fehler enthält" in caplog.text
    assert ("  - E353 (Zeile 20): Umfrage 'daily' in 'surveys.daily': 'schedule.times' enthält 1110. Das ist keine "
            "Uhrzeit im Format \"HH:MM\". Schreibe jede Uhrzeit in Anführungszeichen") in caplog.text
    assert "E112: Der Telegram-Bot-Token" in caplog.text   # the token as well
    assert "Traceback" not in caplog.text


def test_misspelled_settings_lead_to_no_other_errors(read):
    text = GOOD.replace("subscription_deadline", "subscription_deadlin").replace("times:", "time:")
    assert found(read, text) == [("E201", 4), ("E201", 16)]


def test_a_config_without_surveys_has_one_error(read):
    assert found(read, GOOD.split("surveys:")[0]) == [("E203", None)]


def test_json_files_have_lines_too(read):
    text = json.dumps({**yaml.safe_load(GOOD), "maxParticipants": 0}, indent="\t")
    assert found(read, text, name="config.json") == [("E212", None)]   # YAML does not know tabs
    assert found(read, text.replace("\t", "  "), name="config.json") == [("E212", len(text.splitlines()) - 1)]


# -- the file itself -------------------------------------------------------------------


@pytest.mark.parametrize("text, options, code", [
    ("", {}, "E103"), ("# only a comment", {}, "E103"), ("- a\n- b", {}, "E103"), (GOOD, {"name": "c.txt"}, "E104"),
    (GOOD.replace("Welcome", "Schön"), {"encoding": "latin-1"}, "E105"), ("a: [", {}, "E102"),
    ("urls: 1", {}, "E106"), ("{", {"name": "c.json"}, "E102"),
])
def test_problems_of_the_file(read, text, options, code):
    with pytest.raises(StartupError) as exc_info:
        read(text, **options)
    assert exc_info.value.describe().startswith(f"{code}: ")


def test_a_file_saved_by_notepad_with_a_bom_works(read):
    assert read(GOOD, encoding="utf-8-sig").config.maxSendDelayMinutes == 15


@pytest.mark.parametrize("text, language", [
    ("language: de", "de"), ("a: [\nlanguage: \"de\"  # German", "de"), ('{"language": "de", }', "de"),
    ("language: fr", "en"), ("# language: de", "en"), ("", "en"),
])
def test_the_language_is_known_even_if_the_file_cannot_be_read(text, language):
    assert guess_language(text) == language


def test_a_formatting_error_is_explained_in_german(read):
    with pytest.raises(StartupError) as exc_info:
        read("language: de\nsurveys: [")
    text = exc_info.value.describe()
    assert "Formatierungsfehlers" in text and "(Zeile 2, Spalte 11)" in text and "Mögliche Ursachen:" in text


# -- lines ----------------------------------------------------------------------------------


def test_lines_of_settings():
    lines = ConfigLines(GOOD)
    assert lines.find(("surveys", "daily", 0, "schedule", "times")) == 16
    assert lines.find(("surveys", "daily", 0, "reminder", "delayHours")) == 11   # the survey itself
    assert lines.find(("surveys", "daily", 7)) == 10
    assert lines.find(("language",)) is None and lines.find(()) is None


@pytest.mark.parametrize("text", ["", "a: [", "- a", "5", "a: &x [*x]"])
def test_lines_of_unusual_files(text):
    assert ConfigLines(text).find(("a", "b")) in (None, 1)


# -- warnings -------------------------------------------------------------------------------


def test_a_setting_that_is_there_twice_is_a_warning(read, caplog):
    handler = read(GOOD + "maxSendDelayMinutes: 5\nlanguage: de\nmaxSendDelayMinutes: 6\n")
    [warning] = find_warnings(handler.config, handler.lines)
    assert handler.config.maxSendDelayMinutes == 6   # as before
    assert (warning.code, handler.lines.find(warning.path), warning.values["other"]) == ("W101", 19, 17)

    report_problems([warning], handler.config_file, "de", handler.lines)
    record = caplog.records[-1]
    assert record.levelno == logging.WARNING
    assert "Der Bot läuft trotzdem" in record.getMessage() and "W101 (Zeile 19)" in record.getMessage()


def test_a_good_config_has_no_warnings(read, caplog):
    handler = read(GOOD)
    report_problems(find_warnings(handler.config, handler.lines), handler.config_file, "en", handler.lines)
    assert all(record.levelno < logging.WARNING for record in caplog.records)


def test_warnings_have_codes(read):
    text = GOOD.replace("/daily\"", "/daily?p={prompt}\"") + """
  end:
    - name: "end"
      url: "https://example.com/end"
      message: "Last one"
      linkDeletion: {deleteDelayMinutes: 2880}
      schedule: {surveyDays: [4, 5], times: ["10:00", "10:20"], randomTimeShiftMinutes: 15}
randomisationSeed: 1
"""
    handler = read(text)
    warnings = {problem.code: handler.lines.find(problem.path)
                for problem in find_warnings(handler.config, handler.lines)}
    assert warnings == {"W201": 22, "W203": 5, "W301": 23, "W303": 5, "W304": 24}


# -- settings that were removed ------------------------------------------------


@pytest.mark.parametrize("line, setting", [
    ("uniqueConditions: true", "uniqueConditions"), ("participantsEnterCondition: false", "participantsEnterCondition"),
    ('texts:\n  subscribe_condition: "Your group?"', "texts.subscribe_condition"),
])
@pytest.mark.parametrize("language", ["en", "de"])
def test_removed_settings_are_explained(read, line, setting, language):
    with pytest.raises(ConfigFileException) as exc_info:
        read(f"{GOOD}language: {language}\n{line}\n")
    [problem] = exc_info.value.message_list
    assert (problem.code, exc_info.value.lines.find(problem.path) is not None) == ("E209", True)
    text = problem.describe(language)
    assert f"'{setting}'" in str(text) and "conditions: {count: 2, blockSize: 4}" in str(text)


def test_the_example_in_the_message_is_a_valid_config(read):
    config = read(f"{GOOD}conditions: {{count: 2, blockSize: 4}}\n").config
    assert (config.conditions.count, config.conditions.blockSize) == (2, 4)
