"""Offline project-agent turns, using only synthetic CLI events."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent


THREAD = "01a2a17e-e064-78d1-935b-54a89a3a9693"
REQUEST = "--help $(touch surprise) @/etc/passwd"


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.cfg = dict(mode="hybrid", language="en", reply_language="en", brain="codex",
                        agent_access="read", timeout=17)
        self.enterContext(patch("brains._executable", side_effect=lambda name: "/bin/" + name))
        self.runner = self.enterContext(patch("brains._run"))
        self.runner.side_effect = self.emit
        self.events = []

    def emit(self, args, prompt, root, env, timeout, *, emit, capture=True):
        self.assertFalse(capture)
        raw = "\n".join(json.dumps(record) for record in self.events)
        for offset in range(0, len(raw), 27):
            emit(raw[offset:offset + 27])

    def codex(self, text):
        self.events = [dict(type="thread.started", thread_id=THREAD),
                       dict(type="item.started", item=dict(type="command_execution", command="sensitive")),
                       dict(type="item.completed", item=dict(type="agent_message", text=text)),
                       dict(type="turn.completed")]

    def test_codex_repeats_permissions_on_resume_and_keeps_input_off_argv(self):
        self.codex("Done")
        progress = []
        thread = None
        for mode in ("read", "workspace", "read"):
            cfg = dict(self.cfg, agent_access=mode, model="test")
            answer, thread = agent.run(cfg, self.root, REQUEST, thread, progress=progress.append)
            self.assertEqual((answer, thread), ("Done", THREAD))
            args, prompt, cwd, _, timeout = self.runner.call_args.args
            self.assertEqual((cwd, timeout), (self.root, 17))
            self.assertNotIn(REQUEST, args)
            self.assertEqual(json.loads(prompt.splitlines()[-1]), {"request": REQUEST})
            self.assertNotIn("@", prompt)
            for flag in ("--ignore-user-config", "--ignore-rules", 'approval_policy="never"',
                         'default_permissions="voice"', "permissions.voice.network.enabled=false",
                         "hooks", "plugins", "apps", "multi_agent_v2"):
                self.assertIn(flag, args)
            self.assertFalse(any("bypass" in flag or "danger" in flag for flag in args))
            spec = next(x for x in args if x.startswith("permissions.voice.filesystem="))
            roots = tomllib.loads(spec)["permissions"]["voice"]["filesystem"][":workspace_roots"]
            self.assertEqual(roots["."], "write" if mode == "workspace" else "read")
            self.assertEqual(roots[".git"], "read")
            if len(progress) > 1:
                self.assertEqual(args[-3:], ["resume", THREAD, "-"])
        self.assertEqual(progress, ["command"] * 3)

    def test_claude_has_no_command_tools_even_when_trusted(self):
        self.events = [dict(type="assistant", message=dict(content=[dict(type="tool_use", name="Read")])),
                       dict(type="result", subtype="success", result="Answer", session_id=THREAD)]
        for access in ("read", "workspace"):
            progress = []
            cfg = dict(self.cfg, brain="claude", agent_access=access)
            result = agent.run(cfg, self.root, REQUEST, THREAD, progress=progress.append)
            self.assertEqual(result, ("Answer", THREAD))
            self.assertEqual(progress, ["read"])
            args = self.runner.call_args.args[0]
            self.assertEqual(args[-2:], ["--resume", THREAD])
            for flag in ("--safe-mode", "--strict-mcp-config", "--restricted", "--disable-slash-commands"):
                self.assertIn(flag, args)
            self.assertEqual(args[args.index("--permission-prompts") + 1], "none")
            self.assertEqual(args[args.index("--permission-mode") + 1],
                             "acceptEdits" if access == "workspace" else "dontAsk")
            tools = args[args.index("--tools") + 1]
            self.assertEqual(tools, "Read,Glob,Grep" + (",Edit,Write" if access == "workspace" else ""))

    def test_review_uses_real_diff_and_carries_result_to_followup(self):
        self.cfg["agent_access"] = "ask"
        target = self.root / "file.txt"
        target.write_text("before\n")
        self.codex(json.dumps(dict(answer="claimed success", changes=[
            dict(path="file.txt", old="before", new="after")])))
        review = Mock(return_value=False)
        self.assertEqual(agent.run(self.cfg, self.root, REQUEST, approve=review), ("Cancelled", THREAD))
        self.assertIn("-before\n+after", review.call_args.args[0])
        self.assertEqual(target.read_text(), "before\n")
        self.cfg["_agent"] = {"review": False}
        review.return_value = True
        result = agent.run(self.cfg, self.root, REQUEST, THREAD, approve=review)
        self.assertEqual(result, ("Changes applied", THREAD))
        self.assertIn("declined", self.runner.call_args.args[1])
        self.assertEqual(target.read_text(), "after\n")
        self.cfg["_agent"]["review"] = True
        self.codex('{"answer":"Looks good","changes":[]}')
        self.assertEqual(agent.run(self.cfg, self.root, REQUEST, THREAD), ("Looks good", THREAD))
        self.assertIn("was applied", self.runner.call_args.args[1])

    def test_only_a_verified_question_opens_a_followup(self):
        clarify = Mock()
        self.codex("Have you checked the test output? It shows the missing module.")
        agent.run(self.cfg, self.root, REQUEST, clarify=clarify)
        self.cfg["agent_access"] = "ask"
        self.codex('{"answer":"Do you need more detail?","changes":[]}')
        agent.run(self.cfg, self.root, REQUEST, clarify=clarify)
        review = Mock(return_value=True)
        for obj in (dict(question=""), dict(question="x" * 241), dict(question="a\nb"), dict(question=1),
                    dict(question="Choose?", changes=[dict(path="new.txt", old="", new="bad")])):
            self.codex(json.dumps(obj))
            with self.assertRaises(RuntimeError):
                agent.run(self.cfg, self.root, REQUEST, approve=review, clarify=clarify)
        self.codex('{"question":"Which module?"}')
        with self.assertRaises(RuntimeError):
            agent.run(self.cfg, self.root, REQUEST, THREAD.replace("a", "b"), clarify=clarify)
        clarify.assert_not_called()
        review.assert_not_called()
        self.assertEqual(agent.run(self.cfg, self.root, REQUEST, clarify=clarify), ("Which module?", THREAD))
        clarify.assert_called_once_with("Which module?")

    def test_free_reply_resumes_both_clients_without_granting_write_access(self):
        for brain in ("codex", "claude"):
            def response(text):
                if brain == "codex":
                    self.codex(text)
                else:
                    self.events = [dict(type="result", subtype="success", result=text, session_id=THREAD)]

            cfg = dict(self.cfg, brain=brain, agent_access="workspace")
            questions = []
            response('{"question":"Which branch?"}')
            _, thread = agent.run(cfg, self.root, REQUEST, clarify=questions.append)
            self.assertEqual(questions, ["Which branch?"])
            cfg["_agent"] = {"clarification": True}
            with self.assertRaises(RuntimeError):
                agent.run(cfg, self.root, "yes")
            response(json.dumps(dict(changes=[dict(path="new.txt", old="", new="test")])))
            review = Mock(return_value=False)
            result = agent.run(cfg, self.root, "yes", thread, approve=review)
            self.assertEqual(result, ("Cancelled", thread))
            self.assertFalse((self.root / "new.txt").exists())
            review.assert_called_once()
            args, prompt = self.runner.call_args.args[:2]
            self.assertIn(thread, args)
            self.assertEqual(json.loads(prompt.splitlines()[-1]), {"clarification": "yes"})
            self.assertIn('Read,Glob,Grep' if brain == "claude" else '"."="read"', " ".join(args))
            cfg["_agent"] = {"review": False}
            response("New task")
            agent.run(cfg, self.root, REQUEST, thread)
            args, prompt = self.runner.call_args.args[:2]
            self.assertIn('Read,Glob,Grep,Edit,Write' if brain == "claude" else '"."="write"', " ".join(args))
            self.assertIn("declined", prompt)

    def test_refuse_invalid_diff_or_file_changed_during_review(self):
        self.cfg["agent_access"] = "ask"
        review = Mock(return_value=True)
        for name, content in (("../unsafe.txt", "bad"), (".git/config", "bad"), ("large.txt", "x" * 25000)):
            self.codex(json.dumps(dict(changes=[dict(path=name, old="", new=content)])))
            with self.assertRaises(RuntimeError):
                agent.run(self.cfg, self.root, REQUEST, approve=review)
        review.assert_not_called()
        target = self.root / "file.txt"
        target.write_text("before")
        self.codex(json.dumps(dict(changes=[dict(path="file.txt", old="before", new="after")])))
        with self.assertRaises(RuntimeError):
            agent.run(self.cfg, self.root, REQUEST, approve=lambda _: target.write_text("user change"))
        self.assertEqual(target.read_text(), "user change")

    def test_replacing_project_directory_during_review_cancels_the_write(self):
        import session
        root = self.root / "project"
        root.mkdir()
        st = root.stat()
        work = dict(root=str(root), identity=(st.st_dev, st.st_ino), access="ask", session_id=None)
        self.codex(json.dumps(dict(changes=[dict(path="a.txt", old="", new="text")])))
        def accept():
            root.rename(self.root / "other")
            root.mkdir()
            return "yes\n"
        with patch("sys.stdin.readline", side_effect=accept), patch("builtins.print"), self.assertRaises(RuntimeError):
            session.agent_worker(dict(self.cfg, _agent=work), "Create a file")
        self.assertTrue((self.root / "other").is_dir())
        self.assertFalse((root / "a.txt").exists())

    def test_fail_closed_on_bad_config_or_invalid_session(self):
        for override in (dict(mode="local"), dict(mode="cloud"), dict(remote_stt=True),
                         dict(brain="gemini"), dict(agent_access="all"), dict(model="--unsafe")):
            with self.assertRaises(RuntimeError):
                agent.run(dict(self.cfg, **override), self.root, REQUEST)
        with self.assertRaises(RuntimeError):
            agent.run(self.cfg, self.root, REQUEST, "--last")
        self.runner.assert_not_called()
        self.codex("unfinished")
        with self.assertRaises(RuntimeError):
            agent.run(self.cfg, self.root, REQUEST, THREAD.replace("a", "b"))
        self.events.pop()
        with self.assertRaises(RuntimeError):
            agent.run(self.cfg, self.root, REQUEST)
        self.runner.side_effect = subprocess.TimeoutExpired("codex", 17)
        with self.assertRaisesRegex(RuntimeError, "too long"):
            agent.run(self.cfg, self.root, REQUEST)
