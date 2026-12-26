"""
Participants report technical problems: the setting 'problemReports', and the menu of commands.
"""
import logging
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from telegram import BotCommand, CallbackQuery, Chat, Message, MessageEntity, PhotoSize, Update, User
from telegram.error import BadRequest, ChatMigrated, Forbidden, NetworkError, TimedOut
from telegram.ext import Application, ApplicationHandlerStop

import bot
from bot_utils import problem_reports
from bot_utils.analysis_export import CODEBOOK_FILE, PROBLEM_REPORTS_FILE, AnalysisExporter, without_formula
from bot_utils.config import Config, find_unknown_settings
from bot_utils.config_validator import ConfigValidationException, ConfigValidator
from bot_utils.db_handler import DbHandler
from bot_utils.default_texts import COMMAND_DESCRIPTIONS, DEFAULT_TEXTS, GROUP_COMMAND_ANSWERS
from bot_utils.operator_texts import PROBLEM_GROUP_TEXTS
from bot_utils.problem_reports import (
    CANCEL_BUTTON,
    MAX_MESSAGE_LENGTH,
    MAX_REPORTS_PER_DAY,
    REPORT_BUTTON,
    ProblemReports,
    ProblemReportSettings,
    Question,
    split_text,
)
from conftest import survey_entry
from test_analysis_export import read
from test_participant_number_flow import Study

GROUP = -1001234567890
PERSON = 987654321
SECRET = "my very personal words"
TEXTS = DEFAULT_TEXTS["en"]


# -- config -------------------------------------------------------------------


@pytest.mark.parametrize("value, expected", [
    (None, None), (False, None), (True, ProblemReportSettings()), ({"groupId": GROUP}, ProblemReportSettings(GROUP)),
    ({"groupId": GROUP, "allowScreenshots": True}, ProblemReportSettings(GROUP, True)),
    ({}, ProblemReportSettings()),
])
def test_settings(config_dict, value, expected):
    assert Config(**config_dict(problemReports=value)).problemReports == expected


@pytest.mark.parametrize("value, expected", [
    ("yes", "'problemReports' must be true, or a block"), ({"groupId": 12345}, "a negative number"),
    ({"groupId": "-100"}, "a negative number"), ({"allowScreenshots": True}, "needs 'problemReports.groupId'"),
    ({"groupId": GROUP, "allowScreenshots": "yes"}, "must be true or false"),
])
def test_wrong_settings_are_explained(config_dict, value, expected):
    with pytest.raises(ConfigValidationException) as exc_info:
        Config(**config_dict(problemReports=value))
    assert any(expected in message for message in exc_info.value.message_list)


def test_a_misspelled_setting_is_reported():
    assert find_unknown_settings({"problemReports": {"groupID": GROUP}}) == {
        "problemReports.groupID": "problemReports.groupId"}


def test_the_button_needs_the_help_command(config_dict):
    config = Config(**config_dict(problemReports=True, help={"helpEnabled": False}))
    with pytest.raises(ConfigValidationException, match="needs the command /help"):
        ConfigValidator.validate_config(config)


def test_texts_exist_in_both_languages():
    assert set(PROBLEM_GROUP_TEXTS["en"]) == set(PROBLEM_GROUP_TEXTS["de"])
    assert set(COMMAND_DESCRIPTIONS["en"]) == set(COMMAND_DESCRIPTIONS["de"])


@pytest.mark.parametrize("length", [0, 1, MAX_MESSAGE_LENGTH, MAX_MESSAGE_LENGTH + 1, 3 * MAX_MESSAGE_LENGTH])
@pytest.mark.parametrize("character", ["a", "ä", "😀"])
def test_long_texts_are_split_for_telegram(length, character):
    text = character * length
    parts = split_text(text)
    assert "".join(parts) == text
    assert all(len(part.encode("utf-16-le")) // 2 <= MAX_MESSAGE_LENGTH for part in parts)


# -- the running bot ----------------------------------------------------------


class ProblemStudy(Study):
    """A study whose handlers get real Telegram updates, as if PTB had received them."""

    def __init__(self, tmp_path, config_dict, monkeypatch, settings, **overrides):
        super().__init__(tmp_path, config_dict, monkeypatch, problemReports=settings, **overrides)
        self.app = Application.builder().token("1:x").build()
        bot.init_handlers(self.app)
        self.reports = bot.problem_reports
        self.telegram.id = 1
        self.telegram.username = "survey_bot"
        self.telegram.send_photo = AsyncMock(side_effect=lambda **kwargs: SimpleNamespace(message_id=9000))
        self.telegram.answer_callback_query = AsyncMock()
        self.telegram.delete_message = AsyncMock()
        self.telegram.edit_message_reply_markup = AsyncMock()
        self.telegram.get_chat = AsyncMock()
        self.user_data = {}
        self.message_ids = iter(range(5000, 6000))

    async def process(self, update):
        """Like Application.process_update: the first responsible handler of every group."""
        for group in sorted(self.app.handlers):
            for handler in self.app.handlers[group]:
                check = handler.check_update(update)
                if check is None or check is False:
                    continue
                user_data = self.user_data.setdefault(update.effective_chat.id, {})
                context = SimpleNamespace(bot=self.telegram, user_data=user_data, update=Mock())
                try:
                    await handler.handle_update(update, self.app, check, context)
                except ApplicationHandlerStop:
                    return
                break

    async def write(self, text=None, chat_id=PERSON, chat_type=Chat.PRIVATE, **content):
        entities = [MessageEntity(MessageEntity.BOT_COMMAND, 0, len(text))] if text and text.startswith("/") else []
        message = Message(message_id=next(self.message_ids), date=datetime.now(timezone.utc),
                          chat=Chat(id=chat_id, type=chat_type), from_user=User(PERSON, "Secret Name", False),
                          text=text, entities=entities, **content)
        message.set_bot(self.telegram)
        await self.process(Update(update_id=1, message=message))

    async def press(self, data, chat_id=PERSON, message_id=77):
        user = User(PERSON, "Secret Name", False)
        message = Message(message_id=message_id, date=datetime.now(timezone.utc), chat=Chat(id=chat_id, type=Chat.PRIVATE))
        message.set_bot(self.telegram)
        query = CallbackQuery(id="1", from_user=user, chat_instance="1", data=data, message=message)
        query.set_bot(self.telegram)
        await self.process(Update(update_id=1, callback_query=query))

    async def write_in_group(self, text):
        """Returns the answers of the bot in the group."""
        replies = AsyncMock()
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(Message, "reply_text", replies)
            await self.write(text, chat_id=GROUP, chat_type=Chat.SUPERGROUP)
        return [call.args[0] for call in replies.await_args_list]

    def fail(self, chat_id, error, text=None):
        """Messages to this chat (or only those with this text) fail until the returned function is called."""
        original = self.telegram.send_message

        async def send(**kwargs):
            if kwargs["chat_id"] == chat_id and text in (None, kwargs["text"]):
                raise error
            return await original(**kwargs)

        self.telegram.send_message = AsyncMock(side_effect=send)
        return lambda: setattr(self.telegram, "send_message", original)

    def questions_without_button(self):
        return [call.kwargs["message_id"] for call in self.telegram.edit_message_reply_markup.await_args_list]

    async def report(self, description=SECRET, **content):
        await self.press(REPORT_BUTTON)
        await self.write(description, **content)

    async def answer_in_group(self, message_id, text="Please try again.", from_bot=True, **content):
        original = Message(message_id=message_id, date=datetime.now(timezone.utc), chat=Chat(GROUP, Chat.SUPERGROUP),
                           from_user=User(1 if from_bot else 5, "x", from_bot))
        self.replies = AsyncMock()
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(Message, "reply_text", self.replies)
            await self.write(text, chat_id=GROUP, chat_type=Chat.SUPERGROUP, reply_to_message=original, **content)

    def texts_for(self, chat_id):
        return [message.text for message in self.telegram.sent if message.chat_id == chat_id]

    def reports_file(self):
        return read(AnalysisExporter(self.db_handler, self.config_handler.config).contents()[PROBLEM_REPORTS_FILE])


@pytest.fixture
def make_study(tmp_path, config_dict, monkeypatch):
    def make(settings=None, **overrides):
        return ProblemStudy(tmp_path, config_dict, monkeypatch, settings or {"groupId": GROUP}, **overrides)
    yield make
    bot.problem_reports = None


def button_texts(message):
    return [button.text for row in message.markup.inline_keyboard for button in row] if message.markup else []


@pytest.mark.asyncio
async def test_a_report_reaches_the_group_without_name_and_telegram_id(make_study, caplog):
    caplog.set_level(logging.DEBUG)
    study = make_study(conditions={"count": 2})
    await study.write("/subscribe")
    await study.send_daily()

    await study.write("/help")
    assert button_texts(study.telegram.sent[-1]) == [TEXTS["problem_button"]]
    await study.press(REPORT_BUTTON)
    assert study.telegram.sent[-1].text == TEXTS["problem_ask"]
    assert button_texts(study.telegram.sent[-1]) == [TEXTS["problem_cancel"]]
    await study.write(SECRET)

    assert study.texts_for(PERSON)[-1] == TEXTS["problem_thanks"]
    [report] = study.texts_for(GROUP)
    assert report.startswith("Technical problem no. 1\n")
    assert f"Participant: {study.number(PERSON)}\nCondition: {study.condition(PERSON) + 1}\n" in report
    assert "- daily, " in report and "- start, " in report and SECRET in report
    assert "Secret Name" not in report and str(PERSON) not in report
    assert SECRET not in caplog.text and "Problem report no. 1 arrived" in caplog.text
    assert study.db_handler.get_open_problem_reports() == []


@pytest.mark.asyncio
async def test_a_reply_in_the_group_reaches_the_person(make_study, caplog):
    caplog.set_level(logging.DEBUG)
    study = make_study()
    await study.report()
    [message_id] = messages_of(study)

    await study.answer_in_group(message_id, "The link works again.")

    assert study.texts_for(PERSON)[-1] == f"{TEXTS['problem_answer']}\n\nThe link works again."
    study.replies.assert_awaited_once_with("Passed on to the person who sent report no. 1.")
    assert "The link works again." not in caplog.text
    [row] = study.reports_file()
    assert (row["answers"], bool(row["answered_at"])) == ("The link works again.", True)


def messages_of(study):
    with study.db_handler.create_connection() as connection:
        return [row["message_id"] for row in connection.execute("SELECT message_id FROM problem_report_messages")]


@pytest.mark.asyncio
@pytest.mark.parametrize("content, from_bot, reply", [
    ({"message_id": 4711}, True, "unknown_report"),        # another message of the bot
    ({"message_id": 4711}, False, None),                   # members of the group talk to each other
    ({"text": None}, True, "answer_text_only"),            # e.g. a sticker
])
async def test_other_replies_in_the_group_are_not_passed_on(make_study, content, from_bot, reply):
    study = make_study()
    await study.report()
    before = study.texts_for(PERSON)

    await study.answer_in_group(**{"message_id": messages_of(study)[0], **content}, from_bot=from_bot)

    assert study.texts_for(PERSON) == before
    if reply is None:
        study.replies.assert_not_awaited()
    else:
        study.replies.assert_awaited_once_with(PROBLEM_GROUP_TEXTS["en"][reply])


@pytest.mark.asyncio
async def test_messages_of_other_groups_are_ignored(make_study):
    study = make_study()
    await study.report()
    sent = len(study.telegram.sent)
    original = Message(message_id=messages_of(study)[0], date=datetime.now(timezone.utc), chat=Chat(-5, Chat.GROUP))
    await study.write("Hello", chat_id=-5, chat_type=Chat.GROUP, reply_to_message=original)
    await study.write("Hello", chat_id=GROUP, chat_type=Chat.SUPERGROUP)
    assert len(study.telegram.sent) == sent


@pytest.mark.asyncio
async def test_the_group_learns_that_an_answer_did_not_arrive(make_study):
    study = make_study()
    await study.report()
    study.telegram.send_message = AsyncMock(side_effect=Forbidden("bot was blocked by the user"))
    await study.answer_in_group(messages_of(study)[0])
    assert "did not reach the person" in study.replies.call_args.args[0]
    assert study.reports_file()[0]["answers"] == ""


@pytest.mark.asyncio
async def test_without_a_group_reports_are_stored_and_the_log_says_so(make_study, caplog):
    study = make_study(True)
    await study.report("=1+1")
    assert "Problem report no. 1 arrived" in caplog.text and "--export" in caplog.text
    assert study.texts_for(PERSON)[-1] == TEXTS["problem_thanks"]
    [row] = study.reports_file()
    assert (row["report"], row["participant"], row["description"], row["screenshot"], row["forwarded_at"]) == (
        "1", "", "'=1+1", "no", "")


@pytest.mark.asyncio
async def test_a_group_that_cannot_be_reached_gets_the_report_later(make_study, caplog):
    study = make_study()
    await study.write("/subscribe")
    original = study.telegram.send_message.side_effect

    async def fail_in_group(chat_id, **kwargs):
        if chat_id == GROUP:
            raise Forbidden("bot is not a member of the supergroup chat")
        return await original(chat_id=chat_id, **kwargs)

    study.telegram.send_message = AsyncMock(side_effect=fail_in_group)
    await study.report()
    await study.reports.forward_open_reports(study.telegram)
    assert study.texts_for(PERSON)[-1] == TEXTS["problem_thanks"]
    assert caplog.text.count("cannot write to the group") == 1

    study.telegram.send_message = AsyncMock(side_effect=original)
    # also after a restart
    restarted = ProblemReports(study.reports.settings, study.config_handler.config, DbHandler(),
                               bot.send_tracked_message, bot.repeat_question)
    await restarted.forward_open_reports(study.telegram)
    await restarted.forward_open_reports(study.telegram)
    assert len(study.texts_for(GROUP)) == 1


@pytest.mark.asyncio
async def test_a_group_with_a_new_id_is_still_used(make_study, caplog):
    study = make_study()
    original = study.telegram.send_message.side_effect

    async def migrated(chat_id, **kwargs):
        if chat_id == GROUP:
            raise ChatMigrated(-100999)
        return await original(chat_id=chat_id, **kwargs)

    study.telegram.send_message = AsyncMock(side_effect=migrated)
    await study.report()
    assert SECRET in study.texts_for(-100999)[0]
    assert "has the new ID -100999" in caplog.text
    assert study.reports.group_id == -100999


@pytest.mark.asyncio
async def test_five_reports_per_day(make_study):
    study = make_study()
    for number in range(MAX_REPORTS_PER_DAY):
        await study.report(f"Problem {number}")
    await study.press(REPORT_BUTTON)
    assert study.telegram.sent[-1].text == TEXTS["problem_limit"]
    assert not study.reports.is_waiting(PERSON)
    assert len(study.reports_file()) == MAX_REPORTS_PER_DAY

    with study.db_handler.create_connection() as connection:
        yesterday = (datetime.now().astimezone() - timedelta(days=1)).isoformat()
        connection.execute("UPDATE problem_reports SET reported_at=? WHERE number=1", (yesterday,))
    await study.report("One more")
    assert len(study.reports_file()) == MAX_REPORTS_PER_DAY + 1


@pytest.mark.asyncio
async def test_the_limit_counts_each_person_separately(make_study):
    study = make_study()
    for _ in range(MAX_REPORTS_PER_DAY):
        study.db_handler.add_problem_report(111, "x")
    await study.report()
    assert study.texts_for(PERSON)[-1] == TEXTS["problem_thanks"]


PHOTO = (PhotoSize("small", "s", 10, 10), PhotoSize("large", "l", 100, 100))


@pytest.mark.asyncio
async def test_screenshots_are_refused_by_default(make_study):
    study = make_study()
    await study.report(None, photo=PHOTO, caption=SECRET)
    assert study.texts_for(PERSON)[-1] == TEXTS["problem_text_only"]
    assert study.texts_for(GROUP) == [] and study.reports.is_waiting(PERSON)
    await study.write(SECRET)
    assert SECRET in study.texts_for(GROUP)[0]
    study.telegram.send_photo.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("caption, shown", [(SECRET, SECRET), (None, "(screenshot without a description)")])
async def test_screenshots_can_be_allowed(make_study, caption, shown):
    study = make_study({"groupId": GROUP, "allowScreenshots": True})
    await study.report(None, photo=PHOTO, caption=caption)
    assert study.telegram.send_photo.call_args.kwargs == {
        "chat_id": GROUP, "photo": "large", "caption": "Screenshot of problem no. 1"}
    assert shown in study.texts_for(GROUP)[0]
    assert study.reports_file()[0]["screenshot"] == "yes"
    assert len(messages_of(study)) == 2   # a reply to the picture reaches the person, too


@pytest.mark.asyncio
async def test_a_lost_screenshot_does_not_hold_up_the_report(make_study, caplog):
    study = make_study({"groupId": GROUP, "allowScreenshots": True})
    study.telegram.send_photo.side_effect = BadRequest("wrong file identifier")
    await study.report(None, photo=PHOTO, caption=SECRET)
    assert SECRET in study.texts_for(GROUP)[0]
    assert "The screenshot of problem report no. 1 could not be sent" in caplog.text


# -- together with the other messages -----------------------------------------


@pytest.mark.asyncio
async def test_only_the_message_after_the_button_is_a_report(make_study):
    study = make_study()
    await study.write("The link does not work")
    assert study.telegram.sent[-1].text == TEXTS["unknown_message"]
    assert button_texts(study.telegram.sent[-1]) == [TEXTS["problem_button"]]
    await study.report()
    await study.write("Thanks")
    assert study.telegram.sent[-1].text == TEXTS["unknown_message"]
    assert len(study.reports_file()) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("interruption", ["cancel", "command", "time"])
async def test_a_report_can_be_given_up(make_study, monkeypatch, interruption):
    study = make_study()
    await study.press(REPORT_BUTTON)
    if interruption == "cancel":
        await study.press(CANCEL_BUTTON)
        study.telegram.delete_message.assert_awaited_once()
    elif interruption == "command":
        await study.write("/help")
    else:
        question = study.reports.waiting[PERSON]
        study.reports.waiting[PERSON] = Question(
            question.message_id, question.asked_at - problem_reports.WAITING_TIME)
    await study.write(SECRET)
    assert study.telegram.sent[-1].text == TEXTS["unknown_message"]
    assert study.reports_file() == []


@pytest.mark.asyncio
async def test_a_report_in_the_middle_of_the_subscription(make_study):
    surveys = {"start": [survey_entry("start", "start")],
               "daily": [survey_entry("daily", schedule={"surveyDays": [1], "delayMinutesAfterWakeup": 5})]}
    study = make_study(surveys=surveys, useParticipantNumbers=False)
    await study.write("/subscribe")
    question = study.telegram.sent[-1].text
    await study.write("/help")   # the subscription goes on
    await study.report("What is a wake-up time?")

    assert "Participant: not subscribed" in study.texts_for(GROUP)[0]
    assert study.texts_for(PERSON)[-2:] == [TEXTS["problem_thanks"], question]
    await study.write("7:30")
    assert study.db_handler.get_participant_overview()[0]["wakeup_time"] == "07:30"


@pytest.mark.asyncio
async def test_errors_do_not_reveal_the_message(make_study, monkeypatch, caplog):
    study = make_study()
    await study.press(REPORT_BUTTON)
    monkeypatch.setattr(study.db_handler, "add_problem_report", Mock(side_effect=ValueError(SECRET)))
    await study.write(SECRET)
    assert "could not be processed: ValueError" in caplog.text
    assert SECRET not in caplog.text


@pytest.mark.asyncio
async def test_without_the_setting_nothing_changes(tmp_path, config_dict, monkeypatch):
    study = Study(tmp_path, config_dict, monkeypatch)
    bot.init_handlers(Mock())
    assert bot.problem_reports is None
    update = study.update(PERSON, "/help")
    await bot.send_help(update, study.context())
    assert study.telegram.sent[-1].markup is None
    assert PROBLEM_REPORTS_FILE not in AnalysisExporter(study.db_handler, study.config_handler.config).contents()


# -- old buttons ----------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("end", ["description", "command", "another question", "time"])
async def test_cancel_disappears_when_the_question_is_over(make_study, end):
    study = make_study()
    await study.press(REPORT_BUTTON)
    message_id = study.reports.waiting[PERSON].message_id
    await study.reports.catch_up(study.telegram)
    assert study.questions_without_button() == []   # still open

    if end == "description":
        await study.write(SECRET)
    elif end == "command":
        await study.write("/help")
    elif end == "another question":
        await study.press(REPORT_BUTTON)
        assert study.reports.is_waiting(PERSON)
    else:
        question = study.reports.waiting[PERSON]
        study.reports.waiting[PERSON] = Question(message_id, question.asked_at - problem_reports.WAITING_TIME)
        await study.reports.catch_up(study.telegram)

    await study.reports.catch_up(study.telegram)
    assert study.questions_without_button() == [message_id]


@pytest.mark.asyncio
async def test_the_button_of_a_cancelled_question_is_not_removed_again(make_study):
    study = make_study()
    await study.press(REPORT_BUTTON)
    await study.press(CANCEL_BUTTON, message_id=study.reports.waiting[PERSON].message_id)
    study.telegram.delete_message.assert_awaited_once()
    assert study.questions_without_button() == []


@pytest.mark.asyncio
@pytest.mark.parametrize("error, attempts", [(TimedOut(), 2), (BadRequest("Message to edit not found"), 1)])
async def test_a_button_is_removed_later_after_an_interruption(make_study, error, attempts):
    study = make_study()
    study.telegram.edit_message_reply_markup.side_effect = [error, None]
    await study.report()
    assert study.texts_for(PERSON)[-1] == TEXTS["problem_thanks"]
    for _ in range(3):
        await study.reports.catch_up(study.telegram)
    assert study.telegram.edit_message_reply_markup.await_count == attempts


# -- interruptions ----------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_tap_counts_when_telegram_does_not_accept_the_confirmation_any_more(make_study, caplog):
    study = make_study()
    study.telegram.answer_callback_query.side_effect = BadRequest("Query is too old and response timeout expired")
    await study.report()
    assert study.texts_for(PERSON) == [TEXTS["problem_ask"], TEXTS["problem_thanks"]]
    await study.press(REPORT_BUTTON)
    await study.press(CANCEL_BUTTON)
    study.telegram.delete_message.assert_awaited_once()
    assert "could not be processed" not in caplog.text


@pytest.mark.asyncio
async def test_a_confirmation_that_did_not_arrive_is_sent_later_and_does_not_hold_up_the_report(make_study, caplog):
    study = make_study()
    connect = study.fail(PERSON, TimedOut(), TEXTS["problem_thanks"])
    await study.report()
    assert len(study.texts_for(GROUP)) == 1
    assert "The confirmation of problem report no. 1 could not be sent" in caplog.text

    connect()
    await study.reports.catch_up(study.telegram)
    await study.reports.catch_up(study.telegram)
    assert study.texts_for(PERSON).count(TEXTS["problem_thanks"]) == 1
    assert len(study.texts_for(GROUP)) == 1


@pytest.mark.asyncio
async def test_a_person_who_blocked_the_bot_is_not_thanked_again(make_study):
    study = make_study()
    connect = study.fail(PERSON, Forbidden("bot was blocked by the user"), TEXTS["problem_thanks"])
    await study.report()
    connect()
    await study.reports.catch_up(study.telegram)
    assert TEXTS["problem_thanks"] not in study.texts_for(PERSON)
    assert len(study.texts_for(GROUP)) == 1


@pytest.mark.asyncio
async def test_an_interruption_is_not_mistaken_for_a_wrong_group(make_study, caplog):
    study = make_study()
    study.telegram.get_chat.side_effect = [TimedOut(), None]
    await study.reports.check_group(study.telegram)
    connect = study.fail(GROUP, TimedOut())
    await study.report()
    connect()
    await study.reports.catch_up(study.telegram)
    assert len(study.texts_for(GROUP)) == 1
    assert study.telegram.get_chat.await_count == 2
    assert "cannot write to the group" not in caplog.text


@pytest.mark.asyncio
async def test_a_wrong_group_is_reported_when_the_connection_is_back(make_study, caplog):
    study = make_study()
    study.telegram.get_chat.side_effect = [TimedOut(), BadRequest("Chat not found")]
    await study.reports.check_group(study.telegram)
    assert "cannot write to the group" not in caplog.text
    for _ in range(2):
        await study.reports.catch_up(study.telegram)
    assert caplog.text.count("cannot write to the group") == 1


# -- commands in groups -----------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("command", [
    "/subscribe", "/subscribe@survey_bot", "/unsubscribe", "/start", "/help", "/survey"])
@pytest.mark.parametrize("language", ["en", "de"])
async def test_commands_do_not_work_in_a_group(make_study, command, language):
    study = make_study(language=language)
    [answer] = await study.write_in_group(command)
    assert answer == GROUP_COMMAND_ANSWERS[language].format("survey_bot")
    assert answer.endswith("https://t.me/survey_bot")
    assert study.telegram.sent == [] and study.db_handler.get_participant_overview() == []


@pytest.mark.asyncio
@pytest.mark.parametrize("text", ["Hello", "/subscribe@another_bot", "/weather"])
async def test_other_messages_in_a_group_get_no_answer(make_study, text):
    study = make_study()
    assert await study.write_in_group(text) == []
    assert study.telegram.sent == []


@pytest.mark.asyncio
async def test_a_group_that_subscribed_with_an_older_version_can_unsubscribe(make_study):
    study = make_study()
    study.schedule_util.add_new_subscriber(GROUP, 0, bot.send_notification_broadcast)
    assert await study.write_in_group("/subscribe") != []
    assert study.db_handler.is_already_subscribed(GROUP)
    assert await study.write_in_group("/unsubscribe") == []
    assert not study.db_handler.is_already_subscribed(GROUP)


# -- files --------------------------------------------------------------------


@pytest.mark.parametrize("text", ["=cmd|' /C calc'!A0", "+49 170", "-1", "@SUM(A1)", "\t=1", "\r=1"])
def test_excel_does_not_execute_what_somebody_wrote(text):
    assert without_formula(text) == "'" + text


@pytest.mark.parametrize("text", ["", "Hello", "1=1", "'quoted'", "Der Link geht nicht\n=("])
def test_other_texts_are_not_changed(text):
    assert without_formula(text) == text


@pytest.mark.asyncio
async def test_the_file_contains_line_breaks_and_no_telegram_id(make_study):
    study = make_study()
    await study.write("/subscribe")
    await study.report("First line;\nsecond \"line\"")
    files = AnalysisExporter(study.db_handler, study.config_handler.config).contents()
    [row] = read(files[PROBLEM_REPORTS_FILE])
    assert row["description"] == "First line;\nsecond \"line\""
    assert row["participant"] == study.number(PERSON)
    assert str(PERSON) not in files[PROBLEM_REPORTS_FILE].decode("utf-8-sig")
    codebook = {row["column"] for row in read(files[CODEBOOK_FILE]) if row["file"] == PROBLEM_REPORTS_FILE}
    assert codebook == set(row)


@pytest.mark.asyncio
async def test_reports_stay_in_the_files_when_the_setting_is_removed(make_study):
    study = make_study()
    await study.report()
    study.config_handler.config.problemReports = None
    assert len(study.reports_file()) == 1


# -- group ID and check at the start --------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("chat_type, status, logged", [
    (Chat.SUPERGROUP, "member", True), (Chat.GROUP, "administrator", True), (Chat.GROUP, "left", False),
    (Chat.PRIVATE, "member", False),
])
async def test_the_log_shows_the_id_of_a_new_group(make_study, caplog, chat_type, status, logged):
    caplog.set_level(logging.INFO)
    study = make_study(True)
    update = SimpleNamespace(
        effective_chat=Chat(GROUP, chat_type, title="Study team"),
        my_chat_member=SimpleNamespace(new_chat_member=SimpleNamespace(status=status)))
    await study.reports.log_group_id(update, study.context())
    assert (f"'Study team' now. Its ID for 'problemReports.groupId' is {GROUP}" in caplog.text) is logged


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [None, BadRequest("Chat not found"), NetworkError("offline")])
async def test_the_group_is_checked_at_the_start(make_study, caplog, error):
    study = make_study()
    study.telegram.get_chat = AsyncMock(side_effect=error)
    await study.reports.check_group(study.telegram)
    assert ("cannot write to the group" in caplog.text) is isinstance(error, BadRequest)


# -- menu of commands ------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("settings, commands", [
    ({}, ["subscribe", "survey", "help", "unsubscribe"]),
    ({"problemReports": True}, ["subscribe", "survey", "problem", "help", "unsubscribe"]),
    ({"help": {"helpEnabled": False}}, ["subscribe", "survey", "unsubscribe"]),
])
async def test_the_commands_of_the_study_are_registered(tmp_path, config_dict, monkeypatch, settings, commands):
    Study(tmp_path, config_dict, monkeypatch, language="de", **settings)
    telegram = Mock(get_my_commands=AsyncMock(return_value=()), set_my_commands=AsyncMock())
    await bot.register_commands(telegram)
    registered = telegram.set_my_commands.call_args.args[0]
    assert [command.command for command in registered] == commands
    assert registered[0].description == "Zur Studie anmelden"
    assert telegram.set_my_commands.call_args.kwargs["scope"].type == "all_private_chats"


@pytest.mark.asyncio
@pytest.mark.parametrize("own_menu, expected", [
    # the menu from the instructions for v3.0.0
    (["subscribe", "unsubscribe", "help", "survey"], ["subscribe", "unsubscribe", "help", "survey", "problem"]),
    (["start", "weather", "help"], ["start", "help", "subscribe", "survey", "problem", "unsubscribe"]),
])
async def test_a_menu_made_by_hand_is_completed(tmp_path, config_dict, monkeypatch, own_menu, expected):
    Study(tmp_path, config_dict, monkeypatch, problemReports=True)
    telegram = Mock(get_my_commands=AsyncMock(return_value=tuple(BotCommand(name, f"my {name}") for name in own_menu)),
                    set_my_commands=AsyncMock())
    await bot.register_commands(telegram)
    registered = telegram.set_my_commands.call_args.args[0]
    assert [command.command for command in registered] == expected
    for command in registered:
        own = f"my {command.command}"
        assert command.description == (
            own if command.command in own_menu else COMMAND_DESCRIPTIONS["en"][command.command])


@pytest.mark.asyncio
async def test_a_menu_made_by_hand_does_not_show_commands_that_are_switched_off(tmp_path, config_dict, monkeypatch):
    Study(tmp_path, config_dict, monkeypatch, help={"helpEnabled": False})
    commands = bot.menu_commands([BotCommand("help", "my help"), BotCommand("problem", "my problem")])
    assert [command.command for command in commands] == ["subscribe", "survey", "unsubscribe"]


@pytest.mark.asyncio
async def test_a_report_can_start_with_the_command(make_study):
    study = make_study()
    await study.write("/problem")
    assert study.telegram.sent[-1].text == TEXTS["problem_ask"]
    first = study.reports.waiting[PERSON].message_id
    await study.write("/problem")
    assert study.questions_without_button() == [first]
    await study.write(SECRET)
    assert study.texts_for(PERSON)[-1] == TEXTS["problem_thanks"]
    [report] = study.texts_for(GROUP)
    assert SECRET in report

    [answer] = await study.write_in_group("/problem")
    assert answer == GROUP_COMMAND_ANSWERS["en"].format("survey_bot")


@pytest.mark.asyncio
@pytest.mark.parametrize("admins, export_shown", [([PERSON], True), ([PERSON + 1], False), ([], False)])
async def test_help_shows_every_command_the_person_can_use(make_study, admins, export_shown):
    study = make_study(analysisExport={"adminIds": admins} if admins else {})
    await study.write("/help")
    text = study.telegram.sent[-1].text
    assert text.count("\n/problem - Report a technical problem") == 1
    assert ("/export" in text) is export_shown


@pytest.mark.asyncio
async def test_the_bot_starts_without_the_menu_if_telegram_refuses_it(tmp_path, config_dict, monkeypatch, caplog):
    Study(tmp_path, config_dict, monkeypatch)
    await bot.register_commands(Mock(get_my_commands=AsyncMock(side_effect=NetworkError("offline"))))
    assert "Could not register the commands" in caplog.text
