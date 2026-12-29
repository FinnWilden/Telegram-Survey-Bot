# Field Tests

Fourteen example configurations for trying out the bot with real people before a study starts. Together they cover almost every setting of the config file. Each file:

- runs a short study of 10 to 30 minutes, with all surveys on the day of subscription;
- explains its settings in comments, so you see how to use them in your own study (settings that are not in the file have their default value);
- has a checklist of what the testers do and what should happen;
- ends with ideas to change the file yourself.

| File | What it tests | Time | Minimum number of testers |
|------|---------------|------|---------------------------|
| [1-first-steps.yml](1-first-steps.yml) | Subscribing with a wake-up time, two start surveys, a daily survey three times, an end survey with a reminder, participant numbers, all commands, the operator console and export files, error messages of a broken config, restart | 15 min + 1 h | 1 |
| [2-several-surveys-a-day.yml](2-several-surveys-a-day.yml) | Several surveys a day: the same link several times (variant A) and different links (variant B), two surveys at the same time, random send times, reminders for a start and a daily survey, two end surveys | 20 min + 1 h | 1 |
| [3-deleting-links.yml](3-deleting-links.yml) | Deleting links after a fixed time, at the next link of the same survey, before every new link, at the end of the subscription period and after a restart; deleting the subscription questions; the warning "Survey links overlap" | 20 min | 1 |
| [4-conditions.yml](4-conditions.yml) | One link per condition, conditions assigned by the bot, limited places, unsubscribing and coming back | 10 min | 3 |
| [5-time-zones-and-fixed-dates.yml](5-time-zones-and-fixed-dates.yml) | Participants in another time zone, fixed dates and fixed times, no participant numbers, /help and /survey switched off | 25 min | 2 |
| [6-connection-problems.yml](6-connection-problems.yml) | Internet outage, restart while a link is due, links that are too late (`maxSendDelayMinutes`), unsubscribing before a reminder | 30 min + 1 h | 1 |
| [7-data-export.yml](7-data-export.yml) | A different prompt ID in every link, the files for the data analysis (`--export`, `/export`, daily), unsubscribing without losing data | 15 min | 2 (alone: do it twice) |
| [8-groups-and-codes.yml](8-groups-and-codes.yml) | Conditions assigned in blocks of equal size, codes instead of the condition in the links, one url for all surveys, consecutive participant numbers, participant limit | 10 min | 2 (best 4 or 5) |
| [9-randomisation-within.yml](9-randomisation-within.yml) | Micro-randomised trials: at every date, the bot draws which survey is sent, whether a link is sent, or which version the link opens | 15 min | 1 |
| [10-working-days.yml](10-working-days.yml) | Surveys only on certain weekdays or on the participant's own working days, some minutes after the start of work | 10 min | 1 |
| [11-problem-reports.yml](11-problem-reports.yml) | Participants report technical problems with a button; the reports go to a Telegram group, and answers in the group go back to them | 15 min | 1 |
| [12-changing-times.yml](12-changing-times.yml) | Participants change their wake-up time (`/wakeup`) and time zone (`/timezone`) during the study | 20 min | 1 |
| [13-study-group.yml](13-study-group.yml) | The Telegram group of the study team: summaries, problems and `/status`, unsubscribing single participants (`/unsubscribe`, `/allow`), the study data as a ZIP and Excel file (`/export`) | 20 min | 1 |
| [14-days-off.yml](14-days-off.yml) | Dates without daily surveys and the message about them, a message without a link, participants change their start of work (`/workstart`) and working days (`/workingdays`) | 20 min | 1 |

Start with field test 1. The others can be run in any order. More testers than the minimum are always fine; field tests 4 and 8 have limited places and refuse some of them on purpose.

## What You Need

- **A version of the bot that knows the `surveys` section:** release v3.0.0 or newer, or the source code from the main branch. Older versions do not start with these files. Field tests 4 and 7 to 14 need a version newer than v3.0.0.
- **A Telegram bot for testing** and its token from @BotFather (see [Create and Configure Telegram Bot](https://github.com/FinnWilden/Telegram-Survey-Bot/wiki/Create-and-Configure-Telegram-Bot)). Use a separate test bot, not the bot of your real study.
- **Testers** with Telegram on their phone, and a computer that runs the bot and stays awake during the test. In field test 6, you switch its internet connection off for a few minutes.
- **Survey links (optional).** The files contain example.com links, which open a placeholder page. That is enough to see which link arrived and which participant number it carries.

## How to Run a Field Test

1. **Copy the file** to `config/local-<name>.yml`, e.g. `config/local-1-first-steps.yml`. Files named `config/local-*.yml` are ignored by Git, so your token never ends up on GitHub:

   ```powershell
   Copy-Item config\field-tests\1-first-steps.yml config\local-1-first-steps.yml
   ```

2. **Fill in the copy:**
   - the token of your bot (`api_token`, required);
   - your survey links (optional);
   - in field test 5 only, the date and times of the test day (required).

   Each file says what to fill in under "STEP 1". In field tests 11, 13 and 14, you change your copy once more during the test.

3. **Start the bot with the copy**, e.g. `python bot.py config\local-1-first-steps.yml`. Without the file name, the bot uses `config/config.yml`.
4. **Empty the database:** press `u` in the running bot and confirm with `y`. Each field test then starts without the participants of an earlier test. Do this only before a test, not when you restart the bot during one.
5. **Follow the checklist** in the file ("STEP 3"). Tick off what worked and note what did not.
6. **After the test**, press `u` and `y` again. The test data are saved under `db/` and `export/` with the label `closed_<date>_<time>`, and the database is empty for the next test.

Only one bot can run with the same token at a time. Run the field tests one after another, or create a test bot for each.

## Good to Know

- **Enter the current time as the wake-up time**, except in field tests 12 and 14. All surveys are sent a few minutes after the wake-up time the tester enters. Whoever enters a time that is already over misses the links whose times have passed. In that case: `/unsubscribe`, `/subscribe`, and enter the current time.
- **Do not make the times much shorter.** The first link should come at least 2 minutes after the wake-up time; otherwise, its time may be over before the tester has typed the answer. In a version newer than v3.0.0, a reminder can come after minutes: `delayMinutes: 5` instead of `delayHours: 1`.
- **Times are on the clock of the computer running the bot.** Testers should be in the same time zone, except in field test 5, which simulates another time zone.
- **The bot does not start when the config has an error.** The error messages name the survey and the setting, with a code and the line, e.g. `E201 (line 45): Survey 'evening' in 'surveys.daily': unknown setting 'mesage' (did you mean 'message'?).` Field test 1 shows a few on purpose.
- **Something does not work?** In field tests 7 to 14, testers can report it with `/problem` or the button below `/help`. `--export` writes the reports to `problem_reports.csv`; field test 11 shows how to get them in a Telegram group. For the other field tests, add the line `problemReports: true` to your copy if your version is newer than v3.0.0. This is not possible in field test 5, where `/help` is switched off.
- **More details:** add `--debug` to the start command. The log then also shows every planned survey date.
- **Telegram menu:** the bot shows its commands in the menu of the chat (versions newer than v3.0.0). If the menu is not there yet, close the chat and open it again. If you made a menu with `/setcommands` at @BotFather, the bot keeps its order and descriptions and adds missing commands.

## Testing the Config Wizard

The page `config/config-wizard.html` (versions newer than v3.0.0, also [online](https://finnwilden.github.io/Telegram-Survey-Bot/)) needs no bot for the first five steps:

1. Switch off the internet connection and open the file with a double-click. Try the browsers your study team uses.
2. Switch between English and German.
3. *Open config.yml*: choose one of the field tests. Compare the surveys, days and times with the file.
4. Enter something wrong, e.g. the time `25:00`. The field shows an error with a code, and *Check and save* lists it.
5. *Check and save*: compare the example schedule with the dates you expect. Change the date of the subscription.
6. Enter the token of your test bot, save the file, move it into the folder `config` and start the bot with it. The bot must start without errors; `/subscribe` must lead to the dates of the example.

## From Field Test to Study

Open `config/config.yml` (or the field test closest to your study) in the config wizard, or copy it to `config/local-<study>.yml`, and adapt it:

- the subscription period;
- your survey links;
- the real survey days, e.g. `surveyDays: "1-7"` instead of `[0]`;
- the real delays, e.g. `delayMinutesAfterWakeup: 30` instead of `3`.

The [Configure](https://github.com/FinnWilden/Telegram-Survey-Bot/wiki/Configure) page of the wiki describes every setting.
