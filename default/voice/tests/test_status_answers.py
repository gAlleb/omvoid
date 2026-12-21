"""Status answers need no desktop, speech model, network or battery hardware."""

from datetime import datetime
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import status_answers as status


class StatusAnswers(unittest.TestCase):
    @patch("status_answers.datetime")
    def test_local_clock_and_independent_reply_language(self, clock):
        clock.now.return_value = datetime(2026, 1, 3, 8, 7)
        for text, language, reply_language, expected in [
            ("  КОТОРЫЙ   ЧАС?", "ru", "de", "Es ist 08:07 Uhr."),
            ("Wie spät ist es?", "de", "es", "La hora local es 08:07."),
            ("¿Qué hora es?", "es", "en", "It's 08:07."),
            ("What’s the time?", "en", "ru", "Сейчас 08:07."),
            ("Сколько времени?", "ru", "auto", "Сейчас 08:07."),
        ]:
            with self.subTest(text=text):
                self.assertEqual(status.reply(text, language, reply_language), expected)

    @patch("status_answers.shutil.disk_usage")
    def test_free_space_uses_home_volume(self, usage):
        usage.return_value.free = 3 * 2**29
        self.assertIn("1,5 ГиБ", status.reply("Сколько места на диске?", "ru", "ru"))
        usage.assert_called_once_with(Path.home())
        self.assertIn("1.5 GiB", status.reply("¿Cuánto espacio libre queda?", "es", "en"))
        usage.side_effect = OSError("private path")
        self.assertEqual(status.reply("How much space is left?", "en", "ru"), "Не удалось получить эти данные.")

    @patch("status_answers._MEMINFO")
    def test_available_memory_is_not_memfree(self, info):
        info.read_text.return_value = "MemFree: 1 kB\nMemAvailable: 2621440 kB\n"
        self.assertIn("2,5 GiB", status.reply("Wie viel RAM ist frei?", "de", "de"))
        info.read_text.return_value = "MemFree: 1234 kB\n"
        self.assertEqual(status.reply("Сколько свободной памяти?", "ru", "es"), "No pude obtener esos datos.")

    def test_battery_absence_peripherals_and_multiple_packs(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(status, "_POWER", Path(tmp)):
            for name, kind, level, scope, present in (
                ("usb", "Mains", 91, "System", 1), ("mouse", "Battery", 40, "Device", 1),
                ("absent", "Battery", 22, "System", 0), ("invalid", "Battery", 103, "System", 1),
            ):
                device = Path(tmp) / name
                device.mkdir()
                for key, value in (("type", kind), ("capacity", level), ("scope", scope), ("present", present)):
                    (device / key).write_text(str(value))
            self.assertEqual(status.reply("Заряд батареи", "ru", "de"), "Diese Daten sind nicht verfügbar.")
            for name, charge in (("BAT0", 0), ("BAT1", 75)):
                device = Path(tmp) / name
                device.mkdir()
                (device / "type").write_text("Battery\n")
                (device / "capacity").write_text(f"{charge}\n")
            self.assertIn("0%, 75%", status.reply("¿Cuánta batería queda?", "es", "ru"))

    @patch("status_answers._battery")
    @patch("status_answers.shutil.disk_usage")
    def test_unrelated_speech_does_not_query_the_machine(self, usage, battery):
        for text in ("Скажи, сколько места на диске, и открой браузер", "Диктовка: заряд батареи", "What time is it?", ""):
            self.assertIsNone(status.reply(text, "ru", "ru"))
        usage.assert_not_called()
        battery.assert_not_called()


if __name__ == "__main__":
    unittest.main()
