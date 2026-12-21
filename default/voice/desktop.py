"""Exact spoken names for visible, installed desktop applications."""

from functools import lru_cache
import json
import os
from pathlib import Path
import re
import shutil

from actions import _normalize


# Only known product names have short forms. Never guess from an arbitrary prefix.
_PRODUCTS = {
    "brave": ("brave browser", "brave web browser", "brave origin"),
    "firefox": ("mozilla firefox", "firefox browser", "firefox web browser", "firefox esr"),
    "telegram": ("telegram desktop",),
    "files": ("nautilus",),
    "terminal": ("alacritty",),
}
# Share spoken product names with Mango's exact window lookup.
SPOKEN_NAMES = {
    "брейв": "brave", "брэйв": "brave", "брев": "brave", "бревь": "brave", "брей": "brave",
    "брейф": "brave", "бреев": "brave", "брив": "brave", "breave": "brave",
    "браузер брейв": "brave", "браузер brave": "brave", "браузер брев": "brave",
    "телеграм": "telegram", "телеграмм": "telegram", "обсидиан": "obsidian", "наутилус": "nautilus",
    "калькулятор": "calculator",
}
_BLOCKED = re.compile(r"(?<![\w-])(?:sudo|sudoedit|su|doas|pkexec|gksu|gksudo|kdesu|run0|runuser|"
                      r"sh|bash|dash|zsh|fish|systemctl|loginctl|shutdown|reboot|poweroff|halt|xdg-open|gio)(?![\w-])")


def _safe(app, roots, glib):
    key = app.get_id() or ""
    if not re.fullmatch(r"[\w][\w.+-]*\.desktop", key) or not app.should_show():
        return False
    if any(app.get_boolean(flag) for flag in ("Hidden", "NoDisplay", "Terminal")):
        return False
    categories = (app.get_categories() or "").split(";")
    if any("Settings" in item or item in ("ConsoleOnly", "SystemSetup") for item in categories):
        return False
    name = app.get_display_name() or ""
    if not name.strip() or not name.isprintable() or len(name) > 120:
        return False
    path = Path(app.get_filename() or "")
    if not path.is_file() or not any(path.is_relative_to(root) and
                                     "-".join(path.relative_to(root).parts) == key for root in roots):
        return False
    # Flatpak's exported launchers are symlinks. Check the actual destination too.
    target = path.resolve(strict=True)
    if not any(target.is_relative_to(root) for root in roots):
        return False
    stat = target.stat()
    if stat.st_uid not in (0, os.getuid(), Path("/usr").stat().st_uid) or stat.st_mode & 0o022:
        return False
    # Inspect the existing launcher only to reject elevated or shell shortcuts.
    # Never construct a command from it, or pass the transcript to a launcher.
    _, argv = glib.shell_parse_argv(app.get_commandline() or "")
    return (bool(argv) and shutil.which(argv[0]) is not None
            and not any(_BLOCKED.search(arg) for arg in argv))


def _installed():
    try:
        from gi.repository import Gio, GLib
    except ImportError:
        return {}
    data_dirs = [GLib.get_user_data_dir(), *GLib.get_system_data_dirs()]
    roots = [Path(d) / "applications" for d in data_dirs if os.path.isabs(d)]
    # Flatpak exports link back into the installation's app directory.
    roots.extend(Path(d).parents[1] / "app" for d in data_dirs if d.endswith("/flatpak/exports/share"))
    found = {}
    for app in Gio.AppInfo.get_all():
        try:
            if _safe(app, roots, GLib):
                found[app.get_id()] = app
        except (GLib.Error, AttributeError, OSError, RuntimeError, ValueError):
            continue
    return found


def applications() -> dict[str, str]:
    return {key: app.get_display_name() for key, app in _installed().items()}


@lru_cache(maxsize=4)
def _rules(language):
    data = json.loads((Path(__file__).with_name("commands") / f"{language}.json").read_text())
    patterns = []
    for template in data["launch"]:
        before, after = _normalize(template).split("{app}")
        patterns.append(re.compile(re.escape(before) + "(.+)" + re.escape(after)))
    return patterns, data["apps"]


def _names(key, label, aliases):
    full = _normalize(label)
    # Some app managers add versions and release channels to the visible name.
    short = re.sub(r" \((?:[0-9][\w.+-]*|nightly|beta|stable|wayland)\)$", "", full)
    names = {full, short}
    stem = key.removesuffix(".desktop").casefold()
    if re.fullmatch(r"[\w-]+", stem):
        names.add(stem)
    for product, variants in _PRODUCTS.items():
        if short in variants:
            names.add(product)
    names.update(alias for alias, product in SPOKEN_NAMES.items() if product in names)
    for product, words in aliases.items():
        if product in names:
            names.update(_normalize(word) for word in words)
    return names


def match(text: str, language: str) -> dict | None:
    if language not in ("en", "ru", "es", "de") or not text.isprintable():
        return None
    query = _normalize(text)
    if any(c in query for c in "/\\:;|$@<>&") or ".desktop" in query:
        return None
    patterns, aliases = _rules(language)
    targets = {m[1] for pattern in patterns if (m := pattern.fullmatch(query))}
    if not targets:
        return None
    matches = [{"action": "app", "value": key, "name": name}
               for key, name in applications().items() if targets & _names(key, name, aliases)]
    return matches[0] if len(matches) == 1 else None


def launch(desktop_id: str) -> None:
    # Refresh the allowlist at execution time, even after an approved preview.
    app = _installed().get(desktop_id) if isinstance(desktop_id, str) else None
    if app is None:
        raise RuntimeError("The application is unavailable or not allowed")
    from gi.repository import GLib
    try:
        launched = app.launch([], None)
    except (GLib.Error, OSError):
        raise RuntimeError("Failed to open the application") from None
    if not launched:
        raise RuntimeError("Failed to open the application")
