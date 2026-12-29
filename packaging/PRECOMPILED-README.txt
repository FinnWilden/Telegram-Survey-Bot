Telegram Survey Bot
===================

This archive contains a precompiled Telegram Survey Bot for this operating
system. Python does not need to be installed. The editable config/config.yml
is a separate file next to the executable; it is not embedded in the EXE.

First-time setup
----------------

1. Keep the whole extracted folder together; do not move the executable out
   of its folder.
2. Open config/config-wizard.html in your browser. The page guides you through
   the settings and saves a config.yml; replace the one in the config folder
   with it. It works without the internet and never sends your bot token.
   Or edit config/config.yml by hand, or prepare a different YAML/JSON config
   file and pass its path when starting the bot. The selected file must contain
   your bot token and study settings; the packaged file has only a placeholder
   token, example URLs and the settings every study needs. All other settings
   are optional; the project wiki explains them and their default values:
   https://github.com/FinnWilden/Telegram-Survey-Bot/wiki/Configure
3. Keep the db and log folders. The bot stores its database and logs there.
   Back up the db folder regularly; it contains participant state.
4. Start the executable from the extracted Telegram-Survey-Bot folder.

Starting the bot
----------------

Windows:
  Double-click Survey-Bot.exe, or run it from PowerShell/Command Prompt.
  To use a different configuration file, pass its path as the first argument:
  .\Survey-Bot.exe "C:\path\to\config.yml"

Linux:
  Open a terminal in the extracted Telegram-Survey-Bot folder and run:
  chmod +x Survey-Bot
  ./Survey-Bot
  To use a different configuration file:
  ./Survey-Bot "/path/to/config.yml"

macOS:
  Open a terminal in the extracted Telegram-Survey-Bot folder and run:
  ./Survey-Bot
  To use a different configuration file:
  ./Survey-Bot "/path/to/config.yml"

If no configuration path is supplied, the bot reads config/config.yml from
the extracted folder beside the executable, regardless of the current
working directory. This is a normal, editable file, not a copy embedded in
the executable. Relative paths passed as arguments are resolved from the
current working directory. Start the bot from the extracted folder so its
database and logs are also stored there.

Getting the data
----------------

Windows: double-click Export-Data.bat
macOS:   double-click Export-Data.command
Linux:   run ./export-data.sh in a terminal

This writes the files for the data analysis into the folder "analysis", also
while the bot is running. They contain no Telegram IDs. If your config file is
not config/config.yml, drag it onto Export-Data.bat, or name it after the
command on macOS and Linux. The wiki explains the files:
https://github.com/FinnWilden/Telegram-Survey-Bot/wiki/Data-Analysis

Updating from an older version
------------------------------

Config files of v3.0.0 still work, except for the settings
'participantsEnterCondition' and 'uniqueConditions', which no longer exist.
The bot names them at the start. You can open your old file in the config
wizard and save it again.

Since the 'surveys' section was introduced, config files of older versions
(v2.0.0 and older, with 'urls', 'daily_times', 'endSurveyReminderEnabled' and
so on) are no longer read. The bot then does not start and lists the old settings. Rewrite
them in the 'surveys' section as shown in the new config/config.yml and in the
wiki. The database is converted automatically, but survey dates and reminders
planned by an older version belong to no survey of the new config and are not
sent any more (the bot names them at startup). Update between studies, not
while participants are still receiving surveys.

The easiest way is to extract the new version into a new folder and to keep the
old folder as a backup. If you continue with an old db folder instead, press u
and then y once after the first start. This saves the old study and empties the
database. Otherwise, participants of the old study still count as subscribed and
cannot subscribe again.

The macOS build is not code-signed or notarized. macOS may warn or block it.
Do not bypass security warnings unless you trust the source of the download.

Keep this folder in a stable location while the bot runs. Stop it with
Ctrl+C when running in a terminal. Do not share your config file or database:
the configuration contains your bot token and the database contains study
participant data.
