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
    re.search(r'py -c "\n(.*?)\n +" keep keep keep', SKILL, re.DOTALL).group(1)
)
OLD = {
    "model": "opus",
    "autoUpdatesChannel": "latest",
    "env": {"DISABLE_AUTOUPDATER": "1"},
    "permissions": {"defaultMode": "plan"},
}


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
    new = json.loads((home / ".claude/settings.json").read_text(encoding="utf-8"))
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
    assert write(tmp_path, *choices) == expected


def test_新規の今のままはリポジトリの値になる(tmp_path):
    assert write(tmp_path, "keep", "keep", "keep") == (None, "stable", None, "auto")
