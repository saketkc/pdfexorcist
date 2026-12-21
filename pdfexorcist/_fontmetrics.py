"""Patch oversized /FontDescriptor ascent, descent and FontBBox metrics.

Some writers (WPS Spreadsheets with Cambria) fill them from the glyph extremes in the font's
head table, so character boxes are several rows tall and engines merge neighbouring rows.
"""

import logging
import re
import struct
from functools import cache
from pathlib import Path
from typing import Any

from ._prepare import save_copy

logger = logging.getLogger(__name__)

MAX_HEIGHT = 2500  # 1000-unit glyph space; normal fonts are 1000 to 1500
MAX_ASCENT = 1800
MAX_DESCENT = 1000
MIN_HEIGHT = 400
DEFAULT_ASCENT = 900
DEFAULT_DESCENT = -250
CAP_ASCENT = 1.35  # typical Ascent / CapHeight, used without hhea
CAP_DESCENT = -0.35
_TTF_MAGICS = (b"\x00\x01\x00\x00", b"true", b"OTTO")
_NUM = re.compile(r"[+-]?\d+(?:\.\d+)?")
_XREF_REF = re.compile(r"(\d+)\s+\d+\s+R")


@cache
def _errors() -> tuple[type[Exception], ...]:
    """What a malformed font raises; MuPDF's base class is not a RuntimeError."""
    import pymupdf

    fz_error: type[Exception] = getattr(pymupdf.mupdf, "FzErrorBase", RuntimeError)
    return (fz_error, RuntimeError, ValueError, IndexError, KeyError, struct.error)


def _ttf_metrics(data: bytes) -> tuple[int, int] | None:
    """(ascent, descent) in 1000 units per em from an embedded font's head and hhea tables."""
    if len(data) < 12 or data[:4] not in _TTF_MAGICS:
        return None
    num_tables = struct.unpack_from(">H", data, 4)[0]
    if 12 + num_tables * 16 > len(data):
        return None
    tables: dict[bytes, tuple[int, int]] = {}
    for i in range(num_tables):
        off = 12 + i * 16
        tag = data[off : off + 4]
        if tag in (b"head", b"hhea"):
            tbl_off, tbl_len = struct.unpack_from(">II", data, off + 8)
            if tbl_off + tbl_len <= len(data):
                tables[tag] = (tbl_off, tbl_len)
    if b"head" not in tables or b"hhea" not in tables:
        return None
    head_off, head_len = tables[b"head"]
    hhea_off, hhea_len = tables[b"hhea"]
    if head_len < 20 or hhea_len < 10:
        return None
    upem = struct.unpack_from(">H", data, head_off + 18)[0]
    if upem == 0:
        return None
    asc, desc = struct.unpack_from(">hh", data, hhea_off + 4)
    scaled_asc = round(asc * 1000 / upem)
    scaled_desc = round(desc * 1000 / upem)
    if scaled_asc > 0 and scaled_desc <= 0 and MIN_HEIGHT <= scaled_asc - scaled_desc <= MAX_HEIGHT:
        return scaled_asc, scaled_desc
    return None


def _resolve_number(doc: Any, xref: int, key: str) -> float | None:
    """A numeric dictionary entry, direct or indirect."""
    try:
        kind, val = doc.xref_get_key(xref, key)
        if kind in ("int", "float"):
            return float(val)
        if kind == "xref":
            ref_xref = int(val.split()[0])
            return float(doc.xref_object(ref_xref).strip())
    except _errors():
        return None
    return None


def _resolve_bbox(doc: Any, xref: int) -> list[str] | None:
    """The 4 numbers of /FontBBox (direct or indirect array), or None."""
    try:
        kind, val = doc.xref_get_key(xref, "FontBBox")
        if kind == "xref":
            ref_xref = int(val.split()[0])
            val = doc.xref_object(ref_xref)
            kind = "array" if "[" in val else "null"
        if kind == "array":
            nums = _NUM.findall(val)
            if len(nums) == 4:
                return nums
    except _errors():
        return None
    return None


def _fallback_metrics(doc: Any, xref: int) -> tuple[int, int]:
    """(ascent, descent) estimated from /CapHeight, for a font without hhea."""
    cap = _resolve_number(doc, xref, "CapHeight")
    if cap is not None and 0 < cap <= 2000:
        return round(cap * CAP_ASCENT), round(cap * CAP_DESCENT)
    return DEFAULT_ASCENT, DEFAULT_DESCENT


def _read_fontfile_metrics(doc: Any, xref: int, key: str) -> tuple[int, int] | None:
    """hhea metrics from one font stream key (/FontFile2 or /FontFile3)."""
    try:
        kind, val = doc.xref_get_key(xref, key)
        if kind == "xref":
            ff_xref = int(val.split()[0])
            stream = doc.xref_stream(ff_xref)
            if stream:
                return _ttf_metrics(stream)
    except _errors():
        return None
    return None


def _read_embedded_metrics(doc: Any, xref: int) -> tuple[int, int] | None:
    """hhea metrics from /FontFile2, else an OpenType /FontFile3."""
    for key in ("FontFile2", "FontFile3"):
        if (metrics := _read_fontfile_metrics(doc, xref, key)) is not None:
            return metrics
    return None


def _page_font_xrefs(page: Any) -> list[int]:
    """Font xrefs used on page, XObjects included."""
    try:
        fonts = page.get_fonts(full=True)
    except _errors():
        return []
    return [int(entry[0]) for entry in fonts if entry and entry[0] > 0]


def _descriptor_ref(doc: Any, font_xref: int) -> int | None:
    """The /FontDescriptor xref of font_xref, or None."""
    try:
        kind, val = doc.xref_get_key(font_xref, "FontDescriptor")
        if kind == "xref":
            return int(val.split()[0])
    except _errors():
        return None
    return None


def _descendant_font_xrefs(doc: Any, font_xref: int) -> list[int]:
    """Descendant font xrefs from /DescendantFonts (inline or indirect array)."""
    try:
        dk, dv = doc.xref_get_key(font_xref, "DescendantFonts")
        if dk == "array":
            return [int(m) for m in _XREF_REF.findall(dv)]
        if dk == "xref":
            arr_xref = int(dv.split()[0])
            obj = doc.xref_object(arr_xref)
            return [int(m) for m in _XREF_REF.findall(obj)] or [arr_xref]
    except _errors():
        return []
    return []


def _font_descriptor_xrefs(doc: Any) -> set[int]:
    """The /FontDescriptor xrefs of every font in doc."""
    font_xrefs = {fx for page in doc for fx in _page_font_xrefs(page)}
    descriptors: set[int] = set()
    for fx in font_xrefs:
        if (desc := _descriptor_ref(doc, fx)) is not None:
            descriptors.add(desc)
        for desc_fx in _descendant_font_xrefs(doc, fx):
            if (desc := _descriptor_ref(doc, desc_fx)) is not None:
                descriptors.add(desc)
    return descriptors


def _patch_descriptor(doc: Any, xref: int) -> bool:
    """Repair one /FontDescriptor if its metrics are malformed; True when changed."""
    try:
        if doc.xref_get_key(xref, "Type")[1] != "/FontDescriptor":
            return False
    except _errors():
        return False

    asc = _resolve_number(doc, xref, "Ascent")
    desc = _resolve_number(doc, xref, "Descent")
    bbox_nums = _resolve_bbox(doc, xref)

    bad_asc = asc is not None and abs(asc) > MAX_ASCENT
    bad_desc = desc is not None and (desc > 0 or abs(desc) > MAX_DESCENT)
    bad_span = asc is not None and desc is not None and asc - desc > MAX_HEIGHT
    bad_bbox = bbox_nums is not None and float(bbox_nums[3]) - float(bbox_nums[1]) > MAX_HEIGHT
    if not (bad_asc or bad_desc or bad_span or bad_bbox):
        return False

    new_asc, new_desc = _read_embedded_metrics(doc, xref) or _fallback_metrics(doc, xref)
    try:
        doc.xref_set_key(xref, "Ascent", str(new_asc))
        doc.xref_set_key(xref, "Descent", str(new_desc))
        if bbox_nums is not None:
            doc.xref_set_key(
                xref, "FontBBox", f"[{bbox_nums[0]} {new_desc} {bbox_nums[2]} {new_asc}]"
            )
    except _errors():
        return False
    return True


def fix_font_metrics(pdf: Path, out_dir: Path) -> Path:
    """Copy of pdf with malformed or oversized font metrics repaired, or pdf itself.

    Values come from the embedded font's hhea table, else from CapHeight.
    """
    import pymupdf

    with pymupdf.open(pdf) as doc:
        descriptors = _font_descriptor_xrefs(doc)
        fixed = sum(_patch_descriptor(doc, xref) for xref in descriptors)
        if not fixed:
            return pdf
        logger.info("%d oversized font descriptor(s) repaired from font metrics", fixed)
        return save_copy(doc, out_dir, pdf.name)
