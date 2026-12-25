"""One disposable browser. Only tabs created on its private pipe are controllable."""
import contextlib
import json
import os
from pathlib import Path
import re
import select
import shutil
import signal
import tempfile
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
  const privateArea = 'form,fieldset,label,input,textarea,select,option,[contenteditable],[role="textbox"],[role="combobox"],[role="form"],[hidden],[aria-hidden="true"]';
  const roles = '[role=img],[role=button],[role=tab],[role=switch],[role=menuitem]';
  const skip = privateArea+',button,script,style,noscript,template,svg';
  const visible = e => e.checkVisibility({checkOpacity:true,checkVisibilityCSS:true});
  const exposed = (e,r) => r.width > 0 && r.height > 0 && r.top >= 0 && r.left >= 0 &&
      r.bottom <= innerHeight && r.right <= innerWidth &&
      e.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));
  const controls = [], elements = [];
  function role(e) {
    if (!e.isConnected || e.matches(':disabled,[readonly],[aria-disabled=true]') ||
        e.closest('[hidden],[inert],[aria-hidden=true]') || !visible(e) ||
        !exposed(e,e.getBoundingClientRect())) return;
    if (e.form?.querySelector('input[type=password]')) return;
    if (e.matches('button') && (e.type === 'button' || !e.form)) return 'button';
    if (e.matches('select:not([multiple])')) return 'select';
    if (e.matches('textarea,input') && ['text','search','textarea'].includes(e.type) &&
        ['', 'off'].includes(e.autocomplete) && !/password|username|one.time|otp|cc-number|secret|token/i.test(e.name+' '+e.id)) return 'field';
  }
  const name = e => (e.getAttribute('aria-label') || e.labels?.[0]?.firstChild?.nodeValue ||
      (e.matches('button') ? e.innerText : e.placeholder) || '').replace(/\s+/g,' ').trim().slice(0,100);
  for (const e of document.querySelectorAll('button,select,input,textarea')) {
    const kind = role(e);
    if (!kind || !name(e)) continue;
    controls.push({id:elements.push(e), kind, name:name(e)});
    if (elements.length === 30) break;
  }
  // Read-only cues for icon buttons, tabs and diagrams. Never bind a node or read a field value here.
  const ui = [], sensitive = /@|https?:|(?:\d[\s()+.-]*){6}|avatar|profile|account|username|password|token|secret|passwort|konto|contraseña|cuenta|парол|профил|аккаунт/i;
  for (const e of document.querySelectorAll('button,summary,img[alt],'+roles)) {
    if (e.form || e.closest(privateArea) || !visible(e) || !exposed(e,e.getBoundingClientRect()) ||
        e.querySelector('input,textarea,select,[contenteditable],[role=textbox],[role=combobox]')) continue;
    const kind = e.matches(roles) ? e.getAttribute('role') : e.localName;
    const label = (e.getAttribute('aria-label') || e.alt || e.title || e.innerText || '').replace(/\s+/g,' ').trim();
    if (!label || label.length>72 || sensitive.test([label,e.id,e.className].join(' '))) continue;
    const state = e.matches(':disabled,[aria-disabled=true]') ? ['disabled'] : [];
    if (kind==='summary') state.push(e.parentElement.open ? 'expanded' : 'collapsed');
    for (const [key,off] of [['selected','unselected'],['checked','unchecked'],['pressed','released'],['expanded','collapsed']]) {
      const value = e.getAttribute('aria-'+key);
      if (value==='true' || value==='false') state.push(value==='true' ? key : off);
    }
    ui.push((kind==='img' ? 'image' : kind)+': '+label+(state.length ? ' ['+state.join(', ')+']' : ''));
    if (ui.length===12) break;
  }
  // Keep the original node in the isolated world. A replacement with the same label is a different target.
  const url = location.href;
  globalThis.voiceAction = (op,id,value) => {
    if (location.href !== url) return false;
    if (op === 'find') {
      nodes.currentNode = document.body;
      for (let i=0,n; i<15000 && (n=nodes.nextNode()); i++) {
        const e=n.parentElement;
        if (e && !e.closest(skip) && visible(e) && n.textContent.toLowerCase().includes(value.toLowerCase())) {
          e.scrollIntoView({block:'center',behavior:'instant'});
          return true;
        }
      }
      return false;
    }
    const e=elements[id-1], c=controls[id-1];
    if (!e || role(e)!==c.kind || name(e)!==c.name) return false;
    if (op==='press' && c.kind==='button') { e.click(); return true; }
    if (op==='select' && c.kind==='select') {
      const options=Array.from(e.options).filter(o=>!o.matches(':disabled') && o.label.trim().toLowerCase()===value.toLowerCase());
      if (options.length!==1) return false;
      value=options[0].value;
    } else if (op!=='fill' || c.kind!=='field') return false;
    e.value=value;
    for (const type of ['input','change']) e.dispatchEvent(new Event(type,{bubbles:true}));
    return e.value===value;
  };
  const search = location.origin === 'https://search.brave.com' && location.pathname === '/search';
  const links = new Map(), range = document.createRange();
  let text = '';
  for (let i = 0, n; i < 15000 && (n = nodes.nextNode()); i++) {
    const e = n.parentElement;
    if (!e || e.closest(skip) || !visible(e)) continue;
    range.selectNodeContents(n);
    const rects = Array.from(range.getClientRects());
    if (!rects.length || !rects.every(r => exposed(e,r))) continue;
    const label = n.textContent.replace(/\s+/g,' ').trim();
    if (!label || (sensitive.test(label) && e.closest(roles))) continue;
    if (text.length < 4000) text += (text ? '\n' : '') + label.slice(0,4000);
    const a = e.closest('a[href]');
    if (!a || a.href.length > 2048) continue;
    // Keep result headings ahead of sitelinks and leave the search engine's navigation out.
    const result = search && a.origin === location.origin;
    if (result && a.pathname !== '/go/v1') continue;
    if (!links.has(a.href) && links.size < 40) links.set(a.href,{title:'',url:a.href,result});
    const link = links.get(a.href);
    if (link && (!link.title || result)) link.title = (link.title+' '+label).trim().slice(0,160);
  }
  return {title:document.title.slice(0,200),url,text:text.slice(0,4000),...(ui.length ? {ui} : {}),
          links:[...links.values()].sort((a,b)=>b.result-a.result).map(({title,url})=>({title,url})),controls};
})()"""
_SETUP = ("Show the agent desktop and finish browser setup.", "Скажи «Покажи стол агента» и заверши настройку браузера.",
          "Agenten-Desktop anzeigen und Browser einrichten.", "Muestra el escritorio del agente y termina de configurar el navegador.")
_CHECK = ("Check the search page, then say “Continue”.",
          "Пройди проверку в браузере и скажи «Продолжай».",
          "Prüfe die Suchseite und sag dann „Weiter“.", "Revisa la página de búsqueda y di «Continúa».")


class SetupRequired(RuntimeError):
    pass


class VerificationRequired(RuntimeError):
    pass


def command(profile):
    names = ("chromium", "brave-browser", "brave", "brave-origin-nightly", "google-chrome-stable")
    binary = next((p for n in names if (p := shutil.which(n, path="/usr/bin:/bin"))), None)
    if not binary:
        raise RuntimeError("Chromium or Brave required")
    return [binary, "--ozone-platform=wayland", "--no-first-run", "--no-default-browser-check",
            "--disable-sync", "--password-store=basic", "--user-data-dir=" + str(profile)]


def download(url):
    """Fetch an explicitly selected public link with no redirects or browser cookies."""
    import webread
    data, mime = webread.fetch(url, 16 * 1024 * 1024)
    if not data or mime in (b"text/html", b"application/xhtml+xml"):
        raise RuntimeError("Not a direct download")
    folder = Path.home() / "Downloads"
    folder.mkdir(mode=0o700, exist_ok=True)
    name = re.sub(r"[^a-zA-Z0-9._-]", "_", Path(urlsplit(url).path).name)[:96] or "download"
    with tempfile.NamedTemporaryFile(dir=folder, prefix="voice-", suffix="-" + name, delete=False) as out:
        try:
            out.write(data)
            out.flush()
            if os.fstat(out.fileno()).st_size != len(data):
                raise RuntimeError("Incomplete download")
        except OSError:
            os.unlink(out.name)
            raise
    return f"{out.name} · {len(data)} B"


class Browser:
    def __init__(self, env, folder):
        self.profile = Path(folder).resolve() / "profile"
        argv = command(self.profile) + ["--disable-background-networking", "--disable-extensions",
                                        "--remote-debugging-pipe", "about:blank"]
        self.profile.mkdir(mode=0o700, parents=True)
        language = env.get("VOICE_LANGUAGE") or env.get("LANG", "")[:2]
        i = {"ru": 1, "de": 2, "es": 3}.get(language, 0)
        self.setup, self.verify = _SETUP[i], _CHECK[i]
        self.session = self.pid = None
        self.tabs, self.sources = {}, {}
        self.paused, self.until, self.url = False, 0, ""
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
        if self.session and not method.startswith(("Target.", "Browser.")):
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
                current = self.session
                try:
                    self.session = msg.get("sessionId", current)
                    self._paused(msg["params"])
                finally:
                    self.session = current
            if msg.get("id") == seq:
                if "error" in msg:
                    raise RuntimeError(f"Browser rejected {method}")
                return msg["result"]
        raise RuntimeError(self.setup if not self.session else "Browser timed out")

    def _attach(self, new=False):
        if self.paused:
            raise SetupRequired(self.setup)
        if self.session and not new:
            return
        for _ in range(20):
            tabs = [t for t in self._call("Target.getTargets")["targetInfos"] if t["type"] == "page"]
            if any("://brave-origin-startup/" in t["url"] for t in tabs):
                raise SetupRequired(self.setup)
            if tabs and all(t["url"] for t in tabs):
                if not new and len(tabs) == 1 and tabs[0]["url"] == "about:blank":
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
                    self.tabs[target] = self.session
                except Exception:
                    self.session = None
                    raise
                return
            time.sleep(.1)
        raise SetupRequired(self.setup)

    def start(self):
        # A first search belongs to this desktop even if first-run setup is still open.
        self.until = time.monotonic() + 120
        self._attach()
        self._call("Page.bringToFront")

    def tabs_info(self):
        info = {t["targetId"]: t for t in self._call("Target.getTargets")["targetInfos"]}
        return {i: info[t].get("title", "")[:120] for i, t in enumerate(self.tabs, 1)
                if t in info and public_url(info[t]["url"])}

    @property
    def active(self):
        return not self.paused and time.monotonic() < self.until

    def forget(self):
        self.sources.clear()
        self.until = 0

    def handoff(self, pause):
        if self.paused == pause:
            return
        if self.session:
            # Interception needs the Voice event loop. Release it during manual interaction.
            if pause:
                self._call("Fetch.disable")
            else:
                self._call("Fetch.enable", patterns=[{"resourceType": "Document"}])
                frame = self._call("Page.getFrameTree")["frameTree"]["frame"]
                if self.url and (not public_url(frame["url"]) or frame.get("unreachableUrl")
                                 or urlsplit(frame["url"])[:2] != urlsplit(self.url)[:2]):
                    self._call("Fetch.disable")
                    raise RuntimeError("Browser origin changed")
        self.paused = pause
        if not pause and self.session and self.url:
            return self.snapshot()

    def switch(self, value):
        if self.paused or not self.session:
            raise SetupRequired(self.setup)
        if type(value) is not int and value not in ("next", "previous"):
            raise ValueError("Invalid tab")
        current = list(self.tabs.values()).index(self.session)
        index = (current + (1 if value == "next" else -1)) % len(self.tabs) if value in ("next", "previous") else value - 1
        if not 0 <= index < len(self.tabs):
            raise ValueError("Invalid tab")
        target = list(self.tabs)[index]
        self._call("Target.activateTarget", targetId=target)
        self.session = self.tabs[target]
        return self.snapshot()

    def history(self, direction):
        if not self.active or direction not in ("back", "forward"):
            raise ValueError("Invalid history step")
        history = self._call("Page.getNavigationHistory")
        index = history["currentIndex"] + (1 if direction == "forward" else -1)
        if not 0 <= index < len(history["entries"]):
            raise RuntimeError("No matching page")
        entry = history["entries"][index]
        if not public_url(entry["url"]):
            raise RuntimeError("Not a public HTTPS page")
        return entry

    def revisit(self, entry):
        self._call("Page.navigateToHistoryEntry", entryId=entry["id"])
        return self.snapshot(_url=entry["url"])

    def open(self, url, *, new=False):
        if not public_url(url):
            raise ValueError("Expected a public HTTPS URL")
        self._attach(new)
        result = self._call("Page.navigate", url=url)
        if result.get("errorText") or result.get("isDownload"):
            raise RuntimeError("Browser could not open this page")
        return self.snapshot(_loader=result.get("loaderId"))

    def snapshot(self, *, _loader=None, _scroll=None, _url=None, _expected=None):
        if not self.session or self.paused:
            raise RuntimeError(self.setup)
        start = time.monotonic()
        while time.monotonic() - start < 10:
            frame = self._call("Page.getFrameTree")["frameTree"]["frame"]
            # A model reply is bound to the document it saw. Reject redirects before reading the DOM.
            if _expected and frame["url"] != _expected:
                return None
            if (_loader and frame.get("loaderId") != _loader) or (_url and frame["url"] != _url):
                time.sleep(.1)
                continue
            if not public_url(frame["url"]) or frame.get("unreachableUrl"):
                raise RuntimeError("Not a public HTTPS page")
            # Brave Search completes result navigation in the browser, on a second document.
            if frame["url"].partition("#")[0] == "https://search.brave.com/go/v1":
                _loader = _url = None
                time.sleep(.1)
                continue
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
            if _expected and doc and doc["url"] != _expected:
                return None
            if doc and public_url(doc["url"]) and doc["url"].split("#")[0] == frame["url"].split("#")[0]:
                doc["links"] = [s for s in doc["links"] if public_url(s["url"])][:15]
                self.world = world["executionContextId"]
                # The search app can paint its results or verification prompt after load.
                waiting = (doc["url"].startswith("https://search.brave.com/search?") and
                           doc.get("title") == "Brave Search" and not doc["links"])
                if waiting and not doc.get("text") and time.monotonic() - start < 3:
                    time.sleep(.12)
                    continue
                if not self.active:
                    self.forget()
                self.url, self.until = doc["url"], time.monotonic() + 120
                # Verification screens are for the user, never sources for the model.
                if waiting or self.url.startswith("https://www.google.com/sorry/"):
                    self.handoff(True)
                    raise VerificationRequired(self.verify)
                self.sources.pop(self.url, None)
                self.sources[self.url] = doc.get("text", "")[:1200]
                if len(self.sources) > 3:
                    del self.sources[next(iter(self.sources))]
                return doc
            time.sleep(.12)
        raise RuntimeError("Page did not finish loading")

    def interact(self, op, number, value):
        if not self.active or op not in ("press", "fill", "select", "find"):
            raise ValueError("No current page")
        result = self._call("Runtime.callFunctionOn", executionContextId=self.world,
                            functionDeclaration="function(...args){return globalThis.voiceAction(...args)}",
                            arguments=[{"value": arg} for arg in (op, number, value)], returnByValue=True)
        if result.get("result", {}).get("value") is not True:
            raise RuntimeError("Browser control changed or not found")
        return self.snapshot()

    def scroll(self, direction):
        if direction not in ("up", "down"):
            raise ValueError("Expected up or down")
        return self.snapshot(_scroll=direction)
