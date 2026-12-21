"""Mumbai Police monthly crime statistics: IPC/BNS crime (page 1) and crime against women (page 2).

Page 1 has no rules from 2018 to 2022; its columns are placed by the R/D header. A blank
count reads as "0".
"""

import re
import statistics
from collections.abc import Iterable, Iterator
from itertools import pairwise

from pdfexorcist import grid
from pdfexorcist.grid import Word
from pdfexorcist.rows import unrecognized

COLS: tuple[str, ...] = (
    "reg_current",
    "det_current",
    "reg_prev",
    "det_prev",
    "reg_ytd",
    "det_ytd",
    "pct_ytd",
    "reg_prev_ytd",
    "det_prev_ytd",
    "pct_prev_ytd",
)
_RD_TOKEN = re.compile(r"^(?:R|D|REG\.?|DET\.?)$", re.I)
_R_TOKEN = re.compile(r"^(?:R|REG\.?)$", re.I)
_INT_TOKEN = re.compile(r"^\d+(?:,\d+)*$")
_LOSSY_HASH = re.compile(r"^#{3,}$")

# a label runs into the first count: "Snatching)153", "Snatching9)5", "Mejo47r)"
_GLUED_OVERFLOW = re.compile(r"^[A-Za-z]{3,}.*\d.*$")
_SECTION_NOISE = re.compile(r"ipc|bns|pocso|posco|u/s|sec\.|section", re.I)

# page 1, most specific first
_P1_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"att\.?\s*to\.?\s*c\.?\s*murder|attempt\s+to\s+(?:commit\s+)?murder", re.I),
        "Attempt to Murder",
    ),
    (re.compile(r"^murder\b", re.I), "Murder"),
    (re.compile(r"prep\.?\s*for\s*dacoity|preparation.*dacoity", re.I), "Prep for Dacoity"),
    (re.compile(r"^dacoity\b", re.I), "Dacoity"),
    (
        re.compile(r"att\.?\s*to\.?\s*c\.?\s*robbery|attempt\s+to\s+(?:commit\s+)?robbery", re.I),
        "Attempt to Robbery",
    ),
    # before Chain Snatching: "Robbery (Excluding Chain Snatching)"
    (re.compile(r"robbery.*exclud", re.I), "Robbery"),
    (re.compile(r"robbery.*chain\s*snatch|chain\s*snatch", re.I), "Chain Snatching"),
    (re.compile(r"^robbery\b", re.I), "Robbery"),
    (re.compile(r"^snatching\b", re.I), "Snatching"),
    (re.compile(r"^extortion\b", re.I), "Extortion"),
    (re.compile(r"h\.?b\.?t\.?\s*day\s*/\s*night", re.I), "Burglary (Combined)"),
    (re.compile(r"h\.?b\.?t\.?\s*day\b|house\s*breaking.*day", re.I), "Burglary (Day)"),
    (re.compile(r"h\.?b\.?t\.?\s*night|house\s*breaking.*night", re.I), "Burglary (Night)"),
    (re.compile(r"m\.?v\.?\s*theft|motor\s*vehicle\s*theft", re.I), "Motor Vehicle Theft"),
    (re.compile(r"pocket\s*picking", re.I), "Pocket Picking"),
    (re.compile(r"^thefts?\.?$|^other\s+thefts?\b", re.I), "Theft"),
    (re.compile(r"^riots?\.?|^rioting\b", re.I), "Rioting"),
    (re.compile(r"^hurt\b", re.I), "Hurt"),
    (re.compile(r"sexual\s+offences", re.I), "Sexual Offences (BNS 69)"),
    (re.compile(r"^rape\b", re.I), "Rape"),
    (re.compile(r"^molesta", re.I), "Molestation"),
    (re.compile(r"other\s+i\.?p\.?c", re.I), "Other IPC/BNS"),
    (re.compile(r"^total(?:\s+i\.?p\.?c\.?)?$", re.I), "Total IPC/BNS"),
)

# page 2, in an order that survives labels running into the next row ("509 IPC.", "u/s 498-A IPC")
_P2_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"crime\s+against\s+women", re.I), "Total Crime Against Women"),
    (re.compile(r"rape\s+with\s+pocso", re.I), "Rape with POCSO"),
    (re.compile(r"molestation\s+with\s+pocso", re.I), "Molestation with POCSO"),
    (re.compile(r"eve[\s-]*teasing\s+with\s+pocso", re.I), "Eve-Teasing with POCSO"),
    (re.compile(r"other\s+ipc\s+with\s+pocso", re.I), "Other IPC with POCSO"),
    (re.compile(r"pita\s+with\s+po[cs]{2}o", re.I), "PITA with POCSO"),
    (re.compile(r"acid\s+attack", re.I), "Acid Attack"),
    (re.compile(r"dowry.*prohibition|rohibition\s+act", re.I), "Dowry Prohibition Act"),
    (re.compile(r"dowry\s+related\s+murder", re.I), "Dowry-Related Murder"),
    (re.compile(r"dowry\s+death", re.I), "Dowry Death"),
    (re.compile(r"dowry\s+related\s+suicid", re.I), "Dowry-Related Suicide"),
    # before Murder - Other Reasons, whose top edge can overlap this row
    (re.compile(r"dowry\s+related.*(?:mental|harr?as)", re.I), "Cruelty by Husband - Dowry (498A)"),
    (
        re.compile(r"(?:mental|harr?as).*other\s+reason", re.I),
        "Cruelty by Husband - Other Reasons (498A)",
    ),
    (
        re.compile(r"murder.*other\s+reason|other\s+reasons\s+u/s\s*302|^302$", re.I),
        "Murder - Other Reasons",
    ),
    (re.compile(r"suicid\w*.*other\s+reason", re.I), "Suicide - Other Reasons"),
    (re.compile(r"outraging\s+modesty", re.I), "Outraging Modesty (354)"),
    (re.compile(r"intended\s+insult|insult\s+to\s+modesty", re.I), "Insult to Modesty (509)"),
    (re.compile(r"sexual\s+offences", re.I), "Sexual Offences (BNS 69)"),
    (re.compile(r"total\s+rape", re.I), "Total Rape"),
    (re.compile(r"total\s+kidnapping", re.I), "Total Kidnapping"),
    (re.compile(r"rape.*minor|^rape\s+u/s", re.I), "Rape (Minor)"),
    (re.compile(r"kidnapping.*minor|kidnapping\s+of\s+women", re.I), "Kidnapping (Minor)"),
)


def _cx(w: Word) -> float:
    return (w[1][0] + w[1][2]) / 2


def _expand_glued(words: list[Word], data_x0: float) -> list[Word]:
    """Split a label word that runs into the first count, such as Mejo47r)."""
    out: list[Word] = []
    for text, box in words:
        x0, top, x1, bottom = box
        if x1 >= data_x0 + 2.0 and _GLUED_OVERFLOW.match(text) and not _SECTION_NOISE.search(text):
            letters = re.sub(r"[\d,]+", "", text)
            digits = re.sub(r"[^0-9,]+", "", text)
            if letters and _INT_TOKEN.match(digits):
                sx = x0 + (x1 - x0) * len(letters) / len(text)
                out.append((letters, (x0, top, sx, bottom)))
                out.append((digits, (sx, top, x1, bottom)))
                continue
        out.append((text, box))
    return out


def _clean_int(ws: list[Word]) -> str:
    """The cell's count; 0 when blank."""
    for w in ws:
        if _LOSSY_HASH.match(w[0]):
            return w[0]
    nums = [w[0].replace(",", "") for w in ws if _INT_TOKEN.match(w[0])]
    raw = grid.text(ws)
    if not nums and raw.strip("-–— "):
        return unrecognized(raw)
    return "".join(nums) or "0"


def _has_counts(cells: list[list[Word]]) -> bool:
    """Whether a row without a known label is a data row: most cells hold a count."""
    return 2 * sum(any(_INT_TOKEN.match(w[0]) for w in ws) for ws in cells) > len(cells)


def _match_p1(label: str) -> str | None:
    s = re.sub(r"^\d{1,2}(?:\s*[.)]\s*|\s+)", "", label).strip()
    if not s:
        return None
    for pat, name in _P1_RULES:
        if pat.search(s):
            return name
    return None


def _match_p2(label: str, full_label: str, group: str | None) -> tuple[str | None, str | None]:
    """The row's head and the group (rape, kidnapping) its Major and Total rows belong to."""
    if re.search(r"crime\s+against\s+women", full_label, re.I):
        return "Total Crime Against Women", None
    s = re.sub(r"^\d{1,2}(?:\s*[.)]\s*|\s+)", "", label).strip()
    if not s:
        return None, group
    for pat, name in _P2_RULES:
        if pat.search(s):
            if name == "Rape (Minor)":
                return name, "rape"
            if name == "Kidnapping (Minor)":
                return name, "kidnapping"
            if name in ("Total Rape", "Total Kidnapping"):
                return name, None
            return name, group
    if re.search(r"\bmajor\b", s, re.I):
        if group == "rape":
            return "Rape (Major)", group
        if group == "kidnapping":
            return "Kidnapping (Major)", group
    if re.match(r"^total\b", s, re.I):
        if group == "rape":
            return "Total Rape", None
        if group == "kidnapping":
            return "Total Kidnapping", None
    return None, group


def _find_ruled_header(
    words: list[Word], xs: list[float], bands: list[tuple[float, float]]
) -> tuple[int, int] | None:
    """(header band, first count column) of the R/D header."""
    n_cols = len(xs) - 1
    for b_idx, (top, bot) in enumerate(bands[:12]):
        rd_cols: list[tuple[int, list[str]]] = []
        for c_idx in range(n_cols):
            toks = [w[0] for w in grid.words_in(words, (xs[c_idx], top, xs[c_idx + 1], bot))]
            rd_toks = [t for t in toks if _RD_TOKEN.match(t)]
            if rd_toks:
                rd_cols.append((c_idx, rd_toks))
        if len(rd_cols) >= 6 and any(_R_TOKEN.match(t) for t in rd_cols[0][1]):
            first_col = rd_cols[0][0]
            if first_col >= 1 and n_cols >= first_col + len(COLS):
                return b_idx, first_col
    return None


def _parse_ruled(
    words: list[Word], table: grid.Table, section: str, page_no: int
) -> Iterator[dict]:
    xs = grid.columns(table)
    bands = list(pairwise(grid.bands(table)))
    hdr = _find_ruled_header(words, xs, bands)
    if hdr is None:
        return
    hdr_idx, first_col = hdr
    expanded = _expand_glued(words, xs[first_col])
    group: str | None = None

    for top, bot in bands[hdr_idx + 1 :]:
        row = grid.in_band(expanded, top, bot)
        lbl_main = grid.text(grid.words_in(row, (xs[first_col - 1], top, xs[first_col], bot)))
        lbl_all = grid.text(grid.words_in(row, (xs[0], top, xs[first_col], bot)))
        if section == "ipc":
            head = _match_p1(lbl_main) or _match_p1(lbl_all)
        else:
            head, group = _match_p2(lbl_main, lbl_all, group)
        cells = [
            grid.words_in(row, (xs[first_col + j], top, xs[first_col + j + 1], bot))
            for j in range(len(COLS))
        ]
        if not head:
            if not _has_counts(cells):
                continue
            head = unrecognized(lbl_all)
        for col_name, cell_words in zip(COLS, cells, strict=True):
            yield {
                "section": section,
                "head": head,
                "col": col_name,
                "value": _clean_int(cell_words),
                "page": page_no,
            }


def _find_unruled_columns(words: list[Word]) -> tuple[float, list[float]] | None:
    """The R/D header's bottom and the 10 column centres."""
    rd_words = [w for w in words if _RD_TOKEN.match(w[0])]
    lines = grid.by_line(rd_words, 6.0)
    rd_row = max((r for r in lines if len(r) >= 8), key=len, default=None)
    if rd_row is None:
        return None
    # current, previous, YTD and previous YTD pairs
    rd_xs = [_cx(w) for w in rd_row[:8]]
    header_bottom = max(w[1][3] for w in rd_row[:8])

    # the % columns are headed above the R/D row
    pct_xs = sorted(_cx(w) for w in words if w[0] == "%" and w[1][3] < header_bottom)
    pct_ytd_x = next((x for x in pct_xs if rd_xs[5] < x < rd_xs[6]), (rd_xs[5] + rd_xs[6]) / 2)
    pct_prev_x = next(
        (x for x in pct_xs if x > rd_xs[7]),
        rd_xs[7] + (rd_xs[7] - rd_xs[6]),
    )
    return header_bottom, [*rd_xs[:6], pct_ytd_x, *rd_xs[6:], pct_prev_x]


def _parse_unruled_p1(words: list[Word], page_no: int) -> Iterator[dict]:
    """Page 1 without rules: cells placed by column centres."""
    found = _find_unruled_columns(words)
    if found is None:
        return
    header_bottom, init_cx = found
    init_left = init_cx[0] - (init_cx[1] - init_cx[0]) * 0.55
    expanded = _expand_glued(words, init_left)

    below = [w for w in expanded if (w[1][1] + w[1][3]) / 2 > header_bottom + 1.0]
    rows = grid.by_line(below, 5.5)

    # full rows give better centres than the header
    col_samples: list[list[float]] = [[] for _ in COLS]
    for r in rows:
        nums = [_cx(w) for w in r if _INT_TOKEN.match(w[0]) and _cx(w) >= init_left]
        if len(nums) >= len(COLS):
            for j in range(len(COLS)):
                col_samples[j].append(nums[j])
    cx = [
        statistics.median(col_samples[j]) if col_samples[j] else init_cx[j]
        for j in range(len(COLS))
    ]
    left_0 = cx[0] - (cx[1] - cx[0]) * 0.55
    right_9 = cx[9] + (cx[9] - cx[8]) * 0.45
    bounds = [left_0, *((a + b) / 2 for a, b in pairwise(cx)), right_9]

    for r in rows:
        label = grid.text([w for w in r if _cx(w) < left_0])
        head = _match_p1(label)
        cells = [[w for w in r if lo <= _cx(w) < hi] for lo, hi in pairwise(bounds)]
        if not head:
            if not _has_counts(cells):
                continue
            head = unrecognized(label)
        for col_name, cell_words in zip(COLS, cells, strict=True):
            yield {
                "section": "ipc",
                "head": head,
                "col": col_name,
                "value": _clean_int(cell_words),
                "page": page_no,
            }


def parse(pages: Iterable) -> Iterator[dict]:
    """Yield one cell per section, head and column."""
    tables = grid.tables(grid.current_pdf())
    for page_no, lines in pages:
        words = grid.words(lines)
        if not words:
            continue
        title = grid.text(words[:40]).lower()
        if "against women" in title or (page_no == 2 and "i.p.c." not in title):
            section = "women"
        elif "i.p.c" in title or "ipc" in title or page_no == 1:
            section = "ipc"
        else:
            continue

        page_tables = tables.get(page_no, [])
        main = max(
            page_tables,
            key=lambda t: (t.bbox[2] - t.bbox[0]) * (t.bbox[3] - t.bbox[1]),
            default=None,
        )
        if main is not None and len(grid.columns(main)) > 12:
            yield from _parse_ruled(words, main, section, page_no)
        elif section == "ipc":
            yield from _parse_unruled_p1(words, page_no)
