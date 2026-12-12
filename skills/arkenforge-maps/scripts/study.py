#!/usr/bin/env python3
"""Study a finished Arkenforge map - normally one that ships with your packs - and report
how it is built, so a new map can match a professional one's density, variety and detail.

  python3 -I study.py list                      # maps that ship with your packs
  python3 -I study.py "Forest campsite"         # report (name, part of a name, or a path)
  python3 -I study.py "Forest campsite" --preview out.png [--level 0]
  python3 -I study.py "Forest campsite" --json  # the numbers, for comparing maps
  python3 -I study.py norms > ../reference/pack-map-norms.md   # table across every pack map

Read-only: pack maps are only read, never copied or changed. They belong to their pack's
publisher, so keep their contents (and previews of them) out of anything you publish.
"""
import argparse, collections, glob, json, math, os, statistics as st, sys, types
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nrbfw, paths
from nrbf import Obj, Ref, Str

U = 2.56   # units per square


def pack_maps():
    return sorted(glob.glob(os.path.join(paths.data_dir(), "Packs", "*", "Maps", "**", "*.rwmap"), recursive=True))


def resolve(arg):
    if os.path.exists(arg): return arg
    cands = pack_maps() + glob.glob(os.path.join(paths.maps_dir(), "**", "*.rwmap"), recursive=True)
    exact = [f for f in cands if os.path.basename(f)[:-6].lower() == arg.lower()]
    part = [f for f in cands if arg.lower() in os.path.basename(f).lower()]
    hits = exact or part
    if not hits: sys.exit(f"no map matches {arg!r}: try  study.py list")
    if len(hits) > 1 and not exact: print("several match, using the first:", *[os.path.basename(h) for h in hits], sep="\n  ")
    return hits[0]


def tiles(path):
    """Every tile as a flat dict (positions in squares, y down)."""
    r = nrbfw.read(path)
    R = lambda v: r.objects.get(v.idref) if isinstance(v, Ref) else v
    def val(v):
        v = R(v)
        if isinstance(v, Str): return v.val
        if isinstance(v, Obj):
            if "value__" in v.fields: return v.fields["value__"]
            if set(v.fields) >= {"x", "y"}: return (v.fields["x"], v.fields["y"])
        return v
    out = []
    for o in list(r.objects.values()):
        if not (isinstance(o, Obj) and "_tileInfo" in o.fields): continue
        ti = R(o.fields["_tileInfo"])
        d = {k: val(x) for k, x in ti.fields.items() if "+" not in k and not isinstance(val(x), Obj)}
        d["cls"] = ti.cls.name.split(".")[-1]
        d["spriteWidth"] = o.fields.get("spriteWidth")
        x, y = d.get("_position") or (0, 0); d["x"], d["y"] = x / U, -y / U
        if "_points" in ti.fields and R(ti.fields["_points"]) is not None:
            P = R(ti.fields["_points"]); it = R(P.fields["_items"])
            d["points"] = [(d["x"] + q[0] / U, d["y"] - q[1] / U) for q in (val(q) for q in it.items[:P.fields["_size"]])]
        lt = R(ti.fields.get("_lighting"))
        if lt is not None and lt.fields.get("_hasLight"):
            d["light"] = R(R(lt.fields["_lightRadius"]).fields["_items"]).items[0] / U
        bl = R(ti.fields.get("_blocking"))
        if bl is not None and bl.fields.get("_blockingEnabled"):
            d["blocks"] = [k for k in ("light", "vision", "sound", "movement") if bl.fields.get("_" + k)]
        eff = R(ti.fields.get("_effectsNew"))
        if eff is not None and eff.fields.get("_size"):
            d["effects"] = [R(e).cls.name.split(".")[-1] for e in R(eff.fields["_items"]).items[:eff.fields["_size"]] if e is not None]
        out.append(d)
    return out


def classify(t, cat, byname):
    """What kind of thing a tile is: sound, ground, line, light, barrier, object."""
    if "Ambience" in t["cls"]: return "sound"
    if "Blur" in t["cls"]: return "blur"
    if "Video" in t["cls"]: return "video"
    if "Text" in t["cls"]: return "label"
    n = t.get("_tileName")
    if t.get("_tilePack") == "MastersToolkit":
        return {"Barrier": "barrier", "Light Source": "light-only", "Colour": "colour"}.get(n, "builtin")
    if "Tileable" in t["cls"]: return "ground"
    if "Repeatable" in t["cls"]: return "line"
    return "object"


def asset_of(t, cat, byname):
    p = t.get("_tilePath")
    if p in cat: return p
    c = byname.get((t.get("_tileName"), t.get("_tilePack")))
    return c[0] if c else None


def size_sq(t):
    sc = t.get("_scale") or (1, 1)
    return (t.get("spriteWidth") or 0) * max(abs(sc[0]), abs(sc[1])) / 100 / U


def nn(points):
    """median nearest-neighbour distance"""
    if len(points) < 2: return None
    d = [min(math.dist(p, q) for j, q in enumerate(points) if j != i) for i, p in enumerate(points)]
    return st.median(d)


def report(path, as_json=False, quiet=False):
    import afmap
    cat = afmap.catalog()
    byname = collections.defaultdict(list)
    for k, r in cat.items(): byname[(r["name"], r["pack"])].append(k)
    T = tiles(path)
    for t in T: t["kind"] = classify(t, cat, byname); t["asset"] = asset_of(t, cat, byname)
    obj = [t for t in T if t["kind"] == "object"]
    xs = [t["x"] for t in T if t["kind"] not in ("sound",)]; ys = [t["y"] for t in T if t["kind"] not in ("sound",)]
    W, H = max(xs) - min(xs), max(ys) - min(ys)
    area = max(1.0, W * H)
    lv = collections.Counter(t.get("_mapLevel") for t in T)
    folder = lambda t: (cat.get(t["asset"]) or {}).get("folder", "?")
    S = {"map": os.path.basename(path)[:-6], "squares": [round(W), round(H)], "tiles": len(T),
         "levels": dict(sorted(lv.items())), "kinds": dict(collections.Counter(t["kind"] for t in T).most_common())}
    shadows = [t for t in obj if t.get("_onTerrainLayer") and t.get("_brightness") is not None and t["_brightness"] < .05
               and (t.get("_opacity") if t.get("_opacity") is not None else 1) < .8]
    S["shadow_copies"] = {"count": len(shadows), "on": dict(collections.Counter(t.get("_tileName") for t in shadows).most_common(6))}
    obj = [t for t in obj if t not in shadows]     # every other stat is about the real objects
    lv0 = [t for t in obj if t.get("_mapLevel", 0) == 0 and not t.get("_onTerrainLayer")]
    S["objects_per_square_level0"] = round(len(lv0) / area, 2)
    S["terrain_layer_objects"] = sum(1 for t in obj if t.get("_onTerrainLayer"))
    def pct(f, L): return round(100 * sum(1 for t in L if f(t)) / max(1, len(L)))
    S["variety_pct"] = {"recoloured": pct(lambda t: any(abs((t.get(k) if t.get(k) is not None else .5) - .5) > .01 for k in ("_hue", "_saturation", "_brightness")), obj),
                        "rotated": pct(lambda t: (t.get("_rotation") or 0) % 360 > 0.5, obj),
                        "flipped": pct(lambda t: t.get("_flipH") or t.get("_flipV"), obj)}
    sl = [abs((t.get(k) if t.get(k) is not None else .5) - .5) for t in obj for k in ("_hue", "_saturation", "_brightness")]
    sl = [v for v in sl if v > .01]
    if sl: S["colour_shift_typical"] = round(st.median(sl), 3)
    # most used assets, with how big they were drawn
    by = collections.defaultdict(list)
    for t in obj: by[(t.get("_tileName"), folder(t))].append(size_sq(t))
    S["top_objects"] = [{"name": n, "folder": f, "count": len(v), "size_sq": [round(min(v), 1), round(st.median(v), 1), round(max(v), 1)]}
                        for (n, f), v in sorted(by.items(), key=lambda kv: -len(kv[1]))[:20]]
    fold = collections.Counter(folder(t).split("/")[-1] for t in obj)
    S["object_folders"] = dict(fold.most_common(15))
    lines = [t for t in T if t["kind"] in ("line", "barrier") and t.get("points")]
    def length(p): return sum(math.dist(a, b) for a, b in zip(p, p[1:]))
    lb = collections.defaultdict(list)
    for t in lines: lb[(t["kind"], t.get("_tileName"))].append(t)
    S["lines"] = [{"name": n, "kind": k, "count": len(v), "width_sq": round(st.median((t.get("_width") or 0) / U for t in v), 2),
                   "points_median": int(st.median(len(t["points"]) for t in v)),
                   "points_per_square": round(sum(len(t["points"]) for t in v) / max(.1, sum(length(t["points"]) for t in v)), 1),
                   "blocks": v[0].get("blocks")} for (k, n), v in sorted(lb.items(), key=lambda kv: -len(kv[1]))[:15]]
    gr = [t for t in T if t["kind"] == "ground"]
    S["ground"] = dict(collections.Counter(t.get("_tileName") for t in gr).most_common(12))
    lit = [t for t in T if t.get("light")]
    S["lights"] = {"count": len(lit), "radius_sq_median": round(st.median(t["light"] for t in lit), 1) if lit else None,
                   "spacing_sq_median": round(nn([(t["x"], t["y"]) for t in lit if t.get("_mapLevel", 0) == 0]) or 0, 1),
                   "light_only_tiles": sum(1 for t in T if t["kind"] == "light-only")}
    snd = collections.defaultdict(list)
    for t in T:
        if t["kind"] == "sound":
            snd[(t.get("_tileName"), round(t.get("_radius", 0) / U, 1), round(t.get("_falloffRadius", 0) / U, 1),
                 round(t.get("_volume", 1), 2))].append(t.get("_mapLevel"))
    S["sounds"] = [{"name": k[0], "radius_sq": k[1], "falloff_sq": k[2], "volume": k[3], "zones": len(v),
                    "levels": sorted(set(v))} for k, v in sorted(snd.items(), key=lambda kv: -len(kv[1]))]
    S["effects"] = dict(collections.Counter(e for t in T for e in t.get("effects", [])))
    S["blocking_objects"] = sum(1 for t in obj if t.get("blocks"))
    S["hidden_from_players"] = sum(1 for t in T if t.get("_hidden") and t["kind"] != "sound")
    if quiet: return S
    if as_json: print(json.dumps(S, indent=1)); return T
    print(f"== {S['map']}: {S['squares'][0]} x {S['squares'][1]} squares, {len(T)} tiles, levels {S['levels']}")
    print(f"   kinds: {S['kinds']}")
    print(f"   density: {S['objects_per_square_level0']} objects/square on level 0 (object layer); "
          f"{S['terrain_layer_objects']} objects on the terrain layer")
    print(f"   soft shadows (black translucent copies on the terrain layer): {S['shadow_copies']}")
    print(f"   variety: {S['variety_pct']}  typical colour shift {S.get('colour_shift_typical')} (0.5 = none)")
    print("   top objects (count, size in squares min/median/max):")
    for o in S["top_objects"]: print(f"     {o['count']:4}  {o['name'][:34]:<34} {o['size_sq']}  {o['folder']}")
    print(f"   object folders: {S['object_folders']}")
    print("   lines (count, width sq, points median, points per square):")
    for l in S["lines"]: print(f"     {l['count']:4}  {(l['name'] or '')[:34]:<34} w{l['width_sq']}  {l['points_median']} pts  {l['points_per_square']}/sq  {l['kind']}{' blocks ' + ','.join(l['blocks']) if l['blocks'] else ''}")
    print(f"   ground: {S['ground']}")
    print(f"   lights: {S['lights']}")
    print("   sounds (radius/falloff in squares, volume, zones, levels):")
    for s_ in S["sounds"]: print(f"     {s_['name']:<28} r{s_['radius_sq']} f{s_['falloff_sq']} v{s_['volume']}  x{s_['zones']}  levels {s_['levels']}")
    print(f"   effects: {S['effects']}  blocking objects: {S['blocking_objects']}  hidden tiles: {S['hidden_from_players']}")
    return T


def preview(T, out, level=0, sounds=False):
    """Render the map from asset thumbnails with MapBuilder's preview."""
    import afmap
    items = []
    for t in T:
        if t.get("_mapLevel", 0) != level: continue
        k, z = t["kind"], (level, bool(t.get("_onTerrainLayer")), t.get("_sortingOrder") or 0)
        p = None
        if k == "ground" and t["asset"]:
            sc = t.get("_scale") or (8, 8)
            w, h = abs(sc[0]) / afmap.GROUND_SCALE_PER_SQUARE, abs(sc[1]) / afmap.GROUND_SCALE_PER_SQUARE
            p = dict(rect=(t["x"] - w / 2, t["y"] - h / 2, t["x"] + w / 2, t["y"] + h / 2), path=t["asset"])
        elif k == "line" and t["asset"] and t.get("points"):
            p = dict(poly=t["points"], width=(t.get("_width") or U) / U, path=t["asset"], terrain=z[1])
        elif k == "object" and t["asset"]:
            p = dict(path=t["asset"], x=t["x"], y=t["y"], size_px=size_sq(t) * 100 * U, rot=(t.get("_rotation") or 0),
                     flip=bool(t.get("_flipH")), bright=.5 if t.get("_brightness") is None else t["_brightness"],
                     sat=.5 if t.get("_saturation") is None else t["_saturation"],
                     opacity=1.0 if t.get("_opacity") is None else t["_opacity"])
        elif k == "sound" and sounds:
            p = dict(sound=t.get("_tileName"), x=t["x"], y=t["y"], r=t["_radius"] / U, f=t["_falloffRadius"] / U, size_px=0)
        if p:
            o = types.SimpleNamespace(_preview=p, _z=z); items.append(o)
    terrain = sorted([o for o in items if o._z[1]], key=lambda o: o._z[2])
    objs = sorted([o for o in items if not o._z[1]], key=lambda o: o._z[2])
    fake = types.SimpleNamespace(tiles=terrain + objs)
    return afmap.MapBuilder.preview(fake, out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("map", help="'list', a map name (or part of one), or a path")
    ap.add_argument("--preview")
    ap.add_argument("--level", type=int, default=0)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--sounds", action="store_true", help="draw sound zones on the preview")
    a = ap.parse_args()
    if a.map == "norms":
        print("# What Arkenforge's own maps measure\n")
        print("Generated by `scripts/study.py norms` from the maps that ship with the installed packs")
        print("(measurements only; the maps themselves belong to their publishers). Objects per square")
        print("counts the object layer of level 0; shadow copies are counted separately. Regional maps")
        print("(e.g. Riverside Town) are drawn at a smaller scale and \"Play Maps\" are flattened images,")
        print("so take battlemap norms from the Essentials maps.\n")
        print("| Map | Squares | Levels | Objects/sq | Shadows | Recoloured % (typical shift) | Rotated % | Lights (radius, spacing) | Sound zones | Barriers |")
        print("|---|---|---|---|---|---|---|---|---|---|")
        for f in pack_maps():
            S = report(f, quiet=True)
            L = S["lights"]
            print(f"| {S['map']} | {S['squares'][0]}×{S['squares'][1]} | {len(S['levels'])} | {S['objects_per_square_level0']} | "
                  f"{S['shadow_copies']['count']} | {S['variety_pct']['recoloured']} ({S.get('colour_shift_typical')}) | "
                  f"{S['variety_pct']['rotated']} | {L['count']} ({L['radius_sq_median']}, {L['spacing_sq_median']}) | "
                  f"{sum(x['zones'] for x in S['sounds'])} | {S['kinds'].get('barrier', 0)} |")
        print("\n## Most-used objects and their drawn size (squares: min / median / max)\n")
        for f in pack_maps():
            S = report(f, quiet=True)
            top = ", ".join(f"{o['name']} ×{o['count']} ({o['size_sq'][1]})" for o in S["top_objects"][:6])
            print(f"- **{S['map']}**: {top}")
        print("\n## Sound zones (radius / falloff in squares, volume, zones)\n")
        for f in pack_maps():
            S = report(f, quiet=True)
            if S["sounds"]:
                print(f"- **{S['map']}**: " + "; ".join(f"{x['name']} r{x['radius_sq']}/f{x['falloff_sq']} v{x['volume']} ×{x['zones']}" for x in S["sounds"][:8]))
        return
    if a.map == "list":
        base = os.path.join(paths.data_dir(), "Packs")
        for f in pack_maps(): print(" ", os.path.relpath(f, base)[:-6])
        return
    T = report(resolve(a.map), a.json)
    if a.preview: print("preview:", preview(T, a.preview, a.level, a.sounds))


if __name__ == "__main__":
    main()
