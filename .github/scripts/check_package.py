"""
Tries out a precompiled package as a user would: unpacks it, starts the bot, takes part in a small study,
restarts the bot and exports the data with the double-click script.

    python .github/scripts/check_package.py dist/Telegram-Survey-Bot-linux-x64.zip

The program from the package is not changed. A stand-in on this computer plays Telegram: the bot reaches it
through a proxy (HTTPS_PROXY) and trusts its certificate (SSL_CERT_FILE). Only one check talks to the real
Telegram, with a token that does not exist. It needs Python with PyYAML, and openssl.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs
from zipfile import ZipFile

import yaml

IS_WINDOWS = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
PLACEHOLDER_TOKEN = "YOUR_TELEGRAM_BOT_TOKEN"
UNKNOWN_TOKEN = "123456789:" + "A" * 35    # looks right, but belongs to no bot
PERSON = 710000001
START_SECONDS = 90   # the first start can take long, because the system checks the new files


# -----------------------------------------------------------------------------
# The stand-in for Telegram
# -----------------------------------------------------------------------------


class Telegram:
    def __init__(self, folder: Path) -> None:
        self.updates: list[dict] = []
        self.sent: list[str] = []     # text and links of every message of the bot
        self.certificate = folder / "certificate.pem"
        key = folder / "key.pem"
        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=api.telegram.org",
             "-addext", "subjectAltName=DNS:api.telegram.org", "-keyout", str(key), "-out", str(self.certificate)],
            check=True, capture_output=True)
        encryption = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        encryption.load_cert_chain(self.certificate, key)
        telegram = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_: object) -> None:
                pass

            def do_CONNECT(self) -> None:   # the proxy: every connection leads to this stand-in
                self.wfile.write(b"HTTP/1.1 200 OK\r\n\r\n")
                self.connection = encryption.wrap_socket(self.connection, server_side=True)
                self.rfile = self.connection.makefile("rb")
                self.wfile = self.connection.makefile("wb", buffering=0)
                self.handle_one_request()
                self.close_connection = True

            def do_POST(self) -> None:
                data = self.rfile.read(int(self.headers.get("content-length") or 0))
                result = telegram.answer(self.path.rsplit("/", 1)[1], read_form(self.headers["content-type"] or "", data))
                body = json.dumps({"ok": True, "result": result}).encode()
                self.send_response(200)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def handle(self) -> None:
                try:
                    super().handle()
                except OSError:   # the bot was stopped
                    pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.environment = {
            **{name: value for name, value in os.environ.items() if name.upper() != "NO_PROXY"},
            "HTTPS_PROXY": f"http://127.0.0.1:{server.server_address[1]}",
            "SSL_CERT_FILE": str(self.certificate),
        }

    def answer(self, method: str, data: dict[str, str]) -> object:
        if method == "getMe":
            return {"id": 1, "is_bot": True, "first_name": "Bot", "username": "test_bot"}
        if method == "getMyCommands":
            return []
        if method == "getUpdates":
            offset, end = int(data.get("offset", 0)), time.time() + 1
            while time.time() < end:
                news = [update for update in self.updates if update["update_id"] >= offset]
                if news:
                    return news
                time.sleep(0.05)
            return []
        if method == "sendMessage":
            self.sent.append(f"{data['text']} {data.get('reply_markup', '')}")
            return message(len(self.sent), data["text"])
        return True

    def write(self, text: str) -> None:
        """
        A message of the participant.
        """
        number = len(self.updates) + 1
        content = {**message(5000 + number, text), "from": {"id": PERSON, "is_bot": False, "first_name": "Test"}}
        if text.startswith("/"):
            content["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text)}]
        self.updates.append({"update_id": number, "message": content})


def message(number: int, text: str) -> dict:
    return {"message_id": number, "date": int(time.time()), "chat": {"id": PERSON, "type": "private"}, "text": text}


def read_form(content_type: str, data: bytes) -> dict[str, str]:
    if "multipart" in content_type:
        parts = BytesParser().parsebytes(b"content-type: " + content_type.encode() + b"\r\n\r\n" + data).get_payload()
        return {part.get_param("name", header="content-disposition"):
                part.get_payload(decode=True).decode("utf-8", "replace") for part in parts}
    return {name: values[0] for name, values in parse_qs(data.decode()).items()}


# -----------------------------------------------------------------------------
# The bot
# -----------------------------------------------------------------------------


class Bot:
    """
    The program from the package. On Linux and macOS, it runs in a terminal, so its console is checked, too.
    """

    def __init__(self, folder: Path, environment: dict[str, str]) -> None:
        self.output = ""
        self._terminal = None
        command = [str(folder / ("Survey-Bot.exe" if IS_WINDOWS else "Survey-Bot"))]
        if IS_WINDOWS:
            self.process = subprocess.Popen(command, cwd=folder, env=environment, stdin=subprocess.DEVNULL,
                                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            source = self.process.stdout.fileno()
        else:
            import fcntl
            import pty
            import struct
            import termios

            self._terminal, inner = pty.openpty()
            fcntl.ioctl(inner, termios.TIOCSWINSZ, struct.pack("HHHH", 50, 200, 0, 0))   # rows, columns
            self.process = subprocess.Popen(command, cwd=folder, env={**environment, "TERM": "xterm-256color"},
                                            stdin=inner, stdout=inner, stderr=inner, start_new_session=True)
            os.close(inner)
            source = self._terminal
        threading.Thread(target=self._read, args=(source,), daemon=True).start()

    def _read(self, source: int) -> None:
        while True:
            try:
                data = os.read(source, 65536)
            except OSError:   # Linux: the program has ended
                return
            if not data:
                return
            text = data.decode("utf-8", "replace")
            self.output += re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text)   # without colours and cursor movements

    @property
    def has_console(self) -> bool:
        return self._terminal is not None

    def press(self, keys: str) -> None:
        os.write(self._terminal, keys.encode())

    def stop(self) -> None:
        if self.process.poll() is None:
            if IS_WINDOWS:
                self.process.kill()
            else:
                import signal
                self.process.send_signal(signal.SIGINT)   # Ctrl + C
        self.process.wait(30)


def wait(condition: Callable[[], object], seconds: float, what: str) -> None:
    end = time.time() + seconds
    while not condition():
        if time.time() > end:
            raise AssertionError(f"{what}: this did not happen within {seconds:.0f} seconds")
        time.sleep(0.1)


# -----------------------------------------------------------------------------
# The checks
# -----------------------------------------------------------------------------


def unpack(package: Path, folder: Path) -> Path:
    if IS_WINDOWS:
        with ZipFile(package) as archive:
            archive.extractall(folder)
    else:   # as in the file manager; ZipFile forgets which files are programs
        subprocess.run(["unzip", "-q", str(package), "-d", str(folder)], check=True)
    return folder / "Telegram-Survey-Bot"


def study(token: str, daily_time: datetime) -> dict:
    today = datetime.now()
    link = "https://example.com/{survey}?id={participant}&prompt={prompt}"
    return {
        "api_token": token,
        "subscription_start_date": f"{today - timedelta(days=1):%Y-%m-%d} 00:00",
        "subscription_deadline": f"{today + timedelta(days=2):%Y-%m-%d} 00:00",
        "urlTemplate": link,
        "analysisExport": {"excel": True},
        "surveys": {
            "start": [{"name": "s01", "message": "START"}],
            "daily": [{"name": "s02", "message": "DAILY",
                       "schedule": {"surveyDays": "0-1", "times": [f"{daily_time:%H:%M}"]}}],
            "end": [{"name": "s03", "message": "END", "schedule": {"surveyDays": [5], "times": ["12:00"]}}],
        },
    }


def check_refused_token(folder: Path, code: str) -> None:
    """
    The bot explains what is wrong with the token and ends.
    """
    bot = Bot(folder, dict(os.environ))
    try:
        wait(lambda: bot.process.poll() is not None, START_SECONDS, "The bot ends because of the token")
        time.sleep(0.5)
        assert bot.process.returncode == 1 and code in bot.output, (
            f"Exit code {bot.process.returncode} instead of 1, or no {code}")
    except AssertionError:
        print(bot.output)
        raise
    finally:
        bot.process.kill()


def check_study(folder: Path, config_file: Path, telegram: Telegram) -> None:
    daily_time = datetime.now() + timedelta(seconds=100)
    config_file.write_text(yaml.safe_dump(study(UNKNOWN_TOKEN, daily_time)), encoding="utf-8")
    bot = Bot(folder, telegram.environment)
    try:
        wait(lambda: "Bot is running" in bot.output, START_SECONDS, "The bot starts")
        done("The bot starts and logs in")

        telegram.write("/help")
        telegram.write("/subscribe")
        wait(lambda: any("/s01?" in text for text in telegram.sent), 20, "The start survey arrives")
        done("/subscribe works, and the start survey arrives")

        if bot.has_console:
            bot.press("p")
            wait(lambda: str(PERSON) in bot.output, 15, "The console shows the participant")
            done("The operator console shows the participant")

        # the planned minute has 60 seconds
        seconds = (daily_time.replace(second=0) - datetime.now()).total_seconds() + 20
        wait(lambda: any("/s02?" in text for text in telegram.sent), max(seconds, 20), "The daily survey arrives")
        done("The daily survey arrives at the planned time")

        bot.stop()
        done("The bot stops")

        bot = Bot(folder, telegram.environment)
        wait(lambda: "open survey dates" in bot.output, START_SECONDS, "The bot asks about the planned surveys")
        if bot.has_console:
            bot.press("y\n")
        wait(lambda: "Bot is running" in bot.output, 30, "The bot starts again")
        done("After a restart, the study goes on")

        check_export(folder, telegram)
    except AssertionError:
        print(bot.output[-6000:], "\n\nMessages of the bot:", *telegram.sent, sep="\n")
        raise
    finally:
        bot.stop()
    log = "\n".join(file.read_text(encoding="utf-8") for file in (folder / "log").glob("*.log"))
    problems = [line for line in log.splitlines() if re.search("ERROR|CRITICAL|Traceback", line)]
    assert not problems, "Errors in the log:\n" + "\n".join(problems)
    done("There are no errors in the log")


def check_export(folder: Path, telegram: Telegram) -> None:
    """
    The double-click script, while the bot is running.
    """
    script = folder / ("Export-Data.bat" if IS_WINDOWS else "Export-Data.command" if IS_MAC else "export-data.sh")
    # started from another folder, like after a double-click
    result = subprocess.run([str(script)], cwd=folder.parent, stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    output = (result.stdout + result.stderr).decode("utf-8", "replace")
    assert result.returncode == 0, f"{script.name} failed:\n{output}"
    with open(folder / "analysis" / "participants.csv", encoding="utf-8-sig", newline="") as file:
        [person] = csv.DictReader(file, delimiter=";")
    [link] = [text for text in telegram.sent if "/s01?" in text]
    assert f"id={person['participant']}&" in link, f"Another participant number in the link: {link}"
    with ZipFile(folder / "analysis" / "study_data.xlsx") as archive:
        assert archive.testzip() is None
    done(f"{script.name} writes the files for the data analysis")


def done(text: str) -> None:
    print(f"OK  {text}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("package", type=Path)
    package = parser.parse_args().package.resolve()

    with tempfile.TemporaryDirectory(prefix="package ü ", ignore_cleanup_errors=True) as temporary:
        folder = unpack(package, Path(temporary))
        config_file = folder / "config" / "config.yml"
        assert PLACEHOLDER_TOKEN in config_file.read_text(encoding="utf-8")
        assert (folder / "config" / "config-wizard.html").is_file()

        check_refused_token(folder, "E112")
        done("Without a token, the bot explains what to do")

        config_file.write_text(yaml.safe_dump(study(UNKNOWN_TOKEN, datetime.now())), encoding="utf-8")
        check_refused_token(folder, "E114")
        done("The bot reaches the real Telegram, which refuses the unknown token")

        for file in (folder / "log").glob("*.log"):   # with the two expected errors
            file.unlink()
        check_study(folder, config_file, Telegram(Path(temporary)))
    print(f"{package.name} works.")


if __name__ == "__main__":
    main()
