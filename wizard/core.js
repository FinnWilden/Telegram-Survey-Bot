/*
The logic of the config wizard, without the page: read and write config.yml, check it like the bot,
and calculate an example schedule and example links.

The allowed values, the messages, the default texts and the names of all settings come from the bot
(see tools/build_config_wizard.py). What several settings have to do with each other is programmed
here a second time, because the page cannot run the Python code of the bot.
tests/test_config_wizard.py compares the results of both for many configs.
*/
"use strict";

const ConfigWizard = {

  /**
   * @param data    texts and rules of the bot, made by tools/build_config_wizard.py
   * @param jsyaml  the library js-yaml
   */
  create(data, jsyaml) {
    const DAY = 24 * 60;                       // moments are minutes since 1970-01-01, without time zones
    const SECTIONS = ["start", "daily", "end", "alternative"];
    const EXAMPLE_TIME = 8 * 60;
    const EXAMPLE_MONDAY = moment("2027-03-01");
    const isObject = (value) => value !== null && typeof value === "object" && !Array.isArray(value);
    const asList = (value) => (Array.isArray(value) ? value : [value]);
    const quote = (value) => (typeof value === "string" ? `'${value}'` : JSON.stringify(value));

    // -- values ------------------------------------------------------------------------------

    /** Like Rule.accepts of bot_utils/config_rules.py */
    function accepts(name, value, changes) {
      const rule = { ...data.rules[name], ...changes };
      const { kind, minimum, maximum } = rule;
      if (kind === "integer" || kind === "number") {
        return typeof value === "number" && (kind === "integer" ? Number.isInteger(value) : !Number.isNaN(value))
          && (minimum === null || value >= minimum) && (maximum === null || value <= maximum);
      }
      if (kind === "boolean") return typeof value === "boolean";
      if (typeof value !== "string") return false;
      if (kind === "time") return parseTime(value) !== null;
      if (kind === "datetime") {
        const match = /^(\d{4}-\d{1,2}-\d{1,2}) (\d{1,2}:\d{1,2})$/.exec(value);
        return match !== null && moment(match[1]) !== null && parseTime(match[2].replace(/:(\d)$/, ":0$1")) !== null;
      }
      if (kind === "choice") return rule.choices.includes(value);
      if (kind === "pattern") return new RegExp(`^(?:${rule.pattern})$`).test(value) && !value.endsWith("\n");
      return value.trim() !== "";
    }

    /** "08:15" -> minutes after midnight, or null */
    function parseTime(text) {
      const match = /^(\d{1,2}):(\d{2})$/.exec(text);
      return match && +match[1] < 24 && +match[2] < 60 ? +match[1] * 60 + +match[2] : null;
    }

    /** "2027-03-25" -> midnight of this day, or null */
    function moment(text) {
      const match = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(text);
      if (!match) return null;
      const date = new Date(Date.UTC(+match[1], +match[2] - 1, +match[3]));
      return date.getUTCMonth() === +match[2] - 1 && date.getUTCDate() === +match[3] ? date.getTime() / 60000 : null;
    }

    const two = (number) => String(number).padStart(2, "0");

    function formatMoment(value) {
      const date = new Date(value * 60000);
      return `${date.getUTCFullYear()}-${two(date.getUTCMonth() + 1)}-${two(date.getUTCDate())} `
        + `${two(date.getUTCHours())}:${two(date.getUTCMinutes())}`;
    }

    const weekday = (value) => (((Math.floor(value / DAY) + 3) % 7) + 7) % 7;   // 0 = Monday

    /** The days of 'surveyDays', or {code, values} */
    function parseDays(value) {
      const days = [];
      const entries = Number.isInteger(value) || typeof value === "string" ? [value] : value;
      if (!Array.isArray(entries) || !entries.length) {
        return { code: "E348", values: { setting: "surveyDays", example: "[1, 2, 3]" } };
      }
      for (const entry of entries) {
        if (Number.isInteger(entry) && entry >= 0) {
          days.push(entry);
          continue;
        }
        for (const part of typeof entry === "string" ? entry.split(",") : [entry]) {
          const match = typeof part === "string" ? /^\s*(\d+)\s*(?:[-–]\s*(\d+)\s*)?$/.exec(part) : null;
          const first = match ? +match[1] : 1;
          const last = match ? +(match[2] ?? match[1]) : 0;
          if (first > last) return { code: "E350", values: { value: quote(part) } };
          if (last > data.limits.surveyDay) {
            return { code: "E351", values: { value: quote(part), maximum: data.limits.surveyDay } };
          }
          for (let day = first; day <= last; day += 1) days.push(day);
        }
      }
      return repetition("surveyDays", days, days.map(String)) || days;
    }

    function repetition(setting, values, shown) {
      const twice = [...new Set(shown.filter((item, index) => values.indexOf(values[index]) !== index))].sort();
      return twice.length ? { code: "E349", values: { setting, values: twice.join(", ") } } : null;
    }

    /** Weekdays as in bot_utils/weekdays.py -> numbers, or null */
    function parseWeekdays(value) {
      const number = (name) => {
        const word = name.trim().replace(/\.+$/, "").toLowerCase();
        return word.length < 2 ? -1 : data.weekdayNames.findIndex((names) => names.some((full) => full.startsWith(word)));
      };
      const days = new Set();
      for (const entry of asList(value)) {
        if (typeof entry !== "string") return null;
        for (const part of entry.split(",")) {
          const [first, ...rest] = part.split("-");
          const start = number(first);
          const end = rest.join("-") ? number(rest.join("-")) : start;
          if (start < 0 || end < 0) return null;
          for (let step = 0; step <= (end - start + 7) % 7; step += 1) days.add((start + step) % 7);
        }
      }
      return days.size ? [...days].sort() : null;
    }

    // -- reading a config.yml ------------------------------------------------------------------

    // like the YAML library of the bot: yes/no are true/false, and dates stay texts
    const booleans = new jsyaml.Type("tag:yaml.org,2002:bool", {
      kind: "scalar",
      resolve: (text) => /^(yes|no|true|false|on|off)$/i.test(text ?? ""),
      construct: (text) => /^(yes|true|on)$/i.test(text),
    });
    const noDates = new jsyaml.Type("tag:yaml.org,2002:timestamp", { kind: "scalar", resolve: () => false });
    const schema = jsyaml.DEFAULT_SCHEMA.extend({ implicit: [booleans, noDates] });

    /**
     * Read the text of a config file.
     * @returns {config, notes, problem}: the settings in today's way of writing them; what was left
     *   out, as {kind, setting}; and an error {code, values} if the file cannot be used at all
     */
    function read(text, file = "config.yml") {
      let raw;
      try {
        const content = text.replace(/^\ufeff/, "");
        raw = file.toLowerCase().endsWith(".json") ? JSON.parse(content) : jsyaml.load(content, { schema, json: true });
      } catch (error) {
        return { problem: { code: "E102", path: [], values: { file, line: error.mark && error.mark.line + 1, detail: error.reason ?? String(error) } } };
      }
      if (!isObject(raw)) return { problem: { code: "E103", path: [], values: { file } } };
      const old = data.oldSettings.filter((name) => {
        const [block, key] = name.split(".");
        return key ? isObject(raw[block]) && key in raw[block] : name in raw;
      });
      if (old.length) return { problem: { code: "E106", path: [], values: { file, settings: old.join(", ") } } };
      return modernise(raw);
    }

    function modernise(raw) {
      const notes = [];
      const known = (block, names, where) => {
        if (block === null || block === undefined) return {};
        if (!isObject(block)) {
          notes.push({ kind: "type", setting: where.replace(/\.$/, "") });
          return {};
        }
        const result = {};
        for (const [key, value] of Object.entries(block)) {
          if (!names.includes(key)) {
            notes.push({ kind: data.removedSettings.includes(where + key) ? "removed" : "unknown", setting: where + key });
          }
          else if (value !== null) result[key] = value;
        }
        return result;
      };

      const config = known(raw, data.settings[""], "");
      const former = known(config.linkDeletionSettings, data.settings["linkDeletionSettings."], "linkDeletionSettings.");
      delete config.linkDeletionSettings;
      Object.entries(former).forEach(([key, value]) => { config[key] ??= value; });

      for (const name of ["subscription_start_date", "subscription_deadline"]) {
        if (typeof config[name] === "string") {
          config[name] = config[name].trim().replace("T", " ").replace(/^(\S+ \d{1,2}:\d{2}):\d{2}.*$/, "$1");
        }
      }
      for (const block of ["texts", "help", "analysisExport", "participantChanges", "excludedDates", "conditions"]) {
        if (block in config) {
          config[block] = known(config[block], data.settings[`${block}.`], `${block}.`);
          if (block === "participantChanges") {
            for (const [name, value] of Object.entries(config[block])) if (value === false) delete config[block][name];
          }
          if (!Object.keys(config[block]).length) delete config[block];
        }
      }
      if (config.problemReports === false) delete config.problemReports;
      if (isObject(config.problemReports)) {
        config.problemReports = known(config.problemReports, data.settings["problemReports."], "problemReports.");
        if (config.problemReports.allowScreenshots === false) delete config.problemReports.allowScreenshots;
        if (!Object.keys(config.problemReports).length) config.problemReports = true;
      }
      if (config.studyGroup === false) delete config.studyGroup;
      if (isObject(config.studyGroup)) {
        config.studyGroup = known(config.studyGroup, data.settings["studyGroup."], "studyGroup.");
        for (const [name, value] of Object.entries(config.studyGroup)) {
          if (value === (data.studyGroup[name] ?? null)) delete config.studyGroup[name];   // the default value
        }
        if (!Object.keys(config.studyGroup).length) config.studyGroup = true;
      }
      // the placeholder in the links decides
      delete config.useParticipantNumbers;
      for (const name of data.switches) if (config[name] === false) delete config[name];
      if (config.participantNumberPrefix === "") delete config.participantNumberPrefix;

      const count = isObject(config.conditions) ? config.conditions.count : null;
      if (count && "codes" in config.conditions) config.conditions.codes = codeList(config.conditions.codes, 1, count);
      if ("withinCodes" in config) config.withinCodes = codeList(config.withinCodes, 0, 2);

      const surveys = known(config.surveys, SECTIONS, "surveys.");
      config.surveys = {};
      for (const section of SECTIONS) {
        if (surveys[section] !== undefined && !Array.isArray(surveys[section])) {
          notes.push({ kind: "type", setting: `surveys.${section}` });
          surveys[section] = [];
        }
        const entries = surveys[section] ?? [];
        if (entries.length || section !== "alternative") {
          config.surveys[section] = entries.map((entry, index) =>
            modernSurvey(known(entry, data.surveySettings[""], `surveys.${section}.${index + 1}.`), section, known, index));
        }
      }
      return { config, notes };
    }

    /** Codes as a list with one text per value; "" is generated by the bot */
    function codeList(value, first, count) {
      if (value === "random") return Array(count).fill("");
      if (isObject(value)) return Array.from({ length: count }, (_, index) => value[index + first] ?? "");
      return Array.isArray(value) ? value : [value];
    }

    function modernSurvey(survey, section, known, index) {
      const where = `surveys.${section}.${index + 1}.`;
      if (Array.isArray(survey.url) && survey.url.length === 1) [survey.url] = survey.url;
      if (survey.surveyCommand === false) delete survey.surveyCommand;
      if ("schedule" in survey) {
        const schedule = known(survey.schedule, data.surveySettings.schedule, `${where}schedule.`);
        if (schedule.useDayCalculation === true) delete schedule.dates;
        if (schedule.useDayCalculation === false) delete schedule.surveyDays;
        delete schedule.useDayCalculation;
        if (schedule.useTimeCalculation === true) delete schedule.times;
        if (schedule.useTimeCalculation === false) {
          ["delayMinutesAfterWakeup", "surveysPerDay", "delayMinutesBetweenSurveys"].forEach((key) => delete schedule[key]);
        }
        delete schedule.useTimeCalculation;
        if (Array.isArray(schedule.surveyDays) && schedule.surveyDays.length) schedule.surveyDays = shortDays(schedule.surveyDays);
        else if (Number.isInteger(schedule.surveyDays)) schedule.surveyDays = String(schedule.surveyDays);
        if ("delayMinutesAfterWakeup" in schedule && !Array.isArray(schedule.delayMinutesAfterWakeup)) {
          const [delay, between] = [schedule.delayMinutesAfterWakeup, schedule.delayMinutesBetweenSurveys ?? 0];
          schedule.delayMinutesAfterWakeup = Array.from(
            { length: Math.max(1, Math.min(1000, schedule.surveysPerDay ?? 1)) }, (_, number) => delay + number * between);
        }
        delete schedule.surveysPerDay;
        delete schedule.delayMinutesBetweenSurveys;
        if ("delayMinutesAfterWorkStart" in schedule) {
          schedule.delayMinutesAfterWorkStart = asList(schedule.delayMinutesAfterWorkStart);
        }
        if ("weekdays" in schedule && schedule.weekdays !== "workingDays") {
          const days = parseWeekdays(schedule.weekdays);
          if (days) schedule.weekdays = days.map((day) => data.weekdays[day]);
        }
        if (schedule.countOnlyMatchingDays === false) delete schedule.countOnlyMatchingDays;
        if (schedule.randomTimeShiftMinutes === 0) delete schedule.randomTimeShiftMinutes;
        survey.schedule = schedule;
      }
      if ("linkDeletion" in survey) {
        const deletion = known(survey.linkDeletion, data.surveySettings.linkDeletion, `${where}linkDeletion.`);
        if (deletion.deleteTimer === false || deletion.deleteDelayMinutes === 0) delete deletion.deleteDelayMinutes;
        delete deletion.deleteTimer;
        for (const key of ["deleteAtNewLink", "deleteAtSubscriptionDeadline"]) if (deletion[key] === false) delete deletion[key];
        survey.linkDeletion = deletion;
        if (!Object.keys(deletion).length) delete survey.linkDeletion;
      }
      if ("reminder" in survey) {
        const reminder = known(survey.reminder, data.surveySettings.reminder, `${where}reminder.`);
        // without any setting, it stays: like the bot, the wizard then says that the delay is missing
        const block = isObject(survey.reminder);
        survey.reminder = reminder;
        if (reminder.enabled === false || !block) delete survey.reminder;
        delete reminder.enabled;
      }
      if ("randomisation" in survey) {
        const draw = known(survey.randomisation, data.surveySettings.randomisation, `${where}randomisation.`);
        if (isObject(draw.probability)) {
          draw.probability = Object.keys(draw.probability).sort((a, b) => a - b).map((key) => draw.probability[key]);
        }
        survey.randomisation = draw;
      }
      return survey;
    }

    /** [1, 2, 3, 5] -> "1-3, 5" */
    function shortDays(days) {
      const parts = [];
      for (let index = 0; index < days.length; index += 1) {
        let last = index;
        while (Number.isInteger(days[last]) && days[last + 1] === days[last] + 1) last += 1;
        parts.push(last > index ? `${days[index]}-${days[last]}` : String(days[index]));
        index = last;
      }
      return parts.join(", ");
    }

    // -- writing a config.yml --------------------------------------------------------------------

    /** The settings as they are written into the file: codes as short as possible */
    function forFile(config) {
      const result = structuredClone(config);
      const inOrder = (block, names) => Object.fromEntries(
        names.filter((name) => block[name] !== undefined).map((name) => [name, block[name]]));
      const codes = (list, first) => {
        if (list.every((code) => code === "")) return "random";
        if (list.every((code) => code !== "")) return list;
        return Object.fromEntries(list.map((code, index) => [index + first, code]).filter(([, code]) => code !== ""));
      };
      for (const section of SECTIONS) {
        if (!result.surveys[section]?.length) delete result.surveys[section];
        result.surveys[section]?.forEach((survey, index) => {
          for (const [block, names] of Object.entries(data.surveySettings)) {
            if (isObject(survey[block])) survey[block] = inOrder(survey[block], names);
          }
          result.surveys[section][index] = inOrder(survey, data.surveySettings[""]);
        });
      }
      if (Array.isArray(result.conditions?.codes)) result.conditions.codes = codes(result.conditions.codes, 1);
      if (Array.isArray(result.withinCodes)) result.withinCodes = codes(result.withinCodes, 0);
      return result;
    }

    function scalar(value) {
      if (typeof value !== "string") return JSON.stringify(value);
      return JSON.stringify(value).replace(/[\x7f-\x9f\u2028\u2029\ufeff]/g,
        (character) => `\\u${character.charCodeAt(0).toString(16).padStart(4, "0")}`);
    }

    const isShort = (value) => !isObject(value) && !Array.isArray(value);

    function lines(value, indent) {
      const space = " ".repeat(indent);
      const result = [];
      for (const [key, item] of Object.entries(value)) {
        if (item === undefined) continue;
        if (isShort(item)) result.push(`${space}${key}: ${scalar(item)}`);
        else if (Array.isArray(item) && item.every(isShort)) {
          const inline = `${space}${key}: [${item.map(scalar).join(", ")}]`;
          if (inline.length <= 110) result.push(inline);
          else result.push(`${space}${key}:`, ...item.map((entry) => `${space}  - ${scalar(entry)}`));
        } else if (Array.isArray(item)) {
          result.push(`${space}${key}:`);
          item.forEach((entry, index) => {
            const inner = lines(entry, indent + 4);
            if (index) result.push("");
            result.push(inner.length ? `${space}  - ${inner[0].slice(indent + 4)}` : `${space}  - {}`, ...inner.slice(1));
          });
        } else if (Object.keys(item).length) result.push(`${space}${key}:`, ...lines(item, indent + 2));
        else result.push(`${space}${key}: {}`);
      }
      return result;
    }

    /** The text of the config.yml, with every block in the order of the bot */
    function write(config, language) {
      const ready = forFile(config);
      const result = data.fileComments[language].head.map((line) => `# ${line}`);
      for (const name of data.settings[""]) {
        if (ready[name] === undefined) continue;
        const comment = data.fileComments[language][name];
        result.push("", ...(comment ? [`# ${comment}`] : []), ...lines({ [name]: ready[name] }, 0));
      }
      return `${result.join("\n")}\n`;
    }

    // -- example schedule ---------------------------------------------------------------------------

    /** Like TimeUtil.survey_date_times. person: {day, wakeup, workStart, workingDays}; excluded: days without surveys */
    function dateTimes(schedule, person, excluded = []) {
      const filter = schedule.weekdays === "workingDays" ? person.workingDays
        : schedule.weekdays === undefined ? null : parseWeekdays(schedule.weekdays);
      const matches = (day) => filter === null || filter.includes(weekday(day));
      let days;
      if (schedule.surveyDays !== undefined) {
        const numbers = parseDays(schedule.surveyDays);
        if (schedule.countOnlyMatchingDays && filter.length) {
          const found = [person.day];
          for (let number = 1, day = person.day; number <= Math.max(...numbers); number += 1) {
            do day += DAY; while (!matches(day));
            found.push(day);
          }
          days = numbers.map((number) => found[number]);
        } else days = numbers.map((number) => person.day + number * DAY);
      } else days = schedule.dates.map(moment);

      const [start, delays] = schedule.delayMinutesAfterWorkStart ? [person.workStart, schedule.delayMinutesAfterWorkStart]
        : schedule.delayMinutesAfterWakeup ? [person.wakeup, schedule.delayMinutesAfterWakeup]
          : [0, schedule.times.map(parseTime)];
      return days.filter((day) => matches(day) && !excluded.includes(day)).flatMap((day) => delays.map((delay) => day + start + delay)).sort((a, b) => a - b);
    }

    const examplePerson = (day = EXAMPLE_MONDAY) => (
      { day, wakeup: EXAMPLE_TIME, workStart: EXAMPLE_TIME, workingDays: [0, 1, 2, 3, 4] });

    /** Everything one participant gets, as [{time, section, survey, kind: "link" | "reminder"}] */
    function timeline(config, person) {
      const events = [];
      const add = (time, section, survey) => {
        events.push({ time, section, survey, kind: "link" });
        if (survey.reminder) events.push({ time: time + (survey.reminder.delayMinutes ?? survey.reminder.delayHours * 60), section, survey, kind: "reminder" });
      };
      const excluded = (config.excludedDates?.dates ?? []).map(moment);
      config.surveys.start.forEach((survey) => add(person.subscribedAt, "start", survey));
      for (const section of ["daily", "end"]) {
        for (const survey of config.surveys[section]) {
          dateTimes(survey.schedule, person, section === "daily" ? excluded : []).filter((time) => time > person.subscribedAt)
            .forEach((time) => add(time, section, survey));
        }
      }
      return events.map((event, index) => [event, index]).sort(([a, i], [b, j]) => a.time - b.time || i - j).map(([event]) => event);
    }

    // -- example links ---------------------------------------------------------------------------------

    const urlsOf = (config, survey) => (survey.url === false ? [] : asList(survey.url ?? config.urlTemplate ?? []));
    const allSurveys = (config) => SECTIONS.flatMap((section) =>
      (config.surveys[section] ?? []).map((survey, index) => ({ survey, section, path: ["surveys", section, index] })));

    function conditionCount(config) {
      return config.conditions?.count ?? Math.max(1, ...allSurveys(config).map(({ survey }) => urlsOf(config, survey).length));
    }

    const firstCondition = (config) => (config.conditions ? 1 : 0);

    function participantNumber(config, number) {
      const consecutive = config.participantNumberStart !== undefined;
      const digits = config.participantNumberDigits ?? (consecutive ? 0 : data.defaults.participantNumberDigits);
      return (config.participantNumberPrefix ?? "") + String(number).padStart(digits, "0");
    }

    /**
     * Like ConfigHandler.get_url. values: {participant, prompt, within, probability}; condition from 0.
     * CODE1 stands for a code that the bot will generate. null: a message without a link.
     */
    function link(config, survey, condition, values) {
      const urls = urlsOf(config, survey);
      if (!urls.length) return null;
      const replacements = {
        "{survey}": survey.name,
        "{condition}": config.conditions ? config.conditions.codes?.[condition] || `CODE${condition + 1}` : condition,
        "{prompt}": values.prompt,
        "{within}": values.within === undefined ? "" : config.withinCodes?.[values.within] || `CODE${values.within}`,
        "{probability}": values.probability ?? "",
        "{participant}": values.participant,
      };
      return Object.entries(replacements).reduce(
        (url, [placeholder, value]) => url.replaceAll(placeholder, () => encodeURIComponent(value)
          .replace(/[!'()*]/g, (character) => `%${character.charCodeAt(0).toString(16).toUpperCase()}`)),
        urls.length > 1 ? urls[condition] : urls[0]);
    }

    // -- checks ----------------------------------------------------------------------------------------------

    /** All errors and warnings, as [{code, path, survey, values}] */
    function check(config) {
      const problems = [];
      const add = (code, path, values = {}, survey) => problems.push({ code, path: path.split ? path.split(".") : path, values, survey });
      const wrong = (name) => config[name] !== undefined && !accepts(name, config[name]);

      const token = typeof config.api_token === "string" ? config.api_token.trim() : "";
      const tokenProblem = !token ? "E111" : token === data.placeholderToken ? "E112"
        : !new RegExp(data.tokenPattern).test(token) ? "E113" : null;

      // like Config.__post_init__
      for (const name of ["subscription_start_date", "subscription_deadline"]) {
        if (config[name] === undefined) add("E203", [], { setting: name });
        else if (wrong(name)) add("E207", name, { setting: name });
      }
      if (wrong("language")) add("E210", "language");
      for (const block of ["texts", "help"]) {
        for (const [key, value] of Object.entries(config[block] ?? {})) {
          if (key === "helpEnabled" ? typeof value !== "boolean" : typeof value !== "string") {
            add(key === "helpEnabled" ? "E204" : "E205", [block, key], { setting: `${block}.${key}`, default: "true" });
          }
        }
      }
      const exports = config.analysisExport ?? {};
      if ("dailyTime" in exports && !accepts("analysisExport.dailyTime", exports.dailyTime)) add("E221", "analysisExport.dailyTime");
      if ("separator" in exports && !accepts("analysisExport.separator", exports.separator)) add("E222", "analysisExport.separator");
      if ("excel" in exports && !accepts("analysisExport.excel", exports.excel)) {
        add("E204", "analysisExport.excel", { setting: "analysisExport.excel", default: "false" });
      }
      if ("adminIds" in exports && !(Array.isArray(exports.adminIds)
        && exports.adminIds.every((id) => accepts("analysisExport.adminIds", id)))) add("E223", "analysisExport.adminIds");
      checkReports(config, add);
      checkStudyGroup(config, add);
      checkExcludedDates(config, add);
      for (const name of data.settings["participantChanges."]) {
        if (typeof (config.participantChanges?.[name] ?? false) !== "boolean") {
          add("E204", ["participantChanges", name], { setting: `participantChanges.${name}`, default: "false" });
        }
      }
      checkConditions(config, add);
      if (wrong("urlTemplate")) add("E216", "urlTemplate");
      for (const { survey, section, path } of allSurveys(config)) {
        checkSurvey(config, survey, section, (code, where = "", values = {}) =>
          add(code, where ? [...path, ...where.split(".")] : path, values, survey.name || String(path[2] + 1)));
      }
      if (!problems.some((problem) => problem.code !== "E203")) checkProbabilities(config, add);

      // like ConfigValidator; after an error above, only the general settings
      const complete = !problems.some((problem) => problem.code !== "E203");
      checkGeneral(config, add);
      if (complete) {
        checkSurveys(config, add);
        checkUrls(config, add);
        checkSchedules(config, add);
        checkNumbers(config, add);
      }
      if (!problems.length) checkWarnings(config, add);
      if (tokenProblem) problems.unshift({ code: tokenProblem, path: ["api_token"], values: { file: "config.yml", placeholder: data.placeholderToken } });
      return problems;
    }

    const hasGroup = (block, name) => isObject(block) && accepts(`${name}.groupId`, block.groupId);

    function checkReports(config, add) {
      const reports = config.problemReports;
      if (reports === undefined || reports === true) return;
      if (!isObject(reports)) return void add("E224", "problemReports");
      if ("groupId" in reports && !accepts("problemReports.groupId", reports.groupId)) add("E225", "problemReports.groupId");
      if (typeof (reports.allowScreenshots ?? false) !== "boolean") {
        add("E204", "problemReports.allowScreenshots", { setting: "problemReports.allowScreenshots", default: "false" });
      } else if (reports.allowScreenshots && !("groupId" in reports) && !hasGroup(config.studyGroup, "studyGroup")) {
        add("E405", "problemReports.allowScreenshots");
      }
    }

    function checkStudyGroup(config, add) {
      const group = config.studyGroup;
      if (group === undefined) return;
      if (group !== true && !isObject(group)) return void add("E226", "studyGroup");
      for (const name of Object.keys(data.studyGroup)) {
        if (group[name] === undefined) continue;
        const rule = `studyGroup.${name}` in data.rules ? `studyGroup.${name}` : "studyGroup.*";
        if (!accepts(rule, group[name])) add(data.rules[rule].code, ["studyGroup", name], { setting: `studyGroup.${name}`, default: String(data.studyGroup[name]) });
      }
      const wrong = [group, config.problemReports].some((block) => isObject(block) && "groupId" in block);
      if (!wrong) add("E408", "studyGroup");
    }

    function checkExcludedDates(config, add) {
      const excluded = config.excludedDates;
      if (excluded === undefined) return;
      if (!isObject(excluded)) return void add("E206", "excludedDates", { setting: "excludedDates", example: "dates" });
      if (!Array.isArray(excluded.dates) || !excluded.dates.length) add("E229", "dates" in excluded ? "excludedDates.dates" : "excludedDates");
      else {
        const bad = excluded.dates.find((day) => typeof day !== "string" || moment(day) === null);
        if (bad !== undefined) add("E236", "excludedDates.dates", { value: bad });
      }
      if (typeof (excluded.message ?? "") !== "string") add("E205", "excludedDates.message", { setting: "excludedDates.message", default: "" });
      for (const name of ["messageDaysBefore", "messageTime"]) {
        const rule = `excludedDates.${name}`;
        if (name in excluded && !accepts(rule, excluded[name])) add(data.rules[rule].code, rule);
      }
    }

    function checkConditions(config, add) {
      const codes = (setting, list, count, first) => {
        const numbers = Array.from({ length: count }, (_, index) => index + first).join(", ");
        if (list.length !== count) return void add("E233", setting, { setting, count, numbers, first });
        const given = list.filter((code) => code !== "");
        if (!given.every((code) => accepts(setting, code))) add("E234", setting, { setting });
        else if (new Set(given).size < given.length) add("E235", setting, { setting });
      };
      if ("withinCodes" in config) codes("withinCodes", config.withinCodes, 2, 0);
      if (config.conditions === undefined) return;
      const { count, blockSize } = config.conditions;
      if (!accepts("conditions.count", count)) {
        add("E231", "conditions.count");
        return;
      }
      if (blockSize !== undefined && !(accepts("conditions.blockSize", blockSize, { minimum: count }) && blockSize % count === 0)) {
        add("E232", "conditions.blockSize", { count, example: 2 * count });
      }
      if ("codes" in config.conditions) codes("conditions.codes", config.conditions.codes, count, 1);
    }

    /** Like _SurveyParser */
    function checkSurvey(config, survey, section, add) {
      if (survey.name === undefined) add("E310");
      else if (!accepts("name", survey.name)) add("E311", "name", { maximum: data.limits.surveyName });
      const url = survey.url ?? config.urlTemplate;
      if (url === undefined) add("E312");
      else if (url === false) {
        if (survey.surveyCommand === true) add("E317", "url", { setting: "surveyCommand" });
        if (survey.randomisation?.mode === "parameter_only") add("E317", "url", { setting: "mode: parameter_only" });
      }
      else if (survey.url !== undefined && !(asList(url).length && asList(url).every((item) => accepts("url", item)))) add("E313", "url");
      if (survey.message === undefined) add("E314", "message", { setting: "message" });
      else if (!accepts("message", survey.message)) add("E315", "message", { setting: "message" });
      if (section === "alternative") {
        for (const key of Object.keys(survey)) if (!["name", "url", "message"].includes(key)) add("E305", key, { setting: key });
        return;
      }
      checkSchedule(survey.schedule, section, add);
      checkDeletion(survey.linkDeletion, section, add);
      if (survey.reminder !== undefined) {
        const { delayHours, delayMinutes, message } = survey.reminder;
        if ("delayMinutes" in survey.reminder) {
          if ("delayHours" in survey.reminder) add("E383", "reminder.delayMinutes");
          if (!accepts("reminder.delayMinutes", delayMinutes)) add("E382", "reminder.delayMinutes");
        } else if (!accepts("reminder.delayHours", delayHours)) add("E381", "reminder.delayHours");
        if (message !== undefined && !accepts("reminder.message", message)) add("E315", "reminder.message", { setting: "reminder.message" });
      }
      if (typeof (survey.surveyCommand ?? false) !== "boolean") add("E204", "surveyCommand", { setting: "surveyCommand", default: "false" });
      else if (survey.surveyCommand && section !== "daily") add("E316", "surveyCommand");
      checkRandomisation(survey, section, add);
    }

    function checkRandomisation(survey, section, add) {
      const draw = survey.randomisation;
      if (draw === undefined) return;
      if (section !== "daily") return void add("E320", "randomisation");
      const known = accepts("randomisation.mode", draw.mode);
      if (!known) add("E322", "randomisation.mode");
      if (draw.probability === undefined) add("E323", "randomisation");
      if (draw.mode === "choose" && typeof draw.alternative !== "string") add("E324", "randomisation.alternative");
      else if (known && draw.mode !== "choose" && draw.alternative !== undefined) add("E325", "randomisation.alternative");
      if (survey.surveyCommand === true) add("E326", "surveyCommand");
    }

    function checkSchedule(schedule, section, add) {
      if (section === "start") {
        if (schedule !== undefined) add("E340", "schedule");
        return;
      }
      if (schedule === undefined) return void add("E341");
      const report = (setting, problem) => problem?.code && add(problem.code, `schedule.${setting}`, problem.values);
      const both = (setting, other) => add("E346", `schedule.${setting}`, { setting, other });
      const list = (setting, example) => {
        if (Array.isArray(schedule[setting]) && schedule[setting].length) return schedule[setting];
        add("E348", `schedule.${setting}`, { setting, example });
        return [];
      };

      let dates = [];
      if ("surveyDays" in schedule && "dates" in schedule) both("surveyDays", "dates");
      else if ("surveyDays" in schedule) report("surveyDays", parseDays(schedule.surveyDays));
      else if ("dates" in schedule) {
        dates = list("dates", '["2027-03-25"]');
        const bad = dates.find((day) => typeof day !== "string" || moment(day) === null);
        if (bad !== undefined) {
          add("E352", "schedule.dates", { value: bad });
          dates = [];
        } else report("dates", repetition("dates", dates.map(moment), dates));
      } else add("E343", "schedule");

      if ("delayMinutesAfterWorkStart" in schedule) {
        for (const other of ["times", "delayMinutesAfterWakeup"]) {
          if (other in schedule) add("E346", `schedule.${other}`, { setting: "delayMinutesAfterWorkStart", other });
        }
        checkDelays("delayMinutesAfterWorkStart");
      } else if ("delayMinutesAfterWakeup" in schedule && "times" in schedule) both("delayMinutesAfterWakeup", "times");
      else if ("delayMinutesAfterWakeup" in schedule) checkDelays("delayMinutesAfterWakeup");
      else if ("times" in schedule) {
        const times = list("times", '["10:00", "18:30"]');
        const bad = times.find((time) => !accepts("schedule.times", time));
        if (bad !== undefined) add("E353", "schedule.times", { value: quote(bad) });
        else report("times", repetition("times", times.map(parseTime), times));
      } else add("E344", "schedule");

      function checkDelays(setting) {
        const delays = schedule[setting];
        const rule = data.rules[`schedule.${setting}`];
        if (!delays.length || !delays.every((delay) => accepts(`schedule.${setting}`, delay))) {
          add(rule.code, `schedule.${setting}`, { maximum: rule.maximum });
        } else report(setting, repetition(setting, delays, delays.map(String)));
      }

      const shift = schedule.randomTimeShiftMinutes ?? 0;
      if (!accepts("schedule.randomTimeShiftMinutes", shift)) add("E359", "schedule.randomTimeShiftMinutes");
      const { weekdays, countOnlyMatchingDays } = schedule;
      const days = weekdays === undefined || weekdays === "workingDays" ? null : parseWeekdays(weekdays);
      if (weekdays !== undefined && weekdays !== "workingDays" && days === null) {
        return void add("E361", "schedule.weekdays", { value: quote(weekdays) });
      }
      if (countOnlyMatchingDays && weekdays === undefined) add("E362", "schedule.countOnlyMatchingDays");
      else if (countOnlyMatchingDays && dates.length) add("E363", "schedule.countOnlyMatchingDays");
      if (dates.length && days && !dates.some((day) => days.includes(weekday(moment(day))))) add("E364", "schedule.dates");
    }

    function checkDeletion(deletion, section, add) {
      if (deletion === undefined) return;
      const [allowed, other, code] = section === "start"
        ? ["deleteAtSubscriptionDeadline", "deleteAtNewLink", "E371"] : ["deleteAtNewLink", "deleteAtSubscriptionDeadline", "E372"];
      if (other in deletion) add(code, `linkDeletion.${other}`);
      if (typeof (deletion[allowed] ?? false) !== "boolean") {
        add("E204", `linkDeletion.${allowed}`, { setting: `linkDeletion.${allowed}`, default: "false" });
      }
      if (!accepts("linkDeletion.deleteDelayMinutes", deletion.deleteDelayMinutes ?? 0)) {
        add("E373", "linkDeletion.deleteDelayMinutes", { minimum: 0 });
      }
    }

    const randomised = (config) => allSurveys(config).filter(({ survey }) => survey.randomisation);

    function checkProbabilities(config, add) {
      const count = conditionCount(config);
      for (const { survey, path } of randomised(config)) {
        const { probability } = survey.randomisation;
        const where = [...path, "randomisation", "probability"];
        if (Array.isArray(probability) && probability.length !== count) {
          add("E329", where, { given: probability.length, count }, survey.name);
        } else if (!asList(probability).every((value) => accepts("randomisation.probability", value))) add("E330", where, {}, survey.name);
      }
    }

    function checkGeneral(config, add) {
      for (const name of data.switches) {
        if (typeof (config[name] ?? false) !== "boolean") add("E204", name, { setting: name, default: "false" });
      }
      const [start, end] = [config.subscription_start_date, config.subscription_deadline];
      const minutes = (value) => moment(value.split(" ")[0]) + parseTime(value.split(" ")[1]);
      if (accepts("subscription_start_date", start) && accepts("subscription_deadline", end) && minutes(start) > minutes(end)) {
        add("E401", "subscription_deadline");
      }
      if (config.problemReports !== undefined && config.help?.helpEnabled === false) add("E404", "problemReports");
      for (const name of ["maxParticipants", "maxSendDelayMinutes", "participantNumberStart", "participantNumberPrefix", "randomisationSeed"]) {
        if (config[name] !== undefined && !accepts(name, config[name])) add(data.rules[name].code, name);
      }
    }

    function checkSurveys(config, add) {
      const { start, daily, end } = config.surveys;
      if (!start.length) add("E411", "surveys.start");
      if (!daily.length && !end.length) add("E412", "surveys");
      const seen = {};
      for (const { survey, section, path } of allSurveys(config)) {
        if (survey.name in seen) {
          add("E413", [...path, "name"], { name: survey.name, first: seen[survey.name], second: `surveys.${section}` });
        }
        seen[survey.name] ??= `surveys.${section}`;
      }
      const command = daily.filter((survey) => survey.surveyCommand).map((survey) => survey.name);
      if (command.length > 1) add("E414", "surveys.daily", { names: command.join(", ") });
    }

    function checkUrls(config, add) {
      const surveys = allSurveys(config).map((entry) => ({ ...entry, urls: urlsOf(config, entry.survey) }));
      const urls = surveys.flatMap((entry) => entry.urls);
      const template = config.urlTemplate;
      const lists = surveys.filter((entry) => entry.urls.length > 1);

      if (config.conditions) {
        const { count } = config.conditions;
        lists.filter((entry) => entry.urls.length !== count).forEach(({ survey, path, urls: { length } }) =>
          add("E421", [...path, "url"], { name: survey.name, given: length, count }));
      } else if (new Set(lists.map((entry) => entry.urls.length)).size > 1) {
        add("E423", "surveys", { details: lists.map((entry) => `'${entry.survey.name}': ${entry.urls.length}`).join(", ") });
      }

      if (template !== undefined && !template.includes("{survey}")) {
        const names = surveys.filter((entry) => entry.urls.length === 1 && entry.urls[0] === template).map((entry) => entry.survey.name);
        if (names.length > 1) add("E424", "urlTemplate", { names: names.join(", ") });
      }
      if (conditionCount(config) === 1 && urls.some((url) => url.includes("{condition}"))) {
        add("E425", pathOfUrl(config, "{condition}"));
      }

      // randomisation within the person
      const draws = surveys.filter((entry) => entry.survey.randomisation);
      const alternatives = surveys.filter((entry) => entry.section === "alternative");
      const names = alternatives.map((entry) => entry.survey.name);
      const used = draws.map((entry) => entry.survey.randomisation.alternative);
      for (const { survey, path } of draws) {
        const { mode, alternative } = survey.randomisation;
        if (mode === "choose" && !names.includes(alternative)) {
          add("E431", [...path, "randomisation", "alternative"], { name: survey.name, alternative });
        }
      }
      alternatives.filter((entry) => !used.includes(entry.survey.name)).forEach(({ survey, path }) =>
        add("E432", path, { name: survey.name }));
      for (const { survey, path, urls: links } of draws) {
        if (survey.randomisation.mode === "parameter_only") {
          links.filter((url) => !url.includes("{within}")).forEach((url) => add("E433", [...path, "url"], { name: survey.name, url }));
        }
      }
      const drawn = [...draws, ...alternatives];
      for (const entry of surveys) {
        for (const placeholder of ["{within}", "{probability}"]) {
          const shared = drawn.length && entry.urls.length === 1 && entry.urls[0] === template;
          if (!drawn.includes(entry) && !shared && entry.urls.some((url) => url.includes(placeholder))) {
            add("E434", [...entry.path, "url"], { name: entry.survey.name, placeholder });
          }
        }
      }
    }

    function pathOfUrl(config, text) {
      if (config.urlTemplate?.includes(text)) return ["urlTemplate"];
      return [...allSurveys(config).find(({ survey }) => urlsOf(config, survey).some((url) => url.includes(text))).path, "url"];
    }

    const scheduled = (config) => allSurveys(config).filter(({ section }) => section === "daily" || section === "end");

    /** Shortest time between two dates if the random shift can change their order, or null */
    function overtaking(schedule) {
      const shift = schedule.randomTimeShiftMinutes ?? 0;
      if (!shift) return null;
      const { weekdays, countOnlyMatchingDays, ...everyDay } = schedule;
      const times = dateTimes(everyDay, examplePerson());
      const gap = Math.min(...times.slice(1).map((time, index) => time - times[index]));
      return Number.isFinite(gap) && shift > largestShift(gap) ? gap : null;
    }

    const largestShift = (gap) => Math.max(Math.floor((gap - 1) / 2), 0);

    function checkSchedules(config, add) {
      const setting = "randomTimeShiftMinutes";
      for (const { survey, path } of scheduled(config)) {
        const { schedule } = survey;
        if (schedule.weekdays === undefined && !schedule.delayMinutesAfterWorkStart) continue;
        const where = [...path, "schedule", setting];
        const shift = schedule[setting] ?? 0;
        const gap = overtaking(schedule);
        if (gap !== null) add("E441", where, { shift, gap, maximum: largestShift(gap) }, survey.name);
        const time = (schedule.times ?? []).map(parseTime).sort((a, b) => a - b).find((value) => value < shift || value + shift >= DAY);
        const delays = ["delayMinutesAfterWorkStart", "delayMinutesAfterWakeup"].find((key) => Math.min(...(schedule[key] ?? [])) < shift);
        if (time !== undefined) add("E442", where, { shift, time: `${two(Math.floor(time / 60))}:${two(time % 60)}` }, survey.name);
        else if (delays) add("E443", where, { shift, setting: delays, delay: Math.min(...schedule[delays]) }, survey.name);
      }
      const names = config.texts?.weekday_names;
      if (names !== undefined && scheduled(config).some(({ survey }) => survey.schedule.weekdays === "workingDays")
        && names.split(",").filter((name) => name.trim()).length !== 7) add("E218", "texts.weekday_names");
    }

    /** A misspelled placeholder as [written, right one], or null. Compares like get_close_matches of Python. */
    function misspelled(url) {
      const rest = data.placeholders.reduce((text, placeholder) => text.replaceAll(placeholder, ""), url);
      for (const candidate of rest.match(/\{[^{}/?&=#]*\}?|[^{}/?&=#]*\}/g) ?? []) {
        const written = candidate.replace(/^[{} ]+|[{} ]+$/g, "").toLowerCase();
        for (const placeholder of data.placeholders) {
          const word = placeholder.slice(1, -1);
          if (written.startsWith(word) || similarity(word, written) >= (word.length > 10 ? 0.6 : 0.75)) return [candidate, placeholder];
        }
      }
      return null;
    }

    /** SequenceMatcher.ratio() of Python: how many characters are in blocks that both texts have */
    function similarity(a, b) {
      const matches = (alo, ahi, blo, bhi) => {
        let best = [alo, blo, 0];
        for (let i = alo; i < ahi; i += 1) {
          for (let j = blo; j < bhi; j += 1) {
            let size = 0;
            while (i + size < ahi && j + size < bhi && a[i + size] === b[j + size]) size += 1;
            if (size > best[2]) best = [i, j, size];
          }
        }
        const [i, j, size] = best;
        return size ? size + matches(alo, i, blo, j) + matches(i + size, ahi, j + size, bhi) : 0;
      };
      return a.length + b.length ? (2 * matches(0, a.length, 0, b.length)) / (a.length + b.length) : 1;
    }

    function checkNumbers(config, add) {
      const urls = [...new Set(allSurveys(config).flatMap(({ survey }) => urlsOf(config, survey)))];
      const wrong = urls.map((url) => [url, misspelled(url)]).filter(([, found]) => found);
      wrong.forEach(([url, [written, placeholder]]) => add("E451", pathOfUrl(config, url), { url, written, placeholder }));
      if (!urls.some((url) => url.includes("{participant}"))) return;
      const digits = config.participantNumberDigits;
      const minimum = config.participantNumberStart === undefined ? 1 : 0;
      if (digits !== undefined && !accepts("participantNumberDigits", digits, { minimum })) {
        add("E213", "participantNumberDigits", { maximum: data.rules.participantNumberDigits.maximum });
      }
      urls.filter((url) => !url.includes("{participant}") && !misspelled(url)).forEach((url) =>
        add("E453", pathOfUrl(config, url), { url }));
    }

    /** The bot has two more warnings, about links that overlap and end surveys that come too early. */
    function checkWarnings(config, add) {
      const limit = data.limits.deleteMinutes;
      for (const { survey, path } of allSurveys(config)) {
        if (survey.linkDeletion?.deleteDelayMinutes >= limit) {
          add("W201", [...path, "linkDeletion", "deleteDelayMinutes"], { limit }, survey.name);
        }
      }
      for (const { survey, path } of scheduled(config)) {
        const gap = overtaking(survey.schedule);
        if (gap !== null) {
          add("W301", [...path, "schedule", "randomTimeShiftMinutes"],
            { shift: survey.schedule.randomTimeShiftMinutes, gap, maximum: largestShift(gap) }, survey.name);
        }
      }
      const entries = allSurveys(config).filter(({ section }) => section !== "start");
      const without = entries.filter(({ survey }) => urlsOf(config, survey).some((url) => !url.includes("{prompt}")));
      if (without.length && entries.some(({ survey }) => urlsOf(config, survey).some((url) => url.includes("{prompt}")))) {
        add("W303", "surveys", { names: without.map(({ survey }) => `'${survey.name}'`).join(", ") });
      }
      if (config.randomisationSeed !== undefined) add("W304", "randomisationSeed");
      if (config.participantChanges?.wakeupTime && !scheduled(config).some(({ survey }) => "delayMinutesAfterWakeup" in survey.schedule)) {
        add("W305", "participantChanges.wakeupTime");
      }
      if (config.participantChanges?.workingDays && !scheduled(config).some(({ survey }) => survey.schedule.weekdays === "workingDays")) {
        add("W306", "participantChanges.workingDays");
      }
      if (config.participantChanges?.workStart && !scheduled(config).some(({ survey }) => "delayMinutesAfterWorkStart" in survey.schedule)) {
        add("W307", "participantChanges.workStart");
      }
      const excluded = config.excludedDates;
      if (excluded && !excluded.message?.trim()) {
        if ((excluded.messageDaysBefore ?? 1) !== 1) add("W308", "excludedDates.messageDaysBefore", { setting: "messageDaysBefore" });
        if ("messageTime" in excluded) add("W308", "excludedDates.messageTime", { setting: "messageTime" });
      }
    }

    /** The message for a problem, like ConfigProblem.describe */
    function describe(problem, language) {
      const values = { ...problem.values };
      if ("line" in values) values.position = values.line ? ` (${data.lineWord[language].replace("%line%", values.line)})` : "";
      if ("placeholder" in values) values.meaning = data.placeholderMeaning[language][values.placeholder] ?? "";
      const fill = (text) => text.replace(/%(\w+)%/g, (_, name) => String(values[name]));
      const text = data.messages[problem.code][language];
      return { problem: fill(text.problem).replace(/^./, (first) => first.toUpperCase()), fix: fill(text.fix) };
    }

    return {
      accepts, allSurveys, asList, check, conditionCount, dateTimes, describe, firstCondition, forFile, formatMoment,
      link, moment, parseDays, parseTime, parseWeekdays, participantNumber, read, timeline, urlsOf, weekday, write,
    };
  },
};

if (typeof module !== "undefined") module.exports = ConfigWizard;
