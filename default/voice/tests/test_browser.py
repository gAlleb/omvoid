"""Private-pipe protocol tests with no real network, browser or desktop."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import browser


class BrowserTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("socket.getaddrinfo", side_effect=AssertionError("unexpected DNS")))
        self.enterContext(patch("time.sleep"))
        self.spawn = self.enterContext(patch("os.posix_spawn", return_value=123))
        self.enterContext(patch("shutil.which", return_value="/usr/bin/chromium"))
        self.kill = self.enterContext(patch("os.killpg"))
        self.enterContext(patch("os.waitpid", return_value=(123, 0)))
        self.folder = self.enterContext(tempfile.TemporaryDirectory())
        self.b = browser.Browser(dict(WAYLAND_DISPLAY="nested", VOICE_LANGUAGE="ru"), self.folder)
        self.addCleanup(self.b.close)

    def test_pipe_only_private_profile_and_cleanup(self):
        exe, argv, env = self.spawn.call_args.args
        self.assertIn("--remote-debugging-pipe", argv)
        self.assertNotIn("--remote-debugging-port", " ".join(argv))
        self.assertNotIn("--no-sandbox", argv)
        self.assertIn("--incognito", argv)
        self.assertIn("--user-data-dir=" + str(self.b.profile), argv)
        self.assertEqual(env["HOME"], self.folder)
        actions = self.spawn.call_args.kwargs["file_actions"]
        self.assertEqual([a[2] for a in actions if a[0] == os.POSIX_SPAWN_DUP2], [3, 4])
        self.assertTrue(self.spawn.call_args.kwargs["setsid"])
        with self.assertRaises(FileExistsError):
            browser.Browser({}, self.folder)
        self.b.close()
        self.b.close()
        self.kill.assert_called_once()
        self.assertFalse(self.b.profile.exists())

    def test_urls_have_no_credentials_private_addresses_or_other_schemes(self):
        for url in ("https://Docs.Example.org:443/manual#keys", "https://example.org/?q=%D1%8F+Mango"):
            self.assertTrue(browser.public_url(url), url)
        for url in ("http://example.org", "chrome://settings", "javascript:alert(1)", "file:///etc/hosts",
                    "https://example.org:8443", "https://127.0.0.1", "https://[::1]", "https://[bad", "https://10.1.1.1",
                    "https://localhost", "https://a.localhost", "https://printer.local", "https://x.internal",
                    "https://u@foo.org", "https://foo.org\\@evil.org", "https://a:b@foo.org", "https://foo.org/\n",
                    "https://foo.org/%0a", "https://foo.org/?access_token=hidden", "https://foo.org/?%70assword=x",
                    "https://foo.org/" + "x" * 2048):
            self.assertFalse(browser.public_url(url), url)
            with self.assertRaises(ValueError):
                self.b.open(url)

    def test_startup_is_never_confirmed_automatically(self):
        self.b._call = Mock(return_value={"targetInfos": [dict(type="page", url="chrome://brave-origin-startup/"),
                                                          dict(type="page", url="about:blank")]})
        with self.assertRaisesRegex(RuntimeError, "Покажи стол агента"):
            self.b.open("https://example.org")
        self.assertEqual({c.args[0] for c in self.b._call.call_args_list}, {"Target.getTargets"})

    def test_after_setup_only_a_new_verified_blank_tab_can_be_used(self):
        for url in ("about:blank", "https://example.org/"):
            self.b._call = Mock(side_effect=[
                {"targetInfos": [dict(type="page", url="brave://newtab/", targetId="setup")]},
                {"targetId": "new"}, {"targetInfo": dict(targetId="new", url=url)},
                {}, {"sessionId": "tab"}, {}])
            self.b.session = None
            if url != "about:blank":
                with self.assertRaises(RuntimeError):
                    self.b._attach()
                self.assertIsNone(self.b.session)
            else:
                self.b._attach()
                self.assertEqual(self.b._call.call_args_list[4].kwargs["targetId"], "new")

    @patch("os.read")
    @patch("os.write")
    @patch("select.select", return_value=([1], [], []))
    def test_split_frames_and_blocked_redirects(self, select, write, read):
        def event(method, url):
            return json.dumps(dict(method="Fetch.requestPaused",
                                   params=dict(requestId="request", request=dict(method=method, url=url)))).encode() + b"\0"
        read.side_effect = [event("GET", "https://example.org/") + event("POST", "https://example.org/form"),
                            event("GET", "http://localhost") + b'{"id":1,', b'"result":{"ok":true}}\0']
        self.assertEqual(self.b._call("Page.navigate", url="https://example.org/"), {"ok": True})
        self.assertEqual([json.loads(c.args[1][:-1])["method"] for c in write.call_args_list],
                         ["Page.navigate", "Fetch.continueRequest", "Fetch.failRequest", "Fetch.failRequest"])

    def test_snapshot_uses_only_fixed_code_and_the_loaded_document(self):
        url = "https://example.org/search?q=untrusted"
        links = [dict(title="bad", url="http://localhost/")] + [
            dict(title=str(i), url=f"https://example.org/{i}") for i in range(20)]
        doc = dict(url=url, title="Example", text="visible", links=links)
        self.b._call = Mock(side_effect=[
            {"targetInfos": [dict(type="page", url="about:blank", targetId="blank")]},
            {}, {"sessionId": "session"}, {}, {"loaderId": "new"},
            {"frameTree": {"frame": dict(id="frame", url="about:blank", loaderId="old")}},
            {"frameTree": {"frame": dict(id="frame", url=url, loaderId="new")}},
            {"executionContextId": 2}, {"result": {"value": doc}}])
        result = self.b.open(url)
        self.assertEqual(result["links"], links[1:16])
        call = self.b._call.call_args
        self.assertEqual(call.args[0], "Runtime.evaluate")
        self.assertEqual(call.kwargs["expression"], browser._VISIBLE)
        self.assertNotIn("untrusted", call.kwargs["expression"])
        self.assertEqual(call.kwargs["contextId"], 2)

    def test_hidden_desktop_scrolls_once_in_the_verified_document(self):
        self.b.session = "session"
        url = "https://example.org/test"
        frame = {"frameTree": {"frame": dict(id="frame", url=url)}}
        world = {"executionContextId": 2}
        doc = dict(url=url, text="after", links=[])
        for direction, factor in (("up", "-0.8"), ("down", "0.8")):
            self.b._call = Mock(side_effect=[frame, world, {}, {"result": {"value": None}},
                                             frame, world, {"result": {"value": doc}}])
            self.assertEqual(self.b.scroll(direction)["text"], "after")
            scripts = [c.kwargs for c in self.b._call.call_args_list if c.args[0] == "Runtime.evaluate"]
            self.assertEqual(len(scripts), 3)
            self.assertIn("innerHeight * " + factor, scripts[0]["expression"])
            self.assertEqual(scripts[0]["contextId"], 2)
            self.assertEqual([s["expression"] for s in scripts[1:]], [browser._VISIBLE] * 2)

    def test_rejects_bad_navigation_or_private_document_before_reading(self):
        self.b.session = "session"
        self.b._call = Mock(side_effect=[{"errorText": "denied"}, {"frameTree": {"frame": dict(url="file:///tmp/x")}}])
        with self.assertRaises(RuntimeError):
            self.b.open("https://example.org")
        with self.assertRaises(RuntimeError):
            self.b.snapshot()
        self.assertEqual(self.b._call.call_count, 2)
        with self.assertRaises(ValueError):
            self.b.scroll("click")
