"""Town Directory Statements I-VII of the 1971 District Census Handbooks, read by OCR.

Every statement prints a row of column numbers, so one parser reads them all. The output is
long: statement, town row, printed column number. Row 0 holds the column's heading. A table
continued on the facing page takes the statement of the table in the same place on the left.
"""

import re
from collections.abc import Iterable, Iterator

import pandas as pd
from dchb1971_statement6 import (
    LOOKALIKES,
    NIL,
    _body,
    _centres,
    _column,
    _column_row,
    _joined,
    _left_rows,
    _merge,
    _number,
    _right_rows,
    _see_other,
    _town,
    _words,
    _y,
)

TITLES = [
    ("I", r"status|growth\s+hist|functional\s+categ"),
    ("II", r"physical\s+aspect"),
    ("III", r"municipal\s+fin|civic\s+fin"),
    ("IV", r"civic"),
    ("V", r"medical.*(educ|facilit)|recreational"),
    ("VI", r"trade.{0,8}commerce|banking"),
    ("VII", r"religion|scheduled\s+castes"),
]
VILLAGE = {"VD", "PCA"}
OTHER = "UNTITLED"
ANY_TABLE = "ANY"  # every numbered table, named by its printed title
# village tables of the 1961 handbooks print no table number
UNTITLED = [
    ("VD", r"amenit|drinking|staple|education.{0,40}medical"),
    ("PCA", r"total\s+population|literate|cultivators|households"),
]
TABLE_ID = re.compile(r"(?i)(?:\btable\s*|^\W*)([A-E])\s*[-–—·.]+\s*([IVXl1]{1,4})\b")
UNINHABITED = re.compile(r"(?i)uninhab")
PLACE = re.compile(r"(?i)\b(tehsil|tahsil|taluk|police\s+station|p\.\s*s\.|block)\b")
MIN_TOTALS = 3  # rows that must add up before a page's columns count as P, M and F
FIT_ROWS = 8  # with this many rows, fit the facing page's heights to the left page's
NUMBER = re.compile(r"^[\d,]+(\.\d+)?$")
DECIMAL = re.compile(r"^(\d+)[-:·•](\d\d)$")
HEADER_LINES = 4  # lines of column headings above the column numbers, if no title is read
CONTINUES_FROM = 4  # a table whose first column number is past this continues the left page
REPEAT = -1  # a facing page's last column that repeats the serial or code ("0" or "1" printed)
WRAP_CELLS = 3  # a line filling this many columns starts a row; fewer may wrap the row above
REPEAT_GAP = 1.2  # an unnumbered repeated serial sits about this many column steps past the last


def _statement(text: str) -> str | None:
    return next((s for s, p in TITLES if re.search(f"(?i){p}", text)), None)


def _tables(
    lines: list, section: str | None = None
) -> list[tuple[int, dict[int, float], str | None, int]]:
    """Each table on a page: (line of its column numbers, numbers, statement, line it starts)."""
    out: list[tuple[int, dict[int, float], str | None, int]] = []
    start = 0
    for i, line in enumerate(lines):
        found = _column_row(_words(line))
        if not found:
            continue
        heading = section if section != ANY_TABLE else None
        for j in range(start, i):  # the last title above wins over text in earlier tables
            text = _joined(lines[j])
            heading = (
                _table_id(text) or heading
                if section == ANY_TABLE
                else (section or _statement(text) or heading)
            )
        if section == ANY_TABLE and heading is None:
            above = " ".join(_joined(lines[j]) for j in range(start, i))
            heading = next((name for name, pat in UNTITLED if re.search(f"(?i){pat}", above)), None)
        out.append((i, found, heading, start))
        start = i + 1
    return out


def _table_id(text: str) -> str | None:
    """ "A-I" from a printed title such as "TABLE A-I-AREA, HOUSES" (1961 handbooks)."""
    m = TABLE_ID.search(text)
    return f"{m[1].upper()}-{m[2].upper().replace('L', 'I').replace('1', 'I')}" if m else None


def _next_title(lines: list, after: int, numbers: int) -> int:
    """The line where the next table's heading begins, between two rows of column numbers."""
    for j in range(after + 1, numbers):
        if _statement(_joined(lines[j])) or re.search(r"(?i)\bstatement\b", _joined(lines[j])):
            return j
    return max(after + 1, numbers - HEADER_LINES)


def _value(words: list[str], column: int = 3) -> str | None:
    """A cell's text, "-" for a printed blank, None when no mark was read there."""
    if not words:
        return None
    kept = [w for w in words if not NIL.match(w)]
    text = re.sub(r"-\s+", "", " ".join(kept)).strip().strip(",:;'")
    if not text:
        return "-"
    if column > 1:  # a raised decimal point read as a hyphen or colon: "25-06", "16:81"
        text = DECIMAL.sub(r"\1.\2", text)
    digits = text.translate(LOOKALIKES)
    return digits.replace(",", "") if NUMBER.match(digits) and re.search(r"\d", text) else text


def _heads(lines: list, centres: dict[int, float]) -> Iterator[tuple[int, str]]:
    """(column, heading text) from the lines just above the column numbers."""
    words: dict[int, list[str]] = {}
    for line in lines:
        for x, w in _words(line):
            words.setdefault(_column(centres, x), []).append(w)
    for c, ws in words.items():
        yield c, " ".join(ws)


def _split_code(row: dict[int, list[str]]) -> dict[int, list[str]]:
    """A row with words moved out of the code column: "46 Chekala" read together."""
    words = row.get(1, [])
    names = [w for w in words if re.search(r"[a-z]{2}", w)]
    if not names:
        return row
    codes = [w for w in words if w not in names]
    return {**row, 1: codes, 2: names + row.get(2, [])}


def _code(row: dict[int, list[str]]) -> str | None:
    """A village's printed code as bare digits, so "7/1/2", "7:1/2" and "71/2" are one key."""
    digits = re.sub(r"\D", "", "".join(row.get(1, [])).translate(LOOKALIKES))
    half = len(digits) // 2
    if half and len(digits) % 2 == 0 and digits[:half] == digits[half:]:
        digits = digits[:half]  # a serial and a code read as one: "221221"
    return digits or None


def _keys(rows: list[dict[int, list[str]]]) -> list[int | str]:
    """Each row's key: its printed code, or its place when the code is unread or repeated."""
    codes = [_code(r) for r in rows]
    return [c if c and codes.count(c) == 1 else f"n{n}" for n, c in enumerate(codes, 1)]


def _fitted(read: list[tuple[float, dict]], tops: list[float]) -> list[tuple[float, dict]]:
    """A long facing page's lines, rescaled so its first and last lines meet the left page's.

    Two scans of a spread differ a little in scale, which adds up over 40 tight rows."""
    if len(tops) < FIT_ROWS or len(read) < FIT_ROWS or read[-1][0] <= read[0][0]:
        return read
    scale = (tops[-1] - tops[0]) / (read[-1][0] - read[0][0])
    return [(tops[0] + (y - read[0][0]) * scale, c) for y, c in read]


def _repeat_x(line: list, found: dict[int, float]) -> float | None:
    """x of a column numbered 0 or 1 printed after the last column: the serial or code again."""
    last = found[max(found)]
    return next((x for x, t in _words(line) if _number(t) in (0, 1) and x > last), None)


def _ids(row: dict[int, list[str]]) -> set[str]:
    """A left row's serial and code as digits, to find its facing-page row."""
    out = {re.sub(r"\D", "", "".join(row.get(c, [])).translate(LOOKALIKES)) for c in (0, 1)}
    return out - {""}


def _by_repeat(
    read: list[tuple[float, dict]], ids: list[set[str]], tops: list[float], last: int
) -> list[dict]:
    """Facing-page rows joined to left rows by the repeated serial or code, else by height.

    Words in the repeat column that match no left row go back to the last column."""
    rows: list[dict] = [{} for _ in ids]
    at: int | None = None
    loose = []
    for y, cells in read:
        cells = dict(cells)
        words = cells.pop(REPEAT, [])
        mark = re.sub(r"\D", "", "".join(words).translate(LOOKALIKES))
        near = [n for n, i in enumerate(ids) if mark and mark in i]
        if near:  # sub-serials restart in each group ("1, 2, 3"): take the nearest such row
            at = min(near, key=lambda n: abs(tops[n] - y))
        elif words:
            cells[last] = cells.get(last, []) + words
            at = None if len(cells) >= WRAP_CELLS else at
        elif len(cells) >= WRAP_CELLS:  # a full line whose serial was not read: a row of its own
            at = None
        if at is None:
            loose.append((y, cells))
        else:
            _merge(rows[at], cells)
    for n, cells in enumerate(_right_rows(loose, tops)):
        _merge(rows[n], cells)
    return rows


def parse_village(pages: Iterable) -> Iterator[dict]:
    """Village Directory pages, as named by the book's contents."""
    return parse(pages, "VD")


def parse_pca(pages: Iterable) -> Iterator[dict]:
    """Primary Census Abstract pages, as named by the book's contents."""
    return parse(pages, "PCA")


def parse(pages: Iterable, section: str | None = None) -> Iterator[dict]:
    """Yield one cell per statement, town row and printed column.

    Args:
        pages: (page number, lines) of each page.
        section: "VD" or "PCA" for those sections; None reads a statement's title (Town Directory).
    """
    carried: str | None = None
    carried_page = 0
    held: dict[int, tuple] = {}  # table place -> the left table
    for page, lines in pages:
        tables = _tables(lines, section)
        kept: dict[int, tuple] = {}
        for k, (i, found, heading, start) in enumerate(tables):
            if section == ANY_TABLE:  # a table continued over pages keeps the last title read
                heading = heading or (
                    carried if carried_page == page - 1 or carried_page == page else OTHER
                )
                carried, carried_page = heading, page
            repeat = None
            rest = [n for n in found if n != 0]
            if (
                0 in found and rest and min(rest) > CONTINUES_FROM
            ):  # "S.No 15 16 ..." on a facing page
                repeat = found[0]
                found = {n: x for n, x in found.items() if n != 0}
            first, last = (
                (0 if 0 in found else 1 if min(found) <= CONTINUES_FROM else min(found)),
                max(found),
            )
            centres = _centres(found, first, last)
            if first > 1 and repeat is None:  # printed "0"/"1" after the last column, or unnumbered
                step = (centres[last] - centres[first]) / max(1, last - first)
                repeat = _repeat_x(lines[i], found) or centres[last] + REPEAT_GAP * step
            if repeat is not None:
                centres[REPEAT] = repeat
            stop = _next_title(lines, i, tables[k + 1][0]) if k + 1 < len(tables) else len(lines)
            y0 = _y(lines[i])
            read = [(y - y0, c) for y, c in _body(centres, lines[i + 1 : stop]) if y - y0 > 8]
            continued = first > 1
            left = held.get(k) if continued else None
            if continued and (left is None or left[0] != page - 1):
                continue
            if left is not None:
                statement, tops, see, keys = left[1], left[2], left[3], left[4]
                if repeat is not None:
                    rows = _by_repeat(_fitted(read, tops), left[5], tops, last)
                else:
                    rows = _right_rows(_fitted(read, tops), tops)
                base = left[0]
            elif heading is not None:
                placed = _left_rows(read)
                rows = [c for _, c in placed]
                if heading in VILLAGE:
                    rows = [_split_code(r) for r in rows]
                see = {n for n, r in enumerate(rows) if _see_other(r) is not None}
                statement, base = heading, page
                keys = _keys(rows) if heading in VILLAGE else list(range(1, len(rows) + 1))
                kept[k] = (
                    page,
                    statement,
                    [y for y, _ in placed],
                    see,
                    keys,
                    [_ids(r) for r in rows],
                )
            else:
                continue
            key = {"statement": statement, "page": base}
            if heading in VILLAGE and left is None:  # which tahsil or police station
                place = next(
                    (_joined(ln) for ln in lines[start:i] if PLACE.search(_joined(ln))), None
                )
                if place:
                    yield {**key, "row": 0, "col": 0, "value": re.sub(r"\s+", " ", place).strip()}
            for c, text in _heads(lines[max(start, i - 6) : i], centres):
                yield {**key, "row": 0, "col": c, "value": text}
            for n, row in enumerate(rows, 1):
                at = {**key, "row": keys[n - 1]}
                if n - 1 in see:
                    if left is None:
                        yield {**at, "col": 2, "value": _see_other(row) or "-"}
                        yield {**at, "col": 0, "value": "see other row"}
                    continue
                if any(UNINHABITED.search(w) for ws in row.values() for w in ws):
                    yield {**at, "col": 0, "value": "uninhabited"}
                    row = {c: ws for c, ws in row.items() if c <= 3}
                for c in range(max(first, 1), last + 1):
                    value = _town(row.get(c, [])) or None if c == 2 else _value(row.get(c, []), c)
                    if value is not None:
                        yield {**at, "col": c, "value": value}
        held = kept


def males_and_females(df: pd.DataFrame) -> pd.Series:
    """Flag PCA rows whose total is not males plus females.

    Books place the three columns differently (5-7 or 6-8), so each page uses the three
    adjacent columns that add up on most of its rows. A page with no such columns is not judged.
    """
    flagged = pd.Series(False, index=df.index)
    pca = df[df.statement == "PCA"].assign(
        n=lambda d: pd.to_numeric(d.value, errors="coerce"), c=lambda d: d.col.astype(int)
    )
    for _, page in pca[pca.row.astype(str) != "0"].groupby("page"):
        w = page.pivot_table(index="row", columns="c", values="n", aggfunc="first")
        best, hits = None, 0
        for c in range(3, 9):
            t = w.reindex(columns=[c, c + 1, c + 2]).dropna()
            ok = int(t[c].eq(t[c + 1] + t[c + 2]).sum())
            if ok > hits:
                best, hits = c, ok
        if best is None or hits < MIN_TOTALS:
            continue
        t = w.reindex(columns=[best, best + 1, best + 2]).dropna()
        off = t.index[t[best].ne(t[best + 1] + t[best + 2])]
        hit = page[page.row.isin(off) & page.c.isin([best, best + 1, best + 2])].index
        flagged.loc[hit] = True
    return flagged
