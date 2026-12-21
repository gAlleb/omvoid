"""Small, pinned CPU runtime. No pip, system packages or account needed at setup."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

CATALOG = json.loads(Path(__file__).with_name("catalog.json").read_text())
# An isolated preview can use its own assets without changing XDG paths for launched apps.
PREVIEW = os.environ.get("OMVOID_VOICE_HOME")
DATA = Path(PREVIEW) / "models" if PREVIEW else (
    Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "omvoid-voice")
ARCH = platform.machine()
ABI = f"{ARCH}-cp{sys.version_info.major}{sys.version_info.minor}"
TURN_ASSETS = ("smart-turn", f"numpy-{ABI}", f"ort-{ABI}")
VOICES = {lang: [key for key in CATALOG if key.startswith(lang + "-")] for lang in ("en", "ru", "de", "es")}
BY_LANGUAGE = {"en": "canary", "de": "canary", "es": "canary", "ru": "gigaam"}
RECOGNIZERS = {"canary": "Canary 180M", "gigaam": "GigaAM v3", "parakeet": "Parakeet v3",
               "tiny": "Whisper Tiny"}


def hardware():
    ram = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 2**30
    cpus = len(os.sched_getaffinity(0))
    return {"arch": ARCH, "ram_gib": round(ram, 1), "cpus": cpus}


def profile(cfg):
    return BY_LANGUAGE[cfg["language"]] if cfg["profile"] == "auto" else cfg["profile"]


def voice(cfg):
    name = cfg["voice"]
    return VOICES[cfg["reply_language"]][0] if name == "auto" else name


def assets(cfg):
    keys = [f"{ARCH}-py3", ABI, "silero", profile(cfg)]
    if cfg.get("smart_turn"):
        keys.extend(TURN_ASSETS)
    if cfg["speak"]:
        keys.append(voice(cfg))
    if ABI not in CATALOG or platform.libc_ver()[0] != "glibc":
        raise RuntimeError("Voice requires glibc, x86_64 or aarch64, CPython 3.11–3.14.")
    return keys


def path(key):
    return DATA / (key + "-" + CATALOG[key]["sha256"][:12])


def installed(key):
    return key in CATALOG and (path(key) / ".complete").is_file()


def turn_installed():
    return all(map(installed, TURN_ASSETS))


def missing(cfg):
    return [key for key in assets(cfg) if not installed(key)]


def megabytes(keys):
    return sum(CATALOG[key]["bytes"] for key in keys) / 1_000_000


def download(key, target):
    item = CATALOG[key]
    subprocess.run(["curl", "-q", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
                    "--retry", "2", "--connect-timeout", "15", "--speed-limit", "512",
                    "--speed-time", "90", "--max-filesize", str(item["bytes"]),
                    "-o", target, item["url"]], check=True)


def unpack(key, archive, dest):
    item = CATALOG[key]
    with archive.open("rb") as src:
        if (archive.stat().st_size != item["bytes"] or
                hashlib.file_digest(src, "sha256").hexdigest() != item["sha256"]):
            raise RuntimeError(f"SHA256 mismatch: {key}")
    if item["url"].endswith(".whl"):
        with zipfile.ZipFile(archive) as wheel:
            wheel.extractall(dest)
    elif key == "silero":
        archive.rename(dest / "silero_vad.onnx")
    elif key == "smart-turn":
        archive.rename(dest / "smart-turn.onnx")
    else:
        with tarfile.open(archive, "r|bz2") as tar:
            for member in tar:
                if not member.isfile():
                    continue
                rel = Path(*Path(member.name).parts[1:])
                if not rel.parts or rel.is_absolute() or ".." in rel.parts:
                    raise RuntimeError("Unexpected archive path")
                # The small Whisper download includes both float and int8 weights.
                if key == "tiny" and member.name.endswith(".onnx") and ".int8." not in member.name:
                    continue
                output = dest / rel
                output.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(member) as src, output.open("wb") as out:
                    shutil.copyfileobj(src, out)


def install(cfg, progress=print):
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (DATA / "setup.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        pending = missing(cfg)
        if shutil.disk_usage(DATA).free < sum(CATALOG[k]["bytes"] for k in pending) * 3:
            raise RuntimeError("Not enough disk space for speech models")
        for i, key in enumerate(pending, 1):
            progress(f"{i}/{len(pending)}  ·  {key}  ·  {megabytes([key]):.1f} MB")
            with tempfile.TemporaryDirectory(dir=DATA) as tmp:
                archive = Path(tmp) / "download"
                dest = Path(tmp) / "files"
                dest.mkdir()
                download(key, archive)
                unpack(key, archive, dest)
                (dest / ".complete").touch()
                dest.rename(path(key))


def runtime(cfg):
    if missing(cfg):
        raise RuntimeError("Run omvoid-voice setup first")
    # Both wheels share a package directory. Supply their two subtrees together.
    core = path(f"{ARCH}-py3") / "sherpa_onnx/lib"
    sys.path.insert(0, str(path(ABI)))
    import ctypes
    ctypes.CDLL(str(core / "libonnxruntime.so"), mode=ctypes.RTLD_GLOBAL)
    import sherpa_onnx
    return sherpa_onnx
