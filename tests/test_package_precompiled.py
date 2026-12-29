import importlib.util
import shutil
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest


SCRIPT_PATH = (
    Path(__file__).resolve().parents[1]
    / ".github"
    / "scripts"
    / "package_precompiled.py"
)


@pytest.mark.parametrize("platform, script, starts_with, line_end", [
    ("windows", "Export-Data.bat", b"@echo off\r\n", b"\r\n"),
    ("macos", "Export-Data.command", b"#!/bin/sh\n", b"\n"),
    ("linux", "export-data.sh", b"#!/bin/sh\n", b"\n"),
])
def test_packages_yaml_config_template(tmp_path, monkeypatch, platform, script, starts_with, line_end):
    spec = importlib.util.spec_from_file_location("package_precompiled", SCRIPT_PATH)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    root = tmp_path
    dist_dir = root / "dist"
    executable_dir = dist_dir / "Survey-Bot"
    executable_dir.mkdir(parents=True)
    (executable_dir / "Survey-Bot.exe").write_bytes(b"test executable")

    config_dir = root / "config"
    config_dir.mkdir()
    config_template = 'api_token: "YOUR_TELEGRAM_BOT_TOKEN"\n'
    (config_dir / "config.yml").write_text(config_template, encoding="utf-8")
    (config_dir / "config-wizard.html").write_text("Wizard", encoding="utf-8")

    (root / "packaging").mkdir()
    for name in ("Export-Data.bat", "export-data.sh"):
        shutil.copy2(SCRIPT_PATH.parents[2] / "packaging" / name, root / "packaging" / name)
    (root / "packaging" / "PRECOMPILED-README.txt").write_text(
        "Instructions",
        encoding="utf-8",
    )
    (root / "LICENSE").write_text("License", encoding="utf-8")

    monkeypatch.setattr(module, "ROOT", root)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            str(SCRIPT_PATH),
            "--platform",
            platform,
            "--architecture",
            "x86_64",
        ],
    )

    module.main()

    archive_path = dist_dir / f"Telegram-Survey-Bot-{platform}-x86_64.zip"
    with ZipFile(archive_path) as archive:
        packaged_config = archive.read("Telegram-Survey-Bot/config/config.yml").decode()
        assert packaged_config.splitlines() == config_template.splitlines()
        assert archive.read("Telegram-Survey-Bot/config/config-wizard.html") == b"Wizard"
        assert "Telegram-Survey-Bot/config/config.json" not in archive.namelist()
        # the script for the double-click, with the line endings of the system
        content = archive.read(f"Telegram-Survey-Bot/{script}")
        assert content.startswith(starts_with) and content.count(line_end) == content.count(b"\n")
        assert (b"\r" in content) == (platform == "windows")
        assert len([name for name in archive.namelist() if "xport-" in name]) == 1
