"""Clean a PDF before the engines read it."""

from pathlib import Path

from ._deskew import straighten_scans
from ._fontmetrics import fix_font_metrics
from ._glyphs import decode_type3
from ._invisible import drop_invisible
from ._orient import turn_scans
from ._prepare import _pages, crop_pages, fit_page_boxes, repair_page_tree
from ._segments import merge_segments
from ._slanted import drop_slanted
from ._upright import upright_pages


def clean_pdf(pdf: Path, out_dir: Path, decode_fonts: bool = True, fit_boxes: bool = True) -> Path:
    """Rebuild a damaged page tree, redraw rules drawn in pieces whole, decode Type3 glyphs, repair
    oversized font metrics, fit page boxes, turn sideways pages upright, drop slanted and invisible
    text, turn sideways scans upright and level tilted ones; each step writes a copy under
    out_dir."""
    pdf = repair_page_tree(pdf, out_dir / "repaired")
    pdf = merge_segments(pdf, out_dir / "rules")
    if decode_fonts:
        pdf = decode_type3(pdf, out_dir / "decoded")
    pdf = fix_font_metrics(pdf, out_dir / "metrics")
    if fit_boxes:
        pdf = fit_page_boxes(pdf, out_dir / "fit")
    pdf = upright_pages(pdf, out_dir / "upright")
    pdf = drop_slanted(pdf, out_dir / "level")
    pdf = drop_invisible(pdf, out_dir / "visible")
    pdf = turn_scans(pdf, out_dir / "turned")  # after: a hidden OCR layer hides a scan
    return straighten_scans(pdf, out_dir / "level_scans")  # after: tilt is read upright


def cut(pdf: Path, pages: list[int] | None, area: tuple | None, out_dir: Path) -> Path:
    """The pages a run reads, cropped to area; a copy under out_dir when either is set."""
    pdf = _pages(pdf, pages, out_dir) if pages else pdf
    return crop_pages(pdf, out_dir / "area", area) if area else pdf


def prepare(
    pdf: Path, pages: list[int] | None, area: tuple | None, out_dir: Path, fit_boxes: bool = True
) -> Path:
    """cut, then clean_pdf: what the engines read in a run."""
    return clean_pdf(cut(pdf, pages, area, out_dir), out_dir, fit_boxes=fit_boxes)
