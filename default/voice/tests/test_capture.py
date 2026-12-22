"""Exercise the PipeWire capture loop without a microphone or a model."""
from array import array
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from speech import Speech, _amplify, samples


class VoiceCapture(unittest.TestCase):
    def setUp(self):
        self.speech = Speech.__new__(Speech)
        self.speech.cfg = dict(microphone="", idle_timeout=45, silence_ms=550)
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


if __name__ == "__main__":
    unittest.main()
