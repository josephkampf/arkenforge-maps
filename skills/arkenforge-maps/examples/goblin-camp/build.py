#!/usr/bin/env python3
"""Goblin camp in a mountain valley hollow - native Arkenforge map.

60 x 60 squares (300 x 300 ft at 5 ft/sq), one level, noon. Layout: valley runs west->east between scree slopes
that rise to cliffs; a stream meanders through the middle (two plank bridges + a ford);
a palisade with a gate closes each end (west gate north bank, east gate south bank);
chief's lodge + trophy yard on the north bank with the bonfire west of it; wolf pen on
the south bank by the east gate; midden in the NE corner; ~17 goblin huts.

Coordinates: grid squares, x right, y down, (0,0) = top-left.
Needs these packs: The Wild, Dungeons Deep, Essentials, Arkencore, Towns and Cities,
Ice and Snow, Dark Fantasy Demo Pack (community). Swap the A(...) names for your own.
Run:  python3 -I build.py [--save]      (Pillow needed for the preview)
"""
import math, random, sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts"))
import afmap

NAME = "Goblin Camp"
PREVIEW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "preview.png")
SEED = 1489
W = H = 60
SCREE = 5.0                      # squares of scree between valley floor and cliff line
WEST_X, EAST_X = 6.0, 54.2       # palisade lines
WEST_GATE_Y, EAST_GATE_Y = 20.2, 40.4
GATE_W = 2.2
LODGE = (30.4, 19.4)
YARD = (30.2, 25.2)
BONFIRE = (22.5, 22.5)          # beside the path junction, not on it 
PEN = (39.4, 41.0, 49.2, 46.2)   # x0, y0, x1, y1
MIDDEN = (50.6, 22.6)
FORD_X = 15.6
N_HUTS = 17

rng = random.Random(SEED)
cat = afmap.catalog()
def A(name, pack):
    try: return next(k for k, r in cat.items() if r["name"] == name and r["pack"] == pack)
    except StopIteration: sys.exit(f"asset not found: {name!r} in {pack!r}")

# ---- palette ---------------------------------------------------------------------
T_ROCK   = A("Grey rock (texture)", "The Wild")
T_SCREE  = A("Dirt and stone (texture)", "Dungeons Deep")
T_GRASS  = A("Grass (weedy)", "Essentials")
T_DIRT   = A("Grass patches in dirt (texture)", "Towns and Cities")
T_MUD    = A("Mud (texture)", "The Wild")
L_RIVER  = A("River", "Towns and Cities")
L_ROAD   = A("Dirt road", "The Wild")
L_CLIFF  = A("Rocky cliff edge", "Dungeons Deep")
L_PALI   = A("Palisade wall", "The Wild")
L_BRIDGE = A("Plank bridge", "The Wild")
L_FENCE  = A("Bone fence 2", "The Wild")
TENTS    = [A(f"Goblin tent {i}", "The Wild") for i in (1, 2, 3, 4)]
LODGE_A  = A("Bone and leather tent", "The Wild")
TOTEM    = A("Totem (skulls)", "The Wild")
STAKE    = A("Mast (spiked)", "Dungeons Deep")
SKULL    = A("Skull 1", "Community PackDark Fantasy Demo Pack")
BONES    = [A("Bone pile", "Dungeons Deep"), A("Human bones", "Dungeons Deep"),
            A("Human bones 2", "Dungeons Deep"), A("Human bones 3", "Dungeons Deep")]
CHARRED  = A("Charred remains", "Dungeons Deep")
BONFIRE_A= A("Campfire", "Arkencore")
COOKFIRE = A("Campfire (lit)", "Towns and Cities")
TORCH    = A("Torch flame", "The Wild")
DOOR     = A("Door 2 (wood)", "Essentials")
WOOD     = [A("Log pile", "Essentials"), A("Log pile 2", "Essentials"), A("Lumber pile", "Dungeons Deep")]
HIDES    = [A("Animal hide", "The Wild"), A("Hog hide", "The Wild")]
TROUGH   = A("TroughObject", "Essentials")
ROCKS_S  = [A(n, "Essentials") for n in ("Rock (grey)", "Rock 2 (grey)", "Rock 3 (grey)", "Rock pile (grey)", "Rock (grey, large)")]
ROCKS_L  = [A("Giant rock", "Arkencore"), A("Dark cave rock", "Dungeons Deep"), A("Dark cave rock 2", "Dungeons Deep"),
            A("Rock (grey, large)", "Essentials"), A("Mine rock", "Dungeons Deep")]
PINES    = [A("Tree (pine)", "Ice and Snow"), A("Tree (coniferous)", "Essentials")]
BUSHES   = [A(n, "Essentials") for n in ("Bush (thorns, sparse)", "Bush (thorns, thick)", "Bush (long leaf)", "Bush 2 (green)")]

# ---- terrain curves (irregular, never ruled) ------------------------------------
def curve(base, amp, step, fine=0.0):
    xs = [x for x in range(-8, W + 12, step)]
    ys = [base + amp * rng.uniform(-1, 1) for _ in xs]
    ys = [(a + b) / 2 for a, b in zip(ys, ys[1:] + ys[-1:])]
    fx = [x * 0.8 for x in range(-10, int(W / 0.8) + 14)]
    fy = [fine * rng.uniform(-1, 1) for _ in fx]
    def f(x):
        def interp(X, Y):
            for (x0, y0), (x1, y1) in zip(zip(X, Y), zip(X[1:], Y[1:])):
                if x0 <= x <= x1: return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
            return Y[-1]
        return interp(xs, ys) + interp(fx, fy)
    return f

north_edge = curve(14.8, 2.2, 4, 0.3)          # top of the valley floor
south_edge = curve(46.4, 2.2, 4, 0.3)          # bottom of the valley floor
_wob = curve(0, 1.0, 6)
stream_y = lambda x: 31.6 + 3.2 * math.sin(5 * x / 47 + 0.6) + 1.2 * _wob(x)

PATHS = [   # squares; from the agreed plan
    [(-1, 20.2), (WEST_X, 20.2), (11.6, 21.2), (17.2, 23.4), (22.4, 25.2), (26.8, 27.2), (27.8, 30), (28.4, 33.2),
     (32, 35.6), (39.2, 37.6), (46.4, 39.6), (EAST_X, 40.4), (61, 40.6)],
    [(22.4, 25.2), (25.6, 24), (29.8, 23.4)],
    [(17.2, 23.4), (16, 28), (15.4, 32), (16, 36.4), (18.4, 39.2)],
    [(39.2, 37.6), (41, 41)],
    [(32, 35.6), (35.6, 34.4), (46.4, 31.6), (49, 26.4), (47.2, 21.6)],
]

def seg_dist(px, py, a, b):
    (x0, y0), (x1, y1) = a, b
    dx, dy = x1 - x0, y1 - y0
    t = max(0, min(1, ((px - x0) * dx + (py - y0) * dy) / (dx * dx + dy * dy or 1)))
    return math.hypot(px - x0 - t * dx, py - y0 - t * dy)
def path_dist(x, y): return min(seg_dist(x, y, a, b) for p in PATHS for a, b in zip(p, p[1:]))
def nearest_path_angle(x, y):
    best = (1e9, 0)
    for p in PATHS:
        for a, b in zip(p, p[1:]):
            d = seg_dist(x, y, a, b)
            if d < best[0]:
                (x0, y0), (x1, y1) = a, b
                mx, my = (x0 + x1) / 2, (y0 + y1) / 2
                best = (d, math.degrees(math.atan2(my - y, mx - x)))
    return best[1]

m = afmap.MapBuilder(NAME)

# ---- 1. ground (terrain layer, bottom up) ---------------------------------------
m.ground(T_ROCK, -2, -2, W + 2, H + 2)                       # cliffs everywhere first
x = -2.0
while x < W + 2:                                              # scree bands, ragged strips
    w = rng.uniform(2.5, 4.5)
    m.ground(T_SCREE, x, north_edge(x + w / 2) - SCREE - rng.uniform(0, 1.2), x + w, north_edge(x + w / 2) + 0.8)
    m.ground(T_SCREE, x, south_edge(x + w / 2) - 0.8, x + w, south_edge(x + w / 2) + SCREE + rng.uniform(0, 1.2))
    x += w * rng.uniform(0.7, 0.95)
x = -2.0
while x < W + 2:                                              # valley grass, ragged top and bottom
    w = rng.uniform(2.5, 4.5)
    m.ground(T_GRASS, x, north_edge(x + w / 2) + rng.uniform(-0.4, 0.6), x + w, south_edge(x + w / 2) - rng.uniform(-0.4, 0.6))
    x += w * rng.uniform(0.7, 0.95)
x = WEST_X - 1.0                                              # trampled camp floor between the palisades
while x < EAST_X + 1:
    w = rng.uniform(2.5, 4.0)
    m.ground(T_DIRT, x, north_edge(x + w / 2) + rng.uniform(1.0, 2.6), x + w, south_edge(x + w / 2) - rng.uniform(1.0, 2.6))
    x += w * rng.uniform(0.7, 0.95)

# ---- 2. water, roads, cliff lines (terrain layer) - ONE curved line each ------------
STREAM_W = 2.4
STREAM = [(x, stream_y(x)) for x in [-1.0] + list(range(4, W, 6)) + [W + 1.0]]
m.curve(L_RIVER, STREAM, width=STREAM_W)

# bridges: where a path crosses the stream, the path runs straight for the bridge's length
# and the bridge lies along it - so the bridge covers the path exactly
stream_pts = afmap.MapBuilder._spline(STREAM)
BRIDGES = []
for i, p in enumerate(PATHS):
    for c in list(afmap.crossings(p, stream_pts))[::-1]:     # last first, so span indices stay valid
        (cx, cy), ang, span = c
        if abs(cx - FORD_X) < 2: continue                      # the ford path gets stepping stones instead
        half = (STREAM_W / 2 + 1.0) / max(0.35, abs(math.sin(ang)))   # spans the water at this angle
        p = afmap.straight_through(p, c, half)
        dx, dy = half * math.cos(ang), half * math.sin(ang)
        BRIDGES.append(((cx - dx, cy - dy, cx + dx, cy + dy), (cx, cy)))
    PATHS[i] = p
for p in PATHS:
    m.curve(L_ROAD, p, width=1.6)
for (x0, y0, x1, y1), _ in BRIDGES:
    m.line(L_BRIDGE, x0, y0, x1, y1, width=1.8)               # a touch wider than the 1.6 path
BRIDGES = [c for _, c in BRIDGES]
for edge, sgn in ((north_edge, -1), (south_edge, 1)):
    xs = [-1.0] + [x + rng.uniform(-0.5, 0.5) for x in range(5, W, 6)] + [W + 1.0]
    pts = [(x, edge(x) + sgn * (SCREE + rng.uniform(-0.4, 0.4))) for x in xs]
    if sgn > 0: pts = pts[::-1]            # draw the south cliff the other way so the art faces the valley
    m.curve(L_CLIFF, pts, width=1.8, blocks=["vision", "movement"])

# ---- 3. scree rocks, ford stones (object layer, low) ------------------------------
def on_scree(x, y): return north_edge(x) - SCREE < y < north_edge(x) - 0.3 or south_edge(x) + 0.3 < y < south_edge(x) + SCREE
def on_cliff(x, y): return y < north_edge(x) - SCREE - 1 or y > south_edge(x) + SCREE + 1
scree_poly_n = [(x, north_edge(x) - SCREE + 0.4) for x in range(0, W + 1, 2)] + [(x, north_edge(x) - 0.6) for x in range(W, -1, -2)]
scree_poly_s = [(x, south_edge(x) + 0.6) for x in range(0, W + 1, 2)] + [(x, south_edge(x) + SCREE - 0.4) for x in range(W, -1, -2)]
for poly, sd in ((scree_poly_n, 3), (scree_poly_s, 4)):
    m.scatter(ROCKS_S, poly, spacing=1.6, seed=sd, size=1.0, size_jitter=0.5, clump=0.6)
for i in range(6):
    t = i / 5
    m.place(ROCKS_S[1], FORD_X + rng.uniform(-0.5, 0.5), stream_y(FORD_X) - 2.2 + 4.4 * t, size=0.9, rotation=rng.uniform(0, 360))

# ---- 4. camp features -------------------------------------------------------------
# chief's lodge and trophy yard
m.place(LODGE_A, *LODGE, size=6.0, rotation=-4)              # 30 ft chief's lodge
for k in range(18):
    a = 2 * math.pi * k / 18 + rng.uniform(-0.06, 0.06)
    if abs(math.atan2(math.sin(a - 2.6), math.cos(a - 2.6))) < 0.4: continue      # opening toward the bonfire
    if abs(math.atan2(math.sin(a + 1.55), math.cos(a + 1.55))) < 0.35: continue   # opening toward the lodge
    sx, sy = YARD[0] + 3.2 * math.cos(a), YARD[1] + 2.4 * math.sin(a)
    m.place(STAKE, sx, sy, size=0.55, rotation=rng.uniform(0, 360))
    if rng.random() < 0.6:
        m.place(SKULL, sx + 0.1, sy - 0.15, size=0.25, rotation=rng.uniform(-25, 25), brightness=0.45 + rng.uniform(0, 0.1))
for _ in range(4):
    m.place(rng.choice(BONES), YARD[0] + rng.uniform(-2, 2), YARD[1] + rng.uniform(-1.5, 1.5), size=0.9, rotation=rng.uniform(0, 360))
m.place(TOTEM, *YARD, size=2.0)
# bonfire
m.place(BONFIRE_A, *BONFIRE, size=1.4, light=dict(flicker=True))   # ~7 ft fire ring
# midden
for _ in range(9):
    m.place(rng.choice(BONES + [CHARRED]), MIDDEN[0] + rng.uniform(-2.2, 2.2), MIDDEN[1] + rng.uniform(-1.6, 1.6),
            size=rng.uniform(0.7, 1.2), rotation=rng.uniform(0, 360), brightness=0.42)
# wolf pen: bone fence with a gap toward the path, trough, bones, hides
px0, py0, px1, py1 = PEN
gate_x = 41.0
m.curve(L_FENCE, [(gate_x + 1.1, py0), (px1, py0 + 0.3), (px1 - 0.2, py1), (px0 + 0.4, py1 + 0.2), (px0, py0), (gate_x - 1.1, py0)],
        width=0.9, smooth=False)
m.place(TROUGH, px1 - 1.4, py0 + 1.6, size=1.4, rotation=90)
for _ in range(5):
    m.place(rng.choice(BONES), rng.uniform(px0 + 1, px1 - 1), rng.uniform(py0 + 1, py1 - 1), size=0.9, rotation=rng.uniform(0, 360))
m.place(HIDES[0], px0 + 1.8, py1 - 1.6, size=1.4, rotation=rng.uniform(0, 360), brightness=0.45)

# ---- 5. huts, cookfires, clutter ----------------------------------------------------
SOLID = [(LODGE[0], LODGE[1], 3.6), (YARD[0], YARD[1], 3.6), (BONFIRE[0], BONFIRE[1], 2.4), (MIDDEN[0], MIDDEN[1], 2.8),
         ((px0 + px1) / 2, (py0 + py1) / 2, 5.6)] + [(bx, by, 2.5) for bx, by in BRIDGES]
def free(x, y, r, m_=1.0): return all(math.hypot(x - a, y - b) > r + c + m_ for a, b, c in SOLID)
def floor_ok(x, y, r):
    return (WEST_X + r + 1 < x < EAST_X - r - 1 and north_edge(x) + r + 0.5 < y < south_edge(x) - r - 0.5
            and abs(y - stream_y(x)) > r + 2.4 and path_dist(x, y) > r + 1.0)
huts, tries = [], 0
while len(huts) < N_HUTS and tries < 40000:
    tries += 1
    r = rng.uniform(1.1, 1.4)          # goblin tents 11-14 ft across
    x, y = rng.uniform(WEST_X, EAST_X), rng.uniform(12, 49)
    if floor_ok(x, y, r) and free(x, y, r, 1.0):
        huts.append((x, y, r)); SOLID.append((x, y, r))
for x, y, r in huts:   # tent door faces the nearest path
    m.place(rng.choice(TENTS), x, y, size=2 * r * rng.uniform(1.05, 1.2), rotation=nearest_path_angle(x, y) + 90 + rng.uniform(-20, 20),
            hue=0.5 + rng.uniform(-0.02, 0.02), saturation=0.5 + rng.uniform(-0.08, 0.05), brightness=0.5 + rng.uniform(-0.08, 0.05))
def spot(r, near=4.0):
    for _ in range(6000):
        x, y = rng.uniform(WEST_X, EAST_X), rng.uniform(12, 49)
        if floor_ok(x, y, r) and free(x, y, r, 0.6) and path_dist(x, y) < near + r:
            SOLID.append((x, y, r)); return x, y
for _ in range(3):
    s = spot(0.7)
    if s: m.place(COOKFIRE, *s, size=1.0, rotation=rng.uniform(0, 360))
for _ in range(5):
    s = spot(0.9)
    if s: m.place(rng.choice(WOOD), *s, size=1.5, rotation=rng.uniform(0, 360))
for _ in range(5):
    s = spot(0.8)
    if s: m.place(rng.choice(HIDES), *s, size=1.4, rotation=rng.uniform(0, 360), brightness=0.47)

# ---- 6. palisades + gates (object layer, above the camp) ---------------------------
def palisade(xl, gate_y, east):
    y0, y1 = north_edge(xl) - SCREE - 0.3, south_edge(xl) + SCREE + 0.3
    xw = lambda y: xl + 0.45 * math.sin(y / 2.6) + 0.2 * math.sin(y / 1.1)
    for a, b in ((y0, gate_y - GATE_W / 2), (gate_y + GATE_W / 2, y1)):
        ys = [a] + [v for v in [a + 3.4 * k for k in range(1, 40)] if v < b - 1] + [b]
        m.curve(L_PALI, [(xw(v), v) for v in ys], width=1.0)
    m.place(DOOR, xw(gate_y), gate_y, size=GATE_W, rotation=90, toggleable=True, blocks=["light", "vision", "movement"])
    for gy in (gate_y - GATE_W / 2 - 0.3, gate_y + GATE_W / 2 + 0.3):
        m.place(STAKE, xw(gy), gy, size=0.8)
        m.place(TORCH, xw(gy) + (-0.9 if east else 0.9), gy, size=0.35, light=dict(radius=9.0, flicker=True))
palisade(WEST_X, WEST_GATE_Y, False)
palisade(EAST_X, EAST_GATE_Y, True)

# ---- 7. vegetation and boulders last (canopies on top) ------------------------------
valley_edge_n = [(x, north_edge(x) - 0.8) for x in range(0, W + 1, 2)] + [(x, north_edge(x) + 2.2) for x in range(W, -1, -2)]
valley_edge_s = [(x, south_edge(x) - 2.2) for x in range(0, W + 1, 2)] + [(x, south_edge(x) + 0.8) for x in range(W, -1, -2)]
camp_core = (WEST_X + 1, north_edge(30) + 2, EAST_X - 1, south_edge(30) - 2)
for poly, sd in ((valley_edge_n, 21), (valley_edge_s, 22)):
    m.scatter(BUSHES, poly, spacing=2.2, seed=sd, size=1.1, clump=0.7,
              avoid=[(WEST_X - 1.5, 0, WEST_X + 1.5, H), (EAST_X - 1.5, 0, EAST_X + 1.5, H), (px0 - 1, py0 - 1, px1 + 1, py1 + 1)])
cliff_n = [(x, -1) for x in (-1, W + 1)] + [(x, north_edge(x) - SCREE - 1.4) for x in range(W + 1, -2, -2)]
cliff_s = [(x, south_edge(x) + SCREE + 1.4) for x in range(-1, W + 2, 2)] + [(W + 1, H + 1), (-1, H + 1)]
for poly, sd in ((cliff_n, 31), (cliff_s, 32)):
    m.scatter(ROCKS_L, poly, spacing=3.4, seed=sd, size=2.4, size_jitter=0.45, clump=0.5)
    m.scatter(PINES, poly, spacing=3.0, seed=sd + 10, size=2.6, size_jitter=0.3, clump=0.65, hue_jitter=0.02)

m.time_of_day(12)
m.start_view(17, 25)     # opens on the west gate, bonfire and lodge - about one TV screen (34 x 19)

if __name__ == "__main__":
    m.preview(PREVIEW, px_per_square=20)
    print("preview:", PREVIEW, "| objects:", len(m.tiles), "| huts:", len(huts))
    if "--save" in sys.argv:
        print("saved:", m.save())
