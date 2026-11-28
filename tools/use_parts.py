"""Choose a sliced set of parts for the game.

Usage: python tools/use_parts.py assets/piou-flo/20261128-230329-1
       python tools/use_parts.py assets/raw/decor-chambre/20261129-000000-1.png   (décor)

Copies every part into assets/parts/<sheet>/, cleans the alpha (nearly
opaque pixels become fully opaque) and scales the longest side down to
256 px, which is plenty for the size the parts are drawn at.
"""
import pathlib
import sys

import numpy as np
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
MAX_SIDE = 256


def use_decor(src):
    name = src.parent.name.removeprefix("decor-")
    dst = ROOT / "assets" / "decors"
    dst.mkdir(parents=True, exist_ok=True)
    im = Image.open(src).convert("RGB")
    im.thumbnail((1536, 1536), Image.LANCZOS)
    im.save(dst / f"{name}.jpg", quality=84, optimize=True, progressive=True)
    print(f"{src.name} -> assets/decors/{name}.jpg {im.size}")


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    src = pathlib.Path(sys.argv[1]).resolve()
    if src.is_file():
        use_decor(src)
        return
    sheet = src.parent.name
    dst = ROOT / "assets" / "parts" / sheet
    dst.mkdir(parents=True, exist_ok=True)
    for f in sorted(src.glob("*.png")):
        if f.name == "preview.png":
            continue
        im = Image.open(f).convert("RGBA")
        a = np.asarray(im).copy()
        al = a[..., 3]
        al[al >= 245] = 255
        al[al <= 6] = 0
        im = Image.fromarray(a, "RGBA")
        im.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
        im.save(dst / f.name, optimize=True)
        print(f"{f.name} -> {dst.relative_to(ROOT)}/{f.name} {im.size}")


if __name__ == "__main__":
    main()
