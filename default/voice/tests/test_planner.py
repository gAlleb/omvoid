"""Exercise both reviews without a real provider, desktop or compositor."""

import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import planner


class DesktopPlan(unittest.TestCase):
    def setUp(self):
        self.apps = self.enterContext(patch("planner.desktop.applications", return_value={
            "org.example.paint.desktop": "Paint",
        }))
        self.clients = self.enterContext(patch("planner.windows.clients", return_value=[
            {"id": 98451, "appid": "Chat", "title": "Private conversation"},
            {"id": 4, "appid": "Editor"}, {"id": 5, "appid": "editor"},
        ]))
        self.execute = self.enterContext(patch("planner.actions.execute"))
        self.confirm = Mock(return_value=True)
        self.request = Mock(return_value='["workspace.3","app.1","window.1"]')

    def plan(self, text="На третий стол, открой Paint и вернись в Chat", lang="ru"):
        return planner.run({"language": lang}, text, self.confirm, self.request)

    def test_exact_review_before_provider_then_before_execution(self):
        order = Mock()
        for name in ("confirm", "request", "execute"):
            order.attach_mock(getattr(self, name), name)
        self.assertTrue(self.plan())
        self.assertEqual([c[0] for c in order.mock_calls],
                         ["confirm", "request", "confirm", "execute", "execute", "execute"])
        instructions, payload = self.request.call_args.args
        review, plan = self.confirm.call_args_list
        self.assertEqual(review.kwargs, {"apply": False})
        preview, prompt = review.args[0].split("\n\n")
        self.assertEqual(json.loads(preview), payload)
        self.assertEqual(prompt, instructions)
        self.assertEqual(payload["apps"], {"app.1": "Paint"})
        self.assertEqual(payload["windows"], {"window.1": "Chat"})
        for secret in ("conversation", "98451", ".desktop", "screenshot", "dictate", "mmsg"):
            self.assertNotIn(secret, preview)
        self.assertEqual(plan, call("1. Рабочий стол 3\n2. Открой Paint (org.example.paint.desktop)"
                                    "\n3. Переключись на Chat", apply=True))
        self.assertEqual(self.execute.call_args_list, [
            call({"action": "workspace", "value": 3}),
            call({"action": "app", "value": "org.example.paint.desktop", "name": "Paint"}),
            call({"action": "window", "value": 98451, "name": "Chat"}),
        ])

    def test_user_can_cancel_either_review(self):
        self.confirm.side_effect = [False, True, False]
        self.assertFalse(self.plan())
        self.request.assert_not_called()
        self.assertFalse(self.plan())
        self.request.assert_called_once()
        self.execute.assert_not_called()

    def test_reject_whole_plan_before_any_effect(self):
        for reply in (None, "", "not JSON", "null", "[]", "{}", '["overview"] trailing',
                      '["workspace.1",false]', '[{"action":"overview"}]', '[["overview"]]',
                      '["workspace.3","app.2"]', '["window.2"]', '["window.98451"]', '["app.01"]',
                      '["launch.terminal","screenshot"]', '["dictate"]', '["close"]', '["sh -c true"]',
                      '["volume.up","media.pause","focus.next","workspace.3","overview","volume.down"]'):
            self.request.return_value = reply
            with self.subTest(reply=reply), self.assertRaises(RuntimeError):
                self.plan()
        self.assertTrue(all(not c.kwargs["apply"] for c in self.confirm.call_args_list))
        self.execute.assert_not_called()

    def test_no_side_effects_if_last_target_disappears_or_changes(self):
        self.clients.side_effect = [self.clients.return_value, [{"id": 6, "appid": "Chat"}]]
        with self.assertRaises(RuntimeError):
            self.plan()
        self.clients.side_effect = None
        self.apps.side_effect = [self.apps.return_value, {"org.example.paint.desktop": "Different"}]
        with self.assertRaises(RuntimeError):
            self.plan()
        self.execute.assert_not_called()

    def test_local_percentage_and_app_plan(self):
        steps = planner.local_steps("Pon el volumen al treinta y cinco por ciento y brillo al 70%", "es")
        self.assertEqual(steps, [dict(action="volume", value=35), dict(action="brightness", value=70)])
        steps.append(dict(action="app", value="org.example.paint.desktop", name="Paint"))
        self.assertTrue(planner.execute({"language": "es"}, steps, self.confirm))
        self.assertIn("Volumen 35%\n2. Brillo 70%", self.confirm.call_args.args[0])
        self.assertEqual(self.execute.call_args_list, [call(step) for step in steps])
        self.assertEqual(planner.local_steps("open browser and set volume to 120%", "en"), [])

    def test_reordering_never_retargets_approved_steps(self):
        self.apps.side_effect = [self.apps.return_value, {"a.desktop": "Other", **self.apps.return_value}]
        self.request.return_value = '["app.1"]'
        self.assertTrue(self.plan())
        self.execute.assert_called_once_with({"action": "app", "value": "org.example.paint.desktop",
                                             "name": "Paint"})

    def test_all_command_labels_in_every_language(self):
        self.request.return_value = '["workspace.3","launch.browser","volume.down","media.pause","overview"]'
        for lang, text, label in (
            ("ru", "На третий стол, открой браузер и сделай тише", "Рабочий стол 3"),
            ("en", "Go to workspace three, open the browser and lower the volume", "Workspace 3"),
            ("de", "Wechsle zu Desktop drei, öffne den Browser und mach leiser", "Arbeitsfläche 3"),
            ("es", "Ve al escritorio tres, abre el navegador y baja el volumen", "Escritorio 3"),
        ):
            with self.subTest(language=lang):
                self.assertTrue(self.plan(text, lang))
                self.assertIn(label, self.confirm.call_args.args[0])
                self.assertEqual(self.request.call_args.args[1]["request"], text)
                for key, step in planner._choices().items():
                    self.assertTrue(planner._label(lang, key, step))

    def test_execution_failure_stops_without_retry(self):
        self.execute.side_effect = OSError("Target unavailable")
        with self.assertRaises(OSError):
            self.plan()
        self.execute.assert_called_once_with({"action": "workspace", "value": 3})

    def test_empty_task_never_contacts_provider(self):
        for text in ("", "  ", None, "test\0hidden"):
            with self.assertRaises(RuntimeError):
                self.plan(text)
        self.confirm.assert_not_called()
        self.request.assert_not_called()
        self.execute.assert_not_called()


if __name__ == "__main__":
    unittest.main()
