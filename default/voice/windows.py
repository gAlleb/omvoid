"""Focus an existing Mango client. Never use window titles to identify apps."""

import json
import os
import re
import subprocess

from actions import _normalize


_PREFIXES = {
    "en": ("switch to", "focus on", "focus", "return to", "go back to"),
    "ru": ("переключись на", "переключись в", "вернись в", "вернись к", "фокус на"),
    "de": ("wechsle zu", "wechsel zu", "fokussiere", "zurück zu", "geh zurück zu"),
    "es": ("cambia a", "vuelve a", "regresa a", "enfoca en", "enfoca"),
}
# Only these known names can stand for a different app ID. Dotted IDs are opaque.
_PRODUCTS = {
    "brave": ("brave", "brave-browser", "brave-origin", "brave-origin-nightly",
              "com.brave.browser", "com.brave.origin.nightly"),
    "telegram": ("telegram", "telegramdesktop", "telegram-desktop", "org.telegram.desktop"),
    "firefox": ("firefox", "org.mozilla.firefox"),
    "obsidian": ("obsidian", "md.obsidian.obsidian"),
    "nautilus": ("nautilus", "org.gnome.nautilus"),
    "calculator": ("gnome-calculator", "org.gnome.calculator"),
}
_ALIASES = {
    "brave browser": "brave", "brave origin": "brave", "telegram desktop": "telegram",
    "брейв": "brave", "брэйв": "brave", "телеграм": "telegram", "телеграмм": "telegram",
    "обсидиан": "obsidian", "наутилус": "nautilus", "калькулятор": "calculator",
}
_APP_ID = re.compile(r"[\w][\w.+-]{0,127}")
_RESERVED = set("""
    workspace desktop window windows left right up down next previous above below
    стол экран окно окна влево вправо вверх вниз налево направо слева справа следующий предыдущий
    arbeitsfläche arbeitsbereich fenster links rechts oben unten nächste vorherige
    escritorio ventana ventanas izquierda derecha arriba abajo siguiente anterior
""".split())


def _valid(client_id, appid):
    return (type(client_id) is int and client_id > 0 and isinstance(appid, str)
            and _APP_ID.fullmatch(appid) is not None)


def _mmsg(*args):
    if not os.environ.get("MANGO_INSTANCE_SIGNATURE"):
        raise OSError("Mango is unavailable")
    try:
        result = subprocess.run(["mmsg", *args], check=True, capture_output=True, timeout=2)
        data = json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        raise OSError("Could not contact Mango") from None
    # mmsg can return a JSON error even with exit status zero.
    if not isinstance(data, dict) or "error" in data:
        raise OSError("Mango could not find the requested window")
    return data


def clients() -> list[dict]:
    """Return only opaque identities, including windows on other tags."""
    try:
        items = _mmsg("get", "all-clients").get("clients")
    except OSError:
        return []
    if not isinstance(items, list):
        return []
    return [{"id": c["id"], "appid": c["appid"]} for c in items
            if isinstance(c, dict) and _valid(c.get("id"), c.get("appid"))]


def match(text: str, language: str) -> dict | None:
    if not text.isprintable():
        return None
    request = _normalize(text)
    for prefix in _PREFIXES.get(language, ()):
        if request.startswith(prefix + " "):
            target = request[len(prefix) + 1:]
            break
    else:
        return None
    key = _ALIASES.get(target, target)
    if key in _RESERVED or not _APP_ID.fullmatch(key) or key.isdecimal():
        return None
    names = _PRODUCTS.get(key, (key,))
    matches = [c for c in clients() if c["appid"].casefold() in names]
    if not matches:
        return None
    appids = {c["appid"] for c in matches}
    return {"action": "window", "name": matches[0]["appid"] if len(appids) == 1 else target,
            "value": matches[0]["id"] if len(matches) == 1 else None}


def focus(client_id: int, appid: str) -> None:
    if not _valid(client_id, appid):
        raise ValueError("Invalid Mango client")
    # A preview can outlive its target. Never substitute a newly opened window.
    expected = {"id": client_id, "appid": appid}
    if [c for c in clients() if c["appid"].casefold() == appid.casefold()] != [expected]:
        raise OSError("The requested window is no longer unique or available")
    result = _mmsg("dispatch", "focusid", f"client,{client_id}")
    if result.get("success") is not True:
        raise OSError("Mango could not focus the window")
    current = _mmsg("get", "focusing-client")
    if current.get("id") != client_id or current.get("appid") != appid:
        raise OSError("Mango did not focus the requested window")
