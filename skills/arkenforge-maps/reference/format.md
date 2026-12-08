# Arkenforge file format — what is known

Worked out by reading files Arkenforge itself saved (see `fixtures/arkenforge-saved/`).
Tested against Master's Toolkit on macOS, December 2026 (Unity 2021.3.45f2 player).
Nothing here comes from Arkenforge's source code.

## Containers

- Every Arkenforge file (`.rwmap`, `.rwmeta`, asset `.rwfile`) is a .NET **BinaryFormatter**
  (MS-NRBF) stream. `scripts/nrbf.py` reads it; `scripts/nrbfw.py` writes it.
- **Record order matters.** Arkenforge's loader only accepts streams in BinaryFormatter's
  own order: the root object, then every referenced object in FIFO order of first
  reference. Object ids are numbered in encounter order; library records share that
  counter; value types get the negated number. A valid object graph written in any other
  order is reported as "corrupt". `nrbfw.write_bfs(r, renumber=True)` does this; all
  reference maps round-trip byte-identical through it.
- Asset = `X.rwmeta` (`ArkenTileMeta`: thumbnail PNG, `_thumbnailScale`, `_variations`
  presets with default lighting/blocking) + `X.rwfile` (thumbnail, then full image).
  Full image size = thumbnail size / `_thumbnailScale`.
- A map is `X.rwmap` (`ArkenMapUpgrade`) + `X.rwmeta` (name + JPEG thumbnail). Maps embed
  **no art**: each tile points at a library asset by `_tilePath`
  (`Packs/<Pack>/Media/Cartographer/...rwmeta` or `MyAssets/...`).
- Dates are Windows FILETIME numbers stored as strings.

## Units

- 100 px = 1 map unit; **1 grid square = 2.56 units**. Map y is UP; positions are centres.
- `spriteWidth` = the image's longer side in px; `spriteRatio` = width / height.
- Ground (tileable) and blur quads are 32 px: scale 8 per square.

## Tiles

| Kind | Class | Notes |
|---|---|---|
| object | `ArkenTilePresetBase` | `_scale`, `_rotation` (degrees), `_flipH/_flipV`, `_hue/_saturation/_brightness` (0..1, 0.5 = unchanged) |
| line brush | `ArkenTilePresetRepeatable` | `_points`: List of `SVector2` relative to `_position` (= bounding-box centre); `_width` in units. A curve drawn in Arkenforge is stored as ~25 samples per control span. |
| ground | `ArkenTilePresetTileable` | a rectangle on the terrain layer |
| blur | `ArkenTilePresetTileableBlur` | `_blurStrength`; `_tilePath` none, pack "MastersToolkit" |

- Subclasses repeat base fields as `ArkenTilePresetBase+<field>`; set both.
- Each tile has a unique `_uID`; the map's `_nextUID` follows the highest.
- `_tileType`: 0/8 objects, 1 lines, 2 textures, 4 animated. The library **folder** decides
  how a tile is drawn (`Lines/` → line brush, `Textures/` → tileable), not `_tileType`.
- `_blocking`: `_light/_vision/_sound/_movement`, `_toggleable` = opens/closes on click (doors).
- `_lighting`: `_hasLight`, `_lightRadius` list (units), `_lightR/G/B`, `_flicker` (+ a
  "Light Flicker" entry in `_effectsNew`).
- Animated assets (type 4) need `_noOfFrames` etc.; the toolkit does not set those yet.

## Layers and levels

- Layering = `_sortingOrder` (higher = in front) per (`_mapLevel`, `_onTerrainLayer`). The
  terrain layer is under the grid; the object layer is always above terrain.
- Multi-level maps have no map-wide switch: each tile has `_mapLevel`, and every level needs
  its own `_fogLevelDataFull` entry.

## Map-wide settings

- `_timeOfDay` = hours / 24. Arkenforge's lighting runs early: evening ≈ 16:30–17:30,
  19:00 already looks like midnight.
- `_useCustomAmbienceColour` + `_customAmbientColour`; `_useCustomLightIntensity` +
  `_customLightIntensity`.
- Start view: `_playerScreenLocation` and the "StartPoint" bookmark.
