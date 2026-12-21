"""Every IPC invocation is mocked. No running compositor is needed."""

import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import windows


def response(data):
    return SimpleNamespace(stdout=json.dumps(data).encode())


class WindowFocus(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict("os.environ", {"MANGO_INSTANCE_SIGNATURE": "/nonexistent/test.sock"}))
        self.run = self.enterContext(patch("windows.subprocess.run"))
        self.browser = {"id": 7, "appid": "brave-origin-nightly"}
        self.chat = {"id": 8, "appid": "org.telegram.desktop"}
        self.run.return_value = response({"clients": [self.browser, self.chat]})

    def test_clients_drop_all_metadata_and_malformed_identities(self):
        self.run.return_value = response({"clients": [
            {**self.browser, "title": "private", "pid": 42, "is_visible": False, "tags": [5]},
            {"id": True, "appid": "Bad"}, {"id": -1, "appid": "Bad"}, {"id": "7", "appid": "Bad"},
            {"id": 3, "appid": "bad,dispatch"}, {"id": 5, "appid": "foo\nbar"}, None, {},
        ]})
        self.assertEqual(windows.clients(), [self.browser])
        self.run.assert_called_once_with(["mmsg", "get", "all-clients"], capture_output=True,
                                         check=True, timeout=2)

    def test_localized_explicit_requests(self):
        for lang, text, app in (
            ("en", "Switch to Brave!", self.browser), ("en", "Focus Telegram", self.chat),
            ("ru", "Переключись на Brave", self.browser), ("ru", "Вернись в Telegram.", self.chat),
            ("ru", "Вернись в телеграмм", self.chat), ("de", "Wechsle zu Brave", self.browser),
            ("de", "Fokussiere Telegram", self.chat), ("es", "Vuelve a Telegram", self.chat),
            ("es", "Cambia a Brave", self.browser), ("es", "Enfoca en Telegram", self.chat),
            ("en", "Focus org.telegram.desktop", self.chat),
        ):
            with self.subTest(text=text):
                self.assertEqual(windows.match(text, lang),
                                 {"action": "window", "value": app["id"], "name": app["appid"]})
        self.assertTrue(all(c.args[0][1] == "get" for c in self.run.call_args_list))

    def test_directions_and_ambient_speech_do_not_query_mango(self):
        for lang, text in (
            ("en", "Focus left"), ("en", "Switch to the next workspace"),
            ("en", "Focus window"), ("en", "Switch to desktop 3"), ("en", "Switch to 2"),
            ("en", "Do not switch to Brave"), ("en", "Open Brave"), ("en", "Focus Brave and quit"),
            ("en", "Focus Brave\nquit"), ("ru", "Переключись на восьмой экран"),
            ("de", "Wechsle zu Fenster"), ("es", "Cambia a escritorio"),
        ):
            self.assertIsNone(windows.match(text, lang), text)
        self.run.assert_not_called()

    def test_no_guessing_from_titles_suffixes_or_prefixes(self):
        self.run.return_value = response({"clients": [
            {"id": 1, "appid": "org.example.Editor", "title": "Brave"},
            {"id": 2, "appid": "brave-browser-preview"},
        ]})
        for text in ("Focus Brave", "Focus Editor", "Switch to org.example", "Switch to brav"):
            self.assertIsNone(windows.match(text, "en"))
        self.assertEqual(windows.match("Focus org.example.Editor", "en")["value"], 1)

    def test_ambiguous_windows_across_tags_never_pick_first(self):
        for other in ("brave-origin-nightly", "brave-browser"):
            self.run.return_value = response({"clients": [
                {**self.browser, "is_visible": True}, {"id": 3, "appid": other, "is_visible": False},
            ]})
            match = windows.match("Switch to Brave", "en")
            self.assertEqual(match["action"], "window")
            self.assertIsNone(match["value"])

    def test_focus_validates_identity_dispatches_and_checks_result(self):
        self.run.side_effect = [response({"clients": [self.chat]}), response({"success": True}),
                                response({**self.chat, "title": "private"})]
        windows.focus(8, "org.telegram.desktop")
        self.assertEqual(self.run.call_args_list, [
            call(["mmsg", *args], check=True, capture_output=True, timeout=2)
            for args in (["get", "all-clients"], ["dispatch", "focusid", "client,8"], ["get", "focusing-client"])
        ])

    def test_no_dispatch_for_stale_reused_or_ambiguous_id(self):
        for items in ([], [dict(self.chat, id=10)], [dict(self.chat, appid="Different")],
                      [self.chat, dict(self.chat, id=11)]):
            self.run.return_value = response({"clients": items})
            with self.assertRaises(OSError):
                windows.focus(8, "org.telegram.desktop")
        self.assertTrue(all(c.args[0][1] == "get" for c in self.run.call_args_list))

    def test_invalid_client_input_fails_before_ipc(self):
        for number, appid in ((True, "Test"), (0, "Test"), ("1", "Test"), (1, "Bad,quit"), (1, None)):
            with self.assertRaises(ValueError):
                windows.focus(number, appid)
        self.run.assert_not_called()

    def test_workspace_requires_a_positive_ipc_acknowledgement(self):
        import actions
        for result in ({"success": False}, {"error": "invalid tag"}, {}):
            self.run.return_value = response(result)
            with self.assertRaises(OSError):
                actions.execute({"action": "workspace", "value": 3})

    def test_missing_socket_bad_json_and_dispatch_errors(self):
        with patch.dict("os.environ", {"MANGO_INSTANCE_SIGNATURE": ""}):
            self.assertEqual(windows.clients(), [])
            self.run.assert_not_called()
        self.run.return_value = SimpleNamespace(stdout=b"not JSON")
        self.assertEqual(windows.clients(), [])
        for result in ({"error": "no client found"}, {"success": False}, {"success": True}):
            self.run.side_effect = [response({"clients": [self.chat]}), response(result), response(self.browser)]
            with self.assertRaises(OSError):
                windows.focus(8, self.chat["appid"])


if __name__ == "__main__":
    unittest.main()
