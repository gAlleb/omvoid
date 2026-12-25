"""Local arithmetic and verified calculator turns need no real desktop here."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import calculator
import settings
import workspace


class Calculator(unittest.TestCase):
    def setUp(self):
        self.desk = workspace.Desktop()
        self.window = [7, 42, "org.gnome.Calculator", "token"]
        self.cfg = settings.resolve(dict(language="ru", confirmations=False))
        self.enterContext(patch("session.locked", return_value=False))
        self.gui = self.enterContext(patch("automation.Task.gui", return_value=True))
        self.copy = self.enterContext(patch("actions.execute"))
        self.enterContext(patch("review._gtk", side_effect=AssertionError))

    def ask(self, phrase):
        step = calculator.request(phrase, self.cfg, self.desk)
        if step and step["route"] == "command":
            return calculator.run(self.cfg, self.desk, step, None)
        return step

    def test_local_chain_is_independent_of_desktop_and_provider(self):
        self.assertEqual(self.ask("Агент, умножь 127 на 34"), "4318")
        self.assertEqual(self.ask("Сколько будет 127 умножить на 34?"), "4318")
        self.assertEqual(self.ask("Прибавь к результату 500"), "4818")
        self.assertEqual(self.ask("Вычти 18"), "4800")
        self.assertEqual(self.ask("Раздели его на 2"), "2400")
        self.assertEqual(self.ask("Плюс четыре"), "2404")
        self.cfg.update(language="en", reply_language="en", mode="hybrid", brain="codex")
        self.assertEqual(self.ask("Now multiply twenty-five by two"), "50")
        self.assertEqual(self.ask("Subtract 5 from it"), "45")
        self.assertEqual(self.ask("Add 3.5 to the result"), "48.5")
        self.assertEqual(self.ask("Divide by zero")["text"], "You can't divide by zero.")
        self.assertFalse(calculator.result(self.desk))
        self.gui.assert_not_called()

    def test_verified_display_copy_and_close(self):
        calculator.opened(self.desk, self.window)
        self.assertEqual(self.ask("Теперь умножь 127 на 34"), "4318")
        self.gui.assert_called_with("calculate", self.window, "solve", "", "127*34", "4318")
        self.assertEqual(self.ask("Прибавь 500"), "4818")
        with patch("computer._clipboard", return_value="4818"):
            self.ask("Скопируй результат")
        self.gui.assert_called_with("calculate", self.window, "copy", "4818", None, "4818")
        self.copy.assert_called_once_with(dict(action="dictate", value="4818"))
        self.ask("Закрой его")
        self.gui.assert_called_with("calculate", self.window, "close", "4818", None, "4818")
        self.assertEqual(calculator.result(self.desk), "4818")
        self.assertIsNone(self.ask("Закрой его"))
        self.desk.close()
        self.assertFalse(calculator.result(self.desk))

    def test_declined_and_expired_actions_never_target_another_window(self):
        with patch("calculator.time.monotonic", side_effect=AssertionError):
            self.assertFalse(calculator.result(self.desk))
        calculator.opened(self.desk, self.window)
        self.cfg.update(confirmations=True, voice_confirm=True)
        with patch("review.review", return_value=False) as review:
            for phrase, kind in (("Умножь 3 на 4", ("fill", "press")), ("Закрой калькулятор", "close")):
                self.assertIsNone(self.ask(phrase))
                self.assertEqual(review.call_args.kwargs["kind"], kind)
        with patch("calculator.time.monotonic", return_value=self.desk.calculation[0]):
            self.assertEqual(self.ask("Закрой его")["route"], "info")
            self.assertEqual(self.ask("Скопируй результат")["route"], "info")
        self.gui.assert_not_called()
        self.copy.assert_not_called()

    def test_cloud_negative_and_ambiguous_commands_do_nothing(self):
        calculator.opened(self.desk, self.window)
        for phrase in ("Не закрой калькулятор", "Закрой его?", "Умножь 2 на 3 и открой терминал",
                       "Умножь на 5", "Введи текст умножь 2 на 3"):
            self.assertIsNone(self.ask(phrase))
        for options in (dict(mode="cloud"), dict(mode="local", remote_stt=True)):
            self.cfg.update(options)
            for phrase in ("Умножь 3 на 4", "Закрой его", "Скопируй результат"):
                self.assertIsNone(self.ask(phrase))
        self.gui.assert_not_called()
        self.copy.assert_not_called()

    def test_changed_display_suppresses_copy_close_and_stale_result(self):
        for phrase in ("Скопируй результат", "Закрой его"):
            calculator.opened(self.desk, self.window)
            self.ask("Умножь 3 на 4")
            with patch("automation.Task.gui", side_effect=RuntimeError("changed")), self.assertRaises(RuntimeError):
                self.ask(phrase)
            self.assertFalse(calculator.result(self.desk))
        self.copy.assert_not_called()
        api = Mock()
        api.Text.get_text.return_value = "13"
        with patch("gui._focused", return_value=dict(title="Calculator")), \
                patch("computer._api", return_value=(api, OSError)), patch("computer._usable", return_value=True), \
                patch("computer._snapshot", return_value=((self.window,), [("field", "", Mock())], [])), \
                patch("windows.dispatch") as dispatch, self.assertRaises(RuntimeError):
            calculator.display(self.cfg, self.window, "close", "12", None, "12")
        dispatch.assert_not_called()
