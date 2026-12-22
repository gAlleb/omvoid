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
import routing
import settings
import status_answers
import tasks
import windows
from endpoint import unfinished_question
from settings import RUNTIME, provider, source_name, tr
from speech import CONFIRM, Speech, spoken_stop, spoken_text, transcript

HERE = Path(__file__).resolve().parent
STATE = RUNTIME / "status.json"
LOCK = RUNTIME / "session.lock"


def route(text, cfg, *, screen=False, dictate=False, classify=False):
    language = cfg["language"]
    if not transcript(text, language):
        return {"route": "unknown"}
    if actions.is_stop(text, language):
        return {"route": "stop"}
    if cfg.get("remote_stt"):
        brain = provider(cfg)
        if brain in settings.INTERNAL and actions.is_question(text, language):
            return {"route": "answer", "provider": brain}
        return {"route": "transcript"}
    if dictate:
        return {"route": "command", "action": "dictate", "value": text}
    if not screen:
        key = actions.request(text, language)
        i = settings.LANGUAGES.index(language)
        edit = computer.edit_request(text, language)
        if key in actions.vocabulary(language)["writing"]["begin"]:
            edit = dict(action="edit_text", value="dictation", text="")
        if edit:
            return {"route": "command", **edit} if cfg["mode"] != "cloud" else {"route": "unknown"}
        if key == ("show last answer", "покажи последний ответ", "zeige die letzte antwort", "muestra la última respuesta")[i]:
            return {"route": "command", "action": "show_answer"}
        if key == ("forget context", "забудь контекст", "vergiss den kontext", "olvida el contexto")[i]:
            return {"route": "command", "action": "forget"}
        if key in ("cancel all answers|cancel tasks|cancel background tasks",
                   "отмени все ответы|отмени задачи|отмени фоновые задачи",
                   "alle antworten abbrechen|aufgaben abbrechen", "cancela todas las respuestas|cancela las tareas")[i].split("|"):
            return {"route": "command", "action": "cancel_all"}
        if actions.is_cancel_answer(text, language):
            return {"route": "command", "action": "cancel_answer"}
        if lookup.research(key, language):
            if cfg["mode"] == "hybrid" and provider(cfg) == "codex":
                return {"route": "answer", "provider": "codex", "topic": "research"}
            return {"route": "info", "text": tr(cfg, "research_mode", reply=True)}
        if topic := tasks.topic(key, language):
            if topic == "edit":
                if cfg["mode"] == "cloud":
                    return {"route": "unknown"}
                return {"route": "command", "action": "edit_project"}
            return {"route": "answer", "provider": provider(cfg), "topic": topic}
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
        if not actions.is_question(text, language):
            if routing.plan_request(text, language):
                if provider(cfg) == "off":
                    return {"route": "info", "text": tr(cfg, "choose")}
                return {"route": "answer", "provider": provider(cfg), "topic": "plan"}
            if classify and cfg.get("router"):
                return routing.decide(text, cfg)
            if cfg["mode"] == "hybrid":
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
        self.pending = 0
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
        if self.pending:
            status["pending"] = self.pending
            title += f'  ·  {tr(self.cfg, "pending")} {self.pending}'
        if self.cfg.get("speaker_interrupt"):
            status["aec_active"] = interrupt.aec_active()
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
    def __init__(self, cfg, text, history, image, *, task=None):
        self.proc = subprocess.Popen([sys.executable, "-IB", HERE / "main.py", "_answer"],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
        data = dict(settings={**cfg, "language": cfg["reply_language"]}, text=text,
                    history=history, image=base64.b64encode(image).decode() if image else None, task=task)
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
        raw = self.proc.stdout.readline(16384)
        if not raw:
            raise RuntimeError("Voice provider stopped unexpectedly")
        try:
            data = json.loads(raw)
        except ValueError:
            raise RuntimeError("Interrupted Voice reply") from None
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
        return controls.run(cfg, decision, text, speech=speech)
    if action == "voice":
        import menu
        patch = menu.voice_patch(cfg, decision["value"])
        if menu.ensure_voice(cfg, patch):
            settings.load(patch)
            cfg.update(patch)
            speech.speaker = None
            return menu.sample(cfg)


def collect_text(cfg, speech, display, level, continuous):
    """Dictated phrases never enter the command router, history or answer queue."""
    lang = cfg["language"]
    words = actions.vocabulary(lang)["writing"]
    draft = ""

    def ready():
        hint = "«" + words["finish"][0].capitalize() + "»" if continuous else ""
        display.show("listening", "writing" if continuous else "say_text", draft[-100:], source=hint)

    with contextlib.closing(speech.phrases(level, ready)) as phrases:
        for phrase in phrases:
            if not phrase:
                continue
            key = actions.request(phrase, lang)
            if actions.is_stop(phrase, lang):
                return None
            if key in words["cancel"]:
                return ""
            if not continuous:
                return phrase
            if key in words["finish"]:
                break
            op = (computer.edit_request(phrase, lang) or {}).get("value")
            if op == "newline" or key == words["paragraph"]:
                draft += "\n\n" if key == words["paragraph"] else "\n"
            elif op == "delete_word":
                draft = re.sub(r"[^\S\n]*\S+[^\S\n]*\Z", "", draft)
            else:
                if draft and not draft.endswith("\n") and phrase[0] not in ",.!?;:":
                    draft += " "
                draft += phrase
            if len(draft) > 4096:
                raise RuntimeError(tr(cfg, "draft_limit"))
    return draft if draft.strip() else ""


def conversation(cfg, display, once, image, dictate=False, task=None):
    if locked():
        raise RuntimeError("The session is locked")
    if cfg.get("remote_stt") and (task or image is not None or dictate):
        raise RuntimeError("Desktop tasks require local speech recognition")
    # A one-shot request must not leave the microphone open indefinitely.
    if (once or task) and not cfg["idle_timeout"]:
        cfg = dict(cfg, idle_timeout=settings.DEFAULT["idle_timeout"])
    speech = Speech(cfg)
    speech.stop_requested = False
    speech.load()
    window = None

    def mark_window():
        # Remember only a Mango identity at speech onset. Inspect fields only for an explicit edit.
        nonlocal window
        window = None
        with contextlib.suppress(OSError, RuntimeError):
            window = windows.identity(windows.focused())

    if not (task or dictate or image is not None or cfg["remote_stt"] or cfg["mode"] == "cloud"):
        speech.on_speech = mark_window
    histories, saved, jobs = {}, {}, []
    last_answer = ""
    current = None

    def ready_job():
        # Finish a streaming reply before speaking another one.
        candidates = [current] if current else jobs
        return next((j for j in candidates if once or j.ready()), None)

    def cancel(job):
        nonlocal current
        if job is current:
            current = None
        jobs.remove(job)
        display.pending = len(jobs)
        job.close()

    def forget(key):
        old = histories.pop(key, None)
        for job in jobs[:]:
            if job.history is old:
                cancel(job)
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

    def confirm_terminal(text):
        def ready():
            display.show("confirming", "terminal_paste", text, source=f'«{CONFIRM[cfg["language"]]}»')
        return speech.confirm(level, on_ready=ready)

    def speak(text):
        if once or not cfg["interrupt"]:
            return speech.say(text)
        return interrupt.speak(speech, text, level)

    def run_plan(text, steps, source):
        done = tasks.run(cfg, display, "plan", text, steps=steps, speech=speech)
        display.show("speaking", "done" if done else "cancelled", source=source)
        return done or tr(cfg, "cancelled")

    try:
        while not speech.stop_requested:
            if interruption is None and (job := ready_job()):
                workspace_until = 0
                try:
                    answer = job.result()
                    if job.plan is not None:
                        # A proposal is never spoken, saved in chat or used as a command.
                        try:
                            steps = planner.resolve(answer, job.plan, job.question, cfg["language"])
                        except RuntimeError:
                            raise RuntimeError(tr(cfg, "invalid_plan")) from None
                        source = job.source
                        display.pending = len(jobs) - 1
                        pending = run_plan(job.question, steps, source)
                        cancel(job)
                        if once:
                            break
                        continue
                    partial = isinstance(answer, dict)
                    if partial:
                        current = job
                        answer = answer["part"]
                    else:
                        last_answer = answer
                        job.history.extend([dict(role="user", content=job.question),
                                            dict(role="assistant", content=answer)])
                        del job.history[:-8]
                        display.pending = len(jobs) - 1
                    source = job.source
                    display.show("speaking", "done", answer, source=source)
                    if cfg["speak"] and job.speaker:
                        plain = spoken_text(answer)
                        rest = plain[len(job.spoken):].strip() if plain.startswith(job.spoken) else ""
                        if rest:
                            interruption = speak(rest) if job.speaker is speech else job.speaker.say(rest)
                        job.spoken = plain
                    elif once:
                        time.sleep(min(45, max(3, len(answer) / 16)))
                    pending = answer
                    if partial:
                        continue
                except (OSError, RuntimeError, subprocess.SubprocessError) as error:
                    pending, source = str(error), job.source
                    display.show("error", "error", pending, source=source)
                    time.sleep(3)
                cancel(job)
                if once:
                    break
                continue

            interrupted = interruption is not None
            if interrupted:
                turn, interruption = interruption, None
            else:
                window = None
                if task in ("type", "computer"):
                    target = computer.target(editable=True, language=cfg["language"]) if task == "type" else computer.target()
                ready = ready_job if jobs else None
                if clause:
                    ready = lambda: time.monotonic() >= deadline
                turn = speech.listen(level, ready, on_ready=listening)
            if turn is None and not clause:
                if ready_job():
                    continue
                break
            display.show("processing", "processing")
            text, incomplete = turn.result() if turn is not None else (clause, False)
            # An exact stop wins over a fuzzy echo match, even during playback.
            if task != "type" and not dictate and spoken_stop(text, cfg):
                break
            if (interrupted and interrupt.is_echo(text, pending)) or interrupt.recent_echo(text):
                if jobs:
                    continue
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
            heard = speech.last_language if cfg.get("remote_stt") and cfg.get("_follow_speech") else None
            turn_cfg = dict(cfg, language=heard, reply_language=heard, voice="auto") if heard else cfg
            if task:
                if locked():
                    break
                if task in ("type", "computer"):
                    display.send(state="hidden")
                    result = computer.run(cfg, task, text, target, confirm_terminal=confirm_terminal)
                else:
                    result = tasks.run(cfg, display, task, text, speech=speech)
                display.show("speaking", "done" if result else "cancelled", result or "")
                if result and cfg["speak"]:
                    speech.say(spoken_text(result[:900]))
                else:
                    time.sleep(1.5)
                break
            decision = actions.workspace_reply(text, cfg["language"]) if followup else None
            if not decision:
                decision = route(text, turn_cfg, screen=image is not None, dictate=dictate, classify=True)
            # Wait once before submitting a cut-off question, so the provider
            # gets one request. Independent commands always take priority.
            if clause:
                if (turn is not None and not decision.get("topic") and len(text.split()) <= 8
                        and decision["route"] in ("unknown", "answer")
                        and not actions.is_question(text, cfg["language"])):
                    text = clause.rstrip(".…") + " " + text
                    decision = route(text, cfg, classify=True)
                clause = ""
            elif (not once and not jobs and not decision.get("topic") and decision["route"] == "answer"
                  and unfinished_question(text, cfg["language"], incomplete)):
                clause, deadline = text, time.monotonic() + 3
                pending = text + " …"
                continue
            if decision["route"] == "stop" or locked():
                break
            if current and interrupted and decision.get("action") != "cancel_answer":
                cancel(current)
            if decision["route"] == "transcript":
                pending = text
                display.show("speaking", "heard", text)
                if once:
                    time.sleep(3)
                    break
                continue
            if decision["route"] == "answer":
                if len(jobs) >= 3:
                    pending = tr(cfg, "busy")
                    continue
                try:
                    request, picture = text, image
                    topic = decision.get("topic")
                    key = {"screen": "image", "project": "files", "refresh": "files"}.get(topic, topic)
                    reply = turn_cfg
                    instructions = tasks._ASK if key == "files" else None
                    plan = None
                    if decision["provider"] == "off":
                        raise RuntimeError(tr(cfg, "choose"))
                    if topic == "research":
                        import review
                        display.send(state="hidden")
                        if not review.review(cfg, "Codex", tr(cfg, "research"), text, tr(cfg, "send").format("Codex")):
                            pending = tr(cfg, "cancelled")
                            if once:
                                break
                            continue
                        reply = dict(turn_cfg, _research=True)
                    elif topic == "plan":
                        proposal = tasks.run(cfg, display, "plan", text, select_only=True)
                        if not proposal:
                            pending = tr(cfg, "cancelled")
                            if once:
                                break
                            continue
                        instructions, payload, plan = proposal
                        request = json.dumps(payload, ensure_ascii=False)
                        reply = dict(turn_cfg, speak=False)
                    elif topic:
                        data = tasks.context(cfg, display, topic, text, saved)
                        if data is None:
                            pending = tr(cfg, "cancelled")
                            if once:
                                break
                            continue
                        request, picture = data
                        if key != topic:
                            forget(key)
                            last_answer = ""
                    if locked():
                        break
                    history = [] if key in ("research", "plan") else histories.setdefault(key or provider(reply), [])
                    source = source_name(reply)
                    display.pending = len(jobs) + 1
                    display.show("processing", "thinking", text, source=source)
                    speaker = speech
                    if cfg["speak"] and reply["reply_language"] != cfg["reply_language"]:
                        import models
                        speaker = Speech(reply, synthesis=True) if models.installed(models.voice(reply)) else None
                    job = Answer(reply, request, history, picture, task=instructions)
                    job.plan = plan
                    job.speaker = speaker
                    job.question, job.history, job.source, job.spoken = text, history, source, ""
                    jobs.append(job)
                    pending = tr(cfg, "thinking") + " · " + text
                except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as error:
                    display.pending = len(jobs)
                    pending = str(error)
                    display.show("error", "error", pending)
                    if once:
                        time.sleep(2)
                        break
                continue
            source = local
            if decision["route"] == "plan":
                try:
                    pending = run_plan(text, decision["steps"], local)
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
                    awaiting_text = False
                    result = "copied" if action == "dictate" else "done"
                    pending = text
                    read_aloud = False
                    if action in ("cancel_answer", "cancel_all", "forget"):
                        latest = [current] if current else jobs[-1:]
                        for job in (latest if action == "cancel_answer" else jobs[:]):
                            cancel(job)
                        if action == "forget":
                            histories.clear()
                            saved.clear()
                            last_answer = ""
                        pending = tr(cfg, "forgot" if action == "forget" else "cancelled")
                    elif action == "show_answer":
                        import review
                        display.send(state="hidden")
                        review.review(cfg, "OMVOID Voice", "", last_answer or tr(cfg, "no_answer"))
                        pending = ""
                    elif action == "edit_text":
                        awaiting_text = decision["value"] in ("type", "dictation") and not decision["text"]
                        display.send(state="hidden")
                        target = computer.target(editable=True, language=cfg["language"])
                        if target[0] != window:
                            raise RuntimeError(tr(cfg, "focus_changed"))
                        if awaiting_text:
                            draft = collect_text(cfg, speech, display, level, decision["value"] == "dictation")
                            awaiting_text = False
                            if draft is None:
                                break
                            display.send(state="hidden")
                            done = draft and computer.run(cfg, "type", draft, target, confirm_terminal=confirm_terminal)
                        else:
                            done = computer.edit(cfg, decision, target, confirm_terminal=confirm_terminal)
                        result = "done" if done else "cancelled"
                        pending = ""
                    elif action == "edit_project":
                        if "root" not in saved:
                            raise RuntimeError(tr(cfg, "no_context"))
                        pending = tasks.run(cfg, display, "code", text, root=saved["root"])
                        if pending:
                            saved.pop("files", None)
                            forget("files")
                            last_answer = ""
                        else:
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
                    # The next phrase may already be private dictation. Explain why listening stops.
                    display.show("error", "stopped" if awaiting_text else "error", pending, source=local)
                    if action == "edit_text":
                        time.sleep(2)
                        if awaiting_text or once:
                            break
                        pending = ""
            else:
                pending = tr(cfg, "unknown") + " · " + text
                display.show("error", "unknown", text, source=local)
            if once:
                time.sleep(2.5 if decision["route"] == "unknown" else 1.2)
                break
    finally:
        for job in jobs:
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
            import local_ai
            with interrupt.audio_session(cfg), local_ai.runtime(cfg):
                conversation(cfg, display, once, image, dictate, task)
        except KeyboardInterrupt:
            pass
        finally:
            done.set()
            signal.signal(signal.SIGTERM, old)
            STATE.unlink(missing_ok=True)
            display.close()
