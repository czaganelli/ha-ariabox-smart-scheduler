#!/usr/bin/env python3
"""Build HA 2026.3+ theme-aware PNGs from the existing scheduler Ariabox logo."""

from pathlib import Path

from PIL import Image

BRAND = Path(__file__).resolve().parents[1] / "custom_components" / "ariabox_scheduler" / "brand"
SOURCE = BRAND / "source-logo.png"
SIZE = 256

if not SOURCE.exists():
    SOURCE.write_bytes((BRAND / "logo.png").read_bytes())

with Image.open(SOURCE) as image:
    alpha = image.convert("RGBA").getchannel("A")
    bounds = alpha.getbbox()
    if not bounds:
        raise ValueError("Brand source is fully transparent")
    alpha = alpha.crop(bounds)
    factor = min(SIZE / alpha.width, SIZE / alpha.height)
    target = (
        max(1, round(alpha.width * factor)),
        max(1, round(alpha.height * factor)),
    )
    alpha = alpha.resize(target, Image.Resampling.LANCZOS)

for filename, rgb in (
    ("icon.png", (0, 0, 0)),
    ("logo.png", (0, 0, 0)),
    ("dark_icon.png", (255, 255, 255)),
    ("dark_logo.png", (255, 255, 255)),
):
    canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    colored = Image.new("RGBA", target, (*rgb, 255))
    colored.putalpha(alpha)
    canvas.alpha_composite(
        colored, ((SIZE - target[0]) // 2, (SIZE - target[1]) // 2)
    )
    output = BRAND / filename
    canvas.save(output, optimize=True)
    with Image.open(output) as verified:
        assert verified.size == (SIZE, SIZE)
        assert verified.mode == "RGBA"
        assert verified.getpixel((0, 0))[3] == 0
    print(f"Generated {output.relative_to(BRAND.parent.parent.parent)}")
