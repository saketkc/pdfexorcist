"""The PDFium engine: glyphs grouped into words by gap, then into lines."""

import ctypes
import math
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from ._bold import COPY_PT, is_copy, near, word_tolerance
from ._registry import register
from ._spaces import overprinted_spaces
from .cells import Box, _inside
from .rows import Page, group_words


@register("pdfium")
def pdfium_(pdf: Path) -> Iterator[Page]:
    """Extract PDFium glyphs grouped into words by gap, then into lines."""
    import pymupdf
    import pypdfium2 as pdfium

    with pymupdf.open(pdf) as src:  # PDFium's own MediaBox call misses an inherited box
        media = [tuple(page.mediabox) for page in src]
    doc = pdfium.PdfDocument(str(pdf))
    try:
        for i, page in enumerate(doc, start=1):
            tp = page.get_textpage()
            yield i, group_words(_pdfium_words(page, tp, media[i - 1]))
            tp.close()
            page.close()
    finally:
        doc.close()


def _pdfium_words(page: Any, tp: Any, media: Box) -> list:
    """Group PDFium glyphs into words by gap; PDFium's own text runs span empty columns."""
    import pypdfium2 as pdfium
    from pdfplumber.utils.text import WordExtractor

    rot = page.get_rotation()
    box = page.get_bbox()
    h = media[3] - media[1]
    chars: list[dict] = []
    runs: list[list[tuple]] = []  # sideways glyphs (j, x0, x1, top, bottom, text) per run
    seen: dict[tuple, list[tuple]] = {}  # (text, x, y) on a COPY_PT grid -> (x0, top, j)
    ox, oy = ctypes.c_double(), ctypes.c_double()
    char_angle = pdfium.raw.FPDFText_GetCharAngle
    for j, ch in enumerate(tp.get_text_range()):
        if ch == "\ufffe":  # PDFium's mark for a hyphen that ends a line; the others read "-"
            ch = "-"
        # tight boxes gap around "."
        left, b, r, t = tp.get_charbox(j, loose=True)
        if ch == " " and r <= left and chars and chars[-1]["upright"]:
            # a space PDFium generated (zero width) still ends a word ("841/19027" "(4.42)")
            chars.append({**chars[-1], "text": " ", "x0": chars[-1]["x1"]})
            continue
        if r <= left or not _inside(box, left, b, r, t):
            continue  # generated (zero-width) glyph, or outside the page box
        x0, top, x1, bottom = _displayed(left, h - t, r, h - b, rot, media)
        gx, gy = int(x0 // COPY_PT), int(top // COPY_PT)
        # fake bold redraws a glyph a fraction of a point off; ligature letters are neighbours
        if any(
            is_copy(kx - x0, kt - top, x1 - x0, max(bottom - top, 0.0)) and j - kj != 1
            for kx, kt, kj in near(seen, ch, gx, gy)
        ):
            continue
        seen.setdefault((ch, gx, gy), []).append((x0, top, j))
        # pdfium char angles ignore /Rotate
        angle = round(math.degrees(char_angle(tp, j)) + rot) % 360
        if angle == 0:
            chars.append(
                {
                    "text": ch,
                    "x0": x0,
                    "x1": x1,
                    "top": top,
                    "bottom": bottom,
                    "doctop": top,
                    "upright": True,
                }
            )
            continue
        # vertical runs use the baseline; glyph extents across them differ by pdfium build
        if angle in (90, 270):
            pdfium.raw.FPDFText_GetCharOrigin(tp, j, ox, oy)
            x0 = x1 = _displayed(ox.value, h - oy.value, ox.value, h - oy.value, rot, media)[0]
        glyph = (j, x0, x1, top, bottom, ch)
        if runs and runs[-1][-1][0] == j - 1:
            runs[-1].append(glyph)
        else:
            runs.append([glyph])
    stray = overprinted_spaces(chars)  # "d u c k": spaces drawn over letters
    chars = [c for c in chars if id(c) not in stray]
    tol = word_tolerance([c["bottom"] - c["top"] for c in chars if c["bottom"] > c["top"]])
    out = [
        (wd["x0"], wd["x1"], wd["bottom"], wd["text"], wd["top"])
        for wd, _ in WordExtractor(x_tolerance=tol, y_tolerance=tol).iter_extract_tuples(chars)
    ]
    for run in runs:
        _, x0s, x1s, tops, bottoms, text = zip(*run, strict=True)
        if word := "".join(text).strip():
            out.append((min(x0s), max(x1s), max(bottoms), word, min(tops)))
    return out


def _displayed(x0: float, top: float, x1: float, bottom: float, rot: int, media: Box) -> Box:
    """Turn a box by the page's rotation, to where pdfplumber puts it.

    The box comes unturned: x from the PDF origin, y down from the MediaBox height. pdfplumber
    ignores the CropBox, and adds the MediaBox corner to x and subtracts it from y after the turn.
    """
    mx0, my0, mx1, my1 = media
    h = my1 - my0
    if rot == 90:
        return h - bottom, x0 - 2 * mx0, h - top, x1 - 2 * mx0
    if rot == 180:
        return mx0 + mx1 - x1, h - bottom - 2 * my0, mx0 + mx1 - x0, h - top - 2 * my0
    if rot == 270:
        return top + 2 * my0, mx1 - mx0 - x1, bottom + 2 * my0, mx1 - mx0 - x0
    return x0, top, x1, bottom
