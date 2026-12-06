"""Town Directory Statement VI of the 1971 District Census Handbooks, read by OCR.

Statement VI is "Trade, Commerce, Industry and Banking, 1969". It has one row per town and
the columns in FIELDS. Some books print it on one page. Others split it over facing pages:
columns 1-8 on the left page and columns 9-15 on the right page, with no town name there.

The printed row of column numbers gives each column's position. Each word goes to the
nearest column. A right page's rows are joined to the left page's rows by their order.
"""

import logging
import re
from collections.abc import Iterable, Iterator

from pdfexorcist.cells import cell_box, token_boxes

logger = logging.getLogger(__name__)

FIELDS = {
    2: "town",
    **{c: f"imported_{c - 2}" for c in (3, 4, 5)},
    **{c: f"exported_{c - 5}" for c in (6, 7, 8)},
    **{c: f"manufactured_{c - 8}" for c in (9, 10, 11)},
    12: "banks",
    13: "agricultural_credit_societies",
    14: "non_agricultural_credit_societies",
    15: "remarks",
}
COUNTS = (12, 13, 14)
MAX_COLUMN = 40  # the widest Town Directory statement has fewer columns
HEADING = re.compile(r"(?i)trade.{0,8}commerce|banking|statement\W*vi\b")
LOOKALIKES = str.maketrans("IlJjZzOoSs", "1111220055")  # OCR of a printed digit
NIL = re.compile(r"^[.…:;·•'`,_~\-–—]+$")  # printed dots or a dash: nothing in this cell
END = re.compile(r"(?i)^\W*(sources?|note|statement|population\b|\*)")
# "See Allahabad City Urban Agglomeration": the town's figures are printed on another row
REFERRED = re.compile(r"(?i)agglom|constitu|\bsee\b.*\b(city|urban)\b")
NUMBERS_BELOW = 8  # points below the column numbers that are still the column numbers
NAME_REACH = 0.65  # how far towards column 3 a town name may run
SAME_LINE = 5  # points: a right page's line may sit this far above the left page's row


def _number(token: str) -> int | None:
    """The column number a token reads as, or None."""
    text = token.strip(".,()[]{}*").translate(LOOKALIKES)
    return int(text) if re.fullmatch(r"\d{1,2}", text) and 0 <= int(text) <= MAX_COLUMN else None


def _words(line: list) -> list[tuple[float, str]]:
    """A line's words as (centre x, text), left to right."""
    words = []
    for x, text, box in token_boxes(line):
        words.append(((box[0] + box[2]) / 2 if box else x, text))
    return sorted(words)


def _column_row(words: list[tuple[float, str]]) -> dict[int, float] | None:
    """{column number: x} if this line is the printed row of column numbers."""
    found: dict[int, float] = {}
    for x, text in words:
        n = _number(text)
        if n is not None and (not found or n > max(found)):
            found[n] = x
    return found if len(found) >= 4 and len(found) >= 0.6 * len(words) else None


def _centres(found: dict[int, float], first: int, last: int) -> dict[int, float]:
    """Every column's x from those read: between two read columns, or past the end."""
    known = sorted(found)
    step = (found[known[-1]] - found[known[0]]) / (known[-1] - known[0])
    out = {}
    for c in range(first, last + 1):
        below = [k for k in known if k <= c]
        above = [k for k in known if k >= c]
        if below and above and below[-1] != above[0]:
            lo, hi = below[-1], above[0]
            out[c] = found[lo] + (found[hi] - found[lo]) * (c - lo) / (hi - lo)
        else:
            k = below[-1] if below else above[0]
            out[c] = found[k] + step * (c - k)
    return out


def _span(found: dict[int, float]) -> tuple[int, int]:
    """(first, last) column of this table: a whole table, a left page or a right page."""
    if min(found) >= 7:
        return 9, max(14, max(found))
    if max(found) <= 9:
        return 1, 8
    return 1, max(14, max(found))


def _value(column: int, words: list[str]) -> str | None:
    """A cell's text, "-" for a printed blank, or None when no mark was read there.

    A cell with nothing read gets no vote. Engines often miss a small lone digit, so filling
    it with "-" would let them agree on a blank that is really a number."""
    if not words:
        return None
    kept = [w for w in words if not NIL.match(w)]
    text = re.sub(r"-\s+", "", " ".join(kept)).strip()
    if not text:
        return "-"
    text = text.strip(".,:;'")  # a speck beside a word or a digit
    if column not in COUNTS:
        return text
    text = text.translate(LOOKALIKES)
    return text if text.isdigit() else None  # a wrapped word from the column beside it


def _table(lines: list) -> tuple[dict[int, float], int, int, list, float] | None:
    """Statement VI on this page: column centres, first, last, body, height of column numbers."""
    heading = next((i for i, ln in enumerate(lines) if HEADING.search(_joined(ln))), None)
    if heading is None:
        return None
    for i in range(heading + 1, len(lines)):
        found = _column_row(_words(lines[i]))
        if found:
            first, last = _span(found)
            return _centres(found, first, last), first, last, lines[i + 1 :], _y(lines[i])
    return None


def _joined(line: list) -> str:
    return " ".join(str(c[1]) for c in line)


def _column(centres: dict[int, float], x: float) -> int:
    """The column nearest x. A town name is left-aligned and long, so column 2 reaches further."""
    c = min(centres, key=lambda k: abs(centres[k] - x))
    if c == 3 and 2 in centres and x < centres[2] + NAME_REACH * (centres[3] - centres[2]):
        return 2
    return c


def _y(line: list) -> float:
    """A line's height on the page."""
    ys = [(b[1] + b[3]) / 2 for c in line if (b := cell_box(c))]
    return sorted(ys)[len(ys) // 2] if ys else 0.0


def _body(centres: dict[int, float], body: list) -> Iterator[tuple[float, dict[int, list[str]]]]:
    """(height, {column: words}) of each line of the table, down to its end."""
    started = False
    for line in body:
        words = _words(line)
        if not words or END.match(_joined(line)):
            if started:
                return
            continue
        cols = [_column(centres, x) for x, _ in words]
        if started and len(words) == 1 and words[0][1].isdigit() and cols[0] not in COUNTS:
            return  # a page number under the table
        started = True
        cells: dict[int, list[str]] = {}
        for c, (_, w) in zip(cols, words, strict=True):
            cells.setdefault(c, []).append(w)
        yield _y(line), cells


def _merge(row: dict[int, list[str]], cells: dict[int, list[str]]) -> None:
    for c, words in cells.items():
        row.setdefault(c, []).extend(words)


def _left_rows(lines: list[tuple[float, dict]]) -> list[tuple[float, dict]]:
    """Rows of a table with town names. A line with no name and serial continues the row above."""
    rows: list[tuple[float, dict]] = []
    for y, cells in lines:
        if rows and abs(y - rows[-1][0]) <= SAME_LINE:  # one printed line, read as two
            _merge(rows[-1][1], cells)
        elif not rows or 1 in cells or (2 in cells and any(c >= 3 for c in cells)):
            rows.append((y, dict(cells)))
        else:
            _merge(rows[-1][1], cells)
    return rows


def _right_rows(lines: list[tuple[float, dict]], tops: list[float]) -> list[dict]:
    """Rows of a right page, each line placed by its height against the left page's rows."""
    rows: list[dict] = [{} for _ in tops]
    for y, cells in lines if tops else ():
        at = [i for i, top in enumerate(tops) if top <= y + SAME_LINE]
        _merge(rows[at[-1] if at else 0], cells)
    return rows


def _see_other(row: dict[int, list[str]]) -> str | None:
    """The town named on a row that sends the reader elsewhere, or None for an ordinary row."""
    words = [w for c in sorted(row) for w in row[c]]
    if not REFERRED.search(" ".join(words)):
        return None
    words = [w for c in sorted(row) if c >= 2 for w in row[c]]
    cut = next((i for i, w in enumerate(words) if w.lower() in ("see", "details")), len(words))
    return _town(words[:cut])


def _town(words: list[str]) -> str:
    """A town name without its serial number ("5 Kumbla", "(i) Allahabad") or a closing dash."""
    text = re.sub(r"-\s+", "", " ".join(w for w in words if not NIL.match(w)))
    text = re.sub(r"\.{2,}$", "", text)  # dots leading to the first column
    return re.sub(r"^\W*\w{0,3}\W*(?<=[\d).])\s*|^\d+\s+", "", text).strip(" -–—")


def parse(pages: Iterable) -> Iterator[dict]:
    """Yield one cell per town and column. A right page's cells carry the left page's number."""
    held: tuple[int, list[float], set[int]] | None = None  # the left page, to place a right page
    for page, lines in pages:
        table = _table(lines)
        if table is None:
            continue
        centres, first, last, body, y0 = table
        # a column-number row read as two lines leaves its second half just below
        read = [(y - y0, c) for y, c in _body(centres, body) if y - y0 > NUMBERS_BELOW]
        if first >= 9:
            if held is None or held[0] != page - 1:
                logger.warning("page %d: columns 9-15 without the page before them", page)
                continue
            rows = _right_rows(read, held[1])
            for n, row in enumerate(rows, 1):
                if n - 1 not in held[2]:
                    yield from _cells({"page": held[0], "row": n}, row, 9, last)
            continue
        placed = _left_rows(read)
        rows = [cells for _, cells in placed]
        see = {i for i, r in enumerate(rows) if _see_other(r) is not None}
        held = (page, [y for y, _ in placed], see)
        for n, row in enumerate(rows, 1):
            key = {"page": page, "row": n}
            if n - 1 in see:
                yield {**key, "column": "town", "value": _see_other(row)}
                yield {**key, "column": "note", "value": "see other row"}
            else:
                yield from _cells(key, row, 2, last)


def _cells(key: dict, row: dict[int, list[str]], first: int, last: int) -> Iterator[dict]:
    for c in range(first, last + 1):
        words = row.get(c, [])
        value = (_town(words) or None) if c == 2 else _value(c, words)
        if value is not None:
            yield {**key, "column": FIELDS[c], "value": value}
