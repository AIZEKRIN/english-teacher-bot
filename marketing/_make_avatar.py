"""One-off generator: renders marketing/logo.svg design to marketing/logo.png (512x512).

Kept out of the project dependencies on purpose (Pillow is only needed to
regenerate the avatar; the SVG remains the source of truth).
"""

from __future__ import annotations

import os

from PIL import Image, ImageDraw, ImageFont

SIZE = 512
BG_TOP = (0x6C, 0x5C, 0xE7)  # #6C5CE7
BG_BOTTOM = (0x48, 0x34, 0xD4)  # #4834D4
WHITE = (255, 255, 255, 255)
VIOLET = (0x6C, 0x5C, 0xE7, 255)


def diagonal_gradient(size: int) -> Image.Image:
    img = Image.new("RGBA", (size, size))
    px = img.load()
    denom = 2 * (size - 1)
    for y in range(size):
        for x in range(size):
            t = (x + y) / denom
            r = round(BG_TOP[0] + (BG_BOTTOM[0] - BG_TOP[0]) * t)
            g = round(BG_TOP[1] + (BG_BOTTOM[1] - BG_TOP[1]) * t)
            b = round(BG_TOP[2] + (BG_BOTTOM[2] - BG_TOP[2]) * t)
            px[x, y] = (r, g, b, 255)
    return img


def rounded_mask(size: int, radius: int) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=255)
    return mask


def find_font() -> str:
    for name in ("arialbd.ttf", "segoeuib.ttf", "arial.ttf"):
        path = os.path.join(r"C:\Windows\Fonts", name)
        if os.path.exists(path):
            return path
    raise SystemExit("Bold font not found in C:\\Windows\\Fonts")


def main() -> None:
    base = diagonal_gradient(SIZE)
    base.putalpha(rounded_mask(SIZE, 116))

    canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    canvas.alpha_composite(base)

    draw = ImageDraw.Draw(canvas)
    # Speech bubble + tail
    draw.rounded_rectangle([88, 132, 88 + 336, 132 + 200], radius=56, fill=WHITE)
    draw.polygon([(168, 330), (150, 398), (232, 330)], fill=WHITE)

    # Monogram "EN" (SVG: y=278, dominant-baseline=middle)
    font = ImageFont.truetype(find_font(), 150)
    draw.text((256, 278), "EN", font=font, fill=VIOLET, anchor="mm")

    # Amber accent dot
    draw.ellipse([392 - 34, 120 - 34, 392 + 34, 120 + 34], fill=(0xFF, 0xB0, 0x20, 255))

    out = os.path.join(os.path.dirname(__file__), "logo.png")
    canvas.save(out, "PNG")
    print("saved", out, canvas.size)


if __name__ == "__main__":
    main()
