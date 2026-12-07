"""The floating overlay near the text cursor: an animated orb plus a bubble
with the faded transcript.

It is a per-pixel-alpha layered window: each frame is composed in numpy and
handed to Windows with UpdateLayeredWindow, so the glow and the soft shadow
blend smoothly over whatever is behind them. It never takes keyboard focus
from the app you're typing in."""
import ctypes
import ctypes.wintypes as wt
import logging
import os
import time
import tkinter as tk

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import winapi
from .orb import Orb

log = logging.getLogger(__name__)
try:
    ctypes.windll.winmm.timeBeginPeriod(1)  # 1 ms timer resolution for smooth frame pacing
except Exception:
    pass
_dwm_flush = getattr(ctypes.windll.dwmapi, "DwmFlush", None)


def make_orb(size, scale):
    """GPU shader orb when OpenGL is available, otherwise the numpy one."""
    try:
        from .orb_gl import GLOrb
        orb = GLOrb(size, scale)
        orb.render(1 / 60, 0.0)
        log.info("Orb: GPU shaders (%s)", orb.ctx.info.get("GL_RENDERER", "OpenGL"))
        return orb
    except Exception as e:
        log.warning("Orb: OpenGL unavailable (%s); using CPU renderer", e)
        return Orb(size)

TEXT_LIVE = (150, 153, 166)   # faded: still listening
TEXT_FINAL = (214, 216, 224)  # final, still ghosted until inserted
TEXT_ERROR = (255, 160, 160)
HINT = (118, 121, 134)
BUBBLE = (22, 23, 29, 250)
BORDER = (255, 255, 255, 26)

# ---- Win32 layered-window plumbing -----------------------------------------
user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
user32.GetDC.restype = wt.HDC
user32.GetDC.argtypes = [wt.HWND]
user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
gdi32.CreateCompatibleDC.restype = wt.HDC
gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
gdi32.SelectObject.restype = wt.HGDIOBJ
gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wt.HDC]
gdi32.CreateDIBSection.restype = wt.HBITMAP
gdi32.CreateDIBSection.argtypes = [wt.HDC, ctypes.c_void_p, wt.UINT,
                                   ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD]
GWL_EXSTYLE, WS_EX_LAYERED, ULW_ALPHA = -20, 0x00080000, 2


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
                ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
                ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG),
                ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]


user32.UpdateLayeredWindow.argtypes = [wt.HWND, wt.HDC, ctypes.POINTER(wt.POINT), ctypes.POINTER(wt.SIZE),
                                       wt.HDC, ctypes.POINTER(wt.POINT), wt.COLORREF,
                                       ctypes.POINTER(BLENDFUNCTION), wt.DWORD]


class LayeredSurface:
    def __init__(self, get_hwnd):
        self.get_hwnd = get_hwnd
        self.hwnd = None
        self.size = None
        self.memdc = self.bmp = self.bits = None

    def _ensure(self, w, h):
        if self.size == (w, h):
            return
        self._free()
        screen = user32.GetDC(None)
        self.memdc = gdi32.CreateCompatibleDC(screen)
        user32.ReleaseDC(None, screen)
        bmi = BITMAPINFOHEADER(biSize=ctypes.sizeof(BITMAPINFOHEADER), biWidth=w, biHeight=-h,
                               biPlanes=1, biBitCount=32, biCompression=0)
        self.bits = ctypes.c_void_p()
        self.bmp = gdi32.CreateDIBSection(self.memdc, ctypes.byref(bmi), 0, ctypes.byref(self.bits), None, 0)
        gdi32.SelectObject(self.memdc, self.bmp)
        self.size = (w, h)

    def present(self, bgra, x, y, alpha):
        h, w = bgra.shape[:2]
        self._ensure(w, h)
        # Tk may recreate the window or rewrite its extended style when it is
        # shown, so look the handle up and re-apply our styles every frame.
        self.hwnd = self.get_hwnd()
        if not user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE) & WS_EX_LAYERED:
            winapi.make_overlay_window(self.hwnd)
            style = user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(self.hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED)
        ctypes.memmove(self.bits, bgra.ctypes.data, bgra.nbytes)
        screen = user32.GetDC(None)
        blend = BLENDFUNCTION(0, 0, max(0, min(255, int(alpha * 255))), 1)  # AC_SRC_ALPHA
        user32.UpdateLayeredWindow(self.hwnd, screen, ctypes.byref(wt.POINT(x, y)), ctypes.byref(wt.SIZE(w, h)),
                                   self.memdc, ctypes.byref(wt.POINT(0, 0)), 0, ctypes.byref(blend), ULW_ALPHA)
        user32.ReleaseDC(None, screen)

    def _free(self):
        if self.bmp:
            gdi32.DeleteObject(self.bmp)
        if self.memdc:
            gdi32.DeleteDC(self.memdc)
        self.bmp = self.memdc = None


def _font(names, size):
    fonts = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    for n in names:
        try:
            return ImageFont.truetype(os.path.join(fonts, n), size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def _wrap(text, font, max_w):
    lines = []
    for para in text.split("\n"):
        line = ""
        for word in para.split(" "):
            trial = f"{line} {word}".strip()
            if font.getlength(trial) <= max_w or not line:
                line = trial
                while font.getlength(line) > max_w and len(line) > 1:  # one very long word
                    cut = len(line) - 1
                    while cut > 1 and font.getlength(line[:cut]) > max_w:
                        cut -= 1
                    lines.append(line[:cut])
                    line = line[cut:]
            else:
                lines.append(line)
                line = word
        lines.append(line)
    return lines


class Overlay:
    def __init__(self, root, on_click, on_close):
        self.root = root
        self.on_click = on_click
        self.on_close = on_close
        self.s = s = max(1.0, root.winfo_fpixels("1i") / 96.0)
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.geometry("1x1+-100+-100")
        self.win.bind("<Button-1>", self._clicked)
        self.win.update_idletasks()
        self.surface = LayeredSurface(lambda: int(self.win.wm_frame(), 16))
        self.win.withdraw()

        self.font = _font(["segoeui.ttf", "arial.ttf"], int(15 * s))
        self.hint_font = _font(["segoeui.ttf", "arial.ttf"], int(11 * s))
        self.orb_size = int(140 * s)
        self.orb = make_orb(self.orb_size, s)
        self.visible = False
        self.anchor = (0, 0)
        self.level = 0.0
        self.alpha = 0.0
        self.target_alpha = 0.0
        self._state = None
        self._base = None   # uint8 BGRA background (bubble), rebuilt when text changes
        self._layout = None
        self._job = None
        self._last = time.perf_counter()
        self.close_box = None

    # ---- public API --------------------------------------------------------
    def place_near_caret(self):
        pos = winapi.caret_position()
        if pos:
            self.anchor = (pos[0], pos[1] + int(4 * self.s))
        else:
            x, y = winapi.cursor_position()
            self.anchor = (x + int(12 * self.s), y + int(12 * self.s))

    def show(self, kind, text="", hint="", level=0.0):
        state = (kind, text, hint)
        self.level = level
        self.orb.set_state(kind)
        if state != self._state:
            self._state = state
            self._build_base()
        self.target_alpha = 1.0
        if not self.visible:
            self.visible = True
            self.win.deiconify()
        self._start_loop()

    def set_level(self, level):
        self.level = level

    def hide(self, fade=True):
        if not self.visible:
            return
        self.visible = False
        self.target_alpha = 0.0
        if not fade:
            self.alpha = 0.0
            self._stop()

    # ---- layout: bubble with text (static between text changes) -----------
    def _build_base(self):
        kind, text, hint = self._state
        s = self.s
        faded = kind in ("listening", "processing", "loading")
        if not text:
            text = {"listening": "Listening…", "processing": "Finishing…",
                    "loading": "Loading speech model…"}.get(kind, "")
            faded = True
        color = TEXT_ERROR if kind == "error" else (TEXT_LIVE if faded else TEXT_FINAL)

        pad_x, pad_y = int(16 * s), int(12 * s)
        max_w = int(440 * s)
        if len(text) > 160:
            max_w = int(520 * s)  # wider bubble for long dictation
        lines = _wrap(text, self.font, max_w)
        if len(lines) > 7:  # keep the bubble compact: show the latest lines
            lines = ["… " + lines[-7].lstrip()] + lines[-6:]
        asc, desc = self.font.getmetrics()
        line_h = int((asc + desc) * 1.12)
        text_w = max([self.font.getlength(l) for l in lines] + [int(150 * s)])
        hint_h, hint_w = 0, 0
        if hint:
            ha, hd = self.hint_font.getmetrics()
            hint_h = ha + hd + int(5 * s)
            hint_w = self.hint_font.getlength(hint)
        bw = int(max(text_w, hint_w) + 2 * pad_x + 20 * s)  # +20 for the close button
        bh = int(len(lines) * line_h + hint_h + 2 * pad_y)

        O = self.orb_size
        shadow = int(14 * s)
        bx = int(O * 0.5 + O * 0.2 + 4 * s)         # bubble starts just right of the orb
        orb_cy = int(max(O / 2, shadow + min(bh / 2, 28 * s)))
        by = int(orb_cy - min(bh / 2, 28 * s))
        W = bx + bw + shadow
        H = int(max(by + bh + shadow, orb_cy + O / 2))

        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        # Soft drop shadow.
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle((bx, by + 3 * s, bx + bw, by + bh + 3 * s),
                                             radius=int(16 * s), fill=(0, 0, 0, 120))
        img = Image.alpha_composite(img, sh.filter(ImageFilter.GaussianBlur(8 * s)))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((bx, by, bx + bw, by + bh), radius=int(16 * s), fill=BUBBLE, outline=BORDER,
                            width=max(1, int(s)))
        tx = bx + pad_x
        for i, line in enumerate(lines):
            d.text((tx, by + pad_y + i * line_h), line, font=self.font, fill=color)
        if hint:
            d.text((tx, by + pad_y + len(lines) * line_h + int(5 * s)), hint, font=self.hint_font, fill=HINT)
        # Close (discard) button.
        cx, cy, k = bx + bw - int(14 * s), by + int(14 * s), 3.5 * s
        w = max(1, int(1.5 * s))
        d.line((cx - k, cy - k, cx + k, cy + k), fill=HINT, width=w)
        d.line((cx - k, cy + k, cx + k, cy - k), fill=HINT, width=w)
        self.close_box = (cx - 9 * s, cy - 9 * s, cx + 9 * s, cy + 9 * s)

        a = np.asarray(img, dtype=np.float32) / 255.0
        base = np.empty_like(a)
        base[..., :3] = a[..., 2::-1] * a[..., 3:4]  # RGBA -> premultiplied BGRA
        base[..., 3] = a[..., 3]
        self._base = base
        self._layout = (W, H, int(O / 2 - O / 2), int(orb_cy - O / 2))
        self._position = self._place(W, H, orb_cy)
        self.win.geometry(f"{W}x{H}+{self._position[0]}+{self._position[1]}")

    def _place(self, W, H, orb_cy):
        ax, ay = self.anchor
        left, top, right, bottom = winapi.work_area(ax, ay)
        x = ax - int(self.orb_size * 0.5)          # orb centred under the caret
        y = ay - int(orb_cy - self.orb_size * 0.3)
        x = min(max(x, left), right - W)
        if y + H > bottom:
            y = ay - H - int(30 * self.s)          # no room below: go above the caret
        return int(x), int(max(top, y))

    # ---- animation ---------------------------------------------------------
    def _start_loop(self):
        if self._job is None:
            self._last = time.perf_counter()
            self._job = self.root.after(0, self._frame)

    def _stop(self):
        if self._job is not None:
            self.root.after_cancel(self._job)
            self._job = None
        self.win.withdraw()

    def _frame(self):
        self._job = None
        now = time.perf_counter()
        dt, self._last = now - self._last, now
        step = dt / 0.14  # fade in/out in about 140 ms
        if self.alpha < self.target_alpha:
            self.alpha = min(self.target_alpha, self.alpha + step)
        else:
            self.alpha = max(self.target_alpha, self.alpha - step)
        if self.alpha <= 0 and self.target_alpha <= 0:
            self._stop()
            return

        W, H, ox, oy = self._layout
        O = self.orb_size
        frame = self._base.copy()
        orb = self.orb.render(dt, self.level)
        region = frame[oy:oy + O, ox:ox + O]
        ob = orb[..., [2, 1, 0, 3]]
        region[:] = ob + region * (1 - ob[..., 3:4])
        np.minimum(frame[..., :3], frame[..., 3:4], out=frame[..., :3])  # keep premultiplied valid
        bgra = (frame * 255 + 0.5).astype(np.uint8)
        self.surface.present(np.ascontiguousarray(bgra), *self._position, self.alpha)
        # Wait for the next display refresh (vsync) so motion is perfectly even.
        if _dwm_flush:
            try:
                _dwm_flush()
            except Exception:
                pass
        self._job = self.root.after(1 if _dwm_flush else 15, self._frame)

    # ---- interaction -------------------------------------------------------
    def _clicked(self, e):
        if self.close_box:
            x1, y1, x2, y2 = self.close_box
            if x1 <= e.x <= x2 and y1 <= e.y <= y2:
                self.on_close()
                return
        self.on_click()
