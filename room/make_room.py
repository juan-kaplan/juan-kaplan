"""My room, drawn in isometric view, with a window that shows the real weather in Buenos Aires.

Usage: python3 make_room.py [--weather clear|cloudy|rain|storm|fog] [--hour 0-23]
Without flags it asks open-meteo.com for the current weather. Needs Pillow. Writes room.webp.
"""
import argparse, json, math, random, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

W, H, K = 960, 900, 2           # output size, supersampling
FPS, SECONDS = 20, 12           # every motion below repeats a whole number of times in SECONDS
S, OX, OY = 52, 480, 340        # isometric scale and the screen position of the back corner
ROOM, TALL = 10.0, 6.1
TAU = math.tau


def iso(x, y, z=0.0):
    return ((OX + (x - y) * 0.866 * S) * K, (OY + (x + y) * 0.5 * S - z * S) * K)


def shade(c, f):
    c = c.lstrip("#")
    return tuple(max(0, min(255, int(int(c[i:i + 2], 16) * f))) for i in (0, 2, 4))


def poly(d, pts, fill, outline=None):
    d.polygon([iso(*p) for p in pts], fill=fill, outline=outline)


def line(d, pts, fill, width):
    d.line([iso(*p) for p in pts], fill=fill, width=int(width * K), joint="curve")


def box(d, x, y, z, dx, dy, dz, colour):
    """A box seen from the front right: top, left face, right face."""
    X, Y, Z = x + dx, y + dy, z + dz
    poly(d, [(x, Y, z), (X, Y, z), (X, Y, Z), (x, Y, Z)], shade(colour, .78))
    poly(d, [(X, y, z), (X, Y, z), (X, Y, Z), (X, y, Z)], shade(colour, .58))
    poly(d, [(x, y, Z), (X, y, Z), (X, Y, Z), (x, Y, Z)], shade(colour, 1.0))


def dot(d, p, r, fill):
    a, b = iso(*p)
    d.ellipse((a - r * K, b - r * K, a + r * K, b + r * K), fill=fill)


def font(size, bold=True):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    for path in (f"/usr/share/fonts/truetype/dejavu/{name}", name):
        try:
            return ImageFont.truetype(path, size * K)
        except OSError:
            pass
    return ImageFont.load_default(size * K)


def current_weather():
    url = ("https://api.open-meteo.com/v1/forecast?latitude=-34.61&longitude=-58.38"
           "&current=temperature_2m,weather_code&timezone=America%2FArgentina%2FBuenos_Aires")
    try:
        with urllib.request.urlopen(url, timeout=15) as r:
            cur = json.load(r)["current"]
        code = cur["weather_code"]
        kind = ("storm" if code >= 95 else "rain" if code >= 51 else "fog" if code in (45, 48)
                else "cloudy" if code >= 2 else "clear")
        return kind, round(cur["temperature_2m"])
    except Exception as e:
        print("weather unavailable, drawing a clear sky:", e)
        return "clear", None


def sky_colours(hour, kind):
    if 7 <= hour < 18:
        top, low = (74, 144, 214), (176, 214, 240)
    elif hour in (6, 18, 19):
        top, low = (60, 62, 128), (244, 150, 104)
    else:
        top, low = (10, 16, 44), (38, 52, 96)
    if kind in ("cloudy", "rain", "storm", "fog"):
        f = {"cloudy": .45, "fog": .65, "rain": .7, "storm": .85}[kind]
        grey = (130, 140, 155) if 7 <= hour < 18 else (32, 38, 56)
        top = tuple(int(a + (b - a) * f) for a, b in zip(top, grey))
        low = tuple(int(a + (b - a) * f) for a, b in zip(low, grey))
    return top, low




def on_plane(img, flat, side, u, z, w, h, depth=0.0):
    """Paste a flat picture onto a vertical plane: "left" is x = depth, "right" is y = depth."""
    if side == "left":
        tl, tr, bl = iso(depth, u + w, z), iso(depth, u, z), iso(depth, u + w, z - h)
    else:
        tl, tr, bl = iso(u, depth, z), iso(u + w, depth, z), iso(u, depth, z - h)
    fw, fh = flat.size
    ax, ay = (tr[0] - tl[0]) / fw, (tr[1] - tl[1]) / fw
    bx, by = (bl[0] - tl[0]) / fh, (bl[1] - tl[1]) / fh
    xs = (tl[0], tr[0], bl[0], tr[0] + bl[0] - tl[0])
    ys = (tl[1], tr[1], bl[1], tr[1] + bl[1] - tl[1])
    x0, y0 = int(min(xs)), int(min(ys))
    size = (int(max(xs)) - x0 + 2, int(max(ys)) - y0 + 2)
    det = ax * by - bx * ay
    tx, ty = tl[0] - x0, tl[1] - y0
    m = (by / det, -bx / det, (bx * ty - by * tx) / det, -ay / det, ax / det, (ay * tx - ax * ty) / det)
    img.alpha_composite(flat.convert("RGBA").transform(size, Image.AFFINE, m, Image.BICUBIC), (x0, y0))


def glow(img, at, radius, colour, strength):
    x, y = iso(*at)
    r = radius * K
    layer = Image.new("RGBA", img.size)
    ImageDraw.Draw(layer).ellipse((x - r, y - r * .7, x + r, y + r * .7), fill=colour + (strength,))
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(r / 2.2)))


VIEW, LIGHT = (1, 1, 1.15), (.25, .55, .8)


def solid(d, ring, step, colour, edge=True):
    """Extrude the flat polygon `ring` (3D points) by the vector `step`."""
    far = [tuple(a + b for a, b in zip(p, step)) for p in ring]
    mid = [sum(c) / len(c) for c in zip(*(ring + far))]
    faces = [ring, far] + [[ring[i], ring[(i + 1) % len(ring)], far[(i + 1) % len(ring)], far[i]] for i in range(len(ring))]
    for f in faces:
        (ax, ay, az), (bx, by, bz), (cx, cy, cz) = f[0], f[1], f[2]
        u, v = (bx - ax, by - ay, bz - az), (cx - ax, cy - ay, cz - az)
        n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        size = math.sqrt(sum(i * i for i in n)) or 1
        n = tuple(i / size for i in n)
        centre = [sum(c) / len(c) for c in zip(*f)]
        if sum(i * (c - m) for i, c, m in zip(n, centre, mid)) < 0:
            n = tuple(-i for i in n)                  # make the normal point outwards
        if sum(i * j for i, j in zip(n, VIEW)) > 0:
            light = .52 + .52 * max(0, sum(i * j for i, j in zip(n, LIGHT)))
            poly(d, f, shade(colour, light), outline=shade(colour, light * .78) if edge else None)


def puck(d, x, y, z, r, h, colour, sides=14):
    """An upright cylinder."""
    solid(d, [(x + r * math.cos(TAU * i / sides), y + r * math.sin(TAU * i / sides), z) for i in range(sides)], (0, 0, h), colour, False)


def clear_layer():
    return Image.new("RGBA", (W * K, H * K))


# ---------------------------------------------------------------- walls and floor
def concrete(img):
    """The polished-cement wall behind the desk: mottled grey, clipped to the wall's shape."""
    rng = random.Random(21)
    mottled = Image.new("RGBA", img.size, (128, 127, 122, 255))
    d = ImageDraw.Draw(mottled)
    for _ in range(2600):
        x, y = rng.uniform(OX * K, W * K), rng.uniform(0, 620 * K)
        r, v = rng.uniform(4, 26) * K, rng.randint(110, 146)
        d.ellipse((x - r, y - r * .6, x + r, y + r * .6), fill=(v, v - 1, v - 6, 255))
    mottled = mottled.filter(ImageFilter.GaussianBlur(5 * K))
    mask = Image.new("L", img.size)
    ImageDraw.Draw(mask).polygon([iso(0, 0, 0), iso(ROOM, 0, 0), iso(ROOM, 0, TALL), iso(0, 0, TALL)], fill=255)
    img.paste(mottled, (0, 0), mask)


def shell():
    img = Image.new("RGBA", (W * K, H * K), (13, 17, 23, 255))
    d = ImageDraw.Draw(img)
    R, T = ROOM, TALL
    poly(d, [(0, 0, 0), (0, R, 0), (0, R, T), (0, 0, T)], (214, 212, 203))     # the white window wall
    concrete(img)
    d = ImageDraw.Draw(img)
    line(d, [(0, 0, 0), (0, 0, T)], (105, 104, 100), 1.5)
    line(d, [(0, R, T), (0, 0, T), (R, 0, T)], (214, 212, 205), 4)
    box(d, -.25, -.25, -.45, R + .25, R + .25, .45, "#5d4630")
    rng = random.Random(4)
    y = 0.0
    while y < R:                                   # oak boards
        x = -rng.uniform(0, 2)
        while x < R:
            length = rng.uniform(1.6, 3.4)
            poly(d, [(max(0, x), y, 0), (min(R, x + length), y, 0), (min(R, x + length), y + .42, 0), (max(0, x), y + .42, 0)],
                 shade("#a97f4f", rng.uniform(.9, 1.07)), outline=shade("#a97f4f", .78))
            x += length
        y += .42
    return img


# ---------------------------------------------------------------- things on the walls
def wall_things(img, kind, temp):
    d = ImageDraw.Draw(img)
    # the three floating shelves
    for x, z in ((5.15, 4.55), (4.65, 3.75), (5.35, 2.95)):
        box(d, x, 0, z, 1.95, .5, .09, "#eceae4")
    box(d, 5.5, .15, 4.64, .7, .18, .05, "#3a3f4b")
    for i, c in enumerate(("#3b2f2a", "#b0603a", "#e4dccb")):   # stacked books
        box(d, 5.6, .06, 3.84 + i * .13, .85, .36, .12, c)
    box(d, 4.85, .1, 3.84, .42, .3, .14, "#23262e")
    x = 5.5
    for c, hh in (("#2a2422", .62), ("#b8552f", .68), ("#c2672f", .68), ("#5d2320", .7), ("#31262a", .7)):
        box(d, x, .05, 3.04, .15, .36, hh, c)
        x += .17
    # the mirror, with its Santa hat and lanyards
    m = Image.new("RGBA", (150 * K, 230 * K), (150, 164, 172, 255))
    g = ImageDraw.Draw(m)
    g.polygon([(0, 150 * K), (150 * K, 40 * K), (150 * K, 110 * K), (0, 220 * K)], fill=(172, 186, 192, 255))
    g.rounded_rectangle((20 * K, 110 * K, 70 * K, 225 * K), 20 * K, fill=(40, 42, 48, 255))
    g.rectangle((10 * K, 50 * K, 40 * K, 150 * K), fill=(66, 72, 84, 255))
    for x, c in ((18, (33, 80, 160)), (30, (30, 30, 36))):
        g.line((x * K, 0, (x + 6) * K, 130 * K), fill=c, width=5 * K)
    g.rectangle((16 * K, 130 * K, 42 * K, 165 * K), fill=(238, 238, 232))
    g.rectangle((0, 0, 150 * K - 1, 230 * K - 1), outline=(214, 220, 224), width=4 * K)
    on_plane(img, m, "right", 7.55, 4.5, 1.5, 2.3, .03)
    d = ImageDraw.Draw(img)
    poly(d, [(8.6, .08, 4.5), (9.15, .08, 4.62), (9.22, .08, 3.95), (8.98, .08, 4.3)], (158, 30, 40))
    line(d, [(8.6, .1, 4.5), (9.13, .1, 4.62)], (240, 240, 236), 6)
    dot(d, (9.22, .1, 3.93), 5.5, (240, 240, 236))

# ---------------------------------------------------------------- the window
WY0, WIDTH, WTOP, WHIGH = 2.3, 7.2, 3.85, 3.0      # position along the wall, width, top, height


def window_view(t, kind, hour):
    w, h = 576 * K, 240 * K
    img = Image.new("RGBA", (w, h))
    d = ImageDraw.Draw(img)
    top, low = sky_colours(hour, kind)
    for y in range(0, h, K):
        f = y / h
        d.rectangle((0, y, w, y + K), fill=tuple(int(a + (b - a) * f) for a, b in zip(top, low)))
    night = not 7 <= hour < 19
    rng = random.Random(3)
    if kind == "clear":
        if night:
            for i in range(60):
                x, y, p = rng.uniform(0, w), rng.uniform(0, h * .5), rng.random()
                r = (1 + math.sin(TAU * (t * (1 + i % 3) / SECONDS + p))) * .8 * K
                d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 250, 220))
        cx, cy, r = w * .22, h * .22, 20 * K
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(244, 240, 214) if night else (255, 214, 92))
        if night:
            d.ellipse((cx - r * .4, cy - r * 1.15, cx + r * 1.4, cy + r * .65), fill=top)
    elif kind != "fog":
        layer = Image.new("RGBA", img.size)
        c = ImageDraw.Draw(layer)
        for i in range(7):
            x = (rng.uniform(0, w) + t / SECONDS * (w + 200 * K)) % (w + 200 * K) - 100 * K
            y = rng.uniform(.06, .34) * h
            for ox, oy, r in ((0, 0, 28), (30, -12, 36), (64, 2, 26), (32, 8, 32)):
                c.ellipse((x + (ox - r) * K, y + (oy - r * .7) * K, x + (ox + r) * K, y + (oy + r * .7) * K),
                          fill=(78, 88, 118, 230) if night else (228, 234, 242, 215))
        img.alpha_composite(layer)
        d = ImageDraw.Draw(img)
    # neighbours, then the garden wall, then the plants
    rng = random.Random(11)
    x = 0
    while x < w:
        bw, bh = rng.randint(40, 80) * K, rng.randint(80, 130) * K
        d.rectangle((x, h - bh, x + bw, h), fill=(30, 37, 62) if night else (112, 124, 148))
        for wy in range(h - bh + 9 * K, h - 70 * K, 15 * K):
            for wx in range(x + 7 * K, x + bw - 9 * K, 13 * K):
                if night and rng.random() < .16:
                    d.rectangle((wx, wy, wx + 5 * K, wy + 7 * K), fill=(255, 205, 110))
        x += bw + 3 * K
    d.rectangle((0, h - 62 * K, w, h), fill=(38, 32, 34) if night else (132, 100, 84))
    rng = random.Random(5)
    for i in range(34):
        bx, by = rng.uniform(0, w), rng.uniform(h - 30 * K, h)
        sway = math.sin(TAU * (t * (2 if kind == "storm" else 1) / SECONDS + rng.random())) * (7 if kind in ("storm", "rain") else 3) * K
        green = (18, rng.randint(46, 70), 44) if night else (46, rng.randint(108, 150), 74)
        for j in range(7):
            a = -math.pi / 2 + (j - 3) * .36 + rng.uniform(-.1, .1)
            n = rng.uniform(34, 74) * K
            tx, ty = bx + math.cos(a) * n + sway, by + math.sin(a) * n
            mx, my = (bx + tx) / 2, (by + ty) / 2
            ox, oy = -math.sin(a) * 7 * K, math.cos(a) * 7 * K
            d.polygon([(bx, by), (mx + ox, my + oy), (tx, ty), (mx - ox, my - oy)], fill=green)
    if kind in ("rain", "storm"):
        rng = random.Random(9)
        for i in range(170):
            x0, y0 = rng.uniform(0, w * 1.1), rng.uniform(0, h)
            y = (y0 + t * h * (14 + i % 3) / SECONDS) % h
            x = x0 - (y / h) * 26 * K
            d.line((x, y, x - 3 * K, y + 15 * K), fill=(188, 210, 240), width=K)
    if kind == "storm" and (2.0 < t < 2.12 or 2.25 < t < 2.3 or 8.5 < t < 8.6):
        img = Image.blend(img, Image.new("RGBA", img.size, (235, 240, 255, 255)), .55)
        d = ImageDraw.Draw(img)
    if kind == "fog":
        img.alpha_composite(Image.new("RGBA", img.size, (190, 196, 208, 120)))
        d = ImageDraw.Draw(img)
    # frames: a wide fixed pane and, nearest the desk (right of the picture), a narrow opening one
    frame = (176, 180, 182)
    d.rectangle((0, 0, w - 1, h - 1), outline=frame, width=9 * K)
    split = int(w * .76)
    d.rectangle((split - 16 * K, 0, split, h), fill=(52, 54, 58))
    d.rectangle((split, 0, w - 1, h - 1), outline=(205, 208, 208), width=13 * K)
    d.rectangle((split + 8 * K, 125 * K, split + 14 * K, 160 * K), fill=(30, 32, 36))
    return img


def blinds(d):
    box(d, 0, 4.25, 3.6, .16, WY0 + WIDTH - 4.15, .5, "#f1efe8")
    box(d, 0, 2.2, 3.62, .34, 1.95, .52, "#f1efe8")


# ---------------------------------------------------------------- the desk
def desk(d):
    for x in (.45, 3.93):                                          # black steel frame
        for y in (.2, 1.75):
            box(d, x, y, 0, .11, .11, 1.62, "#17191d")
        line(d, [(x + .05, .25, .35), (x + .05, 1.8, .35)], (23, 25, 29), 4)
    line(d, [(.5, .25, .35), (3.98, .25, .35)], (23, 25, 29), 4)
    box(d, .3, .08, 1.62, 3.9, 1.9, .13, "#7a583e")
    box(d, .85, .82, 1.75, 2.95, 1.06, .012, "#252a34")            # desk mat

    # dual monitor arm and the two screens' casings
    box(d, 2.17, .2, 1.75, .3, .3, .07, "#101216")
    puck(d, 2.32, .35, 1.75, .075, 1.25, "#2b2f37")
    for x in (1.35, 3.35):
        line(d, [(2.32, .35, 2.95), ((2.32 + x) / 2, .22, 2.8), (x, .5, 3.05)], (43, 47, 55), 7)
    for x in (.24, 2.38):
        box(d, x, .5, 2.47, 2.08, .12, 1.44, "#0d0e12")

    # headphones, lying at the back left
    for x in (.55, 1.05):
        puck(d, x, .6, 1.75, .19, .13, "#23262e")
        puck(d, x, .6, 1.88, .12, .05, "#4a505c")
    line(d, [(.55 + .25 * (1 - math.cos(a)), .6 - .42 * math.sin(a), 1.92) for a in [math.pi * i / 14 for i in range(15)]], (38, 41, 49), 6)

    # the mate: a leather-wrapped gourd, steel rim, yerba and bombilla
    puck(d, .72, 1.42, 1.75, .17, .09, "#6d3f24")
    puck(d, .72, 1.42, 1.84, .22, .19, "#8a5230")
    puck(d, .72, 1.42, 2.03, .19, .11, "#8a5230")
    puck(d, .72, 1.42, 2.14, .2, .06, "#d5d9de")
    poly(d, [(.72 + .15 * math.cos(TAU * i / 14), 1.42 + .15 * math.sin(TAU * i / 14), 2.202) for i in range(14)], (104, 128, 58))
    line(d, [(.76, 1.42, 2.2), (.96, 1.36, 2.56), (1.1, 1.33, 2.63)], (224, 228, 233), 3)

    # keyboard: blue keys with a few yellow ones, and a knob
    box(d, 1.28, 1.08, 1.762, 1.62, .66, .11, "#3b414d")
    yellow = {(0, 0), (10, 0), (10, 1), (10, 2), (9, 3), (10, 3), (0, 3)}
    for row in range(4):
        col = 0
        while col < 11:
            span = 5 if row == 3 and col == 3 else 1
            box(d, 1.33 + col * .138, 1.13 + row * .145, 1.872, .108 + (span - 1) * .138, .112, .035,
                "#f0b429" if (col, row) in yellow else "#dfe6f5" if span > 1 else "#5b86e0")
            col += span
    puck(d, 2.82, 1.17, 1.872, .06, .07, "#d5d9de")

    # mouse
    solid(d, [(3.06, 1.3, 1.765), (3.34, 1.3, 1.765), (3.38, 1.52, 1.765), (3.32, 1.7, 1.765), (3.08, 1.7, 1.765), (3.02, 1.52, 1.765)], (0, 0, .1), "#d9dde3")
    line(d, [(3.2, 1.32, 1.87), (3.2, 1.48, 1.87)], (40, 44, 52), 2.5)

    # gamepad
    solid(d, [(3.48, 1.34, 1.765), (4.08, 1.34, 1.765), (4.16, 1.86, 1.765), (3.98, 1.9, 1.765), (3.9, 1.66, 1.765),
              (3.66, 1.66, 1.765), (3.58, 1.9, 1.765), (3.4, 1.86, 1.765)], (0, 0, .11), "#2b2f39")
    for x, y in ((3.64, 1.46), (3.88, 1.58)):
        puck(d, x, y, 1.875, .065, .05, "#0f1115", 10)
    for x, y, c in ((3.96, 1.43, (255, 96, 96)), (4.02, 1.52, (95, 214, 176)), (3.9, 1.52, (86, 150, 255))):
        dot(d, (x, y, 1.9), 2.2, c)


def screen_code(t):
    """Left monitor: ranking by comparing two results at a time."""
    w, h = 168 * K, 108 * K
    img = Image.new("RGBA", (w, h), (16, 24, 40, 255))
    d = ImageDraw.Draw(img)
    d.text((10 * K, 8 * K), "which is more relevant?", font=font(9, False), fill=(200, 212, 232))
    seq = [3, 6, 1, 5, 2, 4]
    states, swaps = [seq[:]], []
    for _ in range(6):
        for i in range(5):
            if seq[i] < seq[i + 1]:
                swaps.append(i)
                seq[i], seq[i + 1] = seq[i + 1], seq[i]
                states.append(seq[:])
    slot = t / SECONDS * .85 * len(states)
    n = min(len(states) - 1, int(slot))
    f = 0 if n >= len(swaps) else max(0.0, (slot - n - .4) / .6)
    for i, v in enumerate(states[n]):
        x = 12.0 + i * 25
        active = n < len(swaps) and i in (swaps[n], swaps[n] + 1)
        if active:
            x += (25 if i == swaps[n] else -25) * f
        colour = (255, 158, 72) if active else (95, 214, 176) if n >= len(swaps) else (92, 140, 232)
        d.rectangle((x * K, (94 - v * 11) * K, (x + 17) * K, 94 * K), fill=colour)
    d.text((10 * K, 97 * K), "EMNLP 2026", font=font(8, False), fill=(130, 145, 170))
    d.rectangle((0, 0, w - 1, h - 1), outline=(8, 9, 12), width=5 * K)
    return img


def screen_map(t):
    """Right monitor: a scanner sweeping until the walls spell a name."""
    w, h = 168 * K, 108 * K
    img = Image.new("RGBA", (w, h), (9, 16, 30, 255))
    d = ImageDraw.Draw(img)
    mask = Image.new("L", (w, h))
    m = ImageDraw.Draw(mask)
    for word, y in (("JUAN", 14), ("KAPLAN", 56)):
        m.text((w / 2, y * K), word, font=font(31), fill=255, anchor="ma")
    progress = min(1.0, (t / SECONDS) / .6)
    sweep = progress * w
    px = mask.load()
    for y in range(0, h, 3 * K):
        for x in range(0, w, 3 * K):
            if px[x, y] > 128 and x <= sweep:
                hot = sweep - x < 18 * K and progress < 1
                d.ellipse((x - 1.3 * K, y - 1.3 * K, x + 1.3 * K, y + 1.3 * K), fill=(255, 250, 190) if hot else (95, 230, 186))
    if progress < 1:
        d.line((sweep, 0, sweep, h), fill=(255, 123, 114), width=2 * K)
    d.rectangle((0, 0, w - 1, h - 1), outline=(8, 9, 12), width=5 * K)
    return img


# ---------------------------------------------------------------- furniture
def chair(d):
    cx, cy = 1.05, 3.25
    for i in range(5):
        a = TAU * i / 5 + .3
        line(d, [(cx, cy, .22), (cx + .72 * math.cos(a), cy + .72 * math.sin(a), .1)], (150, 156, 164), 5)
        dot(d, (cx + .72 * math.cos(a), cy + .72 * math.sin(a), .07), 5, (18, 19, 22))
    line(d, [(cx, cy, .2), (cx, cy, 1.0)], (60, 64, 72), 9)
    box(d, cx - .6, cy - .6, 1.0, 1.2, 1.15, .2, "#1d1f24")
    line(d, [(cx, cy + .58, 1.1), (cx, cy + .72, 1.7)], (24, 26, 30), 9)
    box(d, cx - .52, cy + .62, 1.55, 1.04, .14, 1.55, "#23262d")
    for x in (cx - .68, cx + .62):
        line(d, [(x, cy - .3, 1.55), (x, cy + .4, 1.55), (x, cy + .55, 1.15)], (28, 30, 35), 6)


def bench(d):
    for x in (4.5, 7.05):
        box(d, x, .2, 0, .14, 1.25, .48, "#1b1d21")
    box(d, 4.4, .1, .48, 2.9, 1.45, .13, "#54392a")
    box(d, 4.6, .25, .61, 1.2, .95, 1.55, "#15161a")                # the PC
    poly(d, [(4.72, 1.21, .8), (5.62, 1.21, .8), (5.62, 1.21, 2.0), (4.72, 1.21, 2.0)], (27, 40, 66))
    box(d, 6.15, .95, .61, .75, .45, .04, "#20232a")                # stickers
    for x, y in ((6.32, 1.1), (6.62, 1.22)):
        dot(d, (x, y, .66), 4, (225, 228, 232))
    box(d, 6.7, .35, .61, .45, .5, .04, "#efece4")                  # papers


def pc_lights(d, t):
    def hue(p):
        return tuple(int(127 + 127 * math.sin(TAU * (p + o))) for o in (0, 1 / 3, 2 / 3))
    for i in range(10):
        line(d, [(5.75, 1.215, .75 + i * .13), (5.75, 1.215, .87 + i * .13)], hue(t / SECONDS * 3 + i / 12), 4)
    line(d, [(4.86, 1.22, 1.45), (5.2, 1.22, 1.45)], (255, 58, 58), 4)
    for j, x in enumerate((4.95, 5.38)):
        a = TAU * t * 2 + j
        cx, cz = x, 1.1
        for k in range(3):
            b = a + TAU * k / 3
            line(d, [(cx, 1.22, cz), (cx + .17 * math.cos(b), 1.22, cz + .17 * math.sin(b))], (80, 170, 255), 2)


def garment(d, y, colour, length, width, check=None):
    """A shirt on the rail, seen side on."""
    x = 9.2
    pts = [(x, y, 3.25), (x - .38, y + .05, 2.95), (x - .34, y + .08, 3.25 - length), (x + .34, y + .08, 3.25 - length), (x + .38, y + .05, 2.95)]
    poly(d, pts, shade(colour, .8))
    poly(d, [(px, py + width, pz) for px, py, pz in pts], shade(colour, 1.0), outline=shade(colour, .7))
    if check:
        for i in range(1, 5):
            z = 3.0 - i * length / 5
            line(d, [(x - .35, y + width + .06, z), (x + .35, y + width + .06, z)], check, 2)
        for dx in (-.16, .14):
            line(d, [(x + dx, y + width + .06, 2.95), (x + dx, y + width + .06, 3.25 - length)], check, 2)


def rack(d):
    metal = (170, 174, 180)
    for y in (1.25, 4.75):
        line(d, [(9.2, y, .25), (9.2, y, 3.35)], metal, 4)
        line(d, [(8.75, y, .12), (9.65, y, .12)], metal, 5)
        dot(d, (8.75, y, .07), 4, (30, 32, 36)); dot(d, (9.65, y, .07), 4, (30, 32, 36))
    line(d, [(9.2, 1.25, .25), (9.2, 4.75, .25)], metal, 3)
    y = 1.4
    for colour, length, width, check in (("#7d2b28", 1.6, .25, (20, 20, 24)), ("#5a3b28", 1.45, .22, None),
                                         ("#2c2e33", 1.75, .3, (205, 205, 200)), ("#c9d2de", 1.5, .24, None),
                                         ("#8ba0b8", 1.9, .3, None), ("#8a6a48", 1.5, .22, None),
                                         ("#a9c1da", 2.0, .34, None), ("#17181c", 2.05, .4, None)):
        garment(d, y, colour, length, width * .7, check)
        y += width + .1
    line(d, [(9.2, 1.25, 3.35), (9.2, 4.75, 3.35)], metal, 5)
    # the red bag, hung over the end of the rail by its strap
    line(d, [(9.2, 4.62, 3.38), (9.05, 4.78, 2.0)], (150, 30, 34), 4)
    line(d, [(9.2, 4.9, 3.38), (9.05, 5.02, 2.0)], (186, 36, 40), 4)
    line(d, [(9.2, 4.62, 3.38), (9.2, 4.9, 3.38)], (186, 36, 40), 5)
    box(d, 8.94, 4.68, 1.5, .24, .46, .52, "#b5282e")


def shoes(d, x, y, upper, trim, high):
    """A pair, toes pointing right: sole, upper, collar, laces and a side stripe."""
    for k in (0, .44):
        at = lambda pts, off=0: [(x + u, y + k + off, z) for u, z in pts]
        solid(d, at([(0, 0), (.82, 0), (.9, .06), (.87, .13), (0, .13)]), (0, .34, 0), "#ece9e2", False)
        collar = .46 if high else .31
        solid(d, at([(.02, .13), (.84, .13), (.82, .2), (.7, .26), (.52, .28), (.36, collar), (.04, collar)], .02), (0, .3, 0), upper)
        poly(d, [(x + u, y + k + v, collar + .004) for u, v in ((.08, .08), (.2, .06), (.32, .09), (.32, .25), (.2, .28), (.08, .26))], shade(upper, .32))
        line(d, at([(.08, .19), (.24, .25), (.4, .2), (.58, .22), (.74, .17)], .325), shade(trim, 1), 2.6)
        for i in range(3):
            u, z = .42 + i * .1, .36 - i * .05 if high else .31 - i * .025
            line(d, [(x + u, y + k + .08, z), (x + u + .03, y + k + .26, z)], shade("#f4f2ec", 1), 1.8)


def bed(img):
    d = ImageDraw.Draw(img)
    x0, x1, y0, y1 = .05, 6.1, 4.75, 8.5
    box(d, x0 + .1, y0 + .1, 0, x1 - x0 - .3, y1 - y0 - .25, .55, "#262b3a")
    box(d, x0, y0, .55, x1 - x0, y1 - y0, .45, "#dcdad4")
    stripes = ("#b5524a", "#d9a15c", "#8c3f52", "#cdb98a", "#d57b45", "#8f7f55", "#c47a70")
    rng = random.Random(12)
    x = 1.55
    while x < x1:
        step = min(x1 - x, rng.uniform(.1, .26))
        c = stripes[rng.randrange(len(stripes))]
        poly(d, [(x, y0, 1.04), (x + step, y0, 1.04), (x + step, y1, 1.04), (x, y1, 1.04)], shade(c, 1.0))
        poly(d, [(x, y1 + .01, .5), (x + step, y1 + .01, .5), (x + step, y1 + .01, 1.04), (x, y1 + .01, 1.04)], shade(c, .74))
        x += step
    z = 1.04
    for i, c in enumerate(stripes * 2):             # the foot of the cover hangs over the end
        ya, yb = y0 + i * (y1 - y0) / 14, y0 + (i + 1) * (y1 - y0) / 14
        poly(d, [(x1 + .01, ya, .5), (x1 + .01, yb, .5), (x1 + .01, yb, z), (x1 + .01, ya, z)], shade(c, .56))
    line(d, [(1.55, y0, 1.06), (1.55, y1, 1.06)], (150, 80, 70), 3)
    box(d, .15, 4.95, 1.0, .95, 1.55, .2, "#d5d8de")                 # striped pillow
    for i in range(6):
        line(d, [(.2 + i * .16, 4.97, 1.21), (.2 + i * .16, 6.48, 1.21)], (150, 158, 172), 1.2)
    box(d, .3, 6.65, 1.0, .9, 1.6, .28, "#c4603f")                   # orange pillow
    # Asimov's Foundation trilogy, left on the cover
    box(d, 3.25, 6.15, 1.04, .62, .88, .16, "#17181c")
    b = Image.new("RGBA", (62 * K, 88 * K), (23, 24, 28, 255))
    g = ImageDraw.Draw(b)
    g.rectangle((20 * K, 0, 38 * K, 88 * K), fill=(236, 234, 228))
    m = Image.new("RGBA", (88 * K, 18 * K), (236, 234, 228, 255))
    ImageDraw.Draw(m).text((44 * K, 9 * K), "ASIMOV", font=font(12), fill=(20, 20, 24), anchor="mm")
    b.paste(m.rotate(90, expand=True), (20 * K, 0))
    p = [iso(3.25, 6.15, 1.205), iso(3.87, 6.15, 1.205), iso(3.25, 7.03, 1.205)]
    ax, ay = (p[1][0] - p[0][0]) / b.width, (p[1][1] - p[0][1]) / b.width
    bx, by = (p[2][0] - p[0][0]) / b.height, (p[2][1] - p[0][1]) / b.height
    x0p, y0p = int(min(p[0][0], p[2][0])), int(p[0][1])
    size = (int(p[1][0] - x0p) + 2, int(p[1][1] + p[2][1] - p[0][1] - y0p) + 2)
    det = ax * by - bx * ay
    tx, ty = p[0][0] - x0p, p[0][1] - y0p
    img.alpha_composite(b.transform(size, Image.AFFINE, (by / det, -bx / det, (bx * ty - by * tx) / det,
                                                         -ay / det, ax / det, (ay * tx - ax * ty) / det), Image.BICUBIC), (x0p, y0p))


def stool(d):
    for x, y in ((.3, 8.95), (.95, 8.95), (.3, 9.55), (.95, 9.55)):
        box(d, x, y, 0, .09, .09, 1.0, "#7f8f9c")
    box(d, .22, 8.88, 1.0, .92, .84, .1, "#b9a7a2")
    box(d, .35, 9.0, 1.1, .62, .5, .18, "#eef0f0")


def quadruped(d, t):
    """A Go2-style robot dog trotting an oval on the rug."""
    cx, cy, rx, ry = 7.55, 6.5, .55, 1.0
    a = TAU * t / SECONDS
    px, py = cx + rx * math.cos(a), cy + ry * math.sin(a)
    th = math.atan2(ry * math.cos(a), -rx * math.sin(a))
    c, s = math.cos(th), math.sin(th)
    SIZE = 1.1
    bob = .018 * math.sin(TAU * t * 4)

    def w(u, v, z):  # body frame (forward, side, up) to the room
        u, v, z = u * SIZE, v * SIZE, z * SIZE
        return (px + u * c - v * s, py + u * s + v * c, z)

    VIEW, LIGHT = (1, 1, 1.15), (.25, .55, .8)

    def prism(profile, half, colour, edge=True):
        """Extrude a side profile [(u, z), ...] (anticlockwise) sideways; draw only faces we can see."""
        faces = []
        for side in (1, -1):
            faces.append(((-s * side, c * side, 0), [w(u, side * half, z + bob) for u, z in profile]))
        for (u0, z0), (u1, z1) in zip(profile, profile[1:] + profile[:1]):
            nu, nz = z1 - z0, u0 - u1
            n = math.hypot(nu, nz) or 1
            faces.append(((nu / n * c, nu / n * s, nz / n),
                          [w(u0, half, z0 + bob), w(u1, half, z1 + bob), w(u1, -half, z1 + bob), w(u0, -half, z0 + bob)]))
        for normal, pts in faces:
            if sum(i * j for i, j in zip(normal, VIEW)) > 0:
                light = .52 + .52 * max(0, sum(i * j for i, j in zip(normal, LIGHT)))
                poly(d, pts, shade(colour, light), outline=shade(colour, light * .82) if edge else None)

    def disc(u, v, z, r, colour):  # a motor housing, flat against the robot's side
        poly(d, [w(u + r * math.cos(TAU * i / 18), v, z + r * math.sin(TAU * i / 18)) for i in range(18)], colour)

    # soft contact shadow
    poly(d, [w(.88 * math.cos(TAU * i / 20), .5 * math.sin(TAU * i / 20), .02) for i in range(20)], (122, 92, 58))

    def leg(u, v, phase):
        q = (t * 2.0 + phase) % 1
        du, dz = ((.3 * (.5 - 2 * q), 0) if q < .5 else
                  (.3 * (-.5 + (1 - math.cos(TAU * (q - .5))) / 2), .2 * math.sin(TAU * (q - .5))))
        hz, L = .82 + bob, .47
        fx, fz = du, dz + .06 - hz
        dist = min(math.hypot(fx, fz), 2 * L - 1e-3)
        ang = math.atan2(fz, fx) - math.acos(dist / (2 * L))       # knee points backwards
        ku, kz = u + L * math.cos(ang), hz + L * math.sin(ang)
        out = v * 1.18
        nu, nz = -(kz - hz), ku - u
        n = math.hypot(nu, nz)
        nu, nz = nu / n, nz / n
        # thigh: a tapered shell from hip to knee
        poly(d, [w(u + nu * .13, out, hz + nz * .13), w(ku + nu * .07, out, kz + nz * .07),
                 w(ku - nu * .07, out, kz - nz * .07), w(u - nu * .13, out, hz - nz * .13)], (206, 213, 222), outline=(122, 132, 146))
        line(d, [w(ku, out, kz), w(u + du, out, dz + .07)], (24, 28, 36), 8)    # shin
        line(d, [w(ku, out, kz), w(u + du, out, dz + .07)], (96, 106, 122), 3)
        dot(d, w(ku, out, kz), 5, (52, 60, 74))
        dot(d, w(u + du, out, dz + .06), 5.5, (20, 22, 28))
        disc(u, v * 1.22, hz, .165, (44, 50, 62))
        disc(u, v * 1.24, hz, .095, (150, 160, 176))
        disc(u, v * 1.26, hz, .04, (68, 147, 248))

    hips = [(.52, .27, 0), (.52, -.27, .5), (-.52, .27, .5), (-.52, -.27, 0)]
    near_side = 1 if (-s + c) > 0 else -1          # which flank faces the viewer
    for u, v, ph in sorted((h for h in hips if h[1] * near_side < 0), key=lambda h: sum(w(h[0], h[1], 0)[:2])):
        leg(u, v, ph)

    parts = [
        # (depth key along the body, drawing)
        (-.74, lambda: prism([(-.82, .72), (-.6, .68), (-.6, 1.0), (-.76, .98), (-.84, .86)], .17, "#30363f")),   # rear cap
        (0.0, lambda: (prism([(-.62, .64), (.6, .64), (.68, .74), (-.68, .74)], .2, "#262b34"),                    # belly
                       prism([(-.68, .74), (.68, .74), (.7, .94), (.54, 1.08), (-.52, 1.08), (-.7, .96)], .25, "#d5dbe3"),  # shell
                       prism([(-.34, 1.08), (.36, 1.08), (.3, 1.13), (-.28, 1.13)], .15, "#3a4150"))),            # top plate
        (.86, lambda: (prism([(.66, .76), (.93, .7), (1.08, .82), (1.07, 1.02), (.92, 1.14), (.68, 1.06)], .2, "#c3cad4"),  # head
                       prism([(1.04, .84), (1.1, .87), (1.09, 1.0), (1.02, 1.04)], .15, "#1b1f27", False))),       # face
    ]
    for _, draw in sorted(parts, key=lambda p: p[0] * (c + s)):
        draw()
    if c + s > -.15:  # the face, when it is turned towards us
        dot(d, w(1.11, 0, .94 + bob), 4.6, (68, 147, 248))
        dot(d, w(1.11, 0, .94 + bob), 1.8, (220, 240, 255))
        dot(d, w(1.07, 0, .74 + bob), 6, (40, 46, 58))           # the dome LiDAR under the chin
        dot(d, w(1.08, 0, .75 + bob), 2.5, (95, 214, 176))
    line(d, [w(-.5, near_side * .255, .9 + bob), w(.48, near_side * .255, .9 + bob)], (68, 147, 248), 2)

    for u, v, ph in sorted((h for h in hips if h[1] * near_side > 0), key=lambda h: sum(w(h[0], h[1], 0)[:2])):
        leg(u, v, ph)


def wheel(d, x, y, z, turn):
    r, width = .27, .24
    ring = lambda at: [(at, y + r * math.cos(TAU * i / 20), z + r * math.sin(TAU * i / 20)) for i in range(20)]
    solid(d, ring(x), (width, 0, 0), "#2a2e36", False)
    for k in range(9):                                   # slanted rollers on the tread
        a = TAU * k / 9 + turn
        if math.cos(a) + 1.15 * math.sin(a) > -.35:
            b = a + .55
            line(d, [(x + .02, y + r * 1.02 * math.cos(a), z + r * 1.02 * math.sin(a)),
                     (x + width - .02, y + r * 1.02 * math.cos(b), z + r * 1.02 * math.sin(b))], (150, 158, 170), 3.2)
    face = x + width + .004
    poly(d, [(face, y + .17 * math.cos(TAU * i / 20), z + .17 * math.sin(TAU * i / 20)) for i in range(20)], (226, 178, 52))
    for k in range(3):
        a = turn + TAU * k / 3
        line(d, [(face, y, z), (face, y + .15 * math.cos(a), z + .15 * math.sin(a))], (70, 52, 14), 2.5)
    dot(d, (face, y, z), 2.6, (40, 42, 48))


def mecanum(img, t):
    """Donatello, the club's Rosmaster X3: slides sideways without turning."""
    x, y = 2.9 + 1.5 * math.sin(TAU * t / SECONDS), 8.85
    turn = (x - 2.9) / .27                                # the wheels spin as it moves
    d = ImageDraw.Draw(img)
    poly(d, [(x - .2, y - .05, .02), (x + 1.2, y - .05, .02), (x + 1.2, y + 1.15, .02), (x - .2, y + 1.15, .02)], (112, 84, 53))
    for wy in (y + .22, y + .88):                         # far-side wheels
        wheel(d, x - .24, wy, .27, turn)
    box(d, x + .04, y + .06, .2, .86, 1.0, .16, "#1f8a5b")           # lower deck
    box(d, x + .16, y + .2, .36, .62, .68, .2, "#262a33")            # battery and controller
    for px, py in ((.1, .12), (.8, .12), (.1, .94), (.8, .94)):
        box(d, x + px, y + py, .36, .05, .05, .3, "#d8b24a")         # brass standoffs
    for wy in (y + .22, y + .88):                         # near-side wheels
        wheel(d, x + .92, wy, .27, turn)
    box(d, x + .02, y + .04, .66, .9, 1.04, .07, "#24272e")          # upper deck
    puck(d, x + .47, y + .42, .73, .24, .1, "#3a3f4a")
    puck(d, x + .47, y + .42, .85, .21, .17, "#1b1e24")              # LiDAR
    a = TAU * t * 2
    dot(d, (x + .47 + .19 * math.cos(a), y + .42 + .19 * math.sin(a), 1.03), 3.2, (255, 96, 96))
    box(d, x + .17, y + .92, .73, .6, .14, .22, "#c9ced6")           # depth camera
    for lx in (.28, .47, .66):
        dot(d, (x + lx, y + 1.065, .84), 3 if lx != .47 else 2, (20, 30, 52))
    dot(d, (x + .28, y + 1.07, .85), 1.1, (140, 190, 255))
    dot(d, (x + .66, y + 1.07, .85), 1.1, (140, 190, 255))


def hoop(d, front):
    cx, cy, cz, r = 6.7, 8.9, 2.7, .8
    if not front:
        box(d, cx - .3, cy - .3, 0, .6, .6, .1, "#30363d")
        line(d, [(cx, cy, .1), (cx, cy, cz - r)], "#8b949e", 5)
    a0 = math.pi if front else 0
    pts = [(cx, cy + r * math.sin(a0 + math.pi * i / 20), cz + r * math.cos(a0 + math.pi * i / 20)) for i in range(21)]
    line(d, pts, "#ffa657", 6)


def drone_body(img, at, t):
    x, y, z = at
    arm, prop = .46, .32
    ends = sorted(((x + sx * arm, y + sy * arm) for sx in (-1, 1) for sy in (-1, 1)), key=lambda p: p[0] + p[1])
    d = ImageDraw.Draw(img)
    for ex, ey in ends:                                    # arms and feet
        line(d, [(x, y, z + .02), (ex, ey, z + .02)], (22, 26, 34), 7)
        line(d, [(ex, ey, z), (ex, ey, z - .13)], (226, 230, 236), 2.5)
    for i, (ex, ey) in enumerate(ends):
        if i == 2:                                         # the body sits between back and front motors
            box(d, x - .22, y - .22, z - .03, .44, .44, .09, "#1f8a5b")
            box(d, x - .16, y - .18, z + .06, .32, .36, .12, "#dfe4ea")
            dot(d, (x + .17, y + .08, z + .03), 2.4, (255, 86, 86) if int(t * 3) % 2 else (90, 255, 140))
            dot(d, (x + .08, y + .17, z + .03), 2.4, (86, 150, 255))
        puck(d, ex, ey, z - .03, .085, .17, "#c3cad4", 10)
        px, py = iso(ex, ey, z + .14)
        rx, ry = prop * S * 1.22 * K, prop * S * .71 * K
        blur = Image.new("RGBA", (int(rx * 2) + 4, int(ry * 2) + 4))
        ImageDraw.Draw(blur).ellipse((1, 1, rx * 2 + 1, ry * 2 + 1), fill=(255, 166, 87, 80), outline=(255, 166, 87, 200), width=K)
        img.alpha_composite(blur, (int(px - rx), int(py - ry)))
        d = ImageDraw.Draw(img)
        spin = TAU * t * 2.75 + i * 1.3
        line(d, [(ex - prop * math.cos(spin), ey - prop * math.sin(spin), z + .14),
                 (ex + prop * math.cos(spin), ey + prop * math.sin(spin), z + .14)], (244, 246, 250), 3.2)
        dot(d, (ex, ey, z + .15), 2.2, (40, 44, 52))


def drone_path(phase, t):
    a = TAU * (t / SECONDS + phase)
    # a loop that threads the hoop at (8.5, 2.9, 2.6)
    return (6.7 - 2.5 * math.sin(a), 7.3 - 1.6 * math.cos(a + math.pi), 2.7 + .45 * math.sin(2 * a))


def render(kind, temp, hour):
    night = not 7 <= hour < 19
    base = shell()
    wall_things(base, kind, temp)
    lit = base.copy()
    for at in ((2.2, 0, 5.4), (7.0, 0, 5.2), (0, 3.0, 5.4), (0, 7.5, 5.4)):
        glow(lit, at, 95, (255, 236, 200), 60)
    inside = Image.new("L", base.size)           # the light stays on the walls
    ImageDraw.Draw(inside).polygon([iso(0, ROOM, 0), iso(0, ROOM, TALL), iso(0, 0, TALL), iso(ROOM, 0, TALL), iso(ROOM, 0, 0), iso(ROOM, ROOM, 0)], fill=255)
    base.paste(lit, (0, 0), inside)
    desk(ImageDraw.Draw(base))
    # still things that sit in front of the moving screens
    middle = clear_layer()
    d = ImageDraw.Draw(middle)
    chair(d)
    bench(d)
    rack(d)
    front = clear_layer()
    bed(front)
    d = ImageDraw.Draw(front)
    shoes(d, 8.35, 8.1, "#22242a", "#f4f2ec", True)
    shoes(d, 8.85, 5.45, "#c9ced6", "#4493f8", False)
    foreground = clear_layer()
    stool(ImageDraw.Draw(foreground))
    frames = []
    for n in range(FPS * SECONDS):
        t = n / FPS
        img = base.copy()
        on_plane(img, window_view(t, kind, hour), "left", WY0, WTOP, WIDTH, WHIGH, .02)
        blinds(ImageDraw.Draw(img))
        on_plane(img, screen_code(t), "right", .28, 3.87, 2.0, 1.36, .625)
        on_plane(img, screen_map(t), "right", 2.42, 3.87, 2.0, 1.36, .625)
        img.alpha_composite(middle)
        d = ImageDraw.Draw(img)
        pc_lights(d, t)
        soft = clear_layer()
        s = ImageDraw.Draw(soft)
        for i in range(3):                           # steam from the mate
            f = (t / SECONDS * 6 + i / 3) % 1
            a, b = iso(.72 + .07 * math.sin(TAU * (f + i * .3)), 1.42, 2.28 + f * .7)
            r = (2.5 + 4.5 * f) * K
            s.ellipse((a - r, b - r, a + r, b + r), fill=(235, 240, 245, int(120 * (1 - f))))
        img.alpha_composite(soft)
        img.alpha_composite(front)
        quadruped_on(img, t)
        img.alpha_composite(foreground)
        mecanum(img, t)
        d = ImageDraw.Draw(img)
        drones = sorted((drone_path(p, t) for p in (0, .36, .68)), key=lambda p: p[0] + p[1])
        hoop(d, False)
        for p in drones:
            if p[1] < 8.9:
                drone_body(img, p, t)
        d = ImageDraw.Draw(img)
        hoop(d, True)
        for p in drones:
            if p[1] >= 8.9:
                drone_body(img, p, t)
        if night:                                    # the room dims a little after dark
            img = ImageChops.multiply(img, Image.new("RGBA", img.size, (214, 214, 232, 255)))
        frames.append(img.convert("RGB").resize((W, H), Image.LANCZOS))
    return frames


def quadruped_on(img, t):
    d = ImageDraw.Draw(img)
    quadruped(d, t)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--weather", choices=["clear", "cloudy", "rain", "storm", "fog"])
    ap.add_argument("--hour", type=int)
    ap.add_argument("--out", default=str(Path(__file__).parent / "room.webp"))
    args = ap.parse_args()
    kind, temp = (args.weather, None) if args.weather else current_weather()
    hour = args.hour if args.hour is not None else datetime.now(timezone(timedelta(hours=-3))).hour
    frames = render(kind, temp, hour)
    times = [1000 // FPS] * len(frames)
    frames[0].save(args.out, save_all=True, append_images=frames[1:], duration=times, loop=0, quality=80, method=4)
    frames[int(len(frames) * .7)].save(Path(args.out).with_suffix(".png"))
    print(kind, temp, f"hour={hour}", f"{Path(args.out).stat().st_size // 1024} KB")
