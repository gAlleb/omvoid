"""Check review and menu behavior without a real desktop, microphone or installer."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import menu
import review
import settings


class ReviewDialogs(unittest.TestCase):
    def test_close_reaches_compositor_before_return(self):
        cfg = settings.resolve({"language": "en"})
        gtk = MagicMock()
        with patch("review._gtk", return_value=(Mock(), gtk, Mock())):
            for accept in (True, False):
                dialog = gtk.Dialog.return_value
                dialog.reset_mock()
                dialog.run.return_value = gtk.ResponseType.ACCEPT if accept else gtk.ResponseType.CANCEL
                result = review.review(cfg, "Review desktop actions", "Open Terminal, Open Terminal,",
                                       "1. Open terminal\n2. Open terminal", "Run actions")
                self.assertEqual(result, accept)
                dialog.assert_has_calls([call.destroy(), call.get_display().sync()])
            chooser = gtk.FileChooserDialog.return_value
            chooser.run.return_value = gtk.ResponseType.CANCEL
            self.assertIsNone(review.choose_folder(cfg))
            chooser.assert_has_calls([call.destroy(), call.get_display().sync()])


class FreefallMenu(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"HOME": str(self.home), "PATH": str(self.home)}))
        self.terminal = self.enterContext(patch("menu.subprocess.run"))
        self.launch = self.enterContext(patch("menu.subprocess.Popen"))

    def select(self, language="en"):
        save, run = Mock(), Mock()
        with patch("menu.dialog", return_value="freefall") as dialog:
            menu.menu(settings.resolve({"language": language}), save, run)
        save.assert_not_called()
        run.assert_not_called()
        rows = dialog.call_args.args[2]
        self.assertEqual(list(rows)[3], "freefall")
        return rows["freefall"]

    def test_missing_install_opens_only_the_interactive_installer(self):
        for index, language in enumerate(settings.LANGUAGES):
            self.assertEqual(self.select(language), menu.LABELS["install_freefall"][index])
            args, kwargs = self.terminal.call_args
            self.assertEqual(args[0], [menu.ROOT / "bin/omvoid-launch-tui", menu.ROOT / "bin/omvoid-menu",
                                       "--run", menu.ROOT / "bin/omvoid-install-freefall"])
            self.assertEqual(kwargs["env"]["TERMINAL"], "alacritty")
        self.launch.assert_not_called()

    def test_existing_install_prefers_the_mango_helper_even_without_a_symlink(self):
        folder = self.home / ".local/share/freefall-skydive"
        folder.mkdir(parents=True)
        helper = folder / "mango-tray"
        helper.touch(mode=0o700)
        self.assertIsNone(menu.freefall_command())
        (folder / "freefall").touch(mode=0o700)
        self.assertEqual(self.select("ru"), "Управление экраном через Freefall")
        self.assertEqual(self.launch.call_args.args[0], [helper])
        self.terminal.assert_not_called()

    def test_standalone_install_opens_only_the_bar(self):
        binary = self.home / "freefall"
        binary.touch(mode=0o700)
        self.assertEqual(self.select(), "Control the screen with Freefall")
        self.assertEqual(self.launch.call_args.args[0], [str(binary), "--mode", "linux", "--bar"])
        self.terminal.assert_not_called()


if __name__ == "__main__":
    unittest.main()
