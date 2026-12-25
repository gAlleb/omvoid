"""Synthetic browser results and network responses only."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import session
import settings
import webread
import workspace


class Reader(unittest.TestCase):
    def setUp(self):
        self.cfg = settings.resolve(dict(language="ru", mode="hybrid", brain="codex"))
        self.lock = self.enterContext(patch("session.locked", return_value=False))
        self.review = self.enterContext(patch("review.review", return_value=True))
        self.spawn = self.enterContext(patch("subprocess.Popen"))
        self.resolve = self.enterContext(patch("socket.getaddrinfo", return_value=[(0, 0, 0, "", ("93.184.216.34", 443))]))
        self.decision = session.route("На столе агента найди в интернете документацию по Mango и выясни, как сменить окно", self.cfg)

    def test_explicit_phrases_and_plain_search(self):
        self.assertEqual(self.decision["query"], "документацию по Mango")
        for lang, text in (("ru", "Исследуй в браузере Mango"), ("en", "Research Mango in the browser"),
                           ("de", "Recherchiere im Browser Mango"), ("es", "Investiga en el navegador Mango"),
                           ("en", "On the agent desktop search the web for Mango and find out how to switch windows"),
                           ("de", "Auf dem Agenten-Desktop suche im Internet nach Mango und erkläre die Funktion"),
                           ("es", "En el escritorio del agente busca en internet Mango y explica cómo usarlo")):
            result = session.route(text, dict(self.cfg, language=lang))
            self.assertEqual((result["action"], result["value"], result["query"]), ("desk", "research", "Mango"))
        self.assertIsNone(workspace.request("Не исследуй в браузере Mango", "ru"))
        self.assertEqual(workspace.request("На столе агента найди документацию по Mango", "ru")["value"], "run")

    @patch("shutil.which", return_value=None)
    def test_missing_tools_report_void_packages_before_start(self, which):
        with self.assertRaisesRegex(RuntimeError, "xmllint.*libxml2"):
            workspace.Desktop().run(self.cfg, self.decision)
        self.review.assert_not_called()
        self.spawn.assert_not_called()

    def test_chromium_must_show_the_exact_search_and_host(self):
        url = webread.search_url("окна Mango")
        self.assertTrue(webread._matches(url, url))
        self.assertTrue(webread._matches(url.replace("+", "%20").replace("/?", "?"), url))
        for other in (url + "x", url + "&q=other", url.replace(".com", ".com.bad.org"),
                      url.replace("https:", "http:"), url.replace("html/", "settings/")):
            self.assertFalse(webread._matches(other, url))

    @patch("shutil.which", return_value="/usr/bin/chromium")
    def test_review_before_browser_and_reader(self, which):
        d = workspace.Desktop()
        d.proc, d.tmp, d.apps, d.outer = Mock(), Mock(), [], "outer"
        d.proc.poll.return_value = None
        d.tmp.name, d.env = "/tmp/fixture", {"PATH": "/usr/bin"}
        for changes in (dict(mode="local"), dict(mode="cloud"), dict(remote_stt=True), dict(brain="off")):
            with self.assertRaises(RuntimeError):
                d.run({**self.cfg, **changes}, self.decision)
        self.review.assert_not_called()
        self.review.return_value = False
        self.assertIsNone(d.run(self.cfg, self.decision))
        self.spawn.assert_not_called()
        self.review.return_value = True
        d.run(self.cfg, self.decision)
        browser, worker = self.spawn.call_args_list
        self.assertEqual(browser.args[0][-1], webread.search_url("документацию по Mango"))
        self.assertIn(browser.args[0][-1], self.review.call_args.args[3])
        self.assertNotIn("--incognito", browser.args[0])
        self.assertIn("--user-data-dir=/tmp/fixture/browser", browser.args[0])
        self.assertNotIn("VOICE_SEARCH", browser.kwargs["env"])
        self.assertTrue(worker.kwargs["start_new_session"])
        self.assertEqual(worker.kwargs["stdin"], subprocess.DEVNULL)
        self.assertEqual(worker.kwargs["stdout"], subprocess.PIPE)
        self.assertNotIn("key_env", worker.kwargs["env"]["VOICE_SEARCH"])
        for enabled in (False, True):
            d.run(dict(self.cfg, confirmations=enabled, confirm_page=not enabled), self.decision)
            info, *_ = json.loads(self.spawn.call_args.kwargs["env"]["VOICE_SEARCH"])
            self.assertIs(info["confirmations"], enabled)
            self.assertIs(info["confirm_page"], not enabled)

    def test_two_relevant_hosts_no_actions_or_literal_addresses(self):
        urls = ["http://bad.org/mango", "https://127.0.0.1/", "https://[::1]/", "https://docs.local/path",
                "https://user@bad.org/", "https://bad.org:8443/", "https://site.org/action?t=1",
                "https://duckduckgo.com/l/?uddg=https%3A%2F%2Fdocs.example.org%2Fmango",
                "https://docs.example.org/other", "https://code.example.org/mango", "https://extra.org/mango"]
        links = [("", "Mango", u, None) for u in urls] + [("", "Travel", "https://example.org/", None)]
        self.assertEqual(list(webread._select(links, "Mango")), ["https://docs.example.org/mango", "https://code.example.org/mango"])
        self.resolve.assert_not_called()

    @patch("subprocess.check_output")
    def test_dns_pinning_no_redirects_no_network_on_mixed_dns(self, call):
        self.resolve.return_value.append((0, 0, 0, "", ("10.0.0.5", 443)))
        url = "https://docs.example.org/mango"
        self.assertFalse(webread._read(url))
        call.assert_not_called()
        self.resolve.return_value.pop()
        call.return_value = b"rejected\n302 text/html"
        self.assertFalse(webread._read(url))
        self.assertIn("docs.example.org:443:93.184.216.34", call.call_args.args[0])
        self.assertNotIn("-L", call.call_args.args[0])
        call.side_effect = [b"<p>Text</p>\n200 text/html; charset=UTF-8", b"Text"]
        self.assertEqual(webread._read(url), ["Text"])
        self.assertIn("--nonet", call.call_args.args[0])

    @patch("webread._links", return_value=[("", "Mango", "https://example.org/mango", None)])
    @patch("webread._read", return_value=["Mango " * 1000])
    def test_only_reviewed_excerpts_are_returned(self, get, links):
        args = (self.cfg, "Исследуй в браузере Mango", "Mango", "Codex")
        self.review.return_value = False
        self.assertIsNone(webread.read(*args))
        self.review.return_value = True
        result = webread.read(*args)
        self.assertEqual(result["sources"], ["https://example.org/mango"])
        self.assertIn(result["sources"][0], self.review.call_args.args[3])
        self.assertEqual(json.loads(self.review.call_args.kwargs["details"])[-1]["content"], result["request"])
        self.assertLess(len(json.dumps(result, ensure_ascii=False).encode()), 64000)
        self.review.side_effect = lambda *a, **kw: setattr(self.lock, "return_value", True) or True
        self.assertIsNone(webread.read(*args))
        self.spawn.assert_not_called()
