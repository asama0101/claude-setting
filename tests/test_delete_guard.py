"""delete_guard: プロジェクトとスクラッチパッドの外への削除を拒否する。"""

import io
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "hooks"))

import delete_guard
import overwrite_guard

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
        "find build -name '*.pyc' -exec sh -c 'rm \"$1\"' _ {} \\;",
        "rm -rf build/{a,b}",
        "ls | xargs -I{} sh -c 'docker run --rm img {}'",
        "find build \\( -name a -o -name b \\) -delete",
        "cat > f.sh <<'EOF'\nrm -rf /opt/x \\\nEOF",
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
        "rm -rf .*",
        "rm -rf */.git",
        "rm -rf build/*/../../../x",
        "cd .. && rm 2024 >/dev/null",
        "echo a;2>log rm -rf \\\n/c/x",
        "rm -rf \\\n  ~/Documents",
        "ls # memo \\\nrm /c/x",
        "env -u X rm -rf ~",
        "find /c/zz \\( -name a -o -name b \\) -delete",
        "find /c/zz '(' -name a ')' -exec rm {} \\;",
        "bash -c 'find /c/zz \\( -name a \\) -delete'",
        "echo a\\\\; rm /c/x",
        "echo \"\\`rm -rf ~\\`\"",  # 実行されないが、読み違いに備えて拒否のまま
        "find ~ -exec sh -c 'rm \"$1\"' _ {} \\;",
        "ls | xargs -I% sh -c 'rm %'",
        'rm -rf "${HOME}"',
        "rm -rf ${HOME}/out",
        "rm -rf {/c/out,a}",
        "rm -rf build/*$X",
        "ls | xargs sh -c 'rm -rf \"${1}\"' _",
        "find -L ~ -type f -exec sh -c 'rm \"$1\"' _ {} \\;",
        "find ~ -execdir sh -c 'rm -f Thumbs.db' \\;",
        "find . -execdir sh -c 'rm \"$1\"' _ {} \\;",
        "ls | xargs -0I% sh -c 'rm -rf %'",
        "ls | xargs -I% sh -c '/bin/rm -rf %'",
        "find . -exec sh -ce 'rm -rf /c/out' \\;",
        "find . -name sh -exec sh -c 'rm -rf /c/out' \\;",
        "find . -exec sh -c 'echo a' _ {} + -exec sh -c 'rm -rf /c/out' _ {} +",
        "find . -exec sh -c 'rm \"$1\"' _ /c/out \\;",
        "find . \\\n -exec sh -c 'rm -rf \"$(dirname \"$1\")\"' _ {} \\;",
        "bash -c \\\n 'rm -rf $(cat list)'",
        "bash -c \\\n 'cd \"$(cat list)\" && rm -rf build'",
        "timeout -s KILL 5 rm -rf ~",
        "ls | xargs sh -c 'rm -rf ~'",
        "find . -exec sh -c 'rm -rf ~' ;",
        "cd \"$X\" && bash -c 'rm a'",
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


def overwrites(command, project):
    return overwrite_guard.find(command, str(project))


@pytest.fixture
def papers(project):
    """Git で管理していない資料のフォルダ。"""
    (project / "sub").mkdir()
    for name in ("new.txt", "old.txt", "sub/new.txt"):
        (project / name).write_text(name, encoding="utf-8")
    return project


@pytest.mark.parametrize(
    "command",
    [
        "mv new.txt old.txt",
        "mv -f new.txt old.txt",
        "echo a&2>log mv new.txt old.txt",
        "mv new.txt old.txt 2>/dev/null",
        "mv new.txt old.txt 2>&1 | tail -1",
        "mv * sub/",
        "mv sub new.txt sub/",
        "mkdir 2024; mv old.txt 2024/new.txt; mv new.txt 2024 >/dev/null",
        "mv new\\ #1.txt old.txt",
        "rm sub; cp new.txt sub/",
        'mv new.txt "ol"d.txt\'',
        "cp new.txt old.txt",
        "cp -p -- new.txt old.txt",
        "mv new.txt sub",
        "mv new.txt sub/",
        "mv *.txt sub/",
        "cp -t sub new.txt",
        "cp --target-directory=sub new.txt",
        "cd sub && mv ../old.txt new.txt",
        'D=sub; mv new.txt "$D/new.txt"',
        'D=sub; cd "$D" && mv ../old.txt new.txt',
        "(cd sub && mv ../old.txt new.txt)",
        "bash -c 'mv new.txt old.txt'",
        "mv new.txt a.txt && mv old.txt a.txt",
        "for f in *.txt; do mv \"$f\" sub/; done",
        'mv new.txt "$UNKNOWN_DIR_X"',
        "find . -name '*.txt' -exec mv {} sub/ ;",
        "ls *.txt | xargs -I{} cp {} sub/",
        "cp -r sub/. .",
        "powershell -c 'Copy-Item new.txt old.txt'",
        "cmd /c copy new.txt old.txt",
        "mv new.txt \\\n  old.txt",
        "# don't ask\nmv new.txt old.txt",
        "mv new.txt old.txt # sub",
        "ls # memo \\\nmv new.txt old.txt",
        "cd sub && ls; cd - && mv new.txt old.txt",
        "(cd sub); mv new.txt old.txt",
        "pushd sub; popd; mv new.txt old.txt",
        "cd nodir; mv new.txt old.txt",
        "D=sub; cd \"$D\" && bash -c 'mv ../old.txt new.txt'",
        "export D=sub; mv new.txt $D",
        "cp new.txt{,.bak} && cp old.txt new.txt.bak",
        "mv {new,old}.txt",
        "mv *.txt",
        "mv old.txt nodir/x; mv new.txt old.txt",
        "cp old.txt x.txt && mv new.txt old.txt",
        "cp -tsub new.txt",
        "cp -rT build sub && cp -T new.txt old.txt",
        "mv -n -f new.txt old.txt",
        "cp --backup=none new.txt old.txt",
        "cp -S .b new.txt old.txt",
        "mv -n new.txt zz.txt && mv old.txt zz.txt",
        "find . -name '*.txt' -exec sh -c 'mv \"$1\" sub/' _ {} ;",
        "ls *.txt | xargs sh -c 'mv {} sub/'",
        "ls *.txt | xargs cp -t sub",
        "env -u X mv new.txt old.txt",
        "cp -r sub/. . && cp -r sub/. .",
        "ls | while read path; do cp new.txt \"$path\"; done",
        "echo \"$(mv new.txt old.txt)\"",
        "echo `mv new.txt old.txt`",
        "if true; then mv new.txt old.txt; fi",
        "cp new.txt nomatch*/",
        "cp -rT ../proj sub",
        "find . \\( -name 'n*' -o -name 'o*' \\) -exec mv {} sub/ \\;",
        "ls *.txt | xargs -I % mv % sub/",
        "ls *.txt | xargs -IF mv F sub/F",
        "mv f{1..3}.txt sub/",
        "mv sub arch && mv new.txt arch/",
        "cp -r sub arch && cp old.txt arch/new.txt",
        "cp --parents sub/new.txt build",
        "powershell -Command '\n$x=1\nCopy-Item new.txt old.txt -Force\n'",
        "D=nn; if true; then D=sub; fi; mv new.txt $D/",
        "for i in 1; do D=sub; mv new.txt $D/; done",
        "D=sub; if true; then D=nn; fi; mv new.txt $D/",
        "test -f zz && rm old.txt; mv new.txt old.txt",
        "if test -f zz; then rm old.txt; fi; mv new.txt old.txt",
        "for x in 1; do if false; then :; fi; done; if false; then rm old.txt; fi; mv new.txt old.txt",
        "false && { echo; rm old.txt; }; mv new.txt old.txt",
        "mv new.txt $'it\\'s.txt'",
        "mv new.txt 'x`y'",
        "f=build; for f in *.txt; do cp old.txt $f; done",
        "p=build; ls | while read p; do cp new.txt $p; done",
    ],
)
def test_戻せない上書きになる移動とコピーは確認する(papers, command):
    assert overwrites(command, papers)


@pytest.mark.parametrize(
    "command",
    [
        "mv new.txt renamed.txt",
        "mv old.txt sub/",
        "cp new.txt build/",
        "mv -n new.txt old.txt",
        "cp --no-clobber new.txt old.txt",
        "cp --backup=numbered new.txt old.txt",
        "mv old.txt old.bak && mv new.txt old.txt",
        "mkdir x && mv new.txt x/",
        "git commit -m 'mv new.txt old.txt'",
        "echo mv new.txt old.txt",
        "mv new.txt",
        "mkdir -p bk && cp new.txt old.txt bk/",
        "mkdir -p bk && mv *.txt bk",
        "cp new.txt old.txt nodir",
        'git commit -m "use \\`mv\\` and \\$(cp new.txt old.txt)"',
        "echo $'it\\'s' && mv new.txt zz",
        "mv sub arch && mv old.txt arch/",
        "rm old.txt; mv new.txt old.txt",
        "cd sub; cd -; cp new.txt fresh.txt",
        "cd build && bash -c 'cp ../new.txt new.txt'",
        "mkdir bk && mv new.txt bk && mv old.txt bk",
        "mv new.txt zz.txt # old.txt",
        "cp old.txt{,.bak}",
        "mv {new,old}.txt build/",
        "cp new.txt \"$PWD/fresh.txt\"",
        "cp -r sub/. build/",
        "cp new.txt 'x [v1].txt'",
        "rm old.txt && mv new.txt old.txt",
        "rm -rf sub && mkdir sub && cp new.txt sub/",
        "mv sub sub2 && mkdir sub && mv new.txt sub/",
        "mv -f -n new.txt old.txt",
        "cp -n -f new.txt old.txt",
        "cp -b new.txt old.txt",
        "cp new.txt ./new.txt",
        "powershell -c 'Get-Content copy.txt'",
        "powershell -File tools/copy.ps1",
        "cmd /c 'npm run copy'",
        "ls | xargs grep -n cp",
        "git commit -m 'doc: `mv new.txt old.txt`'",
        "cat > a.sh <<'EOF'\nmv new.txt old.txt\nEOF",
    ],
)
def test_上書きにならない移動とコピーは確認しない(papers, command):
    assert overwrites(command, papers) == []


def test_スクラッチパッドへの上書きは確認しない(papers, monkeypatch, tmp_path):
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))
    pad = tmp_path / "claude/x/s1/scratchpad"
    pad.mkdir(parents=True)
    (pad / "a.txt").write_text("a", encoding="utf-8")
    assert overwrites(f'P="{pad.as_posix()}"; cp new.txt "$P/a.txt"', papers) == []


def test_TMPの中と_かっこのある名前のフォルダも見る(papers, monkeypatch, tmp_path):
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))
    (tmp_path / "zz.txt").write_text("a", encoding="utf-8")
    if sys.platform == "win32":
        assert overwrites("cp new.txt /tmp/zz.txt", papers)
    folder = papers / "資料 [2024]"
    folder.mkdir()
    (folder / "new.txt").write_text("a", encoding="utf-8")
    assert overwrites("mv *.txt ../sub/", folder)
    assert overwrites("mv *.txt ../build/", folder) == []
    assert overwrites("cd '資料 [2024]' && mv *.txt ../sub/", papers)


def test_読めないフォルダは確認し_時間の上限で打ち切る(papers, monkeypatch):
    def fail(*args, **kwargs):
        raise PermissionError

    with monkeypatch.context() as m:
        m.setattr(overwrite_guard.os, "walk", fail)
        (papers / "build/sub").mkdir()
        assert overwrites("cp -r sub build/", papers)
    monkeypatch.setattr(overwrite_guard, "GIT_SECONDS", 0)
    assert overwrites("mv new.txt old.txt", papers)


def test_Gitで戻せるファイルの上書きは確認しない(papers):
    def git(*args):
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
            cwd=papers, check=True, capture_output=True,
        )  # fmt: skip

    git("init")
    git("add", "old.txt")
    git("commit", "-m", "x")
    assert overwrites("mv new.txt old.txt", papers) == []
    (papers / "many").mkdir()
    for i in range(400):
        (papers / f"many/{i}.md").write_text("a", encoding="utf-8")
    git("add", "many")
    git("commit", "-m", "x")
    shutil.copytree(papers / "many", papers / "src")
    start = time.monotonic()
    assert overwrites("cp src/* many/", papers) == []
    assert overwrites("cp -r src/. many", papers) == []
    assert time.monotonic() - start < 10
    (papers / "old.txt").write_text("コミットしていない変更", encoding="utf-8")
    assert overwrites("mv new.txt old.txt", papers)
    assert overwrites("mv new.txt sub/new.txt", papers)  # Git に入れていないファイル


@pytest.mark.parametrize(
    "command, decision",
    [("mv new.txt old.txt", "ask"), ("mv new.txt old.txt; rm -rf ~", "deny")],
)
def test_hookとして確認を返し_拒否する削除を優先する(papers, command, decision):
    data = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(papers)}
    result = subprocess.run(
        [sys.executable, str(ROOT / "hooks/delete_guard.py")],
        input=json.dumps(data), capture_output=True, text=True, encoding="utf-8", check=True,
    )  # fmt: skip
    out = json.loads(result.stdout)["hookSpecificOutput"]
    assert out["permissionDecision"] == decision
    assert decision == "deny" or "old.txt" in out["permissionDecisionReason"]


def test_ホームを開いているときは_中の削除も拒否する():
    home = str(Path.home())
    assert delete_guard.check("rm -rf ./Documents", home, home)


@pytest.mark.parametrize(
    "module, name, command, decision",
    [
        (delete_guard, "check", "rm -rf build", "deny"),
        (overwrite_guard, "find", "mv new.txt renamed.txt", "ask"),
    ],
)
def test_判定が例外で落ちても_黙って通さない(
    papers, monkeypatch, capsys, module, name, command, decision
):
    def broken(*_):
        raise RuntimeError("x")

    data = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(papers)}
    monkeypatch.setattr(module, name, broken)
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(json.dumps(data).encode())))
    delete_guard.main()
    out = json.loads(capsys.readouterr().out)["hookSpecificOutput"]
    assert out["permissionDecision"] == decision
