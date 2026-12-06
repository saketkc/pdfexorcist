"""NCDC Seasonal Influenza (H1N1) annual State/UT tables (2010-2017 and 2019-2025).

Each PDF is a one-page ruled table with two header rows: years (each spanning two columns)
over C (cases) and D (deaths). Some narrow cells wrap digits across lines ("2879" / "8")
and a few tall lines overflow slightly past their cell's bottom border, so words are placed
by their upper-quarter y-coordinate (where the line starts).
"""

import re
from collections.abc import Iterable, Iterator
from itertools import pairwise

from pdfexorcist import grid
from pdfexorcist.cells import Box
from pdfexorcist.grid import Word

YEAR = re.compile(r"\b(20\d{2})\b")
TOTAL = re.compile(r"cumulative\s*total|^total$", re.I)
MEASURE = {"c": "cases", "d": "deaths"}


def _words_in_cell(words: list[Word], box: Box) -> list[Word]:
    """Words whose horizontal midpoint and upper-fifth y fall inside box.

    Using y0 + 0.2 * h keeps a wrapped second line that dips 1-2 pt past a tight
    row rule inside the row where it started (e.g. Arunachal Pradesh, Gujarat 2023).
    """
    x0, y0, x1, y1 = box
    out = []
    for w in words:
        wx0, wy0, wx1, wy1 = w[1]
        cx = (wx0 + wx1) / 2
        ay = wy0 + 0.05 * (wy1 - wy0)
        if x0 - 0.5 <= cx <= x1 + 0.5 and y0 <= ay <= y1:
            out.append(w)
    # Sort top-to-bottom (by line), then left-to-right
    return sorted(out, key=lambda w: (round(w[1][1] / 3), w[1][0]))


def _text(words: list[Word]) -> str:
    return re.sub(r"\s+", " ", " ".join(w[0] for w in words)).strip()


def _clean_state(label: str) -> str:
    label = re.sub(r"[*%#]+$", "", label).strip()
    label = re.sub(r"\s*&\s*", " & ", label)
    return re.sub(r"\s+", " ", label).strip()


def _clean_value(raw: str) -> str | None:
    """Join wrapped digits inside one cell ("2879 8" -> "28798") and strip footnotes."""
    s = re.sub(r"[\s,*%#]+", "", raw)
    if not s or s in ("-", "--", "–", "—"):
        return None
    return s


def _row_cells(table: grid.Table, band: tuple[float, float]) -> list[Box]:
    cy = (band[0] + band[1]) / 2
    return sorted((c for c in table.cells if c[1] <= cy <= c[3]), key=lambda c: c[0])


def parse(pages: Iterable) -> Iterator[dict]:
    """Yield each cell keyed by state, year and measure (cases/deaths)."""
    tables = grid.tables(grid.current_pdf())
    for page_no, lines in pages:
        words = grid.words(lines)
        for table in tables.get(page_no, []):
            bands = list(pairwise(grid.bands(table)))
            if len(bands) < 4:
                continue
            # Header row 0: S. No., States/UTs, 2010, 2011, ...
            # Header row 1: S. No., States/UTs, C, D, C, D, ...
            hdr0 = _row_cells(table, bands[0])
            hdr1 = _row_cells(table, bands[1])
            years: list[tuple[str, float, float]] = []
            for c in hdr0:
                m = YEAR.search(_text(_words_in_cell(words, c)))
                if m:
                    years.append((m[1], c[0], c[2]))
            if not years:
                continue

            # Map each C/D sub-header cell to its enclosing year
            val_cols: list[tuple[str, str, float, float]] = []
            for c in hdr1:
                tag = _text(_words_in_cell(words, c)).lower()
                if tag not in MEASURE:
                    continue
                cx = (c[0] + c[2]) / 2
                yr = next((y for y, x0, x1 in years if x0 - 1 <= cx <= x1 + 1), None)
                if yr:
                    val_cols.append((yr, MEASURE[tag], c[0], c[2]))
            if len(val_cols) != 2 * len(years):
                continue

            # State column is the header cell containing "States"
            state_cell = next(
                (c for c in hdr0 if "state" in _text(_words_in_cell(words, c)).lower()),
                None,
            )
            if state_cell is None:
                continue
            sx0, sx1 = state_cell[0], state_cell[2]

            for a, b in bands[2:]:
                cy = (a + b) / 2
                # Total row merges S. No. and States/UTs into one cell
                sbox = table.at((sx0 + sx1) / 2, cy) or (sx0, a, sx1, b)
                raw_state = _text(_words_in_cell(words, sbox))
                if not raw_state:
                    continue
                state = "Total" if TOTAL.search(raw_state) else _clean_state(raw_state)
                for yr, measure, cx0, cx1 in val_cols:
                    val = _clean_value(_text(_words_in_cell(words, (cx0, a, cx1, b))))
                    if val is not None:
                        yield {
                            "state": state,
                            "year": yr,
                            "measure": measure,
                            "value": val,
                            "page": page_no,
                        }
