#!/usr/bin/env python3
"""One Image: The Fridge at 3 A.M.

A deterministic, stdlib-only cartoon renderer. The joke, readable at
thumbnail size: at 3:00 a.m. the fridge food has cornered a cake slice
under an interrogation lamp. A bite is missing, frosting is smeared on
its face, crumbs and a fork litter the shelf -- and the cake, arms up,
insists "IT WASN'T ME!" while the milk carton (sunglasses, badge) and an
angry pickle jar point accusingly. Sleeping eggs above and partying
leftovers below fill out the fridge's secret night life.

Rendered at 2x and box-downsampled for anti-aliasing; written as a
1024x1024 PNG to /output/entry.png (falling back to ./entry.png locally).
"""
import math
import os
import struct
import zlib

S = 2                      # supersample factor
W = H = 1024 * S

# palette (r, g, b)
INK = (24, 28, 52)
NAVY = (13, 17, 40)
WALL = (26, 34, 66)
FLOOR = (18, 22, 46)
STEEL = (148, 168, 196)
STEEL_D = (104, 124, 156)
CAVITY_T = (214, 240, 244)
CAVITY_B = (168, 214, 228)
SHELF = (236, 250, 252)
WHITE = (255, 255, 255)
CREAM = (255, 243, 214)
PINK = (244, 114, 182)
PINK_D = (219, 39, 119)
CHOCO = (120, 66, 38)
CHOCO_D = (84, 42, 24)
RED = (220, 38, 38)
YELLOW = (250, 204, 21)
ORANGE = (249, 115, 22)
GREEN = (74, 184, 92)
GREEN_D = (34, 120, 58)
BLUE = (56, 132, 246)
CYAN = (34, 197, 220)
PURPLE = (139, 92, 246)
SKIN = (255, 214, 165)


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def _span(self, y, x0, x1, col, alpha=255):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0); x1 = min(W - 1, x1)
        if x1 < x0:
            return
        i = (y * W + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 255:
            self.px[i:i + n * 3] = bytes(col) * n
        else:
            a = alpha / 255.0
            r, g, b = col
            px = self.px
            for k in range(i, i + n * 3, 3):
                px[k] = int(px[k] * (1 - a) + r * a)
                px[k + 1] = int(px[k + 1] * (1 - a) + g * a)
                px[k + 2] = int(px[k + 2] * (1 - a) + b * a)

    def rect(self, x, y, w, h, col, alpha=255):
        x, y, w, h = int(x * S), int(y * S), int(w * S), int(h * S)
        for yy in range(y, y + h):
            self._span(yy, x, x + w - 1, col, alpha)

    def vgrad(self, x, y, w, h, top, bot):
        for i in range(int(h)):
            t = i / max(1, h - 1)
            col = tuple(int(top[c] + (bot[c] - top[c]) * t) for c in range(3))
            self.rect(x, y + i, w, 1.02, col)

    def ellipse(self, cx, cy, rx, ry, col, alpha=255):
        cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
        for yy in range(int(cy - ry), int(cy + ry) + 1):
            t = (yy - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self._span(yy, int(cx - dx), int(cx + dx), col, alpha)

    def circle(self, cx, cy, r, col, alpha=255):
        self.ellipse(cx, cy, r, r, col, alpha)

    def rrect(self, x, y, w, h, rad, col, alpha=255):
        x, y, w, h, rad = x * S, y * S, w * S, h * S, rad * S
        for yy in range(int(y), int(y + h)):
            dy = min(yy - y, y + h - 1 - yy)
            if dy >= rad:
                inset = 0
            else:
                inset = rad - math.sqrt(max(0.0, rad * rad - (rad - dy) ** 2))
            self._span(yy, int(x + inset), int(x + w - 1 - inset), col, alpha)

    def poly(self, pts, col, alpha=255):
        pts = [(x * S, y * S) for x, y in pts]
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            for i in range(len(pts)):
                x0, y0 = pts[i]; x1, y1 = pts[(i + 1) % len(pts)]
                if (y0 <= yy < y1) or (y1 <= yy < y0):
                    xs.append(x0 + (yy - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(yy, int(xs[i]), int(xs[i + 1]), col, alpha)

    def line(self, x0, y0, x1, y1, width, col, alpha=255):
        steps = max(2, int(math.hypot(x1 - x0, y1 - y0) * S / 2))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, width / 2, col, alpha)

    def polyline(self, pts, width, col, alpha=255, close=False):
        seq = list(pts) + ([pts[0]] if close else [])
        for a, b in zip(seq, seq[1:]):
            self.line(a[0], a[1], b[0], b[1], width, col, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, width, col, alpha=255):
        steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 3))
        for i in range(steps + 1):
            t = a0 + (a1 - a0) * i / steps
            self.circle(cx + rx * math.cos(t), cy + ry * math.sin(t),
                        width / 2, col, alpha)

    def ellipse_outline(self, cx, cy, rx, ry, width, col, alpha=255):
        self.arc(cx, cy, rx, ry, 0, 2 * math.pi, width, col, alpha)


# ---- tiny 5x7 bitmap font -------------------------------------------------
FONT = {
    'A': [0x3F, 0x48, 0x48, 0x48, 0x3F], 'B': [0x7F, 0x49, 0x49, 0x49, 0x36],
    'C': [0x3E, 0x41, 0x41, 0x41, 0x22], 'D': [0x7F, 0x41, 0x41, 0x22, 0x1C],
    'E': [0x7F, 0x49, 0x49, 0x49, 0x41], 'F': [0x7F, 0x48, 0x48, 0x48, 0x40],
    'G': [0x3E, 0x41, 0x49, 0x49, 0x2E], 'H': [0x7F, 0x08, 0x08, 0x08, 0x7F],
    'I': [0x00, 0x41, 0x7F, 0x41, 0x00], 'K': [0x7F, 0x08, 0x14, 0x22, 0x41],
    'L': [0x7F, 0x01, 0x01, 0x01, 0x01], 'M': [0x7F, 0x20, 0x10, 0x20, 0x7F],
    'N': [0x7F, 0x10, 0x08, 0x04, 0x7F], 'O': [0x3E, 0x41, 0x41, 0x41, 0x3E],
    'P': [0x7F, 0x48, 0x48, 0x48, 0x30], 'R': [0x7F, 0x48, 0x4C, 0x4A, 0x31],
    'S': [0x31, 0x49, 0x49, 0x49, 0x46], 'T': [0x40, 0x40, 0x7F, 0x40, 0x40],
    'U': [0x7E, 0x01, 0x01, 0x01, 0x7E], 'W': [0x7E, 0x01, 0x0E, 0x01, 0x7E],
    'Y': [0x70, 0x08, 0x07, 0x08, 0x70], 'Z': [0x43, 0x45, 0x49, 0x51, 0x61],
    '0': [0x3E, 0x51, 0x49, 0x45, 0x3E], '3': [0x41, 0x49, 0x49, 0x49, 0x36],
    '!': [0x00, 0x00, 0x7D, 0x00, 0x00], "'": [0x00, 0x40, 0x60, 0x00, 0x00],
    ':': [0x00, 0x36, 0x36, 0x00, 0x00], ' ': [0, 0, 0, 0, 0],
    '.': [0x00, 0x01, 0x01, 0x00, 0x00], '-': [0x08, 0x08, 0x08, 0x08, 0x08],
}


def text(c, x, y, s, scale, col, center=False):
    w = len(s) * 6 * scale - scale
    if center:
        x -= w / 2
    for ch in s.upper():
        glyph = FONT.get(ch, FONT[' '])
        for gx, bits in enumerate(glyph):
            for gy in range(7):
                if bits & (1 << (6 - gy)):
                    c.rect(x + gx * scale, y + gy * scale, scale * 0.92,
                           scale * 0.92, col)
        x += 6 * scale
    return w


def text_w(s, scale):
    return len(s) * 6 * scale - scale


# ---- character helpers ----------------------------------------------------
def eye(c, cx, cy, r, look_x=0, look_y=0, lid=0.0):
    c.ellipse(cx, cy, r, r * 1.18, WHITE)
    c.ellipse_outline(cx, cy, r, r * 1.18, max(2.5, r * 0.22), INK)
    c.circle(cx + look_x, cy + look_y, r * 0.48, INK)
    c.circle(cx + look_x - r * 0.16, cy + look_y - r * 0.2, r * 0.16, WHITE)
    if lid > 0:
        c.rect(cx - r - 2, cy - r * 1.3, 2 * r + 4, r * 1.3 * lid, SKIN)


def shadow(c, cx, cy, rx):
    c.ellipse(cx, cy, rx, rx * 0.16, (90, 140, 160), alpha=110)


def arm(c, x0, y0, x1, y1, col=INK, w=11):
    c.line(x0, y0, x1, y1, w, col)
    c.circle(x1, y1, w * 0.72, col)


def foot(c, cx, cy, col=INK):
    c.ellipse(cx, cy, 17, 8, col)


def draw():
    c = Canvas()
    # ---- kitchen at night ----
    c.vgrad(0, 0, 1024, 1024, NAVY, WALL)
    for sx, sy, sr in [(70, 90, 3), (120, 200, 2), (60, 330, 2.5),
                       (950, 120, 3), (905, 260, 2), (965, 420, 2.5),
                       (80, 520, 2), (940, 600, 2)]:
        c.circle(sx, sy, sr, (200, 215, 255), alpha=160)
    c.circle(84, 120, 34, (240, 244, 200))          # moon, top-left
    c.circle(102, 108, 30, NAVY)
    c.rect(0, 948, 1024, 76, FLOOR)
    for i in range(9):                              # floor tile seams
        c.line(40 + i * 120, 948, 10 + i * 130, 1024, 3, (30, 38, 74))
    c.line(0, 986, 1024, 986, 3, (30, 38, 74))

    # ---- fridge body ----
    c.rrect(146, 52, 732, 920, 40, STEEL_D)         # outer shell / shadow edge
    c.rrect(138, 44, 732, 920, 40, STEEL)
    c.rrect(138, 44, 732, 920, 40, STEEL)
    c.polyline([(138, 84), (138, 924)], 5, (190, 206, 226))
    # open door hinted on the right: inner door shelves with bottles
    c.poly([(870, 90), (952, 150), (952, 900), (870, 950)], (120, 142, 172))
    c.polyline([(870, 90), (952, 150), (952, 900), (870, 950)], 5, INK, close=True)
    for dy in (330, 560, 790):
        c.poly([(878, dy), (946, dy + 42), (946, dy + 66), (878, dy + 26)],
               (196, 220, 236))
        c.polyline([(878, dy), (946, dy + 42)], 4, INK)
    for bx, by, bc in [(892, 258, RED), (922, 272, YELLOW),
                       (894, 488, GREEN), (924, 502, ORANGE),
                       (896, 718, PURPLE), (924, 732, CYAN)]:
        c.rrect(bx, by, 22, 62, 8, bc)
        c.rect(bx + 6, by - 12, 10, 14, INK)
    # cavity
    c.rrect(172, 118, 668, 820, 26, CAVITY_B)
    c.vgrad(182, 128, 648, 800, CAVITY_T, CAVITY_B)
    c.rrect(172, 118, 668, 820, 26, CAVITY_T, alpha=0)
    # header panel with 3:00 clock
    c.rrect(172, 56, 668, 54, 18, (70, 88, 118))
    c.rrect(404, 64, 204, 38, 10, (10, 16, 34))
    text(c, 492, 71, "3:00", 3.6, (94, 234, 212), center=True)
    text(c, 552, 79, "AM", 2.2, (94, 234, 212))
    c.circle(232, 83, 9, (94, 234, 212))
    text(c, 252, 74, "FRIDGE", 2.6, (205, 225, 245))
    c.circle(790, 83, 9, RED)
    # interior light glow
    c.ellipse(506, 146, 260, 42, (255, 250, 200), alpha=55)

    shelf_ys = [348, 668, 884]
    for sy in shelf_ys:
        c.rect(186, sy, 640, 12, SHELF)
        c.rect(186, sy + 12, 640, 5, (150, 190, 205))
        c.line(186, sy, 826, sy, 4, (255, 255, 255))

    # ================= top shelf: fast asleep =================
    # egg carton with sleeping eggs
    shadow(c, 300, 350, 105)
    c.rrect(212, 300, 176, 48, 12, (196, 164, 120))
    c.rrect(212, 300, 176, 16, 8, (170, 138, 96))
    for ex in (248, 300, 352):
        c.ellipse(ex, 292, 27, 34, CREAM)
        c.ellipse_outline(ex, 292, 27, 34, 4, INK)
        c.arc(ex - 11, 292, 8, 6, 0.15 * math.pi, 0.85 * math.pi, 4, INK)
        c.arc(ex + 11, 292, 8, 6, 0.15 * math.pi, 0.85 * math.pi, 4, INK)
        c.circle(ex, 306, 4, PINK)
    text(c, 404, 238, "Z", 4.5, (90, 120, 200))
    text(c, 436, 208, "Z", 6, (90, 120, 200))
    # jam jar snoring
    shadow(c, 540, 350, 62)
    c.rrect(492, 238, 96, 110, 18, (240, 180, 200))
    c.rrect(500, 252, 80, 88, 14, (214, 40, 90))
    c.rrect(488, 224, 104, 26, 10, RED)
    for i in range(6):
        c.line(496 + i * 17, 226, 496 + i * 17, 248, 4, (160, 20, 20))
    c.arc(522, 292, 9, 7, 0.1 * math.pi, 0.9 * math.pi, 4.5, WHITE)
    c.arc(558, 292, 9, 7, 0.1 * math.pi, 0.9 * math.pi, 4.5, WHITE)
    c.ellipse(540, 318, 10, 13, (120, 10, 50))
    text(c, 596, 232, "Z", 4, (90, 120, 200))
    # butter dish, nightcap
    shadow(c, 712, 350, 78)
    c.rrect(648, 308, 128, 40, 12, (210, 232, 245))
    c.rrect(664, 268, 96, 46, 12, (253, 224, 71))
    c.poly([(700, 268), (742, 226), (764, 268)], BLUE)
    c.circle(742, 224, 11, WHITE)
    c.arc(700, 292, 8, 6, 0.1 * math.pi, 0.9 * math.pi, 4, INK)
    c.arc(728, 292, 8, 6, 0.1 * math.pi, 0.9 * math.pi, 4, INK)

    # ================= hero shelf: the interrogation =================
    # spotlight cone from hanging lamp
    c.poly([(506, 392), (372, 668), (646, 668)], (255, 236, 150), alpha=112)
    c.line(506, 348, 506, 386, 6, INK)
    c.poly([(462, 416), (550, 416), (524, 378), (488, 378)], INK)
    c.ellipse(506, 418, 44, 12, YELLOW)
    c.circle(506, 424, 15, (255, 248, 190))

    # --- milk carton guard (left) ---
    shadow(c, 302, 672, 84)
    arm(c, 352, 540, 424, 512)                      # pointing at cake
    c.line(424, 512, 448, 506, 9, INK)              # accusing finger
    arm(c, 256, 545, 216, 596)
    c.poly([(252, 452), (302, 408), (354, 452)], (226, 240, 252))   # gable
    c.polyline([(252, 452), (302, 408), (354, 452)], 6, INK)
    c.rrect(252, 448, 102, 208, 12, WHITE)
    c.rrect(252, 448, 102, 208, 12, WHITE)
    c.rect(252, 560, 102, 96, BLUE)
    c.polyline([(252, 452), (252, 644), (354, 644), (354, 452)], 6, INK)
    text(c, 308, 578, "MILK", 3.8, WHITE, center=True)
    c.circle(303, 626, 15, YELLOW)                  # badge
    c.ellipse_outline(303, 626, 15, 15, 4, INK)
    text(c, 303, 618, "S", 2.4, INK, center=True)
    # sunglasses + stern mouth
    c.rrect(262, 478, 36, 26, 9, INK)
    c.rrect(308, 478, 36, 26, 9, INK)
    c.line(298, 488, 308, 488, 6, INK)
    c.line(262, 484, 252, 478, 6, INK)
    c.line(344, 484, 354, 478, 6, INK)
    c.line(270, 498, 288, 482, 5, (120, 180, 240))
    c.line(316, 498, 334, 482, 5, (120, 180, 240))
    c.line(284, 536, 324, 532, 7, INK)
    foot(c, 278, 660); foot(c, 330, 660)

    # --- pickle jar (right), furious witness ---
    shadow(c, 716, 672, 80)
    arm(c, 668, 545, 596, 514)                      # pointing at cake
    c.line(596, 514, 572, 508, 9, INK)
    arm(c, 762, 550, 800, 600)
    c.rrect(664, 452, 104, 204, 20, (190, 230, 205))
    c.rrect(674, 470, 84, 176, 16, (120, 200, 130))
    for px_, py_ in [(696, 560), (726, 596), (700, 622), (734, 540)]:
        c.ellipse(px_, py_, 15, 30, GREEN_D)
        c.circle(px_ - 4, py_ - 10, 3, (190, 240, 190))
        c.circle(px_ + 5, py_ + 8, 3, (190, 240, 190))
    c.rrect(658, 424, 116, 36, 10, GREEN_D)
    for i in range(7):
        c.line(668 + i * 16, 428, 668 + i * 16, 456, 4, (22, 84, 40))
    c.polyline([(664, 470), (664, 640), (768, 640), (768, 470)], 6, INK)
    eye(c, 696, 510, 14, look_x=-5)
    eye(c, 736, 510, 14, look_x=-5)
    c.line(680, 484, 708, 496, 8, INK)              # angry brows
    c.line(752, 484, 724, 496, 8, INK)
    c.ellipse(716, 548, 15, 11, (60, 20, 20))       # shouting mouth
    c.rect(704, 538, 24, 8, WHITE)
    foot(c, 692, 660); foot(c, 742, 660)

    # --- cheese wedge witness (far left, gasping) ---
    shadow(c, 214, 672, 46)
    c.poly([(182, 656), (262, 656), (262, 566)], YELLOW)
    c.polyline([(182, 656), (262, 656), (262, 566)], 6, INK, close=True)
    for hx, hy, hr in [(228, 622, 11), (240, 596, 8), (206, 640, 7)]:
        c.circle(hx, hy, hr, (217, 164, 20))
    eye(c, 234, 606, 11, look_x=4)
    c.ellipse(244, 634, 8, 10, (120, 70, 10))

    # --- carrot witness (far right, gasping) ---
    shadow(c, 812, 672, 36)
    c.poly([(792, 540), (832, 540), (812, 656)], ORANGE)
    c.polyline([(792, 540), (832, 540), (812, 656)], 6, INK, close=True)
    for a in (-0.7, -0.25, 0.25, 0.7):
        c.line(812, 542, 812 + 34 * math.sin(a), 542 - 44 * math.cos(a),
               9, GREEN)
    eye(c, 812, 572, 11, look_x=-4)
    c.ellipse(812, 600, 8, 11, (120, 50, 10))
    arm(c, 798, 592, 782, 566, w=9)                 # hands to cheeks
    arm(c, 826, 592, 842, 566, w=9)

    # --- THE CAKE, centre stage, arms up ---
    shadow(c, 510, 676, 118)
    arm(c, 452, 540, 408, 472)                      # surrender arms
    arm(c, 566, 540, 612, 472)
    # stool / plate
    c.ellipse(510, 652, 112, 20, (203, 225, 240))
    c.ellipse_outline(510, 652, 112, 20, 5, INK)
    c.rect(498, 652, 24, 14, STEEL_D)
    # slice body: wedge, point to the left, tall cut face right
    body = [(404, 610), (470, 500), (596, 452), (596, 640), (470, 640)]
    c.poly(body, CREAM)
    # layers clipped by hand: horizontal bands inside wedge
    c.poly([(404, 610), (470, 640), (596, 640), (596, 606), (452, 606)],
           CHOCO)
    c.poly([(428, 574), (596, 560), (596, 590), (444, 592)], PINK)
    c.polyline(body, 7, INK, close=True)
    # frosting cap with drips
    c.poly([(470, 500), (596, 452), (596, 500), (560, 512), (540, 492),
            (516, 516), (492, 496), (470, 522)], PINK)
    c.polyline([(470, 500), (596, 452), (596, 500)], 6, PINK_D)
    for dx, dy in [(500, 512), (548, 502), (580, 492)]:
        c.circle(dx, dy, 9, PINK)
    # bite taken out of the point (scallops of cavity colour)
    for bx, by, br in [(398, 592, 17), (404, 618, 16), (422, 636, 13)]:
        c.circle(bx, by, br, (196, 228, 238))
        c.arc(bx, by, br, br, -0.35 * math.pi, 0.75 * math.pi, 4, CHOCO_D)
    # cherry on top, tilted, stem
    c.arc(576, 420, 22, 26, -0.2 * math.pi, 0.75 * math.pi, 6, GREEN_D)
    c.circle(556, 444, 24, RED)
    c.ellipse_outline(556, 444, 24, 24, 5, (140, 16, 16))
    c.circle(547, 435, 7, (255, 190, 190))
    # face: panicked, glancing at the milk
    eye(c, 498, 548, 17, look_x=-7, look_y=-3)
    eye(c, 544, 540, 17, look_x=-7, look_y=-3)
    c.line(480, 518, 510, 508, 7, INK)              # worried brows
    c.line(562, 510, 532, 500, 7, INK)
    # wavy guilty mouth
    pts = [(498 + i * 6, 596 + (7 if i % 2 else -7)) for i in range(8)]
    c.polyline(pts, 6, INK)
    # frosting smeared on cheek = evidence
    c.ellipse(574, 578, 17, 11, PINK)
    c.circle(562, 566, 8, PINK)
    c.circle(588, 590, 7, PINK)
    c.ellipse(472, 582, 13, 8, (252, 180, 200), alpha=200)   # blush
    # sweat drops flying
    for sx, sy in [(448, 500), (428, 536), (604, 512)]:
        c.poly([(sx, sy - 16), (sx - 9, sy + 6), (sx + 9, sy + 6)], CYAN)
        c.circle(sx, sy + 6, 9, CYAN)
    foot(c, 478, 664); foot(c, 544, 664)
    # crumbs + incriminating fork on the shelf
    for cx_, cy_, cr in [(420, 660, 7), (452, 668, 5), (584, 664, 6),
                         (610, 656, 5), (398, 648, 5)]:
        c.circle(cx_, cy_, cr, CHOCO)
        c.circle(cx_ - 2, cy_ - 2, cr * 0.5, PINK)
    c.line(618, 646, 668, 662, 7, (170, 185, 205))
    for i in range(3):
        c.line(610 + i * 7, 632 + i * 3, 620 + i * 7, 648 + i * 3, 5,
               (170, 185, 205))
    c.circle(612, 636, 8, PINK)                     # frosting on the fork

    # speech bubble: the whole defence
    c.poly([(580, 474), (646, 416), (592, 424)], INK)
    c.poly([(588, 466), (640, 422), (598, 430)], WHITE)
    c.rrect(588, 326, 246, 112, 28, INK)
    c.rrect(594, 332, 234, 100, 24, WHITE)
    text(c, 711, 348, "IT WASN'T", 3.9, INK, center=True)
    text(c, 711, 390, "ME!", 5.4, RED, center=True)

    # ================= bottom shelf: leftovers party =================
    # leftover tub with party hat, dancing
    shadow(c, 300, 888, 86)
    arm(c, 248, 798, 210, 752)
    arm(c, 352, 798, 392, 758)
    c.rrect(240, 772, 122, 104, 16, (240, 248, 255))
    c.rrect(232, 752, 138, 30, 12, CYAN)
    c.polyline([(240, 782), (240, 864), (362, 864), (362, 782)], 6, INK)
    c.poly([(278, 752), (301, 690), (326, 752)], PURPLE)
    c.circle(301, 688, 10, YELLOW)
    eye(c, 282, 816, 12, look_x=3)
    eye(c, 320, 816, 12, look_x=3)
    c.arc(301, 832, 16, 13, 0.05 * math.pi, 0.95 * math.pi, 6, INK)
    foot(c, 272, 880); foot(c, 332, 880)
    # ketchup bottle grooving
    shadow(c, 492, 888, 52)
    arm(c, 458, 800, 424, 764)
    arm(c, 526, 800, 558, 768)
    c.rrect(458, 752, 68, 124, 18, RED)
    c.poly([(470, 752), (514, 752), (502, 716), (482, 716)], RED)
    c.rrect(478, 694, 28, 26, 6, WHITE)
    c.rrect(466, 796, 52, 44, 8, WHITE)
    eye(c, 482, 776, 9)
    eye(c, 504, 776, 9)
    c.arc(493, 812, 12, 10, 0.05 * math.pi, 0.95 * math.pi, 5, INK)
    foot(c, 476, 880); foot(c, 512, 880)
    # broccoli with sunglasses, too cool
    shadow(c, 656, 888, 66)
    c.poly([(638, 876), (674, 876), (666, 806), (646, 806)], (168, 216, 150))
    for bx, by, br in [(618, 786, 34), (656, 762, 40), (696, 788, 34),
                       (638, 800, 30), (676, 802, 30)]:
        c.circle(bx, by, br, GREEN)
        c.ellipse_outline(bx, by, br, br, 4, GREEN_D)
    c.rrect(622, 782, 30, 20, 8, INK)
    c.rrect(660, 782, 30, 20, 8, INK)
    c.line(652, 790, 660, 790, 5, INK)
    c.arc(656, 824, 14, 10, 0.15 * math.pi, 0.85 * math.pi, 5, INK)
    arm(c, 640, 840, 606, 812)
    arm(c, 672, 840, 706, 812)
    foot(c, 640, 880); foot(c, 674, 880)
    # soda cans cheering
    for cx_, col in [(772, BLUE), (812, ORANGE)]:
        shadow(c, cx_, 888, 30)
        c.rrect(cx_ - 24, 792, 48, 86, 10, col)
        c.ellipse(cx_, 792, 24, 8, (205, 220, 235))
        eye(c, cx_ - 9, 826, 7)
        eye(c, cx_ + 10, 826, 7)
        c.arc(cx_, 842, 9, 8, 0.05 * math.pi, 0.95 * math.pi, 4, INK)
        arm(c, cx_ - 24, 820, cx_ - 42, 790, w=8)
        arm(c, cx_ + 24, 820, cx_ + 42, 790, w=8)
    # confetti on the party shelf
    for i, (fx, fy) in enumerate([(420, 730), (560, 722), (600, 756),
                                  (400, 776), (726, 730), (210, 724)]):
        col = [PINK, YELLOW, CYAN, GREEN, ORANGE, PURPLE][i % 6]
        c.rect(fx, fy, 12, 5, col)
        c.rect(fx + 3, fy - 4, 5, 12, col)

    # fridge feet + light spill on floor
    c.ellipse(512, 976, 330, 26, (255, 240, 170), alpha=46)
    c.rrect(220, 958, 60, 22, 8, STEEL_D)
    c.rrect(744, 958, 60, 22, 8, STEEL_D)
    return c


def write_png(c, path):
    out_w = out_h = 1024
    raw = bytearray()
    px = c.px
    for y in range(out_h):
        raw.append(0)
        r0 = (2 * y) * W * 3
        r1 = (2 * y + 1) * W * 3
        for x in range(out_w):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            raw.append((px[i0] + px[i0 + 3] + px[i1] + px[i1 + 3]) >> 2)
            raw.append((px[i0 + 1] + px[i0 + 4] + px[i1 + 1] + px[i1 + 4]) >> 2)
            raw.append((px[i0 + 2] + px[i0 + 5] + px[i1 + 2] + px[i1 + 5]) >> 2)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", out_w, out_h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    canvas = draw()
    out_dir = "/output" if os.path.isdir("/output") else "."
    path = os.path.join(out_dir, "entry.png")
    size = write_png(canvas, path)
    print(f"wrote {path}: 1024x1024 PNG, {size} bytes")


if __name__ == "__main__":
    main()
