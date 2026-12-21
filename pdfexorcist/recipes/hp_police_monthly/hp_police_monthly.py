"""Himachal Pradesh Police monthly crime trends: head-wise cases by year, through drawn cells.

The last year column counts up to the cutoff date printed in the heading.
"""

import re
from collections.abc import Iterable, Iterator
from itertools import pairwise

from pdfexorcist import grid
from pdfexorcist.grid import Word

YEAR_RE = re.compile(r"^(?:19|20)\d{2}$")
INT_RE = re.compile(r"^\d[\d,]*$")
CUTOFF_RE = re.compile(
    r"up\s*to\s*[:\-\s]*(\d{1,2})\s*[.\-/]\s*(\d{1,2})\s*[.\-/]\s*(\d{2,4})",
    re.I,
)
FALLBACK_DATE_RE = re.compile(r"(\d{1,2})\s*[.\-/]\s*(\d{1,2})\s*[.\-/]\s*(20\d{2})")

# most specific first
_HEAD_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"attempt\s+to\s+murder", re.I), "Attempt to Murder"),
    (re.compile(r"^murder\b", re.I), "Murder"),
    (re.compile(r"culpable\s+homicide", re.I), "Culpable Homicide"),
    (re.compile(r"^rape\b", re.I), "Rape"),
    (re.compile(r"kid\s*\.?\s*(?:&|and)?\s*abd|kidnapping", re.I), "Kidnapping & Abduction"),
    (re.compile(r"dowry\s+death", re.I), "Dowry Death"),
    (re.compile(r"cruelty\s+to\s+women", re.I), "Cruelty to Women"),
    (re.compile(r"molestation", re.I), "Molestation"),
    (re.compile(r"^hurt\b", re.I), "Hurt"),
    (re.compile(r"rioting|riots?", re.I), "Rioting"),
    (re.compile(r"(?:road\s+)?accident", re.I), "Road Accidents"),
    (re.compile(r"^theft\b", re.I), "Theft"),
    (re.compile(r"burglary", re.I), "Burglary"),
    (re.compile(r"dacoity", re.I), "Dacoity"),
    (re.compile(r"robbery", re.I), "Robbery"),
    (re.compile(r"other\s+i\.?p\.?c", re.I), "Other IPC"),
    (re.compile(r"nd\s*&?\s*ps", re.I), "NDPS Act"),
    (re.compile(r"sc\s*/?\s*st", re.I), "SC/ST Act"),
    (re.compile(r"p\.?\s*c\.?\s*r", re.I), "PCR Act"),
    (re.compile(r"excise", re.I), "Excise Act"),
    (re.compile(r"forest", re.I), "Forest Act"),
    (re.compile(r"\bi\.?\s*t\.?\s*act\b", re.I), "IT Act"),
    (re.compile(r"other\s+l\s*&?\s*s", re.I), "Other SLL"),
)


def _heading_above(words: list[Word], top_y: float) -> str:
    above = [w for w in words if w[1][3] <= top_y + 4.0]
    above.sort(key=lambda w: (round(w[1][1] / 4), w[1][0]))
    return grid.text(above)


def _parse_cutoff(heading: str) -> tuple[str, int, int] | None:
    m = CUTOFF_RE.search(heading) or FALLBACK_DATE_RE.search(heading)
    if not m:
        return None
    day, mon, yr = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if yr < 100:
        yr += 2000
    if not (1 <= mon <= 12 and 1 <= day <= 31 and 2000 <= yr <= 2099):
        return None
    return f"{yr:04d}-{mon:02d}-{day:02d}", yr, mon


def _canon_head(raw: str, section: str) -> str | None:
    s = re.sub(r"\s+", " ", raw).strip()
    low = s.lower()
    if not s:
        return None
    if re.search(r"g\.?\s*total|grand\s+total", low):
        return "Grand Total"
    if re.fullmatch(r"total(?:\s*\([ab]\))?", low):
        return "Total IPC" if section == "IPC" else "Total SLL"
    for pat, label in _HEAD_PATTERNS:
        if pat.search(s):
            return label
    return None


def _clean_int(raw: str) -> str | None:
    s = re.sub(r"[,\s]", "", raw)
    if not s or s in ("-", "--", "–", "—", "NIL", "nil"):
        return "0" if s.lower() == "nil" else None
    if INT_RE.fullmatch(s):
        return str(int(s))
    return None


def _parse_head_wise_table(table: grid.Table, words: list[Word], page_no: int) -> Iterator[dict]:
    heading = _heading_above(words, table.bbox[1])
    if "district-wise" in heading.lower() or "district wise" in heading.lower():
        return
    cutoff_parsed = _parse_cutoff(heading)
    if cutoff_parsed is None:
        return
    cutoff_date, report_year, report_month = cutoff_parsed

    bands = list(pairwise(grid.bands(table)))
    if len(bands) < 10:
        return

    year_cols: list[tuple[str, float, float]] = []
    hdr_band_idx = 0
    for bi, band in enumerate(bands[:5]):
        cells = grid.row_cells(table, band)
        found_yrs: list[tuple[str, float, float]] = []
        for c in cells:
            txt = grid.text(grid.words_in(words, c, pad=1.0))
            if YEAR_RE.fullmatch(txt):
                found_yrs.append((txt, c[0], c[2]))
        if len(found_yrs) >= 5:
            year_cols = found_yrs
            hdr_band_idx = bi
            break

    if not year_cols:
        return

    first_year_x0 = year_cols[0][1]
    section = "IPC"
    seen: set[tuple[str, str]] = set()

    for band in bands[hdr_band_idx + 1 :]:
        cells = grid.row_cells(table, band)
        if not cells:
            continue

        if len(cells) <= 2:
            banner = grid.text([w for c in cells for w in grid.words_in(words, c, pad=1.0)]).lower()
            if "ipc" in banner:
                section = "IPC"
            elif "local" in banner or "special" in banner:
                section = "SLL"
            continue

        left_cells = [c for c in cells if (c[0] + c[2]) / 2 < first_year_x0 - 1.0]
        if not left_cells:
            continue
        # a serial number, not a label
        cand = [grid.text(grid.words_in(words, c, pad=1.0)) for c in left_cells]
        if re.fullmatch(r"\d+\.?", cand[0]):
            cand = cand[1:]

        head = _canon_head(" ".join(cand), section)
        if head is None:
            continue

        row_section = "Grand Total" if head == "Grand Total" else section
        if (row_section, head) in seen:
            continue

        row = grid.in_band(words, band[0] - 1.0, band[1] + 1.0)
        row_vals: list[tuple[str, str]] = []
        for yr_str, x0, x1 in year_cols:
            cell_words = grid.words_in(row, (x0, band[0], x1, band[1]), pad=1.0)
            val = _clean_int(grid.text(cell_words))
            if val is not None:
                row_vals.append((yr_str, val))
        if not row_vals:
            continue

        seen.add((row_section, head))
        for yr_str, val in row_vals:
            period = "ytd" if int(yr_str) == report_year else "annual"
            yield {
                "cutoff_date": cutoff_date,
                "report_year": str(report_year),
                "report_month": str(report_month),
                "section": row_section,
                "head": head,
                "year": yr_str,
                "period": period,
                "value": val,
                "page": page_no,
            }


def parse(pages: Iterable[tuple[int, list]]) -> Iterator[dict]:
    """Yield one cell per cutoff date, section, head and year."""
    tables = grid.tables(grid.current_pdf())
    for page_no, lines in pages:
        words = grid.words(lines)
        page_text = grid.text(words).lower()
        if "head-wise" not in page_text and "head wise" not in page_text:
            continue
        if "district-wise" in page_text or "district wise" in page_text:
            continue
        for table in tables.get(page_no, []):
            yield from _parse_head_wise_table(table, words, page_no)
