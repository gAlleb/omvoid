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

    def test_app_agent_reobserves_between_steps_and_only_speaks_the_result(self):
        self.cfg.update(speak=True, interrupt=False)
        self.speech.say.return_value = None
        job = Mock()
        job.result.side_effect = ['{"press":1}', '{"done":"It is on."}']
        self.answer.side_effect = [job]
        frame = dict(window=[4, 12, "demo", "token"], title="Form", text="Off",
                     controls=[dict(id=1, name="Switch", kind="button")], _revision="id")
        focus = dict(id=4, pid=12, appid="demo", foreign_toplevel_id="token")

        def capture():
            self.speech.on_speech()
            return Mock(**{"result.return_value": ("Agent, in this window turn it on", False)})

        with patch("windows.focused", return_value=focus), patch("review.review", return_value=True), \
                patch("gui.perform") as perform, patch("gui.snapshot", side_effect=[frame, frame, dict(frame, text="On"), dict(frame, text="On")]):
            self.converse(capture, "Stop")
        perform.assert_called_once()
        self.assertIn("Off", self.answer.call_args.args[1])
        self.assertFalse(job.start.call_args.args[0]["speak"])
        request = json.loads(job.start.call_args.args[1])
        self.assertEqual(request["current"]["text"], "On")
        self.assertEqual(request["history"], [{"press": 1, "before": "Off"}])
        self.assertEqual(job.start.call_args.args[2], [])
        self.speech.say.assert_called_once_with("It is on.")
        self.assertEqual(job.close.call_count, 2)

    def test_exact_button_and_result_stay_local_for_the_whole_conversation(self):
        self.cfg.update(speak=True, interrupt=False)
        self.speech.say.return_value = None
        focus = dict(id=4, pid=12, appid="demo", foreign_toplevel_id="token")
        frame = dict(window=[4, 12, "demo", "token"], title="Form", text="0",
                     controls=[dict(id=1, name="Add one", kind="button")], _revision="id")

        def capture():
            self.speech.on_speech()
            return Mock(**{"result.return_value": ("Agent, in this window press Add one then read the result", False)})

        with patch("windows.focused", return_value=focus), patch("review.review", return_value=True) as review, \
                patch("gui.perform") as perform, patch("gui.snapshot", side_effect=[frame, frame, dict(frame, text="1")]):
            self.converse(capture, "Stop")
        self.assertEqual(review.call_args.kwargs["kind"], "press")
        self.answer.assert_not_called()
        perform.assert_called_once()
        self.speech.say.assert_called_once_with("1")
        self.speech.say.reset_mock()
        self.cfg.update(mode="local", brain="off", tts_adapter="external")
        with patch("windows.focused", return_value=focus), patch("review.review", return_value=True), \
                patch("gui.perform") as perform, patch("gui.snapshot", side_effect=[frame, dict(frame, text="Private result")]):
            self.converse(capture, "Stop")
        perform.assert_called_once()
        self.speech.say.assert_not_called()
        self.answer.assert_not_called()

    def test_follow_up_rereads_the_same_agent_tab_and_unrelated_command_ends_it(self):
        self.cfg.update(language="ru", confirmations=False)
        desk = session.workspace.Desktop()
        url = "https://example.org/doc"
        desk.browser = Mock(active=True, paused=False, url=url, session="private-id", tabs={})
        desk.browser.snapshot.side_effect = [dict(title="Doc", text=text, url=url, links=[])
                                             for text in ("Linux 1", "Linux 1", "Windows 2", "Windows 2")]
        first, second = Mock(), Mock()
        first.result.return_value = '{"done":"Ответ для Linux"}'
        second.result.return_value = '{"done":"Ответ для Windows"}'
        self.answer.side_effect = [first, second]
        with patch("workspace.Desktop", return_value=desk):
            self.converse("Агент, в браузере найди в документации пример для Linux", "А для Windows?",
                          "Открой терминал", "А для Mac?", "Стоп")
        self.assertEqual(self.answer.call_count, 2)
        prompt = self.answer.call_args.args[1]
        self.assertNotIn("private-id", prompt)
        self.assertEqual(json.loads(prompt)["history"][0]["previous_answer"], "Ответ для Linux")
        self.assertEqual(json.loads(prompt)["current"]["text"], "Windows 2")
        self.action.assert_called_once()

    def test_amend_pause_and_resume_retains_the_original_question(self):
        self.cfg.update(language="ru", confirmations=False)
        desk = session.workspace.Desktop()
        doc = dict(title="Docs", text="before", url="https://docs.example.org/", links=[])
        desk.browser = Mock(active=True, paused=False, url=doc["url"], session="tab", tabs={})
        desk.browser.snapshot.side_effect = lambda **_: dict(doc)
        first, changed, resumed, windows, mac = [Mock() for _ in range(5)]
        first.ready.return_value = changed.ready.return_value = False
        for job, answer in zip((resumed, windows, mac), ("Linux A", "Windows B", "Mac C")):
            job.result.return_value = json.dumps(dict(done=answer))
        self.answer.side_effect = [first, changed, resumed, windows, mac]

        def resume():
            doc["text"] = "after"
            return Mock(**{"result.return_value": ("Продолжай", False)})

        with patch("workspace.Desktop", return_value=desk):
            self.converse("Агент, в браузере найди в документации версию Snowmark для Linux",
                          "Только официальный сайт", "Подожди", "Статус задачи", resume,
                          "А для Windows?", "Сделай так же для macOS", "Стоп")
        for job in (first, changed):
            job.close.assert_called_once()
            job.result.assert_not_called()
        self.assertIn(session.tasks.label(self.cfg, "paused"), str(self.ui.show.call_args_list))
        self.assertEqual(self.answer.call_count, 5)
        packets = [json.loads(c.args[1]) for c in self.answer.call_args_list]
        self.assertIn("Только официальный сайт", packets[2]["goal"])
        self.assertEqual(packets[2]["current"]["text"], "after")
        self.assertIn("Snowmark", packets[4]["history"][0]["previous_question"])
        self.assertEqual(packets[4]["history"][-1]["previous_answer"], "Windows B")
        self.action.assert_not_called()

    def test_previous_link_interrupts_a_pending_reply_and_undo_checks_history(self):
        self.cfg.update(language="ru", confirmations=False)
        desk = session.workspace.Desktop()
        root, a, b = [f"https://docs.example.org/{name}" for name in ("index", "a", "b")]
        app = desk.browser = Mock(active=True, paused=False, url=root, session="tab", tabs={})

        def page(url=None, **_):
            app.url = url or app.url
            links = [dict(title=name, url=name) for name in (a, b)] if app.url == root else []
            return dict(title="Page", text="Body", url=app.url, links=links)

        app.snapshot.side_effect = app.open.side_effect = page
        app.history.return_value = dict(id=1, url=b)
        app.revisit.side_effect = lambda entry: page(entry["url"])
        job = Mock()
        job.ready.side_effect = lambda: app.url == root
        job.result.return_value = '{"link":2}'
        self.answer.side_effect = [job]
        with patch("workspace.Desktop", return_value=desk), patch.object(desk, "ensure"):
            self.converse("Агент, в браузере найди в документации пример для Linux",
                          "Нет, открой предыдущую", "Верни как было", "Стоп")
        self.assertEqual([c.args[0] for c in app.open.call_args_list], [b, a])
        app.revisit.assert_called_once_with(dict(id=1, url=b))
        job.result.assert_called_once()
        self.answer.assert_called_once()

    def test_cancel_or_forget_while_paused_discards_pending_step(self):
        self.cfg.update(confirmations=False)
        for stop in ("Cancel agent task", "Forget context", "Cancel tasks"):
            first = Mock()
            first.ready.return_value = False
            self.answer.reset_mock()
            self.answer.side_effect = [first]
            with patch("automation.Task.advance") as advance:
                self.converse("Agent, in the browser inspect the page", "Hold on", stop, "Continue", "Stop")
            first.close.assert_called_once()
            advance.assert_not_called()
            self.answer.assert_called_once()

    def test_lost_target_on_resume_does_not_block_a_new_task(self):
        self.cfg.update(confirmations=False)
        desk = session.workspace.Desktop()
        app = desk.browser = Mock(active=True, paused=False, url="https://docs.example.org/", session="old", tabs={})
        app.snapshot.return_value = dict(title="Page", text="Body", url=app.url, links=[])
        first, fresh = Mock(), Mock()
        first.ready.return_value = False
        fresh.result.return_value = '{"done":"Fresh answer"}'
        self.answer.side_effect = [first, fresh]

        def resume():
            app.session = "new"
            return Mock(**{"result.return_value": ("Continue", False)})

        with patch("workspace.Desktop", return_value=desk):
            self.converse("Agent, in the browser inspect the page", "Hold on", resume,
                          "Agent, in the browser read the title", "Stop")
        first.result.assert_not_called()
        fresh.result.assert_called_once()
        self.assertNotIn("inspect the page", self.answer.call_args.args[1])

    def test_codex_worker_reused_only_for_gui_and_discarded_on_forget(self):
        self.cfg.update(confirmations=False)
        self.assertFalse(session._codex_gui(dict(self.cfg, _automation=True, mode="local")))
        self.assertFalse(session._codex_gui(dict(self.cfg, _automation=True, remote_stt=True)))
        self.assertFalse(session._codex_gui(dict(self.cfg, _agent={})))
        self.assertTrue(session._codex_gui(dict(self.cfg, _automation=True)))
        desk = session.workspace.Desktop()
        desk.browser = Mock(active=True, paused=False, url="https://docs.example.org/", session="tab", tabs={})
        desk.browser.snapshot.return_value = dict(title="A", text="B", url=desk.browser.url, links=[])
        job = Mock(reusable=True)
        job.result.side_effect = ['{"done":"A"}', '{"done":"B"}']
        self.answer.side_effect = [job]
        with patch("workspace.Desktop", return_value=desk):
            self.converse("Agent, in the browser inspect the page", "What about Windows?", "Forget context", "Stop")
        self.answer.assert_called_once()
        job.start.assert_called_once()
        job.close.assert_called_once()
        self.assertEqual(job.start.call_args.args[2], [])
        self.assertIsNone(job.automation)

    def test_no_confirmations_does_not_retarget_an_action_during_recognition(self):
        self.cfg["confirmations"] = False
        focus = dict(id=1, pid=2, appid="gtk", foreign_toplevel_id="one")
        def capture():
            self.speech.on_speech()
            return Mock(**{"result.return_value": ("In this window click Save", False)})
        with patch("windows.focused", return_value=focus), patch("computer.run") as run, \
                patch("computer.target", return_value=(session.windows.identity(dict(focus, id=9)),)):
            self.converse(capture, "Stop")
        run.assert_not_called()
        self.assertIn(settings.tr(self.cfg, "focus_changed"), str(self.ui.show.call_args_list))

    def test_project_consent_off_never_grants_cli_write_access(self):
        with patch("brains.available", return_value=["codex"]), patch("review._gtk", side_effect=AssertionError):
            for setting, access in (("read", "read"), ("edit", "ask")):
                cfg = dict(self.cfg, confirmations=False, project_access=setting)
                self.assertEqual(session.tasks.open_agent(cfg, root=self.home)["access"], access)
            with patch("session.locked", return_value=True):
                self.assertIsNone(session.tasks.open_agent(cfg, root=self.home))

    def test_independent_project_access_and_edit_prompts(self):
        cfg = dict(self.cfg, confirm_project=False, project_access="read", confirm_edits=False)
        with patch("brains.available", return_value=["codex"]), patch("review._gtk", side_effect=AssertionError):
            self.assertEqual(session.tasks.open_agent(cfg, root=self.home)["access"], "read")
        with patch("brains.available", return_value=["codex"]), patch("review.review", return_value="ask") as ask:
            cfg.update(confirm_project=True)
            self.assertEqual(session.tasks.open_agent(cfg, root=self.home)["access"], "ask")
            self.assertEqual(ask.call_args.kwargs["choices"]["ask"], settings.tr(cfg, "agent_auto"))

    def test_no_prompts_for_a_plan_or_project_diff_and_no_writes_from_clarification(self):
        self.cfg.update(confirmations=False, voice_confirm=True, language="en")
        jobs = [Mock() for _ in range(2)]
        jobs[0].result.side_effect = [dict(approve="diff"), dict(answer="Name?", question=True, session_id="t")]
        jobs[1].result.return_value = dict(answer="OK", session_id="t")
        self.answer.side_effect = jobs
        project = dict(root=str(self.home), access="ask", session_id=None)
        with patch("tasks.open_agent", return_value=project), patch("review._gtk", side_effect=AssertionError):
            self.converse("Open a browser and lower the volume", "Agent, update the project", "Blue", "Stop")
        self.assertEqual(self.action.call_count, 2)
        jobs[0].approve.assert_called_once_with(True)
        self.assertEqual(self.answer.call_args.args[0]["_agent"]["access"], "read")
        self.speech.confirm.assert_not_called()

    def test_explicit_agent_launch_needs_neither_a_model_nor_a_dialog(self):
        self.cfg.update(confirmations=False, mode="local", brain="off")
        window = [8, 77, "org.gnome.Calculator", "new"]
        rows = [[], [dict(window=window, focused=True)], dict(title="Calculator", window=window)]
        phrase = "Agent, open the calculator on your desktop"
        self.assertEqual(session.route(phrase, self.cfg)["route"], "command")
        with patch("workspace.Desktop") as desk, patch("automation.Task.gui", side_effect=rows), \
                patch("review._gtk", side_effect=AssertionError):
            desk.return_value.status.return_value = settings.tr(self.cfg, "desk_open")
            self.converse(phrase, "Stop")
            desk.return_value.ensure.assert_called_once_with(show=True)
            desk.return_value.launch.assert_called_once_with(["gnome-calculator"])
        self.answer.assert_not_called()
        self.assertIn("Agent desktop open in a separate window · Calculator", str(self.ui.show.call_args_list))

    def test_one_shot_does_not_flash_and_destroy_an_agent_app(self):
        for phrase in ("Agent, open the calculator on your desktop", "On the agent desktop open the terminal",
                       "Show the agent desktop"):
            self.speech.listen.return_value.result.return_value = phrase, False
            with patch("workspace.Desktop") as desk:
                session.conversation(self.cfg, self.ui, True, None)
                desk.return_value.ensure.assert_not_called()
                desk.return_value.run.assert_not_called()
            self.assertIn("Super+Alt+V", self.ui.show.call_args.args[2])
        self.answer.assert_not_called()

    def test_browser_clarification_does_not_authorize_project_or_start_new_task(self):
        first, next_job = Mock(), Mock()
        first.result.return_value = '{"question":"Which language?"}'
        next_job.ready.return_value = False
        self.answer.side_effect = [first, next_job]
        with patch("review.review", return_value=True) as review, patch("tasks.open_agent") as project:
            self.converse("Agent, in the browser identify the right documentation", "Task status", "Python", "Task status",
                          "Cancel agent task", "Stop")
        project.assert_not_called()
        review.assert_called_once()
        self.assertIn("Python", self.answer.call_args.args[1])
        self.assertNotIn("_agent", self.answer.call_args.args[0])
        next_job.close.assert_called_once()
        self.assertFalse(self.ui.pending)

    def test_project_turns_resume_after_local_commands_and_end_on_leave(self):
        self.cfg.update(language="ru")
        work = dict(root=str(self.home), access="ask", session_id=None)
        first, second, chat = Mock(), Mock(), Mock()
        first.result.side_effect = [dict(progress="read"), dict(approve="- old\n+ new"),
                                    dict(answer="Отменено", session_id="thread", review=False)]
        second.result.return_value = dict(answer="Тест пройден", session_id="thread")
        chat.result.return_value = "Обычный ответ"
        self.answer.side_effect = [first, second, chat]
        with patch("tasks.open_agent", return_value=work) as choose, patch("review.review", return_value=False):
            self.converse("Агент, проверь изменения в проекте", "Открой терминал", "А теперь исправь это",
                          "Статус задачи", "Выйди из проекта", "Почему небо синее?")
        choose.assert_called_once()
        first.approve.assert_called_once_with(False)
        a, b, c = self.answer.call_args_list
        self.assertIsNone(a.args[0]["_agent"]["session_id"])
        self.assertEqual(b.args[0]["_agent"]["session_id"], "thread")
        self.assertIs(b.args[0]["_agent"]["review"], False)
        self.assertNotIn("_agent", c.args[0])
        self.assertEqual(c.args[2][0]["content"], "Почему небо синее?")
        self.action.assert_called_once()

    def test_agent_stays_interruptible_and_does_not_queue_another_writer(self):
        job = Mock()
        job.ready.return_value = False
        self.answer.side_effect = [job]
        with patch("tasks.open_agent", return_value=dict(root=str(self.home), access="read", session_id=None)):
            self.converse("Agent, inspect the project", "Task status", "Run tests", "Cancel agent task", "Stop")
        job.close.assert_called_once()
        self.answer.assert_called_once()
        self.assertFalse(self.ui.pending)

    def test_answering_agent_uses_one_turn_and_survives_transcription_latency(self):
        work = dict(root=str(self.home), access="workspace", session_id=None)
        jobs = [Mock() for _ in range(3)]
        for index, job in enumerate(jobs):
            job.result.return_value = dict(answer="Which branch?" if not index else "Done",
                                           session_id="thread", question=index == 0)
        self.answer.side_effect = jobs
        with patch("tasks.open_agent", return_value=work), patch("session.time.monotonic", return_value=100) as clock, \
                patch("windows.focused", side_effect=RuntimeError):
            def reply():
                clock.return_value = 129
                self.speech.on_speech()
                clock.return_value = 135
                return Mock(**{"result.return_value": ("release candidate", False)})
            self.converse("Agent, inspect the project", reply, "Agent, run tests")
        _, answer, command = [c.args[0]["_agent"] for c in self.answer.call_args_list]
        self.assertEqual(answer["session_id"], "thread")
        self.assertTrue(answer["clarification"])
        self.assertFalse(command["clarification"])
        cfg = dict(self.cfg, language="ru")
        self.assertTrue(session.route("В этом проекте", cfg, project=True, waiting=True)["clarification"])
        self.assertEqual(session.route("Отмени", cfg, project=True, waiting=True)["action"], "cancel_agent")

    def test_late_chat_response_replaces_agent_question_and_disarms_reply(self):
        chat, agent = Mock(), Mock()
        chat.ready.side_effect = lambda: agent.result.called
        chat.result.return_value = "Older answer"
        agent.result.return_value = dict(answer="Which branch?", session_id="thread", question=True)
        self.answer.side_effect = [chat, agent]
        self.cfg["router"] = False
        with patch("tasks.open_agent", return_value=dict(root=str(self.home), access="read", session_id=None)):
            self.converse("What is Linux?", "Agent, inspect the project", "release candidate")
        self.assertEqual(self.answer.call_count, 2)
        chat.result.assert_called_once()
        agent.result.assert_called_once()

    def test_diagnosis_is_quoted_without_sending_the_picture_twice(self):
        work = dict(root=str(self.home), access="workspace", session_id=None)
        first, second, third = Mock(), Mock(), Mock()
        first.result.return_value = "Missing library"
        second.result.return_value = "Explanation"
        third.result.return_value = dict(answer="Done", session_id="thread")
        self.answer.side_effect = [first, second, third]
        with patch("tasks.observe", return_value=("rules", "error", b"png")) as observe, \
                patch("tasks.open_agent", return_value=work) as choose:
            self.converse("What is this error?", "Why?", "Can you fix it?")
        observe.assert_called_once()
        a, b, c = self.answer.call_args_list
        self.assertEqual(a.args[3], b"png")
        self.assertIsNone(b.args[3])
        self.assertEqual(b.args[2][1]["content"], "Missing library")
        self.assertIn("Missing library", choose.call_args.args[1])
        self.assertIn("Missing library", c.args[1])
        self.assertEqual(c.args[0]["_agent"]["access"], "ask")
        self.assertEqual(c.args[2:], ([], None))

    def test_skipping_project_access_does_not_skip_diagnosis_review(self):
        self.cfg["confirm_project"] = False
        with patch("tasks.observe", return_value=("rules", "error", b"png")), \
                patch("tasks.open_agent") as choose, patch("review.review", return_value=False) as review:
            self.converse("What is this error?", "Can you fix it?")
        choose.assert_not_called()
        review.assert_called_once()
        self.assertEqual(review.call_args.kwargs["kind"], "diagnosis")
        self.assertEqual(len(self.requests), 1)

    def test_window_review_can_decline_and_must_return_to_the_same_window(self):
        original = dict(id=1, pid=2, appid="Alacritty", foreign_toplevel_id="one")
        window = session.windows.identity(original)
        with patch("windows.focused", return_value=original) as focused, \
                patch("subprocess.check_output", return_value=b"picture") as capture, \
                patch("review.review", side_effect=[False, True]) as review:
            self.assertIsNone(session.tasks.observe(self.cfg, window, "error"))
            self.assertEqual(capture.call_args.args[0], ["grim", "-T", "one", "-"])
            self.assertEqual(review.call_args.kwargs["image"], b"picture")
            focused.side_effect = [original, original, dict(original, foreign_toplevel_id="two")]
            with self.assertRaises(RuntimeError):
                session.tasks.observe(self.cfg, window, "error")

    def test_browser_reader_starts_a_fresh_request_and_shows_verified_links(self):
        job = Mock()
        job.result.side_effect = [dict(request="excerpt", task="read", sources=["https://example.org/"]), "Summary"]
        self.answer.side_effect = [job]
        with patch("workspace.Desktop") as desk, patch("review.review") as review:
            self.converse("Research Mango in the browser", "Show last answer")
        self.assertIs(self.answer.call_args.kwargs["reader"], desk.return_value.run.return_value)
        job.start.assert_called_once_with(self.cfg, "excerpt", [], None, task="read")
        self.assertEqual(review.call_args.args[3], "Summary\n[1] https://example.org/")

    def test_declined_browser_excerpts_never_reach_a_model(self):
        job = Mock()
        job.result.return_value = None
        self.answer.side_effect = [job]
        with patch("workspace.Desktop"):
            self.converse("Research Mango in the browser", "Open terminal")
        job.start.assert_not_called()
        self.action.assert_called_once()

    def test_agent_selection_respects_mode_project_and_local_priority(self):
        self.cfg.update(language="ru")
        for phrase in ("Посмотри проект", "А почему?", "Покажи разницу", "А теперь прогони их заново"):
            self.assertEqual(session.route(phrase, self.cfg, project=True)["topic"], "agent")
        for phrase, action in (("Закрой проект", "leave_project"), ("Теперь открой браузер", "launch"),
                               ("А теперь запусти терминал", "launch"), ("Отмени задачу у агента", "cancel_agent"),
                               ("Введи текст Агент проверь изменения", "edit_text")):
            self.assertEqual(session.route(phrase, self.cfg, project=True)["action"], action)
        self.assertEqual(session.route("Да", self.cfg, project=True)["route"], "unknown")
        with patch("review.choose_folder", return_value=self.home), patch("brains.available", return_value={"codex": 1}), \
                patch("review.review", return_value="read") as approval:
            self.converse("Агент", "Выйди из проекта")
            self.assertEqual(list(approval.call_args.kwargs["choices"]), ["read", "ask", "workspace"])
        self.assertEqual(session.route("Запусти тесты", dict(self.cfg, mode="local", brain="builtin"))["route"], "info")
        self.answer.assert_not_called()

    def test_declining_project_or_freefall_keeps_requests_local(self):
        with patch("tasks.open_agent", return_value=None), patch("review.review", return_value=False), \
                patch("menu.launch_freefall") as launch:
            self.converse("Run tests", "Open Freefall", "Open terminal")
        launch.assert_not_called()
        self.answer.assert_not_called()
        self.action.assert_called_once()

    def test_page_and_agent_desktop_never_receive_project_context(self):
        with patch("workspace.Desktop") as desktop, patch("page.context", return_value=("read", "page one")):
            desktop.return_value.browser = None
            desktop.return_value.run.return_value = ["read", "page two"]
            self.converse("Why is grass green?", "Explain this page", "On the agent desktop explain this page",
                          "Forget context", "Stop")
        self.assertEqual([r[2:] for r in self.requests[1:]], [("page one", [], None), ("page two", [], None)])
        self.assertEqual(desktop.return_value.close.call_count, 2)

    def test_enter_is_single_use_and_expires_on_a_different_utterance(self):
        window = (5, 15, "brave-browser", "id")
        def say(text):
            def phrase():
                self.speech.on_speech()
                return Mock(**{"result.return_value": (text, False)})
            return phrase
        with patch("windows.focused"), patch("windows.identity", return_value=window), \
                patch("computer.target", return_value=(window,)), patch("computer.edit", return_value=True), \
                patch("computer.after_type", return_value="paste"), patch("computer.press_enter") as enter:
            self.converse(say("Type test"), say("Press Enter"), say("Press Enter"),
                          say("Type test"), say("Open terminal"), say("Press Enter"))
        self.assertEqual([c.args[1] for c in enter.call_args_list], ["paste", None, None])
        self.answer.assert_not_called()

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

    def test_search_status_and_cancel_cover_both_reader_and_summary(self):
        self.cfg.update(language="ru", confirmations=False)
        for summarizing in (False, True):
            job = Mock()
            job.ready.side_effect = lambda: summarizing and not job.start.called
            job.result.return_value = dict(sources=["https://example.org"], request="q", task="read")
            self.answer.side_effect = [job]
            self.ui.reset_mock()
            with patch("workspace.Desktop.run", return_value=Mock()):
                self.converse("Поищи в браузере документацию по питону", "Статус задачи",
                              "Отмени задачу агента", "Статус задачи", "Стоп")
            labels = [c.args[2] for c in self.ui.show.call_args_list if c.args[0] == "speaking"]
            self.assertEqual(labels, [session.tasks.label(self.cfg, "sources" if summarizing else "webread"),
                                      settings.tr(self.cfg, "cancelled"), session.tasks.label(self.cfg, "idle")])
            self.assertEqual(job.close.call_count, 1 + summarizing)
            self.assertFalse(self.ui.pending)

    def test_last_task_and_agent_cancellation_have_distinct_targets(self):
        self.cfg.update(language="ru")
        job = Mock()
        job.ready.return_value = False
        self.answer.side_effect = [job]
        self.converse("Что такое Linux?", "Отмени задачу агента", "Статус задачи",
                      "Отмени последнюю задачу", "Статус задачи", "Стоп")
        labels = [c.args[2] for c in self.ui.show.call_args_list if c.args[0] == "speaking"]
        self.assertEqual(labels, [session.tasks.label(self.cfg, "idle"), settings.tr(self.cfg, "thinking"),
                                  settings.tr(self.cfg, "cancelled"), session.tasks.label(self.cfg, "idle")])
        job.close.assert_called_once()

    def test_return_only_to_original_editor_and_never_repeat_after_forget(self):
        self.cfg.update(language="ru", confirmations=False, brain="off")
        window = dict(id=5, pid=15, appid="org.gnome.TextEditor", foreign_toplevel_id="one")
        identity = session.windows.identity(window)
        def first():
            self.speech.on_speech()
            return Mock(**{"result.return_value": ("Умножь 127 на 34", False)})
        paste = "Вернись в редактор и вставь туда"
        with patch("windows.focused", return_value=window), patch("windows.dispatch") as focus, \
                patch("windows._mmsg", side_effect=[dict(window, pid=9), window]), patch("rewrite.insert", return_value=None) as insert:
            self.converse(first, "Прибавь к результату 500", paste, paste, "Начнём заново", paste, "Стоп")
        focus.assert_called_once_with("focusid", "client,5")
        insert.assert_called_once()
        self.assertEqual(insert.call_args.args[1:3], (identity, "4818"))
        self.answer.assert_not_called()

    def test_background_result_requires_wake_and_never_reopens_capture(self):
        self.cfg.update(speak=True, interrupt=False, confirmations=False)
        job = Mock()
        job.result.return_value = "background reply"
        job.ready.side_effect = lambda: self.ui.background is True
        self.answer.side_effect = [job]
        def progress(state, *args, **kwargs):
            if state == "background" and self.ui.pending == 0:
                self.assertEqual(self.speech.listen.call_count, 2)
                self.ui.wakeup.set()
        self.ui.show.side_effect = progress
        self.converse("What is Linux?", "Work in the background", "Show last answer", "Stop")
        answers = [c.args[2] for c in self.ui.show.call_args_list if c.args[0] == "speaking"]
        self.assertEqual(answers, ["background reply", "background reply"])
        self.speech.say.assert_not_called()
        job.close.assert_called_once()

    def test_late_reply_keeps_its_own_editor_across_a_second_request(self):
        first, second = Mock(), Mock()
        first.ready.return_value = False
        first.result.return_value, second.result.return_value = "first", "second"
        self.answer.side_effect = [first, second]
        editor = dict(id=5, pid=15, appid="org.gnome.TextEditor", foreign_toplevel_id="one")
        def capture():
            self.speech.on_speech()
            return Mock(**{"result.return_value": ("What is Linux?", False)})
        def finish():
            first.ready.return_value = True
        with patch("windows.focused", side_effect=[editor, dict(editor, id=6), editor]), \
                patch("windows.dispatch") as focus, patch("windows._mmsg", return_value=editor), \
                patch("rewrite.insert", return_value=None) as insert:
            self.converse(capture, capture, finish, "Go back to the editor and paste it there", "Stop")
        focus.assert_called_once_with("focusid", "client,5")
        self.assertEqual(insert.call_args.args[1:3], (session.windows.identity(editor), "first"))

    def test_manual_handoff_discards_inflight_action_and_rereads_before_resume(self):
        self.cfg.update(confirmations=False)
        first, second = Mock(), Mock()
        first.ready.return_value = False
        second.result.return_value = '{"done":"Checked again"}'
        self.answer.side_effect = [first, second]
        desk = session.workspace.Desktop()
        desk.proc = Mock()
        desk.proc.poll.return_value = None
        desk.browser = Mock(active=True, paused=False)
        desk.browser.snapshot.side_effect = [dict(title=name, text=name, url="https://example.org", links=[])
                                             for name in ("before", "after", "after")]
        desk.browser.tabs = {}
        desk.browser.handoff.return_value = None
        with patch("workspace.Desktop", return_value=desk), patch.object(desk, "client"), \
                patch.object(desk, "visible"), patch.object(desk, "close"):
            self.converse("Agent, in the browser inspect the page", "Give me control", "I'm done, continue", "Stop")
        self.assertEqual([c.args[0] for c in desk.browser.handoff.call_args_list], [True, False])
        first.result.assert_not_called()
        first.close.assert_called_once()
        self.assertIn("after", self.answer.call_args.args[1])
        self.assertNotIn("before", self.answer.call_args.args[1])
        self.assertIn("Checked again", str(self.ui.show.call_args_list))

    def test_manual_close_releases_handoff_before_the_next_browser_request(self):
        self.cfg.update(confirmations=False)
        desk = session.workspace.Desktop()
        desk.proc = Mock(pid=42)
        desk.proc.poll.return_value = None
        client = dict(id=8, pid=43, appid="wlroots", foreign_toplevel_id="one")
        desk.window = session.windows.identity(client)
        desk.browser = old = Mock(active=True, paused=False)
        desk.apps = []
        with patch("workspace.Desktop", return_value=desk), patch.object(desk, "visible"), \
                patch("windows._mmsg", side_effect=[client, ProcessLookupError]), patch("os.killpg") as kill, \
                patch("automation.Task.direct", return_value="New browser") as direct:
            self.converse("Give me control", "Agent, open browser", "Stop")
        kill.assert_called_once_with(42, session.signal.SIGTERM)
        old.handoff.assert_called_once_with(True)
        old.close.assert_called_once()
        direct.assert_called_once_with("start", None)
        self.assertIn("New browser", str(self.ui.show.call_args_list))
        self.answer.assert_not_called()

    def test_closed_desktop_discards_late_search_but_keeps_chat_alive(self):
        self.cfg.update(confirmations=False)
        chat, reader = Mock(), Mock()
        chat.ready.return_value = reader.ready.return_value = False
        chat.result.return_value = "Ordinary reply"
        self.answer.side_effect = [chat, reader]
        desk = session.workspace.Desktop()
        desk.apps, desk.proc = [], Mock()
        desk.proc.poll.return_value = 0
        def finish(job):
            job.ready.return_value = True
        with patch("workspace.Desktop", return_value=desk), patch.object(desk, "run", return_value=Mock()), \
                patch.object(desk, "client", side_effect=[dict(is_visible=True), dict(is_visible=True), None]):
            self.converse("What is Linux?", "Research Mango in the browser", lambda: finish(reader),
                          lambda: finish(chat), "Stop")
        reader.result.assert_not_called()
        reader.close.assert_called_once()
        self.assertIn("Ordinary reply", str(self.ui.show.call_args_list))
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

    def test_draft_is_local_until_approved_and_forgotten_with_context(self):
        self.speech.phrases.return_value = (p for p in ("Open terminal", "New paragraph", "Now", "Finish dictation"))
        with patch("review.review", return_value=False) as review, patch("rewrite.insert") as insert:
            self.converse("Start a draft", "Show draft", "Shorten the draft", "Forget context", "Insert here")
        self.assertEqual(review.call_args_list[0].args[3], "Open terminal\n\nNow")
        self.assertEqual(review.call_count, 2)
        self.answer.assert_not_called()
        self.action.assert_not_called()
        insert.assert_not_called()

    def test_transform_during_dictation_saves_a_draft_until_explicit_insertion(self):
        window = dict(id=1, pid=2, appid="notes", foreign_toplevel_id="test")
        target = (session.windows.identity(window),)
        self.speech.phrases.return_value = (p for p in ("Fix the bug", "Turn this into a task for Codex"))
        job = Mock()
        job.result.return_value = '["Diagnose and fix the bug."]'
        self.answer.side_effect = [job]
        def start():
            self.speech.on_speech()
            return Mock(**{"result.return_value": ("Start dictation", False)})
        with patch("windows.focused", return_value=window), patch("computer.target", return_value=target), \
                patch("review.review", return_value=True), patch("computer.run") as paste, \
                patch("rewrite.insert", return_value=target) as insert, \
                patch("computer.after_type", return_value="draft") as after, patch("computer.press_enter") as enter:
            self.converse(start, "Insert here", "Press Enter", "Discard draft", "Insert here")
        cfg, text, history, image = self.answer.call_args.args
        self.assertTrue(cfg["_rewrite"])
        self.assertNotIn("_agent", cfg)
        self.assertFalse(cfg["speak"])
        self.assertEqual((text, history, image), ("Fix the bug", [], None))
        paste.assert_not_called()
        insert.assert_called_once()
        self.assertEqual(insert.call_args.args[2], "Diagnose and fix the bug.")
        after.assert_called_once_with(self.cfg, target, "Diagnose and fix the bug.")
        self.assertEqual(enter.call_args.args[1], "draft")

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
