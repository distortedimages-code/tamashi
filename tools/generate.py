"""Generate one Tamashi sprite sheet with the OpenAI Images API.

Usage: python tools/generate.py --sheet piou-flo [--n 1] [--quality high] [--dry-run]

Reads prompts/style.md and prompts/<sheet>.json, asks for a PNG with a
transparent background and writes it to assets/raw/<sheet>/<stamp>-<i>.png,
with the exact prompt saved next to it. If the model refuses transparency,
it falls back to a flat magenta background that is keyed out afterwards.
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


def build_prompt(sheet):
    spec = json.loads((ROOT / "prompts" / f"{sheet}.json").read_text(encoding="utf-8"))
    style = (ROOT / "prompts" / "style.md").read_text(encoding="utf-8").strip()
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheet", required=True)
    ap.add_argument("--n", type=int, default=1)
    ap.add_argument("--quality", default="high")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    if not re.fullmatch(r"[a-z0-9-]+", a.sheet):
        sys.exit("Nom de planche invalide : lettres minuscules, chiffres et tirets seulement.")
    if not (ROOT / "prompts" / f"{a.sheet}.json").exists():
        sys.exit(f"Planche inconnue : prompts/{a.sheet}.json n'existe pas.")
    n = max(1, min(3, a.n))
    spec, prompt = build_prompt(a.sheet)
    size = spec.get("size", "1536x1024")

    if a.dry_run:
        print(f"[dry-run] planche={a.sheet} taille={size} n={n} qualite={a.quality}\n")
        print(prompt)
        return

    import openai
    from openai import OpenAI

    if not os.environ.get("OPENAI_API_KEY"):
        sys.exit("Le secret OPENAI_API_KEY manque dans le dépôt (Settings > Secrets and variables > Actions).")

    client = OpenAI()
    preferred = os.environ.get("IMAGE_MODEL", "").strip()
    models = ([preferred] if preferred else []) + [m for m in DEFAULT_MODELS if m != preferred]
    attempts = (
        [(m, prompt, {"background": "transparent", "quality": a.quality}, False) for m in models]
        + [(m, prompt + MAGENTA_NOTE, {"quality": a.quality}, True) for m in models]
        + [(m, prompt + MAGENTA_NOTE, {}, True) for m in models]
    )
    fatal = tuple(
        e for e in (
            getattr(openai, "AuthenticationError", None),
            getattr(openai, "PermissionDeniedError", None),
            getattr(openai, "RateLimitError", None),
        ) if e
    )

    result = None
    for model, text, extra, keyed in attempts:
        try:
            print(f"Essai : {model} {extra or ''}{' (fond magenta)' if keyed else ''}")
            result = client.images.generate(model=model, prompt=text, size=size, n=n, output_format="png", **extra)
            used = (model, text, keyed)
            break
        except fatal as e:
            sys.exit(f"Arrêt : la clé ou le crédit OpenAI pose problème ({type(e).__name__}) : {e}")
        except Exception as e:  # unsupported model, parameter or size: try the next combination
            print(f"  refusé : {type(e).__name__}: {str(e)[:300]}")
    if result is None:
        sys.exit("Aucune combinaison modèle/paramètres n'a été acceptée par l'API.")

    model, text, keyed = used
    out = ROOT / "assets" / "raw" / a.sheet
    out.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for i, d in enumerate(result.data, 1):
        path = out / f"{stamp}-{i}.png"
        path.write_bytes(base64.b64decode(d.b64_json))
        if keyed:
            key_magenta(path)
        print(f"Écrit : {path.relative_to(ROOT)}")
    (out / f"{stamp}.prompt.txt").write_text(f"model: {model}\nmagenta: {keyed}\n\n{text}\n", encoding="utf-8")


if __name__ == "__main__":
    main()
