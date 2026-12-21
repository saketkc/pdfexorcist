"""Tests for oversized /FontDescriptor metric repair (_fontmetrics.py)."""

from pathlib import Path

import pymupdf

from pdfexorcist import EXTRACTORS, doctor
from pdfexorcist._clean import clean_pdf
from pdfexorcist._fontmetrics import (
    MAX_HEIGHT,
    _font_descriptor_xrefs,
    _ttf_metrics,
    fix_font_metrics,
)

FIXTURES = Path(__file__).parent / "fixtures" / "mumbai_police_monthly"
PDF_73 = FIXTURES / "mumbai_2023_10_p1-2.pdf"
PDF_114 = FIXTURES / "mumbai_2026_10_p1-2.pdf"


def _is_font_descriptor(doc: pymupdf.Document, xref: int) -> bool:
    fz_err: type[Exception] = getattr(pymupdf.mupdf, "FzErrorBase", RuntimeError)
    try:
        return doc.xref_get_key(xref, "Type")[1] == "/FontDescriptor"
    except (fz_err, RuntimeError, ValueError):
        return False


def _font_descriptors(pdf: Path) -> dict[str, tuple[float, float, str]]:
    out: dict[str, tuple[float, float, str]] = {}
    with pymupdf.open(pdf) as doc:
        for xref in range(1, doc.xref_length()):
            if not _is_font_descriptor(doc, xref):
                continue
            name = doc.xref_get_key(xref, "FontName")[1]
            asc = float(doc.xref_get_key(xref, "Ascent")[1])
            desc = float(doc.xref_get_key(xref, "Descent")[1])
            bbox = doc.xref_get_key(xref, "FontBBox")[1]
            out[name] = (asc, desc, bbox)
    return out


def test_noop_on_normal_pdf(tmp_path: Path) -> None:
    """Normal font metrics leave the PDF as it is."""
    assert fix_font_metrics(PDF_114, tmp_path) == PDF_114
    assert list(tmp_path.iterdir()) == []


def test_ttf_metrics_invalid_inputs() -> None:
    """Truncated or non-TTF bytes give None."""
    assert _ttf_metrics(b"") is None
    assert _ttf_metrics(b"not a ttf font stream") is None
    assert _ttf_metrics(b"\x00\x01\x00\x00\x00\x05\x00\x00\x00\x00\x00\x00") is None


def test_capheight_fallback_when_fontfile2_missing(tmp_path: Path) -> None:
    """Without /FontFile2, metrics come from /CapHeight."""
    stripped = tmp_path / "stripped.pdf"
    with pymupdf.open(PDF_73) as doc:
        for xref in range(1, doc.xref_length()):
            if _is_font_descriptor(doc, xref):
                doc.xref_set_key(xref, "FontFile2", "null")
        doc.save(stripped)

    repaired = fix_font_metrics(stripped, tmp_path / "out")
    assert repaired != stripped
    fds = _font_descriptors(repaired)
    asc, desc, bbox = fds["/VPMCZV+Cambria"]
    assert asc == 899 and desc == -233
    assert asc - desc <= MAX_HEIGHT
    assert "-233" in bbox and "899" in bbox


def test_73_fontmetrics_repaired_across_all_engines(tmp_path: Path) -> None:
    """Every engine reads a repaired WPS Spreadsheets PDF row by row."""
    before = _font_descriptors(PDF_73)
    assert before["/VPMCZV+Cambria"][:2] == (3116.0, -2463.0)

    repaired = clean_pdf(PDF_73, tmp_path)
    assert repaired != PDF_73

    after = _font_descriptors(repaired)
    asc, desc, bbox = after["/VPMCZV+Cambria"]
    assert (asc, desc) == (950.0, -222.0)  # hhea (1946, -455) at 2048 units per em
    assert "-222" in bbox and "950" in bbox

    with pymupdf.open(repaired) as doc:
        heights = [
            sp["bbox"][3] - sp["bbox"][1]
            for page in doc
            for blk in page.get_text("dict")["blocks"]
            for ln in blk.get("lines", [])
            for sp in ln["spans"]
            if sp["text"].strip()
        ]
    assert max(heights) < 20.0

    engines = ["pdfplumber", "pymupdf", "pdfium"]
    if doctor.status("camelot").installed:
        engines.append("camelot")
    for eng in engines:
        by_page = {
            pno: [" ".join(t for _, t in ln) for ln in lines]
            for pno, lines in EXTRACTORS[eng](repaired)
        }
        p1 = "\n".join(by_page[1])
        p2 = "\n".join(by_page[2])
        assert "Total IPC 4,492 2,843 4,157 2,575 36,170 26,143" in p1, eng
        assert "39 36 28 27 490 482 98 499 474 95" in p2, eng
        assert "Total Rape Cases 83 61 60 43 814 771 95 807 729 90" in p2, eng
        assert "119 86 86 61 988 917 93 935 820 88" in p2, eng
        assert "Total Kidnapping Cases 123 90 86 61 998 926 93 942 825 88" in p2, eng
        assert "65 43 52 26 637 531 83 726 336 46" in p2, eng
        assert "16 8 10 5 139 114 82 25 16 64" in p2, eng
        if eng == "camelot":
            assert len(by_page[2]) == 26
        else:
            assert "1 Murder 12 11 5 3 105 100 95 113 110 97" in p1, eng
            assert "2 Att.to.C.Murder 28 26 28 27 234 230 98 212 208 98" in p1, eng


def test_dangling_fontfile2_xref_falls_back_gracefully(tmp_path: Path) -> None:
    """A dangling /FontFile2 falls back to /CapHeight."""
    broken = tmp_path / "dangling_ff2.pdf"
    with pymupdf.open(PDF_73) as doc:
        for xref in range(1, doc.xref_length()):
            if _is_font_descriptor(doc, xref):
                doc.xref_set_key(xref, "FontFile2", "99999 0 R")
        doc.save(broken)

    repaired = clean_pdf(broken, tmp_path / "out")
    assert repaired != broken
    fds = _font_descriptors(repaired)
    asc, desc, bbox = fds["/VPMCZV+Cambria"]
    assert (asc, desc) == (899.0, -233.0)
    assert asc - desc <= MAX_HEIGHT
    assert "-233" in bbox and "899" in bbox


def test_positive_descent_sign_error_repaired(tmp_path: Path) -> None:
    """A positive Descent is repaired."""
    sign_err = tmp_path / "pos_descent.pdf"
    with pymupdf.open(PDF_73) as doc:
        for xref in range(1, doc.xref_length()):
            if _is_font_descriptor(doc, xref) and (
                doc.xref_get_key(xref, "FontName")[1] == "/VPMCZV+Cambria"
            ):
                doc.xref_set_key(xref, "Ascent", "3116")
                doc.xref_set_key(xref, "Descent", "2463")
                doc.xref_set_key(xref, "FontBBox", "[-1475 2463 2868 3116]")
        doc.save(sign_err)

    repaired = fix_font_metrics(sign_err, tmp_path / "out")
    assert repaired != sign_err
    asc, desc, bbox = _font_descriptors(repaired)["/VPMCZV+Cambria"]
    assert (asc, desc) == (950.0, -222.0)
    assert "-222" in bbox and "950" in bbox


def test_type0_descendant_fonts_discovery(tmp_path: Path) -> None:
    """Fonts behind /DescendantFonts are found, inline or indirect."""
    with pymupdf.open(PDF_73) as doc:
        font_xrefs = {f[0] for page in doc for f in page.get_fonts(full=True) if f[0] > 0}
        assert font_xrefs
        assert all(doc.xref_get_key(fx, "FontDescriptor")[0] == "null" for fx in font_xrefs)

        discovered = _font_descriptor_xrefs(doc)
        expected = {x for x in range(1, doc.xref_length()) if _is_font_descriptor(doc, x)}
        assert discovered == expected

    # indirect /DescendantFonts array
    indirect = tmp_path / "indirect_desc.pdf"
    with pymupdf.open(PDF_73) as doc:
        for page in doc:
            for f in page.get_fonts(full=True):
                dk, dv = doc.xref_get_key(f[0], "DescendantFonts")
                if dk == "array":
                    arr_xref = doc.get_new_xref()
                    doc.update_object(arr_xref, dv)
                    doc.xref_set_key(f[0], "DescendantFonts", f"{arr_xref} 0 R")
        doc.save(indirect)

    repaired = fix_font_metrics(indirect, tmp_path / "out")
    assert repaired != indirect
    assert _font_descriptors(repaired)["/VPMCZV+Cambria"][:2] == (950.0, -222.0)


def test_indirect_ascent_descent_and_oversized_fontbbox(tmp_path: Path) -> None:
    """Indirect metrics and an oversized /FontBBox are repaired."""
    # indirect /Ascent and /Descent
    indirect = tmp_path / "indirect_metrics.pdf"
    with pymupdf.open(PDF_73) as doc:
        for xref in range(1, doc.xref_length()):
            if _is_font_descriptor(doc, xref) and (
                doc.xref_get_key(xref, "FontName")[1] == "/VPMCZV+Cambria"
            ):
                ax, dx = doc.get_new_xref(), doc.get_new_xref()
                doc.update_object(ax, "3116")
                doc.update_object(dx, "-2463")
                doc.xref_set_key(xref, "Ascent", f"{ax} 0 R")
                doc.xref_set_key(xref, "Descent", f"{dx} 0 R")
                doc.xref_set_key(xref, "FontBBox", "[-500 -200 1000 900]")
        doc.save(indirect)

    repaired_ind = fix_font_metrics(indirect, tmp_path / "out_ind")
    assert repaired_ind != indirect
    assert _font_descriptors(repaired_ind)["/VPMCZV+Cambria"][:2] == (950.0, -222.0)

    # only /FontBBox oversized
    bbox_only = tmp_path / "oversized_bbox.pdf"
    with pymupdf.open(PDF_73) as doc:
        for xref in range(1, doc.xref_length()):
            if _is_font_descriptor(doc, xref) and (
                doc.xref_get_key(xref, "FontName")[1] == "/VPMCZV+Cambria"
            ):
                doc.xref_set_key(xref, "Ascent", "950")
                doc.xref_set_key(xref, "Descent", "-222")
                doc.xref_set_key(xref, "FontBBox", "[-1475 -2463 2868 3116]")
        doc.save(bbox_only)

    repaired_bbox = fix_font_metrics(bbox_only, tmp_path / "out_bbox")
    assert repaired_bbox != bbox_only
    asc, desc, bbox = _font_descriptors(repaired_bbox)["/VPMCZV+Cambria"]
    assert (asc, desc) == (950.0, -222.0)
    assert "-222" in bbox and "950" in bbox
