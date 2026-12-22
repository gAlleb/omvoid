"""No account clients, secrets, network, keyring or graphical session required."""

import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import brains
import menu
import settings


class Credentials(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {}, clear=True))
        self.run = self.enterContext(patch("brains.subprocess.run"))
        self.enterContext(patch("brains._executable", side_effect=lambda name: f"/fake/{name}"))
        self.secret = self.enterContext(patch("menu._secret_input", return_value="test-only"))
        self.dialog = self.enterContext(patch("menu.dialog"))
        self.cfg = settings.resolve(dict(language="en"))

    def choose(self, *steps):
        self.dialog.side_effect = steps
        return menu.provider_settings(menu.labels(self.cfg), menu.PROVIDERS, self.cfg)

    def test_passive_overview_and_cancel_do_not_access_accounts(self):
        for lang in settings.LANGUAGES:
            self.cfg["language"] = lang
            self.assertIsNone(self.choose(None))
            self.assertIn(menu._CREDENTIALS["installed"][settings.LANGUAGES.index(lang)],
                          self.dialog.call_args.args[2]["codex"])
        self.assertIsNone(self.choose("codex", None))
        self.assertIsNone(self.choose("openrouter", "model", False))
        self.assertIsNone(self.choose("openai", "model", True, None))
        self.assertEqual(self.choose("claude", "skip", True)["brain"], "claude")
        self.run.assert_not_called()
        self.secret.assert_not_called()

    def test_login_status_requires_deliberate_check_and_no_interactive_prompt(self):
        self.run.return_value = Mock(stdout=b'{"loggedIn":true}', returncode=0)
        for name, subcommand in (("codex", "login"), ("claude", "auth")):
            self.assertEqual(self.choose(name, "check", True)["brain"], name)
            args, kwargs = self.run.call_args
            self.assertEqual(args[0], [f"/fake/{name}", subcommand, "status"])
            self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
            self.assertIn("Signed in", self.dialog.call_args.args[3])
        self.run.return_value.stdout = b'{"loggedIn":false}'
        self.assertIsNone(self.choose("claude", "check"))
        self.run.side_effect = subprocess.TimeoutExpired(["fake"], 5)
        self.assertFalse(brains.signed_in("codex"))

    def test_env_never_looks_up_a_secret_or_falls_back(self):
        self.cfg.update(brain="openai", key_env="MY_VOICE_KEY")
        patch_ = self.choose("openai", "test", True, "env")
        self.assertEqual(patch_["key_env"], "MY_VOICE_KEY")
        os.environ["OPENAI_API_KEY"] = "other"
        with self.assertRaises(RuntimeError):
            brains._key("openai", patch_)
        os.environ["MY_VOICE_KEY"] = "expected"
        self.assertEqual(brains._key("openai", patch_), "expected")
        self.assertEqual(self.choose("gemini", True, "env")["key_env"], "GEMINI_API_KEY")
        self.run.assert_not_called()

    def test_store_only_on_stdin_and_reuse_explicitly(self):
        patch_ = self.choose("openai", "model", True, "store")
        self.assertEqual(patch_["key_env"], brains.KEYRING)
        self.assertNotIn("test-only", str(settings.resolve(patch_)))
        args, kwargs = self.run.call_args
        self.assertEqual(args[0][:2], ["secret-tool", "store"])
        self.assertNotIn("test-only", str(args))
        self.assertEqual(kwargs["input"], "test-only")
        self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)
        self.run.return_value.stdout = "stored"
        self.assertEqual(brains._key("openai", patch_), "stored")
        self.assertEqual(self.run.call_args.args[0][:2], ["secret-tool", "lookup"])
        self.secret.return_value = None
        self.run.reset_mock()
        self.assertIsNone(self.choose("openai", "model", True, "store"))
        self.run.assert_not_called()

    def test_custom_credentials_are_bound_to_full_https_destination(self):
        self.run.return_value.stdout = "stored"
        addresses = ("https://a.example/v1", "https://b.example/v1", "https://a.example:3443/v1", "https://a.example/v2")
        lookups = set()
        for address in addresses:
            patch_ = self.choose("custom", "model", address, True, "saved")
            self.assertEqual(patch_["key_env"], brains.KEYRING)
            argv = self.run.call_args.args[0]
            self.assertEqual(argv[argv.index("endpoint") + 1], address + "/chat/completions")
            lookups.add(tuple(argv))
        self.assertEqual(len(lookups), len(addresses))
        self.run.reset_mock()
        for brain in ("custom", "local", "ollama"):
            with self.assertRaises(RuntimeError):
                brains._key(brain, dict(key_env=brains.KEYRING, endpoint="http://localhost"))
        self.run.assert_not_called()

    def test_missing_or_invalid_saved_secret_never_uses_environment(self):
        os.environ["OPENAI_API_KEY"] = "different"
        cfg = dict(brain="openai", model="model", key_env=brains.KEYRING)
        with patch("brains.http.client.HTTPSConnection") as connection:
            for result in (Mock(stdout=""), Mock(stdout="injected\nline"), FileNotFoundError(),
                           subprocess.CalledProcessError(1, ["fake"], stderr="test-only")):
                self.run.side_effect = [result]
                with self.assertRaises(RuntimeError) as error:
                    brains.ask("Question", cfg, [])
                self.assertNotIn("test-only", str(error.exception))
            connection.assert_not_called()


if __name__ == "__main__":
    unittest.main()
