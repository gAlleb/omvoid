"""Explicit requests that require review before sharing data or performing actions."""
import json

import brains
import controls
import planner
import project
import review
import routing
from settings import LANGUAGES, provider, source_name, tr

# A follow-up must explicitly name its context. Ordinary questions never inherit
# a screenshot or a file, even when the provider is the same.
_TOPICS = {
    "screen": ("look at my screen|look at the screen|what's on my screen|what is on my screen",
               "посмотри на экран|что на экране", "schau auf den bildschirm", "mira la pantalla"),
    "image": ("about that screenshot|in that screenshot", "по снимку|по скриншоту",
              "zum screenshot", "sobre la captura"),
    "project": ("look at my project|look at the project", "посмотри проект|открой проект для анализа",
                "prüfe das projekt", "revisa el proyecto"),
    "files": ("about the project|in that project", "по проекту|в этом проекте",
              "zum projekt", "sobre el proyecto"),
    "refresh": ("review the project again", "перечитай проект", "prüfe das projekt erneut", "revisa de nuevo el proyecto"),
    "edit": ("edit the project", "измени проект", "bearbeite das projekt", "edita el proyecto"),
}


def topic(key, language):
    for name, forms in reversed(_TOPICS.items()):
        for start in forms[LANGUAGES.index(language)].split("|"):
            if key == start or key.startswith((start + " ", start + ":")):
                return name


def context(cfg, display, name, text, saved):
    from main import screen_region
    recipient = (provider(cfg), cfg["model"], cfg["endpoint"])
    if saved.get("recipient") != recipient:
        saved.clear()
        saved["recipient"] = recipient
    key = "image" if name in ("screen", "image") else "files"
    if name == "refresh" and "root" not in saved:
        raise RuntimeError(tr(cfg, "no_context"))
    if key != name:
        display.send(state="hidden")
        selected = (screen_region(cfg, gui=True) if key == "image"
                    else run(cfg, display, "project", text, select_only=True,
                             root=saved.get("root") if name == "refresh" else None))
        if not selected:
            return None
        if key == "files":
            saved["root"], saved[key] = selected
        else:
            saved[key] = selected
    if key not in saved:
        raise RuntimeError(tr(cfg, "no_context"))
    if key == "image":
        return text, saved[key]
    return json.dumps({"request": text, "files": saved[key]}, ensure_ascii=False), None


_SELECT = ("Select up to six paths relevant to the request. Output only a JSON array "
           "of exact strings from the supplied list. Return [] if none apply.")
_ASK = ("Answer the question from the selected files. Cite file names and lines when useful. "
        "State which information is missing. No code is run. Start with a short spoken summary.")
_EDIT = ('Edit the supplied files to fulfill the request. Respond only with a JSON array of minimal edits. '
         'Each edit has path, old, new. Copy old verbatim from the file with original capitalization. '
         'Example for changing green to blue in "bright Green": '
         '[{"path":"main.txt","old":"Green","new":"blue"}]. Keep everything else intact.')


def _array(raw, cfg):
    try:
        if len(raw) <= 200_000:
            data = json.loads(raw)
            if isinstance(data, list):
                return data
    except (ValueError, RecursionError):
        pass
    raise RuntimeError(tr(cfg, "invalid_plan"))


def run(cfg, display, task, text, *, steps=None, select_only=False, speech=None, root=None):
    import session
    target = provider(cfg)
    if target == "off" and (task != "plan" or select_only):
        raise RuntimeError(tr(cfg, "choose"))
    if task not in ("plan", "project", "code") or (task == "plan" and cfg["mode"] == "cloud"):
        raise RuntimeError("Task is disabled")
    language = cfg["reply_language"]
    send = tr(cfg, "send").format(source_name(cfg))

    def show(title, content, button=None, *, diff=False, details=None):
        display.send(state="hidden")
        if session.locked():
            return False
        voice = controls.review_voice(cfg, speech, steps) if title == "planned" else None
        accepted = review.review(cfg, tr(cfg, title), text, content, button, diff=diff, speech=voice, details=details)
        return accepted and not session.locked()

    def request(instructions, payload):
        if session.locked():
            raise RuntimeError("The session is locked")
        display.show("processing", "thinking", text, source=source_name(cfg))
        return brains.ask(json.dumps(payload, ensure_ascii=False), {**cfg, "language": language},
                          [], task=instructions)

    def check_size(instructions, payload):
        if target == "builtin":
            import local_ai
            body = json.dumps(payload, ensure_ascii=False)
            try:
                local_ai._prompt(brains.messages_for(body, language, [], instructions))
            except RuntimeError:
                raise RuntimeError(tr(cfg, "small_context")) from None

    if task == "plan":
        def confirm(content, *, apply, details=None):
            if apply:
                return show("planned", content, tr(cfg, "execute"))
            return show("review", content, send, details=details)
        lang = cfg["language"]
        if select_only:
            return planner.prepare(cfg, text, confirm)
        steps = steps or planner.local_steps(text, lang)
        if not steps:
            if planner.compound(text, lang) and not routing.plan_request(text, lang):
                raise RuntimeError(tr(cfg, "unknown"))
            search = controls.parse(text, lang)
            if search and search["value"] in controls.SEARCH:
                steps = [dict(search, action="web")]
        if not steps:
            if target == "off":
                raise RuntimeError(tr(cfg, "unknown"))
            proposal = planner.prepare(cfg, text, confirm)
            if not proposal:
                return None
            instructions, payload, choices = proposal
            steps = planner.resolve(request(instructions, payload), choices, text, lang)
        if planner.execute(cfg, steps, confirm):
            return tr(cfg, "done", reply=True)
        return None

    display.send(state="hidden")
    root = root or review.choose_folder(cfg)
    if root is None or session.locked():
        return None
    files = project.inventory(root)
    # Show the exact set of names before the provider can request file contents.
    if len(files) > 1000 or len("\n".join(files).encode()) > 50_000:
        raise RuntimeError("Choose a smaller project folder")
    if not files and task == "project":
        raise RuntimeError(tr(cfg, "no_files"))
    if len(files) <= 6:
        chosen = files
    else:
        index = {"request": text, "paths": files}
        check_size(_SELECT, index)
        if not show("files", "\n".join(files), send):
            return None
        chosen = _array(request(_SELECT, index), cfg)
        if len(chosen) > 6 or not all(isinstance(f, str) and f in files for f in chosen):
            raise RuntimeError(tr(cfg, "invalid_plan"))
    if not chosen and task == "project":
        raise RuntimeError(tr(cfg, "no_files"))
    originals = {name: project.read(root, name) for name in chosen}
    if sum(len(v.encode()) for v in originals.values()) > 96_000:
        raise RuntimeError("The selected files are too large for one request")
    payload = {"request": text, "files": originals}
    instructions = _ASK if task == "project" else _EDIT
    if task == "code" and (target != "builtin" or not originals):
        instructions += (" Apply up to twelve edits in order. Each old must match once. "
                         "Use an empty old only to create a new file in an existing folder.")
    check_size(instructions, payload)
    preview = "\n\n".join(f"── {name} ──\n{source}" for name, source in originals.items())
    if not show("review", preview or text, send):
        return None
    if select_only and task == "project":
        return root, originals
    raw = request(instructions, payload)
    if task == "project":
        show("project", raw)
        return raw[:900]
    changes = project.edits(root, originals, _array(raw, cfg))
    patch = project.diff(originals, changes)
    if not patch or not show("proposed", f"{root}\n\n{patch}", tr(cfg, "apply"), diff=True):
        return None
    project.apply(root, originals, changes)
    return tr(cfg, "applied", reply=True)
