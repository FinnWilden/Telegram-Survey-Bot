# Error Messages

When the bot finds a problem in your config file, it shows a message with a code such as `E353` and the line in the file. Search for the code on this page.

* **E...** is an error. The bot does not start until you correct it. It shows all errors at once.
* **W...** is a warning. The bot runs, but a setting probably does not do what you want.

The messages have the language of your config (`language`). Words *in italics* on this page stand for something from your config.

## The file and the bot token

### E101

The config file '*file*' was not found.

Possible causes:

* The file name or folder was misspelled when starting the bot.
* The bot was started from a different folder. Start it from the folder that contains the 'config' folder.
* The file was renamed, moved or saved with a different extension (e.g. config.yml.txt).

**How to fix it:** Start the bot without a file name to use config/config.yml, or give the correct path, e.g. 'python bot.py config/test.yml'.

### E102

The config file *file* could not be read because of a formatting error*position*.

Possible causes:

* The indentation is wrong. Settings that belong together must start at exactly the same position; use spaces, not tabs.
* A text with special characters such as ':' or '#' is not in quotes.
* A quote, bracket or comma is missing or one too many.
* Technical detail: *detail*

**How to fix it:** Open the file, look at the line mentioned above and the line before it, and compare it with the example in the wiki: <https://github.com/FinnWilden/Telegram-Survey-Bot/wiki/Configure>

### E103

The config file *file* contains no settings.

**How to fix it:** Copy the settings from the config.yml that comes with the bot, and save the file.

### E104

The config file *file* has an extension the bot does not know.

**How to fix it:** Save it as .yml, .yaml or .json.

### E105

The config file *file* is not saved with the encoding UTF-8.

**How to fix it:** Save it again and choose the encoding UTF-8. In Notepad, you find it in 'Save as' next to the button 'Save'.

### E106

The config file *file* still uses the old format. These settings no longer exist: *settings*.

Possible causes:

* The config file was written for an older version of the bot. Since this version, every start, daily and end survey is defined in the section 'surveys', each with its own name, url, message, schedule, link deletion and reminder.
* 'urls', 'daily\_dates', 'daily\_times', 'end\_dates', 'end\_times', 'useDayCalculation', 'useTimeCalculation' and their settings moved into the 'schedule' of each daily and end survey; the link deletion settings per survey type moved into each survey's 'linkDeletion'; 'texts.subscribe', 'texts.daily\_reminder' and 'texts.end\_reminder' became each survey's 'message'; the end survey reminder became each survey's 'reminder'; 'surveyCommandEnabled' became 'surveyCommand: true' at one daily survey.

**How to fix it:** Rewrite the settings in the new 'surveys' section, as in the config/config.yml that comes with the bot or in the wiki: <https://github.com/FinnWilden/Telegram-Survey-Bot/wiki/Configure>

### E109

The config file *file* contains an invalid setting.

Possible causes:

* Technical detail: *detail*

**How to fix it:** Compare your file with the config.yml that comes with the bot or with the wiki: <https://github.com/FinnWilden/Telegram-Survey-Bot/wiki/Configure>

### E111

No Telegram bot token is set in 'api\_token' of *file*.

**How to fix it:** In Telegram, open @BotFather, send /mybots, choose your bot and press 'API Token'. Copy the token into 'api\_token' (keep the quotes) and save the file. Guide: <https://github.com/FinnWilden/Telegram-Survey-Bot/wiki/Create-and-Configure-Telegram-Bot>

### E112

The Telegram bot token in *file* is still the placeholder '*placeholder*'.

Possible causes:

* The token was not entered yet.
* The token was entered, but the file was not saved.
* The token was entered in a different file than *file*. Without a file name, the bot uses config/config.yml; another file must be given when starting, e.g. 'python bot.py config/test.yml'.

**How to fix it:** In Telegram, open @BotFather, send /mybots, choose your bot and press 'API Token'. Copy the token into 'api\_token' (keep the quotes) and save the file. Guide: <https://github.com/FinnWilden/Telegram-Survey-Bot/wiki/Create-and-Configure-Telegram-Bot>

### E113

The value of 'api\_token' in *file* does not look like a Telegram bot token.

Possible causes:

* A bot token looks like 123456789:AAH4x... (digits, a colon, then letters, digits, '\_' or '-').
* Only part of the token was copied, or extra characters such as spaces, line breaks, a second pair of quotes or the word 'bot' in front were copied with it.

**How to fix it:** In Telegram, open @BotFather, send /mybots, choose your bot and press 'API Token'. Copy the token into 'api\_token' (keep the quotes) and save the file. Guide: <https://github.com/FinnWilden/Telegram-Survey-Bot/wiki/Create-and-Configure-Telegram-Bot>

### E114

Telegram rejected the bot token. The bot could not log in.

Possible causes:

* The token in *file* was changed but the file was not saved.
* The token was copied incompletely or with a typo.
* A new token was created in @BotFather (/revoke). Old tokens stop working immediately; tokens do not expire on their own.
* The bot was deleted in @BotFather.
* The bot was started with a different config file than the one you edited (used: *file*).

**How to fix it:** In Telegram, open @BotFather, send /mybots, choose your bot and press 'API Token'. Copy the token into 'api\_token' (keep the quotes) and save the file. Guide: <https://github.com/FinnWilden/Telegram-Survey-Bot/wiki/Create-and-Configure-Telegram-Bot>

## A single setting

### E201

Unknown setting '*setting*' (did you mean '*suggestion*'?).

**How to fix it:** Correct the name; upper and lower case matter. If the name is right, check the indentation.

### E202

Unknown setting '*setting*'.

**How to fix it:** Check the spelling (names are case-sensitive) and the indentation. Maybe the setting belongs to a newer version of the bot. All settings are in the wiki: <https://github.com/FinnWilden/Telegram-Survey-Bot/wiki/Configure>

### E203

The setting '*setting*' is missing.

**How to fix it:** Add it as in the config.yml that comes with the bot. If it is there, check its name and its indentation.

### E204

'*setting*' must be true or false.

**How to fix it:** Remove the line to use the default value (*default*).

### E205

'*setting*' must be a text in quotes.

**How to fix it:** Remove the line to use the default value.

### E206

'*setting*' must consist of settings such as '*example*', indented below it.

**How to fix it:** Write one setting per line, each with the same number of spaces in front.

### E207

'*setting*' must be a date with a time in the format "YYYY-MM-DD HH:MM", in quotes.

**How to fix it:** For example: *setting*: "2027-03-01 08:00".

### E208

'*setting*' is in the config twice.

**How to fix it:** Remove it from the block '*block*'; the block is no longer needed.

### E209

The setting '*setting*' no longer exists.

Possible causes:

* Up to v3.0.0, participants could enter their condition themselves ('participantsEnterCondition'), or every condition was given to one person only ('uniqueConditions').
* Your study needs one of these: then keep using v3.0.0. Never change the version during a study.

**How to fix it:** Delete this line. The bot now always assigns the conditions itself. For groups of the same size, add the block 'conditions', e.g. conditions: {count: 2, blockSize: 4}. 'maxParticipants' limits the number of participants. More in the wiki: <https://github.com/FinnWilden/Telegram-Survey-Bot/wiki/Configure#conditions>

### E210

'language' must be "en" or "de".

**How to fix it:** It is the language of the texts you do not write yourself.

### E211

'maxSendDelayMinutes' must be a whole number of at least 1.

**How to fix it:** It says how many minutes late a survey link may still be sent, e.g. after an internet outage.

### E212

'maxParticipants' must be a whole number of at least 1.

**How to fix it:** After this many participants, nobody else can subscribe. Remove the line if there is no limit.

### E213

'participantNumberDigits' must be a whole number from 1 to *maximum*.

**How to fix it:** It is the number of digits of the participant numbers. Remove the line to use the default value.

### E214

'participantNumberStart' must be a whole number of at least 1.

**How to fix it:** Participants then get consecutive numbers from this one on. Remove the line for random numbers.

### E215

'participantNumberPrefix' must be a text in quotes with at most 10 characters and may only contain letters (a-z, A-Z), digits, '-' and '\_'.

**How to fix it:** For example: participantNumberPrefix: "P".

### E216

'urlTemplate' must be a link in quotes.

**How to fix it:** It is used for every survey without its own 'url', e.g. urlTemplate: `"https://www.surveysite.com/?q={survey}&r={participant}"`.

### E217

'randomisationSeed' must be a whole number.

**How to fix it:** It is only meant for tests: with a seed, the random draws can be predicted. Remove the line for a real study.

### E218

'texts.weekday\_names' must contain the names of all 7 days from Monday to Sunday, separated by commas.

**How to fix it:** For example: "Mon, Tue, Wed, Thu, Fri, Sat, Sun".

### E221

'analysisExport.dailyTime' must be a time in the format "HH:MM" in quotes, e.g. "03:00".

**How to fix it:** The files for the data analysis are then written every day at this time. Remove the line if you do not need this.

### E222

'analysisExport.separator' must be ";", "," or "\t" (tab).

**How to fix it:** It separates the columns of the files for the data analysis.

### E223

'analysisExport.adminIds' must be a list of Telegram IDs, e.g. adminIds: \[123456789\].

**How to fix it:** These people can request the files for the data analysis with /export.

### E224

'problemReports' must be true, or a block with the setting 'groupId', indented below it.

**How to fix it:** With true, reports are only stored. With 'groupId', they are also sent to a Telegram group.

### E225

'problemReports.groupId' must be the ID of a Telegram group, a negative number such as -1001234567890.

**How to fix it:** To find it, start the bot without this setting and add it to the group: the log then shows the ID.

### E226

'studyGroup' must be a block with the setting 'groupId', indented below it.

**How to fix it:** The bot then tells this Telegram group of the study team how the study is going.

### E227

'studyGroup.groupId' must be the ID of a Telegram group, a negative number such as -1001234567890.

**How to fix it:** To find it, start the bot without this setting and add it to the group: the log then shows the ID.

### E228

'studyGroup.statusMinutes' must be a whole number greater than 0.

**How to fix it:** At least this many minutes are between two summaries in the group, e.g. 30.

### E229

'excludedDates.dates' must be a list with at least one date.

**How to fix it:** For example: dates: \["2027-12-24", "2027-12-25"\]. Remove 'excludedDates' if there are surveys on every date.

### E231

'conditions.count' must be a whole number of at least 2.

**How to fix it:** It is the number of conditions (groups) of the study. Remove the block 'conditions' if the study has none.

### E232

'conditions.blockSize' must be a multiple of the number of conditions (*count*), e.g. *example*.

**How to fix it:** Every block of this many participants then contains each condition equally often. Remove the line to assign everyone independently of the others.

### E233

'*setting*' must be "random", a list with *count* codes (for *numbers*), or codes with their number, e.g. {*first*: "X4"}.

**How to fix it:** Allowed numbers: *numbers*.

### E234

'*setting*' may only contain texts in quotes with letters (a-z, A-Z), digits, '-' and '\_', at most 20 characters each.

**How to fix it:** For example: "X4".

### E235

'*setting*' contains a code more than once.

**How to fix it:** Every value needs its own code.

### E236

'excludedDates.dates' contains '*value*', which is not a date in the format "YYYY-MM-DD".

**How to fix it:** For example: "2027-12-24".

### E237

'excludedDates.messageDaysBefore' must be a whole number from 0 to 7.

**How to fix it:** 1 sends the message on the day before, 0 on the excluded date itself.

### E238

'excludedDates.messageTime' must be a time in the format "HH:MM".

**How to fix it:** Write it in quotes, e.g. "18:00". Without quotes, 18:00 is read as the number 1080.

## The settings of a survey

### E301

'surveys' must contain the sections 'start', 'daily' and 'end', each with a list of surveys.

**How to fix it:** See the config/config.yml that comes with the bot.

### E302

'surveys' contains the unknown section '*section*'.

**How to fix it:** Allowed are 'start', 'daily' and 'end', and 'alternative' for surveys that are sent instead of another one.

### E303

'surveys.*section*' must be a list of surveys, each starting with '- name: ...'.

**How to fix it:** Write a hyphen and a space in front of the first setting of every survey.

### E304

Must consist of settings such as 'name', 'url' and 'message'.

**How to fix it:** See the config/config.yml that comes with the bot.

### E305

'*setting*' cannot be used here.

**How to fix it:** An alternative survey is sent instead of a daily survey with 'randomisation' and uses the settings of that survey. Remove '*setting*'.

### E310

'name' is missing.

**How to fix it:** Every survey needs a unique name, e.g. name: "morning".

### E311

'name' must be at most *maximum* characters long and may only contain letters (a-z, A-Z), digits, '-' and '\_'.

**How to fix it:** For example: name: "morning".

### E312

'url' is missing. It is the link to the survey.

**How to fix it:** For example: url: `"https://..."`. Instead, you can write one 'urlTemplate' for all surveys. For a message without a link, write url: false.

### E313

'url' must be a link in quotes, or a list with one link per condition.

**How to fix it:** For example: url: `"https://..."`.

### E314

'*setting*' is missing. It is the text sent to the participants.

**How to fix it:** For example: *setting*: "Here is your survey:".

### E315

'*setting*' must be a text in quotes.

**How to fix it:** For example: *setting*: "Here is your survey:".

### E316

'surveyCommand' is only available for daily surveys.

**How to fix it:** Remove it here.

### E317

With url: false, participants only get a message, but '*setting*' needs a link.

**How to fix it:** Add the link as 'url', or remove '*setting*'.

### E320

'randomisation' is only available for daily surveys.

**How to fix it:** Remove it here.

### E321

'randomisation' must consist of the settings 'mode' and 'probability'.

**How to fix it:** For example: randomisation: {mode: "send\_or\_skip", probability: 0.5}.

### E322

'randomisation.mode' must be "choose" (this survey or an alternative one), "send\_or\_skip" (this survey or nothing) or "parameter\_only" (always this survey, the link says which version).

**How to fix it:** There is no default, because the choice depends on the design of your study.

### E323

'randomisation.probability' is missing. It is the probability of w = 1.

**How to fix it:** Write a number from 0 to 1, e.g. 0.5, or one such number per condition.

### E324

'randomisation.alternative' must be the name of a survey in 'surveys.alternative'.

**How to fix it:** It is sent instead of this one if w = 0.

### E325

'randomisation.alternative' is only used with mode: "choose".

**How to fix it:** Remove it or change the mode.

### E326

'surveyCommand' cannot be used together with 'randomisation', because /survey would send the link without a random draw.

**How to fix it:** Use another daily survey for /survey, or remove one of the two settings.

### E327

'randomisation.probability' has no value for condition *conditions*.

**How to fix it:** Every condition needs one.

### E328

'randomisation.probability' contains the condition *conditions*.

**How to fix it:** The conditions of this study are *numbers*.

### E329

'randomisation.probability' has *given* values, but the number of conditions of the study is *count*.

**How to fix it:** Give one value for all conditions or one per condition.

### E330

'randomisation.probability' must be a number from 0 to 1, written with a point, e.g. 0.5, or one such number per condition, e.g. {1: 0.3, 2: 0.6}.

**How to fix it:** It is the probability of w = 1.

### E340

Start surveys are sent right after subscribing and have no 'schedule'.

**How to fix it:** Remove it, or move the survey to 'surveys.daily' or 'surveys.end'.

### E341

'schedule' is missing.

**How to fix it:** Daily and end surveys need a schedule that says when they are sent.

### E342

'schedule' must consist of settings such as 'surveyDays' and 'times'.

**How to fix it:** Write one setting per line, indented below 'schedule'.

### E343

'schedule' does not say on which days the survey is sent.

**How to fix it:** Add 'surveyDays' (days after the subscription, e.g. surveyDays: \[1, 2, 3\]) or 'dates' (e.g. dates: \["2027-03-25"\]).

### E344

'schedule' does not say at which times the survey is sent.

**How to fix it:** Add 'times' (e.g. times: \["10:00", "18:30"\]), 'delayMinutesAfterWakeup' (minutes after the wake-up time) or 'delayMinutesAfterWorkStart' (minutes after the start of work).

### E345

'schedule.*setting*' is only used with '*needed*'.

**How to fix it:** Remove it or change that setting.

### E346

'schedule.*setting*' and 'schedule.*other*' cannot be used together.

**How to fix it:** Remove one of them.

### E347

'schedule.*setting*' is missing.

**How to fix it:** For example: *setting*: *example*.

### E348

'schedule.*setting*' must be a list with at least one entry.

**How to fix it:** For example: *setting*: *example*.

### E349

'schedule.*setting*' contains *values* more than once.

**How to fix it:** Remove the repetition.

### E350

'schedule.surveyDays' must contain whole numbers of at least 0 (0 = day of subscription, 1 = the day after, ...) or ranges such as "1-7", but it contains *value*.

**How to fix it:** For example: surveyDays: \[1, 2, 3\].

### E351

'schedule.surveyDays' contains the range *value*.

**How to fix it:** Its last day must be at most *maximum*.

### E352

'schedule.dates' contains '*value*', which is not a date in the format "YYYY-MM-DD".

**How to fix it:** For example: "2027-03-25".

### E353

'schedule.times' contains *value*, which is not a time in the format "HH:MM".

**How to fix it:** Write every time in quotes, e.g. "18:30". Without quotes, 18:30 is read as the number 1110.

### E354

'schedule.delayMinutesAfterWorkStart' must be a whole number from 0 to *maximum*, or a list such as delayMinutesAfterWorkStart: \[0, 240\].

**How to fix it:** It says how many minutes after the usual start of work the survey is sent.

### E355

'schedule.*setting*' cannot be used when 'delayMinutesAfterWakeup' is a list.

**How to fix it:** Remove it; the list says how often the survey is sent.

### E356

'schedule.delayMinutesAfterWakeup' must contain whole numbers greater than 0, e.g. delayMinutesAfterWakeup: \[30, 150\].

**How to fix it:** It says how many minutes after the wake-up time the survey is sent; with a list it is sent several times a day.

### E357

'schedule.surveysPerDay' must be a whole number greater than 0.

**How to fix it:** Better: write a list, e.g. delayMinutesAfterWakeup: \[30, 150\], and remove 'surveysPerDay'.

### E358

'schedule.delayMinutesBetweenSurveys' must be a whole number greater than 0. It is needed when 'surveysPerDay' is more than 1.

**How to fix it:** Better: write a list, e.g. delayMinutesAfterWakeup: \[30, 150\], and remove both settings.

### E359

'schedule.randomTimeShiftMinutes' must be a whole number of at least 0.

**How to fix it:** It says by how many minutes a survey can be sent earlier or later at random.

### E361

'schedule.weekdays' must be weekdays such as "Mon-Fri" or \["Mon", "Wed"\], or "workingDays" for the days the participant chooses when subscribing, but it contains *value*.

**How to fix it:** Write the days in English or German.

### E362

'schedule.countOnlyMatchingDays' is only used with 'weekdays'.

**How to fix it:** Add 'weekdays', or remove it.

### E363

'schedule.countOnlyMatchingDays' is only used with 'surveyDays', because 'dates' are not counted.

**How to fix it:** Remove it.

### E364

This survey is never sent, because none of the 'dates' is on one of the 'weekdays'.

**How to fix it:** Change the dates or the weekdays.

### E370

'linkDeletion' must consist of settings such as 'deleteDelayMinutes'.

**How to fix it:** Write one setting per line, indented below 'linkDeletion'.

### E371

'linkDeletion.deleteAtNewLink' is only available for daily and end surveys, because a start survey is sent only once.

**How to fix it:** Remove it here.

### E372

'linkDeletion.deleteAtSubscriptionDeadline' is only available for start surveys.

**How to fix it:** Remove it here.

### E373

'linkDeletion.deleteDelayMinutes' must be a whole number of at least *minimum*.

**How to fix it:** It says how many minutes after sending the link is deleted.

### E380

'reminder' must consist of settings such as 'delayHours' and 'message'.

**How to fix it:** Write one setting per line, indented below 'reminder'.

### E381

'reminder.delayHours' must be a whole number greater than 0.

**How to fix it:** It says how many hours after the link the reminder is sent. For minutes, write 'delayMinutes' instead.

### E382

'reminder.delayMinutes' must be a whole number greater than 0.

**How to fix it:** It says how many minutes after the link the reminder is sent.

### E383

'reminder.delayHours' and 'reminder.delayMinutes' cannot be used together.

**How to fix it:** Remove one of them. For one and a half hours, write delayMinutes: 90.

## Settings that do not fit together

### E401

The subscription start date is after the subscription deadline.

**How to fix it:** Correct 'subscription\_start\_date' or 'subscription\_deadline'.

### E404

'problemReports' needs the command /help, which shows the button for reporting a problem.

**How to fix it:** Remove 'help.helpEnabled: false' or 'problemReports'.

### E405

'problemReports.allowScreenshots' needs 'problemReports.groupId'.

**How to fix it:** Screenshots are only passed on to the group and not stored. Add the group, or remove the setting.

### E408

'studyGroup' needs the ID of the Telegram group of the study team.

**How to fix it:** Add 'groupId' to the block 'studyGroup' or 'problemReports'. To find the ID, start the bot without this block and add it to the group: the log then shows it.

### E411

'surveys.start' needs at least one survey.

**How to fix it:** Its link is sent right after subscribing.

### E412

'surveys' needs at least one daily or end survey in 'surveys.daily' or 'surveys.end'.

**How to fix it:** Add a survey with a schedule.

### E413

The survey name '*name*' is used twice (in '*first*' and '*second*').

**How to fix it:** Every survey needs its own name.

### E414

'surveyCommand: true' is set for several daily surveys (*names*).

**How to fix it:** /survey can only send the link of one survey.

### E421

Survey '*name*' has *given* urls, but 'conditions.count' is *count*.

**How to fix it:** Give it one url for all conditions or a list with *count* urls, one per condition.

### E423

The surveys have different numbers of urls (*details*).

**How to fix it:** Give every survey either one url for all conditions or one url per condition, the same number in every survey.

### E424

'urlTemplate' must contain '{survey}', because it is used for several surveys (*names*), which would all have the same link.

**How to fix it:** The bot replaces it with the name of the survey.

### E425

A url contains '{condition}', but the study has only one condition.

**How to fix it:** Remove it, or add the block 'conditions' with the number of conditions, e.g. conditions: {count: 2}.

### E431

Survey '*name*': there is no survey '*alternative*' in 'surveys.alternative'.

**How to fix it:** Add it there with 'name', 'url' and 'message'. It is sent if w = 0.

### E432

The survey '*name*' in 'surveys.alternative' is never sent.

**How to fix it:** Write its name into 'randomisation.alternative' of a daily survey, or remove it.

### E433

Url '*url*' of survey '*name*' must contain '{within}', because with mode: "parameter\_only" the survey tool only learns the result of the randomisation from the link.

**How to fix it:** Add it, e.g. &w={within}.

### E434

The url of survey '*name*' contains '*placeholder*', but the survey has no 'randomisation'.

**How to fix it:** Remove the placeholder, or add the block 'randomisation' to the survey.

### E441

'schedule.randomTimeShiftMinutes' is *shift*, but two dates of this survey are only *gap* minutes apart, so the later one could be sent first.

**How to fix it:** Use at most *maximum*.

### E442

'schedule.randomTimeShiftMinutes' is *shift*, but the survey at *time* could be sent on the day before or after.

**How to fix it:** Use a smaller shift or other times.

### E443

'schedule.randomTimeShiftMinutes' is *shift*, but the survey *delay* minutes after the wake-up time or start of work could be sent before it, and even on the day before. The numbers in '*setting*' must be at least *shift*.

**How to fix it:** Use a smaller shift or other times.

### E451

Url '*url*' contains '*written*'.

**How to fix it:** Write '*placeholder*' exactly like this to insert *meaning*.

### E452

A url contains the placeholder '{participant}', but 'useParticipantNumbers' is false.

**How to fix it:** Remove 'useParticipantNumbers' to use participant numbers, or remove the placeholder.

### E453

Url '*url*' must contain '{participant}', because another url contains it.

**How to fix it:** Otherwise, these answers could not be matched to a participant. Add it, e.g. &r={participant}.

### E454

Url '*url*' must contain '{participant}', because 'useParticipantNumbers' is true.

**How to fix it:** Add it, e.g. &r={participant}, or remove 'useParticipantNumbers'.

## Warnings

### W101

'*setting*' is in the same block twice, also in line *other*. Only the last one counts.

**How to fix it:** Remove one of the two.

### W201

'linkDeletion.deleteDelayMinutes' is *limit* minutes (48 hours) or more. Telegram only allows bots to delete messages within 48 hours, so these links will not be deleted.

**How to fix it:** Use a smaller number.

### W202

Start links sent more than 48 hours before the subscription deadline (*deadline*) cannot be deleted at the deadline, because Telegram only allows bots to delete messages within 48 hours.

**How to fix it:** Use 'deleteDelayMinutes' with less than 2880 to delete them earlier.

### W203

Survey links overlap: with the current 'linkDeletion' settings of the surveys, some links are still shown when the next link arrives (*details*). (Calculated for a participant who subscribes at the wake-up time they enter; random time shifts are not included.)

**How to fix it:** If every link should disappear before the next one is sent, set 'deleteOldLinksBeforeNewLink: true'. If the overlap is intended, ignore this warning.

### W301

'schedule.randomTimeShiftMinutes' is *shift*, but the dates of this survey are partly only *gap* minutes apart. A link can therefore come before the one of an earlier date.

**How to fix it:** With at most *maximum*, this cannot happen.

### W302

The end survey '*end*' can come before the last link of '*daily*', because '*daily*' counts only matching days, which makes the study longer.

**How to fix it:** Use the same 'weekdays' and 'countOnlyMatchingDays: true' for both, or a later day.

### W303

Some survey links contain {prompt}, but not those of *names*. The answers to these surveys can only be connected with the delivery protocol by participant number and time.

**How to fix it:** Add {prompt} to these links, too. If this is intended, ignore this warning.

### W304

'randomisationSeed' is set, so the random draws can be predicted.

**How to fix it:** Remove it before a real study; it is only meant for tests.

### W305

'participantChanges.wakeupTime' has no effect, because no survey depends on the wake-up time.

**How to fix it:** Participants do not see the command /wakeup. Remove the setting, or use 'delayMinutesAfterWakeup' in a survey.

### W306

'participantChanges.workingDays' has no effect, because no survey depends on the working days.

**How to fix it:** Participants do not see the command /workingdays. Remove the setting, or use 'weekdays: "workingDays"' in a survey.

### W307

'participantChanges.workStart' has no effect, because no survey depends on the start of work.

**How to fix it:** Participants do not see the command /workstart. Remove the setting, or use 'delayMinutesAfterWorkStart' in a survey.

### W308

'excludedDates.*setting*' has no effect without 'excludedDates.message'.

**How to fix it:** Add the text of the message, or remove the setting. Without a message, participants are not told about the dates.
