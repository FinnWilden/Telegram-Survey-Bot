"""
The delivery protocol: every link has its own prompt ID, and the database stores what happened to
it. The real bot handlers run against a real config file and database (see Study).
"""
import re
from datetime import datetime, timedelta

import pytest
from telegram.error import Forbidden, NetworkError, RetryAfter

import bot
from conftest import survey_entry
from test_participant_number_flow import END_REMINDER, Study, fixed_schedule
from test_reliable_sending import Outage, planned_retries

URL = "https://survey.example/{name}?r={{participant}}&p={{prompt}}"


def with_prompt(name):
    return {"url": URL.format(name=name)}


@pytest.fixture
def study(tmp_path, config_dict, monkeypatch):
    return Study(tmp_path, config_dict, monkeypatch, survey_settings={
        "start": with_prompt("start"), "daily": with_prompt("daily"), "end": {**with_prompt("end"), **END_REMINDER}})


def prompt_in(url):
    return int(re.search(r"p=(\d+)", url).group(1))


async def request_survey(study, chat_id):
    await bot.send_survey(study.update(chat_id, "/survey"), study.context())


@pytest.mark.asyncio
async def test_every_link_carries_the_id_of_its_prompt(study):
    await study.subscribe(101)
    await study.subscribe(102)
    await study.send_daily()
    await request_survey(study, 101)

    ids = [prompt_in(url) for url in study.telegram.urls_for(101)]
    assert len(set(ids)) == 3
    assert not set(ids) & {prompt_in(url) for url in study.telegram.urls_for(102)}
    start, daily, request = [study.prompts(prompt=prompt_id)[0] for prompt_id in ids]
    assert [row["type"] for row in (start, daily, request)] == ["START", "DAILY", "REQUEST"]
    assert [row["survey"] for row in (start, daily, request)] == ["start", "daily", "daily"]
    for row, url in zip((start, daily, request), study.telegram.urls_for(101)):
        assert (row["state"], row["url"], row["sent_survey"]) == ("sent", url, row["survey"])
        assert datetime.now().astimezone() - datetime.fromisoformat(row["sent_at"]) < timedelta(minutes=1)
    assert daily["date"] == study.daily_date_str


@pytest.mark.asyncio
async def test_a_link_sent_again_after_a_reminder_keeps_its_id(study):
    await study.subscribe(101)
    await study.send_end()
    [((date, name), [prompt_id])] = study.reminders().items()
    first_url = study.telegram.urls_for(101)[-1]
    assert prompt_in(first_url) == prompt_id
    await bot.send_survey_reminder_async([prompt_id], date, name)

    await study.answer_reminder(101, prompt_id)

    assert study.telegram.urls_for(101)[-1] == first_url
    [row] = study.prompts(prompt=prompt_id)
    assert (row["reminder_state"], row["reminder_answer"], row["resent_count"]) == ("sent", "no", 1)
    assert None not in (row["reminder_sent_at"], row["reminder_answered_at"], row["last_resent_at"])


@pytest.mark.asyncio
async def test_yes_is_stored_too(study):
    await study.subscribe(101)
    await study.send_end()
    [[prompt_id]] = study.reminders().values()

    await study.answer_reminder(101, prompt_id, answer=bot.ER_YES)

    [row] = study.prompts(prompt=prompt_id)
    assert (row["reminder_answer"], row["resent_count"]) == ("yes", 0)


@pytest.mark.asyncio
async def test_deleting_a_link_is_stored(tmp_path, config_dict, monkeypatch):
    study = Study(tmp_path, config_dict, monkeypatch, deleteOldLinksBeforeNewLink=True)
    await study.subscribe(101)
    await study.send_daily()

    [start] = study.prompts(101, survey="start")
    [daily] = study.prompts(101, survey="daily")
    assert start["link_deleted_at"] is not None
    assert daily["link_deleted_at"] is None


@pytest.mark.asyncio
async def test_a_link_that_telegram_refuses_is_stored_with_the_error(study):
    await study.subscribe(101)
    study.telegram.send_message.side_effect = Forbidden("bot was blocked by the user")

    await study.send_daily()
    with pytest.raises(Forbidden):
        await request_survey(study, 101)

    for row in study.prompts(101, survey="daily"):
        assert row["state"] == "failed"
        assert row["error"] == "Forbidden: bot was blocked by the user"
        assert row["sent_at"] is None
        assert row["url"]


@pytest.mark.asyncio
async def test_the_token_never_gets_into_the_protocol(study):
    await study.subscribe(101)
    study.config_handler.config.api_token = "123456:SECRET"
    study.telegram.send_message.side_effect = NetworkError("https://api.telegram.org/bot123456:SECRET/sendMessage")

    await study.send_daily()

    [row] = study.prompts(101, survey="daily")
    assert row["error"] == "NetworkError: https://api.telegram.org/bot<token>/sendMessage"


@pytest.mark.asyncio
async def test_unsubscribing_cancels_and_a_new_subscription_gets_new_prompts(study):
    await study.subscribe(101)
    await study.send_daily()
    await bot.unsubscribe(study.update(101, "/unsubscribe"), study.context())

    assert {row["survey"]: row["state"] for row in study.prompts(101)} == {
        "start": "sent", "daily": "sent", "end": "cancelled"}
    study.telegram.clear()
    await study.send_end()
    assert study.telegram.sent == []

    await study.subscribe(101)
    await study.send_daily()
    await study.send_end()

    assert len(study.telegram.urls_for(101)) == 3
    assert [row["subscription"] for row in study.prompts(101)] == [1, 1, 1, 2, 2, 2]
    assert len({row["prompt"] for row in study.prompts(101)}) == 6


# ----------------------------------------------------------------------------
# Start links after a network problem
# ----------------------------------------------------------------------------


@pytest.fixture
def two_start_surveys(tmp_path, config_dict, monkeypatch):
    now = datetime.now()
    return Study(tmp_path, config_dict, monkeypatch, surveys={
        "start": [
            survey_entry("consent", "start", url=URL.format(name="consent")),
            survey_entry("baseline", "start", url=URL.format(name="baseline"), **END_REMINDER),
        ],
        "daily": [survey_entry("daily", url=URL.format(name="daily"),
                               schedule=fixed_schedule((now + timedelta(days=1)).strftime("%Y-%m-%d"), "09:00"))],
    })


@pytest.mark.asyncio
async def test_start_links_are_sent_again_after_a_network_problem(two_start_surveys):
    study = two_start_surveys
    outage = Outage(study)
    outage.errors = {"all": NetworkError("offline")}

    await study.subscribe(101)

    assert outage.attempts == [101]  # the second link must not arrive before the first one
    assert study.db_handler.is_already_subscribed(101)
    [(function, seconds, args)] = planned_retries(study)
    assert (function, args) == (bot.send_start_links, [101])
    assert 25 < seconds <= bot.SEND_RETRY_SECONDS

    outage.errors = {}
    await bot.send_start_links_async(study.db_handler.query_open_start_prompts(101))

    assert [message.text for message in study.telegram.sent] == ["consent message", "baseline message"]
    assert {row["state"] for row in study.prompts(101) if row["type"] == "START"} == {"sent"}
    assert [name for _, name in study.reminders()] == ["baseline"]
    assert len(planned_retries(study)) == 1

    await bot.send_start_links_async(study.db_handler.query_open_start_prompts(101))
    assert len(study.telegram.sent) == 2  # nothing twice


@pytest.mark.asyncio
async def test_start_links_respect_telegrams_rate_limit(two_start_surveys):
    study = two_start_surveys
    outage = Outage(study)
    outage.errors = {101: RetryAfter(100)}

    await study.subscribe(101)

    [(_, seconds, _)] = planned_retries(study)
    assert 95 < seconds <= 101


@pytest.mark.asyncio
async def test_start_links_are_missed_after_the_limit(two_start_surveys, monkeypatch, caplog):
    study = two_start_surveys
    Outage(study).errors = {"all": NetworkError("offline")}
    monkeypatch.setattr(bot, "SEND_RETRY_SECONDS", 3600)  # the next attempt would be too late

    await study.subscribe(101)

    assert planned_retries(study) == []
    assert {row["state"] for row in study.prompts(101) if row["type"] == "START"} == {"missed"}
    assert "The start links planned for" in caplog.text
    assert study.db_handler.is_already_subscribed(101)  # the other surveys are still sent


@pytest.mark.asyncio
async def test_no_start_links_after_unsubscribing_in_the_meantime(two_start_surveys):
    study = two_start_surveys
    outage = Outage(study)
    outage.errors = {"all": NetworkError("offline")}
    await study.subscribe(101)
    outage.errors = {}
    await bot.unsubscribe(study.update(101, "/unsubscribe"), study.context())
    study.telegram.clear()

    await bot.send_start_links_async(study.db_handler.query_open_start_prompts(101))

    assert study.telegram.sent == []


@pytest.mark.asyncio
async def test_interrupted_subscription_keeps_its_place(tmp_path, config_dict, monkeypatch):
    # uniqueConditions with a question: the bot is restarted before the answer, so the person starts again
    urls = [f"https://survey.example/start-{condition}/{{participant}}" for condition in range(2)]
    study = Study(tmp_path, config_dict, monkeypatch, uniqueConditions=True, useTimeZoneCalculation=True,
                  survey_settings={"start": {"url": urls}})

    for _ in range(2):
        assert await study.subscribe(101) == bot.TIMEZONE_STATE

    assert len(study.db_handler.get_used_conditions()) == 1


@pytest.mark.asyncio
async def test_subscribing_again_with_time_zones(tmp_path, config_dict, monkeypatch):
    study = Study(tmp_path, config_dict, monkeypatch, useTimeZoneCalculation=True)
    for hours in (0, 2):
        context = study.context()
        await bot.subscribe(study.update(101), context)
        local_time = (datetime.now() + timedelta(hours=hours)).strftime("%Y.%m.%d-%H:%M")
        await bot.subscribe_timezone(study.update(101, local_time), context)
        assert study.db_handler.is_already_subscribed(101)
        assert abs(study.db_handler.get_time_offset(101) - hours * 3600) <= 60
        await bot.unsubscribe(study.update(101, "/unsubscribe"), context)


@pytest.mark.parametrize("with_id, warned", [
    ((), None), (("daily", "end"), None), (("daily",), "not those of 'end'"), (("start",), None),
])
def test_warning_when_only_some_links_carry_the_prompt_id(
        tmp_path, config_dict, monkeypatch, caplog, with_id, warned):
    Study(tmp_path, config_dict, monkeypatch, survey_settings={name: with_prompt(name) for name in with_id})

    bot.warn_about_missing_prompt_ids()

    assert ("{prompt}" in caplog.text) is (warned is not None)
    assert (warned or "") in caplog.text
