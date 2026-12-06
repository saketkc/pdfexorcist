"""NLEP 2013-14 District-wise ANCDR/Prevalence (5 cols) and Grade-II Deformity (3 cols).

Uses line-based parsing across all four text engines because a few district rows in the
archived ANCDR PDF lack outer grid borders. Auto-detects ANCDR vs Deformity from page 1.
"""

import re
from collections.abc import Iterable, Iterator

from pdfexorcist.rows import Page

SCHEMAS: dict[str, tuple[tuple[str, ...], set[str]]] = {
    "ancdr": (("population", "new_cases", "ancdr", "prevalence", "pr"), {"ancdr", "pr"}),
    "deformity": (("population", "g2d", "g2d_rate_per_million"), {"g2d_rate_per_million"}),
}

NUM_TOK = re.compile(r"^\d[\d,]*(?:\.\d+)?$")
SERIAL = re.compile(r"^(\d{1,3})\s+(.+)$")
TOTAL = re.compile(r"\btotal\b", re.I)
STATE_LINE = re.compile(r"^[A-Z][A-Z\s&.,()-]{2,}$")
NOISE = re.compile(
    r"national\s+leprosy|district|census|population|prevalence|deformity|ancdr|"
    r"new\s+cases|detected|march|s\.?no|division|rate\s+per|million|elimination|"
    r"eradication|for\s+the\s+year|during\s+20|end\s+of|as\s+on|no\.\s*of|grade",
    re.I,
)


def _detect_kind(pages: list[Page]) -> str:
    head = " ".join(
        " ".join(t for _, t in cells) for _, lines in pages[:2] for cells in lines[:12]
    ).lower()
    if "deformity" in head and "grade" in head:
        return "deformity"
    return "ancdr"


def _norm_state(raw: str) -> str:
    s = re.sub(r"^U\.T\.\s*OF\s+", "", raw.strip(), flags=re.I)
    s = re.sub(r"\s*&\s*", " & ", s)
    s = re.sub(r"\s+", " ", s).strip()
    if s.upper() == "DADAR & NAGAR HAVELI":
        return "DADRA & NAGAR HAVELI"
    return s.upper()


def _split_line(cells: list) -> tuple[str, list[str]]:
    words = [w for _, t in cells for w in t.split()]
    i = len(words)
    while i and NUM_TOK.match(words[i - 1]):
        i -= 1
    return " ".join(words[:i]).strip(), [w.replace(",", "") for w in words[i:]]


def parse(pages: Iterable[Page]) -> Iterator[dict]:
    """Yield each cell keyed by state, row (serial number or Total) and col."""
    page_list = list(pages)
    if not page_list:
        return
    table_kind = _detect_kind(page_list)
    cols, rates = SCHEMAS[table_kind]
    n_vals = len(cols)

    state = ""
    pending_state = ""
    pending_dist = ""
    closed = True

    for page_no, lines in page_list:
        for cells in lines:
            text = " ".join(t for _, t in cells).strip()
            if not text:
                continue
            label, vals = _split_line(cells)

            # Column index lines ("1 2 3 4 5 6 7" or "1 2")
            if not label and all(v.isdigit() and int(v) <= 7 for v in vals):
                pending_dist = ""
                continue

            # State heading lines (incl. two-line headers: DADRA & NAGAR / HAVELI, U.T. OF / ...)
            if (
                not vals
                and STATE_LINE.match(text)
                and not NOISE.search(text)
                and not TOTAL.search(text)
            ):
                pending_dist = ""
                up = re.sub(r"\s+", " ", text).strip()
                if up in ("DADRA & NAGAR", "DADAR & NAGAR", "U.T. OF"):
                    pending_state = up
                    continue
                if pending_state:
                    state = _norm_state(f"{pending_state} {up}")
                    pending_state = ""
                else:
                    state = _norm_state(up)
                closed = False
                continue

            # Wrapped first half of a district name on the line above its serial number
            # (e.g. "East Singhbhum" above "236 (Jamshedpur)")
            if (
                not vals
                and not NOISE.search(text)
                and not TOTAL.search(text)
                and not SERIAL.match(text)
            ):
                pending_dist = f"{pending_dist} {text}".strip()
                continue

            # Total row ("TOTAL=23 ...", "TOTAL = 27 ...", or bare "Total-1" for Chandigarh)
            if TOTAL.search(label):
                pending_dist = ""
                if len(vals) >= n_vals and state:
                    for col, val in zip(cols, vals[-n_vals:], strict=True):
                        yield {
                            "state": state,
                            "row": "Total",
                            "district": "Total",
                            "col": col,
                            "value": val,
                            "kind": "rate" if col in rates else "count",
                            "page": page_no,
                        }
                closed = True
                pending_state = ""
                continue

            # District row ("1 Adilabad 2825725 321 11.36 237 0.84")
            m = SERIAL.match(label)
            if m and len(vals) >= n_vals - 1:
                sno, dist = m[1], m[2].strip()
                if pending_dist:
                    dist = f"{pending_dist} {dist}".strip()
                    pending_dist = ""
                row_vals: list[str | None] | None = None
                if len(vals) >= n_vals:
                    # Keep extra numeric tokens before values (e.g. "24 Parganas") in name
                    if len(vals) > n_vals:
                        dist = f"{dist} {' '.join(vals[:-n_vals])}".strip()
                    row_vals = list(vals[-n_vals:])
                elif (
                    table_kind == "ancdr"
                    and len(vals) == 4
                    and vals[1] == "0"
                    and "." not in vals[2]
                    and "." in vals[3]
                ):
                    # Blank ANCDR when new_cases == 0 (e.g. Longding, Arunachal Pradesh)
                    row_vals = [vals[0], vals[1], None, vals[2], vals[3]]
                if row_vals is None:
                    continue
                if closed:
                    # Single-district UT printed without a separate State heading (Chandigarh)
                    state = _norm_state(dist)
                    closed = False
                for col, val in zip(cols, row_vals, strict=True):
                    if val is None:
                        continue
                    yield {
                        "state": state,
                        "row": sno,
                        "district": dist,
                        "col": col,
                        "value": val,
                        "kind": "rate" if col in rates else "count",
                        "page": page_no,
                    }
