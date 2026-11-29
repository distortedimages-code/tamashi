"""Cut a generated sprite sheet into separate parts.

Usage:
  python tools/slice.py --latest piou-flo        # newest raw sheets of that planche
  python tools/slice.py assets/raw/piou-flo/20261128-235900-1.png

Finds every separate shape on the transparent background, merges small
pieces that sit next to each other (a highlight next to a pupil, say),
orders them row by row as asked in the prompt, crops each one and writes
assets/<sheet>/<stamp>/<name>.png plus a numbered preview.png.
"""
import argparse
import json
import pathlib
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

ROOT = pathlib.Path(__file__).resolve().parent.parent


def components(alpha, merge_px):
    mask = alpha > 24
    grown = ndimage.binary_dilation(mask, iterations=merge_px) if merge_px else mask
    labels, count = ndimage.label(grown, structure=np.ones((3, 3)))
    boxes = []
    total = mask.size
    for idx, sl in enumerate(ndimage.find_objects(labels), 1):
        if sl is None:
            continue
        part = (labels[sl] == idx) & mask[sl]
        area = int(part.sum())
        if area < total * 0.0015:
            continue
        ys, xs = np.nonzero(part)
        y0, x0 = sl[0].start + ys.min(), sl[1].start + xs.min()
        y1, x1 = sl[0].start + ys.max() + 1, sl[1].start + xs.max() + 1
        boxes.append({"label": idx, "box": (int(x0), int(y0), int(x1), int(y1)), "area": area})
    return labels, boxes


def order_rows(boxes, rows):
    if not boxes:
        return []
    cy = np.array([(b["box"][1] + b["box"][3]) / 2 for b in boxes])
    if rows and rows > 1 and len(boxes) >= rows:
        cuts = np.sort(cy)
        gaps = np.diff(cuts)
        split = np.sort(np.argsort(gaps)[-(rows - 1):])
        edges = [cuts[i] + gaps[i] / 2 for i in split]
        row_of = np.searchsorted(edges, cy)
    else:
        row_of = np.zeros(len(boxes), int)
    return sorted(boxes, key=lambda b: (int(row_of[boxes.index(b)]), (b["box"][0] + b["box"][2]) / 2))


def checker(w, h, s=16):
    bg = Image.new("RGBA", (w, h), (235, 228, 238, 255))
    d = ImageDraw.Draw(bg)
    for yy in range(0, h, s):
        for xx in range((yy // s) % 2 * s, w, 2 * s):
            d.rectangle([xx, yy, xx + s - 1, yy + s - 1], fill=(250, 246, 251, 255))
    return bg


def grid_parts(alpha, rows, cols):
    """One part per grid cell. Every separate shape goes, whole, to the cell its centre falls in,
    so a body that spills past its cell stays in one piece and pairs of fangs or freckles stay together."""
    h, w = alpha.shape
    mask = alpha > 24
    comp, count = ndimage.label(mask, structure=np.ones((3, 3)))
    labels = np.zeros_like(comp, dtype=np.int32)
    cells = {}
    min_area = mask.size * 0.00004
    for idx, sl in enumerate(ndimage.find_objects(comp), 1):
        if sl is None:
            continue
        part = comp[sl] == idx
        area = int(part.sum())
        if area < min_area:
            continue
        ys, xs = np.nonzero(part)
        cy, cx = sl[0].start + ys.mean(), sl[1].start + xs.mean()
        key = (min(rows - 1, int(cy * rows / h)), min(cols - 1, int(cx * cols / w)))
        cells.setdefault(key, []).append((idx, sl, area))
    parts = []
    for r in range(rows):
        for c in range(cols):
            members = cells.get((r, c))
            if not members:
                continue
            lab = len(parts) + 1
            x0 = y0 = 10 ** 9
            x1 = y1 = 0
            for idx, sl, area in members:
                labels[comp == idx] = lab
                y0, x0 = min(y0, sl[0].start), min(x0, sl[1].start)
                y1, x1 = max(y1, sl[0].stop), max(x1, sl[1].stop)
            parts.append({"label": lab, "box": (int(x0), int(y0), int(x1), int(y1)), "area": sum(m[2] for m in members)})
    return labels, parts


def slice_sheet(path, spec):
    im = Image.open(path).convert("RGBA")
    arr = np.asarray(im)
    if spec.get("grid"):
        labels, parts = grid_parts(arr[..., 3], spec.get("rows", 2), spec.get("cols", 4))
    else:
        labels, boxes = components(arr[..., 3], merge_px=max(4, im.width // 140))
        parts = order_rows(boxes, spec.get("rows"))
    names = spec.get("parts") or []
    if len(parts) != len(names):
        print(f"Attention : {len(parts)} morceaux trouvés, {len(names)} attendus. Noms génériques utilisés.")
        names = [f"part-{i:02d}" for i in range(1, len(parts) + 1)]
    sheet = path.parent.name
    out = ROOT / "assets" / sheet / path.stem
    out.mkdir(parents=True, exist_ok=True)
    pad = 6
    crops = []
    for name, p in zip(names, parts):
        x0, y0, x1, y1 = p["box"]
        keep = (labels == p["label"])[y0:y1, x0:x1]
        piece = arr[y0:y1, x0:x1].copy()
        piece[..., 3] = np.where(keep, piece[..., 3], 0)
        canvas = Image.new("RGBA", (x1 - x0 + 2 * pad, y1 - y0 + 2 * pad), (0, 0, 0, 0))
        canvas.paste(Image.fromarray(piece, "RGBA"), (pad, pad))
        canvas.save(out / f"{name}.png")
        crops.append((name, canvas))
    cell = 220
    cols = 4
    rows = max(1, (len(crops) + cols - 1) // cols)
    prev = checker(cols * cell, rows * (cell + 26))
    d = ImageDraw.Draw(prev)
    for i, (name, c) in enumerate(crops):
        t = c.copy()
        t.thumbnail((cell - 20, cell - 20))
        gx, gy = (i % cols) * cell, (i // cols) * (cell + 26)
        prev.alpha_composite(t, (gx + (cell - t.width) // 2, gy + (cell - t.height) // 2))
        d.text((gx + 8, gy + cell + 6), f"{i + 1}. {name}", fill=(59, 35, 64, 255))
    prev.convert("RGB").save(out / "preview.png")
    manifest = {n: {"w": c.width, "h": c.height} for n, c in crops}
    (out / "parts.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"{path.name} : {len(crops)} morceaux -> {out.relative_to(ROOT)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--latest")
    a = ap.parse_args()
    files = [pathlib.Path(f) for f in a.files]
    for sheet in [s.strip() for s in (a.latest or "").split(",") if s.strip()]:
        raw = sorted((ROOT / "assets" / "raw" / sheet).glob("*.png"))
        if not raw:
            print(f"{sheet} : aucune planche brute, rien à découper.")
            continue
        stamp = raw[-1].stem.rsplit("-", 1)[0]
        files += [f for f in raw if f.stem.rsplit("-", 1)[0] == stamp]
    for f in files:
        f = f if f.is_absolute() else (pathlib.Path.cwd() / f)
        spec_path = ROOT / "prompts" / f"{f.parent.name}.json"
        spec = json.loads(spec_path.read_text(encoding="utf-8")) if spec_path.exists() else {}
        if spec.get("slice") is False:
            print(f"{f.name} : décor, pas de découpe.")
            continue
        try:
            slice_sheet(f.resolve(), spec)
        except Exception as e:  # one bad sheet must not block the others
            print(f"{f.name} : découpe impossible ({type(e).__name__}: {e})")


if __name__ == "__main__":
    main()
