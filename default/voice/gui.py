"""Mango and AT-SPI operations bound to the exact window the caller reviewed."""

import hashlib
import subprocess

import computer
import windows
from settings import tr


class FocusChanged(RuntimeError):
    pass


def _unlocked():
    import session
    if session.locked():
        raise FocusChanged("The session is locked")


def _window(client):
    title = " ".join((client.get("title") or "").split())
    return dict(window=list(windows.identity(client)), title=title[:240] if title.isprintable() else "")


def list_windows():
    _unlocked()
    return [dict(_window(c), focused=c.get("is_focused") is True)
            for c in windows._mmsg("get", "all-clients")["clients"]]


def _focused(window):
    _unlocked()
    try:
        current = _window(windows.focused())
    except (OSError, RuntimeError):
        raise FocusChanged("No focused Mango window") from None
    if window is not None and current["window"] != list(window):
        raise FocusChanged("Window changed")
    return current


def screenshot(window):
    if not window:
        raise FocusChanged("Choose a window")
    before = _focused(window)
    image = subprocess.check_output(["grim", "-T", before["window"][3], "-"],
                                    timeout=5, stderr=subprocess.DEVNULL)
    if _focused(window) != before:
        raise FocusChanged("Window changed")
    if not image.startswith(b"\x89PNG\r\n\x1a\n"):
        raise RuntimeError("Cannot capture this window")
    return image


def _tree(api, window):
    target, controls, labels = computer._snapshot(api, initial=True, title=window["title"], bound=tuple(window["window"]))
    items, nodes, paths = [], [], []
    for kind, name, node in controls:
        label = " ".join(name.split())
        if (not label or not label.isprintable() or computer._SECRET.search(label)
                or not computer._usable(api, kind, node)):
            continue
        if kind == "field":
            # A same-length user edit must invalidate a pending fill. Keep only the
            # revision locally, never include the field value in a model observation.
            size = api.Text.get_character_count(node)
            if not 0 <= size <= 4096:
                continue
            action = api.Text.get_text(node, 0, size) if size else ""
            if action is None or len(action) != size:
                continue
        else:
            action = node.get_action_name(0)
        nodes.append(node)
        items.append(dict(id=len(nodes), kind=kind, name=label[:160]))
        states = node.get_state_set().contains
        role = node.get_role().value_nick
        if role in ("toggle-button", "switch", "check-box", "radio-button", "check-menu-item", "radio-menu-item"):
            items[-1]["state"] = "checked" if states(api.StateType.CHECKED) else "unchecked"
        elif role == "page-tab":
            items[-1]["state"] = "selected" if states(api.StateType.SELECTED) else "unselected"
        link = node.get_hyperlink() if role == "link" else None
        paths.append((node.path, role, name, action, states(api.StateType.CHECKED),
                      link.get_uri(0) if link else None))
        if len(items) == 80:
            break
    # AT-SPI proxy objects do not survive a worker restart. Bus and object paths do.
    revision = hashlib.blake2s(repr((target, paths)).encode(), digest_size=16).hexdigest()
    text = ""
    for node in labels[:60]:
        if node.get_state_set().contains(api.StateType.EDITABLE):
            continue
        value = " ".join((api.Text.get_text(node, 0, 1024) or "").split())
        if value and value.isprintable() and not computer._SECRET.search(value):
            text += value + "\n"
            if len(text) >= 1600:
                break
    return dict(text=text[:1600].strip(), controls=items, _revision=revision), nodes


def _read(cfg, window):
    if cfg.get("mode") == "cloud" or cfg.get("remote_stt"):
        raise RuntimeError(tr(cfg, "unknown"))
    current = _focused(window)
    error = OSError
    try:
        api, error = computer._api()
        tree, nodes = _tree(api, current)
    except FocusChanged:
        raise
    except (RuntimeError, error):
        # A window without a usable accessibility tree can still be captured.
        tree, nodes = dict(text="", controls=[], _revision=""), []
    if _focused(current["window"]) != current:
        raise FocusChanged("Window changed")
    return {**current, **tree}, nodes


def snapshot(cfg, window=None):
    return _read(cfg, window)[0]


def perform(cfg, snapshot, op, number, value=""):
    """Revalidate the caller-approved snapshot. Never send keys to a fallback target."""
    if (op not in ("press", "fill") or type(number) is not int or number < 1
            or not isinstance(value, str) or len(value) > 4096 or not value.isprintable()
            or (not value.strip() if op == "fill" else bool(value))):
        raise RuntimeError(tr(cfg, "unknown"))
    current, nodes = _read(cfg, snapshot["window"])
    if current != snapshot or number > len(nodes):
        raise RuntimeError(tr(cfg, "focus_changed"))
    if current["controls"][number - 1]["kind"] != ("field" if op == "fill" else "button"):
        raise RuntimeError(tr(cfg, "unknown"))
    node = nodes[number - 1]
    api, error = computer._api()
    try:
        if op == "press":
            if node.do_action(0):
                return True
        elif (node.set_text_contents(value) and api.Text.get_character_count(node) == len(value)
              and api.Text.get_text(node, 0, len(value)) == value):
            return True
    except error:
        pass
    raise RuntimeError("Could not verify the control action")
