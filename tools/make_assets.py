#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generate favicon sizes and a logo contact sheet from the official logo.

Source of truth: assets/nix-logo-black.png / nix-logo-white.png
(2048x2048, transparent), adopted from Nox-01-Logos.zip
(SHA-256 32ffe76a3bcb15bd15cc91c2a46a9726a40fd709b4b90606a37313fe1754473d).

Outputs (into assets/): favicon-16.png, favicon-32.png, favicon-48.png,
apple-touch-icon.png (180), icon-192.png, icon-512.png, favicon.ico
(16/32/48). Downscaling is PIL LANCZOS from the 2048 master; output is
deterministic for a given Pillow version. Requires Pillow.

Usage: python3 tools/make_assets.py [--contact-sheet PATH]
"""
import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
SIZES = [(16, "favicon-16.png"), (32, "favicon-32.png"),
         (48, "favicon-48.png"), (180, "apple-touch-icon.png"),
         (192, "icon-192.png"), (512, "icon-512.png")]


def scaled(master, size):
    return master.resize((size, size), Image.LANCZOS)


def font(size, bold=False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    for base in ("/usr/share/fonts/truetype/dejavu", "/usr/share/fonts"):
        path = Path(base) / name
        if path.is_file():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def contact_sheet(black, white, out):
    W, H = 1720, 1180
    sheet = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(sheet)
    d.text((48, 36), "Nox logo — actual pixel sizes (black on white)",
           fill="black", font=font(34, bold=True))
    x, y = 48, 120
    for size in (256, 128, 64, 48, 32, 16):
        img = scaled(black, size)
        sheet.paste(img, (x, y + (256 - size)), img)
        d.text((x, y + 272), f"{size}px", fill="black", font=font(24))
        x += size + 56
    d.text((48, 470), "Small sizes magnified (nearest neighbour, no smoothing)",
           fill="black", font=font(30, bold=True))
    x = 48
    for size in (16, 32, 48):
        zoom = scaled(black, size).resize((size * 6, size * 6),
                                           Image.NEAREST)
        sheet.paste(zoom, (x, 540), zoom)
        d.rectangle([x, 540, x + size * 6 - 1, 540 + size * 6 - 1],
                    outline="#cccccc")
        d.text((x, 540 + size * 6 + 12), f"{size}px x6",
               fill="black", font=font(24))
        x += size * 6 + 64
    d.rectangle([0, 920, W, H], fill="black")
    d.text((48, 944), "White variant on black, actual sizes",
           fill="white", font=font(30, bold=True))
    x = 48
    for size in (128, 64, 32, 16):
        img = scaled(white, size)
        sheet.paste(img, (x, 1000 + (128 - size)), img)
        d.text((x, 1140), f"{size}px", fill="white", font=font(22))
        x += size + 72
    sheet.save(out)
    print(f"wrote {out}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contact-sheet", type=Path,
                        help="also write a sizes contact sheet PNG here")
    args = parser.parse_args()
    black = Image.open(ASSETS / "nix-logo-black.png").convert("RGBA")
    white = Image.open(ASSETS / "nix-logo-white.png").convert("RGBA")
    assert black.size == (2048, 2048), black.size
    for size, name in SIZES:
        scaled(black, size).save(ASSETS / name)
        print(f"wrote assets/{name} ({size}x{size})")
    scaled(black, 48).save(
        ASSETS / "favicon.ico", format="ICO",
        sizes=[(16, 16), (32, 32), (48, 48)])
    print("wrote assets/favicon.ico (16/32/48)")
    if args.contact_sheet:
        contact_sheet(black, white, args.contact_sheet)


if __name__ == "__main__":
    main()
