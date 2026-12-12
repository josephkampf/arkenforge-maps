# arkenforge-maps

An agent skill (Claude Code, Codex, and other tools that read `SKILL.md` skills) that builds
**native [Arkenforge](https://arkenforge.com) Master's Toolkit maps** from your own
Arkenforge asset library.

Describe the place ("a goblin camp in a mountain valley, stream through the middle, palisade
with two gates") and the agent agrees the layout with you, picks assets from the packs you
own by looking at their thumbnails, writes a small build script, previews it, and saves a
real `.rwmap` into Arkenforge. Every tent, tree, wall, door and light is a separate library
object you can move, recolour and edit in the Toolkit afterwards; nothing is a flattened
image.

![Goblin camp example](skills/arkenforge-maps/examples/goblin-camp/preview.png)

*The example map, rendered by the toolkit's preview from asset thumbnails (60 × 60 squares).*

## What it can place

- **Objects:** any library asset, at a real-world size, with rotation, mirroring and per-object hue, saturation and brightness.
- **Lights:** radius, colour and flicker.
- **Line brushes:** walls, palisades, fences, roads, rivers, cliffs and bridges, drawn as smooth curves or sharp polylines. Walls block movement and sight.
- **Doors** that open with a click.
- **Ground:** tileable textures in layered patches.
- **Scatter:** natural-looking trees, rocks and bushes that keep clear of buildings, paths and water.
- **Map levels** with blur.
- **Lighting:** time of day, ambient colour and light intensity, plus where the map opens.
- **Sound zones:** any of your ambience presets (fire, creek, forest, tavern...), per level, with fall-off and hours.
- **Soft shadows** under trees, bushes and tents, the way Arkenforge's own maps do it.
- **Animated trees and bushes** that sway out of step with each other (animals and fires too).
- **Room labels that open your notes:** numbered labels that open an Obsidian note (or any URL) on double-click.

It also learns from the professional maps that ship with your packs: `scripts/study.py`
measures any map (density, sizes, colour variety, shadows, lights, sounds) and renders a
preview, so new maps can match them. Those maps are only read from your own install.

## Requirements

- **Arkenforge Master's Toolkit** with the asset packs you want to use. Nothing from the
  packs is copied or redistributed; maps only reference assets you already own.
- **Python 3.9+**, plus `pip install pillow` for previews and contact sheets.
- **Platform:** developed and tested on macOS. On Windows (untested), set `ARKENFORGE_DATA` to
  your `ArkenforgeData` folder (the one containing `Packs` and `MyAssets`).

## Install

**Claude Code (as a plugin):**

```
/plugin marketplace add josephkampf/arkenforge-maps
/plugin install arkenforge-maps@arkenforge-maps
```

**Codex, or Claude Code without the plugin system:**

```sh
git clone https://github.com/josephkampf/arkenforge-maps
cd arkenforge-maps && ./install.sh        # or ./install.sh codex / ./install.sh claude
```

This symlinks the skill into `~/.codex/skills`, `~/.agents/skills` and `~/.claude/skills`.
Restart the agent afterwards. In Codex, call it with `$arkenforge-maps` or let it trigger on
its own.

**claude.ai:** zip `skills/arkenforge-maps` and upload it under Settings → Capabilities → Skills.
Building maps needs a local Arkenforge install, so the desktop and CLI tools are the useful
targets.

**First run:** the agent indexes your library (`scripts/catalog.py build`, about a second), and
re-indexes it whenever you install new packs. Generated maps appear in Arkenforge's map
browser under **Generated**. Restart Arkenforge if a new map doesn't show up.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `ARKENFORGE_DATA` | macOS location, found automatically | your `ArkenforgeData` folder |
| `ARKENFORGE_OUT` | `Generated` | map-browser folder that generated maps go into |
| `ARKENFORGE_MAPS_HOME` | `~/.arkenforge-maps` | where the asset catalog is kept |

## When Arkenforge updates

The map format was worked out from files Arkenforge saves (see
[`reference/format.md`](skills/arkenforge-maps/reference/format.md)). If a new version changes
it, [`reference/FORMAT-CHANGES.md`](skills/arkenforge-maps/reference/FORMAT-CHANGES.md)
explains how to bring the toolkit up to date:
- `fixtures/` holds reference maps, saved both by Arkenforge itself and by this toolkit.
- `reference/schema.json` snapshots every class and field they use.
- `scripts/fixtures.py check` reports what a re-saved map changed.

If generated maps stop loading, please open an issue and say which Arkenforge version you're on.

## Layout

```
skills/arkenforge-maps/
  SKILL.md            instructions the agent follows
  scripts/            catalog, find, afmap (map builder), diffmap, fixtures, nrbf/nrbfw
  templates/          maps saved by Arkenforge that new tiles are cloned from
  fixtures/           reference maps for format changes
  reference/          format notes, schema snapshot, retraining procedure
  examples/           a complete map build script (goblin camp)
.claude-plugin/       Claude Code plugin + marketplace manifest
install.sh            symlink installer for Codex / Claude Code
```

## Disclaimer

This is an unofficial community tool. It is not affiliated with or endorsed by Arkenforge.
Keep backups of maps you care about. The toolkit only writes new files into the
Generated and Fixtures folders and never modifies existing maps.

## License

MIT. See [LICENSE](LICENSE).
