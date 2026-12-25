"""Desktop goals with synthetic windows and a fake CDP page. No live user data."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import Mock, patch

VOICE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(VOICE))
import automation
import browser
import session
import settings


class Automation(unittest.TestCase):
    def setUp(self):
        self.cfg = settings.resolve(dict(mode="hybrid", brain="codex", language="ru"))
        self.locked = self.enterContext(patch("session.locked", return_value=False))
        self.consent = self.enterContext(patch("review.review", return_value=True))
        self.focus = self.enterContext(patch("windows.focused", return_value=dict(
            id=5, pid=22, appid="gtk", is_focused=True, foreign_toplevel_id="token")))
        self.window = [5, 22, "gtk", "token"]
        self.controls = [dict(id=1, name="Name", kind="field"), dict(id=2, name="Apply", kind="button")]
        self.frame = dict(window=self.window, title="Form", text="Initial", controls=self.controls, _revision="priv")
        self.read = self.enterContext(patch("gui.snapshot", return_value=self.frame))
        self.perform = self.enterContext(patch("gui.perform"))
        self.enterContext(patch("time.sleep"))
        self.enterContext(patch("subprocess.Popen", side_effect=AssertionError("unexpected process")))
        self.enterContext(patch("socket.socket", side_effect=AssertionError("unexpected network")))
        self.desk = Mock(env={}, browser=None)
        self.desk.status.return_value = settings.tr(self.cfg, "desk_open")
        self.desk.tmp.name = "/tmp/test"
        self.task = automation.Task(self.cfg, self.desk, "window", "Заполни имя", self.window)

    def test_followups_read_the_same_window_with_bounded_history(self):
        self.task.begin()
        context = automation.Context(self.task, "Ответ " * 90)
        focus = tuple(self.window)
        self.assertIsNone(context.follow("А для Windows?", self.cfg, self.desk, (*focus[:3], "another")))
        for phrase in ("А для Windows?", "Сделай так же для macOS", "Объясни подробнее", "Что изменилось?"):
            request = context.follow(phrase, self.cfg, self.desk, focus)
            task = automation.Task(self.cfg, self.desk, "window", phrase, focus)
            data = json.loads(task.begin(request["previous"])[0])
            self.assertLessEqual(set(data["actions"]), {"done", "question", "view"})
            self.assertLessEqual(len(data["history"]), 3)
            self.assertEqual(data["history"][0]["previous_question"], self.task.goal)
            self.assertEqual(len(data["history"][0]["previous_answer"]), 320)
            context = automation.Context(task, "Результат")
        context.until = 0
        self.assertIsNone(context.follow("Что изменилось?", self.cfg, self.desk, focus))
        self.perform.assert_not_called()

    def test_steering_never_submits_a_veto_or_dictation_as_a_new_goal(self):
        for lang, limit, change, veto in (
                ("en", "Only the official site", "No, open the second", "No, don't click"),
                ("ru", "Только официальный сайт", "Нет, открой вторую", "Нет, не нажимай"),
                ("de", "Nur die offizielle Seite", "Nein, öffne die zweite", "Nein, nicht klicken"),
                ("es", "Solo el sitio oficial", "No, abre el segundo", "No, no pulses")):
            self.assertEqual(automation.correction(limit, lang), "restrict")
            self.assertEqual(automation.correction(change, lang), "replace")
            self.assertEqual(automation.correction(veto, lang), "pause")
        for phrase in ("Нет", "Нет, напечатай мой адрес", "Уточнение, мой пароль"):
            self.assertEqual(automation.correction(phrase, "ru"), "pause")
        self.assertIsNone(automation.correction("Напечатай только официальный сайт", "ru"))
        self.assertEqual(session.route("Подожди, я сам сейчас покажу", self.cfg)["value"], "handoff")

    def test_explicit_destination_and_default_are_independent_of_project(self):
        for text, where in [("в этом окне", "window"), ("на моём экране", "window"),
                            ("в браузере", "browser"), ("на своем столе", "private"), ("на компьютере", "private")]:
            decision = session.route("Агент, " + text + " проверь изменения", self.cfg, project=True)
            self.assertEqual((decision["scope"], decision["provider"]), (where, "codex"))
        self.cfg["agent_desktop"] = "window"
        self.assertEqual(session.route("Агент на компьютере: покажи кнопки.", self.cfg)["scope"], "window")
        self.assertEqual(session.route("Агент, проверь изменения в проекте", self.cfg)["topic"], "agent")
        self.assertEqual(session.route("Открой терминал", self.cfg, desktop_reply=True)["action"], "launch")
        self.assertEqual(session.route("Синяя", self.cfg, project=True, waiting=True, desktop_reply=True)["topic"], "automation")

    def test_disabled_means_no_inspection_or_handoff(self):
        for patch_cfg in (dict(mode="cloud"), dict(desktop_agent="off"), dict(agent_browser=False), dict(remote_stt=True)):
            cfg = dict(self.cfg, **patch_cfg)
            self.assertNotEqual(session.route("Агент в браузере открой сайт", cfg).get("topic"), "automation")
            with self.assertRaises(automation.Cancelled):
                automation.Task(cfg, self.desk, "browser", "Go").begin()
        self.consent.assert_not_called()
        self.desk.ensure.assert_not_called()
        self.read.assert_not_called()

    def test_agent_launch_never_opens_a_project_for_a_moved_or_clipped_destination(self):
        for language, phrase in (
            ("ru", "Агент, открой калькулятор на своём столе"),
            ("ru", "Агент, открой на своем рабочем столе калькулятор."),
            ("ru", "Агент открой калькулятор"),
            ("en", "Agent, please open the calculator on your own desktop."),
            ("en", "Agent, on your desktop open a calculator"),
            ("en", "Agent open calculator"),
            ("de", "Agent, öffne den Taschenrechner auf deinem Desktop"),
            ("es", "Agente, abre la calculadora en tu escritorio"),
        ):
            for mode, brain in (("local", "off"), ("hybrid", "codex")):
                cfg = dict(self.cfg, language=language, mode=mode, brain=brain)
                with self.subTest(phrase=phrase, mode=mode):
                    decision = session.route(phrase, cfg, project=True, waiting=True)
                    self.assertEqual((decision["action"], decision["value"], decision["app"]),
                                     ("desk", "launch", "calculator"))
                    self.assertEqual(session.route(phrase, dict(cfg, desktop_agent="off"))["route"], "info")
        self.assertEqual(session.route("Агент открой калькулятор", dict(self.cfg, agent_desktop="window"))["route"], "info")
        self.assertEqual(session.route("Агент, открой проект калькулятора", self.cfg)["topic"], "agent")

    def test_both_word_orders_verify_the_actual_app_before_reporting_success(self):
        for phrase in ("Агент, открой калькулятор на своём столе", "На столе агента открой калькулятор"):
            step = session.route(phrase, self.cfg)
            self.assertEqual((step["action"], step["value"], step["app"]), ("desk", "launch", "calculator"))
        self.desk.proc = None
        self.consent.return_value = False
        with self.assertRaises(automation.Cancelled):
            automation.Task(self.cfg, self.desk, "private", "Открой калькулятор").launch("calculator")
        self.consent.assert_called_once()
        self.assertEqual(self.consent.call_args.kwargs["kind"], ("desk", "launch"))
        self.desk.ensure.assert_not_called()

    def test_negated_agent_launch_cannot_start_a_task_or_open_a_folder(self):
        for language, phrase in (
            ("ru", "Агент, не открывай калькулятор на своём столе"),
            ("ru", "Агент, на своём столе не открывай калькулятор"),
            ("ru", "Агент, не открывай терминал"),
            ("en", "Agent, do not open the calculator on your desktop"),
            ("en", "Agent, don't open the terminal"),
            ("es", "Agente, no abras la calculadora en tu escritorio"),
        ):
            self.assertEqual(session.route(phrase, dict(self.cfg, language=language))["route"], "unknown")

    def test_destination_inside_task_keeps_goal_and_isolates_project(self):
        for phrase, scope, goal in (
            ("Агент, проверь в браузере https://example.org/Mango?tag=A", "browser", "проверь https://example.org/Mango?tag=A"),
            ("Агент, посмотри, что сейчас открыто в браузере.", "browser", "посмотри, что сейчас открыто"),
            ("Агент, прочитай заголовок в этом окне.", "window", "прочитай заголовок"),
            ("Агент, открой калькулятор на своём столе и сложи 7 и 2", "private", "открой калькулятор и сложи 7 и 2"),
        ):
            decision = session.route(phrase, self.cfg, project=True)
            self.assertEqual((decision["scope"], decision["prompt"]), (scope, goal))
        self.assertEqual(session.route("Agent, explain the window class", dict(self.cfg, language="en"))["topic"], "agent")

    def test_spoken_punctuation_never_routes_app_requests_to_project(self):
        for language, phrase in (("ru", "Агент. В браузере. "), ("ru", "Пожалуйста, агент — в браузере "),
                                 ("ru", "Можешь, агент, в браузере "),
                                 ("en", "Agent, please, in the browser: "), ("de", "Bitte Agent, im Browser "),
                                 ("es", "Por favor, agente, en el navegador ")):
            cfg = dict(self.cfg, language=language)
            goal = "Read https://example.org/Mango?tag=A"
            decision = session.route(phrase + goal, cfg, project=True)
            self.assertEqual((decision["scope"], decision["prompt"]), ("browser", goal))
            self.assertEqual(session.route(phrase, cfg, project=True)["route"], "info")
            cfg.update(agent_browser=False, confirmations=False)
            self.assertEqual(session.route(phrase + goal, cfg, project=True)["route"], "info")

    def test_observe_review_write_and_reobserve_without_exposing_internal_ids(self):
        prompt, image, rules = self.task.begin()
        self.assertIsNone(image)
        self.assertNotIn("priv", prompt)
        self.assertNotIn("token", prompt)
        self.assertFalse(self.task.model["speak"])
        self.assertNotIn("launch", json.loads(prompt)["actions"])
        self.perform.side_effect = lambda *_: setattr(self.read, "return_value", dict(self.frame, text="Updated"))
        prompt, _, _ = self.task.advance('{"fill":[1,"Ирина"]}')
        self.assertIn("Ирина", self.consent.call_args.args[3])
        self.assertEqual(json.loads(prompt)["current"]["text"], "Updated")
        self.perform.assert_called_once_with(dict(language="ru"), self.frame, "fill", 1, "Ирина")
        self.perform.side_effect = lambda *_: setattr(self.read, "return_value", dict(self.frame, text="Сохранено"))
        self.task.advance('{"press":2}')
        self.assertEqual(self.task.advance('{"done":"Сохранено"}'), "Сохранено")
        self.assertEqual(self.consent.call_count, 3)

    def test_visual_question_gets_a_reviewed_image_on_turn_one_and_checks_only_pixels_too(self):
        self.task.goal = "Какого цвета круг на картинке?"
        with patch("gui.screenshot", side_effect=[b"blue", b"red", b"red"]):
            prompt, image, _ = self.task.begin()
            self.assertEqual(set(json.loads(prompt)["actions"]), {"done", "question"})
            self.assertEqual(image, b"blue")
            _, image, _ = self.task.advance('{"done":"Синий"}')
            self.assertEqual(image, b"red")
            self.assertEqual(self.task.advance('{"done":"Красный"}'), "Красный")
        self.assertEqual([c.kwargs["kind"] for c in self.consent.call_args_list], ["agent_context", "screen", "screen"])
        self.perform.assert_not_called()

    def test_image_preview_can_be_denied_and_text_only_models_never_capture(self):
        self.task.goal = "Что на графике?"
        with patch("gui.screenshot", return_value=b"preview") as capture:
            self.consent.side_effect = [True, False]
            with self.assertRaises(automation.Cancelled):
                self.task.begin()
            self.consent.side_effect = None
            cfg = dict(self.cfg, mode="local", brain="builtin")
            turn = automation.Task(cfg, self.desk, "window", self.task.goal, self.window).begin()
            self.assertIsNone(turn[1])
            capture.assert_called_once()

    def test_informal_button_and_result_requests_do_not_need_a_model(self):
        for language, phrase in (
                ("ru", "Можешь нажать на кнопку Apply и сказать, что получилось?"),
                ("ru", "Кликни по кнопке «Apply» и скажи, что изменилось"),
                ("en", "Could you click on the Apply button and tell me what changed?")):
            self.read.side_effect = [self.frame, dict(self.frame, text="42")]
            task = automation.Task(dict(self.cfg, language=language, brain="off"), self.desk, "window", phrase, self.window)
            self.assertEqual(task.begin(), "42")
            self.assertEqual(task.count, 0)
        self.assertEqual(self.perform.call_count, 3)

    def test_denial_lock_or_focus_switch_prevents_a_write(self):
        self.task.begin()
        self.consent.return_value = False
        with self.assertRaises(automation.Cancelled):
            self.task.advance('{"press":2}')
        self.consent.side_effect = lambda *a, **k: self.focus.return_value.update(pid=45) or True
        with self.assertRaises(automation.Cancelled):
            self.task.advance('{"fill":[1,"A"]}')
        self.locked.return_value = True
        with self.assertRaises(automation.Cancelled):
            self.task.advance('{"done":"ok"}')
        self.perform.assert_not_called()

    def test_changed_controls_discard_the_old_step_and_screenshot(self):
        self.task.begin()
        with patch("gui.screenshot", return_value=b"PNG"):
            self.task.advance('{"view":true}')
        self.read.return_value = dict(self.frame, controls=[dict(id=1, name="Other", kind="button")])
        prompt, image, _ = self.task.advance('{"press":2}')
        self.assertIsNone(image)
        self.assertEqual(json.loads(prompt)["current"]["controls"], [[1, "button", "Other"]])
        self.perform.assert_not_called()
        self.assertEqual(self.consent.call_count, 2)

    def test_private_edits_and_unstable_views_cannot_replay_a_write(self):
        self.task.begin()
        self.read.return_value = dict(self.frame, _revision="changed")
        with self.assertRaises(automation.Cancelled):
            self.task.advance('{"fill":[1,"Test"]}')
        self.read.return_value = dict(self.frame, text="10:00")
        self.task.advance('{"fill":[1,"Test"]}')
        self.read.return_value = dict(self.frame, text="10:01")
        with self.assertRaisesRegex(automation.Cancelled, "продолжает меняться"):
            self.task.advance('{"fill":[1,"Test"]}')
        self.assertEqual(self.task.count, 2)
        self.perform.assert_not_called()

    def test_late_update_invalidates_answer_and_blocks_same_button_at_new_index(self):
        self.task.begin()
        self.task.advance('{"press":2}')
        self.read.return_value = dict(self.frame, text="Ready", controls=[
            dict(id=1, name="Apply", kind="button"), dict(id=2, name="Next", kind="button")])
        prompt = json.loads(self.task.advance('{"done":"No change"}')[0])
        self.assertEqual(prompt["current"]["text"], "Ready")
        self.assertEqual(prompt["current"]["controls"][0], [1, "pressed", "Apply"])
        self.assertEqual(prompt["history"], [{"press": 2, "before": "Initial"}])
        with self.assertRaises(RuntimeError):
            self.task.advance('{"press":1}')
        self.perform.assert_called_once()

    def test_mango_window_list_is_reread_before_launching_or_focusing(self):
        task = automation.Task(self.cfg, self.desk, "private", "Найди калькулятор")
        task.gui = Mock(side_effect=[[], [dict(window=self.window, title="Example")]])
        task.begin()
        prompt = json.loads(task.advance('{"launch":"calculator"}')[0])
        self.assertEqual(prompt["current"]["windows"], [[1, "gtk", "Example"]])
        self.desk.launch.assert_not_called()

    def test_no_blind_actions_or_invented_targets(self):
        self.frame["controls"] += [dict(id=n, name="Extra", kind="button") for n in range(3, 54)]
        self.task.begin()
        for raw in ('{"launch":"terminal"}', '{"press":true}', '{"press":1}', '{"press":49}', '{"press":0}',
                    '{"press":2,"press":2}', '{"press":2,"done":"ok"}', '{"click":[20,30]}', '{"open":"https://example.org"}',
                    '{"fill":[2,"ok"]}', '{"fill":[1,"password"]}', '{"fill":[1,"x\\ny"]}', '{"key":"Enter"}',
                    '{"run":"rm"}', 'not json', '["press",2]', '{"view":false}'):
            with self.subTest(raw=raw), self.assertRaises(RuntimeError):
                self.task.advance(raw)
        self.perform.assert_not_called()
        self.desk.launch.assert_not_called()
        self.assertEqual(self.consent.call_count, 1)

    def test_an_image_does_not_authorize_host_input_or_resending(self):
        self.task.begin()
        with patch("gui.screenshot", return_value=b"PNG") as capture:
            prompt, image, _ = self.task.advance('{"view":true}')
        capture.assert_called_once_with(self.window)
        self.assertEqual((self.consent.call_args.kwargs["image"], image), (b"PNG", b"PNG"))
        self.assertNotIn("click", json.loads(prompt)["actions"])
        self.assertEqual(self.task.advance('{"question":"Какое имя?"}'), "Какое имя?")
        prompt, image, _ = self.task.reply("Аня")
        self.assertIsNone(image)
        self.assertIn("Аня", prompt)

    def test_nested_launch_and_reviewed_pointer_use_same_window_and_frame(self):
        self.window[2] = "org.gnome.Calculator"
        task = automation.Task(self.cfg, self.desk, "private", "Открой калькулятор и посчитай сумму")
        task.gui = Mock(side_effect=lambda op, *args: self.frame if op == "snapshot" else
                        [dict(window=self.window, focused=True)] if self.desk.launch.called else [])
        task.begin()
        task.advance('{"launch":"calculator"}')
        self.desk.launch.assert_called_once_with(["gnome-calculator"])
        with patch("seat.capture", return_value=b"PNG"), patch("seat.perform") as perform:
            task.advance('{"view":true}')
            self.desk.visible.assert_called_once_with(True)
            task.advance('{"click":[100,40]}')
            self.assertEqual(self.consent.call_args.kwargs["points"], [100, 40])
            perform.assert_called_once_with(self.desk, self.window, "click", [100, 40], b"PNG")
            self.assertIsNone(task.image)
        self.perform.assert_not_called()

    def test_exact_launch_finishes_locally_only_after_verifying_the_new_app(self):
        window = [8, 77, "org.gnome.Calculator", "new"]
        row = dict(window=window, focused=True)
        other = dict(window=self.window, focused=True)
        for brain in ("off", "builtin", "codex"):
            cfg = dict(self.cfg, brain=brain, mode="hybrid" if brain == "codex" else "local")
            task = automation.Task(cfg, self.desk, "private", "Открой калькулятор")
            task.gui = Mock(side_effect=[[], [other], [other, row], dict(title="Calculator", window=window)])
            self.assertIn("Calculator", task.begin())
            self.desk.ensure.assert_called_with(show=True)
            self.assertEqual(task.count, 0)
            task.gui.assert_called_with("snapshot", window)
        task = automation.Task(self.cfg, self.desk, "private", "Открой калькулятор")
        task.gui = Mock(return_value=[other])
        with self.assertRaises(RuntimeError):
            task.begin()

    def test_quitting_during_confirmation_never_launches_an_app(self):
        task = automation.Task(self.cfg, self.desk, "private", "Открой калькулятор и посчитай сумму")
        task.gui = Mock(return_value=[])
        task.begin()
        self.consent.return_value = False
        with self.assertRaises(automation.Cancelled):
            task.advance('{"launch":"calculator"}')
        self.desk.launch.assert_not_called()

    def test_builtin_only_gets_text_and_a_grammar_for_available_controls(self):
        import brains
        import local_ai
        cfg = dict(self.cfg, mode="local", brain="builtin")
        task = automation.Task(cfg, self.desk, "window", "Перечисли кнопки", self.window)
        self.frame.update(text="окно " * 400, controls=[
            dict(id=n, name="длинная подпись " * 8, kind="button") for n in range(1, 41)])
        prompt, image, rules = task.begin()
        self.assertIsNone(image)
        self.assertNotIn("view", json.loads(prompt)["actions"])
        self.assertNotIn("press", task.model["_grammar"])
        self.assertNotIn("fill", task.model["_grammar"])
        self.assertNotIn("_grammar", cfg)
        self.assertTrue(local_ai._prompt(brains.messages_for(prompt, "ru", [], rules)))
        with patch("local_ai.ask", return_value='{"done":"Список кнопок"}') as model:
            brains.ask(prompt, task.model, [], task=rules)
            self.assertEqual(model.call_args.kwargs["grammar"], task.model["_grammar"])
        with self.assertRaises(RuntimeError):
            task.advance('{"press":40}')
        self.perform.assert_not_called()

    def test_questions_never_offer_window_mutations_but_polite_commands_do(self):
        for language, question, command in (
            ("ru", "Что открыто в окне?", "Можешь нажать Apply?"),
            ("en", "What happens if I press Apply?", "Can you press Apply?"),
            ("ru", "Покажи кнопки", "Нажми Apply"),
            ("en", "Show the buttons", "Press Apply"),
            ("de", "Zeige die Schaltflächen", "Drücke Apply"),
            ("es", "Muestra los botones", "Pulsa Apply"),
        ):
            for mode, brain in (("hybrid", "codex"), ("local", "builtin")):
                cfg = dict(self.cfg, language=language, mode=mode, brain=brain)
                for goal in (question, command):
                    with self.subTest(goal=goal, brain=brain):
                        task = automation.Task(cfg, self.desk, "window", goal, self.window)
                        self.perform.reset_mock()
                        first = task.begin()
                        if goal == command:
                            self.assertIsInstance(first, str)
                            self.perform.assert_called_once_with(dict(language=language), self.frame, "press", 2, "")
                            continue
                        actions = json.loads(first[0])["actions"]
                        self.assertNotIn("press", actions)
                        self.assertNotIn("fill", actions)
                        with self.assertRaises(RuntimeError):
                            task.advance('{"press":2}')
                        self.perform.assert_not_called()

    def test_local_press_must_match_one_button_then_observe_the_result(self):
        cfg = dict(self.cfg, language="en", mode="local", brain="builtin")
        goal = "Press Apply once, then describe the changes."
        self.controls.append(dict(id=3, name="Other", kind="button"))
        task = automation.Task(cfg, self.desk, "window", goal, self.window)
        prompt, _, rules = task.begin()
        self.assertIn("press", task.model["_grammar"])
        self.assertNotIn("done", task.model["_grammar"])
        self.assertNotIn("calendar", rules)
        for wrong in ('{"press":3}', '{"done":"OK"}', '{"fill":[1,"Bad"]}'):
            with self.assertRaises(RuntimeError):
                task.advance(wrong)
        self.perform.assert_not_called()
        changed = dict(self.frame, controls=[], text="Result is ORCHID.")
        self.perform.side_effect = lambda *_: setattr(self.read, "return_value", changed)
        prompt = json.loads(task.advance('{"press":2}')[0])
        self.assertNotIn("press", prompt["actions"])
        self.assertEqual(prompt["current"]["text"], "Result is ORCHID.")
        self.perform.assert_called_once()
        self.controls.append(dict(id=4, name="Apply", kind="button"))
        self.read.return_value = self.frame
        with self.assertRaises(RuntimeError):
            automation.Task(cfg, self.desk, "window", goal, self.window).begin()

    def test_exact_press_waits_for_one_new_line_and_needs_no_model(self):
        for language, goal in (("ru", "Можешь нажать Apply, затем прочитай результат?"),
                               ("en", "Press Apply once and tell me the result"),
                               ("de", "Drücke Apply und lies das Ergebnis"),
                               ("es", "Pulsa Apply y lee el resultado")):
            for mode, brain in (("local", "off"), ("local", "builtin"), ("hybrid", "codex")):
                self.perform.reset_mock()
                self.read.side_effect = [self.frame, self.frame, self.frame, dict(self.frame, text="Initial\nCount 1")]
                cfg = dict(self.cfg, language=language, mode=mode, brain=brain)
                task = automation.Task(cfg, self.desk, "window", goal, self.window)
                self.assertEqual(task.begin(), "Count 1")
                self.assertEqual(task.count, 0)
                self.perform.assert_called_once()

    def test_exact_press_still_requires_consent_and_an_unambiguous_name(self):
        task = lambda: automation.Task(self.cfg, self.desk, "window", "Нажми Apply", self.window)
        self.consent.return_value = False
        with self.assertRaises(automation.Cancelled):
            task().begin()
        self.consent.return_value = True
        self.controls.append(dict(id=3, name="Apply", kind="button"))
        with self.assertRaises(RuntimeError):
            task().begin()
        self.perform.assert_not_called()

    def test_unchanged_button_cannot_be_reported_as_success(self):
        task = automation.Task(self.cfg, self.desk, "window", "Включи режим", self.window)
        task.begin()
        task.advance('{"press":2}')
        self.assertIn("проверить", task.advance('{"done":"Включил"}'))
        self.perform.assert_called_once()

    def test_local_read_does_not_guess_or_retry_a_press(self):
        for text in (self.frame["text"], "First\nSecond", "Пароль 1234"):
            self.perform.reset_mock()
            self.read.side_effect = [self.frame] + [dict(self.frame, text=text)] * 4
            task = automation.Task(self.cfg, self.desk, "window", "Нажми Apply и прочитай результат", self.window)
            self.assertIn("проверить", task.begin())
            self.perform.assert_called_once()

    def test_no_confirmations_never_answers_a_browser_setup_dialog(self):
        task = automation.Task(dict(self.cfg, confirmations=False), self.desk, "browser", "Find docs")
        task.begin()
        with patch("browser.Browser") as create:
            create.return_value.open.side_effect = browser.SetupRequired()
            with self.assertRaisesRegex(RuntimeError, "настройку браузера"):
                task.advance('{"search":"example docs"}')
            self.desk.visible.assert_called_once_with(True)
            create.return_value.open.assert_called_once()

    def test_browser_only_uses_reviewed_destinations_and_returns_actual_sources(self):
        task = automation.Task(self.cfg, self.desk, "browser", "Find docs")
        task.begin()
        url = "https://example.org/start"
        page = dict(url=url, text="Release notes", links=[dict(title="Read", url=url + "/notes")], title="Start")
        with patch("browser.Browser") as create:
            app = create.return_value
            notes = dict(page, url=url + "/notes")
            app.open.side_effect = [browser.SetupRequired(), page, notes]
            app.snapshot.side_effect = lambda **kwargs: notes if app.open.call_count == 3 else page
            task.advance('{"search":"example docs"}')
            self.desk.visible.assert_called_once_with(True)
            self.assertEqual(app.open.call_args.args, ("https://search.brave.com/search?q=example+docs",))
            with self.assertRaises(RuntimeError):
                task.advance('{"link":2}')
            task.advance('{"link":1}')
            self.assertEqual(app.open.call_args.args, (url + "/notes",))
            self.assertIn("[2] " + url + "/notes", task.advance('{"done":"Notes"}'))
            self.assertEqual(create.call_count, 1)
        self.perform.assert_not_called()

    def test_each_step_costs_a_turn_and_repeated_action_stops(self):
        self.task.begin()
        self.task.advance('{"press":2}')
        with self.assertRaises(RuntimeError):
            self.task.advance('{"press":2}')
        self.task.count = automation._MAX
        with self.assertRaises(RuntimeError):
            self.task.advance('{"fill":[1,"text"]}')
        self.perform.assert_called_once()

    def test_cli_fast_press_reviews_the_result_before_export(self):
        cli = runpy.run_path(str(VOICE.parents[1] / "bin/omvoid-agent"))
        self.read.side_effect = [self.frame, dict(self.frame, text="Готово")]
        self.consent.side_effect = [True, False]
        with patch("settings.load", return_value=self.cfg), patch("settings.RUNTIME"), \
                patch("local_ai.runtime", side_effect=AssertionError), redirect_stdout(io.StringIO()) as out:
            with self.assertRaises(automation.Cancelled):
                cli["main"](["computer", "run", "--window", "Нажми Apply и прочитай результат"])
        self.perform.assert_called_once()
        self.assertEqual(self.consent.call_args.kwargs["kind"], "export")
        self.assertEqual(out.getvalue(), "")

    def test_cli_reviews_input_and_output_without_model_or_mic(self):
        cli = runpy.run_path(str(VOICE.parents[1] / "bin/omvoid-agent"))
        with patch("settings.load", return_value=self.cfg), patch("settings.RUNTIME"), \
                patch("brains.ask", side_effect=AssertionError), redirect_stdout(io.StringIO()) as out:
            cli["main"](["computer", "controls"])
            data = json.loads(out.getvalue())
            self.assertEqual(data["controls"], self.controls)
            with self.assertRaises(RuntimeError):
                cli["main"](["computer", "press", "2", "--revision", "old"])
            cli["main"](["computer", "fill", "1", "Ирина", "--revision", data["revision"]])
            self.perform.assert_called_once()
            self.consent.return_value = False
            with self.assertRaises(automation.Cancelled):
                cli["main"](["computer", "press", "2"])
            self.perform.assert_called_once()
            self.cfg["desktop_agent"] = "off"
            with self.assertRaises(RuntimeError):
                cli["main"](["computer", "read"])
