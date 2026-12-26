from datetime import datetime, time, timedelta
from unittest.mock import Mock

import pytest
from apscheduler.schedulers.background import BackgroundScheduler

from conftest import survey_entry

from bot_utils.bot_enums import SurveyType
from bot_utils.config import Config
from bot_utils.schedule_util import BotScheduleError, ScheduleUtil, survey_job_id


@pytest.fixture
def scheduler():
    scheduler = BackgroundScheduler()
    yield scheduler
    if scheduler.running:
        scheduler.shutdown(wait=False)


@pytest.fixture
def db_handler():
    db = Mock()
    db.get_time_offset.return_value = 0
    db.get_used_conditions.return_value = []
    db.get_used_condition.return_value = 0
    return db


@pytest.fixture
def schedule_util(scheduler, db_handler, config_dict):
    return ScheduleUtil(
        scheduler=scheduler,
        config=Config(**config_dict()),
        db_handler=db_handler,
    )


def make_schedule_util(scheduler, db_handler, config_dict, **overrides):
    return ScheduleUtil(scheduler, Config(**config_dict(**overrides)), db_handler)


def dummy_job(*args, **kwargs):
    pass


def wakeup_schedule(days, delay, per_day=1, between=0):
    return {
        "useDayCalculation": False,
        "dates": days,
        "useTimeCalculation": True,
        "delayMinutesAfterWakeup": delay,
        "surveysPerDay": per_day,
        "delayMinutesBetweenSurveys": between,
    }


def test_schedule_reminder_adds_job_and_db_entries(schedule_util, db_handler):
    survey = schedule_util.config.surveys.get("end")
    survey.reminder.delayHours = 2
    prompt_ids = [10000111, 10000222]

    schedule_util.schedule_reminder(dummy_job, survey, prompt_ids)

    [job] = schedule_util.scheduler.get_jobs()
    assert job.func == dummy_job
    assert job.args[0] == prompt_ids
    assert job.args[2] == "end"

    db_handler.plan_reminders.assert_called_once_with(prompt_ids, job.args[1])
    run_date = datetime.strptime(job.args[1], "%Y-%m-%d-%H:%M")
    assert timedelta(hours=1, minutes=58) < run_date - datetime.now() <= timedelta(hours=2)


def test_schedule_reminder_without_recipients_does_nothing(schedule_util, db_handler):
    schedule_util.schedule_reminder(dummy_job, schedule_util.config.surveys.get("end"), [])

    assert schedule_util.scheduler.get_jobs() == []
    db_handler.plan_reminders.assert_not_called()


def test_add_job_adds_the_job_of_a_survey_date(schedule_util):
    run_date = datetime(2099, 5, 15, 9, 30)
    survey = schedule_util.config.surveys.get("daily")

    schedule_util.add_job(run_date, dummy_job, survey)

    job_id = "2099-05-15-09:30 daily"
    job = schedule_util.scheduler.get_job(job_id)

    assert survey_job_id(run_date, survey) == job_id
    assert job is not None
    assert job.func == dummy_job
    assert job.args == ("daily", job_id, "2099-05-15-09:30")


def test_add_job_uses_the_random_time_shift_of_the_survey(scheduler, db_handler, config_dict):
    schedule = {"useDayCalculation": True, "surveyDays": [1], "useTimeCalculation": False, "times": ["09:00"],
                "randomTimeShiftMinutes": 5}
    schedule_util = make_schedule_util(scheduler, db_handler, config_dict, surveys={
        "start": [survey_entry("start", "start")],
        "daily": [survey_entry("shifted", schedule=schedule), survey_entry("exact")],
    })

    date = (datetime.now() + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)

    def fire_times(name, count):
        survey = schedule_util.config.surveys.get(name)
        times = []
        for _ in range(count):
            schedule_util.add_job(date, dummy_job, survey)
            job = scheduler.get_job(survey_job_id(date, survey))
            times.append(job.trigger.run_date.replace(tzinfo=None))
            scheduler.remove_job(job.id)
        return times

    # randomly up to 5 minutes earlier or later
    times = fire_times("shifted", 200)
    assert all(date - timedelta(minutes=5) <= fire_time <= date + timedelta(minutes=5) for fire_time in times)
    assert min(times) < date - timedelta(minutes=2) and max(times) > date + timedelta(minutes=2)
    assert fire_times("exact", 1) == [date]


SHIFTED_SCHEDULE = {"useDayCalculation": True, "surveyDays": [1], "useTimeCalculation": False, "times": ["09:00"],
                    "randomTimeShiftMinutes": 10}


@pytest.mark.parametrize("date, now, expected", [
    # far ahead: 10 minutes before to 10 minutes after
    (datetime(2027, 3, 2, 12, 0), datetime(2027, 3, 2, 8, 0), (datetime(2027, 3, 2, 11, 50), 1200)),
    # due in 3 minutes: from one minute from now, still up to 10 minutes after
    (datetime(2027, 3, 2, 8, 3), datetime(2027, 3, 2, 8, 0, 30, 5), (datetime(2027, 3, 2, 8, 1, 30), 690)),
    # due in less than a minute: not before its own time
    (datetime(2027, 3, 2, 8, 1), datetime(2027, 3, 2, 8, 0, 30), (datetime(2027, 3, 2, 8, 1), 600)),
    # already over: keeps its time
    (datetime(2027, 3, 2, 7, 0), datetime(2027, 3, 2, 8, 0), (datetime(2027, 3, 2, 7, 0), 600)),
])
def test_send_window_never_starts_in_the_past(scheduler, db_handler, config_dict, date, now, expected):
    schedule_util = make_schedule_util(scheduler, db_handler, config_dict, surveys={
        "start": [survey_entry("start", "start")],
        "daily": [survey_entry("shifted", schedule=SHIFTED_SCHEDULE)],
    })

    assert schedule_util.send_window(date, schedule_util.config.surveys.get("shifted"), now) == expected


def test_send_window_without_random_shift_is_the_date(schedule_util):
    date = datetime(2027, 3, 2, 12, 0)

    assert schedule_util.send_window(date, schedule_util.config.surveys.get("daily")) == (date, 0)


def test_add_jobs_from_list_does_not_duplicate_existing_job(schedule_util):
    run_date = datetime(2099, 5, 15, 9, 30)
    survey = schedule_util.config.surveys.get("daily")

    schedule_util.add_jobs_from_list([run_date], dummy_job, survey)
    schedule_util.add_jobs_from_list([run_date], dummy_job, survey)

    assert len(schedule_util.scheduler.get_jobs()) == 1


def test_add_new_subscriber_inserts_the_dates_of_every_scheduled_survey(schedule_util, db_handler):
    schedule_util.add_new_subscriber(chat_id=123, condition=1, exec_function=dummy_job)

    assert [call.args for call in db_handler.insert_survey_dates.call_args_list] == [
        (123, SurveyType.DAILY, "daily", [datetime(2099, 5, 16, 9, 0)], 1),
        (123, SurveyType.END, "end", [datetime(2099, 5, 18, 18, 0)], 1),
    ]
    assert sorted(job.id for job in schedule_util.scheduler.get_jobs()) == [
        "2099-05-16-09:00 daily",
        "2099-05-18-18:00 end",
    ]


def test_add_new_subscriber_uses_stored_condition_if_unique_conditions_enabled(scheduler, db_handler, config_dict):
    db_handler.get_used_condition.return_value = 7
    schedule_util = make_schedule_util(scheduler, db_handler, config_dict, uniqueConditions=True)

    schedule_util.add_new_subscriber(chat_id=123, condition=1, exec_function=dummy_job)

    assert db_handler.insert_survey_dates.call_args_list[0].args[4] == 7


def test_add_new_subscriber_requires_wakeup_time_when_time_calculation_enabled(scheduler, db_handler, config_dict):
    schedule_util = make_schedule_util(scheduler, db_handler, config_dict, surveys={
        "start": [survey_entry("start", "start")],
        "daily": [survey_entry("daily", schedule=wakeup_schedule(["2099-05-16"], 30))],
    })

    with pytest.raises(BotScheduleError):
        schedule_util.add_new_subscriber(chat_id=123, condition=1, exec_function=dummy_job, wakeup_time=None)


def test_each_survey_uses_its_own_time_model(scheduler, db_handler, config_dict):
    schedule_util = make_schedule_util(scheduler, db_handler, config_dict, surveys={
        "start": [survey_entry("start", "start")],
        "daily": [
            survey_entry("morning", schedule=wakeup_schedule(["2099-05-16"], 30, per_day=2, between=60)),
            survey_entry("evening", schedule={
                "useDayCalculation": False, "dates": ["2099-05-16", "2099-05-17"],
                "useTimeCalculation": False, "times": ["20:30"],
            }),
        ],
        "end": [survey_entry("end", "end", schedule=wakeup_schedule(["2099-05-18"], 45))],
    })

    schedule_util.add_new_subscriber(chat_id=123, condition=0, exec_function=dummy_job, wakeup_time=time(6, 30))

    calls = {call.args[2]: call.args[3] for call in db_handler.insert_survey_dates.call_args_list}
    assert calls == {
        "morning": [datetime(2099, 5, 16, 7, 0), datetime(2099, 5, 16, 8, 0)],
        "evening": [datetime(2099, 5, 16, 20, 30), datetime(2099, 5, 17, 20, 30)],
        "end": [datetime(2099, 5, 18, 7, 15)],
    }
    assert len(schedule_util.scheduler.get_jobs()) == 5


def test_survey_days_are_counted_from_the_day_of_subscription(scheduler, db_handler, config_dict):
    schedule_util = make_schedule_util(scheduler, db_handler, config_dict, surveys={
        "start": [survey_entry("start", "start")],
        "daily": [survey_entry("daily", schedule={
            "useDayCalculation": True, "surveyDays": [1, 3], "useTimeCalculation": False, "times": ["09:00", "18:00"],
        })],
    })

    schedule_util.add_new_subscriber(chat_id=123, condition=0, exec_function=dummy_job)

    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    [call] = db_handler.insert_survey_dates.call_args_list
    assert call.args[3] == [
        today + timedelta(days=1, hours=9),
        today + timedelta(days=1, hours=18),
        today + timedelta(days=3, hours=9),
        today + timedelta(days=3, hours=18),
    ]


def test_time_zone_offset_shifts_every_survey(scheduler, db_handler, config_dict):
    # the participant's clock is one hour behind: their 09:00 is 10:00 on the server
    db_handler.get_time_offset.return_value = -3600
    schedule_util = make_schedule_util(scheduler, db_handler, config_dict)

    schedule_util.add_new_subscriber(chat_id=123, condition=0, exec_function=dummy_job)

    assert [call.args[3] for call in db_handler.insert_survey_dates.call_args_list] == [
        [datetime(2099, 5, 16, 10, 0)],
        [datetime(2099, 5, 18, 19, 0)],
    ]


def test_assign_condition_returns_false_when_all_conditions_are_used(schedule_util, db_handler):
    db_handler.has_used_condition.return_value = False
    db_handler.get_used_conditions.return_value = [0, 1]

    result = schedule_util.assign_condition(chat_id=123)

    assert result is False
    db_handler.set_condition.assert_not_called()


def test_assign_condition_keeps_the_place_of_an_interrupted_subscription(schedule_util, db_handler):
    db_handler.has_used_condition.return_value = True
    db_handler.get_used_conditions.return_value = [0, 1]

    assert schedule_util.assign_condition(chat_id=123) is True
    db_handler.set_condition.assert_not_called()


def test_assign_condition_sets_free_condition(schedule_util, db_handler):
    db_handler.has_used_condition.return_value = False
    db_handler.get_used_conditions.return_value = [0]

    result = schedule_util.assign_condition(chat_id=123)

    assert result is True
    db_handler.set_condition.assert_called_once()
    chat_id, condition = db_handler.set_condition.call_args.args

    assert chat_id == 123
    assert condition == 1


def test_schedule_reminder_at_reschedules_a_stored_reminder(schedule_util, db_handler):
    run_date = datetime(2099, 1, 1, 10, 0)

    date_str = schedule_util.schedule_reminder_at(dummy_job, run_date, [111, 222], schedule_util.config.surveys.get("end"))

    [job] = schedule_util.scheduler.get_jobs()
    assert date_str == "2099-01-01-10:00"
    assert job.func == dummy_job
    assert job.args == ([111, 222], "2099-01-01-10:00", "end")
    assert job.trigger.run_date.replace(tzinfo=None) == run_date
    db_handler.plan_reminders.assert_not_called()
