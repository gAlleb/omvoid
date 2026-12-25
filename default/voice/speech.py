"""Offline speech, with PipeWire open only for the current turn."""
from array import array
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import math
import os
import re
import select
import subprocess
import sys
import textwrap
import time
import unicodedata
import wave

import actions
import models
import speech_io
from endpoint import MIN_SPEECH_MS, Turn


CONFIRM = {"en": "Yes, confirm", "ru": "Да, подтверждаю", "de": "Ja, bestätigen", "es": "Sí, confirmo"}


def spoken_stop(text, cfg):
    if actions.is_stop(text, cfg["language"]):
        return True
    # GigaAM can lose the initial /s/ of an isolated Russian “стоп”.
    # Only match a complete spoken command. Do not rewrite the transcript.
    return (cfg["language"] == "ru" and not cfg.get("remote_stt")
            and cfg.get("profile") in ("auto", "gigaam")
            and re.fullmatch(r"топь?(?:[\s,.!?…-]+топь?)*[.!?…]*", text.strip(), re.I) is not None)


def samples(pcm):
    return [v / 32768 for v in array("h", pcm)]


def spoken_text(text):
    """Keep code and long links on the display, including an unfinished streaming fence."""
    text = re.sub(r"```.*?(?:```|$)", " ", text, flags=re.S)
    text = re.sub(r"\[([^\]]+)\]\(https?://[^)]*\)", r"\1", text)
    text = re.sub(r"https?://\S+|(?m:^\s*(?:#{1,6}|[-*+>])\s+)|\*\*|__|`", " ", text)
    return " ".join(text.split())


def _amplify(audio, peak):
    # Ignore the noise floor, leave normal speech alone and never clip peaks.
    if not 0.001 < peak < 0.18:
        return audio
    gain = min(6, 0.18 / peak)
    return [v * gain for v in audio]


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


@contextmanager
def pipewire(binary, rate, target="", *, pinned=False):
    args = [binary, "--raw", "--rate", str(rate), "--channels", "1", "--format", "s16"]
    if binary == "pw-play":
        # Do not let media ducking lower the assistant's own voice.
        args += ["--media-role", "Speech"]
    if target:
        args += ["--target", target]
    if pinned:
        # Never fall back to an unverified source or speaker during playback.
        args += ["--latency", "32ms", "-P",
                 "{ node.dont-fallback = true node.dont-reconnect = true node.dont-move = true }"]
    io = dict(stdout=subprocess.PIPE, bufsize=0) if binary == "pw-record" else dict(stdin=subprocess.PIPE)
    with subprocess.Popen([*args, "-"], **io) as proc:
        try:
            yield proc
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    proc.kill()


class Speech:
    def __init__(self, cfg, *, synthesis=False):
        self.cfg = cfg
        speech_io.validate(cfg)
        external = cfg.get("server_voice") or cfg.get("tts_adapter")
        self.lib = None if synthesis and external else models.runtime(cfg, synthesis=synthesis)
        self.threads = min(4, max(1, models.hardware()["cpus"] // 2))
        self.speaker = None
        self.recognizer = None
        self.last_language = None
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="voice-local")

    def _load_recognizer(self):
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

    def load(self):
        if not self.cfg.get("remote_stt") and not self.cfg.get("_hold"):
            self._load_recognizer()
        cfg = self.lib.VadModelConfig()
        cfg.sample_rate = 16000
        cfg.silero_vad.model = str(models.path("silero") / "silero_vad.onnx")
        cfg.silero_vad.min_silence_duration = self.cfg["silence_ms"] / 1000
        cfg.silero_vad.min_speech_duration = MIN_SPEECH_MS / 1000
        cfg.silero_vad.max_speech_duration = 24
        self.vad = self.lib.VoiceActivityDetector(cfg, buffer_size_in_seconds=30)
        if self.cfg.get("speaker_interrupt"):
            cfg.silero_vad.threshold = 0.78
            self.speaker_vad = self.lib.VoiceActivityDetector(cfg, buffer_size_in_seconds=30)
            cfg.silero_vad.threshold = 0.5
        # Advancing by whole 32 ms frames keeps the predicted sample boundary
        # identical to the final one when the speaker does not continue.
        pause = self.cfg["silence_ms"]
        cfg.silero_vad.min_silence_duration = (200 + (pause - 200) % 32) / 1000
        self.preview_vad = self.lib.VoiceActivityDetector(cfg, buffer_size_in_seconds=30)
        from endpoint_model import load_detector
        try:
            self.turn_complete = None if self.cfg.get("remote_stt") else load_detector(self.cfg)
        except Exception as error:
            # ONNX Runtime's native loader errors inherit directly from Exception.
            print(f"Smart Turn unavailable: {error}", file=sys.stderr)
            self.turn_complete = None

    def transcribe(self, audio):
        # A single gain per utterance keeps the original speech dynamics.
        audio = _amplify(audio, max(map(abs, audio), default=0))
        if self.cfg.get("remote_stt"):
            self.last_language = None
            text, detected = speech_io.transcribe(self.cfg, audio)
            # A server-supplied language may narrow, never weaken, input validation.
            text = transcript(transcript(text, self.cfg["language"]), detected)
            if text:
                self.last_language = detected
            return text
        if self.recognizer is None:
            self._load_recognizer()
        stream = self.recognizer.create_stream()
        stream.accept_waveform(16000, audio)
        self.recognizer.decode_stream(stream)
        return transcript(stream.result.text, self.cfg["language"])

    def synthesize(self, text):
        if self.cfg.get("tts_adapter") or self.cfg.get("server_voice"):
            return speech_io.synthesize(self.cfg, text)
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

    def chunks(self, text):
        # Prepare at most one extra chunk while the previous one is playing.
        parts = (part for part in textwrap.wrap(text, width=200) if any(c.isalnum() for c in part))
        first = next(parts, None)
        if first:
            audio = self.synthesize(first)
            for part in parts:
                future = self.worker.submit(self.synthesize, part)
                yield audio
                audio = future.result()
            yield audio

    def say(self, text):
        from interrupt import remember
        for rate, pcm in self.chunks(text):
            with pipewire("pw-play", rate) as player:
                player.communicate(pcm, timeout=90)
                if player.returncode:
                    raise RuntimeError("Playback failed")
        remember(text)
        if self.cfg.get("remote_stt"):
            # Do not send a reflected tail of the local answer to an STT server.
            time.sleep(0.6)

    def listen(self, level, ready=None, *, on_ready=None, pinned_mic=None, speaker=False, abort=None, accept=None):
        if (held := self.cfg.get("_hold")) and not held():
            return None
        target = pinned_mic or self.cfg["microphone"]
        original = self.vad
        if speaker:
            self.vad = self.speaker_vad
        try:
            self.vad.reset()
            with pipewire("pw-record", 16000, target, pinned=bool(pinned_mic)) as recorder:
                if pinned_mic and not select.select([recorder.stdout], [], [], 1)[0]:
                    raise RuntimeError("No audio from the selected source")
                while True:
                    turn = self.segment(recorder.stdout, level, ready, on_ready=on_ready,
                                        preamp=not pinned_mic, abort=abort)
                    if turn is None or accept is None or accept(turn.result()[0]):
                        return turn
                    # Keep capturing after an echo without restarting playback.
                    self.vad.reset()
                    on_ready = None
        finally:
            self.vad = original

    def confirm(self, level, *, on_ready=None, cancel=None):
        """Listen once for the exact local approval phrase. Never read the proposed action aloud."""
        if self.cfg.get("remote_stt") or self.cfg.get("server_voice") or self.cfg.get("tts_adapter"):
            return False
        deadline = time.monotonic() + 10

        def abort():
            return time.monotonic() >= deadline or (cancel is not None and cancel())

        if abort():
            return False
        turn = self.listen(level, on_ready=on_ready, abort=abort)
        if turn is None or abort():
            return False
        while not turn.done():
            if abort():
                return False
            time.sleep(0.05)
        text = turn.result()[0]
        if abort():
            return False
        if spoken_stop(text, self.cfg):
            self.stop_requested = True
            return False
        expected = CONFIRM[self.cfg["language"]]
        return ("?" not in text and "¿" not in text
                and re.findall(r"\w+", text.casefold()) == re.findall(r"\w+", expected.casefold()))

    def phrases(self, level, on_ready):
        """Keep one input stream across pauses. The caller closes it before review."""
        if self.cfg.get("remote_stt"):
            raise RuntimeError("Dictation requires local speech recognition")
        with pipewire("pw-record", 16000, self.cfg["microphone"]) as recorder:
            while True:
                self.vad.reset()
                turn = self.segment(recorder.stdout, level, on_ready=on_ready)
                if turn is None:
                    return
                yield turn.result()[0]

    def segment(self, source, level, ready=None, *, on_ready=None, preamp=True, abort=None):
        """Return the final recognition job so the microphone can close before we wait."""
        turn = Turn(self)
        try:
            return self._capture(turn, source, level, ready, on_ready, preamp, abort)
        finally:
            turn.cancel()

    def _capture(self, turn, source, level, ready, on_ready, preamp, abort):
        window = 512 * 2
        buf = bytearray()
        # Keep the onset of short commands even if VAD fires after the first word.
        recent = deque(maxlen=math.ceil(30 * 16000 * 2 / window))
        captured = 0
        start = time.monotonic()
        # A terminal confirmation after typing is a separate, normal utterance.
        held = self.cfg.pop("_hold", None)
        idle = 30 if held else self.cfg["idle_timeout"] or math.inf
        # A short provider timeout must not shorten the user's listening interval.
        limit = max(idle, self.cfg["timeout"]) if ready else idle
        last_meter = 0
        peak = 0
        speaker = self.vad is getattr(self, "speaker_vad", None)
        on_speech = getattr(self, "on_speech", None)

        def crop(first, last):
            offset = captured - len(recent) * (window // 2)
            # Keep 400 ms of pre-roll and 160 ms after the end. Never accept
            # a clipped suffix as a command after a very long utterance.
            if first < offset:
                raise RuntimeError("Voice input is too long")
            return samples(b"".join(recent)[2 * max(0, first - offset - 6400) : 2 * (last - offset + 2560)])

        while time.monotonic() - start < idle or self.vad.is_speech_detected() or ready or turn.start is not None:
            if held:
                # Never insert partial text if the compositor missed key-up.
                if captured >= 30 * 16000 or time.monotonic() - start >= 30:
                    return None
                if not held():
                    if self.vad.empty() and not self.vad.is_speech_detected():
                        return None
                    return self.worker.submit(turn.recognize, crop(0, captured))
            if abort and abort():
                return None
            if ready and ready() and not self.vad.is_speech_detected() and turn.start is None:
                return None
            if time.monotonic() - start > limit + 26:
                return None
            if not select.select([source], [], [], 0.1 if abort or held else 1)[0]:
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
            # Slowly release the peak across syllables. Only the detectors see
            # this boost, and never while an answer may leak into the mic.
            if preamp:
                peak = max(peak * 0.96, max(map(abs, frame)))
            detected = _amplify(frame, peak)
            # Reject a quiet residual speaker tail without clipping the pre-roll.
            if speaker and sum(x*x for x in frame) < len(frame) * 0.015**2:
                detected = [0.0] * len(frame)
            self.vad.accept_waveform(detected)
            if on_speech and self.vad.is_speech_detected():
                on_speech()
                on_speech = None
            # PipeWire can still be connecting after pw-record starts. Announce
            # listening only once the first full frame is safely in the buffer.
            if on_ready is not None:
                on_ready()
                on_ready = None
            now = time.monotonic()
            if now - last_meter >= 0.06:
                level(min(1.0, math.sqrt(sum(x*x for x in frame) / len(frame)) * 8))
                last_meter = now
            if not held and (job := turn.accept(detected, captured, crop)) is not None:
                return job
        return None
