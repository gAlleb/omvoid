"""Test user consent at each boundary without any program, network or audio access."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from brains import ask
import menu
import session
import settings
import tasks


class VoiceTasks(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.cfg = settings.resolve(dict(language="en", mode="hybrid", brain="codex"))
        self.display = Mock()
        self.answer = self.enterContext(patch("brains.ask"))
        self.choose = self.enterContext(patch("review.choose_folder", return_value=self.root))
        self.review = self.enterContext(patch("review.review", return_value=True))
        self.locked = self.enterContext(patch("session.locked", return_value=False))
        self.execute = self.enterContext(patch("actions.execute"))
        self.enterContext(patch("windows.clients", return_value=[]))
        self.enterContext(patch("desktop.applications", return_value={}))
        self.file = self.root / "main.py"
        self.file.write_text("print('one')\n")

    def task(self, name, request="Replace one with two"):
        return tasks.run(self.cfg, self.display, name, request)

    def test_cancel_folder_or_preview_keeps_all_details_local(self):
        self.choose.return_value = None
        self.assertIsNone(self.task("project"))
        self.choose.return_value = self.root
        self.review.return_value = False
        self.assertIsNone(self.task("code"))
        self.answer.assert_not_called()

    def test_builtin_rejects_oversized_files_and_indexes_before_review(self):
        self.cfg.update(mode="local", brain="builtin")
        self.file.write_text("я" * 2000)
        for task in ("code", "project"):
            with self.assertRaisesRegex(RuntimeError, "smaller folder"):
                self.task(task)
        with patch("project.inventory", return_value=[f"source_{n}.py" for n in range(250)]):
            with self.assertRaisesRegex(RuntimeError, "smaller folder"):
                self.task("project")
        self.review.assert_not_called()
        self.answer.assert_not_called()

    def test_project_names_and_content_are_approved_separately(self):
        for n in range(7):
            (self.root / f"{n}.py").write_text("# other")
        self.answer.side_effect = ['["main.py"]', "It prints one."]
        self.review.side_effect = [True, True, False]
        self.assertEqual(self.task("project", "What does main print?"), "It prints one.")
        self.assertEqual([c.kwargs["kind"] for c in self.review.call_args_list], ["files", "files", "preview"])
        first, second = self.answer.call_args_list
        self.assertNotIn("print('one')", first.args[0])
        self.assertIn("main.py", json.loads(first.args[0])["paths"])
        self.assertEqual(json.loads(second.args[0])["files"], {"main.py": "print('one')\n"})
        self.assertNotIn(str(self.root), second.args[0])
        self.assertNotIn("# other", second.args[0])
        self.assertIsNone(self.review.call_args.args[4])
        self.assertEqual(self.file.read_text(), "print('one')\n")

    def test_changes_need_an_explicit_decision_after_the_diff(self):
        self.answer.return_value = '[{"path":"main.py","old":"one","new":"two"}]'
        self.review.side_effect = [True, False, True, True]
        self.assertIsNone(self.task("code"))
        self.assertEqual(self.file.read_text(), "print('one')\n")
        self.assertEqual([c.kwargs["kind"] for c in self.review.call_args_list], ["files", "edits"])
        self.assertTrue(self.review.call_args.kwargs["diff"])
        self.assertIn("+print('two')", self.review.call_args.args[3])
        self.assertEqual(self.task("code"), "Changes applied")
        self.assertEqual(self.file.read_text(), "print('two')\n")
        self.execute.assert_not_called()

    def test_mode_and_lock_prevent_unexpected_disclosure(self):
        self.cfg["mode"] = "local"
        with self.assertRaises(RuntimeError):
            self.task("project")
        self.choose.assert_not_called()
        self.cfg["mode"] = "hybrid"
        self.locked.return_value = True
        self.assertIsNone(self.task("code"))
        self.answer.assert_not_called()

    def test_untrusted_answer_cannot_execute(self):
        for raw in ("not JSON", "[]", '{"command":"rm"}', '["volume.up"]', '["../outside.py"]'):
            self.answer.return_value = raw
            with self.subTest(raw=raw), self.assertRaises(RuntimeError):
                self.task("code")
        self.assertEqual(self.file.read_text(), "print('one')\n")
        self.execute.assert_not_called()

    def test_multiple_local_commands_avoid_ai_and_still_get_reviewed(self):
        cases = [
            ("en", "Go to workspace three, open the browser and lower the volume."),
            ("ru", "Перейди на третий стол, открой браузер и сделай тише"),
            ("de", "Wechsle zu Desktop drei, öffne den Browser und mach leiser"),
            ("es", "Ve al escritorio tres, abre el navegador y baja el volumen"),
        ]
        for lang, text in cases:
            cfg = {**self.cfg, "language": lang, "brain": "off", "mode": "local"}
            result = session.route(text, cfg)
            self.assertEqual(result["route"], "plan")
            self.assertEqual([s["action"] for s in result["steps"]], ["workspace", "launch", "volume"])
            self.review.return_value = False
            self.assertIsNone(tasks.run(cfg, self.display, "plan", text))
            self.execute.assert_not_called()
        self.review.return_value = True
        self.task("plan", cases[0][1])
        self.assertEqual(self.execute.call_count, 3)
        self.answer.assert_not_called()

    def test_no_execution_of_partial_or_negated_plans(self):
        for text in ("Open the browser and don't open files", "Open terminal and delete a folder",
                     "Open files and dictate Hello", "Don't open browser and open terminal"):
            self.assertEqual(session.route(text, self.cfg)["route"], "unknown")
        self.answer.assert_not_called()
        self.execute.assert_not_called()

    def test_conversation_and_screen_answers_remain_inert(self):
        with patch("session.Answer") as job, patch("session.Speech") as speech, patch("session.time.sleep"):
            speech.return_value.listen.return_value.result.return_value = ("What should I do?", False)
            job.return_value.result.return_value = '["launch.browser"]'
            session.conversation({**self.cfg, "speak": False}, self.display, True, None)
            session.conversation({**self.cfg, "speak": False}, self.display, True, b"image")
            self.execute.assert_not_called()
            self.review.assert_not_called()

    def test_navigation_in_every_language_and_task_cancellation(self):
        self.enterContext(patch("models.installed", return_value=True))
        self.enterContext(patch("session.active", return_value={}))
        for language in settings.LANGUAGES:
            for task in ("plan", "project", "code", "screen"):
                run = Mock(return_value=None)
                with patch("menu.dialog", side_effect=["tasks", task]) as dialog:
                    menu.menu({**self.cfg, "language": language}, Mock(), run)
                self.assertIn("tasks", dialog.call_args_list[0].args[2])
                self.assertIn(task, dialog.call_args.args[2])
                run.assert_called_once_with(task)
        with patch("menu.dialog", side_effect=["tasks", None, None]) as dialog:
            run = Mock()
            menu.menu({**self.cfg, "mode": "cloud"}, Mock(), run)
            self.assertNotIn("plan", dialog.call_args_list[1].args[2])
            run.assert_not_called()

    def test_only_a_single_complete_json_fence_is_unwrapped(self):
        fence = '```json\n["workspace.2"]\n```'
        with patch("brains._cli", return_value=fence) as call:
            self.assertEqual(ask("hi", self.cfg, []), fence)
            self.assertEqual(ask("hi", self.cfg, [], task="plan"), '["workspace.2"]')
            call.return_value = fence + "\nSomething else"
            self.assertEqual(ask("hi", self.cfg, [], task="plan"), call.return_value)


if __name__ == "__main__":
    unittest.main()
