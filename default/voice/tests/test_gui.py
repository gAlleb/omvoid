"""Serialized Mango identities and synthetic AT-SPI controls, without a display."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gui
from tests.test_computer import node


class Gui(unittest.TestCase):
    def setUp(self):
        self.cfg = {"language": "ru"}
        self.client = dict(id=1, pid=22, appid="demo", foreign_toplevel_id="abc", title="Form", is_focused=True)
        self.clients = [self.client]
        self.window = [1, 22, "demo", "abc"]
        self.enterContext(patch("windows._mmsg", side_effect=lambda _, key:
                                {"clients": self.clients} if key == "all-clients" else self.client))
        self.locked = self.enterContext(patch("session.locked", return_value=False))
        self.enterContext(patch("subprocess.Popen", side_effect=AssertionError("unexpected process")))
        self.enterContext(patch("review.review", side_effect=AssertionError("unexpected dialog")))
        self.field = node("entry", "Search", {"editable"})
        self.field.value = "original value"
        self.field.set_text_contents.side_effect = lambda value: setattr(self.field, "value", value) or True
        self.button = node("button", "Apply")
        self.label = node("label", "Status")
        self.label.value = "Visible text"
        self.items = [self.field, self.button, self.label]
        self.api = Mock()
        self.api.StateType = SimpleNamespace(ACTIVE="active", SHOWING="showing", CHECKED="checked",
                                             ENABLED="enabled", EDITABLE="editable", FOCUSED="focused",
                                             SENSITIVE="sensitive")
        self.api.Text.get_character_count.side_effect = lambda n: len(n.value)
        self.api.Text.get_text.side_effect = lambda n, a, b: n.value[a:b]
        self.access = self.enterContext(patch("computer._api", return_value=(self.api, ConnectionError)))
        self.tree()

    def tree(self):
        frame = node("frame", "Form", children=self.items)
        self.api.get_desktop.return_value = node("desktop", children=[node("app", children=[frame])])

    def test_roundtrip_and_actions_without_another_prompt(self):
        self.assertEqual(gui.list_windows(), [dict(window=self.window, title="Form", focused=True)])
        state = json.loads(json.dumps(gui.snapshot(self.cfg, self.window)))
        self.assertEqual(state["text"], "Visible text")
        self.assertIsInstance(state["_revision"], str)
        self.assertEqual(state["controls"], [dict(id=1, kind="field", name="Search"),
                                             dict(id=2, kind="button", name="Apply")])
        self.assertTrue(gui.perform(self.cfg, state, "fill", 1, "Привет"))
        self.field.set_text_contents.assert_called_once_with("Привет")
        self.assertTrue(gui.perform(self.cfg, gui.snapshot(self.cfg), "press", 2))
        self.button.do_action.assert_called_once_with(0)

    def test_toggle_state_is_visible_and_a_change_invalidates_the_action(self):
        self.api.StateType.SELECTED = "selected"
        self.items[:] = [node("check-box", "Sync"), node("page-tab", "Plans", {"selected"})]
        self.tree()
        state = gui.snapshot(self.cfg)
        self.assertEqual([x["state"] for x in state["controls"]], ["unchecked", "selected"])
        self.items[0] = node("check-box", "Sync", {"checked"})
        self.tree()
        self.assertEqual(gui.snapshot(self.cfg)["controls"][0]["state"], "checked")
        with self.assertRaises(RuntimeError):
            gui.perform(self.cfg, state, "press", 1)
        self.items[0].do_action.assert_not_called()

    def test_secret_values_and_ambiguous_targets_are_excluded(self):
        for attrs in ({"autocomplete": "billing cc-number"}, {"type": "password"},
                      {"placeholder-text": "PIN"}, {"autocomplete": "section-x one-time-code"}):
            entry = node("entry", "Hidden", {"editable"})
            entry.get_attributes.return_value = attrs
            self.items.append(entry)
        ambiguous = node("button", "More")
        ambiguous.get_n_actions.return_value = 2
        self.items += [node("password-text", "Private"), node("entry", "Пароль", {"editable"}),
                       node("entry", "API key", {"editable"}),
                       node("terminal", children=[self.label]), ambiguous]
        self.tree()
        state = gui.snapshot(self.cfg)
        self.assertEqual([x["name"] for x in state["controls"]], ["Search", "Apply"])
        self.assertNotIn("original value", str(state))
        self.assertEqual(state["text"], "Visible text")

    def test_gtk4_distinguishes_sensitive_and_disabled_buttons(self):
        self.button.get_attributes.return_value = {"toolkit": "GTK"}
        states = {"showing", "sensitive"}
        self.button.get_state_set.return_value.contains.side_effect = states.__contains__
        state = gui.snapshot(self.cfg)
        self.assertEqual(state["controls"][1]["name"], "Apply")
        states.remove("sensitive")
        with self.assertRaises(RuntimeError):
            gui.perform(self.cfg, state, "press", 2)
        self.button.do_action.assert_not_called()

    def test_same_title_and_name_cannot_retarget_an_action(self):
        state = gui.snapshot(self.cfg)
        self.button.path += "/other"
        with self.assertRaises(RuntimeError):
            gui.perform(self.cfg, state, "press", 2)
        self.button.do_action.assert_not_called()
        self.client["foreign_toplevel_id"] = "replacement"
        with self.assertRaises(gui.FocusChanged):
            gui.perform(self.cfg, state, "fill", 1, "text")
        self.field.set_text_contents.assert_not_called()

    def test_same_length_edit_invalidates_pending_fill_without_exporting_text(self):
        state = gui.snapshot(self.cfg)
        self.field.value = "Edited by user"
        self.assertNotIn("original value", json.dumps(state))
        with self.assertRaises(RuntimeError):
            gui.perform(self.cfg, state, "fill", 1, "overwrite")
        self.field.set_text_contents.assert_not_called()
        self.field.value = "x" * 4097
        self.assertEqual([c["name"] for c in gui.snapshot(self.cfg)["controls"]], ["Apply"])

    def test_no_guessing_without_a_unique_window_or_accessibility_tree(self):
        self.clients.append(dict(self.client, id=2, foreign_toplevel_id="other"))
        self.assertEqual(gui.snapshot(self.cfg)["controls"], [])
        frames = [node("frame", "Other", {"active"}, self.items), node("frame", "Form")]
        self.api.get_desktop.return_value = node("desktop", children=[node("app", children=frames)])
        self.assertEqual(gui.snapshot(self.cfg)["controls"], [])
        self.access.side_effect = RuntimeError("no AT-SPI")
        state = gui.snapshot(self.cfg)
        self.assertEqual((state["window"], state["text"], state["controls"]), (self.window, "", []))
        with self.assertRaises(RuntimeError):
            gui.perform(self.cfg, state, "press", 1)

    def test_invalid_operation_and_lock_fail_closed(self):
        state = gui.snapshot(self.cfg)
        for op, number, value in (("press", True, ""), ("press", 0, ""), ("fill", 2, "text"),
                                  ("press", 1, ""), ("fill", 1, "text\n"), ("run", 2, "")):
            with self.assertRaises(RuntimeError):
                gui.perform(self.cfg, state, op, number, value)
        self.locked.return_value = True
        with self.assertRaises(gui.FocusChanged):
            gui.perform(self.cfg, state, "press", 2)
        self.button.do_action.assert_not_called()
        self.field.set_text_contents.assert_not_called()

    @patch("gui.subprocess.check_output")
    def test_capture_is_bound_to_the_focused_handle(self, capture):
        capture.return_value = b"\x89PNG\r\n\x1a\nimage"
        self.assertEqual(gui.screenshot(self.window), capture.return_value)
        self.assertEqual(capture.call_args.args[0], ["grim", "-T", "abc", "-"])
        capture.side_effect = lambda *a, **k: self.client.update(pid=45) or capture.return_value
        with self.assertRaises(gui.FocusChanged):
            gui.screenshot(self.window)
        with self.assertRaises(gui.FocusChanged):
            gui.screenshot(self.window)
        self.assertEqual(capture.call_count, 2)
