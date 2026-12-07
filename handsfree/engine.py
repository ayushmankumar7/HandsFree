"""Whisper speech-to-text (faster-whisper), on the GPU when one is usable."""
import glob
import logging
import os
import site
import sys
import threading

import numpy as np

log = logging.getLogger(__name__)


def _add_cuda_dll_dirs():
    """faster-whisper on Windows needs cuBLAS/cuDNN DLLs; the nvidia-* pip
    packages ship them in site-packages/nvidia/*/bin, which isn't on PATH."""
    roots = []
    if getattr(sys, "frozen", False):
        roots.append(getattr(sys, "_MEIPASS", os.path.dirname(sys.executable)))
    try:
        roots += site.getsitepackages()
    except Exception:
        pass
    roots.append(os.path.join(sys.prefix, "Lib", "site-packages"))
    from . import gpu
    dirs = [d for root in roots for d in glob.glob(os.path.join(root, "nvidia", "*", "bin"))]
    for d in dirs + gpu.dll_dirs():  # pip-installed, or downloaded by the app
        try:
            os.add_dll_directory(d)
        except OSError:
            pass
        if d not in os.environ.get("PATH", ""):
            os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")


class Engine:
    def __init__(self, cfg):
        self.cfg = cfg
        self.model = None
        self.device = None
        self.model_name = None
        self.error = None
        self.ready = threading.Event()
        self._lock = threading.Lock()
        self.loading = False

    def reload_async(self):
        """Load again (e.g. after GPU libraries were installed). The current
        model keeps working until the new one is ready."""
        self.load_async()

    def load_async(self):
        self.loading = True
        threading.Thread(target=self._load_guarded, daemon=True, name="whisper-load").start()

    def _load_guarded(self):
        try:
            self._load()
        finally:
            self.loading = False

    def _load(self):
        try:
            _add_cuda_dll_dirs()
            import ctranslate2
            from faster_whisper import WhisperModel

            want = self.cfg.get("device", "auto")
            candidates = []
            if want in ("auto", "cuda"):
                try:
                    if ctranslate2.get_cuda_device_count() > 0:
                        candidates.append(("cuda", "float16"))
                except Exception:
                    pass
            if want in ("auto", "cpu") or not candidates:
                candidates.append(("cpu", "int8"))

            last_err = None
            for device, compute in candidates:
                name = self.cfg.get("model", "auto")
                if name == "auto":
                    name = "small.en" if device == "cuda" else "base.en"
                try:
                    log.info("Loading %s on %s (%s)", name, device, compute)
                    model = WhisperModel(name, device=device, compute_type=compute)
                    # Warm up: surfaces missing CUDA libraries now, not mid-dictation.
                    list(model.transcribe(np.zeros(16000, dtype=np.float32), beam_size=1)[0])
                    with self._lock:
                        self.model, self.device, self.model_name = model, device, name
                    log.info("Model ready: %s on %s", name, device)
                    self.ready.set()
                    return
                except Exception as e:
                    log.warning("Could not use %s: %s", device, e)
                    last_err = e
            raise last_err
        except Exception as e:
            log.exception("Model failed to load")
            if self.model is None:
                self.error = str(e)
            self.ready.set()

    def transcribe(self, audio, final, prompt=""):
        if self.model is None or len(audio) < 16000 * 0.3:
            return ""
        language = self.cfg.get("language") or None
        if self.model_name and self.model_name.endswith(".en"):
            language = "en"
        with self._lock:
            segments, _ = self.model.transcribe(
                audio,
                language=language,
                beam_size=5 if final else 1,
                vad_filter=final,
                condition_on_previous_text=False,
                without_timestamps=True,
                # Vocabulary hint plus the previous chunk's text, for continuity.
                initial_prompt=" ".join(p for p in (self.cfg.get("vocabulary_hint"), prompt) if p) or None,
            )
            parts = []
            for s in segments:
                # Whisper invents words ("Thank you.") on near-silence; drop those.
                if s.no_speech_prob > 0.6 and s.avg_logprob < -0.7:
                    continue
                parts.append(s.text.strip())
        return " ".join(p for p in parts if p).strip()
