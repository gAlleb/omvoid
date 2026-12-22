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

    def test_stop_cancels_all_pending_jobs_even_after_a_similar_reply(self):
        self.cfg.update(language="ru")
        jobs = [Mock(), Mock()]
        for job in jobs:
            job.ready.return_value = False
        self.answer.side_effect = jobs
        with patch("interrupt.recent_echo", side_effect=lambda text: text == "Стоп."):
            self.converse("Почему небо синее?", "Что такое звук?", "Стоп.", "Открой браузер")
        self.action.assert_not_called()
        for job in jobs:
            job.close.assert_called_once()

    def test_delayed_echo_does_not_report_an_error_or_start_a_new_request(self):
        with patch("interrupt.recent_echo", side_effect=lambda text: text == "Open terminal"):
            self.converse("Why is the sky blue?", "Open terminal", "Stop")
        self.answer.assert_called_once()
        self.action.assert_not_called()
        self.assertFalse(any(c.args[0] == "error" for c in self.ui.show.call_args_list))

    def test_spoken_stop_during_streaming_takes_priority_over_echo(self):
        self.cfg.update(language="ru", interrupt=True, speak=True)
        job = Mock()
        job.result.return_value = {"part": "Сто вольт."}
        self.answer.side_effect = [job]
        spoken = Mock(**{"result.return_value": ("Стоп!", False)})
        with patch("interrupt.speak", return_value=spoken) as play:
            self.converse("Что такое напряжение?", "Открой браузер")
        play.assert_called_once()
        job.close.assert_called_once()
        self.action.assert_not_called()

    def test_workspace_plan_is_private_until_approved_and_separate_from_chat(self):
        self.cfg.update(language="ru", router=True, voice_confirm=True)
        text = ("Подготовь мне рабочее пространство для разработки. Открой редактор, терминал, "
                "документацию по Python и расположи всё удобно.")
        before, plan, after = Mock(), Mock(), Mock()
        before.result.return_value = "Первый ответ."
        plan.result.return_value = '["launch.editor","launch.terminal","search.1"]'
        after.result.return_value = "Второй ответ."
        self.answer.side_effect = [before, plan, after]
        with patch("desktop.applications", return_value={}), patch("windows.clients", return_value=[]), \
                patch("review.review", side_effect=[False, True, True]) as review, patch("planner._launch") as browser:
            self.converse("Почему небо синее?", text, text, "Почему трава зелёная?")
        self.assertEqual(self.answer.call_count, 3)
        request = self.answer.call_args_list[1]
        self.assertEqual(request.args[0]["brain"], "codex")
        self.assertFalse(request.args[0]["speak"])
        self.assertEqual(request.args[2:], ([], None))
        self.assertEqual(request.kwargs["task"], session.planner._INSTRUCTIONS)
        self.assertEqual(json.loads(request.args[1])["request"], text)
        self.assertEqual([c.kwargs["speech"] for c in review.call_args_list], [None, None, self.speech])
        self.assertIn("документацию по Python", review.call_args.args[3])
        self.assertEqual([c.args[0]["value"] for c in self.action.call_args_list], ["editor", "terminal"])
        browser.assert_called_once_with(dict(action="web", value="google", query="документацию по Python"), None)
        self.assertNotIn(text, str(after.history))
        self.assertIn("Первый ответ.", str(after.history))
        self.assertNotIn("launch.editor", str(self.ui.show.call_args_list))
        self.assertEqual(self.ui.pending, 0)

    def test_stop_while_planning_discards_the_proposal(self):
        job = Mock()
        job.ready.return_value = False
        self.answer.side_effect = [job]
        with patch("desktop.applications", return_value={}), patch("windows.clients", return_value=[]), \
                patch("review.review", return_value=True) as review:
            self.converse("Set up my development workspace", "Stop listening", "Open terminal")
        job.close.assert_called_once()
        job.result.assert_not_called()
        review.assert_called_once()
        self.action.assert_not_called()

    def test_invalid_or_declined_model_plan_never_executes_or_speaks_json(self):
        self.cfg.update(speak=True)
        invalid, declined = Mock(), Mock()
        invalid.result.return_value = '["launch.editor"]'
        declined.result.return_value = '["launch.editor","launch.terminal"]'
        self.answer.side_effect = [invalid, declined]
        text = "Set up my workspace. Open the editor and terminal."
        with patch("desktop.applications", return_value={}), patch("windows.clients", return_value=[]), \
                patch("review.review", side_effect=[True, True, False]) as review, patch("interrupt.speak") as say:
            self.converse(text, text)
        self.assertEqual(review.call_count, 3)
        self.action.assert_not_called()
        say.assert_not_called()
        self.assertEqual(self.ui.pending, 0)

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
        for phrase in ("Type my email", "Start dictation", "Paste", "Select all"):
            self.assertEqual(session.route(phrase, self.cfg, classify=True), {"route": "unknown"})

    def test_typing_stays_local_and_checks_the_original_window(self):
        self.cfg.update(router=True, language="ru")
        window = dict(id=1, pid=11, appid="notes", foreign_toplevel_id="test")
        target = (session.windows.identity(window),)

        def speak():
            self.speech.on_speech()
            return Mock(**{"result.return_value": ("Напечатай вот это вот", False)})

        with patch("windows.focused", return_value=window), patch("computer.edit") as edit, \
                patch("computer.target", side_effect=[target, ("other window",)]), \
                patch("routing.decide", side_effect=AssertionError("text reached model")):
            self.converse(speak, speak)
        edit.assert_called_once()
        self.assertEqual(edit.call_args.args[1]["text"], "вот это вот")
        self.assertEqual(edit.call_args.args[2], target)
        self.answer.assert_not_called()
        self.action.assert_not_called()

    def test_failed_dictation_does_not_turn_the_next_phrase_into_a_question(self):
        with patch("computer.target", side_effect=RuntimeError("No field")):
            self.converse("Start dictation", "What is my private address?")
        self.speech.listen.assert_called_once()
        self.assertEqual(self.ui.show.call_args.args, ("error", "stopped", "No field"))
        self.answer.assert_not_called()

    def test_completed_dictation_resumes_after_paste_error(self):
        window = dict(id=1, pid=11, appid="Alacritty", foreign_toplevel_id="test")

        def start():
            self.speech.on_speech()
            return Mock(**{"result.return_value": ("Type", False)})

        self.speech.phrases.return_value = (s for s in ["Hello"])
        with patch("windows.focused", return_value=window), \
                patch("computer.target", return_value=(session.windows.identity(window),)), \
                patch("computer.run", side_effect=RuntimeError("No socket")):
            self.converse(start, "Open terminal")
        self.action.assert_called_once_with(dict(route="command", action="launch", value="terminal"))
        self.answer.assert_not_called()

    def test_terminal_confirmation_stays_on_the_hud_and_out_of_chat(self):
        self.cfg.update(language="ru", voice_confirm=False)
        window = dict(id=1, pid=11, appid="Alacritty", foreign_toplevel_id="test")
        dest = session.computer._Paste(session.windows.identity(window), (), ())

        def start():
            self.speech.on_speech()
            return Mock(**{"result.return_value": ("Напечатай доброе утро", False)})

        def decline(level, *, on_ready):
            on_ready()
            return False

        self.speech.confirm.side_effect = decline
        with patch("windows.focused", return_value=window), patch("computer.target", return_value=dest), \
                patch("computer._api", return_value=(Mock(), ConnectionError)), patch("review.review") as review:
            self.converse(start)
        self.ui.show.assert_any_call("confirming", "terminal_paste", "доброе утро", source="«Да, подтверждаю»")
        self.speech.confirm.assert_called_once()
        self.answer.assert_not_called()
        review.assert_not_called()

    def test_dictation_stops_before_writing_and_never_dispatches_its_contents(self):
        self.cfg["router"] = True
        window = dict(id=1, pid=11, appid="notes", foreign_toplevel_id="test")
        target = (session.windows.identity(window),)
        closed = []

        def start():
            self.speech.on_speech()
            return Mock(**{"result.return_value": ("Start dictation", False)})

        def phrases(level, ready):
            try:
                for phrase in ("Hello dear friend", "Delete the last word", "world!", "New line",
                               "Open terminal", "New paragraph", "What is Linux?", "Finish dictation"):
                    ready()
                    yield phrase
                self.fail("Continued past the end of dictation")
            finally:
                closed.append(True)

        self.speech.phrases.side_effect = phrases
        with patch("windows.focused", return_value=window), patch("computer.target", return_value=target), \
                patch("computer.run", side_effect=lambda *args, **kw: self.assertTrue(closed) or "Done") as write, \
                patch("routing.decide", side_effect=AssertionError("text reached model")):
            self.converse(start)
        write.assert_called_once()
        self.assertEqual(write.call_args.args, (self.cfg, "type", "Hello dear world!\nOpen terminal\n\nWhat is Linux?", target))
        self.action.assert_not_called()
        self.answer.assert_not_called()

    def test_dictation_cancel_stop_pause_and_overflow(self):
        for lang, finish, cancel in (("ru", "Закончи диктовку", "Отмени диктовку"),
                                     ("en", "Finished dictation.", "Cancel dictation"),
                                     ("de", "Diktat beenden", "Diktat abbrechen"),
                                     ("es", "Termina el dictado", "Cancela el dictado")):
            self.cfg["language"] = lang
            def collect(*parts, continuous=True):
                self.speech.phrases.return_value = (part for part in parts)
                return session.collect_text(self.cfg, self.speech, self.ui, Mock(), continuous)
            self.assertEqual(collect("A", "", "B", finish, "C"), "A B")
            self.assertEqual(collect("A", cancel), "")
            self.assertEqual(collect("A", "B", continuous=False), "A")
            self.assertIsNone(collect("A", session.actions.vocabulary(lang)["stop"][0]))
            with self.assertRaises(RuntimeError):
                collect("a" * 4097)

    def test_live_research_needs_approval_and_isolated_context(self):
        lookup = "Find the Mango docs and explain how blur works"
        with patch("review.review", side_effect=[False, True, True]) as review:
            self.converse("What is Linux?", lookup, lookup, lookup, "Why is the sky blue?")
        self.assertEqual(review.call_count, 3)
        self.assertEqual(len(self.requests), 4)
        for _, cfg, text, hist, image in self.requests[1:3]:
            self.assertTrue(cfg["_research"])
            self.assertEqual((text, hist, image), (lookup, [], None))
        self.assertNotIn("_research", self.requests[-1][1])
        self.assertEqual(len(self.requests[-1][3]), 2)
        for lang, phrase in (("ru", "Найди официальную документацию Mango, посмотри, как там настраивается размытие, и расскажи мне"),
                             ("en", lookup), ("de", "Finde die Dokumentation und erkläre sie"),
                             ("es", "Busca la documentación y explícame cómo funciona")):
            cfg = dict(self.cfg, language=lang, router=True)
            self.assertEqual(session.route(phrase, cfg, classify=True)["topic"], "research")
            self.assertEqual(session.route(phrase, dict(cfg, mode="local"))["route"], "info")
            self.assertEqual(session.route(phrase, dict(cfg, remote_stt=True))["route"], "transcript")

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

    def test_questions_keep_the_selected_model_and_history_across_a_command(self):
        self.cfg["router"] = True
        with patch("routing.decide", side_effect=AssertionError("unexpected classifier")):
            self.converse("What is red?", "Open terminal", "Explain this code", "Why is it red?")
        self.assertEqual([len(r[3]) for r in self.requests], [0, 2, 4])
        self.assertTrue(all(r[1]["brain"] == "codex" for r in self.requests))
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

    def test_voice_approval_for_plans_and_searches_excludes_lookups_and_research(self):
        self.cfg["voice_confirm"] = True
        with patch("review.review", return_value=False) as review, patch("planner._workspace", return_value=("DP-1", 2)):
            self.converse("Go to workspace three, open the browser and lower the volume", "Search Google for Mango",
                          "Search Wikipedia for Mango", "Read the news about Mango", "Find Mango and explain it")
            self.assertEqual([c.kwargs.get("speech") for c in review.call_args_list], [self.speech] * 2 + [None] * 3)
            self.cfg["language"] = "ru"
            self.converse("Открой браузер на восьмом рабочем столе и найди документацию по Манго")
            self.assertIs(review.call_args.kwargs["speech"], self.speech)
            self.assertIn("документацию по Манго", review.call_args.args[3])
        self.answer.assert_not_called()
        self.action.assert_not_called()
