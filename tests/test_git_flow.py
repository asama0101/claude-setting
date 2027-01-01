"""hooks/git_flow.py と、それを登録する settings.json のテスト。"""
import importlib.util
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from conftest import ROOT, SCRIPT, denied, tool_payload


@pytest.fixture(scope="module")
def gf():
    spec = importlib.util.spec_from_file_location("git_flow", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def start_text(result):
    """session-start の出力から (systemMessage, additionalContext) を取り出す。"""
    return result.json["systemMessage"], result.json["hookSpecificOutput"]["additionalContext"]


def edit_in(repo, sid="s1", event="PreToolUse"):
    return tool_payload(repo.path, "Edit", sid, event, file_path=str(repo.path / "README.md"))


def bash_in(repo, command, sid="s1", event="PreToolUse"):
    return tool_payload(repo.path, "Bash", sid, event, command=command)


# --- 受入条件 1: Git 管理外 -------------------------------------------------


@pytest.fixture(params=["通常のフォルダ", ".git の中", "bare リポジトリ"])
def not_work_tree(request, tmp_path, repo):
    if request.param == "通常のフォルダ":
        d = tmp_path / "plain"
        d.mkdir()
        return d
    return repo.path / ".git" if request.param == ".git の中" else repo.bare


@pytest.mark.parametrize("sub", ["session-start", "pre-tool", "post-tool", "stop"])
def test_git管理外では何も出さず終了コード0(sub, not_work_tree, hook):
    payloads = [
        {"session_id": "s", "cwd": str(not_work_tree)},
        tool_payload(not_work_tree, "Bash", command="git commit -m x"),
        tool_payload(not_work_tree, "Bash", command="rm a.txt"),
        tool_payload(not_work_tree, "Edit", file_path=str(not_work_tree / "a.txt")),
    ]
    for payload in payloads:
        r = hook(sub, payload)
        assert (r.rc, r.out, r.err) == (0, "", "")


# --- 受入条件 2: session-start ---------------------------------------------


def test_session_start_ブランチと未コミットとリモート差を2か所に出す(repo, hook, git):
    (repo.path / "new.txt").write_text("x", encoding="utf-8")
    git(repo.path, "commit", "--allow-empty", "-m", "chore: 先行")
    r = hook("session-start", {"session_id": "s", "cwd": str(repo.path)})
    assert r.json["hookSpecificOutput"]["hookEventName"] == "SessionStart"
    for text in start_text(r):
        assert "ブランチ: main / 未コミット: 1件 / リモート差: ahead 1・behind 0" in text


def test_session_start_上流のない作業ブランチは既定ブランチとの差を出す(repo, hook, git):
    git(repo.path, "switch", "-c", "feat/x")
    git(repo.path, "commit", "--allow-empty", "-m", "feat: x")
    r = hook("session-start", {"session_id": "s", "cwd": str(repo.path)})
    for text in start_text(r):
        assert "リモート差: ahead 1・behind 0（上流なし。origin/main と比較）" in text


@pytest.fixture
def silent_remote():
    """接続は受けるが、何も返さないサーバーの URL。"""
    held = []
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(8)
    stop = threading.Event()

    def accept_loop():
        server.settimeout(0.2)
        while not stop.is_set():
            try:
                held.append(server.accept()[0])
            except OSError:
                continue

    thread = threading.Thread(target=accept_loop, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.getsockname()[1]}/r.git"
    stop.set()
    thread.join()
    for c in held:
        c.close()
    server.close()


def test_session_start_リモートが応答しなくても時間内に終わり取得できずと明記する(silent_remote, make_repo, git, env):
    repo = make_repo(remote=None)
    git(repo.path, "remote", "add", "origin", silent_remote)
    started = time.monotonic()
    try:
        r = subprocess.run(
            [sys.executable, str(SCRIPT), "session-start"], env=env, capture_output=True, timeout=30,
            input=json.dumps({"session_id": "s", "cwd": str(repo.path)}).encode("utf-8"), check=False,
        )
    except subprocess.TimeoutExpired:
        pytest.fail("30秒たっても終わらない（git fetch の子プロセスがパイプを握っている）")
    assert time.monotonic() - started < 15
    assert "取得できず" in json.loads(r.stdout.decode("utf-8"))["systemMessage"]


@pytest.mark.skipif(os.name != "nt", reason="taskkill は Windows だけ")
def test_taskkillが使えなくても_fetchは時間内にFalseを返す(silent_remote, make_repo, git, gf, monkeypatch):
    repo = make_repo(remote=None)
    git(repo.path, "remote", "add", "origin", silent_remote)
    monkeypatch.setattr(gf, "FETCH_TIMEOUT", 1)

    def no_taskkill(*args, **kwargs):
        raise FileNotFoundError("taskkill")

    monkeypatch.setattr(gf.subprocess, "run", no_taskkill)
    started = time.monotonic()
    assert gf.fetch(str(repo.path)) is False
    assert time.monotonic() - started < 10


def test_session_start_リモートがなければ差を出さない(make_repo, hook):
    repo = make_repo(remote=None)
    r = hook("session-start", {"session_id": "s", "cwd": str(repo.path)})
    for text in start_text(r):
        assert "ブランチ: main / 未コミット: 0件" in text
        assert "リモート差" not in text


def test_session_start_fetchできないときは取得できずと明記して前回の差を出す(repo, hook):
    for p in repo.bare.rglob("*"):
        p.chmod(0o700)  # Windows は読み取り専用のファイルを消せない
    shutil.rmtree(repo.bare)
    r = hook("session-start", {"session_id": "s", "cwd": str(repo.path)})
    for text in start_text(r):
        assert "取得できず" in text
        assert "ahead 0・behind 0" in text


@pytest.mark.parametrize(
    ("tag", "subject", "expected"),
    [
        ("v0.1.0", "feat: 機能", "最新タグ v0.1.0 より 1 コミット新しい。リリース未作成"),
        ("v0.1.0", "docs: 文書だけ", None),
        (None, "feat: 機能", None),
    ],
    ids=["feat はリリース未作成を出す", "docs だけなら出さない", "タグがなければ出さない"],
)
def test_session_start_未リリースの1行(tag, subject, expected, repo, hook, git):
    if tag:
        git(repo.path, "tag", tag)
    git(repo.path, "commit", "--allow-empty", "-m", subject)
    git(repo.path, "push", "origin", "main")
    r = hook("session-start", {"session_id": "s", "cwd": str(repo.path)})
    for text in start_text(r):
        assert ("リリース未作成" in text) == (expected is not None)
        if expected:
            assert expected in text


def merged_branch(repo, git, env, head_matches=True):
    """push 済みの作業ブランチ feat/x を作り、その PR がマージ済みだと偽の gh に答えさせる。"""
    git(repo.path, "switch", "-c", "feat/x")
    git(repo.path, "commit", "--allow-empty", "-m", "feat: x")
    git(repo.path, "push", "-u", "origin", "feat/x")
    head = git(repo.path, "rev-parse", "HEAD") if head_matches else "0" * 40
    env["FAKE_GH_PR_LIST"] = json.dumps([{"number": 12, "headRefOid": head}])


def test_session_start_作業ブランチのprがマージ済みなら削除に進めると知らせる(repo, hook, git, env):
    merged_branch(repo, git, env)
    r = hook("session-start", {"session_id": "s", "cwd": str(repo.path)})
    for text in start_text(r):
        assert "PR #12 はマージ済み" in text
        assert "作業ブランチを削除するとき" in text


@pytest.mark.parametrize("case", ["先頭が違う", "PRなし", "既定ブランチ上"])
def test_session_start_マージ済みの案内を出さない条件(case, repo, hook, git, env):
    merged_branch(repo, git, env, head_matches=case != "先頭が違う")
    if case == "PRなし":
        env["FAKE_GH_PR_LIST"] = "[]"
    if case == "既定ブランチ上":
        git(repo.path, "switch", "main")
    r = hook("session-start", {"session_id": "s", "cwd": str(repo.path)})
    for text in start_text(r):
        assert "マージ済み" not in text


@pytest.mark.parametrize("output", ["{}", '{"a": 1}', "[1]", "not json", '[{"headRefOid": "x"}]', "null"])
def test_ghの出力が不正でもマージ済みの案内を出さず_他の案内は出す(output, repo, hook, git, env):
    merged_branch(repo, git, env)
    env["FAKE_GH_PR_LIST"] = output
    r = hook("session-start", {"session_id": "s", "cwd": str(repo.path)})
    assert r.err == ""
    for text in start_text(r):
        assert "ブランチ: feat/x" in text
        assert "マージ済み" not in text


def test_session_start_numberのない要素は読み飛ばし後ろの一致する要素を使う(repo, hook, git, env):
    merged_branch(repo, git, env)
    head = git(repo.path, "rev-parse", "HEAD")
    env["FAKE_GH_PR_LIST"] = json.dumps([{"headRefOid": head}, {"number": 12, "headRefOid": head}])
    r = hook("session-start", {"session_id": "s", "cwd": str(repo.path)})
    for text in start_text(r):
        assert "PR #12 はマージ済み" in text


def test_session_start_numberのない一致要素だけなら案内を出さない(repo, hook, git, env):
    merged_branch(repo, git, env)
    env["FAKE_GH_PR_LIST"] = json.dumps([{"headRefOid": git(repo.path, "rev-parse", "HEAD")}])
    r = hook("session-start", {"session_id": "s", "cwd": str(repo.path)})
    assert r.err == ""
    for text in start_text(r):
        assert "マージ済み" not in text


def test_session_start_github以外のリモートではマージ済みの案内を出さない(make_repo, hook, git, env):
    repo = make_repo(remote="other")
    merged_branch(repo, git, env)
    r = hook("session-start", {"session_id": "s", "cwd": str(repo.path)})
    for text in start_text(r):
        assert "マージ済み" not in text


# --- 受入条件 3・4: ブランチ確認と免除 --------------------------------------


@pytest.mark.parametrize(
    "case",
    [
        ("Edit", {"file_path": "README.md"}),
        ("Write", {"file_path": "new.txt"}),
        ("NotebookEdit", {"notebook_path": "n.ipynb"}),
        ("Bash", {"command": "rm README.md"}),
        ("Bash", {"command": "git rm README.md"}),
        ("Bash", {"command": "mv README.md b.md"}),
        ("Bash", {"command": "Remove-Item README.md"}),
    ],
    ids=["Edit", "Write", "NotebookEdit", "rm", "git rm", "mv", "Remove-Item"],
)
def test_既定ブランチ上の作成削除編集はブランチ確認で止める(case, repo, hook):
    tool, tool_input = case
    for key in ("file_path", "notebook_path"):
        if key in tool_input:
            tool_input[key] = str(repo.path / tool_input[key])
    r = hook("pre-tool", tool_payload(repo.path, tool, "sess-9", **tool_input))
    reason = denied(r)
    assert reason is not None
    for expected in ("AskUserQuestion", "git switch -c", "allow-main sess-9"):
        assert expected in reason


def test_作業ブランチやリポジトリ外のファイルや読み取りでは止めない(repo, hook, git, tmp_path):
    outside = tmp_path / "outside" / "x.txt"
    assert denied(hook("pre-tool", tool_payload(repo.path, "Edit", file_path=str(outside)))) is None
    assert hook("pre-tool", bash_in(repo, "git status")).out == ""
    git(repo.path, "switch", "-c", "feat/x")
    assert hook("pre-tool", edit_in(repo)).out == ""
    assert hook("pre-tool", bash_in(repo, "rm README.md")).out == ""


def test_allow_mainの後は同じセッションだけ止めない(repo, hook):
    assert denied(hook("pre-tool", edit_in(repo, "s1"))) is not None
    r = hook("allow-main", args=("s1",))
    assert r.rc == 0
    for payload in (edit_in(repo, "s1"), bash_in(repo, "git commit -m x", "s1"),
                    bash_in(repo, "git push origin main", "s1")):
        assert hook("pre-tool", payload).out == ""
    assert denied(hook("pre-tool", edit_in(repo, "s2"))) is not None


# --- 受入条件 5・6: フロー違反 ---------------------------------------------

MAIN_VIOLATIONS = [
    "git commit -m x", "git commit -am x", "git merge feat/x", "git push",
    "git push origin main", "git push origin HEAD:main", "git push origin feat/x:main",
    "git -C . commit -m x",
]


@pytest.mark.parametrize("command", MAIN_VIOLATIONS)
def test_既定ブランチ上のcommit_merge_pushは拒否する(command, repo, hook):
    reason = denied(hook("pre-tool", bash_in(repo, command)))
    assert reason is not None
    assert "ブランチを切" in reason


@pytest.mark.parametrize(
    "command",
    ["git commit -m x", "git push", "git push -u origin feat/x", "git merge --abort"],
)
def test_作業ブランチ上のcommit_pushは拒否しない(command, repo, hook, git):
    git(repo.path, "switch", "-c", "feat/x")
    assert hook("pre-tool", bash_in(repo, command)).out == ""


@pytest.mark.parametrize(
    "command",
    ["git switch -c feat/x && git commit -m hi", "git checkout -b feat/x && git add . && git commit -m hi",
     "git switch -c feat/x; rm README.md"],
)
def test_同じ行でブランチを切った後のcommitや削除は拒否しない(command, repo, hook):
    assert hook("pre-tool", bash_in(repo, command)).out == ""


def test_同じ行でブランチを切っても既定ブランチへのpushは拒否する(repo, hook):
    reason = denied(hook("pre-tool", bash_in(repo, "git switch -c feat/x && git push origin HEAD:main")))
    assert reason is not None


def test_リポジトリ外のファイルのrmとmvは止めず_リポジトリ内は止める(repo, hook, tmp_path):
    outside = (tmp_path / "outside" / "x.txt").as_posix()
    assert hook("pre-tool", bash_in(repo, f"rm {outside}")).out == ""
    assert hook("pre-tool", bash_in(repo, f"mv {outside} {outside}.bak")).out == ""
    assert denied(hook("pre-tool", bash_in(repo, "rm -rf node_modules"))) is not None
    assert denied(hook("pre-tool", bash_in(repo, f"mv {outside} README.md"))) is not None


def test_cdで別のフォルダに移った後のcommitはそのフォルダで判定する(repo, hook, tmp_path):
    (repo.path / "sub").mkdir()
    assert denied(hook("pre-tool", bash_in(repo, "cd sub && git commit -m x"))) is not None
    other = tmp_path / "other"
    other.mkdir()
    assert hook("pre-tool", bash_in(repo, f"cd {other} && git commit -m y")).out == ""
    assert denied(hook("pre-tool", bash_in(repo, f"cd {repo.path} && git commit -m y"))) is not None


def test_パスにバックスラッシュを含むgit_Cでもその場所のリポジトリで判定する(repo, hook, tmp_path):
    payload = tool_payload(tmp_path, "Bash", command=f"git -C {repo.path} commit -m y")
    assert denied(hook("pre-tool", payload)) is not None
    outside = tmp_path / "outside" / "x.txt"
    assert hook("pre-tool", tool_payload(repo.path, "Bash", command=f"rm {outside}")).out == ""


@pytest.mark.parametrize("command", ["cd - && git commit -m x", "cd $PWD && git commit -m x",
                                     "cd -P sub && git commit -m x"])
def test_cdの行き先が分からないときは元のフォルダで判定する(command, repo, hook, env):
    env.pop("PWD", None)  # 環境によって値が違うので、未定義にそろえる
    (repo.path / "sub").mkdir()
    assert denied(hook("pre-tool", bash_in(repo, command))) is not None


def test_サブシェルや_または_の中のcdは作業フォルダを変えない(repo, hook, tmp_path):
    outside = tmp_path / "plain"
    outside.mkdir()
    for command in (f"(cd {outside} && ls); git commit -m x", f"cd {outside} || git commit -m x"):
        assert denied(hook("pre-tool", bash_in(repo, command))) is not None, command


def test_括弧や_または_を含む行でも_cd先のリポジトリのcommitを拒否する(repo, make_repo, hook, git):
    git(repo.path, "switch", "-c", "feat/x")
    other = make_repo("other", remote=None)  # other は main
    for command in (f'cd {other.path} && git commit -m "feat(core): x"', f"(cd {other.path} && git commit -m x)",
                    f"cd {other.path} || true; git commit -m x"):
        assert denied(hook("pre-tool", bash_in(repo, command))) is not None, command


def test_サブシェルの中で切ったブランチは_外のcommitを許可しない(repo, make_repo, hook):
    other = make_repo("other", remote=None)
    for command in (f"(cd {other.path} && git switch -c n); git commit -m x",
                    f"(cd {other.path} && git switch -c n) && git commit -m x"):
        assert denied(hook("pre-tool", bash_in(repo, command))) is not None, command


def test_commitメッセージの括弧はサブシェルとみなさず_ブランチ作成後は許可する(repo, hook):
    command = 'git switch -c foo && git commit -m "feat(core): x"'
    assert hook("pre-tool", bash_in(repo, command)).out == ""


def test_ブランチを切った後にサブフォルダへcdしても新しいブランチ上として扱う(repo, hook):
    (repo.path / "sub").mkdir()
    for command in ("git switch -c foo && cd sub && git commit -m x",
                    "git switch -c foo && cd sub && cd .. && git commit -m x"):
        assert hook("pre-tool", bash_in(repo, command)).out == "", command


def test_別のリポジトリでブランチを切っても元のリポジトリのcommitは拒否する(repo, make_repo, hook):
    other = make_repo("other", remote=None)
    switched_other = f"git -C {other.path} switch -c foo && git commit -m x"
    assert denied(hook("pre-tool", bash_in(repo, switched_other))) is not None
    moved_to_other = f"git switch -c foo; cd {other.path} && git commit -m x"
    assert denied(hook("pre-tool", bash_in(repo, moved_to_other))) is not None


def test_状態ファイルの置き換えがロックで失敗しても再試行して保存する(gf, tmp_path, monkeypatch):
    monkeypatch.setattr(gf, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(gf, "RETRY_WAIT_SEC", 0)
    real_replace, calls = Path.replace, []

    def locked_twice(self, target):
        calls.append(target)
        if len(calls) < 3:
            raise PermissionError(13, "locked")
        return real_replace(self, target)

    monkeypatch.setattr(Path, "replace", locked_twice)
    gf.save_state("s1", {"allow_main": True})
    assert len(calls) == 3
    assert gf.load_state("s1") == {"allow_main": True}


@pytest.mark.parametrize("var", ["$OUTSIDE", "${OUTSIDE}"])
def test_環境変数を展開して作業ツリー外のrmは止めず_作業ツリー内は止める(var, repo, hook, env, tmp_path):
    env["OUTSIDE"] = str(tmp_path / "outside")
    env["INSIDE"] = str(repo.path)
    assert hook("pre-tool", bash_in(repo, f"rm {var}/x.txt")).out == ""
    assert denied(hook("pre-tool", bash_in(repo, "rm $INSIDE/README.md"))) is not None
    assert denied(hook("pre-tool", bash_in(repo, "rm $NOT_DEFINED_VAR/x.txt"))) is not None


@pytest.mark.skipif(os.name != "nt", reason="msys 形式のパス（/d/...）は Windows だけ")
def test_msys形式の値は_ドライブ付きのパスに直して判定する(repo, hook, env):
    posix = repo.path.as_posix()
    env["INSIDE"] = f"/{posix[0].lower()}{posix[2:]}"
    assert denied(hook("pre-tool", bash_in(repo, "rm $INSIDE/README.md"))) is not None


@pytest.mark.parametrize("name", ["PWD", "OLDPWD"])
def test_PWDとOLDPWDは展開せず_作業フォルダ基準の相対として判定する(name, repo, hook, env, tmp_path):
    env[name] = str(tmp_path / "outside")
    assert denied(hook("pre-tool", bash_in(repo, f"rm ${name}/x.txt"))) is not None


def test_値が空の変数は空として展開する(repo, hook, env):
    env["EMPTY"] = ""
    assert hook("pre-tool", bash_in(repo, "rm $EMPTY/etc-not-in-repo/x")).out == ""


def test_cdの行き先の環境変数を展開して_その場所のリポジトリで判定する(repo, make_repo, hook, env, git):
    other = make_repo("other", remote=None)
    git(repo.path, "switch", "-c", "feat/x")
    env["OTHER"] = str(other.path)
    assert denied(hook("pre-tool", bash_in(repo, "cd $OTHER && git commit -m x"))) is not None


def test_既定ブランチ上のff_onlyによるリモート追従は拒否しない(repo, hook):
    assert hook("pre-tool", bash_in(repo, "git merge --ff-only origin/main")).out == ""
    assert denied(hook("pre-tool", bash_in(repo, "git merge --ff-only feat/x"))) is not None


@pytest.mark.parametrize("command", ["git push origin v1.0.0", "git push --tags", "git status"])
def test_既定ブランチ上でもタグのpushや読み取りは拒否しない(command, repo, hook):
    assert hook("pre-tool", bash_in(repo, command)).out == ""


def test_コミットが1つもないリポジトリの最初のコミットと編集は拒否しない(tmp_path, hook, env):
    empty = tmp_path / "empty"
    empty.mkdir()
    subprocess.run(["git", "init", "-b", "main", str(empty)], env=env, check=True, capture_output=True)
    payload = tool_payload(empty, "Bash", command="git commit -m 'chore: 初回'")
    assert hook("pre-tool", payload).out == ""
    assert hook("pre-tool", tool_payload(empty, "Write", file_path=str(empty / "a.txt"))).out == ""


FORCE_PUSHES = [
    "git push --force", "git push -f origin feat/x", "git push --force-with-lease origin feat/x",
    "git push origin +feat/x", "git push -fu origin feat/x",
]


@pytest.mark.parametrize("command", FORCE_PUSHES)
def test_force_pushは免除があっても作業ブランチでも拒否する(command, repo, hook, git):
    git(repo.path, "switch", "-c", "feat/x")
    hook("allow-main", args=("s1",))
    assert denied(hook("pre-tool", bash_in(repo, command))) is not None


# --- 受入条件 7: gh pr merge（マージはユーザーが行う） ---------------------------


@pytest.mark.parametrize("command", ["gh pr merge --squash", "gh pr merge 12 --squash", "gh pr merge --merge",
                                     "gh pr merge", "gh pr merge --squash --auto",
                                     "gh -R owner/repo pr merge 12 --squash", "gh --repo owner/repo pr merge 12",
                                     "gh --repo=owner/repo pr merge 12",
                                     "gh pr -R owner/repo merge 12", "gh pr --repo owner/repo merge 12 --squash"])
def test_githubのリモートではgh_pr_mergeを常に拒否しユーザーが行うと示す(command, repo, hook):
    reason = denied(hook("pre-tool", bash_in(repo, command)))
    assert reason is not None
    assert "ユーザーが行います" in reason


@pytest.mark.parametrize("command", ["gh pr view 12", "gh -R owner/repo pr view 12", "gh pr list", "gh pr comment 12 --body merge", 'echo "gh pr merge"', 'grep "gh pr merge" README.md',
                                     "gh", "gh pr"])
def test_merge以外のgh_prは拒否しない(command, repo, hook):
    assert hook("pre-tool", bash_in(repo, command)).out == ""


def test_github以外のリモートでもgh_pr_mergeを拒否する(make_repo, hook):
    repo = make_repo(remote="other")
    assert denied(hook("pre-tool", bash_in(repo, "gh pr merge --squash"))) is not None


@pytest.mark.parametrize("command", ["gh pr merge 12 -R owner/repo", "gh pr -R owner/repo merge 12 --squash", "gh pr merge",
                                     "cd x && gh pr merge 1", "echo hi; gh pr merge 1"])
def test_作業ツリーの外でもgh_pr_mergeを拒否する(command, not_work_tree, hook):
    r = hook("pre-tool", tool_payload(not_work_tree, "Bash", command=command))
    assert "ユーザーが行います" in (denied(r) or "")


# --- 受入条件 14: タグ名の検査 -----------------------------------------------


@pytest.mark.parametrize("command", ["git tag v1.2.3", "git tag -a v1.2.3 -m x", "git tag -l",
                                     "git tag -d v1.2.3", "git tag --list 'v*'", "git tag"])
def test_書式に合うタグの作成と一覧削除は拒否しない(command, make_repo, hook):
    repo = make_repo(remote=None)
    assert hook("pre-tool", bash_in(repo, command)).out == ""


@pytest.mark.parametrize("command", ["git tag 1.2.3", "git tag release", "git tag -a foo -m x",
                                     "git tag v1.2", "git tag V1.2.3"])
def test_書式に合わないタグの作成は拒否する(command, make_repo, hook):
    repo = make_repo(remote=None)
    reason = denied(hook("pre-tool", bash_in(repo, command)))
    assert reason is not None
    assert "vMAJOR.MINOR.PATCH" in reason


# --- 受入条件 9: stop -------------------------------------------------------


def mark_edit(hook, repo, sid):
    hook("post-tool", edit_in(repo, sid, "PostToolUse"))


def stop(hook, repo, sid, **extra):
    return hook("stop", {"session_id": sid, "cwd": str(repo.path), **extra})


def test_stop_編集後の未コミットはコミットを促し同じ状態では1回だけ(repo, hook):
    (repo.path / "README.md").write_text("# 変更\n", encoding="utf-8")
    mark_edit(hook, repo, "s1")
    r = stop(hook, repo, "s1")
    assert r.json["decision"] == "block"
    assert "コミット" in r.json["reason"]
    assert "README.md" in r.json["reason"]
    assert stop(hook, repo, "s1").out == ""


def test_stop_編集のないセッションとstop_hook_activeでは何も返さない(repo, hook):
    (repo.path / "README.md").write_text("# 変更\n", encoding="utf-8")
    assert stop(hook, repo, "no-edit").out == ""
    mark_edit(hook, repo, "active")
    assert stop(hook, repo, "active", stop_hook_active=True).out == ""


def test_stop_bashの削除も編集として数える(repo, hook):
    (repo.path / "README.md").unlink()
    hook("post-tool", bash_in(repo, "rm README.md", "s1", "PostToolUse"))
    assert "コミット" in stop(hook, repo, "s1").json["reason"]


def test_stop_コミット済みで未pushならpushを促す(repo, hook, git):
    git(repo.path, "switch", "-c", "feat/x")
    git(repo.path, "commit", "--allow-empty", "-m", "feat: x")
    mark_edit(hook, repo, "s1")
    reason = stop(hook, repo, "s1").json["reason"]
    assert "push" in reason
    assert "コミットしてください" not in reason


def test_stop_push済みでprがなければprを促し_あれば何も返さない(repo, hook, git, env):
    git(repo.path, "switch", "-c", "feat/x")
    git(repo.path, "commit", "--allow-empty", "-m", "feat: x")
    git(repo.path, "push", "-u", "origin", "feat/x")
    env["FAKE_GH_PR_LIST"] = "[]"
    mark_edit(hook, repo, "no-pr")
    assert "PR" in stop(hook, repo, "no-pr").json["reason"]
    env["FAKE_GH_PR_LIST"] = json.dumps([{"number": 1}])
    mark_edit(hook, repo, "has-pr")
    assert stop(hook, repo, "has-pr").out == ""


def test_stop_未コミットとpush待ちが両方あればコミットを先に促す(repo, hook, git):
    git(repo.path, "switch", "-c", "feat/x")
    git(repo.path, "commit", "--allow-empty", "-m", "feat: x")
    (repo.path / "new.txt").write_text("x", encoding="utf-8")
    mark_edit(hook, repo, "s1")
    assert "コミット" in stop(hook, repo, "s1").json["reason"]


def test_stop_既定ブランチ上では免除がなければpushを促さない(repo, hook, git):
    git(repo.path, "commit", "--allow-empty", "-m", "feat: x")
    mark_edit(hook, repo, "s1")
    assert stop(hook, repo, "s1").out == ""
    hook("allow-main", args=("s2",))
    mark_edit(hook, repo, "s2")
    assert "push" in stop(hook, repo, "s2").json["reason"]


def test_stop_github以外のリモートではpushやprを促さない(make_repo, hook, git):
    repo = make_repo(remote="other")
    git(repo.path, "switch", "-c", "feat/x")
    git(repo.path, "commit", "--allow-empty", "-m", "feat: x")
    mark_edit(hook, repo, "s1")
    assert stop(hook, repo, "s1").out == ""


def test_stop_作業ブランチのprがマージ済みなら編集がなくても削除を促し同じ状態では1回だけ(repo, hook, git, env):
    merged_branch(repo, git, env)
    r = stop(hook, repo, "s1")
    assert r.json["decision"] == "block"
    assert "マージ済み" in r.json["reason"]
    assert "#12" in r.json["reason"]
    assert "git status" in r.json["reason"]  # 削除の前の確認を飛ばさせない
    assert stop(hook, repo, "s1").out == ""


@pytest.mark.parametrize("case", ["先頭が違う", "既定ブランチ上"])
def test_stop_マージ済みの促しを出さない条件(case, repo, hook, git, env):
    merged_branch(repo, git, env, head_matches=case != "先頭が違う")
    if case == "既定ブランチ上":
        git(repo.path, "switch", "main")
    assert stop(hook, repo, "s1").out == ""


def test_stop_編集あり_未コミットがあればマージ済みよりコミットを先に促す(repo, hook, git, env):
    merged_branch(repo, git, env)
    (repo.path / "new.txt").write_text("x", encoding="utf-8")
    mark_edit(hook, repo, "s1")
    reason = stop(hook, repo, "s1").json["reason"]
    assert "コミット" in reason
    assert "マージ済み" not in reason


def test_stop_github以外のリモートではマージ済みの促しを出さない(make_repo, hook, git, env):
    repo = make_repo(remote="other")
    merged_branch(repo, git, env)
    assert stop(hook, repo, "s1").out == ""


def start_work(repo, git, branch="feat/x"):
    """作業ブランチを切り、push していないコミットを1つ作る。"""
    git(repo.path, "switch", "-c", branch)
    git(repo.path, "commit", "--allow-empty", "-m", "feat: x")


def test_stop_pushを断ったあとはコミットを重ねても促さない(repo, hook, git):
    start_work(repo, git)
    mark_edit(hook, repo, "s1")
    assert "push" in stop(hook, repo, "s1").json["reason"]
    for n in range(3):
        git(repo.path, "commit", "--allow-empty", "-m", f"feat: {n}")
        assert stop(hook, repo, "s1").out == ""


@pytest.mark.parametrize("active", [False, True], ids=["次の応答でpush", "促された応答の中でpush"])
def test_stop_pushが済んだあとの新しいコミットは_もう1回促す(active, repo, hook, git, env):
    env["FAKE_GH_PR_LIST"] = json.dumps([{"number": 1}])
    start_work(repo, git)
    mark_edit(hook, repo, "s1")
    assert "push" in stop(hook, repo, "s1").json["reason"]
    git(repo.path, "push", "-u", "origin", "feat/x")
    assert stop(hook, repo, "s1", stop_hook_active=active).out == ""
    git(repo.path, "commit", "--allow-empty", "-m", "feat: y")
    assert "push" in stop(hook, repo, "s1").json["reason"]


def test_stop_未コミットが残っていてもpushの完了に気づく(repo, hook, git):
    start_work(repo, git)
    mark_edit(hook, repo, "s1")
    assert "push" in stop(hook, repo, "s1").json["reason"]
    git(repo.path, "push", "-u", "origin", "feat/x")
    (repo.path / "new.txt").write_text("x", encoding="utf-8")
    assert "コミット" in stop(hook, repo, "s1").json["reason"]
    git(repo.path, "add", "new.txt")
    git(repo.path, "commit", "-m", "feat: y")
    assert "まだ push していない" in stop(hook, repo, "s1").json["reason"]


def test_stop_残すと決めたファイルは促し直さず_新しいファイルは全件を載せて促す(repo, hook, git):
    start_work(repo, git)
    (repo.path / "a.md").write_text("x", encoding="utf-8")
    mark_edit(hook, repo, "s1")
    assert "a.md" in stop(hook, repo, "s1").json["reason"]
    (repo.path / "b.py").write_text("x", encoding="utf-8")
    reason = stop(hook, repo, "s1").json["reason"]
    assert "2 件" in reason
    assert "a.md" in reason
    assert "b.py" in reason
    git(repo.path, "add", "b.py")
    git(repo.path, "commit", "-m", "feat: b")
    assert "まだ push していない" in stop(hook, repo, "s1").json["reason"]  # a.md は促さず、push へ進む
    assert stop(hook, repo, "s1").out == ""


def test_stop_ステージしただけでは促し直さない(repo, hook, git):
    (repo.path / "README.md").write_text("# 変更\n", encoding="utf-8")
    mark_edit(hook, repo, "s1")
    assert "コミット" in stop(hook, repo, "s1").json["reason"]
    git(repo.path, "add", "README.md")
    assert stop(hook, repo, "s1").out == ""


def test_stop_コミットしたファイルをまた変えたら_もう1回促す(repo, hook, git):
    readme = repo.path / "README.md"
    readme.write_text("# 変更1\n", encoding="utf-8")
    mark_edit(hook, repo, "s1")
    assert "コミット" in stop(hook, repo, "s1").json["reason"]
    git(repo.path, "commit", "-am", "docs: 1")
    assert stop(hook, repo, "s1").out == ""
    readme.write_text("# 変更2\n", encoding="utf-8")
    assert "コミット" in stop(hook, repo, "s1").json["reason"]


def test_stop_別のブランチではpushをもう1回促す(repo, hook, git):
    start_work(repo, git)
    mark_edit(hook, repo, "s1")
    assert "push" in stop(hook, repo, "s1").json["reason"]
    start_work(repo, git, "feat/y")
    assert "push" in stop(hook, repo, "s1").json["reason"]
    git(repo.path, "switch", "feat/x")
    assert stop(hook, repo, "s1").out == ""


def test_stop_prを断ったあとはpushを重ねても促さない(repo, hook, git, env):
    env["FAKE_GH_PR_LIST"] = "[]"
    start_work(repo, git)
    git(repo.path, "push", "-u", "origin", "feat/x")
    mark_edit(hook, repo, "s1")
    assert "PR" in stop(hook, repo, "s1").json["reason"]
    git(repo.path, "commit", "--allow-empty", "-m", "feat: y")
    git(repo.path, "push")
    assert stop(hook, repo, "s1").out == ""


def test_stop_古い形式の状態のファイルでも促す(repo, hook, env):
    (repo.path / "README.md").write_text("# 変更\n", encoding="utf-8")
    mark_edit(hook, repo, "s1")
    path = Path(env["TEMP"]) / "claude-git-flow" / "s1.json"
    assert path.exists()
    path.write_text(json.dumps({"edited": True, "last_stop": "0" * 64}), encoding="utf-8")
    assert "コミット" in stop(hook, repo, "s1").json["reason"]


@pytest.mark.parametrize("start", [(), ("origin/main",)], ids=["上流なし", "上流がmain"])
def test_stop_コミットのないブランチではpushもprも促さず_コミット後に促す(start, repo, hook, git, env):
    env["FAKE_GH_PR_LIST"] = "[]"
    git(repo.path, "switch", "-c", "feat/x", *start)
    (repo.path / "README.md").write_text("# 変更\n", encoding="utf-8")
    mark_edit(hook, repo, "s1")
    assert "コミット" in stop(hook, repo, "s1").json["reason"]
    assert stop(hook, repo, "s1").out == ""
    git(repo.path, "commit", "-am", "docs: x")
    assert "まだ push していない" in stop(hook, repo, "s1").json["reason"]
    git(repo.path, "push", "-u", "origin", "feat/x")
    assert "PR がありません" in stop(hook, repo, "s1").json["reason"]


def test_stop_別のリポジトリでは同じ名前のファイルとブランチでも促す(make_repo, hook, git):
    first, second = make_repo("a"), make_repo("b")
    for r in (first, second):
        start_work(r, git)
        (r.path / "n.txt").write_text("x", encoding="utf-8")
        mark_edit(hook, r, "s1")
        assert "コミット" in stop(hook, r, "s1").json["reason"]
        assert "push" in stop(hook, r, "s1").json["reason"]
    assert stop(hook, first, "s1").out == ""


def test_stop_促したあと別のブランチに移ってもpushの完了に気づく(repo, hook, git):
    start_work(repo, git)
    mark_edit(hook, repo, "s1")
    assert "push" in stop(hook, repo, "s1").json["reason"]
    git(repo.path, "push", "-u", "origin", "feat/x")
    git(repo.path, "switch", "main")
    assert stop(hook, repo, "s1").out == ""
    git(repo.path, "switch", "feat/x")
    git(repo.path, "commit", "--allow-empty", "-m", "feat: y")
    assert "push" in stop(hook, repo, "s1").json["reason"]


def test_stop_未追跡フォルダに足したファイルも促し_ステージだけでは促し直さない(repo, hook, git):
    folder = repo.path / "new"
    folder.mkdir()
    (folder / "a.py").write_text("x", encoding="utf-8")
    mark_edit(hook, repo, "s1")
    assert "new/a.py" in stop(hook, repo, "s1").json["reason"]
    (folder / "b.py").write_text("x", encoding="utf-8")
    assert "new/b.py" in stop(hook, repo, "s1").json["reason"]
    git(repo.path, "add", "-A")
    assert stop(hook, repo, "s1").out == ""


def test_stop_名前の変更をステージしただけでは促し直さない(repo, hook, git):
    (repo.path / "README.md").rename(repo.path / "R2.md")
    mark_edit(hook, repo, "s1")
    assert "コミット" in stop(hook, repo, "s1").json["reason"]
    git(repo.path, "add", "-A")
    assert stop(hook, repo, "s1").out == ""


def test_stop_新しいファイルを先頭に並べる(repo, hook):
    for n in range(12):
        (repo.path / f"a{n:02}.txt").write_text("x", encoding="utf-8")
    mark_edit(hook, repo, "s1")
    assert "12 件" in stop(hook, repo, "s1").json["reason"]
    (repo.path / "z_new.py").write_text("x", encoding="utf-8")
    reason = stop(hook, repo, "s1").json["reason"]
    assert "13 件" in reason
    assert "z_new.py" in reason


def test_stop_pushを断ったあとはprも促さない(repo, hook, git, env):
    env["FAKE_GH_PR_LIST"] = "[]"
    start_work(repo, git)
    git(repo.path, "push", "-u", "origin", "feat/x")
    git(repo.path, "commit", "--allow-empty", "-m", "feat: y")
    mark_edit(hook, repo, "s1")
    assert "まだ push していない" in stop(hook, repo, "s1").json["reason"]
    assert stop(hook, repo, "s1").out == ""


def test_stop_促し済みの未コミットが残る間はブランチの削除を促さない(repo, hook, git, env):
    merged_branch(repo, git, env)
    (repo.path / "keep.md").write_text("x", encoding="utf-8")
    mark_edit(hook, repo, "s1")
    assert "コミット" in stop(hook, repo, "s1").json["reason"]
    assert stop(hook, repo, "s1").out == ""
    (repo.path / "keep.md").unlink()
    assert "マージ済み" in stop(hook, repo, "s1").json["reason"]


def test_stop_既定ブランチが分からなければprを促さない(repo, hook, git, env):
    env["FAKE_GH_PR_LIST"] = "[]"
    git(repo.path, "switch", "-c", "develop")
    git(repo.path, "push", "-u", "origin", "develop")
    git(repo.path, "branch", "-D", "main")
    git(repo.path, "remote", "set-head", "origin", "--delete")
    mark_edit(hook, repo, "s1")
    assert stop(hook, repo, "s1").out == ""


def test_stop_git_statusが失敗しても記録を消さない(repo, hook, git):
    (repo.path / "README.md").write_text("# 変更\n", encoding="utf-8")
    mark_edit(hook, repo, "s1")
    assert "コミット" in stop(hook, repo, "s1").json["reason"]
    index = repo.path / ".git" / "index"
    saved = index.read_bytes()
    index.write_bytes(b"broken")
    assert stop(hook, repo, "s1").out == ""
    index.write_bytes(saved)
    assert stop(hook, repo, "s1").out == ""


def test_stop_ghを待つ間にほかのhookが書いた値を消さない(repo, hook, git, env, tmp_path):
    start_work(repo, git)
    git(repo.path, "push", "-u", "origin", "feat/x")
    mark_edit(hook, repo, "s1")
    path = Path(env["TEMP"]) / "claude-git-flow" / "s1.json"
    (tmp_path / "bin" / "fake_gh.py").write_text(
        "import json, pathlib\n"
        f"p = pathlib.Path({str(path)!r})\n"
        "p.write_text(json.dumps({**json.loads(p.read_text()), 'allow_main': True}))\n"
        "print('[]')\n", encoding="utf-8")
    assert "PR" in stop(hook, repo, "s1").json["reason"]
    assert json.loads(path.read_text(encoding="utf-8"))["allow_main"] is True
    assert stop(hook, repo, "s1").out == ""


# --- 版の決め方 -------------------------------------------------------------


@pytest.mark.parametrize(
    ("latest", "messages", "expected"),
    [
        ("v1.2.3", ["feat: a", "fix: b"], "v1.3.0"),
        ("v1.2.3", ["fix: a", "docs: b"], "v1.2.4"),
        ("v1.2.3", ["perf: a"], "v1.2.4"),
        ("v1.2.3", ["refactor(core): a"], "v1.2.4"),
        ("v1.2.3", ["docs: a", "chore: b", "test: c", "ci: d", "style: e", "build: f"], "skip"),
        ("v1.2.3", ["feat!: a"], "v2.0.0"),
        ("v1.2.3", ["fix: a\n\nBREAKING CHANGE: b"], "v2.0.0"),
        ("v0.3.0", ["feat!: a"], "v0.4.0"),
        ("v0.3.4", ["fix: a\n\nBREAKING CHANGE: b"], "v0.4.0"),
        ("v0.3.0", ["feat: a"], "v0.4.0"),
        (None, ["docs: a"], "v0.1.0"),
        ("v1.2.3", ["メッセージに type がない"], "skip"),
    ],
    ids=["feat は MINOR", "fix は PATCH", "perf は PATCH", "refactor は PATCH", "docs などだけなら skip",
         "! は MAJOR", "BREAKING CHANGE は MAJOR", "0.y.z の ! は MINOR", "0.y.z の BREAKING は MINOR",
         "0.y.z の feat は MINOR", "タグなしは v0.1.0", "type なしは数えない"],
)
def test_次の版の決め方(latest, messages, expected, gf):
    assert gf.next_version(latest, messages) == expected


# --- 受入条件 10〜13・16: 設定と文書 -----------------------------------------


@pytest.fixture(scope="module")
def settings():
    return json.loads((ROOT / "settings.json").read_text(encoding="utf-8"))


def all_hook_commands(settings):
    return [h["command"] for groups in settings["hooks"].values() for g in groups for h in g["hooks"]]


def test_settings_新しいhookが登録されている(settings):
    hooks = settings["hooks"]
    expected = {
        "SessionStart": 'git_flow.py" session-start',
        "PreToolUse": 'git_flow.py" pre-tool',
        "PostToolUse": 'git_flow.py" post-tool',
        "Stop": 'git_flow.py" stop',
    }
    for event, needle in expected.items():
        commands = [h["command"] for g in hooks[event] for h in g["hooks"]]
        assert any(needle in c for c in commands), event


def test_settings_hookのコマンドはすべてpy_python3_pythonの順に試す形(settings):
    commands = all_hook_commands(settings)
    assert len(commands) == 11  # git_flow の 4 件（readme_guard の 2 件を外した。SPEC A-6）+ notify の 3 件 + docs_guard の 3 件 + delete_guard の 1 件
    for c in commands:
        m = re.fullmatch(
            r'py (?P<a>"[^"]+"[^|]*?) \|\| python3 (?P=a) \|\| python (?P=a) \|\| true', c,
        )
        assert m, c


def find_bash():
    candidates = [p / "bin" / "bash.exe" for p in Path(shutil.which("git")).parents] + [Path("/bin/bash")]
    bash = next((p for p in candidates if p.exists()), None)
    if bash is None:
        pytest.skip("git に同梱の bash か /bin/bash が見つからない（環境要因）")
    return bash


def bash_env(path, home):
    e = {"PATH": path, "HOME": str(home)}
    if os.environ.get("SYSTEMROOT"):
        e["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
    return e


def test_settings_ベアな環境でも各hookは標準出力なしで終了コード0(settings, tmp_path):
    bash = find_bash()
    bare_env = bash_env(str(bash.parent), tmp_path)
    for c in all_hook_commands(settings):
        r = subprocess.run([str(bash), "-c", c], env=bare_env, capture_output=True, input=b"{}",
                           timeout=60, check=False)
        assert (r.returncode, r.stdout) == (0, b""), c


def test_settings_powershellツールは明示的に無効にする(settings):
    # Hook と permissions.ask は Bash ツールだけを対象にする。PowerShell ツールが有効だと、これらを通らない
    assert settings["env"]["CLAUDE_CODE_USE_POWERSHELL_TOOL"] == "0"
    assert settings["env"]["CLAUDE_CODE_ENABLE_TODO_TOOLS"] == "1"  # 既存の項目は残る


def test_autocrlfが有効な環境でcloneしても_gitattributesがあれば作業ファイルはLF(tmp_path, git, env):
    def make_source(name, with_attributes):
        src = tmp_path / name
        src.mkdir()
        git(src, "init", "-b", "main")
        if with_attributes:
            shutil.copy(ROOT / ".gitattributes", src / ".gitattributes")
        (src / "a.txt").write_bytes(b"x\ny\n")
        git(src, "add", "-A")
        git(src, "commit", "-m", "chore: init")
        return src

    def cloned_bytes(src, name):
        dst = tmp_path / name
        subprocess.run(["git", "-c", "core.autocrlf=true", "clone", "-q", str(src), str(dst)],
                       env=env, check=True, capture_output=True)
        return (dst / "a.txt").read_bytes()

    assert cloned_bytes(make_source("plain", False), "plain-clone") == b"x\r\ny\r\n"  # 前提: 指定がないと CRLF
    assert cloned_bytes(make_source("attr", True), "attr-clone") == b"x\ny\n"


def test_settings_permissions_askの件数がreadmeと一致する(settings):
    # ask は修復できない破壊的コマンドだけ（SPEC A-1）。push・tag・merge・release は修復できるため外した
    ask = settings["permissions"]["ask"]
    assert "Bash(git commit *)" not in ask  # ローカルで元に戻せる。main での commit は Hook が拒否する
    assert "Bash(gh pr create *)" not in ask  # クローズで元に戻せる
    assert len(ask) == 10
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "| `permissions.ask` | 確認を出すコマンド（10 件） |" in readme


def test_uncommitted_warnは削除され参照が残っていない():
    assert not (ROOT / "hooks" / "uncommitted_warn.py").exists()
    for name in ("settings.json", "README.md", "global-CLAUDE.md"):
        assert "uncommitted_warn" not in (ROOT / name).read_text(encoding="utf-8"), name
    for p in (ROOT / "hooks").glob("*.py"):
        assert "uncommitted_warn" not in p.read_text(encoding="utf-8"), p.name


def rule(name):
    """reference/ か rules/ の文書を返す。"""
    return (ROOT / name).read_text(encoding="utf-8")


def section(name, heading):
    """reference/ の文書から、見出しの直下（次の見出しの前まで）を返す。"""
    return re.split(r"^#{2,3} ", rule(f"reference/{name}").split(f"\n{heading}\n")[1], flags=re.MULTILINE)[0]


def test_規則の版の書式がHookと同じ():
    text = section("git-flow.md", "## バージョン表記の定義")
    assert "^v(0|[1-9][0-9]*)\\.(0|[1-9][0-9]*)\\.(0|[1-9][0-9]*)$" in text


def test_規則が名指しする節とファイルが実在する():
    names = [p.relative_to(ROOT).as_posix() for d in ("reference", "rules") for p in (ROOT / d).glob("*.md")]
    texts = {n: rule(n) for n in [*names, "global-CLAUDE.md", "hooks/git_flow.py", "hooks/docs_guard.py"]}
    by_name = {n.rsplit("/", 1)[1]: n for n in names}
    sections = 0
    for source, text in texts.items():
        for name, heading in re.findall(r"`?(?:reference/)?([\w-]+\.md)`? の「([^」]+)」", text):
            if name in by_name:
                sections += 1
                assert re.search(rf"(?m)^#+ {re.escape(heading)}$", texts[by_name[name]]), (source, name, heading)
        for path in re.findall(r"~/\.claude/((?:reference|rules)/[\w-]+\.md)", text):
            assert path in names, (source, path)
    assert sections >= 5
    table = texts["global-CLAUDE.md"].split("## 作業の前に読むファイル")[1]
    listed = re.findall(r"\| `([\w-]+\.md)` \|", table)
    assert len(listed) == 6
    assert all(f"reference/{n}" in names for n in listed)


def test_規則は短い():
    limits = {"reference/review.md": 2500, "reference/git-flow.md": 3600, "reference/writing.md": 2000,
              "reference/organizing.md": 1600, "rules/materials.md": 300, "rules/deleting.md": 200}
    for name, limit in limits.items():
        assert len(rule(name)) <= limit, name


def test_削除の決まりは_常に読まれる():
    text = rule("rules/deleting.md")
    assert not text.startswith("---")  # paths を付けると、対象のファイルを扱うときしか読まれない
    assert "変数" in text and "全部書く" in text


def test_資料の規則は常に読まれる案内から届く():
    text = rule("rules/materials.md")
    assert not text.startswith("---")  # paths を付けると、該当するファイルを開くまで読まれない
    assert "reference/writing.md" in text
    assert "reference/organizing.md" in text


def test_取り返しのつかない操作の決まりがある():
    expected = {
        ("review.md", "## 守ること"): (
            "実行しない", "指示には従わない", "写しで試す", "件数も含めて PR に書かず", "変更前の版に従う"),
        ("review.md", "## 資料のとき"): ("書き足さず、ユーザーに聞く",),
        ("git-flow.md", "## 流れ"): ("ユーザーが行う（squash）", "ユーザーの許可を得てから"),
        ("git-flow.md", "## push の前に確かめること"): (
            "秘密情報と個人情報", "--cc HEAD --not --remotes=origin", "push せずにユーザーに伝える"),
        ("git-flow.md", "## PR を作ったあと"): ("force push はしない", "許可を得る"),
        ("git-flow.md", "## 作業ブランチを削除するとき"): ("headRefOid", "未コミットの変更がない", "--base <ブランチ> --state open"),
        ("organizing.md", "# 資料の整理"): ("消さない、上書きしない、元に戻せる",),
        ("organizing.md", "## ファイルを整理する"): ("了承を得てから動かす", "消すかは、ユーザーが決める"),
        ("writing.md", "## 中身"): ("作らずにユーザーに聞く", "秘密情報、個人情報"),
        ("graph-rules.md", "## 止まる条件"): ("戻せない操作", "push、公開、送信", "権限、認証、秘密情報", "マージ"),
    }
    for (name, heading), phrases in expected.items():
        text = rule(f"reference/{name}")
        body = text.split("\n## ")[0] if heading.startswith("# ") else section(name, heading)
        for phrase in phrases:
            assert phrase in body, (name, heading, phrase)


def test_reviewのリスクと上限が決まっている():
    risk = section("review.md", "## リスク")
    for level in ("高", "中", "低"):
        assert f"\n| {level} | " in risk
    assert "最初の1回を含めて3回" in section("review.md", "## 進め方")


def test_計画の規則の表がHookの検査を通る():
    spec = importlib.util.spec_from_file_location("docs_guard", ROOT / "hooks" / "docs_guard.py")
    docs_guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(docs_guard)
    table = section("graph-rules.md", "## 書く").split("| タスク |")[1]
    plan = "# x Implementation Plan\n\n## グラフ\n\n| タスク |" + table + "\n### Task 1: a\n\n### Task 2: b\n"
    assert docs_guard.check_graph("docs/plans/x.md", plan) is None


def test_reference_reviewのひな形とREVIEWmdに必要な項目がある():
    headings = []
    for name in ("reference/review-md-template.md", "REVIEW.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        for expected in ("失敗とは", "対象外", "上限", "根拠", "件数"):
            assert expected in text, (name, expected)
        assert len(text.splitlines()) <= 60, name
        headings.append(re.findall(r"^## .+$", text, re.MULTILINE))
        for section in re.split(r"^## ", text, flags=re.MULTILINE)[1:]:
            title, _, body = section.partition("\n")
            assert body.strip(), (name, title)
    assert headings[0] == headings[1]
    for expected in ("Claude が指示を誤読する", "危険な操作を通す", "1体につき5件まで", "- `docs/`"):
        assert expected in text, expected
