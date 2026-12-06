"""Karnataka daily Influenza-A (H1N1) report: labs, summary, districts and annual history.

Each bulletin is a single ruled Excel-exported grid containing four stacked/side-by-side
tables: 12 sentinel labs, the state daily/previous/cumulative summary, 30 districts + BBMP
(left), and the annual H1N1 series since 2009 (right, vertically merged across district rows).
"""

import re
from collections.abc import Iterable, Iterator
from itertools import pairwise

from pdfexorcist import grid
from pdfexorcist.cells import Box, _inside
from pdfexorcist.grid import Word

INT = re.compile(r"\d+")
YEAR = re.compile(r"^20\d{2}$")
SUMMARY_COLS = (
    "day_samples",
    "day_positives",
    "prev_samples",
    "prev_positives",
    "cum_samples",
    "cum_positives",
)


def _text(words: list[Word]) -> str:
    return re.sub(r"\s+", " ", " ".join(w[0] for w in words)).strip()


def _clean_name(label: str) -> str:
    """Normalise spacing around punctuation so all engines emit identical entity keys."""
    label = re.sub(r"\s*,\s*", ", ", label)
    label = re.sub(r"\s*&\s*", " & ", label)
    label = re.sub(r"\s*\(\s*", " (", re.sub(r"\s*\)", ")", label))
    return re.sub(r"\s+", " ", label).strip()


def _number(words: list[Word], box: Box) -> str | None:
    """Last whole number in box (ignores wrapped header fragments like 's' above '0')."""
    nums = INT.findall(_text(grid.words_in(words, box)))
    return nums[-1] if nums else None


def _row_cells(table: grid.Table, band: tuple[float, float]) -> list[Box]:
    cy = (band[0] + band[1]) / 2
    return sorted((c for c in table.cells if c[1] <= cy <= c[3]), key=lambda c: c[0])


def _emit(table_name: str, entity: str, col: str, value: str | None, page: int) -> Iterator[dict]:
    if value is not None:
        yield {"table": table_name, "entity": entity, "col": col, "value": value, "page": page}


def _parse_labs(
    table: grid.Table,
    words: list[Word],
    bands: list[tuple[float, float]],
    start: int,
    end: int,
    page: int,
) -> Iterator[dict]:
    """12 sentinel reporting labs and their daily total row."""
    hdr = _row_cells(table, bands[start])
    spans: dict[str, tuple[float, float]] = {}
    for c in hdr:
        low = _text(grid.words_in(words, c)).lower()
        if "sample" in low:
            spans["day_samples"] = (c[0], c[2])
        elif "positive" in low:
            spans["day_positives"] = (c[0], c[2])
    if len(spans) != 2:
        return
    for a, b in bands[start + 1 : end]:
        cells = _row_cells(table, (a, b))
        if len(cells) < 2:
            continue
        sl = _text(grid.words_in(words, cells[0]))
        if sl.isdigit():
            entity = _clean_name(_text(grid.words_in(words, cells[1])))
        elif not sl:
            entity = "Total"
        else:
            continue
        if not entity:
            continue
        for col, (x0, x1) in spans.items():
            yield from _emit("lab", entity, col, _number(words, (x0, a, x1, b)), page)


def _parse_summary(
    table: grid.Table,
    words: list[Word],
    bands: list[tuple[float, float]],
    hdr_idx: int,
    page: int,
) -> Iterator[dict]:
    """Statewide today / previous-day / cumulative testing summary row."""
    if hdr_idx + 2 >= len(bands):
        return
    sub = _row_cells(table, bands[hdr_idx + 1])
    val_band = bands[hdr_idx + 2]
    cols = [c for c in sub if re.search(r"sample|positive", _text(grid.words_in(words, c)), re.I)]
    if len(cols) != len(SUMMARY_COLS):
        return
    for name, c in zip(SUMMARY_COLS, cols, strict=True):
        val = _number(words, (c[0], val_band[0], c[2], val_band[1]))
        yield from _emit("summary", "Karnataka", name, val, page)


def _parse_bottom(
    table: grid.Table,
    words: list[Word],
    bands: list[tuple[float, float]],
    hdr_idx: int,
    page: int,
) -> Iterator[dict]:
    """District table (left) and annual H1N1 table since 2009 (right)."""
    sub_idx = None
    for i in range(hdr_idx, min(hdr_idx + 4, len(bands))):
        txt = _text(grid.words_in(words, (table.bbox[0], bands[i][0], table.bbox[2], bands[i][1])))
        if "year" in txt.lower() and "deaths" in txt.lower():
            sub_idx = i
            break
    if sub_idx is None:
        return
    cells = _row_cells(table, bands[sub_idx])
    year_i = next(
        (i for i, c in enumerate(cells) if _text(grid.words_in(words, c)).lower() == "year"),
        None,
    )
    if year_i is None or year_i + 3 >= len(cells):
        return

    # Left half: SL No, District, Today (Positives, Deaths), spacer, Cum (Positives, Deaths)
    dist_hdr = [
        (c, _text(grid.words_in(words, c)).lower())
        for c in cells[:year_i]
        if _text(grid.words_in(words, c))
    ]
    name_cell = next((c for c, t in dist_hdr if "district" in t), None)
    val_cells = [c for c, t in dist_hdr if "positive" in t or "death" in t]
    if name_cell is None or len(val_cells) != 4:
        return
    dist_cols = list(
        zip(("day_positives", "day_deaths", "cum_positives", "cum_deaths"), val_cells, strict=True)
    )
    name_x0, name_x1 = name_cell[0], name_cell[2]

    # Right half: Year, Sample Tests, H1N1 Positives, H1N1 Deaths
    yr_cell = cells[year_i]
    ann_cols = list(
        zip(("tests", "positives", "deaths"), cells[year_i + 1 : year_i + 4], strict=True)
    )
    seen_yr: set[Box] = set()

    for a, b in bands[sub_idx + 1 :]:
        cy = (a + b) / 2
        # District row (Total cell spans SL No + Name columns)
        dbox = table.at((name_x0 + name_x1) / 2, cy) or (name_x0, a, name_x1, b)
        dname = _clean_name(_text(grid.words_in(words, dbox)))
        if dname and not re.search(r"joint director|arogya", dname, re.I):
            entity = "Total" if dname.lower() == "total" else dname
            for cname, c in dist_cols:
                yield from _emit(
                    "district", entity, cname, _number(words, (c[0], a, c[2], b)), page
                )

        # Annual row (cells may span two district bands vertically)
        ybox = table.at((yr_cell[0] + yr_cell[2]) / 2, cy)
        if ybox is None or ybox in seen_yr:
            continue
        seen_yr.add(ybox)
        yr_txt = _text(grid.words_in(words, ybox))
        if YEAR.match(yr_txt) or yr_txt.lower() == "total":
            entity = "Total" if yr_txt.lower() == "total" else yr_txt
            ycy = (ybox[1] + ybox[3]) / 2
            for cname, c in ann_cols:
                vbox = table.at((c[0] + c[2]) / 2, ycy) or (c[0], ybox[1], c[2], ybox[3])
                yield from _emit("annual", entity, cname, _number(words, vbox), page)


def parse(pages: Iterable) -> Iterator[dict]:
    """Yield each cell keyed by table, entity and column."""
    tables = grid.tables(grid.current_pdf())
    for page_no, lines in pages:
        words = grid.words(lines)
        for table in tables.get(page_no, []):
            inside = [w for w in words if _inside(table.bbox, *w[1])]
            if not re.search(
                r"influenza-a\s*\(h1n1\)|district wise information", _text(inside), re.I
            ):
                continue
            bands = list(pairwise(grid.bands(table)))
            lab_hdr = summary_hdr = dist_hdr = None
            for i, (a, b) in enumerate(bands):
                row_txt = _text(grid.words_in(inside, (table.bbox[0], a, table.bbox[2], b))).lower()
                if summary_hdr is None and "previous day total" in row_txt:
                    summary_hdr = i
                elif (
                    lab_hdr is None
                    and summary_hdr is None
                    and "samples" in row_txt
                    and "positives" in row_txt
                ):
                    lab_hdr = i
                elif dist_hdr is None and "district wise information" in row_txt:
                    dist_hdr = i
            if lab_hdr is not None and summary_hdr is not None:
                yield from _parse_labs(table, inside, bands, lab_hdr, summary_hdr, page_no)
            if summary_hdr is not None:
                yield from _parse_summary(table, inside, bands, summary_hdr, page_no)
            if dist_hdr is not None:
                yield from _parse_bottom(table, inside, bands, dist_hdr + 1, page_no)
