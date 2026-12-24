"""Offline tests. No desktop, audio device or model is needed."""

import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

VOICE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(VOICE))
import actions


class VoiceActions(unittest.TestCase):
    def test_examples_in_each_language(self):
        import session
        import settings
        self.enterContext(patch("session.routines.request", return_value=None))
        self.enterContext(patch("subprocess.Popen", side_effect=AssertionError("Unexpected process")))
        self.enterContext(patch("socket.socket", side_effect=AssertionError("Unexpected network access")))
        for lang in ("en", "ru", "de", "es"):
            cfg = settings.resolve(dict(language=lang, mode="hybrid", brain="codex"))
            sections = actions.vocabulary(lang)["examples"]
            features = {phrase: feature for group in sections.values()
                        for feature, phrases in group.items() for phrase in phrases}
            examples = [phrase for group in actions.example_groups(cfg).values() for phrase in group]
            self.assertCountEqual(examples, [t for t, f in features.items() if f != "transcript"])
            self.assertEqual([features[t] for t in examples[:3]], ["stop", "help", "desktop"])
            seen, routes = set(), {}
            for text in examples:
                with self.subTest(lang=lang, text=text):
                    self.assertEqual(actions.is_stop(text, lang), features[text] == "stop")
                    self.assertEqual(actions.is_help(text, lang), features[text] == "help")
                    decision = session.route(text, cfg)
                    routes[text] = decision["route"]
                    seen.add((decision.get("topic") or decision.get("action"), decision.get("value")))
                    if features[text] == "stop":
                        self.assertIsNone(actions.parse(text, lang))
                        self.assertEqual(decision["route"], "stop")
                    elif features[text] == "help":
                        self.assertEqual(decision["route"], "info")
                    elif decision.get("topic") or features[text] == "questions":
                        if features[text] != "questions":
                            self.assertIn(decision["topic"], ("screen", "image", "project", "files", "agent",
                                                              "page", "rewrite", "focus", "draft", "automation"))
                        self.assertEqual(decision["provider"], "codex")
                        self.assertEqual(decision["route"], "answer")
                    elif decision["route"] == "plan":
                        self.assertEqual([s["action"] for s in decision["steps"]], ["workspace", "web"])
                        self.assertEqual(decision["steps"][0]["value"], 8)
                    else:
                        self.assertIn(decision["route"], ("info", "command"))
                    action = actions.parse(text, lang, fixed_only=True)
                    if action and action["action"] not in ("cancel_answer", "voice"):
                        self.assertTrue(actions.prepare(action))
            self.assertLessEqual({("focus", None), ("automation", None), ("draft", "start"), ("draft", "agent"),
                                  ("draft", "insert"), ("desk", "research")}, seen, lang)

            full = set(features.values()) - {"transcript"}
            for options, allowed in (
                (dict(mode="local", brain="off"), {"stop", "help", "conversation", "desktop", "direct"}),
                (dict(mode="local", brain="builtin"), full - {"vision", "hybrid", "project"}),
                (dict(mode="cloud"), {"stop", "help", "conversation", "answers", "questions", "vision"}),
                (dict(remote_stt=True), {"stop", "transcript"}),
                (dict(remote_stt=True, brain="builtin"), {"stop", "transcript", "questions"}),
                (dict(desktop_agent="off"), full - {"apps", "browser", "direct"}),
                (dict(agent_browser=False), full - {"browser"}),
            ):
                profile = dict(cfg, **options)
                with patch("session.route", side_effect=AssertionError("Unexpected routing")):
                    groups = actions.example_groups(profile)
                self.assertTrue(all(groups.values()))
                visible = [t for phrases in groups.values() for t in phrases]
                self.assertCountEqual(visible, [t for t, f in features.items() if f in allowed])
                for text in visible:
                    decision = session.route(text, profile)
                    self.assertEqual(decision["route"], routes.get(text, "transcript"), (options, text))
                    self.assertNotEqual(decision.get("provider"), "off", (options, text))

    def test_exact_levels_spoken_and_numeric(self):
        for lang, text, kind, n in (
            ("ru", "Установи громкость на 35 процентов", "volume", 35),
            ("ru", "Яркость семьдесят процентов", "brightness", 70),
            ("ru", "Поставь громкость на ноль", "volume", 0),
            ("en", "Set the volume to thirty-five percent", "volume", 35),
            ("en", "Set screen brightness to one hundred per cent", "brightness", 100),
            ("de", "Stell die Lautstärke auf einunddreißig Prozent", "volume", 31),
            ("de", "Helligkeit 40 %", "brightness", 40),
            ("es", "Pon el volumen al treinta y cinco por ciento", "volume", 35),
            ("es", "Ajusta el brillo al veintitrés por ciento", "brightness", 23),
        ):
            with self.subTest(text=text):
                action = actions.parse(text, lang)
                self.assertEqual(action, dict(action=kind, value=n))
                self.assertEqual(actions.prepare(action), (["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@"]
                                 if kind == "volume" else ["brightnessctl", "--class=backlight", "set"]) + [f"{n}%"])
        for text in ("Volume -1", "Brightness 101%", "Volume 10.5", "Set volume to 30 or 40",
                     "Don't set volume to 50%", "How do I set brightness to eighty percent?", "Volume 3;reboot"):
            self.assertIsNone(actions.parse(text, "en", fixed_only=True))
        for n in (-1, 101, True, 4.0, "10%"):
            with self.assertRaises(ValueError):
                actions.prepare(dict(action="volume", value=n))

    def test_stop_listening_is_a_whole_request(self):
        for lang, text in (
            ("ru", "Стоп!"), ("ru", "Стоп-стоп. Стоп!"), ("ru", "STOP."),
            ("ru", "Завершить прослушивание."), ("ru", "Прекратить прослушивание"),
            ("ru", "Заверши, пожалуйста, прослушивание"), ("ru", "Можешь закончить разговор?"),
            ("ru", "Останови агента"), ("en", "Stop. Stop!"), ("en", "Please end the conversation."),
            ("de", "Stopp, stopp!"), ("de", "Beende bitte das Gespräch."),
            ("es", "¡Detente!"), ("es", "¿Puedes dejar de escuchar, por favor?"),
        ):
            with self.subTest(text=text):
                self.assertTrue(actions.is_stop(text, lang))
        for lang, text in (
            ("ru", "Стоп музыка"), ("ru", "Стоп. Открой браузер"), ("ru", "Не прекращай прослушивание"),
            ("ru", "Диктовка: стоп"), ("ru", "Напечатай завершить прослушивание"), ("ru", "Останови таймер"),
            ("en", "Stop music"), ("en", "Don't stop listening"), ("en", "Stop the timer"),
            ("de", "Beende das Gespräch nicht"), ("es", "No dejes de escuchar"), ("ru", "…"),
        ):
            with self.subTest(text=text):
                self.assertFalse(actions.is_stop(text, lang))
        for lang in ("ru", "en", "de", "es"):
            rules = actions.vocabulary(lang)
            for text in rules["cancel_answer"] + rules["writing"]["finish"] + rules["writing"]["cancel"]:
                self.assertFalse(actions.is_stop(text, lang), text)

    def test_session_controls_are_separate_from_stop_and_dictation(self):
        for lang, phrase, change, voice in (
            ("ru", "Хватит отвечать!", "Смени голос на Дмитрия", "ru-dmitri"),
            ("en", "Stop generating", "Change your voice to Ryan", "en-ryan"),
            ("de", "Brich die Antwort ab", "Wechsle zur Stimme Kerstin", "de-kerstin"),
            ("es", "Cancela la respuesta", "Cambia la voz a Carl", "es-carlfm"),
        ):
            self.assertTrue(actions.is_cancel_answer(phrase, lang))
            self.assertFalse(actions.is_stop(phrase, lang))
            self.assertEqual(actions.parse(phrase, lang), dict(action="cancel_answer"))
            self.assertEqual(actions.parse(change, lang), dict(action="voice", value=voice))
        for text in ("Don't stop generating", "Dictate: cancel answer", "Cancel timer", "Stop listening"):
            self.assertFalse(actions.is_cancel_answer(text, "en"))
        self.assertIsNone(actions.parse("Change voice to Fred", "en", fixed_only=True))

    def test_all_desktops_are_one_based(self):
        for lang in ("en", "ru", "de", "es"):
            data = json.loads((VOICE / "commands" / f"{lang}.json").read_text(encoding="utf-8"))
            self.assertEqual(len(data["numbers"]), 9)
            for number, words in enumerate(data["numbers"], 1):
                for word in [str(number), *words]:
                    text = data["workspace"][0].replace("{n}", word)
                    with self.subTest(lang=lang, text=text):
                        action = actions.parse(text, lang)
                        self.assertEqual(action, {"action": "workspace", "value": number})
                        self.assertEqual(actions.prepare(action), ["mmsg", "dispatch", f"view,{number},0"])

    def test_mango_dispatch(self):
        for text, expected in (
            ("Переключись на четвёртый рабочий стол.", "view,4,0"),
            ("  РАБОЧИЙ  СТОЛ, девять! ", "view,9,0"),
            ("Экран восемь", "view,8,0"),
            ("Переключись на восьмой экран", "view,8,0"),
            ("Перейди на экран 8", "view,8,0"),
            ("Предыдущий стол", "viewtoleft,0"),
            ("Следующий рабочий стол", "viewtoright,0"),
            ("Обзор окон", "toggleoverview"),
            ("Окно слева", "focusdir,left"),
            ("Фокус вправо", "focusdir,right"),
            ("Фокус вниз", "focusdir,down"),
            ("Фокус вверх", "focusdir,up"),
            ("Следующее окно", "focusstack,next"),
            ("Предыдущее окно", "focusstack,prev"),
        ):
            with self.subTest(text=text):
                self.assertEqual(actions.prepare(actions.parse(text, "ru")), ["mmsg", "dispatch", expected])

    def test_directional_focus_uses_whole_utterances(self):
        for lang, phrases in (
            ("ru", ("Влево", "Вправо", "Вверх!", "Вниз.")),
            ("ru", ("Переключись налево", "Переключись вправо", "Переключись на окно сверху", "Переключись вниз")),
            ("ru", ("Окна слева", "Окна справа", "Окна сверху", "Окна снизу")),
            ("en", ("Left", "Switch right", "Switch to the window above", "Down")),
            ("de", ("Links", "Wechsle nach rechts", "Oben", "Wechsle zum Fenster unten")),
            ("es", ("Cambia a la ventana de la izquierda", "Derecha", "Arriba", "Cambia abajo")),
        ):
            for direction, phrase in zip(("left", "right", "up", "down"), phrases):
                with self.subTest(phrase=phrase):
                    action = actions.parse(phrase, lang, fixed_only=True)
                    self.assertEqual(actions.prepare(action), ["mmsg", "dispatch", f"focusdir,{direction}"])
        for lang, text in (("ru", "Не переключайся вниз"), ("ru", "Прокрути вверх"), ("en", "Don't switch right"),
                           ("de", "Nicht nach links"), ("es", "No cambies arriba")):
            self.assertIsNone(actions.parse(text, lang, fixed_only=True), text)
        self.assertEqual(actions.parse("Диктовка: окна сверху", "ru"), dict(action="dictate", value="окна сверху"))

    def test_natural_requests_and_recognizer_variations(self):
        for lang, phrase, target in (
            ("en", "Switch to the next workspace.", "next"),
            ("en", "Twitch to the next workspace.", "next"),
            ("en", "Go to the previous desktop", "previous"),
            ("en", "Switch to the eighth desktop", 8),
            ("en", "Could you switch to workspace number three, please?", 3),
            ("en", "Please take me to the 4th work space!", 4),
            ("ru", "Переключи меня, пожалуйста, на пятый рабочий стол", 5),
            ("ru", "Можешь перейти на рабочий стол номер семь?", 7),
            ("ru", "Переключись на предыдущий экран", "previous"),
            ("de", "Wechsle bitte zum nächsten Desktop.", "next"),
            ("de", "Kannst du zur dritten Arbeitsfläche wechseln?", 3),
            ("de", "Geh zum 8. Desktop", 8),
            ("es", "¿Puedes cambiar al escritorio número tres, por favor?", 3),
            ("es", "Llévame al siguiente espacio de trabajo.", "next"),
            ("es", "Vuelve al escritorio anterior", "previous"),
        ):
            with self.subTest(phrase=phrase):
                self.assertEqual(actions.parse(phrase, lang), {"action": "workspace", "value": target})

    def test_wrappers_keep_commands_whole(self):
        for lang, phrase in (
            ("en", "Could you please open the browser?"), ("ru", "Открой мне, пожалуйста, браузер"),
            ("de", "Kannst du bitte den Browser öffnen?"), ("es", "¿Puedes abrir el navegador, por favor?"),
        ):
            self.assertEqual(actions.parse(phrase, lang), {"action": "launch", "value": "browser"})
        self.assertEqual(actions.parse("Dictate: Please switch to desktop three", "en"),
                         {"action": "dictate", "value": "Please switch to desktop three"})
        for lang, phrase in (
            ("en", "Please don't switch to the next workspace."),
            ("en", "Could you switch to the next workspace and open the browser?"),
            ("en", "Switch to the next track"), ("en", "Go to open browser"),
            ("en", "Twitch to desktop 11"), ("en", "What does switch to desktop three mean?"),
            ("ru", "Пожалуйста, не переключайся на третий стол"),
            ("de", "Wechsle bitte nicht zum nächsten Desktop"),
            ("es", "No cambies al siguiente escritorio, por favor"),
        ):
            with self.subTest(phrase=phrase):
                self.assertIsNone(actions.parse(phrase, lang))

    def test_localized_app_and_media_controls(self):
        for lang, text, argv in (
            ("de", "Öffne den Browser!", ["omvoid-launch-browser"]),
            ("ru", "Открой телеграм", ["Telegram"]),
            ("es", "Abre la terminal", ["alacritty"]),
            ("en", "Open the file manager", ["nautilus"]),
            ("en", "Could you open a terminal?", ["alacritty"]),
            ("en", "Launch an editor", ["omvoid-launch-editor"]),
            ("en", "Start a browser", ["omvoid-launch-browser"]),
            ("ru", "Выключи звук", ["swayosd-client", "--output-volume", "mute"]),
            ("de", "Ton an", ["swayosd-client", "--output-volume", "unmute"]),
            ("es", "Baja el brillo", ["swayosd-client", "--brightness", "-10"]),
            ("en", "Pause music", ["playerctl", "pause"]),
        ):
            with self.subTest(text=text):
                self.assertEqual(actions.prepare(actions.parse(text, lang)), argv)

    def test_no_substring_or_dangerous_matches(self):
        for lang, text in (
            ("ru", "Не открывай терминал"), ("ru", "Фокус вправо и закрой окно"),
            ("ru", "Заблокируй экран"), ("ru", "Открой браузер; reboot"),
            ("ru", "рабочий стол -1"), ("ru", "рабочий стол десять"),
            ("de", "Fenster schließen"), ("es", "Cierra la ventana"),
            ("en", "workspace 0"), ("en", "workspace 10"), ("en", "workspace 2,0"),
            ("en", "please don't open terminal"), ("en", "open terminal\nshutdown"),
            ("en", "I said stop listening"), ("en", "dictate:"), ("en", "dictate ..."),
            ("en", "terminal"), ("en", ""), ("ru", "три"),
        ):
            with self.subTest(text=text):
                self.assertIsNone(actions.parse(text, lang))
                self.assertFalse(actions.is_stop(text, lang))

    @patch("actions.subprocess")
    def test_dictation_is_only_copied_as_input(self, process):
        payload = "--clear $(touch file) Привет, World! 42."
        action = actions.parse(f"ДИКТОВКА: {payload}", "ru")
        self.assertEqual(action, {"action": "dictate", "value": payload})
        argv = actions.prepare(action)
        self.assertEqual(argv, ["wl-copy", "--type", "text/plain;charset=utf-8"])
        process.run.assert_not_called()
        actions.execute(action)
        process.run.assert_called_once_with(argv, input=payload.encode(), check=True,
                                            timeout=5, stdout=process.DEVNULL)
        process.Popen.assert_not_called()
        self.assertFalse(actions.is_stop("dictate stop listening", "en"))

    @patch("actions.subprocess")
    def test_untrusted_action_cannot_run_an_arbitrary_command(self, process):
        for action in (
            {"action": "launch", "value": "bash"},
            {"action": "focus", "value": "left,killclient"},
            {"action": "workspace", "value": True},
            {"action": "workspace", "value": 1.0},
            {"action": "workspace", "value": ["1"]},
            {"action": "dictate", "value": ""},
            {"action": "killclient"}, {"action": "lock"}, {},
        ):
            with self.subTest(action=action), self.assertRaises(ValueError):
                actions.execute(action)
        self.assertFalse(process.mock_calls)

    @patch("actions.subprocess")
    def test_interactive_commands_do_not_block(self, process):
        for text, argv in (("open browser", ["omvoid-launch-browser"]),
                           ("take a screenshot", ["omvoid-cmd-screenshot"])):
            actions.execute(actions.parse(text, "en"))
            self.assertEqual(process.Popen.call_args.args, (argv,))
            self.assertTrue(process.Popen.call_args.kwargs["start_new_session"])
            self.assertFalse(process.Popen.call_args.kwargs.get("shell"))
        process.run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
