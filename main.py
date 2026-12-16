#!/usr/bin/env python3
"""Snowman ice-cream seller on a beach, bravely pretending not to melt.

Pure stdlib rasterizer: shapes are scanline-filled at 2x supersampling,
box-downscaled to 1024x1024, and encoded as PNG with zlib/struct.
"""

import math
import os
import struct
import zlib

SS = 2                      # supersample factor
W = H = 1024
SW, SH = W * SS, H * SS
buf = bytearray(SW * SH * 3)

# palette
INK = (43, 58, 74)
WHITE = (255, 255, 255)
SNOW = (250, 253, 255)
SNOW_SHADE = (196, 224, 242)
SNOW_DEEP = (155, 196, 228)
PUDDLE = (170, 216, 240)
CARROT = (245, 124, 32)
CARROT_DK = (205, 84, 20)
BROWN = (110, 72, 40)
BROWN_DK = (82, 52, 28)
RED = (232, 72, 72)
RED_DK = (196, 48, 56)
PINK = (250, 168, 190)
CHEEK = (252, 196, 198)
TEAL = (32, 168, 176)
MINT = (150, 226, 190)
CHOC = (120, 76, 48)
WAFFLE = (222, 166, 96)
WAFFLE_DK = (186, 128, 64)
SAND_SHADOW = (232, 196, 132)
YELLOW = (255, 205, 64)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _span(y, x0, x1, color):
    if y < 0 or y >= SH:
        return
    x0 = max(0, int(x0))
    x1 = min(SW - 1, int(x1))
    if x1 < x0:
        return
    i = (y * SW + x0) * 3
    buf[i:i + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)


def rect(x0, y0, x1, y1, color):
    # inclusive bounds in output coords -> cover the full supersampled block
    x0, y0 = int(x0 * SS), int(y0 * SS)
    x1, y1 = int((x1 + 1) * SS) - 1, int((y1 + 1) * SS) - 1
    for y in range(max(0, y0), min(SH, y1 + 1)):
        _span(y, x0, x1, color)


def ellipse(cx, cy, rx, ry, color):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    y0, y1 = int(cy - ry), int(cy + ry)
    for y in range(max(0, y0), min(SH, y1 + 1)):
        t = (y - cy) / ry
        if abs(t) >= 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        _span(y, cx - dx, cx + dx, color)


def circle(cx, cy, r, color):
    ellipse(cx, cy, r, r, color)


def polygon(points, color):
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    for y in range(max(0, int(min(ys))), min(SH, int(max(ys)) + 1)):
        nodes = []
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            if (y1 <= y < y2) or (y2 <= y < y1):
                nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            _span(y, nodes[i], nodes[i + 1], color)


def line(p1, p2, width, color):
    """Thick round-capped line via offset polygon + end circles."""
    x1, y1 = p1
    x2, y2 = p2
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy) or 1
    nx, ny = -dy / length * width / 2, dx / length * width / 2
    polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
             (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color)
    circle(x1, y1, width / 2, color)
    circle(x2, y2, width / 2, color)


def polyline(points, width, color):
    for a, b in zip(points, points[1:]):
        line(a, b, width, color)


def arc(cx, cy, rx, ry, a0, a1, width, color, steps=40):
    pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / steps),
            cy + ry * math.sin(a0 + (a1 - a0) * i / steps))
           for i in range(steps + 1)]
    polyline(pts, width, color)


def rounded_rect(x0, y0, x1, y1, r, color):
    rect(x0 + r, y0, x1 - r, y1, color)
    rect(x0, y0 + r, x1, y1 - r, color)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                   (x0 + r, y1 - r), (x1 - r, y1 - r)):
        circle(cx, cy, r, color)


def outlined_ellipse(cx, cy, rx, ry, fill, outline=INK, ow=5):
    ellipse(cx, cy, rx + ow, ry + ow, outline)
    ellipse(cx, cy, rx, ry, fill)


def teardrop(cx, cy, r, color, flip=False):
    """Round bottom, pointy top (sweat / melt drip)."""
    s = -1 if flip else 1
    polygon([(cx - r * 0.82, cy + s * r * 0.25),
             (cx, cy - s * r * 1.9),
             (cx + r * 0.82, cy + s * r * 0.25)], color)
    circle(cx, cy + s * r * 0.25, r * 0.85, color)
    circle(cx - r * 0.3, cy + s * r * 0.05, r * 0.28, WHITE)


def cone(cx, cy, scale, scoop_colors):
    """Ice-cream cone; (cx, cy) is the top rim centre."""
    w = 34 * scale
    h = 78 * scale
    polygon([(cx - w, cy), (cx + w, cy), (cx, cy + h)], WAFFLE)
    polygon([(cx - w, cy), (cx + w, cy), (cx, cy + h)], WAFFLE)
    # waffle cross-hatch
    for t in (0.25, 0.5, 0.75):
        y = cy + h * t
        half = w * (1 - t)
        line((cx - half, y), (cx + half, y - 10 * scale), 3 * scale, WAFFLE_DK)
        line((cx - half, y - 10 * scale), (cx + half, y), 3 * scale, WAFFLE_DK)
    # rim
    ellipse(cx, cy, w + 3 * scale, 9 * scale, WAFFLE_DK)
    # scoops stacked
    y = cy - 26 * scale
    for i, c in enumerate(scoop_colors):
        r = (36 - i * 7) * scale
        circle(cx, y, r, c)
        # drip scallops on scoop bottom
        for dx in (-0.55, 0, 0.55):
            circle(cx + dx * r, y + r * 0.78, r * 0.34, c)
        circle(cx - r * 0.35, y - r * 0.35, r * 0.3,
               lerp(c, WHITE, 0.55))
        y -= r * 1.25
    # cherry on top
    circle(cx + 6 * scale, y + 14 * scale, 9 * scale, RED_DK)
    arc(cx + 6 * scale, y + 6 * scale, 8 * scale, 10 * scale,
        -math.pi / 2, 0.4, 3 * scale, BROWN_DK, steps=12)


def background():
    # sky / sea / sand vertical gradients, one row band at a time
    for y in range(H):
        if y < 380:
            c = lerp((96, 186, 240), (196, 238, 252), y / 380)
        elif y < 585:
            c = lerp((24, 150, 178), (84, 204, 206), (y - 380) / 205)
        else:
            c = lerp((252, 226, 160), (246, 204, 128), (y - 585) / 439)
        rect(0, y, W - 1, y, c)
    # sun with rays, top right
    for i in range(12):
        a = i * math.pi / 6
        line((888 + 92 * math.cos(a), 118 + 92 * math.sin(a)),
             (888 + 122 * math.cos(a), 118 + 122 * math.sin(a)),
             11, (255, 190, 60))
    circle(888, 118, 78, YELLOW)
    circle(888, 118, 66, (255, 222, 110))
    # sun's smug grin
    circle(866, 108, 7, INK)
    circle(910, 108, 7, INK)
    arc(888, 118, 34, 26, 0.25, math.pi - 0.25, 7, INK, steps=24)
    # clouds
    for cx, cy, s in ((170, 110, 1.0), (520, 72, 0.75), (700, 180, 0.6)):
        for dx, dy, r in ((-58, 12, 36), (0, -12, 50), (58, 12, 38), (0, 18, 44)):
            circle(cx + dx * s, cy + dy * s, r * s, WHITE)
    # seagulls
    for cx, cy, s in ((330, 170, 1.0), (640, 120, 0.8), (120, 250, 0.7)):
        arc(cx - 22 * s, cy, 24 * s, 15 * s, math.pi * 1.08, math.pi * 1.92, 5, INK, steps=16)
        arc(cx + 22 * s, cy, 24 * s, 15 * s, math.pi * 1.08, math.pi * 1.92, 5, INK, steps=16)
    # sea sparkle + foam waves
    for row, (wy, amp) in enumerate(((420, 7), (478, 9), (540, 11))):
        pts = [(x, wy + amp * math.sin(x / 55 + row * 2)) for x in range(-10, W + 11, 22)]
        polyline(pts, 6, (225, 250, 252))
    for x, y in ((90, 450), (250, 505), (820, 455), (930, 520), (700, 415)):
        line((x - 26, y), (x + 26, y), 6, (200, 242, 248))
    # shoreline foam
    pts = [(x, 588 + 8 * math.sin(x / 70)) for x in range(-10, W + 11, 24)]
    polyline(pts, 13, WHITE)
    # sand speckles
    for i in range(90):
        x = (i * 173 + 41) % W
        y = 640 + (i * 97) % 360
        ellipse(x, y, 5, 2.5, SAND_SHADOW)


def umbrella():
    # pole, tilted
    line((232, 884), (188, 348), 13, BROWN)
    line((232, 884), (188, 348), 6, (150, 104, 62))
    # canopy: alternating wedges fanning from apex
    apex = (186, 322)
    rim = []
    for i in range(13):
        a = math.pi + i * math.pi / 12          # left -> right over the top
        rim.append((apex[0] + 176 * math.cos(a), apex[1] + 122 * math.sin(a) + 62))
    for i in range(12):
        color = RED if i % 2 == 0 else WHITE
        polygon([apex, rim[i], rim[i + 1]], color)
    polyline(rim, 6, RED_DK)
    line(apex, rim[0], 6, RED_DK)
    line(apex, rim[-1], 6, RED_DK)
    circle(apex[0], apex[1] - 12, 11, RED_DK)
    line((apex[0], apex[1] - 12), (apex[0], apex[1] + 4), 6, BROWN_DK)


def cart():
    # shadow
    ellipse(838, 902, 168, 30, SAND_SHADOW)
    # body
    rounded_rect(716, 656, 962, 852, 20, INK)
    rounded_rect(723, 663, 955, 845, 16, (255, 248, 236))
    rect(723, 663, 955, 706, TEAL)
    # striped awning
    for i in range(6):
        x0 = 700 + i * 47
        color = RED if i % 2 == 0 else WHITE
        polygon([(x0, 622), (x0 + 47, 622), (x0 + 58, 558), (x0 + 11, 558)], color)
        circle(x0 + 23, 622, 15, color)
    line((700, 558), (982, 558), 7, RED_DK)
    line((716, 656), (716, 558), 8, BROWN_DK)
    line((962, 656), (962, 558), 8, BROWN_DK)
    # sign with a cone icon (no text)
    rounded_rect(772, 716, 906, 828, 14, INK)
    rounded_rect(778, 722, 900, 822, 11, WHITE)
    cone(839, 786, 0.62, [PINK])
    # tubs of flavours along the counter
    for i, c in enumerate((PINK, MINT, CHOC)):
        cx = 758 + i * 62
        ellipse(cx, 640, 27, 13, INK)
        ellipse(cx, 638, 24, 11, c)
        circle(cx - 8, 634, 5, lerp(c, WHITE, 0.6))
    # wheels + handle
    for cx in (770, 908):
        circle(cx, 878, 34, INK)
        circle(cx, 878, 22, (190, 200, 210))
        circle(cx, 878, 8, INK)
        for a in (0, math.pi / 2, math.pi, 3 * math.pi / 2):
            line((cx, 878), (cx + 20 * math.cos(a), 878 + 20 * math.sin(a)), 5, INK)
    line((716, 760), (668, 800), 10, BROWN_DK)
    circle(664, 802, 9, BROWN)


def snowman():
    cx = 462
    # ground shadow + melt puddle he is standing in
    ellipse(cx + 16, 938, 300, 46, SAND_SHADOW)
    outlined_ellipse(cx, 926, 292, 52, PUDDLE, SNOW_DEEP, 4)
    ellipse(cx - 60, 918, 190, 34, lerp(PUDDLE, WHITE, 0.45))
    for dx, r in ((-268, 26), (252, 32), (150, 20), (-150, 18)):
        outlined_ellipse(cx + dx, 940, r, r * 0.42, PUDDLE, SNOW_DEEP, 3)
    # sun glints dancing on the meltwater
    for dx, dy, half in ((-190, 932, 34), (-40, 948, 46), (120, 930, 30),
                         (210, 950, 24), (-120, 956, 26)):
        line((cx + dx - half, dy), (cx + dx + half, dy), 6, WHITE)

    # stick arms first (behind body): left arm waves, right holds a cone out
    line((cx - 128, 560), (cx - 252, 452), 17, BROWN)
    for a in (-0.9, -0.35, 0.25):
        line((cx - 252, 452),
             (cx - 252 + 52 * math.cos(a - 1.9), 452 + 52 * math.sin(a - 1.9)),
             10, BROWN)
    line((cx + 128, 575), (cx + 238, 500), 17, BROWN)
    for a in (-0.5, 0.1, 0.7):
        line((cx + 238, 500),
             (cx + 238 + 26 * math.cos(a - 0.6), 500 + 26 * math.sin(a - 0.6)),
             10, BROWN)

    # body: three snowballs, shade crescent on the lower right of each
    for cy, rx, ry in ((762, 212, 168), (572, 156, 142), (392, 118, 112)):
        ellipse(cx + 7, cy + 9, rx + 5, ry + 5, INK)
        ellipse(cx, cy, rx, ry, SNOW_SHADE)
        ellipse(cx - 14, cy - 12, rx - 16, ry - 14, SNOW)
        ellipse(cx - rx * 0.42, cy - ry * 0.45, rx * 0.3, ry * 0.2, WHITE)

    # melting slump: sagging drip skirt where belly meets base
    for dx in (-150, -88, -26, 40, 104, 158):
        teardrop(cx + dx, 838 + abs(dx) // 9, 17, SNOW)
        teardrop(cx + dx, 838 + abs(dx) // 9, 11, lerp(SNOW, PUDDLE, 0.5))

    # striped vendor apron on the belly
    polygon([(cx - 92, 512), (cx + 92, 512), (cx + 118, 692), (cx - 118, 692)], WHITE)
    for i in range(5):
        x0 = cx - 92 + i * 37
        polygon([(x0, 512), (x0 + 19, 512),
                 (x0 + 19 + (i - 2) * 6, 692), (x0 + (i - 2) * 6, 692)],
                TEAL if i % 2 == 0 else lerp(TEAL, WHITE, 0.55))
    polyline([(cx - 92, 512), (cx + 92, 512), (cx + 118, 692), (cx - 118, 692),
              (cx - 92, 512)], 6, INK)
    line((cx - 92, 512), (cx - 60, 462), 9, TEAL)   # apron straps
    line((cx + 92, 512), (cx + 60, 462), 9, TEAL)
    # pocket with a spare cone poking out
    rounded_rect(cx - 42, 616, cx + 42, 678, 10, INK)
    rounded_rect(cx - 37, 621, cx + 37, 673, 8, lerp(TEAL, WHITE, 0.75))
    cone(cx, 622, 0.42, [MINT])

    # bow tie
    polygon([(cx - 8, 492), (cx - 62, 468), (cx - 62, 516)], RED)
    polygon([(cx + 8, 492), (cx + 62, 468), (cx + 62, 516)], RED)
    circle(cx, 492, 14, RED_DK)

    # buttons peeking beside the apron
    for dy in (548, 606):
        circle(cx - 132, dy, 10, INK)
        circle(cx + 132, dy, 10, INK)

    # ---- face: forced grin, worried brows, drooping carrot ----
    # cheeks
    ellipse(cx - 86, 424, 22, 14, CHEEK)
    ellipse(cx + 88, 424, 22, 14, CHEEK)
    # eyes glancing up at the sun
    for dx in (-44, 44):
        circle(cx + dx, 366, 13, INK)
        circle(cx + dx + 5, 360, 5, WHITE)
    # raised worried brows
    arc(cx - 44, 344, 26, 14, math.pi * 1.12, math.pi * 1.95, 8, INK, steps=16)
    arc(cx + 44, 344, 26, 14, math.pi * 1.05, math.pi * 1.88, 8, INK, steps=16)
    # drooping carrot nose, tip sagging toward the grin
    polygon([(cx - 8, 388), (cx + 126, 436), (cx, 418)], CARROT)
    polyline([(cx - 8, 388), (cx + 126, 436), (cx, 418)], 5, CARROT_DK)
    for t in (0.3, 0.55, 0.78):
        x = cx + 126 * t
        line((x, 388 + 48 * t + 4), (x - 6, 418 + 18 * t - 6), 5, CARROT_DK)
    circle(cx + 126, 442, 6, PUDDLE)      # drip on the carrot tip
    # huge forced grin with clenched teeth, low on the face
    ellipse(cx - 14, 464, 56, 27, INK)
    ellipse(cx - 14, 459, 50, 22, WHITE)
    for dx in (-32, -11, 11, 32):
        line((cx - 14 + dx, 442), (cx - 14 + dx, 476), 4, (170, 190, 205))
    line((cx - 62, 459), (cx + 34, 459), 4, (170, 190, 205))
    # grin corner creases
    arc(cx - 78, 456, 13, 16, -0.7, 1.1, 6, INK, steps=12)
    arc(cx + 50, 456, 13, 16, math.pi - 1.1, math.pi + 0.7, 6, INK, steps=12)

    # little vendor cap, sliding off as he melts
    ellipse(cx - 52, 294, 62, 27, RED)
    ellipse(cx - 52, 287, 54, 22, lerp(RED, WHITE, 0.18))
    polygon([(cx - 114, 302), (cx + 12, 286), (cx + 18, 302), (cx - 108, 318)], RED_DK)
    circle(cx - 52, 266, 12, WHITE)

    # melt drips running down head and belly
    for dx, dy, r in ((-104, 420, 13), (108, 396, 11), (-142, 612, 14),
                      (146, 648, 12), (-70, 322, 10)):
        teardrop(cx + dx, dy, r, PUDDLE)
    # sweat drops flying off
    for dx, dy, r in ((-148, 330, 15), (152, 316, 17), (-168, 408, 12),
                      (176, 428, 13), (128, 262, 12)):
        teardrop(cx + dx, dy, r, (96, 186, 240))
    # heat wiggles above his head
    for dx in (-60, 0, 60):
        pts = [(cx + dx + 9 * math.sin(t / 16), 238 - t) for t in range(0, 58, 8)]
        polyline(pts, 6, (245, 150, 80))

    # the cone he is proudly holding out (also melting)
    cone(cx + 240, 472, 1.0, [PINK, MINT])
    teardrop(cx + 276, 528, 10, PINK)


def foreground():
    # beach ball, bottom left
    circle(118, 916, 56, INK)
    circle(118, 916, 51, WHITE)
    polygon([(118, 865), (160, 888), (140, 952), (118, 967)], RED)
    polygon([(118, 865), (76, 888), (96, 952), (118, 967)], TEAL)
    circle(118, 878, 13, YELLOW)
    # bucket and spade
    polygon([(152, 788), (220, 788), (209, 854), (163, 854)], RED)
    ellipse(186, 788, 36, 11, RED_DK)
    ellipse(186, 786, 28, 8, SAND_SHADOW)
    line((222, 782), (240, 828), 9, TEAL)
    polygon([(240, 828), (258, 808), (268, 834), (248, 848)], TEAL)
    # starfish
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        r = 34 if i % 2 == 0 else 15
        pts.append((880 + r * math.cos(a), 966 + r * math.sin(a)))
    polygon(pts, (250, 150, 70))
    circle(880, 966, 7, (230, 110, 50))
    # shells
    for x, y in ((72, 664), (652, 668), (56, 826)):
        arc(x, y, 20, 15, math.pi, 2 * math.pi, 6, PINK, steps=18)
        line((x - 20, y), (x + 20, y), 5, PINK)


def downscale():
    out = bytearray(W * H * 3)
    stride = SW * 3
    for y in range(H):
        top = (2 * y) * stride
        bot = top + stride
        o = y * W * 3
        for x in range(W):
            i = top + x * 6
            j = bot + x * 6
            out[o] = (buf[i] + buf[i + 3] + buf[j] + buf[j + 3] + 2) >> 2
            out[o + 1] = (buf[i + 1] + buf[i + 4] + buf[j + 1] + buf[j + 4] + 2) >> 2
            out[o + 2] = (buf[i + 2] + buf[i + 5] + buf[j + 2] + buf[j + 5] + 2) >> 2
            o += 3
    return bytes(out)


def write_png(path, pixels):
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        raw += pixels[y * W * 3:(y + 1) * W * 3]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    background()
    umbrella()
    cart()
    snowman()
    foreground()
    pixels = downscale()
    try:
        os.makedirs("/output", exist_ok=True)
        write_png("/output/entry.png", pixels)
    except OSError:
        write_png("entry.png", pixels)


if __name__ == "__main__":
    main()
