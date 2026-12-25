"""Mango window commands. Titles are for review, never for finding a client."""

import json
import os
import re
import subprocess

from actions import _normalize
from desktop import SPOKEN_NAMES
from settings import LANGUAGES, requires_confirmation, tr


_PREFIXES = {
    "en": ("switch to", "focus on", "focus", "return to", "go back to"),
    "ru": ("переключись на", "переключись в", "переключи на", "переключи меня на", "перейди в",
           "вернись в", "вернись к", "фокус на"),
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
    **SPOKEN_NAMES,
}
_APP_ID = re.compile(r"[\w][\w.+-]{0,127}")
_RESERVED = set("""
    workspace desktop window windows left right up down next previous above below it
    стол экран окно окна влево вправо вверх вниз налево направо слева справа следующий предыдущий его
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
    if args[:2] == ("get", "client") and isinstance(data, dict) and data.get("error") == "client not found":
        raise ProcessLookupError("Mango window closed")
    if not isinstance(data, dict) or "error" in data:
        raise OSError("Mango rejected the request")
    return data


def dispatch(*args):
    if _mmsg("dispatch", *args).get("success") is not True:
        raise OSError("Mango did not accept the command")


def focused():
    client = _mmsg("get", "focusing-client")
    if client.get("is_focused") is not True:
        raise RuntimeError("No focused Mango window")
    identity(client)
    return client


def identity(client):
    pid = client.get("pid")
    token = client.get("foreign_toplevel_id")
    if (not _valid(client.get("id"), client.get("appid")) or type(pid) is not int or pid < 1
            or not isinstance(token, str) or not token):
        raise RuntimeError("Cannot verify the Mango window")
    return client["id"], pid, client["appid"], token


_MANAGE = {
    "fullscreen": ("toggle full ?screen", "переключи полноэкранный режим",
                   "vollbild umschalten", "alterna pantalla completa"),
    "fullscreen_on": (r"(?:enter|go|enable) full ?screen|make ([\w.+-]+) full ?screen",
                      r"включи полноэкранный режим(?: для ([\w.+-]+))?", "vollbild einschalten|in den vollbildmodus wechseln",
                      "activa (?:la )?pantalla completa"),
    "fullscreen_off": (r"(?:exit|leave|disable) full ?screen|take ([\w.+-]+) out of full ?screen",
                       r"(?:выключи полноэкранный режим|выйди из полноэкранного режима)(?: для ([\w.+-]+))?",
                       "vollbild ausschalten|vollbild verlassen", "sal de (?:la )?pantalla completa"),
    "floating": ("toggle floating(?: mode)?", "переключи плавающий режим",
                 "schwebemodus umschalten", "alterna modo flotante"),
    "layout": ("next (?:window )?layout", "следующая (?:раскладка окон|компоновка)",
               "nächstes layout", "siguiente diseño"),
    "center": ("cent(?:er|re) (?:this |the )?window", "окно по центру|центрируй окно",
               "fenster zentrieren", "centra la ventana"),
    "minimize": ("minimi[sz]e (?:this |the )?window", "сверни (?:это |текущее )?окно",
                 "(?:fenster minimieren|minimiere (?:das )?fenster)", "minimiza (?:la )?ventana"),
    "restore": ("restore (?:the )?(?:last |minimi[sz]ed )?window", "восстанови (?:свернутое )?окно",
                "fenster wiederherstellen|stelle (?:das )?fenster wieder her", "restaura (?:la )?ventana"),
    "swap_left": ("swap (?:window )?left", "поменяй местами с окном слева",
                  "fenster nach links tauschen", "intercambia a la izquierda"),
    "swap_right": ("swap (?:window )?right", "поменяй местами с окном справа",
                   "fenster nach rechts tauschen", "intercambia a la derecha"),
    "swap_up": ("swap (?:window )?up", "поменяй местами с окном сверху",
                "fenster nach oben tauschen", "intercambia (?:hacia )?arriba"),
    "swap_down": ("swap (?:window )?down", "поменяй местами с окном снизу",
                  "fenster nach unten tauschen", "intercambia (?:hacia )?abajo"),
    "move": ("move (?:this |the )?window to (?:the )?(.+)", "(?:перемести|перенеси) (?:это )?окно на (.+)",
             "verschiebe (?:das )?fenster (?:auf|zu|zur|zum) (?:die |den )?(.+)", "mueve (?:la )?ventana al? (.+)"),
    "close": ("close (?:(?:this|the|the current|the active) )?window", "закрой (?:это |текущее |активное )?окно",
              "schliesse (?:dieses |das )?fenster", "cierra (?:esta |la )?ventana"),
}
_DISPATCH = {"fullscreen": "togglefullscreen", "floating": "togglefloating", "center": "centerwin",
             "minimize": "minimized", "swap_left": "exchange_client,left", "swap_right": "exchange_client,right",
             "swap_up": "exchange_client,up", "swap_down": "exchange_client,down"}
_CLOSE = (
    ("close (?:the )?(.+?)(?: window)?", "close (both|all) (.+?) windows"),
    ("закрой (?:окно )?(.+)", "закрой (оба|все) окна (.+)"),
    ("schliesse (?:das )?(.+?)(?:[ -]fenster)?", "schliesse (beide|alle) (.+?)[ -]?fenster"),
    ("cierra (?:la ventana de )?(.+)", "cierra (ambas|todas) (?:las )?ventanas de (.+)"),
)
# Never use approximate speech aliases or window titles for closing.
_CLOSE_NAMES = {"terminal": "alacritty", "терминал": "alacritty", "терминала": "alacritty",
                "брейв": "brave", "телеграм": "telegram", "телеграмм": "telegram", "обсидиан": "obsidian"}


def command(text, language):
    """Parse without inspecting the session, including in CLI previews."""
    import actions
    if not text.isprintable() or "?" in text or "¿" in text:
        return None
    i = LANGUAGES.index(language)
    key = actions.request(text, language)
    for op, patterns in _MANAGE.items():
        if match := re.fullmatch(patterns[i], key):
            decision = dict(action="manage_window", value=op)
            if op in ("fullscreen_on", "fullscreen_off") and match.lastindex:
                decision["name"] = _CLOSE_NAMES.get(match[1], match[1])
            if op == "move":
                destination = actions.parse(match[1], language, fixed_only=True)
                if not destination or destination["action"] != "workspace":
                    return None
                decision["workspace"] = destination["value"]
            return decision
    single, many = _CLOSE[i]
    if match := re.fullmatch(many, key):
        scope = "both" if match[1] in ("both", "оба", "beide", "ambas") else "all"
        name = match[2]
    elif match := re.fullmatch(single, key):
        scope, name = "one", match[1]
    else:
        return None
    if name in _RESERVED or name in ("both", "all", "все", "оба", "alle", "beide", "ambas", "todas"):
        return None
    if _APP_ID.fullmatch(name) and not name.isdecimal():
        return dict(action="manage_window", value="close_named", scope=scope, name=_CLOSE_NAMES.get(name, name))


def _targets(decision):
    if "location" in decision:
        matches = [placed_window(decision["target"], *decision["location"])]
    elif decision["value"] == "close":
        matches = [focused()]
    else:
        name, scope = decision.get("name"), decision.get("scope")
        names = _PRODUCTS.get(name, (name,))
        items = _mmsg("get", "all-clients").get("clients")
        if not isinstance(items, list) or not all(isinstance(c, dict) and isinstance(c.get("appid"), str) for c in items):
            raise RuntimeError("Cannot verify the Mango window list")
        matches = [c for c in items if c["appid"].casefold() in names]
        if (len(matches) not in {"one": (1,), "both": (2,), "all": range(1, 11)}.get(scope, ())
                or len({c["appid"] for c in matches}) != 1):
            raise RuntimeError("No exact match for the requested windows")
    targets = [(identity(c), c.get("title") or "") for c in matches]
    if len({key[0] for key, _ in targets}) != len(targets) or any(not isinstance(s, str) for _, s in targets):
        raise RuntimeError("Cannot verify the Mango window list")
    return sorted(targets)


def placed_window(target, monitor, tag):
    """Revalidate a spoken reference without focusing the window or falling back to another."""
    client = _mmsg("get", "client", str(target[0]))
    if identity(client) != target or client.get("monitor") != monitor or client.get("tags") != [tag]:
        raise RuntimeError("The selected window changed")
    return client


def manage(decision, cfg, *, speech=None):
    import controls
    import review
    import session
    op = decision.get("value")
    if session.locked():
        raise RuntimeError("The session is locked")
    if op in ("close", "close_named"):
        if cfg.get("remote_stt") or cfg.get("mode") == "cloud":
            return None
        targets = _targets(decision)
        if "target" in decision and targets[0][0] != decision["target"]:
            raise RuntimeError(tr(cfg, "focus_changed"))
        if requires_confirmation(cfg, "close_group" if len(targets) > 1 else "close"):
            i = LANGUAGES.index(cfg["language"])
            title = ("Windows to close", "Окна для закрытия", "Fenster schließen", "Ventanas para cerrar")[i]
            accept = ("Close", "Закрыть", "Schließen", "Cerrar")[i]
            rows = [f"#{key[0]}  {key[2]}  ·  {' '.join(name.split())}" for key, name in targets]
            voice = controls.review_voice(cfg, speech, [decision])
            if not review.review(cfg, f"{title} · {len(rows)}", "", "\n".join(rows), accept, speech=voice):
                return None
        if session.locked() or _targets(decision) != targets:
            raise RuntimeError("The selected windows changed")
        for key, _ in targets:
            dispatch("killclient", f"client,{key[0]}")
        return tr(cfg, "done", reply=True)
    if op in ("layout", "restore"):
        dispatch("switch_layout" if op == "layout" else "restore_minimized")
        return tr(cfg, "done", reply=True)
    def original_window():
        if "location" in decision:
            return placed_window(decision["target"], *decision["location"])
        target = focused()
        if "target" in decision and identity(target) != decision["target"]:
            raise RuntimeError(tr(cfg, "focus_changed"))
        return target

    if op in ("fullscreen_on", "fullscreen_off"):
        target = original_window()
        name, enable = decision.get("name"), op == "fullscreen_on"
        if (type(target.get("is_fullscreen")) is not bool
                or name and target["appid"].casefold() not in _PRODUCTS.get(name, (name,))):
            raise RuntimeError("Cannot verify the requested fullscreen window")
        if target["is_fullscreen"] != enable:
            dispatch("togglefullscreen", f'client,{target["id"]}')
            current = _mmsg("get", "client", str(target["id"]))
            if (identity(current) != identity(target) or current.get("is_focused") is not True
                    or current.get("is_fullscreen") is not enable):
                raise RuntimeError("Could not verify fullscreen mode")
        return tr(cfg, "done", reply=True)
    if op == "move":
        number = decision.get("workspace")
        if number in ("next", "previous"):
            cmd = "tagtoright,0" if number == "next" else "tagtoleft,0"
        elif type(number) is int and 1 <= number <= 9:
            cmd = f"tag,{number},0"
        else:
            raise ValueError("Invalid workspace")
    elif op in _DISPATCH:
        cmd = _DISPATCH[op]
    else:
        raise ValueError("Invalid window action")
    dispatch(cmd, f'client,{original_window()["id"]}')
    return tr(cfg, "done", reply=True)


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
    import routines
    key = _ALIASES.get(target) or routines.app_name(target) or target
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
    dispatch("focusid", f"client,{client_id}")
    current = _mmsg("get", "focusing-client")
    if current.get("id") != client_id or current.get("appid") != appid:
        raise OSError("Mango did not focus the requested window")
