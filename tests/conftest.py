import pytest

from bot_utils.config import Config

@pytest.fixture
def config_dict():
    def _make_config_dict(**overrides):
        data = {
            "api_token": "dummy-token",
            "subscription_start_date": "2026-05-15 08:00",
            "subscription_deadline": "2026-05-20 20:00",
            "useTimeZoneCalculation": False,
            "participantsEnterCondition": False,
            "uniqueConditions": False,
            "linkDeletionSettings": {
                "deleteSubscriptionSetupMessages": False,
                "deleteOldLinksBeforeNewLink": False,
            },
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
                "subscribe_condition": "Condition?",
                "subscribe_timezone": "Timezone?",
                "unsubscribe": "Unsubscribed",
                "survey_reply": "Survey reply",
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
