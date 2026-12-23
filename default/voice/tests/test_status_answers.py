"""Status answers need no desktop, speech model, network or battery hardware."""

from datetime import datetime
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import session
import settings
import status_answers as status


class StatusAnswers(unittest.TestCase):
    @patch("status_answers.datetime")
    def test_date_uses_the_reply_language_without_system_locales(self, clock):
        clock.now.return_value = datetime(2026, 1, 3)
        for lang, text, target, result in (
            ("ru", "Какое сегодня число?", "en", "Today is Saturday, January 3, 2026."),
            ("en", "What’s today’s date?", "ru", "Сегодня суббота, 3 января 2026 года."),
            ("de", "Welcher Tag ist heute?", "es", "Hoy es sábado, 3 de enero de 2026."),
            ("es", "¿Qué fecha es hoy?", "de", "Heute ist Samstag, der 3. Januar 2026."),
        ):
            self.assertEqual(status.reply(text, lang, target), result)

    def test_two_operand_arithmetic_only(self):
        for lang, text, target, result in (
            ("ru", "Сколько будет два плюс два?", "auto", "4"),
            ("ru", "Вычисли 3,5 умножить на 4", "en", "14"),
            ("ru", "Сколько будет 10 разделить на ноль?", "auto", "На ноль делить нельзя."),
            ("en", "What's twenty-five minus thirty?", "auto", "-5"),
            ("en", "What is 12.5 times 3?", "ru", "37,5"),
            ("de", "Was ist acht geteilt durch fünf?", "auto", "1,6"),
            ("es", "¿Cuánto es treinta y cinco más cinco?", "auto", "40"),
            ("es", "¿Cuánto es 3×7?", "auto", "21"),
            ("en", "0.1+0.2", "auto", "0.3"),
        ):
            with self.subTest(text=text):
                self.assertEqual(status.reply(text, lang, target), result)
        for text in ("What is the date of Christmas?", "2+2+2", "What is 4+5 and open browser?",
                     "What is __import__('os')?", "3**3", "What is 3+", "twenty-five", "2e8/100"):
            self.assertIsNone(status.reply(text, "en", "auto"))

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

    @patch("status_answers.shutil.disk_usage")
    @patch("status_answers._MEMINFO")
    def test_free_space_precedes_model_routing(self, info, usage):
        info.read_text.return_value = "MemFree: 1 kB\nMemAvailable: 2621440 kB\n"
        usage.return_value.free = 12 * 2**30
        self.enterContext(patch("routing.decide", side_effect=AssertionError("unexpected AI routing")))
        for language, memory, disk in (
            ("ru", "Сколько осталось оперативной памяти?", "Сколько осталось места на диске?"),
            ("ru", "А сколько оперативной памяти осталось?", "Скажи, сколько на диске осталось места?"),
            ("ru", "Скажи, сколько у меня сейчас свободно ОЗУ?", "А сколько осталось свободного места?"),
            ("en", "How much RAM do I have left?", "How much space is left on the disk?"),
            ("de", "Wie viel Arbeitsspeicher ist noch verfügbar?", "Wie viel Platz habe ich noch auf der Festplatte?"),
            ("es", "¿Cuánta memoria RAM me queda?", "¿Cuánto espacio libre queda en el disco?"),
        ):
            cfg = settings.resolve(dict(language=language, reply_language="en", mode="hybrid", brain="codex", router=True))
            for text, expected in ((memory, "2.5 GiB of RAM"), (disk, "12.0 GiB free")):
                with self.subTest(text=text):
                    result = session.route(text, cfg, classify=True)
                    self.assertEqual(result["route"], "info")
                    self.assertIn(expected, result["text"])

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
            for key, value in (("status", "Charging"), ("current_now", "200"), ("charge_now", "700"), ("charge_full", "1000")):
                (device / key).write_text(value)
            self.assertIn("заряжается, ≈ 1:30", status.reply("Заряд батареи", "ru", "ru"))
            (device / "current_now").write_text("0")
            self.assertNotIn("≈", status.reply("Заряд батареи", "ru", "ru"))

    def test_visible_process_rss_and_cpu_use_two_samples_not_lifetime_ticks(self):
        proc = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(status, "_PROC", proc))
        self.enterContext(patch("status_answers.os.sysconf", return_value=4096))

        def sample(after):
            (proc / "stat").write_text(f"cpu  {100 + 60*after} 0 0 {100 + 40*after} 0 0 0 0 80 0\n")
            for pid, name, ticks, start, rss in ((1, "a) big", 5000, 10, 512), (2, "busy", 20*after, 20, 10),
                                                (3, "reused", 300*after, 30 + after, 1)):
                (proc / str(pid)).mkdir(exist_ok=True)
                fields = ["S"] + [0] * 21
                fields[12], fields[19], fields[21] = ticks, start, rss
                (proc / str(pid) / "stat").write_text(f"{pid} ({name}) " + " ".join(map(str, fields)))

        sample(0)
        self.assertIn("a) big — 2 МиБ", status.reply("Какой процесс занял больше всего памяти?", "ru", "ru"))
        with patch("status_answers.time.sleep", side_effect=lambda _: sample(1)):
            result = status.reply("Почему у меня сейчас так сильно загружен процессор?", "ru", "en")
            self.assertIn("60%", result)
            self.assertIn("busy.", result)
            self.assertEqual(status.reply("What's using the most CPU?", "en", "ru"), "Не удалось получить эти данные.")

    def test_runit_reports_only_unexpected_down_and_marks_inaccessible_status(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(status, "_SERVICES", root))
        for name, state in (("running", "run"), ("optional", "down"), ("failed", "down, want up")):
            (root / name / "supervise").mkdir(parents=True)
            (root / name / "supervise/stat").write_text(state + "\n")
        (root / "optional/down").touch()
        (root / "hidden").mkdir()
        result = status.reply("Какие службы runit упали?", "ru", "ru")
        self.assertIn("failed", result)
        self.assertNotIn("optional", result)
        self.assertIn("права доступа", result)
        (root / "failed/down").touch()
        self.assertNotIn("failed", status.reply("Какие службы runit упали?", "ru", "ru"))
        (root / "hidden").rmdir()
        self.assertIn("No unexpected stops", status.reply("Which runit services are down?", "en", "en"))

    @patch("status_answers._processes", return_value=[(("1", "2"), "editor", 1, 512)])
    @patch("status_answers._cpu", return_value="CPU")
    @patch("status_answers._services", return_value="runit")
    @patch("routing.decide", side_effect=AssertionError("unexpected model"))
    def test_process_and_service_questions_are_local(self, *_):
        for lang, rss, cpu, services in (
            ("ru", "Какой процесс занял больше всего памяти?", "Почему у меня сейчас так сильно загружен процессор?",
             "Какие службы runit упали?"),
            ("en", "Which process is using the most memory?", "Why is my CPU usage so high?", "Which runit services are down?"),
            ("de", "Welcher Prozess verbraucht am meisten RAM?", "Warum ist meine CPU so stark ausgelastet?",
             "Welche runit-Dienste sind ausgefallen?"),
            ("es", "¿Qué proceso consume más memoria?", "¿Qué proceso usa más CPU?", "¿Qué servicios de runit están caídos?"),
        ):
            cfg = settings.resolve(dict(language=lang, mode="hybrid", brain="codex", router=True))
            for text, expected in ((rss, "editor"), (cpu, "CPU"), (services, "runit")):
                with self.subTest(text=text):
                    result = session.route(text, cfg, classify=True)
                    self.assertEqual(result["route"], "info")
                    self.assertIn(expected, result["text"])
        for text in ("Что грузит процессор на сервере?", "Какие службы runit упали и как их поднять?"):
            self.assertIsNone(status.reply(text, "ru", "ru"))

    @patch("status_answers._battery")
    @patch("status_answers.shutil.disk_usage")
    @patch("status_answers._MEMINFO")
    def test_unrelated_speech_does_not_query_the_machine(self, info, usage, battery):
        for text in ("Скажи, сколько места на диске, и открой браузер", "Диктовка: заряд батареи", "What time is it?", "",
                     "Как освободить место на диске?", "Сколько оперативной памяти установлено?",
                     "Сколько осталось памяти на телефоне?", "А сколько места осталось на внешнем диске?"):
            self.assertIsNone(status.reply(text, "ru", "ru"))
        self.assertIsNone(status.reply("How much RAM is free on my server?", "en", "en"))
        info.read_text.assert_not_called()
        usage.assert_not_called()
        battery.assert_not_called()


if __name__ == "__main__":
    unittest.main()
