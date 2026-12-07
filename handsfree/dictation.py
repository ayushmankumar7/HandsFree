"""Long-form dictation: transcribe in chunks so paragraphs stay fast.

Re-transcribing the whole recording for every live update gets slower the
longer you talk. Instead, once there's more than CHUNK seconds of
untranscribed audio, the oldest part is cut at the quietest moment (a pause
between words), transcribed once with full accuracy and locked in. The live
preview and the final pass then only process the short remainder, using the
locked-in text as context so punctuation and casing carry on naturally.
"""
import re
import threading

import numpy as np

from .audio import SAMPLE_RATE

CHUNK = 22.0           # seconds of pending audio before locking a chunk in
MIN_CUT = 8.0          # never lock in less than this
PAUSE_WINDOW = 0.4     # length of the quiet stretch to cut in


def find_pause(audio, start, end):
    """Sample index in audio[start:end] at the middle of its quietest stretch."""
    frame = int(0.02 * SAMPLE_RATE)
    seg = audio[start:end]
    n = len(seg) // frame
    if n < 2:
        return end
    rms = np.sqrt(np.mean(seg[:n * frame].reshape(n, frame) ** 2, axis=1))
    win = max(1, int(PAUSE_WINDOW / 0.02))
    smooth = np.convolve(rms, np.ones(win) / win, mode="valid")
    i = int(np.argmin(smooth))
    return start + (i + win // 2) * frame


def join(a, b):
    a, b = (a or "").strip(), (b or "").strip()
    return f"{a} {b}".strip()


_PARA = re.compile(r"[\s,]*\bnew paragraph\b[\s,.;:!?]*", re.IGNORECASE)
_LINE = re.compile(r"[\s,]*\bnew line\b[\s,.;:!?]*", re.IGNORECASE)


def apply_commands(text):
    """Spoken 'new paragraph' / 'new line' become real line breaks."""
    text = _PARA.sub("\n\n", text)
    text = _LINE.sub("\n", text)
    text = re.sub(r"[ \t]*\n[ \t]*", "\n", text)
    text = re.sub(r"\n([a-z])", lambda m: "\n" + m.group(1).upper(), text)
    return text.strip()


class Dictation:
    """One dictation session's transcript, built up chunk by chunk."""

    def __init__(self, engine):
        self.engine = engine
        self.committed_text = ""
        self.committed = 0     # samples already transcribed and locked in
        self.chunks = 0
        self._lock = threading.Lock()

    def _context(self):
        return self.committed_text[-200:]

    def _commit_ready(self, audio, keep):
        """Lock in chunks while more than `keep` seconds are pending."""
        while len(audio) - self.committed > keep * SAMPLE_RATE:
            start = self.committed
            cut = find_pause(audio, start + int(MIN_CUT * SAMPLE_RATE), start + int(CHUNK * SAMPLE_RATE))
            text = self.engine.transcribe(audio[start:cut], final=True, prompt=self._context())
            self.committed_text = join(self.committed_text, text)
            self.committed = cut
            self.chunks += 1

    def preview(self, audio):
        with self._lock:
            self._commit_ready(audio, CHUNK)
            rest = audio[self.committed:]
            tail = self.engine.transcribe(rest, final=False, prompt=self._context()) if len(rest) > 0.5 * SAMPLE_RATE else ""
            return join(self.committed_text, tail)

    def final(self, audio):
        with self._lock:
            self._commit_ready(audio, CHUNK)
            tail = self.engine.transcribe(audio[self.committed:], final=True, prompt=self._context())
            return join(self.committed_text, tail)
