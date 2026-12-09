# -*- coding: utf-8 -*-
"""Assemble captured page PNGs into a single PDF.

Prefers ``img2pdf`` (embeds the PNGs losslessly without decoding them, so
memory stays flat even for books with hundreds of 300-DPI pages) and falls
back to Pillow when img2pdf is not installed.
"""

from __future__ import annotations

import logging
import os

LOG = logging.getLogger('taghche')


def build_pdf(image_paths: list[str], output_path: str, dpi: int = 300) -> str:
    """Write ``output_path`` from the ordered page images. Returns the path."""
    if not image_paths:
        raise ValueError('no pages were captured; nothing to write')
    missing = [path for path in image_paths if not os.path.isfile(path)]
    if missing:
        raise FileNotFoundError(
            f'{len(missing)} page image(s) missing, first: {missing[0]}')

    try:
        import img2pdf
    except ImportError:
        img2pdf = None

    if img2pdf is not None:
        # The PNGs carry a 300-DPI pHYs chunk; img2pdf honours it.
        with open(output_path, 'wb') as handle:
            handle.write(img2pdf.convert(image_paths))
        LOG.info('wrote PDF via img2pdf: %s', output_path)
        return output_path

    LOG.warning('img2pdf not installed; falling back to Pillow (uses more memory)')
    from PIL import Image

    images = [Image.open(path) for path in image_paths]
    try:
        images[0].save(
            output_path,
            save_all=True,
            append_images=images[1:],
            resolution=float(dpi),
        )
    finally:
        for image in images:
            image.close()
    return output_path
