"""Conversation boundaries with capture, clipboard and providers replaced."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main
import models
import session
import settings


class Conversations(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(settings, "CONFIG", self.home / "voice.json"))
        self.cfg = settings.resolve(dict(language="en", mode="hybrid", brain="codex", speak=False))
        self.enterContext(patch("session.locked", return_value=False))
        self.enterContext(patch("session.time.sleep"))
        self.enterContext(patch("subprocess.Popen", side_effect=AssertionError("unexpected process")))
        self.enterContext(patch("socket.socket", side_effect=AssertionError("unexpected network")))
        self.speech = self.enterContext(patch("session.Speech")).return_value
        self.action = self.enterContext(patch("actions.execute"))
        self.answer = self.enterContext(patch("session.Answer"))
        self.ui = Mock()
        self.requests = []

        def answer(cfg, text, history, picture, *, task=None):
            job = Mock()
            job.ready.return_value = True
            job.result.return_value = "Reply " + str(len(self.requests))
            self.requests.append((job, cfg, text, list(history), picture))
            return job

        self.answer.side_effect = answer

    def converse(self, *phrases):
        def audio():
            for phrase in phrases:
                if callable(phrase):
                    yield phrase()
                else:
                    yield Mock(**{"result.return_value": (phrase, False)})
            yield None
        self.speech.listen.side_effect = audio()
        session.conversation(self.cfg, self.ui, False, None)

    def test_two_jobs_complete_out_of_order_with_local_command_in_between(self):
        jobs = [Mock(), Mock()]
        for j in jobs:
            j.ready.return_value = False
        self.answer.side_effect = jobs
        def finish(index):
            jobs[index].result.return_value = f"reply {index}"
            jobs[index].ready.return_value = True
        self.converse("Why is grass green?", "Why is the sky blue?", "Open terminal",
                      lambda: finish(1), lambda: finish(0))
        self.action.assert_called_once()
        self.assertEqual([c.args[2] for c in self.ui.show.call_args_list if c.args[0] == "speaking"][-2:],
                         ["reply 1", "reply 0"])
        for job in jobs:
            job.close.assert_called_once()
        self.assertEqual(self.ui.pending, 0)

    def test_queue_is_bounded_and_can_be_cancelled(self):
        jobs = [Mock() for _ in range(3)]
        for j in jobs:
            j.ready.return_value = False
        self.answer.side_effect = jobs
        self.converse(*(["Why is grass green?"] * 4), "Cancel all answers", "Open browser")
        self.assertEqual(self.answer.call_count, 3)
        for job in jobs:
            job.close.assert_called_once()
        self.action.assert_called_once()

    def test_interruption_does_not_cancel_a_second_job(self):
        self.cfg.update(interrupt=True, speak=True)
        a, b = Mock(), Mock()
        a.ready.side_effect = lambda: self.answer.call_count == 2
        a.result.return_value = {"part": "First sentence."}
        b.result.return_value = "Independent reply."
        self.answer.side_effect = [a, b]
        spoken = Mock(**{"result.return_value": ("Cancel answer", False)})
        with patch("interrupt.speak", side_effect=[spoken, None]) as play:
            self.converse("Why is the sky blue?", "Why is grass green?")
        self.assertEqual(play.call_args.args[1], "Independent reply.")
        a.close.assert_called_once()
        b.close.assert_called_once()

    def test_chat_only_rejects_spoken_edits(self):
        self.cfg["mode"] = "cloud"
        self.assertEqual(session.route("Edit the project, update the title", self.cfg), {"route": "unknown"})

    def test_disable_server_first_even_when_local_assets_are_missing(self):
        settings.load(dict(speech_server="https://voice.example", remote_stt=True))
        with patch("main.setup") as setup, patch("session.stop") as stop, patch("models.installed", return_value=True):
            main.menu_save({"remote_stt": False})
        setup.assert_not_called()
        stop.assert_called_once()
        self.assertFalse(settings.load()["remote_stt"])

    def test_transcribe_files_stays_local_even_with_remote_microphone(self):
        settings.load(dict(speech_server="https://voice.example", remote_stt=True))
        with patch("main.Speech") as engine, patch("main.read_wav"), patch("builtins.print"):
            main.main("transcribe", "sample.wav")
        self.assertFalse(engine.call_args.args[0]["remote_stt"])
        self.assertTrue(settings.load()["remote_stt"])

    def test_cancelled_one_shot_does_not_reopen_microphone(self):
        self.speech.listen.side_effect = [Mock(**{"result.return_value": ("Look at my screen", False)})]
        with patch("main.screen_region", return_value=None):
            session.conversation(self.cfg, self.ui, True, None)
        self.speech.listen.assert_called_once()
        self.answer.assert_not_called()

    def test_reviewed_files_do_not_follow_unrelated_questions_or_a_reset(self):
        with patch("review.choose_folder", return_value=self.home) as folder, \
                patch("project.inventory", return_value=["a.txt"]), patch("project.read", return_value="source"), \
                patch("review.review", return_value=True):
            self.converse("Look at my project, what is this?", "About the project, why?",
                          "What is Helsinki?", "Review the project again", "Forget context",
                          "About the project, why?")
        folder.assert_called_once()
        self.assertEqual(len(self.requests), 4)
        self.assertEqual(json.loads(self.requests[1][2])["files"], {"a.txt": "source"})
        self.assertIn("selected files", self.answer.call_args_list[0].kwargs["task"])
        self.assertEqual(len(self.requests[1][3]), 2)
        self.assertEqual(self.requests[2][2:4], ("What is Helsinki?", []))
        self.assertEqual(self.requests[3][3], [])

    def test_region_is_never_silently_recaptured_or_passed_to_chat(self):
        with patch("main.screen_region", side_effect=[b"image", None]) as region:
            self.converse("Look at my screen", "About that screenshot, what is it?",
                          "Why is the sky blue?", "Look at my screen", "Forget context",
                          "About that screenshot again")
        self.assertEqual(region.call_count, 2)
        self.assertEqual([r[4] for r in self.requests], [b"image", b"image", None])
        self.assertEqual(self.requests[-1][3], [])

    def test_optional_router_keeps_provider_history_separate(self):
        self.cfg["router"] = True
        with patch("routing.decide", side_effect=[{"route": "answer", "provider": p}
                                                 for p in ("builtin", "codex", "builtin")]) as classify:
            self.converse("What is red?", "Open terminal", "Explain this code", "Why is it red?")
        self.assertEqual(classify.call_count, 3)
        self.assertEqual([len(r[3]) for r in self.requests], [0, 0, 2])
        self.assertEqual(self.requests[0][1]["mode"], "local")
        self.action.assert_called_once()

    def test_remote_recognition_cannot_drive_apps_or_send_transcripts_to_external_ai(self):
        self.cfg.update(remote_stt=True, speech_server="https://voice.example", router=True)
        self.converse("Open terminal", "Look at my screen", "What is red?", "Edit the project", "Stop")
        self.answer.assert_not_called()
        self.action.assert_not_called()
        with self.assertRaises(RuntimeError):
            session.conversation(self.cfg, self.ui, True, None, task="type")
        self.assertNotIn(models.profile(self.cfg), models.assets(self.cfg))
        self.cfg.update(brain="builtin", _follow_speech=True)
        self.speech.last_language = "es"
        self.converse("¿Qué es Linux?")
        self.assertEqual(self.requests[-1][1]["reply_language"], "es")

    def test_temporary_voice_keeps_preferences_and_does_not_start_a_service(self):
        settings.load({"language": "en", "voice": "en-ryan"})
        before = settings.CONFIG.read_bytes()
        with patch("main.start") as start:
            main.main("toggle", "--voice", "ru-irina")
        options = start.call_args.args[0]
        self.assertEqual((options["language"], options["reply_language"], options["voice"]), ("en", "ru", "ru-irina"))
        self.assertEqual(settings.CONFIG.read_bytes(), before)

    def test_only_an_allowlisted_plan_can_open_the_confirmation_microphone(self):
        self.cfg["voice_confirm"] = True
        with patch("review.review", return_value=False) as review:
            self.converse("Go to workspace three, open the browser and lower the volume")
        self.assertIs(review.call_args.kwargs["speech"], self.speech)
        self.action.assert_not_called()
