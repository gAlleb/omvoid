"""Optional offline Qwen chat. Only setup() may download files."""

import fcntl
import hashlib
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tarfile
import tempfile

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
# Store only the one-shot completion runner and its dependencies, never the server.
_FILES = {
    "llama-completion": "llama-completion",
    "libllama-completion-impl.so": "libllama-completion-impl.so",
    "libllama-common.so.1.2.0": "libllama-common.so.1",
    "libllama.so.1.2.0": "libllama.so.1",
    "libggml.so.1.3.0": "libggml.so.1",
    "libggml-base.so.1.3.0": "libggml-base.so.1",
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


def download_mb(large=False) -> float:
    size = 0 if _has_model(large) else weights(large)[1][1]
    if not _ready(_BIN) and models.ARCH in _BUILDS:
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
            name = _FILES.get(source.name)
            if source.match("libggml-cpu-*.so"):
                name = source.name
            if name:
                with tar.extractfile(member) as src, (folder / name).open("xb") as out:
                    shutil.copyfileobj(src, out)
    if (folder / "llama-completion").is_file():
        (folder / "llama-completion").chmod(0o700)
    if not _ready(folder):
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
            need = download_mb(large) * 1_000_000 + (0 if _ready(_BIN) else 60_000_000)
            if shutil.disk_usage(DATA).free < need:
                raise RuntimeError("Not enough space for local AI")
            if not _ready(_BIN):
                progress(f"llama.cpp CPU  ·  {size / 1e6:.1f} MB")
                _download((url, size, digest), stage / "runtime.tar.gz")
                _unpack(stage / "runtime.tar.gz", stage / "bin")
                subprocess.run([stage / "bin/llama-completion", "--version"], check=True,
                               env=_ENV, cwd=stage, stdin=subprocess.DEVNULL, timeout=10,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if _BIN.exists():
                    _BIN.rename(stage / "incomplete")
                (stage / "bin").rename(_BIN)
            if not _has_model(large):
                path, asset = weights(large)
                progress(f"{path.name.split('-Q4')[0]} Q4_K_M  ·  {asset[1] / 1e6:.1f} MB")
                _download(asset, stage / "model.gguf")
                (stage / "model.gguf").replace(path)
    except BlockingIOError:
        raise RuntimeError("Local AI setup is already running") from None
    except (OSError, subprocess.SubprocessError, tarfile.TarError):
        raise RuntimeError("Could not install local AI. Check network, disk space and CPU runtime") from None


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


def ask(messages: list[dict], timeout: int, *, large=False, emit=None) -> str:
    """Run one bounded completion. Never start a server or persist a prompt."""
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
    try:
        answer = _run(args, prompt, _BIN, _ENV, timeout, emit=emit)
    except subprocess.TimeoutExpired:
        raise RuntimeError("Local AI took too long to respond") from None
    except (OSError, RuntimeError, UnicodeError):
        raise RuntimeError("Could not run the local Qwen model") from None
    answer = answer.strip().removesuffix("[end of text]").strip()
    if not answer:
        raise RuntimeError("Local AI returned no text")
    return answer
