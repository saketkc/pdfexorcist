"""Ruled, dotted and dashed table detection."""

from pathlib import Path

import pymupdf
import pytest

from pdfexorcist import grid

INSP_DOTTED = Path(__file__).parent / "fixtures" / "insp_sitrep" / "insp_sitrep_026_p4.pdf"


def _make_dashed_table_pdf(
    path: Path,
    *,
    horizontal_dashes: bool = True,
    vertical_dashes: bool = False,
) -> Path:
    """A table ruled in dashes, as Excel's Microsoft Print To PDF draws it."""
    xs = [60.0, 180.0, 300.0, 420.0]
    ys = [100.0, 120.0, 140.0, 160.0, 180.0]
    with pymupdf.open() as doc:
        page = doc.new_page(width=500, height=300)
        shape = page.new_shape()
        for y in ys:
            if horizontal_dashes:
                x = xs[0]
                while x < xs[-1]:
                    w = min(1.44, xs[-1] - x)
                    shape.draw_rect(pymupdf.Rect(x, y, x + w, y + 0.48))
                    x += 1.92  # 1.44 pt dash, 0.48 pt gap
            else:
                shape.draw_rect(pymupdf.Rect(xs[0], y, xs[-1], y + 0.48))
        for x in xs:
            if vertical_dashes:
                y = ys[0]
                while y < ys[-1]:
                    h = min(1.44, ys[-1] - y)
                    shape.draw_rect(pymupdf.Rect(x, y, x + 0.48, y + h))
                    y += 1.92
            else:
                shape.draw_rect(pymupdf.Rect(x, ys[0], x + 0.48, ys[-1]))
        shape.finish(fill=(0, 0, 0), color=None)
        shape.commit()
        doc.save(path)
    return path


def test_dashed_excel_horizontal_rules_detected(tmp_path: Path) -> None:
    """Dashed horizontal rules form a table."""
    pdf = _make_dashed_table_pdf(tmp_path / "dashed_h.pdf", horizontal_dashes=True)
    found = grid.tables(pdf)
    assert 1 in found and len(found[1]) == 1
    tbl = found[1][0]
    assert len(tbl.cells) == 12
    assert len(grid.bands(tbl)) == 5


def test_dashed_excel_vertical_rules_detected(tmp_path: Path) -> None:
    """Dashed vertical rules form a table."""
    pdf = _make_dashed_table_pdf(
        tmp_path / "dashed_v.pdf", horizontal_dashes=False, vertical_dashes=True
    )
    found = grid.tables(pdf)
    assert 1 in found and len(found[1]) == 1
    assert len(found[1][0].cells) == 12


def test_dotted_micro_rect_gap_threshold() -> None:
    """Dashes up to DASH_GAP apart join; wider gaps split."""
    dashes_close = [
        {"x0": 10.0, "x1": 11.44, "top": 50.0, "bottom": 50.48, "width": 1.44, "height": 0.48},
        {"x0": 13.0, "x1": 14.44, "top": 50.0, "bottom": 50.48, "width": 1.44, "height": 0.48},
        {"x0": 16.0, "x1": 17.44, "top": 50.0, "bottom": 50.48, "width": 1.44, "height": 0.48},
    ]
    edges = grid._dotted(dashes_close, grid.DASH_GAP)
    assert len(edges) == 1
    assert edges[0]["orientation"] == "h"
    assert edges[0]["x0"] == 10.0 and edges[0]["x1"] == 17.44

    dashes_far = [
        {"x0": 10.0, "x1": 11.44, "top": 50.0, "bottom": 50.48, "width": 1.44, "height": 0.48},
        {"x0": 15.0, "x1": 16.44, "top": 50.0, "bottom": 50.48, "width": 1.44, "height": 0.48},
    ]
    assert grid._dotted(dashes_far, grid.DASH_GAP) == []


def test_insp_dotted_fixture_preserved() -> None:
    """Dotted rules still form the INSP table."""
    found = grid.tables(INSP_DOTTED)
    assert 1 in found and len(found[1]) == 1
    assert len(found[1][0].cells) == 131


def test_dotted_rejects_filled_squares_larger_than_dot_pt() -> None:
    """Square bullets do not become rules."""
    squares = [
        {"x0": 10.0, "x1": 11.5, "top": 50.0, "bottom": 51.5, "width": 1.5, "height": 1.5},
        {"x0": 12.5, "x1": 14.0, "top": 50.0, "bottom": 51.5, "width": 1.5, "height": 1.5},
        {"x0": 15.0, "x1": 16.5, "top": 50.0, "bottom": 51.5, "width": 1.5, "height": 1.5},
    ]
    assert grid._dotted(squares, grid.DASH_GAP) == []


def test_shared_helpers_text_row_cells_and_padded_words_in() -> None:
    """grid.text, row_cells and words_in with pad."""
    ws: list[grid.Word] = [
        ("Alpha", (10.0, 10.0, 30.0, 18.0)),
        ("  Beta\t", (32.0, 10.0, 50.0, 18.0)),
        ("Edge", (50.6, 10.0, 50.8, 18.0)),  # centre just outside the box, inside it with pad
    ]
    assert grid.text(ws[:2]) == "Alpha Beta"
    assert [w[0] for w in grid.words_in(ws, (0.0, 8.0, 50.0, 20.0))] == ["Alpha", "  Beta\t"]
    assert grid.text(grid.words_in(ws, (0.0, 8.0, 50.0, 20.0), pad=1.0)) == "Alpha Beta Edge"

    tbl = grid.Table(
        bbox=(0.0, 0.0, 200.0, 40.0),
        cells=(
            (100.0, 0.0, 200.0, 20.0),
            (0.0, 0.0, 100.0, 20.0),
            (0.0, 20.0, 200.0, 40.0),
        ),
    )
    assert grid.row_cells(tbl, (0.0, 20.0)) == [
        (0.0, 0.0, 100.0, 20.0),
        (100.0, 0.0, 200.0, 20.0),
    ]
    assert grid.row_cells(tbl, (20.0, 40.0)) == [(0.0, 20.0, 200.0, 40.0)]


def test_offpage_spread_table_ignored(tmp_path: Path) -> None:
    """A facing page's table, drawn off this page, is dropped."""
    pdf = tmp_path / "spread.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page(width=500, height=300)
        shape = page.new_shape()
        for dx in (0.0, -500.0):
            for y in (100.0, 130.0, 160.0):
                shape.draw_line((60.0 + dx, y), (420.0 + dx, y))
            for x in (60.0, 240.0, 420.0):
                shape.draw_line((x + dx, 100.0), (x + dx, 160.0))
        shape.finish(color=(0, 0, 0), width=1.0)
        shape.commit()
        doc.save(pdf)
    found = grid.tables(pdf)
    assert 1 in found and len(found[1]) == 1
    assert found[1][0].bbox[0] >= 0.0


@pytest.mark.parametrize("piece, gap", [(4.0, 0.0), (5.0, 1.5), (2.0, 1.0)])
def test_rules_drawn_in_short_lines_are_joined(tmp_path: Path, piece: float, gap: float) -> None:
    """Pieces shorter than MIN_EDGE_PT still form a rule."""
    pdf = tmp_path / "pieces.pdf"
    xs, ys = (60.0, 160.0, 260.0, 360.0), (60.0, 100.0, 140.0, 180.0)
    with pymupdf.open() as doc:
        shape = doc.new_page(width=500, height=300).new_shape()
        for i in range(int((xs[-1] - xs[0]) / (piece + gap)) + 1):
            x = xs[0] + i * (piece + gap)
            for y in ys:
                shape.draw_line((x, y), (min(x + piece, xs[-1]), y))
        for i in range(int((ys[-1] - ys[0]) / (piece + gap)) + 1):
            y = ys[0] + i * (piece + gap)
            for x in xs:
                shape.draw_line((x, y), (x, min(y + piece, ys[-1])))
        shape.finish(color=(0, 0, 0), width=0.7)
        shape.commit()
        doc.save(pdf)
    assert [len(t.cells) for t in grid.tables(pdf)[1]] == [9]


def test_tight_rows_with_glyph_strokes_not_collapsed(tmp_path: Path) -> None:
    """Strokes of outlined digits leave tight rows apart."""
    pdf = tmp_path / "tight_outlined.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page(width=400, height=300)
        shape = page.new_shape()
        ys = [60.0 + i * 9.0 for i in range(11)]
        xs = [40.0, 160.0, 280.0, 360.0]
        for y in ys:
            shape.draw_rect(pymupdf.Rect(xs[0], y, xs[-1], y + 0.5))
        for x in xs:
            shape.draw_rect(pymupdf.Rect(x, ys[0], x + 0.5, ys[-1]))
        shape.finish(fill=(0, 0, 0), color=None)
        for r in range(10):
            for c in range(3):
                gx = xs[c] + 15.0
                gy = ys[r] + 2.0
                shape.draw_line((gx, gy), (gx, gy + 5.0))
                shape.draw_line((gx, gy + 2.5), (gx + 4.0, gy + 2.5))
        shape.finish(color=(0, 0, 0), width=0.8)
        shape.commit()
        doc.save(pdf)
    found = grid.tables(pdf)
    assert 1 in found and len(found[1]) == 1
    assert len(grid.bands(found[1][0])) == 11
    assert len(found[1][0].cells) == 30


def test_filled_rect_cell_grid_opt_in_only(tmp_path: Path) -> None:
    """Unstroked filled cell rectangles are ignored by default and detected with filled=True."""
    pdf = tmp_path / "filled_grid.pdf"
    xs = [40.0, 120.0, 220.0, 320.0]
    ys = [80.0, 100.0, 120.0, 140.0]
    with pymupdf.open() as doc:
        page = doc.new_page(width=400, height=240)
        shape = page.new_shape()
        # Outer background wrapper enclosing all cells (must be filtered out)
        shape.draw_rect(pymupdf.Rect(36.0, 76.0, 324.0, 144.0))
        shape.finish(fill=(0.95, 0.95, 0.95), color=None)
        for r in range(len(ys) - 1):
            for c in range(len(xs) - 1):
                shape.draw_rect(
                    pymupdf.Rect(xs[c] + 1.0, ys[r] + 1.0, xs[c + 1] - 1.0, ys[r + 1] - 1.0)
                )
        shape.finish(fill=(0.8, 0.9, 0.7), color=None)
        shape.commit()
        doc.save(pdf)
    assert grid.tables(pdf) == {}
    found = grid.tables(pdf, filled=True)
    assert 1 in found and len(found[1]) == 1
    assert len(found[1][0].cells) == 9
    assert len(grid.bands(found[1][0])) == 4


def test_reconstruct_headers_merged_banner_and_span() -> None:
    """reconstruct_headers extracts full-width banner and multi-row column stacks."""
    tbl = grid.Table(
        bbox=(0.0, 0.0, 300.0, 80.0),
        cells=(
            (0.0, 0.0, 300.0, 20.0),
            (0.0, 20.0, 100.0, 60.0),
            (100.0, 20.0, 300.0, 40.0),
            (100.0, 40.0, 200.0, 60.0),
            (200.0, 40.0, 300.0, 60.0),
            (0.0, 60.0, 100.0, 80.0),
            (100.0, 60.0, 200.0, 80.0),
            (200.0, 60.0, 300.0, 80.0),
        ),
    )
    cell_map = {
        (0, 0): "Table 1.1 Demo",
        (1, 0): "State",
        (1, 1): "2022",
        (2, 0): "State",
        (2, 1): "Cases",
        (2, 2): "Deaths",
    }
    title, cols = grid.reconstruct_headers(tbl, cell_map, data_start=3)
    assert title == "Table 1.1 Demo"
    assert cols == ["State", "2022 - Cases", "2022 - Deaths"]


def test_open_pdfplumber_safe_falls_back_on_pdfminer_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If pdfplumber raises PdfminerException, open_pdfplumber_safe rebuilds via PyMuPDF."""
    import pdfplumber
    from pdfplumber.utils.exceptions import PdfminerException

    pdf = tmp_path / "ok.pdf"
    with pymupdf.open() as doc:
        doc.new_page(width=200, height=200)
        doc.save(pdf)

    real_open = pdfplumber.open
    calls = 0

    def flaky_open(path: str, *args: object, **kwargs: object) -> object:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise PdfminerException("Invalid octal")
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(pdfplumber, "open", flaky_open)
    with grid.open_pdfplumber_safe(str(pdf)) as doc:
        assert len(doc.pages) == 1
    assert calls == 2


@pytest.mark.parametrize("inherited", [False, True])
@pytest.mark.parametrize("rotate", [0, 90, 180, 270])
@pytest.mark.parametrize("crop", [None, (54, 90, 590, 770)])
@pytest.mark.parametrize("origin", [(0, 0), (30, 50)])
def test_text_engines_share_one_page_frame(tmp_path: Path, origin, crop, rotate, inherited) -> None:
    """Page boxes, their origin, inheritance and /Rotate move a word alike in every engine."""
    from pdfexorcist import extractors

    pdf = tmp_path / "boxes.pdf"
    ox, oy = origin
    with pymupdf.open() as doc:
        page = doc.new_page(width=600, height=800)
        page.insert_text((200, 250), "Hello42", fontsize=12)
        xref = page.get_contents()[0]
        doc.update_stream(xref, b"q 1 0 0 1 %d %d cm\n" % origin + doc.xref_stream(xref) + b"\nQ")
        holder = int(doc.xref_get_key(page.xref, "Parent")[1].split()[0])
        doc.xref_set_key(page.xref, "MediaBox", "null")
        doc.xref_set_key(
            holder if inherited else page.xref, "MediaBox", f"[{ox} {oy} {ox + 600} {oy + 800}]"
        )
        if crop:
            doc.xref_set_key(page.xref, "CropBox", "[{} {} {} {}]".format(*crop))
        doc.xref_set_key(page.xref, "Rotate", str(rotate))
        doc.save(pdf)

    at = {}
    for engine in ("pdfplumber", "pymupdf", "pdfium"):
        [(_, lines)] = extractors.EXTRACTORS[engine](pdf)
        [(_, _, (x0, top, x1, bottom))] = grid_tokens(lines)
        at[engine] = ((x0 + x1) / 2, (top + bottom) / 2)
    # engines take a glyph's height from different font metrics, so centres differ a little
    assert at["pymupdf"] == pytest.approx(at["pdfplumber"], abs=5)
    assert at["pdfium"] == pytest.approx(at["pdfplumber"], abs=5)


def grid_tokens(lines) -> list:
    from pdfexorcist.cells import token_boxes

    return [cell for line in lines for cell in token_boxes(line)]


def test_damaged_page_tree_is_repaired_for_every_engine(tmp_path: Path) -> None:
    """A dangling /Kids entry stops pdfminer; the cleaned copy reads in pdfplumber too."""
    from pdfplumber.utils.exceptions import PdfminerException

    from pdfexorcist import extractors
    from pdfexorcist._clean import clean_pdf

    pdf = tmp_path / "damaged.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((100, 150), "42")
        tree = int(doc.xref_get_key(page.xref, "Parent")[1].split()[0])
        doc.xref_set_key(tree, "Kids", f"[{page.xref} 0 R 7]")
        doc.save(pdf)
    with pytest.raises(PdfminerException):
        list(extractors.EXTRACTORS["pdfplumber"](pdf))
    fixed = clean_pdf(pdf, tmp_path / "out")
    [(_, lines)] = extractors.EXTRACTORS["pdfplumber"](fixed)
    assert [t for _, t, _ in grid_tokens(lines)] == ["42"]
