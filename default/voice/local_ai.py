"""Optional offline Qwen chat. Only setup() may download files."""

from contextlib import contextmanager
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import subprocess
import tarfile
import tempfile
import time

import models


DATA = models.DATA / "ai"
_TAG = "b13368"
# CPU builds pinned to the release selected by llama.cpp v1.2.0.
_BUILDS = {
    "x86_64": ("x64", 24501903, "20bc773e5520fd593df1cd7f51d9845f4b7e565296fbda940db739727358ba83"),
    "aarch64": ("arm64", 19904357, "d8d87879ea308f4f3e6bfcd2ed2b913e39da20d1da890958607be6aa51494580"),
}
_MODEL = (
    "https://huggingface.co/unsloth/Qwen3-0.6B-GGUF/resolve/"
    "50968a4468ef4233ed78cd7c3de230dd1d61a56b/Qwen3-0.6B-Q4_K_M.gguf",
    396705472, "ac2d97712095a558e31573f62f466a3f9d93990898b0ec79d7c974c1780d524a",
)
_GGUF = DATA / f"Qwen3-0.6B-Q4_K_M-{_MODEL[2][:12]}.gguf"
_LARGE = (
    "https://huggingface.co/unsloth/Qwen3-4B-GGUF/resolve/"
    "22c9fc8a8c7700b76a1789366280a6a5a1ad1120/Qwen3-4B-Q4_K_M.gguf",
    2497281312, "f6f851777709861056efcdad3af01da38b31223a3ba26e61a4f8bf3a2195813a",
)
NAMES = {"builtin": "Qwen3 0.6B", "qwen4": "Qwen3 4B"}
_BIN = DATA / f"llama-{_TAG}-{models.ARCH}"
# Keep the original completion runner usable on machines installed before chat reuse.
_FILES = {
    "llama-completion": "llama-completion",
    "libllama-completion-impl.so": "libllama-completion-impl.so",
    "libllama-common.so.1.2.0": "libllama-common.so.1",
    "libllama.so.1.2.0": "libllama.so.1",
    "libggml.so.1.3.0": "libggml.so.1",
    "libggml-base.so.1.3.0": "libggml-base.so.1",
}
_SERVER = {
    "llama-server": "llama-server",
    "libllama-server-impl.so": "libllama-server-impl.so",
    "libmtmd.so.1.2.0": "libmtmd.so.1",
}
_ENV = {"LANG": "C.UTF-8", "HOME": "/nonexistent", "PATH": "/usr/bin:/bin"}


def _ready(folder):
    return (all((folder / name).is_file() for name in _FILES.values())
            and os.access(folder / "llama-completion", os.X_OK)
            and any(folder.glob("libggml-cpu-*.so")))


def choice(cfg):
    return "qwen4" if cfg["model"] == "4b" else "builtin"


def weights(large):
    if large:
        return DATA / f"Qwen3-4B-Q4_K_M-{_LARGE[2][:12]}.gguf", _LARGE
    return _GGUF, _MODEL


def _has_model(large):
    path, asset = weights(large)
    return path.is_file() and path.stat().st_size == asset[1]


def available(large=False) -> bool:
    return _ready(_BIN) and _has_model(large)


def installed_model(cfg):
    preferred = cfg.get("brain") == "builtin" and cfg.get("model") == "4b"
    for large in (preferred, not preferred):
        if available(large):
            return "4b" if large else ""


def _server_ready(folder):
    return all((folder / name).is_file() for name in _SERVER.values()) and os.access(folder / "llama-server", os.X_OK)


def download_mb(large=False, *, upgrade=False) -> float:
    size = 0 if _has_model(large) else weights(large)[1][1]
    if (not _ready(_BIN) or (upgrade and not _server_ready(_BIN))) and models.ARCH in _BUILDS:
        size += _BUILDS[models.ARCH][1]
    return size / 1_000_000


def _download(asset, target):
    url, size, digest = asset
    subprocess.run(["curl", "-q", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
                    "--retry", "2", "--connect-timeout", "15", "--speed-limit", "512",
                    "--speed-time", "90", "--max-filesize", str(size), "-o", target, url],
                   check=True, stdin=subprocess.DEVNULL)
    with target.open("rb") as source:
        if target.stat().st_size != size or hashlib.file_digest(source, "sha256").hexdigest() != digest:
            raise RuntimeError("Local AI download failed SHA-256 verification")


def _unpack(archive, folder):
    folder.mkdir()
    with tarfile.open(archive, "r|gz") as tar:
        for member in tar:
            source = Path(member.name)
            if not member.isfile() or source.parent != Path("llama-" + _TAG):
                continue
            name = _FILES.get(source.name) or _SERVER.get(source.name)
            if source.match("libggml-cpu-*.so"):
                name = source.name
            if name:
                with tar.extractfile(member) as src, (folder / name).open("xb") as out:
                    shutil.copyfileobj(src, out)
    for binary in ("llama-completion", "llama-server"):
        if (folder / binary).is_file():
            (folder / binary).chmod(0o700)
    if not _ready(folder) or not _server_ready(folder):
        raise RuntimeError("Incomplete llama.cpp runtime")


def setup(progress=print, *, large=False):
    if models.ARCH not in _BUILDS or platform.libc_ver()[0] != "glibc":
        raise RuntimeError("Local AI requires glibc on x86_64 or aarch64")
    arch, size, digest = _BUILDS[models.ARCH]
    url = f"https://github.com/ggml-org/llama.cpp/releases/download/{_TAG}/llama-{_TAG}-bin-ubuntu-{arch}.tar.gz"
    try:
        DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (DATA / "setup.lock").open("a") as lock, tempfile.TemporaryDirectory(dir=DATA) as tmp:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            stage = Path(tmp)
            refresh = not _ready(_BIN) or not _server_ready(_BIN)
            need = download_mb(large, upgrade=True) * 1_000_000 + (80_000_000 if refresh else 0)
            if shutil.disk_usage(DATA).free < need:
                raise RuntimeError("Not enough space for local AI")
            if refresh:
                progress(f"llama.cpp CPU  ·  {size / 1e6:.1f} MB")
                _download((url, size, digest), stage / "runtime.tar.gz")
                _unpack(stage / "runtime.tar.gz", stage / "bin")
                subprocess.run([stage / "bin/llama-completion", "--version"], check=True,
                               env=_ENV, cwd=stage, stdin=subprocess.DEVNULL, timeout=10,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                backup = stage / "previous"
                if _BIN.exists():
                    _BIN.rename(backup)
                try:
                    (stage / "bin").rename(_BIN)
                except BaseException:
                    if backup.exists():
                        backup.rename(_BIN)
                    raise
            if not _has_model(large):
                path, asset = weights(large)
                progress(f"{path.name.split('-Q4')[0]} Q4_K_M  ·  {asset[1] / 1e6:.1f} MB")
                _download(asset, stage / "model.gguf")
                (stage / "model.gguf").replace(path)
    except BlockingIOError:
        raise RuntimeError("Local AI setup is already running") from None
    except (OSError, subprocess.SubprocessError, tarfile.TarError):
        raise RuntimeError("Could not install local AI. Check network, disk space and CPU runtime") from None


@contextmanager
def _request(path, timeout, payload=None):
    # The HTTP parser operates over this one private socket. Never fall back to TCP.
    conn = http.client.HTTPConnection("localhost", timeout=timeout)
    conn.auto_open = False
    try:
        conn.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        conn.sock.settimeout(timeout)
        conn.sock.connect(path)
        if payload is None:
            conn.request("GET", "/health")
        else:
            conn.request("POST", "/completion", json.dumps(payload).encode(), {"Content-Type": "application/json"})
        with conn.getresponse() as response:
            yield response
    finally:
        conn.close()


@contextmanager
def runtime(cfg):
    """One model for this conversation and its answer workers. No downloads."""
    if (cfg.get("_local_ai") or cfg.get("mode") == "cloud"
            or not (cfg.get("brain") == "builtin" or cfg.get("router"))):
        yield
        return
    model = installed_model(cfg)
    if model is None or not _server_ready(_BIN):
        yield
        return
    # A fixed parent directory prevents a comma in TMPDIR becoming a second
    # listen address. The random subdirectory is accessible only to this user.
    with tempfile.TemporaryDirectory(prefix="omvoid-chat-", dir="/tmp") as temp:
        path = temp + "/model.sock"
        args = ["setpriv", "--pdeathsig", "KILL", str(_BIN / "llama-server"), "--offline",
                "--host", path, "--no-webui", "--no-slots", "--no-mmproj", "--no-warmup",
                "--parallel", "1", "--threads-http", "2", "--cache-ram", "0", "--ctx-size", "4096",
                "--threads", str(min(4, len(os.sched_getaffinity(0)))), "--model", str(weights(model == "4b")[0])]
        try:
            proc = subprocess.Popen(args, cwd=_BIN, env=_ENV, start_new_session=True,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            yield
            return
        try:
            until = time.monotonic() + min(cfg.get("timeout", 60), 12)
            while proc.poll() is None and time.monotonic() < until:
                try:
                    with _request(path, 0.5) as response:
                        if response.status == 200:
                            cfg["_local_ai"] = (model, path)
                            break
                except (OSError, http.client.HTTPException):
                    pass
                time.sleep(0.05)
            if "_local_ai" not in cfg and proc.poll() is None:
                proc.kill()
                proc.wait()
            yield
        finally:
            cfg.pop("_local_ai", None)
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def _completion(path, prompt, timeout, emit, grammar):
    payload = dict(prompt=prompt, stream=bool(emit), cache_prompt=True, seed=42,
                   temperature=0 if grammar else 0.2, n_predict=12 if grammar else 128)
    if grammar:
        payload["grammar"] = grammar
    deadline = time.monotonic() + timeout
    with _request(path, timeout, payload) as response:
        if response.status != 200:
            raise RuntimeError("Local model rejected the request")
        if not emit:
            return json.loads(response.read(128 * 1024))["content"]
        parts = []
        while line := response.readline(65536):
            if time.monotonic() > deadline:
                raise TimeoutError
            if line.startswith(b"data:"):
                event = json.loads(line[5:])
                if piece := event.get("content"):
                    parts.append(piece)
                    emit(piece)
                if event.get("stop"):
                    return "".join(parts)
        raise RuntimeError("Interrupted local reply")


def _prompt(messages):
    # Stay below the 4096-token context even with byte fallback. Keep the latest turns.
    if not messages or messages[-1].get("role") != "user":
        raise RuntimeError("Expected a user question")

    def format_turn(msg):
        if msg.get("role") not in ("system", "assistant", "user") or not isinstance(msg.get("content"), str):
            raise RuntimeError("Invalid chat role")
        content = msg["content"].replace("<|", "< |").replace("\0", "")
        return f"<|im_start|>{msg['role']}\n{content}<|im_end|>\n"

    system = ""
    if messages[0].get("role") == "system":
        system = format_turn(messages[0])
        messages = messages[1:]
    turns = []
    budget = 3600 - len(system.encode())
    for msg in reversed(messages):
        if msg.get("role") == "system":
            raise RuntimeError("Unexpected system message")
        turn = format_turn(msg)
        budget -= len(turn.encode())
        if budget < 0:
            if not turns:
                raise RuntimeError("Question is too long for the local model")
            break
        turns.append(turn)
    # Qwen3's non-thinking template prefills an empty reasoning block.
    return system + "".join(reversed(turns)) + "<|im_start|>assistant\n<think>\n\n</think>\n\n"


def ask(messages: list[dict], timeout: int, *, large=False, emit=None, runtime=None, grammar=None) -> str:
    """Use the existing conversation when available, otherwise one bounded offline run."""
    from brains import _run

    if not available(large):
        raise RuntimeError("Install the local Qwen model first")
    if not 0 < timeout <= 300:
        raise RuntimeError("Invalid local AI timeout")
    args = [str(_BIN / "llama-completion"), "--offline", "--model", str(weights(large)[0]),
            "--file", "/dev/stdin", "--no-conversation", "--no-escape", "--no-display-prompt",
            "--no-warmup", "--simple-io", "--no-perf", "--color", "off",
            "--ctx-size", "4096", "--n-predict", "128", "--threads", str(min(4, len(os.sched_getaffinity(0)))),
            "--temp", "0.2", "--seed", "42"]
    prompt = _prompt(messages)
    if grammar:
        args += ["--grammar", grammar, "--temp", "0", "--n-predict", "12"]
    try:
        if runtime and runtime[0] == ("4b" if large else ""):
            answer = _completion(runtime[1], prompt, timeout, emit, grammar)
        else:
            answer = _run(args, prompt, _BIN, _ENV, timeout, emit=emit)
    except (subprocess.TimeoutExpired, TimeoutError):
        raise RuntimeError("Local AI took too long to respond") from None
    except (OSError, RuntimeError, ValueError, KeyError, http.client.HTTPException):
        raise RuntimeError("Could not run the local Qwen model") from None
    answer = answer.strip().removesuffix("[end of text]").strip()
    if not answer:
        raise RuntimeError("Local AI returned no text")
    return answer
