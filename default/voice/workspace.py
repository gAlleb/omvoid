"""A disposable nested Mango session. No input is injected into the host seat."""
import contextlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import actions
import controls
import review
import windows
from settings import LANGUAGES, RUNTIME, provider, source_name, tr

_DESK = ("agent desktop", "(?:рабочий )?стол агента", "agenten-desktop", "escritorio del agente")
_ON = ("on (?:the )?agent desktop", "на (?:рабочем )?столе агента", "auf dem agenten-desktop",
       "en el escritorio del agente")
_RESEARCH = (r"research (.+) in (?:the )?browser|research in (?:the )?browser (.+)",
             r"(?:исследуй|поищи|изучи) в браузере (.+)", r"recherchiere im browser (.+)", r"investiga en el navegador (.+)")
_SEARCH = ("search the web for|search for|find|look up", "(?:найди|поищи)(?: в интернете)?",
           "suche (?:im internet )?nach|finde", "busca(?: en internet)?|encuentra")
_FOLLOW = (r"(?:and|then) (?:find out|explain|tell me|summari[sz]e)",
           r"(?:и|затем) (?:выясни|узнай|расскажи|объясни|скажи|подытожь)",
           r"(?:und|dann) (?:erkläre|finde heraus|fasse zusammen)", r"(?:y|luego) (?:averigua|explica|dime|resume)")


def request(text, language):
    i = LANGUAGES.index(language)
    key = actions.request(text, language)
    if key.startswith(("agent ", "агент ", "agent ", "agente ")[i]):
        # Accept “Agent, show your desktop” without matching an ordinary request to show the host desktop.
        own = ("your (?:own )?desktop", "(?:свой|твой) (?:рабочий )?стол", "dein(?:en)? desktop", "tu escritorio")[i]
        key = re.sub(rf"\b{own}$", ("the agent desktop", "стол агента", "agenten-desktop", "el escritorio del agente")[i],
                     key.split(" ", 1)[1])
    if key in (("where is the agent desktop", "where's the agent desktop", "agent desktop status"),
                ("где стол агента", "где рабочий стол агента", "где сейчас стол агента", "статус стола агента"),
                ("wo ist der agenten-desktop", "wo ist agenten-desktop"), ("dónde está el escritorio del agente",))[i]:
        return dict(route="command", action="desk", value="status")
    for action, verbs in (("show", ("show|open", "покажи|открой", "zeige|öffne", "muestra|abre")),
                          ("hide", ("hide", "скрой|спрячь", "verstecke", "oculta")),
                          ("close", ("close", "закрой", "schlie(?:ss|ß)e", "cierra"))):
        if re.fullmatch(rf"(?:{verbs[i]}) (?:the |el |den )?{_DESK[i]}", key):
            return dict(route="command", action="desk", value=action)
    match = re.fullmatch(_ON[i] + r"[\s,:]+(.+)", text.strip(), re.I)
    task = match[1] if match else text
    if research := re.fullmatch(_RESEARCH[i], task.strip(" .!?¡¿…"), re.I):
        query = next(filter(None, research.groups()))
    elif match:
        import automation
        if app := automation.local_launch("private", task, language):
            return dict(route="command", action="desk", value="launch", app=app, text=task)
        found = re.match(rf"(?:{_SEARCH[i]}) (.+?) +{_FOLLOW[i]}\b", task, re.I)
        if not found or re.match(r"(?:в |на |en )", found[1], re.I):
            return dict(route="command", action="desk", value="run", text=task)
        query = found[1].strip(" ,.")
    else:
        return
    if 0 < len(query) <= 240 and len(task) <= 400 and task.isprintable() and any(c.isalnum() for c in query):
        return dict(route="command", action="desk", value="research", text=task, query=query)


class Desktop:
    proc = None
    window = None
    tmp = None
    browser = None
    calculation = None

    def start(self):
        if not os.getenv("WAYLAND_DISPLAY") or not os.getenv("XDG_RUNTIME_DIR"):
            raise RuntimeError("A Mango session is required")
        self.tmp = tempfile.TemporaryDirectory(prefix="desktop-", dir=RUNTIME)
        folder = Path(self.tmp.name)
        config = folder / "mango.conf"
        config.write_text("animations=0\nlayer_animations=0\nblur=0\n")
        outer = Path(os.environ["XDG_RUNTIME_DIR"]) / os.environ["WAYLAND_DISPLAY"]
        self.env = dict(PATH="/usr/bin:/bin", HOME=str(folder), XDG_RUNTIME_DIR=str(folder), SHELL="/bin/bash",
                        GDK_BACKEND="wayland", XDG_SESSION_TYPE="wayland", ACCESSIBILITY_ENABLED="1",
                        LANG=os.getenv("LANG", "C.UTF-8"))
        cmd = ["dbus-run-session", "--", "mango", "-c", config, "-s",
               'printenv WAYLAND_DISPLAY MANGO_INSTANCE_SIGNATURE DBUS_SESSION_BUS_ADDRESS > "$XDG_RUNTIME_DIR/session"']
        self.proc = subprocess.Popen(cmd, cwd=folder, start_new_session=True, stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     env=dict(self.env, WAYLAND_DISPLAY=str(outer), WLR_BACKENDS="wayland",
                                              WLR_RENDERER="pixman", WLR_WL_OUTPUTS="1"))
        self.apps = []
        self.outer = str(outer)
        for _ in range(100):
            time.sleep(.04)
            if self.proc.poll() is not None:
                break
            file = folder / "session"
            data = file.read_text().splitlines() if file.is_file() else []
            if len(data) != 3:
                continue
            sock, ipc, bus = data
            if Path(ipc).parent != folder or "/" in sock or not (folder / sock).is_socket():
                break
            for c in windows._mmsg("get", "all-clients").get("clients", []):
                if c.get("appid") == "wlroots" and ipc == str(folder / f"mango-{c.get('pid')}.sock"):
                    self.window = windows.identity(c)
                    self.env.update(WAYLAND_DISPLAY=sock, MANGO_INSTANCE_SIGNATURE=ipc, DBUS_SESSION_BUS_ADDRESS=bus)
                    return
        raise RuntimeError("Cannot start a nested Mango desktop")

    def client(self):
        # Closing the outer Wayland window can leave the nested compositor running.
        if not self.proc or self.proc.poll() is not None:
            return None
        try:
            client = windows._mmsg("get", "client", str(self.window[0]))
        except ProcessLookupError:
            return None
        return client if windows.identity(client) == self.window else None

    def status(self, cfg):
        if not (client := self.client()):
            return tr(cfg, "desk_closed")
        return tr(cfg, "desk_open" if client.get("is_visible") else "desk_hidden")

    def visible(self, show):
        def ready(client):
            if client is None:
                raise RuntimeError("Agent desktop closed")
            if show:
                return client.get("is_visible") and client.get("is_focused")
            return client.get("is_minimized")

        if ready(self.client()):
            return
        windows.dispatch("focusid" if show else "minimized", f"client,{self.window[0]}")
        # Mango maps the nested Wayland output asynchronously after a restore.
        for _ in range(20):
            if ready(self.client()):
                return
            time.sleep(.05)
        raise RuntimeError("Cannot change agent desktop visibility")

    def close(self):
        self.window = None
        self.calculation = None
        if self.browser is not None:
            self.browser.close()
            self.browser = None
        if self.proc:
            for proc in [*self.apps, self.proc]:
                if proc.poll() is None:
                    with contextlib.suppress(ProcessLookupError):
                        os.killpg(proc.pid, signal.SIGTERM)
                    try:
                        proc.wait(timeout=1)
                    except subprocess.TimeoutExpired:
                        os.killpg(proc.pid, signal.SIGKILL)
                        proc.wait()
            self.proc = None
        if self.tmp:
            self.tmp.cleanup()
            self.tmp = None

    def ensure(self, *, show=False):
        if self.proc and self.proc.poll() is not None:
            self.close()
        if not self.proc:
            try:
                self.start()
                self.visible(show)
            except BaseException:
                self.close()
                raise
        elif show:
            self.visible(True)

    def launch(self, argv):
        self.apps = [p for p in self.apps if p.poll() is None]
        self.apps.append(subprocess.Popen(argv, env=self.env, cwd=self.tmp.name, start_new_session=True,
                                          stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))

    def run(self, cfg, decision):
        import session
        if cfg.get("remote_stt") or cfg["mode"] == "cloud" or session.locked():
            raise RuntimeError(tr(cfg, "unknown"))
        op, text = decision["value"], decision.get("text", "")
        if op == "research":
            import webread
            i = LANGUAGES.index(cfg["language"])
            if cfg["mode"] != "hybrid" or provider(cfg) == "off":
                raise RuntimeError(webread.HYBRID[i])
            if not all(shutil.which(tool, path="/usr/bin:/bin") for tool in ("curl", "xmllint")):
                raise RuntimeError(webread.TOOLS[i])
        if self.proc and self.proc.poll() is not None:
            self.close()
        if op == "status" or (op in ("hide", "close") and not self.proc):
            return self.status(cfg)
        if op == "close":
            if not review.review(cfg, tr(cfg, "desk"), "", tr(cfg, "desk_close"),
                                 tr(cfg, "execute"), kind="desk_close") or session.locked():
                return
            self.close()
            return tr(cfg, "desk_closed")
        if op == "hide":
            self.visible(False)
            return self.status(cfg)
        if op == "show":
            if not self.proc and not review.review(cfg, tr(cfg, "desk"), text, tr(cfg, "desk_hint"),
                                                    tr(cfg, "execute"), kind="desk"):
                return
            if session.locked():
                return
            self.ensure(show=True)
            return self.status(cfg)

        if op == "research":
            step, url = {}, webread.search_url(decision["query"])
        else:
            lang = cfg["language"]
            step = actions.parse(text, lang, fixed_only=True) or controls.parse(text, lang, browser=True, engine="brave") or {}
            url = controls.web_url(step) if step.get("action") == "control" and step["value"] in (*controls.SEARCH, "site") else ""
        if step.get("action") != "launch" and not url:
            if not self.proc:
                return tr(cfg, "desk_closed")
            # A fresh process attaches AT-SPI to the nested bus only. Approvals stay on the host.
            env = dict(self.env, VOICE_OUTER_DISPLAY=self.outer)
            answer = subprocess.check_output([sys.executable, "-IB", __file__], env=env, text=True,
                                             input=json.dumps([cfg, text]), timeout=90)
            result = json.loads(answer)
            if isinstance(result, dict) and "error" in result:
                raise RuntimeError(result["error"])
            return result

        app = "browser" if url else step["value"]
        if app != "browser":
            raise RuntimeError(tr(cfg, "unknown"))
        message = webread.NOTICE[LANGUAGES.index(cfg["language"])] if op == "research" else text
        content = decision["query"] + "\n\n" + url if op == "research" else url
        kind = "browser" if url else "launch"
        if not self.proc:
            kind = ("desk", kind)
            content = (tr(cfg, "desk_hint") + "\n\n" + content).strip()
        if not review.review(cfg, tr(cfg, "desk"), message, content, tr(cfg, "execute"), kind=kind) or session.locked():
            return
        self.ensure(show=op == "run")
        from browser import command
        self.launch(command(self.tmp.name + "/browser") + ["--force-renderer-accessibility", url or "about:blank"])
        if op != "research":
            return self.status(cfg)
        # Keep the browser under Desktop.close(). Only the reader belongs to the answer queue.
        info = {key: cfg[key] for key in ("mode", "language", "reply_language", "brain", "confirmations", "confirm_page")}
        payload = json.dumps([info, text, decision["query"], source_name(cfg)])
        return subprocess.Popen([sys.executable, "-IB", __file__], cwd=self.tmp.name, text=True,
                                env=dict(self.env, VOICE_OUTER_DISPLAY=self.outer, VOICE_SEARCH=payload),
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                start_new_session=True)


def control(cfg, text):
    import computer
    import page
    lang = cfg["language"]
    window = windows.identity(windows.focused())
    if step := page.request(actions.request(text, lang), lang):
        if step["route"] == "answer":
            return page.context(cfg, window, text)
        return page.run(cfg, step, window)
    if computer._parse(text, lang):
        return computer.run(cfg, "computer", text, computer.target())
    raise RuntimeError(tr(cfg, "unknown"))


if __name__ == "__main__":
    try:
        search = os.environ.pop("VOICE_SEARCH", "")
        args = json.loads(search) if search else json.load(sys.stdin)
        if args[0].get("confirmations", True):
            inner = os.environ["WAYLAND_DISPLAY"]
            os.environ["WAYLAND_DISPLAY"] = os.environ.pop("VOICE_OUTER_DISPLAY")
            review._gtk()
            os.environ["WAYLAND_DISPLAY"] = inner
        if search:
            import webread
            result = webread.read(*args)
        else:
            result = control(*args)
        print(json.dumps(result, ensure_ascii=False))
    except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as error:
        print(json.dumps({"error": str(error)}))
