"""Karnataka State Police Monthly Crime Review: cases by unit and crime head, through drawn cells.

district_review has crime heads as rows and units as turned column heads; major_heads (from
August 2023) has units as rows. Both give (table, unit, col).
"""

import re
from collections.abc import Iterable, Iterator
from itertools import pairwise

from pdfexorcist import grid
from pdfexorcist.cells import Box
from pdfexorcist.grid import Word
from pdfexorcist.rows import label_key

INT_RE = re.compile(r"\d+(?:(?:,\s*|\s+)\d+)*")
INDEX_RE = re.compile(r"c\s*o\s*n\s*t\s*e\s*n\s*t\s*s", re.I)
DIST_REVIEW_RE = re.compile(
    r"district[\s-]+wise\s+reported\s+cases\s+under\s+various\s+heads", re.I
)
MAJOR_MONTH_RE = re.compile(r"major\s+heads\s+for\s+the\s+month", re.I)
BANNER_RE = re.compile(
    r"^(?:commissionerates?|.*range|sl\.?\s*no\.?|district(?:/units?|s/units?|\s+name)?|dist\s+name)$",
    re.I,
)

# keys are rows.label_key of the printed name
_UNIT_EXACT: dict[str, str] = {
    "bagalkot": "Bagalkot",
    "ballari": "Ballari",
    "bidar": "Bidar",
    "chamarajanagar": "Chamarajanagar",
    "chickballapura": "Chickballapura",
    "chikkaballapura": "Chickballapura",
    "chikkamagaluru": "Chikkamagaluru",
    "chitradurga": "Chitradurga",
    "cid": "CID",
    "coastalsecuritypolice": "Coastal Security Police",
    "davanagere": "Davanagere",
    "dharwad": "Dharwad",
    "gadag": "Gadag",
    "hassan": "Hassan",
    "haveri": "Haveri",
    "kalaburagi": "Kalaburagi",
    "kodagu": "Kodagu",
    "kolar": "Kolar",
    "koppal": "Koppal",
    "mandya": "Mandya",
    "raichur": "Raichur",
    "ramanagara": "Ramanagara",
    "shivamogga": "Shivamogga",
    "state": "Total",
    "statetotal": "Total",
    "total": "Total",
    "tumakuru": "Tumakuru",
    "udupi": "Udupi",
    "vijayanagara": "Vijayanagara",
    "vijayapur": "Vijayapur",
    "vijayapura": "Vijayapur",
    "yadgir": "Yadgir",
}

_HEAD_EXACT: dict[str, str] = {
    "murder": "murder",
    "attempttomurder": "attempt_to_murder",
    "rape": "rape",
    "dacoity": "dacoity",
    "robbery": "robbery",
    "chainsnatching": "chain_snatching",
    "burglaryday": "burglary_day",
    "burglarynight": "burglary_night",
    "theft": "theft",
    "snatching": "snatching",
    "riots": "riots",
    "rioting": "riots",
    "casesofhurt": "hurt",
    "caseshurt": "hurt",
    "hurt": "hurt",
    "spllocallaws": "sll",
    "specialandlocallaws": "sll",
    "crueltybyhusband": "cruelty_by_husband",
    "crueltyhusband": "cruelty_by_husband",
    "ofcrueltybyhusband": "cruelty_by_husband",
    "ofcrueltyhusband": "cruelty_by_husband",
    "dowrydeaths": "dowry_deaths",
    "bydowrydeaths": "dowry_deaths",
    "fatal": "fatal_accidents",
    "nonfatal": "non_fatal_accidents",
    "molestation": "molestation",
    "scst": "sc_st",
    "gambling": "gambling",
    "gamblingdp": "gambling",
    "dpact": "dp_act",
    "act": "dp_act",
    "pocso": "pocso",
    "pocsorape": "pocso_rape",
    "pocsoothers": "pocso_others",
    "crbroftrust": "criminal_breach_of_trust",
    "criminalbreachoftrust": "criminal_breach_of_trust",
    "cheating": "cheating",
    "counterfeiting": "counterfeiting",
    "kmmc": "kmmc",
    "mmdr": "mmdr",
    "ndpscases": "ndps",
    "ndps": "ndps",
}


def _canonical_unit(raw: str) -> str | None:
    s = re.sub(r"\s+", " ", raw).strip()
    if not s or BANNER_RE.match(s):
        return None
    k = label_key(s)
    if k in _UNIT_EXACT:
        return _UNIT_EXACT[k]
    if "kgf" in k:  # pdfplumber wraps "City" of Hubballi Dharwad into K.G.F
        return "K.G.F"
    if "hubballi" in k and "dharwad" in k:
        return "Hubballi-Dharwad City"
    if "dakshina" in k and "kannada" in k:
        return "Dakshina Kannada"
    if "uttara" in k and "kannada" in k:
        return "Uttara Kannada"
    if "karnataka" in k and "railway" in k:
        return "Karnataka Railways"
    if "mangal" in k and "city" in k:
        return "Mangaluru City"
    if "bengaluru" in k and "city" in k:
        return "Bengaluru City"
    if "bengaluru" in k and "south" in k:
        return "Bengaluru South"
    if "bengaluru" in k and "dist" in k:
        return "Bengaluru District"
    if "belagavi" in k and "city" in k:
        return "Belagavi City"
    if "belagavi" in k and "dist" in k:
        return "Belagavi District"
    if "mysuru" in k and "city" in k:
        return "Mysuru City"
    if "mysuru" in k and "dist" in k:
        return "Mysuru District"
    if "kalaburagi" in k and "city" in k:
        return "Kalaburagi City"
    return s


def _canonical_head(raw: str) -> str | None:
    k = label_key(raw)
    if not k:
        return None
    if k in _HEAD_EXACT:
        return _HEAD_EXACT[k]
    if k.startswith("cybercrime"):
        return "cyber_crime"
    if k.startswith("rape"):
        return "rape"
    if "motorvehicle" in k and "theft" in k:
        return "mv_theft"
    if "scst" in k and ("poa" in k or "act" in k):
        return "sc_st"
    if "107crpc" in k or "126bnss" in k:
        return "preventive_107_126"
    if "109crpc" in k or "128bnss" in k:
        return "preventive_109_128"
    if "110crpc" in k or "129bnss" in k:
        return "preventive_110_129"
    return None


def _int_value(words: list[Word], box: Box) -> str | None:
    raw = grid.text(grid.words_in(words, box))
    m = INT_RE.search(raw)
    return re.sub(r"[,\s]+", "", m.group(0)) if m else None


def _vertical_cell_text(words: list[Word], box: Box) -> str:
    """A turned header cell's text, in the same word order for every engine."""
    inside = grid.words_in(words, box)
    # columns left to right, each read bottom to top
    inside.sort(key=lambda w: (round(w[1][0] / 6), -w[1][3]))
    return grid.text(inside)


def _parse_district_review(table: grid.Table, words: list[Word], page_no: int) -> Iterator[dict]:
    """The district-wise matrix: crime heads by unit."""
    bands = list(pairwise(grid.bands(table)))
    if len(bands) < 5:
        return

    hdr_idx = None
    unit_cols: list[tuple[str, tuple[float, float]]] = []
    for idx, band in enumerate(bands[:5]):
        cells = grid.row_cells(table, band)
        if len(cells) < 30:
            continue
        texts = [grid.text(grid.words_in(words, c)) for c in cells[:3]]
        if not any("crime" in t.lower() and "head" in t.lower() for t in texts):
            continue
        parsed_cols: list[tuple[str, tuple[float, float]]] = []
        for c in cells[2:]:
            u = _canonical_unit(_vertical_cell_text(words, c))
            if u:
                parsed_cols.append((u, (c[0], c[2])))
        if len(parsed_cols) >= 30 and any(u == "Total" for u, _ in parsed_cols):
            hdr_idx = idx
            unit_cols = parsed_cols
            head_x0, head_x1 = cells[1][0], cells[1][2]
            break

    if hdr_idx is None:
        return

    seen_heads: set[str] = set()
    for a, b in bands[hdr_idx + 1 :]:
        raw_head = grid.text(grid.words_in(words, (head_x0, a, head_x1, b)))
        col = _canonical_head(raw_head)
        if not col or col in seen_heads:
            continue
        row = grid.in_band(words, a, b)
        row_vals = [(u, _int_value(row, (x0, a, x1, b))) for u, (x0, x1) in unit_cols]
        if not any(v is not None for _, v in row_vals):
            continue
        seen_heads.add(col)
        for unit, val in row_vals:
            yield {
                "table": "district_review",
                "unit": unit,
                "col": col,
                "value": val if val is not None else "0",
                "page": page_no,
            }


def _parse_major_heads(table: grid.Table, words: list[Word], page_no: int) -> Iterator[dict]:
    """The major heads matrix: units by crime head."""
    bands = list(pairwise(grid.bands(table)))
    if len(bands) < 10:
        return

    hdr_idx = None
    head_cols: list[tuple[str, tuple[float, float]]] = []
    unit_span: tuple[float, float] | None = None

    for idx, band in enumerate(bands[:5]):
        cells = grid.row_cells(table, band)
        if len(cells) < 15:
            continue
        parsed: list[tuple[str, tuple[float, float]]] = []
        u_span: tuple[float, float] | None = None
        for c in cells:
            txt = grid.text(grid.words_in(words, c))
            if not txt:
                continue
            low = txt.lower()
            if u_span is None and ("dist" in low or "unit" in low):
                u_span = (c[0], c[2])
                continue
            col = _canonical_head(txt)
            if col:
                parsed.append((col, (c[0], c[2])))
        if u_span is not None and len(parsed) >= 12 and any(c == "murder" for c, _ in parsed):
            hdr_idx = idx
            head_cols = parsed
            unit_span = u_span
            break

    if hdr_idx is None or unit_span is None:
        return

    ux0, ux1 = unit_span
    seen_units: set[str] = set()
    for a, b in bands[hdr_idx + 1 :]:
        cy = (a + b) / 2
        ubox = table.at((ux0 + ux1) / 2, cy) or (ux0, a, ux1, b)
        raw_unit = grid.text(grid.words_in(words, ubox))
        unit = _canonical_unit(raw_unit)
        if not unit or unit in seen_units:
            continue
        row = grid.in_band(words, a, b)
        row_vals = [(col, _int_value(row, (x0, a, x1, b))) for col, (x0, x1) in head_cols]
        # blank row, such as CID in Dec 2024
        if not any(v is not None for _, v in row_vals):
            continue
        seen_units.add(unit)
        for col, val in row_vals:
            yield {
                "table": "major_heads",
                "unit": unit,
                "col": col,
                "value": val if val is not None else "0",
                "page": page_no,
            }


def parse(pages: Iterable) -> Iterator[dict]:
    """Yield one cell per table, unit and crime head."""
    tables = grid.tables(grid.current_pdf())
    done_district_review = False
    done_major_heads = False

    for page_no, lines in pages:
        words = grid.words(lines)
        page_text = grid.text(words)
        if INDEX_RE.search(page_text):
            continue
        page_tables = tables.get(page_no, [])
        if not page_tables:
            continue
        table = max(page_tables, key=lambda t: len(t.cells))

        if not done_district_review and DIST_REVIEW_RE.search(page_text):
            rows = list(_parse_district_review(table, words, page_no))
            if rows:
                done_district_review = True
                yield from rows
        elif not done_major_heads and MAJOR_MONTH_RE.search(page_text):
            rows = list(_parse_major_heads(table, words, page_no))
            if rows:
                done_major_heads = True
                yield from rows
