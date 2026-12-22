"""Provider tests with fake network responses and command processes only."""

import base64
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import brains


PNG = b"\x89PNG\r\n\x1a\nsample"
TEXT = '--help $(echo test)\n@/etc/passwd "hi"'


class VoiceBrains(unittest.TestCase):
    def setUp(self):
        self.http = self.enterContext(patch("brains.http.client.HTTPConnection"))
        self.https = self.enterContext(patch("brains.http.client.HTTPSConnection"))
        self.spawn = self.enterContext(patch("brains.subprocess.Popen"))
        self.process = self.spawn.return_value.__enter__.return_value
        self.process.returncode = 0
        self.process.communicate.return_value = (b"ok\n", None)
        self.enterContext(patch.dict(os.environ, {"PATH": "", "MISE_DATA_DIR": "/nonexistent"}, clear=True))

    def reply(self, cls, data, status=200):
        response = cls.return_value.getresponse.return_value
        response.status = status
        response.read.return_value = json.dumps(data).encode()

    def test_discovery_skips_lazy_wrappers_and_mise_shims(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            env = {"MISE_DATA_DIR": str(root / "mise"),
                   "PATH": os.pathsep.join([str(root), str(root / "mise/shims"), "."])}
            os.environ.update(env)
            for relative in ("codex", "gemini", "mise/shims/gemini", "mise/installs/codex/latest/bin/codex",
                             "mise/installs/claude/global/claude", "ollama"):
                file = root / relative
                file.parent.mkdir(parents=True, exist_ok=True)
                lazy = relative in ("codex", "gemini")
                file.write_text("#!/bin/bash\n# omvoid-mise-stub fake" if lazy else "#!/bin/sh\n")
                if relative != "ollama":
                    file.chmod(0o700)
            self.assertEqual(brains.available(), {
                "codex": str(root / "mise/installs/codex/latest/bin/codex"),
                "claude": str(root / "mise/installs/claude/global/claude"),
            })
        self.spawn.assert_not_called()
        self.http.assert_not_called()
        self.https.assert_not_called()

    def test_refuse_before_dispatch(self):
        for options in (
            {}, {"brain": "off"}, {"brain": "unknown"}, {"brain": "codex"},
            {"brain": "claude", "model": "--help"}, {"brain": "local"},
            {"brain": "ollama", "model": "example:cloud"}, {"brain": "custom", "model": "x"},
            {"brain": "openai", "model": "x"}, {"brain": "openrouter", "model": "x"},
            {"brain": "openai", "model": "x", "key_env": "not a valid name"},
            {"brain": "local", "model": "x", "timeout": -1},
            {"brain": "local", "model": "x", "timeout": float("nan")},
            {"brain": "local", "model": "x", "timeout": 99999},
        ):
            with self.subTest(options=options), self.assertRaises(RuntimeError):
                brains.ask(TEXT, options, [])
        for brain, url in (
            ("local", "https://remote.example"), ("ollama", "https://127.0.0.1.evil.example"),
            ("local", "http://localhost@evil.example"), ("custom", "http://external.example/v1"),
            ("custom", "file:///tmp/test"), ("custom", "https://test.example/?key=secret"),
        ):
            with self.subTest(url=url), self.assertRaises(RuntimeError):
                brains.ask(TEXT, {"brain": brain, "endpoint": url, "model": "x"}, [], PNG)
        with self.assertRaises(RuntimeError):
            brains.ask(TEXT, {"brain": "local", "model": "m"}, [], b"non-png")
        with self.assertRaises(RuntimeError):
            brains.ask([{"type": "image_url"}], {"brain": "local", "model": "m"}, [])
        self.http.assert_not_called()
        self.https.assert_not_called()
        self.spawn.assert_not_called()

    def test_local_vision_and_history(self):
        self.reply(self.http, {"choices": [{"message": {"content": " local "}}]})
        settings = {"brain": "local", "language": "ru", "model": "test", "timeout": 9,
                    "endpoint": "http://[::1]:8080/v1/"}
        history = [{"role": "system", "content": "discard"},
                   {"role": "user", "content": "first", "images": ["discard"]},
                   {"role": "assistant", "content": "second"}]
        self.assertEqual(brains.ask(TEXT, settings, history, PNG), "local")
        self.http.assert_called_once_with("::1", 8080, timeout=9)
        method, url, raw, headers = self.http.return_value.request.call_args.args
        self.assertEqual((method, url), ("POST", "/v1/chat/completions"))
        self.assertNotIn("Authorization", headers)
        self.assertNotIn(b"discard", raw)
        messages = json.loads(raw)["messages"]
        self.assertIn("Russian", messages[0]["content"])
        self.assertEqual([m["role"] for m in messages], ["system", "user", "assistant", "user"])
        self.assertEqual(messages[-1]["content"][0]["text"], TEXT)
        self.assertEqual(messages[-1]["content"][1]["image_url"]["url"],
                         "data:image/png;base64," + base64.b64encode(PNG).decode())
        self.https.assert_not_called()

    def test_ollama_vision(self):
        self.reply(self.http, {"message": {"content": "seen"}})
        self.assertEqual(brains.ask(TEXT, {"brain": "ollama", "model": "v"}, [], PNG), "seen")
        self.http.assert_called_once_with("127.0.0.1", 11434, timeout=60)
        _, url, body, _ = self.http.return_value.request.call_args.args
        self.assertEqual(url, "/api/chat")
        payload = json.loads(body)
        self.assertFalse(payload["stream"])
        self.assertEqual(payload["messages"][-1]["images"], [base64.b64encode(PNG).decode()])

    def test_remote_is_explicit_and_provider_urls_are_pinned(self):
        os.environ.update({"OPENAI_API_KEY": "one", "OPENROUTER_API_KEY": "two", "MY_KEY": "three"})
        self.reply(self.https, {"choices": [{"message": {"content": "answer"}}]})
        for brain, host, prefix, key in (
            ("openai", "api.openai.com", "/v1", "one"),
            ("openrouter", "openrouter.ai", "/api/v1", "two"),
            ("custom", "model.example", "/llm/v1", "three"),
        ):
            settings = {"brain": brain, "model": "m", "endpoint": "https://model.example/llm/v1"}
            if brain == "custom":
                settings["key_env"] = "MY_KEY"
            self.assertEqual(brains.ask(TEXT, settings, []), "answer")
            self.https.assert_called_with(host, None, timeout=60)
            _, path, body, headers = self.https.return_value.request.call_args.args
            self.assertEqual(path, prefix + "/chat/completions")
            self.assertEqual(headers["Authorization"], "Bearer " + key)
            self.assertEqual(json.loads(body)["messages"][-1]["content"], TEXT)
        self.http.assert_not_called()

    def test_failure_is_private_and_never_redirects(self):
        for status, data in ((307, {"message": "private"}), (200, {"error": "private"}),
                             (200, {"choices": [{"message": {"content": ""}}]})):
            self.reply(self.http, data, status)
            with self.assertRaises(RuntimeError) as error:
                brains.ask(TEXT, {"brain": "local", "model": "m"}, [], PNG)
            self.assertNotIn("private", str(error.exception))
        self.assertEqual(self.http.call_count, 3)
        self.https.assert_not_called()
        self.spawn.assert_not_called()

    @patch("brains._executable", return_value="/bin/codex")
    def test_codex_prompt_only_on_stdin(self, binary):
        def read_image(payload, timeout):
            argv = self.spawn.call_args.args[0]
            self.assertEqual(Path(argv[argv.index("--image") + 1]).read_bytes(), PNG)
            return b"reply\n", None

        os.environ.update({"ANTHROPIC_API_KEY": "secret", "NODE_OPTIONS": "--require not-a-hook"})
        self.process.communicate.side_effect = read_image
        self.assertEqual(brains.ask(TEXT, {"brain": "codex", "model": "test"}, [], PNG), "reply")
        args = self.spawn.call_args.args[0]
        self.assertEqual(args[:6], ["/bin/codex", "-a", "never", "exec", "--sandbox", "read-only"])
        self.assertIn('web_search="disabled"', args)
        for flag in ("--ephemeral", "--ignore-user-config", "--no-subagents", "shell_tool",
                     "unified_exec", "hooks", "apps", "plugins", "computer_use", "view_image"):
            self.assertIn(flag, args)
        self.assertFalse(self.spawn.call_args.kwargs.get("shell"))
        self.assertNotIn("ANTHROPIC_API_KEY", self.spawn.call_args.kwargs["env"])
        self.assertNotIn("NODE_OPTIONS", self.spawn.call_args.kwargs["env"])
        self.assertFalse(self.spawn.call_args.kwargs["cwd"].exists())
        self.assertNotIn(TEXT, args)
        payload = self.process.communicate.call_args.args[0]
        self.assertNotIn(b"@/etc", payload)
        self.assertEqual(json.loads(payload)[-1]["content"], TEXT)

    @patch("brains._executable", return_value="/bin/codex")
    def test_research_is_web_only_and_has_no_prior_context(self, binary):
        cfg = dict(brain="codex", language="en", mode="hybrid", _research=True)
        for change in (dict(brain="builtin"), dict(mode="local"), dict(mode="cloud"), dict(remote_stt=True)):
            with self.assertRaises(RuntimeError):
                brains.ask("Check the docs", {**cfg, **change}, [])
        for extras in (dict(history=[dict(role="user", content="secret")]), dict(image=PNG), dict(task="edit")):
            with self.assertRaises(RuntimeError):
                brains.ask("Check the docs", cfg, **{"history": [], **extras})
        self.spawn.assert_not_called()
        brains.ask("Check the docs", cfg, [])
        argv = self.spawn.call_args.args[0]
        self.assertIn('web_search="live"', argv)
        self.assertIn("shell_tool", argv)
        self.assertIn("read-only", argv)
        self.assertIn("Use web search", json.loads(self.process.communicate.call_args.args[0])[0]["content"])

    @patch("brains._executable", return_value="/bin/claude")
    def test_claude_tools_disabled_and_png_on_stdin(self, binary):
        self.process.communicate.return_value = (b'{"type":"result","result":"yes"}\n', None)
        self.assertEqual(brains.ask(TEXT, {"brain": "claude"}, [], PNG), "yes")
        args = self.spawn.call_args.args[0]
        self.assertEqual(args[args.index("--tools") + 1], "")
        for flag in ("--restricted", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence"):
            self.assertIn(flag, args)
        self.assertNotIn(TEXT, args)
        content = json.loads(self.process.communicate.call_args.args[0])["message"]["content"]
        self.assertEqual(base64.b64decode(content[-1]["source"]["data"]), PNG)

    @patch("brains._executable", return_value="/bin/gemini")
    def test_gemini_no_tools_or_images(self, binary):
        with self.assertRaises(RuntimeError):
            brains.ask(TEXT, {"brain": "gemini"}, [])
        os.environ["GEMINI_API_KEY"] = "private"
        with self.assertRaisesRegex(RuntimeError, "Screen"):
            brains.ask(TEXT, {"brain": "gemini"}, [], PNG)
        self.spawn.assert_not_called()

        def verify_policy(payload, timeout):
            argv = self.spawn.call_args.args[0]
            self.assertNotIn("private", argv)
            self.assertNotIn(TEXT, argv)
            path = Path(argv[argv.index("--admin-policy") + 1])
            self.assertIn('toolName = "*"\ndecision = "deny"', path.read_text())
            return b"ok", None

        self.process.communicate.side_effect = verify_policy
        self.assertEqual(brains.ask(TEXT, {"brain": "gemini"}, []), "ok")

    @patch("brains._executable", return_value="/bin/claude")
    @patch("brains.os.killpg")
    def test_timeout_and_cancellation_reap_process_group(self, kill, binary):
        before = signal.getsignal(signal.SIGTERM)
        self.process.returncode = None
        self.process.pid = 123
        for stop, error in ((subprocess.TimeoutExpired("claude", 2), RuntimeError),
                            (SystemExit(143), SystemExit)):
            self.process.communicate.side_effect = stop
            with self.assertRaises(error):
                brains.ask(TEXT, {"brain": "claude", "timeout": 2}, [])
            kill.assert_called_with(123, signal.SIGKILL)
            self.assertIs(signal.getsignal(signal.SIGTERM), before)
        self.assertEqual(kill.call_count, 2)
