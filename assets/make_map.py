"""A quadruped maps a room with LiDAR, the walls spell a name, then three drones fly over it.

The scene is rendered to an animated image, so every visitor sees the robot, its rays and the map
in step, however slow their browser is.

Usage: python3 make_map.py   (needs Pillow; writes map.webp and map.png next to this file)
"""
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw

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


def path(points):
    return [P(*p) for p in points]


# ---- timeline (seconds) ----
TOTAL, DRIVE, FLY0, FLY1, END = 26.0, 14.0, 14.3, 22.0, 25.0
FPS, GAIT_HZ, DOG = 20, 2.8, 1.35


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
seen_free, seen_wall = {}, {}
for f, p in enumerate(poses):
    b = min(BUCKETS - 1, f * BUCKETS // FRAMES)
    for k in range(240):
        free, hit, _ = cast(p, math.radians(k * 1.5 + f * 0.37))
        for c in free:
            seen_free.setdefault(c, b)
        if hit:
            seen_wall.setdefault(hit, b)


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
        return [path(q) for q in sides[2:]], path(high)

    body_side, body_top = box(-3.8, 3.8, 1.5, 3.9, 5.6)
    head_side, head_top = box(3.8, 5.8, 1.1, 4.7, 6.4)
    eye = path([world(5.9, -.6, 5.6), world(5.9, .6, 5.6)])
    return far, body_side + head_side, [body_top, head_top], near, eye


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


# ---- drawing: everything is painted at twice the size, then scaled down ----
K = 2
BG, FLOOR = (13, 17, 23), (23, 33, 50)
HEIGHTS = ((0.0, "#1c3f78", 2.0), (1.1, "#2168b0", 2.0), (2.2, "#1fa3c4", 2.2), (3.3, "#5fd6b0", 2.5), (4.4, "#fbf7b5", 4.2))


def up(points):
    return [(a * K, b * K) for a, b in points]


def line(d, points, colour, width, closed=False):
    pts = up(points)
    d.line(pts + pts[:1] if closed else pts, fill=colour, width=round(width * K), joint="curve")


def dot(d, point, colour, size):
    (a, b), r = up([point])[0], size * K / 2
    d.ellipse((a - r, b - r, a + r, b + r), fill=colour)


def clear():
    return Image.new("RGBA", (CW * K, CH * K), (0, 0, 0, 0))


# Layers that only ever grow: the floor with the trail, and one point-cloud layer per height,
# so that high points always sit on top of low ones.
ground = Image.new("RGBA", (CW * K, CH * K), BG + (255,))
layers = [clear() for _ in HEIGHTS]
rng = random.Random(7)


def reveal(bucket):
    d = ImageDraw.Draw(ground)
    for c, b in seen_free.items():
        if b == bucket:
            x, y = c
            d.polygon(up(path([(x, y), (x + 1, y), (x + 1, y + 1.04), (x, y + 1.04)])), fill=FLOOR)
    new = sorted((c for c, b in seen_wall.items() if b == bucket), key=lambda c: (c[1], c[0]))
    for (z, colour, size), layer in zip(HEIGHTS, layers):
        d = ImageDraw.Draw(layer)
        for i, j in new:
            if z < 1 or (0 < i < W - 1 and 0 < j < H - 1):  # keep the room boundary low
                dot(d, P(i + .5 + rng.uniform(-.1, .1), j + .5 + rng.uniform(-.1, .1), z), colour, size)


def draw_dog(d, i):
    far, sides, tops, near, eye = dog(i)
    for leg in far:
        line(d, leg, "#7d8da6", 2.6)
    for quad in sides:
        d.polygon(up(quad), fill="#8b9bb4", outline=BG)
    for quad in tops:
        d.polygon(up(quad), fill="#e6edf3", outline=BG)
    for leg in near:
        line(d, leg, "#e6edf3", 2.8)
    line(d, eye, "#4493f8", 2.4)


def draw_drone(d, at):
    a, b = P(*at)
    arm, r = (15.4, 7), 8.4
    for sx in (-1, 1):
        line(d, [(a - sx * arm[0], b - arm[1]), (a + sx * arm[0], b + arm[1])], "#e6edf3", 2.4)
    for sx in (-1, 1):
        for sy in (-1, 1):
            cx, cy = a + sx * arm[0], b + sy * arm[1]
            d.ellipse([v * K for v in (cx - r, cy - r * .45, cx + r, cy + r * .45)], outline="#ffa657", width=4)
    dot(d, (a, b), "#e6edf3", 8.4)


def draw_hoop(d, front):
    if not front:
        line(d, path([(gate_x, GATE_Y, 0), (gate_x, GATE_Y, GATE_Z - GATE_R)]), "#ffa657", 3.5)
    line(d, hoop(front), "#ffa657", 3.5)


def frame(t, trail):
    i = min(FRAMES - 1, round(t * FPS))
    img = ground.copy()
    d = ImageDraw.Draw(img)
    if len(trail) > 1:
        line(d, trail, "#2f66ad", 1.5)
    if t <= DRIVE:  # rays leave from where the robot is in this very frame
        p = poses[i]
        ends = [cast(p, math.radians(k + i * 1.7))[2] for k in range(0, 360, 9)]
        beams = clear()
        b = ImageDraw.Draw(beams)
        origin = P(p[0], p[1], 6.4 * DOG)
        for e in ends:
            line(b, [origin, P(e[0], e[1], 2)], (255, 123, 114, 120), 1)
        for e in ends:
            if (int(e[0]), int(e[1])) in walls:
                dot(b, P(e[0], e[1], 2), (255, 123, 114, 255), 4)
        img.alpha_composite(beams)
    for layer in layers:
        img.alpha_composite(layer)
    d = ImageDraw.Draw(img)
    draw_dog(d, i)
    if t >= FLY0 - 1:
        draw_hoop(d, False)
    if t >= FLY0:
        u = min(1.0, (t - FLY0) / (FLY1 - FLY0))
        where = [drone_pos(k, u) for k in (0, 2, 1)]
        shade = clear()
        s = ImageDraw.Draw(shade)
        for x, y, _ in where:
            a, b = P(x, y)
            s.ellipse([v * K for v in (a - 14, b - 5.6, a + 14, b + 5.6)], fill=(0, 0, 0, 140))
        img.alpha_composite(shade)
        d = ImageDraw.Draw(img)
        for at in where:
            draw_drone(d, at)
    if t >= FLY0 - 1:
        draw_hoop(d, True)
    out = img.convert("RGB").resize((CW, CH), Image.LANCZOS)
    if t > END:  # fade back to an empty room before the loop restarts
        out = Image.blend(out, Image.new("RGB", out.size, BG), (t - END) / (TOTAL - END))
    return out


here = Path(__file__).parent
frames, trail, shown, still = [], [], 0, None
for n in range(int(TOTAL * FPS)):
    t = n / FPS
    i = min(FRAMES - 1, round(t * FPS))
    while shown <= min(BUCKETS - 1, i * BUCKETS // FRAMES):
        reveal(shown)
        shown += 1
    if n < FRAMES:
        trail.append(P(*poses[n]))
    frames.append(frame(t, trail))
    if t <= END:
        still = frames[-1]
OUT = (1040, round(CH * 1040 / CW))
frames = [f.resize(OUT, Image.LANCZOS) for f in frames]
still = still.resize(OUT, Image.LANCZOS)
times = [round((n + 1) * 1000 / FPS) - round(n * 1000 / FPS) for n in range(len(frames))]
frames[0].save(here / "map.webp", save_all=True, append_images=frames[1:], duration=times, loop=0,
               quality=72, method=4)
still.save(here / "map.png", optimize=True)
print(f"{OUT[0]}x{OUT[1]}px, {len(frames)} frames, {(here / 'map.webp').stat().st_size // 1024} KB")
