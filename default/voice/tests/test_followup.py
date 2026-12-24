"""Workspace continuations must never infer an action from unrelated speech."""

from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import actions
import planner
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

    def test_simple_launch_can_repeat_but_is_not_a_verified_target_for_closing(self):
        with patch("windows.manage", side_effect=AssertionError):
            self.assertEqual(self.targets("Open a new terminal", "Another one", "Close it"),
                             ["terminal", "terminal"])
        self.assertEqual(self.targets("Open a terminal", "Another one", error=OSError()), ["terminal"])
        self.assertEqual(self.targets("Open a terminal", "Volume up", "Another one"), ["terminal", "up"])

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


class PlacedWindows(unittest.TestCase):
    browser = dict(id=11, pid=15, appid="brave", foreign_toplevel_id="one", monitor="DP", tags=[8])
    terminal = dict(id=12, pid=25, appid="Alacritty", foreign_toplevel_id="two", monitor="DP", tags=[8])

    def test_move_then_return_then_close_the_same_window_instead_of_the_focused_shell(self):
        for language, phrases in (
            ("ru", ("Открой браузер на восьмом столе", "Теперь там же открой терминал",
                    "А браузер перенеси на девятый", "Верни меня обратно", "Закрой его")),
            ("en", ("Open a browser on desktop eight", "Now open a terminal there",
                    "Move the browser to the ninth workspace", "Take me back", "Close it")),
        ):
            cfg = settings.resolve(dict(language=language, mode="hybrid", brain="codex", speak=False,
                                        confirmations=False))
            moved = dict(self.browser, tags=[9])
            with self.subTest(language=language), patch("session.locked", return_value=False), \
                    patch("session.Speech") as speech, patch("session.Answer", side_effect=AssertionError), \
                    patch("review._gtk", side_effect=AssertionError), patch("windows.dispatch") as dispatch, \
                    patch("windows._mmsg", side_effect=[self.browser, moved, moved, moved]), \
                    patch("planner._workspace", side_effect=[("DP", n) for n in (1, 1, 8, 8, 8, 9, 9, 8, 8)]), \
                    patch("planner._launch", side_effect=[self.browser, self.terminal]) as launch:
                speech.return_value.listen.side_effect = [*(Mock(**{"result.return_value": (p, False)})
                                                           for p in phrases), None]
                session.conversation(cfg, Mock(), False, None)
                self.assertEqual([c.args[0]["value"] for c in launch.call_args_list], ["browser", "terminal"])
                self.assertEqual([c.args for c in dispatch.call_args_list], [
                    ("view,8,0",), ("view,8,0",), ("tag,9,0", "client,11"), ("view,8,0",),
                    ("killclient", "client,11")])

    def test_stale_replaced_moved_or_ambiguous_window_never_closes(self):
        cfg = settings.resolve(dict(language="en", confirmations=False))
        context = planner.Placement()
        item = ("browser", 8, self.browser)
        context.remember("DP", 1, [item])
        self.assertEqual(context.reply("Close it", cfg, context.until)["route"], "info")
        for changed in (dict(foreign_toplevel_id="new"), dict(pid=42), dict(tags=[7]), dict(monitor="other")):
            context = planner.Placement()
            context.remember("DP", 1, [item])
            close = context.reply("Close it", cfg, 0)
            with patch("planner._workspace", return_value=("DP", 8)), patch("session.locked", return_value=False), \
                    patch("windows._mmsg", side_effect=[self.browser, dict(self.browser, **changed)]), \
                    patch("windows.dispatch") as dispatch, self.assertRaises(RuntimeError):
                context.manage(close, cfg, None)
            dispatch.assert_not_called()
            self.assertEqual(context.reply("Close it", cfg, 0)["route"], "info")
        for tail in (("terminal", 8, self.terminal), ("browser", 8, dict(self.browser, id=22))):
            context = planner.Placement()
            context.remember("DP", 1, [item, tail])
            self.assertEqual(context.reply("Close it", cfg, 0)["route"], "info")
        context = planner.Placement()
        context.remember("DP", 1, [item])
        context.remember("DP", 8, [("browser", 8, dict(self.browser, id=22))])
        self.assertEqual(context.reply("Close it", cfg, 0)["route"], "info")

    def test_simultaneous_new_windows_never_become_an_implicit_target(self):
        windows = [dict(self.terminal, id=i, is_focused=(i == 1)) for i in [1, 2]]
        with patch("planner._workspace", return_value=("DP", 8)), patch("actions.execute"), \
                patch("windows._mmsg", side_effect=[dict(clients=[]), dict(clients=windows)]), \
                self.assertRaises(RuntimeError):
            planner._launch(dict(action="launch", value="terminal", on=8), "DP")

    def test_returning_the_user_and_returning_the_window_have_different_destinations(self):
        for language, move, back, undo in (
            ("ru", "А теперь его на шестой", "Верни меня обратно", "Верни его обратно"),
            ("en", "Now it to the sixth desktop", "Take me back", "Move it back"),
        ):
            cfg = settings.resolve(dict(language=language))
            context = planner.Placement()
            context.remember("DP", 1, [("browser", 8, self.browser)])
            moved = dict(self.browser, tags=[6])
            with self.subTest(language=language), patch("session.locked", return_value=False), \
                    patch("planner._workspace", side_effect=[("DP", n) for n in (9, 6, 6, 9, 9, 8)]), \
                    patch("windows._mmsg", side_effect=[self.browser, moved, moved, self.browser]), \
                    patch("windows.dispatch") as dispatch:
                for phrase in (move, back, undo):
                    context.manage(context.reply(phrase, cfg, 0), cfg, None)
                self.assertEqual([c.args for c in dispatch.call_args_list], [
                    ("tag,6,0", "client,11"), ("view,9,0",), ("tag,8,0", "client,11")])
                self.assertEqual(context.reply(undo, cfg, 0)["route"], "info")

    def test_there_requires_a_distinct_known_destination_and_a_unique_window(self):
        for language, move, ambiguous in (
            ("ru", "Перенеси браузер туда", "Перенеси его туда"),
            ("en", "Move the browser there", "Move it there"),
        ):
            cfg = settings.resolve(dict(language=language))
            context = planner.Placement()
            context.remember("DP", 1, [("browser", 8, self.browser)])
            self.assertEqual(context.reply(ambiguous, cfg, 0)["route"], "info")
            context.remember("DP", 8, [("terminal", 9, dict(self.terminal, tags=[9]))])
            self.assertEqual(context.reply(move, cfg, 0), dict(route="command", action="placed", value="move",
                                                              app="browser", workspace=9))
            context.remember("DP", 9, [("browser", 7, dict(self.browser, id=22, tags=[7]))])
            self.assertEqual(context.reply(move, cfg, 0)["route"], "info")

    def test_only_complete_followups_continue_a_verified_launch(self):
        for language, phrase in (("en", "Open another one"), ("ru", "А теперь ещё один"),
                                 ("ru", "На том же рабочем столе открой терминал"), ("ru", "Открой там же терминал"),
                                 ("en", "Open the terminal on the same workspace")):
            context = planner.Placement()
            context.remember("DP", 1, [("terminal", 8, self.terminal)])
            result = context.reply(phrase, dict(language=language), 0)
            self.assertEqual(result["steps"][-1], dict(action="launch", value="terminal", on=8))
        for language, phrase in (("ru", "А теперь сделай так же на девятом"),
                                 ("en", "Do the same on workspace nine")):
            context = planner.Placement()
            context.remember("DP", 1, [("terminal", 8, self.terminal)])
            result = context.reply(phrase, dict(language=language), 0)
            self.assertEqual(result["steps"][-1], dict(action="launch", value="terminal", on=9))
        for text in ("Close it?", "Don't close it", "Now do not launch anything there", "Open a terminal there and quit",
                     "Don't move it there", "Move it back", "It to the sixth desktop?", "It to six and seven"):
            context = planner.Placement()
            context.remember("DP", 1, [("browser", 8, self.browser)])
            result = context.reply(text, dict(language="en"), 0)
            self.assertTrue(result is None or result["route"] == "info")
            self.assertEqual(context.reply("Close it", dict(language="en"), 0)["route"], "info")

    def test_polite_workspace_requests_do_not_need_a_project_or_a_model(self):
        for lang, phrase in (
            ("ru", "Давай на восьмом столе откроем новый терминал"),
            ("ru", "А теперь открой на восьмом рабочем столе терминал"),
            ("ru", "Открой на восьмом столе окно терминала, пожалуйста."),
            ("en", "Now open up a terminal on workspace eight."),
            ("en", "Could you please open a new terminal on workspace eight?"),
            ("en", "Open a terminal window on desktop eight, please."),
        ):
            cfg = settings.resolve(dict(language=lang, mode="local", brain="off"))
            self.assertEqual(session.route(phrase, cfg), dict(route="plan", steps=[
                dict(action="workspace", value=8), dict(action="launch", value="terminal", on=8)]), phrase)


if __name__ == "__main__":
    unittest.main()
