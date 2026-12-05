#!/usr/bin/env python3
"""OPTIONAL: generate extra free AI images (e.g. ingredient flat-lay, a cooking-step shot) for a reel.

Uses Pollinations.ai (open source: github.com/pollinations/pollinations) - free, no API key, no signup.
If the service is unreachable, this exits with code 2 and the reel is rendered from the user's photo alone,
which is the default and always works.

  python gen_images.py --out-dir reels/tuscan-chicken \
      --prompt "overhead flat lay of raw chicken breasts, garlic, cream, parmesan, spinach on a wooden board" \
      --prompt "close-up of chicken searing in a cast iron pan, golden crust, steam"
Prints the saved file names (step1.jpg, step2.jpg, ...) to add to the spec's "images" list.
"""
import argparse
import sys
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://image.pollinations.ai/prompt/"
STYLE = ", professional food photography, natural window light, shallow depth of field, appetizing, 4k, vertical"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--prompt", action="append", required=True)
    ap.add_argument("--prefix", default="step")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    saved = []
    for i, p in enumerate(args.prompt, 1):
        q = urllib.parse.quote(p + STYLE)
        url = f"{BASE}{q}?width=1080&height=1920&nologo=true&seed={args.seed + i}"
        dest = out / f"{args.prefix}{i}.jpg"
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                data = r.read()
            if len(data) < 5000:
                raise ValueError("response too small")
            dest.write_bytes(data)
            saved.append(dest.name)
            print(f"saved {dest}")
        except Exception as e:  # noqa: BLE001
            print(f"image generation unavailable ({e}); render with the user's photo only", file=sys.stderr)
            sys.exit(2)
    print("add to spec images:", saved)


if __name__ == "__main__":
    main()
