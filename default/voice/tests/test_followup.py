"""Workspace continuations must never infer an action from unrelated speech."""

from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import actions
import session
import settings


class WorkspaceFollowup(unittest.TestCase):
    def test_numbers_and_ordinals_only_in_the_active_language(self):
        for lang, text, number in (
            ("en", "Now five.", 5), ("en", "Sixth", 6), ("en", "Now, the 8th!", 8),
            ("ru", "А теперь на третий", 3), ("ru", "ЧЕТВЕРТЫЙ.", 4), ("ru", "На 7-й", 7),
            ("de", "Jetzt fünf", 5), ("de", "Zur dritten", 3), ("de", "Jetzt zum 2.", 2),
            ("es", "Ahora cinco", 5), ("es", "Y ahora al séptimo", 7), ("es", "¡Nueve!", 9),
        ):
            with self.subTest(text=text):
                self.assertEqual(actions.workspace_reply(text, lang),
                                 dict(route="command", action="workspace", value=number))

    def targets(self, *phrases, error=None):
        cfg = settings.resolve(dict(language="en", mode="hybrid", brain="codex", speak=False))
        with patch("session.locked", return_value=False), patch("session.Speech") as engine, \
                patch("session.Answer", side_effect=AssertionError("unexpected provider")), \
                patch("actions.execute", side_effect=error) as execute:
            turns = [Mock(**{"result.return_value": (text, False)}) for text in phrases]
            engine.return_value.listen.side_effect = [*turns, None]
            session.conversation(cfg, Mock(), False, None)
            return [c.args[0]["value"] for c in execute.call_args_list]

    def test_only_a_successful_change_arms_the_next_turn(self):
        self.assertEqual(self.targets("5", "Workspace two", "3", "Now five", "Six?", "8"), [2, 3, 5])
        self.assertEqual(self.targets("Workspace two", "5", error=OSError()), [2])
        self.assertEqual(self.targets("Workspace two", "Open terminal", "3"), [2, "terminal"])
        with patch("session.time.monotonic", side_effect=[100, 100, 108]):
            self.assertEqual(self.targets("Workspace two", "3"), [2])

    def test_ambiguous_or_unrelated_speech_ends_the_context(self):
        for lang, examples in (
            ("en", ("Five?", "Is it five", "No, five.", "I counted five", "Five more", "now five and six",
                    "Now .5", ".5", "0", "10", "5,0", "5\n", "fünf", "cancel", "")),
            ("ru", ("А теперь на третий?", "Не на третий", "Нет, три", "Мне пять лет", "сейчас пять часов")),
            ("de", ("Jetzt nicht", "Fünf?", "Ich habe drei", "Nicht zur dritten")),
            ("es", ("¿Cinco?", "¿Ahora tres", "No al segundo", "Tengo cinco")),
        ):
            for text in examples:
                with self.subTest(text=text):
                    self.assertIsNone(actions.workspace_reply(text, lang))


if __name__ == "__main__":
    unittest.main()
