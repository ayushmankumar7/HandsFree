"""Microphone capture at 16 kHz mono, with speech detection.

Speech is detected with Silero VAD (bundled with faster-whisper), which tells
a quiet voice from background noise far better than loudness alone; a simple
loudness check is the fallback if the VAD model can't load."""
import logging
import threading
import time

import numpy as np
import sounddevice as sd

SAMPLE_RATE = 16000
log = logging.getLogger(__name__)

def _speech_in(window):
    """True if Silero VAD hears speech near the end of this audio window."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    opts = VadOptions(threshold=0.45, min_speech_duration_ms=120, min_silence_duration_ms=150, speech_pad_ms=0)
    stamps = get_speech_timestamps(window, opts)
    tail = len(window) - int(0.45 * SAMPLE_RATE)
    return any(s["end"] >= tail for s in stamps)


class Recorder:
    def __init__(self, cfg):
        self.cfg = cfg
        self._lock = threading.Lock()
        self._chunks = []
        self._stream = None
        self._running = False
        self.level = 0.0          # smoothed loudness 0..1 for the UI
        self.started_at = 0.0
        self.first_voice_at = None
        self.last_voice_at = None  # monotonic time speech was last heard
        self._noise = None
        self._use_vad = True

    def start(self):
        with self._lock:
            self._chunks = []
        self.level = 0.0
        self.first_voice_at = None
        self.last_voice_at = None
        self._noise = None
        self.started_at = time.monotonic()
        self._open_stream()
        self._running = True
        threading.Thread(target=self._vad_loop, daemon=True, name="vad").start()

    def _open_stream(self):
        self._stream = sd.InputStream(
            samplerate=SAMPLE_RATE, channels=1, dtype="float32", blocksize=800,
            device=self.cfg.get("microphone"), callback=self._callback,
        )
        self._stream.start()

    def _close_stream(self):
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            finally:
                self._stream = None

    def _mark_voice(self):
        now = time.monotonic()
        if self.first_voice_at is None:
            self.first_voice_at = now
        self.last_voice_at = now

    def _callback(self, indata, frames, t, status):
        block = indata[:, 0].copy()
        with self._lock:
            self._chunks.append(block)
        rms = float(np.sqrt(np.mean(block * block)) + 1e-9)
        if self._noise is None:
            self._noise = rms
        elif rms < self._noise * 2:
            self._noise = 0.97 * self._noise + 0.03 * rms
        self.level = 0.6 * self.level + 0.4 * min(1.0, rms * 12)
        if not self._use_vad:  # fallback: loudness above the room's noise floor
            if rms > max(self.cfg.get("silence_threshold", 0.008), self._noise * 2.5):
                self._mark_voice()

    def _vad_loop(self):
        while self._running:
            time.sleep(0.2)
            if not self._use_vad:
                continue
            audio = self.audio()
            if len(audio) < int(0.6 * SAMPLE_RATE):
                continue
            try:
                if _speech_in(audio[-int(1.2 * SAMPLE_RATE):]):
                    self._mark_voice()
            except Exception as e:
                log.warning("Silero VAD unavailable (%s); using loudness detection", e)
                self._use_vad = False

    def audio(self):
        with self._lock:
            if not self._chunks:
                return np.zeros(0, dtype=np.float32)
            return np.concatenate(self._chunks)

    def stop(self):
        self._running = False
        self._close_stream()
        return self.audio()

    @property
    def heard_voice(self):
        return self.last_voice_at is not None

    def seconds_since_voice(self):
        ref = self.last_voice_at or self.started_at
        return time.monotonic() - ref

    def seconds_talking(self):
        """How long since you started speaking (0 if you haven't)."""
        return 0.0 if self.first_voice_at is None else time.monotonic() - self.first_voice_at

    def duration(self):
        return time.monotonic() - self.started_at
