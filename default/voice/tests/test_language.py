"""Exercise the input language from the menu and CLI through decoder selection."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main
import menu
import models
import session
import settings
from speech import Speech, transcript


class InputLanguage(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config = home / "voice.json"
        self.enterContext(patch.dict(os.environ, {"LANG": "ru_RU.UTF-8"}, clear=True))
        self.enterContext(patch.object(settings, "CONFIG", self.config))
        self.enterContext(patch.object(models, "DATA", home / "models"))
        self.lib = self.enterContext(patch("models.runtime")).return_value
        self.enterContext(patch("session.stop"))
        self.enterContext(patch("session.Display"))
        self.enterContext(patch("main.notify"))
        self.enterContext(patch("subprocess.Popen", side_effect=AssertionError("unexpected process")))

    def test_language_selection_changes_the_recognizer_and_keeps_other_preferences(self):
        cfg = settings.load(dict(language="ru", profile="parakeet", brain="codex", mode="hybrid",
                                 reply_language="ru", voice="ru-irina"))
        for lang in ("en", "de", "es", "ru", "en"):
            with patch("menu.dialog", side_effect=["settings", "language", lang, None, None]):
                menu.menu(cfg, main.menu_save, Mock())
            cfg = settings.load()
            self.assertEqual((cfg["language"], cfg["reply_language"], cfg["voice"]), (lang, "ru", "ru-irina"))
            self.assertEqual((cfg["mode"], cfg["brain"]), ("hybrid", "codex"))
            self.assertEqual(models.profile(cfg), "gigaam" if lang == "ru" else "canary")
            self.assertNotIn("parakeet", models.assets(cfg))
            self.lib.reset_mock()
            Speech(cfg).load()
            decoder = self.lib.OfflineRecognizer
            if lang == "ru":
                decoder.from_nemo_canary.assert_not_called()
                args = decoder.from_transducer.call_args.kwargs
                self.assertEqual(args["feature_dim"], 64)
                self.assertEqual(Path(args["decoder"]), models.path("gigaam") / "decoder.onnx")
            else:
                decoder.from_transducer.assert_not_called()
                args = decoder.from_nemo_canary.call_args.kwargs
                self.assertEqual((args["src_lang"], args["tgt_lang"]), (lang, lang))

    def test_command_line_switch_resets_only_incompatible_voices(self):
        settings.load(dict(language="ru", profile="parakeet", voice="ru-dmitri"))
        with patch("builtins.print"):
            main.main("language", "en")
        cfg = settings.load()
        self.assertEqual((cfg["reply_language"], cfg["voice"], models.profile(cfg)), ("en", "auto", "canary"))
        settings.load(dict(voice="en-ryan", profile="tiny"))
        cfg = settings.load(dict(language="en"))
        self.assertEqual((cfg["voice"], models.profile(cfg)), ("en-ryan", "tiny"))
        Speech(cfg).load()
        self.assertEqual(self.lib.OfflineRecognizer.from_whisper.call_args.kwargs["language"], "en")
        cfg = settings.load(dict(profile="parakeet"))
        self.assertEqual(models.profile(cfg), "parakeet")
        self.assertIn("Detect language", menu.profile_names(cfg)["parakeet"])

    def test_input_models_are_remembered_per_language_without_restoring_autodetection(self):
        settings.load(dict(language="ru", profile="tiny"))
        self.assertEqual(models.profile(settings.load(dict(language="en"))), "canary")
        self.assertEqual(models.profile(settings.load(dict(language="ru"))), "tiny")
        settings.load(dict(profile="parakeet"))
        self.assertEqual(models.profile(settings.load(dict(language="de"))), "canary")
        self.assertEqual(models.profile(settings.load(dict(language="ru"))), "tiny")
        settings.load(dict(profile="auto"))
        settings.load(dict(language="en", profile="tiny"))
        self.assertEqual(models.profile(settings.load(dict(language="ru"))), "gigaam")
        self.assertEqual(models.profile(settings.load(dict(language="en"))), "tiny")
        for invalid in ({"en": "parakeet"}, {"fr": "tiny"}, [], {"de": 1}):
            with self.assertRaises(ValueError):
                settings.load(dict(profiles=invalid))

    def test_model_catalog_browsing_and_choosing_a_compatible_language(self):
        cfg = settings.load(dict(language="ru", reply_language="ru", mode="hybrid", brain="codex"))
        before = self.config.read_bytes()
        with patch("menu.dialog", side_effect=["settings", "models", "canary", None, "silero",
                                                "back", None, None, None]) as dialog:
            menu.menu(cfg, main.menu_save, Mock())
            self.assertEqual(set(dialog.call_args_list[3].args[2]), {"en", "de", "es", "back"})
        self.assertEqual(self.config.read_bytes(), before)
        with patch("menu.dialog", side_effect=["settings", "models", "canary", "en", None, None, None]):
            menu.menu(cfg, main.menu_save, Mock())
        cfg = settings.load()
        self.assertEqual((cfg["language"], models.profile(cfg), cfg["reply_language"]), ("en", "canary", "ru"))
        self.assertEqual((cfg["mode"], cfg["brain"]), ("hybrid", "codex"))

    def test_cancel_builtin_download_keeps_external_provider_and_original_file(self):
        cfg = settings.load(dict(language="en", mode="hybrid", brain="codex"))
        before = self.config.read_bytes()
        with patch("models.installed", return_value=True), patch("local_ai.download_mb", return_value=421.2), \
                patch("main.choose", return_value=0), patch("local_ai.setup") as install:
            self.assertEqual(main.menu_save(menu.provider_defaults("builtin")), cfg)
            install.assert_not_called()
        self.assertEqual(self.config.read_bytes(), before)

    def test_first_choice_is_pinned_even_if_it_matches_the_current_locale(self):
        with patch("main.choose", side_effect=[0, 1, 0]), patch("models.install"):
            main.setup(settings.load())
        self.assertEqual(json.loads(self.config.read_text())["language"], "ru")
        with patch.dict(os.environ, {"LANG": "en_US.UTF-8"}):
            self.assertEqual(models.profile(settings.load()), "gigaam")

    def test_cancel_or_failed_download_keeps_previous_language(self):
        settings.load(dict(language="ru", profile="parakeet"))
        before = self.config.read_bytes()
        models.path("silero").mkdir(parents=True)
        (models.path("silero") / ".complete").touch()
        with patch("main.choose", return_value=0), patch("models.install") as install:
            self.assertEqual(main.menu_save(dict(language="en"))["language"], "ru")
            install.assert_not_called()
        with patch("main.choose", return_value=1), patch("models.install", side_effect=RuntimeError("failed")):
            with self.assertRaisesRegex(RuntimeError, "failed"):
                main.menu_save(dict(language="en"))
        self.assertEqual(self.config.read_bytes(), before)

    def test_foreign_script_is_never_stripped_into_a_command_or_sent_to_ai(self):
        for lang in ("en", "de", "es"):
            cfg = settings.resolve(dict(language=lang, brain="codex", mode="hybrid"))
            for phrase in ("Некст воркспейс", "не open Brave", "Explain что это", "Switch tо Brave", "Ꙗ"):
                with self.subTest(language=lang, text=phrase):
                    self.assertEqual(transcript(phrase, lang), "")
                    self.assertEqual(session.route(phrase, cfg), {"route": "unknown"})
                    self.assertEqual(session.route(phrase, cfg, dictate=True), {"route": "unknown"})
        for lang, text in (("ru", "Открой Brave"), ("de", "Öffne den Browser"), ("es", "¿Qué hora es?")):
            self.assertEqual(transcript(text, lang), text)
        cfg = settings.resolve(dict(language="en", profile="parakeet"))
        sp = Speech(cfg)
        sp.load()
        sp.recognizer.create_stream.return_value.result.text = "некст воркспейс"
        self.assertEqual(sp.transcribe([0.0]), "")

    def test_complete_spoken_phrases_after_language_switch(self):
        for lang, phrase, target in (
            ("en", "Switch to the next workspace.", "next"),
            ("en", "Next Workspiece,", "next"),
            ("en", "Which to the eighth desktop,", 8),
            ("ru", "Перейди на предыдущий рабочий стол.", "previous"),
            ("de", "Wechselt zur dritten Arbeitsfläche .", 3),
            ("es", "Cambia el tercer escritorio.", 3),
        ):
            cfg = settings.resolve(dict(language=lang, brain="codex", mode="hybrid"))
            self.assertEqual(session.route(phrase, cfg), dict(route="command", action="workspace", value=target))
