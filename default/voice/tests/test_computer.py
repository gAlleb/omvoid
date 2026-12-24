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
        self.api.StateType = SimpleNamespace(ACTIVE="active", FOCUSED="focused", SHOWING="showing", CHECKED="checked",
                                             EDITABLE="editable", ENABLED="enabled", MULTI_LINE="multi-line")
        self.entry.value = "ab"
        self.entry.set_text_contents.side_effect = lambda text: setattr(self.entry, "value", text) or True
        self.entry.insert_text.side_effect = lambda i, text, size: setattr(
            self.entry, "value", self.entry.value[:i] + text + self.entry.value[i:]) or True
        self.api.Text.get_character_count.side_effect = lambda n: len(n.value)
        self.api.Text.get_text.side_effect = lambda n, a, b: n.value[a:b]
        self.label.value = "Hello"
        self.api.get_desktop.return_value = node("desktop", children=[node("app", children=[frame])])
        self.enterContext(patch("computer._api", return_value=(self.api, ConnectionError)))
        self.locked = self.enterContext(patch("session.locked", return_value=False))
        self.window = dict(id=12, pid=22, appid="demo", is_focused=True, foreign_toplevel_id="unique")
        self.ipc = self.enterContext(patch("windows._mmsg", return_value=self.window))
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

    def test_edit_commands_keep_literal_content_and_do_not_take_writing_questions(self):
        for lang, phrase, literal in (
                ("ru", "Напечатай вот это вот", "вот это вот"),
                ("ru", "Введи текст доброе утро", "доброе утро"),
                ("ru", "Веди текст.", ""),
                ("ru", "Напиши сюда адрес электронной почты", "адрес электронной почты"),
                ("ru", "Пожалуйста, введи текст: Стоп, пожалуйста!", "Стоп, пожалуйста!"),
                ("ru", "Напечатай. Завтра встречаемся!", "Завтра встречаемся!"),
                ("ru", "Напечатай.", ""), ("en", "Type", ""),
                ("en", "Please type: Save and exit!", "Save and exit!"),
                ("de", "Tippe Grüß dich!", "Grüß dich!"), ("es", "Escribe aquí ¡Hola!", "¡Hola!")):
            self.assertEqual(computer.edit_request(phrase, lang), dict(action="edit_text", value="type", text=literal))
        for lang, phrase in (("ru", "Веди переговоры"), ("ru", "Напиши программу"), ("ru", "Не напечатай это"),
                             ("en", "Write Python code"), ("de", "Schreibe ein Programm"), ("es", "Escribe una función")):
            self.assertIsNone(computer.edit_request(phrase, lang))
        for lang, phrases in (
                ("ru", ["Вставь из буфера обмена", "Выдели всё", "Удали последнее слово", "Перейди на новую строку"]),
                ("en", ["Paste from clipboard", "Select all", "Delete the last word", "New line"]),
                ("de", ["Einfügen", "Alles markieren", "Lösche das letzte Wort", "Neue Zeile"]),
                ("es", ["Pega", "Selecciona todo", "Borra la última palabra", "Nueva línea"])):
            self.assertEqual([computer.edit_request(s, lang)["value"] for s in phrases],
                             ["paste", "select_all", "delete_word", "newline"])

    @patch("computer._clipboard", lambda *_: "Привет")
    @patch("subprocess.run")
    def test_explicit_typing_without_an_accessibility_tree(self, run):
        self.api.get_desktop.return_value = node("desktop")
        for app, keys in (("Alacritty", "42:1 110:1 110:0 42:0"), ("brave-origin-nightly", "29:1 47:1 47:0 29:0"),
                          ("codex-desktop", "29:1 47:1 47:0 29:0")):
            self.window.update(appid=app)
            target = computer.target(editable=True)
            confirm = Mock(return_value=True)
            computer.run(self.cfg, "type", "Привет", target, confirm_terminal=confirm)
            copy, paste = run.call_args_list[-2:]
            self.assertEqual(copy.kwargs["input"], "Привет".encode())
            self.assertEqual("--primary" in copy.args[0], app == "Alacritty")
            self.assertEqual(paste.args[0], ["ydotool", "key", *keys.split()])
            if app != "brave-origin-nightly":
                self.assertIsNone(computer.after_type(self.cfg, target, "Привет"))
            if app == "Alacritty":
                confirm.assert_called_once_with("Привет")
            else:
                confirm.assert_not_called()
        self.review.assert_not_called()
        self.window.update(appid="brave-fake")
        with self.assertRaises(RuntimeError):
            computer.target(editable=True)

    @patch("computer._clipboard", return_value="Draft")
    @patch("subprocess.run")
    def test_codex_partial_tree_only_allows_explicit_paste(self, run, clipboard):
        self.window.update(appid="codex-desktop")
        self.items[0] = node("document-web", states=("focused",))
        target = computer.target(editable=True)
        computer.run(self.cfg, "type", "Draft", target)
        self.assertEqual(run.call_args.args[0], ["ydotool", "key", "29:1", "47:1", "47:0", "29:0"])
        clipboard.return_value = "First\n\nSecond"
        computer.run(self.cfg, "type", clipboard.return_value, target)
        self.assertEqual(run.call_args_list[-2].kwargs["input"], b"First\n\nSecond")
        self.assertEqual(run.call_args.args[0], ["ydotool", "key", "29:1", "47:1", "47:0", "29:0"])
        run.reset_mock()
        for role in ("password-text", "terminal", "button"):
            self.items[0] = node(role, states=("focused",))
            with self.assertRaises(RuntimeError):
                computer.target(editable=True)
        self.items[0] = self.entry
        self.entry.get_attributes.return_value = {"html-input-type": "password"}
        with self.assertRaises(RuntimeError):
            computer.target(editable=True)
        self.window.update(appid="codex-desktop-other")
        self.items[0] = node("document-web", states=("focused",))
        with self.assertRaises(RuntimeError):
            computer.target(editable=True)
        run.assert_not_called()

    def test_enter_is_an_explicit_separate_phrase(self):
        for lang, text in (("ru", "Нажми Enter"), ("ru", "Нажми энтер."), ("en", "Press Enter"),
                           ("de", "Drücke die Eingabetaste"), ("es", "Pulsa Intro")):
            self.assertEqual(computer.edit_request(text, lang), dict(action="edit_text", value="enter", text=""))
        for text in ("Enter", "Don't press Enter", "Press Enter?", "Press Enter twice"):
            self.assertIsNone(computer.edit_request(text, "en"))
        self.assertEqual(computer.edit_request("Type press Enter", "en")["text"], "press Enter")

    @patch("subprocess.run")
    def test_enter_only_skips_review_for_verified_native_brave_address(self, run):
        self.window.update(appid="brave-origin-nightly")
        self.entry.value = ""
        self.entry.get_caret_offset.return_value = 0
        self.entry.get_attributes.return_value = {"class": "BraveOmniboxViewViews"}
        self.entry.get_parent.return_value = node("frame")
        dest = computer.target(editable=True)
        self.entry.value = "hello"
        self.entry.get_caret_offset.return_value = 5
        pending = computer.after_type(self.cfg, dest, "hello")
        confirm = Mock(return_value=False)
        self.assertTrue(computer.press_enter(self.cfg, pending, dest[0], confirm=confirm))
        self.assertEqual(run.call_args.args[0], ["ydotool", "key", "28:1", "28:0"])
        confirm.assert_not_called()
        with self.assertRaises(RuntimeError):
            computer.press_enter(self.cfg, pending, dest[0])
        self.entry.get_parent.return_value = node("document-web")
        pending = computer.after_type(self.cfg, dest, "hello")
        self.assertIsNone(computer.press_enter(self.cfg, pending, dest[0], confirm=confirm))
        confirm.assert_called_once_with()
        for change in ("text", "password", "focus"):
            pending = computer.after_type(self.cfg, dest, "hello")
            self.entry.value = "other" if change == "text" else "hello"
            self.entry.get_attributes.return_value = {"type": "password"} if change == "password" else {}
            if change == "focus":
                self.entry.path = "/other"
            with self.assertRaises(RuntimeError):
                computer.press_enter(self.cfg, pending, dest[0], confirm=lambda: True)
        run.assert_called_once()

    @patch("subprocess.run")
    def test_enter_without_tree_requires_confirmation_and_same_window(self, run):
        self.window.update(appid="brave")
        self.api.get_desktop.return_value = node("desktop")
        dest = computer.target(editable=True)
        def pending():
            return computer.after_type(self.cfg, dest, "hello")
        for options in (dict(mode="cloud"), dict(remote_stt=True)):
            self.assertIsNone(computer.after_type(dict(self.cfg, **options), dest, "hello"))
        self.assertIsNone(computer.press_enter(self.cfg, pending(), dest[0]))
        expired = pending()
        with patch("computer.time.monotonic", return_value=expired.deadline + 1), self.assertRaises(RuntimeError):
            computer.press_enter(self.cfg, expired, dest[0], confirm=lambda: True)
        with self.assertRaises(RuntimeError):
            computer.press_enter(self.cfg, pending(), dest[0], confirm=lambda: self.window.update(id=17) or True)
        run.assert_not_called()
        self.window.update(id=12)
        self.assertTrue(computer.press_enter(self.cfg, pending(), dest[0], confirm=lambda: True))
        run.assert_called_once()

    @patch("subprocess.run")
    @patch("computer._clipboard", return_value="hello")
    def test_no_prompts_for_terminal_and_brave_but_focus_still_required(self, clipboard, run):
        cfg = dict(self.cfg, confirmations=False)
        confirm = Mock(side_effect=AssertionError("unexpected spoken confirmation"))
        self.api.get_desktop.return_value = node("desktop")
        self.window.update(appid="Alacritty")
        target = computer.target(editable=True)
        computer.run(cfg, "type", "hello", target, confirm_terminal=confirm)
        self.assertEqual(run.call_args.args[0][:2], ["ydotool", "key"])
        self.assertIsNone(computer.after_type(cfg, target, "hello"))
        self.window.update(appid="brave")
        dest = computer.target(editable=True)
        pending = computer.after_type(cfg, dest, "hello")
        self.assertTrue(computer.press_enter(cfg, pending, dest[0], confirm=confirm))
        run.reset_mock()
        self.window.update(id=17)
        with self.assertRaises(RuntimeError):
            computer.press_enter(cfg, pending, dest[0], confirm=confirm)
        run.assert_not_called()
        confirm.assert_not_called()

    @patch("subprocess.run")
    @patch("computer._clipboard", return_value="hello")
    def test_terminal_paste_and_brave_enter_are_independent(self, clipboard, run):
        self.api.get_desktop.return_value = node("desktop")
        for terminal in (True, False):
            cfg = dict(self.cfg, confirm_terminal=terminal, confirm_enter=not terminal)
            confirm = Mock(return_value=False)
            self.window.update(appid="Alacritty")
            dest = computer.target(editable=True)
            typed = computer.run(cfg, "type", "hello", dest, confirm_terminal=confirm)
            self.assertEqual(bool(typed), not terminal)
            self.window.update(appid="brave")
            dest = computer.target(editable=True)
            pending = computer.after_type(cfg, dest, "hello")
            self.assertEqual(bool(computer.press_enter(cfg, pending, dest[0], confirm=confirm)), terminal)
            confirm.assert_called_once()

    @patch("subprocess.run")
    def test_terminal_cancel_newline_focus_and_clipboard_change_never_send_keys(self, run):
        self.window.update(appid="Alacritty")
        self.api.get_desktop.return_value = node("desktop")
        target = computer.target(editable=True)
        for op, text in (("type", "first\nsecond"), ("newline", ""), ("computer", "Click Save")):
            with self.assertRaises(RuntimeError):
                computer.run(self.cfg, op, text, target)
        self.review.assert_not_called()
        self.assertIsNone(computer.run(self.cfg, "type", "hello", target))
        self.assertIsNone(computer.run(self.cfg, "type", "hello", target, confirm_terminal=lambda _: False))
        with self.assertRaises(RuntimeError):
            computer.run(self.cfg, "type", "hello", target, confirm_terminal=lambda _: self.window.update(id=33) or True)
        run.assert_not_called()
        with patch("computer._clipboard", return_value="changed"):
            with self.assertRaises(RuntimeError):
                computer.run(self.cfg, "type", "hello", computer.target(editable=True), confirm_terminal=lambda _: True)
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0][0], "wl-copy")

    def test_brave_address_bar_keeps_its_own_focus_and_rejects_unsafe_fields(self):
        self.window.update(appid="brave")
        self.entry.get_editable_text_iface.return_value = None
        self.items[-1] = node("document-web", states=("focused",))
        target = computer.target(editable=True)
        self.entry.get_caret_offset.return_value = 1
        with self.assertRaisesRegex(RuntimeError, "changed"):
            computer.run(self.cfg, "type", "hello", target)
        self.entry.get_n_selections.return_value = 1
        with self.assertRaises(RuntimeError):
            computer.target(editable=True)
        self.items[0] = node("password-text", states=("focused", "editable"))
        with self.assertRaises(RuntimeError):
            computer.target(editable=True)

    def test_dictation_and_newline_need_multiline_focus_and_the_original_caret(self):
        target = computer.target(editable=True)
        newline = computer.edit_request("New line", "en")
        with self.assertRaisesRegex(RuntimeError, "multiline"):
            computer.edit(self.cfg, newline, target)
        self.entry.get_state_set.return_value.contains.side_effect = {
            "focused", "editable", "multi-line", "enabled", "showing"}.__contains__
        content = "Первая строка.\nВторая."
        computer.run(self.cfg, "type", content, target)
        self.assertEqual(self.entry.value, "ab" + content)
        target = computer.target(editable=True)
        self.entry.get_caret_offset.return_value = 1
        with self.assertRaisesRegex(RuntimeError, "changed"):
            computer.edit(self.cfg, newline, target)
        computer.edit(self.cfg, newline, computer.target(editable=True))
        self.assertEqual(self.entry.value, "a\nb" + content)
        self.entry.get_n_selections.return_value = 1
        with self.assertRaisesRegex(RuntimeError, "курсор"):
            computer.target(editable=True, language="ru")

    def test_delete_word_before_caret_checks_exact_preview(self):
        self.entry.value = "слово Привет! затем"
        self.entry.get_caret_offset.return_value = 13
        action = computer.edit_request("Delete last word", "en")
        self.review.side_effect = lambda *args, **kwargs: setattr(self.entry, "value", "слово Другое! затем") or True
        with self.assertRaisesRegex(RuntimeError, "changed"):
            computer.edit(self.cfg, action, computer.target(editable=True))
        self.entry.delete_text.assert_not_called()
        self.assertIn("Привет!", self.review.call_args.args[3])
        self.review.side_effect = None
        self.entry.delete_text.side_effect = lambda a, b: setattr(
            self.entry, "value", self.entry.value[:a] + self.entry.value[b:]) or True
        computer.edit(self.cfg, action, computer.target(editable=True))
        self.entry.delete_text.assert_called_once_with(6, 13)
        self.assertEqual(self.entry.value, "слово  затем")

    def test_selection_is_verified(self):
        action = computer.edit_request("Select all", "en")
        self.entry.add_selection.side_effect = lambda a, b: setattr(self.entry.get_n_selections, "return_value", 1) or True
        self.api.Text.get_selection.return_value = SimpleNamespace(start_offset=0, end_offset=2)
        computer.edit(self.cfg, action, computer.target(editable=True))
        self.entry.add_selection.assert_called_once_with(0, 2)
        self.entry.get_n_selections.return_value = 0
        self.api.Text.get_selection.return_value.end_offset = 1
        with self.assertRaisesRegex(RuntimeError, "verify"):
            computer.edit(self.cfg, action, computer.target(editable=True))

    @patch("computer._clipboard", return_value="Пример")
    def test_clipboard_only_after_approval_and_rechecked_focus(self, clipboard):
        command = computer.edit_request("Paste", "en")
        target = computer.target(editable=True)
        self.review.return_value = False
        computer.edit(self.cfg, command, target)
        clipboard.assert_not_called()
        self.review.return_value = True
        clipboard.side_effect = lambda i: self.window.update(id=33) or "Пример"
        with self.assertRaisesRegex(RuntimeError, "changed"):
            computer.edit(self.cfg, command, target)
        self.entry.insert_text.assert_not_called()
        clipboard.side_effect = None
        computer.edit(self.cfg, command, computer.target(editable=True))
        self.assertEqual(self.entry.value, "abПример")
        self.assertNotIn("Пример", self.review.call_args.args[3])

    @patch("subprocess.check_output")
    @patch("subprocess.Popen")
    def test_clipboard_limits_are_checked_before_writing(self, popen, output):
        proc = popen.return_value.__enter__.return_value
        proc.wait.return_value = 0
        for raw in (b"", b"x" * 4097, b"\xff", b"test\0", b"t" * 16385):
            output.return_value = raw
            with self.assertRaisesRegex(RuntimeError, "4096"):
                computer.edit(self.cfg, computer.edit_request("Paste", "en"), computer.target(editable=True))
        self.entry.insert_text.assert_not_called()

    def test_list_search_and_read_exclude_password_and_editable_values(self):
        for text, expected in (("Show controls", "#1  Field · Name\n#2  Button · Save"), ("Find av", "#2  Button · Save")):
            computer.run(self.cfg, "computer", text, self.target)
            self.assertEqual(self.review.call_args.args[3], expected)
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
        self.assertEqual(self.review.call_count, 2)

    def test_direct_dictation_still_checks_the_original_window(self):
        self.window.update(foreign_toplevel_id="changed")
        with self.assertRaises(RuntimeError):
            computer.run(self.cfg, "type", "text", self.target)
        self.entry.insert_text.assert_not_called()
        self.review.assert_not_called()

    def test_duplicate_changed_or_hidden_controls_and_lock(self):
        self.items[-1] = node("button", "Save")
        with self.assertRaises(RuntimeError):
            computer.run(self.cfg, "computer", "Click Save", self.target)
        self.items[-1] = self.label
        self.review.side_effect = lambda *a, **kwargs: self.items.__setitem__(1, node("button", "Save")) or True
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

    def test_literal_chain_and_launch_requests_in_four_languages(self):
        for lang, goal, launch in (
                ("en", "Use my computer to fill Name with Kate then click Save", "Open Demo and type hi"),
                ("ru", "Управляй компьютером, заполни Name текстом Kate, затем нажми Save", "Открой Demo и напечатай hi"),
                ("de", "Steuere meinen Computer, fülle Name mit Kate dann klicke Save", "Öffne Demo und tippe hi"),
                ("es", "Usa mi ordenador para rellena Name con Kate y luego pulsa Save", "Abre Demo y escribe hi")):
            self.assertTrue(computer.request(goal, lang))
            self.assertTrue(computer.request(launch, lang))
            with patch("brains.ask", side_effect=AssertionError("unnecessary model")):
                computer.run({**self.cfg, "language": lang}, "computer", goal, self.target)
        self.assertEqual(self.review.call_count, 8)
        self.assertEqual(self.button.do_action.call_count, 4)
        self.assertFalse(computer.request("Don't open Demo and type hi", "en"))
        self.assertFalse(computer.request("Open Demo and open Brave", "en"))

    def test_failed_fill_stops_before_next_action(self):
        self.entry.set_text_contents.side_effect = None
        self.entry.set_text_contents.return_value = True
        with self.assertRaisesRegex(RuntimeError, "verify"):
            computer.run(self.cfg, "computer", "Fill Name with Kate then click Save", self.target)
        self.button.do_action.assert_not_called()

    def test_secret_metadata_and_numbered_controls(self):
        for title in ("PIN", "Verification code", "Contraseña", "Пароль", "Passwort", "CVV"):
            self.items[0] = node("entry", title, {"focused", "editable"})
            with self.assertRaises(RuntimeError):
                computer.run(self.cfg, "type", "secret", computer.target())
        self.review.assert_not_called()
        self.items[0] = self.entry
        self.items[-1] = node("check-box", "Save")
        computer.run(self.cfg, "computer", "Click number 3", computer.target())
        self.items[-1].do_action.assert_called_once_with(0)
        self.button.do_action.assert_not_called()

    @patch("local_ai.installed_model", return_value="4b")
    @patch("brains.ask", side_effect=["2", "3", "0"])
    def test_local_model_receives_fresh_controls_without_field_contents(self, ask, installed):
        self.entry.value = "PRIVATE"
        self.button.do_action.side_effect = lambda _: self.items.__setitem__(3, node("link", "Back")) or True
        cfg = dict(self.cfg, mode="hybrid", brain="codex", endpoint="https://example.org", key_env="TOKEN")
        answer = computer.run(cfg, "computer", "Use my computer to save the form and go back", self.target)
        self.assertEqual(answer, "Press sent")
        self.assertNotIn("Back", ask.call_args_list[0].args[0])
        self.assertIn("Back", ask.call_args_list[1].args[0])
        self.assertEqual(self.review.call_count, 2)
        for call in ask.call_args_list:
            prompt, private, history = call.args
            self.assertEqual((private["brain"], private["mode"], private["endpoint"]), ("builtin", "local", ""))
            self.assertNotIn("PRIVATE", prompt)
            self.assertNotIn("Password", prompt)
            self.assertEqual(history, [])
        self.assertEqual(cfg["brain"], "codex")

    @patch("brains.ask", side_effect=AssertionError("agent disabled"))
    def test_disabled_agent_rejects_the_whole_model_task_before_any_action(self, ask):
        cfg = dict(self.cfg, desktop_agent="off", confirmations=False, brain="builtin")
        for phrase in ("Use my computer to save the form", "Use my computer to click Save then complete the form"):
            with self.assertRaises(RuntimeError):
                computer.run(cfg, "computer", phrase, self.target)
        self.button.do_action.assert_not_called()
        computer.run(cfg, "computer", "In this window click Save", self.target)
        self.button.do_action.assert_called_once()
        ask.assert_not_called()

    def test_invalid_model_output_and_consent_are_fail_closed(self):
        goal = 'Use my computer to finish the form with "Kate"'
        cfg = dict(self.cfg, brain="builtin")
        for reply in ('["click", 1]', '["fill",1,"invented"]', 'true', '55', '0', '{"run":"cmd"}', '1;cmd'):
            with patch("brains.ask", return_value=reply), self.assertRaises(RuntimeError):
                computer.run(cfg, "computer", goal, self.target)
        self.review.assert_not_called()
        self.review.return_value = False
        with patch("brains.ask", return_value="1") as ask:
            self.assertIsNone(computer.run(cfg, "computer", goal, self.target))
            self.assertEqual(ask.call_count, 1)
        self.entry.set_text_contents.assert_not_called()
        self.button.do_action.assert_not_called()

    def test_no_steps_after_focus_change_no_remote_transcripts_or_unbounded_plans(self):
        with patch("brains.ask", side_effect=AssertionError("must not ask")):
            for cfg in (dict(self.cfg, mode="cloud"), dict(self.cfg, remote_stt=True)):
                with self.assertRaises(RuntimeError):
                    computer.run(cfg, "computer", "Use my computer to save", self.target)
            with self.assertRaises(RuntimeError):
                computer.run(self.cfg, "computer", " then ".join(["Click Save"] * 7), self.target)
            self.review.assert_not_called()
            self.button.do_action.side_effect = lambda _: self.window.update(id=42) or True
            with self.assertRaises(RuntimeError):
                computer.run(self.cfg, "computer", "Click Save then fill Name with Kate", self.target)
            self.review.assert_called_once()
            self.entry.set_text_contents.assert_not_called()

    def test_launch_only_types_into_a_new_matching_client(self):
        command = "Open Demo and type press Save"
        app = dict(value="demo.desktop", name="Demo")
        self.entry.value = "ab"
        with patch("desktop.match", return_value=app), patch("desktop.launch") as launch, patch("computer.time.sleep"):
            self.ipc.side_effect = lambda *args: {"clients": [dict(self.window, id=12)]} if args[1] == "all-clients" else self.window
            launch.side_effect = lambda _: self.window.update(id=13, foreign_toplevel_id="new")
            computer.run(self.cfg, "computer", command, self.target)
            self.assertEqual(self.entry.value, "abpress Save")
            self.assertEqual(self.review.call_count, 2)
            self.entry.insert_text.reset_mock()
            for replacement in (dict(id=12), dict(id=14, appid="demo-fake")):
                before = computer.target()
                launch.side_effect = lambda _: self.window.update(**replacement)
                with self.assertRaises(RuntimeError):
                    computer.run(self.cfg, "computer", command, before)
            self.entry.insert_text.assert_not_called()
            self.button.do_action.assert_not_called()
