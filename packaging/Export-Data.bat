@echo off
rem Writes the files for the data analysis into the folder "analysis" next to this file.
rem Double-click it at any time, also while the bot is running.
rem Do you use another config file than config\config.yml? Then drag that file onto this one.
setlocal
set "CONFIG=%~1"
cd /d "%~dp0"
if not defined CONFIG set "CONFIG=config\config.yml"
.\Survey-Bot.exe "%CONFIG%" --export analysis
if errorlevel 1 goto failed
start "" "analysis"
exit /b 0
:failed
pause
exit /b 1
