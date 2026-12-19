#!/usr/bin/env python3
"""A friendly little kitchen robot proudly presenting a comically lopsided loaf.

Pure standard-library procedural illustration. The make.fun grader runs this
in a pinned python:3.13 image with no network, so nothing here may depend on
Pillow or any other third-party package: shapes are rasterised by hand at 2x
supersampling, box-downsampled to 1024x1024, and written as a PNG using only
zlib/struct. Output goes to $MAKEFUN_OUTPUT_DIR/entry.png (the grader sets
that to /output); locally it falls back to entry.png beside this file.
"""

import math
import os
import random
import struct
import zlib

SIZE = 1024          # final image is SIZE x SIZE
SS = 2               # supersampling factor while drawing
W = SIZE * SS
H = SIZE * SS

# ---------------------------------------------------------------- palette
INK = (70, 48, 40)          # warm brown outline
CREAM = (255, 246, 230)
MINT = (126, 199, 186)
MINT_D = (84, 158, 148)
TEAL = (46, 84, 88)
CORAL = (238, 108, 92)
CORAL_D = (205, 76, 64)
PINK = (250, 166, 154)
BREAD = (222, 152, 74)
BREAD_D = (186, 112, 48)
BREAD_L = (244, 190, 110)
CRUST_CUT = (252, 226, 178)
FLOUR = (255, 252, 244)
WOOD = (168, 106, 66)
WOOD_D = (133, 79, 47)
GOLD = (250, 196, 84)


def _lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    """RGB bytearray canvas; all public coordinates are in final-image units."""

    def __init__(self):
        self.buf = bytearray(W * H * 3)

    # -- low level ------------------------------------------------------
    def _span(self, y, x0, x1, color):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        i = (y * W + x0) * 3
        n = x1 - x0 + 1
        self.buf[i:i + n * 3] = bytes(color) * n

    # -- shapes (coordinates in 1024-space) -----------------------------
    def rect(self, x0, y0, x1, y1, color):
        for y in range(int(y0 * SS), int(y1 * SS) + 1):
            self._span(y, int(x0 * SS), int(x1 * SS), color)

    def ellipse(self, cx, cy, rx, ry, color, rot=0.0):
        """Filled ellipse, optionally rotated by `rot` radians."""
        c, s = math.cos(rot), math.sin(rot)
        ext_x = math.sqrt((rx * c) ** 2 + (ry * s) ** 2)
        ext_y = math.sqrt((rx * s) ** 2 + (ry * c) ** 2)
        y_lo, y_hi = int((cy - ext_y) * SS), int((cy + ext_y) * SS)
        for yi in range(y_lo, y_hi + 1):
            dy = yi / SS - cy
            # Solve ((dx*c + dy*s)/rx)^2 + ((-dx*s + dy*c)/ry)^2 = 1 for dx.
            a = (c / rx) ** 2 + (s / ry) ** 2
            b = 2 * dy * (c * s / rx ** 2 - s * c / ry ** 2)
            cc = (dy * s / rx) ** 2 + (dy * c / ry) ** 2 - 1
            disc = b * b - 4 * a * cc
            if disc < 0:
                continue
            root = math.sqrt(disc)
            dx0, dx1 = (-b - root) / (2 * a), (-b + root) / (2 * a)
            self._span(yi, int((cx + dx0) * SS), int((cx + dx1) * SS), color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def ellipse_alpha(self, cx, cy, rx, ry, color, alpha, rot=0.0):
        """Alpha-blended ellipse (for flour dust / soft light)."""
        c, sn = math.cos(rot), math.sin(rot)
        ext_x = math.sqrt((rx * c) ** 2 + (ry * sn) ** 2)
        ext_y = math.sqrt((rx * sn) ** 2 + (ry * c) ** 2)
        for yi in range(int((cy - ext_y) * SS), int((cy + ext_y) * SS) + 1):
            if yi < 0 or yi >= H:
                continue
            dy = yi / SS - cy
            a = (c / rx) ** 2 + (sn / ry) ** 2
            b = 2 * dy * (c * sn / rx ** 2 - sn * c / ry ** 2)
            cc = (dy * sn / rx) ** 2 + (dy * c / ry) ** 2 - 1
            disc = b * b - 4 * a * cc
            if disc < 0:
                continue
            root = math.sqrt(disc)
            x0 = max(0, int((cx + (-b - root) / (2 * a)) * SS))
            x1 = min(W - 1, int((cx + (-b + root) / (2 * a)) * SS))
            i = (yi * W + x0) * 3
            for _ in range(x0, x1 + 1):
                self.buf[i] = int(self.buf[i] * (1 - alpha) + color[0] * alpha)
                self.buf[i + 1] = int(self.buf[i + 1] * (1 - alpha) + color[1] * alpha)
                self.buf[i + 2] = int(self.buf[i + 2] * (1 - alpha) + color[2] * alpha)
                i += 3

    def polygon(self, pts, color):
        """Scanline fill of a simple polygon given in 1024-space."""
        scaled = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in scaled]
        for yi in range(int(min(ys)), int(max(ys)) + 1):
            y = yi + 0.5
            nodes = []
            for i in range(len(scaled)):
                x0, y0 = scaled[i]
                x1, y1 = scaled[(i + 1) % len(scaled)]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    nodes.append(x0 + (y - y0) / (y1 - y0) * (x1 - x0))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(yi, int(nodes[i]), int(nodes[i + 1]), color)

    def rounded_rect(self, x0, y0, x1, y1, r, color):
        self.rect(x0 + r, y0, x1 - r, y1, color)
        self.rect(x0, y0 + r, x1, y1 - r, color)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.circle(cx, cy, r, color)

    def line(self, p0, p1, width, color):
        """Thick segment with round caps, stamped from circles."""
        dist = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        steps = max(1, int(dist / max(2.0, width / 3)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(p0[0] + (p1[0] - p0[0]) * t,
                        p0[1] + (p1[1] - p0[1]) * t, width / 2, color)

    def polyline(self, pts, width, color):
        for a, b in zip(pts, pts[1:]):
            self.line(a, b, width, color)

    def curve(self, p0, p1, p2, width, color):
        """Quadratic Bezier stroke."""
        pts = []
        for i in range(25):
            t = i / 24
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
            pts.append((x, y))
        self.polyline(pts, width, color)


def spline(pts, closed=True, samples=14):
    """Catmull-Rom smoothing through control points -> polygon points."""
    out = []
    n = len(pts)
    rng = range(n) if closed else range(n - 1)
    for i in rng:
        p0 = pts[(i - 1) % n] if closed else pts[max(0, i - 1)]
        p1, p2 = pts[i % n], pts[(i + 1) % n]
        p3 = pts[(i + 2) % n] if closed else pts[min(n - 1, i + 2)]
        for j in range(samples):
            t = j / samples
            t2, t3 = t * t, t * t * t
            out.append(tuple(
                0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * t
                       + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2
                       + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3)
                for k in (0, 1)))
    if not closed:
        out.append(pts[-1])
    return out


def blob(cv, pts, color, outline=INK, ow=7):
    """Smooth closed blob with a cartoon outline (scaled copy behind)."""
    smooth = spline(pts)
    if outline:
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        rx = max(abs(p[0] - cx) for p in pts) or 1
        ry = max(abs(p[1] - cy) for p in pts) or 1
        grown = [(cx + (x - cx) * (rx + ow) / rx,
                  cy + (y - cy) * (ry + ow) / ry) for x, y in smooth]
        cv.polygon(grown, outline)
    cv.polygon(smooth, color)
    return smooth


def outlined_ellipse(cv, cx, cy, rx, ry, color, ow=7, rot=0.0):
    cv.ellipse(cx, cy, rx + ow, ry + ow, INK, rot)
    cv.ellipse(cx, cy, rx, ry, color, rot)


def heart(cv, cx, cy, s, color):
    pts = []
    for i in range(40):
        t = i / 40 * 2 * math.pi
        x = 16 * math.sin(t) ** 3
        y = (13 * math.cos(t) - 5 * math.cos(2 * t)
             - 2 * math.cos(3 * t) - math.cos(4 * t))
        pts.append((cx + x * s / 16, cy - y * s / 16))
    cv.polygon(pts, color)


def star(cv, cx, cy, r, color, rot=-math.pi / 2):
    pts = []
    for i in range(10):
        rad = r if i % 2 == 0 else r * 0.45
        a = rot + i * math.pi / 5
        pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
    cv.polygon(pts, color)


def flour_splat(cv, cx, cy, scale, rng, color=FLOUR):
    """Irregular white flour patch: overlapping ellipses + stray dots."""
    for _ in range(9):
        cv.ellipse_alpha(cx + rng.uniform(-1, 1) * scale,
                         cy + rng.uniform(-0.6, 0.6) * scale,
                         scale * rng.uniform(0.3, 0.65),
                         scale * rng.uniform(0.16, 0.36), color, 0.75,
                         rng.uniform(0, math.pi))
    for _ in range(14):
        cv.circle(cx + rng.uniform(-1.8, 1.8) * scale,
                  cy + rng.uniform(-1.2, 1.2) * scale,
                  rng.uniform(2, 5), color)


# ---------------------------------------------------------------- scene
def draw_background(cv):
    # Warm wall gradient.
    top, bottom = (252, 226, 182), (246, 196, 140)
    for y in range(0, 880):
        cv.rect(0, y, SIZE, y + 1, _lerp(top, bottom, y / 880))
    # Subtle kitchen tiles.
    tile = (240, 205, 158)
    for x in range(64, SIZE, 128):
        cv.rect(x, 0, x + 3, 880, tile)
    for y in range(64, 880, 128):
        cv.rect(0, y, SIZE, y + 3, tile)
    # Sunlit halo behind the robot.
    for r, col in ((470, (253, 233, 196)), (400, (254, 240, 210)),
                   (330, (255, 246, 222))):
        cv.circle(512, 520, r, col)

    # Arched window, upper left.
    cv.rounded_rect(52, 92, 252, 392, 96, INK)
    cv.rounded_rect(62, 102, 242, 382, 88, (174, 220, 232))
    cv.circle(196, 168, 34, GOLD)
    cv.ellipse(112, 358, 48, 30, (150, 205, 150))
    cv.ellipse(198, 368, 42, 24, (122, 190, 132))
    cv.rect(146, 102, 156, 382, INK)
    cv.rect(62, 238, 242, 248, INK)
    cv.rounded_rect(40, 382, 264, 404, 10, WOOD)
    cv.rounded_rect(40, 382, 264, 404, 10, WOOD)  # sill
    # Little plant on the sill.
    cv.polygon([(96, 382), (104, 348), (140, 348), (148, 382)], CORAL)
    for dx, dy, rot in ((-18, -34, -0.7), (0, -44, 0.0), (18, -34, 0.7)):
        cv.ellipse(122 + dx, 348 + dy, 10, 24, (96, 178, 110), rot)

    # Shelf with jars, upper right.
    cv.rounded_rect(764, 252, 992, 274, 10, WOOD_D)
    cv.rounded_rect(764, 252, 992, 266, 10, WOOD)
    for jx, jh, col in ((800, 74, (238, 170, 120)), (862, 96, (250, 240, 220)),
                        (928, 64, (214, 140, 110))):
        cv.rounded_rect(jx - 26, 252 - jh, jx + 26, 252, 12, INK)
        cv.rounded_rect(jx - 20, 258 - jh, jx + 20, 246, 10, col)
        cv.rounded_rect(jx - 28, 246 - jh, jx + 28, 262 - jh, 7, CORAL_D)
    # Hanging pan + ladle under the shelf.
    cv.line((822, 274), (822, 322), 10, INK)
    outlined_ellipse(cv, 822, 362, 42, 42, (96, 110, 118), 6)
    cv.ellipse(822, 362, 30, 30, (70, 84, 92))
    cv.line((940, 274), (940, 330), 9, INK)
    outlined_ellipse(cv, 940, 356, 26, 32, (200, 208, 214), 5)

    # Bunting across the top corners.
    for side in (0, 1):
        pts = []
        for i in range(21):
            t = i / 20
            x = t * 330 if side == 0 else SIZE - t * 330
            y = 26 + 74 * math.sin(t * math.pi * 0.62)
            pts.append((x, y))
        cv.polyline(pts, 5, INK)
        cols = [CORAL, GOLD, MINT, PINK]
        for k in range(4):
            t = 0.14 + k * 0.22
            x = t * 330 if side == 0 else SIZE - t * 330
            y = 26 + 74 * math.sin(t * math.pi * 0.62)
            flip = 1 if side == 0 else -1
            cv.polygon([(x - 24 * flip, y), (x + 24 * flip, y + 8),
                        (x, y + 52)], cols[k])


def draw_counter(cv, rng):
    # Counter top + cabinet front.
    cv.rect(0, 876, SIZE, 916, WOOD)
    cv.rect(0, 876, SIZE, 884, (196, 138, 90))
    cv.rect(0, 916, SIZE, SIZE, (146, 96, 62))
    for x in (170, 512, 854):
        cv.rounded_rect(x - 140, 936, x + 140, 1012, 14, (128, 82, 52))
        cv.circle(x, 958, 9, GOLD)
    cv.rect(0, 912, SIZE, 918, INK)
    # Flour dusted across the counter.
    flour_splat(cv, 230, 892, 20, rng)
    flour_splat(cv, 820, 894, 18, rng)
    flour_splat(cv, 545, 896, 14, rng)

    # Rolling pin, left.
    cv.line((168, 860), (338, 834), 40, INK)
    cv.line((168, 860), (338, 834), 30, (232, 190, 140))
    cv.line((134, 865), (174, 859), 16, CORAL_D)
    cv.line((330, 835), (370, 829), 16, CORAL_D)

    # Flour sack, right, with a wheat stalk drawn on it.
    blob(cv, [(856, 884), (848, 800), (876, 764), (936, 764), (962, 800),
              (954, 884)], (246, 232, 204), ow=6)
    cv.rounded_rect(862, 756, 950, 788, 14, (222, 198, 160))
    cv.line((906, 872), (906, 806), 6, BREAD_D)
    for i in range(4):
        y = 818 + i * 14
        cv.ellipse(890, y, 16, 7, BREAD, -0.6)
        cv.ellipse(922, y, 16, 7, BREAD, 0.6)

    # Bowl of eggs, far left edge of the counter.
    cv.polygon(spline([(28, 884), (36, 848), (128, 848), (136, 884)],
                      closed=False), CORAL)
    cv.ellipse(82, 848, 54, 13, CORAL_D)
    for ex in (58, 84, 110):
        outlined_ellipse(cv, ex, 838, 17, 21, (255, 250, 238), 4)


def draw_bread(cv, rng):
    """The hero: a big sourdough leaning drunkenly to its right, one side
    sagging over the tray edge. The robot is obliviously proud of it."""
    # Tray first (bread sits on it, droop hangs in front).
    outlined_ellipse(cv, 512, 308, 300, 38, (176, 188, 196), 7)
    cv.ellipse(512, 302, 274, 28, (214, 224, 230))

    # Loaf body: tall proud dome on the left, slumping shoulder on the right.
    loaf = [(252, 296), (244, 214), (312, 132), (432, 80), (556, 76),
            (652, 116), (714, 184), (740, 258), (718, 320), (656, 348),
            (600, 324), (544, 304), (408, 310), (314, 310)]
    blob(cv, loaf, BREAD, ow=8)
    # Baked shading: darker base band, soft warm light on the dome.
    blob(cv, [(272, 296), (322, 264), (468, 254), (606, 264), (696, 296),
              (664, 338), (608, 318), (536, 300), (398, 304), (314, 306)],
         BREAD_D, outline=None)
    cv.ellipse_alpha(452, 140, 170, 62, BREAD_L, 0.55, -0.12)
    # Toasted speckles across the crust.
    for _ in range(90):
        x, y = rng.uniform(270, 720), rng.uniform(92, 300)
        if ((x - 492) / 238) ** 2 + ((y - 196) / 112) ** 2 < 0.92:
            cv.circle(x, y, rng.uniform(2, 4.5),
                      BREAD_D if rng.random() < 0.6 else BREAD_L)
    # The sagging flap folds over the tray front, clearly drooping.
    blob(cv, [(642, 272), (714, 264), (742, 306), (718, 366), (662, 374),
              (636, 322)], BREAD_D, ow=6)
    cv.ellipse_alpha(688, 324, 30, 34, BREAD_L, 0.5, 0.3)
    cv.curve((652, 300), (686, 318), (724, 310), 6, BREAD_D)  # fold crease
    # Scoring slashes: bold pale cuts with a toasted lip, following the lean.
    for (x0, y0, x1, y1) in ((338, 178, 438, 128), (448, 132, 552, 112),
                             (560, 116, 648, 146)):
        cv.curve((x0, y0 + 7), ((x0 + x1) / 2, (y0 + y1) / 2 - 8),
                 (x1, y1 + 7), 22, BREAD_D)
        cv.curve((x0, y0), ((x0 + x1) / 2, (y0 + y1) / 2 - 16), (x1, y1),
                 17, CRUST_CUT)
    # Flour dusting on the crust.
    flour_splat(cv, 428, 128, 26, rng)
    flour_splat(cv, 600, 176, 19, rng)
    flour_splat(cv, 330, 228, 15, rng)

    # Tiny victory flag planted in the top - he thinks he nailed it.
    cv.line((516, 84), (516, 26), 7, INK)
    cv.polygon([(516, 26), (584, 42), (516, 62)], CORAL)
    heart(cv, 540, 43, 11, CREAM)

    # Steam curls + hearts rising off the loaf.
    for sx in (306, 706):
        pts = [(sx + 15 * math.sin(i / 5 * math.pi), 104 - i * 12)
               for i in range(6)]
        cv.polyline(pts, 13, (253, 242, 224))
    heart(cv, 238, 84, 19, PINK)
    heart(cv, 772, 104, 15, PINK)
    star(cv, 806, 196, 16, GOLD)
    star(cv, 214, 182, 13, GOLD)
    # Crumbs tumbling off the drooping side.
    for cx, cy, r in ((816, 390, 9), (790, 438, 7), (830, 466, 6)):
        outlined_ellipse(cv, cx, cy, r, r * 0.8, BREAD, 4)


def draw_robot(cv, rng):
    # ---- arms raised high, holding the tray (drawn before body/head) ----
    for shoulder, elbow, hand in (((372, 716), (252, 548), (238, 322)),
                                  ((652, 716), (772, 548), (786, 322))):
        cv.polyline(spline([shoulder, elbow, hand], closed=False), 66, INK)
        cv.polyline(spline([shoulder, elbow, hand], closed=False), 52, MINT)
        # Segment rings on the arms.
        for t in (0.32, 0.55, 0.78):
            pts = spline([shoulder, elbow, hand], closed=False)
            px, py = pts[int(t * (len(pts) - 1))]
            cv.circle(px, py, 27, MINT_D)
            cv.circle(px, py, 21, MINT)
        cv.circle(elbow[0], elbow[1], 34, INK)
        cv.circle(elbow[0], elbow[1], 27, GOLD)
        # Coral oven mitt gripping the tray.
        blob(cv, [(hand[0] - 44, hand[1] + 42), (hand[0] - 52, hand[1] - 6),
                  (hand[0] - 24, hand[1] - 40), (hand[0] + 26, hand[1] - 40),
                  (hand[0] + 50, hand[1] - 2), (hand[0] + 42, hand[1] + 42)],
             CORAL, ow=7)
        cv.rounded_rect(hand[0] - 44, hand[1] + 26, hand[0] + 44,
                        hand[1] + 52, 12, CORAL_D)
        flour_splat(cv, hand[0], hand[1] - 8, 16, rng)

    # ---- body ----
    blob(cv, [(352, 700), (330, 830), (366, 916), (512, 940), (658, 916),
              (694, 830), (672, 700), (596, 648), (428, 648)], MINT, ow=8)
    # Belly panel with a glowing heart light.
    outlined_ellipse(cv, 512, 806, 108, 96, CREAM, 6)
    heart(cv, 512, 792, 44, CORAL)
    for bx, col in ((462, GOLD), (512, MINT_D), (562, GOLD)):
        cv.circle(bx, 862, 11, INK)
        cv.circle(bx, 862, 8, col)
    # Apron strings / neckerchief knot.
    cv.polygon([(452, 656), (572, 656), (512, 724)], CORAL)
    cv.circle(512, 664, 17, INK)
    cv.circle(512, 664, 13, CORAL_D)
    flour_splat(cv, 408, 780, 17, rng)
    flour_splat(cv, 624, 742, 18, rng)

    # ---- head ----
    # Ear caps first (behind the head shell).
    for ex in (308, 716):
        outlined_ellipse(cv, ex, 528, 34, 52, CORAL, 7)
        cv.ellipse(ex, 528, 16, 30, CORAL_D)
    # Head shell.
    blob(cv, [(340, 470), (356, 398), (440, 360), (584, 360), (668, 398),
              (684, 470), (668, 592), (584, 648), (440, 648), (356, 592)],
         CREAM, ow=8)
    # A flour handprint smacked on the forehead.
    flour_splat(cv, 372, 452, 15, rng)
    for fx, fy in ((352, 424), (372, 416), (392, 424)):
        cv.ellipse_alpha(fx, fy, 7, 13, FLOUR, 0.8, (fx - 372) / 60)

    # Eyes: huge, sparkling, both glancing UP at the loaf in adoration.
    for ex in (442, 582):
        outlined_ellipse(cv, ex, 500, 46, 56, (255, 255, 255), 6)
        cv.ellipse(ex + (6 if ex < 512 else -6), 478, 27, 34, INK)
        cv.circle(ex + (6 if ex < 512 else -6) - 9, 464, 10, (255, 255, 255))
        cv.circle(ex + (6 if ex < 512 else -6) + 10, 490, 5, (255, 255, 255))
        # Raised, delighted eyebrows.
        cv.curve((ex - 40, 430), (ex, 408), (ex + 40, 430), 11, INK)
    # Rosy cheeks, one dusted with flour.
    cv.ellipse(386, 566, 34, 20, PINK, -0.25)
    cv.ellipse(638, 566, 34, 20, PINK, 0.25)
    flour_splat(cv, 640, 560, 13, rng)
    # Open, proud grin with tongue.
    blob(cv, [(458, 566), (512, 556), (566, 566), (548, 624), (512, 636),
              (476, 624)], (122, 52, 48), ow=6)
    blob(cv, [(484, 606), (512, 598), (540, 606), (532, 628), (512, 634),
              (492, 628)], (244, 130, 130), outline=None)
    cv.rounded_rect(472, 560, 552, 580, 9, (255, 255, 255))  # top teeth
    # Tiny nose bolt.
    cv.circle(512, 540, 8, MINT_D)


def render():
    rng = random.Random(20261219)  # fixed seed: identical image every run
    cv = Canvas()
    draw_background(cv)
    draw_robot(cv, rng)      # arms + body + head
    draw_bread(cv, rng)      # tray + loaf overlap the mitts/head top
    draw_counter(cv, rng)    # counter front occludes the body's base
    # A few flour motes drifting in the warm light.
    for _ in range(46):
        cv.circle(rng.uniform(30, 994), rng.uniform(30, 840),
                  rng.uniform(2.5, 5.5), (255, 250, 236))
    return downsample(cv)


def downsample(cv):
    """Box-downsample the supersampled canvas to SIZE x SIZE RGB bytes."""
    src, out = cv.buf, bytearray(SIZE * SIZE * 3)
    row = W * 3
    for y in range(SIZE):
        base0 = (2 * y) * row
        base1 = base0 + row
        dst = y * SIZE * 3
        for x in range(SIZE):
            i0 = base0 + 6 * x
            i1 = base1 + 6 * x
            o = dst + 3 * x
            out[o] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
            out[o + 1] = (src[i0 + 1] + src[i0 + 4]
                          + src[i1 + 1] + src[i1 + 4]) >> 2
            out[o + 2] = (src[i0 + 2] + src[i0 + 5]
                          + src[i1 + 2] + src[i1 + 5]) >> 2
    return bytes(out)


def write_png(path, rgb):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    raw = b"".join(b"\x00" + rgb[y * SIZE * 3:(y + 1) * SIZE * 3]
                   for y in range(SIZE))
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    os.chmod(path, 0o644)  # grader reads /output as another user


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR")
    if not out_dir:
        out_dir = "/output" if os.path.isdir("/output") else \
            os.path.dirname(os.path.abspath(__file__))
    os.makedirs(out_dir, exist_ok=True)
    write_png(os.path.join(out_dir, "entry.png"), render())


if __name__ == "__main__":
    main()
