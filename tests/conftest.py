import functools
import logging
import sys
from datetime import datetime

import pytest

from bot_utils.bot_enums import DeliveryState, SurveyType
from bot_utils.config import Config
from bot_utils.db_handler import DbHandler

@pytest.fixture
def config_dict():
    def _make_config_dict(**overrides):
        data = {
            "api_token": "dummy-token",
            "subscription_start_date": "2026-05-15 08:00",
            "subscription_deadline": "2026-05-20 20:00",
            "useTimeZoneCalculation": False,
            "deleteSubscriptionSetupMessages": False,
            "deleteOldLinksBeforeNewLink": False,
            "surveys": {
                "start": [
                    {
                        "name": "start",
                        "url": ["https://example.com/start-a", "https://example.com/start-b"],
                        "message": "Subscribe",
                    },
                ],
                "daily": [
                    {
                        "name": "daily",
                        "url": ["https://example.com/daily-a", "https://example.com/daily-b"],
                        "message": "Daily reminder",
                        "schedule": {
                            "useDayCalculation": False,
                            "dates": ["2099-05-16"],
                            "useTimeCalculation": False,
                            "times": ["09:00"],
                        },
                        "surveyCommand": True,
                    },
                ],
                "end": [
                    {
                        "name": "end",
                        "url": ["https://example.com/end-a", "https://example.com/end-b"],
                        "message": "End reminder",
                        "schedule": {
                            "useDayCalculation": False,
                            "dates": ["2099-05-18"],
                            "useTimeCalculation": False,
                            "times": ["18:00"],
                        },
                    },
                ],
            },
            "texts": {
                "welcome": "Welcome",
                "subscribe_early": "Too early",
                "subscribe_late": "Too late",
                "subscribe_already": "Already subscribed",
                "subscribe_max_participants": "Full",
                "subscribe_wakeup_time": "Wakeup time?",
                "wakeup_time_example": "Like 07:00",
                "subscribe_timezone_confirm": "Same time?",
                "subscribe_timezone": "Timezone?",
                "unsubscribe": "Unsubscribed",
                "survey_reply": "Survey reply",
                "work_start_example": "Like 09:00",
                "unsubscribed_by_team": "The study team ended your participation.",
                "survey_not_subscribed": "You are not subscribed yet. Please send /subscribe first.",
                "reminderYes": "Yes",
                "reminderNo": "No",
            },
            "help": {
                "helpEnabled": True,
                "help_text": "Help",
                "surveyCommandHelp": "Survey help",
            },
        }

        data.update(overrides)
        return data

    return _make_config_dict


def survey_entry(name, survey_type="daily", **settings):
    """
    A survey entry for the 'surveys' section of a test config. Daily and end surveys get a
    fixed schedule unless 'schedule' is given.
    """
    entry = {"name": name, "url": f"https://example.com/{name}", "message": f"{name} message"}
    if survey_type != "start":
        entry["schedule"] = {
            "useDayCalculation": True,
            "surveyDays": [1],
            "useTimeCalculation": False,
            "times": ["09:00"],
        }
    entry.update(settings)
    return entry


def plan_reminder(db_handler, chat_ids, date_str, survey_name="end", condition=0):
    """
    Stores links of an end survey that were already sent, and plans their reminder.

    :return: the prompt IDs, in the order of chat_ids
    """
    sent_at = datetime(2020, 1, 1, 9, 0)
    prompt_ids = []
    for chat_id in chat_ids:
        db_handler.insert_survey_dates(chat_id, SurveyType.END, survey_name, [sent_at], condition)
        prompts = db_handler.query_open_prompts(sent_at.strftime("%Y-%m-%d-%H:%M"), SurveyType.END, survey_name)
        [prompt_id] = [prompt.id for prompt in prompts if prompt.chat_id == chat_id]
        db_handler.set_prompt_state([prompt_id], DeliveryState.SENT)
        prompt_ids.append(prompt_id)
    db_handler.plan_reminders(prompt_ids, date_str)
    return prompt_ids


@pytest.fixture
def config(config_dict):
    return Config(**config_dict())

@pytest.fixture(autouse=True)
def no_overview_files_from_tests(monkeypatch):
    """
    bot.schedule_notifications() sets up the overview export; reset it after each test, so no
    test writes overview files into the project folder.
    """
    import sys

    bot_module = sys.modules.get("bot")
    if bot_module is not None:
        monkeypatch.setattr(bot_module, "overview_exporter", None, raising=False)


@pytest.fixture(autouse=True, scope="session")
def one_ssl_context_for_all_tests():
    """
    Reading the certificates takes a third of a second for every bot, although no test connects to
    a server that needs them.
    """
    from httpx._transports import default

    patch = pytest.MonkeyPatch()
    patch.setattr(default, "create_ssl_context", functools.lru_cache(default.create_ssl_context))
    yield
    patch.undo()


@pytest.fixture(autouse=True)
def fast_database(monkeypatch):
    """
    The test databases do not have to survive a power failure, so SQLite does not wait for the disk.
    """
    create_connection = DbHandler.create_connection

    def create_fast_connection():
        connection = create_connection()
        connection.execute("PRAGMA synchronous=OFF")
        return connection

    monkeypatch.setattr(DbHandler, "create_connection", staticmethod(create_fast_connection))


@pytest.fixture(autouse=True)
def no_groups_of_earlier_tests():
    """
    init_handlers() stores the optional parts of the bot in global variables.
    """
    yield
    bot = sys.modules.get("bot")
    if bot is None:
        return
    if bot.study_group is not None:
        logging.getLogger().removeHandler(bot.study_group.log_errors)
    bot.problem_reports = bot.study_group = None
