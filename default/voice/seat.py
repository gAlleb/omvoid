"""One reviewed gesture on our nested Mango only. Never open a host input device."""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import time

import windows
from settings import RUNTIME

_KEYS = {"Tab": 15, "Escape": 1, "Left": 105, "Right": 106, "Up": 103, "Down": 108}


def _require(ok):
    if not ok:
        raise RuntimeError("Cannot verify the private desktop or gesture")


@contextmanager
def _connect(desk):
    # Neither a display name nor its path proves which compositor owns it.
    _require(desk.proc and desk.proc.poll() is None and desk.tmp)
    root = Path(desk.tmp.name)
    _, pid, app, _ = desk.window
    name = desk.env.get("WAYLAND_DISPLAY", "")
    _require(app == "wlroots" and root.parent == RUNTIME and root.name.startswith("desktop-")
             and root.is_absolute() and not root.is_symlink() and os.getpgid(pid) == desk.proc.pid
             and desk.env["XDG_RUNTIME_DIR"] == desk.env["HOME"] == str(root)
             and desk.env["MANGO_INSTANCE_SIGNATURE"] == str(root / f"mango-{pid}.sock")
             and name.startswith("wayland-") and name[8:].isdecimal())
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(3)
        sock.connect(str(root / name))
        peer, uid, _ = struct.unpack("3i", sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        _require((peer, uid) == (pid, os.getuid()))
        yield sock


def _box(desk, window):
    import session
    _require(not session.locked())
    outer = windows._mmsg("get", "client", str(desk.window[0]))
    _require(windows.identity(outer) == desk.window and outer.get("is_visible") is True)
    raw = subprocess.check_output(["/usr/bin/mmsg", "get", "all-clients"], env=desk.env, timeout=2)
    clients = json.loads(raw).get("clients", [])
    _require(len(clients) == 1)
    client, = clients
    _require(client.get("is_focused") is True and client.get("is_visible") is True
             and windows.identity(client) == tuple(window))
    box = tuple(client.get(k) for k in ("x", "y", "width", "height"))
    _require(all(type(v) is int for v in box))
    return box


def _frame(desk, window):
    with _connect(desk) as sock:
        box = _box(desk, window)
        # Give grim the verified connection itself. It must not reconnect by name.
        fd = sock.fileno()
        image = subprocess.check_output(["/usr/bin/grim", "-s", "1", "-"], timeout=4,
                                        env={"WAYLAND_SOCKET": str(fd)}, pass_fds=(fd,))
        _require(image.startswith(b"\x89PNG\r\n\x1a\n") and len(image) >= 24 and _box(desk, window) == box)
        width, height = struct.unpack_from(">II", image, 16)
        x, y, w, h = box
        _require(0 <= x < x + w <= width and 0 <= y < y + h <= height)
        return box, image


def capture(desk, window):
    desk._seat_frame = None
    box, image = _frame(desk, window)
    desk._seat_frame = tuple(window), box, sha256(image).digest()
    return image


def _u(*values):
    return struct.pack(f"{len(values)}I", *(v & 0xffffffff for v in values))


def _msg(obj, opcode, *args):
    return _u(obj, (8 + 4 * len(args)) << 16 | opcode, *args)


def _sync(sock, stream, callback):
    sock.sendall(_msg(1, 0, callback))
    interfaces = {}
    while True:
        data = stream.read(8)
        _require(len(data) == 8)
        obj, header = struct.unpack("II", data)
        size = (header >> 16) - 8
        _require(size >= 0)
        body = stream.read(size)
        _require(len(body) == size)
        _require(obj != 1 or header & 0xffff != 0)  # wl_display.error
        if obj == callback:
            return interfaces
        if obj == 2 and header & 0xffff == 0:
            _require(size >= 12)
            name, size = struct.unpack_from("II", body)
            interface = body[8:8 + size]
            _require(interface not in (b"wl_seat\0", b"wl_output\0") or interface not in interfaces)
            interfaces[interface] = name


def _device(sock, stream, keyboard):
    # wl_display=1, registry=2, sync=3, seat=4, manager=5, virtual device=6.
    sock.sendall(_msg(1, 1, 2))
    interfaces = _sync(sock, stream, 3)
    manager = b"zwp_virtual_keyboard_manager_v1\0" if keyboard else b"zwlr_virtual_pointer_manager_v1\0"
    _require(b"wl_output\0" in interfaces)
    for obj, name in ((4, b"wl_seat\0"), (5, manager)):
        _require(name in interfaces)
        padded = name + bytes(-len(name) % 4)
        sock.sendall(_u(2, (24 + len(padded)) << 16, interfaces[name], len(name)) + padded + _u(1, obj))
    sock.sendall(_msg(5, 0, 4, 6))
    if keyboard:
        data = subprocess.check_output(["/usr/bin/xkbcli", "compile-keymap", "--layout", "us"], env={}, timeout=2) + b"\0"
        with os.fdopen(os.memfd_create("voice-layout"), "wb") as fd:
            fd.write(data)
            fd.seek(0)
            sock.sendmsg([_msg(6, 0, 1, len(data))], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, _u(fd.fileno()))])
    _sync(sock, stream, 7)


def _gesture(op, args, box, image):
    _require(isinstance(args, list))
    now = int(time.monotonic() * 1000)
    if op == "key":
        _require(len(args) == 1 and isinstance(args[0], str) and args[0] in _KEYS)
        return _msg(6, 2, 0, 0, 0, 0) + b"".join(_msg(6, 1, now, _KEYS[args[0]], state) for state in (1, 0))
    width, height = struct.unpack_from(">II", image, 16)
    x, y, w, h = box
    frame = _msg(6, 4)

    def move(px, py):
        _require(type(px) is type(py) is int and x + 5 <= px < x + w - 5 and y + 5 <= py < y + h - 5)
        return _msg(6, 1, now, 2 * px + 1, 2 * py + 1, 2 * width, 2 * height) + frame

    if op == "scroll":
        _require(args in (["up"], ["down"]))
        delta = 1 if args[0] == "down" else -1
        return move(x + w // 2, y + h // 2) + _msg(6, 5, 0) + _msg(6, 7, now, 0, 15 * 256 * delta, delta) + frame
    _require((op == "click" and len(args) == 2) or (op == "drag" and len(args) == 4))
    down = move(*args[:2]) + _msg(6, 2, now, 0x110, 1) + frame  # BTN_LEFT
    return down + (move(*args[2:]) if op == "drag" else b"") + _msg(6, 2, now, 0x110, 0) + frame


def perform(desk, window, op, args, image):
    previous = getattr(desk, "_seat_frame", None)
    desk._seat_frame = None
    _require(previous and previous[0] == tuple(window) and isinstance(image, bytes) and previous[2] == sha256(image).digest())
    gesture = _gesture(op, args, previous[1], image)
    with _connect(desk) as sock, sock.makefile("rb") as stream:
        _device(sock, stream, op == "key")
        _require(_frame(desk, window) == (previous[1], image))
        sock.sendall(gesture)
        _sync(sock, stream, 8)
    return True
