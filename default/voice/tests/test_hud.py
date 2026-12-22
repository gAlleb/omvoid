"""Render effects to memory, without creating windows or connecting to Wayland."""

import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    import cairo
    import hud
except (ImportError, ValueError) as exc:
    raise unittest.SkipTest("GTK and Cairo are unavailable") from exc


class Effects(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"XDG_CONFIG_HOME": str(home)}))
        self.enterContext(patch("hud.Layer"))
        self.load = self.enterContext(patch("hud.settings.load", return_value={"effect": "user:aurora"}))
        self.file = home / "omvoid/voice/effects/aurora.py"
        self.file.parent.mkdir(parents=True)
        self.surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, hud.WIDTH, hud.HEIGHT)
        self.cr = cairo.Context(self.surface)
        self.view = Mock(requested=None, opacity=1, state="listening", power=0.7, text="private text",
                         bg=(0, 0, 0), fg=(1, 1, 1), accent=(0, 1, 0), lights=((0, 0, 1), (1, 0, 0)))

    def draw(self):
        hud.HUD.appearance(self.view)
        hud.HUD.draw_hud(self.view, None, self.cr)

    def test_only_selected_hook_receives_visual_parameters(self):
        self.file.write_text("def draw(cr, width, height, state, level, t, colors):\n"
                             "    assert (width, height, state, level) == (440, 86, 'listening', 0.7)\n"
                             "    assert t > 0 and len(colors) == 5\n"
                             "    cr.set_source_rgb(*colors[2])\n    cr.paint()\n")
        self.load.return_value = {"effect": "panel"}
        with patch("hud.settings.user_effects") as effects:
            self.draw()
            effects.assert_not_called()
        self.view.panel.reset_mock()
        self.load.return_value = {"effect": "user:aurora"}
        self.draw()
        layer = self.view.custom.surface
        self.draw()
        self.assertIs(layer, self.view.custom.surface)
        self.assertNotEqual(layer, self.surface)
        self.assertEqual(int.from_bytes(self.surface.get_data()[:4], sys.byteorder), 0xff00ff00)
        self.view.panel.assert_not_called()
        self.assertEqual(self.view.caption.call_count, 3)

    def test_cairo_error_falls_back_on_same_frame_without_retry(self):
        self.file.write_text("def draw(cr, *args):\n    cr.set_source_rgb(1, 0, 0)\n    cr.paint()\n    cr.restore()\n")
        self.view.panel.side_effect = lambda cr: (cr.set_source_rgb(0, 0, 1), cr.paint())
        with patch("hud.UserEffect", wraps=hud.UserEffect) as effect:
            self.draw()
            self.assertEqual(int.from_bytes(self.surface.get_data()[:4], sys.byteorder), 0xff0000ff)
            self.draw()
            effect.assert_called_once_with("user:aurora")
        self.assertIsNone(self.view.custom)
        self.assertEqual(self.view.panel.call_count, 2)

    def test_invalid_or_replaced_source_cannot_break_the_panel(self):
        self.file.write_text("raise SystemExit(1)\n")
        self.draw()
        self.view.panel.assert_called_once()
        self.file.write_text("def draw(*args): pass\n")
        self.file.chmod(0o666)
        with patch("hud.settings.user_effects", return_value={"user:aurora": self.file}):
            with self.assertRaises(ValueError):
                hud.UserEffect("user:aurora")
            moved = self.file.rename(self.file.with_suffix(".old"))
            moved.chmod(0o600)
            self.file.symlink_to(moved)
            with self.assertRaises(OSError):
                hud.UserEffect("user:aurora")


if __name__ == "__main__":
    unittest.main()
