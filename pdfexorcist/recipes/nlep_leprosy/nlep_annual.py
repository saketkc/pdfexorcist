"""DGHS NLEP Annual Report State/UT Annexures (1.1, 1.4, 7, 8).

The annexure tables are printed sideways in the source PDFs (no /Rotate); pdfexorcist's
preprocessing turns them upright before extraction so all three word-box engines read
every ruled grid cell left-to-right.
"""

import re
from collections.abc import Iterable, Iterator
from itertools import pairwise

from pdfexorcist import grid
from pdfexorcist.cells import Box, _inside
from pdfexorcist.grid import Word

SCHEMAS: dict[str, tuple[tuple[str, ...], set[str]]] = {
    "ann1_1": (
        (
            "population",
            "prev_prior",
            "new_pb",
            "new_mb",
            "new_total",
            "prev_pb",
            "prev_mb",
            "prev_total",
            "pr",
            "ancdr",
        ),
        {"pr", "ancdr"},
    ),
    "ann1_4": (
        (
            "new_total",
            "g1d",
            "g1d_pct",
            "g2d",
            "g2d_pct",
            "tx_pb",
            "tx_mb",
            "rft",
            "deleted_other",
            "deleted_total",
        ),
        {"g1d_pct", "g2d_pct"},
    ),
    "ann7": (
        (
            "index_cases",
            "contacts_examined",
            "contacts_eligible_pep",
            "sdr_administered",
            "sdr_pct",
            "g2d_detected",
            "g2d_by_dlo",
            "flc_conducted",
            "flc_new_cases",
        ),
        {"sdr_pct"},
    ),
    "ann8": (
        (
            "lcdc_districts",
            "lcdc_blocks",
            "lcdc_enumerated_pop",
            "lcdc_eligible_pop",
            "lcdc_screened_pop",
            "lcdc_suspects_referred",
            "lcdc_suspects_examined",
            "lcdc_cases_confirmed",
        ),
        set(),
    ),
}

TOTAL_LABEL = re.compile(r"^(?:india|total|all\s*india|grand\s*total)$", re.I)
HEADER_LABEL = re.compile(
    r"^(?:state(?:/ut)?|name\s+of\s+states?/?\s*uts?|s\.?\s*no\.?|sl\.?(?:\s*no\.?)?|"
    r"\[\d+\]|\(\d+\)|national\s+leprosy|details\s+of\s+leprosy)$",
    re.I,
)
NUMERIC = re.compile(r"^-?\d+(?:\.\d+)?$")


def _text(words: list[Word]) -> str:
    return re.sub(r"\s+", " ", " ".join(w[0] for w in words)).strip()


def _clean_state(label: str) -> str:
    label = re.sub(r"\s*&\s*", " & ", label)
    label = re.sub(r"\s+", " ", label).strip(" *#")
    return "Total" if TOTAL_LABEL.match(label) else label


def _clean_number(raw: str) -> str | None:
    """Strip thousands spaces/commas ("54 239 725" -> "54239725"); None for blanks/dashes."""
    s = re.sub(r"[\s,]+", "", raw)
    if not s or s in ("-", "--", "–", "—", "NA", "N/A", "Nil"):
        return None
    return s if NUMERIC.match(s) else None


def _row_cells(table: grid.Table, band: tuple[float, float]) -> list[Box]:
    cy = (band[0] + band[1]) / 2
    return sorted((c for c in table.cells if c[1] <= cy <= c[3]), key=lambda c: c[0])


def _identify(header_text: str, n_cols: int) -> str | None:
    low = header_text.lower()
    if n_cols == 12 and "ancdr" in low and "cases on record" in low:
        return "ann1_1"
    if n_cols == 12 and "deformity grade" in low and ("rft" in low or "cases deleted" in low):
        return "ann1_4"
    if n_cols == 11 and ("post exposure prophylaxis" in low or "sdr administered" in low):
        return "ann7"
    if n_cols == 10 and (
        "lcdc" in low or "leprosy case detection campaign" in low or "screened" in low
    ):
        return "ann8"
    return None


def _header_info(
    table: grid.Table, words: list[Word], bands: list[tuple[float, float]]
) -> tuple[str, int, tuple[float, float], list[tuple[str, float, float]]] | None:
    """Identify the annexure and locate its state column and value column spans."""
    head_parts = []
    leaf_idx = None
    leaf_cells: list[Box] = []
    for i in range(min(4, len(bands))):
        cs = _row_cells(table, bands[i])
        txt = " ".join(_text(grid.words_in(words, c)) for c in cs)
        head_parts.append(txt)
        if len(cs) in (10, 11, 12) and leaf_idx is None:
            # Prefer the column-name band (not a numbered [1]/[2] or data band)
            first = _text(grid.words_in(words, cs[0])).lower()
            second = _text(grid.words_in(words, cs[1])).lower()
            if "s" in first or "sl" in first or "state" in second:
                leaf_idx = i
                leaf_cells = cs
    if leaf_idx is None:
        return None
    ann = _identify(" ".join(head_parts), len(leaf_cells))
    if ann is None:
        return None
    cols, _ = SCHEMAS[ann]
    if len(leaf_cells) != 2 + len(cols):
        return None
    state_span = (leaf_cells[1][0], leaf_cells[1][2])
    val_spans = [(name, c[0], c[2]) for name, c in zip(cols, leaf_cells[2:], strict=True)]
    return ann, leaf_idx + 1, state_span, val_spans


def parse(pages: Iterable) -> Iterator[dict]:
    """Yield each cell keyed by annexure, state and column."""
    tables = grid.tables(grid.current_pdf())
    for page_no, lines in pages:
        words = grid.words(lines)
        for table in tables.get(page_no, []):
            inside = [w for w in words if _inside(table.bbox, *w[1])]
            bands = list(pairwise(grid.bands(table)))
            if len(bands) < 4:
                continue
            info = _header_info(table, inside, bands)
            if info is None:
                continue
            ann, start_i, (sx0, sx1), val_spans = info
            _, rates = SCHEMAS[ann]
            for a, b in bands[start_i:]:
                cy = (a + b) / 2
                sbox = table.at((sx0 + sx1) / 2, cy) or (sx0, a, sx1, b)
                raw_state = _text(grid.words_in(inside, sbox))
                if not raw_state or HEADER_LABEL.match(raw_state):
                    continue
                state = _clean_state(raw_state)
                if not state or re.fullmatch(r"[\d\[\]()]+", state):
                    continue
                for col, cx0, cx1 in val_spans:
                    val = _clean_number(_text(grid.words_in(inside, (cx0, a, cx1, b))))
                    if val is not None:
                        yield {
                            "annexure": ann,
                            "state": state,
                            "col": col,
                            "value": val,
                            "kind": "rate" if col in rates else "count",
                            "page": page_no,
                        }
