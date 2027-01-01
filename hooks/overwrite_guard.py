"""戻せない上書きになる mv・cp を見つける（delete_guard.py が、確認を出すために呼ぶ）。

行き先に同じ名前のものがあり、Git で戻せなければ「確認が要る」とする。判定できないときも同じ。
スクラッチパッドの中は数えない。
shortcut: コマンドの文字列だけを見る。スクリプトの中の上書き、`bash <<EOF` の中、`>`・`git mv -f`・
rsync・install などでの上書きは見つけない。
"""

import os
import re
import subprocess
import tempfile
import time

from delete_guard import MENTIONS_COPY, _below
from shell_walk import Command, walk

WINDOWS = re.compile(
    r"(^|[;|&{(\n]|\s-c\w*|\s//?c)\s*['\"]?(Copy-Item|Move-Item|copy|move|cp|mv|cpi|mi)(?=\s|$)",
    re.IGNORECASE,
)
MAX_FILES = 5000
GIT_SECONDS = 5.0  # Hook の制限時間（15秒）を超えないための、Git の呼び出しの合計


class Overwrites:
    """1回のコマンド行の中で、書いた場所と空いた場所を覚えながら判定する。"""

    def __init__(self) -> None:
        self.written: set[str] = set()
        self.vacated: set[str] = set()  # mv で空いた場所。前が成功したときだけ信じる
        self.removed: set[str] = set()  # rm で消す場所。消してよいかは delete_guard が見る
        self.moved: list[tuple[str, str]] = []  # フォルダの (置いた先, 元)
        self.files = 0
        self.deadline = time.monotonic() + GIT_SECONDS

    def exists(self, path: str) -> bool:
        key = os.path.normcase(path)
        while self.vacated or self.removed:
            if key in self.vacated or key in self.removed:
                return False
            parent = os.path.dirname(key)
            if parent == key:
                break
            key = parent
        return os.path.lexists(path)

    def filled(self, dest: str) -> bool:
        """同じコマンド行で先に置いたフォルダの中に、dest と同じ名前のものがあるか。"""
        key = os.path.normcase(dest)
        return any(
            key.startswith(put + os.sep) and os.path.lexists(src + key[len(put) :])
            for put, src in self.moved
        )

    def check(self, c: Command) -> bool:
        """c が、確認の要る上書きなら True。"""
        words, folder, direct, safe = options(c.name, c.args)
        if folder is None:
            if len(words) == 1 and len(c.paths(words[0]) or [0, 0]) < 2:
                return False  # 引数が足りず、コマンドが失敗する
            if not words:
                return False
        elif not words:
            return False

        targets = c.paths(folder) if folder is not None else None
        sources: list[tuple[str, bool]] | None = []
        for i, word in enumerate(words):
            found = c.paths(word)
            if folder is None and i == len(words) - 1:
                targets = found[-1:] if found else None
                found = found[:-1] if found else []
            if found is None:
                sources = None
            elif sources is not None:
                # `フォルダ/.` は、中身を行き先に直接入れる
                sources += [(f, bool(re.search(r"(^|/)\.$", word))) for f in found]
        if not targets or len(targets) != 1:
            return not safe
        target = targets[0]
        if in_scratchpad(target):
            return False
        if sources is None:
            return not safe

        last = folder if folder is not None else words[-1]
        into = not direct and (
            folder is not None
            or len(sources) > 1
            or last.endswith("/")
            or os.path.normcase(target) in c.dirs
            or (os.path.isdir(target) and self.exists(target))
        )
        hits, twice = [], False
        for src, contents in sources:
            inside = into and not contents
            dest = os.path.join(target, os.path.basename(src)) if inside else target
            key = os.path.normcase(dest)
            twice = twice or key in self.written or self.filled(dest)
            hits += self.collisions(src, dest)
            self.written.add(key)
            if os.path.isdir(src):
                self.moved.append((key, src))
            # 自分の中へは移せず、元の場所に残る
            itself = _below(target, src) is not None
            if c.name == "mv" and not safe and not itself:
                self.vacated.add(os.path.normcase(src))
                self.written.discard(os.path.normcase(src))
        if safe:
            return False
        return twice or bool(hits and not self.recoverable(hits, target))

    def collisions(self, src: str, dest: str) -> list[str]:
        """src を dest に置くと、中身が消えるファイル。"""
        if not self.exists(dest):
            return []
        if not os.path.exists(src):
            return [dest]  # 同じコマンド行で作るもの。中身は分からない
        if os.path.exists(dest) and os.path.samefile(src, dest):
            return []
        if os.path.isdir(src) != os.path.isdir(dest):
            return []  # ファイルとフォルダは置き換わらず、コマンドが失敗する
        if not os.path.isdir(src):
            return [dest]
        found = []
        for folder, _, files in os.walk(src, onerror=_raise):
            for name in files:
                self.files += 1
                if self.files > MAX_FILES:
                    raise OverflowError("ファイルが多すぎる")
                other = os.path.join(dest, os.path.relpath(folder, src), name)
                if self.exists(os.path.normpath(other)):
                    found.append(os.path.normpath(other))
        return found

    def recoverable(self, hits: list[str], target: str) -> bool:
        """hits の今の内容が、すべて Git にコミット済みか。"""
        base = target if os.path.isdir(target) else os.path.dirname(target)
        names = [os.path.relpath(h, base).replace("\\", "/") for h in hits]
        only = names if len(names) <= 50 else ["."]  # コマンド行の長さの上限を避ける

        def git(*args: str) -> set[str]:
            left = self.deadline - time.monotonic()
            out = subprocess.run(
                ["git", "--no-optional-locks", "--literal-pathspecs", "-C", base]
                + [*args, "-z", "--", *only],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=max(left, 0.01),
                check=True,
            ).stdout.decode("utf-8", errors="replace")
            return {os.path.normcase(n) for n in out.split("\0") if n}

        try:
            tracked = git("ls-files")
            changed = git("diff", "--name-only", "--relative", "HEAD")
        except (OSError, subprocess.SubprocessError):
            return False
        keys = {os.path.normcase(n) for n in names}
        return keys <= tracked and not keys & changed


def _raise(error: OSError) -> None:
    raise error


def in_scratchpad(path: str) -> bool:
    parts = _below(path, os.path.join(tempfile.gettempdir(), "claude"))
    return parts is not None and "scratchpad" in parts


def options(name: str, args: list[str]) -> tuple[list[str], str | None, bool, bool]:
    """mv・cp の引数を (パス, -t のフォルダ, -T か, 上書きしない指定か) に分ける。"""
    words, folder, direct, backup, modes, i = [], None, False, False, [], 0
    while i < len(args):
        a, i = args[i], i + 1
        if a == "--":
            words += args[i:]
            break
        if a.startswith("--"):
            option, _, value = a.partition("=")
            if len(option) > 3 and "--target-directory".startswith(option):
                folder = value or "".join(args[i : i + 1])
                i += not value
            elif option == "--suffix":
                i += not value
            elif option == "--backup":
                backup = value not in ("none", "off")
            elif option == "--parents":
                raise ValueError("行き先に元のフォルダの構成が付く。追わずに確認に回す")
            elif option == "--no-target-directory":
                direct = True
            elif option == "--no-clobber" or a == "--update=none":
                modes.append("n")
            elif option == "--force":
                modes.append("f")
        elif len(a) > 1 and a[0] == "-":
            for j, flag in enumerate(a[1:], 2):
                if flag in "tS":
                    value = a[j:] or "".join(args[i : i + 1])
                    i += not a[j:]
                    folder = value if flag == "t" else folder
                    break
                direct = direct or flag == "T"
                backup = backup or flag == "b"
                if flag in "nfi":
                    modes.append(flag)
        else:
            words.append(a)
    # mv は最後の指定が、cp は -n が勝つ
    keep = "n" in modes if name == "cp" else modes[-1:] == ["n"]
    return words, folder, direct, keep or backup


def find(command: str, cwd: str) -> list[str]:
    """確認が要る mv・cp を返す。なければ空。"""
    asks, state = [], Overwrites()
    try:
        for c in walk(command, cwd, strict=True):
            if not c.joined:
                state.vacated.clear()
            shown = " ".join([c.name, *c.args])
            if c.name == "rm":
                folders = any(re.match(r"-\w*[rR]|--recursive$", a) for a in c.args)
                gone = state.removed if c.certain else state.vacated
                for a in c.args:
                    if not a.startswith("-"):
                        # -r がなければ、フォルダの rm は失敗して残る
                        paths = [p for p in c.paths(a) or [] if folders or not os.path.isdir(p)]
                        gone.update(map(os.path.normcase, paths))
            elif c.name in ("powershell", "pwsh", "cmd"):
                if WINDOWS.search(" " + " ".join(c.args)):
                    asks.append(shown)
            elif c.name in ("mv", "cp"):
                try:
                    unsafe = state.check(c)
                except (OSError, ValueError, OverflowError):
                    unsafe = True  # 読めないフォルダなど、判定できないもの
                if unsafe:
                    asks.append(shown)
    except Exception:  # noqa: BLE001 - 読み取れないコマンドは、確認に回す
        if MENTIONS_COPY.search(command):
            asks.append(command)
    return asks
