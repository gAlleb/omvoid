"""A fake accessibility tree, with no real keyboard, desktop or provider."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import computer
import settings


def node(role, name="", states=(), children=()):
    obj = Mock(path="/" + role + name, app=SimpleNamespace(bus_name=":1.5"))
    obj.get_child_count.return_value = len(children)
    obj.get_child_at_index.side_effect = children.__getitem__
    obj.get_state_set.return_value.contains.side_effect = {"showing", "enabled", *states}.__contains__
    obj.get_role.return_value.value_nick = role
    obj.get_name.return_value = name
    obj.get_attributes.return_value = {}
    obj.get_process_id.return_value = 22
    obj.get_caret_offset.return_value = 2
    obj.get_n_selections.return_value = 0
    obj.get_n_actions.return_value = 1
    return obj


class Controls(unittest.TestCase):
    def setUp(self):
        self.cfg = settings.resolve(dict(language="en"))
        self.button = node("button", "Save")
        self.entry = node("entry", "Name", {"editable", "focused"})
        self.secret = node("password-text", "Password", {"editable"})
        self.label = node("label", "Test")
        self.items = [self.entry, self.button, self.secret, self.label]
        frame = node("frame", states=("active",), children=self.items)
        self.api = Mock()
        self.api.StateType = SimpleNamespace(ACTIVE="active", FOCUSED="focused", SHOWING="showing",
                                             EDITABLE="editable", ENABLED="enabled")
        self.api.get_desktop.return_value = node("desktop", children=[node("app", children=[frame])])
        self.enterContext(patch("computer._api", return_value=(self.api, ConnectionError)))
        self.locked = self.enterContext(patch("session.locked", return_value=False))
        self.window = dict(id=12, pid=22, appid="demo", is_focused=True, foreign_toplevel_id="unique")
        self.enterContext(patch("windows._mmsg", return_value=self.window))
        self.review = self.enterContext(patch("review.review", return_value=True))
        self.enterContext(patch("subprocess.Popen", side_effect=AssertionError("unexpected process")))
        self.enterContext(patch("socket.socket", side_effect=AssertionError("unexpected network")))
        self.target = computer.target()

    def test_explicit_request_in_all_languages(self):
        for lang, text in (("ru", "В этом окне, нажми Save."), ("en", "In this window, click Save"),
                           ("de", "In diesem Fenster, klicke Save"), ("es", "En esta ventana, pulsa Save")):
            self.assertTrue(computer.request(text, lang))
            self.assertEqual(computer._parse(text, lang), ("click", "Save"))
        self.assertFalse(computer.request("Do not click Save", "en"))
        self.assertFalse(computer.request("Click Save", "en"))

    def test_list_search_and_read_exclude_password_and_editable_values(self):
        for text, expected in (("Show controls", "Field · Name\nButton · Save"), ("Find av", "Button · Save")):
            computer.run(self.cfg, "computer", text, self.target)
            self.assertEqual(self.review.call_args.args[3], expected)
        self.api.Text.get_text.return_value = "Hello"
        computer.run(self.cfg, "computer", "Read text", self.target)
        self.api.Text.get_text.assert_called_once_with(self.label, 0, 1024)
        self.secret.get_name.assert_not_called()

    def test_approved_operations_are_literal_and_targeted(self):
        computer.run(self.cfg, "computer", "Click Save", self.target)
        self.button.do_action.assert_called_once_with(0)
        computer.run(self.cfg, "computer", "Fill Name with Kate", self.target)
        self.entry.set_text_contents.assert_called_once_with("Kate")
        text = "Привет $(false)"
        computer.run(self.cfg, "type", text, self.target)
        self.entry.insert_text.assert_called_once_with(2, text, len(text.encode()))
        self.assertEqual(self.review.call_count, 3)

    def test_cancel_or_focus_change_blocks_insertion(self):
        self.review.return_value = False
        self.assertIsNone(computer.run(self.cfg, "type", "text", self.target))
        self.review.side_effect = lambda *a: self.window.update(foreign_toplevel_id="changed") or True
        with self.assertRaises(RuntimeError):
            computer.run(self.cfg, "type", "text", self.target)
        self.entry.insert_text.assert_not_called()

    def test_duplicate_changed_or_hidden_controls_and_lock(self):
        self.items[-1] = node("button", "Save")
        with self.assertRaises(RuntimeError):
            computer.run(self.cfg, "computer", "Click Save", self.target)
        self.items[-1] = self.label
        self.review.side_effect = lambda *a: self.items.__setitem__(1, node("button", "Save")) or True
        with self.assertRaises(RuntimeError):
            computer.run(self.cfg, "computer", "Click Save", self.target)
        self.button.do_action.assert_not_called()
        self.items[1].do_action.assert_not_called()
        self.locked.return_value = True
        with self.assertRaises(RuntimeError):
            computer.target()

    def test_never_type_into_password_terminal_selection_or_different_field(self):
        for text in ("hello\n", "hello\tworld", "hello\x00", " "):
            with self.assertRaises(RuntimeError):
                computer.run(self.cfg, "type", text, self.target)
        self.entry.get_n_selections.return_value = 1
        with self.assertRaises(RuntimeError):
            computer.run(self.cfg, "type", "hello", self.target)
        self.entry.get_n_selections.return_value = 0
        self.entry.get_attributes.return_value = {"html-input-type": "password"}
        with self.assertRaises(RuntimeError):
            computer.run(self.cfg, "computer", "Fill Name with secret", self.target)
        for role in ("password-text", "terminal", "entry"):
            self.items[0] = node(role, "Other", {"editable", "focused"})
            with self.assertRaises(RuntimeError):
                computer.run(self.cfg, "type", "text", self.target)
        self.review.assert_not_called()
