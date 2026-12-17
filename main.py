#!/usr/bin/env python3
"""Night Shift Operator: a retro-futuristic mission patch.

Pure standard library. A small scanline rasterizer draws the emblem at
twice the final size, box-downsamples it for clean edges, and writes a
1024x1024 PNG to $MAKEFUN_OUTPUT_DIR/entry.png.
"""
import math
import os
import struct
import zlib

S = 2                 # supersample factor
W = 1024 * S          # working canvas edge
buf = bytearray(W * W * 3)


def C(hexs):
    return bytes(int(hexs[i:i + 2], 16) for i in (0, 2, 4))


BG = C('10182e')      # deep night navy, outside the patch
BAND = C('f2e3c6')    # cream lettering band
FIELD = C('1b2a52')   # scene field
INK = C('14213d')     # lettering / outlines
CORAL = C('e4572e')
AMBER = C('f2a541')
TEAL = C('2a9d8f')
TEAL_D = C('1f7a6d')
CREAM = C('f7efdd')
VISOR = C('10182e')
SHEEN = C('2c4a7c')


def span(y, x0, x1, col):
    if y < 0 or y >= W:
        return
    x0 = max(0, int(round(x0)))
    x1 = min(W - 1, int(round(x1)))
    if x1 < x0:
        return
    i = (y * W + x0) * 3
    buf[i:i + (x1 - x0 + 1) * 3] = col * (x1 - x0 + 1)


def rect(x0, y0, x1, y1, col):
    for y in range(int(y0 * S), int(y1 * S) + 1):
        span(y, x0 * S, x1 * S, col)


def circle(cx, cy, r, col):
    cx, cy, r = cx * S, cy * S, r * S
    for y in range(int(cy - r), int(cy + r) + 1):
        dy = y - cy
        if abs(dy) > r:
            continue
        dx = math.sqrt(r * r - dy * dy)
        span(y, cx - dx, cx + dx, col)


def ring(cx, cy, r_out, r_in, col):
    cx, cy, ro, ri = cx * S, cy * S, r_out * S, r_in * S
    for y in range(int(cy - ro), int(cy + ro) + 1):
        dy = y - cy
        if abs(dy) > ro:
            continue
        dxo = math.sqrt(ro * ro - dy * dy)
        if abs(dy) < ri:
            dxi = math.sqrt(ri * ri - dy * dy)
            span(y, cx - dxo, cx - dxi, col)
            span(y, cx + dxi, cx + dxo, col)
        else:
            span(y, cx - dxo, cx + dxo, col)


def poly(points, col):
    pts = [(x * S, y * S) for x, y in points]
    ys = [p[1] for p in pts]
    for y in range(int(min(ys)), int(max(ys)) + 1):
        xs = []
        for i in range(len(pts)):
            x0, y0 = pts[i]
            x1, y1 = pts[(i + 1) % len(pts)]
            if (y0 <= y < y1) or (y1 <= y < y0):
                xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            span(y, xs[i], xs[i + 1], col)


def line(x0, y0, x1, y1, w, col):
    steps = max(1, int(math.hypot(x1 - x0, y1 - y0) / max(1.0, w * 0.35)))
    for i in range(steps + 1):
        t = i / steps
        circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, w / 2, col)


def path(points, w, col):
    for a, b in zip(points, points[1:]):
        line(a[0], a[1], b[0], b[1], w, col)


def arc(cx, cy, r, a0, a1, w, col):
    steps = max(8, int(abs(a1 - a0) * r / max(1.0, w * 0.35)))
    prev = None
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        p = (cx + r * math.cos(a), cy + r * math.sin(a))
        if prev:
            line(prev[0], prev[1], p[0], p[1], w, col)
        prev = p


def star(cx, cy, r, col):
    pts = []
    for i in range(8):
        rr = r if i % 2 == 0 else r * 0.34
        a = -math.pi / 2 + i * math.pi / 4
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    poly(pts, col)


def crescent(cx, cy, r, col, bg):
    circle(cx, cy, r, col)
    circle(cx + r * 0.45, cy - r * 0.28, r * 0.82, bg)


# Stroke font: glyph box x 0..0.7, y 0 (top) .. 1 (bottom).
GLYPH = {
    'A': [[(0, 1), (0.35, 0), (0.7, 1)], [(0.16, 0.64), (0.54, 0.64)]],
    'E': [[(0.66, 0), (0, 0), (0, 1), (0.66, 1)], [(0, 0.5), (0.52, 0.5)]],
    'F': [[(0.66, 0), (0, 0), (0, 1)], [(0, 0.5), (0.52, 0.5)]],
    'G': [[(0.68, 0.3), (0.6, 0.13), (0.42, 0.04), (0.24, 0.05), (0.09, 0.17),
           (0.03, 0.38), (0.03, 0.64), (0.1, 0.85), (0.26, 0.96), (0.46, 0.96),
           (0.62, 0.88), (0.68, 0.74), (0.68, 0.56), (0.42, 0.56)]],
    'H': [[(0, 0), (0, 1)], [(0.7, 0), (0.7, 1)], [(0, 0.5), (0.7, 0.5)]],
    'I': [[(0.12, 0), (0.58, 0)], [(0.35, 0), (0.35, 1)], [(0.12, 1), (0.58, 1)]],
    'N': [[(0, 1), (0, 0), (0.7, 1), (0.7, 0)]],
    'O': [[(0.24, 0.03), (0.46, 0.03), (0.62, 0.14), (0.68, 0.34), (0.68, 0.66),
           (0.62, 0.86), (0.46, 0.97), (0.24, 0.97), (0.08, 0.86), (0.02, 0.66),
           (0.02, 0.34), (0.08, 0.14), (0.24, 0.03)]],
    'P': [[(0, 1), (0, 0), (0.52, 0), (0.7, 0.16), (0.7, 0.4), (0.52, 0.56),
           (0, 0.56)]],
    'R': [[(0, 1), (0, 0), (0.52, 0), (0.7, 0.16), (0.7, 0.4), (0.52, 0.56),
           (0, 0.56)], [(0.38, 0.56), (0.7, 1)]],
    'S': [[(0.64, 0.18), (0.54, 0.07), (0.36, 0.03), (0.18, 0.07), (0.07, 0.2),
           (0.08, 0.36), (0.2, 0.47), (0.4, 0.53), (0.58, 0.6), (0.66, 0.72),
           (0.62, 0.88), (0.48, 0.96), (0.28, 0.97), (0.12, 0.92), (0.04, 0.8)]],
    'T': [[(0, 0), (0.7, 0)], [(0.35, 0), (0.35, 1)]],
    '0': [[(0.24, 0.03), (0.46, 0.03), (0.62, 0.14), (0.68, 0.34), (0.68, 0.66),
           (0.62, 0.86), (0.46, 0.97), (0.24, 0.97), (0.08, 0.86), (0.02, 0.66),
           (0.02, 0.34), (0.08, 0.14), (0.24, 0.03)]],
    '3': [[(0.08, 0.12), (0.3, 0.02), (0.55, 0.08), (0.62, 0.26), (0.5, 0.44),
           (0.3, 0.5)],
          [(0.3, 0.5), (0.52, 0.56), (0.64, 0.74), (0.52, 0.94), (0.26, 0.98),
           (0.06, 0.88)]],
    ' ': [],
}


def glyph(ch, cx, cy, size, w, col, rot=0.0):
    cr, sr = math.cos(rot), math.sin(rot)
    for stroke in GLYPH[ch]:
        pts = []
        for gx, gy in stroke:
            lx, ly = (gx - 0.35) * size, (gy - 0.5) * size
            pts.append((cx + lx * cr - ly * sr, cy + lx * sr + ly * cr))
        path(pts, w, col)


def arc_text(text, cx, cy, r, size, w, col, top=True):
    step = (size * 0.92) / r
    total = step * (len(text) - 1)
    for i, ch in enumerate(text):
        if top:
            a = -math.pi / 2 - total / 2 + i * step
            rot = a + math.pi / 2
        else:
            a = math.pi / 2 + total / 2 - i * step
            rot = a - math.pi / 2
        glyph(ch, cx + r * math.cos(a), cy + r * math.sin(a), size, w, col, rot)


def flat_text(text, cx, cy, size, w, col):
    adv = size * 0.92
    x = cx - adv * (len(text) - 1) / 2
    for ch in text:
        if ch == ':':
            circle(x, cy - size * 0.22, w * 0.62, col)
            circle(x, cy + size * 0.22, w * 0.62, col)
        else:
            glyph(ch, x, cy, size, w, col)
        x += adv


def draw():
    cx = cy = 512
    rect(0, 0, 1024, 1024, BG)
    for (x, y, r) in [(70, 90, 7), (950, 120, 9), (90, 930, 8), (940, 900, 7)]:
        star(x, y, r, AMBER)

    # Patch body: cream lettering band around a navy scene.
    circle(cx, cy, 482, BAND)
    circle(cx, cy, 368, FIELD)

    # Retro sun: horizontal screen-print stripes clipped to a disc.
    for i, col in enumerate([AMBER, CORAL, AMBER, CORAL, TEAL]):
        y_top = 238 + i * 52
        for yy in range(y_top, y_top + 34):
            dy = yy - 486
            if abs(dy) >= 252:
                continue
            dx = math.sqrt(252 * 252 - dy * dy)
            span(yy * S, (cx - dx) * S, (cx + dx) * S, col)
            span(yy * S + 1, (cx - dx) * S, (cx + dx) * S, col)

    # Horizon rules low in the scene.
    rect(cx - 368, 742, cx + 368, 756, TEAL)
    rect(cx - 368, 770, cx + 368, 780, AMBER)

    # Night sky details.
    crescent(296, 308, 42, AMBER, FIELD)
    for (x, y, r) in [(372, 262, 13), (716, 428, 12), (262, 486, 11),
                      (742, 548, 11), (640, 252, 10)]:
        star(x, y, r, CREAM)

    # Orbit swoosh passing behind the operator on the right.
    arc(cx, cy + 30, 318, math.radians(-38), math.radians(38), 13, TEAL)

    # Suit and chest console.
    poly([(352, 800), (386, 668), (638, 668), (672, 800)], TEAL)
    poly([(352, 800), (386, 668), (452, 668), (452, 800)], TEAL_D)
    circle(388, 714, 30, CORAL)
    circle(636, 714, 30, CORAL)
    circle(388, 714, 14, CREAM)
    circle(636, 714, 14, CREAM)
    poly([(430, 800), (448, 706), (576, 706), (594, 800)], INK)
    circle(512, 742, 27, CREAM)
    circle(512, 742, 20, FIELD)
    line(512, 742, 526, 728, 6, AMBER)
    circle(468, 782, 10, CORAL)
    circle(512, 782, 10, AMBER)
    circle(556, 782, 10, TEAL)

    # Collar plate with the shift clock.
    rect(428, 628, 596, 680, AMBER)

    # Helmet dome and visor face.
    circle(cx, 452, 178, CREAM)
    ring(cx, 452, 178, 162, INK)
    poly([(396, 392), (628, 392), (612, 540), (560, 592), (464, 592),
          (412, 540)], VISOR)
    poly([(430, 408), (492, 408), (448, 520), (420, 520)], SHEEN)
    circle(468, 478, 21, AMBER)
    circle(556, 478, 21, AMBER)
    circle(468, 478, 9, VISOR)
    circle(556, 478, 9, VISOR)
    for i in range(4):                      # mouth grille
        line(484 + i * 19, 548, 484 + i * 19, 566, 7, TEAL)

    # Comms headset.
    arc(cx, 452, 196, math.radians(180), math.radians(360), 20, CORAL)
    rect(300, 428, 344, 540, CORAL)
    rect(680, 428, 724, 540, CORAL)
    rect(312, 452, 344, 516, AMBER)
    rect(680, 452, 712, 516, AMBER)

    # Antenna tipped with a crescent.
    line(612, 318, 668, 232, 11, CREAM)
    crescent(684, 214, 30, AMBER, FIELD)

    # Orbit swoosh in front on the left, with its satellite.
    arc(cx, cy + 30, 318, math.radians(128), math.radians(196), 13, CORAL)
    circle(238, 640, 17, AMBER)
    ring(238, 640, 17, 11, CORAL)

    # Repaint the band over anything that spilled out of the scene,
    # then the stitched rings and lettering.
    ring(cx, cy, 482, 368, BAND)
    ring(cx, cy, 482, 468, CORAL)
    ring(cx, cy, 368, 356, CORAL)
    for i in range(72):
        if i % 2 == 0:
            a = i * 2 * math.pi / 72
            arc(cx, cy, 452, a, a + 0.045, 5, INK)
    arc_text('NIGHT SHIFT', cx, cy, 414, 74, 15, INK, top=True)
    arc_text('OPERATOR', cx, cy, 414, 74, 15, INK, top=False)
    star(98, 512, 26, CORAL)
    star(926, 512, 26, CORAL)
    flat_text('03:00', cx, 654, 34, 8, INK)
    return buf


def downsample(src):
    out = bytearray(1024 * 1024 * 3)
    for y in range(1024):
        r0 = (2 * y) * W * 3
        r1 = (2 * y + 1) * W * 3
        o = y * 1024 * 3
        for x in range(1024):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = o + 3 * x
            out[j] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
            out[j + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4]) >> 2
            out[j + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5]) >> 2
    return out


def write_png(path, rgb):
    raw = bytearray()
    for y in range(1024):
        raw.append(0)
        raw += rgb[y * 3072:(y + 1) * 3072]

    def chunk(tag, data):
        return (struct.pack('>I', len(data)) + tag + data +
                struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff))

    png = b'\x89PNG\r\n\x1a\n'
    png += chunk(b'IHDR', struct.pack('>IIBBBBB', 1024, 1024, 8, 2, 0, 0, 0))
    png += chunk(b'IDAT', zlib.compress(bytes(raw), 9))
    png += chunk(b'IEND', b'')
    with open(path, 'wb') as f:
        f.write(png)


def main():
    out_dir = os.environ.get('MAKEFUN_OUTPUT_DIR', '/output')
    os.makedirs(out_dir, exist_ok=True)
    write_png(os.path.join(out_dir, 'entry.png'), downsample(draw()))


if __name__ == '__main__':
    main()
