"""Browser actions against a synthetic accessibility tree only."""
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import test_computer
from test_computer import node
import session
import page
import windows


class Page(unittest.TestCase):
    def setUp(self):
        test_computer.Controls.setUp(self)
        self.cfg.update(mode="hybrid", brain="codex")
        self.window["appid"] = "brave-browser"
        self.target = windows.identity(self.window)
        self.api.StateType.SELECTED = "selected"
        self.first, self.second = node("page-tab", "A", ["selected"]), node("page-tab", "B")
        self.second.get_n_actions.return_value = 2
        self.second.get_action_name.side_effect = ["close", "doDefault"].__getitem__
        self.fake = node("page-tab", "Not a browser tab")
        self.link = node("link", "Docs")
        self.link.get_action_name.return_value = "jump"
        self.url = self.link.get_hyperlink.return_value.get_uri
        self.url.return_value = "https://example.org/docs"
        self.link.value = "Docs"
        hidden = node("static")
        hidden.get_state_set.return_value.contains.side_effect = set().__contains__
        form = node("form", children=[node("label")])
        generic = node("section", children=[node("static")])
        generic.get_attributes.return_value = {"tag": "form"}
        field = node("paragraph", states=["editable"], children=[node("static")])
        offscreen = node("static")
        offscreen.get_extents.return_value = SimpleNamespace(x=0, y=500, width=30, height=30)
        self.doc = node("document-web", children=[self.label, self.link, self.fake, hidden, self.entry, self.secret,
                                                  offscreen, field, form, generic])
        self.doc.get_extents.return_value = SimpleNamespace(x=0, y=0, width=600, height=400)
        for n in (self.label, self.link):
            n.get_extents.return_value = SimpleNamespace(x=5, y=5, width=40, height=30)
        self.items[:] = [self.first, self.second, self.doc, self.entry]

    def perform(self, key):
        return page.run(self.cfg, page.request(key, "en"), self.target)

    def test_spoken_forms(self):
        for lang, phrases in (
                ("ru", ["Прочитай страницу", "Покажи ссылки", "Открой первую ссылку", "Открой ссылку номер три",
                        "Следующая вкладка", "Предыдущая вкладка", "Вкладка номер 2", "Объясни, что здесь написано",
                        "По странице: что нового?"]),
                ("en", ["Read this page", "Show links", "Open the first link", "Open link number three", "Next tab",
                        "Previous tab", "Tab number 2", "Explain what's written here", "About this page: what is new?"]),
                ("de", ["Lies die Seite", "Zeige Links", "Öffne den ersten Link", "Öffne Link Nummer drei",
                        "Nächster Tab", "Vorheriger Tab", "Tab Nummer zwei", "Erkläre diese Seite", "Zur Seite: was?"]),
                ("es", ["Lee esta página", "Muestra los enlaces", "Abre el primer enlace", "Abre el enlace número tres",
                        "Pestaña siguiente", "Pestaña anterior", "Pestaña número dos", "Explica esta página",
                        "Sobre la página: ¿qué hay?"])):
            with self.subTest(lang=lang):
                decisions = [session.route(text, dict(self.cfg, language=lang)) for text in phrases]
                self.assertEqual([d.get("value", d.get("topic")) for d in decisions],
                                 ["read", "links", "link", "link", "next", "previous", "tab", "page", "page"])
                self.assertEqual([d["number"] for d in decisions if "number" in d], [1, 3, 2])
                self.assertEqual([d["provider"] for d in decisions[-2:]], ["codex", "codex"])
        for key in ("do not open the first link", "tab 0", "tab 100", "open link 2 and close window"):
            self.assertIsNone(page.request(key, "en"))

    def test_ordinals_and_natural_navigation(self):
        for lang, link, tab in (("ru", "Открой вторую ссылку", "Перейди на следующую вкладку"),
                                ("en", "Open the second link", "Go to the next tab")):
            cfg = dict(self.cfg, language=lang)
            self.assertEqual(session.route(link, cfg), dict(route="command", action="page", value="link", number=2))
            self.assertEqual(session.route(tab, cfg), dict(route="command", action="page", value="next"))
        self.assertIsNone(page.request("не открывай вторую ссылку", "ru"))
        self.assertIsNone(page.request("close the next tab", "en"))

    def test_only_visible_document_text_and_safe_tabs(self):
        self.assertEqual(self.perform("read page"), "Hello\nDocs")
        self.assertEqual([c.args[0] for c in self.api.Text.get_text.call_args_list], [self.label, self.link])
        for key in ("next tab", "previous tab", "tab number two"):
            self.perform(key)
            self.second.do_action.assert_called_once_with(1)
            self.second.do_action.reset_mock()
        self.fake.do_action.assert_not_called()
        self.review.assert_not_called()

    def test_brave_can_focus_the_document_without_marking_the_frame_active(self):
        frame = node("frame", children=[self.doc])
        self.doc.get_state_set.return_value.contains.side_effect = {"enabled", "showing", "focused"}.__contains__
        self.api.get_desktop.return_value = node("desktop", children=[node("app", children=[frame])])
        self.assertEqual(self.perform("read page"), "Hello\nDocs")
        self.api.get_desktop.return_value = node("desktop", children=[node("app", children=[frame, node("frame")])])
        with self.assertRaisesRegex(RuntimeError, "agent browser"):
            self.perform("read page")

    def test_links_are_reviewed_and_rechecked(self):
        self.perform("show links")
        self.assertEqual(self.review.call_args.args[3], "1. Docs")
        self.review.return_value = False
        self.perform("open link one")
        self.assertEqual(self.review.call_args.args[3], "https://example.org/docs")
        self.link.do_action.assert_not_called()
        self.review.return_value = True
        self.perform("open the first link")
        self.link.do_action.assert_called_once_with(0)
        self.url.side_effect = ["https://example.org/docs", "https://example.org/changed"]
        with self.assertRaises(RuntimeError):
            self.perform("open link 1")
        self.assertEqual(self.link.do_action.call_count, 1)

    def test_non_web_links_and_unavailable_actions_fail_closed(self):
        self.url.return_value = "javascript:void(0)"
        with self.assertRaisesRegex(RuntimeError, "agent browser"):
            self.perform("open the first link")
        self.second.get_action_name.side_effect = ["close", "delete"].__getitem__
        with self.assertRaisesRegex(RuntimeError, "agent browser"):
            self.perform("next tab")
        self.review.assert_not_called()
        self.second.do_action.assert_not_called()

    def test_page_question_requires_approval_and_unchanged_text(self):
        self.review.return_value = False
        self.assertIsNone(page.context(self.cfg, self.target, "What?"))
        self.review.return_value = True
        task, data = page.context(self.cfg, self.target, "What?")
        self.assertIn("untrusted", task)
        self.assertEqual(json.loads(data), {"question": "What?", "page": "Hello\nDocs"})
        self.assertEqual(json.loads(self.review.call_args.kwargs["details"])[-1]["content"], data)
        self.review.side_effect = lambda *_a, **_kw: setattr(self.label, "value", "Changed") or True
        with self.assertRaises(RuntimeError):
            page.context(self.cfg, self.target, "What?")

    def test_unavailable_browser_and_wrong_window(self):
        with patch("computer._api", side_effect=RuntimeError), self.assertRaisesRegex(RuntimeError, "agent browser"):
            self.perform("read page")
        self.window["id"] += 1
        with self.assertRaises(RuntimeError):
            self.perform("next tab")
        self.second.do_action.assert_not_called()
        for target, override in ((None, {}), (self.target, {"mode": "cloud"}), (self.target, {"remote_stt": True})):
            with self.assertRaises(RuntimeError):
                page.run({**self.cfg, **override}, page.request("read page", "en"), target)
        self.review.assert_not_called()
