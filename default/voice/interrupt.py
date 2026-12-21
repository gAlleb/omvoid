"""Let the user speak over an answer when PipeWire confirms headphones."""
from difflib import SequenceMatcher
import json
import re
import subprocess
import threading
import time

from speech import pipewire


def is_echo(heard, spoken):
    # Headset leakage can sound like a new desktop command or question.
    def words(text):
        return re.findall(r"\w+", text.casefold().replace("ё", "е"))

    query, answer = words(heard), words(spoken)
    phrase = " ".join(query)
    if not phrase or f" {phrase} " in f" {' '.join(answer)} ":
        return True
    for i in range(len(answer)):
        candidate = " ".join(answer[i:i + len(query)])
        if SequenceMatcher(None, phrase, candidate).ratio() >= 0.85:
            return True
    return False


def _pulse(command):
    return json.loads(subprocess.check_output(
        ["pactl", "-f", "json", command], timeout=1, stderr=subprocess.DEVNULL))


def _route(microphone):
    info = _pulse("info")
    if info.get("is_local") != "yes" or "PipeWire" not in info["server_name"]:
        return None
    devices = _pulse("list")
    requested = microphone or info["default_source_name"]
    source, = [s for s in devices["sources"] if requested in
               (s["name"], s["properties"].get("object.serial"))]
    sink, = [s for s in devices["sinks"] if s["name"] == info["default_sink_name"]]
    props = source["properties"]
    if (source["name"].endswith(".monitor") or props.get("device.class") == "monitor"
            or props.get("media.class") != "Audio/Source" or props.get("node.virtual") == "true"
            or source["mute"] or sink["mute"]):
        return None

    mic, output = (str(d["properties"]["object.serial"]) for d in (source, sink))
    if not all(re.fullmatch(r"[1-9][0-9]*", s) for s in (mic, output)):
        return None
    port = (sink.get("active_port") or sink["properties"].get("device.form_factor") or "").lower()
    if re.search(r"(?:^|[-_])(headphones?|headset)(?:[-_]|$)", port):
        return mic, output
    return None


def _duplex(speech, text, level, mic, output):
    cancelled = threading.Event()
    player = finished = None

    def play():
        nonlocal player, finished
        try:
            for rate, pcm in speech.chunks(text):
                if cancelled.is_set():
                    break
                with pipewire("pw-play", rate, output, pinned=True) as proc:
                    # Keep the last process as evidence that playback may have
                    # started, even if it fails midway through a later chunk.
                    player = proc
                    if cancelled.is_set():
                        break
                    proc.communicate(pcm, timeout=90)
                    if cancelled.is_set() or proc.returncode:
                        break
        except (OSError, subprocess.SubprocessError, RuntimeError):
            pass
        finally:
            finished = time.monotonic()

    def cancel():
        cancelled.set()
        current = player
        if current is not None and current.poll() is None:
            current.kill()

    def ready():
        if speech.vad.is_speech_detected():
            cancel()
        # Keep the same capture open through the detector's onset delay.
        return finished is not None and time.monotonic() - finished > 0.25

    worker = threading.Thread(target=play)
    try:
        turn = speech.listen(level, ready, on_ready=worker.start, pinned_mic=mic)
    except (OSError, subprocess.SubprocessError, RuntimeError):
        turn = None
    finally:
        cancel()
        if worker.ident is not None:
            worker.join()
    if player is None and not turn:
        raise RuntimeError("Playback did not start")
    return turn


def _current(microphone):
    try:
        return _route(microphone)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return None


def speak(speech, text, level):
    """Return a recognition job for the interruption, or None after an ordinary answer."""
    microphone = speech.cfg["microphone"]
    route = _current(microphone)
    if route:
        try:
            turn = _duplex(speech, text, level, *route)
        except (OSError, subprocess.SubprocessError, RuntimeError):
            pass
        else:
            # A headset can be unplugged during an answer. Discard anything
            # captured across a route change, including possible feedback.
            return turn if turn and _current(microphone) == route else None
    speech.say(text)
    return None
