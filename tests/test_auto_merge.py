"""reference/auto-merge.yml（自動マージのひな形）のテスト。

ひな形の `run: |` の中身を文字列で取り出し、判定の関数と、偽の gh を使った実行を確かめる。
"""
import copy
import json
import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "reference" / "auto-merge.yml"

SHA = "a" * 40
REPO = "owner/repo"
MARK = "claude-review/low-risk"


def _template() -> str:
    return TEMPLATE.read_text(encoding="utf-8")


def _script() -> str:
    """ひな形の最後のステップの `run: |` の中身。"""
    lines = _template().splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == "run: |")
    indent = len(lines[start]) - len(lines[start].lstrip())
    body = []
    for line in lines[start + 1:]:
        if line.strip() and len(line) - len(line.lstrip()) <= indent:
            break
        body.append(line)
    return textwrap.dedent("\n".join(body)) + "\n"


@pytest.fixture(scope="module")
def judge():
    namespace = {"__name__": "auto_merge"}
    exec(compile(_script(), "auto-merge", "exec"), namespace)  # noqa: S102
    return namespace


# --- 場所 ---

@pytest.mark.parametrize("path", [
    "README.md", "README.ja.md", "CHANGELOG.md", "docs/a.md", "docs/img/a.png",
    "docs/a.jpg", "docs/a.jpeg", "docs/a.gif", "docs/a.webp",
])
def test_path_allowed(judge, path):
    assert judge["path_allowed"](path) is True


@pytest.mark.parametrize("path", [
    "docs/spec/a.md", "docs/adr/0001-a.md", "docs/plans/a.md", "docs/superpowers/a.md",
    "docs/SPEC/a.md", "Docs/spec/a.md",
    "docs/CLAUDE.md", "docs/claude.md", "docs/CLAUDE.local.md", "docs/AGENTS.md",
    "docs/GEMINI.md", "docs/x/SKILL.md", "docs/REVIEW.md", "CLAUDE.md",
    "docs/.hidden/a.md", ".github/a.md",
    "src/a.py", "src/README.md", "docs/a.svg", "docs/a.MD", "Docs/a.md", "readme.md",
    "README.md/a.py", "README.py", "LICENSE.md", "docs",
    "docs/../src/a.md", "docs//a.md", "/docs/a.md", "docs\\a.md", "docs/..\\src\\a.md", "",
])
def test_path_blocked(judge, path):
    assert judge["path_allowed"](path) is False


# --- 条件 ---

def _case() -> dict:
    """すべての条件を満たす例。"""
    return {
        "pr": {
            "number": 7,
            "state": "open",
            "draft": False,
            "changed_files": 1,
            "user": {"login": "owner"},
            "base": {"ref": "main", "repo": {"full_name": REPO, "default_branch": "main"}},
            "head": {"sha": SHA, "repo": {"full_name": REPO}},
        },
        "files": [{"filename": "docs/a.md", "status": "modified"}],
        "statuses": [{"context": MARK, "state": "success", "creator": {"login": "owner"}}],
        "check_runs": [{"name": "pytest", "status": "completed", "conclusion": "success"}],
        "workflow_runs": [
            {"id": 1, "name": "test", "event": "pull_request", "status": "completed", "conclusion": "success"},
        ],
    }


def _blockers(judge, case) -> list[str]:
    return judge["blockers"](
        case["pr"], case["files"], case["statuses"], case["check_runs"],
        case["workflow_runs"], "owner", "test",
    )


def test_no_blockers(judge):
    assert _blockers(judge, _case()) == []


def _set(*keys, value):
    def change(case):
        target = case
        for key in keys[:-1]:
            target = target[key]
        target[keys[-1]] = value
    return change


def _add_file(filename, **extra):
    def change(case):
        case["files"].append({"filename": filename, "status": "modified", **extra})
        case["pr"]["changed_files"] += 1
    return change


def _newer_status(state, context=MARK, login="owner"):
    """一覧は新しい順なので、先頭に足す。"""
    def change(case):
        case["statuses"].insert(0, {"context": context, "state": state, "creator": {"login": login}})
    return change


def _other_run(status, conclusion):
    """テストではないワークフローの実行。check_runs には現れない想定。"""
    def change(case):
        case["workflow_runs"].append(
            {"id": 9, "name": "lint", "event": "push", "status": status, "conclusion": conclusion},
        )
    return change


def _newer_run(**fields):
    def change(case):
        case["workflow_runs"].insert(0, {**case["workflow_runs"][0], "id": 2, **fields})
    return change


@pytest.mark.parametrize("change", [
    pytest.param(_set("pr", "state", value="closed"), id="閉じた PR"),
    pytest.param(_set("pr", "draft", value=True), id="下書き"),
    pytest.param(_set("pr", "base", "ref", value="dev"), id="別の宛先"),
    pytest.param(_set("pr", "user", "login", value="other"), id="別の作成者"),
    pytest.param(_set("pr", "head", "repo", "full_name", value="other/repo"), id="fork"),
    pytest.param(_set("pr", "head", "repo", value=None), id="削除された fork"),
    pytest.param(_set("statuses", value=[]), id="印なし"),
    pytest.param(_set("statuses", 0, "context", value="other/mark"), id="別の名前の印"),
    pytest.param(_set("statuses", 0, "creator", "login", value="other"), id="印が別の人"),
    pytest.param(_set("statuses", 0, "creator", value=None), id="印の付けた人が不明"),
    pytest.param(_newer_status("failure"), id="最新の印が失敗"),
    pytest.param(_newer_status("success", login="other"), id="最新の印が別の人"),
    pytest.param(_newer_status("pending", context="ci/other"), id="ほかのステータスが実行中"),
    pytest.param(_newer_status("failure", context="ci/other"), id="ほかのステータスが失敗"),
    pytest.param(_set("workflow_runs", value=[]), id="テストが未実行"),
    pytest.param(_set("workflow_runs", 0, "conclusion", value="failure"), id="テストが失敗"),
    pytest.param(_set("workflow_runs", 0, "conclusion", value="skipped"), id="テストがスキップ"),
    pytest.param(_set("workflow_runs", 0, "name", value="lint"), id="テストの名前が違う"),
    pytest.param(_set("workflow_runs", 0, "event", value="push"), id="テストが PR の実行でない"),
    pytest.param(_newer_run(status="in_progress", conclusion=None), id="最新のテストが実行中"),
    pytest.param(_newer_run(conclusion="failure"), id="最新のテストが失敗"),
    *[
        pytest.param(_other_run(status, None), id=f"ほかのワークフローが {status}")
        for status in ("queued", "waiting", "in_progress")
    ],
    *[
        pytest.param(_other_run("completed", conclusion), id=f"ほかのワークフローが {conclusion}")
        for conclusion in ("startup_failure", "action_required", "failure")
    ],
    pytest.param(
        lambda case: case["workflow_runs"].append({**case["workflow_runs"][0], "id": 0, "conclusion": "failure"}),
        id="古いテストの失敗",
    ),
    # 全件の判定では止まらないので、id が最大の実行を「最新」に選んでいることを確かめられる
    pytest.param(
        lambda case: case["workflow_runs"].append({**case["workflow_runs"][0], "id": 2, "conclusion": "skipped"}),
        id="末尾にある最新のテストがスキップ",
    ),
    pytest.param(_newer_run(conclusion="skipped"), id="先頭にある最新のテストがスキップ"),
    pytest.param(_set("check_runs", 0, "conclusion", value="failure"), id="ほかの検査が失敗"),
    pytest.param(_set("check_runs", 0, "conclusion", value="cancelled"), id="ほかの検査が取り消し"),
    pytest.param(_set("check_runs", 0, "status", value="in_progress"), id="ほかの検査が実行中"),
    pytest.param(_add_file("src/a.py"), id="文書とコードの混在"),
    pytest.param(
        _set("files", 0, value={"filename": "docs/a.md", "status": "renamed", "previous_filename": "src/a.py"}),
        id="コードから文書への改名",
    ),
    pytest.param(
        _set("files", 0, value={"filename": "src/a.py", "status": "renamed", "previous_filename": "docs/a.md"}),
        id="文書からコードへの改名",
    ),
    pytest.param(_set("pr", "changed_files", value=2), id="ファイル数の不一致"),
    pytest.param(lambda case: (case["files"].clear(), case["pr"].update(changed_files=0)), id="変更なし"),
])
def test_one_change_blocks(judge, change):
    case = _case()
    change(case)
    assert _blockers(judge, case) != []


@pytest.mark.parametrize("change", [
    pytest.param(_set("check_runs", 0, "conclusion", value="skipped"), id="ほかの検査がスキップ"),
    pytest.param(_set("check_runs", 0, "conclusion", value="neutral"), id="ほかの検査が neutral"),
    pytest.param(
        lambda case: case["statuses"].append({"context": MARK, "state": "failure", "creator": {"login": "owner"}}),
        id="古い印の失敗",
    ),
    pytest.param(_other_run("completed", "skipped"), id="ほかのワークフローがスキップ"),
    pytest.param(_other_run("completed", "neutral"), id="ほかのワークフローが neutral"),
])
def test_allowed_variations(judge, change):
    case = _case()
    change(case)
    assert _blockers(judge, case) == []


# --- main（偽の gh） ---

FAKE_GH = '''\
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
data = json.loads(Path(os.environ["FAKE_GH_DATA"]).read_text(encoding="utf-8"))
with open(os.environ["FAKE_GH_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps(args) + "\\n")
if args[:2] == ["pr", "merge"]:
    sys.exit(data.get("merge_exit", 0))
if args[:3] != ["api", "--method", "GET"]:
    sys.exit(2)
path = next(a for a in args if a.startswith("repos/"))
if path not in data["api"]:
    sys.exit(1)
body = data["api"][path]
if "raw" in body:
    print(body["raw"])
elif "--paginate" in args and "--slurp" in args:
    print(json.dumps(body["pages"]))
else:
    print(json.dumps(body["pages"][0]))
'''

PULLS = f"repos/{REPO}/commits/{SHA}/pulls"
PR = f"repos/{REPO}/pulls/7"
FILES = f"repos/{REPO}/pulls/7/files"
STATUSES = f"repos/{REPO}/commits/{SHA}/statuses"
CHECKS = f"repos/{REPO}/commits/{SHA}/check-runs"
RUNS = f"repos/{REPO}/actions/runs"


def _api(case) -> dict:
    """パスごとの応答。pages は、ページの並び。"""
    checks = case["check_runs"]
    runs = case["workflow_runs"]
    return {
        PULLS: {"pages": [[{"number": 7, "state": "open", "head": {"sha": SHA}}]]},
        PR: {"pages": [case["pr"]]},
        FILES: {"pages": [case["files"]]},
        STATUSES: {"pages": [case["statuses"]]},
        CHECKS: {"pages": [{"total_count": len(checks), "check_runs": checks}]},
        RUNS: {"pages": [{"total_count": len(runs), "workflow_runs": runs}]},
    }


@pytest.fixture
def run_main(tmp_path):
    """取り出した本体を実行し、(終了コード, 出力, gh の呼び出し) を返す。"""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "fake_gh.py").write_text(FAKE_GH, encoding="utf-8")
    if os.name == "nt":
        (bin_dir / "gh.cmd").write_text(f'@"{sys.executable}" "%~dp0fake_gh.py" %*\r\n', encoding="utf-8")
    else:
        gh = bin_dir / "gh"
        gh.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$(dirname "$0")/fake_gh.py" "$@"\n', encoding="utf-8")
        gh.chmod(0o755)
    script = tmp_path / "auto_merge.py"
    script.write_text(_script(), encoding="utf-8")
    log = tmp_path / "gh.log"

    def run(api, merge_exit=0):
        data = tmp_path / "gh.json"
        data.write_text(json.dumps({"api": api, "merge_exit": merge_exit}), encoding="utf-8")
        # PATH は偽の gh だけにして、本物の gh に届かないようにする
        env = dict(
            os.environ, PATH=str(bin_dir), PYTHONUTF8="1", FAKE_GH_DATA=str(data), FAKE_GH_LOG=str(log),
            GH_REPO=REPO, HEAD_SHA=SHA, TEST_WORKFLOW="test",
        )
        r = subprocess.run(
            [sys.executable, str(script)], env=env, cwd=tmp_path, input=b"",
            capture_output=True, timeout=60, check=False,
        )
        calls = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        return r.returncode, r.stdout.decode("utf-8"), calls

    return run


def _merges(calls) -> list:
    return [c for c in calls if c[:2] == ["pr", "merge"]]


def test_main_merges_checked_commit(run_main):
    rc, _, calls = run_main(_api(_case()))
    assert rc == 0
    assert _merges(calls) == [
        ["pr", "merge", "7", "--repo", REPO, "--squash", "--match-head-commit", SHA],
    ]
    # 実行の一覧はコミットだけで絞る。status などで絞ると、失敗や実行中を取りこぼす
    assert next(c for c in calls if RUNS in c) == [
        "api", "--method", "GET", "--paginate", "--slurp", RUNS, "-f", f"head_sha={SHA}", "-f", "per_page=100",
    ]


def test_main_reads_every_page(run_main):
    case = _case()
    case["pr"]["changed_files"] = 2
    api = _api(case)
    api[FILES] = {"pages": [case["files"], [{"filename": "src/a.py", "status": "added"}]]}
    rc, out, calls = run_main(api)
    assert rc == 0
    assert "src/a.py" in out
    assert _merges(calls) == []


def test_main_skips_with_reason(run_main):
    case = _case()
    case["pr"]["draft"] = True
    rc, out, calls = run_main(_api(case))
    assert rc == 0
    assert "下書き" in out
    assert _merges(calls) == []


@pytest.mark.parametrize("pulls", [
    pytest.param([], id="0件"),
    pytest.param([{"number": 7, "state": "closed", "head": {"sha": SHA}}], id="閉じた PR だけ"),
    pytest.param([{"number": n, "state": "open", "head": {"sha": SHA}} for n in (7, 8)], id="2件"),
    pytest.param([{"number": 7, "state": "open", "head": {"sha": "b" * 40}}], id="先頭が違う"),
])
def test_main_needs_exactly_one_pr(run_main, pulls):
    api = _api(_case())
    api[PULLS] = {"pages": [pulls]}
    rc, _, calls = run_main(api)
    assert rc == 0
    assert _merges(calls) == []


def test_main_head_moved_after_lookup(run_main):
    case = _case()
    case["pr"] = copy.deepcopy(case["pr"])
    case["pr"]["head"]["sha"] = "b" * 40
    rc, _, calls = run_main(_api(case))
    assert rc == 0
    assert _merges(calls) == []


@pytest.mark.parametrize("path", [PULLS, PR, FILES, STATUSES, CHECKS, RUNS])
@pytest.mark.parametrize("body", [
    pytest.param(None, id="gh の失敗"),
    pytest.param({"raw": "<html>"}, id="JSON でない"),
    pytest.param({"pages": [{"message": "Not Found"}]}, id="想定しない辞書"),
    pytest.param({"pages": ["x"]}, id="想定しない文字列"),
])
def test_main_fails_closed(run_main, path, body):
    api = _api(_case())
    if body is None:
        del api[path]
    else:
        api[path] = body
    rc, _, calls = run_main(api)
    assert rc == 1
    assert _merges(calls) == []


def test_main_merge_failure(run_main):
    rc, _, calls = run_main(_api(_case()), merge_exit=1)
    assert rc == 1
    assert len(_merges(calls)) == 1


# --- ひな形 ---

def test_template_triggers():
    on = re.search(r"^on:\n((?:[ #].*\n|\n)+)", _template(), re.MULTILINE).group(1)
    assert re.findall(r"^  (\w+):", on, re.MULTILINE) == ["status", "workflow_run"]
    assert re.search(r"types: \[completed\]", on)


def test_template_test_workflow_name_matches():
    """書き換える2か所は、ひな形では同じ名前にしておく。"""
    watched = re.search(r"^    workflows: \[(.+)\]", _template(), re.MULTILINE).group(1)
    env = re.search(r"^  TEST_WORKFLOW: (.+)$", _template(), re.MULTILINE).group(1)
    assert watched == env


def test_template_job_condition():
    # 空行をはさんでも式は続くので、空行も取り込む
    condition = re.search(r"^    if: >-\n((?:(?:      .*|[ \t]*)\n)+)", _template(), re.MULTILINE).group(1)
    assert " ".join(condition.split()) == (
        "github.event_name == 'workflow_run' || "
        f"(github.event.context == '{MARK}' && github.event.state == 'success')"
    )


def test_template_permissions():
    text = _template()
    # 空行や行頭のコメントをはさんでも対応は続くので、取り込んでから除く
    block = re.search(r"^permissions:\n((?:(?:[ \t#].*)?\n)+)", text, re.MULTILINE).group(1)
    assert [line for line in block.splitlines() if line.strip() and not line.lstrip().startswith("#")] == [
        "  contents: write",
        "  pull-requests: write",
        "  checks: read",
        "  statuses: read",
        "  actions: read",
    ]
    # ジョブの側で権限を足せないようにする
    assert len(re.findall(r"^\s*permissions:", text, re.MULTILINE)) == 1


def test_template_head_sha():
    sha = "${{ github.event.sha || github.event.workflow_run.head_sha }}"
    text = _template()
    assert re.findall(r"^\s*HEAD_SHA: (.+)$", text, re.MULTILINE) == [sha]
    assert re.findall(r"^\s*group: (.+)$", text, re.MULTILINE) == [f"auto-merge-{sha}"]


def test_template_concurrency_on_job():
    """ワークフロー全体に付けると、if で飛ばす実行が、待ちの実行を取り消す。"""
    assert re.findall(r"^( *)concurrency:", _template(), re.MULTILINE) == ["    "]


def test_template_safety():
    text = _template()
    assert not re.search(r"^\s*pull_request(_target)?:", text, re.MULTILINE)
    assert "actions/checkout" not in text
    assert not re.search(r"^\s*(- )?uses:", text, re.MULTILINE)
    assert "${{" not in _script()
    assert len(re.findall(r"^\s*(?:- )?run:", text, re.MULTILINE)) == 1
    assert "cancel-in-progress: false" in text
