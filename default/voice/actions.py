"""Local voice commands. Transcripts are data, never shell commands."""

import json
import re
import subprocess
import unicodedata
from functools import lru_cache
from pathlib import Path

import models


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


def request(text, language):
    # Strip only known request words. Keep negation and all other words intact.
    rules = vocabulary(language)
    key = _normalize(text.replace("’", "'"))
    for word in rules["please"]:
        key = (" " + key + " ").replace(" " + word + " ", " ").strip()
    for prefix in rules["requests"]:
        if key.startswith(prefix + " "):
            return key[len(prefix) + 1:]
    return key


def is_question(text: str, language: str) -> bool:
    """Allow recognizable questions and reasoning requests, never a miss by default."""
    rules = vocabulary(language)
    key = request(text, language)
    # A navigation request can start with a question verb, e.g. "переведи меня на".
    if language == "ru":
        key = key.removeprefix("а ")
        if key.startswith("переведи на "):
            return not re.match(r"переведи на (?:\d|(?:\S+ )?(?:рабочий )?(?:стол|экран)\b)", key)
    if any(key == p or key.startswith(p + " ") for p in rules["navigate"]):
        return False
    # "Switch to Brave" can lose its first consonant. Never treat it as a question.
    if language == "en" and key.startswith("which to "):
        return False
    return any(key.startswith(p + " ") or key.startswith(p + ": ") for p in rules["questions"])


def _command_words(key, language):
    # Only repair known transcription errors. Keep numbers, negations and
    # unknown words intact. The whole command must still match.
    if language == "ru":
        key = re.sub(r"^(?:пей?ди ?на|пе иди на) ", "перейди на ", key)
        key = re.sub(r"^(?:пиключись|переключайсь) на ", "переключись на ", key)
        key = re.sub(r"\bрабочий (?:сто|в стол)$", "рабочий стол", key)
        key = re.sub(r"\b([1-9])[- ]?(?:ый|ой|ий|й)\b", r"\1", key)
    elif language == "en":
        key = re.sub(r"^(?:[tpf]witch|twich) ", "switch ", key)
        key = re.sub(r"\bdesk (?:top|thelp)\b", "desktop", key)
        key = re.sub(r"\bwork[ -]?(?:spaces?|spiece)\b", "workspace", key)
    return key


@lru_cache(maxsize=4)
def vocabulary(language: str):
    if language not in ("en", "ru", "de", "es"):
        raise ValueError(f"Unsupported language: {language}")
    path = Path(__file__).with_name("commands") / f"{language}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["navigate"].sort(key=len, reverse=True)
    return data


@lru_cache(maxsize=4)
def _cardinals(language):
    rules = vocabulary(language)
    small = _normalize(rules["small"]).split()
    words = {word: i for i, word in enumerate(small)}
    words.update(rules["extra"])
    for n, tens in enumerate(_normalize(rules["tens"]).split(), 2):
        words[tens] = n * 10
        for digit, unit in enumerate(small[1:10], 1):
            name = tens + " " + unit
            if language == "de":
                name = ("ein" if digit == 1 else unit) + "und" + tens
            elif language == "es":
                name = "veinti" + unit if n == 2 else tens + " y " + unit
            elif language == "ru" and digit in (1, 2):
                words[tens + (" одну" if digit == 1 else " две")] = n * 10 + digit
            words[name] = n * 10 + digit
    return words


def number(text, language):
    if re.fullmatch(r"[0-9]{1,6}", text):
        return int(text)
    if language == "en":
        text = re.sub(r"(?<=[a-z])-(?=[a-z])", " ", text)
    return _cardinals(language).get(text)


def is_cancel_answer(text, language):
    return request(text, language) in vocabulary(language)["cancel_answer"]


def _argument(key, prefixes):
    prefix = max((p for p in prefixes if key.startswith(p + " ")), key=len, default="")
    return key[len(prefix) + 1:] if prefix else ""


_VOICE_NAMES = {
    "ирина": "irina", "ирину": "irina", "ирины": "irina", "дмитрий": "dmitri",
    "дмитрия": "dmitri", "dmitry": "dmitri", "dmitriy": "dmitri", "райан": "ryan",
    "райана": "ryan", "лессак": "lessac", "торстен": "thorsten", "керстин": "kerstin",
    "dave": "davefx", "dave fx": "davefx", "carl": "carlfm", "carl fm": "carlfm",
}


def voice_choice(text, cfg):
    """A relative voice change stays in the reply language, even with a different input language."""
    lang = cfg["reply_language"]
    key = request(text, cfg["language"])
    choices = vocabulary(cfg["language"]).get("voice_choices", {})
    for role, phrases in choices.items():
        if key in phrases:
            if role == "next":
                voice = next(v for v in models.VOICES[lang] if v != models.voice(cfg))
            else:
                voice = {"en": ("en-lessac", "en-ryan"), "ru": ("ru-irina", "ru-dmitri"),
                         "de": ("de-kerstin", "de-thorsten")}.get(lang, (None, "es-davefx"))[role == "male"]
            if voice:
                return {"action": "voice", "value": voice}


def _setting(key, language):
    rules = vocabulary(language)
    if key in rules["cancel_answer"]:
        return {"action": "cancel_answer"}
    name = _argument(key, rules["voice"])
    if name:
        name = _VOICE_NAMES.get(name, name)
        for voices in models.VOICES.values():
            for voice in voices:
                if name in (voice, voice.split("-", 1)[1]):
                    return {"action": "voice", "value": voice}
    for control in ("volume", "brightness"):
        amount = _argument(key, rules[control])
        if amount:
            if amount.endswith("%"):
                amount = amount[:-1].strip()
            else:
                for suffix in rules["percent"]:
                    if amount.endswith(" " + suffix):
                        amount = amount.removesuffix(" " + suffix)
                        break
            value = number(amount, language)
            if value is not None and value <= 100 and amount not in ("a", "an"):
                return {"action": control, "value": value}
    if key in rules["cancel_all"]:
        return dict(action="cancel_timer", value="all", language=language)
    if key in rules["cancel_timer"]:
        return dict(action="cancel_timer", value="last", language=language)
    cancel = _argument(key, rules["cancel_timer"])
    duration = _argument(key, rules["timer"])
    if not duration and language == "en" and key.endswith(" timer"):
        duration = _argument(key[:-6], ("set a", "set an", "start a", "start an"))
        duration = re.sub(r"-(second|minute|hour)$", r" \1", duration)
    if cancel or duration:
        import timers
        return timers.parse(cancel, duration, language, rules, number)


@lru_cache(maxsize=4)
def _rules(language):
    data = vocabulary(language)
    phrases = {}

    def add(phrase, name, value=None):
        key = _normalize(phrase)
        action = (name, value)
        if not key or action not in _COMMANDS or phrases.get(key, action) != action:
            raise ValueError(f"Invalid or ambiguous command in {language}: {phrase}")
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

    prefixes = "|".join(re.escape(p) for p in data["dictate"])
    dictate = re.compile(rf"(?:{prefixes})(?:\s*[:,.]\s*|\s+)(.+)", re.IGNORECASE)
    return phrases, dictate, {_normalize(p) for p in data["stop"]}


def parse(text: str, language: str, *, fixed_only=False) -> dict | None:
    phrases, dictate, _ = _rules(language)
    text = text.strip()
    if any(ord(c) < 32 for c in text):
        return None
    match = dictate.fullmatch(text)
    if match:
        payload = match[1].strip()
        if any(c.isalnum() for c in payload):
            return {"action": "dictate", "value": payload}
        return None
    key = request(text, language)
    setting = _setting(key, language)
    if setting:
        return setting
    # A pause inside a command can appear as a sentence break in the transcript.
    destination = _command_words(key.replace(". ", " "), language)
    command = phrases.get(destination)
    if not command:
        # Strip a single navigation verb only from a complete destination.
        for prefix in vocabulary(language)["navigate"]:
            if destination.startswith(prefix + " "):
                target = phrases.get(destination[len(prefix) + 1:])
                if target and target[0] in ("workspace", "focus"):
                    command = target
                    break
    if not command:
        if fixed_only:
            return None
        import desktop
        import windows
        return desktop.match(key, language) or windows.match(destination, language)
    name, value = command
    return {"action": name} if value is None else {"action": name, "value": value}


def is_stop(text: str, language: str) -> bool:
    # Recognizers may split an urgent "Stop! Stop!" or join it with a hyphen.
    # Keep every word so "stop music" and "don't stop" stay distinct.
    key = request(re.sub(r"[.?!¡¿…:;–—-]+", " ", text), language)
    stops = _rules(language)[2]
    return key in stops or (bool(key) and all(word in stops for word in key.split()))


def workspace_reply(text, language):
    """An isolated number or ordinal, only in the next turn after a workspace change."""
    if not text.isprintable() or "?" in text or "¿" in text or text.lstrip().startswith((".", ",", "…")):
        return None
    prefix, _, word = _normalize(text).rpartition(" ")
    rules = vocabulary(language)
    if prefix and prefix not in rules["followup"]:
        return None
    for number, forms in enumerate(rules["numbers"], 1):
        if word == str(number) or any(word == _normalize(form) for form in forms):
            return dict(route="command", action="workspace", value=number)


def is_help(text, language):
    key = _normalize(text)
    return any(key == _normalize(phrase) for group in vocabulary(language)["examples"].values()
               for phrase in group.get("help", ()))


def example_groups(cfg):
    """List usable phrases without running the router or inspecting the desktop."""
    import automation
    import tasks
    from settings import provider

    brain = provider(cfg)
    ai = brain != "off"
    local_input = not cfg["remote_stt"]
    desktop = local_input and cfg["mode"] != "cloud"
    project = tasks.agent_enabled(cfg)
    apps = ai and automation.enabled(cfg, "window")
    enabled = dict(stop=True, help=local_input, conversation=local_input, transcript=not local_input,
                   desktop=desktop, hybrid=desktop and cfg["mode"] == "hybrid",
                   questions=ai, answers=ai and local_input, assist=ai and desktop,
                   vision=local_input and brain not in ("off", "builtin", "gemini"),
                   project=project, direct=automation.enabled(cfg, "private"), apps=apps,
                   browser=ai and automation.enabled(cfg, "browser"),
                   tasks=project or apps)
    groups = {}
    for title, sections in vocabulary(cfg["language"])["examples"].items():
        for feature, phrases in sections.items():
            if enabled[feature]:
                groups.setdefault(title, []).extend(phrases)
    return groups


def prepare(action: dict) -> list[str]:
    """Return real argv for a preview, keeping dictated text off the command line."""
    name, value = action.get("action"), action.get("value")
    if name in ("timer", "cancel_timer"):
        import timers
        return timers.prepare(action)
    if type(value) is int and 0 <= value <= 100:
        if name == "volume":
            return ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{value}%"]
        if name == "brightness":
            return ["brightnessctl", "--class=backlight", "set", f"{value}%"]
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
    if argv[0] == "mmsg":
        # Mango reports failed dispatches in JSON even when mmsg exits zero.
        import windows
        windows.dispatch(*argv[2:])
    elif action["action"] in ("launch", "screenshot"):
        # GUI apps and interactive region selection must not block the listener.
        subprocess.Popen(argv, start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif action["action"] == "cancel_timer":
        result = subprocess.run(argv, timeout=5)
        if result.returncode == 3:
            raise RuntimeError({"en": "No matching timer.", "ru": "Такого таймера нет.",
                                "de": "Kein passender Timer.", "es": "No hay un temporizador así."}[action["language"]])
        result.check_returncode()
    else:
        # A focused window is no guarantee that a text field is still active.
        payload = action["value"].encode("utf-8") if action["action"] == "dictate" else None
        subprocess.run(argv, input=payload, check=True, timeout=5, stdout=subprocess.DEVNULL)
