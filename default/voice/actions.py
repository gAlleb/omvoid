"""Local voice commands. Transcripts are data, never shell commands."""

import json
import re
import subprocess
import unicodedata
from functools import lru_cache
from pathlib import Path


# Match Mango's keybindings. Only these fixed argv vectors can be executed.
_COMMANDS = {
    ("workspace", "previous"): ["mmsg", "dispatch", "viewtoleft,0"],
    ("workspace", "next"): ["mmsg", "dispatch", "viewtoright,0"],
    ("focus", "next"): ["mmsg", "dispatch", "focusstack,next"],
    ("focus", "previous"): ["mmsg", "dispatch", "focusstack,prev"],
    ("overview", None): ["mmsg", "dispatch", "toggleoverview"],
    ("launch", "browser"): ["omvoid-launch-browser"],
    ("launch", "terminal"): ["alacritty"],
    ("launch", "files"): ["nautilus"],
    ("launch", "editor"): ["omvoid-launch-editor"],
    ("launch", "calculator"): ["gnome-calculator"],
    ("launch", "telegram"): ["Telegram"],
    ("launch", "obsidian"): ["obsidian"],
    ("screenshot", None): ["omvoid-cmd-screenshot"],
    ("volume", "up"): ["swayosd-client", "--output-volume", "5"],
    ("volume", "down"): ["swayosd-client", "--output-volume", "-5"],
    ("volume", "mute"): ["swayosd-client", "--output-volume", "mute"],
    ("volume", "unmute"): ["swayosd-client", "--output-volume", "unmute"],
    ("brightness", "up"): ["swayosd-client", "--brightness", "+10"],
    ("brightness", "down"): ["swayosd-client", "--brightness", "-10"],
}
for number in range(1, 10):
    _COMMANDS["workspace", number] = ["mmsg", "dispatch", f"view,{number},0"]
for direction in ("left", "right", "up", "down"):
    _COMMANDS["focus", direction] = ["mmsg", "dispatch", f"focusdir,{direction}"]
for operation in ("play", "pause", "next", "previous"):
    _COMMANDS["media", operation] = ["playerctl", operation]


def _normalize(text: str) -> str:
    # Accept recognizer punctuation at the edges, never search inside a sentence.
    text = unicodedata.normalize("NFC", text).casefold().replace("ё", "е")
    return " ".join(text.strip(" .,!¡?¿…").replace(",", " ").split())


def _request(text, rules):
    # Strip only known request words. Keep negation and all other words intact.
    key = _normalize(text)
    for word in rules["please"]:
        key = (" " + key + " ").replace(" " + word + " ", " ").strip()
    for prefix in rules["requests"]:
        if key.startswith(prefix + " "):
            return key[len(prefix) + 1:]
    return key


@lru_cache(maxsize=4)
def _rules(language: str):
    if language not in ("en", "ru", "de", "es"):
        raise ValueError(f"Unsupported language: {language}")
    path = Path(__file__).with_name("commands") / f"{language}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    phrases = {}

    def add(phrase, name, value=None):
        key = _normalize(phrase)
        action = (name, value)
        if not key or action not in _COMMANDS or phrases.get(key, action) != action:
            raise ValueError(f"Invalid or ambiguous command in {path.name}: {phrase}")
        phrases[key] = action

    for command, variants in data["phrases"].items():
        name, _, value = command.partition(".")
        for variant in variants:
            add(variant, name, value or None)
    for app, aliases in data["apps"].items():
        for pattern in data["launch"]:
            for alias in aliases:
                add(pattern.replace("{app}", alias), "launch", app)
    for number, words in enumerate(data["numbers"], 1):
        for pattern in data["workspace"]:
            for word in [str(number), *words]:
                add(pattern.replace("{n}", word), "workspace", number)

    data["navigate"].sort(key=len, reverse=True)
    prefixes = "|".join(re.escape(p) for p in data["dictate"])
    dictate = re.compile(rf"(?:{prefixes})(?:\s*[:,.]\s*|\s+)(.+)", re.IGNORECASE)
    return phrases, dictate, {_normalize(p) for p in data["stop"]}, data


def parse(text: str, language: str) -> dict | None:
    phrases, dictate, _, rules = _rules(language)
    text = text.strip()
    if any(ord(c) < 32 for c in text):
        return None
    match = dictate.fullmatch(text)
    if match:
        payload = match[1].strip()
        if any(c.isalnum() for c in payload):
            return {"action": "dictate", "value": payload}
        return None
    key = _request(text, rules)
    command = phrases.get(key)
    if not command:
        # Strip a single navigation verb only from a complete destination.
        # Parakeet can hear "switch to" as "twitch to" in short phrases.
        for prefix in rules["navigate"]:
            if key.startswith(prefix + " "):
                target = phrases.get(key[len(prefix) + 1:])
                if target and (target[0] == "workspace" or target in (("focus", "next"), ("focus", "previous"))):
                    command = target
                    break
    if not command:
        import desktop
        import windows
        return desktop.match(key, language) or windows.match(key, language)
    name, value = command
    return {"action": name} if value is None else {"action": name, "value": value}


def is_stop(text: str, language: str) -> bool:
    _, _, stop, rules = _rules(language)
    return _request(text.strip(), rules) in stop


def examples(language: str) -> list[str]:
    return list(_rules(language)[3]["examples"])


def prepare(action: dict) -> list[str]:
    """Return real argv for a preview, keeping dictated text off the command line."""
    name, value = action.get("action"), action.get("value")
    if name == "dictate" and isinstance(value, str) and value.strip():
        return ["wl-copy", "--type", "text/plain;charset=utf-8"]
    if isinstance(name, str) and type(value) in (str, int, type(None)):
        argv = _COMMANDS.get((name, value))
        if argv:
            return argv.copy()
    raise ValueError("Unknown voice command or invalid value")


def execute(action: dict) -> None:
    if action.get("action") == "window":
        import windows
        return windows.focus(action.get("value"), action.get("name"))
    if action.get("action") == "app":
        import desktop
        return desktop.launch(action.get("value"))
    argv = prepare(action)
    if action["action"] in ("launch", "screenshot"):
        # GUI apps and interactive region selection must not block the listener.
        subprocess.Popen(argv, start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        # A focused window is no guarantee that a text field is still active.
        payload = action["value"].encode("utf-8") if action["action"] == "dictate" else None
        subprocess.run(argv, input=payload, check=True, timeout=5, stdout=subprocess.DEVNULL)
