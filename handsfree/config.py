"""User settings, stored as JSON in %APPDATA%\\HandsFree\\config.json."""
import json
import os

APP_NAME = "HandsFree"
APP_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), APP_NAME)
CONFIG_PATH = os.path.join(APP_DIR, "config.json")
LOG_PATH = os.path.join(APP_DIR, "handsfree.log")

DEFAULTS = {
    # Press once to start, again to stop. Hold it down for push-to-talk.
    "hotkey": "ctrl+shift+space",
    # "preview": show faded text, Enter/click inserts it, Esc discards it.
    # "auto": insert as soon as you stop talking.
    "insert_mode": "preview",
    # "paste" (clipboard + Ctrl+V, the most compatible) or "type" (simulated keystrokes).
    "insert_method": "paste",
    # Stop listening on its own after this many seconds of silence (0 = never).
    "auto_stop_silence_seconds": 2.0,
    # Give up if nothing is said for this long after starting.
    "no_speech_timeout_seconds": 8.0,
    "max_recording_seconds": 180,
    # "auto" picks small.en on an NVIDIA GPU, base.en on CPU.
    # Others: tiny.en, base.en, small.en, medium.en, large-v3-turbo, or small/medium
    # (multilingual: set "language" to null for auto-detect, or "hi", "es", ...).
    "model": "auto",
    "language": "en",
    "device": "auto",  # auto | cuda | cpu
    # Words to help Whisper spell names and jargon, e.g. "Kubernetes, Priya, PyTorch".
    "vocabulary_hint": "",
    "add_trailing_space": True,
    "show_live_preview": True,
    "microphone": None,  # None = system default; or a device name/index
    "silence_threshold": 0.012,
}


def load():
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg.update(json.load(f))
    except FileNotFoundError:
        save(cfg)
    except Exception:
        pass  # a broken file must never stop the app; fall back to defaults
    return cfg


def save(cfg):
    os.makedirs(APP_DIR, exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
