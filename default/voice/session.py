"""One bounded conversation. No transcript, audio or image is kept between sessions."""
import base64
import contextlib
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time

import actions
import brains
import interrupt
import planner
import status_answers
from settings import RUNTIME, provider, source_name, tr
from speech import Speech, transcript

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
    if not screen and cfg["mode"] != "cloud":
        action = actions.parse(text, language)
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


class Answer:
    """A separate process keeps slow provider requests off the capture loop."""
    def __init__(self, cfg, text, history, image):
        self.text = text
        self.proc = subprocess.Popen([sys.executable, "-IB", HERE / "main.py", "_answer"],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        data = dict(settings={**cfg, "language": cfg["reply_language"]}, text=text,
                    history=history, image=base64.b64encode(image).decode() if image else None)
        try:
            self.proc.stdin.write(json.dumps(data).encode())
            self.proc.stdin.close()
        except BaseException:
            self.close()
            raise

    def ready(self):
        return self.proc.poll() is not None

    def result(self):
        raw = self.proc.stdout.read()
        if self.proc.wait() or not raw:
            raise RuntimeError("Voice provider stopped unexpectedly")
        data = json.loads(raw)
        if "error" in data:
            raise RuntimeError(data["error"])
        return data["answer"]

    def close(self):
        if not self.ready():
            self.proc.terminate()
            try:
                self.proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        self.proc.stdout.close()


def worker():
    data = json.load(sys.stdin)
    try:
        if provider(data["settings"]) == "off":
            raise RuntimeError("Provider disabled")
        if data["image"]:
            data["image"] = base64.b64decode(data["image"], validate=True)
        answer = brains.ask(**data)
        # Bounded IPC even if a provider ignores the spoken brevity request.
        result = {"answer": answer[:900]}
    except RuntimeError as error:
        result = {"error": str(error)}
    print(json.dumps(result, ensure_ascii=False))


def conversation(cfg, display, once, image, dictate=False, task=None):
    if locked():
        raise RuntimeError("The session is locked")
    speech = Speech(cfg)
    speech.load()
    history, job = [], None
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
                    if not image:
                        history.extend([dict(role="user", content=job.text), dict(role="assistant", content=answer)])
                        history = history[-8:]
                    source = source_name(cfg)
                    display.show("speaking", "done", answer, source=source)
                    if cfg["speak"]:
                        interruption = speak(answer)
                    elif once:
                        time.sleep(min(45, max(3, len(answer) / 16)))
                    pending = answer
                except RuntimeError as error:
                    pending, source = str(error), source_name(cfg)
                    display.show("error", "error", pending, source=source)
                    time.sleep(3)
                finally:
                    job.close()
                    job = None
                if once:
                    break

            interrupted = interruption is not None
            if interrupted:
                turn, interruption = interruption, None
            else:
                turn = speech.listen(level, job.ready if job else None, on_ready=listening)
            if turn is None:
                if job and job.ready():
                    continue
                break
            display.show("processing", "processing")
            text, _ = turn.result()
            if interrupted and interrupt.is_echo(text, pending):
                text = ""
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
                if actions.is_stop(text, cfg["language"]) or locked():
                    break
                import tasks
                result = tasks.run(cfg, display, task, text)
                display.show("speaking", "done" if result else "cancelled", result or "")
                if result and cfg["speak"]:
                    speech.say(result[:900])
                else:
                    time.sleep(1.5)
                break
            decision = actions.workspace_reply(text, cfg["language"]) if followup else None
            if not decision:
                decision = route(text, cfg, screen=image is not None, dictate=dictate)
            if decision["route"] == "stop" or locked():
                break
            if decision["route"] == "answer":
                source = source_name(cfg)
                if job:
                    pending = tr(cfg, "busy")
                    continue
                display.show("processing", "thinking", text, source=source)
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
                    actions.execute(decision)
                    if decision["action"] == "workspace":
                        workspace_until = time.monotonic() + 8
                    result = "copied" if decision["action"] == "dictate" else "done"
                    display.show("speaking", result, text, source=local)
                    pending = text
                except (subprocess.SubprocessError, OSError, RuntimeError) as e:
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
            conversation(cfg, display, once, image, dictate, task)
        except KeyboardInterrupt:
            pass
        finally:
            done.set()
            signal.signal(signal.SIGTERM, old)
            STATE.unlink(missing_ok=True)
            display.close()
