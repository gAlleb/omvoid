"""Replay local 16 kHz mono PCM16 WAVs without opening the microphone or running actions."""
import argparse
from pathlib import Path
from statistics import median
import sys
from time import perf_counter
from unittest.mock import patch
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import interrupt
import models
import session
import settings
from speech import Speech, read_wav, spoken_stop


def outcome(text, cfg, playback=""):
    if not text:
        return "empty"
    if spoken_stop(text, cfg):
        return "stop"
    if playback and interrupt.is_echo(text, playback):
        return "echo"
    decision = session.route(text, cfg)
    if decision["route"] in ("command", "plan"):
        return ",".join(".".join(str(step[k]) for k in ("action", "value", "app") if k in step)
                        for step in decision.get("steps", [decision]))
    return ".".join(decision[k] for k in ("route", "topic", "scope") if k in decision)


def replay(manifest, profile):
    cases = {}
    for n, line in enumerate(manifest.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) not in (3, 4) or fields[0] not in settings.LANGUAGES or not all(fields[:3]):
            raise ValueError(f"{manifest}:{n}: expected language, WAV, outcome and optional playback separated by tabs")
        language, wav, expected, *playback = fields
        cases.setdefault(language, []).append((manifest.parent / wav, expected, *playback))
    if not cases:
        raise ValueError("No recordings listed")

    # Keep window and app matching deterministic even when run inside a live Mango session.
    failed = False
    with patch("windows.clients", return_value=[dict(id=10, appid="brave-origin-nightly")]), \
            patch("desktop.applications", return_value={"brave-origin-nightly.desktop": "Brave Origin (nightly)"}), \
            patch("routines._entries", return_value={}), \
            patch("subprocess.Popen", side_effect=AssertionError("Unexpected process")), \
            patch("socket.socket", side_effect=AssertionError("Unexpected network access")):
        for language, rows in cases.items():
            cfg = settings.resolve(dict(language=language, profile=profile, speak=False, mode="hybrid", brain="codex"))
            speech = Speech(cfg)
            speech.load()
            times = []
            hits = 0
            for wav, expected, *playback in rows:
                audio = read_wav(wav)
                start = perf_counter()
                text = speech.transcribe(audio)
                actual = outcome(text, cfg, *playback)
                times.append((perf_counter() - start) * 1000)
                hits += actual == expected
                diff = "" if actual == expected else f" (expected {expected})"
                print(f"{wav.name}\t{times[-1]:.0f} ms\t{actual}{diff}\t{text}", flush=True)
            print(f"{language} {models.profile(cfg)}\t{hits}/{len(rows)}\tmedian {median(times):.0f} ms")
            failed |= hits != len(rows)
    return failed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="TSV: language, WAV, expected outcome, optional text being spoken")
    parser.add_argument("--profile", choices=settings.CHOICES["profile"], default="auto")
    args = parser.parse_args()
    try:
        sys.exit(replay(args.manifest, args.profile))
    except (OSError, ValueError, RuntimeError, EOFError, wave.Error) as error:
        parser.error(str(error))
