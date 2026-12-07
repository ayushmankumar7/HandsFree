"""Generate the logo, icon and banner from the app's own orb renderer.

    python tools/make_brand.py
"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from handsfree.orb_gl import still  # noqa: E402  (GPU shader orb)

OUT = os.path.join(ROOT, "docs", "assets")
FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
os.makedirs(OUT, exist_ok=True)


def font(name, size):
    return ImageFont.truetype(os.path.join(FONTS, name), size)


def background(w, h, seed=3):
    """Deep space gradient with faint stars and a violet nebula."""
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    base = np.zeros((h, w, 3), np.float32)
    base[:] = (0.035, 0.035, 0.06)
    for cx, cy, rad, col in [(0.28, 0.5, 0.55, (0.35, 0.12, 0.55)), (0.85, 0.15, 0.5, (0.05, 0.25, 0.45)),
                             (0.6, 1.0, 0.6, (0.25, 0.05, 0.3))]:
        d = ((x / w - cx) ** 2 + ((y / h - cy) * h / w) ** 2) / rad ** 2
        base += np.exp(-d * 3)[..., None] * np.array(col, np.float32) * 0.55
    rng = np.random.default_rng(seed)
    img = Image.fromarray((np.clip(base, 0, 1) * 255).astype(np.uint8), "RGB")
    d = ImageDraw.Draw(img)
    for _ in range(int(w * h / 2500)):
        sx, sy = rng.uniform(0, w), rng.uniform(0, h)
        b = int(rng.uniform(40, 150))
        r = rng.uniform(0.4, 1.3)
        d.ellipse((sx - r, sy - r, sx + r, sy + r), fill=(b, b, min(255, b + 30)))
    return img


def logo():
    im = still("listening", size=512, level=0.35, t=2.5, crop=0.86)
    im.save(os.path.join(OUT, "logo.png"))
    im.resize((128, 128), Image.LANCZOS).save(os.path.join(OUT, "logo-128.png"))
    icon = still("listening", size=256, level=0.15, t=1.5, crop=0.62)
    icon.save(os.path.join(OUT, "handsfree.ico"), sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


def banner():
    W, H = 1280, 640
    img = background(W, H).convert("RGBA")
    orb = still("listening", size=640, level=0.55, t=2.5, crop=0.97)
    img.alpha_composite(orb, (-40, 0))

    d = ImageDraw.Draw(img, "RGBA")
    x = 560
    title = font("segoeuib.ttf", 104)
    d.text((x, 150), "HandsFree", font=title, fill=(242, 243, 250))
    d.text((x + 4, 290), "Talk. Watch it appear. Press Enter.", font=font("segoeui.ttf", 38), fill=(200, 202, 220))
    d.text((x + 4, 345), "Voice typing for every text box on Windows,", font=font("segoeui.ttf", 26), fill=(150, 153, 175))
    d.text((x + 4, 382), "powered by Whisper. Private, local and free.", font=font("segoeui.ttf", 26), fill=(150, 153, 175))

    # Pills (drawn on their own layer so the translucent fill blends).
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    px, py = x + 4, 460
    pf = font("seguisb.ttf", 20)
    for label in ("100% offline", "GPU accelerated", "Any app", "Open source"):
        tw = ld.textlength(label, font=pf)
        ld.rounded_rectangle((px, py, px + tw + 32, py + 42), radius=21, fill=(255, 255, 255, 22),
                             outline=(255, 255, 255, 60), width=1)
        ld.text((px + 16, py + 8), label, font=pf, fill=(225, 227, 240, 255))
        px += tw + 46
    img.alpha_composite(layer)
    img.convert("RGB").save(os.path.join(OUT, "banner.png"), optimize=True)


if __name__ == "__main__":
    logo()
    banner()
    print("wrote", sorted(os.listdir(OUT)))
