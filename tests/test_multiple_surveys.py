"""
End-to-end tests for several surveys per day, as configured in the 'surveys' section:

- variant A: one survey that is sent several times a day with the same url (with {participant})
- variant B: several surveys a day, each with its own url and message

The real bot handlers run against a real config file and database (see Study); only Telegram
and the scheduler thread are replaced.
"""
import logging
from datetime import datetime, time, timedelta
from unittest.mock import Mock

import pytest

import bot
from conftest import survey_entry
from bot_utils.schedule_util import ScheduleUtil
from test_link_deletion import deleted, sent_link_ids
from test_participant_number_flow import Study, link

MORNING_URL = "https://survey.example/morning?pid={participant}"
EVENING_URL = "https://survey.example/evening?pid={participant}"
MOOD_URL = "https://survey.example/mood?pid={participant}"
START_URL = "https://survey.example/start?pid={participant}"
END_URL = "https://survey.example/end?pid={participant}"


def tomorrow():
    return (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")


def fixed(times, dates=None):
    return {"useDayCalculation": False, "dates": dates or [tomorrow()], "useTimeCalculation": False, "times": times}


def make_study(tmp_path, config_dict, monkeypatch, daily, start=None, end=None, **overrides):
    surveys = {
        "start": start or [survey_entry("start", "start", url=START_URL, message="Welcome")],
        "daily": daily,
        "end": end or [survey_entry("end", "end", url=END_URL, message="Last one",
                                    schedule=fixed(["20:00"], [(datetime.now() + timedelta(days=3)).strftime("%Y-%m-%d")]))],
    }
    return Study(tmp_path, config_dict, monkeypatch, surveys=surveys, **overrides)


def date_str(time_str):
    return f"{tomorrow()}-{time_str}"


def sent(study, chat_id):
    """(text, url) of every message with a link, in sending order."""
    return [(message.text, message.url) for message in study.telegram.sent if message.chat_id == chat_id and message.url]


# ----------------------------------------------------------------------------
# Variant A: the same url several times a day
# ----------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_one_survey_with_several_times_sends_the_same_url_each_time(tmp_path, config_dict, monkeypatch):
    study = make_study(tmp_path, config_dict, monkeypatch, daily=[
        survey_entry("ema", url=MORNING_URL, message="How are you?", schedule=fixed(["09:00", "13:00", "18:00"])),
    ])
    await study.subscribe(101)
    number = study.number(101)

    for time_str in ("09:00", "13:00", "18:00"):
        await study.send("ema", date_str(time_str))

    assert sent(study, 101)[1:] == [("How are you?", link(MORNING_URL, number))] * 3


def test_surveys_per_day_after_the_wakeup_time_are_scheduled_for_each_participant(tmp_path, config_dict, monkeypatch):
    study = make_study(tmp_path, config_dict, monkeypatch, daily=[
        survey_entry("ema", url=MORNING_URL, schedule={
            "useDayCalculation": True, "surveyDays": [1], "useTimeCalculation": True,
            "delayMinutesAfterWakeup": 30, "surveysPerDay": 3, "delayMinutesBetweenSurveys": 240,
        }),
    ])

    study.schedule_util.add_new_subscriber(101, 0, bot.send_notification_broadcast, time(7, 0))

    day = datetime.strptime(tomorrow(), "%Y-%m-%d")
    assert sorted(date for date, name in study.db_handler.query_survey_dates() if name == "ema") == [
        day.replace(hour=7, minute=30), day.replace(hour=11, minute=30), day.replace(hour=15, minute=30),
    ]


# ----------------------------------------------------------------------------
# Variant B: different surveys a day
# ----------------------------------------------------------------------------


@pytest.fixture
def two_surveys_a_day(tmp_path, config_dict, monkeypatch):
    return make_study(tmp_path, config_dict, monkeypatch, daily=[
        survey_entry("morning", url=MORNING_URL, message="Good morning", schedule=fixed(["09:00"]),
                     linkDeletion={"deleteAtNewLink": True}),
        survey_entry("evening", url=EVENING_URL, message="Good evening", schedule=fixed(["20:00"]),
                     surveyCommand=True),
    ])


@pytest.mark.asyncio
async def test_each_survey_sends_its_own_url_and_message(two_surveys_a_day):
    study = two_surveys_a_day
    await study.subscribe(101)
    number = study.number(101)

    await study.send("morning", date_str("09:00"))
    await study.send("evening", date_str("20:00"))

    assert sent(study, 101) == [
        ("Welcome", link(START_URL, number)),
        ("Good morning", link(MORNING_URL, number)),
        ("Good evening", link(EVENING_URL, number)),
    ]


def test_subscription_schedules_every_survey(two_surveys_a_day):
    study = two_surveys_a_day
    study.schedule_util.add_new_subscriber(101, 0, bot.send_notification_broadcast)

    day = datetime.strptime(tomorrow(), "%Y-%m-%d")
    assert sorted(study.db_handler.query_survey_dates()) == sorted([
        (day.replace(hour=9), "morning"),
        (day.replace(hour=20), "evening"),
        ((day + timedelta(days=2)).replace(hour=20), "end"),
    ])


@pytest.mark.asyncio
async def test_survey_command_sends_the_survey_marked_for_it(two_surveys_a_day):
    study = two_surveys_a_day
    await study.subscribe(101)
    study.telegram.clear()

    await bot.send_survey(study.update(101, "/survey"), study.context())

    assert sent(study, 101) == [("Survey reply", link(EVENING_URL, study.number(101)))]


@pytest.mark.asyncio
async def test_two_surveys_at_the_same_time_are_both_sent(tmp_path, config_dict, monkeypatch):
    study = make_study(tmp_path, config_dict, monkeypatch, daily=[
        survey_entry("morning", url=MORNING_URL, message="Good morning", schedule=fixed(["09:00"])),
        survey_entry("mood", url=MOOD_URL, message="Mood", schedule=fixed(["09:00"])),
    ])
    await study.subscribe(101)

    await study.send("morning", date_str("09:00"))
    await study.send("mood", date_str("09:00"))

    assert [text for text, _ in sent(study, 101)] == ["Welcome", "Good morning", "Mood"]


@pytest.mark.asyncio
async def test_delete_at_new_link_only_replaces_links_of_the_same_survey(tmp_path, config_dict, monkeypatch):
    dates = [tomorrow(), (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%d")]
    study = make_study(tmp_path, config_dict, monkeypatch, daily=[
        survey_entry("morning", url=MORNING_URL, schedule=fixed(["09:00"], dates), linkDeletion={"deleteAtNewLink": True}),
        survey_entry("evening", url=EVENING_URL, schedule=fixed(["20:00"], dates)),
    ])
    await study.subscribe(101)

    await study.send("morning", f"{dates[0]}-09:00")
    first_morning = sent_link_ids(study, 101)[-1]
    await study.send("evening", f"{dates[0]}-20:00")
    assert deleted(study) == []  # the evening link does not replace the morning link

    await study.send("morning", f"{dates[1]}-09:00")
    assert deleted(study) == [(101, first_morning)]


# ----------------------------------------------------------------------------
# Reminders of every survey type
# ----------------------------------------------------------------------------


REMINDER = {"enabled": True, "delayHours": 2, "message": "Did you fill it in?"}


@pytest.mark.asyncio
async def test_reminder_of_a_daily_survey_sends_that_survey_again(tmp_path, config_dict, monkeypatch):
    study = make_study(tmp_path, config_dict, monkeypatch, daily=[
        survey_entry("morning", url=MORNING_URL, message="Good morning", schedule=fixed(["09:00"]), reminder=REMINDER),
        survey_entry("evening", url=EVENING_URL, message="Good evening", schedule=fixed(["20:00"])),
    ])
    await study.subscribe(101)
    await study.send("morning", date_str("09:00"))
    await study.send("evening", date_str("20:00"))

    [((reminder_date, survey_name), prompt_ids)] = study.reminders().items()
    assert survey_name == "morning"
    study.telegram.clear()

    await bot.send_survey_reminder_async(prompt_ids, reminder_date, survey_name)
    [question] = study.telegram.sent
    assert question.text == "Did you fill it in?"

    study.telegram.clear()
    await study.answer_reminder(101, prompt_ids[0])
    assert sent(study, 101) == [("Good morning", link(MORNING_URL, study.number(101)))]


@pytest.mark.asyncio
async def test_reminder_of_a_start_survey_is_planned_at_subscription(tmp_path, config_dict, monkeypatch):
    study = make_study(tmp_path, config_dict, monkeypatch, start=[
        survey_entry("consent", "start", url=START_URL, message="Consent"),
        survey_entry("baseline", "start", url=MOOD_URL, message="Baseline", reminder=REMINDER),
    ], daily=[survey_entry("morning", url=MORNING_URL, schedule=fixed(["09:00"]))])

    await study.subscribe(101)

    assert [text for text, _ in sent(study, 101)] == ["Consent", "Baseline"]
    [((reminder_date, survey_name), prompt_ids)] = study.reminders().items()
    assert survey_name == "baseline"
    assert timedelta(hours=1, minutes=58) < (
        datetime.strptime(reminder_date, "%Y-%m-%d-%H:%M") - datetime.now()) <= timedelta(hours=2)

    study.telegram.clear()
    await study.answer_reminder(101, prompt_ids[0])
    assert sent(study, 101) == [("Baseline", link(MOOD_URL, study.number(101)))]


@pytest.mark.asyncio
async def test_reminders_of_two_surveys_at_the_same_time_stay_apart(tmp_path, config_dict, monkeypatch):
    study = make_study(tmp_path, config_dict, monkeypatch, daily=[
        survey_entry("morning", url=MORNING_URL, schedule=fixed(["09:00"]), reminder=REMINDER),
        survey_entry("mood", url=MOOD_URL, schedule=fixed(["09:00"]), reminder=REMINDER),
    ])
    await study.subscribe(101)
    await study.send("morning", date_str("09:00"))
    await study.send("mood", date_str("09:00"))

    assert sorted(name for _, name in study.reminders()) == ["mood", "morning"]


# ----------------------------------------------------------------------------
# Config changes while participants are running
# ----------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_job_of_a_survey_that_was_removed_from_the_config_sends_nothing(two_surveys_a_day, caplog):
    study = two_surveys_a_day
    await study.subscribe(101)
    study.telegram.clear()
    caplog.set_level(logging.WARNING)

    await study.send("lunch", date_str("12:00"))

    assert study.telegram.sent == []
    assert "lunch" in caplog.text


@pytest.mark.asyncio
async def test_restart_reschedules_every_survey_under_its_name(two_surveys_a_day, monkeypatch):
    from bot_utils.emergency_start import EmergencyStart

    study = two_surveys_a_day
    study.schedule_util.add_new_subscriber(101, 0, bot.send_notification_broadcast)
    restarted_scheduler = Mock()
    restarted_scheduler.get_job.return_value = None
    schedule_util = ScheduleUtil(restarted_scheduler, study.config_handler.config, study.db_handler)
    monkeypatch.setattr("builtins.input", lambda prompt="": "y")

    EmergencyStart(schedule_util, study.db_handler, bot.send_notification_broadcast, bot.send_survey_reminder,
                   bot.send_start_links)

    job_ids = sorted(call.kwargs["id"] for call in restarted_scheduler.add_job.call_args_list)
    assert job_ids == sorted([f"{date_str('09:00')} morning", f"{date_str('20:00')} evening",
                              f"{(datetime.now() + timedelta(days=3)).strftime('%Y-%m-%d')}-20:00 end"])
