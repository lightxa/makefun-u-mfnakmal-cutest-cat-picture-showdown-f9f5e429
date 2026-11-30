#!/usr/bin/env python3
"""Cutest Cat Picture Showdown entry.

One ginger kitten, caught mid-yawn, curled up inside a cardboard box in
warm morning light. Drawn with pure Python stdlib only: anti-aliased
vector shapes on a 4x supersampled canvas, box-downscaled to 1024x1024,
written as a PNG with a hand-rolled encoder (zlib + struct). Fully
deterministic: no randomness, no clock, no network, no files read.

Output: $MAKEFUN_OUTPUT_DIR/entry.png (default /output/entry.png).
"""

import math
import os
import struct
import zlib

# ---------------------------------------------------------------- canvas

W = H = 1024
SS = 4
SW = SH = W * SS

planes = [bytearray(SW * SH), bytearray(SW * SH), bytearray(SW * SH)]


def _blend_span(y, x0, x1, color, a):
    if x1 <= x0 or a <= 0.0:
        return
    if a >= 0.999:
        n = x1 - x0
        base = y * SW + x0
        for p in range(3):
            planes[p][base:base + n] = bytes((color[p],)) * n
        return
    ia = 1.0 - a
    base = y * SW
    for p in range(3):
        pl = planes[p]
        c = color[p]
        for x in range(x0, x1):
            i = base + x
            pl[i] = int(pl[i] * ia + c * a + 0.5)


def _blend_px(x, y, color, a):
    if a <= 0.0 or x < 0 or y < 0 or x >= SW or y >= SH:
        return
    i = y * SW + x
    if a >= 0.999:
        for p in range(3):
            planes[p][i] = color[p]
        return
    ia = 1.0 - a
    for p in range(3):
        pl = planes[p]
        pl[i] = int(pl[i] * ia + color[p] * a + 0.5)


def ellipse(cx, cy, rx, ry, color, a=1.0, rot=0.0):
    if rot == 0.0:
        y0 = max(0, int((cy - ry) * SS))
        y1 = min(SH - 1, int((cy + ry) * SS) + 1)
        for y in range(y0, y1 + 1):
            yc = (y + 0.5) / SS
            dy = (yc - cy) / ry
            t = 1.0 - dy * dy
            if t <= 0.0:
                continue
            hw = rx * math.sqrt(t)
            x0 = max(0, int((cx - hw) * SS))
            x1 = min(SW, int((cx + hw) * SS) + 1)
            _blend_span(y, x0, x1, color, a)
        return
    cs, sn = math.cos(rot), math.sin(rot)
    ex = math.sqrt((rx * cs) ** 2 + (ry * sn) ** 2)
    ey = math.sqrt((rx * sn) ** 2 + (ry * cs) ** 2)
    x0 = max(0, int((cx - ex) * SS))
    x1 = min(SW - 1, int((cx + ex) * SS) + 1)
    y0 = max(0, int((cy - ey) * SS))
    y1 = min(SH - 1, int((cy + ey) * SS) + 1)
    for y in range(y0, y1 + 1):
        dy = (y + 0.5) / SS - cy
        for x in range(x0, x1 + 1):
            dx = (x + 0.5) / SS - cx
            u = dx * cs + dy * sn
            v = -dx * sn + dy * cs
            r2 = (u / rx) ** 2 + (v / ry) ** 2
            if r2 < 1.0:
                rr = math.sqrt(r2)
                cov = min(1.0, max(0.0, (1.0 - rr) * SS * 1.5 + 0.5))
                _blend_px(x, y, color, a * cov)


def circle(cx, cy, r, color, a=1.0):
    ellipse(cx, cy, r, r, color, a)


def polygon(points, color, a=1.0):
    pts = [(x * SS, y * SS) for (x, y) in points]
    ys = [p[1] for p in pts]
    y0 = max(0, int(min(ys)))
    y1 = min(SH - 1, int(max(ys)) + 1)
    n = len(pts)
    for y in range(y0, y1 + 1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            xa, ya = pts[i]
            xb, yb = pts[(i + 1) % n]
            if (ya <= yc < yb) or (yb <= yc < ya):
                xs.append(xa + (xb - xa) * (yc - ya) / (yb - ya))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            _blend_span(y, int(xs[k]), int(xs[k + 1]) + 1, color, a)


def blob(cx, cy, rx, ry, color, a0):
    x0 = max(0, int((cx - rx) * SS))
    x1 = min(SW - 1, int((cx + rx) * SS) + 1)
    y0 = max(0, int((cy - ry) * SS))
    y1 = min(SH - 1, int((cy + ry) * SS) + 1)
    for y in range(y0, y1 + 1):
        dy = ((y + 0.5) / SS - cy) / ry
        for x in range(x0, x1 + 1):
            dx = ((x + 0.5) / SS - cx) / rx
            q = dx * dx + dy * dy
            if q < 1.0:
                _blend_px(x, y, color, a0 * (1.0 - q) ** 1.6)


def stroke_segment(x0, y0, x1, y1, r0, r1, color, a=1.0):
    pad = max(r0, r1) + 2
    bx0 = max(0, int((min(x0, x1) - pad) * SS))
    bx1 = min(SW - 1, int((max(x0, x1) + pad) * SS) + 1)
    by0 = max(0, int((min(y0, y1) - pad) * SS))
    by1 = min(SH - 1, int((max(y0, y1) + pad) * SS) + 1)
    vx, vy = x1 - x0, y1 - y0
    vv = vx * vx + vy * vy
    for y in range(by0, by1 + 1):
        py = (y + 0.5) / SS
        for x in range(bx0, bx1 + 1):
            px = (x + 0.5) / SS
            t = 0.0 if vv == 0 else max(0.0, min(1.0, ((px - x0) * vx + (py - y0) * vy) / vv))
            qx, qy = x0 + t * vx, y0 + t * vy
            d = math.hypot(px - qx, py - qy)
            r = r0 + (r1 - r0) * t
            cov = min(1.0, max(0.0, (r - d) * SS + 0.5))
            if cov > 0.0:
                _blend_px(x, y, color, a * cov)


def stroke_points(points, r, color, a=1.0):
    for (x, y) in points:
        circle(x, y, r, color, a)


def arc_points(cx, cy, r, deg0, deg1, step=3.0):
    pts = []
    d = deg0
    while d <= deg1:
        rad = math.radians(d)
        pts.append((cx + r * math.cos(rad), cy + r * math.sin(rad)))
        d += step
    return pts


def bezier_points(p0, p1, p2, steps=16):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        u = 1.0 - t
        pts.append((u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
                    u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]))
    return pts


# ---------------------------------------------------------------- palette

BG_TOP = (255, 247, 230)      # warm morning cream
BG_BOT = (255, 211, 158)      # honey glow at the bottom
SUN = (255, 236, 190)
RAY = (255, 226, 168)
FUR = (246, 168, 96)          # ginger kitten
FUR_SHADE = (232, 140, 66)
FUR_DARK = (214, 118, 48)     # stripes
CREAM = (255, 240, 216)       # muzzle, chest, tail tip
INNER_EAR = (255, 170, 178)
BOX = (214, 164, 108)         # kraft cardboard front
BOX_DARK = (186, 134, 82)
BOX_DEEP = (146, 100, 58)     # box interior shadow
BOX_TAPE = (238, 205, 150)
NOSE = (244, 120, 138)
MOUTH_DARK = (122, 52, 46)    # open yawning mouth
TONGUE = (255, 140, 158)
BLUSH = (255, 130, 146)
LINE = (120, 70, 40)          # soft brown line work
WHISKER = (196, 128, 74)
WHITE = (255, 255, 255)
SHADOW = (224, 150, 92)

# ---------------------------------------------------------------- background


def draw_background():
    grad = [[None] * W for _ in range(3)]
    for p in range(3):
        grad[p] = [bytearray(W) for _ in range(H)]
    for y in range(H):
        t = (y / (H - 1)) ** 1.15
        for p in range(3):
            grad[p][y] = bytearray(
                int(BG_TOP[p] + (BG_BOT[p] - BG_TOP[p]) * t + 0.5) for _ in range(W))
    # Warm sun glow, top left.
    for y in range(H):
        for x in range(W):
            d = math.hypot(x - 150, y - 110) / 620.0
            if d < 1.0:
                s = (1.0 - d) ** 2 * 0.55
                for p in range(3):
                    grad[p][y][x] = int(grad[p][y][x] * (1 - s) + SUN[p] * s + 0.5)
    for p in range(3):
        pl = planes[p]
        for y in range(H):
            row = grad[p][y]
            wide = bytearray(SW)
            for x in range(W):
                wide[x * SS:(x + 1) * SS] = bytes((row[x],)) * SS
            for k in range(SS):
                base = (y * SS + k) * SW
                pl[base:base + SW] = wide
    # Two soft diagonal sun rays from the top left.
    polygon([(0, 0), (330, 0), (700, 1024), (330, 1024)], RAY, 0.10)
    polygon([(120, 0), (300, 0), (760, 1024), (560, 1024)], RAY, 0.08)
    # A few faint drifting dust motes in the light.
    for (mx, my, mr) in ((180, 210, 7), (255, 330, 5), (860, 180, 6),
                         (905, 300, 5), (120, 430, 5)):
        circle(mx, my, mr, WHITE, 0.5)


# ---------------------------------------------------------------- the box


def draw_box_back():
    # Back flap, leaning up behind the kitten.
    polygon([(330, 560), (700, 560), (760, 330), (390, 330)], BOX_DARK)
    polygon([(330, 560), (700, 560), (760, 330), (390, 330)], BOX, 0.0)
    # Open side flaps.
    polygon([(150, 585), (330, 560), (300, 380), (120, 430)], BOX_DARK)
    polygon([(880, 585), (700, 560), (730, 380), (910, 430)], BOX_DARK)
    # Box interior: the dark mouth the kitten curls inside.
    ellipse(512, 600, 380, 92, BOX_DEEP)
    ellipse(512, 592, 352, 76, (168, 118, 70))


def draw_box_front():
    # Front panel of the cardboard box.
    polygon([(128, 640), (896, 640), (860, 968), (164, 968)], BOX)
    # Corrugated shading lines on the front panel.
    for yy in (700, 760, 820, 880):
        stroke_segment(150, yy, 874, yy, 2.0, 2.0, BOX_DARK, 0.35)
    # Vertical packing tape down the middle.
    polygon([(492, 640), (532, 640), (528, 968), (496, 968)], BOX_TAPE, 0.85)
    stroke_segment(492, 640, 496, 968, 1.6, 1.6, BOX_DARK, 0.4)
    stroke_segment(532, 640, 528, 968, 1.6, 1.6, BOX_DARK, 0.4)
    # Soft shadow where the kitten's chin rests on the rim.
    blob(500, 648, 240, 26, (150, 102, 58), 0.30)
    # Small paper heart taped to the front, off-centre.
    hx, hy, s = 300, 830, 26
    circle(hx - s * 0.5, hy - s * 0.2, s * 0.55, (255, 122, 140), 0.95)
    circle(hx + s * 0.5, hy - s * 0.2, s * 0.55, (255, 122, 140), 0.95)
    polygon([(hx - s, hy), (hx + s, hy), (hx, hy + s * 1.05)], (255, 122, 140), 0.95)


# ---------------------------------------------------------------- the kitten


def draw_kitten_body():
    # Curled body, tucked inside the box mouth.
    ellipse(512, 660, 300, 150, FUR_SHADE)
    ellipse(512, 640, 282, 132, FUR)
    # Cream chest patch peeking above the rim.
    ellipse(512, 700, 150, 78, CREAM)
    # Ginger stripes along the curled back.
    for (sx, sy, ln) in ((300, 590, 46), (360, 566, 54), (430, 556, 58),
                         (590, 556, 58), (660, 566, 54), (720, 590, 46)):
        stroke_segment(sx, sy - ln / 2, sx, sy + ln / 2, 7, 7, FUR_DARK, 0.45)
    # Tail curling low over the right rim, cream tip just peeking up.
    tail = bezier_points((770, 655), (880, 650), (872, 560), steps=40)
    for i, (tx, ty) in enumerate(tail):
        t = i / (len(tail) - 1)
        col = CREAM if t > 0.9 else FUR_SHADE
        circle(tx, ty, 30 - 10 * t, col)
    for i, (tx, ty) in enumerate(tail):
        t = i / (len(tail) - 1)
        if t < 0.9:
            circle(tx, ty, 23 - 8 * t, FUR)


def draw_head():
    # Ears: pointed triangles leaning outward, lower halves tucked
    # under the head (drawn next), leaving clean pointed tips.
    polygon([(296, 392), (330, 236), (428, 330)], FUR_SHADE)
    polygon([(322, 372), (340, 272), (404, 336)], INNER_EAR)
    polygon([(728, 392), (694, 236), (596, 330)], FUR_SHADE)
    polygon([(702, 372), (684, 272), (620, 336)], INNER_EAR)
    # Head: shaded base, lighter face, chin resting low on the box rim.
    ellipse(512, 470, 252, 218, FUR_SHADE)
    ellipse(512, 458, 238, 204, FUR)
    # Forehead stripes.
    ellipse(470, 292, 12, 28, FUR_DARK, 0.4)
    ellipse(512, 284, 12, 32, FUR_DARK, 0.4)
    ellipse(554, 292, 12, 28, FUR_DARK, 0.4)
    # Cream muzzle and chin.
    ellipse(462, 556, 72, 46, CREAM)
    ellipse(562, 556, 72, 46, CREAM)
    ellipse(512, 584, 46, 24, CREAM)
    # Blush.
    blob(330, 540, 52, 28, BLUSH, 0.4)
    blob(694, 540, 52, 28, BLUSH, 0.4)
    # Sleepy happy closed eyes: soft upward arches.
    for cx in (408, 616):
        stroke_points(arc_points(cx, 452, 34, 195, 345, 4), 5.5, LINE)
        # Little lash flicks at the outer corners.
        stroke_segment(cx - 30, 438, cx - 44, 426, 3.0, 2.0, LINE, 0.9)
        stroke_segment(cx + 30, 438, cx + 44, 426, 3.0, 2.0, LINE, 0.9)
    # Nose.
    polygon([(486, 512), (538, 512), (512, 540)], NOSE)
    circle(486, 512, 7, NOSE)
    circle(538, 512, 7, NOSE)
    circle(512, 536, 7, NOSE)
    ellipse(500, 516, 8, 5, WHITE, 0.5)
    # The big mid-yawn mouth: wide open oval, tongue inside.
    ellipse(512, 592, 46, 56, MOUTH_DARK)
    ellipse(512, 612, 30, 34, TONGUE)
    ellipse(512, 600, 18, 12, (255, 170, 180), 0.8)
    # Whiskers, drooping sleepily.
    for (x0, y0, x1, y1) in ((340, 540, 196, 522), (334, 562, 190, 566),
                             (342, 584, 208, 612), (684, 540, 828, 522),
                             (690, 562, 834, 566), (682, 584, 816, 612)):
        stroke_segment(x0, y0, x1, y1, 2.4, 1.1, WHISKER, 0.8)


def draw_draped_paw():
    # One front paw draped lazily over the box rim, viewer right.
    stroke_segment(660, 640, 716, 726, 26, 26, FUR_SHADE)
    ellipse(722, 742, 52, 62, FUR_SHADE, 1.0, rot=0.25)
    ellipse(720, 738, 44, 54, FUR, 1.0, rot=0.25)
    # Pink toe beans: one soft pad, toe lines above it.
    ellipse(720, 766, 13, 17, (255, 155, 170), 1.0, rot=0.25)
    # Toe lines.
    for (tx, ty) in ((700, 716), (722, 710), (744, 716)):
        stroke_segment(tx, ty, tx, ty + 22, 2.0, 2.0, FUR_DARK, 0.5)


# ---------------------------------------------------------------- output


def downscale():
    rows = []
    for y in range(H):
        acc = [None, None, None]
        for k in range(SS):
            base = (y * SS + k) * SW
            for p in range(3):
                pl = planes[p]
                hs = [sum(pl[base + i:base + i + SS]) for i in range(0, SW, SS)]
                acc[p] = hs if acc[p] is None else [a2 + b2 for a2, b2 in zip(acc[p], hs)]
        row = bytearray(W * 3)
        for p in range(3):
            vals = bytes(v >> 4 for v in acc[p])
            row[p::3] = vals
        rows.append(bytes(row))
    return rows


def write_png(rows, path):
    raw = b"".join(b"\x00" + r for r in rows)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
           + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def main():
    draw_background()
    draw_box_back()
    draw_kitten_body()
    draw_box_front()
    draw_head()
    draw_draped_paw()
    rows = downscale()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    write_png(rows, os.path.join(out_dir, "entry.png"))


if __name__ == "__main__":
    main()
