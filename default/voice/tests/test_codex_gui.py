"""The stdio transport must prove isolation before it sees window text."""
import io
import json
from pathlib import Path
import signal
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import codex_gui


def thread(number=2, **changes):
    result = dict(thread=dict(id=str(number), ephemeral=True), model="demo", modelProvider="openai",
                  sandbox=dict(type="readOnly", networkAccess=False), isolatedDynamicTools=True,
                  instructionSources=[], approvalPolicy="never")
    return dict(id=number, result={**result, **changes})


def reply(number):
    ids = dict(threadId=str(number), turnId="current")
    return [thread(number), dict(id=number + 1, result=dict(turn=dict(id="current"))),
            dict(method="item/completed", params=dict(**ids, item=dict(type="agentMessage", text="answer"))),
            dict(method="turn/completed", params=dict(**ids, turn=dict(id="current", status="completed"))),
            dict(id=number + 2, result=dict(status="unsubscribed"))]


class CodexGUI(unittest.TestCase):
    def setUp(self):
        self.spawn = self.enterContext(patch("codex_gui.subprocess.Popen"))
        self.proc = self.spawn.return_value
        self.server = codex_gui.Server()
        self.addCleanup(self.server.close)
        self.env = dict(HOME="/original", PATH="/usr/bin", NODE_OPTIONS="private", DBUS_SESSION_BUS_ADDRESS="private")

    def ask(self, image=None):
        return self.server.ask("/bin/codex", self.env, "demo", "private text", image, 3)

    def events(self, *rows):
        self.proc.stdout.readline.side_effect = [json.dumps(row) + "\n" for row in (dict(id=1, result={}), *rows)] + [""]

    def sent(self):
        return [json.loads(c.args[0]) for c in self.proc.stdin.write.call_args_list]

    def test_one_process_but_new_isolated_thread_each_time(self):
        self.events(*reply(2), *reply(5))
        old = signal.getsignal(signal.SIGALRM)
        self.assertEqual(self.ask(), "answer")
        self.assertEqual(self.ask(), "answer")
        self.assertEqual(signal.getsignal(signal.SIGALRM), old)
        self.spawn.assert_called_once()
        args, kwargs = self.spawn.call_args
        cwd = Path(kwargs["cwd"])
        self.assertEqual(kwargs["env"], dict(HOME=str(cwd), CODEX_HOME="/original/.codex", PATH="/usr/bin"))
        self.assertNotIn("private", str(args))
        self.assertIn("mcp_servers={}", args[0])
        self.assertIn("hooks", args[0])
        requests = self.sent()
        turns = [r["params"]["threadId"] for r in requests if r["method"] == "turn/start"]
        self.assertEqual(turns, ["2", "5"])
        for request in requests:
            if request["method"] == "thread/start":
                p = request["params"]
                self.assertTrue(p["ephemeral"] and p["isolatedDynamicTools"])
                self.assertEqual((p["model"], p["environments"], p["dynamicTools"]), ("demo", [], []))
        self.server.close()
        self.server.close()
        self.assertFalse(cwd.exists())
        self.proc.wait.assert_called_once()

    def test_no_prompt_until_server_confirms_all_constraints(self):
        for change in (dict(isolatedDynamicTools=False), dict(instructionSources=["config"]),
                       dict(model="other"), dict(modelProvider="custom"), dict(approvalPolicy="on-request"),
                       dict(sandbox=dict(type="readOnly", networkAccess=True)), dict(thread=dict(ephemeral=False))):
            self.events(thread(**change))
            self.assertIsNone(self.ask())
            self.assertNotIn("private text", str(self.sent()))
            self.server = codex_gui.Server()

    def test_no_retry_or_error_body_after_dispatch(self):
        for tail in ([dict(id=3, error={"message": "private text"})], [dict(id=3, method="approve")], [],
                     [reply(2)[1], reply(2)[3]]):
            self.events(thread(), *tail)
            with self.assertRaises(RuntimeError) as error:
                self.ask()
            self.assertNotIn("private text", str(error.exception))
            self.assertEqual(sum(r["method"] == "turn/start" for r in self.sent()), 1)
            self.proc.reset_mock()
            self.server = codex_gui.Server()

    def test_timeout_does_not_restart_the_budget_via_exec(self):
        self.proc.stdout.readline.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.ask()
        self.assertIsNone(self.server.proc)

    def test_idle_worker_releases_server_and_can_take_a_fresh_request(self):
        import session
        import settings
        cfg = dict(settings.resolve(dict(mode="hybrid", brain="codex")), _automation=True)
        lines = (json.dumps(dict(settings=cfg)) + "\n") * 2
        events = []
        with (patch("sys.stdin", io.StringIO(lines)), patch("session.signal.signal"),
              patch("session.select.select", side_effect=[([], [], []), ([1], [], [])]) as wait,
              patch("codex_gui.Server") as server, patch("session._answer") as answer):
            server.return_value.close.side_effect = lambda: events.append("close")
            answer.side_effect = lambda data: events.append(data["settings"]["_gui_server"])
            session.worker()
        self.assertEqual(events, [server.return_value, "close"] * 2)
        self.assertEqual(wait.call_args.args[-1], 120)

    def test_approved_image_is_removed_before_the_next_turn(self):
        self.events(*reply(2), *reply(5))
        self.assertEqual(self.ask(b"image"), "answer")
        self.assertEqual(self.ask(), "answer")
        self.spawn.assert_called_once()
        first, second = [r["params"]["input"] for r in self.sent() if r["method"] == "turn/start"]
        self.assertEqual(first[1]["type"], "localImage")
        path = Path(first[1]["path"])
        self.assertEqual(path.parent, Path(self.server.work.name))
        self.assertFalse(path.exists())
        self.assertEqual(second, first[:1])

    def test_explicit_api_keys_bypass_server(self):
        for name in ("OPENAI_API_KEY", "CODEX_API_KEY"):
            with patch.dict(self.env, {name: "private"}):
                self.assertIsNone(self.ask())
        self.spawn.assert_not_called()
