"""Record the README demo: plays a WAV file as if it were the microphone,
drives the real app (hotkey, live preview, Enter), and saves stills + a GIF.

    python tools/record_demo.py speech.wav docs/
"""
import os
import subprocess
import sys
import threading
import time
import wave

import numpy as np
from PIL import Image, ImageGrab

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from handsfree import app as appmod, winapi  # noqa: E402
from handsfree.audio import Recorder  # noqa: E402

wav_path, out_dir = sys.argv[1], sys.argv[2]
os.makedirs(out_dir, exist_ok=True)
with wave.open(wav_path) as w:
    clip = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
clip = np.concatenate([np.zeros(12000, np.float32), clip])


class FakeMic(Recorder):
    def start(self):
        self._chunks, self.level, self.last_voice_at, self._noise = [], 0.0, None, None
        self.started_at = time.monotonic()
        self._run = True

        def feed():
            i = 0
            while self._run:
                blk = clip[i:i + 800] if i < len(clip) else np.random.randn(800).astype(np.float32) * 0.002
                blk = np.pad(blk, (0, 800 - len(blk)))
                self._callback(blk[:, None], 800, None, None)
                i += 800
                time.sleep(0.05)
        threading.Thread(target=feed, daemon=True).start()

    def stop(self):
        self._run = False
        return self.audio()


def press(keys):  # from another process, like a real keypress
    subprocess.run([sys.executable, "-c", f"import keyboard,time; keyboard.send('{keys}'); time.sleep(0.1)"])


appmod.Recorder = FakeMic
winapi.set_dpi_aware()
app = appmod.App()
X, Y, W, H = 120, 120, 900, 460
result = os.path.join(out_dir, "_result.txt")
target = subprocess.Popen([sys.executable, os.path.join(ROOT, "tools", "demo_target.py"), result, "40", str(X), str(Y)])
frames, recording = [], threading.Event()


def grab():
    return ImageGrab.grab(bbox=(X + 9, Y, X + W, Y + H))


def capture():
    while True:
        recording.wait()
        frames.append(grab())
        time.sleep(1 / 15)


def driver():
    app.engine.ready.wait()
    time.sleep(1.5)
    recording.set()
    time.sleep(0.6)
    press("ctrl+shift+space")
    time.sleep(4.2)
    grab().save(os.path.join(out_dir, "listening.png"))
    while app.state != "preview":
        time.sleep(0.05)
    time.sleep(0.8)
    grab().save(os.path.join(out_dir, "preview.png"))
    time.sleep(0.8)
    press("enter")
    time.sleep(1.6)
    grab().save(os.path.join(out_dir, "inserted.png"))
    recording.clear()
    app.call(app.quit)


threading.Thread(target=capture, daemon=True).start()
threading.Thread(target=driver, daemon=True).start()
app.run()

# Build the GIF (downscaled, shared palette keeps it small).
small = [f.convert("RGB").resize(((W - 9) * 3 // 4, H * 3 // 4), Image.LANCZOS) for f in frames]
small[0].save(os.path.join(out_dir, "demo.gif"), save_all=True, append_images=small[1:],
              duration=int(1000 / 15), loop=0, optimize=True)
print(f"{len(frames)} frames; text in target after insert will be in {result}")
