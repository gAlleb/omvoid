"""Countdown integration runs only against a private fake notification command."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import actions


class Timers(unittest.TestCase):
    def test_duration_and_name(self):
        for lang, text, seconds, name in (
            ("ru", "Поставь таймер на 10 минут", 600, ""),
            ("ru", "Таймер на двадцать одну минуту с именем чай", 1260, "чай"),
            ("en", "Set a timer for an hour and thirty minutes named pizza", 5400, "pizza"),
            ("en", "Set a five-minute timer", 300, ""),
            ("de", "Starte einen Timer für fünf Minuten und zehn Sekunden", 310, ""),
            ("es", "Pon un temporizador de treinta y cinco minutos llamado arroz", 2100, "arroz"),
            ("es", "Temporizador de 24h", 86400, ""),
        ):
            with self.subTest(text=text):
                result = dict(action="timer", value=seconds, language=lang)
                if name:
                    result["name"] = name
                self.assertEqual(actions.parse(text, lang), result)
                self.assertEqual(actions.prepare(result)[-3:], [lang, str(seconds), name])

    def test_cancellation_and_boundaries(self):
        self.assertEqual(actions.parse("Отмени таймер", "ru"), dict(action="cancel_timer", value="last", language="ru"))
        self.assertEqual(actions.parse("Stoppe alle Timer", "de"), dict(action="cancel_timer", value="all", language="de"))
        self.assertEqual(actions.parse("Cancel timer called tea", "en"),
                         dict(action="cancel_timer", value="named", name="tea", language="en"))
        for text in ("Set a timer for -1 seconds", "Timer 0 seconds", "Timer 24 hours and 1 second",
                     "Timer 1.5 hours", "Timer 5 minutes and open browser", "Timer 3 minutes called ../foo",
                     "Cancel timer and reboot", "Cancel timer --help", "Don't cancel my timer",
                     "Set a timer for five", "What is a timer for ten minutes?"):
            with self.subTest(text=text):
                self.assertIsNone(actions.parse(text, "en", fixed_only=True))
        for kwargs in (dict(value=0), dict(value=86401), dict(value=True), dict(value=10, name="../log")):
            with self.assertRaises(ValueError):
                actions.prepare(dict(action="timer", language="ru", **kwargs))

    def test_workers_survive_launcher_and_cancel_by_private_channel(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        timers = tmp / "omvoid/voice/timers"
        log = tmp / "log"
        notify = tmp / "notify-send"
        notify.write_text('#!/bin/sh\nprintf "%s\\n" "$@" >> "$LOG"\n')
        notify.chmod(0o700)
        env = dict(HOME=str(tmp), XDG_RUNTIME_DIR=str(tmp), PATH=str(tmp), LOG=str(log))

        def run(text, expected=0):
            cmd = actions.prepare(actions.parse(text, "en"))
            proc = subprocess.run(cmd, env=env, capture_output=True, timeout=4)
            self.assertEqual(proc.returncode, expected, proc.stderr)

        run("Cancel timer", 3)
        try:
            run("Timer 8 seconds called tea")
            run("Timer 8 seconds called rice")
            run("Timer 8 seconds called oven")
            self.assertEqual(len(list(timers.glob("*.fifo"))), 3)
            run("Cancel timer rice")
            run("Cancel timer")
            self.assertEqual(len(list(timers.glob("*-tea.fifo"))), 1)
            self.assertEqual(len(list(timers.glob("*.fifo"))), 1)
            regular = timers / "123-test.fifo"
            regular.write_text("unchanged")
            os.mkfifo(timers / "456-stale.fifo")
            (timers / "789-link.fifo").symlink_to(regular)
            run("Cancel all timers")
            self.assertEqual(regular.read_text(), "unchanged")
            self.assertFalse((timers / "456-stale.fifo").exists())
            self.assertFalse(log.exists())
            run("Timer 1 second called lunch")
            until = time.monotonic() + 3
            while any(timers.glob("*-lunch.fifo")) and time.monotonic() < until:
                time.sleep(0.02)
            self.assertEqual(log.read_text().splitlines()[-2:], ["Time’s up!", "lunch"])
        finally:
            if any(p.is_fifo() for p in timers.glob("*.fifo")):
                run("Cancel all timers")


if __name__ == "__main__":
    unittest.main()
