"""
Files for the data analysis: participants.csv, prompts.csv and codebook.csv, without Telegram IDs.
"""
import csv
import io
import re
from datetime import datetime, time
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from zipfile import ZipFile

import pytest
import yaml
from telegram import Chat, Message, MessageEntity, Update, User
from telegram.error import NetworkError

import bot
import bot_utils.analysis_export as analysis_module
import bot_utils.db_handler as db_module
from bot_utils.analysis_export import (
    CODEBOOK_COLUMNS,
    CODEBOOK_FILE,
    EXCEL_FILE,
    PARTICIPANTS_FILE,
    PROMPTS_FILE,
    AnalysisExporter,
    ExportError,
)
from bot_utils.codebook import PARTICIPANT_COLUMNS, PROMPT_COLUMNS
from bot_utils.config import AnalysisExport, Config, parse_analysis_export
from bot_utils.default_texts import LANGUAGES
from bot_utils.study_group import StudyGroupSettings
from test_excel_file import read_excel
from test_participant_number_flow import END_REMINDER, Study

ISO_WITH_ZONE = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d")
# long enough not to appear in a participant number or prompt ID by accident
ALICE, BOB = 987654321011, 987654321022


def read(content, separator=";"):
    return list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"), newline=""), delimiter=separator))


@pytest.fixture
def study(tmp_path, config_dict, monkeypatch):
    return Study(tmp_path, config_dict, monkeypatch, survey_settings={
        "daily": {"url": "https://survey.example/daily?r={participant}&p={prompt}"}, "end": END_REMINDER})


@pytest.fixture
def filled_study(study):
    async def fill():
        await study.subscribe(ALICE)
        await study.subscribe(BOB)
        await study.send_daily()
        await study.send_end()
        [prompt_ids] = study.reminders().values()
        await study.answer_reminder(ALICE, prompt_ids[0])
        await bot.unsubscribe(study.update(BOB, "/unsubscribe"), study.context())
    return study, fill


def exporter(study):
    return AnalysisExporter(study.db_handler, study.config_handler.config)


@pytest.mark.asyncio
async def test_one_row_per_participant_and_per_prompt(filled_study):
    study, fill = filled_study
    await fill()

    files = exporter(study).contents()

    participants = {row["participant"]: row for row in read(files[PARTICIPANTS_FILE])}
    alice, bob = participants[study.number(ALICE)], participants[study.number(BOB)]
    assert (alice["status"], bob["status"]) == ("active", "unsubscribed")
    assert (alice["prompts_sent"], alice["prompts_open"], alice["subscriptions"]) == ("3", "0", "1")
    assert alice["unsubscribed_at"] == "" != bob["unsubscribed_at"]

    prompts = read(files[PROMPTS_FILE])
    assert len(prompts) == 6
    assert [row["type"] for row in prompts if row["participant"] == study.number(ALICE)] == ["start", "daily", "end"]
    [daily] = [row for row in prompts if row["participant"] == study.number(ALICE) and row["type"] == "daily"]
    assert daily["url"] == f"https://survey.example/daily?r={study.number(ALICE)}&p={daily['prompt']}"
    [end] = [row for row in prompts if row["participant"] == study.number(ALICE) and row["type"] == "end"]
    assert (end["reminder_status"], end["reminder_answer"], end["resent_count"]) == ("open", "no", "1")


@pytest.mark.asyncio
async def test_no_telegram_ids_and_every_time_has_a_time_zone(filled_study):
    study, fill = filled_study
    await fill()
    study.telegram.send_message.side_effect = NetworkError(f"chat {ALICE} not reachable")
    with pytest.raises(NetworkError):
        await bot.send_survey(study.update(ALICE, "/survey"), study.context())

    files = exporter(study).contents()

    for content in files.values():
        assert str(ALICE).encode() not in content and str(BOB).encode() not in content
    [failed] = [row for row in read(files[PROMPTS_FILE]) if row["status"] == "failed"]
    assert failed["error"] == "NetworkError: chat <number> not reachable"
    for file in (PARTICIPANTS_FILE, PROMPTS_FILE):
        for row in read(files[file]):
            for name, value in row.items():
                if name.endswith("_at") and value:
                    assert ISO_WITH_ZONE.fullmatch(value), (name, value)


def test_every_column_is_described_in_every_language(study):
    for language in LANGUAGES:
        study.config_handler.config.language = language
        files = exporter(study).contents()
        rows = read(files[CODEBOOK_FILE])
        assert list(rows[0]) == CODEBOOK_COLUMNS
        assert all(row["meaning"] and row["format"] for row in rows)
        for file in (PARTICIPANTS_FILE, PROMPTS_FILE):
            header = files[file].decode("utf-8-sig").splitlines()[0].split(";")
            assert header == [row["column"] for row in rows if row["file"] == file]
    [survey] = [row for row in rows if row["column"] == "survey"]
    assert survey["values"] == "start, daily, end"


@pytest.mark.asyncio
async def test_only_values_from_the_codebook_appear(filled_study):
    study, fill = filled_study
    await fill()
    files = exporter(study).contents()

    for file, columns in ((PARTICIPANTS_FILE, PARTICIPANT_COLUMNS), (PROMPTS_FILE, PROMPT_COLUMNS)):
        for column in columns:
            if column.values:
                assert {row[column.name] for row in read(files[file])} <= {*column.values, ""}


def test_every_delivery_state_is_in_the_codebook():
    [status] = [column for column in PROMPT_COLUMNS if column.name == "status"]
    assert set(status.values) == {state.value for state in bot.DeliveryState}


def test_participants_of_an_older_version_get_a_number(study):
    study.db_handler.register_participant(ALICE, 0)
    assert study.number(ALICE) is None

    [row] = read(exporter(study).contents()[PARTICIPANTS_FILE])

    assert row["participant"] == study.number(ALICE)


@pytest.mark.parametrize("separator", [",", "\t"])
def test_the_separator_can_be_changed(study, separator):
    study.config_handler.config.analysisExport.separator = separator
    study.db_handler.register_participant(ALICE, 0)

    content = exporter(study).contents()[PARTICIPANTS_FILE]

    assert content.startswith(b"\xef\xbb\xbf")  # Excel recognizes UTF-8 with it
    [row] = read(content, separator)
    assert row["participant"] == study.number(ALICE)


# ----------------------------------------------------------------------------
# Writing the files
# ----------------------------------------------------------------------------


def test_files_are_replaced_and_no_temporary_files_stay(study, tmp_path):
    folder = tmp_path / "new" / "folder"
    for _ in range(2):
        written = exporter(study).export(folder)

    assert sorted(path.name for path in folder.iterdir()) == sorted(path.name for path in written) == [
        CODEBOOK_FILE, PARTICIPANTS_FILE, PROMPTS_FILE]


def test_a_file_that_is_open_in_excel_is_named(study, tmp_path, monkeypatch):
    def locked(source, target):
        raise PermissionError(13, "Permission denied", str(source), None, str(target))

    monkeypatch.setattr(analysis_module.os, "replace", locked)

    with pytest.raises(ExportError, match="open in another program"):
        exporter(study).export(tmp_path / "out")
    assert list((tmp_path / "out").iterdir()) == []


def test_the_folder_of_the_overview_files_is_refused(study, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    closed = tmp_path / "export" / "closed_2027-01-01"
    closed.mkdir(parents=True)
    (closed / "overview.txt").write_text("overview")

    for folder in ("export", str(tmp_path / "export"), "export/closed_2027-01-01"):
        with pytest.raises(ExportError, match="Telegram IDs"):
            exporter(study).export(folder)
    exporter(study).export("export/analysis")

    (tmp_path / "file.csv").write_text("")
    with pytest.raises(ExportError, match="is a file"):
        exporter(study).export("file.csv")


# ----------------------------------------------------------------------------
# python bot.py --export <folder>
# ----------------------------------------------------------------------------


@pytest.fixture
def command_line(study, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(bot, "DB_FILE", db_module.DB_FILE)
    monkeypatch.setattr(bot, "start_file_logging", Mock())
    monkeypatch.setattr(bot, "init_application", Mock(side_effect=AssertionError("must not connect to Telegram")))

    def run(*arguments):
        monkeypatch.setattr(bot.sys, "argv", ["bot.py", *arguments])
        bot.main()
    return run


def test_export_from_the_command_line_needs_no_token(command_line, study, tmp_path):
    study.db_handler.register_participant(ALICE, 0)
    data = yaml.safe_load(study.config_file.read_text(encoding="utf-8"))
    data["api_token"] = "YOUR_TELEGRAM_BOT_TOKEN"
    study.config_file.write_text(yaml.safe_dump(data), encoding="utf-8")

    command_line(str(study.config_file), "--export", "analysis files")
    command_line("--export", "second", str(study.config_file))

    for folder in ("analysis files", "second"):
        assert len(read((tmp_path / folder / PARTICIPANTS_FILE).read_bytes())) == 1
    bot.start_file_logging.assert_not_called()


@pytest.mark.parametrize("arguments, message", [
    (["--export"], "folder for the files is missing"),
    (["--export", "--debug"], "folder for the files is missing"),
    (["--export", "export"], "Telegram IDs"),
])
def test_wrong_use_of_the_option_is_explained(command_line, study, caplog, arguments, message):
    with pytest.raises(SystemExit):
        command_line(str(study.config_file), *arguments)
    assert message in caplog.text


def test_export_without_a_database_creates_none(command_line, study, tmp_path, monkeypatch, caplog):
    missing = tmp_path / "db" / "userIdDb.db"
    monkeypatch.setattr(bot, "DB_FILE", missing)

    with pytest.raises(SystemExit):
        command_line(str(study.config_file), "--export", "out")

    assert "There is no study to export" in caplog.text
    assert not missing.exists() and not (tmp_path / "out").exists()


# ----------------------------------------------------------------------------
# Daily export
# ----------------------------------------------------------------------------


@pytest.fixture
def daily_export(study, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(bot, "scheduler", Mock())
    study.db_handler.register_participant(ALICE, 0)

    def plan(daily_time):
        study.config_handler.config.analysisExport.dailyTime = daily_time
        bot.schedule_analysis_export()
        return bot.scheduler.add_job.call_args
    return plan


def test_no_daily_export_without_the_setting(daily_export):
    assert daily_export(None) is None


def test_daily_export_runs_at_the_time_of_the_config(daily_export, monkeypatch):
    monkeypatch.setattr(bot, "datetime", FixedNow)

    job = daily_export(time(3, 5))

    assert job.args == (bot.export_analysis_files, "cron")
    assert (job.kwargs["hour"], job.kwargs["minute"], job.kwargs["id"]) == (3, 5, bot.ANALYSIS_JOB_ID)
    assert job.kwargs["next_run_time"] == FixedNow.now()  # the bot was not running at 03:05
    assert "next_run_time" not in daily_export(time(23, 0)).kwargs

    job.args[0]()
    folder = analysis_module.ANALYSIS_FOLDER / "2027-03-02"
    assert len(read((folder / PARTICIPANTS_FILE).read_bytes())) == 1
    assert "next_run_time" not in daily_export(time(3, 5)).kwargs  # already there for today


class FixedNow(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2027, 3, 2, 12, 0)


def test_a_failed_daily_export_does_not_stop_the_bot(daily_export, monkeypatch, caplog):
    monkeypatch.setattr(AnalysisExporter, "export", Mock(side_effect=OSError("disk full")))

    bot.export_analysis_files()

    assert "disk full" in caplog.text


# ----------------------------------------------------------------------------
# /export in Telegram
# ----------------------------------------------------------------------------


def export_handlers(study):
    app = Mock()
    bot.init_handlers(app)
    return [call.args[0] for call in app.add_handler.call_args_list
            if "export" in getattr(call.args[0], "commands", ())]


def command(user_id, chat_type="private"):
    message = Message(
        message_id=1, date=datetime.now(), chat=Chat(user_id if chat_type == "private" else -5, chat_type),
        from_user=User(user_id, "A", False), text="/export", entities=[MessageEntity("bot_command", 0, 7)])
    message.set_bot(SimpleNamespace(username="survey_bot"))
    return Update(update_id=1, message=message)


def test_export_command_is_off_by_default(study):
    assert export_handlers(study) == []


@pytest.mark.asyncio
async def test_only_the_named_people_can_use_the_export_command(study):
    study.config_handler.config.analysisExport.adminIds = [ALICE]
    study.db_handler.register_participant(BOB, 0)
    [handler] = export_handlers(study)

    assert handler.check_update(command(ALICE))
    assert not handler.check_update(command(BOB))
    assert not handler.check_update(command(ALICE, "group"))

    context = SimpleNamespace(bot=SimpleNamespace(send_document=AsyncMock()))
    await handler.callback(command(ALICE), context)

    [call] = context.bot.send_document.call_args_list
    assert call.kwargs["chat_id"] == ALICE
    assert re.fullmatch(r"study-data_\d{4}-\d\d-\d\d_\d\d-\d\d\.zip", call.kwargs["filename"])
    with ZipFile(io.BytesIO(call.kwargs["document"])) as archive:
        assert archive.namelist() == [PARTICIPANTS_FILE, PROMPTS_FILE, CODEBOOK_FILE]
        assert len(read(archive.read(PARTICIPANTS_FILE))) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("data_export", [False, True])
async def test_the_group_of_the_study_team_can_request_the_files(study, data_export):
    config = study.config_handler.config
    config.studyGroup = StudyGroupSettings(groupId=-5, dataExport=data_export)
    handlers = [handler for handler in export_handlers(study) if handler.check_update(command(BOB, "group"))]
    try:
        assert len(handlers) == data_export
        assert ("export" in [entry.command for entry in bot.study_group.commands()]) == data_export
        if not data_export:
            return
        assert not handlers[0].check_update(command(BOB))   # not in a private chat

        context = SimpleNamespace(bot=SimpleNamespace(send_document=AsyncMock()))
        await handlers[0].callback(command(BOB, "group"), context)
        assert context.bot.send_document.call_args.kwargs["chat_id"] == -5
    finally:
        bot.study_group = None


def test_the_excel_file_has_one_sheet_per_table(study):
    study.db_handler.register_participant(BOB, 0)
    assert EXCEL_FILE not in exporter(study).contents()

    study.config_handler.config.analysisExport.excel = True
    files = exporter(study).contents()
    sheets = read_excel(files[EXCEL_FILE])

    assert list(sheets) == ["participants", "prompts", "codebook"]
    [person] = read(files[PARTICIPANTS_FILE])
    assert list(sheets["participants"][0].values()) == list(person)
    assert sheets["participants"][1]["A"] == person["participant"]
    assert len(sheets["codebook"]) == len(read(files[CODEBOOK_FILE])) + 1


# ----------------------------------------------------------------------------
# Settings
# ----------------------------------------------------------------------------


def test_settings_have_defaults(config_dict):
    assert Config(**config_dict()).analysisExport == AnalysisExport(
        dailyTime=None, separator=";", excel=False, adminIds=[])


def test_settings_are_read(config_dict):
    config = Config(**config_dict(
        analysisExport={"dailyTime": "03:05", "separator": ",", "excel": True, "adminIds": [ALICE]}))

    assert config.analysisExport == AnalysisExport(dailyTime=time(3, 5), separator=",", excel=True, adminIds=[ALICE])


@pytest.mark.parametrize("block, message", [
    ({"dailyTime": 180}, "dailyTime"),       # 03:00 without quotes in YAML
    ({"dailyTime": "25:00"}, "dailyTime"),
    ({"separator": "|"}, "separator"),
    ({"excel": "yes"}, "excel"),
    ({"adminIds": 123}, "adminIds"),
    ({"adminIds": ["@name"]}, "adminIds"),
    ({"adminIds": [True]}, "adminIds"),
    ("03:00", "analysisExport"),
])
def test_wrong_settings_are_reported(block, message):
    errors = []
    parse_analysis_export(block, errors)
    [error] = errors
    assert message in error
