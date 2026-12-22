"""Classify only with a fake local model, without networking or desktop access."""

from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import routing
import session
import settings


class Router(unittest.TestCase):
    def setUp(self):
        self.ask = self.enterContext(patch("routing.local_ai.ask"))
        self.model = self.enterContext(patch("routing.local_ai.installed_model", return_value=""))
        self.enterContext(patch("subprocess.Popen", side_effect=AssertionError("unexpected process")))
        self.enterContext(patch("socket.socket", side_effect=AssertionError("unexpected socket")))
        self.cfg = dict(router=True, mode="hybrid", language="en", brain="codex")

    def test_only_selected_provider_answers_questions(self):
        for lang, text in (("en", "Why is the sky blue?"), ("en", "Why start a terminal?"),
                           ("ru", "Объясни, что такое виртуальный рабочий стол."),
                           ("ru", "Напиши скрипт"), ("de", "Was ist Linux?"), ("es", "¿Qué es Linux?")):
            for provider in settings.INTERNAL | settings.EXTERNAL:
                cfg = settings.resolve(dict(self.cfg, language=lang, brain=provider))
                with self.subTest(text=text, provider=provider):
                    self.assertEqual(session.route(text, cfg, classify=True), dict(route="answer", provider=provider))
            cfg = settings.resolve(dict(self.cfg, language=lang, mode="local", brain="off"))
            self.assertEqual(session.route(text, cfg, classify=True), dict(route="unknown"))
        self.ask.assert_not_called()

    def test_uncertain_commands_never_reach_chat(self):
        cfg = settings.resolve(self.cfg)
        self.ask.return_value = "question"
        self.assertEqual(session.route("Open the mystery app?", cfg, classify=True), dict(route="unknown"))
        self.ask.side_effect = RuntimeError("offline")
        self.assertEqual(session.route("Open the mystery app", cfg, classify=True), dict(route="unknown"))

    def test_explicit_workspace_goals_use_the_selected_ai_independently_of_suggestions(self):
        for lang, text in (
            ("ru", "Подготовь мне рабочее пространство для разработки. Открой редактор, терминал и документацию по Python."),
            ("en", "Set up my workspace for development. Open the editor, terminal and Python documentation."),
            ("de", "Richte meinen Arbeitsplatz zum Programmieren ein."),
            ("es", "Prepara mi espacio de trabajo para programar."),
        ):
            for mode, brain in (("hybrid", "codex"), ("local", "builtin")):
                for router in (True, False):
                    cfg = settings.resolve(dict(language=lang, mode=mode, brain=brain, router=router))
                    self.assertEqual(session.route(text, cfg, classify=True),
                                     dict(route="answer", provider=brain, topic="plan"))
                    self.assertEqual(session.route(text, dict(cfg, brain="off"))["route"], "info")
                    for protected in (dict(cfg, mode="cloud"), dict(cfg, remote_stt=True)):
                        self.assertNotIn("topic", session.route(text, protected, classify=True))
        self.ask.assert_not_called()

    def test_negations_questions_and_incomplete_requests_never_start_planning(self):
        cfg = settings.resolve(self.cfg)
        for text in ("Do not set up my workspace", "Set up my desktop if it is empty",
                     "Open the editor and erase my files", "How do I set up my workspace?",
                     "Set up my workspace; reboot", "Type set up my workspace"):
            self.assertNotIn("topic", session.route(text, cfg), text)

    def test_model_can_only_propose_a_fixed_reviewed_step(self):
        for lang, text, reply, action, value in (
            ("en", "I would like to start the browser", "open browser", "launch", "browser"),
            ("ru", "Хочу на рабочий стол 3", "рабочий стол 3", "workspace", 3),
            ("de", "Ich möchte den Browser starten", "open browser", "launch", "browser"),
            ("es", "Me gustaría abrir el navegador", "abre navegador", "launch", "browser"),
        ):
            self.ask.return_value = reply
            cfg = dict(self.cfg, language=lang)
            self.assertEqual(routing.decide(text, cfg), dict(route="plan", steps=[dict(action=action, value=value)]))
            self.assertNotIn("coding", self.ask.call_args.kwargs["grammar"])
            self.assertNotIn("dictate", self.ask.call_args.kwargs["grammar"])
        for reply, text in (("workspace 1", "Switch to workspace 11"), ("open browser", "Open unknown app"),
                            ("none", "Maybe a terminal"), ("agent", "I want a browser"),
                            ("open terminal", "Run something fun"), ("open browser; reboot", "Launch a browser"),
                            ('{"action":"launch","value":"browser"}', "I want a browser")):
            self.ask.return_value = reply
            self.assertEqual(routing.decide(text, self.cfg), dict(route="unknown"))

    def test_disabled_model_missing_unsafe_and_negated(self):
        for patch_ in (dict(router=False), dict(mode="cloud"), dict(remote_stt=True)):
            self.assertEqual(routing.decide("Write a script", dict(self.cfg, **patch_)), dict(route="unknown"))
        for text in ("", "Hi", "text\nhidden", "Do not open a browser", "Окно не закрывай",
                     "Nicht den Browser öffnen", "No abras el navegador", "open a browser; reboot"):
            self.assertEqual(routing.decide(text, self.cfg), dict(route="unknown"))
        self.model.return_value = None
        self.assertEqual(routing.decide("Write a program", self.cfg), dict(route="unknown"))
        self.ask.assert_not_called()

    def test_no_partial_action_for_unrecognized_plan(self):
        for language, text in (("en", "Open the browser and format this"),
                               ("ru", "Открой браузер на одиннадцатом столе"),
                               ("ru", "Открой браузер и скачай файл"),
                               ("de", "Öffne den Browser und suche die Datei"),
                               ("es", "Abre el navegador y descarga un archivo")):
            self.assertEqual(routing.decide(text, dict(self.cfg, language=language)), {"route": "unknown"})
        self.ask.assert_not_called()


if __name__ == "__main__":
    unittest.main()
