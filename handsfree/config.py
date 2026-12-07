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
    # The allowed pause grows the longer you talk, up to auto_stop_max_seconds,
    # so you can stop and think mid-paragraph.
    "auto_stop_silence_seconds": 3.5,
    "auto_stop_max_seconds": 6.0,
    # Give up if nothing is said for this long after starting.
    "no_speech_timeout_seconds": 8.0,
    "max_recording_seconds": 600,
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
    "silence_threshold": 0.008,  # only used if the speech detector (Silero VAD) can't load
    "config_version": 2,
}

# Settings whose old default was too impatient for long dictation: if the
# saved value is still the old default, move it to the new one.
_MIGRATIONS = {2: {"auto_stop_silence_seconds": (2.0, 3.5), "max_recording_seconds": (180, 600),
                   "silence_threshold": (0.012, 0.008)}}


def load():
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            saved = json.load(f)
    except FileNotFoundError:
        save(cfg)
        return cfg
    except Exception:
        return cfg  # a broken file must never stop the app; fall back to defaults
    version = saved.get("config_version", 1)
    for v, changes in sorted(_MIGRATIONS.items()):
        if version < v:
            for key, (old, new) in changes.items():
                if saved.get(key) == old:
                    saved[key] = new
    saved["config_version"] = DEFAULTS["config_version"]
    cfg.update(saved)
    if version < DEFAULTS["config_version"]:
        save(cfg)
    return cfg


def save(cfg):
    os.makedirs(APP_DIR, exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
