---
name: arkenforge-maps
description: Build native, fully editable Arkenforge Master's Toolkit maps (.rwmap) from the user's own Arkenforge asset library — battlemaps, villages, camps, dungeons, caves, wilderness. Use when the user asks to create, generate, build, or lay out a map "in Arkenforge", an Arkenforge battlemap, or a map for their table TV that should use their Arkenforge packs; also to find/browse Arkenforge assets, or to add walls, doors, ground, trees, lighting, or levels to a generated map. Not for flat-image (UVTT) imports.
version: 1.6.0
license: MIT
---

# Arkenforge map builder

Generates real Arkenforge maps: every hut, tree, wall and door is a separate library
object the user can move, recolour and edit in the Toolkit afterwards. Nothing is a
baked image.

Everything below lives in this skill's folder (`<skill>` = the directory holding this
file). Python 3.9+; Pillow only for previews and contact sheets (`pip install pillow`).
Run scripts as `python3 -I <skill>/scripts/<name>.py`.

| File | Role |
|---|---|
| `scripts/catalog.py` | `catalog.py build` indexes the user's Arkenforge library (~1 s) into `~/.arkenforge-maps/catalog.jsonl`. **Run it first** if that file is missing, and after the user installs packs. |
| `scripts/find.py` | Search assets; `--sheet out.png` makes a thumbnail contact sheet to look at. |
| `scripts/afmap.py` | `MapBuilder` — the map API below. |
| `scripts/study.py` | `study.py list` / `study.py "<map>" [--preview out.png]` — measure a finished map (density, sizes, variety, shadows, lines, lights, sounds). Use it on the maps that ship with the user's packs. |
| `scripts/diffmap.py` | `diffmap.py "Generated/<map>" "<user's edited copy>"` — what the user changed by hand. |
| `scripts/fixtures.py` | Format-change kit — see "If Arkenforge changes its file format". |
| `scripts/nrbfw.py`, `nrbf.py` | BinaryFormatter reader/writer (do not bypass). `dump.py` prints a map's object tree. |
| `templates/*.rwmap` | Maps Arkenforge itself saved; every placed object is cloned from these. Never edit. |
| `examples/goblin-camp/build.py` | A complete 60×60 map script: terrain, stream, curved paths, bridges, palisades with gates, scatter. |
| `reference/format.md` | What is known about the file format. |
| `reference/pack-map-norms.md` | What Arkenforge's own maps measure: the numbers to match. |

Library: found automatically on macOS
(`~/Library/Application Support/com.Arkenforge.ArkenforgeLauncher/ArkenforgeData`); elsewhere
set `ARKENFORGE_DATA` to the `ArkenforgeData` folder (the one holding `Packs/` and `MyAssets/`).
Output: `MyAssets/Maps/Generated/<name>.rwmap` + `.rwmeta` — the map browser's
**Generated** folder (`ARKENFORGE_OUT` renames it).

## Workflow

1. **Stage facts first.** Agree with the user what the place *is* before drawing: size,
   layout concept, key features, single or multi level, time of day. The user owns the
   creative direction — propose, don't decide. If a layout was already agreed, use it.
2. **Size for the table.** Ask how the map is shown (a TV on the table, a projector,
   online). At 1-inch squares a 40" TV shows about **34 × 19 squares**, a 55" TV about
   47 × 26. Bigger maps stay at 5 ft/square and the user pans.
3. **Pick assets by looking at them.** `find.py <terms> [--kind object|line|texture|sound]
   [--pack ...] [--lit] --sheet /path.png`, then look at the PNG. Only the user's installed
   packs exist — never assume an asset from the examples is there. Choose a coherent
   palette (one or two packs' style), and show the user the chosen sheet when look-and-feel
   hasn't been agreed.
4. **Study the closest professional map.** `study.py list` shows the maps that ship with
   the user's packs (Essentials has forest camps, a guardhouse, taverns, a prison, a ship).
   Run `study.py "<closest one>" --preview /tmp/ref.png`, look at it, and match its density,
   object sizes, edge treatment, shadows and sound zones (`reference/pack-map-norms.md`
   has the numbers across all of them). Never copy a pack map's layout or contents into
   a published map — learn the craft, not the composition.
5. **Write a build script**, one per map, in a folder of the user's choosing (default
   `~/arkenforge-maps/<map-slug>/build.py`; copy the header of `examples/goblin-camp/build.py`),
   so the map can be regenerated and tweaked. Keep layout data (coordinates, lists) at
   the top. Use a fixed `random` seed so re-runs are stable.
6. **Preview** with `m.preview(path)` and look at the image. Iterate until it reads well —
   check density, overlaps, that nothing sits on water/paths it shouldn't, and that edges
   don't look ruled or rectangular.
7. **Check scale before saving.** Every object at a believable real-world size (table
   below). Nothing sitting on a tent, path, bridge, water or another object it shouldn't.
8. **Save** with `m.save()` — refuses to overwrite; bump the name (`... v2`) or delete the
   old one first (only maps in the Generated folder that you generated). Tell the user the map
   name, what's on it, and what to check. If it doesn't appear in the browser, restart
   Arkenforge.
9. **Learn from the user's touch-ups.** When the user edits a generated map and saves a
   copy, run `diffmap.py` on it, fold each change back into the build script (and into
   this skill if it is a general lesson), and rebuild as the next version.

## Real-world size (1 square = 5 ft — always size in feet ÷ 5)

`size=` is the longest side in squares. Asset thumbnails come at arbitrary scales, so never
trust the default or "looks about right": work it out in feet.

| Thing | Feet | `size` (squares) |
|---|---|---|
| campfire / cookfire ring | 3–5 | 0.6–1.0 |
| large bonfire | 6–8 | 1.2–1.6 (never bigger) |
| torch, lantern, skull | 1–1.5 | 0.2–0.3 |
| barrel, crate, stake, post | 2–3 | 0.4–0.6 |
| woodpile, hide on a rack, trough | 5–8 | 1–1.5 |
| door / gate | gap width | 1 per 5 ft of opening |
| small tent / goblin hut | 10–14 | 2–2.8 |
| large lodge, longhouse | 25–40 | 5–8 |
| bush | 5–10 | 1–2 (pack maps: median 1.1–2.4) |
| tree canopy | 15–45 | 3–9 (pack maps: median 4.5–7.5 — mature trees are big) |
| boulder | 4–12 | 0.8–2.4 |

## MapBuilder API (coordinates in grid squares, x → right, y → DOWN)

```python
import sys; sys.path.insert(0, "<skill>/scripts"); import afmap
cat = afmap.catalog()                       # path -> record (name, pack, folder, kind, squares, ...)
def A(name, pack): return next(k for k, r in cat.items() if r["name"] == name and r["pack"] == pack)
def S(name, pack="Arkencore"): return next(k for k, r in afmap.sounds().items() if r["name"] == name and r["pack"] == pack)

m = afmap.MapBuilder("Goblin Camp")
m.ground(A("Dirt texture 2", "Arkencore"), x0, y0, x1, y1)          # tileable rectangle, terrain layer
m.curve(A("Dirt road", "The Wild"), [(x, y), ...], width=1.6)       # ONE smooth line through waypoints
m.curve(A("Palisade wall", "The Wild"), pts, width=1, smooth=False)  # polyline with sharp corners
m.line(A("Plank bridge", "The Wild"), x0, y0, x1, y1, width=1.6)     # one straight run (bridges, short walls)
m.place(A("Goblin tent 3", "The Wild"), x, y, size=3.5, rotation=40) # object centred at x,y
m.place(door, x, y, size=1, rotation=90, toggleable=True)            # click-to-open door
m.scatter([tree1, tree2, ...], area, spacing=3, seed=4, size=2.5, avoid=[rects/polys])
m.scatter(trees, area, spacing=4, size=5, shadow=True)               # soft ground shadows
m.sound(S("Campfire"), x, y, radius=3, falloff=7)                     # sound zone (GM-only marker)
m.blur(x0, y0, x1, y1, level=1)                                       # blur lower levels
m.bring_to_front(tiles)   # e.g. m.tiles[n0:] - scatter big trees first so undergrowth avoids them, then lift the canopies
m.label("1", x, y, link=afmap.obsidian_link("~/vault/Rooms/1 Gatehouse.md"))  # GM-only room number; double-click opens the note
m.time_of_day(12); m.ambient((r, g, b)); m.light_intensity(0.3)      # map lighting
m.start_view(x, y)                                                    # where the map opens
m.preview("/tmp/p.png"); m.save()
```

- `place(path, x, y, size=None|scale=, rotation=deg, flip, flipV, hue/saturation/brightness
  (0..1, 0.5 = unchanged), light=None|False|dict(radius, rgb, flicker), blocks=None|[...],
  toggleable, terrain=False, z=None, level=0, ignore_time=False, opacity=1.0, shadow=None)`.
  `size` = longest side in squares.
- **Soft shadows** — `shadow=True` on `place()`/`scatter()`: Arkenforge's own outdoor maps
  give most trees, bushes and tents a black, ~45%-opaque copy ~1.25× larger on the terrain
  layer (190–255 of them per forest map). It lifts canopies off the ground. Use it on trees,
  bushes, tents and huts; place ground textures first (shadows must sit above them).
- **Sound zones** (verified in Arkenforge) — `sound(path, x, y, radius=squares, falloff=None (2×radius), volume=1.0,
  level=0|[levels], hours=None|(from, to))`. Find presets with `find.py <terms> --kind sound`
  (Arkencore ships ~970). Sounds are per level: like the pack maps, pass every level where
  it should be heard. Typical settings from the pack maps: torch r1.3–2.2 / falloff 2–6 at
  volume 0.6; fireplace or campfire r3–4 / f5–8; creek: several small zones (r1.5–2, f4)
  strung along the water, or r8/f10 for a wide one; forest ambience: 2–6 big overlapping
  zones (r5–13, f10–22), often quiet (0.2–0.3) under the louder local sounds; tavern
  room r5–8 at ~0.6.
- `curve(path, waypoints, width=squares, blocks=None, terrain=None, level=0, smooth=True,
  keepout=None)`. **One object per path, river, cliff, wall run** — never a chain of straight
  segments (users have to merge those by hand). Catmull-Rom through the waypoints, stored
  the way Arkenforge stores a drawn curve (25 samples per span). Give 4–10 irregular
  waypoints; the curve does the smoothing. `smooth=False` = sharp-cornered polyline (pens,
  fort walls). Split only where something must interrupt it (a gate gap).
- `line(path, x0, y0, x1, y1, ...)` — a single straight run: bridges, short wall pieces.
- Walls/palisades/fences default to blocking light+vision+movement on the object layer;
  roads, rivers, cliffs, bridges go on the terrain layer. `blocks=[...]` overrides.
- **Bridges follow the path, not the grid — and the path is straight under the bridge.**
  A bridge is a straight line brush; a curving path pokes out from under it. Before
  drawing the path: `for c in afmap.crossings(path_waypoints, stream_points)` (iterate
  last-first), compute the bridge half-length
  `(water_width/2 + 1) / max(0.35, |sin(c[1])|)`, then
  `path_waypoints = afmap.straight_through(path_waypoints, c, half)` — the path now runs
  dead straight across the water — and lay the bridge with `line()` from
  `centre - half*dir` to `centre + half*dir`, slightly wider than the path. Draw the path
  first, the bridge after (bridge on top). See `examples/goblin-camp/build.py` section 2.
- `scatter(...)` — Poisson-disc spacing + clumping, and every object gets its own variant,
  size (±jitter), rotation, mirror, hue/saturation/brightness. Use it for trees, rocks,
  bushes, clutter — never hand-place rows of identical copies.
- **Keepouts — no trees growing out of tents.** Every `place()` registers its footprint
  and every `curve()`/`line()` road, river or wall registers its corridor; `scatter()`
  refuses spots that touch any of them. So place structures, paths and water FIRST and
  scatter vegetation AFTER. For hand-placement loops use `m.is_clear(x, y, radius)`.
  `place(..., keepout=0)` for flat things that may be overlapped (rugs, decals);
  `scatter(..., solid=True)` when later scatters must avoid this one too.
- Keep features that people stand around (fires, totems, wells) **beside** path junctions,
  not on them — paths lead to them.

## Rules that are easy to get wrong

- **Layering = placement order.** Within a layer, later = drawn on top (`_sortingOrder`).
  Order a build: ground → water/roads/cliff lines → floor clutter → structures → props →
  walls/palisades → doors → tree canopies last. Ground, roads and blur live on the
  **terrain layer** (below the grid); everything else on the object layer, which is always
  above terrain.
- **Asset kind comes from its folder**: anything under `Lines/` must go through `line()`,
  anything under `Textures/` through `ground()`, even if `_tileType` says otherwise.
- **Doors** are objects; use a blocking door (e.g. Essentials "Door (wood)") in a gap left
  in the wall, `toggleable=True` (opens with a click — confirmed). Rotation is degrees.
- **Animated assets** (swaying trees and bushes, animals, fires): `place()`/`scatter()` copy
  the asset's frame count and speed from the catalog (`anim` in its record) and stagger
  each tile's start frame, as Arkenforge's own maps do; a shadow sways with its tree. Verified in
  Arkenforge (fixture 10). Use the Essentials `Trees/Animated` trees and `Bush (thick)`
  for living woods. Skip `kind == "animated"` assets with no `anim`
  (animated water/lava textures, overlays): they store their frames differently.
- **Room labels and links** (verified in Arkenforge): `label(text, x, y, link=None, scale=2.0, hidden=True, level=0)`
  places a text label (cloned from `templates/text-link.rwmap`). `link` is any URL, opened when
  the label is double-clicked in Arkenforge; `afmap.obsidian_link(note_path)` builds the
  `obsidian://open?vault=...&file=...` URL from a note on disk (the vault is the folder holding
  `.obsidian/`). Number labels to match the rooms or areas they mark and link each to its note,
  as GM-prepped maps commonly do. Labels are hidden from players by default.
  Ask which vault folder holds the room notes; never guess a note that doesn't exist.
- **Tokens** are ordinary objects from `Encyclopedia/Tokens` (pack portraits, or the user's own
  under `MyAssets/Media/Encyclopedia/Tokens/<campaign>`); there is no separate token list.
  Place them last: `place(tok, x, y, size=1 (Medium) / 2 (Large), drop_shadow=False,
  light=False, blocks=[], keepout=0)`. To tell groups apart, sit each on a coloured ring placed
  just before it (DPS Objects `1a-10foot-<colour>-circle-digObject`, size x1.22); a whole-token
  `tint=` reads poorly on art that is already coloured. Use a named NPC's own token when the
  campaign has one. Numbers and placement are the user's call: propose, then place.
- **Time of day**: `_timeOfDay = hours/24`. Arkenforge's day runs early — evening glow ≈
  16:30–17:30, 19:00 already reads as midnight. Noon = 12.
- **Levels**: just pass `level=`; each level gets its own fog data automatically. Use
  `blur()` on the upper level to soften what's below (cliffs, balconies).
- **Never edit or overwrite the user's own maps.** Only write into the Generated folder.

## What Arkenforge's own maps do (see `reference/pack-map-norms.md`)

- **Density.** Outdoor maps carry 0.22–0.41 objects per square on the object layer, interiors
  0.4–1.1. A 60×60 outdoor map therefore wants ~800–1500 objects, not ~650.
- **Edges are walls of vegetation.** Forest maps frame the play area with 200–400 overlapping
  bushes ("Bush (thick)", 1–2 squares) and big trees, each with a shadow, so the map ends in
  a soft dark mass rather than a cut-off texture. Invisible blocking lines ("Barrier", a
  Master's Toolkit tool) stop tokens walking into that mass.
- **Sound everywhere.** 7–66 sound zones per map: fires, torches, water, wind, the room's mood.
- **Variety is subtle.** 50–85% of objects recoloured, but by a typical 0.02–0.06 from 0.5;
  most rotated; mirrored rarely.
- **Upper levels repeat what should still show.** Trees and sound zones are duplicated onto
  level 1 and 2 so a balcony or roof view still has canopy and sound around it; roofs are
  line brushes or ground on the upper level.
- **Interiors:** walls are thin line brushes (~0.2 squares); every torch or candle carries a
  light (radius ~2.2 squares, one every ~2–3 squares) plus a small torch sound.

## If Arkenforge says a map is corrupt

Read Arkenforge's `Player.log` (macOS: `~/Library/Logs/Arkenforge/MastersToolkit/Player.log`)
around "Failed to load file". "File doesn't exist!" there is a fallback after any
deserialisation error, not a missing file. The writer must stay
`nrbfw.write_bfs(r, renumber=True)` — Arkenforge rejects files whose records aren't in
BinaryFormatter's own order. To learn a new kind of object, ask the user to save a bare
map containing just that thing, compare it with `templates/` using `dump.py`, and add a
template.

## If Arkenforge changes its file format

`fixtures/` holds reference maps: `arkenforge-saved/` (written by Arkenforge itself) and
`generated/` (one feature each, written by this toolkit), plus `reference/schema.json`, a
snapshot of every class and member they use. After an Arkenforge update, or when maps stop
loading, follow `reference/FORMAT-CHANGES.md`: install the fixtures, have the user open and
re-save them in the new version, run `fixtures.py check`, and update `templates/` and the
writer from what changed.
