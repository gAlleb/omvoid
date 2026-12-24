"""One disposable browser, one target, a private Chrome DevTools pipe."""
import contextlib
import json
import os
from pathlib import Path
import re
import select
import shutil
import signal
import time
from urllib.parse import unquote, urlsplit


def public_url(url):
    """Syntactic check only. No DNS lookup, literal IPs, user info or local domains."""
    if (not isinstance(url, str) or not re.fullmatch(r"https://[!-~]{1,2040}", url)
            or re.search(r"""[\\<>"`]|%(?![\da-f]{2})|%(?:0[\da-f]|1[\da-f]|7f)""", url, re.I)):
        return False
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    host = parts.netloc.lower().removesuffix(":443")
    return (len(host) <= 253 and bool(re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}", host))
            and not host.endswith((".localhost", ".local", ".lan", ".localdomain", ".home", ".internal", ".arpa",
                                   ".onion", ".invalid", ".example", ".test"))
            and not re.search(r"(?:^|[&?#])(?:[\w-]*token|password|api[_-]?key|session|signature|secret|auth)=", unquote(url), re.I))


# Fixed expression in a fresh isolated world. Filter before text crosses the pipe.
_VISIBLE = r"""(() => {
  if (document.readyState === 'loading' || !document.body) return null;
  const nodes = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const links = [], seen = new Set(), range = document.createRange();
  let text = '';
  for (let i = 0, n; i < 15000 && (n = nodes.nextNode()); i++) {
    const e = n.parentElement;
    if (!e || e.closest('form,fieldset,label,input,textarea,select,button,option,[contenteditable],[role="textbox"],[role="combobox"],[role="form"],[hidden],[aria-hidden="true"],script,style,noscript,template,svg')) continue;
    if (!e.checkVisibility({checkOpacity:true,checkVisibilityCSS:true})) continue;
    range.selectNodeContents(n);
    const rects = Array.from(range.getClientRects());
    if (!rects.length || !rects.every(r => r.width > 0 && r.height > 0 && r.top >= 0 &&
        r.left >= 0 && r.bottom <= innerHeight && r.right <= innerWidth &&
        e.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)))) continue;
    const label = n.textContent.replace(/\s+/g,' ').trim();
    if (!label) continue;
    if (text.length < 4000) text += (text ? '\n' : '') + label.slice(0,4000);
    const a = e.closest('a[href]');
    if (a && links.length < 40 && a.href.length <= 2048 && !seen.has(a.href)) {
      seen.add(a.href);
      links.push({title:label.slice(0,160),url:a.href});
    }
  }
  return {title:document.title.slice(0,200),url:location.href,text:text.slice(0,4000),links};
})()"""
_SETUP = ("Show the agent desktop and finish browser setup.", "Скажи «Покажи стол агента» и заверши настройку браузера.",
          "Agenten-Desktop anzeigen und Browser einrichten.", "Muestra el escritorio del agente y termina de configurar el navegador.")


class SetupRequired(RuntimeError):
    pass


def command(profile):
    names = ("chromium", "brave-browser", "brave", "brave-origin-nightly", "google-chrome-stable")
    binary = next((p for n in names if (p := shutil.which(n, path="/usr/bin:/bin"))), None)
    if not binary:
        raise RuntimeError("Chromium or Brave required")
    return [binary, "--ozone-platform=wayland", "--no-first-run", "--no-default-browser-check",
            "--disable-sync", "--incognito", "--password-store=basic", "--user-data-dir=" + str(profile)]


class Browser:
    def __init__(self, env, folder):
        self.profile = Path(folder).resolve() / "profile"
        argv = command(self.profile) + ["--disable-background-networking", "--disable-extensions",
                                        "--remote-debugging-pipe", "about:blank"]
        self.profile.mkdir(mode=0o700, parents=True)
        language = env.get("VOICE_LANGUAGE") or env.get("LANG", "")[:2]
        self.setup = _SETUP[{"ru": 1, "de": 2, "es": 3}.get(language, 0)]
        self.session = self.pid = None
        self.seq, self.buffer = 0, bytearray()
        read, self.tx = os.pipe()
        self.rx, write = os.pipe()
        # Chromium reads fd 3 and writes fd 4. Never reassign parent descriptors in a threaded Voice process.
        actions = [(os.POSIX_SPAWN_OPEN, n, os.devnull, os.O_RDWR, 0) for n in range(3)]
        actions += [(os.POSIX_SPAWN_DUP2, read, 3), (os.POSIX_SPAWN_DUP2, write, 4)]
        try:
            self.pid = os.posix_spawn(argv[0], argv, dict(env, HOME=str(self.profile.parent)), file_actions=actions, setsid=True)
        except OSError:
            self.close()
            raise
        finally:
            os.close(read)
            os.close(write)

    def close(self):
        if self.tx is None:
            return
        os.close(self.rx)
        os.close(self.tx)
        self.rx = self.tx = None
        if self.pid:
            with contextlib.suppress(ProcessLookupError, ChildProcessError):
                os.killpg(self.pid, signal.SIGTERM)
                for _ in range(25):
                    if os.waitpid(self.pid, os.WNOHANG)[0]:
                        break
                    time.sleep(.04)
                else:
                    os.killpg(self.pid, signal.SIGKILL)
                    os.waitpid(self.pid, 0)
            self.pid = None
        shutil.rmtree(self.profile, ignore_errors=True)

    def _send(self, method, **params):
        self.seq += 1
        data = dict(id=self.seq, method=method, params=params)
        if self.session:
            data["sessionId"] = self.session
        os.write(self.tx, json.dumps(data).encode() + b"\0")
        return self.seq

    def _paused(self, event):
        req = event["request"]
        if req["method"] == "GET" and public_url(req["url"]):
            self._send("Fetch.continueRequest", requestId=event["requestId"])
        else:
            self._send("Fetch.failRequest", requestId=event["requestId"], errorReason="BlockedByClient")

    def _call(self, method, **params):
        if self.tx is None:
            raise RuntimeError("Browser closed")
        seq = self._send(method, **params)
        end = time.monotonic() + (15 if method == "Page.navigate" else 5)
        while time.monotonic() < end:
            if b"\0" not in self.buffer:
                if len(self.buffer) > 1024 * 1024 or not select.select([self.rx], [], [], max(0, end - time.monotonic()))[0]:
                    break
                chunk = os.read(self.rx, 65536)
                if not chunk:
                    raise RuntimeError("Browser closed")
                self.buffer.extend(chunk)
                continue
            raw, _, self.buffer = self.buffer.partition(b"\0")
            msg = json.loads(raw)
            if msg.get("method") == "Fetch.requestPaused":
                self._paused(msg["params"])
            if msg.get("id") == seq:
                if "error" in msg:
                    raise RuntimeError(f"Browser rejected {method}")
                return msg["result"]
        raise RuntimeError(self.setup if not self.session else "Browser timed out")

    def _attach(self):
        if self.session:
            return
        for _ in range(20):
            tabs = [t for t in self._call("Target.getTargets")["targetInfos"] if t["type"] == "page"]
            if any("://brave-origin-startup/" in t["url"] for t in tabs):
                raise SetupRequired(self.setup)
            if tabs and all(t["url"] for t in tabs):
                if len(tabs) == 1 and tabs[0]["url"] == "about:blank":
                    target = tabs[0]["targetId"]
                else:
                    # The user may have finished first-run setup in a different tab.
                    target = self._call("Target.createTarget", url="about:blank")["targetId"]
                    info = self._call("Target.getTargetInfo", targetId=target)["targetInfo"]
                    if info["targetId"] != target or info["url"] != "about:blank":
                        raise RuntimeError("Browser target changed")
                self._call("Browser.setDownloadBehavior", behavior="deny")
                self.session = self._call("Target.attachToTarget", targetId=target, flatten=True)["sessionId"]
                try:
                    self._call("Fetch.enable", patterns=[{"resourceType": "Document"}])
                except Exception:
                    self.session = None
                    raise
                return
            time.sleep(.1)
        raise SetupRequired(self.setup)

    def open(self, url):
        if not public_url(url):
            raise ValueError("Expected a public HTTPS URL")
        self._attach()
        result = self._call("Page.navigate", url=url)
        if result.get("errorText") or result.get("isDownload"):
            raise RuntimeError("Browser could not open this page")
        return self.snapshot(_loader=result.get("loaderId"))

    def snapshot(self, *, _loader=None, _scroll=None):
        if not self.session:
            raise RuntimeError(self.setup)
        end = time.monotonic() + 10
        while time.monotonic() < end:
            frame = self._call("Page.getFrameTree")["frameTree"]["frame"]
            if _loader and frame.get("loaderId") != _loader:
                time.sleep(.1)
                continue
            if not public_url(frame["url"]) or frame.get("unreachableUrl"):
                raise RuntimeError("Not a public HTTPS page")
            world = self._call("Page.createIsolatedWorld", frameId=frame["id"], worldName="OMVOID Voice")
            # A minimized Mango desktop may never acknowledge a wheel event.
            # Scroll the document once, in the same isolated world used for reading.
            if _scroll:
                scale = .8 if _scroll == "down" else -.8
                self._call("Runtime.evaluate", contextId=world["executionContextId"], timeout=1500,
                           expression=f"window.scrollBy({{top: innerHeight * {scale}, behavior: 'instant'}})")
                _scroll = None
            data = self._call("Runtime.evaluate", expression=_VISIBLE, contextId=world["executionContextId"],
                              returnByValue=True, timeout=1500)
            if "exceptionDetails" in data:
                raise RuntimeError("Could not read the page")
            doc = data["result"].get("value")
            if doc and public_url(doc["url"]) and doc["url"].split("#")[0] == frame["url"].split("#")[0]:
                doc["links"] = [s for s in doc["links"] if public_url(s["url"])][:15]
                return doc
            time.sleep(.12)
        raise RuntimeError("Page did not finish loading")

    def scroll(self, direction):
        if direction not in ("up", "down"):
            raise ValueError("Expected up or down")
        return self.snapshot(_scroll=direction)
