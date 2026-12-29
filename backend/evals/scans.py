"""Draws invoice text as a slightly tilted, noisy, compressed scan, so that reading it needs OCR."""

from __future__ import annotations

import io
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont

_FONTS = ["arial.ttf", "times.ttf", "DejaVuSans.ttf", "DejaVuSerif.ttf"]


def _font(rng: random.Random, size: int) -> ImageFont.FreeTypeFont:
    for name in rng.sample(_FONTS, len(_FONTS)):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def scan(text: str, seed: int = 0) -> bytes:
    """An A4 page at about 120 dpi, as JPEG."""
    rng = random.Random(seed)
    page = Image.new("L", (992, 1403), 250)
    draw, font, y = ImageDraw.Draw(page), _font(rng, 23), 110
    for line in text.splitlines():
        while line and draw.textlength(line, font) > 810:
            cut = line.rfind(" ", 0, int(len(line) * 810 / draw.textlength(line, font)))
            draw.text((90, y), line[:cut], 30, font)
            line, y = line[cut + 1:], y + 36
        draw.text((90, y), line, 30, font)
        y += 36
    page = page.rotate(rng.uniform(-1.2, 1.2), Image.Resampling.BICUBIC, fillcolor=250)
    noise = Image.frombytes("L", page.size, rng.randbytes(page.width * page.height))
    page = Image.blend(page, noise, 0.10).filter(ImageFilter.GaussianBlur(0.5))
    out = io.BytesIO()
    page.save(out, "JPEG", quality=60)
    return out.getvalue()
