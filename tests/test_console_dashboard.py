import re
import sqlite3
from datetime import datetime
from io import StringIO
from unittest.mock import Mock

import pytest
from rich.console import Console

import bot_utils.db_handler as db_module
from bot_utils.console_dashboard import TABLE_VIEW_OVERHEAD, ConsoleDashboard
from bot_utils.bot_enums import SurveyType
from bot_utils.db_handler import DbHandler
from bot_utils.default_texts import LANGUAGES
from bot_utils.operator_texts import OPERATOR_TEXTS


def test_dashboard_renders_persistent_counts_and_participant_details(tmp_path, monkeypatch):
    monkeypatch.setattr(db_module, "DB_FILE", tmp_path / "dashboard.db")
    db_handler = DbHandler()
    db_handler.insert_time_offset(123, 5400)
    db_handler.insert_survey_dates(123, SurveyType.DAILY, "daily", [datetime(2099, 1, 1, 9, 0)], 2)
    db_handler.register_participant(123, 2, "07:15")
    db_handler.record_outbound_message(123, 10, "SUBSCRIBE")
    db_handler.record_outbound_message(123, 11, "DAILY")

    console = Console(file=StringIO(), width=120, record=True)
    dashboard = ConsoleDashboard(db_handler, console, language="de")

    console.print(dashboard.render())
    summary_output = console.export_text()
    assert "Teilnehmende gesamt" in summary_output
    assert "Umfrage-Links" in summary_output
    assert "2" in summary_output

    dashboard.view = "participants"
    console.print(dashboard.render())
    participant_output = console.export_text()
    assert "Telegram-ID" in participant_output
    assert "123" in participant_output
    assert "Letzter Versand" in participant_output
    assert "Aktiv" in participant_output
    assert "07:15" in participant_output
    assert "+1:30 h" in participant_output

    dashboard.view = "messages"
    console.print(dashboard.render())
    message_output = console.export_text()
    assert "Letzte 100 versendete Nachrichten" in message_output
    assert "Start-Link" in message_output
    assert "Tages-Link" in message_output


def make_dashboard(tmp_path, monkeypatch, participants=0, width=120, height=30, language="de"):
    monkeypatch.setattr(db_module, "DB_FILE", tmp_path / "dashboard.db")
    db_handler = DbHandler()
    for index in range(participants):
        db_handler.register_participant(1000 + index, index % 2)
    console = Console(file=StringIO(), width=width, height=height, record=True)
    return ConsoleDashboard(db_handler, console, language=language), console


def test_commands_switch_views_and_pages(tmp_path, monkeypatch):
    dashboard, _ = make_dashboard(tmp_path, monkeypatch)

    dashboard.handle_command("P")
    assert dashboard.view == "participants"
    dashboard.handle_command("n")
    dashboard.handle_command("n")
    dashboard.handle_command("b")
    assert dashboard.page == 1
    dashboard.handle_command(chr(13))  # Enter is ignored
    assert dashboard.page == 1
    dashboard.handle_command("v")
    assert (dashboard.view, dashboard.page) == ("messages", 0)
    dashboard.handle_command("b")
    assert dashboard.page == 0
    dashboard.handle_command("d")
    assert dashboard.view == "dashboard"


def test_participant_view_pages_to_fit_terminal_height(tmp_path, monkeypatch):
    dashboard, console = make_dashboard(tmp_path, monkeypatch, participants=50, height=30)
    dashboard.view = "participants"
    rows_per_page = 30 - TABLE_VIEW_OVERHEAD

    console.print(dashboard.render())
    first_page = console.export_text()
    assert "1000" in first_page
    assert str(1000 + rows_per_page) not in first_page
    assert "Seite 1/3 · 50 Einträge" in first_page
    assert len(first_page.splitlines()) <= 30

    dashboard.page = 99  # beyond the end is clamped to the last page
    console.print(dashboard.render())
    last_page = console.export_text()
    assert "1049" in last_page
    assert "Seite 3/3" in last_page


def test_narrow_terminal_hides_optional_columns_but_keeps_participant_answers(tmp_path, monkeypatch):
    dashboard, console = make_dashboard(tmp_path, monkeypatch, participants=1, width=80)
    dashboard.view = "participants"

    console.print(dashboard.render())
    output = console.export_text()
    for header in ("Telegram-ID", "Status", "Kond.", "Weckzeit", "Versatz"):
        assert header in output
    assert "Letzte Anm." not in output
    assert max(len(line) for line in output.splitlines()) <= 80


def test_render_error_is_shown_instead_of_stopping_the_dashboard(tmp_path, monkeypatch):
    dashboard, console = make_dashboard(tmp_path, monkeypatch)

    def broken_summary():
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(dashboard.db_handler, "get_dashboard_summary", broken_summary)
    console.print(dashboard._safe_render())
    assert "database is locked" in console.export_text()


def test_offset_formatting():
    assert ConsoleDashboard._format_offset(None) == "–"
    assert ConsoleDashboard._format_offset(0) == "+0:00 h"
    assert ConsoleDashboard._format_offset(-5400) == "-1:30 h"
    assert ConsoleDashboard._format_offset(7200) == "+2:00 h"


def test_dashboard_shows_active_finished_and_unsubscribed(tmp_path, monkeypatch):
    monkeypatch.setattr(db_module, "DB_FILE", tmp_path / "dashboard.db")
    db_handler = DbHandler()
    for chat_id, date in ((1, datetime(2099, 1, 1, 9, 0)), (2, datetime(2020, 1, 1, 9, 0)), (3, datetime(2099, 1, 1, 9, 0))):
        db_handler.insert_survey_dates(chat_id, SurveyType.DAILY, "daily", [date], 0)
        db_handler.register_participant(chat_id, 0)
    db_handler.remove_subscriber(3)

    console = Console(file=StringIO(), width=120, record=True)
    dashboard = ConsoleDashboard(db_handler, console, language="de")
    console.print(dashboard.render())
    summary = console.export_text()
    assert re.search(r"Aktiv\s+1", summary)
    assert re.search(r"Beendet\s+1", summary)
    assert re.search(r"Abgemeldet\s+1", summary)

    dashboard.view = "participants"
    console.print(dashboard.render())
    rows = {line.split("│")[1].strip(): line for line in console.export_text().splitlines() if line.count("│") > 3}
    assert "Aktiv" in rows["1"]
    assert "Beendet" in rows["2"]
    assert "Abgemeldet" in rows["3"]


# -----------------------------------------------------------------------------
# Languages
# -----------------------------------------------------------------------------


@pytest.fixture
def all_views(tmp_path, monkeypatch):
    """
    Everything the console can show, as one text.
    """
    def _render(language, width=140):
        dashboard, console = make_dashboard(tmp_path, monkeypatch, participants=1, width=width, height=40,
                                            language=language)
        dashboard.new_survey = lambda: "saved"
        dashboard.participant_number_digits = 5
        for index, kind in enumerate(("START:start", "DAILY:morning", "END:final", "REMINDER:final", "MESSAGE")):
            dashboard.db_handler.record_outbound_message(1000, index, kind)
        for keys in ("d", "p", "v", "u", "x", "uj"):  # x cancels the question, j confirms it
            for key in keys:
                dashboard.handle_command(key)
            console.print(dashboard.render())

        monkeypatch.setattr(dashboard.db_handler, "get_dashboard_summary", Mock(side_effect=OSError("locked")))
        console.print(dashboard._safe_render())
        return console.export_text()

    return _render


def test_console_is_in_english_by_default(tmp_path, monkeypatch):
    dashboard, _ = make_dashboard(tmp_path, monkeypatch)

    assert ConsoleDashboard(dashboard.db_handler, dashboard.console).texts is OPERATOR_TEXTS["en"]


def test_english_console(all_views):
    output = all_views("en")

    for text in ("Participants in total", "Active", "Finished", "Unsubscribed", "5 digits", "Wake-up", "Offset",
                 "Page 1/1 · 1 entries", "Last 100 messages sent", "Start link (start)", "Daily link (morning)",
                 "End link (final)", "Reminder (final)", "Bot message", "Ctrl+C Stop the bot", "u New survey",
                 "Start a new survey?", "closed_<date>_<time>", "y Yes, close the survey and start a new one",
                 "Cancelled", "New survey started", "The data could not be loaded: locked"):
        assert text in output, text


@pytest.mark.parametrize("language, other", [("en", "de"), ("de", "en")])
def test_console_does_not_mix_languages(all_views, language, other):
    output = all_views(language)

    for name, text in vars(OPERATOR_TEXTS[other]).items():
        if isinstance(text, str) and len(text) > 4 and "%" not in text and "{}" not in text:
            if text not in getattr(OPERATOR_TEXTS[language], name):
                assert text not in output, name


def test_texts_have_the_same_placeholders_in_every_language():
    assert set(OPERATOR_TEXTS) == set(LANGUAGES)
    for name, text in vars(OPERATOR_TEXTS["en"]).items():
        for texts in OPERATOR_TEXTS.values():
            assert str(getattr(texts, name)).count("{}") == str(text).count("{}"), name


def test_english_participant_view_fits_into_a_narrow_terminal(tmp_path, monkeypatch):
    dashboard, console = make_dashboard(tmp_path, monkeypatch, participants=1, width=80, language="en")
    dashboard.view = "participants"

    console.print(dashboard.render())
    output = console.export_text()
    for header in ("Telegram ID", "Status", "Cond.", "Wake-up", "Offset"):
        assert header in output
    assert OPERATOR_TEXTS["en"].offset_hint in output
    assert max(len(line) for line in output.splitlines()) <= 80
