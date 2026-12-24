"""Verify the boundary before a private Wayland connection can receive a gesture."""
import json
import os
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import seat


class PrivateSeat(unittest.TestCase):
    def setUp(self):
        root = Path("/nonexistent/desktop-test")
        self.enterContext(patch.object(seat, "RUNTIME", root.parent))
        proc = Mock(pid=20)
        proc.poll.return_value = None
        self.desk = SimpleNamespace(proc=proc, tmp=SimpleNamespace(name=str(root)), window=(1, 21, "wlroots", "outer"),
                                    env=dict(HOME=str(root), XDG_RUNTIME_DIR=str(root), WAYLAND_DISPLAY="wayland-0",
                                             MANGO_INSTANCE_SIGNATURE=str(root / "mango-21.sock")))
        self.window = [2, 22, "editor", "inner"]
        self.client = dict(id=2, pid=22, appid="editor", foreign_toplevel_id="inner", is_visible=True,
                           is_focused=True, x=10, y=10, width=620, height=460)
        self.clients = [self.client]
        self.image = b"\x89PNG\r\n\x1a\n" + struct.pack(">I4sII", 13, b"IHDR", 640, 480)
        outer = dict(id=1, pid=21, appid="wlroots", foreign_toplevel_id="outer", is_visible=True)
        self.outer = self.enterContext(patch("windows._mmsg", return_value=outer))
        self.locked = self.enterContext(patch("session.locked", return_value=False))
        self.enterContext(patch("os.getpgid", return_value=20))
        self.sock = self.enterContext(patch("socket.socket")).return_value.__enter__.return_value
        self.sock.getsockopt.return_value = struct.pack("3i", 21, os.getuid(), 0)
        self.sock.fileno.return_value = 30
        self.enterContext(patch("subprocess.check_output", side_effect=self.output))
        self.enterContext(patch("seat._device"))
        self.enterContext(patch("seat._sync"))

    def output(self, argv, **kwargs):
        if argv == ["/usr/bin/mmsg", "get", "all-clients"]:
            self.assertIs(kwargs["env"], self.desk.env)
            return json.dumps({"clients": self.clients})
        self.assertEqual(argv, ["/usr/bin/grim", "-s", "1", "-"])
        self.assertEqual(kwargs["env"], {"WAYLAND_SOCKET": "30"})
        self.assertEqual(kwargs["pass_fds"], (30,))
        return self.image

    def test_only_one_visible_focused_client_on_our_live_compositor(self):
        for clients in ([], [self.client] * 2, [dict(self.client, is_focused=False)],
                        [dict(self.client, foreign_toplevel_id="reused")]):
            self.clients = clients
            with self.assertRaises(RuntimeError):
                seat.capture(self.desk, self.window)
        self.clients = [self.client]
        for target, key, value in ((self.desk.env, "WAYLAND_DISPLAY", "/run/host/wayland-0"),
                                   (self.desk.env, "MANGO_INSTANCE_SIGNATURE", "/tmp/other"),
                                   (self.outer.return_value, "is_visible", False)):
            with patch.dict(target, {key: value}), self.assertRaises(RuntimeError):
                seat.capture(self.desk, self.window)
        self.sock.getsockopt.return_value = struct.pack("3i", 999, os.getuid(), 0)
        with self.assertRaises(RuntimeError):
            seat.capture(self.desk, self.window)
        self.sock.sendall.assert_not_called()

    def test_changed_frame_geometry_lock_or_approval_never_sends_input(self):
        for change in ("pixels", "box", "locked", "preview"):
            image = seat.capture(self.desk, self.window)
            if change == "pixels":
                self.image += b"x"
            elif change == "box":
                self.client["x"] += 1
            elif change == "locked":
                self.locked.return_value = True
            else:
                image += b"other"
            with self.assertRaises(RuntimeError):
                seat.perform(self.desk, self.window, "click", [100, 100], image)
            self.locked.return_value = False
        self.sock.sendall.assert_not_called()

    def test_only_bounded_gestures_once_per_frame(self):
        for op, args in (("click", [0, 0]), ("click", [True, 16]), ("click", [20.0, 20]),
                         ("drag", [20, 20, 635, 30]), ("scroll", ["left"]), ("type", ["abc"]),
                         ("key", ["Enter"]), ("key", ["Ctrl", "V"])):
            image = seat.capture(self.desk, self.window)
            with self.assertRaises(RuntimeError):
                seat.perform(self.desk, self.window, op, args, image)
        self.sock.sendall.assert_not_called()
        for op, args in (("click", [20, 20]), ("drag", [20, 20, 30, 50]), ("scroll", ["down"]), ("key", ["Tab"])):
            image = seat.capture(self.desk, self.window)
            self.assertTrue(seat.perform(self.desk, self.window, op, args, image))
            with self.assertRaises(RuntimeError):
                seat.perform(self.desk, self.window, op, args, image)
        self.assertEqual(self.sock.sendall.call_count, 4)
