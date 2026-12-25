"""
After a double-click on Survey-Bot.exe, the window must not close before the error can be read.
"""
import sys
import warnings
from unittest.mock import Mock

import pytest

import bot
from bot_utils import startup_errors


@pytest.fixture
def window(monkeypatch):
    """
    Simulates how the bot was started; returns the mock that waits for Enter.
    """
    def _window(platform="win32", terminal=True, processes=1):
        enter = Mock(return_value="")
        monkeypatch.setattr("builtins.input", enter)
        monkeypatch.setattr(startup_errors.sys, "platform", platform)
        monkeypatch.setattr(startup_errors.sys, "stdin", Mock(isatty=Mock(return_value=terminal)))
        monkeypatch.setattr(startup_errors, "_count_console_processes", lambda: processes)
        return enter

    return _window


def test_waits_after_a_double_click(window):
    enter = window()
    startup_errors.wait_before_window_closes()
    enter.assert_called_once()


@pytest.mark.parametrize("start", [
    {"processes": 2},                       # started in PowerShell or the command prompt
    {"terminal": False},                    # started as a service or with redirected input
    {"platform": "linux"},
])
def test_does_not_wait_otherwise(window, start):
    enter = window(**start)
    startup_errors.wait_before_window_closes()
    enter.assert_not_called()


def test_does_not_wait_without_any_input(window, monkeypatch):
    enter = window()
    monkeypatch.setattr(startup_errors.sys, "stdin", None)
    startup_errors.wait_before_window_closes()
    enter.assert_not_called()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_windows_counts_the_programs_of_the_window():
    assert startup_errors._count_console_processes() >= 0


@pytest.mark.parametrize("code, waits", [(1, True), (0, False), (None, False)])
def test_run_waits_only_after_an_error(monkeypatch, code, waits):
    wait = Mock()
    monkeypatch.setattr(bot, "wait_before_window_closes", wait)
    monkeypatch.setattr(bot, "main", Mock(side_effect=SystemExit(code)))

    with pytest.raises(SystemExit) as exit_info:
        bot.run()

    assert exit_info.value.code == code
    assert wait.called is waits


def test_no_warning_when_the_builder_is_not_recognized(monkeypatch):
    """
    In the precompiled version, PTB does not recognize its own ApplicationBuilder.
    """
    monkeypatch.setattr("telegram.ext._application.was_called_by", lambda *_: False)
    monkeypatch.setattr(bot, "config_handler", Mock(config=Mock(api_token="1:x")), raising=False)

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        app = bot.init_application()

    assert isinstance(app, bot.SurveyApplication)
