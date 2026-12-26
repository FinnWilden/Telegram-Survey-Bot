"""
End-to-end tests for participant-number links.

These run the real bot handlers against a real config file, a real SQLite
database and the real ScheduleUtil. Only Telegram and the APScheduler thread
are replaced by fakes, so every link a participant would receive is checked.
"""
import itertools
import re
import sqlite3
from datetime import datetime, timedelta
from io import StringIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
import yaml
from rich.console import Console
from telegram import Chat, Message, Update
from telegram.ext import ConversationHandler

import bot
import bot_utils.db_handler as db_module
from bot_utils.config_handler import ConfigHandler
from bot_utils.console_dashboard import ConsoleDashboard
from bot_utils.db_handler import DbHandler
from bot_utils.schedule_util import ScheduleUtil


START_URL = "https://survey.example/start?pid={participant}&src=bot"
DAILY_URL = "https://survey.example/daily/{participant}"
END_URL = "https://survey.example/end?pid={participant}"


def link(template, number):
    return template.replace("{participant}", number)


class FakeTelegramBot:
    """
    Records every message instead of sending it to Telegram.
    """

    def __init__(self):
        self._message_ids = itertools.count(1)
        self.sent = []
        self.send_message = AsyncMock(side_effect=self._send_message)
        self.delete_message = AsyncMock()

    async def _send_message(self, chat_id, text, reply_markup=None):
        url = reply_markup.inline_keyboard[0][0].url if reply_markup is not None else None
        self.sent.append(SimpleNamespace(chat_id=chat_id, text=text, url=url, markup=reply_markup))
        return SimpleNamespace(message_id=next(self._message_ids))

    def urls_for(self, chat_id):
        return [message.url for message in self.sent if message.chat_id == chat_id and message.url]

    def clear(self):
        self.sent.clear()


# message ids of the participants' own messages; Telegram counts them together with the bot's
# messages of a chat, so they must not repeat the bot's ids
INCOMING_MESSAGE_IDS = itertools.count(1001)


def fixed_schedule(date, time_str):
    return {"useDayCalculation": False, "dates": [date], "useTimeCalculation": False, "times": [time_str]}


class Study:
    """
    A running bot instance with a fake Telegram connection.

    The config has one start survey 'start', one daily survey 'daily' (tomorrow 09:00, also sent
    by /survey) and one end survey 'end' (the day after tomorrow 18:00). survey_settings adds
    settings to these surveys, e.g. {"end": {"reminder": {...}}}, or another section with one
    survey; a 'surveys' override replaces them completely.
    """

    def __init__(self, tmp_path, config_dict, monkeypatch, survey_settings=None, **overrides):
        now = datetime.now()
        self.daily_date = (now + timedelta(days=1)).strftime("%Y-%m-%d")
        self.end_date = (now + timedelta(days=2)).strftime("%Y-%m-%d")
        self.daily_date_str = self.daily_date + "-09:00"
        self.end_date_str = self.end_date + "-18:00"

        surveys = {
            "start": [{"name": "start", "url": START_URL, "message": "Subscribe"}],
            "daily": [{"name": "daily", "url": DAILY_URL, "message": "Daily reminder",
                       "schedule": fixed_schedule(self.daily_date, "09:00"), "surveyCommand": True}],
            "end": [{"name": "end", "url": END_URL, "message": "End reminder",
                     "schedule": fixed_schedule(self.end_date, "18:00")}],
        }
        for section, settings in (survey_settings or {}).items():
            surveys.setdefault(section, [{}])[0].update(settings)

        data = config_dict(
            subscription_start_date=(now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M"),
            subscription_deadline=(now + timedelta(days=1)).strftime("%Y-%m-%d %H:%M"),
            useParticipantNumbers=True,
            participantNumberDigits=3,
            surveys=surveys,
        )
        data.update(overrides)

        self.config_file = tmp_path / "study.yml"
        self.config_file.write_text(yaml.safe_dump(data), encoding="utf-8")
        monkeypatch.setattr(db_module, "DB_FILE", tmp_path / "study.db")

        self.config_handler = ConfigHandler(config_file=self.config_file)
        self.db_handler = DbHandler()
        self.schedule_util = ScheduleUtil(Mock(), self.config_handler.config, self.db_handler)
        self.telegram = FakeTelegramBot()

        monkeypatch.setattr(bot, "config_handler", self.config_handler, raising=False)
        monkeypatch.setattr(bot, "db_handler", self.db_handler, raising=False)
        monkeypatch.setattr(bot, "schedule_util", self.schedule_util, raising=False)
        monkeypatch.setattr(bot, "scheduler", Mock(), raising=False)
        monkeypatch.setattr(bot, "application", SimpleNamespace(bot=self.telegram), raising=False)

    def context(self):
        return SimpleNamespace(bot=self.telegram, user_data={})

    @staticmethod
    def update(chat_id, text="/subscribe", message_id=None):
        return SimpleNamespace(
            effective_chat=SimpleNamespace(id=chat_id),
            message=SimpleNamespace(text=text, message_id=message_id or next(INCOMING_MESSAGE_IDS)),
            callback_query=None,
        )

    async def subscribe(self, chat_id):
        return await bot.subscribe(self.update(chat_id), self.context())

    def number(self, chat_id):
        return self.db_handler.get_participant_number(chat_id)

    def condition(self, chat_id):
        return self.db_handler.get_condition(chat_id)

    async def send(self, survey_name, date_str):
        """The scheduler job of a survey fires."""
        await bot.send_notification_broadcast_async(survey_name, f"{date_str} {survey_name}", date_str)

    async def send_daily(self):
        await self.send("daily", self.daily_date_str)

    async def send_end(self):
        await self.send("end", self.end_date_str)

    def prompts(self, chat_id=None, **values):
        """The rows of the delivery protocol with these values, e.g. survey="daily"."""
        with self.db_handler.create_connection() as connection:
            rows = [dict(row) for row in connection.execute("SELECT * FROM prompts ORDER BY id")]
        if chat_id is not None:
            values["chat_id"] = chat_id
        return [row for row in rows if all(row[name] == value for name, value in values.items())]

    def reminders(self):
        """The planned reminders: {(date string, survey name): prompt IDs}."""
        return {(date.strftime("%Y-%m-%d-%H:%M"), name): prompt_ids
                for (date, name), prompt_ids in self.db_handler.query_reminders().items()}

    def chat_ids(self, prompt_ids):
        return [prompt["chat_id"] for prompt_id in prompt_ids for prompt in self.prompts(prompt=prompt_id)]

    async def answer_reminder(self, chat_id, prompt_id, answer=bot.ER_NO, message_id=55):
        """The participant presses a button of a reminder question."""
        query = SimpleNamespace(
            answer=AsyncMock(),
            data=f"{answer}+{prompt_id}",
            message=SimpleNamespace(message_id=message_id),
        )
        update = SimpleNamespace(effective_chat=SimpleNamespace(id=chat_id), callback_query=query)
        await bot.handle_reminder_callback(update, self.context())


END_REMINDER = {"reminder": {"enabled": True, "delayHours": 1, "message": "End survey reminder"}}


@pytest.fixture
def study(tmp_path, config_dict, monkeypatch):
    return Study(tmp_path, config_dict, monkeypatch)


@pytest.mark.asyncio
async def test_every_link_of_a_participant_uses_the_same_unique_number(study):
    participants = [101, 102, 103]
    for chat_id in participants:
        assert await study.subscribe(chat_id) == ConversationHandler.END

    await study.send_daily()
    await study.send_end()

    numbers = {chat_id: study.number(chat_id) for chat_id in participants}
    assert len(set(numbers.values())) == 3
    for chat_id, number in numbers.items():
        assert re.fullmatch(r"\d{3}", number)
        assert study.telegram.urls_for(chat_id) == [
            link(START_URL, number),
            link(DAILY_URL, number),
            link(END_URL, number),
        ]

    study.telegram.clear()
    await bot.send_survey(study.update(101, "/survey"), study.context())
    assert study.telegram.urls_for(101) == [link(DAILY_URL, numbers[101])]


@pytest.mark.asyncio
async def test_no_participant_is_ever_rejected_numbers_get_longer_instead(tmp_path, config_dict, monkeypatch):
    # one digit only has the nine numbers 1-9
    study = Study(tmp_path, config_dict, monkeypatch, participantNumberDigits=1)
    participants = list(range(101, 116))

    for chat_id in participants:
        assert await study.subscribe(chat_id) == ConversationHandler.END

    numbers = [study.number(chat_id) for chat_id in participants]
    assert "Full" not in [message.text for message in study.telegram.sent]
    assert len(set(numbers)) == 15
    assert sorted(number for number in numbers if len(number) == 1) == [str(n) for n in range(1, 10)]
    assert all(len(number) == 2 for number in numbers if len(number) != 1)
    for chat_id, number in zip(participants, numbers):
        assert study.telegram.urls_for(chat_id) == [link(START_URL, number)]


@pytest.mark.asyncio
async def test_participant_keeps_number_after_unsubscribing_and_subscribing_again(study):
    await study.subscribe(101)
    number_before = study.number(101)

    await bot.unsubscribe(study.update(101, "/unsubscribe"), study.context())
    study.telegram.clear()
    assert await study.subscribe(101) == ConversationHandler.END

    assert study.telegram.urls_for(101) == [link(START_URL, number_before)]


@pytest.mark.asyncio
async def test_number_survives_a_bot_restart(study, monkeypatch):
    await study.subscribe(101)
    number = study.number(101)

    monkeypatch.setattr(bot, "db_handler", DbHandler())
    await study.send_daily()

    assert study.telegram.urls_for(101)[-1] == link(DAILY_URL, number)


@pytest.mark.asyncio
async def test_number_stays_the_same_when_digits_are_changed_later(study, monkeypatch):
    await study.subscribe(101)
    old_number = study.number(101)

    data = yaml.safe_load(study.config_file.read_text(encoding="utf-8"))
    data["participantNumberDigits"] = 6
    study.config_file.write_text(yaml.safe_dump(data), encoding="utf-8")
    monkeypatch.setattr(bot, "config_handler", ConfigHandler(config_file=study.config_file))

    await study.subscribe(102)
    await study.send_daily()

    assert study.telegram.urls_for(101)[-1] == link(DAILY_URL, old_number)
    assert len(study.number(102)) == 6
    assert int(study.number(102)) != int(old_number)


@pytest.mark.asyncio
async def test_end_reminder_no_button_sends_end_link_with_number(tmp_path, config_dict, monkeypatch):
    study = Study(tmp_path, config_dict, monkeypatch, survey_settings={"end": END_REMINDER})
    await study.subscribe(101)
    number = study.number(101)
    await study.send_end()
    [[prompt_id]] = study.reminders().values()
    study.telegram.clear()

    await study.answer_reminder(101, prompt_id)

    assert study.telegram.urls_for(101) == [link(END_URL, number)]


@pytest.mark.asyncio
async def test_number_is_drawn_with_the_first_link_of_a_multi_step_subscription(tmp_path, config_dict, monkeypatch):
    study = Study(tmp_path, config_dict, monkeypatch, useTimeZoneCalculation=True)
    context = study.context()

    assert await bot.subscribe(study.update(101), context) == bot.TIMEZONE_STATE
    assert study.number(101) is None  # an aborted subscription uses up no number

    local_time = datetime.now().strftime("%Y.%m.%d-%H:%M")
    assert await bot.subscribe_timezone(study.update(101, local_time), context) == ConversationHandler.END

    number = study.number(101)
    assert study.telegram.urls_for(101) == [link(START_URL, number)]


@pytest.mark.asyncio
async def test_subscribers_from_before_the_feature_get_a_number_on_their_first_link(study):
    # subscribed while the feature was off: schedule entries exist, but no number
    study.schedule_util.add_new_subscriber(201, 0, bot.send_notification_broadcast)
    assert study.number(201) is None

    await study.send_daily()

    assert study.telegram.urls_for(201) == [link(DAILY_URL, study.number(201))]


@pytest.mark.asyncio
async def test_broadcast_continues_when_one_participant_number_cannot_be_stored(study, monkeypatch):
    study.schedule_util.add_new_subscriber(201, 0, bot.send_notification_broadcast)
    study.schedule_util.add_new_subscriber(202, 0, bot.send_notification_broadcast)
    real_assign = study.db_handler.assign_participant_number

    def assign(chat_id, **settings):
        if chat_id == 201:
            raise sqlite3.OperationalError("database is locked")
        return real_assign(chat_id, **settings)

    monkeypatch.setattr(study.db_handler, "assign_participant_number", assign)

    await study.send_daily()

    assert [message.chat_id for message in study.telegram.sent] == [202]


@pytest.mark.asyncio
async def test_several_conditions_keep_their_own_urls(tmp_path, config_dict, monkeypatch):
    urls = {
        "start": ["https://a.example/start/{participant}", "https://b.example/start/{participant}"],
        "daily": ["https://a.example/daily?id={participant}", "https://b.example/daily?id={participant}"],
        "end": ["https://a.example/end/{participant}", "https://b.example/end/{participant}"],
    }
    study = Study(tmp_path, config_dict, monkeypatch, uniqueConditions=True,
                  survey_settings={section: {"url": section_urls} for section, section_urls in urls.items()})

    await study.subscribe(101)
    await study.subscribe(102)
    await study.send_daily()

    assert {study.condition(101), study.condition(102)} == {0, 1}
    for chat_id in (101, 102):
        condition = study.condition(chat_id)
        number = study.number(chat_id)
        assert study.telegram.urls_for(chat_id) == [
            link(urls["start"][condition], number),
            link(urls["daily"][condition], number),
        ]


@pytest.mark.parametrize("count", [2, 3, 10, 11, 25])
@pytest.mark.asyncio
async def test_every_condition_number_can_be_entered(tmp_path, config_dict, monkeypatch, count):
    urls = [f"https://survey.example/start-{condition}/{{participant}}" for condition in range(count)]
    study = Study(tmp_path, config_dict, monkeypatch, participantsEnterCondition=True,
                  survey_settings={"start": {"url": urls}})
    app = Mock()
    bot.init_handlers(app)
    [conversation] = [call.args[0] for call in app.add_handler.call_args_list
                      if isinstance(call.args[0], ConversationHandler)]
    [handler] = conversation.states[bot.CONDITION_STATE]

    def is_accepted(text):
        message = Message(message_id=1, date=datetime.now(), chat=Chat(101, "private"), text=text)
        return bool(handler.check_update(Update(update_id=1, message=message)))

    assert [number for number in range(count + 100) if is_accepted(str(number))] == list(range(count))
    assert not any(is_accepted(text) for text in ("", "-1", "01", "1.5", "one", "0 1", "0|1"))

    # the highest number leads to the last url
    context = study.context()
    await bot.subscribe(study.update(101), context)
    await handler.callback(study.update(101, str(count - 1)), context)
    assert study.telegram.urls_for(101) == [link(urls[-1], study.number(101))]


@pytest.mark.asyncio
async def test_a_single_url_is_used_for_every_condition(tmp_path, config_dict, monkeypatch):
    study = Study(tmp_path, config_dict, monkeypatch, uniqueConditions=True, survey_settings={
        "start": {"url": ["https://a.example/start/{participant}", "https://b.example/start/{participant}"]},
    })

    await study.subscribe(101)
    await study.subscribe(102)
    await study.send_daily()

    for chat_id in (101, 102):
        assert study.telegram.urls_for(chat_id)[-1] == link(DAILY_URL, study.number(chat_id))


@pytest.mark.asyncio
async def test_placeholder_alone_switches_the_numbers_on(tmp_path, config_dict, monkeypatch):
    study = Study(tmp_path, config_dict, monkeypatch, useParticipantNumbers=None)

    await study.subscribe(101)
    await study.send_daily()

    number = study.number(101)
    assert number is not None
    assert study.telegram.urls_for(101) == [link(START_URL, number), link(DAILY_URL, number)]


@pytest.mark.asyncio
async def test_links_are_unchanged_when_feature_is_disabled(tmp_path, config_dict, monkeypatch):
    study = Study(tmp_path, config_dict, monkeypatch, useParticipantNumbers=False, survey_settings={
        "start": {"url": "https://survey.example/start-1"},
        "daily": {"url": "https://survey.example/daily-1"},
        "end": {"url": "https://survey.example/end-1"},
    })

    await study.subscribe(101)
    await study.send_daily()
    await study.send_end()

    assert study.telegram.urls_for(101) == [
        "https://survey.example/start-1",
        "https://survey.example/daily-1",
        "https://survey.example/end-1",
    ]
    # the files for the data analysis need a number nevertheless
    assert len(study.number(101)) == 3


@pytest.mark.asyncio
async def test_dashboard_shows_participant_numbers(study):
    await study.subscribe(101)
    number = study.number(101)

    console = Console(file=StringIO(), width=140, record=True)
    dashboard = ConsoleDashboard(study.db_handler, console, participant_number_digits=3)
    console.print(dashboard.render())
    summary = console.export_text()
    assert re.search(r"Numbers assigned\s+1", summary)
    assert re.search(r"Number length\s+3 digits", summary)

    dashboard.view = "participants"
    console.print(dashboard.render())
    output = console.export_text()

    assert "No." in output
    assert re.search(rf"101\s+│\s+{number}\s+│", output)


def test_dashboard_without_participant_numbers_has_no_number_fields(study):
    console = Console(file=StringIO(), width=140, record=True)
    dashboard = ConsoleDashboard(study.db_handler, console)
    console.print(dashboard.render())
    dashboard.view = "participants"
    console.print(dashboard.render())
    output = console.export_text()

    assert "Nummern" not in output
    assert "Nr." not in output


@pytest.mark.asyncio
async def test_participant_is_finished_after_the_last_survey_and_cannot_subscribe_again(study, monkeypatch):
    await study.subscribe(101)
    status = {p["chat_id"]: p["status"] for p in study.db_handler.get_participant_overview()}
    assert status[101] == "active"

    await study.send_daily()
    await study.send_end()
    # time passes beyond the end survey
    monkeypatch.setattr(study.db_handler, "_survey_date_now", lambda: study.end_date + "-18:01")

    status = {p["chat_id"]: p["status"] for p in study.db_handler.get_participant_overview()}
    assert status[101] == "finished"
    assert study.db_handler.get_dashboard_summary()["finished_participants"] == 1

    study.telegram.clear()
    assert await study.subscribe(101) == ConversationHandler.END
    assert [message.text for message in study.telegram.sent] == ["Already subscribed"]


@pytest.mark.asyncio
async def test_restart_keeps_a_pending_end_reminder_a_reminder(tmp_path, config_dict, monkeypatch):
    from bot_utils.emergency_start import EmergencyStart

    study = Study(tmp_path, config_dict, monkeypatch, survey_settings={"end": END_REMINDER})
    await study.subscribe(101)
    number = study.number(101)
    await study.send_end()  # end survey sent, reminder planned one hour later

    # the bot is restarted before the reminder; the operator answers "y"
    restarted_scheduler = Mock()
    restarted_scheduler.get_job.return_value = None
    monkeypatch.setattr(bot, "schedule_util", ScheduleUtil(restarted_scheduler, study.config_handler.config,
                                                           study.db_handler))
    monkeypatch.setattr("builtins.input", lambda prompt="": "y")
    EmergencyStart(bot.schedule_util, study.db_handler, bot.send_notification_broadcast, bot.send_survey_reminder,
                   bot.send_start_links)

    calls = restarted_scheduler.add_job.call_args_list
    [(prompt_ids, reminder_date, survey_name)] = [c.kwargs["args"] for c in calls if c.args[0] is bot.send_survey_reminder]
    survey_dates = [c.kwargs["args"][2] for c in calls if c.args[0] is bot.send_notification_broadcast]
    assert study.chat_ids(prompt_ids) == [101]
    assert survey_name == "end"
    assert reminder_date not in survey_dates  # the reminder is not planned as an end survey

    # the rescheduled job fires: the participant gets the reminder question, not the end link
    study.telegram.clear()
    await bot.send_survey_reminder_async(prompt_ids, reminder_date, survey_name)
    [question] = study.telegram.sent
    assert question.text == "End survey reminder"
    assert question.url is None  # answer buttons, no survey link

    # pressing "No" sends the end survey link again, with the participant number
    study.telegram.clear()
    await study.answer_reminder(101, prompt_ids[0])
    assert study.telegram.urls_for(101) == [link(END_URL, number)]
