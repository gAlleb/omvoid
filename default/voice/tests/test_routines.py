"""Personal phrases use temporary settings, no applications or providers."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import routines
import session
import settings
import tasks


class Routines(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.home / "voice-routines.json"
        self.enterContext(patch.dict(os.environ, HOME=str(self.home)))
        self.enterContext(patch.object(routines, "PATH", self.path))
        self.enterContext(patch("subprocess.Popen", side_effect=AssertionError("unexpected process")))
        self.enterContext(patch("routing.decide", side_effect=AssertionError("unexpected model")))
        self.enterContext(patch("desktop.applications", return_value={}))
        self.cfg = settings.resolve(dict(language="ru", mode="hybrid", brain="codex", router=True, speak=False))

    def save(self, data):
        self.path.write_text(json.dumps(data, ensure_ascii=False))

    def test_exact_application_aliases_only_for_launch_and_focus(self):
        self.save({"Бриф": {"app": "Brave"}, "Broken": {"app": ["brave"]}})
        self.assertIn("открой Бриф", routines.names("ru"))
        with patch("desktop.applications", return_value={"brave.desktop": "Brave"}), \
                patch("windows.clients", return_value=[dict(id=11, appid="brave-origin")]):
            self.assertEqual(session.route("Открой бриф.", self.cfg)["value"], "brave.desktop")
            self.assertEqual(session.route("Переключись на бриф", self.cfg)["value"], 11)
            self.assertEqual(session.route("Напечатай бриф", self.cfg)["text"], "бриф")
            for phrase in ("бриф", "Открой бри", "Открой Broken", "Не открывай бриф"):
                self.assertEqual(session.route(phrase, self.cfg), {"route": "unknown"})

    @patch("actions.execute")
    @patch("review.review", return_value=False)
    @patch("session.locked", return_value=False)
    def test_review_even_for_a_single_step(self, locked, review, execute):
        self.save({"Начинаю работать": ["Рабочий стол три", "Открой редактор", "Открой терминал"],
                   "Start my workday": ["Open terminal"]})
        for lang, phrase, steps in (("ru", "НАЧИНАЮ работать.", [3, "editor", "terminal"]),
                                    ("en", "Start my workday!", ["terminal"])):
            cfg = dict(self.cfg, language=lang)
            plan = session.route(phrase, cfg, classify=True)
            self.assertEqual(plan["route"], "plan")
            self.assertEqual([s["value"] for s in plan["steps"]], steps)
            self.assertIsNone(tasks.run(cfg, Mock(), "plan", phrase, steps=plan["steps"]))
            self.assertEqual(len(review.call_args.args[3].splitlines()), len(steps))
            execute.assert_not_called()
        self.assertEqual(review.call_args.args[3], "1. Open terminal")
        review.return_value = True
        locked.side_effect = [False, True, False, False]
        self.assertIsNone(tasks.run(cfg, Mock(), "plan", phrase, steps=plan["steps"]))
        execute.assert_not_called()
        self.assertTrue(tasks.run(cfg, Mock(), "plan", phrase, steps=plan["steps"]))
        execute.assert_called_once_with(dict(action="launch", value="terminal"))

    def test_builtins_win_and_dictation_stays_literal(self):
        self.save({key: ["Открой редактор"] for key in (
            "Стоп", "Открой терминал", "Начинаю работать", "Запусти тесты", "Пропусти вопрос")})
        self.assertEqual(session.route("Стоп", self.cfg)["route"], "stop")
        self.assertEqual(session.route("Открой терминал", self.cfg)["value"], "terminal")
        self.assertEqual(session.route("Напечатай начинаю работать", self.cfg)["text"], "начинаю работать")
        self.assertEqual(session.route("Запусти тесты", self.cfg)["topic"], "agent")
        self.assertEqual(session.route("Пропусти вопрос", self.cfg, project=True, waiting=True)["action"], "cancel_agent")
        for phrase in ("Не начинаю работать", "Начинаю работать?", "Начинаю работать и отдыхать"):
            self.assertIsNone(routines.request(phrase, self.cfg))
        for override in (dict(mode="cloud"), dict(remote_stt=True)):
            self.assertIsNone(routines.request("Начинаю работать", dict(self.cfg, **override)))

    def test_project_requires_agent_and_never_loads_permissions(self):
        key = "Продолжим работу над Омвойдом"
        for prompt in ("", "Проверь изменения в проекте"):
            self.save({key: dict(project="~/src/omvoid", **({"prompt": prompt} if prompt else {}))})
            self.assertEqual(session.route(key, self.cfg, classify=True, project=True),
                             dict(route="answer", provider="codex", topic="agent", prompt=prompt,
                                  routine_root=str(self.home / "src/omvoid"), open_only=not prompt))
        for override in (dict(mode="local", brain="off"), dict(brain="gemini")):
            self.assertEqual(session.route(key, dict(self.cfg, **override))["route"], "info")

    @patch("session.locked", return_value=False)
    @patch("session.Speech")
    @patch("session.Answer")
    @patch("tasks.open_agent")
    def test_project_shortcut_reopens_permissions_before_sending_any_prompt(self, choose, answer, speech, locked):
        self.save({"Начало": {"project": "~/one"}, "Продолжим работу над Омвойдом": {
            "project": "~/two", "prompt": "Проверь тесты"}})
        phrase = "Продолжим работу над Омвойдом"
        speech.return_value.listen.side_effect = [
            Mock(**{"result.return_value": (t, False)}) for t in ("Начало", phrase, phrase, "Стоп")]
        choose.side_effect = [dict(root=str(self.home / "one"), access="workspace", session_id=None), None,
                              dict(root=str(self.home / "two"), access="read", session_id=None)]
        answer.return_value.result.return_value = dict(answer="OK", session_id="thread")
        session.conversation(self.cfg, Mock(), False, None)
        self.assertEqual(choose.call_count, 3)
        self.assertEqual(choose.call_args.args[1:], ("Проверь тесты", str(self.home / "two")))
        answer.assert_called_once()
        self.assertEqual(answer.call_args.args[1], "Проверь тесты")
        self.assertEqual(answer.call_args.args[0]["_agent"]["access"], "read")

    @patch("status_answers._MEMINFO")
    def test_system_summary_uses_live_readings_and_reply_language(self, info):
        self.save({"Сводка системы": {"status": ["Сколько свободной памяти?", "Сколько будет 2 + 3?"]}})
        for gib in (2, 5):
            info.read_text.return_value = f"MemAvailable: {gib * 1024**2} kB"
            answer = session.route("Сводка системы", dict(self.cfg, reply_language="en"), classify=True)
            self.assertEqual(answer, dict(route="info", text=f"You have {gib}.0 GiB of RAM available. 5"))

    def test_no_partial_plan_recursion_arbitrary_input_or_access_grants(self):
        for value in ([], ["Открой терминал"] * 6, ["Открой терминал", "echo hello"], ["Сценарий"],
                      ["Напечатай hello"], ["Открой калькулятор", "Закрой окно"], ["Сделай скриншот"],
                      [{"action": "launch", "value": "editor"}], {"shell": "echo hello"}, {"project": "/"},
                      {"project": "relative"}, {"project": "~/demo", "access": "workspace"},
                      {"project": "~/demo", "prompt": [1]}, {"status": ["Запусти тесты"]}):
            with self.subTest(value=value):
                self.save({"Сценарий": value})
                decision = routines.request("Сценарий", self.cfg)
                self.assertEqual(decision["route"], "info")
                self.assertIn(self.path.name, decision["text"])

    def test_cache_reloads_edits_and_rejects_ambiguous_or_invalid_files(self):
        self.assertEqual(routines.names(), [])
        self.save({"Focus time": ["Open editor"]})
        with patch.object(Path, "read_text", autospec=True, side_effect=Path.read_text) as read:
            self.assertEqual(routines.names(), ["Focus time"])
            self.assertEqual(routines.names(), ["Focus time"])
            read.assert_called_once()
        for bad in ('{"x": [], "x": []}', '{"Test": [], "test!": []}', '{', '[]', 'x' * 65537):
            self.path.write_text(bad)
            self.assertEqual(routines.names(), [])
        self.save({"Back to work": ["Open terminal"]})
        self.assertEqual(routines.names(), ["Back to work"])
        self.path.unlink()
        self.assertEqual(routines.names(), [])
