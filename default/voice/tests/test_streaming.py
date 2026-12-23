"""No network, real accounts, desktop or sound devices."""
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import brains
import session
import settings
from speech import spoken_text


class Streams(unittest.TestCase):
    def reply(self, brain, lines, callback):
        with patch("brains.http.client.HTTPConnection") as connect:
            response = connect.return_value.getresponse.return_value
            response.status = 200
            response.getheader.return_value = "text/event-stream; charset=utf-8"
            response.readline = io.BytesIO(lines.encode()).readline
            result = brains.ask("why?", {"brain": brain, "model": "x"}, [], emit=callback)
            self.assertTrue(json.loads(connect.return_value.request.call_args.args[2])["stream"])
            return result

    def test_sse_and_ollama_read_only_answer_text(self):
        for brain, lines in (
            ("local", ': comment\ndata: {"choices":[{"delta":{"reasoning":"hidden"}}]}\n'
             'data: {"choices":[{"delta":{"content":"One. "}}]}\n'
             'data: {"choices":[{"delta":{"content":"Two."}}]}\ndata: [DONE]\n'),
            ("ollama", '{"message":{"thinking":"hidden","content":"One. "}}\n'
             '{"message":{"content":"Two."},"done":true}\n'),
        ):
            parts = []
            self.assertEqual(self.reply(brain, lines, parts.append), "One. Two.")
            self.assertEqual(parts, ["One. ", "Two."])
            with self.assertRaisesRegex(RuntimeError, "Incomplete"):
                self.reply(brain, lines.splitlines()[0] + "\n", parts.append)

    def test_only_text_deltas_and_assistant_messages_are_spoken(self):
        for name, event in (("claude", {"type": "stream_event", "event":
                                      {"delta": {"type": "text_delta", "text": "ok"}}}),
                            ("gemini", {"type": "message", "role": "assistant", "content": "ok"})):
            received = []
            read = brains._cli_stream(name, received.append)
            read('{"type":"message","role":"user","content":"private"}\n')
            read('{"type":"stream_event","event":{"delta":{"type":"thinking_delta","thinking":"private"}}}\n')
            for c in json.dumps(event) + "\n":
                read(c)
            self.assertEqual(received, ["ok"])

    def test_real_child_duplex_pipes_unicode_and_timeout(self):
        chunks = []
        program = "import sys; print('я'*40000,flush=True); print(len(sys.stdin.read()))"
        result = brains._run([sys.executable, "-I", "-c", program], "x"*100000, "/tmp", {}, 5, chunks.append)
        self.assertEqual(result, "".join(chunks))
        self.assertEqual(result, "я"*40000 + "\n100000\n")
        chunks.clear()
        result = brains._run([sys.executable, "-I", "-c", program], "x", "/tmp", {}, 5, chunks.append, capture=False)
        self.assertEqual(result, "")
        self.assertEqual("".join(chunks), "я"*40000 + "\n1\n")
        with self.assertRaises(subprocess.TimeoutExpired):
            brains._run([sys.executable, "-I", "-c", "import time; time.sleep(10)"],
                        "hi", "/tmp", {}, .15, chunks.append)

    def test_worker_emits_all_sentences_and_a_bounded_final_message(self):
        def ask(*, emit, **_):
            emit("One. Two. Thr")
            emit("ee.")
            return "One. Two. Three." + "x"*1000
        data = dict(settings=settings.resolve(dict(brain="builtin")), text="hi", history=[], image=None)
        out = io.StringIO()
        with patch("sys.stdin", io.StringIO(json.dumps(data))), patch("sys.stdout", out), patch("brains.ask", ask):
            session.worker()
        a, b, end = map(json.loads, out.getvalue().splitlines())
        self.assertEqual((a, b), ({"part": "One."}, {"part": "One. Two."}))
        self.assertEqual(len(end["answer"]), 900)

    def test_code_and_links_are_not_spoken(self):
        ticks = chr(96) * 3
        self.assertEqual(spoken_text(f"**Intro** {ticks}py\nimport os\n{ticks} [Help](https://example.org)"), "Intro Help")
        self.assertEqual(spoken_text(f"Intro {ticks}unfinished."), "Intro")


def turn(text, incomplete=False):
    return Mock(**{"result.return_value": (text, incomplete)})


class Conversation(unittest.TestCase):
    def setUp(self):
        self.cfg = settings.resolve(dict(language="en", mode="hybrid", brain="codex", interrupt=False))
        self.enterContext(patch("session.locked", return_value=False))
        self.engine = self.enterContext(patch("session.Speech")).return_value
        self.engine.say.return_value = None
        self.answer = self.enterContext(patch("session.Answer"))
        self.display = Mock()

    def run_turns(self, *turns):
        self.engine.listen.side_effect = [*turns, None]
        session.conversation(self.cfg, self.display, False, None)

    def test_first_sentence_spoken_before_final_without_repeating(self):
        job = self.answer.return_value
        job.result.side_effect = [{"part": "Red."}, {"part": "Red. Blue."}, "Red. Blue. Green."]
        self.run_turns(turn("What colors are there?"))
        self.assertEqual(self.engine.say.call_args_list, [call("Red."), call("Blue."), call("Green.")])
        job.close.assert_called_once()

    def test_cancel_in_chat_mode_leaves_microphone_available(self):
        self.cfg["mode"] = "cloud"
        self.answer.return_value.ready.return_value = False
        self.run_turns(turn("What is that?"), turn("Cancel answer"), turn("Another question."), turn("Stop"))
        self.assertEqual(self.answer.call_count, 2)
        self.assertEqual(self.answer.return_value.close.call_count, 2)
        self.engine.say.assert_not_called()

    def test_pause_in_a_question_sends_one_request_and_keeps_commands_local(self):
        self.answer.return_value.ready.return_value = False
        with patch("actions.execute") as execute:
            self.run_turns(turn("Tell me about", True), turn("planet Earth"),
                           turn("Cancel answer"), turn("Tell me about", True), turn("Open terminal"))
            execute.assert_called_once_with(dict(route="command", action="launch", value="terminal"))
        self.answer.assert_called_once()
        self.assertEqual(self.answer.call_args.args[1], "Tell me about planet Earth")

    def test_focus_is_captured_before_dictation_and_stop_is_literal(self):
        self.engine.listen.return_value = turn("Stop")
        with patch("computer.target", return_value="original") as target, patch("computer.run", return_value="Done") as run, \
                patch("session.time.sleep"):
            self.engine.listen.side_effect = lambda *_a, **_k: turn("Stop") if target.called else None
            session.conversation(self.cfg, self.display, True, None, task="type")
            run.assert_called_once()
            self.assertEqual(run.call_args.args, (self.cfg, "type", "Stop", "original"))
            self.assertTrue(callable(run.call_args.kwargs["confirm_terminal"]))
            self.answer.assert_not_called()

    def test_switch_installed_voice_without_stopping_conversation(self):
        self.assertEqual(session.route("Use a male voice", {**self.cfg, "reply_language": "ru"})["value"], "ru-dmitri")
        self.assertEqual(session.route("Next voice", self.cfg)["value"], "en-ryan")
        with patch("menu.ensure_voice", return_value=True), patch("settings.load", side_effect=lambda patch: settings.resolve(dict(language="en", **patch))) as save:
            self.run_turns(turn("Change voice to Ryan"), turn("Stop listening"))
            save.assert_called_once_with({"voice": "en-ryan", "speak": True})
            self.assertEqual(self.cfg["voice"], "en-ryan")
            self.assertEqual(self.engine.listen.call_count, 2)
            self.answer.assert_not_called()
