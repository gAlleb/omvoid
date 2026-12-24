"""No real network, browser or approval prompts."""

import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lookup


class Lookup(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("session.locked", return_value=False))
        self.cfg = dict(language="ru", mode="hybrid")
        self.approve = self.enterContext(patch("lookup.review.review", return_value=True))
        self.https = self.enterContext(patch("lookup.http.client.HTTPSConnection"))
        self.conn = self.https.return_value
        self.response = self.conn.getresponse.return_value
        self.response.status = 200

    def test_only_explicit_lookups_preserve_query(self):
        for lang, source, text in (
            ("en", "wikipedia", "Search Wikipedia for"), ("en", "news", "Read the news about"),
            ("ru", "wikipedia", "Найди в Википедии"), ("ru", "news", "Прочитай новости про"),
            ("de", "wikipedia", "Suche auf Wikipedia nach"), ("de", "news", "Lies die Nachrichten über"),
            ("es", "wikipedia", "Busca en Wikipedia"), ("es", "news", "Lee las noticias sobre"),
        ):
            self.assertEqual(lookup.parse(f"{text} Void Linux.", lang),
                             dict(action="lookup", value=source, query="Void Linux"))
        for text in ("Кто такой Тьюринг?", "Не найди в Википедии Void", "Прочитай новости",
                     "Найди в Википедии ---", "Найди в Википедии Тест\nскрыто", "Прочитай новости про " + "x" * 201):
            self.assertIsNone(lookup.parse(text, "ru"))

    def test_mode_and_review_guard_every_request(self):
        decision = lookup.parse("Прочитай новости про Void", "ru")
        for mode in ("local", "cloud"):
            self.assertIsNone(lookup.run(dict(self.cfg, mode=mode), decision))
        self.assertIsNone(lookup.run(self.cfg, dict(decision, value="http://example.com")))
        self.approve.assert_not_called()
        self.approve.return_value = False
        self.assertIsNone(lookup.run(self.cfg, decision))
        self.approve.assert_called_once_with(self.cfg, "https://news.google.com", "Отправить этот запрос?", "Void", "Найти",
                                             kind="search")
        self.https.assert_not_called()

    def test_wikipedia_extract_with_encoded_query(self):
        query = "C++ & extra=1"
        decision = lookup.parse("Найди в Википедии " + query, "ru")
        self.response.read1.side_effect = [json.dumps({"query": {"pages": [{"extract": "A\nB"}]}}).encode(), b""]
        self.assertEqual(lookup.run(self.cfg, decision), "A B")
        self.assertEqual(self.approve.call_args.args[1:4], ("https://ru.wikipedia.org", "Отправить этот запрос?", query))
        self.https.assert_called_once_with("ru.wikipedia.org", timeout=6)
        params = parse_qs(urlsplit(self.conn.request.call_args.args[1]).query)
        self.assertEqual(params["gsrsearch"], [query])
        self.assertNotIn("extra", params)
        self.conn.close.assert_called_once()

    def test_three_headlines_only_and_never_fetch_links(self):
        decision = lookup.parse("Прочитай новости про Void", "ru")
        items = "".join(f"<item><title>{i}</title><link>https://invalid</link></item>" for i in range(5))
        self.response.read1.side_effect = [f"<rss><channel>{items}</channel></rss>".encode(), b""]
        self.assertEqual(lookup.run(self.cfg, decision), "0. 1. 2")
        self.https.assert_called_once_with("news.google.com", timeout=6)
        self.conn.request.assert_called_once()

    def test_no_redirects_oversized_or_unsafe_documents(self):
        decision = lookup.parse("Прочитай новости про Void", "ru")
        self.response.status = 302
        with self.assertRaisesRegex(RuntimeError, "HTTP 302"):
            lookup.run(self.cfg, decision)
        self.https.assert_called_once()
        self.response.read1.assert_not_called()
        self.response.status = 200
        for block in (b"x" * (lookup._LIMIT + 1), b"<!DOCTYPE rss><rss/>", b"<rss>"):
            self.response.read1.side_effect = [block, b""]
            with self.assertRaises(RuntimeError):
                lookup.run(self.cfg, decision)

    def test_english_feed_uses_canonical_locale_without_redirects(self):
        self.response.read1.side_effect = [b"<rss/>", b""]
        lookup.run(dict(self.cfg, language="en"), lookup.parse("Read news about Linux", "en"))
        self.assertIn("hl=en-US", self.conn.request.call_args.args[1])


if __name__ == "__main__":
    unittest.main()
