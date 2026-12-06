"""IRDAI Form NL-47: Profile & Performance of Health, Personal Accident and Travel Products.

Reads ruled Form NL-47 tables across Indian general and standalone health insurers by locating
IRDAI's canonical letter row (a..q) inside the drawn grid. Each product row is keyed by its
serial number (sno) and column name.
"""

import re
from collections.abc import Iterable, Iterator
from itertools import pairwise

import pandas as pd

from pdfexorcist import check, grid
from pdfexorcist.cells import Box
from pdfexorcist.grid import Word

# IRDAI Form NL-47 column letters a..q in canonical order
LETTERS = tuple("abcdefghijklmnopq")
COL_NAMES: dict[str, str] = {
    "a": "uin",
    "b": "product",
    "c": "lives_insured",
    "d": "launch_date",
    "e": "incurred_claims_ratio_pct",
    "f": "combined_ratio_pct",
    "g": "claims_settled_pct",
    "h": "claims_repudiated_pct",
    "i": "complaints_received",
    "j": "complaints_resolved",
    "k": "policies_renewed_pct",
    "l": "policies_lt_1yr",
    "m": "policies_1_3yr",
    "n": "policies_3_5yr",
    "o": "policies_5_10yr",
    "p": "policies_ge_10yr",
    "q": "policies_total",
}
AGE_COLS = (
    "policies_lt_1yr",
    "policies_1_3yr",
    "policies_3_5yr",
    "policies_5_10yr",
    "policies_ge_10yr",
)
NUMERIC_COLS = {
    "lives_insured",
    "incurred_claims_ratio_pct",
    "combined_ratio_pct",
    "claims_settled_pct",
    "claims_repudiated_pct",
    "complaints_received",
    "complaints_resolved",
    "policies_renewed_pct",
    *AGE_COLS,
    "policies_total",
}
SKIP_LABELS = re.compile(
    r"^(total|grand\s*total|sub\s*-?\s*total|note|notes|health|personal\s+accident|travel|"
    r"s\.?\s*n\.?o?\.?|sr\.?\s*no\.?|uin)$",
    re.I,
)
UIN_RE = re.compile(
    r"(?:[A-Z]{2,5}[A-Z0-9]{2,6}\d{4,6}V\d{2}\d{4}|IRDA[I]?/NL-[A-Z0-9/\-.\s]+|[0-9]{3}[A-Z]\d{3}V\d{2}|[A-Z]{2,4}-[A-Z]{2}-[A-Z0-9\-]{6,})",
    re.I,
)
LETTER_RE = re.compile(r"^\(?([a-q])\)?(?:\s*=\s*l\s*\+\s*m.*)?$", re.I)
DASH_RE = re.compile(r"^(?:-|–|—|nil|n/?a|na)$", re.I)
SIGNED_NUM_RE = re.compile(r"-?\d[\d,]*(?:\.\d+)?")

ColMap = dict[str, tuple[float, float]]  # col_key -> (x0, x1)


def _text(words: list[Word]) -> str:
    return re.sub(r"\s+", " ", " ".join(w[0] for w in words)).strip()


def _row_cells(table: grid.Table, band: tuple[float, float]) -> list[Box]:
    cy = (band[0] + band[1]) / 2
    return sorted((c for c in table.cells if c[1] <= cy <= c[3]), key=lambda c: c[0])


def _clean_numeric(raw: str) -> str:
    """Normalise comma-grouped integers, percentages, dashes and overprinted cell text."""
    s = raw.strip()
    if not s or DASH_RE.match(s):
        return "-"
    # Some Excel exports overprint an adjacent long product name onto lives_insured
    # (e.g. "Co6L,t5d93" / "Co6,593Ltd" where "Co Ltd" overlaps "6,593"); strip letters
    # before parsing when digits and commas are interleaved with stray text.
    if re.search(r"[A-Za-z]", s) and re.search(r"\d", s):
        s = re.sub(r"[A-Za-z\s]+", "", s)
    s = s.replace("%", "").replace(",", "").strip()
    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1].strip()
    m = SIGNED_NUM_RE.search(s)
    return m.group(0).replace(",", "") if m else raw.strip()


def _detect_columns(
    table: grid.Table, words: list[Word], bands: list[tuple[float, float]]
) -> tuple[ColMap, int] | None:
    """Locate IRDAI's a..q letter row and return (col_key -> x-span, band_index)."""
    for idx, band in enumerate(bands[:10]):
        cells = _row_cells(table, band)
        indexed: dict[int, str] = {}
        for ci, c in enumerate(cells):
            txt = _text(grid.words_in(words, c))
            m = LETTER_RE.match(txt)
            if m:
                indexed[ci] = m.group(1).lower()
        if len(indexed) < 10 or "a" not in indexed.values():
            continue
        # Fill any blank/occluded letter cells by positional offset from column 'a'
        a_ci = next(ci for ci, ch in indexed.items() if ch == "a")
        found: dict[str, tuple[float, float]] = {}
        for offset, ch in enumerate(LETTERS):
            ci = a_ci + offset
            if ci < len(cells):
                found[ch] = (cells[ci][0], cells[ci][2])
        if "b" not in found:
            continue
        cols: ColMap = {COL_NAMES[k]: v for k, v in found.items()}
        a_x0 = found["a"][0]
        if a_x0 > table.bbox[0] + grid.SNAP:
            cols["sno"] = (table.bbox[0], a_x0)
        return cols, idx
    return None


def _is_nl47_page(words: list[Word], cols: ColMap | None) -> bool:
    if cols is None:
        return False
    full = _text(words[:80]).lower()
    return (
        bool(re.search(r"f(?:or|ro)m\s+nl\s*-?\s*47", full))
        or ("profile" in full and "health" in full)
        or len(cols) >= 16
    )


def parse(pages: Iterable) -> Iterator[dict]:
    """Yield each Form NL-47 product cell keyed by serial number and column."""
    tables = grid.tables(grid.current_pdf())
    active_cols: ColMap | None = None
    seen_snos: dict[str, int] = {}
    seq = 0

    for page_no, lines in pages:
        words = grid.words(lines)
        for table in tables.get(page_no, []):
            bands = list(pairwise(grid.bands(table)))
            if not bands:
                continue
            detected = _detect_columns(table, words, bands)
            if detected is not None:
                cols, start_idx = detected
                if not _is_nl47_page(words, cols):
                    continue
                active_cols = cols
                data_bands = bands[start_idx + 1 :]
            elif active_cols is not None:
                cols = active_cols
                data_bands = bands
            else:
                continue

            for a, b in data_bands:
                row_vals: dict[str, str] = {}
                for col_key, (x0, x1) in cols.items():
                    row_vals[col_key] = _text(grid.words_in(words, (x0, a, x1, b)))

                uin = row_vals.get("uin", "").strip()
                product = row_vals.get("product", "").strip()
                raw_sno = row_vals.get("sno", "").strip().rstrip(".")

                if not uin and not product:
                    continue
                if SKIP_LABELS.match(uin) or SKIP_LABELS.match(raw_sno):
                    continue
                # Skip section banners ("Health", "Personal Accident", "Travel") without a UIN
                if not uin and SKIP_LABELS.match(product):
                    continue
                if not uin and not UIN_RE.search(product) and not raw_sno.isdigit():
                    continue

                seq += 1
                base_sno = raw_sno if raw_sno and raw_sno.isdigit() else str(seq)
                seen_snos[base_sno] = seen_snos.get(base_sno, 0) + 1
                sno = base_sno if seen_snos[base_sno] == 1 else f"{base_sno}#{seen_snos[base_sno]}"

                for letter in LETTERS:
                    col_name = COL_NAMES[letter]
                    if col_name not in cols:
                        continue
                    val = row_vals.get(col_name, "").strip()
                    if col_name in NUMERIC_COLS:
                        val = _clean_numeric(val)
                    elif not val:
                        val = "-"
                    yield {"sno": sno, "col": col_name, "value": val, "page": page_no}


def _to_float(val: str) -> float | None:
    if val in ("", "-", "NA", "N/A"):
        return 0.0
    try:
        return float(val)
    except ValueError:
        return None


@check("policy age buckets = total")
def policy_age_sum(df: pd.DataFrame) -> pd.Series:
    """Fail any product where l + m + n + o + p does not equal q (policies_total)."""
    age_set = {*AGE_COLS, "policies_total"}
    bad_snos: set[str] = set()
    for sno, grp in df[df["col"].isin(age_set)].groupby("sno"):
        vals = dict(zip(grp["col"], grp["value"], strict=True))
        if "policies_total" not in vals:
            continue
        tot = _to_float(str(vals["policies_total"]))
        parts = [_to_float(str(vals.get(c, "-"))) for c in AGE_COLS]
        if tot is None or any(p is None for p in parts):
            continue
        part_sum = sum(p for p in parts if p is not None)
        if abs(part_sum - tot) > 1e-6:
            bad_snos.add(str(sno))
    return df["sno"].astype(str).isin(bad_snos) & df["col"].isin(age_set)


@check("uin and product given")
def uin_and_product(df: pd.DataFrame) -> pd.Series:
    """Fail any product row missing a UIN or product name."""
    bad_snos: set[str] = set()
    for sno, grp in df[df["col"].isin({"uin", "product"})].groupby("sno"):
        vals = dict(zip(grp["col"], grp["value"], strict=True))
        if vals.get("uin", "-") in ("", "-") or vals.get("product", "-") in ("", "-"):
            bad_snos.add(str(sno))
    return df["sno"].astype(str).isin(bad_snos)


def checks() -> list:
    """Validation checks for Form NL-47."""
    return [policy_age_sum, uin_and_product]
