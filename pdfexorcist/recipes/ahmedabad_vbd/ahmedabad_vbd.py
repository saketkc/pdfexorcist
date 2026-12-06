"""Ahmedabad Municipal Corporation (AMC) Health Malaria PAD 2021 tables (pp. 14-18).

Extracts all three epidemiological surveillance tables from the AMC NVBDCP PAD report:
1. 61-year annual Malaria surveillance (1961 - May 2021, 10 columns across pp. 14-16)
2. 16-year Dengue Serological Indicators (2006 - May 2021, 8 columns on p. 17,
   including the trailing unruled "2021 May" row immediately beneath the grid)
3. 13-year 6-Zone Confirmed Dengue IgM Positive cases (2009 - May 2021, p. 18)
"""

import re
from collections.abc import Iterable, Iterator
from itertools import pairwise

from pdfexorcist import grid
from pdfexorcist.cells import Box
from pdfexorcist.grid import Word

YEAR_RE = re.compile(r"\b(19\d{2}|20\d{2})\b")
NUM_RE = re.compile(r"^\d[\d,]*(?:\.\d+)?$")
PAREN_PCT = re.compile(r"\s*\([^)]*%[^)]*\)")

MALARIA_COLS = (
    "population",
    "blood_smears_examined",
    "positive_cases",
    "pf_cases",
    "aber",
    "api",
    "spr",
    "sfr",
    "pf_pct",
)
MALARIA_INT_COLS = {"population", "blood_smears_examined", "positive_cases", "pf_cases"}

SEROLOGY_COLS = (
    "outdoor_serum_tested",
    "outdoor_igm_positive",
    "indoor_serum_tested",
    "indoor_igm_positive",
    "total_serum_tested",
    "total_igm_positive",
    "seropositivity_pct",
)
SEROLOGY_INT_COLS = set(SEROLOGY_COLS) - {"seropositivity_pct"}

ZONE_NAMES = {
    "central zone": "Central Zone",
    "west zone": "West Zone",
    "north zone": "North Zone",
    "east zone": "East Zone",
    "south zone": "South Zone",
    "new west zone": "New West Zone",
    "total": "Total",
}


def _words_in(words: list[Word], box: Box, pad_x: float = 0.5, pad_y: float = 0.5) -> list[Word]:
    x0, y0, x1, y1 = box
    out = [
        w
        for w in words
        if x0 - pad_x <= (w[1][0] + w[1][2]) / 2 <= x1 + pad_x
        and y0 - pad_y <= (w[1][1] + w[1][3]) / 2 <= y1 + pad_y
    ]
    return sorted(out, key=lambda w: (round(w[1][1] / 3), w[1][0]))


def _text(words: list[Word]) -> str:
    return re.sub(r"\s+", " ", " ".join(w[0] for w in words)).strip()


def _row_cells(table: grid.Table, band: tuple[float, float]) -> list[Box]:
    cy = (band[0] + band[1]) / 2
    return sorted((c for c in table.cells if c[1] <= cy <= c[3]), key=lambda c: c[0])


def _clean_int(raw: str) -> str | None:
    s = PAREN_PCT.sub("", raw).replace(",", "").strip()
    if not s or s in ("-", "--", "–", "—"):
        return None
    if re.fullmatch(r"\d+\.0+", s):
        return str(int(float(s)))
    if re.fullmatch(r"\d+", s):
        return str(int(s))
    return None


def _clean_num(raw: str) -> str | None:
    s = PAREN_PCT.sub("", raw).replace(",", "").strip()
    if not s or s in ("-", "--", "–", "—"):
        return None
    if NUM_RE.match(s):
        return s
    return None


def _parse_year_cell(raw: str) -> tuple[str, str] | None:
    m = YEAR_RE.search(raw)
    if not m:
        return None
    yr = m[1]
    rest = re.sub(r"\s+", " ", raw.replace(yr, "")).strip(" ()-,")
    return yr, rest


def _is_malaria_table(table: grid.Table, words: list[Word]) -> bool:
    bands = list(pairwise(grid.bands(table)))
    if not bands:
        return False
    first = _row_cells(table, bands[0])
    if len(first) != 10:
        return False
    texts = [_text(_words_in(words, c)) for c in first]
    joined = " ".join(texts).lower()
    if "year" in joined and ("aber" in joined or "blood" in joined):
        return True
    # Continuation pages (pp. 15-16) start directly with a 4-digit year + 6-7 digit population
    return bool(YEAR_RE.search(texts[0]) and re.fullmatch(r"\d{6,8}", texts[1].replace(",", "")))


def _is_serology_table(table: grid.Table, words: list[Word]) -> bool:
    head = " ".join(_text(_words_in(words, c)) for c in table.cells[:20]).lower()
    return "serological" in head or ("serum" in head and "igm" in head)


def _is_zone_table(table: grid.Table, words: list[Word]) -> bool:
    bands = list(pairwise(grid.bands(table)))
    if len(bands) < 3:
        return False
    head = " ".join(
        _text(_words_in(words, c)) for b in bands[:2] for c in _row_cells(table, b)
    ).lower()
    return "zone" in head and len(YEAR_RE.findall(head)) >= 5


def _parse_malaria(table: grid.Table, words: list[Word], page_no: int) -> Iterator[dict]:
    for band in pairwise(grid.bands(table)):
        cells = _row_cells(table, band)
        if len(cells) != 10:
            continue
        first_txt = _text(_words_in(words, cells[0]))
        parsed_yr = _parse_year_cell(first_txt)
        if not parsed_yr:
            continue
        year, period = parsed_yr
        for col, cell in zip(MALARIA_COLS, cells[1:], strict=True):
            raw = _text(_words_in(words, cell))
            val = _clean_int(raw) if col in MALARIA_INT_COLS else _clean_num(raw)
            if val is not None:
                yield {
                    "table_type": "malaria_annual",
                    "year": year,
                    "period": period,
                    "zone": "Total",
                    "col": col,
                    "value": val,
                    "page": page_no,
                }


def _emit_serology_row(year: str, period: str, raw_vals: list[str], page_no: int) -> Iterator[dict]:
    for col, raw in zip(SEROLOGY_COLS, raw_vals, strict=True):
        val = _clean_int(raw) if col in SEROLOGY_INT_COLS else _clean_num(raw)
        if val is not None:
            yield {
                "table_type": "dengue_serology",
                "year": year,
                "period": period,
                "zone": "Total",
                "col": col,
                "value": val,
                "page": page_no,
            }


def _parse_serology(table: grid.Table, words: list[Word], page_no: int) -> Iterator[dict]:
    col_xs: list[tuple[float, float]] = []
    for band in pairwise(grid.bands(table)):
        cells = _row_cells(table, band)
        if len(cells) != 8:
            continue
        if not col_xs:
            col_xs = [(c[0], c[2]) for c in cells]
        parsed_yr = _parse_year_cell(_text(_words_in(words, cells[0])))
        if not parsed_yr:
            continue
        year, period = parsed_yr
        raw_vals = [_text(_words_in(words, c)) for c in cells[1:]]
        yield from _emit_serology_row(year, period, raw_vals, page_no)

    # Check for an unruled final row (e.g. "2021 May") immediately below the bottom grid rule
    if col_xs:
        top_y = table.bbox[3]
        foot_words = [
            w
            for w in words
            if w[1][1] >= top_y and (w[0].startswith("*") or "sentinel" in w[0].lower())
        ]
        bot_y = min((w[1][1] for w in foot_words), default=top_y + 40.0) - 1.0
        if bot_y > top_y + 5.0:
            yr_txt = _text(_words_in(words, (col_xs[0][0], top_y, col_xs[0][1], bot_y)))
            parsed_yr = _parse_year_cell(yr_txt)
            if parsed_yr:
                year, period = parsed_yr
                raw_vals = [
                    _text(_words_in(words, (x0, top_y, x1, bot_y))) for x0, x1 in col_xs[1:]
                ]
                yield from _emit_serology_row(year, period, raw_vals, page_no)


def _parse_zone(table: grid.Table, words: list[Word], page_no: int) -> Iterator[dict]:
    bands = list(pairwise(grid.bands(table)))
    hdr_idx = None
    year_cols: list[tuple[str, str, float, float]] = []
    zone_x: tuple[float, float] | None = None

    for idx, band in enumerate(bands[:3]):
        cells = _row_cells(table, band)
        yrs: list[tuple[str, str, float, float]] = []
        zx: tuple[float, float] | None = None
        for c in cells:
            txt = _text(_words_in(words, c))
            if txt.lower() == "zone":
                zx = (c[0], c[2])
            else:
                py = _parse_year_cell(txt)
                if py:
                    yrs.append((py[0], py[1], c[0], c[2]))
        if zx and len(yrs) >= 5:
            hdr_idx = idx
            zone_x = zx
            year_cols = yrs
            break

    if hdr_idx is None or zone_x is None:
        return

    for y0, y1 in bands[hdr_idx + 1 :]:
        cy = (y0 + y1) / 2
        zbox = table.at((zone_x[0] + zone_x[1]) / 2, cy) or (zone_x[0], y0, zone_x[1], y1)
        raw_zone = _text(_words_in(words, zbox))
        if not raw_zone:
            continue
        zone = ZONE_NAMES.get(raw_zone.lower())
        if zone is None:
            continue
        for year, period, x0, x1 in year_cols:
            raw = _text(_words_in(words, (x0, y0, x1, y1)))
            val = _clean_int(raw)
            if val is not None:
                yield {
                    "table_type": "dengue_zone",
                    "year": year,
                    "period": period,
                    "zone": zone,
                    "col": "igm_positive",
                    "value": val,
                    "page": page_no,
                }


def parse(pages: Iterable) -> Iterator[dict]:
    """Yield each cell keyed by table_type, year, zone and col."""
    tables = grid.tables(grid.current_pdf())
    for page_no, lines in pages:
        words = grid.words(lines)
        for table in tables.get(page_no, []):
            if _is_malaria_table(table, words):
                yield from _parse_malaria(table, words, page_no)
            elif _is_serology_table(table, words):
                yield from _parse_serology(table, words, page_no)
            elif _is_zone_table(table, words):
                yield from _parse_zone(table, words, page_no)
