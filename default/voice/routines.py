"""Personal phrases resolve to an ordinary reviewed plan, local readings or a project prompt."""
from functools import lru_cache
import json
from pathlib import Path
import stat

import actions
import planner
import status_answers
import tasks
from settings import CONFIG, provider, tr

PATH = CONFIG.with_name("voice-routines.json")


def _line(value):
    return isinstance(value, str) and value.isprintable() and bool(value.strip())


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Duplicate routine key")
    return data


@lru_cache(maxsize=1)
def _read(path, version):
    try:
        data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique)
        if isinstance(data, dict):
            entries = {actions._normalize(k): (k, v) for k, v in data.items() if _line(k)}
            if len(entries) == len(data) and "" not in entries:
                return entries
    except (OSError, ValueError, RecursionError):
        pass
    return {}


def _entries():
    try:
        st = PATH.stat()
        if stat.S_ISREG(st.st_mode) and st.st_size <= 65_536:
            return _read(PATH, (st.st_ino, st.st_mtime_ns, st.st_ctime_ns))
    except OSError:
        pass
    return {}


def _app(value):
    if isinstance(value, dict) and value.keys() == {"app"} and _line(value["app"]):
        return actions._normalize(value["app"])


def app_name(key):
    """Only explicit launch/focus requests use an app alias. Never rewrite a transcript."""
    if entry := _entries().get(key):
        return _app(entry[1])


def names(language="en"):
    launch = actions.vocabulary(language)["launch"][0]
    return [launch.replace("{app}", name) if _app(value) else name for name, value in _entries().values()]


def request(text, cfg):
    """Called after built-ins. Never feed a routine step back through voice routing."""
    if cfg["mode"] not in ("local", "hybrid") or cfg.get("remote_stt") or not _line(text):
        return
    entry = _entries().get(actions._normalize(text))
    if not entry or planner.NEGATIVE.search(text) or "?" in text or "¿" in text:
        return
    _, value = entry
    lang = cfg["language"]
    if _app(value):
        return
    if isinstance(value, dict) and value.keys() in ({"project"}, {"project", "prompt"}):
        folder, prompt = value["project"], value.get("prompt", "")
        if _line(folder) and folder.startswith(("/", "~/")) and (prompt == "" or _line(prompt)):
            root = Path(folder).expanduser()
            if root not in (Path.home(), Path("/")) and ".." not in root.parts:
                if not tasks.agent_enabled(cfg):
                    return dict(route="info", text=tr(cfg, "agent_mode"))
                return dict(route="answer", topic="agent", provider=provider(cfg),
                            routine_root=str(root), prompt=prompt, open_only=not prompt)
    readings = isinstance(value, dict) and value.keys() == {"status"}
    items = value["status"] if readings else value
    if isinstance(items, list) and 1 <= len(items) <= 5 and all(map(_line, items)):
        if readings:
            answers = [status_answers.reply(item, lang, cfg["reply_language"]) for item in items]
            if all(answers):
                return dict(route="info", text=" ".join(answers))
        else:
            steps = [actions.parse(item, lang, fixed_only=True) for item in items]
            if all(step and step["action"] in planner._ALLOWED for step in steps):
                return dict(route="plan", steps=steps)
    # A broken entry must not fall through to a model or execute a partial plan.
    return dict(route="info", text=f"{PATH.name} — {tr(cfg, 'invalid_plan')}")
