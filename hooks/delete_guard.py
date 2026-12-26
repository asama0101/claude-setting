"""PreToolUse hook: プロジェクトとスクラッチパッドの外への削除を拒否する。

中の削除には何も返さない（通常の権限の判定に任せる）。
shortcut: コマンドの文字列だけを見る。スクリプトの中の削除と、削除以外の上書き
（mv・`>` など）は防げない。必要になったら sandbox（WSL2）を使う。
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
MENTIONS_DELETE = re.compile(
    r"\b(rm|rmdir|unlink|shred|Remove-Item)\b|-delete\b", re.IGNORECASE
)
HEREDOC = re.compile(
    r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?^\s*\2\s*$", re.DOTALL | re.MULTILINE
)
REASON = (
    "プロジェクトとスクラッチパッドの外（または削除先を判定できないもの）の削除は拒否します。"
    "必要なときは、ユーザーが `!` を付けて自分の端末で実行してください。対象: "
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


def _allowed(target: str, base: str | None, project: str, contents: bool) -> bool:
    """contents は、target 自体でなく、その中身を消すとき True。"""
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


def _segments(command: str):
    """コマンドを (語の並び, かっこの増減) に分ける。"""
    lex = shlex.shlex(command, posix=True, punctuation_chars="();<>|&\n")
    lex.whitespace, lex.whitespace_split, lex.commenters = " \t\r", True, ""
    words, redirect = [], False
    for token in lex:
        if token and set(token) <= set("();<>|&\n"):
            if "<" in token or ">" in token:
                redirect = True
                if words and words[-1].isdigit():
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
            words.append(token)
    yield words, 0


def check(command: str, cwd: str, project: str) -> str | None:
    """拒否する理由を返す。問題がなければ None。"""
    command = HEREDOC.sub(r"\3", command)
    for inner in re.findall(r"`([^`]*)`", command):
        if reason := check(inner, cwd, project):
            return reason
    command = re.sub(r"`[^`]*`", "$SUB", command)
    try:
        segments = list(_segments(command))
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
                if reason := check(inner, base or cwd, project):
                    return reason
        prefixed = False
        while words and (
            words[0] in PREFIX
            or re.match(r"\w+=", words[0])
            or (prefixed and re.match(r"-|\d", words[0]))
        ):
            prefixed = prefixed or words[0] in PREFIX
            words = words[1:]
        if not words:
            continue
        name, args = os.path.basename(words[0]).lower().removesuffix(".exe"), words[1:]
        denied = REASON + " ".join(words)
        if name in ("cd", "pushd"):
            paths = [a for a in args if not a.startswith("-")]
            base = _resolve(paths[0] if paths else "~", base)
        elif name == "popd":
            base = None
        elif name in ("bash", "sh", "zsh", "eval"):
            flag = next((i for i, a in enumerate(args) if re.match(r"-\w*c$", a)), None)
            script = (
                " ".join(args)
                if name == "eval"
                else (" ".join(args[flag + 1 : flag + 2]) if flag is not None else "")
            )
            if script and (reason := check(script, base or cwd, project)):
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
        elif name == "find":
            runs_delete = any(
                a in ("-exec", "-execdir") and os.path.basename(args[i + 1]) in DELETE
                for i, a in enumerate(args[:-1])
            )
            if "-delete" in args or runs_delete:
                roots = []
                for a in args:
                    if a.startswith(("-", "!")):
                        break
                    roots.append(a)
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
    if reason:
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": reason,
                    }
                }
            )
        )


if __name__ == "__main__":
    main()
