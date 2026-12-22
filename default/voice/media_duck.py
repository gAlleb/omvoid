"""Lower media streams while the Voice process holds the control pipe open."""
from contextlib import contextmanager
import json
import os
import select
import subprocess
import sys


def _set(index, channels):
    subprocess.run(["pactl", "set-sink-input-volume", str(index), *map(str, channels)],
                   check=True, timeout=1)


def _update(saved, restore=False):
    streams = json.loads(subprocess.check_output(["pactl", "-f", "json", "list", "sink-inputs"], timeout=1))
    for stream in streams:
        props = stream.get("properties", {})
        serial = props.get("object.serial")
        volume = stream.get("volume", {})
        if not serial or not volume:
            continue
        # Pulse indices can be reused. Also check the PipeWire serial and
        # channel layout, and leave a manual volume change alone.
        key = (stream["index"], serial, tuple(volume))
        current = tuple(channel["value"] for channel in volume.values())
        try:
            if restore:
                if key in saved and current == saved[key][1]:
                    _set(stream["index"], saved[key][0])
                continue
            if key in saved or stream.get("mute") or stream.get("corked"):
                continue
            if props.get("media.role", "").lower() not in ("music", "video", "movie", "game"):
                continue
            # Pulse volume is cubic. Multiplying by 0.63 lowers audio by 12 dB.
            reduced = tuple(round(v * 0.63) for v in current)
            if reduced != current:
                saved[key] = current, reduced
                _set(stream["index"], reduced)
        except (OSError, subprocess.SubprocessError):
            # A player can disappear between the snapshot and the adjustment.
            continue


def _watch():
    saved = {}
    try:
        with subprocess.Popen(["pactl", "subscribe"], stdout=subprocess.PIPE,
                              env=dict(os.environ, LC_ALL="C")) as events:
            try:
                _update(saved)
                while True:
                    ready = select.select([sys.stdin, events.stdout], [], [])[0]
                    if sys.stdin in ready:
                        break
                    changes = os.read(events.stdout.fileno(), 8192)
                    if not changes:
                        break
                    if b"on sink-input" in changes:
                        _update(saved)
            finally:
                events.terminate()
    finally:
        if saved:
            _update(saved, restore=True)


@contextmanager
def duck():
    # An independent process receives EOF even if Voice is killed or crashes.
    try:
        worker = subprocess.Popen([sys.executable, "-IB", __file__], stdin=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        yield
        return
    with worker:
        yield


if __name__ == "__main__":
    _watch()
