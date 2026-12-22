"""Explicit speech backends. No discovery, proxy, redirect or automatic fallback."""
from array import array
from http.client import HTTPException, HTTPSConnection
from io import BytesIO
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import urlencode, urlsplit
import wave


_NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}")
_VOICE = re.compile(r"[\w][\w .+-]{0,95}")
_MAX_AUDIO = 12 * 1024 * 1024


def validate(cfg):
    raw = cfg.get("speech_server", "")
    adapter, voice = cfg.get("tts_adapter"), cfg.get("server_voice")
    if raw:
        url = urlsplit(raw)
        if (url.scheme != "https" or not url.hostname or url.username is not None or url.port == 0
                or not raw.isascii() or re.search(r"[\s?#\\]", raw)):
            raise ValueError("Expected a trusted HTTPS speech URL without credentials, query or fragment")
    if (voice or cfg.get("remote_stt")) and not raw:
        raise ValueError("Configure the speech server first")
    if (voice and not _VOICE.fullmatch(voice)) or (adapter and not _NAME.fullmatch(adapter)):
        raise ValueError("Invalid speech voice or adapter")
    if (voice and adapter) or (cfg.get("remote_stt") and (voice or adapter)):
        raise ValueError("Remote recognition requires local playback. Select only one speech backend.")


def _request(cfg, path, body=None, *, audio=False):
    validate(cfg)
    url = urlsplit(cfg.get("speech_server", ""))
    key = os.environ.get("OMVOID_VOICE_SERVER_KEY", "")
    if not url.hostname or not re.fullmatch(r"[!-~]{1,8192}", key):
        raise RuntimeError("Configure the speech server and OMVOID_VOICE_SERVER_KEY")
    headers = {"Authorization": "Bearer " + key}
    if body is not None:
        headers["Content-Type"] = "application/json" if audio else "application/octet-stream"
    # HTTPSConnection verifies the certificate and host and never follows redirects.
    conn = HTTPSConnection(url.hostname, url.port, timeout=min(15, cfg.get("timeout", 15)))
    try:
        root = url.path.rstrip("/").removesuffix("/v1")
        conn.request("GET" if body is None else "POST", root + path, body=body, headers=headers)
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Speech server returned HTTP {response.status}")
        limit = _MAX_AUDIO if audio else 65536
        data = response.read(limit + 1)
        if len(data) > limit:
            raise RuntimeError("Speech server response is too large")
        if audio:
            return _pcm(int(response.getheader("X-Sample-Rate", "24000")), data)
        result = json.loads(data)
        if not isinstance(result, dict):
            raise ValueError
        return result
    except (OSError, HTTPException, ValueError, RecursionError):
        # Neither the bearer token nor an untrusted response belongs in the HUD.
        raise RuntimeError("Speech server unavailable or invalid response") from None
    finally:
        conn.close()


def voices(cfg):
    items = _request(cfg, "/props").get("voices", [])
    if not isinstance(items, list):
        raise RuntimeError("Invalid speech server voice list")
    return tuple(v for v in items if isinstance(v, str) and _VOICE.fullmatch(v))


def transcribe(cfg, samples):
    if not cfg.get("remote_stt") or not samples:
        raise ValueError("Remote recognition requires an explicit selection and audio")
    pcm = array("h", (round(max(-32768, min(32767, x * 32768))) for x in samples)).tobytes()
    query = urlencode({"sample_rate": 16000, "language": cfg["language"]})
    result = _request(cfg, "/v1/audio/transcriptions?" + query, pcm)
    text = result.get("text")
    if not isinstance(text, str) or len(text) > 4096 or not text.isprintable():
        raise RuntimeError("Invalid transcript from speech server")
    language = result.get("language")
    match = re.fullmatch(r"(en|ru|de|es)(?:[-_][a-z]{2})?", language if isinstance(language, str) else "",
                         re.I | re.ASCII)
    return text.strip(), match[1].lower() if match else None


def _pcm(rate, data):
    if not (8000 <= rate <= 96000 and 0 < len(data) <= _MAX_AUDIO and len(data) % 2 == 0):
        raise RuntimeError("Expected mono 16-bit PCM audio")
    return rate, data


def _folder():
    base = Path(os.environ.get("XDG_CONFIG_HOME", ""))
    return (base if base.is_absolute() else Path.home() / ".config") / "omvoid/voice/voices"


def adapters(language):
    folder = _folder()
    if not folder.is_dir():
        return ()
    names = []
    for path in sorted(folder.iterdir()):
        if (not _NAME.fullmatch(path.name) or path.is_symlink() or not path.is_file()
                or not os.access(path, os.X_OK)):
            continue
        stat = path.stat()
        if stat.st_mode & 0o022 or stat.st_uid not in (os.getuid(), 0):
            continue
        languages = path.with_suffix(".languages")
        try:
            codes = languages.read_text(encoding="utf-8").split() if languages.is_file() else ["en"]
        except (OSError, UnicodeError):
            continue
        if language in codes:
            names.append(path.name)
    return tuple(names)


def synthesize(cfg, text):
    validate(cfg)
    language, speed = cfg["reply_language"], cfg["speed"]
    if cfg.get("server_voice"):
        body = dict(input=text, voice=cfg["server_voice"], speed=speed, language=language, response_format="pcm")
        return _request(cfg, "/v1/audio/speech", json.dumps(body).encode(), audio=True)
    name = cfg.get("tts_adapter")
    if not name or name not in adapters(language):
        raise RuntimeError("No trusted voice adapter for this language")
    # Do not pass API credentials to user-provided voice executables.
    env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "XDG_CONFIG_HOME", "XDG_DATA_HOME") if k in os.environ}
    env.update(OMVOID_VOICE_NAME=name, OMVOID_VOICE_LANGUAGE=language, OMVOID_VOICE_SPEED=str(speed))
    with os.fdopen(os.memfd_create("voice-tts"), "w+b") as out:
        try:
            subprocess.run([_folder() / name], input=text.encode(), stdout=out, stderr=subprocess.DEVNULL,
                           check=True, timeout=15, env=env)
        except (OSError, subprocess.SubprocessError):
            raise RuntimeError("Voice adapter failed") from None
        out.seek(0)
        raw = out.read(_MAX_AUDIO + 1)
    if len(raw) > _MAX_AUDIO:
        raise RuntimeError("Voice adapter audio is too long")
    if raw.startswith(b"RIFF"):
        try:
            with wave.open(BytesIO(raw)) as wav:
                if wav.getnchannels() != 1 or wav.getsampwidth() != 2 or wav.getnframes() > _MAX_AUDIO // 2:
                    raise ValueError
                data = wav.readframes(wav.getnframes())
                if len(data) != wav.getnframes() * 2:
                    raise ValueError
                return _pcm(wav.getframerate(), data)
        except (EOFError, wave.Error, ValueError):
            raise RuntimeError("Voice adapter produced invalid WAV audio") from None
    return _pcm(24000, raw)
