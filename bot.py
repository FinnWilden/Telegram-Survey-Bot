"""
Copyright: (c) 2020, Michael Barthelmäs, Marcel Killinger, Johannes Keller
GNU General Public License v3.0 (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

This file is part of Telegram Survey Bot.

Telegram Survey Bot is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

Telegram Survey Bot is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with Telegram Survey Bot. If not, see <http://www.gnu.org/licenses/>.
"""
from __future__ import annotations

import asyncio, logging, os, shutil, sqlite3, sys, warnings
from asyncio import AbstractEventLoop
from datetime import date, datetime, time, timedelta
from pathlib import Path
from collections import Counter
from collections.abc import Awaitable, Callable, Sequence

from apscheduler.executors.pool import ThreadPoolExecutor
from apscheduler.jobstores.base import JobLookupError
from apscheduler.schedulers.background import BackgroundScheduler

from rich.console import Console
from rich.highlighter import NullHighlighter
from rich.logging import RichHandler
from telegram import (
    Bot,
    BotCommand,
    BotCommandScopeAllPrivateChats,
    CallbackQuery,
    Chat,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    Update,
)
from telegram.error import BadRequest, Conflict, Forbidden, InvalidToken, NetworkError, RetryAfter, TelegramError
from telegram.ext import (
    Application,
    ApplicationBuilder,
    BaseHandler,
    CallbackQueryHandler,
    ChatMemberHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from bot_utils.analysis_export import AnalysisExporter, ExportError, daily_folder
from bot_utils.bot_enums import DeliveryState, SurveyType
from bot_utils.bot_utils import KeyboardBuilder
from bot_utils.config import Survey
from bot_utils.config_handler import ConfigFileException, ConfigHandler
from bot_utils.config_warnings import find_warnings
from bot_utils.connection import ConnectionWatch, SecondBotWatch, WatchedRequest, confirm_tap, is_connection_error
from bot_utils.console_dashboard import ARCHIVE_LABEL, ConsoleDashboard
from bot_utils.default_texts import (
    COMMAND_DESCRIPTIONS,
    EXPORT_COMMAND_HELP,
    GROUP_COMMAND_ANSWERS,
    TIMEZONE_FORMATS,
)
from bot_utils.db_handler import DB_FILE, SURVEY_DATE_FORMAT, DbHandler, TrackedMessage
from bot_utils.emergency_start import EmergencyStart
from bot_utils.link_codes import complete_link_codes
from bot_utils.message_types import START, SURVEY_LINK_KINDS, counts_by_survey, excluded_date_type
from bot_utils.operator_texts import OPERATOR_TEXTS
from bot_utils.overview_export import EXPORT_FOLDER, OverviewExporter
from bot_utils.participant_changes import (
    CHANGE_COMMANDS,
    TIME_ZONE,
    TIMEZONE_COMMAND,
    WAKEUP_COMMAND,
    WAKEUP_TIME,
    WORK_START,
    WORK_START_COMMAND,
    WORKING_DAYS,
    WORKING_DAYS_COMMAND,
)
from bot_utils.problem_reports import PROBLEM_COMMAND, ProblemReports
from bot_utils.prompts import Prompt
from bot_utils.randomisation import format_probability
from bot_utils.schedule_util import ScheduleUtil, reminder_deadline, start_links_job_id, survey_deadline
from bot_utils.startup_errors import (
    ConnectionReporter,
    HideBootstrapTracebacks,
    StartupError,
    check_api_token,
    config_file_not_found,
    invalid_config,
    invalid_token_error,
    report,
    report_problems,
    wait_before_window_closes,
)
from bot_utils.study_group import EXPORT_COMMAND, TOLD_TO_GROUP, StudyGroup, log_group_id
from bot_utils.time_util import MAX_TIME_OFFSET_SECONDS, TELEGRAM_DELETE_LIMIT, TimeUtil
from bot_utils.weekdays import format_weekdays, split_weekday_names
from bot_utils.logging_strings import *


console = Console()
# RichHandler already renders time and level, so the console only needs the message.
# NullHighlighter: Rich would otherwise colour every number and date part inside the
# messages (e.g. job ids like 2026-11-22-20:17DAILY) in a different colour.
console_handler = RichHandler(console=console, show_path=False, highlighter=NullHighlighter())
console_handler.setFormatter(logging.Formatter("%(message)s"))
# startup login errors are reported readably by main(), without PTB's traceback and token
console_handler.addFilter(HideBootstrapTracebacks())
logging.basicConfig(level=logging.INFO, handlers=[console_handler])

LOG_FOLDER = Path("log")
LOG_FORMAT = "%(asctime)s-%(name)s-%(levelname)s: %(message)s"
file_handler: logging.FileHandler | None = None


def start_file_logging() -> None:
    """
    Writes the log of this run to log/log_<start time>.log as well.

    Called when the bot starts, not when bot.py is imported, so importing it (e.g. in the
    tests) creates no log files.
    """
    global file_handler
    if file_handler is not None:
        return
    LOG_FOLDER.mkdir(parents=True, exist_ok=True)
    file_handler = logging.FileHandler(
        LOG_FOLDER / "log_{}.log".format(datetime.now().strftime("%Y%m%d-%H%M%S")),
        encoding="utf-8",
    )
    file_handler.setFormatter(logging.Formatter(LOG_FORMAT))
    file_handler.addFilter(HideBootstrapTracebacks())
    logging.getLogger().addHandler(file_handler)

DEBUG_OPTION = "--debug"
EXPORT_OPTION = "--export"   # followed by a folder: writes the files for the data analysis and ends


def configure_log_levels(debug: bool) -> None:
    """
    Normal mode shows what happens in the study (subscriptions, sent surveys, errors).
    Debug mode (start option --debug) adds the bot's internal steps and the scheduler's
    job runs.

    Telegram and HTTP libraries stay quiet in both modes: their debug output can contain
    the bot token.
    """
    logging.getLogger().setLevel(logging.DEBUG if debug else logging.INFO)
    logging.getLogger("apscheduler").setLevel(logging.INFO if debug else logging.WARNING)
    logging.getLogger("telegram").setLevel(logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


configure_log_levels(debug=False)

# Link deletion: planned deletions are stored in the database and checked regularly, so they
# also happen after a restart or crash. Telegram only lets bots delete messages for 48 hours.
DELETION_CHECK_SECONDS = 30
EXPORT_INTERVAL_SECONDS = 60
overview_exporter: OverviewExporter | None = None
EXPORT_JOB_ID = "overview-export"
DELETION_JOB_ID = "link-deletion"
ANALYSIS_JOB_ID = "analysis-export"
PROBLEM_JOB_ID = "problem-reports"
PROBLEM_CHECK_SECONDS = 60       # reports that did not reach the group of the study team, old buttons
STUDY_GROUP_JOB_ID = "study-group"
STUDY_GROUP_CHECK_SECONDS = 60   # status updates that are due
EXCLUDED_DATES_JOB_ID = "excluded-dates"
EXCLUDED_DATES_CHECK_SECONDS = 60     # messages about excluded dates that are due
EXCLUDED_DATES_ROUND_SECONDS = 600    # so changes of the participants are noticed; then a new round begins
STOP_MESSAGE_SECONDS = 5         # how long the end of the bot may wait for the message to the group
# kept when a new survey is started
BACKGROUND_JOB_IDS = {EXPORT_JOB_ID, DELETION_JOB_ID, ANALYSIS_JOB_ID, PROBLEM_JOB_ID, STUDY_GROUP_JOB_ID,
                      EXCLUDED_DATES_JOB_ID}
NOTICE_TYPE = "NOTICE"           # short notices such as "already subscribed", deleted after a minute
NOTICE_DELETE_MINUTES = 1
# Survey link types of older versions, before survey links were stored as "<type>:<survey name>";
# deleteOldLinksBeforeNewLink still deletes them. SUBSCRIBE is the type of the subscription questions.
LEGACY_SURVEY_LINK_TYPES = ("START_LINK", SurveyType.DAILY.name, SurveyType.END.name)
second_bot_watch = SecondBotWatch()
deletion_lock = asyncio.Lock()
excluded_dates_lock = asyncio.Lock()
# (excluded date, chat ID) of messages that need no further attempt, although the database does not know them
told_about_excluded_dates: set[tuple[date, int]] = set()

# Sending survey links and reminders: participants who could not be reached because of a network
# problem are tried again until 'maxSendDelayMinutes' is over.
SEND_RETRY_SECONDS = 30
NETWORK_ERRORS_BEFORE_PAUSE = 3  # in a row; then the connection is down and the round is stopped
delayed_dates: set[tuple[str, str]] = set()   # (job ID, date) already reported as delayed, to do this only once

TIMEZONE_STATE = 0         # "Is this the time on your clock?"
TIME_STATE = 1
WORKING_DAYS_STATE = 3
WORK_START_STATE = 4
TIMEZONE_INPUT_STATE = 5   # after "No": the participant types the date and time
TIMEZONE_DATA = "TIMEZONE_"      # start of the data of these buttons, then "yes_" or "no_" and the time of the question
TIMEZONE_QUESTION_SECONDS = 300  # after that, the time in the question is too old to be confirmed
WORKING_DAYS_DATA = "WORKDAY_"  # start of the data of the buttons for the working days
CHOSEN_WORKING_DAYS = "chosen_working_days"    # user_data: the weekdays with a check mark, until "Done"
TIME_REGEX = r"^(0[0-9]|1[0-9]|2[0-3]|[0-9]):[0-5][0-9]$"
SUBSCRIPTION_ANSWERS = "subscription_answers"  # user_data: question (state) -> answer, until the last one
CHANGED_SETTING = "changed_setting"  # user_data: the question is not part of a subscription, but of a change of this
CHANGE_CANCEL = "CHANGE_CANCEL"      # data of the button that stops a change
CHANGE_QUESTION = "change_question"  # user_data: message ID of the last question of a change
BOT_STARTED_AT = datetime.now()
ER_YES = "ER_YES"
ER_NO = "ER_NO"

config_handler: ConfigHandler
schedule_util: ScheduleUtil
scheduler: BackgroundScheduler
db_handler: DbHandler
application: Application
application_loop: AbstractEventLoop | None = None
problem_reports: ProblemReports | None = None    # None: participants cannot report problems
study_group: StudyGroup | None = None            # None: the bot tells the study team nothing
dashboard_task: asyncio.Task[None] | None = None
dashboard_stop_event: asyncio.Event | None = None


# -----------------------------------------------------------------------------
# Application setup
# -----------------------------------------------------------------------------


class SurveyApplication(Application):
    """
    Application that says so when it cannot reach Telegram while the bot starts.

    main() lets PTB repeat the login until it works, e.g. because the computer restarted and its
    Wi-Fi is not ready yet. PTB itself mentions the failed attempts only in the debug mode.
    """

    def __init__(self, connection_watch: ConnectionWatch, **kwargs) -> None:
        with warnings.catch_warnings():
            # PTB recognizes its ApplicationBuilder by the path of the source file, which does not
            # exist in the precompiled version. The warning would look like a problem there.
            warnings.filterwarnings("ignore", message="`Application` instances should be built")
            super().__init__(**kwargs)
        self._connection_reporter = ConnectionReporter()
        self._connection_watch = connection_watch

    async def initialize(self) -> None:
        try:
            await super().initialize()
        except NetworkError as err:
            self._connection_reporter.failed(err)
            raise  # PTB waits up to 30 seconds and calls this method again
        self._connection_reporter.connected()
        self._connection_watch.start()


def init_application() -> Application:
    """
    Initializes the Telegram Application.

    In python-telegram-bot v20+, Application replaces the old Updater/Dispatcher
    architecture. The bot instance, request handling and polling lifecycle are
    managed by the Application.
    """
    watch = ConnectionWatch(config_handler.config.maxSendDelayMinutes, on_return=connection_is_back)
    return (
        ApplicationBuilder()
        .application_class(SurveyApplication, {"connection_watch": watch})
        .token(config_handler.config.api_token)
        .request(WatchedRequest(watch, connection_pool_size=200))
        .get_updates_request(WatchedRequest(watch, connection_pool_size=1))
        .post_init(post_init)
        .post_stop(post_stop)
        .post_shutdown(post_shutdown)
        .build()
    )


def connection_is_back(lost_at: datetime, back_at: datetime) -> None:
    """
    Called after an interruption of the connection to Telegram.
    """
    if study_group is not None:
        study_group.connection_is_back(lost_at, back_at)


def init_scheduler() -> BackgroundScheduler:
    """
    Initializes the scheduler.

    By default, APScheduler drops a job that starts more than one second late, e.g. because the
    computer was asleep or busy. Here every job runs, however late it is; the functions that send
    surveys and reminders check themselves whether it is too late ('maxSendDelayMinutes').
    """
    return BackgroundScheduler(
        executors={"default": ThreadPoolExecutor(5)},
        job_defaults={"misfire_grace_time": None, "coalesce": True},
    )


def init_handlers(app: Application) -> None:
    """
    Initializes all handlers for the bot.
    """
    global problem_reports, study_group

    # before all others, so /status does not count as a command of participants
    study_settings = config_handler.config.studyGroup
    study_group = None if study_settings is None else StudyGroup(
        study_settings, config_handler.config, db_handler, send_tracked_message)
    if study_group is not None:
        study_group.register(app)
        if study_settings.dataExport:
            app.add_handler(CommandHandler(EXPORT_COMMAND, send_analysis_files, filters=study_group.from_group))
    app.add_handler(ChatMemberHandler(log_group_id, ChatMemberHandler.MY_CHAT_MEMBER))

    settings = config_handler.config.problemReports
    problem_reports = None if settings is None else ProblemReports(
        settings, config_handler.config, db_handler, send_tracked_message, repeat_question)
    if problem_reports is not None:
        problem_reports.register(app)

    # Only the first responsible handler gets a command, so the others are for private chats.
    app.add_handler(CommandHandler(
        ["start", *available_commands()],
        answer_command_in_group,
        filters=filters.UpdateType.MESSAGES & ~filters.ChatType.PRIVATE,
    ))

    subscribe_handler = CommandHandler("subscribe", subscribe)

    app.add_handler(CommandHandler("unsubscribe", unsubscribe))
    app.add_handler(CommandHandler("start", start))

    if config_handler.config.help.helpEnabled:
        app.add_handler(CommandHandler("help", send_help))

    if config_handler.config.surveys.survey_command is not None:
        app.add_handler(CommandHandler("survey", send_survey))

    # for everyone else, the command does not exist: they get the answer to unknown messages
    admin_ids = config_handler.config.analysisExport.adminIds
    if admin_ids:
        app.add_handler(CommandHandler(
            EXPORT_COMMAND, send_analysis_files, filters=filters.ChatType.PRIVATE & filters.User(user_id=admin_ids)))

    can_change_wakeup_time = config_handler.config.can_change_wakeup_time
    can_change_time_zone = config_handler.config.participantChanges.timeZone
    if next_question({}) is not None or can_change_time_zone:
        states: dict[int, list[BaseHandler]] = {}
        # The buttons are entry points, too: if the bot was restarted in the middle of a subscription,
        # it begins again.
        entry_points: list[BaseHandler] = [subscribe_handler]

        change_handlers = []
        if can_change_wakeup_time:
            change_handlers.append(CommandHandler(WAKEUP_COMMAND, change_wakeup_time))
        if config_handler.config.can_change_working_days:
            change_handlers.append(CommandHandler(WORKING_DAYS_COMMAND, change_working_days))
        if config_handler.config.can_change_work_start:
            change_handlers.append(CommandHandler(WORK_START_COMMAND, change_work_start))
        if can_change_time_zone:
            change_handlers.append(CommandHandler(TIMEZONE_COMMAND, change_time_zone))
        if change_handlers:
            change_handlers.append(CallbackQueryHandler(cancel_change, pattern=f"^{CHANGE_CANCEL}$"))
        entry_points += change_handlers

        if config_handler.config.useTimeZoneCalculation or can_change_time_zone:
            buttons = f"^{TIMEZONE_DATA}"
            typed = MessageHandler(filters.TEXT & ~filters.COMMAND, subscribe_timezone)
            states[TIMEZONE_STATE] = [CallbackQueryHandler(confirm_timezone, pattern=buttons), typed]
            states[TIMEZONE_INPUT_STATE] = [typed]
            entry_points.append(CallbackQueryHandler(restart_subscription, pattern=buttons))

        if config_handler.config.asks_wakeup_time:
            states[TIME_STATE] = [MessageHandler(filters.Regex(TIME_REGEX), subscribe_wakeup_time)]

        if config_handler.config.surveys.uses_work_start:
            states[WORK_START_STATE] = [MessageHandler(filters.Regex(TIME_REGEX), subscribe_work_start)]

        if config_handler.config.surveys.uses_working_days:
            buttons = f"^{WORKING_DAYS_DATA}"
            states[WORKING_DAYS_STATE] = [CallbackQueryHandler(subscribe_working_days, pattern=buttons)]
            entry_points.append(CallbackQueryHandler(restart_subscription, pattern=buttons))

        with warnings.catch_warnings():
            # PTB explains that buttons belong to the chat, not to one message; this is intended
            warnings.filterwarnings("ignore", message="If 'per_message=False'")
            app.add_handler(
                ConversationHandler(
                    entry_points=entry_points,
                    states=states,
                    fallbacks=[
                        *change_handlers,
                        CommandHandler("subscribe", subscribe_again),
                        MessageHandler(filters.ALL, subscribe_wakeup_time_fallback),
                        CallbackQueryHandler(ignore_old_button, pattern=f"^({TIMEZONE_DATA}|{WORKING_DAYS_DATA})"),
                    ],
                )
            )
    else:
        app.add_handler(subscribe_handler)

    # also without reminders in the config: answers to reminders sent before a config change
    # still remove the question. After the subscription, which has buttons of its own.
    app.add_handler(CallbackQueryHandler(handle_reminder_callback))

    # Must be the last handler: it gets every new message none of the others is responsible for.
    # In a group, the bot stays silent, because messages there are not meant for it.
    if config_handler.config.texts.unknown_message.strip():
        app.add_handler(MessageHandler(
            filters.UpdateType.MESSAGE & filters.ChatType.PRIVATE & ~filters.StatusUpdate.ALL,
            answer_unknown_message,
        ))

    app.add_error_handler(error)


async def post_init(app: Application) -> None:
    """
    Called by PTB after initialization and before polling starts.

    This is the right place to capture the running asyncio loop and start
    APScheduler. APScheduler runs synchronous jobs in a background thread, while
    Telegram API calls are async; therefore scheduled jobs submit coroutines to
    this event loop via asyncio.run_coroutine_threadsafe().
    """
    global application, application_loop, dashboard_task, dashboard_stop_event

    application = app
    application_loop = asyncio.get_running_loop()

    dashboard = ConsoleDashboard(db_handler, console, new_survey=start_new_survey, **overview_settings())
    if dashboard.is_available(console):
        dashboard_stop_event = asyncio.Event()
        dashboard_task = asyncio.create_task(
            dashboard.run(dashboard_stop_event),
            name="console-dashboard",
        )

    EmergencyStart(
        schedule_util,
        db_handler,
        send_notification_broadcast,
        send_survey_reminder,
        send_start_links,
    )
    schedule_notifications()

    await register_commands(app.bot)
    if problem_reports is not None:
        await problem_reports.check_group(app.bot)
    if study_group is not None:
        await study_group.start(app.bot, None if file_handler is None else Path(file_handler.baseFilename).name)

    logging.info("Start scheduler...")
    scheduler.start()
    logging.info(BOT_RUNNING)


def available_commands() -> list[str]:
    """
    The commands participants can use in this study, in the order of the menu.
    """
    config = config_handler.config
    conditions = {
        "survey": config.surveys.survey_command is not None,
        WAKEUP_COMMAND: config.can_change_wakeup_time,
        WORKING_DAYS_COMMAND: config.can_change_working_days,
        WORK_START_COMMAND: config.can_change_work_start,
        TIMEZONE_COMMAND: config.participantChanges.timeZone,
        "problem": config.problemReports is not None,
        "help": config.help.helpEnabled,
    }
    return [name for name in COMMAND_DESCRIPTIONS[config.language] if conditions.get(name, True)]


def menu_commands(own_menu: Sequence[BotCommand]) -> list[BotCommand]:
    """
    All commands of this study for the menu of the chat with the bot.

    :param own_menu: a menu that was made by hand with @BotFather, e.g. for an older version. Its order
        and descriptions are kept, missing commands are added, and those that do not work are left out.
    """
    available = available_commands()
    descriptions = {
        command.command: command.description for command in own_menu if command.command in ["start", *available]}
    for name in available:
        descriptions.setdefault(name, COMMAND_DESCRIPTIONS[config_handler.config.language][name])
    return [BotCommand(name, description) for name, description in descriptions.items()]


async def register_commands(bot: Bot) -> None:
    """
    Shows the commands of this study in the menu of the chat with the bot.
    """
    try:
        # @BotFather writes the menu for all chats, the bot the one for private chats, which comes first
        own_menu = await bot.get_my_commands()
        await bot.set_my_commands(menu_commands(own_menu), scope=BotCommandScopeAllPrivateChats())
    except TelegramError as err:   # the bot also works without the menu
        logging.warning(COMMANDS_NOT_REGISTERED.format(err))


async def post_stop(app: Application) -> None:
    """
    Called by PTB when the bot stops, while it can still send messages.
    """
    if study_group is None:
        return
    try:
        await asyncio.wait_for(study_group.stop(app.bot), STOP_MESSAGE_SECONDS)
    except asyncio.TimeoutError:
        logging.debug("Could not tell the group in time that the bot stops")


async def post_shutdown(_: Application) -> None:
    """
    Called by PTB during shutdown.
    """
    if dashboard_stop_event is not None:
        dashboard_stop_event.set()
    if dashboard_task is not None:
        try:
            await dashboard_task
        except Exception as err:  # the dashboard must never block a clean shutdown
            logging.error("Console dashboard stopped with an error: %s", err)

    if scheduler.running:
        logging.info("Shutdown scheduler...")
        scheduler.shutdown(wait=True)

    export_overview()  # the files show the final state after the bot was stopped


# -----------------------------------------------------------------------------
# Helpers for APScheduler -> asyncio bridge
# -----------------------------------------------------------------------------


def submit_async(coro: Awaitable[None]) -> None:
    """
    Submit an async Telegram task from a synchronous APScheduler job.
    """
    if application_loop is None:
        logging.error("Cannot submit async task: application loop is not available")
        return

    future = asyncio.run_coroutine_threadsafe(coro, application_loop)

    def log_exception(done_future) -> None:
        try:
            done_future.result()
        except Exception as err:
            logging.exception("Scheduled async task failed: %s", err)

    future.add_done_callback(log_exception)


# -----------------------------------------------------------------------------
# Scheduling
# -----------------------------------------------------------------------------


def overview_settings() -> dict[str, object]:
    """
    How the operator console and the overview files show the study.
    """
    config = config_handler.config
    return {
        "participant_number_digits": config.participantNumberDigits if config.useParticipantNumbers else None,
        "language": config.language,
        "first_condition": config.first_condition,
        "shows_work": config.surveys.uses_working_days or config.surveys.uses_work_start,
    }


def schedule_notifications() -> None:
    """
    Schedules all time triggers with APScheduler.
    """
    if delete_at_subscription_deadline():
        # subscription questions remembered by older versions get the deadline as deletion time
        db_handler.schedule_deletion_for_type(SurveyType.SUBSCRIBE, config_handler.config.subscription_deadline)

    warn_about_config()

    # readable copies of the operator console in the export folder, written at startup and every minute
    global overview_exporter
    overview_exporter = OverviewExporter(db_handler, **overview_settings())
    scheduler.add_job(
        export_overview,
        "interval",
        seconds=EXPORT_INTERVAL_SECONDS,
        id=EXPORT_JOB_ID,
        next_run_time=datetime.now(),
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )

    # the first check runs right at startup and deletes everything that became due meanwhile
    scheduler.add_job(
        delete_due_messages,
        "interval",
        seconds=DELETION_CHECK_SECONDS,
        id=DELETION_JOB_ID,
        next_run_time=datetime.now(),
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )

    if config_handler.config.excludedDates.message:
        scheduler.add_job(
            tell_about_excluded_dates,
            "interval",
            seconds=EXCLUDED_DATES_CHECK_SECONDS,
            id=EXCLUDED_DATES_JOB_ID,
            next_run_time=datetime.now(),
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )

    if problem_reports is not None:
        scheduler.add_job(
            check_problem_reports,
            "interval",
            seconds=PROBLEM_CHECK_SECONDS,
            id=PROBLEM_JOB_ID,
            next_run_time=datetime.now(),
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )

    if study_group is not None:
        scheduler.add_job(
            update_study_group,
            "interval",
            seconds=STUDY_GROUP_CHECK_SECONDS,
            id=STUDY_GROUP_JOB_ID,
            next_run_time=datetime.now(),
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )

    schedule_analysis_export()


def update_study_group() -> None:
    """
    Sends the status updates that are due to the group of the study team. Called by APScheduler.
    """
    submit_async(study_group.catch_up(application.bot))


def check_problem_reports() -> None:
    """
    Sends problem reports that did not reach the group of the study team yet, and removes buttons that
    are not needed any more. Called by APScheduler.
    """
    submit_async(problem_reports.catch_up(application.bot))


def schedule_analysis_export() -> None:
    """
    Plans the daily export of the files for the data analysis, if the config contains a time for it.
    If the bot was not running at that time today, the files are written right away.
    """
    daily_time = config_handler.config.analysisExport.dailyTime
    if daily_time is None:
        return
    now = datetime.now()
    missed_today = (
        now.time() > daily_time
        and not daily_folder(now.date()).exists()
        and db_handler.get_dashboard_summary()["total_participants"] > 0
    )
    scheduler.add_job(
        export_analysis_files,
        "cron",
        hour=daily_time.hour,
        minute=daily_time.minute,
        id=ANALYSIS_JOB_ID,
        replace_existing=True,
        **({"next_run_time": now} if missed_today else {}),
    )


def export_analysis_files() -> None:
    """
    Writes the files for the data analysis into the folder of today. Called by APScheduler.
    """
    folder = daily_folder(datetime.now().date())
    try:
        AnalysisExporter(db_handler, config_handler.config).export(folder)
    except Exception as err:  # problems with the files must never stop the bot
        logging.error(ANALYSIS_EXPORT_FAILED.format(err))
    else:
        logging.info(ANALYSIS_EXPORTED.format(folder))


def export_overview() -> None:
    """
    Updates the overview files. Called by APScheduler and once more at shutdown.
    """
    if overview_exporter is None:
        return
    try:
        overview_exporter.export()
    except Exception as err:  # the files are a convenience; problems must never stop the bot
        logging.error("Could not update the overview files in '%s': %s", overview_exporter.folder, err)


def start_new_survey() -> str:
    """
    Closes the running survey and starts a new one with the same config (key u in the console).

    The database is saved as db/userIdDb_closed_<date>.db, the overview files as
    export/closed_<date>/ and the files for the data analysis in its folder analysis/; then the
    bot continues with an empty database, so everyone can subscribe again. Planned survey dates and reminders of the old survey are removed,
    planned link deletions are kept.

    Runs in the event loop without awaiting, so no Telegram update is handled in between.

    :return: a short note for the console where the old survey was saved, in the language of the config
    """
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
    label = f"{ARCHIVE_LABEL}{stamp}"
    counter = 2
    while db_handler.archive_file(label).exists() or (EXPORT_FOLDER / label).exists():
        label = f"{ARCHIVE_LABEL}{stamp}_{counter}"
        counter += 1

    archive_file = db_handler.archive_file(label)
    export_folder = EXPORT_FOLDER / label

    try:
        # final overview of the old survey; the database copy below is the complete record
        OverviewExporter(db_handler, folder=export_folder, **overview_settings()).export()
        AnalysisExporter(db_handler, config_handler.config).export(export_folder / "analysis")
        db_handler.archive_and_reset(archive_file)
    except Exception:
        # the old survey continues unchanged, so no half-finished copy is left behind
        shutil.rmtree(export_folder, ignore_errors=True)
        raise

    told_about_excluded_dates.clear()
    removed = remove_survey_jobs()
    logging.info(NEW_SURVEY_STARTED.format(archive_file, export_folder, removed))
    export_overview()

    texts = OPERATOR_TEXTS[config_handler.config.language]
    return texts.new_survey_saved.format(archive_file, f"{export_folder}{os.sep}")


def remove_survey_jobs() -> int:
    """
    Removes the planned survey dates and end reminders from the scheduler, keeping the
    regular background jobs (overview export, link deletion).

    :return: number of removed jobs
    """
    removed = 0
    for job in scheduler.get_jobs():
        if job.id in BACKGROUND_JOB_IDS:
            continue
        try:
            scheduler.remove_job(job.id)
            removed += 1
        except JobLookupError:
            pass  # ran just now
    return removed


def warn_about_config() -> None:
    """
    Show what is allowed in the config but probably not intended.
    """
    report_problems(
        find_warnings(config_handler.config, config_handler.lines), config_handler.config_file,
        config_handler.config.language, config_handler.lines)


def delete_at_subscription_deadline() -> bool:
    """
    True when a start survey's links are deleted at the subscription deadline; then the
    subscription questions that were not deleted otherwise disappear at the deadline as well.
    """
    return any(survey.linkDeletion.deleteAtSubscriptionDeadline for survey in config_handler.config.surveys.start)


def minutes_from_now(minutes: int) -> datetime:
    return datetime.now() + timedelta(minutes=minutes)


def subscription_question_delete_time() -> datetime | None:
    """
    Deletion time of subscription questions and answers: the subscription deadline, if enabled.
    Questions of a later change are not deleted.
    """
    deadline = config_handler.config.subscription_deadline
    return deadline if delete_at_subscription_deadline() and datetime.now() < deadline else None


def send_notification_broadcast(survey_name: str, job_id: str, date_str: str) -> None:
    """
    Synchronous wrapper used by APScheduler.
    """
    submit_async(send_notification_broadcast_async(survey_name, job_id, date_str))


def send_survey_reminder(prompt_ids: list[int], date_str: str, survey_name: str) -> None:
    """
    Synchronous wrapper used by APScheduler.
    """
    submit_async(send_survey_reminder_async(prompt_ids, date_str, survey_name))


def send_start_links(chat_id: int) -> None:
    """
    Synchronous wrapper used by APScheduler.
    """
    submit_async(send_start_links_async(db_handler.query_open_start_prompts(chat_id)))


def tell_about_excluded_dates() -> None:
    """
    Synchronous wrapper used by APScheduler.
    """
    submit_async(tell_about_excluded_dates_async())


def delete_due_messages() -> None:
    """
    Synchronous wrapper used by APScheduler.
    """
    submit_async(delete_due_messages_async())


# -----------------------------------------------------------------------------
# Telegram handlers
# -----------------------------------------------------------------------------


def get_link_participant_number(chat_id: int) -> str | None:
    """
    Return the number that completes this participant's survey links, or None when the
    feature is disabled.

    Everyone gets a number when they subscribe, also when the links do not contain it, because
    the analysis files need it (see assign_number). It is reused for every later link.
    """
    if not config_handler.config.useParticipantNumbers:
        return None

    return assign_number(chat_id)


def assign_number(chat_id: int) -> str:
    """
    The participant's number; a new one is drawn if the participant has none yet.
    """
    return db_handler.assign_participant_number(chat_id, **config_handler.config.number_settings)


async def send_link(prompt: Prompt, survey: Survey, text: str, bot: Bot, again: bool = False) -> None:
    """
    Sends the link of a prompt to its participant and stores this in the delivery protocol. With 'url: false',
    it is only a message.

    :param survey: the survey whose link is sent. If it is sent instead of the prompt's own survey,
        the link is still deleted like one of that survey.
    :param text: the message above the link
    :param again: True when the participant already had this link and answered "No" to the reminder
    """
    chat_id = prompt.chat_id
    # an alternative survey has no settings for deleting links; those of the planned survey apply
    planned_survey = (survey.is_alternative and config_handler.config.surveys.get(prompt.survey)) or survey
    url = config_handler.get_url(
        survey, prompt.condition, get_link_participant_number(chat_id), prompt.id, prompt.within, prompt.probability)
    db_handler.set_prompt_url(prompt.id, url)

    # start links are sent together, so older links are deleted once before all of them
    if again or prompt.kind != START:
        await delete_links_before_new_link([chat_id], planned_survey, bot=bot)
    msg = await send_tracked_message(
        bot, chat_id, text, survey.link_type, KeyboardBuilder.generate_link_markup(url) if url else None)
    logging.info(SEND_SURVEY.format(survey.describe(), chat_id))

    # the link has arrived, so a database problem must not lead to a second one
    try:
        if again:
            db_handler.set_prompt_resent(prompt.id, msg.message_id)
        else:
            db_handler.set_prompt_sent(prompt.id, msg.message_id, survey.name)
        remember_link(chat_id, msg.message_id, planned_survey)
    except sqlite3.Error as err:
        logging.error("Could not store that %s was sent to %d: %s", survey.describe(), chat_id, err)


async def send_planned_link(prompt: Prompt, survey: Survey, bot: Bot) -> bool:
    """
    Sends the link of a planned date. For a survey with 'randomisation', w is drawn and stored
    first; it decides whether this link, the one of the alternative survey or nothing is sent.

    :return: False when nothing is sent because of the randomisation
    """
    config = config_handler.config
    sent_survey: Survey | None = survey
    if survey.randomisation is not None:
        prompt, is_new = db_handler.draw_within(
            prompt, survey.randomisation.probability_for(prompt.condition), config.randomisationSeed)
        if is_new:
            logging.info(WITHIN_DRAWN.format(
                survey.describe(), prompt.chat_id, prompt.within, format_probability(prompt.probability)))
        sent_survey = config.surveys.survey_for(survey, prompt.within)

    if sent_survey is None:
        db_handler.set_prompt_state([prompt.id], DeliveryState.WITHHELD)
        logging.info(LINK_WITHHELD.format(survey.describe(), prompt.chat_id))
        return False
    await send_link(prompt, sent_survey, sent_survey.message, bot)
    return True


def error_text(err: Exception) -> str:
    """
    The text of an error for the delivery protocol, without the bot token.
    """
    text = f"{type(err).__name__}: {err}"
    return text.replace(config_handler.config.api_token, "<token>")


async def send_tracked_message(
    bot: Bot,
    chat_id: int,
    text: str,
    message_type: str = "MESSAGE",
    reply_markup: InlineKeyboardMarkup | None = None,
) -> Message:
    """
    Send a message and persist its delivery for the operator dashboard.
    """
    if reply_markup is None:
        message = await bot.send_message(chat_id=chat_id, text=text)
    else:
        message = await bot.send_message(
            chat_id=chat_id,
            text=text,
            reply_markup=reply_markup,
        )

    try:
        db_handler.record_outbound_message(chat_id, message.message_id, message_type)
    except sqlite3.Error as err:
        # Tracking is only for the operator dashboard; never let it abort a delivery flow.
        logging.error("Could not record sent message for %d: %s", chat_id, err)
    return message


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handles /start.
    """
    chat_id = update.effective_chat.id
    await send_tracked_message(context.bot, chat_id, config_handler.config.texts.welcome)


async def subscribe(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Handles /subscribe.
    """
    chat_id = update.effective_chat.id
    curr_date = datetime.now()

    if curr_date < config_handler.config.subscription_start_date:
        await subscribe_rejected(
            context,
            chat_id,
            SUBSCRIPTION_EARLY,
            config_handler.config.texts.subscribe_early,
        )
        return ConversationHandler.END

    if curr_date > config_handler.config.subscription_deadline:
        await subscribe_rejected(
            context,
            chat_id,
            SUBSCRIPTION_LATE,
            config_handler.config.texts.subscribe_late,
        )
        return ConversationHandler.END

    if db_handler.is_blocked(chat_id):
        await subscribe_rejected(
            context,
            chat_id,
            SUBSCRIPTION_BLOCKED,
            config_handler.config.texts.unsubscribed_by_team,
        )
        return ConversationHandler.END

    if db_handler.is_already_subscribed(chat_id):
        await subscribe_rejected(
            context,
            chat_id,
            SUBSCRIPTION_ALREADY_SUBSCRIBED,
            config_handler.config.texts.subscribe_already,
        )
        return ConversationHandler.END

    if study_is_full(chat_id):
        await reject_because_study_is_full(context, chat_id)
        return ConversationHandler.END

    logging.info(SUBSCRIPTION_HANDLE.format(chat_id))

    context.user_data[SUBSCRIPTION_ANSWERS] = {}
    context.user_data.pop(CHOSEN_WORKING_DAYS, None)
    return await continue_subscription(context, chat_id)


async def subscribe_again(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Handles /subscribe while a question is open: it stops a change, but not a subscription.
    """
    if CHANGED_SETTING not in context.user_data:
        return await subscribe_wakeup_time_fallback(update, context)
    forget_questions(context)
    return await subscribe(update, context)


def forget_questions(context: ContextTypes.DEFAULT_TYPE) -> dict[int, object]:
    """
    Ends a subscription or a change.

    :return: the answers: question (state) -> answer
    """
    context.user_data.pop("subscribe_state", None)
    context.user_data.pop(CHANGED_SETTING, None)
    context.user_data.pop(CHANGE_QUESTION, None)
    context.user_data.pop(CHOSEN_WORKING_DAYS, None)
    return context.user_data.pop(SUBSCRIPTION_ANSWERS, {})


def study_is_full(chat_id: int) -> bool:
    """
    True if 'maxParticipants' other people have already subscribed. Those who unsubscribed count
    too, and can subscribe again.
    """
    limit = config_handler.config.maxParticipants
    return (
        limit is not None
        and not db_handler.is_participant(chat_id)
        and db_handler.count_other_participants(chat_id) >= limit
    )


async def reject_because_study_is_full(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
    await subscribe_rejected(
        context, chat_id, SUBSCRIPTION_LIMIT_REACHED, config_handler.config.texts.subscribe_max_participants)


def next_question(answers: dict[int, object]) -> int | None:
    """
    The next question of the subscription that this study needs, or None when all are answered.
    """
    config = config_handler.config
    questions = (
        (TIMEZONE_STATE, config.useTimeZoneCalculation),
        (TIME_STATE, config.asks_wakeup_time),
        (WORKING_DAYS_STATE, config.surveys.uses_working_days),
        (WORK_START_STATE, config.surveys.uses_work_start),
    )
    return next((state for state, needed in questions if needed and state not in answers), None)


async def continue_subscription(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> int:
    """
    Asks the next question of the subscription, or completes the subscription after the last one.
    A change has only one question.
    """
    if CHANGED_SETTING in context.user_data:
        await complete_change(context, chat_id)
        return ConversationHandler.END
    state = next_question(context.user_data.get(SUBSCRIPTION_ANSWERS, {}))
    if state is not None:
        return await ask_question(context, chat_id, state)
    await complete_subscription(context, chat_id)
    return ConversationHandler.END


async def ask_question(context: ContextTypes.DEFAULT_TYPE, chat_id: int, state: int) -> int:
    """
    Asks a question of the subscription. The bot adds the expected format to the text.
    """
    texts = config_handler.config.texts
    asked_at = datetime.now()
    now = TimeUtil.format_local_time(asked_at)
    timezone_format = TIMEZONE_FORMATS[config_handler.config.language].format(now)
    log_msg, text = {
        TIMEZONE_STATE: (SUBSCRIPTION_TIMEZONE, f"{texts.subscribe_timezone_confirm}\n{now}"),
        TIMEZONE_INPUT_STATE: (SUBSCRIPTION_TIMEZONE, f"{texts.subscribe_timezone} {timezone_format}"),
        TIME_STATE: (SUBSCRIPTION_TIME_CALC, f"{texts.subscribe_wakeup_time} (HH:MM)\n{texts.wakeup_time_example}".rstrip()),
        WORKING_DAYS_STATE: (SUBSCRIPTION_WORKING_DAYS, texts.subscribe_working_days),
        WORK_START_STATE: (SUBSCRIPTION_WORK_START, f"{texts.subscribe_work_start} (HH:MM)\n{texts.work_start_example}".rstrip()),
    }[state]
    context.user_data["subscribe_state"] = state
    buttons = None
    choices: dict[str, str] = {}
    if state == WORKING_DAYS_STATE:
        buttons = working_days_markup(context)
    elif state == TIMEZONE_STATE:
        choices[f"{TIMEZONE_DATA}yes_{int(asked_at.timestamp())}"] = texts.timezone_yes
        choices[f"{TIMEZONE_DATA}no_{int(asked_at.timestamp())}"] = texts.timezone_no
    if CHANGED_SETTING in context.user_data and state != WORKING_DAYS_STATE:
        choices[CHANGE_CANCEL] = texts.change_cancel
    if choices:
        buttons = KeyboardBuilder.generate_choice_markup(choices)
    message_id = await subscribe_ask(context, chat_id, log_msg, text, buttons)
    if CHANGED_SETTING in context.user_data:
        context.user_data[CHANGE_QUESTION] = message_id
    return state


async def repeat_question(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
    """
    Asks the current question of a subscription again, if something else came in between.
    """
    if "subscribe_state" in context.user_data:
        await ask_question(context, chat_id, context.user_data["subscribe_state"])


def working_days_markup(context: ContextTypes.DEFAULT_TYPE) -> InlineKeyboardMarkup:
    """
    The buttons for the working days, with a check mark at the days chosen so far.
    """
    texts = config_handler.config.texts
    markup = KeyboardBuilder.generate_weekday_markup(
        split_weekday_names(texts.weekday_names),
        context.user_data.get(CHOSEN_WORKING_DAYS, ()),
        texts.working_days_done,
        WORKING_DAYS_DATA,
    )
    if CHANGED_SETTING not in context.user_data:
        return markup
    return InlineKeyboardMarkup([
        *markup.inline_keyboard, [InlineKeyboardButton(texts.change_cancel, callback_data=CHANGE_CANCEL)]])


async def subscribe_rejected(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    log_msg: str,
    usr_msg: str,
) -> None:
    """
    Tells the user that subscription was rejected.
    """
    logging.info(SUBSCRIPTION_REJECTED.format(chat_id, log_msg))
    msg = await send_tracked_message(context.bot, chat_id, usr_msg)
    db_handler.insert_message_id(chat_id, msg.message_id, NOTICE_TYPE, minutes_from_now(NOTICE_DELETE_MINUTES))


async def subscribe_ask(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    log_msg: str,
    usr_msg: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> int:
    """
    Sends the next subscription question.

    :return: the ID of the message
    """
    logging.debug(SUBSCRIPTION_ASK.format(chat_id, log_msg))
    msg = await send_tracked_message(context.bot, chat_id, usr_msg, reply_markup=reply_markup)
    db_handler.insert_message_id(chat_id, msg.message_id, SurveyType.SUBSCRIBE, subscription_question_delete_time())
    return msg.message_id


def remember_subscribe_answer(update: Update) -> None:
    """
    Remembers a participant's answer to a subscription question, valid or not, so it is
    deleted together with the questions.
    """
    db_handler.insert_message_id(
        update.effective_chat.id,
        update.effective_message.message_id,   # a corrected (edited) message is an answer, too
        SurveyType.SUBSCRIBE,
        subscription_question_delete_time(),
    )


async def delete_subscribe_messages(chat_id: int) -> None:
    """
    Deletes the subscription questions and answers of a participant once the last answer
    arrived, if 'deleteSubscriptionSetupMessages' is switched on.
    """
    if config_handler.config.deleteSubscriptionSetupMessages:
        await delete_tracked_messages(db_handler.get_tracked_messages([chat_id], SurveyType.SUBSCRIBE))


async def error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Logs errors caused by updates.
    """
    if is_connection_error(context.error):
        if not isinstance(update, Update) or update.effective_chat is None:
            logging.debug("Could not ask Telegram for new messages: %s", context.error)   # see ConnectionWatch
        else:
            logging.warning(ANSWER_NOT_SENT.format(update.effective_chat.id, context.error))
        return
    if isinstance(context.error, Conflict):
        second_bot_watch.conflict(context.error)
        return
    logging.error("Update %s caused error %s", update, context.error)


async def answer_command_in_group(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handles commands in a group. There, everybody could see the survey links, and all members together
    would be one participant. A group that subscribed in v3.0.0 can still unsubscribe.
    """
    command = update.effective_message.text.lower()
    if command.startswith("/unsubscribe") and db_handler.is_already_subscribed(update.effective_chat.id):
        await unsubscribe(update, context)
        return
    await update.effective_message.reply_text(
        GROUP_COMMAND_ANSWERS[config_handler.config.language].format(context.bot.username))


async def confirm_timezone(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Handles the buttons below the time of the computer: "Yes" means that the participant's clock shows
    the same time, after "No" the participant types the date and time.
    """
    query = update.callback_query
    chat_id = update.effective_chat.id
    texts = config_handler.config.texts
    await confirm_tap(query)

    answer, asked_at = query.data.removeprefix(TIMEZONE_DATA).split("_")
    if answer == "no":
        await edit_question(query, text=f"{query.message.text}\n→ {texts.timezone_no}")
        return await ask_question(context, chat_id, TIMEZONE_INPUT_STATE)

    if datetime.now().timestamp() - int(asked_at) > TIMEZONE_QUESTION_SECONDS:
        # In another time zone, a clock may show the time of the question by now.
        await edit_question(query, reply_markup=None)
        return await ask_question(context, chat_id, TIMEZONE_STATE)

    await edit_question(query, text=f"{query.message.text}\n→ {texts.timezone_yes}")
    return await store_time_offset(context, chat_id, 0)


async def subscribe_timezone(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Handles the date and time on the participant's clock, typed after "No" or instead of a button.
    Asks again if this is no date and time, or none that is possible anywhere in the world right now.
    """
    chat_id = update.effective_chat.id
    remember_subscribe_answer(update)
    local_time = TimeUtil.parse_local_time(update.effective_message.text)
    offset = None if local_time is None else TimeUtil.get_time_offset(local_time)
    if offset is None or abs(offset) > MAX_TIME_OFFSET_SECONDS:
        return await ask_question(context, chat_id, context.user_data["subscribe_state"])
    return await store_time_offset(context, chat_id, offset)


async def store_time_offset(context: ContextTypes.DEFAULT_TYPE, chat_id: int, offset: int) -> int:
    """
    Stores how many seconds the participant's clock is ahead of the computer's and goes on.
    """
    if CHANGED_SETTING not in context.user_data:   # else the planned links move as well, see complete_change
        logging.info(SUBSCRIPTION_TIMEZONE_DELTA.format(chat_id, offset))
        db_handler.insert_time_offset(chat_id, offset)

    context.user_data.setdefault(SUBSCRIPTION_ANSWERS, {})[TIMEZONE_STATE] = offset
    return await continue_subscription(context, chat_id)


async def subscribe_wakeup_time(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Handles the user's wakeup time.
    """
    chat_id = update.effective_chat.id
    remember_subscribe_answer(update)
    wakeup_time: time = TimeUtil.get_time_from_str(update.effective_message.text)
    logging.info(SUBSCRIPTION_WAKEUP_TIME.format(chat_id, wakeup_time))
    context.user_data.setdefault(SUBSCRIPTION_ANSWERS, {})[TIME_STATE] = wakeup_time
    return await continue_subscription(context, chat_id)


async def subscribe_work_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Handles the time at which the user usually starts work.
    """
    chat_id = update.effective_chat.id
    remember_subscribe_answer(update)
    work_start: time = TimeUtil.get_time_from_str(update.effective_message.text)
    logging.info(SUBSCRIPTION_GOT_WORK_START.format(chat_id, work_start))
    context.user_data.setdefault(SUBSCRIPTION_ANSWERS, {})[WORK_START_STATE] = work_start
    return await continue_subscription(context, chat_id)


async def subscribe_working_days(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Handles the buttons for the working days: a tap on a day adds or removes its check mark, and
    the last button finishes the question.
    """
    query = update.callback_query
    chat_id = update.effective_chat.id
    texts = config_handler.config.texts
    chosen: set[int] = context.user_data.setdefault(CHOSEN_WORKING_DAYS, set())
    button = query.data.removeprefix(WORKING_DAYS_DATA)

    if button.isdigit():
        chosen ^= {int(button)}
        await confirm_tap(query)
        await edit_question(query, reply_markup=working_days_markup(context))
        return WORKING_DAYS_STATE

    if not chosen:
        await confirm_tap(query, texts.working_days_missing, show_alert=True)
        return WORKING_DAYS_STATE

    await confirm_tap(query)
    names = format_weekdays(chosen, split_weekday_names(texts.weekday_names), ", ")
    await edit_question(query, text=f"{texts.subscribe_working_days}\n✅ {names}")
    logging.info(SUBSCRIPTION_GOT_WORKING_DAYS.format(chat_id, format_weekdays(chosen)))
    context.user_data.setdefault(SUBSCRIPTION_ANSWERS, {})[WORKING_DAYS_STATE] = sorted(chosen)
    del context.user_data[CHOSEN_WORKING_DAYS]
    return await continue_subscription(context, chat_id)


async def edit_question(query: CallbackQuery, text: str | None = None,
                        reply_markup: InlineKeyboardMarkup | None = None) -> None:
    """
    Changes the buttons of a question, or replaces it with a text without buttons. The answer
    counts even if this does not work, e.g. because the same button was tapped twice.
    """
    try:
        if text is None:
            await query.edit_message_reply_markup(reply_markup)
        else:
            await query.edit_message_text(text)
    except TelegramError as err:
        logging.debug("Could not change a question: %s", err)


async def restart_subscription(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Handles a button of a subscription that is not running any more, e.g. because the bot was
    restarted: the subscription begins again, or the question for a new value is asked again.
    After the subscription, nothing happens; a button was tapped twice then.
    """
    await confirm_tap(update.callback_query)
    if db_handler.is_already_subscribed(update.effective_chat.id):
        is_time_zone = update.callback_query.data.startswith(TIMEZONE_DATA)
        config = config_handler.config
        can_change = config.participantChanges.timeZone if is_time_zone else config.can_change_working_days
        if can_change and was_asked_before_restart(update.callback_query):
            await edit_question(update.callback_query, reply_markup=None)
            return await (change_time_zone if is_time_zone else change_working_days)(update, context)
        return ConversationHandler.END
    await edit_question(update.callback_query, reply_markup=None)
    return await subscribe(update, context)


def was_asked_before_restart(query: CallbackQuery) -> bool:
    """
    True for a button of a question that the bot asked before it was started.
    """
    is_time_zone = query.data.startswith(TIMEZONE_DATA)
    asked_at = int(query.data.rpartition("_")[2]) if is_time_zone else query.message.date.timestamp()
    return asked_at < int(BOT_STARTED_AT.timestamp())


async def ignore_old_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handles a button of a question that is already answered, e.g. because it was tapped twice.
    """
    await confirm_tap(update.callback_query)


async def complete_subscription(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
    """
    Subscribes a participant who has answered all questions: plans all surveys and sends the links
    of the start surveys, in the order of the config.
    """
    answers = forget_questions(context)
    if answers:
        await delete_subscribe_messages(chat_id)

    if study_is_full(chat_id):  # someone else was faster while this person answered the questions
        await reject_because_study_is_full(context, chat_id)
        return

    config = config_handler.config
    assign_number(chat_id)
    condition = config_handler.get_condition() if config.conditions is None else draw_condition(chat_id)
    wakeup_time: time | None = answers.get(TIME_STATE)

    work_start: time | None = answers.get(WORK_START_STATE)
    working_days: list[int] | None = answers.get(WORKING_DAYS_STATE)

    db_handler.register_participant(
        chat_id,
        condition,
        wakeup_time.strftime("%H:%M") if wakeup_time else None,
        format_weekdays(working_days) if working_days else None,
        work_start.strftime("%H:%M") if work_start else None,
    )
    prompts = db_handler.add_start_prompts(chat_id, [survey.name for survey in config.surveys.start], condition)
    schedule_util.add_new_subscriber(
        chat_id, condition, send_notification_broadcast, wakeup_time, work_start, working_days)

    logging.info(SUBSCRIPTION_FINISHED.format(chat_id))
    await delete_links_before_new_link([chat_id], None, bot=context.bot)
    await send_start_links_async(prompts, context.bot)


def draw_condition(chat_id: int) -> int:
    """
    The condition of a participant in a study with the block 'conditions': drawn at the first
    subscription, the same at every later one.
    """
    config = config_handler.config
    condition, block, is_new = db_handler.draw_condition(
        chat_id, config.conditions.count, config.conditions.blockSize)
    number = config.condition_number(condition)
    if is_new:
        logging.info(CONDITION_ASSIGNED.format(number, chat_id, "-" if block is None else block))
    else:
        logging.info(CONDITION_KEPT.format(chat_id, number))
    return condition


async def subscribe_wakeup_time_fallback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Fallback handler for invalid subscription conversation input: asks the question again.
    """
    remember_subscribe_answer(update)
    return await ask_question(context, update.effective_chat.id, context.user_data["subscribe_state"])


async def change_wakeup_time(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Handles /wakeup.
    """
    return await start_change(update, context, WAKEUP_TIME, TIME_STATE)


async def change_working_days(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Handles /workingdays.
    """
    return await start_change(update, context, WORKING_DAYS, WORKING_DAYS_STATE)


async def change_work_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Handles /workstart.
    """
    return await start_change(update, context, WORK_START, WORK_START_STATE)


async def change_time_zone(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Handles /timezone.
    """
    return await start_change(update, context, TIME_ZONE, TIMEZONE_STATE)


async def start_change(update: Update, context: ContextTypes.DEFAULT_TYPE, setting: str, state: int) -> int:
    """
    Asks for the new value of a setting, with the same question as at the subscription.
    """
    chat_id = update.effective_chat.id
    if "subscribe_state" in context.user_data and CHANGED_SETTING not in context.user_data:
        return await subscribe_wakeup_time_fallback(update, context)   # in the middle of the subscription
    if not db_handler.is_already_subscribed(chat_id):
        forget_questions(context)
        await send_tracked_message(context.bot, chat_id, config_handler.config.texts.survey_not_subscribed)
        return ConversationHandler.END
    context.user_data[CHANGED_SETTING] = setting
    context.user_data[SUBSCRIPTION_ANSWERS] = {}
    if setting == WORKING_DAYS:   # the present days already have a check mark
        context.user_data[CHOSEN_WORKING_DAYS] = set(db_handler.get_working_days(chat_id) or ())
    return await ask_question(context, chat_id, state)


async def cancel_change(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int | None:
    """
    Handles the button "Cancel" below the question for a new value.
    """
    query = update.callback_query
    await confirm_tap(query)
    try:
        await query.delete_message()
    except TelegramError:   # older than 48 hours
        await edit_question(query, reply_markup=None)
    if "subscribe_state" in context.user_data and CHANGED_SETTING not in context.user_data:
        return None   # the button of an old question, during a new subscription
    forget_questions(context)
    return ConversationHandler.END


async def complete_change(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
    """
    Stores the new value and moves the links that are still to come.
    """
    texts = config_handler.config.texts
    setting = context.user_data[CHANGED_SETTING]
    question = context.user_data.get(CHANGE_QUESTION)
    answers = forget_questions(context)
    if config_handler.config.deleteSubscriptionSetupMessages:
        await delete_subscribe_messages(chat_id)
    else:   # "Cancel" would have no effect any more
        try:
            await context.bot.edit_message_reply_markup(chat_id=chat_id, message_id=question, reply_markup=None)
        except TelegramError as err:   # e.g. because a tap on "Yes" already removed the buttons
            logging.debug("Could not change a question: %s", err)
    if not db_handler.is_already_subscribed(chat_id):   # unsubscribed in the meantime
        await send_tracked_message(context.bot, chat_id, texts.survey_not_subscribed)
        return

    if setting == WAKEUP_TIME:
        wakeup_time: time = answers[TIME_STATE]
        schedule_util.change_wakeup_time(chat_id, wakeup_time, send_notification_broadcast)
        text = f"{texts.wakeup_time_changed}\n{wakeup_time.strftime('%H:%M')}"
    elif setting == WORK_START:
        work_start: time = answers[WORK_START_STATE]
        schedule_util.change_work_start(chat_id, work_start, send_notification_broadcast)
        text = f"{texts.work_start_changed}\n{work_start.strftime('%H:%M')}"
    elif setting == WORKING_DAYS:
        working_days: list[int] = answers[WORKING_DAYS_STATE]
        schedule_util.change_working_days(chat_id, working_days, send_notification_broadcast)
        text = f"{texts.working_days_changed}\n{format_weekdays(working_days, split_weekday_names(texts.weekday_names), ', ')}"
    else:
        schedule_util.change_time_offset(chat_id, answers[TIMEZONE_STATE], send_notification_broadcast)
        local_time = TimeUtil.participant_now(db_handler.get_time_offset(chat_id))
        text = f"{texts.time_zone_changed}\n{TimeUtil.format_local_time(local_time)}"
    await send_tracked_message(context.bot, chat_id, text)


async def unsubscribe(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handles /unsubscribe.
    """
    chat_id = update.effective_chat.id
    logging.info(UNSUBSCRIBE.format(chat_id))
    db_handler.unsubscribe(chat_id)
    await send_tracked_message(context.bot, chat_id, config_handler.config.texts.unsubscribe)


def problem_button(update: Update) -> InlineKeyboardMarkup | None:
    """
    The button to report a technical problem, if the study has it. Not in groups.
    """
    if problem_reports is None or update.effective_chat.type != Chat.PRIVATE:
        return None
    return problem_reports.report_markup()


async def answer_unknown_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Answers messages the bot does not understand, e.g. a question of a participant.

    Participants may write something personal, so the log never contains the message. That is
    also why errors are handled here: the general error handler logs the whole update.
    """
    chat_id = update.effective_chat.id
    logging.info(UNKNOWN_MESSAGE.format(chat_id))
    try:
        await send_tracked_message(
            context.bot, chat_id, config_handler.config.texts.unknown_message, reply_markup=problem_button(update))
    except TelegramError as err:
        logging.warning(UNKNOWN_MESSAGE_NOT_ANSWERED.format(chat_id, err))


async def send_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handles /help.
    """
    chat_id = update.effective_chat.id
    config = config_handler.config
    help_text = config.help.help_text

    if config.surveys.survey_command is not None:
        help_text += config.help.surveyCommandHelp
    for command in CHANGE_COMMANDS:
        if command in available_commands():
            help_text += f"\n/{command} - {COMMAND_DESCRIPTIONS[config.language][command]}"
    if problem_reports is not None:
        help_text += f"\n/{PROBLEM_COMMAND} - {config.texts.problem_button}"
    if chat_id in config.analysisExport.adminIds:   # in a private chat, this is also the ID of the person
        help_text += EXPORT_COMMAND_HELP[config.language]

    await send_tracked_message(context.bot, chat_id, help_text, reply_markup=problem_button(update))


async def send_survey(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handles /survey.
    Sends the survey_reply message from the config file and the link of the daily survey
    with 'surveyCommand: true' to the user.
    """
    chat_id = update.effective_chat.id
    survey = config_handler.config.surveys.survey_command

    try:
        condition = db_handler.get_condition(chat_id)
    except LookupError:
        await send_tracked_message(
            context.bot,
            chat_id,
            config_handler.config.texts.survey_not_subscribed,
        )
        return

    prompt = db_handler.add_requested_prompt(chat_id, survey.name, condition)
    try:
        await send_link(prompt, survey, config_handler.config.texts.survey_reply, context.bot)
    except TelegramError as err:
        db_handler.set_prompt_state([prompt.id], DeliveryState.FAILED, error_text(err))
        raise


async def send_analysis_files(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handles /export of the people named in 'analysisExport.adminIds', and in the group of the study team
    with 'studyGroup.dataExport': sends the files for the data analysis as a ZIP file.
    """
    chat_id = update.effective_chat.id
    logging.info(ANALYSIS_EXPORT_REQUESTED.format(chat_id))
    # in a thread, so the bot stays responsive while a large study is read
    name = f"study-data_{datetime.now():%Y-%m-%d_%H-%M}.zip"
    content = await asyncio.to_thread(AnalysisExporter(db_handler, config_handler.config).zip_file)
    await context.bot.send_document(chat_id=chat_id, document=content, filename=name)


async def handle_reminder_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handles the Yes/No buttons of a reminder. "No" sends the survey link again.
    """
    query = update.callback_query
    await confirm_tap(query)

    chat_id = update.effective_chat.id
    callback_code = query.data.split("+")
    message_id = query.message.message_id

    # the answer must still work when the question can no longer be deleted (e.g. after 48 hours)
    await delete_tracked_messages([(chat_id, message_id, None)], bot=context.bot)

    answer = {ER_YES: "yes", ER_NO: "no"}.get(callback_code[0])
    if answer is None:
        return

    try:
        prompt = find_reminded_prompt(chat_id, callback_code[1:])
        # the same link again, also if it was the one of an alternative survey
        survey = config_handler.config.surveys.get(prompt.sent_survey or prompt.survey)
        if survey is None:
            raise LookupError(callback_code)
    except LookupError:
        # a reminder of a survey that no longer runs for this participant (unsubscribed or
        # a new survey was started): no link of the old survey is sent any more
        if answer == "no":
            logging.info(REMINDER_ANSWER_OUTDATED.format(chat_id, "+".join(callback_code[1:])))
        return

    db_handler.set_reminder_answer(chat_id, prompt.id, answer)
    if answer == "no":
        await send_link(prompt, survey, survey.message, context.bot, again=True)


def find_reminded_prompt(chat_id: int, callback_code: list[str]) -> Prompt:
    """
    The prompt whose reminder was answered.

    :param callback_code: what the buttons of the question say: the prompt ID, or the reminder date
        and the survey in questions sent by v3.0.0. Even older ones carry only the date.
    :raises LookupError: when the prompt does not belong to a running survey of this participant
    """
    if len(callback_code) == 1 and callback_code[0].isdigit():
        return db_handler.get_prompt_of_running_subscription(chat_id, int(callback_code[0]))
    if len(callback_code) == 2:
        return db_handler.get_prompt_by_reminder(chat_id, *callback_code)
    raise LookupError(callback_code)


# -----------------------------------------------------------------------------
# Async implementations for scheduled/background actions
# -----------------------------------------------------------------------------


async def send_notification_broadcast_async(survey_name: str, job_id: str, date_str: str) -> None:
    """
    Sends a survey link with the survey's message to all participants scheduled for a date who
    have not received it yet. Those who cannot be reached are tried again later.
    """
    remove_job_from_scheduler(job_id)

    survey = config_handler.config.surveys.get(survey_name)
    if survey is None:
        logging.warning(SURVEY_NOT_IN_CONFIG.format(date_str, survey_name))
        return

    deadline = survey_deadline(datetime.strptime(date_str, SURVEY_DATE_FORMAT), survey, config_handler.config)
    prompts = schedule_util.skip_excluded(
        db_handler.query_open_prompts(date_str, survey.survey_type, survey.name), survey.describe(), date_str)

    async def send(prompt: Prompt) -> bool:
        return await send_planned_link(prompt, survey, application.bot)

    sent, waiting, retry_seconds, problem = await deliver(prompts, send, deadline, survey.describe(), store_link_state)

    if sent and survey.reminder.enabled:
        schedule_util.schedule_reminder(send_survey_reminder, survey, [prompt.id for prompt in sent])

    if waiting:
        # the next attempt reads the prompts that are still open from the database
        retry_id = f"{date_str} {survey.name} retry"
        retry_or_give_up(
            waiting, len(prompts), retry_seconds, problem, deadline, survey.describe(), date_str, store_link_state,
            send_notification_broadcast, [survey.name, retry_id, date_str], retry_id,
        )


async def tell_about_excluded_dates_async() -> None:
    """
    Sends the message of 'excludedDates' to everybody for whom it is due. Those who cannot be reached now are
    tried again a minute later, until midnight.
    """
    if excluded_dates_lock.locked():
        return   # still at it
    async with excluded_dates_lock:
        now = datetime.now()
        for day, prompts in schedule_util.due_excluded_date_messages(now).items():
            message_type = excluded_date_type(day)

            async def send(prompt: Prompt) -> None:
                await send_tracked_message(
                    application.bot, prompt.chat_id, config_handler.config.excludedDates.message, message_type)
                told_about_excluded_dates.add((day, prompt.chat_id))   # also if it could not be stored

            def store_state(prompts: list[Prompt], state: DeliveryState, _: str | None = None) -> None:
                if state == DeliveryState.FAILED:   # e.g. the bot is blocked
                    told_about_excluded_dates.update((day, prompt.chat_id) for prompt in prompts)

            people = [prompt for prompt in prompts if (day, prompt.chat_id) not in told_about_excluded_dates]
            sent, *_ = await deliver(people, send, now + timedelta(seconds=EXCLUDED_DATES_ROUND_SECONDS),
                                     f"the message about the excluded date {day}", store_state)
            if sent:
                logging.info(EXCLUDED_DATE_TOLD.format(len(sent), day))


async def send_start_links_async(prompts: list[Prompt], bot: Bot | None = None) -> None:
    """
    Sends start links to a participant, in the order of the config. After a network problem, the
    links that have not arrived yet are tried again later.

    :param prompts: the start links that are still to be sent, all of the same participant
    """
    surveys = {survey.name: survey for survey in config_handler.config.surveys.start}
    prompts = [prompt for prompt in prompts if prompt.survey in surveys]
    if not prompts:
        return  # unsubscribed in the meantime

    async def send(prompt: Prompt) -> None:
        survey = surveys[prompt.survey]
        await send_link(prompt, survey, survey.message, bot or application.bot)
        if survey.reminder.enabled:
            schedule_util.schedule_reminder(send_survey_reminder, survey, [prompt.id])

    chat_id = prompts[0].chat_id
    deadline = reminder_deadline(datetime.strptime(prompts[0].date, SURVEY_DATE_FORMAT), config_handler.config)
    _, waiting, retry_seconds, problem = await deliver(
        prompts, send, deadline, "the start links", store_link_state, in_order=True)
    if waiting:
        retry_or_give_up(
            waiting, 1, retry_seconds, problem, deadline, "start links", prompts[0].date, store_link_state,
            send_start_links, [chat_id], start_links_job_id(chat_id),
        )


async def deliver(
    prompts: list[Prompt],
    send: Callable[[Prompt], Awaitable[bool | None]],
    deadline: datetime,
    what: str,
    store_state: Callable[[list[Prompt], DeliveryState, str | None], None],
    in_order: bool = False,
) -> tuple[list[Prompt], list[Prompt], float, str]:
    """
    Sends the links or reminders of several prompts and stores for each if it was not sent.

    One participant's problem never stops the others. Participants who could not be reached
    because of a temporary problem (network, Telegram's rate limit, database) stay open. The
    round ends early when Telegram asks to wait, when several participants in a row fail
    because of the network, or at the deadline.

    :param send: sends the message of one prompt and stores that it was sent. False as a result means
        that there was nothing to send to this participant.
    :param deadline: nothing is sent after this time
    :param what: what is sent, for the log
    :param store_state: stores the state and the error text of prompts that were not sent
    :param in_order: the prompts are the start links of one participant: none is sent before the
        ones in front of it
    :return: prompts that were sent, prompts still waiting, seconds until the next attempt, and why the
        last one of them is waiting
    """
    sent: list[Prompt] = []
    waiting: list[Prompt] = []
    network_errors = 0
    problem = "not enough time"

    for index, prompt in enumerate(prompts):
        chat_id = prompt.chat_id
        if (
            network_errors >= NETWORK_ERRORS_BEFORE_PAUSE
            or datetime.now() > deadline
            or (in_order and waiting)
        ):
            return sent, waiting + prompts[index:], SEND_RETRY_SECONDS, problem
        try:
            if await send(prompt) is False:
                continue
        except RetryAfter as err:
            logging.warning("Telegram asks the bot to send more slowly: %s", err)
            store_state([prompt], DeliveryState.OPEN, error_text(err))
            seconds = err.retry_after
            if isinstance(seconds, timedelta):
                seconds = seconds.total_seconds()
            return sent, waiting + prompts[index:], max(seconds + 1, SEND_RETRY_SECONDS), error_text(err)
        except (sqlite3.Error, RuntimeError) as err:
            logging.error("Can't send %s to %d because of a database problem: %s", what, chat_id, err)
            waiting.append(prompt)
            problem = "database problem"
            continue
        except LookupError as err:  # e.g. the number of conditions was reduced during the study
            logging.error("Can't send %s to %d, because it does not fit the config any more: %s", what, chat_id, err,
                          extra=TOLD_TO_GROUP)
            store_state([prompt], DeliveryState.FAILED, error_text(err))
            continue
        except NetworkError as err:
            if not isinstance(err, BadRequest):  # Telegram's library counts it as a network error
                logging.debug("Network error while sending %s to %d: %s", what, chat_id, err)
                problem = error_text(err)
                store_state([prompt], DeliveryState.OPEN, error_text(err))
                waiting.append(prompt)
                network_errors += 1
                continue
            logging.error("Telegram refused %s for %d: %s", what, chat_id, err, extra=TOLD_TO_GROUP)
            store_state([prompt], DeliveryState.FAILED, error_text(err))
        except Forbidden as err:
            logging.error("Can't send %s to %d because the bot is blocked or forbidden: %s", what, chat_id, err,
                          extra=TOLD_TO_GROUP)
            store_state([prompt], DeliveryState.FAILED, error_text(err))
        except TelegramError as err:
            logging.error("Telegram error while sending %s to %d: %s", what, chat_id, err, extra=TOLD_TO_GROUP)
            store_state([prompt], DeliveryState.FAILED, error_text(err))
        else:
            sent.append(prompt)

        network_errors = 0

    return sent, waiting, SEND_RETRY_SECONDS, problem


def store_link_state(prompts: list[Prompt], state: DeliveryState, error: str | None = None) -> None:
    try:
        db_handler.set_prompt_state([prompt.id for prompt in prompts], state, error)
    except sqlite3.Error as err:  # must not stop the messages to the other participants
        logging.error("Could not store the state '%s' of the prompts %s: %s", state.value, prompts, err)


def store_reminder_state(prompts: list[Prompt], state: DeliveryState, error: str | None = None) -> None:
    if state == DeliveryState.OPEN:
        return  # still planned, nothing to store
    try:
        db_handler.set_reminder_state([prompt.id for prompt in prompts], state)
    except sqlite3.Error as err:
        logging.error("Could not store the state '%s' of the reminders of %s: %s", state.value, prompts, err)


def retry_or_give_up(
    waiting: list[Prompt],
    recipient_count: int,
    retry_seconds: float,
    problem: str,
    deadline: datetime,
    what: str,
    date_str: str,
    store_state: Callable[[list[Prompt], DeliveryState], None],
    exec_function: Callable,
    args: list,
    job_id: str,
) -> None:
    """
    Plans the next attempt for prompts that could not be sent, or marks them as missed when the
    next attempt would be after the deadline.

    A delay is reported once, not at every attempt.

    :param recipient_count: the participants to whom it is sent, for the log
    :param problem: why they are waiting, for the log
    :param what: what is sent and date_str: when it was planned, for the log
    """
    chat_ids = dict.fromkeys(prompt.chat_id for prompt in waiting)
    if datetime.now() + timedelta(seconds=retry_seconds) <= deadline:
        if (job_id, date_str) in delayed_dates:
            logging.debug(SEND_RETRY.format(
                what, date_str, len(chat_ids), recipient_count, problem, round(retry_seconds)))
        else:
            delayed_dates.add((job_id, date_str))
            logging.warning(SEND_DELAYED.format(
                what, date_str, len(chat_ids), recipient_count, problem, deadline.strftime("%H:%M")))
        schedule_util.schedule_retry(exec_function, retry_seconds, args, job_id)
        return

    logging.error(SEND_MISSED.format(
        what, date_str, len(chat_ids), config_handler.config.maxSendDelayMinutes,
        ", ".join(map(str, chat_ids))), extra=TOLD_TO_GROUP)
    store_state(waiting, DeliveryState.MISSED)


def remember_link(chat_id: int, message_id: int, survey: Survey) -> None:
    """
    Remember a sent survey link, so a deletion setting can remove it later. Daily and end links
    are always remembered; start links only when a deletion setting applies to them.
    """
    if (
        survey.survey_type != SurveyType.SUBSCRIBE
        or survey.linkDeletion.any
        or config_handler.config.deleteOldLinksBeforeNewLink
    ):
        db_handler.insert_message_id(chat_id, message_id, survey.link_type, link_delete_time(survey))


async def delete_links_before_new_link(chat_ids: list[int], survey: Survey | None, bot: Bot | None = None) -> None:
    """
    Deletes the links a new survey link replaces, right before it is sent: all survey links
    of the participants with deleteOldLinksBeforeNewLink, otherwise the previous links of the
    same survey with its 'linkDeletion.deleteAtNewLink'.

    :param survey: the survey of the new link; None for the start links sent at subscription
    """
    if config_handler.config.deleteOldLinksBeforeNewLink:
        link_types = [*config_handler.config.surveys.link_types, *LEGACY_SURVEY_LINK_TYPES]
    elif survey is not None and survey.linkDeletion.deleteAtNewLink:
        link_types = [survey.link_type]
    else:
        return

    await delete_tracked_messages(
        [message for link_type in link_types for message in db_handler.get_tracked_messages(chat_ids, link_type)],
        bot=bot,
    )


def link_delete_time(survey: Survey) -> datetime | None:
    """
    When a link of the survey sent now is to be deleted by its delay or at the subscription
    deadline, or None.
    """
    deletion = survey.linkDeletion
    delete_times = []
    if deletion.deleteDelayMinutes:
        delete_times.append(minutes_from_now(deletion.deleteDelayMinutes))
    if deletion.deleteAtSubscriptionDeadline:
        delete_times.append(config_handler.config.subscription_deadline)
    return min(delete_times, default=None)


def remove_job_from_scheduler(job_id: str) -> None:
    """
    Removes a job from APScheduler if it still exists.
    """
    try:
        scheduler.remove_job(job_id)
    except JobLookupError:
        logging.debug("Job with id " + job_id + " not rescheduled")


async def send_survey_reminder_async(prompt_ids: list[int], date_str: str, survey_name: str) -> None:
    """
    Sends the reminder question of a survey with Yes/No buttons. Participants who cannot be
    reached are tried again later.

    :param prompt_ids: the prompts the reminder was planned for; participants who unsubscribed
        since then get no reminder
    """
    survey = config_handler.config.surveys.get(survey_name)
    if survey is None:
        logging.warning(SURVEY_NOT_IN_CONFIG.format(date_str, survey_name))
        return

    prompts = db_handler.query_open_reminders(prompt_ids)
    if len(prompts) < len(prompt_ids):
        logging.info(REMINDER_NOT_NEEDED.format(survey.describe(), len(prompt_ids) - len(prompts)))

    async def send(prompt: Prompt) -> None:
        texts = config_handler.config.texts
        buttons = [
            InlineKeyboardButton(text=texts.reminderYes, callback_data=f"{ER_YES}+{prompt.id}"),
            InlineKeyboardButton(text=texts.reminderNo, callback_data=f"{ER_NO}+{prompt.id}"),
        ]
        markup = InlineKeyboardMarkup(KeyboardBuilder.build_menu(buttons, n_cols=1))
        await send_tracked_message(
            application.bot, prompt.chat_id, survey.reminder.message, survey.reminder_type, markup)
        logging.info(SEND_REMINDER.format(survey.describe(), prompt.chat_id))
        store_reminder_state([prompt], DeliveryState.SENT)

    what = f"reminder of {survey.describe()}"
    deadline = reminder_deadline(datetime.strptime(date_str, SURVEY_DATE_FORMAT), config_handler.config)
    _, waiting, retry_seconds, problem = await deliver(prompts, send, deadline, what, store_reminder_state)
    if waiting:
        retry_or_give_up(
            waiting, len(prompts), retry_seconds, problem, deadline, what, date_str, store_reminder_state,
            send_survey_reminder, [[prompt.id for prompt in waiting], date_str, survey.name],
            f"{date_str} {survey.name} reminder retry",
        )


async def delete_due_messages_async() -> None:
    """
    Deletes all messages whose planned deletion time has come, and forgets messages of a closed
    survey that can no longer be deleted.
    """
    async with deletion_lock:  # a slow run must not overlap with the next check
        await delete_tracked_messages(db_handler.get_due_message_deletions(datetime.now()))
        db_handler.forget_former_participants(sent_until=datetime.now() - TELEGRAM_DELETE_LIMIT)


async def delete_tracked_messages(messages: list[TrackedMessage], bot: Bot | None = None) -> None:
    """
    Deletes remembered messages in Telegram and forgets them afterwards.

    Messages older than 48 hours are not sent to Telegram, which would refuse them; they are
    reported together in one warning. Messages that failed because of a network problem are
    kept and tried again at the next check. The log shows how many survey links were deleted.
    """
    bot = bot or application.bot
    now = datetime.now()
    too_old = 0
    deleted_types: Counter[str] = Counter()

    for chat_id, message_id, sent_at in messages:
        deleted = False
        if sent_at is not None and now - sent_at >= TELEGRAM_DELETE_LIMIT:
            too_old += 1
            db_handler.remove_tracked_message(chat_id, message_id)
            continue

        try:
            await bot.delete_message(chat_id=chat_id, message_id=message_id)
            db_handler.set_link_deleted(chat_id, message_id)
            deleted = True
        except BadRequest as err:
            if "can't be deleted" in str(err).lower():
                too_old += 1  # entries from older versions have no send time to check beforehand
            else:
                logging.debug("Message %d in chat %d was not deleted: %s", message_id, chat_id, err)
        except Forbidden as err:
            logging.info("Can't delete message %d in chat %d, the bot was blocked: %s", message_id, chat_id, err)
        except NetworkError as err:
            logging.debug("Network error while deleting message %d in chat %d, trying again later: %s",
                          message_id, chat_id, err)
            continue
        except TelegramError as err:
            logging.error("Telegram error while deleting message %d in chat %d: %s", message_id, chat_id, err)

        message_type = db_handler.remove_tracked_message(chat_id, message_id)
        if deleted and message_type:
            deleted_types[message_type] += 1

    links = {name: count for kind in SURVEY_LINK_KINDS for name, count in counts_by_survey(deleted_types, kind).items()}
    if links:
        logging.info(LINKS_DELETED.format(
            sum(links.values()), ", ".join(f"'{name}' ({count})" for name, count in links.items())))
    if too_old:
        logging.warning(LINKS_TOO_OLD_TO_DELETE.format(too_old))


def _start_arguments() -> list[str]:
    """
    The start arguments without options such as --debug and without the folder of --export.
    """
    arguments = sys.argv[1:]
    return [
        argument for index, argument in enumerate(arguments)
        if not argument.startswith("--") and (index == 0 or arguments[index - 1] != EXPORT_OPTION)
    ]


def _export_folder() -> Path | None:
    """
    The folder of "--export <folder>", or None without this option.

    :raises StartupError: when the folder is missing
    """
    arguments = sys.argv[1:]
    if EXPORT_OPTION not in arguments:
        return None
    following = arguments[arguments.index(EXPORT_OPTION) + 1:]
    if not following or following[0].startswith("--"):
        raise StartupError(
            f"The folder for the files is missing after {EXPORT_OPTION}.",
            fix=f'Write the folder after the option, e.g. "python bot.py {EXPORT_OPTION} analysis".',
        )
    return Path(following[0])


def _debug_requested() -> bool:
    return DEBUG_OPTION in sys.argv[1:]


def _get_config_path() -> Path | None:
    arguments = _start_arguments()
    if arguments:
        return Path(arguments[0])

    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "config" / "config.yml"

    return None


# -----------------------------------------------------------------------------
# Main
# -----------------------------------------------------------------------------


def load_config(needs_token: bool = True) -> Path:
    """
    Reads the config file. If this is not possible, the problem is reported and the program ends.

    :param needs_token: False for tasks without a connection to Telegram
    :return: the config file
    """
    global config_handler

    logging.info("Load Config...")
    config_path: Path | None = None
    try:
        config_path = _get_config_path() or ConfigHandler.find_config_file()
        config_handler = ConfigHandler(config_file=config_path)
        if needs_token:
            config_handler.config.api_token = check_api_token(
                config_handler.config.api_token, config_path, config_handler.config.language)
        return config_path

    except StartupError as err:
        report(err)

    except ConfigFileException as err:
        report_problems(err.message_list, err.config_file, err.language, err.lines)
        if needs_token:
            try:
                check_api_token(err.api_token, err.config_file, err.language)
            except StartupError as token_error:
                report(token_error)

    except FileNotFoundError as err:
        report(config_file_not_found(err))

    except (TypeError, ValueError, KeyError) as err:
        report(invalid_config(err, config_path))

    raise SystemExit(1)


def export_and_exit(folder: Path) -> None:
    """
    Writes the files for the data analysis ("--export <folder>"). The bot can be running meanwhile.
    """
    load_config(needs_token=False)
    if not DB_FILE.exists():
        report(StartupError(
            f"There is no study to export: the database {DB_FILE} was not found.",
            fix="Run the command in the folder in which the bot is started.",
        ))
        raise SystemExit(1)
    try:
        db_handler = DbHandler()
        complete_link_codes(config_handler.config, db_handler)
        AnalysisExporter(db_handler, config_handler.config).export(folder)
    except ExportError as err:
        report(StartupError("The files for the data analysis could not be written.", fix=str(err)))
        raise SystemExit(1)
    logging.info(ANALYSIS_EXPORTED.format(folder))


def main() -> None:
    """
    Main method. Initializes all required objects and starts the bot.
    """
    global schedule_util, db_handler, scheduler

    try:
        export_folder = _export_folder()
    except StartupError as err:
        report(err)
        raise SystemExit(1)
    if export_folder is not None:
        export_and_exit(export_folder)
        return

    start_file_logging()
    if _debug_requested():
        configure_log_levels(debug=True)
        logging.info("Debug mode: detailed log messages are shown.")
    for option in sys.argv[1:]:
        if option.startswith("--") and option != DEBUG_OPTION:
            logging.warning("Unknown start option '%s' is ignored. Available: %s, %s <folder>",
                            option, DEBUG_OPTION, EXPORT_OPTION)

    config_path = load_config()

    logging.info("Init...")

    scheduler = init_scheduler()

    db_handler = DbHandler()
    db_handler.assign_missing_participant_numbers(**config_handler.config.number_settings)
    complete_link_codes(config_handler.config, db_handler)
    schedule_util = ScheduleUtil(scheduler, config_handler.config, db_handler)

    try:
        app = init_application()
        init_handlers(app)

        logging.info("Start polling...")
        # -1: without a connection, keep trying instead of stopping. Survey dates that become due
        # in the meantime are handled after the login, like those of any other downtime.
        app.run_polling(bootstrap_retries=-1)
    except KeyboardInterrupt:
        logging.info("Shutdown requested by user...")
    except InvalidToken:
        report(invalid_token_error(config_path, config_handler.config.language))
        raise SystemExit(1)


def run() -> None:
    """
    Starts the bot. If it stops because of a problem, the message stays readable.
    """
    try:
        main()
    except SystemExit as err:
        if err.code:
            wait_before_window_closes()
        raise


if __name__ == "__main__":
    run()
