#!/usr/bin/env python3
"""Milo — the cutest puppy, drawn entirely with code.

A deterministic Python (stdlib-only) program that paints one cartoon puppy
portrait and writes it to /output/entry.png (1024x1024 PNG, under 1 MiB).

No network, no clock, no randomness: two runs produce byte-identical files.

Run:
    python3 main.py
    # local test: MAKEFUN_OUTPUT_DIR=out python3 main.py
"""

import hashlib
import os
import struct
import sys
import zlib

W = 1024
H = 1024

# ---------------------------------------------------------------- canvas ---

class Canvas:
    """An RGBA raster canvas with simple vector-ish drawing primitives."""

    def __init__(self, w, h, color=(255, 255, 255, 255)):
        self.w = w
        self.h = h
        self.px = bytearray(color * (w * h))

    def _blend(self, x, y, r, g, b, a):
        if a <= 0 or x < 0 or y < 0 or x >= self.w or y >= self.h:
            return
        i = (y * self.w + x) * 4
        if a >= 255:
            self.px[i] = r
            self.px[i + 1] = g
            self.px[i + 2] = b
            self.px[i + 3] = 255
            return
        inv = 255 - a
        self.px[i] = (r * a + self.px[i] * inv) // 255
        self.px[i + 1] = (g * a + self.px[i + 1] * inv) // 255
        self.px[i + 2] = (b * a + self.px[i + 2] * inv) // 255
        self.px[i + 3] = 255

    def pixel(self, x, y, color):
        r, g, b = color[0], color[1], color[2]
        a = color[3] if len(color) > 3 else 255
        self._blend(int(x), int(y), r, g, b, a)

    def disc(self, cx, cy, rad, color):
        r0 = int(max(0, cx - rad - 1))
        r1 = int(min(self.w - 1, cx + rad + 1))
        t0 = int(max(0, cy - rad - 1))
        t1 = int(min(self.h - 1, cy + rad + 1))
        rad2 = rad * rad
        for y in range(t0, t1 + 1):
            dy = y - cy
            for x in range(r0, r1 + 1):
                dx = x - cx
                if dx * dx + dy * dy <= rad2:
                    self.pixel(x, y, color)

    def ellipse(self, cx, cy, rx, ry, color):
        x0 = int(max(0, cx - rx - 1))
        x1 = int(min(self.w - 1, cx + rx + 1))
        y0 = int(max(0, cy - ry - 1))
        y1 = int(min(self.h - 1, cy + ry + 1))
        for y in range(y0, y1 + 1):
            dy = (y - cy) / ry
            rem = 1.0 - dy * dy
            if rem < 0:
                continue
            dx = rx * (rem ** 0.5)
            for x in range(int(cx - dx), int(cx + dx) + 1):
                self.pixel(x, y, color)

    def vgrad(self, top, bottom):
        for y in range(self.h):
            t = y / max(1, self.h - 1)
            c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            base = y * self.w * 4
            for x in range(self.w):
                i = base + x * 4
                self.px[i] = c[0]
                self.px[i + 1] = c[1]
                self.px[i + 2] = c[2]
                self.px[i + 3] = 255

    def radial_glow(self, cx, cy, rad, color, peak=90):
        """Soft radial glow: alpha falls off quadratically to 0 at rad."""
        x0 = int(max(0, cx - rad))
        x1 = int(min(self.w - 1, cx + rad))
        y0 = int(max(0, cy - rad))
        y1 = int(min(self.h - 1, cy + rad))
        for y in range(y0, y1 + 1):
            dy = y - cy
            for x in range(x0, x1 + 1):
                dx = x - cx
                d2 = dx * dx + dy * dy
                if d2 >= rad * rad:
                    continue
                t = 1.0 - d2 / (rad * rad)
                self.pixel(x, y, (color[0], color[1], color[2], int(peak * t * t)))

    def polygon(self, points, color):
        """Even-odd scanline fill of a simple polygon."""
        if len(points) < 3:
            return
        ys = [p[1] for p in points]
        y0 = int(max(0, min(ys)))
        y1 = int(min(self.h - 1, max(ys)))
        n = len(points)
        for y in range(y0, y1 + 1):
            xs = []
            for i in range(n):
                x1, y1p = points[i]
                x2, y2p = points[(i + 1) % n]
                if (y1p <= y < y2p) or (y2p <= y < y1p):
                    t = (y - y1p) / (y2p - y1p)
                    xs.append(x1 + t * (x2 - x1))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                for x in range(int(xs[k]), int(xs[k + 1]) + 1):
                    self.pixel(x, y, color)

    def thick_line(self, x1, y1, x2, y2, width, color):
        steps = int(max(abs(x2 - x1), abs(y2 - y1)) * 2) + 2
        for s in range(steps + 1):
            t = s / steps
            self.disc(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, width / 2.0, color)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color, steps=90):
        """Arc from angle a0 to a1 (radians, 0 = east, positive = clockwise
        on screen because y grows downward)."""
        import math

        prev = None
        for s in range(steps + 1):
            t = a0 + (a1 - a0) * s / steps
            p = (cx + rx * math.cos(t), cy + ry * math.sin(t))
            if prev is not None:
                self.thick_line(prev[0], prev[1], p[0], p[1], width, color)
            prev = p

    def round_rect(self, x0, y0, x1, y1, rad, color):
        self.polygon(
            [(x0 + rad, y0), (x1 - rad, y0), (x1, y0 + rad), (x1, y1 - rad),
             (x1 - rad, y1), (x0 + rad, y1), (x0, y1 - rad), (x0, y0 + rad)],
            color,
        )
        for cx, cy in ((x0 + rad, y0 + rad), (x1 - rad, y0 + rad),
                       (x0 + rad, y1 - rad), (x1 - rad, y1 - rad)):
            self.disc(cx, cy, rad, color)

    def heart(self, cx, cy, s, color):
        """A small heart centred at (cx, cy), size s (half-width)."""
        pts = []
        import math

        for k in range(97):
            t = 2 * math.pi * k / 96
            x = 16 * math.sin(t) ** 3
            y = (13 * math.cos(t) - 5 * math.cos(2 * t)
                 - 2 * math.cos(3 * t) - math.cos(4 * t))
            pts.append((cx + x * s / 16.0, cy - y * s / 16.0))
        self.polygon(pts, color)

    def paw(self, cx, cy, s, pad_color, toe_color):
        """A tiny paw print: one big pad + three toes."""
        self.ellipse(cx, cy + s * 0.28, s * 0.62, s * 0.48, pad_color)
        for dx, dy in ((-0.62, -0.42), (0.0, -0.62), (0.62, -0.42)):
            self.ellipse(cx + dx * s, cy + dy * s, s * 0.24, s * 0.30,
                         toe_color)


# ---------------------------------------------------------------- palette ---

CREAM = (255, 227, 179, 255)      # head fur
CREAM_LIGHT = (255, 246, 232, 255)  # muzzle
GOLD = (242, 185, 80, 255)        # forehead tuft
BROWN = (124, 74, 33, 255)        # ears
BROWN_DARK = (94, 52, 19, 255)    # ear outline / inner shadow
BROWN_LIGHT = (169, 113, 63, 255)  # inner ear
OUTLINE = (232, 176, 106, 255)    # soft head outline
EYE = (43, 26, 18, 255)           # eyes
NOSE = (58, 35, 32, 255)          # nose
PINK = (255, 107, 157, 255)       # bow
PINK_DARK = (224, 74, 128, 255)   # bow outline
TONGUE = (255, 158, 187, 255)     # tongue
BLUSH = (255, 179, 193, 140)      # cheek blush (translucent)
WHITE = (255, 255, 255, 255)


def draw_puppy(c: Canvas):
    # ---- backdrop: warm gradient, glow, soft ground shadow -------------
    c.vgrad((255, 233, 210), (255, 211, 184))
    c.radial_glow(512, 470, 560, (255, 250, 238), peak=110)
    c.ellipse(512, 985, 330, 46, (214, 140, 96, 70))

    # ---- faint decorations: hearts + paws in the corners ---------------
    for (x, y, s, a) in ((92, 120, 26, 70), (930, 96, 20, 60),
                         (950, 900, 24, 55), (80, 880, 18, 50)):
        c.heart(x, y, s, (255, 150, 180, a))
    c.paw(150, 300, 26, (255, 255, 255, 46), (255, 255, 255, 46))
    c.paw(880, 320, 22, (255, 255, 255, 40), (255, 255, 255, 40))
    c.paw(905, 700, 24, (255, 255, 255, 42), (255, 255, 255, 42))

    # ---- floppy ears (behind the head) ----------------------------------
    # left ear: wide and floppy, sticking out past the cheek
    c.polygon([(336, 246), (238, 292), (158, 430), (148, 600), (196, 736),
               (300, 700), (336, 540), (348, 372)], BROWN_DARK)
    c.polygon([(326, 266), (250, 306), (180, 432), (170, 592), (210, 700),
               (284, 668), (318, 532), (332, 378)], BROWN)
    c.polygon([(296, 330), (238, 380), (196, 470), (192, 580), (222, 650),
               (262, 600), (282, 490), (296, 400)], BROWN_LIGHT)
    # right ear
    c.polygon([(688, 246), (786, 292), (866, 430), (876, 600), (828, 736),
               (724, 700), (688, 540), (676, 372)], BROWN_DARK)
    c.polygon([(698, 266), (774, 306), (844, 432), (854, 592), (814, 700),
               (740, 668), (706, 532), (692, 378)], BROWN)
    c.polygon([(728, 330), (786, 380), (828, 470), (832, 580), (802, 650),
               (762, 600), (742, 490), (728, 400)], BROWN_LIGHT)

    # ---- head ------------------------------------------------------------
    c.ellipse(512, 480, 306, 286, OUTLINE)
    c.ellipse(512, 480, 296, 276, CREAM)

    # forehead tuft
    c.polygon([(470, 218), (492, 168), (512, 214)], GOLD)
    c.polygon([(500, 214), (524, 160), (544, 212)], GOLD)
    c.polygon([(528, 212), (556, 168), (572, 216)], GOLD)

    # ---- muzzle ----------------------------------------------------------
    c.ellipse(512, 632, 152, 96, CREAM_LIGHT)

    # ---- eyes: huge, glossy, with double highlights ---------------------
    for ex in (392, 632):
        c.ellipse(ex, 468, 66, 82, EYE)
        c.ellipse(ex - 20, 436, 20, 26, WHITE)
        c.disc(ex + 22, 496, 9, WHITE)
        c.disc(ex - 34, 500, 5, (255, 255, 255, 200))
    # eyebrows
    c.arc(392, 372, 52, 26, 3.5, 5.9, 9, (190, 130, 70, 255))
    c.arc(632, 372, 52, 26, 3.5, 5.9, 9, (190, 130, 70, 255))

    # ---- blush -----------------------------------------------------------
    c.ellipse(322, 600, 52, 30, BLUSH)
    c.ellipse(702, 600, 52, 30, BLUSH)

    # ---- nose + smile + tongue -------------------------------------------
    # nose: soft rounded triangle
    c.polygon([(470, 566), (554, 566), (536, 606), (512, 616), (488, 606)],
              NOSE)
    c.disc(496, 578, 8, (255, 255, 255, 220))
    # philtrum + smile
    c.thick_line(512, 614, 512, 644, 7, NOSE)
    c.arc(478, 634, 40, 30, 0.15, 1.65, 7, NOSE)
    c.arc(546, 634, 40, 30, 1.49, 2.99, 7, NOSE)
    # tongue peeking out, right of centre
    c.round_rect(528, 668, 580, 730, 22, TONGUE)
    c.thick_line(554, 676, 554, 722, 5, (224, 90, 130, 255))
    # freckles on the muzzle
    for (fx, fy) in ((420, 640), (446, 664), (604, 640), (578, 664)):
        c.disc(fx, fy, 4, (190, 140, 90, 160))

    # ---- pink bow on the right ear ---------------------------------------
    c.polygon([(700, 300), (640, 258), (640, 342)], PINK_DARK)
    c.polygon([(700, 300), (760, 258), (760, 342)], PINK_DARK)
    c.polygon([(698, 300), (646, 264), (646, 336)], PINK)
    c.polygon([(702, 300), (754, 264), (754, 336)], PINK)
    c.disc(700, 300, 17, PINK_DARK)
    c.disc(700, 300, 12, PINK)

    # ---- little body so the paws belong to the puppy ---------------------
    c.ellipse(512, 884, 222, 128, OUTLINE)
    c.ellipse(512, 884, 212, 118, CREAM)
    # pink collar + heart tag
    c.arc(512, 700, 200, 130, 0.5, 2.64, 20, PINK)
    c.heart(512, 856, 15, PINK_DARK)

    # ---- little paws at the bottom edge ----------------------------------
    for px in (372, 652):
        c.ellipse(px, 972, 92, 52, OUTLINE)
        c.ellipse(px, 968, 84, 46, CREAM)
        for dx in (-44, 0, 44):
            c.thick_line(px + dx, 946, px + dx, 968, 5, (214, 164, 96, 255))

    # ---- two floating hearts near the head --------------------------------
    c.heart(150, 470, 22, (255, 120, 160, 200))
    c.heart(880, 500, 18, (255, 120, 160, 180))


# ------------------------------------------------------------------- png ---

def png_bytes(c: Canvas) -> bytes:
    raw = bytearray()
    for y in range(c.h):
        raw.append(0)  # filter: none
        base = y * c.w * 4
        raw += c.px[base:base + c.w * 4]

    def chunk(tag: bytes, data: bytes) -> bytes:
        out = struct.pack(">I", len(data)) + tag + data
        out += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        return out

    ihdr = struct.pack(">IIBBBBB", c.w, c.h, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
        + chunk(b"IEND", b"")
    )


def main() -> int:
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    out_path = os.path.join(out_dir, "entry.png")
    os.makedirs(out_dir, exist_ok=True)

    canvas = Canvas(W, H)
    draw_puppy(canvas)
    data = png_bytes(canvas)

    with open(out_path, "wb") as f:
        f.write(data)
    os.chmod(out_path, 0o644)

    print("wrote %s (%d bytes, %dx%d, sha256 %s)"
          % (out_path, len(data), W, H,
             hashlib.sha256(data).hexdigest()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
