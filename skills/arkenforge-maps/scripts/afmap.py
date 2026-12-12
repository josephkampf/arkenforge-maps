#!/usr/bin/env python3
"""Build native Arkenforge maps (.rwmap + .rwmeta) from library assets.

Uses a map Arkenforge itself saved (one campfire on it) as the template: the
campfire tile is the prototype that every placed object is cloned from, then
re-pointed at a catalog asset. The whole file is re-serialised by nrbfw.py
(which round-trips Arkenforge's own maps byte-identical), every tile gets a
unique _uID, and _nextUID is advanced, as Arkenforge does.

    m = MapBuilder("My Map")
    m.place("Packs/The Wild/.../Hut base.rwmeta", x=0, y=0)       # x,y in GRID SQUARES
    m.save()   # -> MyAssets/Maps/Generated/My Map.rwmap (+ .rwmeta)

Coordinates: x right, y DOWN in squares (converted to Arkenforge's y-up units).
Scale: `size` = desired longest side in squares; or pass raw `scale`.
"""
import copy, json, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nrbf, nrbfw
from nrbf import Obj, Arr, Str, Ref

import paths
TEMPLATE = os.path.join(paths.TEMPLATES, "campfire")      # .rwmap/.rwmeta saved by Arkenforge
UNITS_PER_SQUARE = 2.56
PX_PER_UNIT = 100.0

_CAT = _SND = None
def _load():
    global _CAT, _SND
    if _CAT is None:
        recs = [r for r in map(json.loads, open(paths.catalog_file())) if not r.get("skip") and not r.get("error")]
        _CAT = {r["path"]: r for r in recs if r.get("kind") != "sound"}
        _SND = {r["path"]: r for r in recs if r.get("kind") == "sound"}

def catalog():
    """Placeable assets (objects, lines, textures): path -> record."""
    _load(); return _CAT

def sounds():
    """Sound zone presets for MapBuilder.sound(): path -> record."""
    _load(); return _SND


TEMPLATES = {                      # kind -> map Arkenforge saved with exactly one such tile
    "object": os.path.join(paths.TEMPLATES, "campfire.rwmap"),   # ArkenTilePresetBase
    "line":   os.path.join(paths.TEMPLATES, "line.rwmap"),       # ArkenTilePresetRepeatable
    "ground": os.path.join(paths.TEMPLATES, "ground.rwmap"),     # ArkenTilePresetTileable
    "blur":   os.path.join(paths.TEMPLATES, "blur.rwmap"),       # Level Test: campfire L0, tree L1, blur L1
    "text":   os.path.join(paths.TEMPLATES, "text-link.rwmap"),  # one hidden label "1" with a Double Click link
}


def obsidian_link(note, vault_root=None):
    """obsidian:// URL that opens `note` (a .md path on disk) in its vault. The vault is the
    nearest folder above the note holding .obsidian/, unless vault_root is given."""
    import urllib.parse
    note = os.path.abspath(os.path.expanduser(note))
    root = vault_root and os.path.abspath(os.path.expanduser(vault_root))
    if root is None:
        d = os.path.dirname(note)
        while d != os.path.dirname(d) and not os.path.isdir(os.path.join(d, ".obsidian")): d = os.path.dirname(d)
        if not os.path.isdir(os.path.join(d, ".obsidian")): raise ValueError(f"no Obsidian vault above {note}")
        root = d
    rel = os.path.relpath(note, root)
    if rel.endswith(".md"): rel = rel[:-3]
    return "obsidian://open?vault=%s&file=%s" % (urllib.parse.quote(os.path.basename(root)),
                                                urllib.parse.quote(rel, safe=""))


def pack_template(cls_part):
    """A tile kind we have no saved template for (e.g. sound zones) is cloned from a map
    that ships with the user's own packs. Nothing is copied into this repo: the map is
    read from the local install each time. The chosen file is cached in the catalog home."""
    cache = os.path.join(paths.home_dir(), "pack-templates.json")
    known = json.load(open(cache)) if os.path.exists(cache) else {}
    if known.get(cls_part) and os.path.exists(known[cls_part]): return known[cls_part]
    import glob
    maps = sorted(glob.glob(os.path.join(paths.data_dir(), "Packs", "*", "Maps", "**", "*.rwmap"), recursive=True),
                  key=os.path.getsize)
    for f in maps:
        try: r = nrbfw.read(f)
        except Exception: continue
        if any(isinstance(o, Obj) and cls_part in o.cls.name for o in r.objects.values()):
            known[cls_part] = f
            os.makedirs(os.path.dirname(cache), exist_ok=True)
            json.dump(known, open(cache, "w"), indent=1)
            return f
    raise FileNotFoundError(f"no map in your packs contains a {cls_part} tile to copy from "
                            "(the Essentials pack's maps have them)")


GROUND_SCALE_PER_SQUARE = 8.0      # tileable quad is 32 px: scale 40 = 5 squares (verified)
BASE = "ArkenTilePresetBase+"
PACK_TEMPLATE_CLASS = {"sound": "ArkenTilePresetAmbiencePreset"}   # kind -> tile class, see pack_template()


class _Proto:
    def __init__(self, r, tile, own):
        self.r, self.tile, self.own = r, tile, own
        self.top_ids = {id(v) for v in r.top if isinstance(v, (Obj, Arr, Str))}


def _reach(r, start, skip=()):
    seen, stack = {}, [start]
    while stack:
        v = stack.pop()
        if isinstance(v, Ref): v = r.objects.get(v.idref)
        if not isinstance(v, (Obj, Arr, Str)) or id(v) in seen or id(v) in skip: continue
        seen[id(v)] = v
        if isinstance(v, Obj): stack.extend(v.fields.values())
        elif isinstance(v, Arr) and not (isinstance(v.kind, tuple) and v.kind[0] == "prim"): stack.extend(v.items)
    return seen


def crossings(waypoints, other):
    """Where the smooth curve through `waypoints` crosses the polyline/curve `other`
    (e.g. a stream's sampled points). Yields ((x, y), angle_radians_of_the_path, span_index)
    - span_index i means the crossing lies between waypoints[i] and waypoints[i+1]."""
    import math
    a = MapBuilder._spline(waypoints)
    b = MapBuilder._spline(other) if len(other) < 40 else other
    def inter(p, q, r, s_):
        d = (q[0] - p[0]) * (s_[1] - r[1]) - (q[1] - p[1]) * (s_[0] - r[0])
        if abs(d) < 1e-12: return None
        t = ((r[0] - p[0]) * (s_[1] - r[1]) - (r[1] - p[1]) * (s_[0] - r[0])) / d
        u = ((r[0] - p[0]) * (q[1] - p[1]) - (r[1] - p[1]) * (q[0] - p[0])) / d
        return t if 0 <= t <= 1 and 0 <= u <= 1 else None
    n = len(waypoints) - 1
    for k, (p, q) in enumerate(zip(a, a[1:])):
        for r, s_ in zip(b, b[1:]):
            t = inter(p, q, r, s_)
            if t is not None:
                span = min(k // 25, n - 1) if n > 1 else 0
                yield (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])), math.atan2(q[1] - p[1], q[0] - p[0]), span
                break


def straight_through(waypoints, crossing, half, lead=1.0):
    """Waypoints edited so the path runs dead straight for `half` squares either side of a
    crossing (as yielded by crossings()), so a bridge laid there covers the path exactly;
    the path eases back into its original line over `lead` squares. Original waypoints
    inside that stretch are dropped."""
    import math
    (cx, cy), ang, span = crossing
    dx, dy = math.cos(ang), math.sin(ang)
    far = lambda w: math.hypot(w[0] - cx, w[1] - cy) > half + lead + 0.5
    before = [w for w in waypoints[:span + 1] if far(w)]
    after = [w for w in waypoints[span + 1:] if far(w)]
    # four collinear points: Catmull-Rom is exactly straight between the middle two
    mid = [(cx + t * dx, cy + t * dy) for t in (-half - lead, -half, half, half + lead)]
    return before + mid + after


class MapBuilder:
    def __init__(self, name):
        self.name = name
        self.r = nrbfw.read(TEMPLATE + ".rwmap")
        self.meta = nrbfw.read(TEMPLATE + ".rwmeta")
        R = self.R
        self.root = R(self.r.top[1])
        self.tlist = R(self.tlist_of(self.r))
        self.tarr = R(self.tlist.fields["_items"])
        base_tile = R(self.tarr.items[0])
        # pull the base template's own tile (and what only it owns) out of the document
        self.tarr.items = []
        rest = _reach(self.r, self.root)
        own = {k: v for k, v in _reach(self.r, base_tile).items() if k not in rest}
        self.protos = {"object": _Proto(self.r, base_tile, own)}
        self.r.top = [v for v in self.r.top if not (isinstance(v, (Obj, Arr, Str)) and id(v) in own)]
        self.classes = {(c.name, tuple(c.members)): c for c in self.r.classes.values()}
        self.next_pos = max(o for o in self.r.objects if o > 0) + 1
        self.tiles = []
        self.layer_top = {}        # (level, on_terrain) -> next layer ID (Arkenforge's _sortingOrder)
        self.keepout = []          # ("circle", (x,y), r) | ("poly", pts, half_width) - scatter() avoids these

    @staticmethod
    def tlist_of(r):
        return nrbf.resolve(r, r.top[1]).fields["_tiles"]

    def R(self, v): return nrbf.resolve(self.r, v)

    def proto(self, kind):
        if kind not in self.protos:
            src = TEMPLATES.get(kind) or pack_template(PACK_TEMPLATE_CLASS[kind])
            fr = nrbfw.read(src)
            assert fr.libs == self.r.libs, "template library ids differ"
            # share class metadata with the base document (one class record per class)
            for o in fr.objects.values():
                if isinstance(o, Obj):
                    key = (o.cls.name, tuple(o.cls.members))
                    o.cls = self.classes.setdefault(key, o.cls)
            fl = nrbf.resolve(fr, self.tlist_of(fr))
            tiles = [nrbf.resolve(fr, t) for t in nrbf.resolve(fr, fl.fields["_items"]).items[:fl.fields["_size"]]]
            want = {"blur": "Blur", "text": "ArkenTilePresetText"}.get(kind) or PACK_TEMPLATE_CLASS.get(kind)
            tile = next(t for t in tiles if want is None or
                        want in nrbf.resolve(fr, t.fields["_tileInfo"]).cls.name)
            self.protos[kind] = _Proto(fr, tile, _reach(fr, tile))
        return self.protos[kind]

    # ---- cloning -----------------------------------------------------------
    def _clone(self, P):
        """Deep-copy a prototype tile with fresh ids into this document. Objects
        that were Ref'd stay Ref'd (new top-level records); inline stay inline."""
        mapping = {}
        def nid():
            self.next_pos += 1; return self.next_pos - 1
        def cp(v):
            if isinstance(v, Ref):
                tgt = P.r.objects.get(v.idref)
                if tgt is None or id(tgt) not in P.own: return v      # shared with the base map
                return Ref(cp(tgt).oid)
            if isinstance(v, (Obj, Arr, Str)):
                if id(v) not in P.own: return v
                if id(v) in mapping: return mapping[id(v)]
                oid = nid() * (-1 if v.oid < 0 else 1)
                if isinstance(v, Str):
                    n = Str(oid, v.val, 0, 0)
                elif isinstance(v, Arr):
                    n = Arr(oid, 0, v.kind); n.hdr = getattr(v, "hdr", None)
                    mapping[id(v)] = n
                    if isinstance(v.kind, tuple) and v.kind[0] == "prim":
                        n.items = bytes(v.items) if isinstance(v.items, (bytes, bytearray)) else list(v.items)
                    else:
                        n.items = [cp(x) for x in v.items]
                else:
                    n = Obj(oid, v.cls, 0); n.rt = getattr(v, "rt", None)
                    mapping[id(v)] = n
                    for k, x in v.fields.items(): n.fields[k] = cp(x)
                mapping[id(v)] = n
                self.r.objects[n.oid] = n
                return n
            return copy.copy(v)
        return cp(P.tile)

    def F(self, o, k):
        v = o.fields.get(k)
        return self.r.objects.get(v.idref) if isinstance(v, Ref) else v

    def setf(self, ti, k, val):
        """Set a field and its Parent+ mirrors (subclasses carry a copy per base class)."""
        for key in [x for x in ti.fields if x == k or x.endswith("+" + k)]:
            if True:
                cur = self.F(ti, key)
                if isinstance(cur, Obj) and "value__" in cur.fields: cur.fields["value__"] = val
                elif isinstance(cur, Str): cur.val = val
                else: ti.fields[key] = val

    def _new(self, kind, path, x, y, terrain=False, z=None, level=0):
        a = catalog().get(path)
        if a is None: raise KeyError(f"not in catalog: {path}")
        root = self._clone(self.proto(kind))
        ti = self.F(root, "_tileInfo")
        for k in ("_name", "_tileName"): self.setf(ti, k, a["name"])
        self.setf(ti, "_tilePack", a["pack"] if a["pack"] != "MyAssets" else "")
        self.setf(ti, "_tilePath", a["path"])
        self.setf(ti, "_tileType", a.get("type", 8))
        self.setf(ti, "_category", a.get("category", 0) or 0)
        pos = self.F(ti, "_position"); pos.fields["x"] = x * UNITS_PER_SQUARE; pos.fields["y"] = -y * UNITS_PER_SQUARE
        uid = len(self.tiles) + 1
        self.setf(ti, "_uID", uid)
        an = self.F(ti, "_animation")
        if an is not None:
            A = a.get("anim")
            for k, v in (A or {}).items():
                if "_" + k in an.fields: an.fields["_" + k] = type(an.fields["_" + k])(v)
            if not A: an.fields["_noOfFrames"] = 0.0
            # stagger the start frame, as Arkenforge's own maps do, so a wood doesn't sway in step
            n = int((A or {}).get("noOfFrames") or 0)
            an.fields["_currentFrame"] = (uid * 7919 + int(x * 31) + int(y * 17)) % n if n else 0
        w, h = a["px"]
        root.fields["spriteWidth"] = float(max(w, h))
        root.fields["spriteRatio"] = float(w) / float(h)
        # Layering, as the Arkenforge layer panel works: two layers per map level -
        # terrain (below the grid) and object (above it, always over terrain). Within a
        # layer a higher _sortingOrder draws in front; anything newly placed goes on top.
        key = (level, bool(terrain))
        if z is None:
            z = self.layer_top.get(key, 0)
        self.layer_top[key] = max(self.layer_top.get(key, 0), z + 1)
        self.setf(ti, "_sortingOrder", int(z))
        self.setf(ti, "_onTerrainLayer", bool(terrain))
        self.setf(ti, "_mapLevel", int(level))
        self.r.top[-1:-1] = [root]
        self.tiles.append(root)
        root._z = (level, bool(terrain), int(z))
        return a, root, ti

    def _blocking(self, ti, a, blocks, toggleable):
        bl = self.F(ti, "_blocking")
        b = a.get("blocks", []) if blocks is None else blocks
        bl.fields["_blockingEnabled"] = bool(b)
        for k in ("light", "vision", "sound", "movement"): bl.fields["_" + k] = k in b
        bl.fields["_toggleable"] = bool(toggleable)

    def _light(self, ti, a, light):
        lt = self.F(ti, "_lighting")
        L = a.get("light") if light is None else (light or None)
        lt.fields["_hasLight"] = bool(L)
        eff = self.F(ti, "_effectsNew"); earr = self.F(eff, "_items")
        if L:
            rarr = self.F(self.F(lt, "_lightRadius"), "_items")
            if L.get("radius") is not None: rarr.items[0] = float(L["radius"])
            r_, g_, b_ = L.get("rgb", (lt.fields["_lightR"], lt.fields["_lightG"], lt.fields["_lightB"]))
            lt.fields["_lightR"], lt.fields["_lightG"], lt.fields["_lightB"] = float(r_), float(g_), float(b_)
        flick = bool(L and L.get("flicker"))
        lt.fields["_flicker"] = flick
        if not flick and earr is not None:
            earr.items = [None] * len(earr.items); eff.fields["_size"] = 0

    # ---- public API: coordinates in grid squares, x right, y DOWN ------------
    def place(self, path, x, y, size=None, scale=None, rotation=0.0, light=None, flip=False,
              blocks=None, toggleable=False, hue=0.5, saturation=0.5, brightness=0.5, flipV=False,
              terrain=False, z=None, level=0, ignore_time=False, keepout=None, opacity=1.0, shadow=None, tint=None,
              drop_shadow=None):
        """An object (prop, furniture, door...) centred at (x, y). size = longest side in
        squares, or raw scale. blocks: None = asset default, or e.g. ["light","vision","movement"].
        Doors: blocks=[...], toggleable=True -> opens/closes with a click in Arkenforge.
        shadow=True (or dict(opacity=, grow=, offset=)) adds the soft ground shadow Arkenforge's
        own forest maps give trees, bushes and tents: a black, ~45% opaque copy ~1.25x larger on
        the terrain layer, offset a little. Place ground textures before shadowed objects.
        tint=(r, g, b) multiplies the colours (1, 1, 1 = unchanged): e.g. to tell token groups
        apart. drop_shadow=False turns off Arkenforge's own drop shadow (tokens have none).
        Tokens are ordinary objects from Encyclopedia/Tokens: place them last, size 1 (Medium),
        2 (Large), with blocks=[] and keepout=0."""
        a, root, ti = self._new("object", path, x, y, terrain, z, level)
        w, h = a["px"]
        if scale is None:
            scale = 1.0 if size is None else size * UNITS_PER_SQUARE * PX_PER_UNIT / max(w, h)
        sc = self.F(ti, "_scale"); sc.fields["x"] = sc.fields["y"] = float(scale)
        self.setf(ti, "_rotation", float(rotation))
        self.setf(ti, "_flipH", bool(flip))
        self.setf(ti, "_flipV", bool(flipV))
        self.setf(ti, "_ignoreTimeOfDay", bool(ignore_time))
        # colour sliders as the Arkenforge UI sets them: 0..1, 0.5 = unchanged
        self.setf(ti, "_hue", float(hue))
        self.setf(ti, "_saturation", float(saturation))
        self.setf(ti, "_brightness", float(brightness))
        self.setf(ti, "_opacity", float(opacity))
        if tint is not None:
            tv = self.F(ti, "_tint"); tv.fields["x"], tv.fields["y"], tv.fields["z"] = (float(c) for c in tint)
        if drop_shadow is not None: self.setf(ti, "_hasDropShadow", bool(drop_shadow))
        # footprint scatter() keeps clear of (trees must not grow out of tents). keepout:
        # None = the object's own radius, 0/False = none (rugs, decals, scattered clutter)
        rad = max(w, h) * scale / PX_PER_UNIT / UNITS_PER_SQUARE / 2
        k = rad * 0.85 if keepout is None else float(keepout or 0)
        if k > 0 and not terrain: self.keepout.append(("circle", (x, y), k))
        root._preview = dict(path=path, x=x, y=y, size_px=max(w, h) * scale, rot=rotation, flip=flip,
                             bright=brightness, sat=saturation, opacity=opacity, tint=tint)
        self._light(ti, a, light)
        self._blocking(ti, a, blocks, toggleable)
        if shadow:
            o = dict(opacity=0.45, grow=1.25, offset=0.1); o.update(shadow if isinstance(shadow, dict) else {})
            import math
            ang = math.radians(135)   # down-left, a fixed "sun" so all shadows agree
            sh = self.place(path, x + o["offset"] * math.cos(ang), y + o["offset"] * math.sin(ang),
                            scale=scale * o["grow"], rotation=rotation, flip=flip, flipV=flipV, light=False, blocks=[],
                            brightness=0.0, opacity=o["opacity"], terrain=True, level=level, keepout=0)
            a1, a2 = self.F(ti, "_animation"), self.F(self.F(sh, "_tileInfo"), "_animation")
            if a1 is not None and a2 is not None:     # an animated tree's shadow sways with it
                a2.fields["_currentFrame"] = a1.fields["_currentFrame"]
        return root

    def label(self, text, x, y, link=None, scale=2.0, hidden=True, level=0):
        """A text label at (x, y), e.g. a room number. link = any URL (see obsidian_link()) that
        opens when the label is double-clicked in Arkenforge. hidden=True (the default, as in
        the user's own maps) shows it to the GM only. scale ~2 = a room number about a square tall."""
        root = self._clone(self.proto("text"))
        ti = self.F(root, "_tileInfo")
        self.setf(ti, "_text", str(text))
        self.setf(ti, "_name", "TEXT: " + str(text))
        pos = self.F(ti, "_position"); pos.fields["x"] = x * UNITS_PER_SQUARE; pos.fields["y"] = -y * UNITS_PER_SQUARE
        sc = self.F(ti, "_scale"); sc.fields["x"] = sc.fields["y"] = float(scale)
        self.setf(ti, "_hidden", bool(hidden))
        self.setf(ti, "_uID", len(self.tiles) + 1)
        eff = self.F(ti, "_effectsNew"); arr = self.F(eff, "_items")
        dc = self.R(arr.items[0]) if arr.items and arr.items[0] is not None else None
        if link:
            if dc is None: raise ValueError("text template has no Double Click effect")
            self.R(dc.fields["_relativepath"]).val = str(link)
            eff.fields["_size"] = 1
        else:
            arr.items = [None] * len(arr.items); eff.fields["_size"] = 0
        key = (level, False)
        z = self.layer_top.get(key, 0); self.layer_top[key] = z + 1
        self.setf(ti, "_sortingOrder", int(z))
        self.setf(ti, "_onTerrainLayer", False)
        self.setf(ti, "_mapLevel", int(level))
        self.r.top[-1:-1] = [root]
        self.tiles.append(root)
        root._z = (level, False, int(z))
        root._preview = dict(text=str(text), x=x, y=y, scale=scale, link=bool(link), size_px=0)
        return root

    def sound(self, path, x, y, radius=5.0, falloff=None, volume=1.0, level=0, hours=None):
        """A sound zone (Arkenforge "ambience preset") centred at (x, y): full volume inside
        `radius` squares, fading out to silence at `falloff` (default 2 x radius). path =
        catalog path of the preset (find.py <terms> --kind sound). level may be a list: like
        Arkenforge's own maps, put a zone on every level where it should be heard.
        hours=(from, to) plays it only between those hours of the day.
        Hidden from players (a GM-only marker), as in Arkenforge's own maps."""
        a = sounds().get(path)
        if a is None: raise KeyError(f"not a sound preset (see afmap.sounds()): {path}")
        out = []
        for lv in (level if isinstance(level, (list, tuple)) else [level]):
            root = self._clone(self.proto("sound"))
            ti = self.F(root, "_tileInfo")
            for k in ("_name", "_tileName"): self.setf(ti, k, a["name"])
            self.setf(ti, "_contentBasePath", a["content"])
            pos = self.F(ti, "_position"); pos.fields["x"] = x * UNITS_PER_SQUARE; pos.fields["y"] = -y * UNITS_PER_SQUARE
            self.setf(ti, "_radius", float(radius * UNITS_PER_SQUARE))
            self.setf(ti, "_falloffRadius", float((falloff if falloff is not None else 2 * radius) * UNITS_PER_SQUARE))
            self.setf(ti, "_volume", float(volume))
            t0, t1 = (0.0, 1.0) if hours is None else (hours[0] / 24.0, hours[1] / 24.0)
            self.setf(ti, "_activeTimeMin", float(t0)); self.setf(ti, "_activeTimeMax", float(t1))
            self.setf(ti, "_hidden", True)
            self.setf(ti, "_uID", len(self.tiles) + 1)
            key = (int(lv), False)
            z = self.layer_top.get(key, 0); self.layer_top[key] = z + 1
            self.setf(ti, "_sortingOrder", int(z))
            self.setf(ti, "_onTerrainLayer", False)
            self.setf(ti, "_mapLevel", int(lv))
            self.r.top[-1:-1] = [root]
            self.tiles.append(root)
            root._z = (int(lv), False, int(z))
            root._preview = dict(sound=a["name"], x=x, y=y, r=radius, f=falloff if falloff is not None else 2 * radius,
                                 size_px=0)
            out.append(root)
        return out[0] if len(out) == 1 else out

    def _set_points(self, ti, pts_units):
        """Replace a line's point list (SVector2 objects, units relative to its position)."""
        P = self.F(ti, "_points"); arr = self.F(P, "_items")
        old = [self.R(q) for q in arr.items[:P.fields["_size"]]]
        proto = old[0]
        objs = []
        for i, (px_, py_) in enumerate(pts_units):
            if i < len(old): o = old[i]
            else:
                self.next_pos += 1
                o = Obj((self.next_pos - 1) * (-1 if proto.oid < 0 else 1), proto.cls, 0)
                o.rt = getattr(proto, "rt", None); o.fields = dict(proto.fields)
                self.r.objects[o.oid] = o
            o.fields["x"], o.fields["y"] = float(px_), float(py_)
            objs.append(o)
        cap = 4
        while cap < len(objs): cap *= 2
        arr.items = [Ref(o.oid) for o in objs] + [None] * (cap - len(objs))
        P.fields["_size"] = len(objs); P.fields["_version"] = len(objs)

    @staticmethod
    def _spline(way, per_span=25):
        """Catmull-Rom through the waypoints, sampled like Arkenforge stores a drawn
        curve (25 samples per span between control points)."""
        if len(way) == 2:
            (x0, y0), (x1, y1) = way
            return [way[0], ((x0 + x1) / 2, (y0 + y1) / 2), way[1]]
        P = [way[0]] + list(way) + [way[-1]]
        out = []
        for i in range(1, len(P) - 2):
            p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
            for k in range(per_span):
                t = k / per_span; t2, t3 = t * t, t * t * t
                out.append(tuple(0.5 * (2 * p1[j] + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2
                                        + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1)))
        out.append(tuple(way[-1]))
        return out

    def curve(self, path, waypoints, width=None, blocks=None, terrain=None, z=None, level=0,
              smooth=True, keepout=None):
        """ONE line brush along a smooth curve through waypoints [(x,y), ...] (squares).
        This is how a drawn path, river, wall or cliff should be made: a single object,
        not a chain of straight segments. smooth=False keeps sharp corners (a polyline).
        keepout: margin (squares) that scatter() keeps clear either side of the line;
        default = half the width for roads/rivers/walls, none for cliffs and edges."""
        a = catalog()[path]
        f = a.get("folder", "").lower()
        if terrain is None:   # roads/paths lie on the ground; walls and fences stand on the object layer
            terrain = not ("wall" in f or "palisade" in f or "fence" in f)
        pts = self._spline(waypoints) if smooth else [tuple(w) for w in waypoints]
        if len(pts) == 2: pts = self._spline(pts)
        xs = [q[0] for q in pts]; ys = [q[1] for q in pts]
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2     # Arkenforge: position = bbox centre
        a, root, ti = self._new("line", path, cx, cy, terrain, z, level)
        self._set_points(ti, [((x - cx) * UNITS_PER_SQUARE, -(y - cy) * UNITS_PER_SQUARE) for x, y in pts])
        if width is None: width = min(a["px"]) / PX_PER_UNIT / UNITS_PER_SQUARE
        self.setf(ti, "_width", float(width * UNITS_PER_SQUARE))
        if blocks is None and not a.get("blocks"):
            # Arkenforge turns blocking on when a wall/palisade is drawn (seen in Line Brush Test)
            blocks = ["light", "vision", "movement"] if ("wall" in f or "palisade" in f) else []
        self._blocking(ti, a, blocks, False)
        if keepout is None: keepout = 0.0 if ("cliff" in f or "edge" in f) else width / 2
        if keepout: self.keepout.append(("poly", pts, keepout))
        root._preview = dict(poly=pts, width=width, path=path, terrain=terrain)
        return root

    def line(self, path, x0, y0, x1, y1, width=None, blocks=None, terrain=None, z=None, level=0, keepout=None):
        """One straight run of a line brush. Prefer curve() for anything longer than a
        single straight stretch (one object per path, not a chain of segments)."""
        return self.curve(path, [(x0, y0), (x1, y1)], width, blocks, terrain, z, level, keepout=keepout)

    def ground(self, path, x0, y0, x1, y1, z=None, level=0):
        """A tileable texture filling the rectangle (x0,y0)-(x1,y1) on the terrain layer."""
        a, root, ti = self._new("ground", path, (x0 + x1) / 2, (y0 + y1) / 2, True, z, level)
        sc = self.F(ti, "_scale")
        sc.fields["x"] = abs(x1 - x0) * GROUND_SCALE_PER_SQUARE
        sc.fields["y"] = abs(y1 - y0) * GROUND_SCALE_PER_SQUARE
        root._preview = dict(rect=(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)), path=path)
        return root

    # ---- multi-level ---------------------------------------------------------------
    def blur(self, x0, y0, x1, y1, level, strength=1.0, opacity=1.0):
        """Blur what lies BELOW `level` inside the rectangle (Map building > Blur).
        Placed as the tutorial does it: terrain layer, bottom of the stack, so it softens
        lower levels without blurring anything on this level. Arkenforge needs no map-wide
        switch for levels - each object carries _mapLevel (verified on Level Test)."""
        root = self._clone(self.proto("blur"))
        ti = self.F(root, "_tileInfo")
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        pos = self.F(ti, "_position"); pos.fields["x"] = cx * UNITS_PER_SQUARE; pos.fields["y"] = -cy * UNITS_PER_SQUARE
        sc = self.F(ti, "_scale")
        sc.fields["x"] = abs(x1 - x0) * GROUND_SCALE_PER_SQUARE
        sc.fields["y"] = abs(y1 - y0) * GROUND_SCALE_PER_SQUARE
        for k in list(ti.fields):
            if k.endswith("_blurStrength"): ti.fields[k] = float(strength)
        self.setf(ti, "_opacity", float(opacity))
        self.setf(ti, "_uID", len(self.tiles) + 1)
        # bottom of this level's terrain layer: everything already there moves up one
        for t in self.tiles:
            if getattr(t, "_z", None) and t._z[0] == level and t._z[1]:
                tti = self.F(t, "_tileInfo"); self.setf(tti, "_sortingOrder", t._z[2] + 1)
                t._z = (level, True, t._z[2] + 1)
        key = (level, True)
        self.layer_top[key] = self.layer_top.get(key, 0) + 1
        self.setf(ti, "_sortingOrder", 0)
        self.setf(ti, "_onTerrainLayer", True)
        self.setf(ti, "_mapLevel", int(level))
        self.r.top[-1:-1] = [root]
        self.tiles.append(root)
        root._z = (level, True, 0)
        return root

    def _fog_levels(self):
        """Each map level has its own fog-of-war chunk list; Arkenforge adds one when a
        level is first used. Give every level we placed things on its own copy of level 0's."""
        levels = {t._z[0] for t in self.tiles if getattr(t, "_z", None)}
        fog = self.R(self.root.fields["_fogLevelDataFull"])
        kv = self.R(fog.fields["KeyValuePairs"])
        pairs = [self.R(p) for p in kv.items if p is not None]
        have = {p.fields["key"] for p in pairs}
        base = next(p for p in pairs if p.fields["key"] == 0)
        for lv in sorted(levels - have):
            P = _Proto(self.r, base, _reach(self.r, base))
            n = self._clone(P)
            n.fields["key"] = int(lv)
            kv.items.append(n)

    def start_view(self, x, y):
        """Where the map opens and the player screen starts (the StartPoint bookmark)."""
        ux, uy = x * UNITS_PER_SQUARE, -y * UNITS_PER_SQUARE
        psl = self.R(self.root.fields["_playerScreenLocation"]); psl.fields["x"], psl.fields["y"] = ux, uy
        bl = self.R(self.root.fields["_bookmarks"]); arr = self.R(bl.fields["_items"])
        for b in arr.items[:bl.fields["_size"]]:
            b = self.R(b)
            if b is not None and self.R(b.fields["_name"]).val == "StartPoint":
                pos = self.R(b.fields["_position"]); pos.fields["x"], pos.fields["y"] = ux, uy
                self.root.fields["_startPointSetManually"] = True

    # ---- lighting / time of day (Map tools > Time of day) -----------------------------
    def time_of_day(self, hours):
        """Starting time, 0-24 h. Stored as a fraction of the day (_timeOfDay; 0.5 = midday,
        the default in every saved map). Lights matter more the darker it is."""
        self.root.fields["_timeOfDay"] = float(hours % 24) / 24.0

    def ambient(self, rgb=None):
        """Custom ambient colour (0..1 floats), e.g. (0.6, 0.3, 0.8) for an eerie purple;
        None = off, so the time of day decides it."""
        self.root.fields["_useCustomAmbienceColour"] = rgb is not None
        if rgb is not None:
            c = self.R(self.root.fields["_customAmbientColour"])
            c.fields["x"], c.fields["y"], c.fields["z"] = (float(v) for v in rgb)

    def light_intensity(self, value=None):
        """Override how strongly every light shines (0.5 = default); None = automatic,
        where lights spread wider as it gets darker."""
        self.root.fields["_useCustomLightIntensity"] = value is not None
        if value is not None: self.root.fields["_customLightIntensity"] = float(value)

    # ---- natural scatter ----------------------------------------------------
    def scatter(self, assets, area, count=None, spacing=2.0, seed=1, size=None, size_jitter=0.25,
                hue_jitter=0.03, sat_jitter=0.08, bright_jitter=0.08, rotate=True, flip=True,
                avoid=(), clump=0.5, weights=None, terrain=False, level=0, solid=False, clearance=0.3,
                shadow=None):
        """Scatter objects so they don't read as copies.
        assets: list of catalog paths (mixed variants). area: (x0,y0,x1,y1) squares or a
        polygon [(x,y),...]. spacing: minimum centre distance in squares (Poisson-disc), so
        nothing sits on a grid. clump 0..1 biases points toward a few random cluster centres.
        Each placed object gets its own size (+-size_jitter), rotation, mirror, hue, saturation,
        brightness - the same per-object values the Arkenforge eyedropper copies.
        avoid: extra rects/polygons to keep clear. Everything already placed with a keepout
        (objects, roads, rivers, walls) is avoided automatically, with `clearance` squares
        extra plus the scattered object's own radius - so place structures and paths FIRST,
        scatter after. solid=True makes the scattered objects keepouts for later scatters.
        shadow: as place() - Arkenforge's own forest maps shadow most trees and bushes.
        Returns placed count."""
        import math, random
        rnd = random.Random(seed)
        cat0 = catalog()
        own_r = 0.35 * (size if size is not None else min(max(cat0[p_]["squares"]) for p_ in assets))
        poly = area if len(area) > 4 or isinstance(area[0], (tuple, list)) else \
            [(area[0], area[1]), (area[2], area[1]), (area[2], area[3]), (area[0], area[3])]
        def inside(px, py, pg):
            if not isinstance(pg[0], (tuple, list)):
                return pg[0] <= px <= pg[2] and pg[1] <= py <= pg[3]
            c = False
            for (ax, ay), (bx, by) in zip(pg, pg[1:] + pg[:1]):
                if (ay > py) != (by > py) and px < (bx - ax) * (py - ay) / (by - ay) + ax: c = not c
            return c
        xs = [q[0] for q in poly]; ys = [q[1] for q in poly]
        bx0, bx1, by0, by1 = min(xs), max(xs), min(ys), max(ys)
        centres = [(rnd.uniform(bx0, bx1), rnd.uniform(by0, by1)) for _ in range(max(1, int((bx1 - bx0) * (by1 - by0) / 60)))]
        pts, tries = [], 0
        target = count or 10 ** 6
        while len(pts) < target and tries < 30000:
            tries += 1
            if clump and rnd.random() < clump:
                cx, cy = rnd.choice(centres); r_ = abs(rnd.gauss(0, spacing * 2.2))
                a_ = rnd.uniform(0, 2 * math.pi); px, py = cx + r_ * math.cos(a_), cy + r_ * math.sin(a_)
            else:
                px, py = rnd.uniform(bx0, bx1), rnd.uniform(by0, by1)
            if not inside(px, py, poly) or any(inside(px, py, z) for z in avoid): continue
            if self._blocked(px, py, own_r + clearance): continue
            d = spacing * rnd.uniform(0.75, 1.15)
            if any((px - qx) ** 2 + (py - qy) ** 2 < d * d for qx, qy in pts): continue
            pts.append((px, py))
        cat = catalog()
        for px, py in pts:
            path = rnd.choices(assets, weights=weights)[0]
            base = size if size is not None else max(cat[path]["squares"])
            j = lambda amt: 0.5 + rnd.uniform(-amt, amt)
            self.place(path, px, py, size=base * (1 + rnd.uniform(-size_jitter, size_jitter)),
                       rotation=rnd.uniform(0, 360) if rotate else 0.0,
                       flip=flip and rnd.random() < 0.5,
                       hue=j(hue_jitter), saturation=j(sat_jitter), brightness=j(bright_jitter),
                       terrain=terrain, level=level, keepout=None if solid else 0, shadow=shadow)
        return len(pts)

    def bring_to_front(self, tiles):
        """Redraw tiles on top of their layer, keeping their order: e.g. scatter big trees
        first so undergrowth keeps clear of them, then bring the canopies above it."""
        for t in sorted(tiles, key=lambda t: t._z[2]):
            lv, ter, _ = t._z
            z = self.layer_top.get((lv, ter), 0)
            self.layer_top[(lv, ter)] = z + 1
            self.setf(self.F(t, "_tileInfo"), "_sortingOrder", z)
            t._z = (lv, ter, z)

    def _blocked(self, x, y, r):
        import math
        for kind, g, k in self.keepout:
            if kind == "circle":
                if math.hypot(x - g[0], y - g[1]) < k + r: return True
            else:
                for (ax, ay), (bx, by) in zip(g, g[1:]):
                    dx, dy = bx - ax, by - ay
                    t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy or 1)))
                    if math.hypot(x - ax - t * dx, y - ay - t * dy) < k + r: return True
        return False

    def is_clear(self, x, y, r):
        """True if a circle of radius r (squares) at (x, y) touches no keepout - for
        hand-placement loops in build scripts."""
        return not self._blocked(x, y, r)

    # ---- preview --------------------------------------------------------------
    def preview(self, out, px_per_square=24, pad=2, sounds=True):
        """Rough top-down render from the real asset thumbnails, to agree a layout
        before opening Arkenforge. Brightness/saturation are approximated; hue is not."""
        from io import BytesIO
        from PIL import Image, ImageDraw, ImageEnhance
        import find
        order = sorted(self.tiles, key=lambda t: getattr(t, "_z", (0, False, 0))[1:] and
                       (-int(t._z[1]), t._z[2]) if hasattr(t, "_z") else (0, 0))
        items = [getattr(t, "_preview", None) for t in order]
        items = [i for i in items if i]
        if not items: raise ValueError("nothing placed")
        cat = catalog()
        xs, ys = [], []
        for i in items:
            if "rect" in i: xs += [i["rect"][0], i["rect"][2]]; ys += [i["rect"][1], i["rect"][3]]
            elif "poly" in i: xs += [q[0] for q in i["poly"]]; ys += [q[1] for q in i["poly"]]
            else:
                h_ = i["size_px"] / PX_PER_UNIT / UNITS_PER_SQUARE / 2
                xs += [i["x"] - h_, i["x"] + h_]; ys += [i["y"] - h_, i["y"] + h_]
        x0, y0 = min(xs) - pad, min(ys) - pad
        W = int((max(xs) + pad - x0) * px_per_square); H = int((max(ys) + pad - y0) * px_per_square)
        img = Image.new("RGBA", (W, H), (88, 112, 62, 255))
        d = ImageDraw.Draw(img)
        P = lambda x, y: ((x - x0) * px_per_square, (y - y0) * px_per_square)
        thumbs = {}
        def thumb(path):
            if path not in thumbs:
                b = find.thumb_png(path)
                thumbs[path] = Image.open(BytesIO(b)).convert("RGBA") if b else None
            return thumbs[path]
        for i in [i for i in items if "rect" in i]:   # (terrain first, then objects, by layer ID)
            t = thumb(i["path"]); (ax, ay), (bx, by) = P(*i["rect"][:2]), P(*i["rect"][2:])
            if t:
                tile = t.resize((4 * px_per_square, 4 * px_per_square))
                for yy in range(int(ay), int(by), tile.height):
                    for xx in range(int(ax), int(bx), tile.width):
                        img.alpha_composite(tile.crop((0, 0, min(tile.width, int(bx) - xx), min(tile.height, int(by) - yy))), (xx, yy))
        for x in range(0, W, px_per_square): d.line([(x, 0), (x, H)], fill=(0, 0, 0, 40))
        for y in range(0, H, px_per_square): d.line([(0, y), (W, y)], fill=(0, 0, 0, 40))
        import math
        def draw_line(i):
            pts = i["poly"]
            if len(pts) > 3:   # a curve: draw its samples as short runs
                for q0, q1 in zip(pts, pts[1:]): draw_run(i, q0, q1)
            else: draw_run(i, pts[0], pts[-1])
        def draw_run(i, q0, q1):
            # tile the brush art along the run, art height = brush width, then rotate into place
            (ax, ay), (bx, by) = P(*q0), P(*q1)
            L = math.hypot(bx - ax, by - ay); wpx = max(2, int(i["width"] * px_per_square))
            t = thumb(i["path"])
            if not t or L < 1:
                d.line([(ax, ay), (bx, by)], fill=(70, 50, 34, 255), width=wpx); return
            seg = t.resize((max(1, int(t.width * wpx / t.height)), wpx))
            strip = Image.new("RGBA", (int(L) + 1, wpx), (0, 0, 0, 0))
            for xx in range(0, strip.width, seg.width): strip.alpha_composite(seg, (xx, 0)) if xx + seg.width <= strip.width else strip.alpha_composite(seg.crop((0, 0, strip.width - xx, wpx)), (xx, 0))
            ang = math.degrees(math.atan2(by - ay, bx - ax))
            rs = strip.rotate(-ang, expand=True, resample=Image.BICUBIC)
            img.alpha_composite(rs, (int((ax + bx) / 2 - rs.width / 2), int((ay + by) / 2 - rs.height / 2)))
        ordered = [i for i in items if "rect" not in i]
        for i in [i for i in ordered if "poly" in i and i.get("terrain")]: draw_line(i)
        for i in ordered:
            if "sound" in i or "text" in i: continue
            if "poly" in i:
                if not i.get("terrain"): draw_line(i)
                continue
            t = thumb(i["path"])
            if not t: continue
            side = max(1, int(i["size_px"] / PX_PER_UNIT / UNITS_PER_SQUARE * px_per_square))
            k = side / max(t.size)
            im = t.resize((max(1, int(t.width * k)), max(1, int(t.height * k))))
            if i["flip"]: im = im.transpose(Image.FLIP_LEFT_RIGHT)
            if i["bright"] < 0.02:      # a shadow copy: black silhouette
                im = Image.merge("RGBA", (*Image.new("RGB", im.size, (0, 0, 0)).split(), im.getchannel("A")))
            else:
                im = ImageEnhance.Brightness(im).enhance(1 + (i["bright"] - 0.5) * 1.2)
                im = ImageEnhance.Color(im).enhance(1 + (i["sat"] - 0.5) * 2)
                if i.get("tint"):
                    ch = [c.point(lambda v, k=k: int(v * k)) for c, k in zip(im.split()[:3], i["tint"])]
                    im = Image.merge("RGBA", (*ch, im.getchannel("A")))
            if i.get("opacity", 1.0) < 1.0:
                im.putalpha(im.getchannel("A").point(lambda v, k=i["opacity"]: int(v * k)))
            im = im.rotate(-i["rot"], expand=True)
            cx, cy = P(i["x"], i["y"])
            img.alpha_composite(im, (int(cx - im.width / 2), int(cy - im.height / 2)))
        for i in [i for i in items if "sound" in i and sounds]:     # sound zones: GM-only rings
            cx, cy = P(i["x"], i["y"])
            for rr, a_ in ((i["r"], 200), (i["f"], 90)):
                R_ = rr * px_per_square
                d.ellipse([cx - R_, cy - R_, cx + R_, cy + R_], outline=(80, 160, 255, a_), width=2)
            d.text((cx + 3, cy + 3), i["sound"], fill=(80, 160, 255, 255))
        from PIL import ImageFont
        for i in [i for i in items if "text" in i]:      # labels (approximate size); linked ones underlined
            hpx = max(8, int(i["scale"] * 0.45 * px_per_square))
            try: font = ImageFont.load_default(size=hpx)
            except TypeError: font = ImageFont.load_default()
            cx, cy = P(i["x"], i["y"])
            d.text((cx, cy), i["text"], fill=(255, 255, 255, 255), font=font, anchor="mm", stroke_width=2, stroke_fill=(0, 0, 0, 255))
            if i["link"]:
                bb = d.textbbox((cx, cy), i["text"], font=font, anchor="mm")
                d.line([(bb[0], bb[3] + 2), (bb[2], bb[3] + 2)], fill=(120, 190, 255, 255), width=2)
        img.convert("RGB").save(out)
        return out

    # ---- output ------------------------------------------------------------
    def _finish(self):
        self._fog_levels()
        n = len(self.tiles)
        cap = 4
        while cap < n: cap *= 2
        self.tarr.items = [Ref(t.oid) for t in self.tiles] + [None] * (cap - n)
        self.tlist.fields["_size"] = n
        self.tlist.fields["_version"] = n
        self.root.fields["_nextUID"] = n      # Arkenforge keeps it at the highest _uID
        now = str(int((time.time() + 11644473600) * 1e7))   # Windows FILETIME, as Arkenforge writes
        for k in ("_name",):
            self.R(self.root.fields[k]).val = self.name
        self.R(self.root.fields["_lastModifiedDate"]).val = now
        self.R(self.root.fields["_creationDate"]).val = now
        mroot = nrbf.resolve(self.meta, self.meta.top[1])
        nrbf.resolve(self.meta, mroot.fields["_mapName"]).val = self.name
        nrbf.resolve(self.meta, mroot.fields["_name"]).val = self.name
        nrbf.resolve(self.meta, mroot.fields["_lastModified"]).val = now
        nrbf.resolve(self.meta, mroot.fields["_creationDate"]).val = time.strftime("%-m/%-d/%Y")

    def save(self, out_dir=None):
        self._finish()
        out_dir = out_dir or paths.out_dir()
        os.makedirs(out_dir, exist_ok=True)
        stem = os.path.join(out_dir, self.name)
        if os.path.exists(stem + ".rwmap"):
            raise FileExistsError(stem + ".rwmap (pick a new name; never overwrite)")
        data = nrbfw.write_bfs(self.r, renumber=True)   # BinaryFormatter order + ids: required
        meta = nrbfw.write(self.meta)
        # sanity: the output must parse back and hold the right number of tiles
        chk = nrbfw.LReader(data).parse()
        croot = nrbf.resolve(chk, chk.top[1])
        assert nrbf.resolve(chk, croot.fields["_tiles"]).fields["_size"] == len(self.tiles)
        open(stem + ".rwmap", "wb").write(data)
        open(stem + ".rwmeta", "wb").write(meta)
        return stem + ".rwmap"
