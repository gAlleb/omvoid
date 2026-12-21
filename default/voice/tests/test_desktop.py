"""No applications, terminals or D-Bus services are started by these tests."""

from pathlib import Path
import shlex
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import desktop
import actions


class InstalledApps(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder = self.home / "applications"
        self.folder.mkdir()
        self.entries = []
        gio = SimpleNamespace(AppInfo=SimpleNamespace(get_all=lambda: list(self.entries)))
        glib = SimpleNamespace(Error=OSError, get_system_data_dirs=lambda: [],
                               get_user_data_dir=lambda: str(self.home),
                               shell_parse_argv=lambda cmd: (True, shlex.split(cmd)))
        self.enterContext(patch.dict(sys.modules, {"gi.repository": SimpleNamespace(Gio=gio, GLib=glib)}))
        self.enterContext(patch("desktop.shutil.which", side_effect=lambda x: x if x != "missing" else None))

    def app(self, key, name, command="installed", category="Utility;", flag=None):
        path = self.folder / key
        path.touch(mode=0o600)
        entry = Mock()
        entry.get_id.return_value = key
        entry.get_display_name.return_value = name
        entry.get_filename.return_value = str(path)
        entry.get_boolean.side_effect = lambda field: field == flag
        entry.get_categories.return_value = category
        entry.get_commandline.return_value = command
        entry.should_show.return_value = True
        entry.launch.return_value = True
        self.entries.append(entry)
        return entry

    def test_visible_launchable_apps_only(self):
        self.app("browser.desktop", "Browser", "/usr/bin/installed %U")
        self.app("terminal.desktop", "Console", flag="Terminal")
        self.app("hidden.desktop", "Hidden", flag="Hidden")
        self.app("no.desktop", "Not in menus", flag="NoDisplay")
        self.app("settings.desktop", "Control Panel", category="GTK;Settings;")
        self.app("console.desktop", "Monitor", category="System;ConsoleOnly;")
        self.app("empty.desktop", "Missing", "missing")
        self.app("bad.desktop", "Bad", "app '")
        self.app("newline.desktop", "Display\nname")
        self.app("foreign.desktop", "Unavailable").should_show.return_value = False
        for i, command in enumerate(("/usr/bin/pkexec app", "env test=1 sudo app", "kitty -e doas editor",
                                     "foot -- sh -c anything", "env -S 'sudo app'", "systemctl reboot")):
            self.app(f"privileged{i}.desktop", f"Privileged {i}", command)
        self.assertEqual(desktop.applications(), {"browser.desktop": "Browser"})
        for entry in self.entries:
            entry.launch.assert_not_called()

    def test_reject_untrusted_sources(self):
        self.app("writable.desktop", "Writable")
        (self.folder / "writable.desktop").chmod(0o666)
        self.app("link.desktop", "Link")
        outside = self.home / "outside.desktop"
        outside.touch()
        (self.folder / "link.desktop").unlink()
        (self.folder / "link.desktop").symlink_to(outside)
        self.app("outside.desktop", "Outside").get_filename.return_value = str(outside)
        self.app("wrong.desktop", "Wrong").get_id.return_value = "other.desktop"
        self.app("invalid.desktop", "Invalid").get_id.return_value = "../invalid.desktop"
        self.assertEqual(desktop.applications(), {})

    def test_complete_localized_requests_and_exact_aliases(self):
        self.app("firefox.desktop", "Firefox Web Browser")
        self.app("brave-origin-nightly.desktop", "Brave Origin (nightly)")
        self.app("org.telegram.desktop.desktop", "Telegram Desktop")
        self.app("obsidian.desktop", "Obsidian (1.13.7)")
        self.app("nautilus.desktop", "Files")
        for text, lang, key in (
            ("Open Firefox!", "en", "firefox.desktop"),
            ("Launch the Firefox Web Browser", "en", "firefox.desktop"),
            ("Open the Firefox Web Browser.", "en", "firefox.desktop"),
            ("Start Brave", "en", "brave-origin-nightly.desktop"),
            ("Открой телеграмм.", "ru", "org.telegram.desktop.desktop"),
            ("Запусти Telegram", "ru", "org.telegram.desktop.desktop"),
            ("Открой обсидиан", "ru", "obsidian.desktop"),
            ("Öffne den Dateimanager", "de", "nautilus.desktop"),
            ("Brave starten", "de", "brave-origin-nightly.desktop"),
            ("Abre Telegram", "es", "org.telegram.desktop.desktop"),
        ):
            with self.subTest(text=text):
                hit = desktop.match(text, lang)
                self.assertEqual(hit and hit["value"], key)
        self.assertEqual(desktop.match("Open Brave", "en"), {
            "action": "app", "value": "brave-origin-nightly.desktop", "name": "Brave Origin (nightly)"})
        for entry in self.entries:
            entry.launch.assert_not_called()

    def test_no_ambient_partial_or_ambiguous_launch(self):
        self.app("brave.desktop", "Brave Browser")
        self.app("brave-origin-nightly.desktop", "Brave Origin (nightly)")
        self.app("music.desktop", "Music Player")
        for text in ("Open Brave", "Brave Browser", "Don't open Brave Browser", "Open Music Pla",
                     "Open Music Player now", "Open /tmp/file", "Open https://example.com",
                     "Open brave.desktop", "Open Brave Browser; reboot", "Open Brave Browser\n",
                     "Open Brave Browser and Music Player", "Open Brave Browser --private-window"):
            with self.subTest(text=text):
                self.assertIsNone(desktop.match(text, "en"))
        self.assertIsNone(desktop.match("Open Music Player", "../../etc"))
        self.assertEqual(desktop.match("Open Brave Browser", "en")["value"], "brave.desktop")

    def test_spoken_request_uses_the_approved_launcher_without_arguments(self):
        app = self.app("brave-origin-nightly.desktop", "Brave Origin (nightly)")
        action = actions.parse("Can you please open Brave?", "en")
        self.assertEqual(action["value"], "brave-origin-nightly.desktop")
        actions.execute(action)
        app.launch.assert_called_once_with([], None)

    def test_launch_revalidates_and_accepts_no_arguments(self):
        app = self.app("org.telegram.desktop.desktop", "Telegram")
        key = desktop.match("Открой Telegram", "ru")["value"]
        for bad in ("Telegram", key + " %U", "file:///tmp/other.desktop", "../" + key, None):
            with self.assertRaises(RuntimeError):
                desktop.launch(bad)
        app.should_show.return_value = False
        with self.assertRaises(RuntimeError):
            desktop.launch(key)
        app.launch.assert_not_called()
        app.should_show.return_value = True
        desktop.launch(key)
        app.launch.assert_called_once_with([], None)
        app.launch.return_value = False
        with self.assertRaises(RuntimeError):
            desktop.launch(key)
        app.launch.side_effect = OSError("private details")
        with self.assertRaisesRegex(RuntimeError, "Failed to open"):
            desktop.launch(key)
