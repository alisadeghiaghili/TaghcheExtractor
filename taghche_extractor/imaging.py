# -*- coding: utf-8 -*-
"""Canvas post-processing: margin crop/pad, page numbering, grayscale.

Margin semantics (deliberately explicit):

* ``original`` margins are trimmed off the captured canvas.
* ``additional`` margins are added back as white padding around the result.

So ``render`` of a canvas of size (w, h) produces an image of:

    width  = w - original.left - original.right + additional.left + additional.right
    height = h - original.top  - original.bottom + additional.top  + additional.bottom

(clamped so the crop box never goes out of the canvas bounds).
"""

from __future__ import annotations

import io
import logging
import os
from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageFont

LOG = logging.getLogger('taghche')

# Windows font search order for the page-number stamp.
_FONT_CANDIDATES = ('arial.ttf', 'tahoma.ttf', 'segoeui.ttf', 'calibri.ttf')
_PAGE_NUMBER_FONT_SIZE = 28


@dataclass(frozen=True)
class Margins:
    """Per-side margins in pixels."""

    left: int = 0
    top: int = 0
    right: int = 0
    bottom: int = 0


def _load_font(size: int = _PAGE_NUMBER_FONT_SIZE) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load a real TTF for readable page numbers; fall back to the bundled font."""
    fonts_dir = os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts')
    for name in _FONT_CANDIDATES:
        path = os.path.join(fonts_dir, name)
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                LOG.warning('found %s but could not load it; trying next font', path)
    try:
        # Pillow >= 10.1 supports a size argument for the default font.
        return ImageFont.load_default(size)
    except TypeError:  # pragma: no cover - very old Pillow
        return ImageFont.load_default()


def _draw_page_number(canvas: Image.Image, page_number: int) -> None:
    text = str(page_number)
    draw = ImageDraw.Draw(canvas)
    font = _load_font()
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    text_width, text_height = right - left, bottom - top
    x = (canvas.width - text_width) // 2
    y = canvas.height - text_height
    draw.text((x, y), text, fill=(0, 0, 0), font=font)


def render_canvas(
    png_bytes: bytes,
    *,
    original: Margins,
    additional: Margins,
    page_number: int,
) -> Image.Image:
    """Turn raw canvas PNG bytes into the final grayscale page image.

    Steps: crop the original margins, pad with the additional white margins,
    stamp the page number, then convert to grayscale (so the stamp survives).
    """
    with Image.open(io.BytesIO(png_bytes)) as source:
        source.load()
        has_alpha = source.mode in ('RGBA', 'LA', 'PA')
        rgba = source.convert('RGBA') if has_alpha else source.convert('RGB')
        width, height = rgba.size

        # Crop box: trim the original margins, then grow by the additional ones.
        x0 = max(0, original.left - additional.left)
        y0 = max(0, original.top - additional.top)
        x1 = min(width, width - original.right + additional.right)
        y1 = min(height, height - original.bottom + additional.bottom)
        cropped = rgba.crop((x0, y0, x1, y1))

    canvas = Image.new(
        'RGB',
        (cropped.width + additional.left + additional.right,
         cropped.height + additional.top + additional.bottom),
        (255, 255, 255),
    )
    position = (additional.left, additional.top)
    if has_alpha:
        canvas.paste(cropped, position, cropped)
    else:
        canvas.paste(cropped, position)

    _draw_page_number(canvas, page_number)
    return canvas.convert('L')
