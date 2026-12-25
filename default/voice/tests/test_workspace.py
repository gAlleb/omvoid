"""No compositor or personal browser is started by these tests."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import session
import settings
import workspace


class DesktopTests(unittest.TestCase):
    def setUp(self):
        self.cfg = settings.resolve(dict(language="ru"))
        self.desk = workspace.Desktop()
        self.lock = self.enterContext(patch("session.locked", return_value=False))
        self.approve = self.enterContext(patch("review.review", return_value=False))
        self.spawn = self.enterContext(patch("subprocess.Popen"))

    def test_desktop_is_opt_in_and_uses_local_recognition(self):
        for text in ("Покажи стол агента", "На столе агента открой браузер"):
            decision = session.route(text, self.cfg)
            self.assertEqual(decision["action"], "desk")
            self.assertIsNone(self.desk.run(self.cfg, decision))
            for override in (dict(mode="cloud", brain="codex"), dict(remote_stt=True)):
                cfg = dict(self.cfg, **override)
                self.assertNotEqual(session.route(text, cfg).get("action"), "desk")
                with self.assertRaises(RuntimeError):
                    self.desk.run(cfg, decision)
        self.spawn.assert_not_called()
        self.assertIsNone(workspace.request("Не показывай стол агента", "ru"))
        for lang, phrase, op in (("ru", "Агент, покажи свой стол", "show"), ("ru", "Агент, где твой стол?", "status"),
                                 ("en", "Agent, show your desktop", "show"), ("en", "Agent, hide your desktop", "hide")):
            step = session.route(phrase, dict(self.cfg, language=lang))
            self.assertEqual((step["action"], step["value"]), ("desk", op))
        for text in ("Скрой стол агента", "Закрой стол агента"):
            self.assertEqual(self.desk.run(self.cfg, session.route(text, self.cfg)), settings.tr(self.cfg, "desk_closed"))

    def test_new_app_and_desktop_share_a_single_review_before_start(self):
        self.desk.run(self.cfg, session.route("На столе агента открой браузер", self.cfg))
        self.approve.assert_called_once()
        self.assertEqual(self.approve.call_args.kwargs["kind"], ("desk", "launch"))
        self.spawn.assert_not_called()

    @patch("shutil.which", return_value="/usr/bin/chromium")
    def test_only_reviewed_url_goes_to_private_browser(self, which):
        d = self.desk
        d.proc, d.tmp, d.apps = Mock(), Mock(), []
        d.proc.poll.return_value = None
        d.tmp.name = "/tmp/test-voice"
        d.env = {"PATH": "/usr/bin", "HOME": d.tmp.name, "WAYLAND_DISPLAY": "nested"}
        d.visible = Mock()
        d.status = Mock(return_value=settings.tr(self.cfg, "desk_open"))
        step = session.route("На столе агента найди документацию по Mango", self.cfg)
        d.run(self.cfg, step)
        self.spawn.assert_not_called()
        self.approve.return_value = True
        d.run(self.cfg, step)
        d.visible.assert_called_once_with(True)
        argv = self.spawn.call_args.args[0]
        self.assertEqual(self.spawn.call_args.kwargs["env"], d.env)
        self.assertIn("--user-data-dir=/tmp/test-voice/browser", argv)
        self.assertEqual(self.approve.call_args.args[3], argv[-1])
        self.assertTrue(argv[-1].startswith("https://search.brave.com/search?q="))
        self.assertNotIn("--incognito", argv)

    def test_status_never_opens_or_focuses_a_desktop(self):
        with patch("windows.dispatch") as dispatch:
            for lang, phrase in (("ru", "Где стол агента?"), ("en", "Where is the agent desktop?"),
                                 ("de", "Wo ist der Agenten-Desktop?"), ("es", "¿Dónde está el escritorio del agente?")):
                cfg = dict(self.cfg, language=lang)
                step = session.route(phrase, cfg)
                self.assertEqual(step["value"], "status")
                self.assertEqual(self.desk.run(cfg, step), settings.tr(cfg, "desk_closed"))
            self.desk.proc = Mock()
            self.desk.proc.poll.return_value = None
            for visible, label in ((False, "desk_hidden"), (True, "desk_open")):
                with patch.object(self.desk, "client", return_value=dict(is_visible=visible)):
                    self.assertEqual(self.desk.status(self.cfg), settings.tr(self.cfg, label))
            self.spawn.assert_not_called()
            self.approve.assert_not_called()
            dispatch.assert_not_called()

    def test_explicit_launch_restores_a_hidden_desktop_and_waits_for_focus(self):
        self.desk.proc = Mock()
        self.desk.proc.poll.return_value = None
        self.desk.window = (8, 43, "wlroots", "mine")
        with patch.object(self.desk, "client", side_effect=[dict(is_minimized=True), dict(is_visible=True),
                          dict(is_visible=True, is_focused=True)]), patch("windows.dispatch") as dispatch:
            self.desk.ensure(show=True)
        dispatch.assert_called_once_with("focusid", "client,8")

    @patch("windows._mmsg", return_value=dict(id=8, appid="wlroots", pid=43, foreign_toplevel_id="another"))
    @patch("windows.dispatch")
    def test_never_focus_a_reused_window_id(self, dispatch, ipc):
        self.desk.proc = Mock()
        self.desk.proc.poll.return_value = None
        self.desk.window = (8, 43, "wlroots", "mine")
        self.assertEqual(self.desk.status(self.cfg), settings.tr(self.cfg, "desk_closed"))
        with self.assertRaises(RuntimeError):
            self.desk.visible(True)
        dispatch.assert_not_called()

    @patch.dict("os.environ", MANGO_INSTANCE_SIGNATURE="/tmp/test")
    @patch("windows.subprocess.run")
    def test_only_a_missing_client_means_the_live_compositor_lost_its_window(self, ipc):
        self.desk.proc = Mock()
        self.desk.proc.poll.return_value = None
        self.desk.window = (8, 43, "wlroots", "mine")
        ipc.return_value.stdout = b'{"error":"client not found"}'
        self.assertEqual(self.desk.status(self.cfg), settings.tr(self.cfg, "desk_closed"))
        ipc.return_value.stdout = b'{"error":"unknown function"}'
        with self.assertRaises(OSError):
            self.desk.status(self.cfg)
