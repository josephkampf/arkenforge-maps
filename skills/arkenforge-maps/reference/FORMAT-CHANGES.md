# Retraining the writer after an Arkenforge format change

Arkenforge has to keep loading older maps for a while after any format change, so the
usual symptom is not "nothing loads" but "maps load, and maps Arkenforge saves look
different". This kit tells you exactly what changed.

What is kept for this:
- `fixtures/arkenforge-saved/` — maps saved by Arkenforge itself: an empty map, a single
  campfire, walls, line brushes, ground, two levels with blur, time of day, and a large
  hand-edited camp (curved lines).
- `fixtures/generated/` — maps written by this toolkit, one feature each (objects, lights,
  walls and doors, curves and bridges, ground layers, levels and blur, time and ambience,
  scatter). They use the Essentials and Arkencore packs.
- `reference/schema.json` — every class, member and member type those files use.
- `templates/` — the maps every new tile is cloned from (copies of four saved fixtures).

## Steps

1. **Install the fixtures into Arkenforge**
   `python3 -I scripts/fixtures.py install` → copies them to `MyAssets/Maps/Fixtures/`.
2. **Open each fixture in the new Arkenforge.** Note any that fail to load: that is an
   old-format reading problem in Arkenforge itself (report it to them), or one of the
   generated files relied on something the new loader rejects.
3. **Re-save each one** from Arkenforge (same name, same folder). Arkenforge rewrites
   them in its current format.
4. **Check them:** `python3 -I scripts/fixtures.py check`
   - `OK` — readable, round-trips byte-identical, same classes as before.
   - `CHANGED` — lists new classes and added/removed members per class.
   - `ROUNDTRIP-DIFF` — same schema but the writer does not reproduce the bytes; compare with
     `scripts/dump.py` (old copy in `fixtures/`, new copy in `MyAssets/Maps/Fixtures/`).
   - `UNREADABLE` — the container changed; start in `scripts/nrbf.py`.
5. **Update the toolkit**
   - Copy the re-saved maps that back the templates over `templates/`:
     Map with Fire → `campfire.rwmap/.rwmeta`, Line Brush Test → `line.rwmap`,
     Ground Test → `ground.rwmap`, Level Test → `blur.rwmap`.
   - For each new or changed member, decide whether `afmap.py` must set it (most new
     members keep the template's default and need nothing).
   - Copy all re-saved maps into `fixtures/arkenforge-saved/` (keep the old ones in git
     history), then `fixtures.py build` and `fixtures.py schema`.
6. **Prove it:** `fixtures.py install` again, open every generated fixture in Arkenforge,
   and update `reference/format.md` with what changed and the Arkenforge version.
