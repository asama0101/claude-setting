"""install スキルの settings.json 書き込みコマンドを検査する。"""

import json
import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SKILL = (ROOT / ".claude/skills/install/SKILL.md").read_text(encoding="utf-8")
WRITE = textwrap.dedent(
    re.search(r'py -c "\n(.*?)\n +" keep keep keep keep', SKILL, re.DOTALL).group(1)
)
OLD = {
    "model": "opus",
    "autoUpdatesChannel": "latest",
    "env": {"DISABLE_AUTOUPDATER": "1"},
    "permissions": {"defaultMode": "plan"},
    "remoteControlAtStartup": True,
    "agentPushNotifEnabled": True,
}
PHONE_KEYS = (
    "remoteControlAtStartup",
    "inputNeededNotifEnabled",
    "agentPushNotifEnabled",
)


def write(home, *choices):
    env = {**os.environ, "HOME": str(home), "USERPROFILE": str(home)}
    subprocess.run(
        [sys.executable, "-c", WRITE, *choices],
        cwd=ROOT,
        env=env,
        check=True,
        stdin=subprocess.DEVNULL,
        capture_output=True,
    )
    return json.loads((home / ".claude/settings.json").read_text(encoding="utf-8"))


def picked(new):
    return (
        new.get("model"),
        new.get("autoUpdatesChannel"),
        new["env"].get("DISABLE_AUTOUPDATER"),
        new["permissions"].get("defaultMode"),
    )


@pytest.mark.parametrize(
    ("choices", "expected"),
    [
        (("keep", "keep", "keep"), ("opus", "latest", "1", "plan")),
        (("none", "stable", "auto"), (None, "stable", None, "auto")),
        (("sonnet", "off", "default"), ("sonnet", None, "1", "default")),
    ],
)
def test_選んだ値で上書きされる(tmp_path, choices, expected):
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude/settings.json").write_text(json.dumps(OLD), encoding="utf-8")
    assert picked(write(tmp_path, *choices, "keep")) == expected


@pytest.mark.parametrize(
    ("choice", "expected"),
    [
        ("keep", (True, None, True)),
        ("off", (False, False, False)),
        ("remote", (True, False, False)),
        ("push", (True, True, True)),
    ],
)
def test_スマホ連携は選んだ値で上書きされる(tmp_path, choice, expected):
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude/settings.json").write_text(json.dumps(OLD), encoding="utf-8")
    new = write(tmp_path, "keep", "keep", "keep", choice)
    assert tuple(new.get(k) for k in PHONE_KEYS) == expected


def test_新規の今のままはリポジトリの値になる(tmp_path):
    new = write(tmp_path, "keep", "keep", "keep", "keep")
    assert picked(new) == (None, "stable", None, "auto")
    assert tuple(new.get(k) for k in PHONE_KEYS) == (False, False, False)


def test_選ぶ項目だけの違いは同じと判定される(tmp_path):
    check = re.search(r'py -c "(import json,os;p=.*)"\n', SKILL).group(1)
    new = write(tmp_path, "opus", "off", "default", "push")
    env = {**os.environ, "HOME": str(tmp_path), "USERPROFILE": str(tmp_path)}
    env["PYTHONIOENCODING"] = "utf-8"

    def judge():
        done = subprocess.run(
            [sys.executable, "-c", check],
            cwd=ROOT,
            env=env,
            check=True,
            stdin=subprocess.DEVNULL,
            capture_output=True,
        )
        return done.stdout.decode("utf-8").strip()

    assert judge() == "同じ"
    new["language"] = "english"
    (tmp_path / ".claude/settings.json").write_text(json.dumps(new), encoding="utf-8")
    assert judge() == "違いあり"
