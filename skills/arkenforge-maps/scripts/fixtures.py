#!/usr/bin/env python3
"""Format-change kit: reference maps + a schema snapshot, so the writer can be retrained
when Arkenforge changes its map format.

  python3 -I fixtures.py build      # (re)generate one small map per feature into ../fixtures/generated
  python3 -I fixtures.py install    # copy every fixture into Arkenforge: MyAssets/Maps/Fixtures/
  python3 -I fixtures.py schema     # snapshot every class/member/type the fixtures use -> ../reference/schema.json
  python3 -I fixtures.py check [map ...]
                                    # can we still read these maps? round-trip them, and compare
                                    # their classes against schema.json (default: MyAssets/Maps/Fixtures/*)

Fixtures come in two kinds:
  fixtures/arkenforge-saved/  maps Arkenforge itself saved (ground truth for the format)
  fixtures/generated/         maps this toolkit wrote, one feature each, from Essentials assets
See reference/FORMAT-CHANGES.md for the retraining procedure.
"""
import glob, json, os, shutil, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nrbfw, paths
from nrbf import Obj, Arr

SKILL = paths.SKILL
FIX = os.path.join(SKILL, "fixtures")
GEN = os.path.join(FIX, "generated")
SAVED = os.path.join(FIX, "arkenforge-saved")
SCHEMA = os.path.join(SKILL, "reference", "schema.json")


def A(name, pack="Essentials"):
    import afmap
    for k, r in afmap.catalog().items():
        if r["name"] == name and r["pack"] == pack: return k
    sys.exit(f"fixture asset missing: {name!r} ({pack}) - run catalog.py build; Essentials pack required")


def S(name, pack="Arkencore"):
    import afmap
    for k, r in afmap.sounds().items():
        if r["name"] == name and r["pack"] == pack: return k
    sys.exit(f"fixture sound preset missing: {name!r} ({pack}) - run catalog.py build")


def build():
    import afmap
    os.makedirs(GEN, exist_ok=True)
    for f in glob.glob(os.path.join(GEN, "*.rw*")): os.remove(f)
    F = []

    m = afmap.MapBuilder("Fixture 01 objects")             # sizes, rotation, flips, colour sliders
    m.ground(A("Grass (weedy)"), 0, 0, 12, 8)
    m.place(A("Barrel"), 2, 2, size=0.6)
    m.place(A("Barrel"), 4, 2, size=0.6, rotation=45, flip=True)
    m.place(A("Barrel"), 6, 2, size=0.6, flipV=True, hue=0.3, saturation=0.7, brightness=0.4)
    m.place(A("Rock (grey)"), 8, 2, size=1.5, rotation=200)
    m.place(A("Chair"), 10, 2, size=0.8, rotation=-90)
    F.append(m)

    m = afmap.MapBuilder("Fixture 02 lights")              # default light, custom light, flicker on/off, no light
    m.ground(A("Dirt (coarse)"), 0, 0, 12, 8)
    m.place(A("Torch flame"), 2, 4, size=0.3)
    m.place(A("Torch flame"), 5, 4, size=0.3, light=dict(radius=6.0, rgb=(0.4, 0.6, 1.0), flicker=False))
    m.place(A("Brazier"), 8, 4, size=1.0, light=dict(radius=15.0, flicker=True))
    m.place(A("Campfire", "Arkencore"), 10.5, 4, size=1.2, light=False)
    F.append(m)

    m = afmap.MapBuilder("Fixture 03 walls doors")         # blocking line walls + click doors
    m.ground(A("Dirt (coarse)"), 0, 0, 12, 10)
    m.line(A("Stone (wall)"), 2, 2, 10, 2)
    m.line(A("Stone (wall)"), 10, 2, 10, 8)
    m.curve(A("Stone (wall)"), [(2, 2), (2, 8), (5.5, 8)], smooth=False)
    m.line(A("Stone (wall)"), 6.5, 8, 10, 8)
    m.place(A("Door (wood)"), 6, 8, size=1, toggleable=True, blocks=["light", "vision", "movement"])
    F.append(m)

    m = afmap.MapBuilder("Fixture 04 curves")              # smooth curve, polyline, straight run, bridge
    m.ground(A("Grass (weedy)"), 0, 0, 16, 10)
    m.curve(A("Leafy stream"), [(0, 5), (4, 4), (8, 6), (12, 4.5), (16, 5)], width=2)
    import math
    road = [(8, 0), (7.5, 3), (8.2, 7), (9, 10)]
    for c in list(afmap.crossings(road, afmap.MapBuilder._spline([(0, 5), (4, 4), (8, 6), (12, 4.5), (16, 5)])))[::-1]:
        half = 2.2
        road = afmap.straight_through(road, c, half)
        (cx, cy), ang, _ = c
        m.curve(A("Stone paved road"), road, width=1.5)
        m.line(A("Bridge"), cx - half * math.cos(ang), cy - half * math.sin(ang), cx + half * math.cos(ang), cy + half * math.sin(ang), width=1.8)
        break
    m.curve(A("Wooden fence line", "Arkencore"), [(1, 8), (3, 8.5), (5, 8), (5, 9.5)], smooth=False)
    F.append(m)

    m = afmap.MapBuilder("Fixture 05 ground layers")       # overlapping ground, explicit z order
    m.ground(A("Grass (weedy)"), 0, 0, 12, 8)
    m.ground(A("Dirt (coarse)"), 2, 2, 8, 6)
    m.ground(A("Rock (dark)"), 5, 3, 10, 7, z=0)           # pushed to the bottom of the terrain layer
    m.place(A("Rock 2 (grey)"), 6, 4, size=1.0, terrain=True)   # an object on the terrain layer
    F.append(m)

    m = afmap.MapBuilder("Fixture 06 levels blur")         # two levels, blur on level 1
    m.ground(A("Grass (weedy)"), 0, 0, 12, 8)
    m.place(A("Barrel"), 3, 4, size=0.6)
    m.ground(A("Rock (dark)"), 6, 0, 12, 8, level=1)
    m.place(A("Tree (coniferous)"), 9, 4, size=3, level=1)
    m.blur(0, 0, 6, 8, level=1, strength=0.8)
    F.append(m)

    m = afmap.MapBuilder("Fixture 07 time ambience")       # time of day, ambient colour, intensity, ignore time
    m.ground(A("Grass (weedy)"), 0, 0, 12, 8)
    m.place(A("Torch flame"), 4, 4, size=0.3)
    m.place(A("Barrel"), 8, 4, size=0.6, ignore_time=True)
    m.time_of_day(16.5); m.ambient((0.55, 0.35, 0.7)); m.light_intensity(0.6)
    m.start_view(6, 4)
    F.append(m)

    m = afmap.MapBuilder("Fixture 08 scatter")             # scatter with keepouts and colour jitter
    m.ground(A("Grass (weedy)"), 0, 0, 16, 12)
    m.place(A("Campfire", "Arkencore"), 8, 6, size=1.2)
    m.curve(A("Stone paved road"), [(0, 6), (5, 5.5), (8, 6)], width=1.4)
    m.scatter([A("Tree (coniferous)"), A("Bush 2 (green)"), A("Rock (grey)")], (0, 0, 16, 12), spacing=2.2, seed=7, size=1.6)
    F.append(m)

    m = afmap.MapBuilder("Fixture 09 sounds shadows")      # sound zones (2 levels, time window) + soft shadows
    m.ground(A("Grass (weedy)"), 0, 0, 14, 10)
    m.place(A("Campfire", "Arkencore"), 4, 5, size=1.2)
    m.sound(S("Campfire"), 4, 5, radius=3, falloff=7)
    m.sound(S("Creek"), 10, 3, radius=2, falloff=4, volume=0.6, level=[0, 1])
    m.sound(S("Forest sounds"), 7, 5, radius=8, falloff=12, volume=0.3, hours=(6, 20))
    m.place(A("Tree (coniferous)"), 10, 7, size=4, shadow=True)
    m.place(A("Bush 2 (green)"), 12, 8.5, size=1.5, shadow=True)
    F.append(m)

    m = afmap.MapBuilder("Fixture 10 animated")           # animated trees/bushes: frame count + staggered start
    m.ground(A("Grass (weedy)"), 0, 0, 14, 10)
    trees = [A(n) for n in ("Tree (decidious)", "Tree (sparse, green)", "Tree (flowers)")]
    m.scatter(trees, (0, 0, 14, 10), spacing=3.2, seed=3, size=3.5, shadow=True)
    m.place(A("Bush (thick)"), 2, 8, size=1.5, shadow=True)
    F.append(m)

    m = afmap.MapBuilder("Fixture 11 labels links")      # room-number labels: hidden + linked, visible, plain
    m.ground(A("Grass (weedy)"), 0, 0, 12, 8)
    m.label("1", 3, 3, link="obsidian://open?vault=Example&file=Rooms%2F1%20Gatehouse")
    m.label("2A", 8, 3, link="https://example.com/rooms/2a", level=0)
    m.label("3", 3, 6, hidden=False)                      # players can see this one; no link
    m.label("4", 8, 6, link="https://example.com/rooms/4", level=1)
    F.append(m)

    for m in F:
        p = m.save(GEN)
        print("wrote", os.path.relpath(p, SKILL))


def all_fixtures():
    return sorted(glob.glob(os.path.join(SAVED, "*.rwmap")) + glob.glob(os.path.join(GEN, "*.rwmap")))


def install():
    dst = os.path.join(paths.maps_dir(), "Fixtures")
    os.makedirs(dst, exist_ok=True)
    n = 0
    for f in all_fixtures():
        for ext in (".rwmap", ".rwmeta"):
            src = f[:-6] + ext
            if os.path.exists(src):
                shutil.copy2(src, os.path.join(dst, os.path.basename(src))); n += 1
    print(f"copied {n} files -> {dst}")


def classes_of(path):
    r = nrbfw.read(path)
    out = {}
    for o in r.objects.values():
        if isinstance(o, Obj):
            ci = o.cls
            out[ci.name] = {"members": list(ci.members), "types": list(ci.types) if ci.types else None}
    return r, out


def schema():
    snap = {}
    for f in all_fixtures():
        _, c = classes_of(f)
        for k, v in c.items(): snap.setdefault(k, v)
    os.makedirs(os.path.dirname(SCHEMA), exist_ok=True)
    json.dump(dict(sorted(snap.items())), open(SCHEMA, "w"), indent=1)
    print(f"{len(snap)} classes -> {os.path.relpath(SCHEMA, SKILL)}")


def check(files):
    if not files: files = sorted(glob.glob(os.path.join(paths.maps_dir(), "Fixtures", "*.rwmap")))
    if not files: sys.exit("no maps to check: run  fixtures.py install, re-save them in Arkenforge, then check")
    known = json.load(open(SCHEMA))
    bad = 0
    for f in files:
        name = os.path.basename(f)
        try:
            r, c = classes_of(f)
        except Exception as e:
            print(f"UNREADABLE  {name}: {type(e).__name__}: {e}"); bad += 1; continue
        same = nrbfw.write_bfs(r) == open(f, "rb").read()
        notes = []
        for k, v in c.items():
            if k not in known: notes.append(f"new class {k}")
            elif v["members"] != known[k]["members"]:
                a, b = set(known[k]["members"]), set(v["members"])
                notes.append(f"{k.split('.')[-1][:50]}: +{sorted(b - a)} -{sorted(a - b)}"
                             + (" (order changed)" if a == b else ""))
            elif v["types"] != known[k]["types"]: notes.append(f"{k[:50]}: member types changed")
        status = "OK" if same and not notes else "CHANGED" if notes else "ROUNDTRIP-DIFF"
        if status != "OK": bad += 1
        print(f"{status:<14} {name}")
        for n in notes[:25]: print("      ", n)
    print("all fixtures read, round-trip and match the schema" if not bad else f"{bad} file(s) need attention - see reference/FORMAT-CHANGES.md")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "build": build()
    elif cmd == "install": install()
    elif cmd == "schema": schema()
    elif cmd == "check": check(sys.argv[2:])
    else: print(__doc__)
