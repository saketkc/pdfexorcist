"""Goa Directorate of Health Services (DHS) NVBDCP surveillance PDFs (2000-2017).

Handles all Goa DHS NVBDCP PDF layouts across 45 archived reports:
1. Annual historical compilations (2000-2009 + 2010 YTD: nvbdcp-stat-2009, nvbdcpjan,
   nvbdcpm, nvbdcp_april_10, nvbdcp_may_10)
2. Matrix monthly summary (Jan-Jun 2010: nvbdcp_june_10.pdf)
3. Single-month, multi-month, and multi-page sequential monthly + YTD reports
   (Jul 2010 - Dec 2017, including unruled bottom YTD rows in 2014 Filaria/JE tables,
   page-split 2017 tables, Excel serial date placeholders like 42736, and banner-only
   month labels)

Extracts all 5 Vector-Borne Diseases: Malaria, Filaria, Dengue, Japanese Encephalitis,
and Chikungunya (skipping administrative Health Cards and MDA tables).
"""

import re
from collections.abc import Iterable, Iterator
from itertools import pairwise

from pdfexorcist import grid
from pdfexorcist.cells import Box
from pdfexorcist.grid import Word

MONTH_MAP = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "febuary": 2,
    "mar": 3, "march": 3, "apr": 4, "april": 4, "may": 5,
    "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9, "sepember": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}  # fmt: skip
MONTH_PAT = (
    r"jan(?:uary)?|feb(?:ruary|uary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|"
    r"aug(?:ust)?|sep(?:t|tember|ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
)
BANNER_YM_RE = re.compile(
    rf"month\s*:\s*(?:({MONTH_PAT})[\s,.-]*(20\d{{2}}|\d{{2}})|(20\d{{2}})\s+({MONTH_PAT}))",
    re.I,
)
ROW_MONTH_RE = re.compile(rf"\b({MONTH_PAT})\b", re.I)
YEAR_RE = re.compile(r"\b(20\d{2})\b")
UPTO_RE = re.compile(r"up\s*to|till|january\s+to\b|jan\s+to\b", re.I)
LEADING_INT_RE = re.compile(r"^(\d[\d,]*)")

DISEASE_SCHEMAS: dict[str, tuple[str, ...]] = {
    "Malaria": ("tested", "pv", "pf", "cases", "deaths"),
    "Filaria": ("tested", "cases"),
    "Dengue": ("suspected", "cases", "deaths"),
    "Japanese Encephalitis": ("suspected", "cases", "deaths"),
    "Chikungunya": ("suspected", "tested", "cases", "deaths"),
}


def _words_in(words: list[Word], box: Box, pad: float = 0.5) -> list[Word]:
    x0, y0, x1, y1 = box
    out = [
        w
        for w in words
        if x0 - pad <= (w[1][0] + w[1][2]) / 2 <= x1 + pad
        and y0 - pad <= (w[1][1] + w[1][3]) / 2 <= y1 + pad
    ]
    return sorted(out, key=lambda w: (round(w[1][1] / 3), w[1][0]))


def _text(words: list[Word]) -> str:
    return re.sub(r"\s+", " ", " ".join(w[0] for w in words)).strip()


def _group_lines_text(words: list[Word], y_tol: float = 4.0) -> str:
    """Order words top-to-bottom clustering lines within y_tol pt, then left-to-right."""
    if not words:
        return ""
    ordered = sorted(words, key=lambda w: (w[1][1], w[1][0]))
    lines: list[list[Word]] = [[ordered[0]]]
    for w in ordered[1:]:
        if abs(w[1][1] - lines[-1][0][1][1]) <= y_tol:
            lines[-1].append(w)
        else:
            lines.append([w])
    flat = [w for ln in lines for w in sorted(ln, key=lambda w: w[1][0])]
    return _text(flat)


def _row_cells(table: grid.Table, band: tuple[float, float]) -> list[Box]:
    cy = (band[0] + band[1]) / 2
    return sorted((c for c in table.cells if c[1] <= cy <= c[3]), key=lambda c: c[0])


def _clean_val(raw: str) -> str | None:
    s = raw.strip()
    if not s or s in ("-", "--", "–", "—"):
        return None
    # Check "nil" before leading digits (handles page-number overlap like "1Nil" in 2014 Filaria)
    if "nil" in s.lower():
        return "0"
    m = LEADING_INT_RE.match(s)
    if not m:
        return None
    return str(int(m[1].replace(",", "")))


def _norm_year(y_tok: str) -> int:
    y = int(y_tok)
    return 2000 + y if y < 100 else y


def _parse_banner(text: str) -> tuple[int, int] | None:
    m = BANNER_YM_RE.search(text)
    if not m:
        return None
    if m[1] and m[2]:
        mo = MONTH_MAP.get(m[1].lower())
        yr = _norm_year(m[2])
    else:
        yr = _norm_year(m[3])
        mo = MONTH_MAP.get(m[4].lower())
    return (yr, mo) if mo else None


def _heading_between(words: list[Word], min_y: float, max_y: float) -> str:
    band = [w for w in words if min_y - 2 <= w[1][1] and w[1][3] <= max_y + 2]
    return _group_lines_text(band)


def _detect_disease(above_txt: str, first_row_txt: str, ncols: int) -> str | None:
    tail = above_txt[-160:].lower()
    fr = first_row_txt.lower()
    comb = f"{tail} {fr}"
    if (
        "health card" in comb
        or "fine imposed" in comb
        or "mass drug" in comb
        or "eligible pop" in comb
    ):
        return "SKIP"
    # Check table's own header row first (so prior JE "*AES" footnote never hijacks Chikungunya)
    if "bsc/e" in fr and "pv" in fr:
        return "Malaria"
    if "mf carrier" in fr or "bsc/bse" in fr:
        return "Filaria"
    if "chikungunya" in fr or "samples referred" in fr:
        return "Chikungunya"
    if "aes" in fr or "cases(je)" in fr or ("japanese encephalitis" in tail and ncols == 4):
        return "Japanese Encephalitis"
    if ("suspected" in fr or "probable" in fr) and "confirmed" in fr and ncols == 4:
        return "Dengue"
    # Fall back to heading immediately above the table (check Chikungunya before AES footnote!)
    if "chikungunya" in tail and ncols == 5:
        return "Chikungunya"
    if "japanese encephalitis" in tail and ncols == 4:
        return "Japanese Encephalitis"
    if "dengue" in tail and ncols == 4:
        return "Dengue"
    if "filaria" in tail and ncols == 3:
        return "Filaria"
    if "malaria" in tail and ncols == 6:
        return "Malaria"
    return None


def _is_header_row(first_cell: str, full_row: str) -> bool:
    fl = first_cell.lower()
    if YEAR_RE.search(fl) or ROW_MONTH_RE.search(fl):
        return False
    rl = full_row.lower()
    if any(k in fl for k in ("year", "month")):
        return True
    return any(
        k in rl
        for k in (
            "bsc/e",
            "bsc/bse",
            "mf carrier",
            "suspected",
            "confirmed",
            "no of aes",
            "samples referred",
        )
    )


def _parse_period(label: str, block_ym: tuple[int, int] | None) -> tuple[str, str, str, str] | None:
    """Return (granularity, year, month, period_label) for a Goa table row label."""
    raw_clean = re.sub(r"\s+", " ", label).strip()
    if not raw_clean:
        return None
    # Separate glued tokens like "October2010" or "UptoJanuary"
    s = re.sub(r"([a-zA-Z])(\d)", r"\1 \2", raw_clean)
    s = re.sub(r"(?i)\b(upto|till)([a-zA-Z])", r"\1 \2", s)

    ym = YEAR_RE.search(s)
    mm = ROW_MONTH_RE.search(s)
    is_upto = bool(UPTO_RE.search(s))
    yr = int(ym[1]) if ym else None
    mo = MONTH_MAP.get(mm[1].lower()) if mm else None

    # Excel serial date placeholder (e.g. "42736" in nvbdcp_april_17.pdf) -> block's monthly row
    if re.fullmatch(r"\d{5}", raw_clean) and block_ym:
        by, bm = block_ym
        return ("monthly", str(by), str(bm), f"{by}-{bm:02d}")

    # Bare year in a monthly block ("2017" or "Upto 2017" in 2017 multi-month PDFs)
    if block_ym and not mo:
        by, bm = block_ym
        if is_upto:
            return ("ytd", str(by), str(bm), raw_clean)
        if yr == by:
            return ("monthly", str(by), str(bm), f"{by}-{bm:02d}")

    # Copy-pasted wrong year in 2017 Filaria YTD ("Upto May 2016" inside May 2017 block)
    if block_ym and is_upto and mo == block_ym[1] and yr is not None and yr != block_ym[0]:
        by, bm = block_ym
        return ("ytd", str(by), str(bm), raw_clean)

    if is_upto:
        all_m = ROW_MONTH_RE.findall(s)
        if all_m:
            mo = MONTH_MAP.get(all_m[-1].lower())
        if yr is None and block_ym:
            yr = block_ym[0]
        if yr is None or mo is None:
            return None
        return ("ytd", str(yr), str(mo), raw_clean)

    if mo is not None:
        if yr is None and block_ym:
            yr = block_ym[0]
        if yr is None:
            return None
        return ("monthly", str(yr), str(mo), raw_clean)

    if yr is not None:
        return ("annual", str(yr), "", str(yr))

    return None


def _parse_matrix_june10(table: grid.Table, words: list[Word], page_no: int) -> Iterator[dict]:
    """Parse nvbdcp_june_10.pdf's 11-column Jan-June multi-disease matrix."""
    bands = list(pairwise(grid.bands(table)))
    col_map: list[tuple[str, str]] = [
        ("Malaria", "pv"),
        ("Malaria", "pf"),
        ("Malaria", "cases"),
        ("Dengue", "suspected"),
        ("Dengue", "cases"),
        ("Chikungunya", "suspected"),
        ("Chikungunya", "cases"),
        ("Japanese Encephalitis", "suspected"),
        ("Japanese Encephalitis", "cases"),
        ("Japanese Encephalitis", "deaths"),
    ]
    for band in bands[2:]:
        cells = _row_cells(table, band)
        if len(cells) != 11:
            continue
        lbl = _text(_words_in(words, cells[0]))
        if lbl.lower() == "all":
            gran, mo_s = "ytd", "6"
        else:
            mo = MONTH_MAP.get(lbl.lower())
            if mo is None:
                continue
            gran, mo_s = "monthly", str(mo)
        for (dis, col_name), cell in zip(col_map, cells[1:], strict=True):
            val = _clean_val(_text(_words_in(words, cell)))
            if val is not None:
                yield {
                    "disease": dis,
                    "granularity": gran,
                    "year": "unknown",
                    "month": mo_s,
                    "period_label": lbl,
                    "col": col_name,
                    "value": val,
                    "page": page_no,
                }


def _emit_row(
    dis: str,
    cols: tuple[str, ...],
    row_txts: list[str],
    block_ym: tuple[int, int] | None,
    page_no: int,
    seen_keys: set[tuple[str, str, str, str, str]],
) -> Iterator[dict]:
    parsed = _parse_period(row_txts[0], block_ym if block_ym and block_ym[1] else None)
    if not parsed:
        return
    gran, yr_s, mo_s, plbl = parsed
    for col_name, raw_v in zip(cols, row_txts[1:], strict=True):
        val = _clean_val(raw_v)
        if val is None:
            continue
        k = (dis, gran, yr_s, mo_s, col_name)
        if k in seen_keys:
            continue
        seen_keys.add(k)
        yield {
            "disease": dis,
            "granularity": gran,
            "year": yr_s,
            "month": mo_s,
            "period_label": plbl,
            "col": col_name,
            "value": val,
            "page": page_no,
        }


def parse(pages: Iterable) -> Iterator[dict]:
    """Yield each Goa NVBDCP surveillance cell keyed by disease, granularity, year, month, col."""
    tables = grid.tables(grid.current_pdf())
    current_disease: str | None = None
    block_ym: tuple[int, int] | None = None
    seen_keys: set[tuple[str, str, str, str, str]] = set()

    for page_no, lines in pages:
        words = grid.words(lines)
        page_tables = tables.get(page_no, [])
        if not page_tables:
            continue

        # Special case: nvbdcp_june_10.pdf single 11-column Jan-June matrix
        if len(page_tables) == 1:
            b0 = list(pairwise(grid.bands(page_tables[0])))
            if len(b0) >= 3 and len(_row_cells(page_tables[0], b0[2])) == 11:
                bbox = page_tables[0].bbox
                head = _text(_words_in(words, (bbox[0], bbox[1], bbox[2], b0[1][1])))
                if (
                    "malaria" in head.lower()
                    and "dengue" in head.lower()
                    and "chikungunya" in head.lower()
                ):
                    yield from _parse_matrix_june10(page_tables[0], words, page_no)
                    continue

        prev_bottom = 0.0
        for ti, table in enumerate(page_tables):
            above = _heading_between(words, prev_bottom, table.bbox[1])
            prev_bottom = table.bbox[3]

            bm = _parse_banner(above)
            if bm:
                block_ym = bm
            elif "from " in above.lower() and " to " in above.lower():
                ym = YEAR_RE.search(above)
                block_ym = (int(ym[1]), 0) if ym else None

            bands = list(pairwise(grid.bands(table)))
            if not bands:
                continue
            first_cells = _row_cells(table, bands[0])
            ncols = len(first_cells)
            first_row_txt = " ".join(_text(_words_in(words, c)) for c in first_cells)

            dis = _detect_disease(above, first_row_txt, ncols)
            if dis == "SKIP":
                current_disease = "SKIP"
                continue
            if dis is not None:
                current_disease = dis
            elif (
                current_disease in DISEASE_SCHEMAS
                and ncols == len(DISEASE_SCHEMAS[current_disease]) + 1
            ):
                dis = current_disease
            else:
                continue

            cols = DISEASE_SCHEMAS[dis]
            col_xs: list[tuple[float, float]] = []
            data_rows = 0
            for band in bands:
                cells = _row_cells(table, band)
                if len(cells) != len(cols) + 1:
                    continue
                if not col_xs:
                    col_xs = [(c[0], c[2]) for c in cells]
                row_txts = [_text(_words_in(words, c)) for c in cells]
                if _is_header_row(row_txts[0], " ".join(row_txts)):
                    continue
                data_rows += 1
                yield from _emit_row(dis, cols, row_txts, block_ym, page_no, seen_keys)

            # Check for an unruled trailing "Upto ..." YTD row immediately below the table
            # (occurs in 2014 Filaria and JE tables where the bottom rule is omitted)
            if data_rows == 1 and col_xs:
                top_y = table.bbox[3]
                next_top = (
                    page_tables[ti + 1].bbox[1] if ti + 1 < len(page_tables) else top_y + 25.0
                )
                # Stop before the next section's disease heading (e.g. DENGUE / CHIKUNGUNYA)
                stop_words = [
                    w
                    for w in words
                    if top_y + 4 <= w[1][1] < next_top
                    and w[0].lower()
                    in (
                        "dengue",
                        "filaria",
                        "malaria",
                        "japanese",
                        "chikungunya",
                        "health",
                        "status",
                    )
                ]
                bot_y = (
                    min((w[1][1] for w in stop_words), default=min(next_top, top_y + 22.0)) - 1.0
                )
                if bot_y > top_y + 4.0:
                    lbl_txt = _text(_words_in(words, (col_xs[0][0], top_y, col_xs[0][1], bot_y)))
                    if UPTO_RE.search(lbl_txt):
                        row_txts = [
                            _text(_words_in(words, (x0, top_y, x1, bot_y))) for x0, x1 in col_xs
                        ]
                        yield from _emit_row(dis, cols, row_txts, block_ym, page_no, seen_keys)
                        prev_bottom = bot_y
