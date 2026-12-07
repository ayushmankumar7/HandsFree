"""HandsFree: talk, see faded text, press Enter to type it into any app.

Threads: Tk owns the main thread and the state machine. Keyboard hooks, the
tray menu and Whisper workers only post callables to `self.call`, so every
state change happens on the Tk thread.
"""
import logging
import os
import queue
import sys
import threading
import time
import tkinter as tk

import keyboard
import pystray

from . import __version__, config, gpu, orb, winapi
from .audio import Recorder
from .dictation import Dictation, apply_commands
from .engine import Engine
from .overlay import Overlay

log = logging.getLogger("handsfree")

IDLE, LISTENING, PROCESSING, PREVIEW = "idle", "listening", "processing", "preview"
HOLD_SECONDS = 0.45  # hotkey held longer than this = push-to-talk


_ICON_CACHE = {}


def orb_icon(state):
    """Tray icon: a small still of the orb, tinted by state."""
    if state not in _ICON_CACHE:
        look = {IDLE: "info", LISTENING: "listening", PROCESSING: "processing", PREVIEW: "preview"}[state]
        try:
            from . import orb_gl
            _ICON_CACHE[state] = orb_gl.still(look, size=64, level=0.15, t=1.0, crop=0.62, scale=1.0)
        except Exception:
            _ICON_CACHE[state] = orb.still(look, size=64, level=0.15, frames=40, crop=0.5)
    return _ICON_CACHE[state]


class App:
    def __init__(self):
        self.cfg = config.load()
        self.root = tk.Tk()
        self.root.withdraw()
        self._q = queue.Queue()
        self.engine = Engine(self.cfg)
        self.recorder = Recorder(self.cfg)
        self.overlay = Overlay(self.root, on_click=self.commit, on_close=self.cancel)
        self.state = IDLE
        self.session = 0
        self.text = ""          # text of the current preview
        self.prefix = ""        # earlier text when you keep talking after a pause
        self.target = None      # window to type into
        self.commit_when_done = False
        self._keys = []
        self._hotkey_down = False
        self._hotkey_pressed_at = 0.0
        self._info_job = None
        self.icon = None
        self.gpu_offer = False
        self.gpu_status = None

    # ---- plumbing ----------------------------------------------------------
    def call(self, fn, *args):
        self._q.put((fn, args))

    def _pump(self):
        try:
            while True:
                fn, args = self._q.get_nowait()
                try:
                    fn(*args)
                except Exception:
                    log.exception("UI task failed")
        except queue.Empty:
            pass
        self.root.after(15, self._pump)

    def run(self):
        self.engine.load_async()
        self._register_hotkey()
        self._start_tray()
        self.root.after(15, self._pump)
        self.root.after(400, self._watch_model_load)
        self.root.mainloop()

    def _watch_model_load(self):
        if not self.engine.ready.is_set():
            self.root.after(400, self._watch_model_load)
            return
        if self.engine.error:
            self.flash("error", "Speech model failed to load. See the log (tray menu).", 6000)
        self.gpu_offer = (self.engine.device == "cpu" and self.cfg.get("device") != "cpu"
                          and not gpu.libraries_installed() and gpu.gpu_present())
        self._refresh_tray()
        self._welcome()
        if self.state == PROCESSING:  # someone talked before the model was ready
            self._finish_when_ready()

    # ---- hotkey ------------------------------------------------------------
    def _register_hotkey(self):
        hk = self.cfg["hotkey"]
        keyboard.add_hotkey(hk, self._on_hotkey_down, suppress=True, trigger_on_release=False)
        main_key = hk.split("+")[-1].strip()
        keyboard.on_release_key(main_key, self._on_hotkey_up, suppress=False)

    def _on_hotkey_down(self):  # keyboard thread
        if self._hotkey_down:
            return  # auto-repeat while held
        self._hotkey_down = True
        self._hotkey_pressed_at = time.monotonic()
        self.call(self.toggle)

    def _on_hotkey_up(self, _e):  # keyboard thread
        if not self._hotkey_down:
            return
        self._hotkey_down = False
        held = time.monotonic() - self._hotkey_pressed_at
        if held >= HOLD_SECONDS:
            self.call(self._ptt_release)

    def _ptt_release(self):
        if self.state == LISTENING:
            self.stop()

    def _hook(self, key, fn):
        self._keys.append(keyboard.add_hotkey(key, lambda: self.call(fn), suppress=True))

    def _unhook_keys(self):
        for h in self._keys:
            try:
                keyboard.remove_hotkey(h)
            except (KeyError, ValueError):
                pass
        self._keys = []

    # ---- state machine (Tk thread only) -----------------------------------
    def toggle(self):
        if self.state == IDLE:
            self.start()
        elif self.state == LISTENING:
            self.stop()
        elif self.state == PREVIEW:
            self.start(keep_text=True)

    def start(self, keep_text=False):
        if not keep_text:
            self.target = winapi.foreground_window()
            self.prefix = ""
            self.overlay.place_near_caret()
        else:
            self.prefix = self.text
        self._cancel_info()
        self.session += 1
        self.text = self.prefix
        self.commit_when_done = False
        try:
            self.recorder.start()
        except Exception as e:
            log.exception("Microphone failed")
            self.flash("error", f"Couldn't open the microphone: {e}", 5000)
            return
        self._set_state(LISTENING)
        self._unhook_keys()
        self._hook("enter", self._enter)
        self._hook("esc", self.cancel)
        self.dictation = Dictation(self.engine)
        self._show()
        self._tick()
        if self.cfg.get("show_live_preview", True):
            threading.Thread(target=self._live_worker, args=(self.session, self.dictation), daemon=True).start()

    def stop(self):
        if self.state != LISTENING:
            return
        self._audio = self.recorder.stop()
        self._heard = self.recorder.heard_voice
        self._set_state(PROCESSING)
        self._show()
        self._finish_when_ready()

    def _finish_when_ready(self):
        if not self.engine.ready.is_set():
            self.overlay.show("loading", "", "Loading speech model… (first run downloads it)")
            return  # _watch_model_load calls us again
        if self.engine.error:
            self.flash("error", "Speech model isn't available. See the log (tray menu).", 5000)
            self._reset()
            return
        session, audio, heard = self.session, self._audio, self._heard
        threading.Thread(target=self._final_worker, args=(session, self.dictation, audio, heard), daemon=True).start()

    def _final_worker(self, session, dictation, audio, heard):
        t0 = time.monotonic()
        try:
            text = dictation.final(audio) if heard else ""
        except Exception:
            log.exception("Transcription failed")
            text = ""
        # Stats only; the words themselves are never logged.
        log.info("Dictation: %.1fs audio, %d words, %d chunks, finished in %.2fs",
                 len(audio) / 16000, len(text.split()), dictation.chunks + 1, time.monotonic() - t0)
        self.call(self._on_final, session, text)

    def _on_final(self, session, text):
        if session != self.session or self.state != PROCESSING:
            return
        self.text = apply_commands(self._join(self.prefix, text))
        if not self.text:
            self.flash("info", "Didn't catch that. Try again.", 1800)
            self._reset(keep_overlay=True)
            return
        self._set_state(PREVIEW)
        if self.commit_when_done or self.cfg.get("insert_mode") == "auto":
            self.commit()
            return
        self._show()

    def _enter(self):
        if self.state == PREVIEW:
            self.commit()
        elif self.state == LISTENING:
            self.commit_when_done = True
            self.stop()
        elif self.state == PROCESSING:
            self.commit_when_done = True

    def commit(self):
        if self.state == LISTENING:
            self.commit_when_done = True
            self.stop()
            return
        if self.state == PROCESSING:
            self.commit_when_done = True
            return
        if self.state != PREVIEW:
            return
        text = self.text
        if text and self.cfg.get("add_trailing_space", True):
            text += " "
        self._unhook_keys()
        self.overlay.hide(fade=False)
        self._set_state(IDLE)
        if text:
            self.root.after(30, lambda: self._insert(text))

    def cancel(self):
        if self.state == LISTENING:
            self.recorder.stop()
        self.session += 1  # ignore any transcription still in flight
        self._reset()

    def _reset(self, keep_overlay=False):
        self._unhook_keys()
        self.text = self.prefix = ""
        self.commit_when_done = False
        if not keep_overlay:
            self.overlay.hide()
        self._set_state(IDLE)

    # ---- live preview ------------------------------------------------------
    def _live_worker(self, session, dictation):
        last_len = 0
        while session == self.session and self.state == LISTENING:
            time.sleep(0.35)
            if not self.engine.ready.is_set() or self.engine.model is None:
                continue
            audio = self.recorder.audio()
            if len(audio) - last_len < 16000 * 0.3 or not self.recorder.heard_voice:
                continue
            last_len = len(audio)
            try:
                partial = dictation.preview(audio)
            except Exception:
                log.exception("Live transcription failed")
                return
            self.call(self._on_partial, session, partial)

    def _on_partial(self, session, partial):
        if session == self.session and self.state == LISTENING:
            self.text = apply_commands(self._join(self.prefix, partial))
            self._show()

    def _tick(self):
        """Runs while listening: animates the mic dot, handles auto-stop."""
        if self.state != LISTENING:
            return
        self.overlay.set_level(self.recorder.level)
        silence = self.cfg.get("auto_stop_silence_seconds", 3.5)
        if silence:
            # The longer you've been talking, the longer a pause is allowed, so
            # thinking mid-paragraph doesn't end the dictation.
            longest = max(silence, self.cfg.get("auto_stop_max_seconds", 6.0))
            silence = min(longest, silence + self.recorder.seconds_talking() / 15)
        if self.recorder.heard_voice:
            if silence and self.recorder.seconds_since_voice() > silence and not self._hotkey_down:
                self.stop()
                return
        elif self.recorder.duration() > self.cfg.get("no_speech_timeout_seconds", 8.0) and not self.prefix:
            self.recorder.stop()
            self.flash("info", "Didn't hear anything. Check your microphone.", 2000)
            self._reset(keep_overlay=True)
            return
        if self.recorder.duration() > self.cfg.get("max_recording_seconds", 600):
            self.stop()
            return
        self.root.after(50, self._tick)

    # ---- typing into the target app ---------------------------------------
    def _insert(self, text):
        winapi.focus_window(self.target)
        time.sleep(0.05)
        if self.cfg.get("insert_method") == "type":
            keyboard.write(text, delay=0)
            return
        try:
            old = self.root.clipboard_get()
        except tk.TclError:
            old = None
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.root.update()
        keyboard.send("ctrl+v")

        def restore():
            try:
                if self.root.clipboard_get() == text:
                    self.root.clipboard_clear()
                    if old is not None:
                        self.root.clipboard_append(old)
                    self.root.update()
            except tk.TclError:
                pass

        self.root.after(600, restore)

    # ---- helpers -----------------------------------------------------------
    @staticmethod
    def _join(a, b):
        a, b = (a or "").strip(), (b or "").strip()
        return f"{a} {b}".strip()

    def _show(self):
        hk = self.cfg["hotkey"].replace("+", " + ").title()
        if self.state == LISTENING:
            hint = "Speak now  ·  Enter: insert  ·  Esc: cancel"
            if not self.engine.ready.is_set():
                hint = "Speak now (model still loading)  ·  Esc: cancel"
            self.overlay.show("listening", self.text, hint, self.recorder.level)
        elif self.state == PROCESSING:
            self.overlay.show("processing", self.text, "Esc: cancel")
        elif self.state == PREVIEW:
            self.overlay.show("preview", self.text,
                              f"Enter or click: insert  ·  Esc: discard  ·  {hk}: keep talking")

    def flash(self, kind, msg, ms):
        self._cancel_info()
        if not self.overlay.visible:
            self.overlay.place_near_caret()
        self.overlay.show(kind, msg, "")
        self._info_job = self.root.after(ms, self._end_flash)

    def _end_flash(self):
        self._info_job = None
        if self.state == IDLE:
            self.overlay.hide()

    def _cancel_info(self):
        if self._info_job:
            self.root.after_cancel(self._info_job)
            self._info_job = None

    def _set_state(self, state):
        self.state = state
        if self.icon:
            self.icon.icon = orb_icon(state)
            self.icon.title = f"HandsFree: {state}"

    # ---- tray --------------------------------------------------------------
    def _status_text(self, _item=None):
        if self.gpu_status:
            return self.gpu_status
        if not self.engine.ready.is_set():
            return "Loading speech model…"
        if self.engine.error:
            return "Speech model failed (see log)"
        return f"Ready: {self.engine.model_name} on {self.engine.device.upper()}"

    def _start_tray(self):
        hk = self.cfg["hotkey"].replace("+", " + ").title()
        is_mode = lambda m: (lambda item: self.cfg.get("insert_mode") == m)
        menu = pystray.Menu(
            pystray.MenuItem(self._status_text, None, enabled=False),
            pystray.MenuItem(f"Dictate: {hk} (tap, or hold to talk)", None, enabled=False),
            pystray.MenuItem("⚡ Enable GPU acceleration (NVIDIA, ~1 GB download)",
                             lambda: self.call(self._install_gpu),
                             visible=lambda item: self.gpu_offer and not self.gpu_status),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Preview first (Enter to insert)", lambda: self.call(self._set_mode, "preview"),
                             checked=is_mode("preview"), radio=True),
            pystray.MenuItem("Insert as soon as I stop talking", lambda: self.call(self._set_mode, "auto"),
                             checked=is_mode("auto"), radio=True),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Start with Windows", lambda: self.call(self._toggle_autostart),
                             checked=lambda item: winapi.get_autostart(config.APP_NAME)),
            pystray.MenuItem("Open settings", lambda: os.startfile(config.CONFIG_PATH)),
            pystray.MenuItem("Open log", lambda: os.startfile(config.LOG_PATH)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(f"Quit HandsFree {__version__}", lambda: self.call(self.quit)),
        )
        self.icon = pystray.Icon(config.APP_NAME, orb_icon(IDLE), "HandsFree", menu)
        self.icon.run_detached()

    def _refresh_tray(self):
        if self.icon:
            self.icon.update_menu()

    def _welcome(self):
        if self.cfg.get("welcomed") or not self.icon:
            return
        self.cfg["welcomed"] = True
        config.save(self.cfg)
        hk = self.cfg["hotkey"].replace("+", " + ").title()
        msg = f"Click into any text box and press {hk} to start talking."
        if self.gpu_offer:
            msg += " Tip: right-click the tray orb to enable GPU acceleration."
        try:
            self.icon.notify(msg, "HandsFree is ready")
        except Exception:
            pass

    def _install_gpu(self):
        if self.gpu_status:
            return
        self.gpu_status = "Preparing GPU download…"
        self._refresh_tray()

        def progress(fraction, message):
            self.gpu_status = message
            if self.icon:
                self.icon.title = f"HandsFree: {message}"

        def work():
            try:
                gpu.install(progress)
                self.call(self._gpu_installed)
            except Exception as e:
                log.exception("GPU install failed")
                self.call(self._gpu_failed, str(e))

        threading.Thread(target=work, daemon=True, name="gpu-install").start()

    def _gpu_installed(self):
        # CUDA can't be re-initialised reliably in a process where it already
        # failed to load, so start a fresh copy of the app, which uses the GPU.
        log.info("GPU libraries installed; restarting")
        if self.icon:
            try:
                self.icon.notify("Restarting HandsFree to switch to your GPU…", "GPU acceleration installed")
            except Exception:
                pass
        import subprocess
        subprocess.Popen(winapi.relaunch_command() + ["--restart"], close_fds=True)
        self.root.after(800, self.quit)

    def _gpu_failed(self, err):
        self.gpu_status = None
        self._refresh_tray()
        if self.icon:
            try:
                self.icon.notify("Couldn't download GPU acceleration. Check your internet and try again.",
                                 "HandsFree")
            except Exception:
                pass

    def _set_mode(self, mode):
        self.cfg["insert_mode"] = mode
        config.save(self.cfg)
        self._refresh_tray()

    def _toggle_autostart(self):
        winapi.set_autostart(config.APP_NAME, not winapi.get_autostart(config.APP_NAME))
        self._refresh_tray()

    def quit(self):
        try:
            self.recorder.stop()
            keyboard.unhook_all()
            if self.icon:
                self.icon.stop()
        finally:
            self.root.quit()


def main():
    os.makedirs(config.APP_DIR, exist_ok=True)
    logging.basicConfig(
        filename=config.LOG_PATH, level=logging.INFO, encoding="utf-8",
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    # pythonw has no console; libraries that print progress must not crash.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(config.LOG_PATH, "a", encoding="utf-8")

    winapi.set_dpi_aware()
    # After a restart, wait for the old copy to exit before taking over.
    for _ in range(40 if "--restart" in sys.argv else 1):
        if winapi.single_instance("Global\\HandsFreeDictation"):
            break
        time.sleep(0.25)
    else:
        return  # already running in the tray
    log.info("Starting HandsFree")
    App().run()
