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
        self.assertNotIn("--incognito", argv)
        self.assertIn("--disable-sync", argv)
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

    def test_brave_result_waits_for_the_destination_and_never_lists_the_intermediate_page(self):
        self.b.session = "tab"
        link = "https://search.brave.com/go/v1#result"
        page = dict(url="https://docs.python.org/3/", title="Docs", text="Python", links=[])
        self.b._call = Mock(side_effect=[
            {"loaderId":"first"},
            {"frameTree":{"frame":dict(id="tab", url=link.partition("#")[0], loaderId="first")}},
            {"frameTree":{"frame":dict(id="tab", url=page["url"], loaderId="second")}},
            {"executionContextId":2}, {"result":{"value":page}}])
        self.assertEqual(self.b.open(link), page)
        self.assertEqual(list(self.b.sources), [page["url"]])

    def test_verification_yields_control_until_the_user_returns_to_results(self):
        self.b.session = "tab"
        url = "https://search.brave.com/search?q=Python"
        frame = {"frameTree": {"frame": dict(id="tab", url=url)}}
        check = dict(url=url, title="Brave Search", text="Check", links=[])
        result = dict(check, title="Python - Brave Search", text="Docs", links=[dict(url="https://python.org/")])
        world = {"executionContextId": 2}
        self.b._call = Mock(side_effect=[frame, world, {"result": {"value": check}}, {},
                                        {}, frame, frame, world, {"result": {"value": result}}])
        with self.assertRaisesRegex(browser.VerificationRequired, "Продолжай"):
            self.b.snapshot()
        self.assertTrue(self.b.paused)
        self.assertFalse(self.b.sources)
        self.assertEqual(self.b.handoff(False), result)
        self.assertFalse(self.b.paused)
        self.assertEqual(self.b.sources, {url: "Docs"})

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

    def test_background_redirect_never_populates_the_source_cache(self):
        self.b.session = "tab"
        self.b._call = Mock(return_value={"frameTree":{"frame":dict(id="tab", url="https://other.example.org/")}})
        self.assertIsNone(self.b.snapshot(_expected="https://docs.example.org/"))
        self.b._call.assert_called_once_with("Page.getFrameTree")
        self.assertFalse(self.b.sources)

    def test_handoff_cannot_resume_on_another_origin_or_read_while_paused(self):
        self.b.session, self.b.url = "sid", "https://docs.example.org/one"
        self.b._call = Mock(return_value={"frameTree": {"frame": {"url": "https://other.example.org/"}}})
        self.b.handoff(True)
        with self.assertRaises(RuntimeError):
            self.b.snapshot()
        with self.assertRaisesRegex(RuntimeError, "origin"):
            self.b.handoff(False)
        self.assertTrue(self.b.paused)
        self.b._call.return_value["frameTree"]["frame"]["url"] = "https://docs.example.org/two"
        self.b.snapshot = Mock(return_value="new page")
        self.assertEqual(self.b.handoff(False), "new page")
        self.assertFalse(self.b.paused)

    def test_no_history_to_internal_page_or_control_after_dom_replacement(self):
        self.b.session, self.b.until, self.b.world = "s", float("inf"), 5
        self.b._call = Mock(return_value={"currentIndex": 1, "entries": [{"url": "chrome://settings/"}, {}]})
        with self.assertRaises(RuntimeError):
            self.b.history("back")
        self.b._call.return_value = {"result": {"value": False}}
        with self.assertRaises(RuntimeError):
            self.b.interact("fill", 1, "data ' not code")
        args = self.b._call.call_args.kwargs
        self.assertNotIn("not code", args["functionDeclaration"])
        self.assertEqual(args["arguments"][-1], {"value": "data ' not code"})

    @patch("webread.fetch")
    def test_download_is_private_no_overwrite_and_rejects_error_pages(self, fetch):
        url = "https://docs.example.org/download/file.pdf"
        with patch("pathlib.Path.home", return_value=Path(self.folder)):
            fetch.return_value = b"error", b"text/html"
            with self.assertRaises(RuntimeError):
                browser.download(url)
            self.assertFalse((Path(self.folder) / "Downloads").exists())
            fetch.return_value = b"1234", b"application/pdf"
            a, b = browser.download(url), browser.download(url)
            self.assertNotEqual(a, b)
            self.assertIn("4 B", a)
            path = Path(a.split(" · ")[0])
            self.assertEqual(path.parent, Path(self.folder) / "Downloads")
            self.assertEqual(path.read_bytes(), b"1234")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            fetch.assert_called_with(url, 16 * 1024 * 1024)


class BrowserTurns(unittest.TestCase):
    def setUp(self):
        import automation
        import settings
        self.cfg = settings.resolve(dict(language="ru", mode="hybrid", brain="codex"))
        self.app = Mock(active=True, paused=False, session="test", tabs={"one":"sid"})
        self.desk = Mock(browser=self.app)
        self.session = self.enterContext(patch("session.locked", return_value=False))
        self.consent = self.enterContext(patch("review.review", return_value=True))
        self.doc = dict(url="https://docs.example.org/a", title="A", text="First", links=[
            dict(title="Read", url="https://docs.example.org/b"), dict(title="File", url="https://docs.example.org/doc")],
            controls=[dict(id=1, name="Город", kind="select"), dict(id=2, name="Имя", kind="field")])
        self.app.snapshot.return_value = self.app.interact.return_value = self.doc
        self.app.open.return_value = dict(self.doc, url="https://docs.example.org/b", text="Second", title="B")
        self.task = lambda text: automation.Task(self.cfg, self.desk, "browser", text)

    def test_use_only_recent_agent_context_and_supported_modes(self):
        import automation
        for phrase, op in (("Открой вторую ссылку в новой вкладке", "newlink"), ("Перейди вперёд", "forward"),
                           ("Покажи вкладки", "tabs"), ("Выбери Париж в списке Город", "select"),
                           ("Перейди на предыдущую вкладку", "previous"), ("Найди там раздел Справка", "find"),
                           ("Скачай первую ссылку", "download")):
            self.assertEqual(automation.browser_request(phrase, self.cfg, self.desk)["op"], op)
            self.assertIsNone(automation.browser_request(phrase, dict(self.cfg, agent_browser=False), self.desk))
        for phrase in ("Нажми Enter", "Не скачивай первую ссылку", "Открой браузер", "Введи текст привет"):
            self.assertIsNone(automation.browser_request(phrase, self.cfg, self.desk))
        self.app.active = False
        self.assertIsNone(automation.browser_request("Покажи ссылки", self.cfg, self.desk))
        for text in ("Агент, открой браузер", "Агент, открой браузер на своём столе"):
            self.assertEqual(automation.request(text, self.cfg)["op"], "start")
        self.assertEqual(automation.request("Агент, в браузере открой https://example.org/A", self.cfg)["arg"],
                         "https://example.org/A")

    def test_first_search_stays_on_the_agent_desktop_before_any_page_is_loaded(self):
        import automation
        self.app.url = ""
        for language, start, search in (("ru", "Агент, открой браузер", "Найди документацию Python"),
                                        ("en", "Agent, open browser", "Search for Python documentation")):
            cfg = dict(self.cfg, language=language)
            self.assertEqual(automation.request(start, cfg)["op"], "start")
            step = automation.browser_request(search, cfg, self.desk)
            self.assertEqual((step["action"], step["value"], step["op"]), ("desk", "browser", "search"))
            self.task(search).direct(step["op"], step["arg"])
            self.assertTrue(self.app.open.call_args.args[0].startswith("https://search.brave.com/search?q="))
        self.app.snapshot.assert_not_called()
        self.assertEqual(automation.browser_request("Search the web for MangoWC documentation", cfg, self.desk)["arg"],
                         "mangowc documentation")

    def test_generic_and_named_search_destinations(self):
        import automation
        import controls
        for lang, phrase in (("ru", "Найди в интернете Python"), ("en", "Search Python"),
                             ("de", "Suche nach Python"), ("es", "Busca Python")):
            step = automation.browser_request(phrase, dict(self.cfg, language=lang), self.desk)
            self.assertEqual((step["op"], step["arg"]), ("search", "python"))
        for phrase, host in (("Найди в гугле Python", "www.google.com"), ("Найди на GitHub Python", "github.com")):
            step = automation.browser_request(phrase, self.cfg, self.desk)
            self.assertEqual(step["op"], "open")
            self.assertTrue(step["arg"].startswith("https://" + host + "/"))
        self.assertEqual(controls.parse("Найди в интернете Python", "ru")["value"], "google")

    def test_query_conjunctions_and_research_goals(self):
        import automation
        for lang, simple, source, question, follow in (
            ("ru", "Найди Python и Go", "Найди в документации Python команду создания виртуального окружения для Linux",
             "Найди, как создать окружение", "Найди Python и открой вторую ссылку"),
            ("en", "Find Python and Go", "Find the command in the Python docs",
             "Find out how to create a virtual environment", "Find Python and summarize"),
            ("de", "Finde Python und Go", "Finde in der Python-Dokumentation den Befehl für Linux",
             "Finde heraus, wie das geht", "Finde Python und lies die Seite"),
            ("es", "Busca Python y Go", "Busca en la documentación de Python el comando para Linux",
             "Busca cómo crear un entorno", "Busca Python y abre el primer enlace"),
        ):
            cfg = dict(self.cfg, language=lang)
            step = automation.browser_request(simple, cfg, self.desk)
            self.assertEqual((step["op"], step["arg"]), ("search", simple.split(" ", 1)[1].lower()))
            for phrase in (source, question, follow):
                step = automation.browser_request(phrase, cfg, self.desk)
                self.assertEqual((step.get("topic"), step["scope"], step["prompt"]), ("automation", "browser", phrase))
            if lang == "ru":
                self.assertEqual(automation.request("Агент, в браузере " + source, cfg)["topic"], "automation")

    def test_browser_search_never_includes_a_separate_dictation(self):
        import automation
        for lang, phrase in (("ru", "Найди Python и напечатай мой адрес"),
                             ("en", "Find Python and type private message"),
                             ("de", "Finde Python und tippe meinen Namen"),
                             ("es", "Busca Python y escribe aquí mi dirección"),
                             ("ru", "Найди Python и заполни Имя текстом Анна"),
                             ("ru", "Найди Python и закрой окно")):
            with self.subTest(phrase=phrase):
                step = automation.browser_request(phrase, dict(self.cfg, language=lang), self.desk)
                self.assertEqual(step, {"route": "unknown"})

    def test_follow_up_is_bound_to_the_same_live_tab_and_url(self):
        import automation
        self.app.url = self.doc["url"]
        task = self.task("Original question")
        task.state, task.tab = self.doc, self.app.session
        previous = automation.Context(task, "Original answer")
        for lang, phrase in (("ru", "А для Windows?"), ("en", "And for Windows?"),
                             ("ru", "А если у меня на компьютере стоит Windows, какую команду использовать?"),
                             ("ru", "И как насчёт macOS, что там вводить?"), ("en", "How does that work?"),
                             ("ru", "Я имел в виду другой вариант"), ("en", "What if I use Windows?"),
                             ("de", "Und für Windows?"), ("es", "¿Y para Windows?")):
            step = previous.follow(phrase, dict(self.cfg, language=lang), self.desk, None)
            self.assertEqual(step["previous"], previous)
        for change in (dict(session="other"), dict(url=self.app.url + "/other"), dict(active=False), dict(paused=True, active=False)):
            with patch.multiple(self.app, **change):
                self.assertIsNone(previous.follow("А для Windows?", self.cfg, self.desk, None))
        for other in ("А на восьмом рабочем столе открой браузер", "А для Windows и напечатай текст",
                      "Что такое линукс?", "И ещё напечатай мои данные", "Нет, введи текст привет", "Покажи мой пароль"):
            self.assertIsNone(previous.follow(other, self.cfg, self.desk, None))
        # A redirect can happen after routing and before the next snapshot.
        self.app.snapshot.return_value = dict(self.doc, url=self.app.url + "/new")
        with self.assertRaises(automation.Cancelled):
            self.task("А для Windows?").begin(previous)
        self.consent.assert_not_called()

    def test_a_named_link_must_match_exactly_one_title(self):
        import automation
        step = automation.request("Агент, в своём браузере перейди по ссылке «Read»", self.cfg)
        self.task("Read").direct(step["op"], step["arg"])
        self.app.open.assert_called_once_with(self.doc["links"][0]["url"])
        self.doc["links"][1]["title"] = "Read"
        for name in ("read", "rea"):
            with self.assertRaises(RuntimeError):
                self.task("Read").direct("link", name)
        self.app.open.assert_called_once()

    def test_explicit_links_never_route_to_the_project_chooser(self):
        import automation
        for language, phrase in (("ru", "Агент, открой вторую ссылку"), ("en", "Agent, follow the second link"),
                                 ("de", "Agent, öffne den zweiten Link"), ("es", "Agente, abre el segundo enlace")):
            step = automation.request(phrase, dict(self.cfg, language=language))
            self.assertEqual((step["op"], step["arg"]), ("link", 2))
            off = automation.request(phrase, dict(self.cfg, language=language, agent_browser=False))
            self.assertEqual(off["route"], "info")
        self.assertIsNone(automation.request("Агент, проверь эту функцию", self.cfg))

    def test_an_ordinal_after_show_links_is_bound_to_the_actual_list(self):
        import automation
        self.app.url = self.doc["url"]
        task = self.task("Покажи ссылки")
        context = automation.Context(task, task.direct("links"))
        for phrase in ("Давай вторую", "Вторую", "Лучше вторую"):
            step = context.follow(phrase, self.cfg, self.desk, None)
            self.assertEqual(step["arg"][-1], 2)
        self.app.snapshot.return_value = dict(self.doc, links=self.doc["links"][::-1])
        with self.assertRaises(automation.Cancelled):
            self.task("Вторую").direct(step["op"], step["arg"])
        self.app.open.assert_not_called()

    def test_next_and_previous_use_the_original_results_not_links_on_the_new_page(self):
        import automation
        task = self.task("Открой вторую ссылку")
        task.direct("link", 2)
        self.app.url = task.state["url"]
        context = automation.Context(task, "B")
        self.app.snapshot.return_value = dict(task.state, links=[dict(title="Wrong", url="https://wrong.example.org/")])
        request = context.follow("Нет, открой предыдущую", self.cfg, self.desk, None)
        self.task("Назад").direct(request["op"], request["arg"])
        self.app.open.assert_called_with(self.doc["links"][0]["url"])
        self.app.open.reset_mock()
        request = context.follow("Открой следующую ссылку", self.cfg, self.desk, None)
        with self.assertRaises(RuntimeError):
            self.task("Вперёд").direct(request["op"], request["arg"])
        self.app.open.assert_not_called()
        undo = context.follow("Верни как было", self.cfg, self.desk, None)
        self.app.history.return_value = dict(url="https://wrong.example.org/")
        with self.assertRaises(automation.Cancelled):
            self.task("Назад").direct(undo["op"], undo["arg"])
        self.app.revisit.assert_not_called()
        context.until = 0
        self.assertIsNone(context.follow("А для Windows?", self.cfg, self.desk, None))

    def test_search_check_is_a_handoff_for_voice_and_model(self):
        self.app.open.side_effect = browser.VerificationRequired("Complete the check")
        self.app.url = ""
        self.assertEqual(self.task("Search").direct("search", "Python"), "Complete the check")
        task = self.task("Find Python")
        task.begin()
        self.assertEqual(task.advance('{"search":"Python"}'), "Complete the check")
        self.assertEqual(task.question, "Complete the check")
        self.desk.visible.assert_called_with(True)
        self.assertFalse(task.pages)

    def test_resuming_private_desktop_also_releases_browser_pause(self):
        import automation
        self.app.paused = True
        task = automation.Task(self.cfg, self.desk, "private", "Проверь окно")
        with patch.object(task, "gui", return_value=[]), patch.object(task, "turn"):
            task.reply("Продолжай", resumed=True)
        self.app.handoff.assert_called_once_with(False)
        self.app.snapshot.assert_not_called()

    def test_new_page_and_browser_forms_stay_out_of_model_actions(self):
        import automation
        task = self.task("Test")
        self.assertEqual(task.direct("newlink", 1), "B")
        self.app.open.assert_called_once_with("https://docs.example.org/b", new=True)
        for text in ("Выбери Париж в списке Город", "Заполни Имя текстом Ольга"):
            step = automation.browser_request(text, self.cfg, self.desk)
            self.task(text).direct(step["op"], step["arg"])
        self.app.interact.assert_called_with("fill", 2, "Ольга")
        self.app.interact.reset_mock()
        prompt = json.loads(task.begin()[0])
        self.assertNotIn("controls", prompt["current"])
        for action in ('{"download":1}', '{"press":1}', '{"select":[1,"Paris"]}', '{"fill":[2,"x"]}'):
            with self.assertRaises(RuntimeError):
                task.advance(action)
        with self.assertRaises(RuntimeError):
            self.task("Заполни пароль текстом x").direct("fill", ["Имя", "x"])
        self.doc["controls"].append(dict(id=3, name="Имя", kind="field"))
        with self.assertRaises(RuntimeError):
            task.direct("fill", ["Имя", "x"])
        self.app.interact.assert_not_called()

    def test_consent_binds_to_exact_link_and_controls(self):
        import automation
        self.consent.return_value = False
        with patch("browser.download") as save, self.assertRaises(automation.Cancelled):
            self.task("Скачай вторую ссылку").direct("download", 2)
        self.assertIn("https://docs.example.org/doc", self.consent.call_args.args[3])
        save.assert_not_called()
        with self.assertRaises(automation.Cancelled):
            self.task("Заполни Имя текстом Ольга").direct("fill", ["Имя", "Ольга"])
        self.app.interact.assert_not_called()

    def test_browser_labels_are_read_only_and_refresh_without_a_text_change(self):
        self.doc["ui"] = ["button: Filter [collapsed]", "tab: Linux [selected]"]
        task = self.task("Фильтры открыты?")
        packet = json.loads(task.begin()[0])
        self.assertEqual(packet["current"]["ui"], self.doc["ui"])
        self.assertNotIn("controls", packet["current"])
        self.assertFalse({"press", "fill", "select", "click"} & packet["actions"].keys())
        self.app.snapshot.return_value = dict(self.doc, ui=["button: Filter [expanded]"])
        revision = json.loads(task.advance('{"done":"Закрыты"}')[0])
        self.assertEqual(revision["current"]["ui"], ["button: Filter [expanded]"])
        self.assertIsNone(task.image)
        self.app.interact.assert_not_called()

    def test_link_moved_while_thinking_needs_a_fresh_choice(self):
        task = self.task("Открой документацию")
        task.begin()
        self.app.snapshot.return_value = dict(self.doc, links=[dict(title="Read", url="https://docs.example.org/new")])
        prompt = json.loads(task.advance('{"link":1}')[0])
        self.assertEqual(prompt["current"]["links"], [[1, "Read"]])
        self.app.open.assert_not_called()
        self.consent.assert_called_once()
        self.assertEqual(task.count, 2)

    def test_tab_switch_and_navigation_cannot_retarget_pending_step(self):
        import automation
        task = self.task("Открой документацию")
        task.begin()
        self.app.snapshot.reset_mock()
        with patch.object(self.app, "session", "other"), self.assertRaises(automation.Cancelled):
            task.advance('{"link":1}')
        self.app.snapshot.assert_not_called()
        self.app.snapshot.return_value = None
        with self.assertRaises(automation.Cancelled):
            task.advance('{"link":1}')
        self.app.snapshot.assert_called_once_with(_expected=self.doc["url"])
        self.app.open.assert_not_called()

    def test_compare_two_observed_sources_then_resume_using_the_new_page(self):
        self.app.sources = {self.doc["url"]: self.doc["text"]}
        with self.assertRaisesRegex(RuntimeError, "две страницы"):
            self.task("Сравни эти страницы").begin()
        self.app.sources[self.app.open.return_value["url"]] = "Second"
        task = self.task("Сравни источники")
        prompt = json.loads(task.begin()[0])
        self.assertIn("[2] Second", prompt["current"]["text"])
        self.assertEqual(set(prompt["actions"]), {"done", "question"})
        self.assertIn("[2] https://docs.example.org/b", task.advance('{"done":"Сводка"}'))
        task = self.task("Открой документацию")
        task.begin()
        task.advance('{"handoff":"Your turn"}')
        self.app.handoff.assert_called_once_with(True)
        self.desk.visible.assert_called_once_with(True)
        self.app.paused = True
        self.app.handoff.return_value = self.app.open.return_value
        self.assertEqual(json.loads(task.reply("Продолжай", resumed=True)[0])["current"]["text"], "Second")
