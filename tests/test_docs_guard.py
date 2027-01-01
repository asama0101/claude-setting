"""hooks/docs_guard.py のテスト。

SPEC・ADR・実装計画の置き場（A）、台帳の整合（B）、SPEC 更新の確認（C）を、
スクリプトを実際に起動して確かめる。
"""
import json
import subprocess
import sys

import pytest
from conftest import ROOT, denied

SCRIPT = ROOT / "hooks" / "docs_guard.py"


@pytest.fixture
def run(env, tmp_path):
    """docs_guard.py をサブコマンドで起動し、出力の JSON（なければ None）を返す。"""
    env = {k: v for k, v in env.items() if k != "CLAUDE_PROJECT_DIR"}
    env["TMP"] = env["TEMP"] = env["TMPDIR"] = str(tmp_path / "state-tmp")

    def go(sub, payload):
        r = subprocess.run(
            [sys.executable, str(SCRIPT), sub], env=env, capture_output=True, check=False,
            input=json.dumps(payload).encode("utf-8"), timeout=60,
        )
        assert r.returncode == 0, r.stderr.decode("utf-8", errors="replace")
        out = r.stdout.decode("utf-8")
        return SimpleResult(out)
    return go


class SimpleResult:
    def __init__(self, out):
        self.out = out
        self.json = json.loads(out) if out.startswith("{") else None


@pytest.fixture
def proj(tmp_path, git):
    p = tmp_path / "proj"
    p.mkdir()
    git(p, "init", "-b", "main")
    return p


def write(proj, rel, text="x\n"):
    f = proj / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, encoding="utf-8")
    return f


def edit(proj, rel, tool="Write", event="PreToolUse", sid="s1"):
    return {
        "session_id": sid, "cwd": str(proj), "hook_event_name": event, "tool_name": tool,
        "tool_input": {"file_path": str(proj / rel)},
    }


def bash(proj, command):
    return {
        "session_id": "s1", "cwd": str(proj), "hook_event_name": "PreToolUse",
        "tool_name": "Bash", "tool_input": {"command": command},
    }


# --- A. 置き場 ----------------------------------------------------------------


@pytest.mark.parametrize("rel", [
    "docs/superpowers/specs/2026-01-01-x-design.md",
    "docs/superpowers/plans/2026-01-01-x.md",
    "docs/adr/adr-1.md",
    "docs/spec/2026-01-01-login.md",
])
def test_置き場の規則に反する書き込みは拒否する(run, proj, rel):
    reason = denied(run("pre-tool", edit(proj, rel)))
    assert reason and "docs/" in reason


@pytest.mark.parametrize("rel", [
    "docs/adr/0001-use-sqlite.md",
    "docs/spec/login.md",
    "docs/plans/2026-01-01-login.md",
    "docs/plans/archive/2026-01-01-login.md",
    "docs/README.md",
    "src/app.py",
    "docs/superpowers.md",
])
def test_規則に合う書き込みは通す(run, proj, rel):
    assert run("pre-tool", edit(proj, rel)).out == ""


def test_既存のファイルの編集は名前が規則に合わなくても通す(run, proj):
    write(proj, "docs/adr/adr-1.md")
    write(proj, "docs/spec/2026-01-01-login.md")
    assert run("pre-tool", edit(proj, "docs/adr/adr-1.md", tool="Edit")).out == ""
    assert run("pre-tool", edit(proj, "docs/spec/2026-01-01-login.md", tool="Edit")).out == ""


@pytest.mark.parametrize("rel", ["Docs/Superpowers/x.md", "docs/ADR/adr-1.md", "DOCS/spec/2026-01-01-a.md"])
def test_置き場の判定は大文字小文字を区別しない(run, proj, rel):
    assert denied(run("pre-tool", edit(proj, rel)))


@pytest.mark.parametrize("rel", ["docs/adr/diagram.png", "docs/adr/README.md", "docs/adr/template.md"])
def test_ADRの索引と雛形と画像は名前の規則の対象外(run, proj, rel):
    assert run("pre-tool", edit(proj, rel)).out == ""


def test_NotebookEditのnotebook_pathも検査する(run, proj):
    payload = edit(proj, "docs/superpowers/n.ipynb", tool="NotebookEdit")
    payload["tool_input"] = {"notebook_path": str(proj / "docs" / "superpowers" / "n.ipynb")}
    assert denied(run("pre-tool", payload))


def test_プロジェクト外のパスは対象外(run, proj, tmp_path):
    payload = edit(proj, "x.md")
    payload["tool_input"]["file_path"] = str(tmp_path / "other" / "docs" / "superpowers" / "a.md")
    assert run("pre-tool", payload).out == ""


# --- B. 台帳の整合 ------------------------------------------------------------


@pytest.mark.parametrize("command", ["git commit -m x", "git add -A && git commit -m x", "gh pr create --title x"])
def test_台帳に載っていない文書があるとcommitとPR作成を拒否する(run, proj, command):
    write(proj, "docs/README.md", "# 台帳\n- spec/login.md\n")
    write(proj, "docs/spec/login.md")
    write(proj, "docs/adr/0001-a.md")
    reason = denied(run("pre-tool", bash(proj, command)))
    assert reason and "adr/0001-a.md" in reason and "spec/login.md" not in reason


def test_台帳がないと拒否する(run, proj):
    write(proj, "docs/spec/login.md")
    assert "docs/README.md" in denied(run("pre-tool", bash(proj, "git commit -m x")))


def test_台帳に全て載っていれば通す(run, proj):
    write(proj, "docs/README.md", "spec/login.md\nadr/0001-a.md\nplans/p.md\n")
    write(proj, "docs/spec/login.md")
    write(proj, "docs/adr/0001-a.md", "状態: 採用\n")
    write(proj, "docs/plans/p.md", "状態: 進行中\n")
    assert run("pre-tool", bash(proj, "git commit -m x")).out == ""


def test_完了した計画がplansに残っていると拒否する(run, proj):
    write(proj, "docs/README.md", "plans/p.md\n")
    write(proj, "docs/plans/p.md", "# p\n状態: 完了\n")
    assert "archive" in denied(run("pre-tool", bash(proj, "git commit -m x")))


def test_置換済みADRの参照先が実在しないと拒否する(run, proj):
    write(proj, "docs/README.md", "adr/0001-a.md\nadr/0002-b.md\n")
    write(proj, "docs/adr/0001-a.md", "状態: 置換済み（0009-zzz.md）\n")
    write(proj, "docs/adr/0002-b.md", "状態: 採用\n")
    assert "0001-a.md" in denied(run("pre-tool", bash(proj, "git commit -m x")))


def test_置換済みADRの参照先が実在すれば通す(run, proj):
    write(proj, "docs/README.md", "adr/0001-a.md\nadr/0002-b.md\n")
    write(proj, "docs/adr/0001-a.md", "状態: 置換済み（0002-b.md）\n")
    write(proj, "docs/adr/0002-b.md", "状態: 採用\n")
    assert run("pre-tool", bash(proj, "git commit -m x")).out == ""


@pytest.mark.parametrize("rel", [
    "docs/superpowers/specs/2026-01-01-login-design.md",
    "docs/superpowers/plans/2026-01-01-login.md",
])
def test_スキルが既定の置き場に作った文書が残っているとcommitを拒否する(run, proj, rel):
    # スクリプト（Bash 経由）で書いた文書は、書き込みの検査（A）を通り抜ける
    write(proj, rel)
    reason = denied(run("pre-tool", bash(proj, "git commit -m x")))
    assert reason and rel in reason and "docs/spec/" in reason


def test_commit済みの旧文書はスキルの既定の置き場にあっても拒否しない(run, proj, git):
    write(proj, "docs/superpowers/specs/old-design.md")
    git(proj, "add", "-A")
    git(proj, "commit", "-m", "chore: 旧文書")
    assert run("pre-tool", bash(proj, "git commit -m x")).out == ""
    write(proj, "docs/superpowers/specs/new-design.md")
    assert "new-design.md" in denied(run("pre-tool", bash(proj, "git commit -m x")))


@pytest.mark.parametrize("command", [
    "git -C . commit -m x", "git -c a=b commit -m x", "git --no-pager commit -m x",
    "git.exe commit -m x", "gh --repo o/r pr create --title x", "cd d && git commit -m x",
    "GIT_AUTHOR_NAME=a git commit -m x",
])
def test_オプション付きやexe付きのcommitも検査する(run, proj, command):
    write(proj, "docs/spec/login.md")
    assert denied(run("pre-tool", bash(proj, command)))


@pytest.mark.parametrize("command", [
    'echo "git commit"', "git log --grep='git commit'", "git commit-graph write", "git status && ls",
])
def test_commitではないコマンドは検査しない(run, proj, command):
    write(proj, "docs/spec/login.md")
    assert run("pre-tool", bash(proj, command)).out == ""


def test_Gitのリポジトリの外では検査しない(run, tmp_path):
    outside = tmp_path / "outside"
    write(outside, "docs/spec/login.md")
    assert run("pre-tool", bash(outside, "git commit -m x")).out == ""


@pytest.mark.parametrize("state", ["状態：完了", "**状態**: 完了", "状態: 完了"])
def test_状態の書式のゆれを読む(run, proj, state):
    write(proj, "docs/README.md", "plans/p.md\n")
    write(proj, "docs/plans/p.md", f"\ufeff{state}\n")
    assert "archive" in denied(run("pre-tool", bash(proj, "git commit -m x")))


def test_完了予定は完了とみなさない(run, proj):
    write(proj, "docs/README.md", "plans/p.md\n")
    write(proj, "docs/plans/p.md", "状態: 完了予定\n")
    assert run("pre-tool", bash(proj, "git commit -m x")).out == ""


def test_台帳の照合は部分一致で通さない(run, proj):
    write(proj, "docs/README.md", "plans/archive/p.md と spec/login.md.bak\n")
    write(proj, "docs/plans/p.md")
    write(proj, "docs/spec/login.md")
    reason = denied(run("pre-tool", bash(proj, "git commit -m x")))
    assert "docs/plans/p.md" in reason and "docs/spec/login.md" in reason


def test_UTF8でないファイルがあっても他の検査を続ける(run, proj):
    write(proj, "docs/README.md", "plans/q.md\n")
    (proj / "docs" / "plans").mkdir(parents=True)
    (proj / "docs" / "plans" / "q.md").write_bytes("状態: 進行中\n".encode("cp932"))
    write(proj, "docs/spec/login.md")
    assert "spec/login.md" in denied(run("pre-tool", bash(proj, "git commit -m x")))


def test_READMEと雛形は文書として数えない(run, proj):
    write(proj, "docs/README.md", "台帳\n")
    write(proj, "docs/adr/README.md")
    write(proj, "docs/adr/template.md")
    assert run("pre-tool", bash(proj, "git commit -m x")).out == ""


def test_docsの文書置き場がないプロジェクトでは何もしない(run, proj):
    write(proj, "README.md")
    assert run("pre-tool", bash(proj, "git commit -m x")).out == ""


def test_commitとPR作成以外のコマンドは検査しない(run, proj):
    write(proj, "docs/spec/login.md")
    assert run("pre-tool", bash(proj, "git status")).out == ""


# --- C. SPEC 更新の確認 -------------------------------------------------------


def stop(proj, **extra):
    return {"session_id": "s1", "cwd": str(proj), "hook_event_name": "Stop", **extra}


def test_ソースだけ編集してSPECを編集しないとStopで1回だけblockする(run, proj):
    (proj / "docs" / "spec").mkdir(parents=True)
    run("record", edit(proj, "src/app.py", event="PostToolUse"))
    first = run("check", stop(proj))
    assert first.json["decision"] == "block" and "src/app.py" in first.json["reason"]
    assert run("check", stop(proj)).out == ""


def test_SPECを先に編集してからソースを編集してもblockしない(run, proj):
    (proj / "docs" / "spec").mkdir(parents=True)
    run("record", edit(proj, "docs/spec/login.md", event="PostToolUse"))
    run("record", edit(proj, "src/app.py", event="PostToolUse"))
    assert run("check", stop(proj)).out == ""


def test_docs_adrだけがあるプロジェクトでもCは動く(run, proj):
    (proj / "docs" / "adr").mkdir(parents=True)
    run("record", edit(proj, "src/app.py", event="PostToolUse"))
    assert run("check", stop(proj)).json["decision"] == "block"


def test_SPECも編集していればblockしない(run, proj):
    (proj / "docs" / "spec").mkdir(parents=True)
    run("record", edit(proj, "src/app.py", event="PostToolUse"))
    run("record", edit(proj, "docs/spec/login.md", event="PostToolUse"))
    assert run("check", stop(proj)).out == ""


def test_stop_hook_activeのときはblockしない(run, proj):
    (proj / "docs" / "spec").mkdir(parents=True)
    run("record", edit(proj, "src/app.py", event="PostToolUse"))
    assert run("check", stop(proj, stop_hook_active=True)).out == ""


def test_docs_specがないプロジェクトではblockしない(run, proj):
    run("record", edit(proj, "src/app.py", event="PostToolUse"))
    assert run("check", stop(proj)).out == ""


def test_ドキュメントやテストの編集は対象外(run, proj):
    (proj / "docs" / "spec").mkdir(parents=True)
    run("record", edit(proj, "tests/test_a.py", event="PostToolUse"))
    run("record", edit(proj, "README.md", event="PostToolUse"))
    assert run("check", stop(proj)).out == ""


def test_壊れた入力でも終了コード0で何も出さない(env):
    env = {k: v for k, v in env.items() if k != "CLAUDE_PROJECT_DIR"}
    r = subprocess.run(
        [sys.executable, str(SCRIPT), "pre-tool"], env=env, input=b"not json", capture_output=True, check=False,
    )
    assert r.returncode == 0 and r.stdout == b""


# --- A. 置き場（実装計画のグラフ） ----------------------------------------------


HEAD = "| タスク | 担当 | 先に必要なタスク | 完了条件 | 不合格のとき |\n|---|---|---|---|---|\n"
TITLE = "# p Implementation Plan\n"
def table(*rows):
    """(番号, 先に必要なタスク) の組から、グラフの表を作る。"""
    return HEAD + "".join(f"| {n}. 作業 | 実装役 | {need} | テストが通る | {n} に戻す |\n" for n, need in rows)


def tasks(*numbers):
    return "".join(f"\n### Task {n}: 作業\n" for n in numbers)


GRAPH = TITLE + "\n## グラフ\n\n" + table((1, "なし")) + tasks(1)


def plan(proj, content, rel="docs/plans/p.md", tool="Write"):
    payload = edit(proj, rel, tool=tool)
    payload["tool_input"]["content"] = content
    return payload


@pytest.mark.parametrize("content", [
    GRAPH,
    "\ufeff" + GRAPH.replace("\n", "\r\n"),
    TITLE + "\nグラフ: 不要（タスクが1つ）\n",
    TITLE + "\nグラフ：不要(one task)\n",
    TITLE + "\n```x``` を使う\n\n## グラフ\n\n" + table((1, "なし")) + tasks(1),
    TITLE + "\n## グラフ\n\n" + table((1, "なし"), (2, "1"), (3, "1"), (4, "2、3")) + tasks(1, 2, 3, 4),
    TITLE + "\n## グラフ\n\n" + table((1, "なし"), (2, "なし"), (3, "1, 2")) + tasks(1, 2, 3),
])
def test_グラフか理由つきの不要がある計画は通す(run, proj, content):
    assert run("pre-tool", plan(proj, content)).out == ""


@pytest.mark.parametrize("content", [
    TITLE,
    "# p\n\n### Task 1: 調査\n",
    TITLE + "\n## グラフ\n",
    GRAPH.replace(" 不合格のとき |", ""),
    TITLE + "\n## グラフ\n\n## 別の節\n\n" + HEAD,
    TITLE + "\n```markdown\n## グラフ\n\n" + HEAD + "```\n",
    TITLE + "\n~~~\n## グラフ\n\n" + HEAD + "~~~\n",
    TITLE + "\nグラフ: 不要\n",
    TITLE + "\nグラフ: 不要（）\n",
    "# p\n\n```x``` を使う\n\n### Task 1: 調査\n",
])
def test_グラフがない計画の新規作成は拒否する(run, proj, content):
    reason = denied(run("pre-tool", plan(proj, content)))
    assert reason and "グラフ" in reason and "reference/graph-rules.md" in reason


@pytest.mark.parametrize("content", [
    "# まとめ\n\n状態: 進行中\n",
    "# メモ\n\n~~~\n### Task 1: 例\n~~~\n",
    "# メモ\n\n````\n```\n### Task 1: 例\n```\n````\n",
])
def test_実装計画ではない本文はグラフを検査しない(run, proj, content):
    assert run("pre-tool", plan(proj, content)).out == ""


def test_大文字のパスでもグラフを検査する(run, proj):
    assert denied(run("pre-tool", plan(proj, TITLE, rel="Docs/Plans/P.md")))


@pytest.mark.parametrize("rel", [
    "docs/plans/archive/p.md", "docs/plans/README.md", "docs/plans/template.md",
    "docs/plans/p.txt", "docs/spec/p.md",
])
def test_計画ではないファイルはグラフを検査しない(run, proj, rel):
    assert run("pre-tool", plan(proj, TITLE, rel=rel)).out == ""


def test_既存の計画の上書きはグラフを検査しない(run, proj):
    write(proj, "docs/plans/p.md")
    assert run("pre-tool", plan(proj, TITLE)).out == ""


@pytest.mark.parametrize(("rows", "numbers", "word"), [
    ([], [1], "行がありません"),
    ([(1, "なし")], [1, 2], "### Task"),
    ([(1, "なし"), (2, "1")], [1], "### Task"),
    ([(1, "なし"), (1, "なし")], [1], "重複"),
    ([(1, "なし"), (2, "3")], [1, 2], "存在しません"),
    ([(1, "1")], [1], "循環"),
    ([(1, "3"), (2, "1"), (3, "2")], [1, 2, 3], "循環"),
    ([(1, "調査のあと")], [1], "先に必要なタスク"),
    ([("A", "なし")], [1], "番号"),
])
def test_表の中身がおかしい計画の新規作成は拒否する(run, proj, rows, numbers, word):
    content = TITLE + "\n## グラフ\n\n" + table(*rows) + tasks(*numbers)
    reason = denied(run("pre-tool", plan(proj, content)))
    assert reason and word in reason and "reference/graph-rules.md" in reason


# --- commit するリポジトリが、作業フォルダと違うとき ----------------------------


@pytest.fixture
def other(tmp_path, git):
    """台帳に不備がある、別のリポジトリ。"""
    p = tmp_path / "other repo"
    p.mkdir()
    git(p, "init", "-b", "main")
    write(p, "docs/spec/login.md")
    write(p, "docs/README.md", "# docs 台帳\n")
    return p


@pytest.mark.parametrize("command", [
    'cd "{d}" && git commit -m x', 'git -C "{d}" commit -m x', 'D="{d}"; cd "$D" && git commit -m x',
    '(cd "{d}" && git commit -m x)', 'cd "{d}"\ngh pr create --title x', 'cd .. && cd "other repo" && git commit -m x',
    'pushd "{d}" && git commit -m x', 'export D="{d}"; cd "$D" && git commit -m x',
    'A="{d}"; D=$A; cd "$D" && git commit -m x', 'git --work-tree="{d}" commit -m x',
    'if cd "{d}"; then git commit -m x; fi', 'cd "{d}" && ls; cd .. ; cd - && git commit -m x',
    'git -C "{d}" commit -m x && git commit -m y', "cd \"{d}\" && git commit -F - <<'EOF'\nfix: don't\nEOF",
    'git \\\n  -C "{d}" commit -m x',
])
def test_移った先のリポジトリの台帳を検査する(run, proj, other, command):
    assert "spec/login.md" in denied(run("pre-tool", bash(proj, command.format(d=other.as_posix()))))


@pytest.mark.skipif(sys.platform != "win32", reason="/c/ の形のパスは Windows の Git Bash だけ")
def test_GitBashの形のパスでも移った先を検査する(run, proj, other):
    d = other.as_posix()
    assert "spec/login.md" in denied(run("pre-tool", bash(proj, f'cd "/{d[0].lower()}{d[2:]}" && git commit -m x')))


@pytest.mark.parametrize("command", [
    'cd "{d}" && git commit -m x', '(cd "{d}" && git commit -m x)', 'cd "{d}" || exit 1; git commit -m x',
    'cd "{d}" && git add -A && git commit -m x || echo failed', 'cd "{d}" && git commit -m $(date +%s)',
    'cd "{d}" && cd "$UNKNOWN_X"; git commit -m x',
    'pushd "{d}" && git commit -m x', "cat > n.md <<'EOF'\ngit commit -m x\nEOF",
    'git -C "{d}" commit -m "$(cat <<\'EOF\'\nfix: a (b)\nEOF\n)"',
])
def test_作業フォルダの台帳の不備で別のリポジトリのcommitを止めない(run, proj, other, command):
    assert run("pre-tool", bash(other, command.format(d=proj.as_posix()))).out == ""


@pytest.mark.parametrize("command", [
    'cd "{d}" && ls; cd - && git commit -m x', "cat > n.md <<'EOF'\ncd {d}\nEOF\ngit commit -m x",
    "# don't\ngit add .; git commit -m x", 'git add a\\ #1.txt && git commit -m x', "cat > f.md <<'EOF'\ndon't\nEOF\ngit add .&&git commit -m x",
    '(cd "{d}" && ls); git commit -m x', "echo 'a; git add .; git commit -m x", 'cd "$UNKNOWN_X"; git commit -m x',
])
def test_元のフォルダに戻るcommitは_元の台帳を検査する(run, proj, other, command):
    assert "spec/login.md" in denied(run("pre-tool", bash(other, command.format(d=proj.as_posix()))))
