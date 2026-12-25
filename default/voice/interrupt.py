"""Voice interruption on headphones or a verified WebRTC monitor path."""
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from difflib import SequenceMatcher
import json
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import threading
import time
from typing import NamedTuple

from speech import pipewire, spoken_stop


class Route(NamedTuple):
    mic: str
    output: str
    speakers: bool = False
    monitor: str = ""


_echo = ContextVar("voice_echo", default=None)
_recent = ContextVar("voice_spoken", default=None)
_UNAVAILABLE = (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError)


def is_echo(heard, spoken):
    # A leaked answer, including one with short words missing, can sound
    # like a new desktop command or question.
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
        span = iter(answer[i:i + len(query) + 2])
        if all(word in span for word in query):
            return True
    return False


def remember(text):
    recent = _recent.get()
    if recent is not None:
        recent[:] = recent[-1:] + [(time.monotonic(), text)]


def recent_echo(text):
    # A delayed reflection can be picked up after the next capture starts.
    recent = _recent.get()
    if not recent:
        return False
    now = time.monotonic()
    return any(now - timestamp < 3.5 and is_echo(text, spoken) for timestamp, spoken in recent)


def aec_active():
    echo = _echo.get()
    return bool(echo and echo[0].poll() is None)


def diagnostics(cfg):
    modules = ("pipewire-0.3/libpipewire-module-echo-cancel.so", "spa-0.2/aec/libspa-aec-webrtc.so")
    available = all((Path("/usr/lib") / module).is_file() for module in modules)
    return {"webrtc_aec": available and all(shutil.which(tool) for tool in ("pw-cli", "pw-dump", "pactl", "setpriv")),
            "aec_active": aec_active()}


def _pulse(command):
    return json.loads(subprocess.check_output(
        ["pactl", "-f", "json", command], timeout=1, stderr=subprocess.DEVNULL))


def _server():
    info = _pulse("info")
    if info.get("is_local") == "yes" and "PipeWire" in info["server_name"]:
        return info


def _graph():
    graph = json.loads(subprocess.check_output(["pw-dump"], timeout=1, stderr=subprocess.DEVNULL))
    nodes = {n["id"]: n["info"]["props"] for n in graph if n["type"].endswith(":Node")}
    links = [n["info"] for n in graph if n["type"].endswith(":Link")
             and n["info"]["state"] in ("active", "paused")]
    return graph, nodes, links


def _downstream(sink, sinks):
    # Keep playing through the selected DSP. Only the echo reference should
    # bypass it, tapping the one physical device *after* its EQ and limiter.
    _, nodes, links = _graph()
    serial = str(sink["properties"]["object.serial"])
    chain, = [p for p in nodes.values() if str(p.get("object.serial")) == serial]
    output, = [i for i, p in nodes.items() if p.get("node.name") == sink["name"] + "_output"
               and any(chain.get(key) is not None and chain[key] == p.get(key)
                       for key in ("client.id", "module.id", "node.link-group"))]
    target, = {link["input-node-id"] for link in links if link["output-node-id"] == output}
    device, = [s for s in sinks if str(s["properties"].get("object.serial")) == str(nodes[target]["object.serial"])]
    props = device["properties"]
    if (device["mute"] or props.get("node.virtual") == "true" or props.get("device.id") is None
            or props.get("media.class") != "Audio/Sink"):
        raise ValueError("Unverified output behind DSP")
    return device


def _route(microphone):
    info = _server()
    if not info:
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
    monitor = ""
    props = sink["properties"]
    if props.get("node.virtual") == "true" or (props.get("node.name") and not
            (sink.get("active_port") or props.get("device.form_factor"))):
        sink = _downstream(sink, devices["sinks"])
        monitor = str(sink["properties"]["object.serial"])
    if not all(re.fullmatch(r"[1-9][0-9]*", s) for s in (mic, output, monitor or output)):
        return None
    # ALSA UCM exposes ports such as "[Out] Headphones" and "[Out] Speaker".
    port = (sink.get("active_port") or sink["properties"].get("device.form_factor") or "").lower()
    port = port.removeprefix("[out] ").strip()
    if re.search(r"(?:^|[-_])(headphones?|headset)(?:[-_]|$)", port):
        return Route(mic, output, monitor=monitor)
    if re.search(r"(?:^|[-_])speakers?(?:[-_]|$)", port):
        return Route(mic, output, speakers=True, monitor=monitor)
    return None


def _verified_source(proc, name, route):
    # Verify both incoming links. A device labelled "echo cancel" alone says
    # nothing about which microphone and loudspeaker are actually connected.
    if proc.poll() is not None:
        return None
    graph, nodes, links = _graph()
    clients = {n["id"] for n in graph if n["type"].endswith(":Client")
               and str(n["info"]["props"].get("application.process.id")) == str(proc.pid)}
    own = {p["node.name"]: i for i, p in nodes.items() if p.get("client.id") in clients}
    for suffix, serial in (("-capture", route.mic), ("-monitor", route.monitor or route.output)):
        node = own.get(name + suffix)
        if node is None or (suffix == "-monitor" and nodes[node].get("stream.capture.sink") is not True):
            return None
        sources = {str(nodes[link["output-node-id"]]["object.serial"])
                   for link in links if link["input-node-id"] == node}
        if sources != {serial}:
            return None
    if name in own:
        return str(nodes[own[name]]["object.serial"])


def _start_echo(stack, route):
    # The module lives in pw-cli, never in the user's daemon. Monitor mode
    # references post-mix speaker audio without creating a replacement sink.
    name = "omvoice-" + secrets.token_hex(8)
    pin = "node.dont-fallback = true node.dont-reconnect = true node.dont-move = true"
    args = ("{ library.name = aec/libspa-aec-webrtc monitor.mode = true audio.position = [ MONO ] "
            f"capture.props = {{ node.name = {name}-capture target.object = {route.mic} {pin} }} "
            f"sink.props = {{ node.name = {name}-monitor target.object = {route.monitor or route.output} {pin} }} "
            f"source.props = {{ node.name = {name} priority.session = -1 }} }}")
    proc = stack.enter_context(subprocess.Popen(
        ["setpriv", "--pdeathsig", "TERM", "pw-cli", "-m", "load-module",
         "libpipewire-module-echo-cancel", args], stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    stack.callback(proc.kill)
    try:
        for _ in range(8):
            if proc.poll() is not None:
                break
            time.sleep(0.05)
            if _verified_source(proc, name, route):
                return proc, name, route
    except _UNAVAILABLE:
        pass
    proc.kill()


@contextmanager
def audio_session(cfg):
    """Hold optional background resources only while this conversation is active."""
    with ExitStack() as stack:
        stack.callback(_recent.reset, _recent.set([]))
        if cfg.get("duck"):
            from media_duck import duck
            try:
                if _server():
                    stack.enter_context(duck())
            except _UNAVAILABLE:
                pass
        echo = None
        if (cfg.get("speaker_interrupt") and cfg.get("interrupt") and cfg.get("speak")
                and not cfg.get("remote_stt")):
            route = _current(cfg["microphone"])
            if route and route.speakers:
                try:
                    echo = _start_echo(stack, route)
                except _UNAVAILABLE:
                    pass
        token = _echo.set(echo)
        stack.callback(_echo.reset, token)
        yield


def _input(route):
    if not route.speakers:
        return route.mic
    echo = _echo.get()
    if echo and echo[2] == route:
        try:
            return _verified_source(*echo)
        except _UNAVAILABLE:
            return None


def _duplex(speech, text, level, mic, output, *, speaker=False):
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
        # Keep the same capture open through the detector's onset delay.
        return finished is not None and time.monotonic() - finished > (0.6 if speaker else 0.25)

    def interruption(heard):
        # VAD cannot distinguish the user's voice from our own playback.
        return spoken_stop(heard, speech.cfg) or not (is_echo(heard, text) or recent_echo(heard))

    worker = threading.Thread(target=play)
    try:
        try:
            turn = speech.listen(level, ready, on_ready=worker.start, pinned_mic=mic,
                                 speaker=speaker, accept=interruption)
        except (OSError, subprocess.SubprocessError, RuntimeError):
            turn = None
        # Losing capture alone must not cut off a healthy player.
        if turn is None and worker.ident is not None:
            worker.join()
    finally:
        if finished is None:
            cancel()
            if worker.ident is not None:
                worker.join()
    if player is None and not turn:
        raise RuntimeError("Playback did not start")
    if player is not None:
        remember(text)
    return turn


def _current(microphone):
    try:
        return _route(microphone)
    except _UNAVAILABLE:
        return None


def speak(speech, text, level):
    """Return a recognition job for the interruption, or None after an ordinary answer."""
    if speech.cfg.get("remote_stt"):
        # Remote recognition receives only a completed turn, never duplex capture.
        return speech.say(text)
    microphone = speech.cfg["microphone"]
    route = _current(microphone)
    if route and (mic := _input(route)):
        try:
            turn = _duplex(speech, text, level, mic, route.output, speaker=route.speakers)
        except (OSError, subprocess.SubprocessError, RuntimeError):
            pass
        else:
            # A headset can be unplugged during an answer. Discard anything
            # captured across a route change, including possible feedback.
            return turn if turn and _current(microphone) == route and _input(route) == mic else None
    speech.say(text)
    return None
