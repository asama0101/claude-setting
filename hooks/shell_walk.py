"""Bash のコマンド行を、実行する順にたどる（delete_guard・overwrite_guard・docs_guard の共通部品）。

`cd`・かっこ・変数の代入を追い、各コマンドを、実行するフォルダと一緒に返す。コマンドは実行しない。
shortcut: if・for・case の分岐と繰り返しは、上から1回だけ通るものとして読む。
"""

import glob
import os
import re
import shlex
import tempfile
from dataclasses import dataclass

from delete_guard import SHELLS, _resolve, braces, clean, strip_prefix, unmark

OPERATOR = re.compile(r"&?[<>]+[&|]?|&&|\|\||[;|&\n()]")
SEQUENCE = re.compile(r"(?<!\$)\{[^{}]*\.\.[^{}]*\}")  # `{1..3}`。展開しない
XARGS_VALUE = {"-I", "-n", "-P", "-L", "-d", "-s", "-a", "-E"}


def tokens(text: str, strict: bool) -> list[tuple[bool, str]]:
    """(演算子か, 語) の並び。引用符が閉じないときは、strict なら ValueError、違えば区切りごとに読む。"""

    def read(part: str) -> list[tuple[bool, str]]:
        lex = shlex.shlex(part, posix=True, punctuation_chars="();<>|&\n")
        lex.whitespace, lex.whitespace_split, lex.commenters = " \t\r", True, ""
        found = []
        for t in lex:
            if t and set(t) <= set("();<>|&\n"):
                found += [(True, op) for op in OPERATOR.findall(t)]
            else:
                found.append((False, unmark(t)))
        return found

    try:
        return read(text)
    except ValueError:
        if strict:
            raise
    result = []
    for part in re.split(r"(&&|\|\||[;|\n])", text):
        try:
            result += read(part)
        except ValueError:
            result += [(False, w.strip("'\"")) for w in part.split()]
    return result


def substitute(text: str, names: dict, place: str | None) -> str:
    """同じコマンドで代入した変数と環境変数を展開する。分からない変数は、そのまま残す。"""

    def value(m: re.Match) -> str:
        name = m[1] or m[2]
        if name in names:
            return m[0] if names[name] is None else names[name]
        if name == "PWD":
            return place or m[0]
        if name == "HOME":
            return os.path.expanduser("~")
        # Windows の環境変数は大文字と小文字を区別しない。`$path` を PATH と取り違えない
        return os.environ.get(name, m[0]) if name.isupper() else m[0]

    return re.sub(r"\$(?:\{(\w+)\}|(\w+))", value, text)


@dataclass
class Command:
    name: str
    args: list[str]
    place: str | None  # 実行するフォルダ。分からなければ None
    known: str  # 最後に分かっていた、実在するフォルダ
    joined: bool  # 前のコマンドに && でつながる（前が成功したときだけ動く）
    certain: bool  # 必ず動く（&&・|| の後ろや、if・for の中ではない）
    names: dict
    dirs: set  # 同じコマンド行の mkdir で作ったフォルダ

    def locate(self, word: str, place: str | None = None) -> str | None:
        """語が指す絶対パス。分からなければ None。"""
        place = place or self.place
        word = substitute(word, self.names, place)
        if "{}" in word:  # find・xargs が埋める
            return None
        if os.name == "nt":  # Git Bash の /tmp は、Windows の一時フォルダ
            word = re.sub(
                r"^/tmp(?=/|$)", lambda _: tempfile.gettempdir().replace("\\", "/"), word
            )
        return _resolve(word, place)

    def paths(self, word: str) -> list[str] | None:
        """語が指すパスをすべて返す（`{a,b}` と `*` を展開する）。分からなければ None。"""
        found = []
        for w in braces(word):
            path = None if SEQUENCE.search(w) else self.locate(w)
            if path is None:
                return None
            if re.search(r"[*?\[]", w):
                raw = substitute(w, self.names, self.place)
                if os.path.isabs(path) and not re.match(r"[/~]|[A-Za-z]:", raw):
                    raw = os.path.join(glob.escape(self.place), raw)
                else:
                    raw = path
                hits = sorted(glob.glob(raw))
                if not hits and re.search(r"[*?]", w):
                    return None
                found += [os.path.realpath(h) for h in hits] or [path]
            else:
                found.append(path)
        return found


def walk(
    text: str,
    cwd: str | None,
    strict: bool = False,
    known: str | None = None,
    names: dict | None = None,
    dirs: set | None = None,
):
    """text の中の各コマンドを、Command として順に返す。"""
    text = clean(text)
    place, before, pushed, outer = cwd, None, [], []
    known, names = known or cwd or "", dict(names or {})
    dirs = set() if dirs is None else dirs
    joined = unsure = redirect = False
    certain, depth = True, 0
    words: list[str] = []

    def nested(script: str):
        return walk(script, place, strict, known, names, dirs)

    for inner in re.findall(r"`([^`]*)`", text):
        yield from nested(inner)
    text = re.sub(r"`[^`]*`", "$(:)", text)

    for is_operator, token in [*tokens(text, strict), (True, ";")]:
        if not is_operator:
            if not redirect:
                words.append(token)
            redirect = False
            continue
        if "<" in token or ">" in token:
            redirect = True
            if words and words[-1].isdigit():
                words.pop()
            continue
        redirect = False
        if token == "\n" and not words:
            continue

        # ここから、区切りまでの1コマンドを読む
        if words:
            if unsure and not joined:
                place = None  # 行き先のない cd の後。失敗して、元のフォルダのままかもしれない
            unsure = False
            for word in words:
                for inner in re.findall(r"\$\((.*)\)", word, re.DOTALL):
                    yield from nested(inner)
            while words and words[0] in ("then", "else", "do", "{"):
                depth += words[0] == "{"
                words = words[1:]
            if words and words[0] in ("if", "for", "while", "until", "case"):
                depth += 1
            elif words and words[0] in ("fi", "done", "esac", "}"):
                depth -= 1
            if words and all(re.match(r"\w+=", w) for w in words):
                assigned = words
            elif words and words[0] in ("export", "local", "declare", "readonly", "typeset"):
                assigned = [w for w in words[1:] if re.match(r"\w+=", w)]
            else:
                assigned = []
            for w in assigned:
                key, value = w.split("=", 1)
                # 分岐や繰り返しの中で変わる変数は、どちらの値か分からない
                known_value = not depth or key not in names
                names[key] = substitute(value, names, place) if known_value else None
            if len(words) > 1 and words[0] == "for":
                names[words[1]] = None  # 繰り返しのたびに変わる
            words = [] if assigned else strip_prefix(words)
        if words:
            name = os.path.basename(words[0]).lower().removesuffix(".exe")
            args = words[1:]
            certain = certain and not depth
            here = Command(name, args, place, known, joined, certain, names, dirs)
            plain = [a for a in args if a == "-" or not a.startswith("-")]
            if name == "read":
                names.update(dict.fromkeys(plain))
            elif name == "mkdir":
                for a in plain:
                    dirs.update(map(os.path.normcase, here.paths(a) or []))
            elif name in ("cd", "pushd", "popd"):
                if name == "pushd":
                    pushed.append(place)
                if name == "popd":
                    new = pushed.pop() if pushed else None
                elif plain[:1] == ["-"]:
                    new = before
                elif name == "pushd" and not plain:
                    new = None
                else:
                    new = here.locate(plain[0] if plain else "~")
                before, place = place, new
                if new and os.path.isdir(new):
                    known = new
                else:
                    unsure = new is not None and os.path.normcase(new) not in dirs
            elif name == "eval":
                yield from nested(" ".join(args))
            elif name in SHELLS:
                yield from nested(script_of(args))
            elif name == "xargs":
                mark = ""  # -I で決めた、埋める場所の印
                while args and args[0].startswith("-"):
                    option, size = args[0], 2 if args[0] in XARGS_VALUE else 1
                    if option.startswith("-I"):
                        mark = option[2:] or "".join(args[1:2])
                    elif option.startswith(("-i", "--replace")):
                        mark = option[2:] if option[1] == "i" else option[10:]
                        mark = mark or "{}"
                    args = args[size:]
                args = [a.replace(mark, "{}") for a in args] if mark else [*args, "{}"]
                yield from runs(here, args, nested)
            elif name == "find":
                for i, a in enumerate(args):
                    if a in ("-exec", "-execdir", "-ok", "-okdir"):
                        run = args[i + 1 :]
                        end = next((j for j, x in enumerate(run) if x in (";", "+")), None)
                        yield from runs(here, run[:end], nested)
            yield here
        words = []

        if token == "(":
            outer.append((place, known, before))
        elif token == ")":
            if outer:
                place, known, before = outer.pop()
            joined, certain = False, True
        else:
            joined = token == "&&"
            certain = token not in ("&&", "||")


def script_of(args: list[str]) -> str:
    """`bash -c '…'` の中身。なければ空。"""
    flag = next((i for i, a in enumerate(args) if re.match(r"-\w*c$", a)), None)
    return "" if flag is None else " ".join(args[flag + 1 : flag + 2])


def runs(here: Command, words: list[str], nested):
    """find・xargs が動かすコマンド。"""
    words = strip_prefix(words)
    if not words:
        return
    name = os.path.basename(words[0]).lower().removesuffix(".exe")
    if name in SHELLS:
        yield from nested(script_of(words[1:]))
    else:
        yield Command(
            name, words[1:], here.place, here.known, False, False, here.names, here.dirs
        )
