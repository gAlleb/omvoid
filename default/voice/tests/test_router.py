"""Classify only with a fake local model, without networking or desktop access."""

from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import routing


class Router(unittest.TestCase):
    def setUp(self):
        self.ask = self.enterContext(patch("routing.local_ai.ask"))
        self.model = self.enterContext(patch("routing.local_ai.installed_model", return_value=""))
        self.enterContext(patch("subprocess.Popen", side_effect=AssertionError("unexpected process")))
        self.enterContext(patch("socket.socket", side_effect=AssertionError("unexpected socket")))
        self.cfg = dict(router=True, mode="hybrid", language="en", brain="codex")

    def test_distinct_question_routes_and_no_remote_fallback(self):
        self.ask.return_value = "general"
        self.assertEqual(routing.decide("Why is the sky blue?", self.cfg),
                         dict(route="answer", provider="builtin", model=""))
        self.ask.return_value = "coding"
        for lang, text in (("en", "Write a program"), ("ru", "Напиши скрипт"),
                           ("de", "Schreib ein Programm"), ("es", "Escribe un programa")):
            cfg = dict(self.cfg, language=lang)
            self.assertEqual(routing.decide(text, cfg), dict(route="answer", provider="codex"))
            self.assertEqual(routing.decide(text, dict(cfg, mode="local"))["provider"], "builtin")
        self.assertEqual(routing.decide("Open the mystery app", self.cfg), dict(route="unknown"))
        self.ask.side_effect = RuntimeError("offline")
        self.assertEqual(routing.decide("Write a program", self.cfg), dict(route="unknown"))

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
                            ("open terminal", "Why start a terminal?"), ("agent", "I want a browser"),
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
