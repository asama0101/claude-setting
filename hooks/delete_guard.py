"""PreToolUse hook: 外への削除を拒否し、戻せない上書きになる mv・cp の前に確認を出す。

- 削除: プロジェクトとスクラッチパッドの外なら拒否する。中の削除には何も返さない（通常の権限の判定に任せる）。
- mv・cp: 判定は overwrite_guard.py。時間切れや失敗で削除の拒否を失わないよう、削除の判定のあとに行う。
shortcut: コマンドの文字列だけを見る。スクリプトの中の削除と上書き、`>` などでの上書きは
防げない。必要になったら sandbox（WSL2）を使う。
"""

import json
import os
import re
import shlex
import sys
import tempfile
from pathlib import Path

DELETE = {"rm", "rmdir", "unlink", "shred"}
PREFIX = {
    "sudo",
    "command",
    "env",
    "nohup",
    "time",
    "nice",
    "timeout",
    "exec",
    "if",
    "then",
    "else",
    "elif",
    "do",
    "while",
    "until",
    "{",
    "!",
}
# 前置きのコマンドの、値を取るオプション（`env -u X rm …` の X を、コマンドと読まない）
PREFIX_VALUE = {"env": "uC", "timeout": "sk", "nice": "n", "sudo": "ugpCDhrtT"}
SHELLS = {"bash", "sh", "zsh", "dash"}
MENTIONS_DELETE = re.compile(
    r"\b(rm|rmdir|unlink|shred|Remove-Item)\b|-delete\b", re.IGNORECASE
)
MENTIONS_COPY = re.compile(r"\b(mv|cp)\b")
HEREDOC = re.compile(
    r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?^\s*\2\s*$", re.DOTALL | re.MULTILINE
)
REASON = (
    "プロジェクトとスクラッチパッドの外（または削除先を判定できないもの）の削除は拒否します。"
    "必要なときは、ユーザーが `!` を付けて自分の端末で実行してください。対象: "
)
OVERWRITE_REASON = (
    "移動・コピーの行き先に同じ名前のものがあるか、行き先を判定できません。"
    "上書きすると、元の内容は Git で戻せません。実行してよいですか。対象: "
)


def _resolve(text: str, base: str | None) -> str | None:
    """パスを絶対パスにする。変数などで決まらないときは None。"""
    if "$" in text or "`" in text:
        return None
    if os.name == "nt":
        text = re.sub(r"^/([a-zA-Z])(?=/|$)", r"\1:/", text)
    text = os.path.expanduser(text)
    if not os.path.isabs(text):
        if base is None:
            return None
        text = os.path.join(base, text)
    return os.path.realpath(text)


def _below(path: str, root: str) -> tuple[str, ...] | None:
    """path が root の中なら、root からの部品を返す（root 自身は空）。"""
    path, root = os.path.normcase(path), os.path.normcase(os.path.realpath(root))
    try:
        return Path(path).relative_to(root).parts
    except ValueError:
        return None


def braces(word: str) -> list[str]:
    """`a{b,c}` を `ab`・`ac` にする。"""
    m = re.search(r"(?<!\$)\{([^{}]*,[^{}]*)\}", word)
    if not m:
        return [word]
    head, tail = word[: m.start()], word[m.end() :]
    return [w for part in m[1].split(",") for w in braces(head + part + tail)]


def _allowed(target: str, base: str | None, project: str, contents: bool) -> bool:
    """contents は、target 自体でなく、その中身を消すとき True。"""
    if "$" in target or "`" in target:
        return False
    if len(each := braces(target)) > 1:
        return all(_allowed(t, base, project, contents) for t in each)
    parts = re.split(r"[\\/]", target)
    for i, part in enumerate(parts):
        if any(c in part for c in "*?[{"):
            rest = parts[i:]
            if part.startswith(".") or ".." in rest or ".git" in rest:
                return False
            target, contents = "/".join(parts[:i]) or ("/" if i else "."), True
            break
    path = _resolve(target, base)
    if path is None:
        return False
    scratch = _below(path, os.path.join(tempfile.gettempdir(), "claude"))
    if scratch is not None and "scratchpad" in scratch:
        return True
    inside = _below(path, project)
    # ホームやドライブの直下を開いているときは、全体が対象になるので許可しない
    if inside is None or _below(os.path.expanduser("~"), project) is not None:
        return False
    return ".git" not in inside and (contents or bool(inside))


# 引用符や `\` が付いた記号。区切りと読まないよう、別の文字に替えておく
MARKS = {"(": "\ue000", ")": "\ue001", ";": "\ue002"}
ANSI_QUOTE = re.compile(r"\$'((?:[^'\\]|\\.)*)'", re.DOTALL)
LINE_JOIN = re.compile(r"\\\r?\n")
FD_NUMBER = re.compile(r"\d+(?=[<>])")  # `2>` の 2。`2024 >` のように離れていれば、ただの引数
WORD_BREAKS = {" ", "\t", "\r", "\n", ";", "&", "|", "(", "$("}


def unmark(word: str) -> str:
    for char, mark in MARKS.items():
        word = word.replace(mark, char)
    return word


def clean(text: str) -> str:
    r"""行のつなぎ（行末の `\`）をつなぎ、ヒアドキュメントの本文とコメントを除く。

    実行されないバッククォートと `$(`（単一引用符の中と、`\` の後ろ）は、実行と読まないように替える。
    替えた語は `$_` を含むので、パスとしては「分からない」になる。
    """
    text = HEREDOC.sub(r"\3", text)
    out, quotes, i = [], [], 0
    while i < len(text):
        c, top = text[i], quotes[-1] if quotes else ""
        size = 1
        begins = not out or out[-1] in WORD_BREAKS  # 語の先頭か。`\ ` の後ろは、語の続き
        if top == "'":
            if c == "'":
                quotes.pop()
            elif c == "`" or text.startswith("$(", i):
                c = "$_"
        elif c == "\\":
            if end := LINE_JOIN.match(text, i):
                i = end.end()
                continue
            c, size = text[i : i + 2], 2
            if c == "\\`" or text.startswith("\\$(", i):
                c = "$_"
            elif top != '"':
                c = MARKS.get(c[1:], c)
        elif top != '"' and (ansi := ANSI_QUOTE.match(text, i)):
            c, size = "'" + re.sub(r"\\.|[`$]", "$_", ansi[1]) + "'", len(ansi[0])
        elif top != '"' and c in "'\"" and text[i + 1 : i + 3] in (f"({c}", f"){c}", f";{c}"):
            c, size = MARKS[text[i + 1]], 3
        elif c == "'" and top != '"':
            quotes.append(c)
        elif c == '"':
            quotes.pop() if top == '"' else quotes.append(c)
        elif text.startswith("$(", i):
            quotes.append("(")
            c, size = "$(", 2
        elif c == "(" and top != '"':
            quotes.append("(")
        elif c == ")" and top == "(":
            quotes.pop()
        elif begins and top != '"' and (number := FD_NUMBER.match(text, i)):
            out.append(" ")  # 前後の記号がつながって、別の記号にならないように
            i = number.end()
            continue
        elif c == "#" and top != '"' and begins:
            i = text.find("\n", i)
            if i < 0:
                break
            continue
        out.append(c)
        i += size
    return "".join(out)


def _segments(command: str, tidy: bool):
    """コマンドを (語の並び, かっこの増減) に分ける。tidy は、clean() で整えた後なら True。"""
    lex = shlex.shlex(command, posix=True, punctuation_chars="();<>|&\n")
    lex.whitespace, lex.whitespace_split, lex.commenters = " \t\r", True, ""
    words, redirect = [], False
    for token in lex:
        if token and set(token) <= set("();<>|&\n"):
            if "<" in token or ">" in token:
                redirect = True
                if not tidy and words and words[-1].isdigit():
                    words.pop()
                continue
            yield words, 0
            words = []
            for c in token:
                if c in "()":
                    yield [], 1 if c == "(" else -1
        elif redirect:
            redirect = False
        else:
            words.append(unmark(token))
    yield words, 0


def _shell_deletes(args: list[str]) -> bool:
    """find・xargs が、sh などを通して削除しそうか。中身は追わず、削除の語があれば True。"""
    text = " ".join(args).replace("--rm", "")  # `docker run --rm` は削除ではない
    runs_shell = any(os.path.basename(a) in SHELLS for a in args)
    return runs_shell and bool(MENTIONS_DELETE.search(text))


def _removes_found(args: list[str]) -> bool:
    """`find 起点 … -exec sh -c 'rm "$1"' _ {} ;` の形か。見つけたものだけを消すと分かる、唯一の形。"""
    runs = [i for i, a in enumerate(args) if a.startswith(("-exec", "-ok"))]
    if len(runs) != 1 or args[0].startswith("-"):
        return False
    shell, flag, script, *rest = [*args[runs[0] + 1 :], "", "", ""]
    return (
        args[runs[0]] == "-exec"
        and shell in SHELLS
        and flag == "-c"
        and bool(re.fullmatch(r'rm (-[rfv]+ )?(-- )?"\$1"', script))
        and [a for a in rest if a][1:] in (["{}"], ["{}", ";"], ["{}", "+"])
    )


def strip_prefix(words: list[str]) -> list[str]:
    """sudo・env・then などの前置きと、先頭の変数の代入を除く。"""
    prefix = ""
    while words and (
        words[0] in PREFIX
        or re.match(r"\w+=", words[0])
        or (prefix and re.match(r"-|\d", words[0]))
    ):
        option = words[0]
        prefix = option if option in PREFIX else prefix
        value = re.match(r"-\w$", option) and option[1] in PREFIX_VALUE.get(prefix, "")
        words = words[2 if value else 1 :]
    return words


def check(command: str, cwd: str | None, project: str) -> str | None:
    r"""拒否する理由を返す。問題がなければ None。

    そのままの形と、整えた形（行のつなぎや `\(` を解いたもの）の両方で見て、どちらかで引っかかれば拒否する。
    """
    return _check(command, cwd, project, False) or _check(command, cwd, project, True)


def _check(command: str, cwd: str | None, project: str, tidy: bool) -> str | None:
    if tidy:
        command = clean(command)
    else:
        command = LINE_JOIN.sub("\n", HEREDOC.sub(r"\3", command))
    for inner in re.findall(r"`([^`]*)`", command):
        if reason := _check(inner, cwd, project, tidy):
            return reason
    command = re.sub(r"`[^`]*`", "$SUB", command)
    try:
        segments = list(_segments(command, tidy))
    except ValueError:
        return REASON + command if MENTIONS_DELETE.search(command) else None

    base, stack = cwd, []
    for words, depth in segments:
        if depth == 1:
            stack.append(base)
        elif depth == -1 and stack:
            base = stack.pop()
        for word in words:
            for inner in re.findall(r"\$\((.*)\)", word, re.DOTALL):
                if reason := _check(inner, base, project, tidy):
                    return reason
        words = strip_prefix(words)
        if not words:
            continue
        name, args = os.path.basename(words[0]).lower().removesuffix(".exe"), words[1:]
        denied = REASON + " ".join(words)
        if name in ("cd", "pushd"):
            paths = [a for a in args if not a.startswith("-")]
            base = _resolve(paths[0] if paths else "~", base)
        elif name == "popd":
            base = None
        elif name in SHELLS or name == "eval":
            flag = next((i for i, a in enumerate(args) if re.match(r"-\w*c$", a)), None)
            script = (
                " ".join(args)
                if name == "eval"
                else (" ".join(args[flag + 1 : flag + 2]) if flag is not None else "")
            )
            if script and (reason := _check(script, base, project, tidy)):
                return reason
        elif name in ("powershell", "pwsh", "cmd"):
            if re.search(
                r"\b(Remove-Item|rmdir|rm|del|erase|rd|ri)\b",
                " ".join(args),
                re.IGNORECASE,
            ):
                return denied
        elif name == "xargs":
            if any(os.path.basename(a) in DELETE for a in args):
                return denied
            if _shell_deletes(args):
                return denied
        elif name == "find":
            runs_delete = any(
                a in ("-exec", "-execdir") and os.path.basename(args[i + 1]) in DELETE
                for i, a in enumerate(args[:-1])
            )
            roots = []
            for a in args:
                if a.startswith(("-", "!", "(")):
                    break
                roots.append(a)
            removes_found = _removes_found(args)
            if _shell_deletes(args) and not removes_found:
                return denied
            if "-delete" in args or runs_delete or removes_found:
                if not all(_allowed(r, base, project, True) for r in roots or ["."]):
                    return denied
        elif name in DELETE:
            end = args.index("--") if "--" in args else len(args)
            targets = [a for a in args[:end] if not a.startswith("-")] + args[end + 1 :]
            if not all(_allowed(t, base, project, False) for t in targets):
                return denied
    return None


def main() -> None:
    data = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
    command = data.get("tool_input", {}).get("command", "")
    if data.get("tool_name") != "Bash" or not command:
        return
    cwd = data.get("cwd") or os.getcwd()
    try:
        reason = check(command, cwd, os.environ.get("CLAUDE_PROJECT_DIR") or cwd)
    except Exception as exc:  # noqa: BLE001 - 判定に失敗した削除は、通さない
        reason = (
            f"{REASON}{command}（判定の失敗: {exc}）"
            if MENTIONS_DELETE.search(command)
            else None
        )
    decision = "deny"
    if not reason:
        try:
            from overwrite_guard import find

            asks = find(command, cwd)
        except Exception as exc:  # noqa: BLE001 - 判定に失敗した上書きは、確認に回す
            asks = [f"{command}（判定の失敗: {exc}）"] if MENTIONS_COPY.search(command) else []
        if asks:
            decision, reason = "ask", OVERWRITE_REASON + " / ".join(asks)
    if reason:
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": decision,
                        "permissionDecisionReason": reason,
                    }
                }
            )
        )


if __name__ == "__main__":
    main()
