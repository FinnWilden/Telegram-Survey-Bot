# Telegram Survey Bot

[![Tests](https://github.com/FinnWilden/Telegram-Survey-Bot/actions/workflows/tests.yml/badge.svg)](https://github.com/FinnWilden/Telegram-Survey-Bot/actions)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)
[![Made with Python](https://img.shields.io/badge/Made%20with-Python-blue.svg)](https://www.python.org/)

![Logo](https://github.com/Raze97/Telegram-Survey-Bot-Logos/blob/master/logo/logo_text.png?raw=true)

A configurable [Telegram](https://telegram.org/) bot for conducting ambulatory assessment, experience sampling (ESM), diary, and longitudinal survey studies via smartphones.

The bot automatically distributes survey links to participants using predefined schedules, individualized wake-up based timing, randomized prompts, and condition assignment. It is designed to provide a lightweight and easy-to-deploy solution for researchers without requiring dedicated server infrastructure or app development.

The project is written in Python and supports Windows, Linux, and macOS.

---

# Features

* Any number of start, daily and end surveys, each with its own name, link,
  message, schedule, link deletion and reminder
* Several surveys a day: the same link several times, or a different link per survey
* Fixed survey schedules using predefined dates and times
* Relative scheduling based on participant wake-up times
* Day-based scheduling relative to subscription date
* Randomized survey time shifts
* Participant condition assignment and randomization
* Random, permanent participant numbers that complete survey link stems
* Surveys only on certain weekdays or on each participant's working days, also relative to the start of work
* Several conditions with block or simple randomisation, and codes that hide the condition in the links
* Randomisation within the person at every survey date, for micro-randomised trials (MRT)
* One url template for all surveys, with placeholders for survey, participant, condition and prompt
* A prompt ID for every single link, and a delivery protocol of what happened to it
* [Files for the data analysis](#files-for-the-data-analysis) without Telegram IDs, including a codebook: CSV or Excel,
  with a double-click, every day, or in Telegram
* Optional timezone support
* Optional reminder for every survey ("Did you fill it in?" with Yes/No; "No" sends the link again)
* Automatic deletion of expired survey links, optionally so that only the newest link is visible (`deleteOldLinksBeforeNewLink`)
* Survey links still arrive after a short internet outage or restart (`maxSendDelayMinutes`)
* SQLite-based lightweight persistence
* Logging and emergency restart handling
* Fully configurable through a single PyYaml configuration file; additional features are off until you use them
* [Config wizard](#config-wizard): one HTML page that creates and checks `config.yml`, without the internet
* All errors of a config at once, each with a [code](docs/Error-Messages.md), its line and how to fix it
* Default texts in English and German (`language`)
* Participants can report technical problems with a button; the study team gets and answers them in a Telegram group, without names
* Messages without a link, e.g. a tip that is itself the intervention (`url: false`)
* Participants can change their wake-up time, working days, start of work and time zone during the study
* Dates without surveys, e.g. public holidays, with a message to the participants (`excludedDates`)
* Status updates in a Telegram group of the study team: summaries, problems at once, and the command `/status`
* The group can unsubscribe single participants and request the study data, both only if you allow it
* All commands of the study appear in the Telegram menu
* Answer to messages the bot does not understand, with a text of your choice (`unknown_message`)

---

# Documentation

The technical repository overview is provided in this README.

Detailed setup instructions, configuration examples, and user guides are available in the Wiki:

➡ **Wiki:**
https://github.com/FinnWilden/Telegram-Survey-Bot/wiki

➡ **The same pages with a menu that always stays visible:**
https://finnwilden.github.io/Telegram-Survey-Bot/wiki/

Are you new here? Begin with the
[Quick Start](https://github.com/FinnWilden/Telegram-Survey-Bot/wiki/Quick-Start): a small test study on your phone in
about 20 minutes. The page [Features](https://github.com/FinnWilden/Telegram-Survey-Bot/wiki/Features) shows what the bot
can do, with an example to try for almost every feature.

The Wiki also includes:

* Installation instructions
* Bot setup with Telegram BotFather
* Configuration explanations
* Running studies
* Data analysis in R, SPSS and Excel
* Common problems and all error messages

The [field tests](config/field-tests) are short example studies with a checklist, for trying out the bot with
real Telegram before a study.

For developers: the website is made from the wiki with `tools/build_wiki_website.py` and the layout in `website/`.
GitHub publishes it again after every change of the wiki (`.github/workflows/website.yml`). To change a page, edit the
wiki.

---

# Project Status

This README describes the newest state of the branch `main`. The
[latest release](https://github.com/FinnWilden/Telegram-Survey-Bot/releases/latest) can lack features that were
added after it; the Wiki marks them. The [release notes](docs/release-notes) say what changed in each version.

---

# Automated Testing & Continuous Integration

The project uses automated unit tests and GitHub Actions based continuous integration (CI).

Tests are automatically executed on every push and pull request using Python 3.10 through 3.14.

The current test suite includes:

* Time and scheduling utilities
* Database handling
* Configuration parsing and validation
* Scheduling logic
* Telegram bot handlers using mocks
* Keyboard generation
* The config wizard, whose results are compared with those of the bot (needs Node.js, otherwise skipped)

The precompiled packages are also tried out automatically on Windows, Linux and macOS, see
[docs/precompiled-releases.md](docs/precompiled-releases.md#what-is-checked-automatically).

This helps detect regressions early and improves long-term maintainability and reliability.

---

# Operator console

When the bot is started in an interactive terminal, a live dashboard is shown
below the log output. It refreshes every two seconds and is controlled with
single key presses (no Enter needed):

| Key | View |
|-----|------|
| `d` | **Dashboard**: participant totals split into active, finished and unsubscribed, first and latest registration, and counts of sent messages (start, daily and end links, also per survey, and other messages); with participant numbers also how many numbers are assigned |
| `p` | **Participants**: one row per participant with Telegram chat ID, participant number (when enabled), first and latest registration, status (active, finished = registered but all survey dates are over, or unsubscribed), the condition, the answers given during subscription (wake-up time, working days, start of work, time offset to the server), number of messages received and the latest delivery |
| `v` | **Delivery history**: the 100 most recent messages sent by the bot with time, chat ID and message type, e.g. "Daily link (morning)" |
| `n` / `b` | Next / previous page in the participant and delivery views |
| `u` | **New survey**: after a confirmation with `y`, closes the running survey and starts a new one with the same config (see below) |
| `Ctrl+C` | Stop the bot |

The labels are in the language of the setting `language`: English by default, German with
`language: "de"`. The keys are the same in both languages; `j` (German *ja*) also confirms.

Long tables are split into pages that fit the terminal height. On narrow
terminals, less important participant columns are hidden; the participant's
own answers always stay visible. The dashboard is not started when the bot
runs without an interactive terminal (e.g. as a service); the log file is
written in both cases.

The log shows what happens in the study: subscriptions, sent surveys, warnings
and errors. Start the bot with `--debug` (e.g. `python bot.py config/local-test.yml --debug`)
to also see internal steps such as every scheduled job and its execution.

The same information is also written to the `export` folder every minute (and at
start and stop), so it can be read without the terminal or the database:
`overview.txt` (the dashboard), `participants.csv` (all participants) and
`deliveries.csv` (every sent message with its type and survey). The CSV files use `;` and open directly in Excel.
They contain Telegram IDs and are meant for the person running the bot; for the analysis, see
[Files for the data analysis](#files-for-the-data-analysis).

**Starting a new survey** (`u`, e.g. after a test run): the database is saved as
`db/userIdDb_closed_<date>_<time>.db`, the overview files as
`export/closed_<date>_<time>/` and the files for the data analysis in its folder `analysis/`. The bot then continues with an empty
database: planned survey dates and reminders of the old survey are removed,
everyone can subscribe again and participant numbers are assigned anew. Links of
the old survey that are planned for deletion are still deleted on time. Without
a terminal, stop the bot and move `db/userIdDb.db` away instead.

Nothing is deleted when participants unsubscribe: their data and delivery history remain in the
database, and dates that were still to come are marked as cancelled. The database contains
pseudonymous Telegram IDs, study conditions and delivery metadata, so protect it accordingly.

Databases of older versions are converted when the bot starts; a copy is saved before as
`db/userIdDb_before_update_<date>_<time>.db`. What an older version did not record, e.g. when a
certain link was sent, stays empty.

---

# Configuration

A config file only needs the bot token, the subscription period and the surveys. This is a
complete config (`config/config.yml` is a slightly longer one):

```yaml
api_token: "YOUR_TELEGRAM_BOT_TOKEN"
subscription_start_date: "2027-03-01 08:00"
subscription_deadline: "2027-03-14 20:00"

surveys:
  start:
    - name: "start"
      url: "https://survey.example/start"
      message: "Thanks for subscribing! Please fill out the start survey."
  daily:
    - name: "daily"
      url: "https://survey.example/daily"
      message: "Time for a short survey."
      schedule:
        surveyDays: "1-7"              # days after the subscription
        times: ["10:00", "18:00"]
```

All other settings are optional. Additional features are off by default, so their settings
are only in the file when a study uses them:

| Setting | Default | Effect |
|---------|---------|--------|
| `language` | `"en"` | Language of all texts that are not in the config: `"en"` or `"de"` |
| `texts` | default texts | Replaces single texts, e.g. `welcome`, or `unknown_message`, the answer to messages the bot does not understand (`""`: no answer) |
| `help` | on, with a default text | `/help`; `helpEnabled: false` switches it off |
| `participantNumberDigits` | `5` | Length of the numbers that replace `{participant}` in the links, see [below](#participant-numbers-in-survey-links) |
| `participantNumberStart` | random numbers | Consecutive numbers from this one on, in the order of subscription |
| `participantNumberPrefix` | none | Text in front of every participant number, e.g. `"P"` |
| `urlTemplate` | none | One url for all surveys, see [Placeholders](#placeholders-in-survey-links) |
| `conditions` | none | Number of conditions and how the bot assigns them, see [Conditions](#conditions) |
| `withinCodes` | invented by the bot | Codes for the result of the [randomisation within the person](#randomisation-within-the-person) in the links |
| `maxParticipants` | no limit | Nobody else can subscribe after this many participants |
| `excludedDates` | none | Dates without daily surveys, e.g. public holidays, see [below](#dates-without-surveys) |
| `problemReports` | off | Participants can report technical problems, see [below](#problem-reports) |
| `participantChanges` | off | Participants can change their wake-up time, working days, start of work or time zone, see [below](#changes-by-participants) |
| `studyGroup` | off | The bot tells a Telegram group of the study team how the study is going, see [below](#status-updates-for-the-study-team) |
| `useTimeZoneCalculation` | `false` | Asks whether the participant's clock shows the same time as the computer, otherwise for their date and time, and sends surveys on their clock |
| `deleteOldLinksBeforeNewLink` | `false` | Deletes all older survey links right before a new one, so only the newest is visible |
| `deleteSubscriptionSetupMessages` | `false` | Deletes the questions and answers of the subscription afterwards |
| `maxSendDelayMinutes` | `15` | See [Late survey links](#late-survey-links) |
| `analysisExport` | off | Automatic daily export and the command `/export`, see [Files for the data analysis](#files-for-the-data-analysis) |

* The optional settings of a single survey (`linkDeletion`, `reminder`, `surveyCommand`,
  `randomTimeShiftMinutes`) work the same way: without them, the feature is off.
* The bot does not start when the config contains an unknown setting. It names the setting and
  suggests the right name, so a typo never silently leads to the default value.
* `uniqueConditions` and `participantsEnterCondition` no longer exist. The bot says what to use instead,
  see [Conditions](#conditions).
* Older configs still work: the settings `useParticipantNumbers`, `linkDeletionSettings`,
  `surveysPerDay`, `delayMinutesBetweenSurveys`, `deleteTimer`, `useDayCalculation` and
  `useTimeCalculation` are no longer needed, but are read as before.
* The default texts are in `bot_utils/default_texts.py`, the default values in `bot_utils/config.py`.

## Config wizard

Open `config/config-wizard.html` in a browser (double-click), or use the same page online:
https://finnwilden.github.io/Telegram-Survey-Bot/. It is available in English and German.
It guides you through all settings, opens an existing `config.yml`, checks everything like the bot,
shows an example schedule and example links, and saves a new `config.yml`.

The page is one file that works without the internet. Its content security policy forbids all
connections, so the bot token cannot leave it, also on the website. Comments of an opened file are
not kept. The website always belongs to the newest state of the branch `main`; the file fits the
version it came with.

For developers: the page is built from `wizard/` and from the rules, messages and texts of the bot
with `python tools/build_config_wizard.py`. Run this again after changing any of them. After a merge
into `main`, GitHub publishes the page (`.github/workflows/website.yml`).

## Errors and hints

When the config contains errors, the bot does not start and lists all of them, sorted by line, in
the language of the config:

```text
- E353 (line 21): Survey 'daily' in 'surveys.daily': 'schedule.times' contains '25:00', which is not a time ...
```

Codes with `E` are errors, codes with `W` are only hints; the bot runs anyway. All messages are in
`bot_utils/config_messages.py`. [docs/Error-Messages.md](docs/Error-Messages.md) explains every code
and is generated with `python tools/build_error_messages.py`.

---

# Surveys

All surveys of a study are defined in the `surveys` section of the config, in three
groups: `start` (sent right after the subscription, in the written order), `daily`
and `end`. Each group can hold any number of surveys:

```yaml
surveys:
  start:
    - name: "start"
      url: "https://survey.example/start?id={participant}"
      message: "Thanks for subscribing! Please fill out the start survey."
  daily:
    - name: "morning"                  # variant B: its own link ...
      url: "https://survey.example/morning?id={participant}"
      message: "Good morning!"
      schedule:
        surveyDays: "1-7"                   # days after the subscription
        delayMinutesAfterWakeup: 30         # 30 minutes after the wake-up time
      linkDeletion:
        deleteAtNewLink: true               # when the next 'morning' link comes
    - name: "daytime"                  # variant A: the same link twice a day
      url: "https://survey.example/daytime?id={participant}"
      message: "Time for a short survey."
      schedule:
        surveyDays: "1-7"
        times: ["12:00", "16:00"]           # the same times on every day
      surveyCommand: true                   # /survey sends this link
  end:
    - name: "end"
      url: "https://survey.example/end?id={participant}"
      message: "Time for the end survey."
      schedule:
        dates: ["2027-03-25"]               # a fixed date for everyone
        times: ["18:00"]
      reminder:
        delayHours: 24
        message: "Have you already filled out the end survey?"
```

* Every survey has a unique `name` (letters, digits, `-` and `_`), which appears in
  the log, the operator console and the export files.
* `url` is one url for all conditions, or a list with one url per condition. `url: false` sends only the
  message, without a link. Without a `url`, the survey uses the [`urlTemplate`](#placeholders-in-survey-links).
* Daily and end surveys need a `schedule`; each survey chooses its own time model: `surveyDays`
  or `dates`, and `times`, `delayMinutesAfterWakeup` or
  [`delayMinutesAfterWorkStart`](#weekdays-and-working-days).
  * `surveyDays` is a list (`[1, 3, 5]`), a range (`"1-7"`) or several ranges (`"1-5, 8-12"`).
  * `delayMinutesAfterWakeup` is one number, or a list with one number per survey of the day:
    `[30, 150, 420]` sends the survey 30, 150 and 420 minutes after the wake-up time.
  * `weekdays` leaves out some days of the week, see [Weekdays and working days](#weekdays-and-working-days).
  * Different times on different days: add the survey twice under two names.
* `linkDeletion` (`deleteAtNewLink`, `deleteAtSubscriptionDeadline` for start
  surveys, `deleteDelayMinutes`) and `reminder` are optional. `deleteDelayMinutes: 60` deletes the
  link 60 minutes after sending; without it, there is no fixed time. A `reminder` needs
  only `delayHours`, or `delayMinutes` instead (`delayMinutes: 30` asks 30 minutes after the link); without
  `message`, it asks "Have you already filled out the survey?".
* Configs of older versions (with `urls`, `daily_times`, `endSurveyReminderEnabled`
  and so on) are no longer read: the bot does not start and lists the old settings.
  `config/config.yml` and the Wiki show the new format. The database is converted
  automatically, but dates and reminders planned by an older version are not sent
  any more; update between studies, not while one is running.

---

# Weekdays and working days

A daily or end survey can be limited to certain weekdays, the same for everyone or the working
days of each participant:

```yaml
      schedule:
        surveyDays: "1-14"
        weekdays: "workingDays"               # or "Mon-Fri", "Mon, Wed", ["Mon", "Wed"]
        delayMinutesAfterWorkStart: [60, 240] # 1 and 4 hours after the start of work
        countOnlyMatchingDays: true           # optional, default: false
```

* `weekdays: "workingDays"` asks for the working days at the subscription, with buttons on which
  several days can be chosen. `delayMinutesAfterWorkStart` asks for the usual start of work, one time for
  all days. The bot only asks what a survey of the config uses.
* Days are **calendar days** by default: `surveyDays: "1-14"` with `"Mon-Fri"` leads to surveys on 10 days.
  With `countOnlyMatchingDays: true`, only matching days count, so there are surveys on 14 days and the study takes
  almost three weeks. Day 0 is always the day of the subscription.
* Give the end survey the same `weekdays` and `countOnlyMatchingDays`, or a day that is late enough. The
  bot warns if it can come before the last daily survey.
* The weekday is the one on the participant's clock. A survey after midnight belongs to the day
  on which the work started, e.g. in a night shift.
* `randomTimeShiftMinutes` must be small enough that surveys cannot change their order or day; otherwise the
  bot explains which value is possible. Schedules without `weekdays` and start of work only get a warning.
* The bot does not know public holidays; list them in [`excludedDates`](#dates-without-surveys). Vacation and sick
  days of single people are not considered.

---

# Dates without surveys

With `excludedDates`, there are no daily surveys on certain dates, e.g. on public holidays:

```yaml
excludedDates:
  dates: ["2027-05-01", "2027-12-24", "2027-12-25"]
  message: "Tomorrow is a holiday, so you will not get any surveys."   # optional
  messageDaysBefore: 1      # 1 (default): on the day before; 0: on the date itself; at most 7
  messageTime: "18:00"      # default: 18:00, or 08:00 with messageDaysBefore: 0
```

* The study does not get longer: the surveys of these dates are left out, and all others stay where they are.
* Start and end surveys are sent anyway.
* Without `message`, participants are not told. The message goes only to those who would get a survey on this date,
  once per date.
* The date and the time of the message are those of the participant's clock. With `weekdays` and
  `delayMinutesAfterWorkStart`, a survey after midnight belongs to the day on which the shift started.
* You can add or remove dates while the study is running: change the config and restart the bot.
* In the files for the data analysis, the status of these links is `skipped`.

---

# Commands

Participants use these commands in the private chat with the bot. The menu of the chat only shows those that work
in the study:

| Command | Effect | Available |
|---------|--------|-----------|
| `/start` | Welcome text | always |
| `/subscribe` | Take part in the study; the bot asks what the surveys need, e.g. the wake-up time | always |
| `/unsubscribe` | Leave the study | always |
| `/help` | List of the commands | unless `helpEnabled: false` |
| `/survey` | Link of the daily survey with `surveyCommand: true` | with such a survey |
| `/problem` | Report a technical problem | `problemReports` |
| `/wakeup`, `/workingdays`, `/workstart`, `/timezone` | Change an answer of the subscription | `participantChanges` |
| `/export` | Files for the data analysis, only for the people in `adminIds` | `analysisExport.adminIds` |

The study team uses these in its Telegram group, see [Status updates](#status-updates-for-the-study-team):

| Command | Effect | Available |
|---------|--------|-----------|
| `/status` | Current state of the study | `studyGroup` |
| `/unsubscribe 48291`, `/allow 48291` | End the participation of one person, or allow it again | `unsubscribeParticipants: true` |
| `/export` | Files for the data analysis | `dataExport: true` |

---

# Late survey links

If a survey link or reminder cannot be sent on time, because the internet connection is down,
Telegram asks the bot to slow down, the computer was asleep or the bot was being restarted, it is
sent as soon as possible, but at most 15 minutes late. The optional setting changes this limit:

```yaml
maxSendDelayMinutes: 30   # default without this line: 15
```

* After a temporary problem, the bot tries again every 30 seconds, only for the participants who
  have not received the message yet. This includes the links of the start surveys.
* During an interruption, the log says once that there is no connection and which surveys are waiting,
  and then that the connection is back. With `--debug`, it shows every attempt.
* With `randomTimeShiftMinutes`, the limit counts from the latest possible send time.
* After the limit, the link is not sent any more; the log names the survey and the participants.
* If there is no connection when the bot starts, e.g. because the computer restarted and its Wi-Fi is
  not ready yet, the bot waits for the connection and then sends the links that are still in time.
* The database stores for every planned date whether it was sent (`prompts.state`, see
  `DeliveryState` in `bot_utils/bot_enums.py`), so a restart does not send a link twice.
* If the connection breaks at the exact moment a message is delivered, Telegram's confirmation can
  get lost; the bot then sends that message a second time rather than risk a missing link.

---

# Placeholders in survey links

| Placeholder | Is replaced by |
|-------------|----------------|
| `{participant}` | The [participant's number](#participant-numbers-in-survey-links), the same in all of their links |
| `{prompt}` | The [prompt ID](#prompt-ids), different in every single link |
| `{survey}` | The `name` of the survey. Participants can see it, so use neutral names such as `s01` instead of `control` |
| `{condition}` | The code of the participant's [condition](#conditions), e.g. `X4` |
| `{within}` | The code of w, the result of the [randomisation within the person](#randomisation-within-the-person), e.g. `K7` |
| `{probability}` | The probability of w = 1, e.g. `0.6`. It is not hidden behind a code |

They work in every `url` and in `urlTemplate`, one url for all surveys that do not have their own:

```yaml
urlTemplate: "https://www.soscisurvey.de/study/?q={survey}&r={participant}&prompt={prompt}"

surveys:
  start:
    - name: "start"                    # https://www.soscisurvey.de/study/?q=start&r=04711&prompt=83920174
      message: "Welcome!"
  daily:
    - name: "daily"
      url: "https://other.example/daily?id={participant}"   # its own url
      message: "Time for the daily survey."
      schedule: ...
```

* The inserted values are URL-encoded. The rest of the url is sent exactly as written.
* `{within}` and `{probability}` are only for surveys with `randomisation`. In a `urlTemplate`, they are
  empty in the links of the other surveys. If the conditions differ in their probability, `{probability}`
  tells participants their condition. Usually, links do not need it: `prompts.csv` contains it.
* A misspelled placeholder such as `{particpant}` is reported at the start.

---

# Conditions

A study without conditions needs no setting. With several conditions (groups), the bot assigns
every participant at the first subscription:

```yaml
conditions:
  count: 2
  blockSize: 4            # optional: block randomisation
  codes: ["X4", "K9"]     # optional: your own codes for {condition} in the links
```

* **Block randomisation** (`blockSize`, a multiple of `count`): every block of this many participants
  contains each condition equally often, in a random order. Without `blockSize`, everyone is assigned
  independently of the others (simple randomisation), so the group sizes can differ.
* Participants **keep their condition** when they unsubscribe and subscribe again. Unsubscribing
  does not free a place in the block. Only completed subscriptions use up a place.
* **Codes** replace the condition in the links, so participants do not recognise their group. Write
  them yourself (`codes: ["X4", "K9"]`, or only some of them: `codes: {1: "X4"}`). The bot invents
  those that are missing, stores them in the database and shows all codes in the log at every start.
* **Before the study, copy invented codes from the log into the config.** With an empty database, e.g.
  after a test or on another computer, the bot invents new ones, which your survey tool does not know.
* If you want to see the number of the condition in the links, write it as a code: `codes: ["1", "2"]`.
* Conditions are **numbered from 1**. The analysis files contain the condition, its code, the
  block and the time of the assignment.
* To send different links, use `{condition}`, or give a survey a list of urls, one per condition.

Configs without this block can still have conditions through lists of urls. These work as before:
every subscription draws a condition at random, and conditions are numbered from 0. Adding
the block to a running study keeps the conditions of the participants who already subscribed.

Up to `v3.0.0`, participants could enter their condition themselves (`participantsEnterCondition`),
or every condition was given to one person only (`uniqueConditions`). The bot now always assigns
the conditions; use `blockSize` for equal groups and `maxParticipants` for a limited number of places.

---

# Randomisation within the person

For micro-randomised trials (MRT): every date of a daily survey with `randomisation` is a decision
point. Right before sending, the bot draws **w**: 1 with the given probability, otherwise 0.

```yaml
surveys:
  daily:
    - name: "activity"
      url: "https://survey.example/activity?id={participant}&prompt={prompt}"
      message: "Time for a short exercise."
      schedule: ...
      randomisation:
        mode: "choose"
        probability: {1: 0.3, 2: 0.6}     # per condition; or one number for everybody
        alternative: "control"
  alternative:                            # surveys that are only sent instead of another one
    - name: "control"
      url: "https://survey.example/control?id={participant}&prompt={prompt}"
      message: "Time for a short survey."
```

| `mode` | w = 1 | w = 0 | The intervention is |
|--------|-------|-------|---------------------|
| `"choose"` | This survey | The survey named in `alternative` | the notification itself |
| `"send_or_skip"` | This survey | Nothing is sent, but the decision point is recorded (status `withheld`) | the notification itself |
| `"parameter_only"` | This survey | This survey; the survey tool shows the other version because of `{within}` in the url | behind the link |

* There is no default mode, because the choice depends on the design of the study.
* Every survey has its own `randomisation`, so one study can use several modes. Their draws are independent.
* With `url: false`, a survey is only a message without a link, e.g. a tip that is itself the intervention.
* `probability` is a number from 0 to 1. With several conditions, give one number for everybody, or
  one for **every** condition.
* Every draw is independent of the earlier ones and is made at the actual sending time, after the random
  time shift. It is stored before anything is sent: another attempt after a network problem, a
  restart or "No" to the reminder never draws again. If the bot was not running at a date, there
  was no draw.
* `prompts.csv` contains the probability, w, the time of the draw and the survey that was sent.
* In the links, `{within}` is a code, so participants do not recognise the result. Choose the codes with
  `withinCodes: ["v1", "v2"]` (for w = 0 and w = 1), or copy those that the bot invents from the log into
  the config, like the [codes of the conditions](#conditions).
* An alternative survey has only `name`, `url` and `message`; its links are deleted and reminded of
  like those of the daily survey. `surveyCommand` is not possible for a randomised survey.
* The log shows every draw. Whoever runs the bot is not blinded.
* `randomisationSeed: 1` makes the draws repeatable. It is only for tests; the bot warns about it.

---

# Participant numbers in survey links

Survey tools often identify participants by a number in the link. Instead of
listing one full link per participant, you write each link once with the
placeholder `{participant}`, and the bot fills in a number for every
participant:

```yaml
participantNumberDigits: 5    # optional: 5 -> numbers like 04711 (default: 5)

surveys:
  start:
    - name: "start"
      url: "https://survey.example/start?id={participant}&lang=de"   # placeholder in the middle ...
      message: "Welcome!"
  daily:
    - name: "daily"
      url: "https://survey.example/daily/{participant}"               # ... or at the end
      message: "Time for the daily survey."
      schedule: ...
```

* Every participant gets a **random number** with `participantNumberDigits`
  digits (leading zeros included) when they subscribe. No two participants get the same number.
* There is **no limit on participants**: when all numbers of that length are
  taken, the next participants automatically get one digit more.
* The number is **stored permanently** and used for **all** of that
  participant's links: every start, daily and end survey, `/survey` and the
  links sent again after a reminder. It stays the same after unsubscribing and subscribing again,
  across bot restarts, and even if `participantNumberDigits` is changed later.
* The placeholder alone switches the numbers on. As soon as one url contains it, **every url
  must contain `{participant}`**, anywhere in the url. The bot refuses to start otherwise
  and names the url, also when the placeholder is misspelled, e.g. `{particpant}`. Keep the
  quotes around urls in YAML.
* Participants who subscribed with an older version of the bot get their number when the new version starts.
* Without the placeholder, the urls are sent exactly as written. Participants get a number
  nevertheless, because the files for the data analysis need it.

**Consecutive numbers** in the order of subscription, instead of random ones:

```yaml
participantNumberStart: 1       # the first number
participantNumberDigits: 3      # optional leading zeros: 001, 002, ...
participantNumberPrefix: "P"    # optional: P001, P002, ... (also possible with random numbers)
```

Random numbers are the default, because consecutive ones show when somebody subscribed, and are easy to guess:
whoever changes the number in their link opens the survey as someone else. Both kinds are never
given to a second person of the same study.

## Prompt IDs

`{prompt}` is replaced by a number of 8 digits that is different in every single link:

```yaml
url: "https://survey.example/daily?id={participant}&prompt={prompt}"
```

If the survey tool stores it, every answer can be connected with exactly one row of `prompts.csv`
(see below), even when someone fills out a survey late or twice. The placeholder is optional in
every url.

* Every planned date, every start survey and every link requested with `/survey` has its own prompt ID.
* A link that is sent again, after a network problem or after "No" to a reminder, keeps its ID.

---

# Problem reports

With `problemReports`, participants can report technical problems to the study team:

```yaml
problemReports:
  groupId: -1001234567890     # a Telegram group of the study team
  allowScreenshots: false     # optional, default: false
```

* `/help` and the answer to unknown messages get the button "Report a technical problem". The command `/problem`
  does the same. The bot asks for a description and confirms it. Everybody can send up to 5 reports per day.
* The group gets the report with participant number, condition, time and the last survey links,
  **without name and Telegram ID**. A **reply** to the report in the group goes to the person; their
  answer has to be a new report.
* **Set up the group:** start the bot without `groupId` and add it to the group. The log shows the ID of the group;
  write it into the config as `groupId` and restart the bot.
* The commands for participants do not work in groups: the bot answers that people should write to it in a private
  chat. Only the [commands for the study team](#commands) work there.
* If the group cannot be reached, reports are stored and sent later. With `problemReports: true`, they are only
  stored, and the log says that one arrived.
* `--export` writes all reports and answers to `problem_reports.csv`. The log never contains what people wrote.
* `allowScreenshots` also passes on pictures. They can show personal data and are off by default. The bot
  does not store them.
* Descriptions can contain personal data, too, if participants write any. Treat the group, the database and the
  file accordingly. The group sees the condition of the person.

---

# Status updates for the study team

With `studyGroup`, the bot tells a Telegram group of the study team how the study is going, so you can follow it on
your phone. Only `groupId` is needed; the other lines show the default values:

```yaml
studyGroup:
  groupId: -1001234567890     # not needed if it is already in 'problemReports'
  statusMinutes: 30           # at least this long between two summaries
  subscriptions: true         # in the summary: how many people subscribed and unsubscribed
  surveys: true               # in the summary: sent links and reminders
  changes: true               # in the summary: what participants changed, e.g. wake-up times
  errors: true                # at once: links that did not arrive and other problems
  startAndStop: true          # at once: the bot was started or stopped
  unsubscribeParticipants: false   # the group can unsubscribe single participants
  dataExport: false           # the group can request the study data with /export
```

A summary looks like this:

```text
Status at 14:31 (since 14:00)
Subscribed: 2 people, 78 active now
'noon' sent to 75 people, 1 not delivered
```

* If nothing happened, there is no summary. While links are being sent, the summary waits until all are out. It
  arrives without a sound; problems arrive with one.
* **Problems** come within a minute: links and reminders that did not arrive (with the participant numbers and the
  reason), interruptions of the connection of at least 5 minutes, and a hint if the log contains other errors. If a
  person blocked the bot, only the first link that fails is reported.
* **`/status`** in the group shows the current state at any time: participants, what was sent today and what is
  still planned.
* With `unsubscribeParticipants: true`, the group can end the participation of one person: `/unsubscribe 48291`, then
  confirm with the button. The person gets the text `unsubscribed_by_team` and no more surveys. They can only
  subscribe again after `/allow 48291` in the group. In `participants.csv`, their status is `removed`.
* The messages contain participant numbers, but no names and no Telegram IDs. Everybody in the group can read them.
* While the bot is not running or has no connection, it cannot write to the group. It sends what is missing later.
* One group is enough for this and for [problem reports](#problem-reports): write its ID into one of the two blocks.
  With an ID in each block, they go to different groups.

---

# Changes by participants

With `participantChanges`, participants can change their own times during the study, e.g. on a journey. Every
line is optional and off by default:

```yaml
participantChanges:
  wakeupTime: true            # the command /wakeup
  workingDays: true           # the command /workingdays
  workStart: true             # the command /workstart
  timeZone: true              # the command /timezone
```

* The bot asks the same question as at the subscription. The commands are in the menu and in the answer to `/help`.
* Only links that are still to come move. Their prompt IDs, the days of the study and the breaks between the
  surveys stay the same (except for new working days). Reminders that are already planned stay as well.
* **`/wakeup`** moves the surveys with `delayMinutesAfterWakeup`. A new wake-up time counts from the next time the
  person wakes up. If the old or the new time is already over today, today stays as it is.
* **`/workstart`** does the same for the surveys with `delayMinutesAfterWorkStart`.
* **`/workingdays`** changes the surveys with `weekdays: "workingDays"` from the next day on. With
  `countOnlyMatchingDays: true`, the coming surveys move to the next working days, and nobody loses one. Otherwise the
  days of the study stay: surveys on days that are no working days any more are skipped, and new working days get
  theirs. An end survey on a fixed day of the study always stays.
* **`/timezone`** moves all surveys: they come at the usual times on the new clock. If this time is already over
  there, a daily survey is skipped, and an end survey comes right away. The command also works without
  `useTimeZoneCalculation`; everybody then starts with the clock of the computer.
* The log shows every change. All changes are also in `changes.csv`, see [Files for the data analysis](#files-for-the-data-analysis).

---

# Files for the data analysis

The bot can write CSV files for the analysis. They contain **no Telegram IDs or names**;
participants are identified only by their participant number.

| File | Content |
|------|---------|
| `participants.csv` | One row per participant: status, condition, answers of the subscription, number of prompts |
| `prompts.csv` | One row per prompt: prompt ID, participant number, survey, planned and actual time, [randomisation](#randomisation-within-the-person), status, error text, complete link, deletion and reminder |
| `problem_reports.csv` | One row per [problem report](#problem-reports), only if the study has them |
| `changes.csv` | One row per [change by a participant](#changes-by-participants), only if the study allows them |
| `codebook.csv` | Meaning, format and possible values of every column, in the language of the setting `language` |
| `study_data.xlsx` | All tables as sheets of one Excel file, only with `analysisExport.excel` |

There are three ways to get them:

* **Any time**, also while the bot is running: `python bot.py --export <folder>`, with your own
  config file `python bot.py config/local-study.yml --export <folder>`. The bot token is not needed.
  In the precompiled version, a double-click on `Export-Data.bat` (Windows) or `Export-Data.command`
  (macOS) does the same, on Linux `./export-data.sh`. The files are then in the folder `analysis`.
* **Every day**, into `export/analysis/<date>/`: setting `analysisExport.dailyTime`.
* **In Telegram** with `/export`: the bot sends a ZIP file. Only the people named in
  `analysisExport.adminIds` can do this, and with `dataExport: true` everybody in the
  [group of the study team](#status-updates-for-the-study-team). The files are then transferred
  through Telegram and stay in the chat, so check your data protection concept first.

```yaml
analysisExport:              # optional, and so is every line in it
  dailyTime: "03:00"
  separator: ";"             # default; or "," or "\t" (tab)
  excel: true                # also one Excel file with all tables; default: false
  adminIds: [123456789]      # Telegram IDs
```

* All files of an export show the study at the same moment.
* Times are in ISO 8601 with the time zone of the computer, e.g. `2027-03-02T10:00:00+01:00`; the
  files are UTF-8 with BOM, so Excel opens them correctly.
* The overview files in `export/` have partly the same names, but contain Telegram IDs. The bot
  therefore refuses to write the analysis files into the same folder.

---

# Installation

See the Wiki for installation instructions:

➡ https://github.com/FinnWilden/Telegram-Survey-Bot/wiki

---

# Precompiled releases

Maintainer instructions for preparing and publishing precompiled builds are in [docs/precompiled-releases.md](docs/precompiled-releases.md).

---

# Contributing

Bug reports, ideas, feature requests, and pull requests are very welcome.

If you encounter problems or have suggestions for improvements, please open an issue:

➡ https://github.com/FinnWilden/Telegram-Survey-Bot/issues

Contributions are especially welcome regarding:

* Additional scheduling strategies
* Improved Telegram interaction flows
* Better timezone handling
* UI/UX improvements
* Documentation
* Testing
* Refactoring and modernization

---

# Technologies Used

* [python-telegram-bot](https://github.com/python-telegram-bot/python-telegram-bot)
* [APScheduler](https://github.com/agronholm/apscheduler)
* [PyYAML](https://pypi.org/project/PyYAML/)
* [Rich](https://github.com/Textualize/rich) (operator console)
* SQLite
* pytest
* GitHub Actions

---

# License

Copyright (c) 2020
Michael Barthelmäs, Marcel Killinger, Johannes Keller

Licensed under the GNU General Public License v3.0.

See:

* LICENSE
* https://www.gnu.org/licenses/gpl-3.0.txt

---

# Citation

If you use this software in scientific work, please cite:

```text
Barthelmäs, M., Killinger, M., & Keller, J. (2020).
Telegram-Survey-Bot (Version 1.0) [Computer software].
https://github.com/Raze97/Telegram-Survey-Bot
```

---

# Acknowledgements

Originally developed by Marcel Killinger and Michael Barthelmäs under supervision of Johannes Keller at the Department of Social Psychology, Ulm University.

The project is currently being further modernized and extended by Finn Wilden.
