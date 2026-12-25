"""Exercise the PipeWire capture loop without a microphone or a model."""
from array import array
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from speech import CONFIRM, Speech, _amplify, samples, spoken_stop
import speech_io


class Replay(unittest.TestCase):
    def test_scoring_preserves_plan_order_stop_priority_and_missed_audio(self):
        from tests import replay
        with tempfile.TemporaryDirectory() as folder, patch.object(replay, "Speech") as engine, \
                patch.object(replay, "read_wav") as read, patch("builtins.print"):
            manifest = Path(folder) / "commands.tsv"
            manifest.write_text("ru\tstop.wav\tstop\tСкажи стоп.\n"
                                "en\tplan.wav\tworkspace.3,launch.browser,volume.down\n"
                                "en\techo.wav\techo\tOpen the terminal.\n")
            engine.return_value.transcribe.side_effect = [
                "Стоп!", "Go to workspace three, open the browser and lower the volume", "Open terminal"]
            self.assertFalse(replay.replay(manifest, "auto"))
            self.assertEqual(read.call_args.args[0], Path(folder) / "echo.wav")
            # A missed recording must not count as a correctly rejected negative command.
            manifest.write_text("en\tnegative.wav\tunknown\n")
            engine.return_value.transcribe.side_effect = [""]
            self.assertTrue(replay.replay(manifest, "auto"))


class VoiceCapture(unittest.TestCase):
    def setUp(self):
        self.speech = Speech.__new__(Speech)
        self.speech.cfg = dict(microphone="", idle_timeout=45, timeout=60, silence_ms=550)
        self.speech.preview_vad = Mock()
        self.speech.worker = Mock()
        self.speech.worker.submit.return_value.result.return_value = ("Open terminal", False)
        self.speech.vad = self.vad = Mock()
        self.vad.is_speech_detected.return_value = False
        self.recorder = self.enterContext(patch("speech.subprocess.Popen")).return_value
        self.process = self.recorder.__enter__.return_value
        self.process.poll.return_value = None
        self.enterContext(patch("speech.select.select", return_value=([self.process.stdout], [], [])))
        self.read = self.enterContext(patch("speech.os.read"))
        self.on_ready = Mock()

    def test_fragmented_first_frame_is_buffered_before_listening_indicator(self):
        first = array("h", (16 * i for i in range(512))).tobytes()
        self.read.side_effect = [first[:31], first[31:], bytes(1024)]
        self.vad.empty.side_effect = [True, False]
        self.vad.front.start = 300
        self.vad.front.samples = range(400)

        def started():
            self.assertEqual(self.read.call_count, 2)
            self.vad.accept_waveform.assert_called_once_with(samples(first))

        self.on_ready.side_effect = started
        self.speech.listen(Mock(), on_ready=self.on_ready)
        audio = self.speech.worker.submit.call_args.args[1]
        self.on_ready.assert_called_once_with()
        self.assertEqual(audio[:512], samples(first))
        self.process.terminate.assert_called_once()
        self.recorder.__exit__.assert_called_once()

    def test_quiet_voice_reaches_vad_but_buffer_stores_original_samples(self):
        first = array("h", range(512)).tobytes()
        self.read.side_effect = [first, bytes(1024)]
        self.vad.empty.side_effect = [True, False]
        self.vad.front.start = 300
        self.vad.front.samples = range(400)
        self.speech.listen(Mock())
        self.assertEqual(self.vad.accept_waveform.call_args_list[0].args[0],
                         [v * 6 for v in samples(first)])
        self.assertEqual(self.speech.worker.submit.call_args.args[1][:512], samples(first))

    def test_focus_is_sampled_only_once_at_speech_onset(self):
        self.read.return_value = bytes(1024)
        self.vad.empty.side_effect = [True, True, False]
        self.vad.is_speech_detected.side_effect = [False, True, False]
        self.vad.front.start, self.vad.front.samples = 0, range(512)
        self.speech.on_speech = Mock(side_effect=lambda: self.assertEqual(self.read.call_count, 2))
        self.speech.listen(Mock())
        self.speech.on_speech.assert_called_once()

    def test_dictation_holds_one_recorder_across_pauses(self):
        turn = Mock()
        turn.result.side_effect = [("first", False), ("second", False)]
        with patch.object(self.speech, "segment", side_effect=[turn, turn, None]):
            self.assertEqual(list(self.speech.phrases(Mock(), Mock())), ["first", "second"])
        self.recorder.__enter__.assert_called_once()
        self.process.terminate.assert_called_once()
        self.speech.cfg["remote_stt"] = True
        with self.assertRaises(RuntimeError):
            next(self.speech.phrases(Mock(), Mock()))
        self.recorder.__enter__.assert_called_once()

    def test_held_dictation_ignores_pauses_and_releases_before_confirmation(self):
        self.read.return_value = bytes(1024)
        self.vad.empty.return_value = False
        self.speech.cfg["_hold"] = lambda: self.read.call_count < 48
        self.assertIsNotNone(self.speech.listen(Mock()))
        self.assertNotIn("_hold", self.speech.cfg)
        self.speech.preview_vad.accept_waveform.assert_not_called()
        self.assertEqual(len(self.speech.worker.submit.call_args.args[1]), 48 * 512)
        self.process.terminate.assert_called_once()

    def test_short_tap_and_silent_hold_do_not_transcribe(self):
        self.speech.cfg["_hold"] = lambda: False
        self.assertIsNone(self.speech.listen(Mock()))
        self.recorder.assert_not_called()
        self.read.return_value = bytes(1024)
        self.vad.empty.return_value = True
        self.speech.cfg["_hold"] = lambda: self.read.call_count < 10
        self.assertIsNone(self.speech.listen(Mock()))
        self.speech.worker.submit.assert_not_called()

    def test_transcription_applies_one_bounded_gain_to_quiet_speech(self):
        self.speech.cfg["language"] = "en"
        self.speech.recognizer = Mock()
        stream = self.speech.recognizer.create_stream.return_value
        stream.result.text = "Open terminal"
        for peak, gain in ((0.0005, 1), (0.015, 6), (0.09, 2), (0.25, 1)):
            audio = [0, -peak, peak / 2]
            self.speech.transcribe(audio)
            stream.accept_waveform.assert_called_with(16000, [0, -peak * gain, peak * gain / 2])
            self.assertEqual(audio, [0, -peak, peak / 2])
            if gain == 1:
                self.assertIs(_amplify(audio, peak), audio)

    def test_failed_or_interrupted_input_never_announces_listening(self):
        self.read.side_effect = [bytes(100), b""]
        with self.assertRaisesRegex(RuntimeError, "PipeWire"):
            self.speech.listen(Mock(), on_ready=self.on_ready)
        self.assertIsNone(self.speech.listen(Mock(), lambda: True, on_ready=self.on_ready))
        self.on_ready.assert_not_called()
        self.vad.accept_waveform.assert_not_called()

    def test_remote_recognition_submits_only_one_final_clip(self):
        self.speech.cfg.update(remote_stt=True, language="en")
        self.read.side_effect = [bytes(1024)] * 3
        self.vad.empty.side_effect = [True, True, False]
        self.vad.front.start, self.vad.front.samples = 0, range(1500)
        self.speech.listen(Mock())
        self.speech.preview_vad.accept_waveform.assert_not_called()
        self.speech.worker.submit.assert_called_once()
        self.assertEqual(len(self.speech.worker.submit.call_args.args[1]), 1536)

    def test_waiting_for_a_job_preserves_the_listening_interval(self):
        self.speech.cfg.update(timeout=30, idle_timeout=120)
        ready = Mock(side_effect=[False, True])
        with patch("speech.time.monotonic", side_effect=[0, 80, 80, 81]), \
                patch("speech.select.select", return_value=([], [], [])):
            self.assertIsNone(self.speech.listen(Mock(), ready))
        self.assertEqual(ready.call_count, 2)

    def test_speaker_residual_is_filtered_without_losing_original_samples(self):
        self.speech.speaker_vad = detector = Mock()
        detector.empty.return_value = False
        detector.front.start, detector.front.samples = 0, range(512)
        first = array("h", [200] * 512).tobytes()
        self.read.return_value = first
        self.speech.listen(Mock(), pinned_mic="8", speaker=True)
        detector.accept_waveform.assert_called_once_with([0.0] * 512)
        self.assertEqual(self.speech.worker.submit.call_args.args[1], samples(first))
        self.assertIs(self.speech.vad, self.vad)

    def test_confirmation_is_exact_local_and_revocable(self):
        listen = self.speech.listen = Mock()
        for language, phrase in CONFIRM.items():
            self.speech.cfg.update(language=language)
            for reply in (phrase + "?", "no " + phrase, "", phrase + " later"):
                listen.return_value.result.return_value = (reply, False)
                self.assertFalse(self.speech.confirm(Mock()))
            listen.return_value.result.return_value = (phrase.upper() + ".", False)
            self.assertTrue(self.speech.confirm(Mock()))
        self.assertFalse(self.speech.confirm(Mock(), cancel=Mock(side_effect=[False, False, True])))
        listen.reset_mock()
        self.speech.cfg.update(remote_stt=True)
        self.assertFalse(self.speech.confirm(Mock()))
        listen.assert_not_called()

    def test_stop_during_confirmation_ends_the_session_without_approving(self):
        self.speech.cfg.update(language="ru", profile="auto")
        self.speech.listen = Mock()
        self.speech.listen.return_value.result.return_value = ("Прекратить прослушивание.", False)
        self.assertFalse(self.speech.confirm(Mock()))
        self.assertTrue(self.speech.stop_requested)

    def test_only_isolated_gigaam_stop_variants_end_a_conversation(self):
        cfg = dict(language="ru", profile="auto")
        for text in ("Топ.", "Топь!", "Топ-топ."):
            self.assertTrue(spoken_stop(text, cfg))
            self.assertFalse(spoken_stop(text, dict(cfg, remote_stt=True)))
            self.assertFalse(spoken_stop(text, dict(cfg, profile="tiny")))
        for text in ("Топ десять", "Напечатай топ", "Не стоп", "Сто", "Стол", "Что такое топ?"):
            self.assertFalse(spoken_stop(text, cfg))

    def test_confirmation_cancellation_stops_capture_even_midword(self):
        self.vad.is_speech_detected.return_value = True
        self.vad.empty.return_value = True
        self.read.return_value = bytes(1024)
        self.assertFalse(self.speech.confirm(Mock(), cancel=lambda: bool(self.read.call_count)))
        self.process.terminate.assert_called_once()

    def test_vad_shorter_pause_does_not_clip_the_end_of_a_word(self):
        # Silero may finish 100 ms after speech even with silence_ms set to 550.
        pcm = array("h", range(512 * 28)).tobytes()
        self.read.side_effect = [pcm[i:i + 1024] for i in range(0, len(pcm), 1024)]
        self.vad.empty.side_effect = [True] * 27 + [False]
        self.vad.front.start = 7100
        self.vad.front.samples = range(len(pcm) // 2 - 7100 - 1600)
        self.speech.listen(Mock())
        audio = self.speech.worker.submit.call_args.args[1]
        self.assertEqual(audio, samples(pcm)[700:])

    def test_after_long_silence_vad_positions_are_relative_to_capture_start(self):
        frames = 1000
        self.read.side_effect = (array("h", [i] * 512).tobytes() for i in range(frames))
        self.vad.empty.side_effect = [True] * (frames - 1) + [False]
        self.vad.front.start = frames * 512 - 8800 - 4800
        self.vad.front.samples = range(4800)
        self.speech.listen(Mock())
        audio = self.speech.worker.submit.call_args.args[1]
        self.assertEqual(len(audio), 6400 + 4800 + 2560)
        self.assertEqual(audio[0], ((frames * 512 - 20000) // 512) / 32768)
        self.assertEqual(audio[-1], ((frames * 512 - 6241) // 512) / 32768)

    def test_silence_timeout_and_manual_stop(self):
        self.vad.empty.return_value = True
        self.read.return_value = bytes(1024)
        for seconds in (30, 45, 120, 600, 0):
            self.speech.cfg["idle_timeout"] = seconds
            self.read.reset_mock()
            with patch("speech.time.monotonic", side_effect=lambda: self.read.call_count):
                self.assertIsNone(self.speech.listen(Mock(), abort=lambda: self.read.call_count >= 700))
            self.assertEqual(self.read.call_count, seconds or 700)


class SpeechBackends(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.home),
                                                 "OMVOID_VOICE_SERVER_KEY": "fixture"}, clear=True))
        self.enterContext(patch("socket.socket", side_effect=AssertionError("network")))
        self.https = self.enterContext(patch("speech_io.HTTPSConnection"))
        self.conn = self.https.return_value
        self.response = self.conn.getresponse.return_value
        self.response.status = 200
        self.cfg = dict(language="en", reply_language="ru", speed=1.1,
                        speech_server="https://trusted.invalid/voice/v1")

    def test_authenticated_speech_protocol_without_redirects(self):
        self.response.read.return_value = b'{"voices":["alex","../ignore"]}'
        self.assertEqual(speech_io.voices(self.cfg), ("alex",))
        self.assertEqual(self.conn.request.call_args.args, ("GET", "/voice/props"))
        self.assertEqual(self.conn.request.call_args.kwargs["headers"]["Authorization"], "Bearer fixture")
        self.cfg.update(remote_stt=True)
        self.response.read.return_value = b'{"text":"Recognized."}'
        self.assertEqual(speech_io.transcribe(self.cfg, [0, .5]), ("Recognized.", None))
        self.assertEqual(self.conn.request.call_args.args,
                         ("POST", "/voice/v1/audio/transcriptions?sample_rate=16000&language=en"))
        self.assertEqual(self.conn.request.call_args.kwargs["body"], b"\0\0\0@")
        self.response.status = 307
        with self.assertRaisesRegex(RuntimeError, "307"):
            speech_io.transcribe(self.cfg, [0])
        self.assertEqual(self.conn.request.call_count, 3)
        self.assertEqual(self.conn.close.call_count, 3)

    def test_server_language_is_optional_and_never_bypasses_input_validation(self):
        voice = Speech.__new__(Speech)
        voice.cfg = dict(self.cfg, remote_stt=True)
        for text, lang, expected, detected in (
            ("Hola", "es-MX", "Hola", "es"), ("Hallo", "DE", "Hallo", "de"),
            ("Hello", "fr", "Hello", None), ("Hello", "en bad", "Hello", None),
            ("Hello", None, "Hello", None), ("не open Brave", "ru", "", None),
        ):
            self.response.read.return_value = json.dumps(dict(text=text, language=lang)).encode()
            self.assertEqual(voice.transcribe([0.1]), expected)
            self.assertEqual(voice.last_language, detected)

    def test_server_voice_requires_explicit_choice_and_valid_pcm(self):
        self.cfg.update(server_voice="irina")
        self.response.read.return_value = bytes(10)
        self.response.getheader.return_value = "22050"
        self.assertEqual(speech_io.synthesize(self.cfg, "Привет"), (22050, bytes(10)))
        self.assertEqual(self.conn.request.call_args.args, ("POST", "/voice/v1/audio/speech"))
        self.assertEqual(json.loads(self.conn.request.call_args.kwargs["body"]),
                         dict(input="Привет", voice="irina", speed=1.1, language="ru", response_format="pcm"))
        self.response.read.return_value = b"x"
        with self.assertRaises(RuntimeError):
            speech_io.synthesize(self.cfg, "text")

    def test_untrusted_and_implicit_uploads_are_rejected_before_connecting(self):
        for url in ("http://test", "https://user@host", "https://test?key=secret", "https://test#x", ""):
            with self.assertRaises(ValueError):
                speech_io.validate(dict(self.cfg, remote_stt=True, speech_server=url))
        for patch_ in (dict(remote_stt=True, tts_adapter="demo"), dict(remote_stt=True, server_voice="demo"),
                       dict(tts_adapter="../demo"), dict(tts_adapter="demo", server_voice="other")):
            with self.assertRaises(ValueError):
                speech_io.validate({**self.cfg, **patch_})
        with self.assertRaises(ValueError):
            speech_io.transcribe(self.cfg, [1])
        del os.environ["OMVOID_VOICE_SERVER_KEY"]
        with self.assertRaises(RuntimeError):
            speech_io.voices(self.cfg)
        self.https.assert_not_called()

    def test_adapter_accepts_only_declared_language_and_does_not_inherit_secrets(self):
        folder = self.home / "omvoid/voice/voices"
        folder.mkdir(parents=True)
        (folder / "demo").touch(mode=0o700)
        self.assertEqual(speech_io.adapters("en"), ("demo",))
        self.assertEqual(speech_io.adapters("ru"), ())
        (folder / "demo.languages").write_text("ru de")
        self.cfg.update(tts_adapter="demo")
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav:
            wav.setparams((1, 2, 22050, 0, "NONE", ""))
            wav.writeframes(bytes(8))

        def render(cmd, **options):
            self.assertEqual(cmd, [folder / "demo"])
            self.assertEqual(options["input"], "Привет".encode())
            self.assertEqual(options["env"]["OMVOID_VOICE_LANGUAGE"], "ru")
            self.assertNotIn("OMVOID_VOICE_SERVER_KEY", options["env"])
            options["stdout"].write(buf.getvalue())

        with patch("speech_io.subprocess.run", side_effect=render):
            self.assertEqual(speech_io.synthesize(self.cfg, "Привет"), (22050, bytes(8)))
        self.https.assert_not_called()


if __name__ == "__main__":
    unittest.main()
