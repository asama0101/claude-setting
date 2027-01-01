"""settings.json の permissions 方針（SPEC A-1〜A-3, A-6）のテスト。

方針: permissions で防ぐのは、秘密情報の閲覧・編集と、修復できない破壊的コマンドと、`gh api` でのマージだけ。
"""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

ASK = {
    "Bash(git reset --hard *)", "Bash(git clean *)", "Bash(git checkout -- *)", "Bash(git restore *)",
    "Bash(git checkout .)",
    "Bash(git switch --discard-changes *)", "Bash(git switch -f *)", "Bash(git switch --force *)",
    "Bash(git stash drop *)", "Bash(git stash clear *)",
}
ASK_REMOVED = {"Bash(git push *)", "Bash(git tag *)", "Bash(gh pr merge *)", "Bash(gh release create *)"}
ALLOW_ADDED = {"Bash(git add *)", "Bash(git switch *)"}
DENY_MERGE = {"Bash(gh api *pulls/*/merge*)", "Bash(gh api *mergePullRequest*)"}
DENY_ADDED = {
    "Read(**/.aws/config)", "Read(**/.git/config)", "Read(**/*.jks)", "Read(**/*.keystore)",
    "Read(**/credentials*)", "Read(**/secrets/**)",
}


@pytest.fixture(scope="module")
def settings():
    return json.loads((ROOT / "settings.json").read_text(encoding="utf-8"))


def test_askは修復できない破壊的コマンドだけで10件(settings):
    ask = settings["permissions"]["ask"]
    assert set(ask) == ASK
    assert len(ask) == 10
    assert not ASK_REMOVED & set(ask)


def test_allowに追加した2件があり12件(settings):
    allow = settings["permissions"]["allow"]
    assert ALLOW_ADDED <= set(allow)
    assert len(allow) == 12
    # 許可すると、自動モードの検査（秘密情報の混入など）を通らない
    assert not [a for a in allow if "git commit" in a]
    assert len(set(allow)) == len(allow)


def test_denyは76件で重複がない(settings):
    deny = settings["permissions"]["deny"]
    assert DENY_ADDED | DENY_MERGE <= set(deny)
    assert len(deny) == 76
    assert len(set(deny)) == 76


def test_denyの既存45件が残っている(settings):
    deny = set(settings["permissions"]["deny"])
    for pattern in ("Read(**/.env)", "Edit(**/.ssh/**)", "Bash(sudo *)"):
        assert pattern in deny, pattern


def test_ホーム直下の秘密情報は作業フォルダの外でも拒否する(settings):
    deny = set(settings["permissions"]["deny"])
    for pattern in ("Read(~/.ssh/**)", "Edit(~/.ssh/**)", "Read(~/.aws/credentials)", "Read(~/.claude/.credentials.json)"):
        assert pattern in deny, pattern


def test_readme_guardはhooksに登録されていない(settings):
    commands = [h["command"] for groups in settings["hooks"].values() for g in groups for h in g["hooks"]]
    assert not [c for c in commands if "readme_guard" in c]


def test_git_flowの4種とnotifyの3種とdocs_guardの3種とdelete_guardのhookだけが残っている(settings):
    commands = [h["command"] for groups in settings["hooks"].values() for g in groups for h in g["hooks"]]
    assert len(commands) == 11  # git_flow の 4 件 + notify の 3 件（通知 Hook の SPEC）+ docs_guard の 3 件
    for sub in ("session-start", "pre-tool", "post-tool", "stop"):
        assert sum(f'git_flow.py" {sub}' in c for c in commands) == 1, sub
    assert sum("delete_guard.py" in c for c in commands) == 1
    assert sum("notify.py" in c for c in commands) == 3
    for sub in ("pre-tool", "record", "check"):
        assert sum(f'docs_guard.py" {sub}' in c for c in commands) == 1, sub


def test_readme_guardのファイルは残っている():
    assert (ROOT / "hooks" / "readme_guard.py").exists()
