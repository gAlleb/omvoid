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
        for text in ("Покажи стол агента", "На столе агента открой браузер", "Скрой стол агента"):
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

    @patch("shutil.which", return_value="/usr/bin/chromium")
    def test_only_reviewed_url_goes_to_private_browser(self, which):
        d = self.desk
        d.proc, d.tmp, d.apps = Mock(), Mock(), []
        d.proc.poll.return_value = None
        d.tmp.name = "/tmp/test-voice"
        d.env = {"PATH": "/usr/bin", "HOME": d.tmp.name, "WAYLAND_DISPLAY": "nested"}
        step = session.route("На столе агента найди документацию по Mango", self.cfg)
        d.run(self.cfg, step)
        self.spawn.assert_not_called()
        self.approve.return_value = True
        d.run(self.cfg, step)
        argv = self.spawn.call_args.args[0]
        self.assertEqual(self.spawn.call_args.kwargs["env"], d.env)
        self.assertIn("--user-data-dir=/tmp/test-voice/browser", argv)
        self.assertEqual(self.approve.call_args.args[3], argv[-1])
        self.assertTrue(argv[-1].startswith("https://www.google.com/search"))

    @patch("windows._mmsg", return_value=dict(id=8, appid="wlroots", pid=43, foreign_toplevel_id="another"))
    @patch("windows.dispatch")
    def test_never_focus_a_reused_window_id(self, dispatch, ipc):
        self.desk.window = (8, 43, "wlroots", "mine")
        with self.assertRaises(RuntimeError):
            self.desk.visible(True)
        dispatch.assert_not_called()
