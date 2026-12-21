"""Barge-in must not turn a speaker, monitor or failed probe into a command."""
from pathlib import Path
import subprocess
import sys
import threading
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import interrupt
from speech import Speech


class Interrupt(unittest.TestCase):
    def setUp(self):
        self.speech = Mock(cfg={"microphone": ""})
        self.speech.listen = Speech.listen.__get__(self.speech)
        self.info = dict(default_source_name="mic", default_sink_name="sink",
                         is_local="yes", server_name="PulseAudio (on PipeWire 1.6)")
        self.mic = {"name": "mic", "mute": False,
                    "properties": {"media.class": "Audio/Source", "object.serial": "19"}}
        self.sink = {"name": "sink", "active_port": "analog-output-headphones", "mute": False,
                     "properties": {"object.serial": "16"}}
        self.devices = {"sources": [self.mic], "sinks": [self.sink]}
        self.enterContext(patch("interrupt._pulse", side_effect=lambda cmd:
                                self.info if cmd == "info" else self.devices))
        self.spawn = self.enterContext(patch("interrupt.subprocess.Popen",
                                           side_effect=AssertionError("Unexpected audio process")))

    def test_unverified_route_uses_normal_speech_without_recording(self):
        for port in ("analog-output-lineout", "hdmi-output-0", "HiFi__Speaker__sink", None):
            self.sink["active_port"] = port
            self.assertIsNone(interrupt.speak(self.speech, "test", Mock()))
        self.assertEqual(self.speech.say.call_count, 4)
        self.spawn.assert_not_called()

    def test_monitor_muted_and_unavailable_input_cannot_interrupt(self):
        self.mic["properties"]["device.class"] = "monitor"
        self.assertIsNone(interrupt._current(""))
        self.mic["properties"].pop("device.class")
        self.mic["mute"] = True
        self.assertIsNone(interrupt._current(""))
        self.mic["mute"] = False
        self.assertIsNone(interrupt._current("missing"))
        self.assertEqual(interrupt._current("mic"), ("19", "16"))
        self.assertEqual(interrupt._current("19"), ("19", "16"))

    def test_unplug_or_probe_failure_discards_audio_without_repeating_answer(self):
        with patch("interrupt._duplex", return_value=[0.1]):
            for changed in (("19", "99"), FileNotFoundError(), subprocess.TimeoutExpired("pactl", 1)):
                with patch("interrupt._route", side_effect=[("19", "16"), changed]):
                    self.assertIsNone(interrupt.speak(self.speech, "test", Mock()))
        self.speech.say.assert_not_called()

    def test_failed_playback_does_not_restart_the_answer(self):
        recorder, player = Mock(), Mock()
        self.spawn.side_effect = None
        self.spawn.return_value.__enter__.side_effect = [recorder, player]
        self.speech.chunks.return_value = [(22050, b"partly played")]
        failed = threading.Event()

        def play(*args, **kwargs):
            failed.set()
            raise BrokenPipeError

        def capture(source, level, ready, on_ready):
            on_ready()
            self.assertTrue(failed.wait(1))

        player.communicate.side_effect = play
        self.speech.segment.side_effect = capture
        with patch("speech.select.select", return_value=([recorder.stdout], [], [])):
            self.assertIsNone(interrupt.speak(self.speech, "test", Mock()))
        self.speech.say.assert_not_called()

    def test_barge_in_stops_playback_but_returns_the_whole_segment(self):
        started, stopped = threading.Event(), threading.Event()
        recorder, player = Mock(), Mock()
        self.spawn.side_effect = None
        self.spawn.return_value.__enter__.side_effect = [recorder, player]
        self.speech.chunks.return_value = [(22050, b"answer"), (22050, b"more")]
        player.poll.return_value = None
        player.kill.side_effect = stopped.set

        def play(*args, **kwargs):
            started.set()
            self.assertTrue(stopped.wait(1))

        def capture(source, level, ready, on_ready):
            self.assertIs(source, recorder.stdout)
            on_ready()
            self.assertTrue(started.wait(1))
            self.speech.vad.is_speech_detected.return_value = True
            ready()
            self.assertTrue(stopped.is_set())
            return [0.1, 0.2, 0.3]

        player.communicate.side_effect = play
        self.speech.segment.side_effect = capture
        with patch("speech.select.select", return_value=([recorder.stdout], [], [])):
            audio = interrupt.speak(self.speech, "test", Mock())
        self.assertEqual(audio, [0.1, 0.2, 0.3])
        self.assertEqual(self.spawn.call_count, 2)
        self.speech.say.assert_not_called()
        for call, target in zip(self.spawn.call_args_list, ("19", "16")):
            argv = call.args[0]
            self.assertEqual(argv[argv.index("--target") + 1], target)
            self.assertIn("node.dont-fallback = true", argv[argv.index("-P") + 1])

    def test_answer_fragments_and_misheard_commands_are_echoes(self):
        self.assertTrue(interrupt.is_echo("Третий стол.", "Открой третий стол и браузер."))
        self.assertTrue(interrupt.is_echo("Twitch to Brave.", "Try saying Switch to Brave."))
        self.assertFalse(interrupt.is_echo("Stop listening", "Try saying Switch to Brave."))
        self.assertFalse(interrupt.is_echo("Перейди на восьмой стол", "Текущий заряд 80 процентов."))


if __name__ == "__main__":
    unittest.main()
