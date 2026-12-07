"""Microphone capture at 16 kHz mono, with a voice/silence detector."""
import threading
import time

import numpy as np
import sounddevice as sd

SAMPLE_RATE = 16000


class Recorder:
    def __init__(self, cfg):
        self.cfg = cfg
        self._lock = threading.Lock()
        self._chunks = []
        self._stream = None
        self.level = 0.0          # smoothed loudness 0..1 for the UI
        self.started_at = 0.0
        self.last_voice_at = None  # monotonic time voice was last heard
        self._noise = None

    def start(self):
        with self._lock:
            self._chunks = []
        self.level = 0.0
        self.last_voice_at = None
        self._noise = None
        self.started_at = time.monotonic()
        self._stream = sd.InputStream(
            samplerate=SAMPLE_RATE, channels=1, dtype="float32", blocksize=800,
            device=self.cfg.get("microphone"), callback=self._callback,
        )
        self._stream.start()

    def _callback(self, indata, frames, t, status):
        block = indata[:, 0].copy()
        with self._lock:
            self._chunks.append(block)
        rms = float(np.sqrt(np.mean(block * block)) + 1e-9)
        # Track the room's noise floor so a noisy fan doesn't count as speech.
        if self._noise is None:
            self._noise = rms
        elif rms < self._noise * 2:
            self._noise = 0.97 * self._noise + 0.03 * rms
        threshold = max(self.cfg.get("silence_threshold", 0.012), self._noise * 3)
        if rms > threshold:
            self.last_voice_at = time.monotonic()
        self.level = 0.6 * self.level + 0.4 * min(1.0, rms * 12)

    def audio(self):
        with self._lock:
            if not self._chunks:
                return np.zeros(0, dtype=np.float32)
            return np.concatenate(self._chunks)

    def stop(self):
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            finally:
                self._stream = None
        return self.audio()

    @property
    def heard_voice(self):
        return self.last_voice_at is not None

    def seconds_since_voice(self):
        ref = self.last_voice_at or self.started_at
        return time.monotonic() - ref

    def duration(self):
        return time.monotonic() - self.started_at
