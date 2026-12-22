"""Per-user countdowns. A private FIFO cancels its own worker, never a PID."""

import errno
import os
from pathlib import Path
import re
import select
import shutil
import stat
import subprocess
import sys
import time

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from settings import RUNTIME

_DIR = RUNTIME / "timers"
_DONE = {"en": "Time’s up!", "ru": "Время вышло!", "de": "Zeit abgelaufen!", "es": "¡Se acabó el tiempo!"}
_NAME = re.compile(r"[^\W_][\w-]{0,31}")


def parse(cancel, duration, language, rules, number):
    if cancel:
        for label in rules["labels"]:
            cancel = cancel.removeprefix(label + " ")
        if _NAME.fullmatch(cancel):
            return dict(action="cancel_timer", value="named", name=cancel, language=language)
        return None
    result = dict(action="timer", language=language)
    for label in rules["labels"]:
        duration, _, name = duration.partition(" " + label + " ")
        if name:
            if not _NAME.fullmatch(name):
                return None
            result["name"] = name
            break
    units = {word: scale for scale, names in zip((1, 60, 3600), rules["units"]) for word in names.split()}
    duration = re.sub(r"(?<=\d)(?=[^\W\d_])", " ", duration)
    join = {"en": "and", "ru": "и", "de": "und", "es": "y"}[language]
    total, previous, words = 0, 86400, []
    for word in duration.split():
        if word not in units:
            words.append(word)
            continue
        if total and words[:1] == [join]:
            words.pop(0)
        n = number(" ".join(words), language)
        if not n or units[word] >= previous:
            return None
        previous = units[word]
        total += previous * n
        words.clear()
    if not words and 0 < total <= 86400:
        return dict(result, value=total)


def prepare(action):
    language, name, value = action.get("language"), action.get("name", ""), action.get("value")
    if language not in _DONE or not isinstance(name, str) or (name and not _NAME.fullmatch(name)):
        raise ValueError("Invalid timer language or name")
    if action.get("action") == "timer":
        if type(value) is not int or not 1 <= value <= 86400:
            raise ValueError("Invalid timer duration")
    elif action.get("action") != "cancel_timer" or value not in (("named",) if name else ("last", "all")):
        raise ValueError("Invalid timer cancellation")
    return [sys.executable, "-IB", str(Path(__file__).resolve()), language, str(value), name]


def _cancel(which, name):
    found = False
    for path in sorted(_DIR.glob("*.fifo"), reverse=True):
        if name and path.stem.partition("-")[2] != name:
            continue
        try:
            fd = os.open(path, os.O_NONBLOCK | os.O_WRONLY | os.O_NOFOLLOW)
        except OSError as exc:
            if exc.errno == errno.ENXIO and path.is_fifo():
                path.unlink(missing_ok=True)  # Worker exited without cleaning up.
            continue
        try:
            if not stat.S_ISFIFO(os.fstat(fd).st_mode):
                continue
            os.write(fd, b"x")
            path.unlink(missing_ok=True)
            found = True
            if which != "all":
                break
        finally:
            os.close(fd)
    return found


def _start(language, seconds, name):
    if not shutil.which("notify-send"):
        raise RuntimeError("notify-send is required for timers")
    _DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = _DIR / f"{time.time_ns()}-{name}.fifo"
    os.mkfifo(path, 0o600)
    # The single-threaded helper opens the channel before acknowledging start.
    fd = os.open(path, os.O_RDWR | os.O_NONBLOCK | os.O_NOFOLLOW)
    if os.fork():
        os.close(fd)
        return
    try:
        os.setsid()
        with open(os.devnull, "r+b") as null:
            for stream in (0, 1, 2):
                os.dup2(null.fileno(), stream)
        if not select.select([fd], [], [], seconds)[0]:
            subprocess.run(["notify-send", "-a", "OMVOID Voice", "-u", "critical",
                            "-h", "string:sound-name:alarm-clock-elapsed", _DONE[language], name], timeout=5)
    finally:
        os.close(fd)
        path.unlink(missing_ok=True)


if __name__ == "__main__":
    lang, value, name = sys.argv[1:]
    is_timer = value.isdecimal()
    prepare(dict(action="timer" if is_timer else "cancel_timer", language=lang,
                 value=int(value) if is_timer else value, name=name))
    if is_timer:
        _start(lang, int(value), name)
    elif not _cancel(value, name):
        sys.exit(3)
