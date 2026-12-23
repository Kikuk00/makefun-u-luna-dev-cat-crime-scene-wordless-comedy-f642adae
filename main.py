#!/usr/bin/env python3
"""THE TROPHY POSE: one proud paw on the flowerpot, coffee everywhere,
and not a single word of remorse.

One wordless comic picture: a tuxedo cat sitting proudly, chin up,
bow tie straight and a medal on its chest, one paw resting on the
overturned flowerpot like a trophy. Soil, plant, a spilled coffee
cup, plain evidence cones, striped tape and a chalk outline tell
the whole story. No captions, no lettering, no speech bubbles.

Standard-library-only illustration: hand-written rasterizer at
2048x2048 (2x supersampling), box-downscaled to 1024x1024, PNG via
zlib/struct. Deterministic, no external assets.

Composition note: with no words allowed, the pose must carry the
punchline, so the cat sits upright and centred like a portrait
sitter while the wreckage spreads low around it; the trophy paw
on the flowerpot is the visual full stop that turns a crime scene
into a victory photo.
"""

import math
import os
import struct
import zlib

S = 2
OUT = 1024
W = OUT * S


def mix(c1, c2, t):
    return tuple(int(a + (b - a) * t + 0.5) for a, b in zip(c1, c2))


def arc_pts(cx, cy, rx, ry, a0, a1, n=40):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
            for i in range(n + 1)]


def smooth_closed(pts, per=9):
    out, m = [], len(pts)
    for i in range(m):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[(i + 1) % m], pts[(i + 2) % m]
        for j in range(per):
            t = j / per
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * t
                                    + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2
                                    + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3)
                             for k in (0, 1)))
    return out


def smooth_open(pts, per=9):
    ext = [pts[0]] + list(pts) + [pts[-1]]
    out = []
    for i in range(len(ext) - 3):
        p0, p1, p2, p3 = ext[i], ext[i + 1], ext[i + 2], ext[i + 3]
        for j in range(per):
            t = j / per
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * t
                                    + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2
                                    + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3)
                             for k in (0, 1)))
    out.append(pts[-1])
    return out


class Canvas:
    def __init__(self):
        self.buf = bytearray(W * W * 3)

    def _span(self, y, x0, x1, col, alpha):
        if y < 0 or y >= W:
            return
        x0, x1 = max(0, x0), min(W - 1, x1)
        if x1 < x0:
            return
        buf, i, n = self.buf, (y * W + x0) * 3, x1 - x0 + 1
        if alpha >= 255:
            buf[i:i + n * 3] = bytes(col) * n
        else:
            a, ia = alpha, 255 - alpha
            r, g, b = col
            for _ in range(n):
                buf[i] = (r * a + buf[i] * ia) // 255
                buf[i + 1] = (g * a + buf[i + 1] * ia) // 255
                buf[i + 2] = (b * a + buf[i + 2] * ia) // 255
                i += 3

    def poly(self, pts, col, alpha=255):
        p = [(x * S, y * S) for x, y in pts]
        ys = [q[1] for q in p]
        y0, y1 = int(math.floor(min(ys))), int(math.ceil(max(ys)))
        m = len(p)
        for y in range(y0, y1 + 1):
            yc, xs = y + 0.5, []
            for i in range(m):
                x1, yy1 = p[i]
                x2, yy2 = p[(i + 1) % m]
                if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                    xs.append(x1 + (yc - yy1) * (x2 - x1) / (yy2 - yy1))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                self._span(y, int(math.ceil(xs[k])),
                           int(math.floor(xs[k + 1])), col, alpha)

    def ellipse(self, cx, cy, rx, ry, col, alpha=255, rot=0.0):
        if rot:
            a = math.radians(rot)
            ca, sa = math.cos(a), math.sin(a)
            pts = []
            for i in range(64):
                t = 2 * math.pi * i / 64
                ex, ey = rx * math.cos(t), ry * math.sin(t)
                pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
            self.poly(pts, col, alpha)
            return
        cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
        for y in range(int(cy - ry), int(cy + ry) + 1):
            dy = (y + 0.5 - cy) / ry
            if abs(dy) >= 1.0:
                continue
            dx = rx * math.sqrt(1.0 - dy * dy)
            self._span(y, int(math.ceil(cx - dx)), int(math.floor(cx + dx)),
                       col, alpha)

    def circle(self, cx, cy, r, col, alpha=255):
        self.ellipse(cx, cy, r, r, col, alpha)

    def rect(self, x0, y0, x1, y1, col, alpha=255):
        for y in range(int(y0 * S), int(y1 * S)):
            self._span(y, int(x0 * S), int(x1 * S) - 1, col, alpha)

    def rrect_pts(self, x0, y0, x1, y1, r):
        pts = []
        for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0),
                           (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
            pts += arc_pts(cx, cy, r, r, a0, a0 + 90, 10)
        return pts

    def rrect(self, x0, y0, x1, y1, r, col, alpha=255):
        self.poly(self.rrect_pts(x0, y0, x1, y1, r), col, alpha)

    def gradient_v(self, x0, y0, x1, y1, top, bot):
        iy0, iy1 = int(y0 * S), int(y1 * S)
        for iy in range(iy0, iy1):
            t = (iy - iy0) / max(1, iy1 - iy0)
            self._span(iy, int(x0 * S), int(x1 * S) - 1, mix(top, bot, t), 255)

    def stroke(self, pts, width, col, alpha=255, closed=False):
        seq = list(pts) + ([pts[0]] if closed else [])
        r = width / 2.0
        step = max(1.2, width * 0.32)
        for i in range(len(seq) - 1):
            x1, y1 = seq[i]
            x2, y2 = seq[i + 1]
            d = math.hypot(x2 - x1, y2 - y1)
            n = max(1, int(d / step))
            for j in range(n + 1):
                t = j / n
                self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, col, alpha)

    def line(self, p1, p2, width, col, alpha=255):
        self.stroke([p1, p2], width, col, alpha)

    def outline(self, pts, width, col, alpha=255):
        self.stroke(pts, width, col, alpha, closed=True)

    def ellipse_outline(self, cx, cy, rx, ry, width, col, alpha=255,
                        a0=0, a1=360):
        self.stroke(arc_pts(cx, cy, rx, ry, a0, a1, 72), width, col, alpha,
                    closed=(a1 - a0 >= 360))


# ---------------------------------------------------------------- palette
INK = (38, 34, 48)
WALL_T = (64, 138, 146)
WALL_B = (38, 102, 116)
WALL_LINE = (30, 84, 98)
FLOOR_A = (238, 226, 198)
FLOOR_B = (84, 150, 152)
RUG = (196, 70, 76)
RUG_D = (158, 48, 58)
FUR = (70, 68, 92)
FUR_D = (50, 48, 70)
FUR_L = (104, 100, 128)
CREAM = (255, 246, 230)
PINK = (248, 158, 166)
TERRA = (206, 104, 62)
TERRA_D = (166, 76, 42)
TERRA_L = (232, 142, 92)
SOIL = (92, 62, 40)
SOIL_D = (64, 40, 26)
LEAF = (72, 168, 92)
LEAF_D = (44, 128, 68)
COFFEE = (92, 50, 28)
COFFEE_L = (140, 86, 46)
COFFEE_D = (62, 32, 18)
RED = (220, 56, 62)
RED_D = (176, 36, 46)
YELLOW = (250, 200, 48)
ORANGE = (244, 124, 40)
ORANGE_D = (204, 92, 26)
GOLD = (238, 186, 70)
WHITE = (255, 252, 246)


def paw_print(cv, cx, cy, scale, rot, col, alpha=255):
    a = math.radians(rot)
    ca, sa = math.cos(a), math.sin(a)

    def place(dx, dy):
        return (cx + (dx * ca - dy * sa) * scale,
                cy + (dx * sa + dy * ca) * scale)
    p = place(0, 9)
    cv.ellipse(p[0], p[1], 16 * scale, 12.5 * scale, col, alpha, rot=rot)
    for dx, dy in ((-18, -8), (-6.5, -16), (6.5, -16), (18, -8)):
        p = place(dx, dy)
        cv.ellipse(p[0], p[1], 7 * scale, 9 * scale, col, alpha, rot=rot)


def sparkle(cv, cx, cy, r, col, alpha=255):
    cv.poly([(cx, cy - r), (cx + r * .22, cy - r * .22), (cx + r, cy),
             (cx + r * .22, cy + r * .22), (cx, cy + r),
             (cx - r * .22, cy + r * .22), (cx - r, cy),
             (cx - r * .22, cy - r * .22)], col, alpha)


def leaf(cv, cx, cy, length, width, rot, col):
    a = math.radians(rot)
    ca, sa = math.cos(a), math.sin(a)
    pts = []
    for i in range(25):
        t = i / 24
        x = (t - .5) * length
        y = -math.sin(t * math.pi) * width
        pts.append((cx + x * ca - y * sa, cy + x * sa + y * ca))
    for i in range(24, -1, -1):
        t = i / 24
        x = (t - .5) * length
        y = math.sin(t * math.pi) * width * .72
        pts.append((cx + x * ca - y * sa, cy + x * sa + y * ca))
    cv.poly(pts, col)
    tip = (cx + .5 * length * ca, cy + .5 * length * sa)
    base = (cx - .5 * length * ca, cy - .5 * length * sa)
    cv.line(base, tip, 4, mix(col, INK, .35), 170)


def flower(cv, cx, cy, r, petal, center):
    for i in range(6):
        a = math.radians(i * 60 + 18)
        cv.ellipse(cx + r * .72 * math.cos(a), cy + r * .72 * math.sin(a),
                   r * .58, r * .4, petal, rot=i * 60 + 18)
    cv.circle(cx, cy, r * .42, center)
    cv.circle(cx - r * .14, cy - r * .14, r * .13, WHITE, 200)


# ---------------------------------------------------------------- the cat
def draw_cat(cv, cx, base, s, look=(0, 10), hide_leg=None, tail_side=1):
    """Sitting front-facing tuxedo cat, chin up. Origin at the paws."""
    def X(dx):
        return cx + dx * s

    def Y(dy):
        return base + dy * s

    def E(dx, dy, rx, ry, col, alpha=255, rot=0.0):
        cv.ellipse(X(dx), Y(dy), rx * s, ry * s, col, alpha, rot)

    def P(pts, col, alpha=255):
        cv.poly([(X(x), Y(y)) for x, y in pts], col, alpha)

    def ST(pts, width, col, alpha=255, closed=False):
        cv.stroke([(X(x), Y(y)) for x, y in pts], width * s, col, alpha, closed)

    t = tail_side
    tail = smooth_open([(t * 140, -120), (t * 252, -86), (t * 288, -24),
                        (t * 212, 8), (t * 98, 4)], 10)
    ST(tail, 64, INK)
    ST(tail, 50, FUR)
    E(t * 118, 2, 34, 22, CREAM, rot=t * -8)          # white tail tip

    E(-148, -96, 98, 112, FUR, rot=14)
    E(148, -96, 98, 112, FUR, rot=-14)
    body = smooth_closed([(-150, -70), (-168, -250), (-118, -392),
                          (0, -432), (118, -392), (168, -250), (150, -70),
                          (70, -26), (-70, -26)], 10)
    P(body, FUR)
    ST(body, 9, INK, closed=True)
    E(0, -196, 100, 166, CREAM)                      # tuxedo shirt front
    for side in (-1, 1):
        for dy in (-322, -262):
            ST(smooth_open([(side * 152, dy), (side * 116, dy + 14)], 6),
               14, FUR_L, 160)

    for side in (-1, 1):
        if hide_leg == side:
            continue
        leg = cv.rrect_pts(X(side * 66) - 40 * s, Y(-268),
                           X(side * 66) + 40 * s, Y(-34), 36 * s)
        cv.poly(leg, FUR)
        cv.outline(leg, 8 * s, INK)
        E(side * 66, -26, 58, 30, CREAM)             # white socks
        cv.ellipse_outline(X(side * 66), Y(-26), 58 * s, 30 * s, 7 * s, INK)
        for dx in (-20, 0, 20):
            cv.line((X(side * 66 + dx), Y(-44)), (X(side * 66 + dx), Y(-16)),
                    5 * s, FUR_D, 190)

    for side in (-1, 1):
        ear = [(side * 92, -612), (side * 176, -700), (side * 188, -540),
                (side * 128, -496)]
        P(ear, FUR)
        ST(ear, 9, INK, closed=True)
        P([(side * 118, -590), (side * 162, -656), (side * 166, -552)], PINK)

    E(0, -520, 188, 168, FUR)
    cv.ellipse_outline(X(0), Y(-520), 188 * s, 168 * s, 9 * s, INK)
    E(-118, -452, 62, 46, FUR, rot=18)
    E(118, -452, 62, 46, FUR, rot=-18)
    E(0, -452, 116, 82, CREAM)                       # white muzzle blaze
    E(0, -566, 44, 66, CREAM)                        # blaze up the nose

    # proud eyes looking down its nose at the viewer
    for side in (-1, 1):
        E(side * 80, -548, 46, 50, WHITE)
        cv.ellipse_outline(X(side * 80), Y(-548), 46 * s, 50 * s, 7 * s, INK)
        px, py = side * 80 + look[0], -548 + look[1]
        E(px, py, 24, 28, (52, 150, 96))
        E(px, py, 14, 19, INK)
        E(px - 8, py - 12, 8, 8, WHITE)
        E(px + 9, py + 10, 4.5, 4.5, WHITE, 220)
        # level, unimpressed brows
        ST(smooth_open([(side * 124, -616), (side * 80, -626),
                        (side * 38, -614)], 8), 11, FUR_L)
        # heavy proud eyelids
        ST(smooth_open([(side * 122, -574), (side * 80, -592),
                        (side * 40, -574)], 8), 10, FUR_D)
    P([(-20, -484), (20, -484), (0, -458)], (232, 96, 110))
    ST(smooth_open([(0, -458), (0, -444)], 4), 6, INK)
    # smug little smile, one corner lifted
    ST(smooth_open([(-36, -438), (-12, -426), (14, -425), (40, -442)], 7),
       7, INK)
    E(-132, -456, 29, 16, PINK, 120, rot=-12)
    E(132, -456, 29, 16, PINK, 120, rot=12)
    for side in (-1, 1):
        for i, dy in enumerate((-474, -450, -426)):
            ST(smooth_open([(side * 78, dy), (side * 172, dy - 12 + i * 14),
                            (side * 242, dy - 18 + i * 22)], 7),
               5, (210, 214, 228), 220)


def cone(cv, x, y, s=1.0):
    """Plain evidence cone. No numbers, no lettering."""
    cv.ellipse(x, y + 8 * s, 62 * s, 13 * s, INK, 80)
    cv.rrect(x - 58 * s, y - 12 * s, x + 58 * s, y + 10 * s, 8 * s, ORANGE_D)
    body = [(x - 16 * s, y - 118 * s), (x + 16 * s, y - 118 * s),
            (x + 48 * s, y - 10 * s), (x - 48 * s, y - 10 * s)]
    cv.poly(body, ORANGE)
    cv.outline(body, 6 * s, INK)
    cv.poly([(x - 31 * s, y - 74 * s), (x + 31 * s, y - 74 * s),
             (x + 39 * s, y - 44 * s), (x - 39 * s, y - 44 * s)], WHITE)
    cv.ellipse(x, y - 118 * s, 17 * s, 8 * s, ORANGE_D)


def caution_tape(cv, p0, p1, width=62):
    """Striped tape band between two points. Stripes only, no words."""
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    d = math.hypot(dx, dy)
    nx, ny = -dy / d * width / 2, dx / d * width / 2
    band = [(p0[0] + nx, p0[1] + ny), (p1[0] + nx, p1[1] + ny),
            (p1[0] - nx, p1[1] - ny), (p0[0] - nx, p0[1] - ny)]
    cv.poly(band, YELLOW)
    ux, uy = dx / d, dy / d
    step = 92
    for i in range(int(d / step) + 1):
        bx, by = p0[0] + ux * i * step, p0[1] + uy * i * step
        stripe = [(bx + nx, by + ny), (bx + ux * 44 + nx, by + uy * 44 + ny),
                  (bx + ux * 44 - nx - ux * 30, by + uy * 44 - ny - uy * 30),
                  (bx - nx - ux * 30, by - ny - uy * 30)]
        cv.poly(stripe, INK)
    cv.outline(band, 5, INK)


def spill(cv, pts, col, light):
    blob = smooth_closed(pts, 10)
    cv.poly(blob, col)
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    inner = [(cx + (x - cx) * .66, cy + (y - cy) * .6) for x, y in pts]
    cv.poly(smooth_closed(inner, 10), light, 150)
    cv.ellipse(cx - 34, cy - 14, 76, 17, WHITE, 65, rot=-8)


# ---------------------------------------------------------------- scene
def draw_room(cv):
    cv.gradient_v(0, 0, 1024, 648, WALL_T, WALL_B)
    for x in range(86, 1024, 172):
        cv.line((x, 0), (x, 648), 4, WALL_LINE, 110)
    cv.rect(0, 600, 1024, 648, WALL_LINE)
    cv.rect(0, 600, 1024, 612, mix(WALL_LINE, WHITE, .25))
    # window, top left, daylight
    cv.rrect(56, 64, 330, 372, 16, CREAM)
    cv.gradient_v(78, 86, 308, 350, (150, 212, 240), (220, 244, 250))
    cv.circle(140, 146, 36, (252, 208, 76))
    for cx, cy, r in ((232, 160, 30), (268, 148, 36), (214, 282, 24),
                      (250, 272, 30)):
        cv.ellipse(cx, cy, r * 1.5, r * .6, WHITE, 235)
    cv.line((193, 86), (193, 350), 11, CREAM)
    cv.line((78, 218), (308, 218), 11, CREAM)
    cv.outline(cv.rrect_pts(56, 64, 330, 372, 16), 8, INK)
    cv.rrect(44, 372, 342, 394, 8, CREAM)
    # a small potted plant on the sill: the next victim
    cv.poly([(262, 372), (322, 372), (312, 322), (272, 322)], TERRA)
    leaf(cv, 292, 296, 92, 26, -64, LEAF)
    leaf(cv, 268, 304, 76, 22, -118, LEAF_D)
    leaf(cv, 318, 304, 76, 22, -16, LEAF)
    # framed paw portrait, top right
    cv.rrect(806, 70, 968, 252, 12, GOLD)
    cv.rect(822, 86, 952, 236, CREAM)
    paw_print(cv, 887, 166, 2.3, 0, FUR)
    # checker floor
    cv.rect(0, 648, 1024, 1024, FLOOR_A)
    rows = [(648, 706, 128), (706, 782, 146), (782, 876, 170),
            (876, 1024, 204)]
    for ri, (y0, y1, wdt) in enumerate(rows):
        x = -wdt if ri % 2 else 0
        while x < 1024:
            if (int(x / wdt) + ri) % 2 == 0:
                cv.poly([(x, y0), (x + wdt, y0), (x + wdt + 22, y1),
                         (x - 22, y1)], FLOOR_B, 190)
            x += wdt
    # round rug under the crime scene
    cv.ellipse(500, 884, 478, 132, RUG)
    cv.ellipse_outline(500, 884, 478, 132, 8, RUG_D)
    cv.ellipse_outline(500, 884, 408, 104, 10, GOLD, 200)
    cv.ellipse_outline(500, 884, 322, 76, 7, CREAM, 170)
    # striped tape across the top corners, behind the cat
    caution_tape(cv, (-30, 486), (548, 388))
    caution_tape(cv, (596, 316), (1054, 404))


def draw_pot(cv):
    # plant sprawling out of the mouth, to the left
    stems = [([(336, 796), (252, 742), (168, 756)], LEAF_D),
             ([(336, 812), (238, 824), (140, 806)], LEAF_D),
             ([(340, 780), (276, 688), (196, 648)], LEAF_D),
             ([(344, 830), (272, 884), (186, 896)], LEAF_D)]
    for pts, col in stems:
        cv.stroke(smooth_open(pts, 10), 13, col)
    leaf(cv, 150, 742, 150, 42, 168, LEAF)
    leaf(cv, 128, 812, 140, 40, 196, LEAF_D)
    leaf(cv, 196, 636, 138, 40, -142, LEAF)
    leaf(cv, 258, 700, 118, 34, -96, LEAF_D)
    leaf(cv, 176, 902, 128, 36, 158, LEAF)
    leaf(cv, 286, 862, 104, 30, 122, LEAF_D)
    flower(cv, 118, 700, 40, (246, 140, 176), YELLOW)
    flower(cv, 222, 612, 34, (250, 170, 196), YELLOW)
    flower(cv, 108, 862, 34, (246, 140, 176), YELLOW)
    leaf(cv, 300, 648, 126, 38, -112, LEAF)
    leaf(cv, 238, 770, 118, 34, 178, LEAF_D)
    # pot body lying on its side, mouth left, base toward the cat:
    # a clear terracotta trapezoid, wide rim tapering to a narrow base
    body = smooth_closed([(318, 700), (452, 730), (528, 776), (528, 848),
                          (448, 896), (318, 912)], 10)
    cv.poly(body, TERRA)
    cv.outline(body, 9, INK)
    # horizontal throwing bands so it reads as a clay pot, not a bin
    for x0, y0, x1, y1 in ((338, 748, 512, 792), (338, 868, 512, 838)):
        cv.stroke(smooth_open([(x0, y0), ((x0 + x1) / 2, (y0 + y1) / 2 + 12),
                               (x1, y1)], 8), 9, TERRA_D, 190)
    cv.ellipse(528, 812, 28, 70, TERRA_D)            # base
    cv.ellipse_outline(528, 812, 28, 70, 7, INK)
    cv.ellipse(322, 806, 46, 118, TERRA_L)           # thick rolled rim
    cv.ellipse_outline(322, 806, 46, 118, 8, INK)
    cv.ellipse(322, 806, 30, 96, SOIL_D)             # soil at the mouth
    cv.ellipse(316, 764, 17, 42, SOIL, 220)
    cv.ellipse(330, 846, 14, 30, SOIL, 180)
    cv.stroke(smooth_open([(404, 738), (436, 798), (422, 858)], 8),
              6, TERRA_D, 200)                       # crack
    cv.stroke(smooth_open([(436, 798), (484, 822)], 5), 5, TERRA_D, 200)
    cv.stroke(smooth_open([(368, 722), (458, 744), (512, 782)], 8),
              15, WHITE, 90)                         # glaze highlight


def draw_cup(cv):
    # spilled coffee cup, foreground left, mouth to the right
    cv.ellipse_outline(150, 884, 62, 40, 24, RED_D, a0=110, a1=330)
    body = smooth_closed([(132, 848), (224, 838), (282, 862), (282, 928),
                          (218, 956), (136, 946)], 10)
    cv.poly(body, RED)
    cv.outline(body, 8, INK)
    cv.ellipse(136, 897, 22, 50, RED_D)
    cv.ellipse_outline(136, 897, 22, 50, 6, INK)
    cv.ellipse(282, 895, 30, 56, (250, 214, 200))
    cv.ellipse(282, 895, 21, 44, COFFEE_D)
    cv.ellipse_outline(282, 895, 30, 56, 7, INK)
    paw_print(cv, 208, 896, 1.35, 90, WHITE, 235)
    cv.stroke(smooth_open([(304, 922), (344, 946), (384, 958)], 8),
              17, COFFEE)


def draw_scene(cv):
    draw_room(cv)
    # soil spill and coffee spill, merging into one glorious mess
    spill(cv, [(330, 884), (470, 862), (566, 902), (540, 966), (392, 990),
               (262, 962), (238, 908)], SOIL, SOIL_D)
    spill(cv, [(292, 934), (430, 922), (540, 956), (512, 1010), (330, 1018),
               (248, 982)], COFFEE, COFFEE_L)
    for cx, cy, r in ((206, 934, 13), (596, 940, 11), (150, 972, 10),
                      (640, 986, 13)):
        cv.circle(cx, cy, r, SOIL_D)
    # chalk outline around pot, cup and spills, boldly dashed
    for a0 in range(0, 360, 26):
        pts = []
        for i in range(13):
            a = math.radians(a0 + 16 * i / 12)
            pts.append((372 + 348 * math.cos(a), 856 + 150 * math.sin(a)))
        cv.stroke(pts, 12, WHITE, 235)
    # paw-print trail from the mess to the cat
    paw_print(cv, 596, 934, 1.2, 64, SOIL_D, 235)
    paw_print(cv, 656, 972, 1.2, 84, COFFEE_D, 235)
    paw_print(cv, 716, 932, 1.15, 58, SOIL_D, 225)

    draw_pot(cv)
    draw_cup(cv)
    cone(cv, 128, 730, 1.05)
    cone(cv, 966, 796, 1.15)
    cone(cv, 612, 1012, 0.88)

    cv.ellipse(700, 958, 258, 34, INK, 80)           # cat shadow
    draw_cat(cv, 695, 950, 1.0, look=(0, 11), hide_leg=-1, tail_side=1)
    # bow tie, perfectly straight
    for side in (-1, 1):
        tri = [(695, 596), (695 + side * 74, 562), (695 + side * 74, 630)]
        cv.poly(tri, RED)
        cv.outline(tri, 7, INK)
        cv.line((695 + side * 12, 596), (695 + side * 62, 584), 6, RED_D, 200)
    cv.circle(695, 596, 19, RED_D)
    cv.circle(695, 596, 19, INK, 0)
    cv.ellipse_outline(695, 596, 19, 19, 6, INK)
    # winner's medal on the chest
    cv.poly([(664, 618), (692, 618), (700, 692), (676, 692)], (64, 110, 200))
    cv.poly([(698, 618), (726, 618), (714, 692), (690, 692)], RED)
    cv.circle(695, 726, 44, GOLD)
    cv.ellipse_outline(695, 726, 44, 44, 7, mix(GOLD, INK, .45))
    cv.ellipse_outline(695, 726, 34, 34, 4, mix(GOLD, WHITE, .5), 220)
    paw_print(cv, 695, 728, 1.15, 0, mix(GOLD, INK, .4))
    # a leaf stuck on the head and soil on one cheek: caught, unbothered
    leaf(cv, 618, 282, 118, 34, -38, LEAF)
    paw_print(cv, 828, 516, .85, 34, SOIL, 205)

    # trophy paw resting on the overturned pot
    arm = smooth_open([(566, 692), (528, 716), (512, 748)], 10)
    cv.stroke(arm, 78, INK)
    cv.stroke(arm, 64, FUR)
    cv.ellipse(508, 762, 52, 38, CREAM, rot=18)
    cv.ellipse_outline(508, 762, 52, 38, 7, INK)
    for dx in (-24, 0, 24):
        cv.line((508 + dx, 742), (512 + dx, 776), 5, FUR_D, 190)
    paw_print(cv, 508, 758, .85, 96, SOIL, 215)      # soil on the paw

    for cx, cy, r in ((452, 300, 16), (540, 196, 12), (920, 330, 14)):
        sparkle(cv, cx, cy, r, (252, 224, 130), 230)


def downscale(buf):
    out = bytearray(OUT * OUT * 3)
    stride = W * 3
    o = 0
    for y in range(OUT):
        row0 = (2 * y) * stride
        row1 = row0 + stride
        for x in range(OUT):
            i, j = row0 + x * 6, row1 + x * 6
            out[o] = (buf[i] + buf[i + 3] + buf[j] + buf[j + 3] + 2) >> 2
            out[o + 1] = (buf[i + 1] + buf[i + 4] + buf[j + 1] + buf[j + 4] + 2) >> 2
            out[o + 2] = (buf[i + 2] + buf[i + 5] + buf[j + 2] + buf[j + 5] + 2) >> 2
            o += 3
    return out


def write_png(path, rgb):
    raw = bytearray()
    stride = OUT * 3
    for y in range(OUT):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", OUT, OUT, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)


def main():
    cv = Canvas()
    draw_scene(cv)
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR")
    path = os.path.join(out_dir, "entry.png") if out_dir else "/output/entry.png"
    write_png(path, downscale(cv.buf))


if __name__ == "__main__":
    main()
