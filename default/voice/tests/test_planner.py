"""Exercise both reviews without a real provider, desktop or compositor."""

import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import planner
import session
import settings
import tasks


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

    def test_targeted_web_plans_are_local_and_keep_the_entire_query(self):
        for lang, text, query in (
            ("ru", "Открой браузер на рабочем столе 8 и найди документацию по Манго", "документацию по Манго"),
            ("ru", "Открой браузер на восьмом рабочем столе и найди документацию по Манго", "документацию по Манго"),
            ("ru", "Перейди на восьмой стол и найди в интернете документацию по MangoWC", "документацию по MangoWC"),
            ("en", "Open the browser on workspace eight and search for MangoWC documentation", "MangoWC documentation"),
            ("de", "Öffne den Browser auf Arbeitsfläche acht und suche bei Google nach MangoWC", "MangoWC"),
            ("es", "Abre el navegador en el escritorio ocho y busca en Google documentación de MangoWC",
             "documentación de MangoWC"),
        ):
            cfg = settings.resolve(dict(language=lang, mode="hybrid", brain="codex", router=True))
            with self.subTest(text=text), patch("routing.decide", side_effect=AssertionError):
                self.assertEqual(session.route(text, cfg, classify=True), dict(route="plan", steps=[
                    dict(action="workspace", value=8), dict(action="web", value="google", query=query, on=8)]))
        self.assertEqual(planner.local_steps("Open the browser and open example.org/Docs", "en", multiple=True),
                         [dict(action="web", value="site", query="example.org/Docs")])
        self.assertNotIn("web", {s["action"] for s in planner._choices().values()})

    def test_no_partial_web_or_destination_plan(self):
        for lang, text in (
            ("ru", "Открой браузер на десятом рабочем столе"),
            ("ru", "Открой браузер на восьмом столе и не ищи эту страницу"),
            ("ru", "Открой браузер и найди в почте секрет"),
            ("en", "Open the browser on workspace 11 and find Mango"),
            ("en", "Open the browser and search for Mango then delete files"),
            ("en", "Open terminal on workspace eight and dictate my password"),
            ("en", "Open browser on desktop eight and open file:///etc/passwd"),
        ):
            with self.subTest(text=text):
                self.assertTrue(planner.compound(text, lang))
                self.assertEqual(planner.local_steps(text, lang), [])

    def test_review_and_verify_before_opening_one_new_browser_window(self):
        cfg = settings.resolve(dict(language="en", voice_confirm=True))
        text = "Open browser on desktop 8 and search for Mango docs"
        steps = planner.local_steps(text, "en")
        origin, target = ("DP-1", 2), ("DP-1", 8)
        with patch("planner._workspace", return_value=origin) as ws, patch("session.locked", return_value=False), \
                patch("planner.windows._mmsg", return_value={"clients": []}) as ipc, \
                patch("planner.subprocess.Popen") as launch, patch("review.review", return_value=False) as review, \
                patch("planner.subprocess.check_output", return_value="brave-origin-nightly.desktop\n"):
            speech = Mock()
            self.assertIsNone(tasks.run(cfg, Mock(), "plan", text, speech=speech))
            self.assertIs(review.call_args.kwargs["speech"], speech)
            self.assertIn("www.google.com/search", review.call_args.args[3])
            self.assertIn("Mango docs", review.call_args.args[3])
            self.assertIsNone(tasks.run(cfg, Mock(), "plan", "Open browser and open example.org", speech=speech))
            self.assertIsNone(review.call_args.kwargs["speech"])
            self.execute.assert_not_called()
            launch.assert_not_called()
            with self.assertRaisesRegex(RuntimeError, "did not select"):
                planner.execute(cfg, steps, self.confirm)
            launch.assert_not_called()
            ws.side_effect = [origin, origin, target]
            client = dict(id=7, monitor="DP-1", tags=[8], is_focused=True)
            ipc.reset_mock()
            ipc.side_effect = [dict(clients=[]), dict(clients=[dict(client, appid="alacritty")]),
                               dict(clients=[dict(client, appid="com.brave.Origin.nightly")])]
            self.assertTrue(planner.execute(cfg, steps, self.confirm))
            self.assertEqual(ipc.call_count, 3)
            launch.assert_called_once()
            self.assertEqual(launch.call_args.args[0], ["omvoid-launch-browser", "--new-window",
                                                       "https://www.google.com/search?q=Mango+docs"])

    def test_plan_mode_reviews_search_locally_and_provider_requests_manually(self):
        cfg = settings.resolve(dict(language="en", mode="hybrid", brain="codex", voice_confirm=True))
        speech = Mock()
        with patch("session.locked", return_value=False), patch("review.review", side_effect=[False, True, False]) as review, \
                patch("brains.ask", return_value='["workspace.3"]') as ask:
            self.assertIsNone(tasks.run(cfg, Mock(), "plan", "Search GitHub for Mango", speech=speech))
            ask.assert_not_called()
            self.assertIn("github.com/search", review.call_args.args[3])
            self.assertIsNone(tasks.run(cfg, Mock(), "plan", "Organize my windows", speech=speech))
            ask.assert_called_once()
            self.assertEqual([c.kwargs["speech"] for c in review.call_args_list], [speech, None, speech])
            self.execute.assert_not_called()

    def test_wait_for_windows_before_switching_away_and_returning(self):
        text = "Открой браузер на восьмом столе, терминал на девятом и верни меня обратно"
        steps = planner.local_steps(text, "ru")
        with patch("planner._workspace", return_value=("DP-1", 4)), patch("planner._launch") as launch:
            self.assertTrue(planner.execute({"language": "ru"}, steps, self.confirm))
            self.assertEqual([c.args[0]["value"] for c in self.execute.call_args_list], [8, 9, 4])
            self.assertEqual([(c.args[0]["value"], c.args[0]["on"]) for c in launch.call_args_list],
                             [("browser", 8), ("terminal", 9)])
            self.execute.reset_mock()
            launch.side_effect = RuntimeError("Window did not open")
            with self.assertRaises(RuntimeError):
                planner.execute({"language": "ru"}, steps, self.confirm)
            self.execute.assert_called_once_with(dict(action="workspace", value=8))

    def test_revalidate_the_app_identity_without_its_destination(self):
        steps = planner.local_steps("Open Paint on workspace three", "en")
        with patch("planner._workspace", return_value=("DP-1", 1)), patch("planner._launch") as launch:
            self.assertTrue(planner.execute({"language": "en"}, steps, self.confirm))
            launch.assert_called_once_with(dict(action="app", name="Paint", value="org.example.paint.desktop", on=3),
                                           "DP-1")
            self.apps.return_value.clear()
            with self.assertRaisesRegex(RuntimeError, "target changed"):
                planner.execute({"language": "en"}, steps, self.confirm)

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
