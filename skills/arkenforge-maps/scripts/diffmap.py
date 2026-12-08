#!/usr/bin/env python3
"""Compare two Arkenforge maps tile by tile (matched on _uID) - use it to learn from the
user's manual edits to a generated map.

  python3 -I diffmap.py "Generated/Goblin Camp" "Goblin Camp-edited"   # names relative to MyAssets/Maps
  python3 -I diffmap.py a.rwmap b.rwmap --all                        # also list pure re-orderings

Reports removed / added tiles, and per tile what changed: position and scale (converted to
squares), rotation, line point count (Arkenforge stores a drawn curve as ~25 samples per
control span), width, light radius, layer order.
"""
import math, os, sys
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nrbfw
from nrbf import Obj, Ref, Str

import paths
MAPS = paths.maps_dir() + os.sep
U = 2.56   # units per square

def tiles(p):
    if not p.endswith(".rwmap"): p = os.path.join(MAPS, p + ".rwmap")
    r = nrbfw.read(p); R = lambda v: r.objects.get(v.idref) if isinstance(v, Ref) else v
    def val(v):
        v = R(v)
        if isinstance(v, Str): return v.val
        if isinstance(v, Obj):
            if "value__" in v.fields: return v.fields["value__"]
            if set(v.fields) >= {"x", "y"}: return (round(v.fields["x"], 3), round(v.fields["y"], 3))
        return v
    out = {}
    for o in list(r.objects.values()):
        if isinstance(o, Obj) and "_tileInfo" in o.fields:
            ti = R(o.fields["_tileInfo"])
            d = {k: val(x) for k, x in ti.fields.items() if not k.startswith("ArkenTile") and not isinstance(val(x), Obj)}
            if "_points" in ti.fields:
                P = R(ti.fields["_points"]); it = R(P.fields["_items"])
                d["_points"] = [val(q) for q in it.items[:P.fields["_size"]]]
            lt = R(ti.fields.get("_lighting"))
            if lt is not None:
                d["_light"] = R(R(lt.fields["_lightRadius"]).fields["_items"]).items[0] if lt.fields["_hasLight"] else None
            out[d["_uID"]] = d
    return out

def sq(pos): return f"({pos[0] / U:.1f}, {-pos[1] / U:.1f})sq"

def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    A, B = tiles(args[0]), tiles(args[1])
    print(f"{len(A)} tiles -> {len(B)} tiles")
    gone = [u for u in A if u not in B]; new = [u for u in B if u not in A]
    if gone: print("REMOVED:", dict(Counter(A[u]["_name"] for u in gone)))
    for u in new: print("ADDED:", B[u]["_name"], "at", sq(B[u]["_position"]), "scale", B[u].get("_scale"))
    for u in A:
        if u not in B: continue
        a, b = A[u], B[u]; ch = []
        if a["_position"] != b["_position"]: ch.append(f"moved {sq(a['_position'])} -> {sq(b['_position'])}")
        if a.get("_scale") != b.get("_scale"): ch.append(f"scale {a.get('_scale')} -> {b.get('_scale')}")
        if abs((a.get("_rotation") or 0) - (b.get("_rotation") or 0)) > 0.01: ch.append(f"rotation {a.get('_rotation'):.1f} -> {b.get('_rotation'):.1f}")
        if "_points" in a and a["_points"] != b["_points"]: ch.append(f"points {len(a['_points'])} -> {len(b['_points'])} (reshaped)")
        if a.get("_width") != b.get("_width"): ch.append(f"width {a.get('_width', 0) / U:.2f} -> {b.get('_width', 0) / U:.2f}sq")
        if a.get("_light") != b.get("_light"): ch.append(f"light {a.get('_light')} -> {b.get('_light')}")
        for k in ("_hue", "_saturation", "_brightness", "_flipH", "_hidden", "_mapLevel", "_onTerrainLayer"):
            if a.get(k) != b.get(k): ch.append(f"{k} {a.get(k)} -> {b.get(k)}")
        if "--all" in sys.argv and a.get("_sortingOrder") != b.get("_sortingOrder"): ch.append("layer order")
        if ch: print(f"  #{u} {a['_name']}: " + "; ".join(ch))

if __name__ == "__main__":
    main()
