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


class ManageWindow(unittest.TestCase):
    def setUp(self):
        self.cfg = {"language": "en", "reply_language": "en"}
        self.ipc = self.enterContext(patch("windows._mmsg"))
        self.lock = self.enterContext(patch("session.locked", return_value=False))
        self.review = self.enterContext(patch("review.review", return_value=True))
        self.target = dict(id=9, pid=25, appid="editor", is_focused=True, foreign_toplevel_id="window", title="Draft")

    def test_preview_has_no_side_effects(self):
        for lang, phrase in (("en", "Move this window to the eighth workspace"),
                             ("ru", "Перемести окно на восьмой рабочий стол"),
                             ("de", "Verschiebe das Fenster auf Desktop acht"),
                             ("es", "Mueve la ventana al escritorio ocho")):
            self.assertEqual(windows.command(phrase, lang), dict(action="manage_window", value="move", workspace=8))
        for lang, phrase in (("en", "Close this window"), ("ru", "Закрой это окно"),
                             ("de", "Schließe dieses Fenster"), ("es", "Cierra esta ventana")):
            self.assertEqual(windows.command(phrase, lang)["value"], "close")
        for text in ("Close all windows", "Close this window?", "Don't close this window", "Close this window and quit",
                     "Move window to workspace 12", "Move window to the next window", "Toggle floating\n"):
            self.assertIsNone(windows.command(text, "en"))
        self.ipc.assert_not_called()
        self.review.assert_not_called()

    @patch("routing.decide", side_effect=AssertionError("Unexpected AI fallback"))
    def test_window_commands_route_locally_in_each_language(self, _):
        import session
        import settings
        for lang, commands in (
            ("ru", ("Сверни окно", "Восстанови окно", "Поменяй местами с окном сверху",
                    "Поменяй местами с окном снизу", "Закрой окно", "Перенеси окно на следующий стол")),
            ("en", ("Minimize this window", "Restore window", "Swap up", "Swap window down",
                    "Close window", "Move the window to the next workspace")),
            ("de", ("Fenster minimieren", "Fenster wiederherstellen", "Fenster nach oben tauschen",
                    "Fenster nach unten tauschen", "Schließe das Fenster", "Verschiebe das Fenster zum nächsten Desktop")),
            ("es", ("Minimiza la ventana", "Restaura la ventana", "Intercambia hacia arriba",
                    "Intercambia hacia abajo", "Cierra la ventana", "Mueve la ventana al siguiente escritorio")),
        ):
            cfg = settings.resolve(dict(language=lang, mode="hybrid", brain="codex", router=True))
            for phrase, op in zip(commands, ("minimize", "restore", "swap_up", "swap_down", "close", "move")):
                with self.subTest(phrase=phrase):
                    result = session.route(phrase, cfg, classify=True)
                    self.assertEqual((result["route"], result["action"], result["value"]), ("command", "manage_window", op))
                    if op == "move":
                        self.assertEqual(result["workspace"], "next")
        self.ipc.assert_not_called()
        self.review.assert_not_called()

    def test_operations_target_a_specific_mango_client(self):
        for phrase, cmd in (("Toggle fullscreen", "togglefullscreen"), ("Toggle floating", "togglefloating"),
                            ("Center window", "centerwin"), ("Swap window left", "exchange_client,left"),
                            ("Swap right", "exchange_client,right"), ("Move window to desktop 5", "tag,5,0"),
                            ("Swap up", "exchange_client,up"), ("Swap down", "exchange_client,down"),
                            ("Minimize window", "minimized"), ("Move window to the next workspace", "tagtoright,0"),
                            ("Move window to the previous desktop", "tagtoleft,0")):
            self.ipc.side_effect = [self.target, {"success": True}]
            windows.manage(windows.command(phrase, "en"), self.cfg)
            self.ipc.assert_called_with("dispatch", cmd, "client,9")
        self.ipc.side_effect = [{"success": True}]
        windows.manage(windows.command("Next layout", "en"), self.cfg)
        self.ipc.assert_called_with("dispatch", "switch_layout")
        self.ipc.side_effect = [{"success": True}]
        windows.manage(windows.command("Restore window", "en"), self.cfg)
        self.ipc.assert_called_with("dispatch", "restore_minimized")
        self.review.assert_not_called()

    def test_closing_by_voice_requires_local_speech_and_the_original_window(self):
        import session
        import settings
        cfg = settings.resolve(dict(language="en", voice_confirm=True))
        speech = object()
        close = session.route("Close window", cfg)
        close["target"] = windows.identity(self.target)
        self.ipc.return_value = dict(self.target, id=42)
        with self.assertRaises(RuntimeError):
            session.interactive(cfg, speech, close, "Close window")
        self.review.assert_not_called()
        self.ipc.return_value = self.target
        self.review.return_value = False
        for options in ({}, dict(voice_confirm=False), dict(server_voice="external"),
                        dict(tts_adapter="external")):
            self.assertIsNone(session.interactive({**cfg, **options}, speech, close, "Close window"))
            self.assertIs(self.review.call_args.kwargs["speech"], None if options else speech)
        self.assertTrue(all(c.args[0] == "get" for c in self.ipc.call_args_list))

    def test_auto_actions_cannot_move_minimize_or_close_a_different_window(self):
        cfg = dict(self.cfg, confirmations=False, confirm_close=True)
        self.ipc.return_value = dict(self.target, foreign_toplevel_id="different")
        for phrase in ("Move window to the next desktop", "Minimize window", "Close this window"):
            decision = windows.command(phrase, "en")
            with self.assertRaises(RuntimeError):
                windows.manage(dict(decision, target=windows.identity(self.target)), cfg)
        self.assertTrue(all(c.args[0] == "get" for c in self.ipc.call_args_list))
        self.review.assert_not_called()

    def test_closing_one_window_and_a_group_have_independent_prompts(self):
        cfg = dict(self.cfg, confirm_close=False, confirm_close_group=True)
        self.review.return_value = False
        group = [dict(self.target, id=n, foreign_toplevel_id=str(n)) for n in (1, 2)]
        self.ipc.return_value = dict(clients=group)
        self.assertIsNone(windows.manage(windows.command("Close both editor windows", "en"), cfg))
        self.review.assert_called_once()
        self.ipc.side_effect = [self.target, self.target, {"success": True}]
        windows.manage(windows.command("Close this window", "en"), cfg)
        self.review.assert_called_once()
        self.ipc.assert_called_with("dispatch", "killclient", "client,9")

    def test_unconfirmed_close_still_checks_exact_targets_twice(self):
        cfg = dict(self.cfg, confirm_close=False, voice_confirm=True)
        group = [dict(self.target, id=n, foreign_toplevel_id=str(n)) for n in (1, 2, 3)]
        for phrase, ids in (("Close this window", [9]), ("Close editor", [1]),
                            ("Close both editor windows", [1, 2]), ("Close all editor windows", [1, 2, 3])):
            with self.subTest(phrase=phrase):
                close = windows.command(phrase, "en")
                named = close["value"] == "close_named"
                view = {"clients": [*group[:len(ids)], dict(self.target, appid="other")]} if named else self.target
                self.ipc.reset_mock()
                self.ipc.side_effect = [view, view] + [{"success": True}] * len(ids)
                windows.manage(close, cfg, speech=object())
                self.assertEqual(self.ipc.call_args_list,
                                 [call("get", "all-clients" if named else "focusing-client")] * 2
                                 + [call("dispatch", "killclient", f"client,{n}") for n in ids])
        self.review.assert_not_called()

    def test_unconfirmed_close_cannot_bypass_local_input_focus_or_lock(self):
        cfg = dict(self.cfg, confirm_close=False)
        close = windows.command("Close this window", "en")
        for options in (dict(remote_stt=True), dict(mode="cloud")):
            self.assertIsNone(windows.manage(close, {**cfg, **options}))
        self.ipc.assert_not_called()
        self.ipc.return_value = self.target
        with self.assertRaises(RuntimeError):
            windows.manage(dict(close, target=windows.identity(dict(self.target, id=10))), cfg)
        self.lock.side_effect = [False, True]
        with self.assertRaises(RuntimeError):
            windows.manage(close, cfg)
        self.assertTrue(all(c.args[0] == "get" for c in self.ipc.call_args_list))
        self.review.assert_not_called()

    def test_close_is_confirmed_rechecked_and_addressed_by_id(self):
        close = windows.command("Close this window", "en")
        self.ipc.side_effect = [self.target, self.target, {"success": True}]
        windows.manage(close, self.cfg)
        self.assertIn("Draft", self.review.call_args.args[3])
        self.ipc.assert_called_with("dispatch", "killclient", "client,9")
        self.review.return_value = False
        self.ipc.side_effect = [self.target]
        self.assertIsNone(windows.manage(close, self.cfg))
        self.review.return_value = True
        self.ipc.reset_mock()
        for confirm in (True, False):
            for patch_data in (dict(id=10), dict(title="Another"), dict(is_focused=False), dict(pid=37),
                               dict(foreign_toplevel_id="reused"), dict(appid="browser")):
                self.ipc.side_effect = [self.target, {**self.target, **patch_data}]
                with self.assertRaises(RuntimeError):
                    windows.manage(close, dict(self.cfg, confirm_close=confirm))
        self.assertTrue(all(c.args[0] == "get" for c in self.ipc.call_args_list))

    def test_explicit_fullscreen_is_idempotent_and_verified(self):
        for lang, phrase, enabled in (("en", "Make editor fullscreen", True), ("en", "Exit full screen", False),
                                      ("ru", "Включи полноэкранный режим для editor", True),
                                      ("de", "Vollbild verlassen", False), ("es", "Activa la pantalla completa", True)):
            d = windows.command(phrase, lang)
            after = dict(self.target, is_fullscreen=enabled)
            self.ipc.side_effect = [dict(self.target, is_fullscreen=not enabled), {"success": True}, after, after]
            windows.manage(d, self.cfg)
            windows.manage(d, self.cfg)
            self.assertEqual(self.ipc.call_args_list[-4:], [call("get", "focusing-client"),
                call("dispatch", "togglefullscreen", "client,9"), call("get", "client", "9"),
                call("get", "focusing-client")])
        self.ipc.side_effect = [dict(self.target, is_fullscreen=False)]
        with self.assertRaises(RuntimeError):
            windows.manage(windows.command("Make Brave fullscreen", "en"), self.cfg)
        for change in (dict(pid=26), dict(is_focused=False), dict(is_fullscreen=False)):
            self.ipc.side_effect = [dict(self.target, is_fullscreen=False), {"success": True},
                                    {**self.target, "is_fullscreen": True, **change}]
            with self.assertRaises(RuntimeError):
                windows.manage(windows.command("Enter fullscreen", "en"), self.cfg)

    def test_named_close_uses_exact_app_and_never_the_focused_window(self):
        windows_to_close = [{"id": n, "pid": 12, "appid": "Alacritty", "title": f"Shell {n}",
                             "foreign_toplevel_id": f"hash-{n}"} for n in (1, 2)]
        other = dict(self.target, title="Alacritty")
        all_clients = {"clients": [*windows_to_close, other]}
        for language, phrase, count in (("ru", "Закрой все окна терминала", "all"),
                                        ("en", "Close both terminal windows", "both"),
                                        ("de", "Schließe beide Terminalfenster", "both"),
                                        ("es", "Cierra todas las ventanas de terminal", "all")):
            decision = windows.command(phrase, language)
            self.assertEqual((decision["name"], decision["scope"]), ("alacritty", count))
            self.ipc.side_effect = [all_clients, all_clients, {"success": True}, {"success": True}]
            windows.manage(decision, self.cfg)
            self.assertEqual(self.ipc.call_args_list[-2:], [call("dispatch", "killclient", "client,1"),
                                                           call("dispatch", "killclient", "client,2")])
            self.assertIn("Shell 1", self.review.call_args.args[3])
            self.assertIn("Shell 2", self.review.call_args.args[3])
            self.assertNotIn("#9", self.review.call_args.args[3])

    def test_refuse_ambiguous_missing_excess_or_substituted_targets(self):
        group = [dict(self.target, id=n, foreign_toplevel_id=str(n)) for n in range(1, 12)]
        for command, count in (("Close editor", 2), ("Close editor", 0), ("Close both editor windows", 1),
                               ("Close both editor windows", 3), ("Close all editor windows", 11)):
            self.ipc.return_value = {"clients": group[:count]}
            for confirm in (True, False):
                with self.assertRaises(RuntimeError):
                    windows.manage(windows.command(command, "en"), dict(self.cfg, confirm_close=confirm))
        self.review.assert_not_called()
        for after in (group[:3], group[:1], [group[0], dict(group[1], pid=55)],
                      [group[0], group[0]], [group[0], None], [group[0], dict(group[1], foreign_toplevel_id="")]):
            for confirm in (True, False):
                self.ipc.side_effect = [{"clients": group[:2]}, {"clients": after}]
                with self.assertRaises(RuntimeError):
                    windows.manage(windows.command("Close all editor windows", "en"), dict(self.cfg, confirm_close=confirm))
        self.assertTrue(all(c.args[0] == "get" for c in self.ipc.call_args_list))

    def test_refuse_invalid_or_locked_actions(self):
        for n in (0, 10, -1, True, "1,killclient"):
            with self.assertRaises(ValueError):
                windows.manage(dict(value="move", workspace=n), self.cfg)
        self.lock.return_value = True
        with self.assertRaises(RuntimeError):
            windows.manage(dict(value="close"), self.cfg)
        self.ipc.assert_not_called()
        self.review.assert_not_called()


if __name__ == "__main__":
    unittest.main()
