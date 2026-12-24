"""Check speech routing without recording, launching applications or contacting AI."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import session
import settings


def profile(lang, mode="hybrid"):
    return settings.resolve(dict(language=lang, mode=mode, brain="codex", speak=False))


class VoiceRouting(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("local_ai.installed_model", return_value=None))
        self.clients = self.enterContext(patch("windows.clients", return_value=[
            {"id": 14, "appid": "brave-origin-nightly"},
        ]))
        self.apps = self.enterContext(patch("desktop.applications", return_value={
            "brave-origin-nightly.desktop": "Brave Origin (nightly)",
        }))
        self.enterContext(patch("subprocess.Popen", side_effect=AssertionError("unexpected process")))
        self.enterContext(patch("socket.socket", side_effect=AssertionError("unexpected network")))

    def test_one_verb_for_installed_and_builtin_apps_with_spoken_pauses(self):
        for lang, phrase, expected in (
                ("ru", "Открой, пожалуйста, терминал и Брейв", ["launch", "app"]),
                ("ru", "Пожалуйста, открой Брейв и терминал", ["app", "launch"]),
                ("en", "Open Brave and terminal on workspace eight", ["workspace", "app", "launch"]),
                ("en", "Please, open a terminal and Brave", ["launch", "app"])):
            decision = session.route(phrase, profile(lang))
            self.assertEqual([s["action"] for s in decision["steps"]], expected, phrase)
        for phrase in ("Не открывай Брейв и терминал", "Открой терминал и не открывай Брейв"):
            self.assertEqual(session.route(phrase, profile("ru"))["route"], "unknown")

    def test_command_routes_are_identical_for_real_recognizer_variants(self):
        for language, text, action, value in (
            ("en", "Switch to the next workspace", "workspace", "next"),
            ("en", "Go to the previous desktop.", "workspace", "previous"),
            ("en", "Switch to the eighth desktop.", "workspace", 8),
            ("en", "To the eighth desktop.", "workspace", 8),
            ("en", "Fwitch to the eighth desktop.", "workspace", 8),
            ("en", "Twitch workspace number two.", "workspace", 2),
            ("en", "Open Brave.", "app", "brave-origin-nightly.desktop"),
            ("en", "Switch to Brave.", "window", 14),
            ("en", "Pwitch to brave.", "window", 14),
            ("en", "Twitch to Brave", "window", 14),
            ("ru", "Переключи меня на третий рабочий сто.", "workspace", 3),
            ("ru", "Перейди на седьмой рабочий в стол.", "workspace", 7),
            ("ru", "Педина пятый стол.", "workspace", 5),
            ("ru", "Переключи рабочий стол на 2-ой", "workspace", 2),
            ("ru", "Перейди на 3-й рабочий стол.", "workspace", 3),
            ("ru", "Пейди на следующий стол.", "workspace", "next"),
            ("ru", "Переключись на Брейв.", "window", 14),
            ("ru", "Переключись на брев.", "window", 14),
            ("ru", "Открой Брейв.", "app", "brave-origin-nightly.desktop"),
            ("ru", "Открой браузер Брив.", "app", "brave-origin-nightly.desktop"),
            ("ru", "Открой бревь.", "app", "brave-origin-nightly.desktop"),
            ("ru", "Сделай погромче.", "volume", "up"),
        ):
            with self.subTest(text=text):
                decision = session.route(text, profile(language))
                self.assertEqual(decision, session.route(text, profile(language, "local")))
                self.assertEqual((decision["route"], decision["action"], decision["value"]),
                                 ("command", action, value))

    def test_uncertain_commands_do_not_send_or_execute(self):
        for language, text in (
            ("en", "Which to Brave?"), ("en", "Don't switch to desktop three."),
            ("en", "Do not open Brave"), ("en", "Could you open an unknown program?"),
            ("en", "Switch to workspace 11"), ("en", "Open Brave and delete my files"),
            ("en", "Desktop?"), ("en", "Shows."), ("en", "Dictate:"),
            ("ru", "Переведи меня на 12-й стол"), ("ru", "Рабочий сто три"),
            ("ru", "Пожалуйста, не открывай Брейв"),
            ("ru", "Открой бриф."), ("ru", "Открой браузер, бриф."),
            ("ru", "Толтри."), ("ru", "Не надо выключать звук"),
            ("de", "Öffne irgendwas"), ("de", "Wechsle bitte nicht zum nächsten Desktop"),
            ("es", "¿Puedes abrir un programa desconocido?"), ("es", "Cambia al escritorio diez"),
        ):
            with self.subTest(text=text):
                self.assertEqual(session.route(text, profile(language)), {"route": "unknown"})

    def test_unavailable_and_ambiguous_apps_never_fall_through_to_chat(self):
        cfg = profile("en")
        self.apps.return_value = {}
        self.clients.return_value = []
        for text in ("Open Brave", "Switch to Brave"):
            self.assertEqual(session.route(text, cfg), {"route": "unknown"})
        self.clients.return_value = [{"id": i, "appid": "brave-browser"} for i in (2, 3, 4, 5)]
        self.assertEqual(session.route("Twitch to Brave.", cfg)["route"], "info")

    def test_questions_including_questions_about_commands_still_reach_ai(self):
        for language, text in (
            ("en", "Which browser is faster?"), ("en", "What does switch to desktop 3 mean?"),
            ("en", "Could you write a poem?"), ("en", "Question: why is the sky blue?"),
            ("ru", "Как открыть Брейв?"), ("ru", "А чем отличается Wayland от X11?"),
            ("ru", "Напиши скрипт для поиска файлов"), ("ru", "Вопрос, что такое ядро?"),
            ("de", "Kannst du bitte erklären, wie das funktioniert?"), ("de", "Was bedeutet das?"),
            ("es", "¿Cómo abro el navegador?"), ("es", "¿Puedes explicar Wayland?"),
        ):
            with self.subTest(text=text):
                self.assertEqual(session.route(text, profile(language)), {"route": "answer", "provider": "codex"})
                self.assertEqual(session.route(text, profile(language, "local")), {"route": "unknown"})

    def test_missing_pause_in_a_plan_never_runs_a_prefix(self):
        for lang, text in (
            ("en", "Go to workspace three open the browser and lower the volume"),
            ("ru", "Перейди на третий стол открой браузер сделай тише"),
            ("de", "Wechsle zu Desktop drei öffne den Browser und mach leiser"),
            ("es", "Ve al escritorio tres abre el navegador y baja el volumen"),
        ):
            result = session.route(text, profile(lang))
            self.assertEqual(result, {"route": "plan", "steps": [
                {"action": "workspace", "value": 3}, {"action": "launch", "value": "browser"},
                {"action": "volume", "value": "down"}]})
            self.assertEqual(session.route(text + " ??? nope", profile(lang)), {"route": "unknown"})
        for text in ("Open browser don't mute sound", "Volume up " * 6, "Open browser\nopen terminal"):
            self.assertEqual(session.route(text, profile("en")), {"route": "unknown"})

    def test_accidental_repetitions_are_limited_to_identical_launches(self):
        for lang, text in (("en", "Open Terminal, Open Terminal,"), ("en", "Open. The terminal."),
                           ("ru", "Открой терминал. Открой терминал."), ("en", "Open terminal " * 3)):
            self.assertEqual(session.route(text, profile(lang)),
                             dict(route="command", action="launch", value="terminal"))
        for text in ("Open terminal and then open terminal", "Volume up, volume up",
                     "Open terminal, launch terminal", "Next workspace. Next workspace."):
            self.assertEqual(session.route(text, profile("en"))["route"], "plan", text)

    def test_polite_questions_and_navigation(self):
        for lang, text in (("en", "What time is it, please?"), ("en", "Could you tell me the time?"),
                           ("ru", "Сколько времени, пожалуйста?"), ("de", "Wie spät ist es bitte?"),
                           ("es", "¿Qué hora es, por favor?")):
            self.assertEqual(session.route(text, profile(lang))["route"], "info", text)
        for text, expected in (("Переведи на третий рабочий стол", "command"),
                               ("Переведи на 12-й стол", "unknown"),
                               ("Переведи на английский слово стол", "answer")):
            self.assertEqual(session.route(text, profile("ru"))["route"], expected, text)

    def test_interruptions_are_routed_once_and_echoes_never_trigger_actions(self):
        cfg = {**profile("en"), "speak": True}
        for question, reply, expected in (("What time is it?", "", 1),
                                          ("Why is the sky blue?", "Here is an answer.", 1),
                                          ("Why is the sky blue?", "Try saying open terminal.", 0)):
            with patch("session.locked", return_value=False), patch("session.Speech") as engine, \
                    patch("session.Answer") as answer, patch("interrupt.speak") as speak, \
                    patch("actions.execute") as execute:
                engine.return_value.listen.side_effect = [Mock(**{"result.return_value": (question, False)}), None]
                answer.return_value.result.return_value = reply
                speak.return_value.result.return_value = ("Open terminal", False)
                session.conversation(cfg, Mock(), False, None)
                self.assertEqual(answer.call_count, int(bool(reply)))
                self.assertEqual(execute.call_count, expected)
                self.assertEqual(speak.call_count, 1)

    def test_retry_then_local_then_question_in_one_session(self):
        ui = Mock()
        texts = iter(["Open mystery app.", "Switch to workspace 3.", "Why is the sky blue?", "Stop"])
        with patch("session.locked", return_value=False), patch("session.time.sleep"), \
                patch("session.Speech") as engine, patch("session.Answer") as answer, \
                patch("actions.execute") as execute:
            def audio(level, ready, *, on_ready):
                if engine.return_value.listen.call_count == 1:
                    ui.show.assert_not_called()
                on_ready()
                return Mock(**{"result.return_value": (next(texts), False)})

            engine.return_value.listen.side_effect = audio
            answer.return_value.ready.return_value = True
            answer.return_value.result.return_value = "Scattering of light."
            session.conversation(profile("en"), ui, False, None)
            execute.assert_called_once_with(dict(route="command", action="workspace", value=3))
            answer.assert_called_once()
            self.assertEqual(answer.call_args.args[1], "Why is the sky blue?")
            self.assertIn(call("listening", "listening", "Try saying “Help” · Open mystery app.",
                               source="Local"), ui.show.call_args_list)
            self.assertIn(call("speaking", "done", "Switch to workspace 3.", source="Local"), ui.show.call_args_list)
            self.assertIn(call("processing", "thinking", "Why is the sky blue?", source="Codex"), ui.show.call_args_list)
            self.assertIn(call("speaking", "done", "Scattering of light.", source="Codex"), ui.show.call_args_list)
