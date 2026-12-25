"""Only synthetic text, a fake AT-SPI tree and reviewed mock replies."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
import rewrite
import session
import test_computer


class Rewrite(unittest.TestCase):
    def setUp(self):
        # Use the same protected fields, Mango identity and I/O guards as direct dictation.
        test_computer.Controls.setUp(self)
        self.cfg.update(mode="hybrid", brain="codex")
        self.window_id = self.target[0]
        self.entry.value = "private bad end"
        self.entry.get_n_selections.return_value = 1
        self.api.Text.get_selection.return_value = SimpleNamespace(start_offset=11, end_offset=8)
        self.entry.delete_text.side_effect = lambda a, b: setattr(
            self.entry, "value", self.entry.value[:a] + self.entry.value[b:]) or True
        self.decision = rewrite.request("Translate the selected text into Russian.", self.cfg)

    def prepare(self):
        return rewrite.prepare(self.cfg, self.decision, self.window_id)

    def test_spoken_edits_only_change_the_in_memory_dictation(self):
        sp = Mock()
        sp.phrases.return_value = (phrase for phrase in (
            "Приду завтра.", "Встреча завтра.", "Замени завтра на сегодня.",
            "Лишняя фраза.", "Удали последнее предложение.", "Закончи диктовку."))
        with patch("brains.ask", side_effect=AssertionError("unexpected AI")):
            draft = session.collect_text(dict(self.cfg, language="ru"), sp, Mock(), Mock(), True)
        self.assertEqual(draft, "Приду завтра. Встреча сегодня.")
        self.assertEqual(rewrite.edit_draft("eleven", "replace even with odd", "en"), "eleven")
        self.assertEqual(rewrite.edit_draft("Hi", "Replace hi with Hello!", "en"), "Hello")
        self.assertIsNone(rewrite.edit_draft("Hi", "please don't replace hi with hello", "en"))

    def test_complete_commands_and_explicit_translation_targets(self):
        for lang, dest, examples in (
                ("ru", "en", ["Исправь ошибки в выделенном тексте", "Сократи выделенный текст",
                              "Сделай выделенный текст более официальным", "Сформулируй задачу для агента из выделенного текста",
                              "Переведи выделенный текст на английский", "Вставь последний ответ"]),
                ("en", "de", ["Fix mistakes in the selected text", "Shorten the selected text",
                              "Make the selected text more formal", "Turn the selected text into a task for an agent",
                              "Translate the selected text into German", "Insert the last answer"]),
                ("de", "es", ["Korrigiere den markierten Text", "Kürze den markierten Text",
                              "Formuliere den markierten Text formeller", "Erstelle aus dem markierten Text eine Aufgabe für einen Agenten",
                              "Übersetze den markierten Text ins Spanische", "Füge die letzte Antwort ein"]),
                ("es", "ru", ["Corrige los errores en el texto seleccionado", "Acorta el texto seleccionado",
                              "Haz el texto seleccionado más formal", "Crea una tarea para un agente a partir del texto seleccionado",
                              "Traduce el texto seleccionado al ruso", "Inserta la última respuesta"])):
            cfg = dict(self.cfg, language=lang)
            for op, text in zip(("correct", "shorten", "formal", "agent", "translate"), examples):
                with self.subTest(text=text):
                    result = session.route(text, cfg)
                    self.assertEqual((result["topic"], result["value"], result["language"]),
                                     ("rewrite", op, dest if op == "translate" else lang))
            self.assertEqual(session.route(examples[-1], cfg)["action"], "insert_answer")
        self.assertEqual(session.route("Type insert the last answer", self.cfg)["action"], "edit_text")
        for text in ("Do not shorten the selected text", "Shorten this", "What is the selected text?"):
            self.assertIsNone(rewrite.request(text, self.cfg))
        self.review.assert_not_called()

    def test_review_only_selection_and_replace_only_approved_range(self):
        _, value, selected = self.prepare()
        self.assertEqual(value, "bad")
        self.assertNotIn("private", str((self.review.call_args.args[1:], self.review.call_args.kwargs)))
        self.assertIn("Russian", self.review.call_args.kwargs["details"])
        self.assertTrue(rewrite.apply(self.cfg, selected, '["плохо"]'))
        self.assertEqual(self.review.call_count, 2)
        self.assertIn("+ плохо", self.review.call_args.args[3])
        self.assertEqual(self.entry.value, "private плохо end")
        self.entry.set_text_contents.assert_not_called()

    @patch("session.Answer")
    @patch("session.Speech")
    def test_async_rewrite_has_no_chat_context_or_playback(self, speech, answer):
        def capture(*args, **kwargs):
            speech.return_value.on_speech()
            return Mock(**{"result.return_value": ("Shorten the selected text", False)})
        speech.return_value.listen.side_effect = capture
        answer.return_value.result.return_value = '["ok"]'
        session.conversation(self.cfg, Mock(), True, None)
        cfg, data, history, image = answer.call_args.args
        self.assertEqual((data, history, image, cfg["speak"]), ("bad", [], None, False))
        self.assertTrue(cfg["_rewrite"])
        self.assertEqual(self.entry.value, "private ok end")
        speech.return_value.say.assert_not_called()
        answer.return_value.close.assert_called_once()

    def test_cancel_and_changed_selection_at_both_reviews(self):
        self.review.return_value = False
        self.assertIsNone(self.prepare())
        self.review.return_value = True
        selected = self.prepare()[2]
        self.review.return_value = False
        self.assertFalse(rewrite.apply(self.cfg, selected, '["new"]'))
        self.review.side_effect = lambda *a, **kw: setattr(self.entry, "value", "private new end") or True
        with self.assertRaises(RuntimeError):
            self.prepare()
        self.entry.value = "private bad end"
        with self.assertRaises(RuntimeError):
            rewrite.apply(self.cfg, selected, '["new"]')
        self.entry.insert_text.assert_not_called()

    def test_no_access_if_blocked_or_field_unavailable(self):
        for change in (dict(mode="cloud"), dict(remote_stt=True), dict(mode="local"), dict(brain="off")):
            with self.assertRaises(RuntimeError):
                rewrite.prepare({**self.cfg, **change}, self.decision, self.window_id)
        self.entry.get_n_selections.return_value = 0
        with self.assertRaises(RuntimeError):
            self.prepare()
        self.entry.get_n_selections.return_value = 1
        self.entry.get_attributes.return_value = {"type": "password"}
        with self.assertRaises(RuntimeError):
            self.prepare()
        self.api.Text.get_text.assert_not_called()
        self.review.assert_not_called()

    def test_truncated_unsafe_or_stale_replacement_never_runs(self):
        selected = self.prepare()[2]
        for raw in ('["truncated', '[]', '["1","2"]', '[null]', '[""]', json.dumps(["X" * 4097]),
                    json.dumps(["first\nsecond"]), json.dumps(["bad\x00"])):
            with self.assertRaises(RuntimeError):
                rewrite.apply(self.cfg, selected, raw)
        self.window["id"] += 1
        with self.assertRaises(RuntimeError):
            rewrite.apply(self.cfg, selected, '["new"]')
        self.review.assert_called_once()
        self.entry.insert_text.assert_not_called()

    def test_failed_insertion_does_not_delete_the_original(self):
        selected = self.prepare()[2]
        self.entry.insert_text.side_effect = None
        self.entry.insert_text.return_value = False
        with self.assertRaises(RuntimeError):
            rewrite.apply(self.cfg, selected, '["new"]')
        self.entry.delete_text.assert_not_called()

    def test_last_answer_uses_regular_insertion_after_review(self):
        self.entry.get_n_selections.return_value = 0
        self.review.return_value = False
        self.assertFalse(rewrite.insert(self.cfg, self.window_id, "Done"))
        self.entry.insert_text.assert_not_called()
        self.review.return_value = True
        self.assertTrue(rewrite.insert(self.cfg, self.window_id, "Done"))
        self.entry.insert_text.assert_called_once_with(2, "Done", 4)
        with self.assertRaises(RuntimeError):
            rewrite.insert(self.cfg, self.window_id, "")

    def test_last_answer_cannot_bypass_terminal_confirmation(self):
        self.api.get_desktop.return_value = test_computer.node("desktop")
        self.window["appid"] = "Alacritty"
        target = rewrite.computer.target(editable=True)
        confirm = Mock(return_value=False)
        self.assertFalse(rewrite.insert(self.cfg, target[0], "echo test", confirm))
        confirm.assert_called_once_with("echo test")
        with self.assertRaises(RuntimeError):
            rewrite.insert(self.cfg, target[0], "two\nlines", confirm)
