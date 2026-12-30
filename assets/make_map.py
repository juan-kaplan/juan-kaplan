"""A quadruped maps a room with LiDAR, the walls spell a name, then three drones fly over it.

Usage: python3 make_map.py   (standard library only; writes map.svg next to this file)
"""
import math
import random
from pathlib import Path

FONT = {  # 5 x 7
    "J": "..### ...#. ...#. ...#. ...#. #..#. .##..",
    "U": "#...# #...# #...# #...# #...# #...# .###.",
    "A": ".###. #...# #...# ##### #...# #...# #...#",
    "N": "#...# ##..# ##..# #.#.# #..## #..## #...#",
    "K": "#...# #..#. #.#.. ##... #.#.. #..#. #...#",
    "P": "####. #...# #...# ####. #.... #.... #....",
    "L": "#.... #.... #.... #.... #.... #.... #####",
}
NAME, PX, GAP, SPACE, MARGIN, AISLE = "JUAN KAPLAN", 3, 4, 12, 10, 13

# ---- world (units are grid cells; x right, y towards the viewer, z up) ----
walls, x, gate_x = set(), MARGIN, 0.0
for ch in NAME:
    if ch == " ":
        gate_x = x - GAP + SPACE / 2
        x += SPACE - GAP
        continue
    rows = FONT[ch].split()
    on = lambda r, c: 0 <= r < 7 and 0 <= c < 5 and rows[r][c] == "#"
    for r in range(7):
        for c in range(5):
            if on(r, c):
                walls |= {(x + c * PX + a, AISLE + r * PX + b) for a in range(PX) for b in range(PX)}
            for dc in (-1, 1):  # join pixels that only touch at a corner
                if on(r, c) and on(r + 1, c + dc) and not on(r + 1, c) and not on(r, c + dc):
                    cx, cy = x + (c + (dc > 0)) * PX, AISLE + (r + 1) * PX
                    walls |= {(cx - (dc > 0), cy), (cx - (dc < 0), cy - 1)}
    x += 5 * PX + GAP
W, H = x - GAP + MARGIN, AISLE * 2 + 7 * PX
walls |= {(i, j) for i in range(W) for j in (0, H - 1)} | {(i, j) for i in (0, W - 1) for j in range(H)}

# ---- camera: slightly oblique, slightly tapered towards the back ----
S, SY, SZ, SHEAR, TOP = 5.4, 5.0, 4.6, 0.3, 80
CW, CH = round((W + H * SHEAR) * S + 16), round(TOP + H * SY + 16)


def P(x, y, z=0.0):
    k = 0.92 + 0.08 * y / H
    return (CW / 2 + ((x - W / 2) - (y - H / 2) * SHEAR) * S * k, TOP + y * SY - z * SZ)


def path(points, close=False):
    return "M" + "L".join(f"{a:.1f} {b:.1f}" for a, b in (P(*p) for p in points)) + ("z" if close else "")


# ---- timeline (seconds) ----
TOTAL, DRIVE, FLY0, FLY1, END = 26.0, 14.0, 14.3, 22.0, 25.0
FPS, GAIT_HZ, DOG = 24, 2.8, 1.35


def pct(sec):
    return 100 * sec / TOTAL


def route(n):
    """n poses on a rounded loop: along the near aisle, up, back along the far aisle."""
    x0, x1, y0, y1, r = 5.5, W - 5.5, 6.5, H - 6.5, 5.0
    pts = []
    def line(a, b):
        k = max(2, int(math.dist(a, b) * 4))
        pts.extend((a[0] + (b[0] - a[0]) * t / k, a[1] + (b[1] - a[1]) * t / k) for t in range(k))
    def arc(cx, cy, start):
        pts.extend((cx + r * math.cos(start - math.pi / 2 * t / 30), cy + r * math.sin(start - math.pi / 2 * t / 30)) for t in range(30))
    line((x0 + r, y1), (x1 - r, y1)); arc(x1 - r, y1 - r, math.pi / 2)
    line((x1, y1 - r), (x1, y0 + r)); arc(x1 - r, y0 + r, 0)
    line((x1 - r, y0), (x0 + r, y0)); arc(x0 + r, y0 + r, -math.pi / 2)
    line((x0, y0 + r), (x0, y1 - r)); arc(x0 + r, y1 - r, -math.pi)
    pts.append(pts[0])
    return [pts[round(i * (len(pts) - 1) / (n - 1))] for i in range(n)]


def cast(p, ang, reach=24.0):
    dx, dy, free, d = math.cos(ang), math.sin(ang), [], 0.0
    while d < reach:
        d += 0.2
        q = (p[0] + dx * d, p[1] + dy * d)
        c = (int(q[0]), int(q[1]))
        if c in walls:
            return free, c, q
        free.append(c)
    return free, None, q


FRAMES = int(DRIVE * FPS) + 1
poses = route(FRAMES)
BUCKETS = 96
seen_free, seen_wall, fans = {}, {}, []
for f, p in enumerate(poses):
    b = min(BUCKETS - 1, f * BUCKETS // FRAMES)
    for k in range(240):
        free, hit, _ = cast(p, math.radians(k * 1.5 + f * 0.37))
        for c in free:
            seen_free.setdefault(c, b)
        if hit:
            seen_wall.setdefault(hit, b)
    if f % 3 == 0:
        fans.append((p, [cast(p, math.radians(k + f * 1.7))[2] for k in range(0, 360, 9)]))


# ---- the robot dog: trot gait, two-link legs solved analytically ----
def heading(i):
    a, b = poses[max(0, i - 4)], poses[min(FRAMES - 1, i + 4)]
    return math.atan2(b[1] - a[1], b[0] - a[0])


def dog(i):
    (px, py), th = poses[i], heading(i)
    c, s = math.cos(th), math.sin(th)
    def world(u, v, z):  # body frame (forward, side, up) to world
        u, v, z = u * DOG, v * DOG, z * DOG
        return (px + u * c - v * s, py + u * s + v * c, z)
    t = i / FPS
    speed = math.dist(poses[0], poses[1]) * FPS
    stride, L = min(5.0, speed / GAIT_HZ / 2 / DOG), 2.7
    moving = i < FRAMES - 1
    far, near = [], []
    for u, v, phase in ((3.2, 1.7, 0), (3.2, -1.7, .5), (-3.2, 1.7, .5), (-3.2, -1.7, 0)):
        q = (t * GAIT_HZ + phase) % 1
        if not moving:
            du, dz = 0, 0
        elif q < .5:  # stance: the foot moves back under the hip
            du, dz = stride * (.5 - 2 * q), 0
        else:  # swing
            du, dz = stride * (-.5 + (1 - math.cos(math.pi * (q - .5) * 2)) / 2), 1.6 * math.sin(math.pi * (q - .5) * 2)
        hz = 4.4
        fx, fz = du, dz - hz  # foot relative to hip, in the leg's plane
        d = min(math.hypot(fx, fz), 2 * L - 1e-3)
        a = math.atan2(fz, fx) - math.acos(d / (2 * L))  # knee points backwards
        knee = world(u + L * math.cos(a), v, hz + L * math.sin(a))
        leg = path([world(u, v, hz), knee, world(u + du, v, dz)])
        (near if world(u, v, 0)[1] > py else far).append(leg)

    def box(u0, u1, w, z0, z1):
        low = [world(u0, -w, z0), world(u1, -w, z0), world(u1, w, z0), world(u0, w, z0)]
        high = [(a, b, z1) for a, b, _ in low]
        sides = [[low[j], low[(j + 1) % 4], high[(j + 1) % 4], high[j]] for j in range(4)]
        sides.sort(key=lambda q: sum(p[1] for p in q))
        return "".join(path(q, True) for q in sides[2:]), path(high, True)

    body_side, body_top = box(-3.8, 3.8, 1.5, 3.9, 5.6)
    head_side, head_top = box(3.8, 5.8, 1.1, 4.7, 6.4)
    eye = path([world(5.9, -.6, 5.6), world(5.9, .6, 5.6)])
    return ["".join(far), body_side + head_side, body_top + head_top, "".join(near), eye]


# ---- drones: triangle, single file through the hoop, triangle again ----
GATE_Y, GATE_Z, GATE_R = H / 2, 13.0, 8.0


def smooth(a):
    a = max(0.0, min(1.0, a))
    return a * a * (3 - 2 * a)


def drone_pos(k, u):
    """Drone k at flight fraction u in [0, 1]."""
    cx = 13 + (W - 26) * smooth(u)
    w = smooth((32 - abs(cx - gate_x)) / 16)  # 1 = single file
    tri = ((5, 0), (-4, -10), (-4, 10))[k]
    line = ((12, 0), (0, 0), (-12, 0))[k]
    z = GATE_Z * min(smooth(u / .16), smooth((1 - u) / .16))
    return (cx + tri[0] * (1 - w) + line[0] * w, GATE_Y + tri[1] * (1 - w), z)


def hoop(front):
    a0, a1 = (0, math.pi) if front else (math.pi, 2 * math.pi)
    return path([(gate_x, GATE_Y + GATE_R * math.sin(a0 + (a1 - a0) * t / 30), GATE_Z + GATE_R * math.cos(a0 + (a1 - a0) * t / 30)) for t in range(31)])


# ---- SVG ----
def floor_path(cs):
    cs, out, i = sorted(cs, key=lambda c: (c[1], c[0])), [], 0
    while i < len(cs):
        j = i
        while j + 1 < len(cs) and cs[j + 1] == (cs[j][0] + 1, cs[j][1]):
            j += 1
        (x, y), x2 = cs[i], cs[j][0] + 1
        out.append(path([(x, y), (x2, y), (x2, y + 1.04), (x, y + 1.04)], True))
        i = j + 1
    return "".join(out)


HEIGHTS = ((0.0, "#1c3f78", 2.0), (1.1, "#2168b0", 2.0), (2.2, "#1fa3c4", 2.2), (3.3, "#5fd6b0", 2.5), (4.4, "#fbf7b5", 4.2))
rng = random.Random(7)
css = [f".a{{animation:{TOTAL}s linear infinite}}"]
out = [f'<rect width="{CW}" height="{CH}" rx="8" fill="#0d1117"/>']
floors, clouds = [], []
for b in range(BUCKETS):
    t = pct(DRIVE * b / BUCKETS)
    css.append(f"@keyframes c{b}{{0%,{t:.2f}%{{opacity:0}}{t + .7:.2f}%,{pct(END):.2f}%{{opacity:1}}100%{{opacity:0}}}}")
    fl = [c for c, v in seen_free.items() if v == b]
    floors.append(f'<path class="a" style="animation-name:c{b}" fill="#172132" d="{floor_path(fl)}"/>')
    wl = sorted((c for c, v in seen_wall.items() if v == b), key=lambda c: c[1])
    if wl:
        layers = []
        for z, colour, size in HEIGHTS:
            cells = wl if z < 1 else [(i, j) for i, j in wl if 0 < i < W - 1 and 0 < j < H - 1]
            dots = "".join("M{:.1f} {:.1f}h0".format(*P(i + .5 + rng.uniform(-.1, .1), j + .5 + rng.uniform(-.1, .1), z)) for i, j in cells)
            layers.append(f'<path stroke="{colour}" stroke-width="{size}" d="{dots}"/>')
        clouds.append((z, b, layers))
# draw layer by layer so that high points always sit on top of low ones
cloud = "".join(f'<g class="a" style="animation-name:c{b}">{layers[n]}</g>' for n in range(len(HEIGHTS)) for _, b, layers in clouds)
out += floors

trail = [P(p[0], p[1]) for p in poses]
length = sum(math.dist(a, b) for a, b in zip(trail, trail[1:]))
css.append(f"@keyframes trail{{0%{{stroke-dashoffset:{length:.0f};opacity:1}}{pct(DRIVE):.2f}%,{pct(END):.2f}%{{stroke-dashoffset:0;opacity:1}}100%{{stroke-dashoffset:0;opacity:0}}}}")
out.append(f'<path class="a" style="animation-name:trail" fill="none" stroke="#4493f8" stroke-width="1.5" opacity=".7" stroke-dasharray="{length:.0f}" d="{path([(a, b, 0) for a, b in poses])}"/>')

slot = DRIVE / len(fans)
css.append(f"@keyframes fan{{0%{{opacity:1}}{pct(slot):.3f}%,100%{{opacity:0}}}}")
out.append('<g class="m">')
for i, (p, ends) in enumerate(fans):
    a, b = P(p[0], p[1], 6.4 * DOG)
    rays = "".join("M{:.0f} {:.0f}L{:.0f} {:.0f}".format(a, b, *P(e[0], e[1], 2)) for e in ends)
    out.append(f'<path class="a" opacity="0" style="animation-name:fan;animation-delay:{i * slot:.3f}s" stroke="#ff7b72" stroke-width="1" stroke-opacity=".5" d="{rays}"/>')
    hits = "".join("M{:.0f} {:.0f}h0".format(*P(e[0], e[1], 2)) for e in ends if (int(e[0]), int(e[1])) in walls)
    out.append(f'<path class="a" opacity="0" style="animation-name:fan;animation-delay:{i * slot:.3f}s" stroke="#ff7b72" stroke-width="4" d="{hits}"/>')
out.append("</g>")
out.append(cloud)


def anim(tag, attr, values, times, extra=""):
    return (f'<{tag} attributeName="{attr}" {extra} dur="{TOTAL}s" repeatCount="indefinite" calcMode="discrete" '
            f'values="{";".join(values)}" keyTimes="{";".join(f"{t:.4f}" for t in times)}"/>')


# robot dog
frames = [dog(i) for i in range(FRAMES)]
times = [i / FPS / TOTAL for i in range(FRAMES)]
styles = ('fill="none" stroke="#7d8da6" stroke-width="2.6"', 'fill="#8b9bb4" stroke="#0d1117" stroke-width=".6"',
          'fill="#e6edf3" stroke="#0d1117" stroke-width=".6"', 'fill="none" stroke="#e6edf3" stroke-width="2.8"',
          'fill="none" stroke="#4493f8" stroke-width="2.4"')
css.append(f"@keyframes show{{0%,{pct(END):.2f}%{{opacity:1}}100%{{opacity:0}}}}")
out.append('<g class="m a" style="animation-name:show">')
for n, style in enumerate(styles):
    out.append(f'<path {style} d="{frames[-1][n]}">{anim("animate", "d", [f[n] for f in frames], times)}</path>')
out.append("</g>")

# hoop (back half), drones, hoop (front half)
post = path([(gate_x, GATE_Y, 0), (gate_x, GATE_Y, GATE_Z - GATE_R)])
css.append(f"@keyframes gate{{0%,{pct(FLY0 - 1):.2f}%{{opacity:0}}{pct(FLY0):.2f}%,{pct(END):.2f}%{{opacity:1}}100%{{opacity:0}}}}")
gate = lambda d: f'<g class="m a" style="animation-name:gate"><path fill="none" stroke="#ffa657" stroke-width="9" stroke-opacity=".2" d="{d}"/><path fill="none" stroke="#ffa657" stroke-width="3.5" d="{d}"/></g>'
out.append(gate(hoop(False) + post))
n = int((FLY1 - FLY0) * FPS)
ftimes = [0.0] + [(FLY0 + (FLY1 - FLY0) * i / n) / TOTAL for i in range(n + 1)]
css.append(f"@keyframes fly{{0%,{pct(FLY0 - .4):.2f}%{{opacity:0}}{pct(FLY0):.2f}%,{pct(END):.2f}%{{opacity:1}}100%{{opacity:0}}}}")
ring = lambda cx, cy, r: f"M{cx - r} {cy}a{r} {r * .45} 0 1 0 {2 * r} 0a{r} {r * .45} 0 1 0 -{2 * r} 0"
craft = ('<path stroke="#e6edf3" stroke-width="1.8" d="M-11 -5L11 5M-11 5L11 -5"/>'
         + f'<path fill="none" stroke="#ffa657" stroke-width="1.5" d="{ring(-11, -5, 6)}{ring(11, -5, 6)}{ring(-11, 5, 6)}{ring(11, 5, 6)}"/>'
         + '<circle r="3" fill="#e6edf3"/>')
for k in (0, 2, 1):
    ps = [drone_pos(k, 0)] + [drone_pos(k, i / n) for i in range(n + 1)]
    for inner, pts, extra in (('<ellipse rx="10" ry="4" fill="#000" opacity=".55"/>', [(a, b, 0) for a, b, _ in ps], ""), (craft, ps, "")):
        vals = ["{:.1f} {:.1f}".format(*P(*p)) for p in pts]
        out.append(f'<g class="m a" style="animation-name:fly"><g transform="translate({vals[-1]})">{anim("animateTransform", "transform", vals, ftimes, "type=" + chr(34) + "translate" + chr(34))}<g transform="scale(1.4)">{inner}</g></g></g>')
out.append(gate(hoop(True)))

css.append("@media (prefers-reduced-motion:reduce){.a{animation:none!important}.m{display:none}}")
svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {CW} {CH}" width="{CW}" height="{CH}" role="img" aria-label="{NAME.title()}">'
       f"<title>{NAME.title()}</title><style>{''.join(css)}</style><g stroke-linecap=\"round\" stroke-linejoin=\"round\">{''.join(out)}</g></svg>")
(Path(__file__).parent / "map.svg").write_text(svg)
print(f"{CW}x{CH}px, {len(svg) // 1024} KB")
