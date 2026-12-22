"""Desktop controls and model management with temporary files and fake tools."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import controls
import local_ai
import main
import menu
import models
import session
import settings


class Controls(unittest.TestCase):
    def setUp(self):
        self.cfg = settings.resolve(dict(language="en", mode="hybrid", brain="codex"))
        self.launch = self.enterContext(patch("controls.subprocess.Popen"))
        self.approve = self.enterContext(patch("review.review", return_value=False))
        self.enterContext(patch("session.locked", return_value=False))

    def test_examples_stay_local_and_require_complete_phrases(self):
        for i, language in enumerate(settings.LANGUAGES):
            cfg = {**self.cfg, "language": language}
            for key, phrases in controls._PHRASES.items():
                for text in phrases[i].split("|"):
                    with self.subTest(phrase=text):
                        self.assertEqual(session.route(text, cfg), dict(route="command", action="control", value=key))
        self.launch.assert_not_called()
        self.approve.assert_not_called()
        for text in ("don't lock the screen", "how do I open the menu?", "open file:///etc/passwd",
                     "open trusted.org@evil.net", "open https://foo.com/x", "open /tmp/app.desktop",
                     "open malicious.desktop", "set theme to ../abc", "open the menu\nshutdown"):
            self.assertIsNone(controls.parse(text, "en"), text)

    def test_urls_go_to_browser_only_after_review(self):
        for text, url in (("Open example dot org", "https://example.org"),
                          ("Search GitHub for Mango & Void", "https://github.com/search?q=mango+%26+void")):
            action = session.route(text, self.cfg)
            self.approve.return_value = False
            self.assertIsNone(controls.run(self.cfg, action, text))
            self.approve.assert_called_with(self.cfg, "OMVOID Voice", text, url, "Run actions")
            self.launch.assert_not_called()
            self.approve.return_value = True
            controls.run(self.cfg, action, text)
            self.assertEqual(self.launch.call_args.args[0], ["omvoid-launch-browser", url])
            self.launch.reset_mock()

    def test_local_computer_and_lookup_are_not_forwarded(self):
        for mode in ("local", "hybrid"):
            cfg = {**self.cfg, "mode": mode}
            self.assertEqual(session.route("In this window, click Save", cfg)["action"], "computer")
            self.assertEqual(session.route("Search Wikipedia for Prague", cfg)["action"], "lookup")
        self.assertEqual(session.route("In this window, click Save", {**self.cfg, "mode": "cloud"})["route"], "unknown")
        self.assertEqual(session.route("Open audio settings", self.cfg, dictate=True)["action"], "dictate")
        self.assertEqual(session.route("Open audio settings", self.cfg, screen=True)["route"], "answer")

    def test_power_and_notifications_use_fixed_arguments_and_prompt_when_needed(self):
        with patch("controls.subprocess.run") as run:
            for text in ("Lock screen", "Clear notifications", "Toggle screen recording", "Keep awake for an hour"):
                self.assertIsNone(controls.run(self.cfg, session.route(text, self.cfg), text))
            run.assert_not_called()
            self.launch.assert_not_called()
            text = "Enable power saver"
            controls.run(self.cfg, session.route(text, self.cfg), text)
            self.assertEqual(run.call_args.args[0], ["powerprofilesctl", "set", "power-saver"])


class ModelManagement(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(settings, "CONFIG", home / "voice.json"))
        self.enterContext(patch.object(settings, "RUNTIME", home))
        self.enterContext(patch.object(session, "LOCK", home / "listen.lock"))
        self.enterContext(patch.object(models, "DATA", home / "models"))
        ai = models.DATA / "ai"
        self.enterContext(patch.multiple(local_ai, DATA=ai, _GGUF=ai/"small.gguf", _BIN=ai/"bin"))
        self.cfg = settings.load(dict(language="ru", speak=False, brain="builtin", model="4b"))
        for key in ("gigaam", "tiny", "silero", "ru-irina"):
            folder = models.path(key)
            folder.mkdir(parents=True)
            (folder / ".complete").touch()
            (folder / "data").write_bytes(b"x"*10000)
        ai.mkdir()
        for large in (False, True):
            local_ai.weights(large)[0].write_bytes(b"model")

    def test_confirmed_removal_is_limited_to_unused_catalogue_entries(self):
        groups, active = models.storage(self.cfg)
        self.assertGreater(models.disk_mb(groups["gigaam"]), 0)
        self.assertTrue({"gigaam", "ru-irina", "qwen4", "runtime"} <= active)
        for key in ("gigaam", "ru-irina", "qwen4", "runtime", "../unrelated"):
            with self.assertRaises(RuntimeError):
                models.remove(key)
        for accepted in (False, True):
            with patch("menu.dialog", side_effect=["tiny", accepted]):
                menu.storage_menu(self.cfg, menu.labels(self.cfg))
            self.assertEqual(models.installed("tiny"), not accepted)
        models.remove("builtin")
        self.assertFalse(local_ai._GGUF.exists())
        self.assertTrue(local_ai.weights(True)[0].exists())

    def test_session_lock_and_symlinks_block_removal(self):
        import fcntl
        with session.LOCK.open("a+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with self.assertRaises(BlockingIOError):
                models.remove("tiny")
        source = models.path("tiny")
        source.rename(models.DATA / "elsewhere")
        source.symlink_to(models.DATA / "elsewhere")
        with self.assertRaises(RuntimeError):
            models.remove("tiny")
        self.assertTrue((source / "data").exists())

    def test_voice_preview_neither_saves_settings_nor_installs_unrelated_assets(self):
        before = settings.CONFIG.read_bytes()
        with patch("menu.dialog", side_effect=["preview", True, "back"]), \
                patch("models.install") as install, patch("speech.Speech") as speech:
            self.assertIsNone(menu.choose_voice(self.cfg, menu.labels(self.cfg), "en-ryan"))
            self.assertEqual(install.call_args.kwargs["keys"], [f"{models.ARCH}-py3", models.ABI, "en-ryan"])
            speech.return_value.say.assert_called_once_with(menu.LABELS["sample"][0])
        self.assertEqual(settings.CONFIG.read_bytes(), before)

    def test_hardware_hints_and_explicit_large_model_selection(self):
        for ram, cores, en, de, ai in ((3, 2, "tiny", "tiny", "builtin"), (16, 8, "canary", "parakeet", "qwen4")):
            with patch("models.hardware", return_value=dict(ram_gib=ram, cpus=cores)):
                self.assertEqual(models.recommend("ru"), ("gigaam", ai))
                self.assertEqual(models.recommend("en"), (en, ai))
                self.assertEqual(models.recommend("de"), (de, ai))
        args = main.parser().parse_args(["brain", "builtin", "4b"])
        self.assertEqual(main.select_brain(args), menu.provider_defaults("qwen4"))
        self.assertEqual(local_ai.choice(settings.resolve(main.select_brain(args))), "qwen4")
