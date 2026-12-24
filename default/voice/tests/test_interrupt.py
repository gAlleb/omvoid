"""Barge-in must not turn a speaker, monitor or failed probe into a command."""
import json
from pathlib import Path
import subprocess
import sys
import threading
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import interrupt
import media_duck
from speech import Speech


class Interrupt(unittest.TestCase):
    def setUp(self):
        self.speech = Mock(cfg={"microphone": "", "language": "en"})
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

    def test_ucm_ports_distinguish_headphones_from_speakers(self):
        for name, speakers in (("Headphones", False), ("Headset", False), ("Speaker", True)):
            self.sink["active_port"] = "[Out] " + name
            route = interrupt._route("")
            self.assertEqual(route, interrupt.Route("19", "16", speakers=speakers))
            self.assertEqual(interrupt._input(route), None if speakers else "19")
        self.sink["active_port"] = "[Out] Line Out"
        self.assertIsNone(interrupt._route(""))

    def test_monitor_muted_and_unavailable_input_cannot_interrupt(self):
        self.mic["properties"]["device.class"] = "monitor"
        self.assertIsNone(interrupt._current(""))
        self.mic["properties"].pop("device.class")
        self.mic["mute"] = True
        self.assertIsNone(interrupt._current(""))
        self.mic["mute"] = False
        self.assertIsNone(interrupt._current("missing"))
        self.assertEqual(interrupt._current("mic"), interrupt.Route("19", "16"))
        self.assertEqual(interrupt._current("19"), interrupt.Route("19", "16"))

    def test_unplug_or_probe_failure_discards_audio_without_repeating_answer(self):
        with patch("interrupt._duplex", return_value=[0.1]):
            for changed in (("19", "99"), FileNotFoundError(), subprocess.TimeoutExpired("pactl", 1)):
                with patch("interrupt._route", side_effect=[interrupt.Route("19", "16"), changed]):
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

        def capture(source, level, ready, on_ready, preamp, abort):
            self.assertFalse(preamp)
            on_ready()
            self.assertTrue(failed.wait(1))

        player.communicate.side_effect = play
        self.speech.segment.side_effect = capture
        with patch("speech.select.select", return_value=([recorder.stdout], [], [])):
            self.assertIsNone(interrupt.speak(self.speech, "test", Mock()))
        self.speech.say.assert_not_called()

    def test_barge_in_ignores_echo_and_stops_only_after_a_new_phrase(self):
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

        user = Mock(**{"result.return_value": ("Switch to Brave", False)})
        turns = iter([Mock(**{"result.return_value": (text, False)})
                      for text in ("Open browser", "", "Previous sentence")] + [user])

        def capture(source, level, ready, on_ready, preamp, abort):
            self.assertFalse(preamp)
            self.assertIs(source, recorder.stdout)
            if on_ready:
                on_ready()
            self.assertTrue(started.wait(1))
            self.speech.vad.is_speech_detected.return_value = True
            self.assertFalse(ready())
            self.assertFalse(stopped.is_set())
            return next(turns)

        player.communicate.side_effect = play
        self.speech.segment.side_effect = capture
        with interrupt.audio_session({}), patch("speech.select.select", return_value=([recorder.stdout], [], [])):
            interrupt.remember("Previous sentence.")
            result = interrupt.speak(self.speech, "Please open the browser.", Mock())
        self.assertIs(result, user)
        self.assertTrue(stopped.is_set())
        self.assertEqual(self.speech.segment.call_count, 4)
        self.assertEqual(self.spawn.call_count, 2)
        self.speech.say.assert_not_called()
        for call, target in zip(self.spawn.call_args_list, ("19", "16")):
            argv = call.args[0]
            self.assertEqual(argv[argv.index("--target") + 1], target)
            self.assertIn("node.dont-fallback = true", argv[argv.index("-P") + 1])
            if argv[0] == "pw-play":
                self.assertEqual(argv[argv.index("--media-role") + 1], "Speech")

    def test_echo_or_lost_capture_never_truncates_the_next_audio_chunk(self):
        for end in (None, OSError("capture disconnected")):
            with self.subTest(end=end):
                first = threading.Event()
                resume = threading.Event()
                player = Mock(returncode=0)
                player.poll.return_value = 0
                self.spawn.side_effect = None
                self.spawn.return_value.__enter__.side_effect = [Mock(), player, player]
                self.speech.chunks.return_value = [(22050, b"start"), (22050, b"end")]
                player.communicate.side_effect = lambda *a, **kw: (first.set(), resume.wait(1))

                def capture(source, level, ready, on_ready, preamp, abort):
                    if on_ready:
                        on_ready()
                        self.assertTrue(first.wait(1))
                        return Mock(**{"result.return_value": ("First sentence.", False)})
                    resume.set()
                    if end:
                        raise end

                self.speech.segment.side_effect = capture
                with patch("speech.select.select", return_value=([True], [], [])):
                    self.assertIsNone(interrupt.speak(self.speech, "First sentence. Second sentence.", Mock()))
                self.assertEqual([c.args[0] for c in player.communicate.call_args_list], [b"start", b"end"])
                player.kill.assert_not_called()
                self.speech.say.assert_not_called()

    def test_answer_fragments_and_misheard_commands_are_echoes(self):
        self.assertTrue(interrupt.is_echo("Третий стол.", "Открой третий стол и браузер."))
        self.assertTrue(interrupt.is_echo("Twitch to Brave.", "Try saying Switch to Brave."))
        self.assertTrue(interrupt.is_echo("Open browser", "Please open the browser."))
        self.assertFalse(interrupt.is_echo("Stop listening", "Try saying Switch to Brave."))
        self.assertFalse(interrupt.is_echo("Перейди на восьмой стол", "Текущий заряд 80 процентов."))

    def test_explicit_stop_beats_echo_during_playback_in_both_languages(self):
        for language, reply, stop in (("ru", "Скажи стоп, чтобы закончить.", "Стоп!"),
                                      ("en", "You can say stop listening.", "Stop listening.")):
            with self.subTest(language=language):
                self.speech.cfg.update(language=language)
                self.speech.listen = Mock(return_value=Mock())
                interrupt.speak(self.speech, reply, Mock())
                accept = self.speech.listen.call_args.kwargs["accept"]
                self.assertFalse(accept(reply))
                self.assertTrue(interrupt.is_echo(stop, reply))
                self.assertTrue(accept(stop))

    def test_delayed_echo_is_bounded_to_the_current_conversation(self):
        with patch("interrupt.time.monotonic", return_value=1) as now, interrupt.audio_session({}):
            interrupt.remember("Try saying Open the browser.")
            interrupt.remember("You can also open the terminal.")
            self.assertTrue(interrupt.recent_echo("Open browser"))
            self.assertFalse(interrupt.recent_echo("Show timers"))
            now.return_value = 5
            self.assertFalse(interrupt.recent_echo("Open browser"))
            interrupt.remember("Open the browser")
        self.assertFalse(interrupt.recent_echo("Open browser"))

    def test_dsp_playback_stays_selected_but_monitor_tracks_one_physical_output(self):
        self.sink["properties"]["node.virtual"] = "true"
        device = dict(name="hardware", mute=False, active_port="analog-output-speaker",
                      properties={"object.serial": "27", "media.class": "Audio/Sink", "device.id": "3"})
        self.devices["sinks"].append(device)
        nodes = {1: {"client.id": 2, "node.name": "sink", "object.serial": 16},
                 2: {"client.id": 2, "node.name": "sink_output"},
                 3: {"object.serial": 27}}
        links = [{"output-node-id": 2, "input-node-id": 3}]
        with patch("interrupt._graph", return_value=([], nodes, links)):
            self.assertEqual(interrupt._current(""), interrupt.Route("19", "16", True, "27"))
            nodes[2]["client.id"] = 4
            self.assertIsNone(interrupt._current(""))
            nodes[2]["client.id"] = 2
            links.append({"output-node-id": 2, "input-node-id": 7})
            self.assertIsNone(interrupt._current(""))

    def test_diagnostics_never_opens_audio(self):
        with patch("interrupt.Path.is_file", side_effect=[True, False]):
            self.assertEqual(interrupt.diagnostics({}), {"webrtc_aec": False, "aec_active": False})
        self.spawn.assert_not_called()

    def test_verified_filter_uses_the_current_output_monitor_and_real_mic(self):
        proc = Mock(pid=44)
        proc.poll.return_value = None
        route = interrupt.Route("19", "16", True)

        def node(index, name, **props):
            return {"type": "PipeWire:Interface:Node", "id": index, "info": {"props":
                    {"node.name": name, "object.serial": index, **props}}}

        def link(src, dst):
            return {"type": "PipeWire:Interface:Link", "info": {
                "output-node-id": src, "input-node-id": dst, "state": "active"}}

        graph = [{"type": "PipeWire:Interface:Client", "id": 42, "info": {
            "props": {"application.process.id": 44}}}, node(19, "mic"), node(16, "speaker"),
            node(33, "aec", **{"client.id": 42}), node(35, "aec-capture", **{"client.id": 42}),
            node(36, "aec-monitor", **{"stream.capture.sink": True, "client.id": 42}),
            link(19, 35), link(16, 36)]
        with patch("interrupt.subprocess.check_output", side_effect=lambda *a, **k: json.dumps(graph)):
            self.assertEqual(interrupt._verified_source(proc, "aec", route), "33")
            graph[-1] = link(19, 36)
            self.assertIsNone(interrupt._verified_source(proc, "aec", route))
            graph[-1] = link(16, 36)
            proc.pid = 999
            self.assertIsNone(interrupt._verified_source(proc, "aec", route))

    def test_speaker_interruption_is_opt_in_and_uses_one_filter_per_conversation(self):
        self.sink["active_port"] = "analog-output-speaker"
        self.speech.cfg.update(speaker_interrupt=True, speak=True, interrupt=True)
        route = interrupt.Route("19", "16", True)
        audio = Mock()
        with patch("interrupt._start_echo", return_value=(Mock(), "aec", route)) as start, \
                patch("interrupt._verified_source", side_effect=["42", "42", "42", None]), \
                patch("interrupt._duplex", return_value=audio) as duplex:
            with interrupt.audio_session(self.speech.cfg):
                self.assertIs(interrupt.speak(self.speech, "one", Mock()), audio)
                self.assertIsNone(interrupt.speak(self.speech, "two", Mock()))
            start.assert_called_once()
            self.assertEqual(duplex.call_args.args[-2:], ("42", "16"))
            self.assertTrue(duplex.call_args.kwargs["speaker"])
            self.assertIsNone(interrupt.speak(self.speech, "three", Mock()))
            self.speech.say.assert_called_once_with("three")

    def test_missing_aec_falls_back_to_speech_without_opening_a_microphone(self):
        self.sink["active_port"] = "HiFi__Speaker__sink"
        self.speech.cfg.update(speaker_interrupt=True, speak=True, interrupt=True)
        self.spawn.side_effect = FileNotFoundError
        with interrupt.audio_session(self.speech.cfg):
            self.assertIsNone(interrupt.speak(self.speech, "test", Mock()))
        self.assertEqual(self.spawn.call_count, 1)
        self.assertIn("monitor.mode = true", self.spawn.call_args.args[0][-1])
        self.speech.say.assert_called_once_with("test")

    def test_remote_audio_server_never_receives_volume_changes_or_filters(self):
        self.info["is_local"] = "no"
        self.speech.cfg.update(duck=True, speaker_interrupt=True, speak=True, interrupt=True)
        with interrupt.audio_session(self.speech.cfg):
            self.assertIsNone(interrupt.speak(self.speech, "test", Mock()))
        self.spawn.assert_not_called()
        self.speech.say.assert_called_once_with("test")

    def test_remote_stt_does_not_record_while_speaking_on_any_route(self):
        self.speech.cfg.update(remote_stt=True, speaker_interrupt=True, speak=True, interrupt=True)
        with patch("interrupt._current", side_effect=AssertionError("probe")):
            with interrupt.audio_session(self.speech.cfg):
                interrupt.speak(self.speech, "test", Mock())
        self.speech.say.assert_called_once_with("test")
        self.spawn.assert_not_called()


class Duck(unittest.TestCase):
    def test_media_balance_user_edits_and_reused_ids(self):
        def stream(index, role="music"):
            return {"index": index, "properties": {"object.serial": str(index), "media.role": role},
                    "volume": {"left": {"value": 10000}, "right": {"value": 20000}}}

        streams = [stream(1), stream(2, "phone"), stream(3, "speech"), stream(4, "movie")]
        saved = {}

        def change(index, values):
            for v, channel in zip(values, streams[index-1]["volume"].values()):
                channel["value"] = v

        with patch("media_duck.subprocess.check_output", side_effect=lambda *a, **k: json.dumps(streams)), \
                patch("media_duck._set", side_effect=change) as apply:
            media_duck._update(saved)
            self.assertEqual(apply.call_count, 2)
            apply.assert_any_call(1, (6300, 12600))
            streams.append(stream(5))
            media_duck._update(saved)
            self.assertEqual(apply.call_count, 3)
            streams[3]["properties"]["object.serial"] = "123"
            streams[4]["volume"]["left"]["value"] = 6000
            media_duck._update(saved, restore=True)
            self.assertEqual(apply.call_count, 4)
            apply.assert_called_with(1, (10000, 20000))


if __name__ == "__main__":
    unittest.main()
