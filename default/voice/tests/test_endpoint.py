"""Drive both VAD timelines with raw PCM. No hardware or model is needed."""
from concurrent.futures import Future
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from endpoint import incomplete
from speech import Speech


class Detector:
    def __init__(self, events, active):
        self.events, self.active = events, active
        self.reset()

    def reset(self):
        self.frame = 0

    def accept_waveform(self, frame):
        self.frame += 1

    def is_speech_detected(self):
        return self.frame in self.active

    def empty(self):
        return self.frame not in self.events

    @property
    def front(self):
        first, last = self.events[self.frame]
        return SimpleNamespace(start=first, samples=range(last - first))

    def pop(self):
        del self.events[self.frame]


def immediate(fn, audio):
    result = Future()
    result.set_result(fn(audio))
    return result


class Endpoint(unittest.TestCase):
    def setUp(self):
        self.sp = sp = Speech.__new__(Speech)
        sp.cfg = dict(language="en", idle_timeout=45, timeout=60)
        sp.vad = Detector({24: (0, 3072)}, range(4, 24))
        sp.preview_vad = Detector({14: (0, 3072)}, range(4, 14))
        sp.recognizer = Mock()
        sp.transcribe = Mock(return_value="Open terminal.")
        sp.worker = Mock()
        sp.worker.submit.side_effect = immediate
        sp.turn_complete = Mock(return_value=False)
        self.source = Mock()
        self.enterContext(patch("speech.select.select", return_value=([self.source], [], [])))
        self.read = self.enterContext(patch("speech.os.read", return_value=bytes(1024)))
        self.enterContext(patch("subprocess.Popen", side_effect=AssertionError("unexpected process")))
        self.enterContext(patch("socket.socket", side_effect=AssertionError("unexpected network")))

    def test_local_preview_is_used_once_and_only_after_full_pause(self):
        def decode(audio):
            self.assertEqual(self.read.call_count, 14)
            return "Open terminal."
        self.sp.transcribe.side_effect = decode
        job = self.sp.segment(self.source, Mock())
        self.assertEqual(self.read.call_count, 24)
        self.assertEqual(job.result()[0], "Open terminal.")
        self.sp.transcribe.assert_called_once()
        self.sp.turn_complete.assert_not_called()

    def test_speech_resumes_while_a_stale_preview_is_running(self):
        first = Future()
        first.set_running_or_notify_cancel()
        self.sp.worker.submit.side_effect = lambda fn, a: first if self.read.call_count == 14 else immediate(fn, a)
        self.sp.preview_vad = Detector({14: (0, 3072), 36: (9216, 14336)}, {*range(4, 14), *range(19, 36)})
        self.sp.vad = Detector({46: (0, 14336)}, range(4, 46))
        self.sp.transcribe.return_value = "Do not open terminal."
        self.sp.turn_complete.return_value = True
        job = self.sp.segment(self.source, Mock())
        first.set_result(("Open terminal.", False))
        self.assertEqual(job.result()[0], "Do not open terminal.")
        self.assertEqual(len(self.sp.transcribe.call_args.args[0]), 14336 + 2560)
        self.assertEqual(self.read.call_count, 46)

    def test_prefix_waits_for_continuation_without_losing_first_words(self):
        self.sp.turn_complete.return_value = True
        self.sp.transcribe.side_effect = ["Open.", "Open the browser."]
        # The second word starts within the extension but Silero's 180 ms
        # onset means detection only comes after all 450 ms have elapsed.
        self.sp.preview_vad = Detector({14: (0, 3072), 54: (18432, 24064)}, {*range(4, 14), *range(42, 54)})
        self.sp.vad = Detector({24: (0, 3072), 64: (18432, 24064)}, {*range(4, 24), *range(42, 64)})
        ready = Mock(side_effect=lambda: self.read.call_count >= 24)
        job = self.sp.segment(self.source, Mock(), ready)
        self.assertEqual(job.result()[0], "Open the browser.")
        self.assertEqual(len(self.sp.transcribe.call_args.args[0]), 24064 + 2560)
        self.assertEqual(ready.call_count, 64)

    def test_incomplete_question_gets_one_bounded_extension(self):
        self.sp.transcribe.return_value = "How do I"
        job = self.sp.segment(self.source, Mock())
        self.assertEqual(self.read.call_count, 44)
        self.sp.turn_complete.assert_called_once_with(self.sp.transcribe.call_args.args[0])
        self.assertEqual(job.result()[0], "How do I")

    def test_language_prefixes_survive_a_misclassified_pause(self):
        for lang, text in (("en", "Go to workspace."), ("ru", "Открой."),
                           ("ru", "Открой браузер и"), ("en", "Search for documentation on"),
                           ("de", "Wechsle zum"), ("es", "Abre la")):
            with self.subTest(lang=lang):
                self.assertTrue(incomplete(text, lang, lambda _: True))
                self.assertTrue(incomplete(text, lang))

    def test_optional_detector_failure_keeps_complete_transcript(self):
        self.sp.transcribe.return_value = "What is a monitor?"
        self.sp.turn_complete.side_effect = Exception("native inference unavailable")
        job = self.sp.segment(self.source, Mock())
        self.assertEqual(job.result()[0], "What is a monitor?")
        self.assertEqual(self.read.call_count, 24)
