/*
The page of the config wizard. All content is set as text, never as HTML, and nothing leaves the page.
*/
"use strict";
{
  // Every text of the page: [English, German]
  const TEXT = {
    title: ["Config wizard for the survey bot", "Config-Assistent für den Umfrage-Bot"],
    website: ["This website fits the newest version of the bot. Newer versions than v3.0.0 also contain this page, exactly for your version: config/config-wizard.html in the folder of the bot.",
      "Diese Webseite passt zur neuesten Version des Bots. Neuere Versionen als v3.0.0 enthalten diese Seite auch selbst, genau für deine Version: config/config-wizard.html im Ordner des Bots."],
    privacy: ["Creates the file config.yml. Everything stays in this page: it works without the internet and never sends your bot token anywhere.",
      "Erstellt die Datei config.yml. Alles bleibt auf dieser Seite: Sie funktioniert ohne Internet und sendet deinen Bot-Token nirgendwohin."],
    load: ["Open config.yml", "config.yml öffnen"], new: ["Start again", "Neu beginnen"], switchLanguage: ["Deutsch", "English"],
    back: ["Back", "Zurück"], next: ["Next", "Weiter"], download: ["Save config.yml", "config.yml speichern"],
    stepStudy: ["Study", "Studie"], stepSurveys: ["Surveys", "Umfragen"], stepGroups: ["Groups and numbers", "Gruppen und Nummern"],
    stepTexts: ["Texts", "Texte"], stepMore: ["More", "Weiteres"], stepSave: ["Check and save", "Prüfen und speichern"],
    errors: ["%n% to correct", "%n% zu korrigieren"], noErrors: ["No errors", "Keine Fehler"],
    reallyNew: ["Discard all changes and start again?", "Alle Änderungen verwerfen und neu beginnen?"],
    reallyLoad: ["Discard all changes and open the file?", "Alle Änderungen verwerfen und die Datei öffnen?"],
    loaded: ["%file% was opened. Comments in the file are not kept when you save it.", "%file% wurde geöffnet. Kommentare in der Datei bleiben beim Speichern nicht erhalten."],
    noteUnknown: ["The setting '%setting%' does not exist and was left out.", "Die Einstellung '%setting%' gibt es nicht. Sie wurde weggelassen."],
    noteType: ["'%setting%' could not be read and was left out.", "'%setting%' konnte nicht gelesen werden und wurde weggelassen."],
    noteRemoved: ["The setting '%setting%' no longer exists and was left out. The bot always assigns the conditions itself; see 'Groups and numbers'.",
      "Die Einstellung '%setting%' gibt es nicht mehr. Sie wurde weggelassen. Der Bot teilt die Bedingungen immer selbst zu; siehe 'Gruppen und Nummern'."],

    language: ["Language of the bot", "Sprache des Bots"],
    languageHelp: ["For all texts you do not write yourself, and for the operator console.", "Für alle Texte, die du nicht selbst schreibst, und für die Bedienung des Bots."],
    english: ["English", "Englisch"], german: ["German", "Deutsch"],
    token: ["Bot token", "Bot-Token"],
    tokenHelp: ["From @BotFather in Telegram. You can also leave this empty and write the token into the file later.",
      "Von @BotFather in Telegram. Du kannst das Feld auch leer lassen und den Token später in die Datei schreiben."],
    show: ["Show", "Anzeigen"],
    period: ["When can people subscribe?", "Wann können sich Personen anmelden?"], from: ["From", "Von"], until: ["Until", "Bis"],
    maxParticipants: ["Highest number of participants", "Höchstzahl der Teilnehmenden"], noLimit: ["empty: no limit", "leer: keine Grenze"],
    timeZones: ["Participants are in different time zones", "Teilnehmende sind in verschiedenen Zeitzonen"],
    timeZonesHelp: ["The bot asks for the local time when people subscribe.", "Der Bot fragt bei der Anmeldung nach der Ortszeit."],

    start: ["Start surveys", "Startumfragen"], startHelp: ["Sent once, right after the subscription.", "Werden einmal gesendet, direkt nach der Anmeldung."],
    daily: ["Daily surveys", "Tägliche Umfragen"], dailyHelp: ["Sent again and again, according to their schedule.", "Werden immer wieder gesendet, nach ihrem Zeitplan."],
    end: ["End surveys", "Endumfragen"], endHelp: ["Sent at the end of the study, according to their schedule.", "Werden am Ende der Studie gesendet, nach ihrem Zeitplan."],
    alternative: ["Alternative surveys", "Alternative Umfragen"],
    alternativeHelp: ["Only sent instead of a daily survey, if the random draw decides so.", "Werden nur statt einer täglichen Umfrage gesendet, wenn die Zufallsziehung es entscheidet."],
    addSurvey: ["Add a survey", "Umfrage hinzufügen"], remove: ["Remove", "Entfernen"], duplicate: ["Duplicate", "Verdoppeln"],
    reallyRemove: ["Remove the survey '%name%'?", "Die Umfrage '%name%' entfernen?"],
    name: ["Name", "Name"], nameHelp: ["Letters, digits, - and _. Participants can see it in links with {survey}, so use neutral names such as s01.",
      "Buchstaben, Ziffern, - und _. In Links mit {survey} können Teilnehmende ihn sehen, nimm deshalb neutrale Namen wie s01."],
    message: ["Message with the link", "Nachricht mit dem Link"],
    noUrl: ["Only a message, without a link", "Nur eine Nachricht, ohne Link"],
    noUrlHelp: ["For example a tip that is the intervention itself", "Zum Beispiel ein Tipp, der selbst die Intervention ist"],
    noLink: ["no link", "kein Link"],
    url: ["Link to the survey", "Link zur Umfrage"], urlCondition: ["Link for condition %n%", "Link für Bedingung %n%"],
    ownUrl: ["This survey has its own link", "Diese Umfrage hat einen eigenen Link"],
    urlPerCondition: ["Another link for every condition", "Ein anderer Link für jede Bedingung"],
    insert: ["Insert:", "Einfügen:"],
    when: ["Days", "Tage"], daysAfter: ["Days after the subscription", "Tage nach der Anmeldung"], fixedDates: ["Fixed dates", "Feste Daten"],
    daysHelp: ["For example 1-7 or 1, 3, 5. 0 is the day of the subscription.", "Zum Beispiel 1-7 oder 1, 3, 5. 0 ist der Tag der Anmeldung."],
    datesHelp: ["Year-month-day, separated by commas: 2027-03-25, 2027-03-26", "Jahr-Monat-Tag, durch Kommas getrennt: 2027-03-25, 2027-03-26"],
    weekdays: ["Only on some weekdays", "Nur an manchen Wochentagen"], everyDay: ["Every day", "Jeden Tag"],
    chosenDays: ["Only on these weekdays", "Nur an diesen Wochentagen"], workingDays: ["Only on the participant's working days", "Nur an den Arbeitstagen der Person"],
    botAsks: ["The bot asks for this when people subscribe.", "Der Bot fragt bei der Anmeldung danach."],
    countMatching: ["Count only these days", "Nur diese Tage zählen"],
    countMatchingHelp: ["Then nobody misses a survey, but the study takes longer. Without it, all other days are left out.",
      "Dann entfällt für niemanden eine Umfrage, aber die Studie dauert länger. Ohne das fallen die anderen Tage weg."],
    dayNames: ["Monday,Tuesday,Wednesday,Thursday,Friday,Saturday,Sunday", "Montag,Dienstag,Mittwoch,Donnerstag,Freitag,Samstag,Sonntag"],
    clock: ["Time of day", "Tageszeit"], times: ["Times", "Uhrzeiten"], fixedTimes: ["At fixed times", "Zu festen Uhrzeiten"],
    afterWakeup: ["After the wake-up time", "Nach der Aufwachzeit"],
    afterWork: ["After the start of work", "Nach dem Arbeitsbeginn"],
    timesHelp: ["Hours:minutes, separated by commas: 10:00, 18:30", "Stunden:Minuten, durch Kommas getrennt: 10:00, 18:30"],
    delayMinutesAfterWakeup: ["Minutes after the wake-up time", "Minuten nach der Aufwachzeit"],
    delayMinutesAfterWorkStart: ["Minutes after the start of work", "Minuten nach dem Arbeitsbeginn"],
    delaysHelp: ["Separated by commas: 30, 240", "Durch Kommas getrennt: 30, 240"],
    shift: ["Random time shift in minutes", "Zufällige Verschiebung in Minuten"],
    shiftHelp: ["Every survey comes up to this many minutes earlier or later. Empty: exactly on time.", "Jede Umfrage kommt bis zu so viele Minuten früher oder später. Leer: genau pünktlich."],
    options: ["Reminder, deleting the link and other options", "Erinnerung, Löschen des Links und weitere Optionen"],
    reminder: ["Remind people who have not answered", "An die Umfrage erinnern"],
    reminderHelp: ["The bot asks whether they filled out the survey. It cannot see this itself.", "Der Bot fragt, ob die Umfrage ausgefüllt wurde. Er kann das nicht selbst sehen."],
    reminderDelay: ["Time after the link", "Zeit nach dem Link"], reminderUnit: ["Unit", "Einheit"],
    hours: ["hours", "Stunden"], minutes: ["minutes", "Minuten"], reminderMessage: ["Question", "Frage"],
    deleteNew: ["Delete the link when the next one of this survey arrives", "Den Link löschen, wenn der nächste dieser Umfrage kommt"],
    deleteDeadline: ["Delete the link when the subscription period ends", "Den Link löschen, wenn die Anmeldefrist endet"],
    deleteDelay: ["Delete the link after this many minutes", "Den Link nach so vielen Minuten löschen"], never: ["empty: never", "leer: nie"],
    command: ["Participants can request this link with /survey", "Teilnehmende können diesen Link mit /survey anfordern"],
    draw: ["Draw at random at every date (micro-randomized trial)", "Bei jedem Termin zufällig ziehen (mikro-randomisierte Studie)"],
    drawHelp: ["The bot draws w = 1 or w = 0 for each person and date.", "Der Bot zieht für jede Person und jeden Termin w = 1 oder w = 0."],
    modeHelp: ["Is the message itself your intervention? Then choose one of the first two. Does the intervention come only behind the link? Then choose the third.",
      "Ist schon die Nachricht deine Intervention? Dann nimm eine der ersten beiden. Kommt die Intervention erst hinter dem Link? Dann nimm die dritte."],
    mode: ["What happens?", "Was passiert?"],
    choose: ["w = 1: this survey, w = 0: an alternative survey", "w = 1: diese Umfrage, w = 0: eine alternative Umfrage"],
    sendOrSkip: ["w = 1: this survey, w = 0: nothing is sent", "w = 1: diese Umfrage, w = 0: nichts wird gesendet"],
    parameterOnly: ["Always this survey; w is in the link ({within})", "Immer diese Umfrage; w steht im Link ({within})"],
    alternativeSurvey: ["Alternative survey", "Alternative Umfrage"],
    probability: ["Probability of w = 1", "Wahrscheinlichkeit von w = 1"], probabilityCondition: ["Probability of w = 1 in condition %n%", "Wahrscheinlichkeit von w = 1 in Bedingung %n%"],
    probabilityHelp: ["From 0 to 1, e.g. 0.5", "Von 0 bis 1, z. B. 0.5"], perCondition: ["Another probability for every condition", "Eine andere Wahrscheinlichkeit für jede Bedingung"],
    pleaseChoose: ["Please choose", "Bitte wählen"],

    conditions: ["The study has several conditions (groups)", "Die Studie hat mehrere Bedingungen (Gruppen)"],
    conditionsHelp: ["The bot assigns every person to one of them at random.", "Der Bot teilt jede Person zufällig einer davon zu."],
    count: ["Number of conditions", "Anzahl der Bedingungen"], assignment: ["Assignment", "Zuteilung"],
    simple: ["Every person independently (groups can differ in size)", "Jede Person unabhängig (Gruppen können verschieden groß werden)"],
    blocks: ["In blocks of %n% (groups stay equally large)", "In Blöcken von %n% (Gruppen bleiben gleich groß)"],
    codes: ["Choose the codes for the links yourself", "Codes für die Links selbst festlegen"],
    codesHelp: ["In the links, {condition} is always a code, so participants cannot see their condition. If you do not choose the codes, the bot invents them and shows them in its log.",
      "In den Links ist {condition} immer ein Code, damit Teilnehmende ihre Bedingung nicht sehen. Wenn du die Codes nicht festlegst, erfindet der Bot welche und zeigt sie im Log."],
    withinCodesHelp: ["The same for the result of the random draw, {within}.", "Dasselbe für das Ergebnis der Zufallsziehung, {within}."],
    withinCodes: ["Choose the codes for w = 0 and w = 1 yourself", "Codes für w = 0 und w = 1 selbst festlegen"],
    code: ["Code for %n%", "Code für %n%"], generated: ["empty: the bot makes one", "leer: der Bot erzeugt einen"],
    numbers: ["Participant numbers", "Teilnehmernummern"], numbersHelp: ["They replace {participant} in the links and identify people in the exported files.", "Sie ersetzen {participant} in den Links und kennzeichnen Personen in den exportierten Dateien."],
    numbering: ["How the bot assigns them", "So vergibt der Bot sie"],
    randomNumbers: ["Random numbers", "Zufällige Nummern"], consecutive: ["One after the other, in the order of the subscription", "Fortlaufend, in der Reihenfolge der Anmeldung"],
    firstNumber: ["First number", "Erste Nummer"], digits: ["Number of digits", "Anzahl der Ziffern"], prefix: ["Text in front of the number", "Text vor der Nummer"],
    template: ["One link for all surveys", "Ein Link für alle Umfragen"],
    templateHelp: ["For surveys without their own link, e.g. https://www.soscisurvey.de/project/?q={survey}&r={participant}", "Für Umfragen ohne eigenen Link, z. B. https://www.soscisurvey.de/projekt/?q={survey}&r={participant}"],

    textsHelp: ["Empty fields have the default text you see in grey.", "Leere Felder haben den Standardtext, den du in Grau siehst."],
    helpText: ["Answer to /help", "Antwort auf /help"], surveyCommandHelp: ["Line about /survey in this answer", "Zeile über /survey in dieser Antwort"],

    problemReports: ["Participants can report technical problems", "Teilnehmende können technische Probleme melden"],
    problemReportsHelp: ["/help then has a button for it.", "/help hat dann einen Knopf dafür."],
    groupId: ["ID of the Telegram group of the study team", "ID der Telegram-Gruppe des Studienteams"],
    groupIdHelp: ["Empty: reports are only stored, or go to the group below. To find the ID, start the bot without it and add the bot to the group; the log shows it.",
      "Leer: Meldungen werden nur gespeichert oder gehen an die Gruppe weiter unten. Um die ID zu finden, starte den Bot ohne sie und füge ihn der Gruppe hinzu; das Log zeigt sie."],
    studyGroup: ["The bot tells a Telegram group how the study is going", "Der Bot berichtet einer Telegram-Gruppe, wie die Studie läuft"],
    studyGroupHelp: ["For the study team only, not for participants. The command /status shows the current state there.",
      "Nur für das Studienteam, nicht für Teilnehmende. Der Befehl /status zeigt dort den aktuellen Stand."],
    studyGroupIdHelp: ["Empty: the group for technical problems. To find the ID, start the bot without it and add the bot to the group; the log shows it.",
      "Leer: die Gruppe für technische Probleme. Um die ID zu finden, starte den Bot ohne sie und füge ihn der Gruppe hinzu; das Log zeigt sie."],
    statusMinutes: ["Minutes between two summaries", "Minuten zwischen zwei Zusammenfassungen"],
    statusMinutesHelp: ["At least this long. If nothing happened, there is no summary.", "Mindestens so lange. Wenn nichts passiert ist, kommt keine Zusammenfassung."],
    groupSubscriptions: ["Summary: subscribed and unsubscribed participants", "Zusammenfassung: angemeldete und abgemeldete Teilnehmende"],
    groupSurveys: ["Summary: sent surveys and reminders", "Zusammenfassung: verschickte Umfragen und Erinnerungen"],
    groupChanges: ["Summary: what participants changed themselves, e.g. wake-up times", "Zusammenfassung: was Teilnehmende selbst geändert haben, z. B. Aufwachzeiten"],
    groupErrors: ["At once: links that did not arrive and other errors", "Sofort: nicht zugestellte Links und andere Fehler"],
    groupStartAndStop: ["At once: the bot was started or stopped", "Sofort: Der Bot wurde gestartet oder beendet"],
    groupExport: ["The group can request the study data", "Die Gruppe kann die Studiendaten anfordern"],
    groupExportHelp: ["With the command /export. The bot then sends a ZIP file to the group. It has no Telegram IDs, but all survey links and problem reports, so check your data protection concept first.",
      "Mit dem Befehl /export. Der Bot schickt dann eine ZIP-Datei in die Gruppe. Sie enthält keine Telegram-IDs, aber alle Umfrage-Links und Problemmeldungen. Prüfe deshalb vorher dein Datenschutzkonzept."],
    groupUnsubscribe: ["The group can unsubscribe single participants", "Die Gruppe kann einzelne Teilnehmende abmelden"],
    groupUnsubscribeHelp: ["With the command /unsubscribe and the participant number. Everybody in the group can do this.",
      "Mit dem Befehl /unsubscribe und der Teilnehmernummer. Das können alle in der Gruppe."],
    screenshots: ["Allow screenshots", "Screenshots erlauben"], screenshotsHelp: ["They can show personal data.", "Sie können persönliche Daten zeigen."],
    excludedDates: ["Days without surveys", "Tage ohne Umfragen"],
    excludedDatesHelp: ["For example public holidays. On these dates, there are no daily surveys; the study does not get longer. Start and end surveys are sent anyway.",
      "Zum Beispiel Feiertage. An diesen Tagen gibt es keine täglichen Umfragen; die Studie wird dadurch nicht länger. Start- und Endumfragen werden trotzdem gesendet."],
    excludedDatesList: ["Excluded dates", "Ausgeschlossene Tage"],
    excludedMessage: ["Message to the participants", "Nachricht an die Teilnehmenden"],
    excludedMessageHelp: ["Empty: they are not told. Only participants who would get a survey on this day get the message.",
      "Leer: Sie erfahren es nicht. Nur Teilnehmende, die an dem Tag eine Umfrage bekommen hätten, bekommen die Nachricht."],
    excludedMessageExample: ["Tomorrow is a public holiday, so you will not get any surveys.", "Morgen ist Feiertag, deshalb bekommst du keine Umfragen."],
    messageDaysBefore: ["Days before", "Tage vorher"],
    messageDaysBeforeHelp: ["0: on the day itself", "0: am Tag selbst"],
    messageTime: ["Time of the message", "Uhrzeit der Nachricht"],
    messageTimeHelp: ["Empty: 18:00, or 08:00 on the day itself", "Leer: 18:00, oder 08:00 am Tag selbst"],
    changes: ["Changes during the study", "Änderungen während der Studie"],
    changeWakeup: ["Participants can change their wake-up time", "Teilnehmende können ihre Aufwachzeit ändern"],
    changeWakeupHelp: ["With the command /wakeup. The links that depend on it then come earlier or later.", "Mit dem Befehl /wakeup. Die Links, die davon abhängen, kommen dann früher oder später."],
    changeWorkingDays: ["Participants can change their working days", "Teilnehmende können ihre Arbeitstage ändern"],
    changeWorkingDaysHelp: ["With the command /workingdays, from the next day on.", "Mit dem Befehl /workingdays, ab dem nächsten Tag."],
    changeWorkStart: ["Participants can change their start of work", "Teilnehmende können ihren Arbeitsbeginn ändern"],
    changeWorkStartHelp: ["With the command /workstart. The links that depend on it then come earlier or later.", "Mit dem Befehl /workstart. Die Links, die davon abhängen, kommen dann früher oder später."],
    changeZone: ["Participants can change their time zone", "Teilnehmende können ihre Zeitzone ändern"],
    changeZoneHelp: ["With the command /timezone, e.g. on a journey. The links then come at the usual times on the new clock.", "Mit dem Befehl /timezone, z. B. auf einer Reise. Die Links kommen dann zu den gewohnten Zeiten auf der neuen Uhr."],
    links: ["Links in the chat", "Links im Chat"],
    deleteOld: ["Delete all older survey links before a new one is sent", "Alle älteren Umfrage-Links löschen, bevor ein neuer gesendet wird"],
    deleteSetup: ["Delete the questions and answers of the subscription afterwards", "Die Fragen und Antworten der Anmeldung danach löschen"],
    maxDelay: ["How many minutes late a link may still be sent", "Wie viele Minuten zu spät ein Link noch gesendet werden darf"],
    maxDelayHelp: ["For example after an internet outage.", "Zum Beispiel nach einem Internetausfall."],
    export: ["Files for the data analysis", "Dateien für die Datenauswertung"],
    dailyTime: ["Write them every day at", "Jeden Tag schreiben um"], dailyTimeHelp: ["Empty: only when you ask for them (--export)", "Leer: nur wenn du sie anforderst (--export)"],
    separator: ["Separator of the columns", "Trennzeichen der Spalten"], semicolon: ["Semicolon (opens in Excel)", "Semikolon (öffnet sich in Excel)"], comma: ["Comma", "Komma"], tab: ["Tab", "Tabulator"],
    excel: ["Also write an Excel file with all tables", "Zusätzlich eine Excel-Datei mit allen Tabellen schreiben"],
    excelHelp: ["One sheet per table. Participant numbers keep their zeros at the beginning.", "Ein Blatt pro Tabelle. Teilnehmernummern behalten ihre Nullen am Anfang."],
    adminIds: ["Telegram IDs that may use /export", "Telegram-IDs, die /export verwenden dürfen"], idsHelp: ["Separated by commas. Empty: nobody", "Durch Kommas getrennt. Leer: niemand"],
    help: ["Answer to /help", "Auf /help antworten"],
    seed: ["Seed for the random draws (only for tests!)", "Startwert der Zufallsziehungen (nur für Tests!)"], seedHelp: ["Leave this empty in a real study.", "Lass das in einer echten Studie leer."],

    check: ["Check", "Prüfung"], allGood: ["The bot can use this config.", "Der Bot kann diese Config verwenden."],
    notReady: ["The bot will not start with these errors:", "Mit diesen Fehlern startet der Bot nicht:"],
    warnings: ["Hints. The bot starts anyway:", "Hinweise. Der Bot startet trotzdem:"], goThere: ["Go there", "Hingehen"],
    moreWarnings: ["The bot checks the file again when it starts and can show more hints.", "Der Bot prüft die Datei beim Start noch einmal und kann weitere Hinweise zeigen."],
    example: ["What a participant gets", "Was eine Person bekommt"], exampleAfter: ["You see the example as soon as the errors are corrected.", "Du siehst das Beispiel, sobald die Fehler korrigiert sind."],
    subscribed: ["Subscribed at", "Angemeldet am"], wakeup: ["Wakes up at", "Wacht auf um"], workStart: ["Starts work at", "Beginnt die Arbeit um"], worksOn: ["Works on", "Arbeitet am"],
    day: ["Day", "Tag"], time: ["Time", "Uhrzeit"], survey: ["Survey", "Umfrage"], linkColumn: ["Link", "Link"], conditionColumn: ["Condition", "Bedingung"],
    reminderOf: ["Reminder of %name%", "Erinnerung an %name%"], drawn: ["random draw", "Zufallsziehung"],
    showAll: ["Show all %n%", "Alle %n% zeigen"], nothing: ["Nothing is sent.", "Es wird nichts gesendet."],
    exampleLinks: ["Example links", "Beispiel-Links"], exampleLinksHelp: ["Participant number, prompt ID and w = 1 are examples. CODE1 stands for a code that the bot invents.",
      "Teilnehmernummer, Prompt-ID und w = 1 sind Beispiele. CODE1 steht für einen Code, den der Bot erfindet."],
    file: ["The file", "Die Datei"],
    fileHelp: ["Save it as config.yml in the folder 'config' of the bot and replace the old file. The preview does not show the token.",
      "Speichere sie als config.yml im Ordner 'config' des Bots und ersetze die alte Datei. Die Vorschau zeigt den Token nicht."],
    copy: ["Copy the text", "Text kopieren"], copied: ["Copied", "Kopiert"], hidden: ["(your token)", "(dein Token)"],
  };
  const TEXT_LABELS = {
    welcome: ["Greeting after /start", "Begrüßung nach /start"], subscribe_early: ["Subscription too early", "Anmeldung zu früh"],
    subscribe_late: ["Subscription too late", "Anmeldung zu spät"], subscribe_already: ["Already subscribed", "Schon angemeldet"],
    subscribe_max_participants: ["Study is full", "Studie ist voll"], subscribe_wakeup_time: ["Question: wake-up time", "Frage: Aufwachzeit"],
    wakeup_time_example: ["Example below this question", "Beispiel unter dieser Frage"],
    subscribe_working_days: ["Question: working days", "Frage: Arbeitstage"], working_days_done: ["Button: done", "Knopf: fertig"],
    working_days_missing: ["No working day chosen", "Kein Arbeitstag gewählt"], weekday_names: ["Buttons for the 7 weekdays", "Knöpfe für die 7 Wochentage"],
    subscribe_work_start: ["Question: start of work", "Frage: Arbeitsbeginn"],
    work_start_example: ["Example below this question", "Beispiel unter dieser Frage"],
    subscribe_timezone_confirm: ["Question: same time as the bot?", "Frage: Gleiche Zeit wie der Bot?"],
    timezone_yes: ["Button: same time", "Knopf: gleiche Zeit"], timezone_no: ["Button: other time", "Knopf: andere Zeit"],
    subscribe_timezone: ["Question: local time", "Frage: Ortszeit"],
    wakeup_time_changed: ["After a change of the wake-up time", "Nach dem Ändern der Aufwachzeit"],
    working_days_changed: ["After a change of the working days", "Nach dem Ändern der Arbeitstage"],
    work_start_changed: ["After a change of the start of work", "Nach dem Ändern des Arbeitsbeginns"],
    time_zone_changed: ["After a change of the time zone", "Nach dem Ändern der Zeitzone"],
    change_cancel: ["Button: cancel a change", "Knopf: Änderung abbrechen"], unsubscribe: ["After /unsubscribe", "Nach /unsubscribe"],
    unsubscribed_by_team: ["Unsubscribed by the study team", "Vom Studienteam abgemeldet"],
    survey_reply: ["Answer to /survey", "Antwort auf /survey"], survey_not_subscribed: ["/survey without a subscription", "/survey ohne Anmeldung"],
    unknown_message: ["Answer to other messages", "Antwort auf andere Nachrichten"], reminderYes: ["Reminder: yes", "Erinnerung: ja"], reminderNo: ["Reminder: no", "Erinnerung: nein"],
    problem_button: ["Button: report a problem", "Knopf: Problem melden"], problem_ask: ["Question: what is wrong", "Frage: Was funktioniert nicht"],
    problem_ask_screenshot: ["Hint about screenshots", "Hinweis zu Screenshots"], problem_cancel: ["Button: cancel", "Knopf: abbrechen"],
    problem_text_only: ["Only text is possible", "Nur Text ist möglich"], problem_thanks: ["Report received", "Meldung angekommen"],
    problem_limit: ["Too many reports", "Zu viele Meldungen"], problem_answer: ["In front of an answer of the study team", "Vor einer Antwort des Studienteams"],
  };

  const wizard = ConfigWizard.create(WIZARD_DATA, jsyaml);
  const $ = (id) => document.getElementById(id);
  let german = (navigator.language || "en").toLowerCase().startsWith("de");
  let config;                 // the settings, see core.js
  let notices = [];           // about the opened file
  let step = 0;
  let changed = false;
  let problems = [];
  let person;                 // the example participant
  let showAllDates = false;
  const opened = new Set();   // <details> that the person opened

  const language = () => (german ? "de" : "en");
  const fill = (text, values = {}) => text.replace(/%(\w+)%/g, (_, name) => String(values[name]));
  const t = (key, values) => fill(TEXT[key][german ? 1 : 0], values);

  // -- small helpers -------------------------------------------------------------------------------

  function h(tag, properties = {}, ...children) {
    const element = document.createElement(tag);
    for (const [key, value] of Object.entries(properties)) {
      if (value === undefined || value === false) continue;
      if (key.startsWith("on")) element.addEventListener(key.slice(2), value);
      else if (key in element && key !== "list") element[key] = value;
      else element.setAttribute(key, value === true ? "" : value);
    }
    element.append(...children.flat(Infinity).filter((child) => child !== null && child !== undefined && child !== false));
    return element;
  }

  const get = (path) => path.reduce((value, key) => value?.[key], config);

  /** Change a setting; undefined removes it, and blocks that become empty. */
  function set(path, value) {
    const [last, block] = [path.at(-1), path.slice(0, -1)];
    let target = config;
    for (const key of block) {
      if (target[key] === null || typeof target[key] !== "object") target[key] = {};   // e.g. problemReports: true
      target = target[key];
    }
    if (value === undefined) {
      delete target[last];
      const keep = block.length === 0 || block[0] === "surveys" && block.length < 4 || block[0] === "conditions";
      if (!keep && !Array.isArray(target) && !Object.keys(target).length) set(block, undefined);
    } else target[last] = value;
    changed = true;
  }

  /** After a change in a field: check again, but leave the fields alone so the cursor stays. */
  function edit(path, value, redraw = false) {
    set(path, value);
    if (redraw) draw();
    else refresh();
  }

  // -- fields ------------------------------------------------------------------------------------------

  let counter = 0;

  function field(path, label, help, input, extra) {
    counter += 1;
    input.id = `field-${counter}`;
    if (help) input.setAttribute("aria-describedby", `help-${counter}`);
    // the help is below the input, so inputs next to each other are on the same height
    return h("div", { class: "field", "data-path": JSON.stringify(path) },
      h("label", { htmlFor: input.id }, label), input, h("div", { class: "messages" }),
      help && h("p", { class: "help", id: `help-${counter}` }, help), extra);
  }

  function text(path, label, { help, placeholder, long, short, type = "text", read = (value) => value || undefined, show = (value) => value, extra, after } = {}) {
    const value = get(path);
    const input = h(long ? "textarea" : "input", {
      value: value === undefined ? "" : String(show(value)), placeholder: placeholder ?? "", class: short ? "short" : "",
      spellcheck: Boolean(long), autocomplete: "off", ...(long ? {} : { type }),
      oninput: () => { edit(path, read(input.value)); after?.(input.value); },
    });
    return field(path, label, help, input, extra?.(input));
  }

  const readNumber = (value) => (value.trim() === "" ? undefined : /^-?\d+([.]\d+)?$/.test(value.trim()) ? Number(value) : value);
  const number = (path, label, options = {}) => text(path, label, { short: true, read: readNumber, ...options });
  const splitList = (value) => value.split(/[,;]/).map((item) => item.trim()).filter(Boolean);
  const textList = (path, label, options) => text(path, label, {
    read: (value) => splitList(value), show: (value) => wizard.asList(value).join(", "), ...options });
  const numberList = (path, label, options) => textList(path, label, { read: (value) => splitList(value).map(readNumber), ...options });

  function moment(path, label) {
    return text(path, label, {
      type: "datetime-local", short: true,
      read: (value) => value.replace("T", " ").slice(0, 16) || undefined,
      show: (value) => (wizard.accepts("subscription_deadline", value) ? value.replace(" ", "T") : ""),
    });
  }

  /** A checkbox. change(checked) does more than setting true or removing the setting. */
  function check(path, label, { help, checked = get(path) === true, change } = {}) {
    return h("div", { "data-path": JSON.stringify(path) },
      h("label", { class: "check" },
        h("input", { type: "checkbox", checked, onchange: (event) => {
          if (change) { change(event.target.checked); changed = true; draw(); } else edit(path, event.target.checked || undefined, true);
        } }),
        h("span", {}, label, help && h("span", { class: "help", style: "display:block" }, help))),
      h("div", { class: "messages" }));
  }

  function choice(path, label, options, value, change, help) {
    const input = h("select", { onchange: () => { change(input.value); changed = true; draw(); } },
      options.map(([key, name]) => h("option", { value: key, selected: key === String(value) }, name)));
    return field(path, label, help, input);
  }

  function weekdayBoxes(selected, change) {
    return h("div", { class: "days" }, t("dayNames").split(",").map((name, day) => h("label", { class: "check" },
      h("input", { type: "checkbox", checked: selected.includes(day), onchange: (event) =>
        change(event.target.checked ? [...selected, day].sort() : selected.filter((other) => other !== day)) }), name)));
  }

  function foldable(key, title, open, ...content) {
    return h("details", { open: open || opened.has(key), ontoggle: (event) => (event.target.open ? opened.add(key) : opened.delete(key)) },
      h("summary", {}, title), ...content);
  }

  // -- steps ------------------------------------------------------------------------------------------------

  const conditionNumbers = () => Array.from({ length: wizard.conditionCount(config) }, (_, index) => index + wizard.firstCondition(config));
  const usesDraws = () => config.surveys.daily.some((survey) => survey.randomisation);

  function studyStep() {
    const token = text(["api_token"], t("token"), {
      help: t("tokenHelp"), type: "password", placeholder: "123456789:AAH4x...", read: (value) => value.trim() || undefined,
      show: (value) => (value === WIZARD_DATA.placeholderToken ? "" : value),
      extra: (input) => h("label", { class: "check" }, h("input", { type: "checkbox", onchange: (event) => { input.type = event.target.checked ? "text" : "password"; } }), t("show")),
    });
    return [
      choice(["language"], t("language"), [["en", t("english")], ["de", t("german")]], config.language ?? "en",
        (value) => set(["language"], value === "en" ? undefined : value), t("languageHelp")),
      token,
      h("h3", {}, t("period")),
      h("div", { class: "row" }, moment(["subscription_start_date"], t("from")), moment(["subscription_deadline"], t("until"))),
      number(["maxParticipants"], t("maxParticipants"), { placeholder: t("noLimit") }),
      check(["useTimeZoneCalculation"], t("timeZones"), { help: t("timeZonesHelp") }),
    ];
  }

  function surveysStep() {
    const sections = ["start", "daily", "end"];
    if (config.surveys.alternative?.length || config.surveys.daily.some((survey) => survey.randomisation?.mode === "choose")) sections.push("alternative");
    return sections.map((section) => h("section", { "data-path": JSON.stringify(["surveys", section]) },
      h("h3", {}, t(section)), h("p", { class: "help" }, t(`${section}Help`)), h("div", { class: "messages" }),
      (config.surveys[section] ?? []).map((_, index) => surveyCard(section, index)),
      h("button", { type: "button", onclick: () => addSurvey(section) }, t("addSurvey")))).concat(excludedDatesPart());
  }

  function excludedDatesPart() {
    const at = (name) => ["excludedDates", name];
    return h("section", { "data-path": JSON.stringify(["excludedDates"]) },
      h("h3", {}, t("excludedDates")), h("p", { class: "help" }, t("excludedDatesHelp")), h("div", { class: "messages" }),
      textList(at("dates"), t("excludedDatesList"), { help: t("datesHelp") }),
      text(at("message"), t("excludedMessage"), { long: true, help: t("excludedMessageHelp"), placeholder: t("excludedMessageExample") }),
      h("div", { class: "row" },
        number(at("messageDaysBefore"), t("messageDaysBefore"), { help: t("messageDaysBeforeHelp"), placeholder: "1" }),
        text(at("messageTime"), t("messageTime"), { help: t("messageTimeHelp"), type: "time", short: true, show: (value) => String(value).padStart(5, "0") })));
  }

  /** s01, s02, ...: a name in a link must not tell participants what a survey is about, e.g. "control" */
  function freeName() {
    const names = wizard.allSurveys(config).map(({ survey }) => survey.name);
    let number = 1;
    const name = () => `s${String(number).padStart(2, "0")}`;
    while (names.includes(name())) number += 1;
    return name();
  }

  function newSurvey(section) {
    const survey = { name: freeName(), message: "" };
    if (!config.urlTemplate) survey.url = "";
    if (section === "daily") survey.schedule = { surveyDays: "1-7", times: ["10:00"] };
    if (section === "end") survey.schedule = { surveyDays: "8", times: ["18:00"] };
    return survey;
  }

  function addSurvey(section) {
    (config.surveys[section] ??= []).push(newSurvey(section));
    changed = true;
    draw();
  }

  function rename(oldName, name) {
    for (const survey of config.surveys.daily) if (oldName && survey.randomisation?.alternative === oldName) survey.randomisation.alternative = name;
  }

  function surveyCard(section, index) {
    const path = ["surveys", section, index];
    const survey = get(path);
    const title = h("h4", {}, survey.name || "?");
    let name = survey.name;
    return h("article", { class: "card", "data-path": JSON.stringify(path) }, title, h("div", { class: "messages" }),
      text([...path, "name"], t("name"), { help: t("nameHelp"), short: true, read: (value) => value, after: (value) => {
        if (section === "alternative") rename(name, value);
        name = value;
        title.textContent = value || "?";
      } }),
      text([...path, "message"], t("message"), { long: true, read: (value) => value }),
      urlFields(path, survey),
      section === "daily" || section === "end" ? scheduleFields([...path, "schedule"], survey.schedule ?? {}) : null,
      section !== "alternative" && foldable(path.join("."), t("options"),
        Boolean(survey.reminder || survey.linkDeletion || survey.surveyCommand || survey.randomisation), optionFields(section, path, survey)),
      h("div", { class: "actions" },
        h("button", { type: "button", onclick: () => {
          const copy = structuredClone(survey);
          copy.name = freeName();
          delete copy.surveyCommand;
          config.surveys[section].splice(index + 1, 0, copy);
          changed = true;
          draw();
        } }, t("duplicate")),
        h("button", { type: "button", onclick: () => {
          if (!confirm(t("reallyRemove", { name: survey.name ?? "" }))) return;
          config.surveys[section].splice(index, 1);
          changed = true;
          draw();
        } }, t("remove"))));
  }

  /** Buttons that insert the placeholders. withDraws: also those for the random draw */
  const chips = (withDraws) => function buttons(input) {
    return h("div", { class: "chips" }, t("insert"), WIZARD_DATA.placeholders.filter((placeholder) =>
      (placeholder !== "{condition}" || wizard.conditionCount(config) > 1)
      && (withDraws || !["{within}", "{probability}"].includes(placeholder))).map((placeholder) =>
      h("button", { type: "button", title: WIZARD_DATA.placeholderMeaning[language()][placeholder], onclick: () => {
        const [start, end] = [input.selectionStart ?? input.value.length, input.selectionEnd ?? input.value.length];
        input.setRangeText(placeholder, start, end, "end");
        input.dispatchEvent(new Event("input"));
        input.focus();
      } }, placeholder)));
  };

  function urlFields(path, survey) {
    const where = [...path, "url"];
    const count = wizard.conditionCount(config);
    const several = Array.isArray(survey.url);
    const options = { read: (value) => value, type: "url", placeholder: "https://...", extra: chips(survey.randomisation || path[1] === "alternative") };
    const parts = [check([...where, "none"], t("noUrl"), { help: t("noUrlHelp"), checked: survey.url === false,
      change: (none) => set(where, none ? false : config.urlTemplate === undefined ? "" : undefined) })];
    if (survey.url === false) return parts;
    if (config.urlTemplate !== undefined) {
      parts.push(check(where, t("ownUrl"), { checked: survey.url !== undefined, change: (own) => { set(where, own ? config.urlTemplate : undefined); } }));
      if (survey.url === undefined) return parts;
    }
    if (count > 1) {
      parts.push(check([...where, "several"], t("urlPerCondition"), { checked: several, change: (split) => {
        set(where, split ? Array(count).fill(survey.url ?? "") : survey.url[0] ?? "");
      } }));
    }
    if (several) {
      const first = wizard.firstCondition(config);
      const length = Math.max(count, survey.url.length);
      while (config.conditions && survey.url.length < length) survey.url.push("");
      parts.push(...survey.url.map((_, index) =>
        text([...where, index], t("urlCondition", { n: index + first }), options)));
    } else parts.push(text(where, t("url"), options));
    return parts;
  }

  function scheduleFields(path, schedule) {
    const at = (key) => [...path, key];
    const swap = (keys, key, value) => { keys.forEach((other) => set(at(other), undefined)); set(at(key), value); };
    const dayKeys = ["surveyDays", "dates"];
    const timeKeys = ["times", "delayMinutesAfterWakeup", "delayMinutesAfterWorkStart"];
    const days = dayKeys.find((key) => key in schedule) ?? "surveyDays";
    const times = timeKeys.find((key) => key in schedule) ?? "times";
    const filter = schedule.weekdays === undefined ? "none" : schedule.weekdays === "workingDays" ? "work" : "days";
    const selected = filter === "days" ? wizard.parseWeekdays(schedule.weekdays) ?? [] : [];
    return h("div", { "data-path": JSON.stringify(path) }, h("div", { class: "messages" }),
      h("div", { class: "row" },
        choice(at("days"), t("when"), [["surveyDays", t("daysAfter")], ["dates", t("fixedDates")]], days,
          (key) => swap(dayKeys, key, key === "dates" ? [] : "1-7")),
        days === "dates" ? textList(at("dates"), t("fixedDates"), { help: t("datesHelp") })
          : text(at("surveyDays"), t("daysAfter"), { help: t("daysHelp"), show: (value) => wizard.asList(value).join(", ") })),
      h("div", { class: "row" },
        choice(at("clock"), t("clock"), [["times", t("fixedTimes")], ["delayMinutesAfterWakeup", t("afterWakeup")], ["delayMinutesAfterWorkStart", t("afterWork")]],
          times, (key) => swap(timeKeys, key, key === "times" ? ["10:00"] : [30]), times !== "times" && t("botAsks")),
        times === "times" ? textList(at("times"), t("times"), { help: t("timesHelp") })
          : numberList(at(times), t(times), { help: t("delaysHelp") })),
      choice(at("weekdays"), t("weekdays"), [["none", t("everyDay")], ["days", t("chosenDays")], ["work", t("workingDays")]], filter, (key) => {
        set(at("weekdays"), key === "none" ? undefined : key === "work" ? "workingDays" : WIZARD_DATA.weekdays.slice(0, 5));
        if (key === "none") set(at("countOnlyMatchingDays"), undefined);
      }, filter === "work" && t("botAsks")),
      filter === "days" && weekdayBoxes(selected, (list) => { set(at("weekdays"), list.map((day) => WIZARD_DATA.weekdays[day])); draw(); }),
      filter !== "none" && days === "surveyDays" && check(at("countOnlyMatchingDays"), t("countMatching"), { help: t("countMatchingHelp") }),
      number(at("randomTimeShiftMinutes"), t("shift"), { help: t("shiftHelp") }));
  }

  function optionFields(section, path, survey) {
    const at = (...keys) => [...path, ...keys];
    const unit = survey.reminder && "delayMinutes" in survey.reminder ? "delayMinutes" : "delayHours";
    const parts = [
      check(at("reminder"), t("reminder"), { help: t("reminderHelp"), checked: Boolean(survey.reminder),
        change: (on) => set(at("reminder"), on ? { delayHours: 3 } : undefined) }),
      survey.reminder && h("div", { class: "nested" },
        h("div", { class: "row" },
          number(at("reminder", unit), t("reminderDelay")),
          choice(at("reminder", "unit"), t("reminderUnit"), [["delayHours", t("hours")], ["delayMinutes", t("minutes")]], unit, (key) => {
            ["delayHours", "delayMinutes"].forEach((other) => set(at("reminder", other), undefined));
            set(at("reminder", key), key === "delayHours" ? 3 : 30);
          })),
        text(at("reminder", "message"), t("reminderMessage"), { long: true, placeholder: WIZARD_DATA.reminders[config.language ?? "en"] })),
      section === "start" ? check(at("linkDeletion", "deleteAtSubscriptionDeadline"), t("deleteDeadline"))
        : check(at("linkDeletion", "deleteAtNewLink"), t("deleteNew")),
      number(at("linkDeletion", "deleteDelayMinutes"), t("deleteDelay"), { placeholder: t("never") }),
    ];
    if (section !== "daily") return parts;
    const draws = survey.randomisation;
    parts.push(
      check(at("surveyCommand"), t("command")),
      check(at("randomisation"), t("draw"), { help: t("drawHelp"), checked: Boolean(draws),
        change: (on) => set(at("randomisation"), on ? { probability: 0.5 } : undefined) }));
    if (draws) parts.push(h("div", { class: "nested" }, drawFields(at("randomisation"), draws)));
    return parts;
  }

  function drawFields(path, draws) {
    const at = (key) => [...path, key];
    const several = Array.isArray(draws.probability);
    const numbers = conditionNumbers();
    if (several) while (draws.probability.length < numbers.length) draws.probability.push(0.5);
    const names = (config.surveys.alternative ?? []).map((survey) => survey.name);
    const options = { help: t("probabilityHelp"), read: (value) => readNumber(value.replace(",", ".")) };
    return [
      choice(at("mode"), t("mode"), [["", t("pleaseChoose")], ["choose", t("choose")], ["send_or_skip", t("sendOrSkip")], ["parameter_only", t("parameterOnly")]],
        draws.mode ?? "", (mode) => {
          set(at("mode"), mode || undefined);
          set(at("alternative"), undefined);
          if (mode === "choose") {
            if (!config.surveys.alternative?.length) (config.surveys.alternative ??= []).push(newSurvey("alternative"));
            set(at("alternative"), config.surveys.alternative[0].name);
          }
        }, t("modeHelp")),
      draws.mode === "choose" && choice(at("alternative"), t("alternativeSurvey"), [["", t("pleaseChoose")], ...names.map((name) => [name, name])],
        draws.alternative ?? "", (name) => set(at("alternative"), name || undefined)),
      numbers.length > 1 && check([...at("probability"), "several"], t("perCondition"), { checked: several,
        change: (split) => set(at("probability"), split ? Array(numbers.length).fill(draws.probability ?? 0.5) : draws.probability[0]) }),
      several ? draws.probability.map((_, index) => number([...at("probability"), index],
        t("probabilityCondition", { n: index + wizard.firstCondition(config) }), { ...options, read: (value) => options.read(value) ?? "" }))
        : number(at("probability"), t("probability"), options),
    ];
  }

  function codeFields(path, numbers, label) {
    return h("div", { class: "nested row" }, numbers.map((value, index) =>
      text([...path, index], t("code", { n: label(value) }), { read: (code) => code.trim(), placeholder: t("generated") })));
  }

  function groupsStep() {
    const { conditions } = config;
    const count = Number.isInteger(conditions?.count) && conditions.count > 1 ? conditions.count : 2;
    const blocks = [1, 2, 3, 4].map((factor) => factor * count);
    if (conditions?.blockSize && !blocks.includes(conditions.blockSize)) blocks.push(conditions.blockSize);
    const consecutive = config.participantNumberStart !== undefined;
    return [
      check(["conditions"], t("conditions"), { help: t("conditionsHelp"), checked: Boolean(conditions),
        change: (on) => set(["conditions"], on ? { count: 2, blockSize: 4 } : undefined) }),
      conditions && h("div", { class: "nested" },
        text(["conditions", "count"], t("count"), { short: true, read: readNumber, after: (value) => {
          const size = Number(value);
          if (!Number.isInteger(size) || size < 2 || size > 50) return;
          if (conditions.blockSize) conditions.blockSize = 2 * size;
          if (conditions.codes) conditions.codes = Array.from({ length: size }, (_, index) => conditions.codes[index] ?? "");
          for (const { survey } of wizard.allSurveys(config)) {
            if (Array.isArray(survey.url)) survey.url = Array.from({ length: size }, (_, index) => survey.url[index] ?? "");
            const draws = survey.randomisation;
            if (Array.isArray(draws?.probability)) draws.probability = Array.from({ length: size }, (_, index) => draws.probability[index] ?? 0.5);
          }
          draw(true);
        } }),
        choice(["conditions", "blockSize"], t("assignment"), [["", t("simple")], ...blocks.map((size) => [String(size), t("blocks", { n: size })])],
          conditions.blockSize ?? "", (size) => set(["conditions", "blockSize"], size ? Number(size) : undefined)),
        check(["conditions", "codes"], t("codes"), { help: t("codesHelp"), checked: Boolean(conditions.codes),
          change: (on) => set(["conditions", "codes"], on ? Array(count).fill("") : undefined) }),
        conditions.codes && codeFields(["conditions", "codes"], conditions.codes.map((_, index) => index + 1), (value) => value)),
      (usesDraws() || config.withinCodes) && check(["withinCodes"], t("withinCodes"), { help: t("withinCodesHelp"), checked: Boolean(config.withinCodes),
        change: (on) => set(["withinCodes"], on ? ["", ""] : undefined) }),
      config.withinCodes && codeFields(["withinCodes"], [0, 1], (value) => `w = ${value}`),
      h("h3", {}, t("numbers")), h("p", { class: "help" }, t("numbersHelp")),
      choice(["numbers"], t("numbering"), [["random", t("randomNumbers")], ["next", t("consecutive")]], consecutive ? "next" : "random", (value) => {
        set(["participantNumberStart"], value === "next" ? 1 : undefined);
        set(["participantNumberDigits"], undefined);
      }),
      h("div", { class: "row three" },
        consecutive && number(["participantNumberStart"], t("firstNumber"), { read: (value) => readNumber(value) ?? "" }),
        number(["participantNumberDigits"], t("digits"), { placeholder: String(consecutive ? "-" : WIZARD_DATA.defaults.participantNumberDigits) }),
        text(["participantNumberPrefix"], t("prefix"), { short: true })),
      h("h3", {}, t("template")),
      text(["urlTemplate"], t("linkColumn"), { help: t("templateHelp"), type: "url", placeholder: "https://...", extra: chips(usesDraws()) }),
    ];
  }

  function textsStep() {
    const defaults = WIZARD_DATA.texts[config.language ?? "en"];
    const help = WIZARD_DATA.help[config.language ?? "en"];
    return [
      h("p", { class: "help" }, t("textsHelp")),
      Object.keys(WIZARD_DATA.texts.en).map((name) =>
        text(["texts", name], TEXT_LABELS[name]?.[german ? 1 : 0] ?? name, { long: true, placeholder: defaults[name] })),
      text(["help", "help_text"], t("helpText"), { long: true, placeholder: help.help_text }),
      text(["help", "surveyCommandHelp"], t("surveyCommandHelp"), { long: true, placeholder: help.surveyCommandHelp }),
    ];
  }

  function studyGroupPart() {
    const group = config.studyGroup;
    // the block stays, also if every setting in it has its default value
    const change = (name, value) => { set(["studyGroup", name], value); config.studyGroup ??= true; };
    const kind = (name, label) => check(["studyGroup", name], t(label), {
      checked: group[name] !== false, change: (on) => change(name, on ? undefined : false) });
    const field = (name, label, options) => number(["studyGroup", name], t(label), { ...options, after: () => {
      config.studyGroup ??= true;
      refresh();
    } });
    return [
      check(["studyGroup"], t("studyGroup"), { help: t("studyGroupHelp"), checked: group !== undefined, change: (on) => set(["studyGroup"], on || undefined) }),
      group !== undefined && h("div", { class: "nested" },
        field("groupId", "groupId", { help: t("studyGroupIdHelp"), placeholder: "-1001234567890" }),
        field("statusMinutes", "statusMinutes", { help: t("statusMinutesHelp"), placeholder: String(WIZARD_DATA.studyGroup.statusMinutes) }),
        kind("subscriptions", "groupSubscriptions"), kind("surveys", "groupSurveys"), kind("changes", "groupChanges"),
        kind("errors", "groupErrors"), kind("startAndStop", "groupStartAndStop"),
        check(["studyGroup", "unsubscribeParticipants"], t("groupUnsubscribe"), { help: t("groupUnsubscribeHelp"),
          checked: group.unsubscribeParticipants === true, change: (on) => change("unsubscribeParticipants", on || undefined) }),
        check(["studyGroup", "dataExport"], t("groupExport"), { help: t("groupExportHelp"),
          checked: group.dataExport === true, change: (on) => change("dataExport", on || undefined) })),
    ];
  }

  function moreStep() {
    const reports = config.problemReports;
    const separators = [[";", t("semicolon")], [",", t("comma")], ["\t", t("tab")]];
    return [
      check(["problemReports"], t("problemReports"), { help: t("problemReportsHelp"), checked: reports !== undefined, change: (on) => set(["problemReports"], on || undefined) }),
      reports !== undefined && h("div", { class: "nested" },
        text(["problemReports", "groupId"], t("groupId"), { help: t("groupIdHelp"), short: true, placeholder: "-1001234567890",
          read: readNumber, after: () => {
            config.problemReports ??= true;
            if (typeof config.problemReports !== typeof reports) draw(true);
          } }),
        typeof reports === "object" && check(["problemReports", "allowScreenshots"], t("screenshots"), { help: t("screenshotsHelp") })),
      studyGroupPart(),
      h("h3", {}, t("changes")),
      check(["participantChanges", "wakeupTime"], t("changeWakeup"), { help: t("changeWakeupHelp") }),
      check(["participantChanges", "workingDays"], t("changeWorkingDays"), { help: t("changeWorkingDaysHelp") }),
      check(["participantChanges", "workStart"], t("changeWorkStart"), { help: t("changeWorkStartHelp") }),
      check(["participantChanges", "timeZone"], t("changeZone"), { help: t("changeZoneHelp") }),
      h("h3", {}, t("links")),
      check(["deleteOldLinksBeforeNewLink"], t("deleteOld")),
      check(["deleteSubscriptionSetupMessages"], t("deleteSetup")),
      number(["maxSendDelayMinutes"], t("maxDelay"), { help: t("maxDelayHelp"), placeholder: String(WIZARD_DATA.defaults.maxSendDelayMinutes) }),
      h("h3", {}, t("export")),
      text(["analysisExport", "dailyTime"], t("dailyTime"), { help: t("dailyTimeHelp"), type: "time", short: true, show: (value) => String(value).padStart(5, "0") }),
      choice(["analysisExport", "separator"], t("separator"), separators, config.analysisExport?.separator ?? ";",
        (value) => set(["analysisExport", "separator"], value === ";" ? undefined : value)),
      check(["analysisExport", "excel"], t("excel"), { help: t("excelHelp") }),
      numberList(["analysisExport", "adminIds"], t("adminIds"), { help: t("idsHelp"), read: (value) => {
        const ids = splitList(value).map(readNumber);
        return ids.length ? ids : undefined;
      } }),
      h("h3", {}, "/help"),
      check(["help", "helpEnabled"], t("help"), { checked: config.help?.helpEnabled !== false, change: (on) => set(["help", "helpEnabled"], on ? undefined : false) }),
      usesDraws() && number(["randomisationSeed"], t("seed"), { help: t("seedHelp") }),
    ];
  }

  // -- check and save --------------------------------------------------------------------------------------------

  function problemList(list, warning) {
    return h("ul", { class: "problems" }, list.map((problem) => {
      const { problem: what, fix } = wizard.describe(problem, language());
      const target = stepOf(problem.path);
      return h("li", { class: warning ? "warning" : "" }, h("b", {}, problem.code),
        problem.survey ? `${problem.survey}: ` : "", what, " ", fix, " ",
        h("button", { type: "button", class: "plain", onclick: () => goTo(target, problem.path) }, t("goThere")));
    }));
  }

  function saveStep() {
    const [errors, warnings] = [problems.filter((item) => item.code[0] === "E"), problems.filter((item) => item.code[0] === "W")];
    return [
      h("h3", {}, t("check")),
      errors.length ? [h("p", {}, t("notReady")), problemList(errors)] : h("p", { class: "good" }, t("allGood")),
      warnings.length > 0 && [h("p", {}, t("warnings")), problemList(warnings, true)],
      !errors.length && h("p", { class: "help" }, t("moreWarnings")),
      h("h3", {}, t("example")),
      errors.some((item) => !/^E11/.test(item.code)) ? h("p", { class: "help" }, t("exampleAfter")) : exampleParts(),
      h("h3", {}, t("file")), h("p", { class: "help" }, t("fileHelp")),
      h("div", { class: "actions" },
        h("button", { type: "button", class: "primary", onclick: save }, t("download")),
        h("button", { type: "button", onclick: copyFile }, t("copy"))),
      h("pre", { tabIndex: 0 }, wizard.write(![undefined, WIZARD_DATA.placeholderToken].includes(config.api_token) ? { ...config, api_token: t("hidden") } : forSaving(), language())),
    ];
  }

  function exampleParts() {
    const surveys = [...config.surveys.daily, ...config.surveys.end];
    const uses = (test) => surveys.some((survey) => test(survey.schedule));
    const clock = (key, label) => {
      const input = h("input", { type: "time", id: `example-${key}`, value: wizard.formatMoment(person[key]).slice(11), onchange: () => {
        const time = wizard.parseTime(input.value);
        if (time !== null) { person[key] = time; draw(); }
      } });
      return h("div", { class: "field" }, h("label", { htmlFor: input.id }, t(label)), input);
    };
    const subscribed = h("input", { type: "datetime-local", id: "example-subscribed", value: wizard.formatMoment(person.subscribedAt).replace(" ", "T"),
      onchange: () => {
        const [day, time] = subscribed.value.split("T");
        if (wizard.moment(day) === null) return;
        person.day = wizard.moment(day);
        person.subscribedAt = person.day + wizard.parseTime(time.slice(0, 5));
        draw();
      } });
    const events = wizard.timeline(config, person);
    const shown = showAllDates ? events : events.slice(0, 40);
    const names = t("dayNames").split(",");
    let lastDay = null;
    return [
      h("div", { class: "row three" },
        h("div", { class: "field" }, h("label", { htmlFor: "example-subscribed" }, t("subscribed")), subscribed),
        uses((schedule) => schedule.delayMinutesAfterWakeup) && clock("wakeup", "wakeup"),
        uses((schedule) => schedule.delayMinutesAfterWorkStart) && clock("workStart", "workStart")),
      uses((schedule) => schedule.weekdays === "workingDays") && h("fieldset", {}, h("legend", {}, t("worksOn")),
        weekdayBoxes(person.workingDays, (days) => { if (days.length) person.workingDays = days; draw(); })),
      events.length ? h("div", { class: "scroll" }, h("table", {},
        h("thead", {}, h("tr", {}, ["day", "time", "survey"].map((key) => h("th", {}, t(key))))),
        h("tbody", {}, shown.map((event) => {
          const day = wizard.formatMoment(event.time).slice(0, 10);
          const first = day !== lastDay;
          lastDay = day;
          const shift = event.kind === "link" && event.section !== "start" && event.survey.schedule.randomTimeShiftMinutes;
          return h("tr", {}, h("td", {}, first ? `${names[wizard.weekday(event.time)]}, ${day}` : ""),
            h("td", {}, wizard.formatMoment(event.time).slice(11) + (shift ? ` ± ${shift} min` : "")),
            h("td", {}, event.kind === "reminder" ? t("reminderOf", { name: event.survey.name }) : event.survey.name,
              event.kind === "link" && event.survey.randomisation ? ` (${t("drawn")})` : ""));
        })))) : h("p", {}, t("nothing")),
      shown.length < events.length && h("button", { type: "button", onclick: () => { showAllDates = true; draw(); } }, t("showAll", { n: events.length })),
      h("h3", {}, t("exampleLinks")), h("p", { class: "help" }, t("exampleLinksHelp")),
      exampleLinks(),
    ];
  }

  function exampleLinks() {
    const numbers = conditionNumbers();
    const participant = wizard.participantNumber(config, config.participantNumberStart ?? 4711);
    const several = numbers.length > 1;
    return h("div", { class: "scroll" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, t("survey")), several && h("th", {}, t("conditionColumn")), h("th", {}, t("linkColumn")))),
      h("tbody", {}, wizard.allSurveys(config).flatMap(({ survey, section }) => numbers.map((name, condition) => {
        const draws = section === "alternative" ? config.surveys.daily.find((daily) => daily.randomisation?.alternative === survey.name)?.randomisation : survey.randomisation;
        const link = wizard.link(config, survey, condition, {
          participant, prompt: 48150623, within: draws ? Number(section !== "alternative") : undefined,
          probability: draws ? wizard.asList(draws.probability)[condition] ?? wizard.asList(draws.probability)[0] : undefined });
        return h("tr", {}, h("td", {}, condition ? "" : survey.name), several && h("td", {}, String(name)), h("td", { class: "link" }, link ?? `(${t("noLink")})`));
      })))));
  }

  /** Without a token, the file has the placeholder that also is in the config.yml of the bot. */
  const forSaving = () => ({ ...config, api_token: config.api_token || WIZARD_DATA.placeholderToken });

  function save() {
    const url = URL.createObjectURL(new Blob([wizard.write(forSaving(), language())], { type: "application/x-yaml" }));
    const link = h("a", { href: url, download: "config.yml" });
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
    changed = false;
  }

  async function copyFile(event) {
    const content = wizard.write(forSaving(), language());
    const button = event.target;
    try {
      await navigator.clipboard.writeText(content);
    } catch {
      const area = h("textarea", { value: content });
      document.body.append(area);
      area.select();
      document.execCommand("copy");
      area.remove();
    }
    button.textContent = t("copied");
  }

  // -- the frame around the steps -----------------------------------------------------------------------------------

  const STEPS = [["stepStudy", studyStep], ["stepSurveys", surveysStep], ["stepGroups", groupsStep], ["stepTexts", textsStep], ["stepMore", moreStep], ["stepSave", saveStep]];
  const STEP_OF = {
    api_token: 0, language: 0, subscription_start_date: 0, subscription_deadline: 0, maxParticipants: 0, useTimeZoneCalculation: 0, surveys: 1, excludedDates: 1,
    conditions: 2, withinCodes: 2, participantNumberStart: 2, participantNumberDigits: 2, participantNumberPrefix: 2, urlTemplate: 2, texts: 3,
  };
  const stepOf = (path) => (path.length === 0 ? 0 : path[0] === "help" && path[1] !== "helpEnabled" ? 3 : STEP_OF[path[0]] ?? 4);

  function goTo(target, path = null) {
    step = target;
    draw();
    const found = path && closest(path);
    if (found) {
      for (let parent = found; parent; parent = parent.parentElement) if (parent.tagName === "DETAILS") parent.open = true;
      found.scrollIntoView({ block: "center" });
      found.querySelector("input, select, textarea")?.focus({ preventScroll: true });
    } else scrollTo(0, 0);
  }

  /** The field of a setting, or the block around it */
  function closest(path) {
    const fields = new Map([...$("main").querySelectorAll("[data-path]")].map((element) => [element.dataset.path, element]));
    for (let length = path.length; length > 0; length -= 1) {
      const exact = JSON.stringify(path.slice(0, length));
      const first = [...fields.keys()].find((key) => key.startsWith(`${exact.slice(0, -1)},0`));   // one of several fields
      if (first && length === path.length) return fields.get(first);
      if (fields.has(exact)) return fields.get(exact);
    }
    return null;
  }

  function refresh() {
    problems = wizard.check(config);
    if (config.subscription_start_date === undefined || config.subscription_deadline === undefined) {
      problems.filter((item) => item.code === "E203").forEach((item) => { item.path = [item.values.setting]; });
    }
    for (const element of $("main").querySelectorAll(".messages")) {
      element.replaceChildren();
      element.parentElement.classList.remove("wrong");
    }
    for (const problem of problems) {
      if (step === STEPS.length - 1 || stepOf(problem.path) !== step || (problem.code === "E111" || problem.code === "E112")) continue;
      const element = closest(problem.path);
      if (!element) continue;
      const { problem: what, fix } = wizard.describe(problem, language());
      const warning = problem.code[0] === "W";
      element.querySelector(".messages").append(h("p", { class: `message${warning ? " warning" : ""}` }, `${problem.code}: ${what} ${fix}`));
      if (!warning && element.classList.contains("field")) element.classList.add("wrong");
    }
    const errors = problems.filter((item) => item.code[0] === "E");
    $("status").textContent = errors.length ? t("errors", { n: errors.length }) : t("noErrors");
    $("steps").replaceChildren(...STEPS.map(([key], index) => {
      const count = errors.filter((item) => stepOf(item.path) === index).length;
      return h("button", { type: "button", "aria-current": index === step ? "step" : undefined, onclick: () => goTo(index) },
        t(key), count > 0 && index < STEPS.length - 1 && h("span", { class: "count" }, String(count)));
    }));
  }

  /** @param keepFocus  after typing into a field that changes other fields */
  function draw(keepFocus = false) {
    const active = document.activeElement?.closest?.("[data-path]")?.dataset.path;
    const position = keepFocus ? document.activeElement.selectionStart : null;
    const scroll = [scrollX, scrollY];
    document.documentElement.lang = language();
    document.title = t("title");
    $("title").textContent = t("title");
    $("privacy").textContent = t("privacy");
    $("website").textContent = t("website");
    $("website").hidden = !location.protocol.startsWith("http");   // opened from the computer: "file:"
    for (const [id, key] of [["load", "load"], ["new", "new"], ["switch-language", "switchLanguage"], ["back", "back"]]) $(id).textContent = t(key);
    $("back").disabled = step === 0;
    $("next").textContent = t(step === STEPS.length - 1 ? "download" : "next");
    counter = 0;
    problems = wizard.check(config);
    const [title, content] = STEPS[step];
    $("main").replaceChildren(
      ...(notices.length ? [h("div", { class: "notice", role: "status" }, notices.map((notice) => h("p", {}, t(notice.key, notice.values))))] : []),
      h("h2", {}, t(title)), ...content().flat(Infinity).filter(Boolean));
    refresh();
    scrollTo(...scroll);
    if (active) {
      const element = [...$("main").querySelectorAll("[data-path]")].find((item) => item.dataset.path === active);
      const input = element?.querySelector("input, select, textarea");
      input?.focus({ preventScroll: true });
      if (position !== null) input?.setSelectionRange?.(position, position);
    }
  }

  function start() {
    const today = new Date();
    const day = (offset) => {
      const date = new Date(today.getFullYear(), today.getMonth(), today.getDate() + offset);
      return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
    };
    const link = (name) => `https://example.com/${name}?id={participant}`;
    const words = german ? ["Danke für deine Anmeldung! Bitte fülle die erste Umfrage aus.", "Es ist Zeit für eine kurze Umfrage.", "Heute kommt die letzte Umfrage."]
      : ["Thank you for subscribing! Please fill out the first survey.", "It is time for a short survey.", "This is the last survey."];
    config = {
      ...(german ? { language: "de" } : {}),
      subscription_start_date: `${day(7)} 08:00`, subscription_deadline: `${day(21)} 20:00`,
      surveys: {
        start: [{ name: "s01", url: link("s01"), message: words[0] }],
        daily: [{ name: "s02", url: link("s02"), message: words[1], schedule: { surveyDays: "1-7", times: ["10:00", "18:00"] } }],
        end: [{ name: "s03", url: link("s03"), message: words[2], schedule: { surveyDays: "8", times: ["18:00"] } }],
      },
    };
    begin([]);
  }

  function begin(news) {
    notices = news;
    changed = false;
    step = 0;
    showAllDates = false;
    opened.clear();
    const first = wizard.accepts("subscription_start_date", config.subscription_start_date) ? config.subscription_start_date.split(" ") : ["2027-03-01", "08:00"];
    const midnight = wizard.moment(first[0]);
    person = { day: midnight, subscribedAt: midnight + 9 * 60, wakeup: 7 * 60, workStart: 8 * 60, workingDays: [0, 1, 2, 3, 4] };
    draw();
  }

  async function open(file) {
    const result = wizard.read(await file.text(), file.name);
    if (result.problem) {
      const { problem, fix } = wizard.describe(result.problem, language());
      alert(`${result.problem.code}: ${problem}\n\n${fix}`);
      return;
    }
    config = result.config;
    begin([{ key: "loaded", values: { file: file.name } }, ...result.notes.map((note) =>
      ({ key: { type: "noteType", removed: "noteRemoved", unknown: "noteUnknown" }[note.kind], values: note }))]);
  }

  $("load").addEventListener("click", () => { if (!changed || confirm(t("reallyLoad"))) $("file").click(); });
  $("file").addEventListener("change", (event) => {
    const [file] = event.target.files;
    event.target.value = "";
    if (file) open(file);
  });
  $("new").addEventListener("click", () => { if (!changed || confirm(t("reallyNew"))) start(); });
  $("switch-language").addEventListener("click", () => { german = !german; draw(); });
  $("back").addEventListener("click", () => goTo(step - 1));
  $("next").addEventListener("click", () => (step === STEPS.length - 1 ? save() : goTo(step + 1)));
  $("status").addEventListener("click", () => goTo(STEPS.length - 1));
  addEventListener("beforeunload", (event) => { if (changed) event.preventDefault(); });

  start();
}
