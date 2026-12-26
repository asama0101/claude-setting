"""delete_guard: プロジェクトとスクラッチパッドの外への削除を拒否する。"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "hooks"))

import delete_guard

SCRATCH = (Path(tempfile.gettempdir()) / "claude/x/s1/scratchpad").as_posix()


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "build").mkdir(parents=True)
    return root


@pytest.mark.parametrize(
    "command",
    [
        "rm -rf build",
        "rm -f build/*.log 2>/dev/null",
        "cd build && rm -r cache",
        f"rm -rf '{SCRATCH}/work'",
        "find build -name '*.pyc' -delete",
        "git rm a.py",
        "echo 'rm -rf /'",
        "git commit -m \"$(cat <<'EOF'\nrm -rf / の説明\nEOF\n)\"",
        "ls && git status",
    ],
)
def test_中の削除と削除でないコマンドは通す(project, command):
    assert delete_guard.check(command, str(project), str(project)) is None


@pytest.mark.parametrize(
    "command",
    [
        "rm -rf /",
        "rm -rf ~/Documents",
        "rm ../other.txt",
        "rm -rf .",
        "rm -rf .git",
        'rm -rf "$DIR"',
        "cd .. && rm -rf proj",
        'cd "$X"; rm a',
        "ls; rm /c/Windows/x",
        "rm a\nrm /c/x",
        "sudo -n rm /etc/hosts",
        "find / -name x -delete",
        "find build -type f | xargs rm",
        "bash -c 'rm -rf ~'",
        "powershell -c 'Remove-Item -Recurse C:/x'",
        "echo $(rm -rf ~)",
        "echo `rm -rf ~`",
        "rm 'unclosed",
    ],
)
def test_外や判定できない削除は拒否する(project, command):
    assert delete_guard.check(command, str(project), str(project))


def test_hookとして拒否を返す(project):
    data = {
        "tool_name": "Bash",
        "tool_input": {"command": "rm -rf ~"},
        "cwd": str(project),
    }
    result = subprocess.run(
        [sys.executable, str(ROOT / "hooks/delete_guard.py")],
        input=json.dumps(data),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    assert (
        json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"
    )
