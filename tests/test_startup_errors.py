import asyncio
import json
import logging
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
import yaml
from telegram.error import InvalidToken, NetworkError, TimedOut
from telegram.ext import Application

import bot
import bot_utils.db_handler as db_module
from bot_utils.config import Config
from bot_utils.startup_errors import (
    PLACEHOLDER_TOKEN,
    ConnectionReporter,
    HideBootstrapTracebacks,
    StartupError,
    check_api_token,
    config_file_not_found,
    config_incomplete,
    config_syntax_error,
    invalid_token_error,
    network_error,
    unknown_settings,
)


CONFIG_FILE = Path("config/test.yml")
SECRET_TOKEN = "123456789:AAsecretPartThatMustNeverBeLogged_-"
END_OF_TEST = SystemExit(0)  # ends main() when the bot would start to run


# -----------------------------------------------------------------------------
# Token check before contacting Telegram
# -----------------------------------------------------------------------------


def test_valid_token_is_returned_without_surrounding_spaces():
    assert check_api_token("  " + SECRET_TOKEN + "\n", CONFIG_FILE) == SECRET_TOKEN


@pytest.mark.parametrize("token", ["", "   ", None, 12345])
def test_missing_token_is_reported(token):
    with pytest.raises(StartupError) as exc_info:
        check_api_token(token, CONFIG_FILE)

    assert "No Telegram bot token is set" in exc_info.value.title
    assert "@BotFather" in exc_info.value.fix


def test_placeholder_token_mentions_saving_and_the_used_file():
    with pytest.raises(StartupError) as exc_info:
        check_api_token(PLACEHOLDER_TOKEN, CONFIG_FILE)

    text = exc_info.value.describe()
    assert "still the placeholder" in text
    assert "not saved" in text
    assert str(CONFIG_FILE) in text


@pytest.mark.parametrize("token", [
    "bot123456789:AAabc",       # copied with 'bot' in front
    "123456789:AA abc",         # space inside
    "123456789",                # only the bot id
    "'123456789:AAabc'",        # extra quotes
    "123456789:AAabc\n456",     # line break
])
def test_malformed_token_is_reported(token):
    with pytest.raises(StartupError) as exc_info:
        check_api_token(token, CONFIG_FILE)

    assert "does not look like a Telegram bot token" in exc_info.value.title


# -----------------------------------------------------------------------------
# Messages
# -----------------------------------------------------------------------------


def test_describe_contains_title_causes_and_fix():
    text = StartupError("Title", ["first cause", "second cause"], "do this").describe()

    assert text.splitlines()[0] == "Title"
    assert "  - first cause" in text
    assert "  - second cause" in text
    assert "How to fix it: do this" in text


def test_rejected_token_message_explains_causes_without_the_token():
    text = invalid_token_error(CONFIG_FILE).describe()

    assert "Telegram rejected the bot token" in text
    assert "not saved" in text
    assert "/revoke" in text
    assert "do not expire" in text
    assert str(CONFIG_FILE) in text


def test_network_error_message():
    text = network_error(TimedOut()).describe()

    assert "could not connect to Telegram" in text
    assert "internet connection" in text


def test_missing_config_file_message():
    error = FileNotFoundError(2, "No such file or directory", "config/missing.yml")

    assert "'config/missing.yml' was not found" in config_file_not_found(error).title


def test_no_config_file_at_all_message():
    error = FileNotFoundError("No config file found. Expected one of: config/config.yml")

    assert config_file_not_found(error).title.startswith("No config file was found")


def test_yaml_error_message_contains_line_and_column():
    try:
        yaml.safe_load("urls:\n  start_url: [\n  daily_url: x\n   end_url: y\n")
    except yaml.YAMLError as err:
        error = err

    title = config_syntax_error(error, CONFIG_FILE).title
    assert "formatting error (line" in title
    assert str(CONFIG_FILE) in title


def test_json_error_message_contains_line_and_column():
    try:
        json.loads('{\n  "api_token": "x",\n  oops\n}')
    except json.JSONDecodeError as err:
        error = err

    assert "(line 3, column 3)" in config_syntax_error(error, CONFIG_FILE).title


def test_missing_setting_is_named(config_dict):
    data = config_dict()
    data.pop("api_token")
    data.pop("surveys")
    with pytest.raises(TypeError) as exc_info:
        Config(**data)

    title = config_incomplete(exc_info.value, CONFIG_FILE).title
    assert "is missing the setting(s): api_token, surveys" in title


def test_unknown_setting_is_named_with_a_suggestion():
    error = unknown_settings(CONFIG_FILE, {"useParticipantNumber": "useParticipantNumbers"})

    assert error.title.endswith(
        "contains an unknown setting: 'useParticipantNumber' (did you mean 'useParticipantNumbers'?).")
    assert "misspelled" in error.describe()


def test_several_unknown_settings_are_named_together():
    error = unknown_settings(CONFIG_FILE, {"texts.welcom": "texts.welcome", "colour": None})

    assert error.title.endswith(
        "contains unknown settings: 'texts.welcom' (did you mean 'texts.welcome'?), 'colour'.")


def test_other_type_errors_fall_back_to_a_generic_message():
    error = config_incomplete(TypeError("something else"), CONFIG_FILE)

    assert "contains an invalid setting" in error.title
    assert "something else" in error.describe()


# -----------------------------------------------------------------------------
# Waiting for the connection at startup
# -----------------------------------------------------------------------------


def test_missing_connection_is_explained_once_and_repeated_every_minute(caplog):
    caplog.set_level(logging.INFO)
    now = 1000.0
    reporter = ConnectionReporter(clock=lambda: now)

    for now in (1000.0, 1001.0, 1059.0, 1060.0, 1090.0, 1125.0):
        reporter.failed(NetworkError("offline"))
    reporter.connected()

    first, *others = [record.getMessage() for record in caplog.records]
    assert "could not connect to Telegram" in first
    assert "The bot keeps trying" in first
    assert others == [
        "Still no connection to Telegram. The bot keeps trying. (offline)",  # 1060
        "Still no connection to Telegram. The bot keeps trying. (offline)",  # 1125
        "Connected to Telegram.",
    ]


def test_nothing_is_reported_when_the_first_attempt_works(caplog):
    caplog.set_level(logging.INFO)

    ConnectionReporter().connected()

    assert caplog.records == []


@pytest.fixture
def start_bot(monkeypatch, config_dict):
    """
    Starts the real application; every login attempt ends with the next of the given results.
    """
    monkeypatch.setattr(bot, "config_handler", Mock(config=Config(**config_dict(api_token=SECRET_TOKEN))),
                        raising=False)
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    def _start(*results):
        attempts = list(results)

        async def login(_):
            result = attempts.pop(0)
            if result is not None:
                raise result

        async def end_of_test(_):
            raise END_OF_TEST

        monkeypatch.setattr(Application, "initialize", login)
        app = bot.init_application()
        app.post_init = end_of_test
        app.post_shutdown = None
        app.run_polling(bootstrap_retries=-1)
        return attempts

    yield _start

    loop.close()
    asyncio.set_event_loop(None)


def test_bot_starts_as_soon_as_the_connection_works(start_bot, caplog):
    caplog.set_level(logging.INFO)

    attempts_left = start_bot(TimedOut(), TimedOut(), None)

    assert attempts_left == []
    text = logged_text(caplog)
    assert text.count("could not connect to Telegram") == 1
    assert text.endswith("Connected to Telegram.")


def test_wrong_token_is_not_tried_again(start_bot):
    with pytest.raises(InvalidToken):
        start_bot(TimedOut(), InvalidToken("rejected"), None)


# -----------------------------------------------------------------------------
# Log filter
# -----------------------------------------------------------------------------


def make_record(message, error=None):
    exc_info = (type(error), error, None) if error is not None else None
    return logging.LogRecord("telegram.ext", logging.ERROR, __file__, 1, message, (), exc_info)


@pytest.mark.parametrize("error", [InvalidToken("rejected " + SECRET_TOKEN), NetworkError("offline")])
def test_filter_hides_ptb_bootstrap_traceback(error):
    record = make_record("Network Retry Loop (Bootstrap Initialize Application): Aborting.", error)

    assert HideBootstrapTracebacks().filter(record) is False


@pytest.mark.parametrize("record", [
    make_record("Normal message"),
    make_record("Exception happened while polling for updates.", NetworkError("offline")),
    make_record("Network Retry Loop (Bootstrap Initialize Application)", ValueError("other")),
])
def test_filter_keeps_all_other_records(record):
    assert HideBootstrapTracebacks().filter(record) is True


# -----------------------------------------------------------------------------
# main() with each startup problem
# -----------------------------------------------------------------------------


@pytest.fixture
def run_main(tmp_path, monkeypatch, config_dict):
    monkeypatch.setattr(db_module, "DB_FILE", tmp_path / "bot.db")
    for name in ("config_handler", "schedule_util", "db_handler", "scheduler"):
        monkeypatch.setattr(bot, name, None, raising=False)
    init_application = Mock()
    monkeypatch.setattr(bot, "init_application", init_application)
    monkeypatch.setattr(bot, "init_handlers", Mock())
    monkeypatch.setattr(bot, "LOG_FOLDER", tmp_path / "log")

    def _run(config_text=None, token=SECRET_TOKEN, file_name="config.yml", extra_args=(), **overrides):
        config_file = tmp_path / file_name
        if config_text is None:
            config_text = yaml.safe_dump(config_dict(api_token=token, **overrides))
        if config_text is not False:
            config_file.write_text(config_text, encoding="utf-8")
        monkeypatch.setattr(sys, "argv", ["bot.py", str(config_file), *extra_args])
        with pytest.raises(SystemExit) as exc_info:
            bot.main()
        return exc_info.value.code, init_application

    yield _run

    if bot.file_handler is not None:  # main() started file logging into tmp_path; detach it again
        logging.getLogger().removeHandler(bot.file_handler)
        bot.file_handler.close()
        bot.file_handler = None


def logged_text(caplog):
    return "\n".join(record.getMessage() for record in caplog.records)


def test_main_reports_rejected_token_readably(run_main, caplog):
    # this is what python-telegram-bot raises when Telegram rejects the token
    bot.init_application.return_value.run_polling.side_effect = InvalidToken(
        f"The token `{SECRET_TOKEN}` was rejected by the server."
    )
    caplog.set_level(logging.INFO)

    code, _ = run_main()

    text = logged_text(caplog)
    assert code == 1
    assert "Telegram rejected the bot token" in text
    assert SECRET_TOKEN not in text
    assert "AAsecretPart" not in text


def test_main_keeps_trying_without_a_connection(run_main):
    bot.init_application.return_value.run_polling.side_effect = END_OF_TEST

    _, init_application = run_main()

    init_application.return_value.run_polling.assert_called_once_with(bootstrap_retries=-1)


def test_main_stops_before_contacting_telegram_when_token_is_placeholder(run_main, caplog):
    code, init_application = run_main(token=PLACEHOLDER_TOKEN)

    assert code == 1
    assert "still the placeholder" in logged_text(caplog)
    init_application.assert_not_called()


def test_main_reports_missing_config_file(run_main, caplog):
    code, init_application = run_main(config_text=False, file_name="missing.yml")

    assert code == 1
    assert "missing.yml' was not found" in logged_text(caplog)
    init_application.assert_not_called()


def test_main_reports_yaml_formatting_error(run_main, caplog):
    code, _ = run_main(config_text="api_token: \"x\"\nurls:\n  start_url:\n    - \"a\"\n   daily_url: b\n")

    assert code == 1
    assert "formatting error (line 5" in logged_text(caplog)


def test_main_reports_missing_setting(run_main, caplog, config_dict):
    data = config_dict(api_token=SECRET_TOKEN)
    data.pop("surveys")

    code, _ = run_main(config_text=yaml.safe_dump(data))

    assert code == 1
    assert "is missing the setting(s): surveys" in logged_text(caplog)


def test_main_reports_misspelled_optional_setting(run_main, caplog):
    # it must not silently have its default value
    code, init_application = run_main(useTimezoneCalculation=True)

    assert code == 1
    assert "'useTimezoneCalculation' (did you mean 'useTimeZoneCalculation'?)" in logged_text(caplog)
    init_application.assert_not_called()


def test_main_starts_with_a_minimal_config(run_main):
    bot.init_application.return_value.run_polling.side_effect = END_OF_TEST

    _, init_application = run_main(config_text=f"""
api_token: "{SECRET_TOKEN}"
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
      message: "Time for the daily survey."
      schedule:
        surveyDays: [1, 2, 3]
        times: ["18:00"]
""")

    init_application.return_value.run_polling.assert_called_once()


def test_main_lists_config_validation_errors(run_main, caplog):
    code, _ = run_main(subscription_start_date="2026-05-21 08:00", subscription_deadline="2026-05-20 20:00")

    text = logged_text(caplog)
    assert code == 1
    assert "contains errors" in text
    assert "subscription start date is after subscription deadline" in text


def test_main_strips_spaces_around_a_valid_token(run_main):
    bot.init_application.return_value.run_polling.side_effect = END_OF_TEST

    run_main(token="  " + SECRET_TOKEN + "  ")

    assert bot.config_handler.config.api_token == SECRET_TOKEN


def test_console_log_messages_are_not_colour_highlighted():
    from rich.highlighter import NullHighlighter

    assert isinstance(bot.console_handler.highlighter, NullHighlighter)


# -----------------------------------------------------------------------------
# Debug mode (start option --debug)
# -----------------------------------------------------------------------------


@pytest.fixture
def restore_log_levels():
    yield
    bot.configure_log_levels(debug=False)


@pytest.mark.parametrize("argv", [
    ["bot.py", "config/local-test.yml", "--debug"],
    ["bot.py", "--debug", "config/local-test.yml"],
])
def test_debug_option_is_not_taken_as_config_file(monkeypatch, argv):
    monkeypatch.setattr(sys, "argv", argv)

    assert bot._get_config_path() == Path("config/local-test.yml")
    assert bot._debug_requested() is True


def test_debug_option_alone_keeps_the_default_config_of_the_executable(monkeypatch, tmp_path):
    executable = tmp_path / "Survey-Bot.exe"
    monkeypatch.setattr(sys, "argv", [str(executable), "--debug"])
    monkeypatch.setattr(sys, "executable", str(executable))
    monkeypatch.setattr(sys, "frozen", True, raising=False)

    assert bot._get_config_path() == tmp_path / "config" / "config.yml"


def test_normal_mode_hides_internal_steps_and_scheduler_runs(restore_log_levels):
    bot.configure_log_levels(debug=False)

    assert logging.getLogger().getEffectiveLevel() == logging.INFO
    assert not logging.getLogger("bot_utils.schedule_util").isEnabledFor(logging.DEBUG)
    assert not logging.getLogger("apscheduler.executors.default").isEnabledFor(logging.INFO)


def test_debug_mode_shows_internal_steps_and_scheduler_runs(restore_log_levels):
    bot.configure_log_levels(debug=True)

    assert logging.getLogger("bot_utils.schedule_util").isEnabledFor(logging.DEBUG)
    assert logging.getLogger("apscheduler.executors.default").isEnabledFor(logging.INFO)


@pytest.mark.parametrize("debug", [False, True])
def test_libraries_that_may_log_the_token_stay_quiet(restore_log_levels, debug):
    bot.configure_log_levels(debug=debug)

    assert not logging.getLogger("telegram.ext").isEnabledFor(logging.DEBUG)
    assert not logging.getLogger("httpx").isEnabledFor(logging.INFO)
    assert not logging.getLogger("httpcore").isEnabledFor(logging.INFO)


def test_main_switches_on_debug_mode(run_main, caplog, restore_log_levels):
    caplog.set_level(logging.INFO)

    code, _ = run_main(token=PLACEHOLDER_TOKEN, extra_args=("--debug", "--verbose"))

    text = logged_text(caplog)
    assert code == 1
    assert "Debug mode" in text
    assert "Unknown start option '--verbose'" in text
    assert logging.getLogger().getEffectiveLevel() == logging.DEBUG


# -----------------------------------------------------------------------------
# Log file
# -----------------------------------------------------------------------------


def test_importing_the_bot_creates_no_log_file():
    assert bot.file_handler is None
    bot_log_files = [
        h for h in logging.getLogger().handlers  # pytest adds its own handler writing to os.devnull
        if isinstance(h, logging.FileHandler) and Path(h.baseFilename).name.startswith("log_")
    ]
    assert bot_log_files == []


def test_starting_the_bot_writes_a_utf8_log_file(run_main, tmp_path, caplog):
    run_main(token=PLACEHOLDER_TOKEN)

    [log_file] = (tmp_path / "log").glob("log_*.log")
    bot.file_handler.flush()
    text = log_file.read_text(encoding="utf-8")
    assert "-root-INFO: Load Config..." in text
    assert "still the placeholder" in text
    assert any(isinstance(f, HideBootstrapTracebacks) for f in bot.file_handler.filters)


def test_file_logging_is_started_only_once(run_main, tmp_path):
    run_main(token=PLACEHOLDER_TOKEN)
    first = bot.file_handler

    bot.start_file_logging()

    assert bot.file_handler is first
    assert len(list((tmp_path / "log").glob("log_*.log"))) == 1
