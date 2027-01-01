"""SPEC・ADR・実装計画の置き場と台帳を守らせる Hook。

使い方（settings.json の hooks から呼ぶ。入力は stdin の JSON）:
  docs_guard.py pre-tool  PreToolUse（Edit|Write|NotebookEdit|Bash）用。
                          A: 置き場の規則に反する新規の書き込みと、グラフのない実装計画の新規作成を拒否する
                          B: git commit・gh pr create の前に、台帳の整合を検査し、違反があれば拒否する
  docs_guard.py record    PostToolUse（Edit|Write|NotebookEdit）用。編集したソースをセッションごとに記録する
  docs_guard.py check     Stop 用。ソースだけ編集して docs/spec/ を編集していなければ、1回だけ block する

規則の本文は reference/docs-rules.md。docs/spec・docs/adr・docs/plans のどれもないプロジェクトでは、
B の台帳検査と C は何もしない。スキルの既定の置き場に新しい文書が残っていないかの検査（B）だけは、常に行う。
同じフォルダの readme_guard.py と shell_walk.py の関数を使う（どちらも消さない）。
Hook の失敗で作業を止めないため、予期しない例外は握りつぶして正常終了する。
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # python -I など、実行フォルダが入らない起動でも読めるように

from readme_guard import is_target, project_root  # noqa: E402

STATE_DIR = os.path.join(tempfile.gettempdir(), "claude-docs-guard")
STATE_TTL_SEC = 7 * 24 * 3600
KINDS = ("spec", "adr", "plans")
NOT_DOCS = {"readme.md", "template.md"}  # 索引・雛形は、文書として数えない
# スキルが既定で文書を置く場所。docs/spec/ などへ移してから commit させる
STRAY_DIRS = ("docs/superpowers",)
GIT_OPTS_WITH_ARG = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path"}
GH_OPTS_WITH_ARG = {"-R", "--repo", "--hostname"}
STATE_RE = r"^\**状態\**[ \t]*[:：][ \t]*"  # 「状態: 完了」「状態：完了」「**状態**: 完了」
LAYOUT = "docs/spec/<機能>.md（SPEC）、docs/adr/NNNN-題.md（ADR）、docs/plans/<題>.md（実装計画）"

DENY_PATH = "{rel} には新しく作れません。{why}置き場は {layout} です。詳細は reference/docs-rules.md。"
DENY_GRAPH = (
    "{rel} の実装計画にグラフがありません。「## グラフ」の節に、"
    "列が タスク・担当・先に必要なタスク・完了条件・不合格のとき の表を書いてください。"
    "グラフが要らない計画は「グラフ: 不要（理由）」の行を書きます。詳細は reference/graph-rules.md。"
)
DENY_TABLE = "{rel} のグラフの表を直してください。{why}。詳細は reference/graph-rules.md。"
GRAPH_COLUMNS = {"タスク", "担当", "先に必要なタスク", "完了条件", "不合格のとき"}
DENY_LEDGER = "SPEC・ADR・実装計画の整合を直してから、もう一度実行してください（reference/docs-rules.md）。\n{items}"
REASON_C = (
    "ソース／設定ファイルを編集しましたが、docs/spec/ の SPEC を編集していません。"
    "編集内容を確認し、SPEC の更新が必要なら更新してください（ADR が要る決定があれば docs/adr/ に追加し、"
    "docs/README.md の台帳も更新する）。不要なら、その理由を一言述べてから終了してください。"
    "編集したファイル: {files}"
)


def commit_dirs(command, cwd):
    """git commit か gh pr create を実行するフォルダ。同じコマンドの cd と、git -C を追う。なければ空。"""
    found = []
    from shell_walk import walk  # これが読めなくても、置き場とグラフの検査は続けられるように

    for c in walk(command, cwd):
        if c.name not in ("git", "gh"):
            continue
        with_arg = GIT_OPTS_WITH_ARG if c.name == "git" else GH_OPTS_WITH_ARG
        # 移った先が分からないときは、最後に分かっていたフォルダを検査する
        at, i = c.place if c.place and os.path.isdir(c.place) else c.known, 0
        while i < len(c.args) and c.args[i].startswith("-"):
            option, _, value = c.args[i].partition("=")
            if option in with_arg and not value:
                i += 1
                value = "".join(c.args[i:i + 1])
            if c.name == "git" and option in ("-C", "--work-tree"):
                to = c.locate(value, at)
                at = to if to and os.path.isdir(to) else at
            i += 1
        rest = c.args[i:]
        if (c.name == "git" and rest[:1] == ["commit"]) or (c.name == "gh" and rest[:2] == ["pr", "create"]):
            found.append(at)
    return list(dict.fromkeys(found))


def repo_root(folder):
    """commit するリポジトリの最上位フォルダ。決められなければ None。"""
    try:
        r = subprocess.run(["git", "-C", folder, "rev-parse", "--show-toplevel"],
                           capture_output=True, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    out = r.stdout.decode("utf-8", errors="replace").strip()
    return os.path.normpath(out) if r.returncode == 0 and out else None


def rel_path(data, path):
    """プロジェクトからの相対パス（/ 区切り）。プロジェクト外・別ドライブは None。"""
    try:
        rel = os.path.relpath(os.path.abspath(path), project_root(data))
    except ValueError:
        return None
    return None if rel.startswith("..") else rel.replace("\\", "/")


def check_path(rel):
    """A: 置き場の規則に反する書き込みなら、拒否の理由を返す。"""
    parts = rel.split("/")
    name = parts[-1]
    head = [p.lower() for p in parts[:2]]  # Windows は大文字小文字を区別しない
    checked = name.lower().endswith(".md") and name.lower() not in NOT_DOCS
    why = None
    if head == ["docs", "superpowers"]:
        why = "スキルの既定の置き場は使いません。"
    elif head == ["docs", "adr"] and len(parts) == 3 and checked and not re.fullmatch(r"\d{4}-.+\.md", name):
        why = "ADR のファイル名は NNNN-題.md（連番）にします。"
    elif head == ["docs", "spec"] and len(parts) == 3 and checked and re.match(r"\d{4}-\d{2}-\d{2}", name):
        why = "SPEC のファイル名に日付は付けません（機能ごとに1ファイル）。"
    return DENY_PATH.format(rel=rel, why=why, layout=LAYOUT) if why else None


def cells(line):
    """表の1行をセルに分ける。\\| は区切りにしない。"""
    return [c.strip() for c in re.split(r"(?<!\\)\|", line.strip("|"))]


def table_problem(columns, rows, tasks):
    """グラフの表の中身の誤りを1つ返す。なければ None。tasks は「### Task N」の番号の集合。"""
    if not rows:
        return "表にタスクの行がありません"
    needs = {}
    for row in rows:
        row = dict(zip(columns, row))
        number = re.match(r"\d+", row.get("タスク", ""))
        if not number:
            return f"タスクの列は番号で始めます（{row.get('タスク', '')}）"
        number = int(number[0])
        if number in needs:
            return f"タスクの番号 {number} が重複しています"
        need = row.get("先に必要なタスク", "")
        if need != "なし" and not re.fullmatch(r"\d+([ \t]*[,、・][ \t]*\d+)*", need):
            return f"先に必要なタスクは「なし」か番号の並びにします（{need}）"
        needs[number] = {int(n) for n in re.findall(r"\d+", need)}
    if set(needs) != tasks:
        return f"表の番号 {sorted(needs)} と「### Task N」の番号 {sorted(tasks)} が一致しません"
    unknown = set().union(*needs.values()) - set(needs)
    if unknown:
        return f"先に必要なタスク {sorted(unknown)} が存在しません"
    while needs:  # 先に必要なタスクが残っていないものから外す。外せなくなれば循環
        ready = [n for n, need in needs.items() if not need & set(needs)]
        if not ready:
            return f"依存が循環しています（{sorted(needs)}）"
        for n in ready:
            del needs[n]
    return None


def check_graph(rel, content):
    """A: docs/plans/ の直下の実装計画に、正しいグラフも理由つきの不要もなければ、拒否の理由を返す。

    実装計画とみなすのは、コードブロックの外に「### Task 番号」の見出しか、
    「Implementation Plan」を含む「# 」の題がある本文だけ（まとめ・引き継ぎメモは通す）。
    """
    parts = rel.lower().split("/")
    if parts[:-1] != ["docs", "plans"] or not parts[-1].endswith(".md") or parts[-1] in NOT_DOCS:
        return None
    fence, in_graph, is_plan = "", False, False
    columns, rows, in_table, tasks = None, [], False, set()
    for line in content.lstrip("\ufeff").splitlines():
        line = line.strip()
        mark = re.match(r"`{3,}(?=[^`]*$)|~{3,}", line)  # ``` の行は、後ろに ` がなければ開き
        if in_table and not line.startswith("|"):
            in_table = False
        if fence:  # コードブロックの中は読まない。同じ記号で、開きと同じ長さ以上の行が閉じ
            if mark and mark[0].startswith(fence) and line == mark[0]:
                fence = ""
        elif mark:
            fence = mark[0]
        elif task := re.match(r"### Task (\d+)", line):
            is_plan = True
            tasks.add(int(task[1]))
        elif line.startswith("# ") and "Implementation Plan" in line:
            is_plan = True
        elif line.startswith("## "):
            in_graph = line == "## グラフ"
        elif in_table:
            if not re.fullmatch(r"[|\-: \t]+", line):  # 区切りの行は読まない
                rows.append(cells(line))
        elif in_graph and columns is None and line.startswith("|") and GRAPH_COLUMNS <= set(cells(line)):
            columns, in_table = cells(line), True
        elif re.fullmatch(r"グラフ[ \t]*[:：][ \t]*不要[ \t]*[（(]\s*[^\s）)].*[）)]", line):
            return None
    if not is_plan:
        return None
    if columns is None:
        return DENY_GRAPH.format(rel=rel)
    why = table_problem(columns, rows, tasks)
    return DENY_TABLE.format(rel=rel, why=why) if why else None


def read(path):
    with open(path, encoding="utf-8-sig", errors="replace") as f:  # BOM 付き・UTF-8 でないファイルでも検査を止めない
        return f.read()


def md_files(folder):
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    return sorted(n for n in names if n.endswith(".md") and n.lower() not in NOT_DOCS
                  and os.path.isfile(os.path.join(folder, n)))


def committed_files(root):
    """HEAD にある全ファイル（/ 区切り）。取れなければ空。"""
    try:
        r = subprocess.run(["git", "-C", root, "ls-tree", "-r", "--name-only", "HEAD"],
                           capture_output=True, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return set()
    return set(r.stdout.decode("utf-8", errors="replace").split("\n")) if r.returncode == 0 else set()


def stray_problems(root):
    """スキルの既定の置き場に新しく作られた文書。commit 済みの文書は、この規則の前のものとして除く。"""
    found = []
    for base in STRAY_DIRS:
        for dirpath, _dirs, files in os.walk(os.path.join(root, *base.split("/"))):
            found += [os.path.relpath(os.path.join(dirpath, n), root).replace("\\", "/")
                      for n in files if n.endswith(".md")]
    if not found:
        return []
    committed = committed_files(root)
    return [f"{rel}: docs/spec/<機能>.md か docs/plans/<題>.md に移す" for rel in found if rel not in committed]


def ledger_problems(root):
    """B: docs/ の文書と台帳の食い違い。docs/spec・adr・plans のどれもなければ、台帳は検査しない。"""
    docs = os.path.join(root, "docs")
    problems = stray_problems(root)  # 置き場の規則に従うか決める前でも、スキルの既定の置き場は見逃さない
    kinds = [k for k in KINDS if os.path.isdir(os.path.join(docs, k))]
    if not kinds:
        return problems
    files = {k: md_files(os.path.join(docs, k)) for k in kinds}
    listed = [f"{k}/{n}" for k in kinds for n in files[k]]
    ledger_file = os.path.join(docs, "README.md")
    ledger = read(ledger_file) if os.path.isfile(ledger_file) else None
    if listed and ledger is None:
        problems.append("docs/README.md（台帳）がない")
    elif ledger is not None:
        problems += [
            f"docs/{item}: 台帳（docs/README.md）に載っていない" for item in listed
            if not re.search(r"(?<![\w/.-])" + re.escape(item) + r"(?![\w.-])", ledger, re.I)
        ]
    for n in files.get("plans", []):
        if re.search(STATE_RE + r"完了[ \t]*$", read(os.path.join(docs, "plans", n)), re.M):
            problems.append(f"docs/plans/{n}: 完了した計画。docs/plans/archive/ へ移す")
    for n in files.get("adr", []):
        m = re.search(STATE_RE + r"置換済み(.*)$", read(os.path.join(docs, "adr", n)), re.M)
        if m and not set(re.findall(r"\d{4}-[^\s)\]）」]+\.md", m.group(1))) & set(files["adr"]):
            problems.append(
                f"docs/adr/{n}: 置換済みだが、置き換えた ADR が docs/adr/ にない"
                "（書式は「状態: 置換済み（NNNN-題.md）」）")
    return problems


def deny(reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason,
    }}))


def pre_tool(data):
    tool_input = data.get("tool_input") or {}
    if data.get("tool_name") == "Bash":
        dirs = commit_dirs(tool_input.get("command") or "", data.get("cwd") or os.getcwd())
        for root in dict.fromkeys(filter(None, map(repo_root, dirs))):
            problems = ledger_problems(root)
            if problems:
                deny(DENY_LEDGER.format(items="\n".join("- " + p for p in problems[:10])))
                break
        return
    path = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not path or os.path.exists(path):  # 既存のファイルの編集は止めない（この規則の前からあるファイル）
        return
    rel = rel_path(data, path)
    reason = check_path(rel) if rel else None
    content = tool_input.get("content")
    if rel and not reason and data.get("tool_name") == "Write" and isinstance(content, str):
        reason = check_graph(rel, content)
    if reason:
        deny(reason)


def state_path(session_id):
    return os.path.join(STATE_DIR, re.sub(r"[^A-Za-z0-9_-]", "_", session_id or "unknown") + ".json")


def load_state(path):
    try:
        return json.loads(read(path))
    except (OSError, ValueError):
        return {"pending": []}


def save_state(path, state):
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f)


def prune_old_states():
    try:
        now = time.time()
        for name in os.listdir(STATE_DIR):
            p = os.path.join(STATE_DIR, name)
            if now - os.path.getmtime(p) > STATE_TTL_SEC:
                os.remove(p)
    except OSError:
        pass


def record(data):
    tool_input = data.get("tool_input") or {}
    path = tool_input.get("file_path") or tool_input.get("notebook_path")
    rel = rel_path(data, path) if path else None
    if not rel:
        return
    sp = state_path(data.get("session_id"))
    state = load_state(sp)
    if rel.lower().startswith("docs/spec/"):
        state = {"pending": [], "spec": True}  # SPEC を編集したセッションは、前後のソースの編集を反映済みとみなす
    elif is_target(rel) and not state.get("spec"):
        if rel not in state["pending"]:
            state["pending"].append(rel)
    else:
        return
    save_state(sp, state)


def check(data):
    sp = state_path(data.get("session_id"))
    pending = load_state(sp).get("pending") or []
    if not pending:
        return
    # 1回だけ block する。続行中（stop_hook_active）は通し、記録も捨てる
    save_state(sp, {"pending": []})
    docs = os.path.join(project_root(data), "docs")
    if data.get("stop_hook_active") or not any(os.path.isdir(os.path.join(docs, k)) for k in KINDS):
        return
    files = ", ".join(pending[:10]) + (" ほか" if len(pending) > 10 else "")
    print(json.dumps({"decision": "block", "reason": REASON_C.format(files=files)}))


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    data = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
    if mode == "pre-tool":
        pre_tool(data)
    elif mode == "record":
        record(data)
    elif mode == "check":
        prune_old_states()
        check(data)


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001 - Hook の失敗で作業を止めない
        pass
    sys.exit(0)
