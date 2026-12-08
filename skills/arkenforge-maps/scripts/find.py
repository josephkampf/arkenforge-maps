#!/usr/bin/env python3
"""Search the Arkenforge asset catalog (build it first with catalog.py build).

  find.py hut thatch                       # every term must match name/folder/pack
  find.py palisade --kind line
  find.py rock --pack "The Wild" --limit 40
  find.py campfire --sheet /tmp/fires.png  # contact sheet of thumbnails (needs Pillow)
  find.py --folders                        # browse: asset counts per folder
  find.py tree --json                      # machine-readable records

Hidden items / Quick Import pieces (fragments of prebuilt scenes) are left out
unless --hidden is given. Sizes are in 5-ft grid squares (1 square = 2.56 units).
"""
import argparse, json, os, re, sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paths
CAT = paths.catalog_file()
DATA = paths.data_dir()


def load():
    if not os.path.exists(CAT):
        sys.exit("no catalog yet: run  python3 -I catalog.py build")
    return [r for r in map(json.loads, open(CAT)) if not r.get("skip") and not r.get("error")]


def thumb_png(rel):
    """The .rwmeta embeds the thumbnail as a raw PNG; slice it out by signature."""
    b = open(os.path.join(DATA, rel), "rb").read()
    i = b.find(b"\x89PNG\r\n\x1a\n")
    j = b.find(b"IEND", i)
    return b[i:j + 8] if i >= 0 and j > 0 else None


def sheet(recs, out, cell=160, cols=8):
    from io import BytesIO
    from PIL import Image, ImageDraw, ImageFont
    rows = (len(recs) + cols - 1) // cols
    lab = 34
    img = Image.new("RGB", (cols * cell, rows * (cell + lab)), (40, 40, 44))
    d = ImageDraw.Draw(img)
    try: f = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 11)
    except Exception: f = ImageFont.load_default()
    checker = Image.new("RGB", (cell - 8, cell - 8), (70, 70, 74))
    cd = ImageDraw.Draw(checker)
    for y in range(0, cell, 12):
        for x in range(0, cell, 12):
            if (x + y) // 12 % 2: cd.rectangle([x, y, x + 11, y + 11], fill=(86, 86, 90))
    for k, r in enumerate(recs):
        x0, y0 = (k % cols) * cell, (k // cols) * (cell + lab)
        img.paste(checker, (x0 + 4, y0 + 4))
        png = thumb_png(r["path"])
        if png:
            t = Image.open(BytesIO(png)).convert("RGBA")
            t.thumbnail((cell - 12, cell - 12))
            img.paste(t, (x0 + (cell - t.width) // 2, y0 + (cell - t.height) // 2), t)
        sq = r.get("squares")
        d.text((x0 + 4, y0 + cell + 1), f"{k + 1}. {r['name']}"[:26], fill=(235, 235, 235), font=f)
        d.text((x0 + 4, y0 + cell + 16), (f"{sq[0]:g}x{sq[1]:g} sq " if sq else "") + r["pack"][:16],
               fill=(160, 170, 180), font=f)
    img.save(out)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("terms", nargs="*")
    ap.add_argument("--kind", choices=["object", "line", "texture", "animated", "sound"])
    ap.add_argument("--pack")
    ap.add_argument("--hidden", action="store_true")
    ap.add_argument("--lit", action="store_true", help="only assets with a built-in light")
    ap.add_argument("--limit", type=int, default=30)
    ap.add_argument("--sheet", help="write a thumbnail contact sheet PNG here")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--folders", action="store_true")
    a = ap.parse_args()

    recs = load()
    terms = [t.lower() for t in a.terms]
    # a term matches at the start of a word ("hut" finds "Hut base", not "Shutter")
    pats = [re.compile(r"(?<![a-z])" + re.escape(t)) for t in terms]
    def hit(r):
        if r.get("hidden") and not a.hidden: return False
        if a.kind and r.get("kind") != a.kind: return False
        if a.pack and a.pack.lower() not in r["pack"].lower(): return False
        if a.lit and "light" not in r: return False
        hay = f"{r['name']} {r.get('folder', '')} {r['pack']}".lower()
        return all(p.search(hay) for p in pats)
    found = [r for r in recs if hit(r)]
    # name matches first, then folder matches
    found.sort(key=lambda r: (-sum(bool(p.search(r["name"].lower())) for p in pats), r["pack"], r["folder"], r["name"]))

    if a.folders:
        for k, n in sorted(Counter(f"{r['pack']}  /  {r['folder']}" for r in found).items()):
            print(f"{n:5}  {k}")
        return
    total = len(found)
    found = found[:a.limit]
    if a.json:
        for r in found: print(json.dumps(r))
    else:
        for i, r in enumerate(found, 1):
            sq = r.get("squares")
            extra = []
            if "light" in r: extra.append(f"light r{r['light']['radius']}")
            if "blocks" in r: extra.append("blocks " + ",".join(r["blocks"]))
            print(f"{i:3}. {r['name']:<40} {(f'{sq[0]:g}x{sq[1]:g}sq' if sq else ''):>11}  "
                  f"{r['kind']:<8} {r['pack']} / {r['folder']}  {' '.join(extra)}")
        print(f"-- {total} match{'es' if total != 1 else ''}" + (f", showing {len(found)}" if total > len(found) else ""))
    if a.sheet:
        print("sheet:", sheet(found, a.sheet))


if __name__ == "__main__":
    main()
