"""Generate Tamashi sprite sheets or room backgrounds with the OpenAI Images API.

Usage: python tools/generate.py --sheets pupilles,becs [--n 1] [--quality high] [--dry-run]

For each planche, reads prompts/<style>.md and prompts/<planche>.json and
writes assets/raw/<planche>/<stamp>-<i>.png with the exact prompt next to it.
Part sheets ask for a transparent background (falling back to a flat magenta
background that is keyed out); room backgrounds ("background": "opaque") are
plain pictures. A planche that fails does not stop the others.
"""
import argparse
import base64
import json
import os
import pathlib
import re
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_MODELS = ["gpt-image-2.5-flare", "gpt-image-1.5", "gpt-image-1"]
MAGENTA_NOTE = (
    "\n\nBackground: one perfectly flat, uniform pure magenta colour (#FF00FF) filling the whole image, "
    "with no gradient, no texture and no shadow. Never use magenta or purple-pink inside the parts."
)


class Fatal(Exception):
    pass


def load_spec(sheet):
    spec = json.loads((ROOT / "prompts" / f"{sheet}.json").read_text(encoding="utf-8"))
    style_name = spec.get("style", "style")
    if not re.fullmatch(r"[a-z0-9-]+", style_name):
        raise ValueError(f"style invalide dans {sheet}.json")
    style = (ROOT / "prompts" / f"{style_name}.md").read_text(encoding="utf-8").strip()
    return spec, spec["prompt"].strip() + "\n\n" + style


def key_magenta(path):
    """Turn a flat magenta background into transparency, softening the edges."""
    import numpy as np
    from PIL import Image

    im = np.asarray(Image.open(path).convert("RGBA")).astype(np.float32)
    r, g, b = im[..., 0], im[..., 1], im[..., 2]
    dist = np.sqrt((r - 255) ** 2 + g ** 2 + (b - 255) ** 2)
    alpha = np.clip((dist - 60) / 90, 0, 1)
    spill = (1 - alpha) * 0.85
    im[..., 0] = r - (r - g) * spill * (r > g)
    im[..., 2] = b - (b - g) * spill * (b > g)
    im[..., 3] = alpha * 255
    Image.fromarray(im.astype(np.uint8), "RGBA").save(path)


def generate_one(client, openai, sheet, n, quality):
    spec, prompt = load_spec(sheet)
    size = spec.get("size", "1536x1024")
    opaque = spec.get("background") == "opaque"
    preferred = os.environ.get("IMAGE_MODEL", "").strip()
    models = ([preferred] if preferred else []) + [m for m in DEFAULT_MODELS if m != preferred]
    if opaque:
        attempts = [(m, prompt, {"quality": quality}, False) for m in models] + [(m, prompt, {}, False) for m in models]
    else:
        attempts = (
            [(m, prompt, {"background": "transparent", "quality": quality}, False) for m in models]
            + [(m, prompt + MAGENTA_NOTE, {"quality": quality}, True) for m in models]
            + [(m, prompt + MAGENTA_NOTE, {}, True) for m in models]
        )
    fatal = tuple(e for e in (getattr(openai, "AuthenticationError", None), getattr(openai, "PermissionDeniedError", None), getattr(openai, "RateLimitError", None)) if e)
    for model, text, extra, keyed in attempts:
        try:
            print(f"  essai : {model} {extra or ''}{' (fond magenta)' if keyed else ''}")
            result = client.images.generate(model=model, prompt=text, size=size, n=n, output_format="png", **extra)
        except fatal as e:
            raise Fatal(f"la clé ou le crédit OpenAI pose problème ({type(e).__name__}) : {e}")
        except Exception as e:
            print(f"  refusé : {type(e).__name__}: {str(e)[:300]}")
            continue
        out = ROOT / "assets" / "raw" / sheet
        out.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        for i, d in enumerate(result.data, 1):
            path = out / f"{stamp}-{i}.png"
            path.write_bytes(base64.b64decode(d.b64_json))
            if keyed:
                key_magenta(path)
            print(f"  écrit : {path.relative_to(ROOT)}")
        (out / f"{stamp}.prompt.txt").write_text(f"model: {model}\nmagenta: {keyed}\n\n{text}\n", encoding="utf-8")
        return True
    print("  aucune combinaison modèle/paramètres acceptée")
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheets", "--sheet", dest="sheets", required=True)
    ap.add_argument("--n", type=int, default=1)
    ap.add_argument("--quality", default="high")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    sheets = [s.strip() for s in a.sheets.split(",") if s.strip()]
    for s in sheets:
        if not re.fullmatch(r"[a-z0-9-]+", s):
            sys.exit(f"Nom de planche invalide : {s!r} (lettres minuscules, chiffres et tirets).")
        if not (ROOT / "prompts" / f"{s}.json").exists():
            sys.exit(f"Planche inconnue : prompts/{s}.json n'existe pas.")
    n = max(1, min(3, a.n))

    if a.dry_run:
        for s in sheets:
            spec, prompt = load_spec(s)
            print(f"[dry-run] {s} taille={spec.get('size', '1536x1024')} fond={spec.get('background', 'transparent')} n={n}\n{prompt}\n")
        return

    import openai
    from openai import OpenAI

    if not os.environ.get("OPENAI_API_KEY"):
        sys.exit("Le secret OPENAI_API_KEY manque dans le dépôt (Settings > Secrets and variables > Actions).")
    client = OpenAI()
    ok, failed = [], []
    for s in sheets:
        print(f"Planche {s}")
        try:
            (ok if generate_one(client, openai, s, n, a.quality) else failed).append(s)
        except Fatal as e:
            sys.exit(f"Arrêt : {e}")
    print(f"\nRéussies : {', '.join(ok) or 'aucune'}")
    if failed:
        print(f"Échouées : {', '.join(failed)}")
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
