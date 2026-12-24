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
        self.desk.tmp.name = "/tmp/test"
        self.task = automation.Task(self.cfg, self.desk, "window", "Заполни имя", self.window)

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
        self.read.return_value = dict(self.frame, text="Updated")
        prompt, _, _ = self.task.advance('{"fill":[1,"Ирина"]}')
        self.assertIn("Ирина", self.consent.call_args.args[3])
        self.assertEqual(json.loads(prompt)["current"]["text"], "Updated")
        self.perform.assert_called_once_with(dict(language="ru"), self.frame, "fill", 1, "Ирина")
        self.task.advance('{"press":2}')
        self.assertEqual(self.task.advance('{"done":"Сохранено"}'), "Сохранено")
        self.assertEqual(self.consent.call_count, 3)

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
        task.gui = Mock(side_effect=[[], [], [dict(window=self.window, focused=True)], self.frame, self.frame])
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
        self.assertIn("press", task.model["_grammar"])
        self.assertNotIn("fill", task.model["_grammar"])
        self.assertNotIn("_grammar", cfg)
        self.assertTrue(local_ai._prompt(brains.messages_for(prompt, "ru", [], rules)))
        with patch("local_ai.ask", return_value='{"press":1}') as model:
            brains.ask(prompt, task.model, [], task=rules)
            self.assertEqual(model.call_args.kwargs["grammar"], task.model["_grammar"])
        with self.assertRaises(RuntimeError):
            task.advance('{"press":40}')
        self.perform.assert_not_called()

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
            app.open.side_effect = [browser.SetupRequired(), page, dict(page, url=url + "/notes")]
            task.advance('{"search":"example docs"}')
            self.desk.visible.assert_called_once_with(True)
            self.assertEqual(app.open.call_args.args, ("https://www.google.com/search?q=example+docs",))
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
