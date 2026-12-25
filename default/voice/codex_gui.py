"""Reuse Codex for text-only GUI steps, never its conversation or tools."""
import contextlib
import json
import os
import signal
import subprocess
import tempfile


def _timeout(*_):
    raise TimeoutError


class Server:
    def __init__(self):
        self.proc = self.work = None
        self.seq = 0

    def close(self):
        if self.proc is not None:
            p, self.proc = self.proc, None
            with contextlib.suppress(BrokenPipeError):
                p.stdin.close()
            try:
                p.wait(timeout=.5)
            except subprocess.TimeoutExpired:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(p.pid, signal.SIGKILL)
                p.wait()
            p.stdout.close()
        if self.work:
            self.work.cleanup()
            self.work = None

    def _send(self, **packet):
        self.proc.stdin.write(json.dumps(packet) + "\n")
        self.proc.stdin.flush()

    def _read(self):
        packet = json.loads(self.proc.stdout.readline(1024 * 1024))
        if not isinstance(packet, dict) or ("id" in packet and "method" in packet):
            # Never answer a request for a tool, credentials, or approval.
            raise ValueError
        return packet

    def _call(self, method, **params):
        self.seq += 1
        self._send(id=self.seq, method=method, params=params)
        while True:
            packet = self._read()
            if packet.get("id") == self.seq:
                return packet["result"]

    def _start(self, binary, env):
        self.work = tempfile.TemporaryDirectory(prefix="omvoid-codex-", dir="/tmp")
        cwd = self.work.name
        clean = {k: env[k] for k in ("PATH", "USER", "LANG") if k in env}
        clean.update(HOME=cwd, CODEX_HOME=env.get("CODEX_HOME") or os.path.join(env["HOME"], ".codex"))
        args = [binary, "app-server", "--listen", "stdio://", "--log-dir", cwd]
        for option in ('model_provider="openai"', 'model_reasoning_effort="medium"', 'service_tier="default"',
                       'web_search="disabled"', 'history.persistence="none"', "project_doc_max_bytes=0", "mcp_servers={}"):
            args += ["-c", option]
        for feature in ("hooks", "apps", "plugins", "shell_tool", "unified_exec", "shell_snapshot", "view_image",
                        "computer_use", "browser_use", "image_generation", "multi_agent", "multi_agent_v2", "daemon_auto_start"):
            args += ["--disable", feature]
        self.proc = subprocess.Popen(args, cwd=cwd, env=clean, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True, encoding="utf-8", start_new_session=True)
        self._call("initialize", clientInfo=dict(name="omvoid_voice", version="1"), capabilities=dict(experimentalApi=True))
        self._send(method="initialized", params={})

    def _thread(self, model):
        result = self._call("thread/start", cwd=self.work.name, model=model or None, approvalPolicy="never",
                            sandbox="read-only", ephemeral=True, isolatedDynamicTools=True, dynamicTools=[], environments=[],
                            baseInstructions="Answer the user according to the provided task.",
                            developerInstructions="Return JSON only. Never invoke tools.")
        sandbox = result["sandbox"]
        if (result["isolatedDynamicTools"] is not True or result["thread"]["ephemeral"] is not True
                or result["instructionSources"] or result["approvalPolicy"] != "never"
                or sandbox["type"] != "readOnly" or sandbox.get("networkAccess")
                or result["modelProvider"] != "openai" or model and result["model"] != model):
            raise ValueError
        return result["thread"]["id"]

    def ask(self, binary, env, model, prompt, image, timeout):
        # Leave explicit API-key authentication and screenshots on the existing exec path.
        if image is not None or env.get("CODEX_API_KEY") or env.get("OPENAI_API_KEY"):
            return None
        sent = False
        previous = signal.signal(signal.SIGALRM, _timeout)
        try:
            signal.setitimer(signal.ITIMER_REAL, timeout)
            if not self.proc:
                self._start(binary, env)
            thread = self._thread(model)
            # A failed pipe write may already have reached the server. Never retry it via exec.
            sent = True
            turn = self._call("turn/start", threadId=thread, input=[dict(type="text", text=prompt)])["turn"]["id"]
            answer = None
            while True:
                event = self._read()
                p = event.get("params", {})
                if p.get("threadId") != thread:
                    continue
                if event["method"] == "item/completed" and p["turnId"] == turn and p["item"]["type"] == "agentMessage":
                    answer = p["item"]["text"]
                if event["method"] == "turn/completed" and p["turn"]["id"] == turn:
                    if p["turn"]["status"] != "completed" or not isinstance(answer, str) or not answer.strip():
                        raise ValueError
                    self._call("thread/unsubscribe", threadId=thread)
                    return answer
        except TimeoutError:
            self.close()
            raise
        except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
            self.close()
            if sent:
                raise RuntimeError("Codex did not complete the Voice task") from None
            return None
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, previous)
