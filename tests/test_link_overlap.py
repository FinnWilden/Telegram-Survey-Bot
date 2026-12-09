"""
Tests for survey links that would still be shown when the next link arrives: the warning at
startup and the setting deleteOldLinksBeforeNewLink that deletes all old links first.
"""
import logging
from unittest.mock import Mock
from datetime import datetime, time

import pytest

import bot
from conftest import survey_entry
from bot_utils.config import Config
from bot_utils.link_overlap import find_link_overlaps
from test_link_deletion import deleted, make_study, sent_link_ids

TODAY = datetime(2026, 11, 23)

START = "start survey 'start'"
DAILY = "daily survey 'daily'"
END = "end survey 'end'"

REPLACE_OLD_LINKS = {"deleteSubscriptionSetupMessages": False, "deleteOldLinksBeforeNewLink": True}


def wakeup_schedule(delay, per_day=1, between=None):
    schedule = {
        "useDayCalculation": True,
        "surveyDays": [0],
        "useTimeCalculation": True,
        "delayMinutesAfterWakeup": delay,
        "surveysPerDay": per_day,
    }
    if between is not None:
        schedule["delayMinutesBetweenSurveys"] = between
    return schedule


def fixed_schedule(dates, times):
    return {"useDayCalculation": False, "dates": dates, "useTimeCalculation": False, "times": times}


def make_config(config_dict, start=None, daily=None, end=None, **overrides):
    """
    A test-run schedule like config/test.yml: daily links 3, 5 and 7 min, the end link 10 min
    after the wake-up time. start, daily and end are the 'linkDeletion' settings of the surveys.
    """
    surveys = {
        "start": [survey_entry("start", "start", linkDeletion=start or {})],
        "daily": [survey_entry("daily", schedule=wakeup_schedule(3, per_day=3, between=2), linkDeletion=daily or {})],
        "end": [survey_entry("end", "end", schedule=wakeup_schedule(10), linkDeletion=end or {})],
    }
    return Config(**config_dict(surveys=surveys, **overrides))


def pairs(config):
    return {(overlap.link, overlap.next_link) for overlap in find_link_overlaps(config, TODAY)}


def test_test_run_settings_report_the_start_and_last_daily_link(config_dict):
    config = make_config(
        config_dict,
        start={"deleteTimer": True, "deleteDelayMinutes": 20},
        daily={"deleteAtNewLink": True, "deleteTimer": True, "deleteDelayMinutes": 10},
        end={"deleteTimer": True, "deleteDelayMinutes": 15},
    )

    overlaps = find_link_overlaps(config, TODAY)

    assert {(o.link, o.next_link) for o in overlaps} == {(START, DAILY), (DAILY, END)}
    start = next(o for o in overlaps if o.link == START)
    assert start.describe() == (
        "start survey 'start' -> daily survey 'daily': the link is deleted 20 min after sending, "
        "the next link comes after 3 min"
    )


def test_link_deleted_by_the_next_link_of_its_survey_does_not_overlap(config_dict):
    config = make_config(config_dict, daily={"deleteAtNewLink": True, "deleteTimer": True, "deleteDelayMinutes": 60})
    # daily -> daily is fine, only the last daily link stays until its timer, after the end link came
    assert pairs(config) == {(DAILY, END)}


def test_timers_shorter_than_the_gaps_do_not_overlap(config_dict):
    config = make_config(
        config_dict,
        start={"deleteTimer": True, "deleteDelayMinutes": 3},
        daily={"deleteTimer": True, "deleteDelayMinutes": 2},
        end={"deleteTimer": True, "deleteDelayMinutes": 600},
    )
    assert pairs(config) == set()


def test_links_that_are_never_deleted_are_not_reported(config_dict):
    assert pairs(make_config(config_dict)) == set()


def test_setting_to_delete_old_links_first_removes_every_overlap(config_dict):
    config = make_config(
        config_dict,
        start={"deleteTimer": True, "deleteDelayMinutes": 20},
        daily={"deleteTimer": True, "deleteDelayMinutes": 10},
        linkDeletionSettings=REPLACE_OLD_LINKS,
    )
    assert pairs(config) == set()


def test_fixed_survey_times_are_checked_without_the_start_link(config_dict):
    surveys = {
        "start": [survey_entry("start", "start", linkDeletion={"deleteTimer": True, "deleteDelayMinutes": 600})],
        "daily": [survey_entry("daily", schedule=fixed_schedule(["2026-05-16"], ["09:00", "09:30"]),
                               linkDeletion={"deleteTimer": True, "deleteDelayMinutes": 60})],
        "end": [survey_entry("end", "end", schedule=fixed_schedule(["2026-05-18"], ["18:00"]))],
    }
    overlaps = find_link_overlaps(Config(**config_dict(surveys=surveys)), TODAY)

    assert [(o.link, o.next_link) for o in overlaps] == [(DAILY, DAILY)]
    assert "the next link comes after 30 min" in overlaps[0].describe()


def test_delete_at_new_link_waits_for_the_next_link_of_the_same_survey(config_dict):
    surveys = {
        "start": [survey_entry("start", "start")],
        "daily": [
            survey_entry("morning", schedule=fixed_schedule(["2026-05-16", "2026-05-17"], ["09:00"]),
                         linkDeletion={"deleteAtNewLink": True}),
            survey_entry("evening", schedule=fixed_schedule(["2026-05-16", "2026-05-17"], ["20:00"]),
                         linkDeletion={"deleteAtNewLink": True}),
        ],
    }
    overlaps = find_link_overlaps(Config(**config_dict(surveys=surveys)), TODAY)

    # the morning link stays until the next morning link, so it is still shown in the evening
    assert sorted(o.describe() for o in overlaps) == [
        "daily survey 'evening' -> daily survey 'morning': the link is deleted 1 day(s) after sending, "
        "the next link comes after 13 h",
        "daily survey 'morning' -> daily survey 'evening': the link is deleted 1 day(s) after sending, "
        "the next link comes after 11 h",
    ]


def test_configs_without_the_setting_still_load(config_dict):
    config = make_config(config_dict, linkDeletionSettings={"deleteSubscriptionSetupMessages": False})
    assert config.linkDeletionSettings.deleteOldLinksBeforeNewLink is False


# ----------------------------------------------------------------------------
# Startup warning
# ----------------------------------------------------------------------------


def test_startup_warns_about_overlapping_links_and_names_the_setting(tmp_path, config_dict, monkeypatch, caplog):
    # daily links are deleted 60 min after sending, but the next one comes after 20 min
    make_study(tmp_path, config_dict, monkeypatch,
               survey_settings={"daily": {"schedule": fixed_schedule(["2099-01-01"], ["09:00", "09:20"])}})
    monkeypatch.setattr(bot, "scheduler", Mock())
    caplog.set_level(logging.WARNING)

    bot.schedule_notifications()  # the startup step

    assert "daily survey 'daily' -> daily survey 'daily'" in caplog.text
    assert "deleteOldLinksBeforeNewLink: true" in caplog.text


def test_no_startup_warning_without_overlap(tmp_path, config_dict, monkeypatch, caplog):
    make_study(tmp_path, config_dict, monkeypatch)  # one daily and one end link a day apart
    caplog.set_level(logging.WARNING)

    bot.warn_about_link_overlaps()

    assert "overlap" not in caplog.text


# ----------------------------------------------------------------------------
# deleteOldLinksBeforeNewLink in the running bot
# ----------------------------------------------------------------------------


def make_replacing_study(tmp_path, config_dict, monkeypatch, **settings):
    return make_study(tmp_path, config_dict, monkeypatch, start={}, daily={}, end={},
                      linkDeletionSettings=REPLACE_OLD_LINKS, **settings)


@pytest.mark.asyncio
async def test_each_new_link_deletes_all_older_links_first(tmp_path, config_dict, monkeypatch):
    study = make_replacing_study(tmp_path, config_dict, monkeypatch)
    await study.subscribe(101)
    await study.subscribe(202)
    start_link = sent_link_ids(study, 101)[-1]
    other_start_link = sent_link_ids(study, 202)[-1]

    await study.send_daily()
    daily_link = sent_link_ids(study, 101)[-1]
    assert sorted(deleted(study)) == sorted([(101, start_link), (202, other_start_link)])

    await study.send_end()
    assert (101, daily_link) in deleted(study)
    assert len(deleted(study)) == 4  # every link once, the newest end links stay


@pytest.mark.asyncio
async def test_survey_command_and_reminder_answer_also_replace_old_links(tmp_path, config_dict, monkeypatch):
    reminder = {"reminder": {"enabled": True, "delayHours": 1, "message": "Done?"}}
    study = make_replacing_study(tmp_path, config_dict, monkeypatch, survey_settings={"end": reminder})
    await study.subscribe(101)
    start_link = sent_link_ids(study, 101)[-1]

    await bot.send_survey(study.update(101, "/survey"), study.context())
    survey_link = sent_link_ids(study, 101)[-1]
    assert deleted(study) == [(101, start_link)]

    await study.send_end()
    end_link = sent_link_ids(study, 101)[-1]
    assert (101, survey_link) in deleted(study)

    [(reminder_date, survey_name)] = study.reminders()
    await study.answer_reminder(101, reminder_date, survey_name, message_id=999)

    assert (101, end_link) in deleted(study)


@pytest.mark.asyncio
async def test_old_links_from_before_named_surveys_are_replaced_too(tmp_path, config_dict, monkeypatch):
    study = make_replacing_study(tmp_path, config_dict, monkeypatch)
    await study.subscribe(101)
    study.db_handler.insert_message_id(101, 500, "DAILY")  # remembered by an older version

    await study.send_daily()

    assert (101, 500) in deleted(study)


@pytest.mark.asyncio
async def test_without_the_setting_links_of_other_surveys_stay(tmp_path, config_dict, monkeypatch):
    study = make_study(tmp_path, config_dict, monkeypatch, start={}, daily={"deleteAtNewLink": True}, end={})
    await study.subscribe(101)
    await study.send_daily()
    await study.send_end()

    assert deleted(study) == []


# ----------------------------------------------------------------------------
# The test run of config/test.yml
# ----------------------------------------------------------------------------


def test_shipped_test_config_runs_as_its_comments_describe():
    """config/test.yml explains the test run for a participant who enters 14:05."""
    from pathlib import Path

    from bot_utils.config_handler import ConfigHandler
    from bot_utils.link_overlap import _deletion_time
    from bot_utils.time_util import TimeUtil

    config = ConfigHandler(config_file=Path(__file__).parent.parent / "config" / "test.yml").config
    entered = time(14, 5)
    subscribed = datetime.combine(TODAY, entered)
    links = [(subscribed, survey) for survey in config.surveys.start]
    for survey in config.surveys.scheduled():
        links += [(moment, survey) for moment in TimeUtil.survey_date_times(survey.schedule, entered, today=TODAY)]
    links.sort(key=lambda link: link[0])

    def at(moment):
        return moment.strftime("%H:%M") if moment else None

    timeline = [(at(sent), survey.name, at(_deletion_time(config, links, index)))
                for index, (sent, survey) in enumerate(links)]
    assert timeline == [
        ("14:05", "start", "14:25"),
        ("14:08", "morning", "14:18"),
        ("14:10", "daytime", "14:12"),
        ("14:12", "daytime", "14:22"),
        ("14:15", "end", "14:30"),
    ]
    assert config.surveys.get("end").reminder.delayHours == 1  # 15:15
    assert config.surveys.survey_command.name == "daytime"
    assert config.linkDeletionSettings.deleteSubscriptionSetupMessages is True
    assert {(o.link, o.next_link) for o in find_link_overlaps(config, TODAY)} == {
        (START, "daily survey 'morning'"),
        ("daily survey 'morning'", "daily survey 'daytime'"),
        ("daily survey 'daytime'", END),
    }
