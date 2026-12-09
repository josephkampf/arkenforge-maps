#!/usr/bin/env python3
"""Index the Arkenforge asset library into a searchable catalog.

Walks every pack under ArkenforgeData/Packs (and MyAssets), reads each asset's
.rwmeta with nrbf.py, and writes one JSON line per asset to
~/.arkenforge-maps/catalog.jsonl (see paths.py). Nothing in the Arkenforge folder is modified.

Per asset it records: the library path a map's _tilePath needs, pack, folder,
name, tile type/category, true pixel size (thumbnail size / _thumbnailScale,
so the big .rwfile is never read), size in map units (100 px = 1 unit), and
the default preset's light and blocking settings plus variation names.

Usage:
  python3 -I catalog.py build            # (re)index everything, parallel
  python3 -I catalog.py stats            # counts by pack / type / top folder
"""
import json, os, struct, sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nrbf

import paths
DATA = paths.data_dir()
ROOTS = ["Packs", "MyAssets"]
OUT = paths.catalog_file()
OUT_DIR = os.path.dirname(OUT)
PX_PER_UNIT = 100.0
UNITS_PER_SQUARE = 2.56   # verified: imported 100-square UVTT spans 256 units


def png_dims(b):
    if not b or b[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", bytes(b[16:24]))


def read_asset(rel):
    path = os.path.join(DATA, rel)
    try:
        r = nrbf.load(path)
    except Exception as e:
        return {"path": rel, "error": f"parse: {e}"[:200]}
    R = lambda v: nrbf.resolve(r, v)

    def val(v):
        v = R(v)
        if isinstance(v, nrbf.Str): return v.val
        if isinstance(v, nrbf.Obj) and "value__" in v.fields: return v.fields["value__"]
        return v

    def f(obj, k):
        obj = R(obj)
        return obj.fields.get(k) if isinstance(obj, nrbf.Obj) else None

    root = R(r.top[1]) if len(r.top) > 1 else None
    if not isinstance(root, nrbf.Obj):
        return {"path": rel, "error": "no root"}
    cls = root.cls.name
    if cls == "ArkenAmbiencePresetMeta":      # a sound zone preset (.rwamb): MapBuilder.sound()
        parts = rel.split("/")
        ai = parts.index("AmbiencePresets") if "AmbiencePresets" in parts else 1
        return {"path": rel, "kind": "sound", "content": rel[:-len(".rwmeta")] + ".rwamb",
                "pack": parts[1] if parts[0] == "Packs" else "MyAssets",
                "name": os.path.splitext(parts[-1])[0], "folder": "/".join(parts[ai + 1:-1])}
    if cls != "ArkenTileMeta":
        return {"path": rel, "class": cls, "skip": True}

    parts = rel.split("/")
    rec = {"path": rel, "pack": parts[1] if parts[0] == "Packs" else "MyAssets",
           "name": os.path.splitext(parts[-1])[0]}
    # folder below .../Media/ (e.g. Cartographer/Fantasy/Objects/Tents)
    try:
        mi = parts.index("Media")
        rec["folder"] = "/".join(parts[mi + 1:-1])
    except ValueError:
        rec["folder"] = "/".join(parts[2:-1])
    rec["type"] = val(root.fields.get("_tileType"))
    rec["kind"] = {0: "object", 8: "object", 1: "line", 2: "texture", 4: "animated"}.get(rec["type"], "other")
    # the library folder decides how Arkenforge draws it: anything under Lines/ is a line
    # brush and anything under Textures/ is tileable ground, whatever its _tileType says
    # (Wall Test: "Dungeon wall (thin)" is type 8 yet drawn as a line)
    if "/Lines/" in rel: rec["kind"] = "line"
    elif "/Textures/" in rel and rec["kind"] != "animated": rec["kind"] = "texture"
    rec["hidden"] = "/Hidden items" in rel or "/Quick Import/" in rel
    rec["category"] = val(root.fields.get("_tileCategory"))

    thumb = R(root.fields.get("_thumbnail"))
    raw = R(f(thumb, "_packImageRAW")) if thumb is not None else None
    td = png_dims(raw.items) if isinstance(raw, nrbf.Arr) and isinstance(raw.items, (bytes, bytearray)) else None
    scale = val(root.fields.get("_thumbnailScale")) or 0
    if td:
        rec["thumb_px"] = list(td)
        if scale:
            w, h = round(td[0] / scale), round(td[1] / scale)
            rec["px"] = [w, h]
            rec["units"] = [round(w / PX_PER_UNIT, 2), round(h / PX_PER_UNIT, 2)]
            rec["squares"] = [round(w / PX_PER_UNIT / UNITS_PER_SQUARE, 2), round(h / PX_PER_UNIT / UNITS_PER_SQUARE, 2)]

    vars_ = R(root.fields.get("_variations"))
    items = R(f(vars_, "_items")) if vars_ is not None else None
    size = val(f(vars_, "_size")) or 0
    presets = [R(x) for x in (items.items[:size] if isinstance(items, nrbf.Arr) else []) if x is not None]
    rec["variations"] = [val(p.fields.get("_name")) for p in presets if isinstance(p, nrbf.Obj)]
    if presets and isinstance(presets[0], nrbf.Obj):
        p0 = presets[0]
        lt = R(p0.fields.get("_lighting"))
        if isinstance(lt, nrbf.Obj) and lt.fields.get("_hasLight"):
            radii = R(lt.fields.get("_lightRadius"))
            ritems = R(f(radii, "_items"))
            rec["light"] = {
                "radius": round(ritems.items[0], 2) if isinstance(ritems, nrbf.Arr) and ritems.items else None,
                "rgb": [round(lt.fields.get(k, 0), 3) for k in ("_lightR", "_lightG", "_lightB")],
                "flicker": bool(lt.fields.get("_flicker"))}
        bl = R(p0.fields.get("_blocking"))
        if isinstance(bl, nrbf.Obj) and bl.fields.get("_blockingEnabled"):
            rec["blocks"] = [k.lstrip("_") for k in ("_light", "_vision", "_sound", "_movement") if bl.fields.get(k)]
        an = R(p0.fields.get("_animation"))
        if isinstance(an, nrbf.Obj) and (an.fields.get("_noOfFrames") or 0) > 1:
            # animated sprite sheet: a placed tile needs these or Arkenforge shows the whole
            # sheet. _currentFrame is per tile (MapBuilder staggers it), so it isn't kept.
            rec["anim"] = {k.lstrip("_"): v for k, v in an.fields.items()
                           if k != "_currentFrame" and isinstance(v, (int, float, bool))}
        rec["sorting"] = p0.fields.get("_sortingOrder")
        rec["placement"] = val(p0.fields.get("_defaultPlacementType"))
    return rec


def all_metas():
    for root in ROOTS:
        base = os.path.join(DATA, root)
        for dp, dns, fns in os.walk(base):
            dns[:] = [d for d in dns if d not in ("Maps", "Autosave", "Temp")]
            for fn in fns:
                if fn.endswith(".rwmeta") and any(os.path.exists(os.path.join(dp, fn[:-7] + e))
                                                  for e in (".rwfile", ".rwamb")):
                    yield os.path.relpath(os.path.join(dp, fn), DATA)


def build():
    os.makedirs(OUT_DIR, exist_ok=True)
    rels = sorted(all_metas())
    print(f"{len(rels)} assets with .rwmeta + .rwfile")
    ok = err = skip = 0
    with ProcessPoolExecutor() as ex, open(OUT + ".tmp", "w") as fh:
        for rec in ex.map(read_asset, rels, chunksize=64):
            if rec.get("error"): err += 1
            elif rec.get("skip"): skip += 1
            else: ok += 1
            fh.write(json.dumps(rec) + "\n")
    os.replace(OUT + ".tmp", OUT)
    print(f"indexed {ok}, skipped {skip} (not tiles), errors {err} -> {OUT}")


def stats():
    recs = [json.loads(l) for l in open(OUT)]
    good = [r for r in recs if not r.get("error") and not r.get("skip")]
    print("by pack:"); [print(f"  {n:6} {k}") for k, n in Counter(r["pack"] for r in good).most_common()]
    print("by type:"); [print(f"  {n:6} {k}") for k, n in Counter(r.get("type") for r in good).most_common()]
    print("skipped classes:", Counter(r.get("class") for r in recs if r.get("skip")).most_common())
    print("errors:", [r["error"] for r in recs if r.get("error")][:5])


if __name__ == "__main__":
    {"build": build, "stats": stats}[sys.argv[1] if len(sys.argv) > 1 else "build"]()
