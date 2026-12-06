"""Punjab Health NVBDCP surveillance tables (2007-2013, 14 archived PDF layouts).

Auto-detects and parses all six surveillance table families from Punjab DHS NVBDCP:
1. Monthwise Trends of Malaria and Dengue (state monthly 2010-2013 + upto Sep totals)
2. Monthly 20-district Malaria Agenda tables (population, BSC/tested, positive, Pf, MBER)
3. Monthly 20-district Dengue tables (suspected, confirmed, deaths across 4 periods)
4. Multi-year 20-district Dengue Cases & Deaths (2008-2011, per_dengue.pdf)
5. Multi-year 20-district Malaria API / ABER (2007-2011, per_api_nvbdcp.pdf & per_ABER.pdf)
6. Multi-year State Malaria (2007-2011, per_mal_nvbdcp.pdf) & Chikungunya (PER_CHI.PDF)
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
    "sep": 9, "sept": 9, "september": 9, "oct": 10, "october": 10,
    "nov": 11, "november": 11, "dec": 12, "december": 12,
}  # fmt: skip
YEAR_RE = re.compile(r"\b(20\d{2})\b")
NUM_RE = re.compile(r"^-?\d[\d,]*(?:\.\d+)?$")
PERIOD_RE = re.compile(r"(up\s*to|during)\s+([a-z]+)[\s.,-]+(20\d{2})", re.I)
BANNER_DATE_RE = re.compile(
    r"\b(jan(?:uary)?|feb(?:ruary|uary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|"
    r"aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
    r"[\s.,-]+(20\d{2})\b",
    re.I,
)
TOTAL_RE = re.compile(r"\btotal\b", re.I)

# Invariant column numbers in Punjab monthly Malaria agenda tables:
# (col_num, col_name, granularity, year_offset, kind)
MAL_COL_SPEC: list[tuple[str, str, str, int, str]] = [
    ("2", "population", "monthly", 0, "count"),
    ("2", "population", "ytd", 0, "count"),
    ("6", "tested", "ytd", -1, "count"),
    ("7", "tested", "monthly", 0, "count"),
    ("8", "tested", "ytd", 0, "count"),
    ("13", "cases", "ytd", -1, "count"),
    ("14", "cases", "monthly", 0, "count"),
    ("15", "cases", "ytd", 0, "count"),
    ("16", "pf", "ytd", -1, "count"),
    ("17", "pf", "monthly", 0, "count"),
    ("18", "pf", "ytd", 0, "count"),
    ("19", "mber", "monthly", 0, "rate"),
    ("20", "mber", "ytd", 0, "rate"),
]

STATE_MAL_COLS: tuple[tuple[str, str], ...] = (
    ("population", "count"), ("tested", "count"), ("cases", "count"),
    ("pf", "count"), ("aber", "rate"), ("api", "rate"),
    ("spr", "rate"), ("sfr", "rate"), ("deaths", "count"),
)  # fmt: skip


def _words_in(
    words: list[Word], box: Box, pad: float = 0.5, top_anchor: bool = False
) -> list[Word]:
    x0, y0, x1, y1 = box
    out = []
    for w in words:
        wx0, wy0, wx1, wy1 = w[1]
        cx = (wx0 + wx1) / 2
        if not (x0 - pad <= cx <= x1 + pad):
            continue
        if top_anchor:
            if y0 <= wy0 < y1:
                out.append(w)
        elif y0 - pad <= (wy0 + wy1) / 2 <= y1 + pad:
            out.append(w)
    return sorted(out, key=lambda w: (round(w[1][1] / 3), w[1][0]))


def _text(words: list[Word]) -> str:
    return re.sub(r"\s+", " ", " ".join(w[0] for w in words)).strip()


def _row_cells(table: grid.Table, band: tuple[float, float]) -> list[Box]:
    cy = (band[0] + band[1]) / 2
    return sorted((c for c in table.cells if c[1] <= cy <= c[3]), key=lambda c: c[0])


def _clean_num(raw: str, is_int: bool) -> str | None:
    s = raw.replace(",", "").strip()
    if not s or s in ("-", "--", "–", "—") or not NUM_RE.match(s):
        return None
    return str(int(s)) if is_int and re.fullmatch(r"\d+", s) else s


def _month_num(token: str) -> int | None:
    return MONTH_MAP.get(re.sub(r"[^a-z]", "", token.lower()))


def _clean_district(raw: str) -> str:
    s = re.sub(r"\s+", " ", raw).strip()
    return "Total" if TOTAL_RE.search(s) else s


def _emit(
    table_type: str,
    disease: str,
    granularity: str,
    year: str,
    month: str,
    district: str,
    col: str,
    value: str,
    kind: str,
    page: int,
    check_districts: str = "0",
) -> dict:
    return {
        "table_type": table_type,
        "disease": disease,
        "granularity": granularity,
        "year": year,
        "month": month,
        "district": district,
        "col": col,
        "value": value,
        "kind": kind,
        "check_districts": check_districts,
        "page": page,
    }


def _heading_above(words: list[Word], top_y: float, max_gap: float = 120.0) -> str:
    above = [w for w in words if top_y - max_gap <= w[1][3] <= top_y + 2]
    above.sort(key=lambda w: (round(w[1][1] / 4), w[1][0]))
    return _text(above)


def _parse_monthwise_trends(
    tables: list[grid.Table], words: list[Word], page_no: int
) -> Iterator[dict]:
    disease = "Malaria"
    for table in tables:
        heading = _heading_above(words, table.bbox[1], max_gap=80.0).lower()
        if "dengue" in heading:
            disease = "Dengue"
        elif "malaria" in heading:
            disease = "Malaria"
        bands = list(pairwise(grid.bands(table)))
        if len(bands) < 2:
            continue
        hdr = [_text(_words_in(words, c)) for c in _row_cells(table, bands[0])]
        if len(hdr) == 14 and "january" in " ".join(hdr).lower():
            col_keys = [
                "Total" if h.lower() == "total" else str(_month_num(h) or h) for h in hdr[1:]
            ]
            for band in bands[1:]:
                cells = _row_cells(table, band)
                if len(cells) != 14:
                    continue
                yr = _text(_words_in(words, cells[0]))
                if not YEAR_RE.fullmatch(yr):
                    continue
                for mkey, cell in zip(col_keys, cells[1:], strict=True):
                    val = _clean_num(_text(_words_in(words, cell)), is_int=True)
                    if val is not None:
                        yield _emit(
                            "monthwise_trends",
                            disease,
                            "monthly",
                            yr,
                            mkey,
                            "Total",
                            "cases",
                            val,
                            "count",
                            page_no,
                        )
        elif len(hdr) == 2 and "upto" in hdr[1].lower():
            mstr = str(_month_num(hdr[1].split()[-1]) or 9)
            for band in bands[1:]:
                cells = _row_cells(table, band)
                if len(cells) != 2:
                    continue
                yr = _text(_words_in(words, cells[0]))
                val = _clean_num(_text(_words_in(words, cells[1])), is_int=True)
                if YEAR_RE.fullmatch(yr) and val is not None:
                    yield _emit(
                        "monthwise_trends_ytd",
                        disease,
                        "ytd",
                        yr,
                        mstr,
                        "Total",
                        "cases",
                        val,
                        "count",
                        page_no,
                    )


def _find_col_num_row(
    table: grid.Table, bands: list[tuple[float, float]], words: list[Word]
) -> tuple[int, list[tuple[str, float, float]]] | None:
    for bi, band in enumerate(bands[:7]):
        cells = _row_cells(table, band)
        txts = [_text(_words_in(words, c)) for c in cells]
        if "1" in txts and "2" in txts and "6" in txts:
            return bi, [(t, c[0], c[2]) for t, c in zip(txts, cells, strict=True)]
    return None


def _parse_monthly_malaria(table: grid.Table, words: list[Word], page_no: int) -> Iterator[dict]:
    bands = list(pairwise(grid.bands(table)))
    found = _find_col_num_row(table, bands, words)
    if not found:
        return
    col_row_i, col_specs = found

    hdr_txt = (
        _heading_above(words, table.bbox[1], max_gap=100.0)
        + " "
        + " ".join(
            _text(_words_in(words, c)) for b in bands[:col_row_i] for c in _row_cells(table, b)
        )
    )
    dm = BANNER_DATE_RE.search(hdr_txt)
    if not dm:
        return
    rep_month, rep_year = _month_num(dm[1]), int(dm[2])
    if rep_month is None:
        return

    col_x = {cn: (x0, x1) for cn, x0, x1 in col_specs if cn}
    sno_x, dist_x = (col_specs[0][1], col_specs[0][2]), col_x.get("1")
    if dist_x is None:
        return

    for y0, y1 in bands[col_row_i + 1 :]:
        sno_txt = _text(_words_in(words, (sno_x[0], y0, sno_x[1], y1)))
        d_txt = _text(_words_in(words, (dist_x[0], y0, dist_x[1], y1), top_anchor=True))
        if TOTAL_RE.search(sno_txt) or TOTAL_RE.search(d_txt):
            dist = "Total"
        elif d_txt and re.match(r"^\d+$", sno_txt):
            dist = _clean_district(d_txt)
        else:
            continue

        for cn, col_name, gran, yr_off, kind in MAL_COL_SPEC:
            if cn not in col_x:
                continue
            x0, x1 = col_x[cn]
            val = _clean_num(_text(_words_in(words, (x0, y0, x1, y1))), is_int=(kind == "count"))
            if val is not None:
                yield _emit(
                    "monthly_malaria",
                    "Malaria",
                    gran,
                    str(rep_year + yr_off),
                    str(rep_month),
                    dist,
                    col_name,
                    val,
                    kind,
                    page_no,
                    check_districts="1" if kind == "count" else "0",
                )


def _parse_monthly_dengue(table: grid.Table, words: list[Word], page_no: int) -> Iterator[dict]:
    bands = list(pairwise(grid.bands(table)))
    found = _find_col_num_row(table, bands, words)
    if not found:
        return
    col_row_i, col_specs = found

    periods: list[tuple[str, int, int, float, float]] = []
    for b in bands[:col_row_i]:
        for c in _row_cells(table, b):
            m = PERIOD_RE.search(_text(_words_in(words, c)))
            if not m:
                continue
            mo = _month_num(m[2])
            if mo is not None:
                gran = "monthly" if m[1].lower() == "during" else "ytd"
                periods.append((gran, int(m[3]), mo, c[0], c[2]))
    if not periods:
        return

    # Deduplicate periods with identical (gran, yr, mo), keeping the rightmost (e.g. Jan 2013)
    seen_p = {(p[0], p[1], p[2]): p for p in periods}
    unique_periods = sorted(seen_p.values(), key=lambda p: p[3])

    sub_map = {"suspected": "suspected", "confirmed": "cases", "deaths": "deaths"}
    val_cols: list[tuple[str, str, str, str, float, float]] = []
    for c in _row_cells(table, bands[col_row_i - 1]):
        tag = _text(_words_in(words, c)).lower()
        if tag not in sub_map:
            continue
        cx = (c[0] + c[2]) / 2
        parent = next((p for p in unique_periods if p[3] - 1 <= cx <= p[4] + 1), None)
        if parent:
            gran, yr, mo, _, _ = parent
            val_cols.append((gran, str(yr), str(mo), sub_map[tag], c[0], c[2]))

    sno_x, dist_x = (col_specs[0][1], col_specs[0][2]), (col_specs[1][1], col_specs[1][2])
    for y0, y1 in bands[col_row_i + 1 :]:
        sno_txt = _text(_words_in(words, (sno_x[0], y0, sno_x[1], y1)))
        d_txt = _text(_words_in(words, (dist_x[0], y0, dist_x[1], y1), top_anchor=True))
        if TOTAL_RE.search(sno_txt) or TOTAL_RE.search(d_txt):
            dist = "Total"
        elif d_txt and re.match(r"^\d+$", sno_txt):
            dist = _clean_district(d_txt)
        else:
            continue
        for gran, yr, mo, col_name, x0, x1 in val_cols:
            val = _clean_num(_text(_words_in(words, (x0, y0, x1, y1))), is_int=True)
            if val is not None:
                yield _emit(
                    "monthly_dengue",
                    "Dengue",
                    gran,
                    yr,
                    mo,
                    dist,
                    col_name,
                    val,
                    "count",
                    page_no,
                    check_districts="1",
                )


def _parse_per_dengue(table: grid.Table, words: list[Word], page_no: int) -> Iterator[dict]:
    bands = list(pairwise(grid.bands(table)))
    years = [
        (m[1], c[0], c[2])
        for c in _row_cells(table, bands[0])
        if (m := YEAR_RE.search(_text(_words_in(words, c))))
    ]
    val_cols: list[tuple[str, str, float, float]] = []
    hdr_cells = _row_cells(table, bands[1])
    for c in hdr_cells:
        tag = _text(_words_in(words, c)).lower()
        if tag in ("cases", "deaths"):
            cx = (c[0] + c[2]) / 2
            yr = next((y for y, x0, x1 in years if x0 - 1 <= cx <= x1 + 1), None)
            if yr:
                val_cols.append((yr, tag, c[0], c[2]))
    sno_x, dist_x = (hdr_cells[0][0], hdr_cells[0][2]), (hdr_cells[1][0], hdr_cells[1][2])
    for y0, y1 in bands[2:]:
        s_txt = _text(_words_in(words, (sno_x[0], y0, sno_x[1], y1)))
        d_txt = _text(_words_in(words, (dist_x[0], y0, dist_x[1], y1), top_anchor=True))
        raw_d = f"{s_txt} {d_txt}".strip() if TOTAL_RE.search(f"{s_txt} {d_txt}") else d_txt
        if not raw_d:
            continue
        dist = _clean_district(raw_d)
        for yr, col_name, x0, x1 in val_cols:
            val = _clean_num(_text(_words_in(words, (x0, y0, x1, y1))), is_int=True)
            if val is not None:
                yield _emit(
                    "per_dengue",
                    "Dengue",
                    "annual",
                    yr,
                    "",
                    dist,
                    col_name,
                    val,
                    "count",
                    page_no,
                    check_districts="1",
                )


def _parse_per_rate(
    table: grid.Table, words: list[Word], page_no: int, metric: str
) -> tuple[list[tuple[str, float, float]], list[dict]]:
    bands = list(pairwise(grid.bands(table)))
    hdr = _row_cells(table, bands[1])
    year_cols = [
        (t, c[0], c[2]) for c in hdr[2:] if YEAR_RE.fullmatch(t := _text(_words_in(words, c)))
    ]
    sno_x, dist_x = (hdr[0][0], hdr[0][2]), (hdr[1][0], hdr[1][2])
    out: list[dict] = []
    for y0, y1 in bands[2:]:
        s_txt = _text(_words_in(words, (sno_x[0], y0, sno_x[1], y1)))
        d_txt = _text(_words_in(words, (dist_x[0], y0, dist_x[1], y1), top_anchor=True))
        raw_d = f"{s_txt} {d_txt}".strip() if TOTAL_RE.search(f"{s_txt} {d_txt}") else d_txt
        if not raw_d:
            continue
        dist = _clean_district(raw_d)
        for yr, x0, x1 in year_cols:
            val = _clean_num(_text(_words_in(words, (x0, y0, x1, y1))), is_int=False)
            if val is not None:
                out.append(
                    _emit(
                        f"per_{metric}",
                        "Malaria",
                        "annual",
                        yr,
                        "",
                        dist,
                        metric,
                        val,
                        "rate",
                        page_no,
                    )
                )
    return year_cols, out


def _parse_state_table(
    table: grid.Table, words: list[Word], page_no: int, is_chi: bool
) -> Iterator[dict]:
    bands = list(pairwise(grid.bands(table)))
    cols: tuple[tuple[str, str], ...] = (
        (("cases", "count"), ("deaths", "count")) if is_chi else STATE_MAL_COLS
    )
    table_type, disease = (
        ("per_chi_state", "Chikungunya") if is_chi else ("per_mal_state", "Malaria")
    )
    for band in bands[1:]:
        cells = _row_cells(table, band)
        if len(cells) != len(cols) + 1:
            continue
        yr = _text(_words_in(words, cells[0]))
        if not YEAR_RE.fullmatch(yr):
            continue
        for (col_name, kind), cell in zip(cols, cells[1:], strict=True):
            val = _clean_num(_text(_words_in(words, cell)), is_int=(kind == "count"))
            if val is not None:
                yield _emit(
                    table_type, disease, "annual", yr, "", "Total", col_name, val, kind, page_no
                )


def parse(pages: Iterable) -> Iterator[dict]:
    """Yield Punjab NVBDCP cells keyed by table, disease, period, district and col."""
    tables = grid.tables(grid.current_pdf())
    aber_year_cols: list[tuple[str, float, float]] = []
    aber_metric: str | None = None

    for page_no, lines in pages:
        words = grid.words(lines)
        page_text = _text(words).lower()
        page_tables = tables.get(page_no, [])

        # Page 2 overflow Total row for per_ABER.pdf (unruled single line)
        if not page_tables and aber_metric and aber_year_cols and "total punjab" in page_text:
            for yr, x0, x1 in aber_year_cols:
                val = _clean_num(_text(_words_in(words, (x0 - 15, 0, x1 + 15, 300))), is_int=False)
                if val is not None:
                    yield _emit(
                        f"per_{aber_metric}",
                        "Malaria",
                        "annual",
                        yr,
                        "",
                        "Total",
                        aber_metric,
                        val,
                        "rate",
                        page_no,
                    )
            continue

        if "trend of malaria cases" in page_text or "trend of dengue cases" in page_text:
            yield from _parse_monthwise_trends(page_tables, words, page_no)
            continue

        for table in page_tables:
            bands = list(pairwise(grid.bands(table)))
            if len(bands) < 3:
                continue
            head = " ".join(
                _text(_words_in(words, c)) for b in bands[:5] for c in _row_cells(table, b)
            ).lower()
            if "expenditure" in head or "balance" in head:
                continue
            if "blood slides collected" in head and (
                "mber" in page_text or "rebm" in page_text or "annual target" in head
            ):
                yield from _parse_monthly_malaria(table, words, page_no)
            elif (
                "suspected" in head and "confirmed" in head and "dengue" in (head + " " + page_text)
            ):
                yield from _parse_monthly_dengue(table, words, page_no)
            elif "dengue cases in punjab" in page_text and "cases" in head and "deaths" in head:
                yield from _parse_per_dengue(table, words, page_no)
            elif ("aber" in page_text or "api" in page_text) and len(
                _row_cells(table, bands[1])
            ) == 7:
                metric = "aber" if "annual blood examination rate" in page_text else "api"
                aber_year_cols, rows = _parse_per_rate(table, words, page_no, metric)
                aber_metric = metric
                yield from rows
            elif "pf case" in head and "aber" in head and "spr" in head:
                yield from _parse_state_table(table, words, page_no, is_chi=False)
            elif "chikungunya" in page_text and len(_row_cells(table, bands[0])) == 3:
                yield from _parse_state_table(table, words, page_no, is_chi=True)
