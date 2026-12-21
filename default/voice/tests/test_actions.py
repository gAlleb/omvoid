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
        for lang in ("en", "ru", "de", "es"):
            *examples, stop = actions.examples(lang)
            self.assertTrue(actions.is_stop(stop, lang))
            self.assertIsNone(actions.parse(stop, lang))
            for text in examples:
                with self.subTest(lang=lang, text=text):
                    self.assertFalse(actions.is_stop(text, lang))
                    self.assertTrue(actions.prepare(actions.parse(text, lang)))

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
