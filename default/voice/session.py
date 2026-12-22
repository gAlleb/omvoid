"""One bounded conversation. No transcript, audio or image is kept between sessions."""
import base64
import contextlib
import fcntl
import json
import os
from pathlib import Path
import re
import select
import signal
import subprocess
import sys
import threading
import time

import actions
import brains
import computer
import controls
import interrupt
import lookup
import planner
import settings
import status_answers
import windows
from endpoint import unfinished_question
from settings import RUNTIME, provider, source_name, tr
from speech import Speech, spoken_text, transcript

HERE = Path(__file__).resolve().parent
STATE = RUNTIME / "status.json"
LOCK = RUNTIME / "session.lock"


def route(text, cfg, *, screen=False, dictate=False):
    language = cfg["language"]
    if not transcript(text, language):
        return {"route": "unknown"}
    if actions.is_stop(text, language):
        return {"route": "stop"}
    if dictate:
        return {"route": "command", "action": "dictate", "value": text}
    if not screen and actions.is_cancel_answer(text, language):
        return {"route": "command", "action": "cancel_answer"}
    if not screen and computer.request(text, language):
        if cfg["mode"] == "cloud":
            return {"route": "unknown"}
        return {"route": "command", "action": "computer"}
    if not screen and cfg["mode"] != "cloud":
        action = (actions.voice_choice(text, cfg) or lookup.parse(text, language) or controls.parse(text, language)
                  or windows.command(text, language) or actions.parse(text, language))
        if action:
            if action["action"] == "window" and action["value"] is None:
                return {"route": "info", "text": tr(cfg, "ambiguous", reply=True)}
            return {"route": "command", **action}
        answer = status_answers.reply(text, language, cfg["reply_language"])
        if answer:
            return {"route": "info", "text": answer}
        steps = planner.local_steps(text, language, multiple=True)
        if steps:
            if planner.repeated_launch(text, steps, language):
                return {"route": "command", **steps[0]}
            return {"route": "plan", "steps": steps}
        # Silence, clipped commands and unknown apps are not evidence of a question.
        if cfg["mode"] == "hybrid" and not actions.is_question(text, language):
            return {"route": "unknown"}
    brain = provider(cfg)
    if brain != "off":
        return {"route": "answer", "provider": brain}
    return {"route": "unknown"}


def active():
    try:
        with LOCK.open() as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
                return {}
            except BlockingIOError:
                return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def stop():
    state = active()
    if not state:
        return False
    # A stale PID after a crash must never terminate a different application.
    try:
        pidfd = os.pidfd_open(state["pid"])
        try:
            if active().get("pid") == state["pid"]:
                signal.pidfd_send_signal(pidfd, signal.SIGTERM)
                return True
        finally:
            os.close(pidfd)
    except ProcessLookupError:
        pass
    return False


def locked():
    return subprocess.run(["pgrep", "-xu", str(os.getuid()), "swaylock|gtklock|waylock"],
                          stdout=subprocess.DEVNULL).returncode == 0


def guard_lock(done):
    while not done.wait(0.6):
        if locked():
            os.kill(os.getpid(), signal.SIGTERM)
            return


class Display:
    def __init__(self, cfg):
        self.cfg = cfg
        self.hud = None
        if os.getenv("WAYLAND_DISPLAY"):
            self.hud = subprocess.Popen([sys.executable, "-IB", HERE / "hud.py"],
                                        stdin=subprocess.PIPE, text=True)

    def send(self, **event):
        if self.hud and self.hud.poll() is None:
            with contextlib.suppress(BrokenPipeError):
                self.hud.stdin.write(json.dumps(event) + "\n")
                self.hud.stdin.flush()

    def show(self, state, label, text="", *, source=""):
        title = tr(self.cfg, label)
        # Only non-sensitive state reaches Waybar. Text stays in the overlay.
        status = dict(pid=os.getpid(), state=state, title=title, brain=provider(self.cfg))
        tmp = STATE.with_suffix(".tmp")
        tmp.write_text(json.dumps(status))
        tmp.replace(STATE)
        if (self.hud is None or self.hud.poll() is not None) and sys.stderr.isatty():
            print(title, source, text, file=sys.stderr, flush=True)
        self.send(state=state, title=title, text=text, source=source)

    def close(self):
        if self.hud:
            with contextlib.suppress(BrokenPipeError):
                self.hud.stdin.close()
            try:
                self.hud.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self.hud.kill()
                self.hud.wait()


def preview_effect(cfg, name):
    display = Display(cfg)
    try:
        if display.hud:
            display.send(state="speaking", title="OMVOID Voice", text=name)
            time.sleep(2)
    finally:
        display.close()


class Answer:
    """A separate process keeps slow provider requests off the capture loop."""
    def __init__(self, cfg, text, history, image):
        self.text = text
        self.proc = subprocess.Popen([sys.executable, "-IB", HERE / "main.py", "_answer"],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
        data = dict(settings={**cfg, "language": cfg["reply_language"]}, text=text,
                    history=history, image=base64.b64encode(image).decode() if image else None)
        try:
            payload = memoryview(json.dumps(data).encode())
            while payload:
                payload = payload[self.proc.stdin.write(payload):]
            self.proc.stdin.close()
        except BaseException:
            self.close()
            raise

    def ready(self):
        return bool(select.select([self.proc.stdout], [], [], 0)[0])

    def result(self):
        raw = self.proc.stdout.readline(8192)
        if not raw:
            raise RuntimeError("Voice provider stopped unexpectedly")
        data = json.loads(raw)
        if "error" in data:
            raise RuntimeError(data["error"])
        return data if "part" in data else data["answer"]

    def close(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        self.proc.stdout.close()


def worker():
    data = json.load(sys.stdin)
    buffer = ""
    sent = 0

    def emit(piece):
        # Only send complete sentences. The final record includes the whole reply for history.
        nonlocal buffer, sent
        buffer = (buffer + piece).lstrip()[:900]
        for end in re.compile(r'[.!?…][»”"]?(?=\s)').finditer(buffer, sent):
            sent = end.end()
            print(json.dumps({"part": buffer[:sent]}, ensure_ascii=False), flush=True)

    try:
        if provider(data["settings"]) == "off":
            raise RuntimeError("Provider disabled")
        if data["image"]:
            data["image"] = base64.b64decode(data["image"], validate=True)
        # Bound the whole transfer even if a peer trickles bytes between socket timeouts.
        def expired(*_):
            raise TimeoutError
        if provider(data["settings"]) not in ("builtin", "codex", "claude", "gemini"):
            signal.signal(signal.SIGALRM, expired)
            signal.alarm(data["settings"]["timeout"])
        try:
            answer = brains.ask(**data, emit=emit if data["settings"]["speak"] else None)
        finally:
            signal.alarm(0)
        # Bounded IPC even if a provider ignores the spoken brevity request.
        result = {"answer": answer[:900]}
    except RuntimeError as error:
        result = {"error": str(error)}
    print(json.dumps(result, ensure_ascii=False))


def interactive(cfg, speech, decision, text):
    action = decision["action"]
    if action == "computer":
        return computer.run(cfg, action, text, computer.target())
    if action == "manage_window":
        return windows.manage(decision, cfg)
    if action == "lookup":
        return lookup.run(cfg, decision)
    if action == "control":
        return controls.run(cfg, decision, text)
    if action == "voice":
        import menu
        patch = menu.voice_patch(cfg, decision["value"])
        if menu.ensure_voice(cfg, patch):
            cfg.update(settings.load(patch))
            speech.speaker = None
            return menu.sample(cfg)


def conversation(cfg, display, once, image, dictate=False, task=None):
    if locked():
        raise RuntimeError("The session is locked")
    speech = Speech(cfg)
    speech.load()
    history, job = [], None
    spoken = ""
    clause = ""
    workspace_until = 0
    interruption = None
    local = tr(cfg, "local")
    pending = tr(cfg, task) if task else ""
    source = ""

    def listening():
        display.show("listening", "dictating" if dictate else "listening", pending, source=source)

    def level(value):
        display.send(level=value)

    def speak(text):
        if once or not cfg["interrupt"]:
            return speech.say(text)
        return interrupt.speak(speech, text, level)

    try:
        while True:
            if interruption is None and job and (once or job.ready()):
                workspace_until = 0
                try:
                    answer = job.result()
                    partial = isinstance(answer, dict)
                    if partial:
                        answer = answer["part"]
                    elif not image:
                        history.extend([dict(role="user", content=job.text), dict(role="assistant", content=answer)])
                        history = history[-8:]
                    source = source_name(cfg)
                    display.show("speaking", "done", answer, source=source)
                    if cfg["speak"]:
                        plain = spoken_text(answer)
                        rest = plain[len(spoken):].strip() if plain.startswith(spoken) else ""
                        if rest:
                            interruption = speak(rest)
                        spoken = plain
                    elif once:
                        time.sleep(min(45, max(3, len(answer) / 16)))
                    pending = answer
                    if partial:
                        continue
                except RuntimeError as error:
                    pending, source = str(error), source_name(cfg)
                    display.show("error", "error", pending, source=source)
                    time.sleep(3)
                job.close()
                job = None
                if once:
                    break

            interrupted = interruption is not None
            if interrupted:
                turn, interruption = interruption, None
            else:
                if task in ("type", "computer"):
                    target = computer.target()
                ready = job.ready if job else None
                if clause:
                    ready = lambda: time.monotonic() >= deadline
                turn = speech.listen(level, ready, on_ready=listening)
            if turn is None and not clause:
                if job and job.ready():
                    continue
                break
            display.show("processing", "processing")
            text, incomplete = turn.result() if turn is not None else (clause, False)
            if interrupted and interrupt.is_echo(text, pending):
                if job:
                    continue
                text = ""
            if job and interrupted and text:
                job.close()
                job = None
            pending = source = ""
            followup = time.monotonic() < workspace_until
            workspace_until = 0
            if not text:
                display.show("error", "unknown", source=local)
                pending, source = tr(cfg, "unknown"), local
                if once or task:
                    time.sleep(1.5)
                    break
                continue
            if task:
                if locked() or (task != "type" and actions.is_stop(text, cfg["language"])):
                    break
                if task in ("type", "computer"):
                    display.send(state="hidden")
                    result = computer.run(cfg, task, text, target)
                else:
                    import tasks
                    result = tasks.run(cfg, display, task, text)
                display.show("speaking", "done" if result else "cancelled", result or "")
                if result and cfg["speak"]:
                    speech.say(spoken_text(result[:900]))
                else:
                    time.sleep(1.5)
                break
            decision = actions.workspace_reply(text, cfg["language"]) if followup else None
            if not decision:
                decision = route(text, cfg, screen=image is not None, dictate=dictate)
            # Wait once before submitting a cut-off question, so the provider
            # gets one request. Independent commands always take priority.
            if clause:
                if (turn is not None and len(text.split()) <= 8
                        and decision["route"] in ("unknown", "answer")
                        and not actions.is_question(text, cfg["language"])):
                    text = clause.rstrip(".…") + " " + text
                    decision = route(text, cfg)
                clause = ""
            elif (not once and not job and decision["route"] == "answer"
                  and unfinished_question(text, cfg["language"], incomplete)):
                clause, deadline = text, time.monotonic() + 3
                pending = text + " …"
                continue
            if decision["route"] == "stop" or locked():
                break
            if decision["route"] == "answer":
                source = source_name(cfg)
                if job:
                    pending = tr(cfg, "busy")
                    continue
                display.show("processing", "thinking", text, source=source)
                spoken = ""
                job = Answer(cfg, text, history, image)
                pending = tr(cfg, "thinking") + " · " + text
                continue
            source = local
            if decision["route"] == "plan":
                import tasks
                try:
                    done = tasks.run(cfg, display, "plan", text, steps=decision["steps"])
                    pending = done or tr(cfg, "cancelled")
                    display.show("speaking", "done" if done else "cancelled", source=local)
                except (OSError, RuntimeError, subprocess.SubprocessError) as error:
                    pending = str(error)
                    display.show("error", "error", pending, source=local)
            elif decision["route"] == "info":
                pending = decision["text"]
                display.show("speaking", "done", pending, source=local)
                if cfg["speak"]:
                    interruption = speak(pending)
                elif once:
                    time.sleep(1.8)
            elif decision["route"] == "command":
                try:
                    action = decision["action"]
                    result = "copied" if action == "dictate" else "done"
                    pending = text
                    read_aloud = False
                    if action == "cancel_answer":
                        if job:
                            job.close()
                            job = None
                        pending = tr(cfg, "cancelled")
                    elif action in ("voice", "computer", "manage_window", "lookup", "control"):
                        display.send(state="hidden")
                        pending = interactive(cfg, speech, decision, text)
                        if not pending:
                            result = "cancelled"
                            pending = tr(cfg, result)
                        elif pending == tr(cfg, "done", reply=True):
                            pending = text
                        else:
                            read_aloud = cfg["speak"]
                            if action == "lookup":
                                source = decision["value"].title()
                    else:
                        actions.execute(decision)
                        if action == "workspace":
                            workspace_until = time.monotonic() + 8
                    display.show("speaking", result, pending, source=source)
                    if read_aloud:
                        interruption = speak(spoken_text(pending))
                except (subprocess.SubprocessError, OSError, RuntimeError, ValueError) as e:
                    pending = str(e)
                    display.show("error", "error", pending, source=local)
            else:
                pending = tr(cfg, "unknown") + " · " + text
                display.show("error", "unknown", text, source=local)
            if once:
                time.sleep(2.5 if decision["route"] == "unknown" else 1.2)
                break
    finally:
        if job:
            job.close()


def run(cfg, once=False, image=None, dictate=False, task=None):
    RUNTIME.mkdir(mode=0o700, parents=True, exist_ok=True)
    with LOCK.open("a+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        def stop_now(*_):
            raise KeyboardInterrupt

        done = threading.Event()
        old = signal.signal(signal.SIGTERM, stop_now)
        display = Display(cfg)
        try:
            display.show("loading", "loading")
            threading.Thread(target=guard_lock, args=(done,), daemon=True).start()
            with interrupt.audio_session(cfg):
                conversation(cfg, display, once, image, dictate, task)
        except KeyboardInterrupt:
            pass
        finally:
            done.set()
            signal.signal(signal.SIGTERM, old)
            STATE.unlink(missing_ok=True)
            display.close()
