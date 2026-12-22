"""Explicit, local operations on the active window's accessibility tree."""
import re
import time

import review
import windows
from settings import LANGUAGES, tr


_PREFIX = ("in this window", "в этом окне", "in diesem fenster", "en esta ventana")
_COMMANDS = {
    "list": ("(?:show|list) controls", "покажи элементы", "zeige elemente", "muestra los controles"),
    "read": ("read (?:the )?text", "прочитай текст", "lies den text", "lee el texto"),
    "find": ("find (.+)", "найди (.+)", "finde (.+)", "busca (.+)"),
    "click": ("(?:click|press) (.+)", "нажми (.+)", "klicke (.+)", "pulsa (.+)"),
    "fill": ("fill (.+?) with (.+)", "заполни (.+?) текстом (.+)", "fülle (.+?) mit (.+)", "rellena (.+?) con (.+)"),
}
_LABELS = {
    "list": ("Window controls", "Элементы окна", "Fensterelemente", "Controles de ventana"),
    "read": ("Visible text", "Видимый текст", "Sichtbarer Text", "Texto visible"),
    "button": ("Button", "Кнопка", "Taste", "Botón"),
    "field": ("Field", "Поле", "Feld", "Campo"),
    "click": ("Press button", "Нажать кнопку", "Taste drücken", "Pulsar botón"),
    "fill": ("Replace field contents", "Заменить содержимое поля", "Feldinhalt ersetzen", "Reemplazar contenido"),
    "type": ("Insert at cursor", "Вставить у курсора", "Am Cursor einfügen", "Insertar en el cursor"),
    "changed": ("Window or focus changed", "Окно или фокус изменились",
                "Fenster oder Fokus geändert", "Cambió la ventana o el foco"),
    "missing": ("Choose one available control", "Выбери один доступный элемент",
                "Ein verfügbares Element auswählen", "Elige un control disponible"),
}


def request(text, language):
    prefix = _PREFIX[LANGUAGES.index(language)]
    return bool(re.match(re.escape(prefix) + r"\b", text.strip(), re.I))


def _parse(text, language):
    i = LANGUAGES.index(language)
    text = text.strip()
    if request(text, language):
        text = text[len(_PREFIX[i]):].lstrip(" ,.:–—")
    for op, patterns in _COMMANDS.items():
        match = re.fullmatch(patterns[i], text if op == "fill" else text.rstrip(".!?"), re.I)
        if match:
            return op, *match.groups(default="")
    raise RuntimeError(_LABELS["missing"][i])


def _children(node):
    count = node.get_child_count()
    if count > 600:
        raise RuntimeError("Too many window controls")
    for index in range(count):
        child = node.get_child_at_index(index)
        if child is not None:
            yield child


def _api():
    try:
        import gi
        gi.require_version("Atspi", "2.0")
        from gi.repository import Atspi, GLib
        Atspi.set_timeout(400, 1000)
        return Atspi, GLib.Error
    except (ImportError, ValueError):
        raise RuntimeError("Voice needs at-spi2-core and python3-gobject") from None


def _snapshot(api):
    import session
    if session.locked():
        raise RuntimeError("The session is locked")
    window = windows.identity(windows.focused())
    desktop = api.get_desktop(0)
    if desktop is None:
        raise RuntimeError("No accessibility bus")
    desktop.clear_cache()
    frames = [frame for app in _children(desktop) if app.get_process_id() == window[1]
              for frame in _children(app) if frame.get_state_set().contains(api.StateType.ACTIVE)]
    if len(frames) != 1:
        raise RuntimeError("The active window is not available via AT-SPI")
    frame, = frames
    stack, focus, controls, labels = [frame], [], [], []
    deadline = time.monotonic() + 3
    for _ in range(600):
        if not stack:
            break
        if time.monotonic() > deadline:
            raise RuntimeError("Window controls timed out")
        node = stack.pop()
        states = node.get_state_set().contains
        if not states(api.StateType.SHOWING) or node.app.bus_name != frame.app.bus_name:
            continue
        role = node.get_role().value_nick
        if states(api.StateType.FOCUSED):
            focus.append(node.path)
        if role in ("terminal", "password-text"):
            continue
        if role in ("text", "entry"):
            attrs = node.get_attributes()
            if any(str(attrs.get(k)).casefold() == "password" for k in ("text-input-type", "html-input-type", "type")):
                continue
            if states(api.StateType.EDITABLE):
                controls.append(("field", node.get_name() or attrs.get("placeholder-text", ""), node))
                continue
        if role in ("button", "toggle-button"):
            controls.append(("button", node.get_name(), node))
        else:
            if role in ("label", "paragraph", "static", "text") and node.get_text_iface():
                labels.append(node)
            stack.extend(reversed(list(_children(node))))
    if stack or window != windows.identity(windows.focused()):
        raise RuntimeError("Window changed or too many controls")
    return (window, frame.app.bus_name, frame.path, tuple(focus)), controls, labels


def target():
    """Capture the actual Mango client, accessibility object and focus before recording."""
    api, error = _api()
    try:
        return _snapshot(api)[0]
    except error:
        raise RuntimeError("Cannot inspect the active window") from None


def run(cfg, task, text, target):
    api, error = _api()
    lang = cfg["language"]
    i = LANGUAGES.index(lang)

    def label(key):
        return _LABELS[key][i]

    def current():
        snapshot, controls, labels = _snapshot(api)
        if snapshot != target:
            raise RuntimeError(label("changed"))
        return controls, labels

    if not target or task not in ("type", "computer") or not text.isprintable() or not text.strip() or len(text) > 4096:
        raise RuntimeError(tr(cfg, "unknown"))
    op, *args = ("type", "", text) if task == "type" else _parse(text, lang)
    name = args[0].strip().casefold() if args else ""
    app = target[0][2]

    def select(controls):
        kind = "button" if op == "click" else "field"
        matches = [(title, node) for role, title, node in controls if role == kind and
                   (target[3] == (node.path,) if op == "type" else title and title.casefold() == name)]
        if len(matches) != 1:
            raise RuntimeError(label("missing"))
        title, node = matches[0]
        if not node.get_state_set().contains(api.StateType.ENABLED):
            raise RuntimeError(label("missing"))
        if op == "click":
            if not node.get_action_iface() or node.get_n_actions() != 1:
                raise RuntimeError(label("missing"))
        elif not node.get_editable_text_iface() or not node.get_text_iface():
            raise RuntimeError(label("missing"))
        caret = node.get_caret_offset() if op == "type" else None
        if op == "type" and (node.get_n_selections() or caret < 0):
            raise RuntimeError(label("missing"))
        return node, title, caret

    try:
        controls, labels = current()
        if op in ("list", "find", "read"):
            if op == "read":
                rows = [api.Text.get_text(n, 0, 1024) for n in labels[:60]]
            else:
                rows = [f"{label(kind)} · {title}" for kind, title, _ in controls
                        if title and name in title.casefold()]
            if not rows:
                raise RuntimeError(label("missing"))
            review.review(cfg, label("read" if op == "read" else "list"), app, "\n".join(rows)[:16000])
            return tr(cfg, "done", reply=True)

        node, title, caret = select(controls)
        if not review.review(cfg, label(op), app, "\n".join([title or label("field"), *args[1:]]), label(op)):
            return None
        if select(current()[0]) != (node, title, caret):
            raise RuntimeError(label("changed"))
        if op == "click":
            ok = node.do_action(0)
        elif op == "fill":
            ok = node.set_text_contents(args[1])
        else:
            ok = node.insert_text(caret, text, len(text.encode()))
        if not ok:
            raise RuntimeError(label("missing"))
        return tr(cfg, "done", reply=True)
    except error:
        raise RuntimeError(label("changed")) from None
