"""Where things live. Override any of these with environment variables.

ARKENFORGE_DATA     the ArkenforgeData folder (contains Packs/ and MyAssets/)
ARKENFORGE_MAPS_HOME where the asset catalog is kept (default ~/.arkenforge-maps)
ARKENFORGE_OUT      sub-folder of MyAssets/Maps that generated maps go into (default "Generated")
"""
import glob, os, sys

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATES = os.path.join(SKILL, "templates")


def _candidates():
    home = os.path.expanduser("~")
    yield os.path.join(home, "Library/Application Support/com.Arkenforge.ArkenforgeLauncher/ArkenforgeData")  # macOS
    for base in filter(None, (os.environ.get("APPDATA"), os.environ.get("LOCALAPPDATA"),
                              os.path.join(home, "AppData", "LocalLow"))):                         # Windows (unverified)
        yield from glob.glob(os.path.join(base, "*rkenforge*", "**", "ArkenforgeData"), recursive=True)
    yield os.path.join(home, "Documents", "Arkenforge", "ArkenforgeData")


def data_dir():
    d = os.environ.get("ARKENFORGE_DATA")
    if d: return os.path.expanduser(d)
    for c in _candidates():
        if os.path.isdir(os.path.join(c, "Packs")) or os.path.isdir(os.path.join(c, "MyAssets")):
            return c
    sys.exit("Arkenforge library not found. Set ARKENFORGE_DATA to your ArkenforgeData folder "
             "(the one holding Packs/ and MyAssets/).")


def home_dir():
    d = os.path.expanduser(os.environ.get("ARKENFORGE_MAPS_HOME", "~/.arkenforge-maps"))
    os.makedirs(d, exist_ok=True)
    return d


def catalog_file(): return os.path.join(home_dir(), "catalog.jsonl")
def maps_dir(): return os.path.join(data_dir(), "MyAssets", "Maps")
def out_dir(): return os.path.join(maps_dir(), os.environ.get("ARKENFORGE_OUT", "Generated"))
