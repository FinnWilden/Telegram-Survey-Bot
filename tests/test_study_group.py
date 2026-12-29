"""
The bot tells the Telegram group of the study team how the study is going: the setting 'studyGroup'.
"""
import logging
from datetime import datetime, time, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from telegram import Chat, Message
from telegram.error import BadRequest, ChatMigrated, Forbidden, NetworkError

import bot
from bot_utils import study_group
from bot_utils.bot_enums import DeliveryState
from bot_utils.config import Config, find_unknown_settings
from bot_utils.config_validator import ConfigValidationException
from bot_utils.connection import ConnectionWatch
from bot_utils.operator_texts import STUDY_GROUP_TEXTS
from bot_utils.problem_reports import ProblemReportSettings
from bot_utils.study_group import (
    ERRORS,
    KEEP_BUTTON,
    SUMMARY,
    TOLD_TO_GROUP,
    UNSUBSCRIBE_BUTTON,
    StudyGroupSettings,
)
from test_participant_number_flow import END_REMINDER
from test_problem_reports import GROUP, PERSON, ProblemStudy

ONLY_ERRORS = {"groupId": GROUP, "subscriptions": False, "surveys": False, "changes": False, "startAndStop": False}
NO_START = {"groupId": GROUP, "startAndStop": False}
CAN_UNSUBSCRIBE = {**NO_START, "unsubscribeParticipants": True}


# -- config -------------------------------------------------------------------


@pytest.mark.parametrize("value, expected", [
    (None, None), (False, None), ({"groupId": GROUP}, StudyGroupSettings(GROUP)),
    ({"groupId": GROUP, "statusMinutes": 15, "surveys": False}, StudyGroupSettings(GROUP, 15, surveys=False)),
])
def test_the_setting(config_dict, value, expected):
    assert Config(**config_dict(studyGroup=value)).studyGroup == expected


@pytest.mark.parametrize("value, code", [
    ("yes", "E226"), ({"groupId": 12345}, "E227"), ({"groupId": GROUP, "statusMinutes": 0}, "E228"),
    ({"groupId": GROUP, "errors": "no"}, "E204"), (True, "E408"), ({"statusMinutes": 5}, "E408"),
])
def test_wrong_settings(config_dict, value, code):
    with pytest.raises(ConfigValidationException) as error:
        Config(**config_dict(studyGroup=value))
    assert [problem.code for problem in error.value.message_list] == [code]


def test_one_group_is_enough_for_both_settings(config_dict):
    config = Config(**config_dict(studyGroup=True, problemReports={"groupId": GROUP}))
    assert config.studyGroup.groupId == GROUP
    config = Config(**config_dict(studyGroup={"groupId": GROUP}, problemReports={"allowScreenshots": True}))
    assert config.problemReports == ProblemReportSettings(GROUP, True)
    config = Config(**config_dict(studyGroup={"groupId": GROUP}, problemReports=True))
    assert config.problemReports.groupId == GROUP
    config = Config(**config_dict(studyGroup={"groupId": GROUP}, problemReports={"groupId": -5}))
    assert (config.problemReports.groupId, config.studyGroup.groupId) == (-5, GROUP)


def test_typos_are_found():
    assert find_unknown_settings({"studyGroup": {"statusMinute": 5}}) == {
        "studyGroup.statusMinute": "studyGroup.statusMinutes"}


def test_texts_exist_in_both_languages_with_the_same_placeholders():
    assert set(STUDY_GROUP_TEXTS["en"]) == set(STUDY_GROUP_TEXTS["de"])
    for name, text in STUDY_GROUP_TEXTS["en"].items():
        assert text.count("{}") == STUDY_GROUP_TEXTS["de"][name].count("{}"), name


# -- the running bot ----------------------------------------------------------


class GroupStudy(ProblemStudy):
    def __init__(self, tmp_path, config_dict, monkeypatch, settings=None, reports=None, **overrides):
        super().__init__(tmp_path, config_dict, monkeypatch, reports, studyGroup=settings or NO_START, **overrides)
        self.group = bot.study_group
        self.telegram.set_my_commands = AsyncMock()

    async def start(self, hours_ago=1):
        """The bot was started some time ago and has reported everything until then."""
        await self.group.start(self.telegram, "log_1.log")
        for kind in (SUMMARY, ERRORS):
            self.db_handler.set_status_time(kind, datetime.now() - timedelta(hours=hours_ago))

    async def catch_up(self, seconds=70):
        """What the group gets when it is looked at again after some time."""
        self.shift(seconds)
        before = len(self.messages())
        await self.group.catch_up(self.telegram)
        return self.messages()[before:]

    def shift(self, seconds):
        """Everything in the database happened this much earlier."""
        columns = (("prompts", ("sent_at", "state_at", "reminder_sent_at", "reminder_state_at")),
                   ("subscriptions", ("subscribed_at", "unsubscribed_at")), ("participant_changes", ("changed_at",)),
                   ("status_updates", ("reported_until",)))
        with self.db_handler.create_connection() as connection:
            for table, names in columns:
                for name in names:
                    for row in connection.execute(f"SELECT rowid AS row, {name} FROM {table} WHERE {name} IS NOT NULL").fetchall():
                        moved = datetime.fromisoformat(row[name]) - timedelta(seconds=seconds)
                        connection.execute(f"UPDATE {table} SET {name}=? WHERE rowid=?", (
                            moved.isoformat(timespec="seconds"), row["row"]))
            connection.commit()

    async def ask(self, text):
        """
        A command in the group.

        :return: the answer and the ID of this message
        """
        answers = AsyncMock(return_value=SimpleNamespace(message_id=next(self.message_ids)))
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(Message, "reply_text", answers)
            await self.write(text, chat_id=GROUP, chat_type=Chat.SUPERGROUP)
        [call] = answers.await_args_list
        return call.args[0], answers.return_value.message_id

    async def tap(self, button, question):
        """
        :return: what the question was replaced by, or None
        """
        self.telegram.edit_message_text = AsyncMock()
        await self.press(button, chat_id=GROUP, message_id=question)
        call = self.telegram.edit_message_text.await_args
        return None if call is None else call.kwargs["text"]

    def messages(self):
        return [message.text for message in self.telegram.sent if message.chat_id == GROUP]


@pytest.fixture
def make_study(tmp_path, config_dict, monkeypatch):
    def make(settings=None, reports=None, **overrides):
        return GroupStudy(tmp_path, config_dict, monkeypatch, settings, reports, **overrides)
    return make


@pytest.mark.asyncio
async def test_a_summary_says_what_happened_without_telegram_ids(make_study):
    study = make_study()
    await study.start()
    for person in (11111111, 22222222, 33333333):
        await study.subscribe(person)
    await study.send_daily()
    study.db_handler.unsubscribe(33333333)

    [summary] = await study.catch_up()
    title, *lines = summary.split("\n")
    assert title.startswith("Status at ") and "(since " in title
    assert lines == ["Subscribed: 3 people, 2 active now", "Unsubscribed: 1 person", "'start' sent to 3 people, no errors",
                     "'daily' sent to 3 people, no errors"]
    assert "11111111" not in summary and study.number(11111111) not in summary
    assert study.telegram.send_message.await_args.kwargs["disable_notification"] is True

    # nothing happened since then
    assert await study.catch_up(seconds=3 * 3600) == []


@pytest.mark.asyncio
async def test_two_summaries_are_at_least_so_long_apart(make_study):
    study = make_study({**NO_START, "statusMinutes": 30})
    await study.start()
    await study.subscribe(PERSON)
    assert len(await study.catch_up()) == 1
    await study.send_daily()
    assert await study.catch_up(seconds=20 * 60) == []
    [summary] = await study.catch_up(seconds=11 * 60)
    assert summary.endswith("\n'daily' sent to 1 person, no errors")


@pytest.mark.asyncio
async def test_a_summary_waits_until_a_survey_is_sent_to_everyone(make_study):
    study = make_study()
    await study.start()
    await study.subscribe(PERSON)
    assert await study.catch_up(seconds=30) == []   # the last link was sent half a minute ago
    assert len(await study.catch_up(seconds=40)) == 1

    # but not for ever
    study.db_handler.set_status_time(SUMMARY, datetime.now() - timedelta(hours=1))
    await study.send_daily()
    assert await study.catch_up(seconds=10) == []
    study.group._waiting_since -= timedelta(minutes=5)
    assert len(await study.catch_up(seconds=10)) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("off, missing", [
    ("subscriptions", ["Subscribed: 1 person, 1 active now"]),
    ("surveys", ["'start' sent to 1 person, no errors", "Reminder of 'end' sent to 1 person", "'end' sent to 1 person, no errors"]),
    ("changes", ["Wake-up time changed: 1 person", "Time zone changed: 1 person"]),
])
async def test_the_parts_of_the_summary_can_be_switched_off(make_study, off, missing):
    everything = {"Subscribed: 1 person, 1 active now", "'start' sent to 1 person, no errors", "'end' sent to 1 person, no errors",
                  "Reminder of 'end' sent to 1 person", "Wake-up time changed: 1 person", "Time zone changed: 1 person"}
    study = make_study({**NO_START, off: False}, survey_settings={"end": END_REMINDER})
    await study.start()
    await study.subscribe(PERSON)
    await study.send_end()
    [(date, _)] = study.reminders()
    await bot.send_survey_reminder_async([row["prompt"] for row in study.prompts(survey="end")], date, "end")
    for minute in range(2):   # the same person twice
        study.db_handler.change_wakeup_time(PERSON, time(7), time(8, minute), [])
    study.db_handler.change_time_offset(PERSON, 0, 3600, [])
    [summary] = await study.catch_up()
    assert set(summary.split("\n")[1:]) == everything - set(missing)


@pytest.mark.asyncio
async def test_without_any_part_there_is_no_summary(make_study):
    study = make_study(ONLY_ERRORS)
    await study.start()
    await study.subscribe(PERSON)
    assert await study.catch_up() == []


@pytest.mark.asyncio
async def test_a_link_that_does_not_arrive_is_reported_at_once_and_only_once_per_person(make_study, caplog):
    study = make_study(ONLY_ERRORS)
    await study.start()
    for person in (PERSON, 22222222):
        await study.subscribe(person)
    works_again = study.fail(PERSON, Forbidden("bot was blocked by the user"))
    await study.send_daily()
    [message] = await study.catch_up(seconds=10)
    assert message.startswith("⚠️ Not delivered\n\n'daily', planned for ")
    assert f", to 1 person: {study.number(PERSON)}\nReason: the person blocked the bot" in message
    assert str(PERSON) not in message

    await study.send_end()   # they are still blocking the bot
    assert await study.catch_up(seconds=10) == []
    works_again()
    assert "does not fit" not in caplog.text and study.group.log_errors.count == 0


@pytest.mark.asyncio
async def test_the_summary_counts_what_did_not_arrive(make_study):
    study = make_study({**NO_START, "errors": False, "subscriptions": False})
    await study.start()
    for person in (PERSON, 22222222):
        await study.subscribe(person)
    study.fail(PERSON, BadRequest("Chat not found"))
    await study.send_daily()
    study.db_handler.set_prompt_state([row["prompt"] for row in study.prompts(survey="end")], DeliveryState.MISSED)
    [summary] = await study.catch_up()
    assert summary.split("\n")[1:] == [
        "'start' sent to 2 people, no errors", "'daily' sent to 1 person, 1 not delivered", "'end': 2 not delivered"]


@pytest.mark.asyncio
async def test_missed_links_and_reminders_are_reported_with_the_numbers(make_study):
    study = make_study(ONLY_ERRORS, survey_settings={"end": END_REMINDER})
    await study.start()
    people = range(1000001, 1000026)
    for person in people:
        await study.subscribe(person)
    await study.send_end()
    study.db_handler.set_prompt_state([row["prompt"] for row in study.prompts(survey="daily")], DeliveryState.MISSED)
    study.db_handler.set_reminder_state([study.prompts(survey="end")[0]["prompt"]], DeliveryState.MISSED)
    [message] = await study.catch_up(seconds=10)
    assert "'daily', planned for " in message and "to 25 people: " in message and "and 5 more" in message
    assert "Reminder of 'end', planned for " in message and "to 1 person: " in message
    assert message.count("Reason: it could not be sent within 15 minutes") == 2


@pytest.mark.asyncio
async def test_a_telegram_id_in_an_error_is_replaced_by_the_number(make_study):
    study = make_study(ONLY_ERRORS)
    await study.start()
    await study.subscribe(PERSON)
    study.fail(PERSON, BadRequest(f"Chat {PERSON} is strange"))
    await study.send_daily()
    [message] = await study.catch_up(seconds=10)
    assert str(PERSON) not in message
    assert f"Chat {study.number(PERSON)} is strange" in message


@pytest.mark.asyncio
async def test_other_errors_in_the_log_are_only_counted(make_study, monkeypatch):
    study = make_study(ONLY_ERRORS)
    await study.start()
    for number in range(2):
        logging.error("Update of %s with a secret", PERSON)
    logging.warning("only a warning")
    logging.error("already told", extra=TOLD_TO_GROUP)
    [message] = await study.catch_up(seconds=0)
    assert "2 errors since" in message and "log_1.log" in message
    assert "secret" not in message and str(PERSON) not in message

    logging.error("again")   # not another message right away
    assert await study.catch_up(seconds=0) == []
    monkeypatch.setattr(study_group, "LOG_ERRORS_PAUSE", timedelta(0))
    [message] = await study.catch_up(seconds=0)
    assert "1 error since" in message


@pytest.mark.asyncio
async def test_without_a_connection_nothing_gets_lost(make_study, caplog):
    study = make_study({"groupId": GROUP})
    await study.start()
    await study.subscribe(PERSON)
    works_again = study.fail(GROUP, NetworkError("offline"))
    assert await study.catch_up() == []
    works_again()
    started, summary = await study.catch_up()
    assert started.startswith("The bot was started.\n\nStatus at ")
    assert "Subscribed: 1 person" in summary
    assert "cannot write to the group" not in caplog.text


@pytest.mark.asyncio
async def test_a_wrong_group_is_logged_once(make_study, caplog):
    study = make_study({"groupId": GROUP})
    await study.start()
    study.fail(GROUP, BadRequest("Chat not found"))
    for _ in range(3):
        await study.catch_up()
    assert caplog.text.count("cannot write to the group") == 1
    assert study.group.log_errors.count == 0


@pytest.mark.asyncio
async def test_the_group_got_a_new_id(make_study, caplog):
    study = make_study({"groupId": GROUP})
    await study.start()
    study.fail(GROUP, ChatMigrated(-42))
    await study.group.catch_up(study.telegram)
    assert [message.chat_id for message in study.telegram.sent] == [-42]
    assert f"{GROUP} of 'studyGroup' has the new ID -42" in caplog.text


@pytest.mark.asyncio
async def test_after_a_restart_the_summary_continues(make_study):
    study = make_study()
    await study.start()
    await study.subscribe(PERSON)
    bot.init_handlers(study.app)   # a new object, like after a restart
    study.group = bot.study_group
    await study.group.start(study.telegram)
    [summary] = await study.catch_up()
    assert "Subscribed: 1 person" in summary


@pytest.mark.asyncio
async def test_what_happened_before_the_setting_is_not_reported(make_study):
    study = make_study()
    await study.subscribe(PERSON)
    study.shift(3600)
    await study.group.start(study.telegram)
    study.db_handler.set_status_time(SUMMARY, study.db_handler.get_status_time(SUMMARY))
    assert await study.catch_up(seconds=3600) == []


@pytest.mark.asyncio
async def test_start_and_stop(make_study):
    study = make_study({"groupId": GROUP})
    await study.group.start(study.telegram)
    [started] = await study.catch_up(seconds=0)
    assert started.startswith("The bot was started.\n\nStatus at ")
    assert study.telegram.set_my_commands.await_args.kwargs["scope"].chat_id == GROUP
    await bot.post_stop(SimpleNamespace(bot=study.telegram))
    assert study.messages()[-1].startswith("The bot was stopped.")
    assert study.group.log_errors not in logging.getLogger().handlers

    study.fail(GROUP, NetworkError("offline"))
    await bot.post_stop(SimpleNamespace(bot=study.telegram))   # the bot ends anyway


@pytest.mark.asyncio
async def test_start_and_stop_can_be_switched_off(make_study):
    study = make_study()
    await study.group.start(study.telegram)
    await study.group.stop(study.telegram)
    assert await study.catch_up(seconds=0) == []


@pytest.mark.asyncio
@pytest.mark.parametrize("minutes, reported", [(4, False), (18, True)])
async def test_long_interruptions_are_reported_afterwards(make_study, monkeypatch, minutes, reported):
    study = make_study(ONLY_ERRORS)
    await study.start()
    clock = Mock(return_value=datetime(2027, 3, 1, 14, 2))
    watch = ConnectionWatch(15, now=clock, on_return=bot.connection_is_back)
    watch.start()
    watch.failed(NetworkError("offline"))
    clock.return_value += timedelta(minutes=minutes)
    watch.failed(NetworkError("offline"))
    watch.connected()
    messages = await study.catch_up(seconds=0)
    assert [("from 2027-03-01 14:02 to 2027-03-01 14:20" in message) for message in messages] == [True] * reported


@pytest.mark.asyncio
async def test_status_in_the_group(make_study):
    study = make_study()
    await study.start()
    [before] = await study.write_in_group("/status")
    assert "Participants: 0 active, 0 finished, 0 unsubscribed\n\nNo links sent today so far." in before
    await study.subscribe(PERSON)
    [answer] = await study.write_in_group("/status")
    assert "Participants: 1 active, 0 finished, 0 unsubscribed" in answer
    assert "Today so far:\n- 'start' sent to 1 person, no errors" in answer
    assert f"Next survey: 'daily', {study.daily_date} 09:00" in answer

    today = (datetime.now() + timedelta(minutes=1)).strftime("%Y-%m-%d-%H:%M")
    if today.startswith(datetime.now().strftime("%Y-%m-%d")):   # not one minute before midnight
        with study.db_handler.create_connection() as connection:
            connection.execute("UPDATE prompts SET date=? WHERE survey='daily'", (today,))
        [answer] = await study.write_in_group("/status")
        assert f"Still planned for today:\n- 'daily' to 1 person, from {today[-5:]} on" in answer


@pytest.mark.asyncio
async def test_status_is_only_for_the_group_of_the_study_team(make_study):
    study = make_study()
    await study.start()
    await study.write("/status")   # in the private chat: a message the bot does not understand
    assert study.texts_for(PERSON) == [study.config_handler.config.texts.unknown_message]
    await study.write("/status", chat_id=-77, chat_type=Chat.SUPERGROUP)
    assert study.texts_for(-77) == []


@pytest.mark.asyncio
async def test_the_messages_are_german_with_the_german_setting(make_study):
    study = make_study(language="de", texts={})
    await study.start()
    await study.subscribe(PERSON)
    [summary] = await study.catch_up()
    assert summary.split("\n")[1:] == ["Angemeldet: 1 Person, jetzt 1 aktiv", "„start“ an 1 Person verschickt, keine Fehler"]
    [state] = await study.write_in_group("/status")
    assert "Teilnehmende: 1 aktiv, 0 fertig, 0 abgemeldet" in state


@pytest.mark.asyncio
async def test_withheld_links_and_several_links_per_person(make_study):
    study = make_study({**NO_START, "subscriptions": False})
    await study.start()
    await study.subscribe(PERSON)
    study.db_handler.add_requested_prompt(PERSON, "daily", 0)
    prompts = [row["prompt"] for row in study.prompts(survey="daily")]
    for number, prompt in enumerate(prompts):
        study.db_handler.set_prompt_sent(prompt, 100 + number, "daily")
    study.db_handler.set_prompt_state([row["prompt"] for row in study.prompts(survey="end")], DeliveryState.WITHHELD)
    [summary] = await study.catch_up()
    assert summary.split("\n")[1:] == [
        "'start' sent to 1 person, no errors", "'daily': 2 links sent to 1 person, no errors",
        "'end' not sent because of the randomisation: 1 time"]


@pytest.mark.asyncio
@pytest.mark.parametrize("chat_type, status, logged", [
    (Chat.SUPERGROUP, "member", True), (Chat.GROUP, "administrator", True), (Chat.GROUP, "left", False),
    (Chat.PRIVATE, "member", False),
])
async def test_the_log_shows_the_id_of_a_new_group(caplog, chat_type, status, logged):
    caplog.set_level(logging.INFO)
    update = SimpleNamespace(
        effective_chat=Chat(GROUP, chat_type, title="Study team"),
        my_chat_member=SimpleNamespace(new_chat_member=SimpleNamespace(status=status)))
    await study_group.log_group_id(update, None)
    assert (f"'Study team' now. Its ID for 'groupId' in the config is {GROUP}" in caplog.text) is logged


# -- unsubscribing single participants ----------------------------------------


@pytest.mark.asyncio
async def test_the_group_unsubscribes_a_participant(make_study, caplog):
    caplog.set_level(logging.INFO)
    study = make_study(CAN_UNSUBSCRIBE)
    await study.start()
    for person in (PERSON, 22222222):
        await study.subscribe(person)
    number = study.number(PERSON)
    question, message = await study.ask(f"/unsubscribe {number}")
    assert question.startswith(f"Unsubscribe participant {number}?") and str(PERSON) not in question
    assert study.db_handler.is_already_subscribed(PERSON)   # not without the button

    study.telegram.clear()
    result = await study.tap(UNSUBSCRIBE_BUTTON, message)
    assert result.startswith(f"Participant {number} is unsubscribed, and the bot told them.")
    text = study.config_handler.config.texts.unsubscribed_by_team
    assert study.texts_for(PERSON) == [text]
    assert f"The study team unsubscribed participant {number} ({PERSON})" in caplog.text
    assert await study.tap(UNSUBSCRIBE_BUTTON, message) is None   # somebody else taps as well

    await study.send_daily()
    assert (study.texts_for(PERSON), len(study.texts_for(22222222))) == ([text], 1)
    [removed], _, _, _ = [
        [row for row in table if row["chat_id"] == PERSON] for table in study.db_handler.get_analysis_data()]
    assert removed["status"] == "removed"

    # they cannot subscribe again until the group allows it
    await study.write("/subscribe")
    assert study.texts_for(PERSON) == [text, text] and not study.db_handler.is_already_subscribed(PERSON)
    answer, _ = await study.ask(f"/allow {number}")
    assert answer.startswith(f"Participant {number} can subscribe again")
    answer, _ = await study.ask(f"/allow {number}")
    assert "was not unsubscribed by the study team" in answer
    await study.write("/subscribe")
    assert study.db_handler.is_already_subscribed(PERSON) and study.number(PERSON) == number
    [again], _, _, _ = [
        [row for row in table if row["chat_id"] == PERSON] for table in study.db_handler.get_analysis_data()]
    assert again["status"] == "active"


@pytest.mark.asyncio
async def test_cancel_keeps_the_participant(make_study):
    study = make_study(CAN_UNSUBSCRIBE)
    await study.subscribe(PERSON)
    study.telegram.clear()
    _, message = await study.ask(f"/unsubscribe {study.number(PERSON)}")
    assert (await study.tap(KEEP_BUTTON, message)).startswith("Cancelled.")
    assert await study.tap(UNSUBSCRIBE_BUTTON, message) is None
    assert study.db_handler.is_already_subscribed(PERSON) and not study.texts_for(PERSON)


@pytest.mark.asyncio
async def test_who_blocked_the_bot_can_be_unsubscribed(make_study):
    study = make_study(CAN_UNSUBSCRIBE)
    await study.subscribe(PERSON)
    study.fail(PERSON, Forbidden(f"bot was blocked by {PERSON}"))
    _, message = await study.ask(f"/unsubscribe {study.number(PERSON)}")
    result = await study.tap(UNSUBSCRIBE_BUTTON, message)
    assert "but the bot could not tell them (Forbidden: bot was blocked by " in result or "could not tell them (bot was" in result
    assert str(PERSON) not in result
    assert not study.db_handler.is_already_subscribed(PERSON)


@pytest.mark.asyncio
async def test_wrong_numbers_and_people_who_left(make_study):
    study = make_study(CAN_UNSUBSCRIBE)
    assert (await study.ask("/unsubscribe"))[0].endswith("e.g. /unsubscribe 12345")
    assert (await study.ask("/allow"))[0].endswith("e.g. /allow 12345")
    assert (await study.ask("/unsubscribe x1"))[0] == "There is no participant with the number x1."
    await study.subscribe(PERSON)
    number = study.number(PERSON)
    _, message = await study.ask(f"/unsubscribe {number}")
    study.db_handler.unsubscribe(PERSON)   # in the meantime
    assert await study.tap(UNSUBSCRIBE_BUTTON, message) == f"Participant {number} is not subscribed."
    assert (await study.ask(f"/unsubscribe {number}"))[0] == f"Participant {number} is not subscribed."
    assert not study.db_handler.is_blocked(PERSON)


@pytest.mark.asyncio
async def test_a_question_from_before_a_restart(make_study):
    study = make_study(CAN_UNSUBSCRIBE)
    await study.subscribe(PERSON)
    assert await study.tap(UNSUBSCRIBE_BUTTON, 4711) == "This question is too old. Please send the command again."
    assert study.db_handler.is_already_subscribed(PERSON)


@pytest.mark.asyncio
async def test_unsubscribing_participants_is_off_by_default(make_study):
    study = make_study()
    await study.subscribe(PERSON)
    assert [command.command for command in study.group.commands()] == ["status"]
    answer, message = await study.ask(f"/unsubscribe {study.number(PERSON)}")
    assert "private chat" in answer
    assert study.db_handler.is_already_subscribed(PERSON)


@pytest.mark.asyncio
async def test_participants_cannot_unsubscribe_others(make_study):
    study = make_study(CAN_UNSUBSCRIBE)
    for person in (PERSON, 22222222):
        await study.subscribe(person)
    await study.write(f"/unsubscribe {study.number(22222222)}")   # in the private chat: only themselves
    assert not study.db_handler.is_already_subscribed(PERSON)
    assert study.db_handler.is_already_subscribed(22222222)
