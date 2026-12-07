"""A glowing, Siri-style orb with swirling colour blobs and particles, rendered
with numpy. It reacts to your voice: louder speech makes it swell, brighten
and throw off more particles."""
import math

import numpy as np

PALETTES = {
    "listening":  [(0.10, 0.80, 1.00), (0.95, 0.25, 0.90), (0.45, 0.30, 1.00), (1.00, 0.45, 0.55)],
    "processing": [(1.00, 0.70, 0.25), (0.95, 0.30, 0.80), (0.35, 0.60, 1.00), (1.00, 0.50, 0.30)],
    "preview":    [(0.20, 0.95, 0.75), (0.20, 0.60, 1.00), (0.55, 0.40, 1.00), (0.35, 1.00, 0.85)],
    "loading":    [(0.30, 0.55, 1.00), (0.45, 0.35, 1.00), (0.20, 0.80, 1.00), (0.60, 0.50, 1.00)],
    "info":       [(0.30, 0.55, 1.00), (0.45, 0.35, 1.00), (0.20, 0.80, 1.00), (0.60, 0.50, 1.00)],
    "error":      [(1.00, 0.30, 0.30), (1.00, 0.45, 0.20), (0.90, 0.20, 0.45), (1.00, 0.55, 0.45)],
}
# Per state: blob spin speed, particle spawn rate, particle swirl speed.
MOTION = {
    "listening":  (1.0, 25, 1.0),
    "processing": (3.2, 60, 4.0),
    "preview":    (0.45, 6, 0.6),
    "loading":    (2.0, 30, 2.5),
    "info":       (0.6, 8, 0.8),
    "error":      (0.6, 8, 0.8),
}
MAX_PARTICLES = 240


class Orb:
    def __init__(self, size):
        self.n = n = int(size)
        lin = ((np.arange(n, dtype=np.float32) + 0.5) / n) * 2 - 1
        self.X, self.Y = np.meshgrid(lin, lin)
        self.R = np.hypot(self.X, self.Y)
        self.px = 2.0 / n
        self.t = 0.0
        self.level = 0.0
        self.state = "listening"
        self.palette = np.array(PALETTES["listening"], dtype=np.float32)
        self.motion = np.array(MOTION["listening"], dtype=np.float32)
        self.rng = np.random.default_rng()
        self.p = np.zeros((0, 7), dtype=np.float32)  # ang, rad, vr, va, life, maxlife, color
        self._spawn_acc = 0.0

    def set_state(self, state):
        self.state = state if state in PALETTES else "info"

    def render(self, dt, level):
        """Return premultiplied RGBA float32 array (n, n, 4)."""
        dt = min(dt, 0.05)
        self.t += dt
        # Smooth the voice level: quick attack, slower release.
        k = 0.45 if level > self.level else 0.12
        self.level += (level - self.level) * k
        lv = self.level
        # Ease palette and motion toward the current state.
        ease = 1 - math.exp(-dt * 5)
        self.palette += (np.array(PALETTES[self.state], np.float32) - self.palette) * ease
        self.motion += (np.array(MOTION[self.state], np.float32) - self.motion) * ease
        spin, rate, swirl = self.motion

        X, Y, R, t = self.X, self.Y, self.R, self.t
        r = 0.40 * (1 + 0.16 * lv + 0.025 * math.sin(t * 2.1))

        # Swirling colour blobs inside the sphere.
        col = np.zeros(R.shape + (3,), np.float32)
        col += np.array([0.015, 0.01, 0.05], np.float32)
        sig2 = 2 * (0.36 * r) ** 2
        for i, c in enumerate(self.palette):
            a = t * spin * (0.7 + 0.35 * i) * (1 if i % 2 == 0 else -1) + i * 1.7
            off = r * (0.48 + 0.14 * math.sin(t * 0.9 + i))
            cx, cy = off * math.cos(a), off * math.sin(a)
            g = np.exp(-((X - cx) ** 2 + (Y - cy) ** 2) / sig2)
            col += g[..., None] * (c * (1.6 + 0.7 * lv))
        # Hot core that lights up when you speak loudly.
        core = np.exp(-(R ** 2) / (2 * (0.25 * r) ** 2)) * (0.55 * lv)
        col += core[..., None] * (0.5 + 0.5 * self.palette[0])
        col = 1 - np.exp(-col * 1.15)  # tone map: bright but never clipped flat
        # Darker towards the edge gives the sphere depth.
        col *= (1 - 0.30 * np.clip(R / r, 0, 1) ** 3)[..., None]

        # Glass: rim light and a specular highlight.
        avg = self.palette.mean(axis=0)
        avg = avg / max(avg.max(), 1e-3)
        rim = np.exp(-(((R - r * 0.96) / (0.05 * r)) ** 2)) * 0.6
        spec = np.exp(-(((X + 0.32 * r) ** 2 + (Y + 0.40 * r) ** 2) / (2 * (0.11 * r) ** 2))) * 0.35
        col = col + rim[..., None] * (0.35 + 0.65 * avg) * (1 - col) + spec[..., None] * (1 - col)

        inside = np.clip((r - R) / (1.5 * self.px) + 0.5, 0, 1)

        # Soft outer glow in the palette's average colour.
        glow = np.exp(-np.maximum(R - r, 0) / (0.08 + 0.12 * lv)) * (0.45 + 0.5 * lv)
        edge = np.clip((1.0 - R) / 0.45, 0, 1)
        glow *= edge * edge * (3 - 2 * edge)  # smooth fade to nothing at the canvas edge
        out_a = inside + glow * (1 - inside)
        out_rgb = col * inside[..., None] + (avg * glow[..., None]) * (1 - inside[..., None])

        out = np.empty(R.shape + (4,), np.float32)
        out[..., :3] = out_rgb
        out[..., 3] = out_a
        self._particles(out, dt, lv, r, rate, swirl)
        np.clip(out, 0, 1, out=out)
        return out

    def _particles(self, out, dt, lv, r, rate, swirl):
        rng, p = self.rng, self.p
        self._spawn_acc += dt * (rate + 260 * lv * (self.state == "listening"))
        count = int(self._spawn_acc)
        self._spawn_acc -= count
        count = min(count, MAX_PARTICLES - len(p))
        if count > 0:
            new = np.empty((count, 7), np.float32)
            new[:, 0] = rng.uniform(0, 2 * math.pi, count)
            new[:, 1] = r * rng.uniform(0.9, 1.08, count)
            new[:, 2] = rng.uniform(0.02, 0.10, count) + lv * rng.uniform(0.2, 0.9, count)
            new[:, 3] = rng.uniform(0.5, 1.4, count) * swirl * rng.choice([-1, 1], count, p=[0.25, 0.75])
            new[:, 5] = rng.uniform(0.6, 1.6, count)
            new[:, 4] = new[:, 5]
            new[:, 6] = rng.integers(0, len(self.palette), count)
            p = np.vstack([p, new])
        if len(p):
            p[:, 1] += p[:, 2] * dt
            p[:, 0] += p[:, 3] * dt / np.maximum(p[:, 1], 0.2)
            p[:, 4] -= dt
            p = p[(p[:, 4] > 0) & (p[:, 1] < 0.95)]
        self.p = p
        if not len(p):
            return

        n = self.n
        half = max(2, int(round(n / 64)))
        yy, xx = np.mgrid[-half:half + 1, -half:half + 1].astype(np.float32)
        sigma2 = 2 * (half * 0.45) ** 2
        for ang, rad, _vr, _va, life, maxlife, ci in p:
            x = (math.cos(ang) * rad + 1) * 0.5 * n
            y = (math.sin(ang) * rad + 1) * 0.5 * n
            ix, iy = int(x), int(y)
            if ix - half < 0 or iy - half < 0 or ix + half >= n or iy + half >= n:
                continue
            fade = min(1.0, life / maxlife * 2.2) * min(1.0, (maxlife - life) * 8)
            fx, fy = x - ix - 0.5, y - iy - 0.5
            g = np.exp(-((xx - fx) ** 2 + (yy - fy) ** 2) / sigma2) * fade * 0.75
            c = self.palette[int(ci)] * 0.8 + 0.2  # bright, saturated sparks
            patch = out[iy - half:iy + half + 1, ix - half:ix + half + 1]
            patch[..., :3] += g[..., None] * c
            patch[..., 3] += g


def still(state="listening", size=256, level=0.35, frames=90, crop=0.62, seed=7):
    """A still image of the orb (PIL RGBA), for icons, the logo and banners.
    `crop` keeps the centre part of the canvas so the sphere fills the image."""
    from PIL import Image

    render = int(size / crop)
    orb = Orb(render)
    orb.rng = np.random.default_rng(seed)
    orb.set_state(state)
    orb.palette[:] = np.array(PALETTES[orb.state], np.float32)
    orb.motion[:] = np.array(MOTION[orb.state], np.float32)
    for _ in range(frames):
        out = orb.render(1 / 60, level)
    a = out[..., 3:4]
    rgb = np.where(a > 1e-4, out[..., :3] / np.maximum(a, 1e-4), 0)
    img = np.concatenate([np.clip(rgb, 0, 1), a], axis=-1)
    im = Image.fromarray((img * 255 + 0.5).astype(np.uint8), "RGBA")
    m = (render - size) // 2
    return im.crop((m, m, m + size, m + size))
