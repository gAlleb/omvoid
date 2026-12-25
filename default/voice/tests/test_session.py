"""Exercise the public entry point with all device and network I/O disabled."""
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import brains
import main
import models
import settings
import session
from speech import Speech, read_wav, write_wav


class VoiceSession(unittest.TestCase):
    def setUp(self):
        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config = temp / "voice.json"
        self.enterContext(patch.object(settings, "CONFIG", self.config))
        self.enterContext(patch.object(models, "DATA", temp / "models"))
        self.enterContext(patch.object(session, "STATE", temp / "state"))
        self.enterContext(patch.object(session, "LOCK", temp / "lock"))
        self.enterContext(patch.dict("os.environ", {"LANG": "ru_RU.UTF-8"}, clear=True))
        self.enterContext(patch("main.notify"))
        self.enterContext(patch("sys.stdout", new_callable=io.StringIO))
        self.enterContext(patch("subprocess.Popen", side_effect=AssertionError("Unexpected process")))
        self.enterContext(patch("socket.socket", side_effect=AssertionError("Unexpected network access")))

    def test_lock_check_matches_only_live_lockers_for_this_user(self):
        entry = Mock(name="process")
        entry.name = "1234"
        entry.path = str(self.config.parent)
        comm = self.config.parent / "comm"
        with patch("session.os.scandir") as scan, patch("session.os.getuid", return_value=1000):
            scan.return_value.__enter__.return_value = [entry]
            entry.stat.return_value.st_uid = 1000
            for name in ("swaylock", "gtklock", "waylock"):
                comm.write_text(name + "\n")
                self.assertTrue(session.locked())
            entry.stat.return_value.st_uid = 1001
            self.assertFalse(session.locked())
            entry.stat.return_value.st_uid = 1000
            comm.write_text("swaylock-extra\n")
            self.assertFalse(session.locked())
            entry.stat.side_effect = ProcessLookupError
            self.assertFalse(session.locked())

    def test_smart_pauses_are_optional_and_keep_existing_installs_offline(self):
        for initial in ("{}", '{"language":"ru"}'):
            self.config.write_text(initial)
            self.assertFalse(settings.load()["smart_turn"])
            self.assertTrue(set(models.TURN_ASSETS).isdisjoint(models.missing(settings.load())))
        main.main("smart-turn", "on")
        self.assertTrue(set(models.TURN_ASSETS) <= set(models.missing(settings.load())))
        main.main("smart-turn", "off")
        main.main("interrupt", "off")
        cfg = settings.load()
        self.assertFalse(cfg["smart_turn"] or cfg["interrupt"])

    def test_models_command_is_read_only(self):
        with patch("local_ai.download_mb", return_value=421.2):
            main.main("models")
        output = sys.stdout.getvalue()
        for item in ("Canary", "GigaAM", "Parakeet", "Whisper", "Piper", "Silero", "Smart Turn", "Qwen3"):
            self.assertIn(item, output)
        self.assertIn("421.2 МБ", output)
        self.assertFalse(self.config.exists())

    def test_settings_are_private_and_validated(self):
        self.config.touch()
        self.assertEqual(settings.load()["language"], "ru")
        main.main("reply-language", "es")
        cfg = settings.load()
        self.assertEqual(cfg["reply_language"], "es")
        self.assertEqual(self.config.stat().st_mode & 0o777, 0o600)
        self.assertTrue(models.voice(cfg).startswith("es-"))
        for patch_ in ({"voice": "ru-irina"}, {"speed": True}, {"silence_ms": 100},
                       {"profile": "missing"}, {"mode": "cloud"}, {"secret": "value"}):
            with self.assertRaises(ValueError):
                settings.load(patch_)
            self.assertEqual(settings.load(), cfg)

    @patch("local_ai.installed_model", return_value=None)
    def test_only_explicit_external_mode_can_send(self, _model):
        for name in settings.EXTERNAL:
            cfg = settings.resolve({"brain": name})
            self.assertEqual(settings.provider(cfg), "off")
            self.assertEqual(session.route("Почему небо голубое?", cfg)["route"], "unknown")
            with self.assertRaises(RuntimeError):
                brains.ask("Private", cfg, [])
        main.main("brain", "agent", "codex")
        self.assertEqual(settings.provider(settings.load()), "off")
        main.main("mode", "hybrid")
        cfg = settings.load()
        self.assertEqual(session.route("Открой терминал", cfg)["route"], "command")
        self.assertEqual(session.route("Который час?", cfg)["route"], "info")
        self.assertEqual(session.route("Как работает Wi-Fi?", cfg), {"route": "answer", "provider": "codex"})
        main.main("mode", "cloud")
        cfg = settings.load()
        self.assertEqual(session.route("Открой терминал", cfg)["route"], "answer")
        self.assertEqual(session.route("Перестань слушать", cfg)["route"], "stop")
        main.main("brain", "claude")
        self.assertEqual(settings.provider(settings.load()), "off")

    def test_offline_switch_uses_installed_qwen_and_preserves_external_settings(self):
        for brain in ("codex", "custom"):
            original = settings.load(dict(mode="hybrid", brain=brain, router=True, model="remote",
                                          endpoint="https://api.example.test/v1", key_env="VOICE_TEST_KEY"))
            for model in ("", "4b", None):
                with self.subTest(brain=brain, model=model), patch("local_ai.installed_model", return_value=model):
                    main.main("mode", "local")
                    cfg = settings.load()
                    self.assertEqual((cfg["model"], cfg["key_env"], cfg["endpoint"]), (model or "", "", ""))
                    decision = session.route("Почему небо голубое?", cfg, classify=True)
                    if model is None:
                        self.assertEqual(decision, {"route": "unknown"})
                    else:
                        self.assertEqual(decision, {"route": "answer", "provider": "builtin"})
                        self.assertIn("4B" if model else "0.6B", settings.source_name(cfg))
                    main.main("mode", "hybrid")
                    self.assertEqual(settings.load(), original)

    def test_dictation_is_local_even_in_chat_mode(self):
        cfg = settings.resolve(dict(mode="cloud", brain="gemini"))
        command = session.route("Открой терминал", cfg, dictate=True)
        self.assertEqual(command, dict(route="command", action="dictate", value="Открой терминал"))
        with patch("models.missing", return_value=[]), patch("session.run") as run:
            main.start(cfg, "dictate")
            self.assertEqual(settings.provider(run.call_args.args[0]), "off")
            self.assertTrue(run.call_args.kwargs["once"] and run.call_args.kwargs["dictate"])

    def test_exact_window_or_local_ambiguity_without_a_provider_request(self):
        cfg = settings.resolve(dict(brain="codex", mode="hybrid"))
        editor = {"id": 13, "appid": "org.telegram.desktop"}
        with patch("windows.clients", return_value=[editor]):
            answer = session.route("Переключись на Телеграм", cfg)
            self.assertEqual(answer, dict(route="command", action="window", name=editor["appid"], value=13))
        with patch("windows.clients", return_value=[editor, {**editor, "id": 15}]):
            self.assertEqual(session.route("Вернись в Telegram", cfg)["route"], "info")

    def test_screen_input_is_explicit(self):
        cfg = settings.resolve({"brain": "builtin"})
        with self.assertRaises(RuntimeError):
            main.screen_region(cfg)
        cfg = settings.resolve({"brain": "local", "model": "example"})
        with patch("main.choose", return_value=0):
            self.assertIsNone(main.screen_region(cfg))
        self.assertEqual(session.route("Открой файлы", cfg, screen=True)["route"], "answer")

    def test_setup_never_opens_microphone_or_silently_selects_ai(self):
        with patch("models.missing", return_value=["tiny"]), patch("models.megabytes", return_value=5), \
                patch("models.runtime"), patch("models.install") as install, \
                patch("local_ai.download_mb", return_value=400), patch("local_ai.setup") as ai, \
                patch("main.choose", side_effect=[0, 1, None]):
            main.main("toggle")
            install.assert_not_called()
            ai.assert_not_called()
            self.assertFalse(self.config.exists())
            main.main("setup", "--yes")
            install.assert_called_once()
            ai.assert_not_called()

    def test_first_run_explicitly_chooses_offline_model(self):
        with patch("models.missing", return_value=["tiny"]), patch("models.megabytes", return_value=5), \
                patch("models.runtime"), patch("models.install"), patch("local_ai.download_mb", return_value=400), \
                patch("local_ai.setup") as ai, patch("main.choose", side_effect=[0, 1, 1]):
            main.main("toggle")
            ai.assert_called_once()
            self.assertEqual(settings.provider(settings.load()), "builtin")

    def test_stop_works_with_invalid_configuration(self):
        self.config.write_text("{")
        with patch("session.stop", return_value=True) as stop:
            main.main("toggle")
            main.main("stop")
            self.assertEqual(stop.call_count, 2)

    def test_held_input_uses_local_recognition_and_no_session_stop_on_release(self):
        self.config.write_text('{"brain":"codex","mode":"hybrid","smart_turn":true}')
        with patch.object(settings, "RUNTIME", self.config.parent), patch("models.missing", return_value=[]), \
                patch("session.stop") as stop, patch("session.run") as run:
            main.main("type", "--hold")
            cfg = run.call_args.args[0]
            self.assertTrue(cfg["_hold"]())
            self.assertEqual((settings.provider(cfg), cfg["speak"], cfg["smart_turn"]), ("off", False, False))
            self.config.write_text("{")
            main.main("type", "--release")
            self.assertFalse(cfg["_hold"]())
            run.assert_called_once()
            stop.assert_not_called()

    def test_toggle_wakes_suspended_session_without_stopping_or_relaunching(self):
        self.config.write_text("{")
        with patch("session.wake", return_value=True), patch("session.stop") as stop:
            main.main("toggle")
            stop.assert_not_called()

    def test_status_excludes_private_text(self):
        ui = session.Display(settings.resolve({}))
        with patch("sys.stderr", new_callable=io.StringIO) as err:
            ui.show("processing", "thinking", "My secret question")
            self.assertNotIn("secret", err.getvalue())
        data = json.loads(session.STATE.read_text())
        self.assertEqual(set(data), {"pid", "state", "title", "brain"})
        self.assertFalse(session.active())

    def test_no_capture_on_locked_desktop(self):
        with patch("session.locked", return_value=True), patch("session.Speech") as engine:
            with self.assertRaises(RuntimeError):
                session.conversation(settings.load(), Mock(), False, None)
            engine.assert_not_called()

    def test_manual_stop_does_not_leave_a_one_shot_microphone_open(self):
        cfg = settings.resolve(dict(idle_timeout=0))
        with patch("session.locked", return_value=False), patch("session.Speech") as engine:
            engine.return_value.listen.return_value = None
            for once, task in ((True, None), (False, "plan"), (False, None)):
                session.conversation(cfg, Mock(), once, None, task=task)
                self.assertEqual(engine.call_args.args[0]["idle_timeout"], 45 if once or task else 0)
        self.assertEqual(cfg["idle_timeout"], 0)

    def test_corrupted_model_never_extracted(self):
        self.config.write_bytes(b"truncated")
        with self.assertRaisesRegex(RuntimeError, "SHA256"):
            models.unpack("silero", self.config, self.config.parent)
        self.assertFalse((self.config.parent / "silero_vad.onnx").exists())

    def test_wav_format_and_stop_before_recording(self):
        wav = self.config.with_suffix(".wav")
        write_wav(wav, 22050, b"\0\0" * 256)
        with self.assertRaises(ValueError):
            read_wav(wav)
        write_wav(wav, 16000, b"\0\0" * 256)
        self.assertEqual(read_wav(wav), [0.0] * 256)
        speech = Speech.__new__(Speech)
        speech.cfg = settings.load()
        speech.preview_vad = Mock()
        speech.vad = Mock()
        speech.vad.is_speech_detected.return_value = False
        self.assertIsNone(speech.segment(None, None, ready=lambda: True))


if __name__ == "__main__":
    unittest.main()
