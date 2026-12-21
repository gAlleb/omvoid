"""Offline speech, with PipeWire open only for the current turn."""
from array import array
import math
from collections import deque
import os
import select
import subprocess
import textwrap
import time
import unicodedata
import wave

import models


def samples(pcm):
    return [v / 32768 for v in array("h", pcm)]


def transcript(text, language):
    # Reject the whole utterance. Removing a foreign word could remove a
    # negation and turn a rejected request into a valid desktop command.
    if language in ("en", "de", "es") and any(
            "CYRILLIC" in unicodedata.name(c, "") for c in text if not c.isascii()):
        return ""
    return text.strip()


def read_wav(filename):
    with wave.open(str(filename), "rb") as f:
        if (f.getnchannels(), f.getsampwidth(), f.getframerate()) != (1, 2, 16000):
            raise ValueError("Expected a mono 16 kHz signed 16-bit PCM WAV file")
        if f.getnframes() > 16000 * 30:
            raise ValueError("Use a recording up to 30 seconds long")
        return samples(f.readframes(f.getnframes()))


def write_wav(filename, rate, pcm):
    with wave.open(str(filename), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(pcm)


class Speech:
    def __init__(self, cfg):
        self.cfg = cfg
        self.lib = models.runtime(cfg)
        self.threads = min(4, max(1, models.hardware()["cpus"] // 2))
        self.speaker = None
        self.recognizer = None

    def load(self):
        kind = models.profile(self.cfg)
        directory = models.path(kind)
        recognizer = self.lib.OfflineRecognizer
        if kind == "canary":
            # Use the same language on both sides: transcribe, never translate.
            lang = self.cfg["language"]
            self.recognizer = recognizer.from_nemo_canary(
                encoder=str(directory / "encoder.int8.onnx"),
                decoder=str(directory / "decoder.int8.onnx"),
                tokens=str(directory / "tokens.txt"), src_lang=lang, tgt_lang=lang,
                num_threads=self.threads)
        elif kind in ("parakeet", "gigaam"):
            suffix = "int8.onnx" if kind == "parakeet" else "onnx"
            self.recognizer = recognizer.from_transducer(
                encoder=str(directory / "encoder.int8.onnx"),
                decoder=str(directory / f"decoder.{suffix}"),
                joiner=str(directory / f"joiner.{suffix}"),
                tokens=str(directory / "tokens.txt"), model_type="nemo_transducer",
                feature_dim=64 if kind == "gigaam" else 80,
                num_threads=self.threads)
        elif kind == "tiny":
            self.recognizer = recognizer.from_whisper(
                encoder=str(directory / "tiny-encoder.int8.onnx"),
                decoder=str(directory / "tiny-decoder.int8.onnx"),
                tokens=str(directory / "tiny-tokens.txt"), language=self.cfg["language"],
                num_threads=self.threads)
        else:
            raise ValueError(f"Unknown speech recognizer: {kind}")
        cfg = self.lib.VadModelConfig()
        cfg.sample_rate = 16000
        cfg.silero_vad.model = str(models.path("silero") / "silero_vad.onnx")
        cfg.silero_vad.min_silence_duration = self.cfg["silence_ms"] / 1000
        cfg.silero_vad.min_speech_duration = 0.18
        cfg.silero_vad.max_speech_duration = 24
        self.vad = self.lib.VoiceActivityDetector(cfg, buffer_size_in_seconds=30)

    def transcribe(self, audio):
        if self.recognizer is None:
            self.load()
        stream = self.recognizer.create_stream()
        stream.accept_waveform(16000, audio)
        self.recognizer.decode_stream(stream)
        return transcript(stream.result.text, self.cfg["language"])

    def synthesize(self, text):
        if self.speaker is None:
            directory = models.path(models.voice(self.cfg))
            vits = self.lib.OfflineTtsVitsModelConfig(
                model=str(next(directory.glob("*.onnx"))), tokens=str(directory / "tokens.txt"),
                data_dir=str(directory / "espeak-ng-data"))
            config = self.lib.OfflineTtsConfig(model=self.lib.OfflineTtsModelConfig(
                vits=vits, num_threads=self.threads))
            self.speaker = self.lib.OfflineTts(config)
        audio = self.speaker.generate(text, speed=self.cfg["speed"])
        if not audio.sample_rate or not len(audio.samples):
            raise RuntimeError("The selected voice could not synthesize this text")
        pcm = array("h", (int(max(-1, min(x, 1)) * 32767) for x in audio.samples))
        return audio.sample_rate, pcm.tobytes()

    def say(self, text):
        # Bound the first synthesis pass even when an agent returns a long paragraph.
        for part in textwrap.wrap(text, width=200):
            if not any(c.isalnum() for c in part):
                continue
            rate, pcm = self.synthesize(part)
            subprocess.run(["pw-play", "--raw", "--rate", str(rate), "--channels", "1",
                            "--format", "s16", "-"], input=pcm, check=True, timeout=90)

    def listen(self, level, ready=None, *, on_ready=None):
        self.vad.reset()
        # Never feed a spoken answer back into the recognizer. The recording process
        # is gone before running an action, sending text to a provider or playing audio.
        cmd = ["pw-record", "--raw", "--rate", "16000", "--channels", "1", "--format", "s16"]
        if self.cfg["microphone"]:
            cmd += ["--target", self.cfg["microphone"]]
        process = subprocess.Popen([*cmd, "-"], stdout=subprocess.PIPE, bufsize=0)
        try:
            return self.segment(process.stdout, level, ready, on_ready=on_ready)
        finally:
            process.terminate()
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            process.stdout.close()

    def segment(self, source, level, ready=None, *, on_ready=None):
        window = 512 * 2
        buf = bytearray()
        # Keep the onset of short commands even if VAD fires after the first word.
        recent = deque(maxlen=math.ceil(30 * 16000 * 2 / window))
        captured = 0
        start = time.monotonic()
        idle = self.cfg["idle_timeout"]
        last_meter = 0
        while time.monotonic() - start < idle or self.vad.is_speech_detected() or ready:
            if ready and ready() and not self.vad.is_speech_detected():
                return None
            if time.monotonic() - start > (self.cfg["timeout"] if ready else idle) + 26:
                return None
            if not select.select([source], [], [], 1)[0]:
                continue
            chunk = os.read(source.fileno(), window - len(buf))
            if not chunk:
                raise RuntimeError("Cannot read microphone audio from PipeWire")
            buf.extend(chunk)
            if len(buf) < window:
                continue
            recent.append(bytes(buf))
            frame = samples(buf)
            buf.clear()
            captured += len(frame)
            self.vad.accept_waveform(frame)
            # PipeWire can still be connecting after pw-record starts. Announce
            # listening only once the first full frame is safely in the buffer.
            if on_ready is not None:
                on_ready()
                on_ready = None
            now = time.monotonic()
            if now - last_meter >= 0.06:
                level(min(1.0, math.sqrt(sum(x*x for x in frame) / len(frame)) * 8))
                last_meter = now
            if not self.vad.empty():
                # Silero shortens its silence threshold on long utterances. Use
                # its actual boundaries with 400 ms of pre-roll and 100 ms after.
                detected = self.vad.front
                offset = captured - len(recent) * len(frame)
                first = detected.start - offset
                last = first + len(detected.samples)
                self.vad.pop()
                return samples(b"".join(recent)[2 * max(0, first - 6400) : 2 * (last + 1600)])
        return None
