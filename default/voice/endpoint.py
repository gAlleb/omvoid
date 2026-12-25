"""Overlap local speech recognition with the pause at the end of a turn."""

import actions

MIN_SPEECH_MS = 180

_DANGLING = {
    "en": "a an the of for to about between and or when if because with from in on my your which",
    "ru": "и или о об для про в на из между если когда что потому как чтобы с по к у из-за через",
    "de": "und oder von zwischen wenn weil für über mit der die das",
    "es": "y o de del con entre cuando si porque sobre para el la",
}


def unfinished_question(text, language, incomplete_turn):
    if text.endswith(("?", "!")) or not actions.is_question(text, language):
        return False
    last = actions.request(text, language).split()[-1:]
    return incomplete_turn or bool(last and last[0] in _DANGLING[language].split())


def incomplete(text, language, detector=None, audio=None):
    rules = actions.vocabulary(language)
    key = actions.request(text, language)
    if not key or actions.is_stop(text, language):
        return False
    # A model trained on conversation can mistake a complete, terse command
    # for a fragment. No hardware or application lookups during speculation.
    if actions.parse(text, language, fixed_only=True):
        return False
    # Likewise "Open." and "Go to workspace." can sound complete to the
    # conversational model. A prefix of a known command still needs its target.
    if any(key in rules[field] for field in ("requests", "navigate", "dictate", "questions")):
        return True
    if not text.endswith(("?", "!")) and key.rsplit(" ", 1)[-1] in _DANGLING[language].split():
        return True
    for prefix in rules["navigate"]:
        if key.startswith(prefix + " "):
            key = key[len(prefix) + 1:]
            break
    if any(phrase.startswith(key + " ") for phrase in actions._rules(language)[0]):
        return True
    if detector is not None:
        try:
            return detector(audio) is False
        except Exception:
            # Optional end-of-turn inference cannot prevent a transcript.
            pass
    return False


class Turn:
    """The short VAD may speculate. Only the normal VAD can release audio."""

    def __init__(self, speech):
        self.speech = speech
        self.early = speech.preview_vad
        self.early.reset()
        self.start = self.span = self.job = self.deadline = None

    def cancel(self):
        # Native inference already running may finish. Its result is detached,
        # and the single worker serializes access to the offline recognizer.
        if self.job is not None:
            self.job.cancel()
        self.span = self.job = self.deadline = None

    def recognize(self, audio):
        text = self.speech.transcribe(audio)
        if self.speech.cfg.get("remote_stt"):
            return text, False
        return text, incomplete(text, self.speech.cfg["language"], self.speech.turn_complete, audio)

    def prepare(self, vad, crop):
        segment = vad.front
        first, last = segment.start, segment.start + len(segment.samples)
        vad.pop()
        self.start = first if self.start is None else min(first, self.start)
        span = (self.start, last)
        if span != self.span:
            self.cancel()
            self.span = span
            self.job = self.speech.worker.submit(self.recognize, crop(*span))

    def accept(self, frame, captured, crop):
        vad = self.speech.vad
        # Never send speculative fragments to a speech server or let the
        # ordinary preview detector bypass the stricter speaker gate.
        if self.speech.cfg.get("remote_stt") or vad is getattr(self.speech, "speaker_vad", None):
            if vad.empty():
                return None
            first = vad.front.start
            return self.speech.worker.submit(self.recognize, crop(first, first + len(vad.front.samples)))
        self.early.accept_waveform(frame)
        if self.early.is_speech_detected() and self.job is not None:
            self.cancel()
        if not self.early.empty():
            self.prepare(self.early, crop)
        if not vad.empty():
            self.prepare(vad, crop)
            # Allow one extra 450 ms hesitation, plus the detector's onset
            # delay so a word started just before the limit can still register.
            self.deadline = captured + (450 + MIN_SPEECH_MS) * 16
        if self.deadline is None:
            return None
        if vad.is_speech_detected():
            self.cancel()
            return None
        if captured < self.deadline and (not self.job.done() or self.job.result()[1]):
            return None
        job, self.job = self.job, None
        return job
