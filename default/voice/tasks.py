"""Explicit one-shot tasks. Ordinary voice conversations cannot enter this path."""
import json

import brains
import planner
import project
import review
from settings import provider, source_name, tr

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


def run(cfg, display, task, text, *, steps=None):
    import session
    target = provider(cfg)
    if target == "off" and task != "plan":
        raise RuntimeError(tr(cfg, "choose"))
    if task not in ("plan", "project", "code") or (task == "plan" and cfg["mode"] == "cloud"):
        raise RuntimeError("Task is disabled")
    language = cfg["reply_language"]
    send = tr(cfg, "send").format(target)

    def show(title, content, button=None, *, diff=False):
        display.send(state="hidden")
        if session.locked():
            return False
        accepted = review.review(cfg, tr(cfg, title), text, content, button, diff=diff)
        return accepted and not session.locked()

    def request(instructions, payload):
        if session.locked():
            raise RuntimeError("The session is locked")
        display.show("processing", "thinking", text, source=source_name(cfg))
        return brains.ask(json.dumps(payload, ensure_ascii=False), {**cfg, "language": language},
                          [], task=instructions)

    if task == "plan":
        def confirm(content, *, apply):
            if apply:
                return show("planned", content, tr(cfg, "execute"))
            return show("review", content, send)
        steps = steps or planner.local_steps(text, cfg["language"])
        if not steps and target == "off":
            raise RuntimeError(tr(cfg, "unknown"))
        done = planner.execute(cfg, steps, confirm) if steps else planner.run(cfg, text, confirm, request)
        if done:
            return tr(cfg, "done", reply=True)
        return None

    display.send(state="hidden")
    root = review.choose_folder(cfg)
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
        if not show("files", "\n".join(files), send):
            return None
        chosen = _array(request(_SELECT, {"request": text, "paths": files}), cfg)
        if len(chosen) > 6 or not all(isinstance(f, str) and f in files for f in chosen):
            raise RuntimeError(tr(cfg, "invalid_plan"))
    if not chosen and task == "project":
        raise RuntimeError(tr(cfg, "no_files"))
    originals = {name: project.read(root, name) for name in chosen}
    if sum(len(v.encode()) for v in originals.values()) > 96_000:
        raise RuntimeError("The selected files are too large for one request")
    preview = "\n\n".join(f"── {name} ──\n{source}" for name, source in originals.items())
    if not show("review", preview or text, send):
        return None
    payload = {"request": text, "files": originals}
    if task == "project":
        answer = request(_ASK, payload)
        show("project", answer)
        return answer[:900]
    instructions = _EDIT
    if target != "builtin" or not originals:
        instructions += (" Apply up to twelve edits in order. Each old must match once. "
                         "Use an empty old only to create a new file in an existing folder.")
    raw = request(instructions, payload)
    changes = project.edits(root, originals, _array(raw, cfg))
    patch = project.diff(originals, changes)
    if not patch or not show("proposed", f"{root}\n\n{patch}", tr(cfg, "apply"), diff=True):
        return None
    project.apply(root, originals, changes)
    return tr(cfg, "applied", reply=True)
