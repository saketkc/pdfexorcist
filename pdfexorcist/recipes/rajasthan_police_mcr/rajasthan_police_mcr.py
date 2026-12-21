"""Rajasthan Police Monthly Crime Report: totals, IPC/BNS, SLL and crimes against women.

Labels are Hindi in Kruti Dev 010, whose vowel signs each engine orders differently. A table has
serial, head, 3 counts and 4 differences; a YTD table heads its counts with years.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable, Iterator
from itertools import pairwise
from typing import Any

import pandas as pd

from pdfexorcist import check, grid
from pdfexorcist.checks import Check, total_check

COLS = ("cases_current", "cases_prev", "cases_prev_yr", "cases_ytd")
SECTION_ORDER = ("totals", "ipc", "sll", "women")

INT_RE = re.compile(r"^\d[\d,]*$")
SIGNED_INT_RE = re.compile(r"^-?\d[\d,]*$")
SIGNED_FLOAT_RE = re.compile(r"^-?\d[\d,]*\.\d+$")
YEAR_RE = re.compile(r"^20\d{2}$")

# heads by position for the January 2011 report; its labels are CID codes
CID_HEADS: dict[str, tuple[str, ...]] = {
    "ipc": (
        "Murder",
        "Attempt to Murder",
        "Dacoity",
        "Robbery",
        "Kidnapping & Abduction",
        "Rape",
        "Rioting",
        "Burglary",
        "Theft",
        "Other IPC/BNS",
        "Total IPC/BNS",
    ),
    "sll": (
        "Excise Act",
        "Gambling Act",
        "Arms Act",
        "NDPS Act",
        "Explosive Act",
        "EC Act",
        "Other SLL",
        "Total SLL",
    ),
    "women": (
        "Dowry Death",
        "Abetment of Suicide",
        "Cruelty by Husband (498A/85 BNS)",
        "Rape",
        "Molestation",
        "Kidnapping & Abduction (Women)",
        "Other Crimes Against Women",
        "Total Crimes Against Women",
    ),
}

# sign orders that differ between engines
_KD_SWAPS: tuple[tuple[str, str], ...] = (
    ("sk", "ks"),
    ("xs", "sx"),
    ("wk", "kw"),
    ("qk", "kq"),
    ("Wk", "kW"),
    ("Vw", "wV"),
    ("vq", "qv"),
    ("ts", "st"),
    ("Ms", "sM"),
    ("tZ", "Zt"),
    ("b-Z", "bZ-"),
    ("i;z", "iz;"),
    ('n"q', 'nq"'),
    ("eR`;", "e`R;"),
    ("eR` ;", "e`R;"),
)


def _clean_int(raw: str) -> int | None:
    s = re.sub(r"[,\s]+", "", raw.strip())
    return int(s) if s.isdigit() else None


def _norm_kd(raw: str) -> str:
    """A Kruti Dev label with one sign order and fake bold removed."""
    s = re.sub(r"\s+", " ", raw).strip()
    # fake bold: each character four times
    s = re.sub(r"(.)\1{3}", r"\1", s)
    # fake bold: pairs repeated (xxssxxss is xs)
    s = re.sub(r"((.)\2(.?)\3)\1", r"\2\3", s)
    s = re.sub(r"(.{2})\1", r"\1", s)
    for src, dst in _KD_SWAPS:
        s = s.replace(src, dst)
    return re.sub(r"\s+", " ", s).strip()


def _classify_head(section: str, raw: str) -> str | None:
    """The English head of a Kruti Dev row label."""
    low = _norm_kd(raw).lower()
    ns = low.replace(" ", "")

    if section == "totals":
        if "hkk" in low or "bns" in low or "ch-,u" in low:
            return "Total IPC/BNS"
        if "lfkkuh" in low or "vf/kfu;e" in low or "fo'" in low:
            return "Total SLL"
        if "dqy" in ns or "dyq" in ns or re.search(r";[ksx]{2,}", ns):
            return "Grand Total"
        return None

    if section == "ipc":
        if "iz;kl" in ns or "i;zkl" in ns:
            return "Attempt to Murder"
        if "gr;k" in low and "nq" not in low:
            return "Murder"
        if "mdsrh" in low:
            return "Dacoity"
        if any(k in ns for k in ("ykwv", "ywkv", "ykvw", "ywv", "yvw")):
            return "Robbery"
        if any(k in low for k in ("o;igj", "vigj", "o;ikgj")):
            return "Kidnapping & Abduction"
        if "ukckfyx" in low:
            return "Rape (Minor)"
        if any(k in low for k in ("ckyk", "cykr", 'nq"de', 'n"qde')):
            return "Rape"
        if "ckyok" in low:
            return "Rioting"
        if "ukdctuh" in low or "udctuh" in low:
            return "Burglary"
        if any(k in ns for k in ("pkksjh", "pksjh", "pkskjh")):
            return "Theft"
        if "vu;" in low:
            return "Other IPC/BNS"
        if "dqy" in ns or "dyq" in ns or "hkk" in low or re.search(r";[ksx]{2,}", ns):
            return "Total IPC/BNS"
        return None

    if section == "sll":
        if any(k in ns for k in ("dlkbz", "dklbz", "dlkb")):
            return "Excise Act"
        if (
            any(k in ns for k in ("tkqvk", "tqkvk", "tkvqk", "tkvkq", "tqvk", "tvqk"))
            or "v/;kn" in low
        ):
            return "Gambling Act"
        if "vkel" in ns:
            return "Arms Act"
        if any(k in ns for k in ("mh-ih", "mhih", ",u-mh")):
            return "NDPS Act"
        if any(k in ns for k in ("iyksfto", "iykfsto", "dliy")):
            return "Explosive Act"
        if any(k in ns for k in ("bz-lh", "b-zlh", "bzlh")):
            return "EC Act"
        if any(k in ns for k in ("vkbz-vh", "vkbzvh", "vkb-zvh")):
            return "IT Act"
        if "/ofu" in ns or 'iznq"k' in ns:
            return "Noise Pollution Act"
        if "fmldk" in ns or "fmldw" in ns:
            return "DISCOM"
        if "vu;" in ns:
            return "Other SLL"
        if "dqy" in ns or "dyq" in ns or re.search(r";[ksx]{2,}", ns):
            return "Total SLL"
        return None

    if section == "women":
        if 'nq"de' in low and "gr;k" in low:
            return "Murder with Rape"
        if "vkreg" in ns or 'nq"izsj' in low or 'n"qizsj' in low:
            return "Abetment of Suicide"
        if "ngst" in low or "ngts" in low:
            return "Dowry Death"
        if "498" in low or "mrihmu" in low:
            return "Cruelty by Husband (498A/85 BNS)"
        if any(k in ns for k in ("nsm", "nms", "nkm")):
            return "Molestation"
        if any(k in low for k in ("o;igj", "vigj", "o;ikgj")):
            return "Kidnapping & Abduction (Women)"
        if "ukckfyx" in low:
            return "Rape (Minor)"
        if "ckfyx" in low:
            return "Rape (Adult)"
        if "ckyk" in low or "cykr" in low:
            return "Rape"
        if "vu;" in low:
            return "Other Crimes Against Women"
        if "dqy" in ns or "dyq" in ns or re.search(r";[ksx]{2,}", ns):
            return "Total Crimes Against Women"
        return None

    return None


def _classify_table_section(rows: list[list[str]]) -> str | None:
    """The section a 9-column table belongs to, or None."""
    joined = " || ".join(_norm_kd(r[1]) for r in rows).lower()
    # SC/ST atrocities and the Rape/POCSO breakdown
    if any(k in joined for k in ("xkehkhj", "3,llh", "3 ,llh", "ikhlhvkj", "lkeqfgd")):
        return None
    if "mdsrh" in joined and ("ukdctuh" in joined or "udctuh" in joined):
        return "ipc"
    if "dlkb" in joined and "vkel" in joined:
        return "sll"
    if "498" in joined or ("ngst" in joined and ("nsm" in joined or "nms" in joined)):
        return "women"
    if len(rows) == 3 and "lfkkuh" in joined and "hkk" in joined:
        return "totals"
    return None


def _is_year_run(cells: list[str]) -> bool:
    """Three consecutive years, as a YTD table's count columns are headed."""
    a, b, c = (_clean_int(v) for v in cells)
    return a is not None and 2005 <= a <= 2035 and b == a + 1 and c == a + 2


def _is_header_row(vals: list[str]) -> bool:
    if len(vals) < 9:
        return True
    c0, c1 = vals[0].strip(), vals[1].strip()
    if "'kh" in c1 or any(tok in c0 for tok in ("l-a", "la-", "Ø")) or "dz" in c0.lower():
        return True
    if any(_clean_int(v) is None for v in vals[2:5]):
        return True
    return _is_year_run(vals[2:5]) and not SIGNED_INT_RE.match(re.sub(r"[,\s]+", "", vals[5]))


def _is_ytd_header(hdr_rows: list[list[str]]) -> bool:
    return any(len(r) == 9 and _is_year_run(r[2:5]) for r in hdr_rows)


def _extract_grid_tables(
    page_list: list[tuple[int, list]], tables: dict[int, list[grid.Table]]
) -> list[dict[str, Any]]:
    """The 9-column tables, joined across page breaks."""
    logical: list[dict[str, Any]] = []
    open_tbl: dict[str, Any] | None = None

    for page_no, lines in page_list:
        tbls = tables.get(page_no, [])
        if not tbls:
            continue
        words = grid.words(lines)
        for tbl in tbls:
            bands = list(pairwise(grid.bands(tbl)))
            if not bands:
                continue
            near = grid.in_band(words, tbl.bbox[1], tbl.bbox[3])
            t_rows: list[list[str]] = []
            for band in bands:
                rcells = grid.row_cells(tbl, band)
                t_rows.append([grid.text(grid.words_in(near, c)) for c in rcells])

            max_cols = max(len(r) for r in t_rows)
            if max_cols not in (5, 9):
                open_tbl = None
                continue

            hdrs: list[list[str]] = []
            data: list[list[str]] = []
            for r in t_rows:
                if not data and _is_header_row(r):
                    hdrs.append(r)
                elif len(r) == 9:
                    data.append(r)

            if hdrs:
                if (
                    open_tbl is not None
                    and not open_tbl["data_rows"]
                    and all(len(h) == 5 for h in open_tbl["hdr_rows"])
                    and any(len(h) == 9 for h in hdrs)
                ):
                    open_tbl["hdr_rows"].extend(hdrs)
                    open_tbl["data_rows"].extend(data)
                else:
                    open_tbl = {"page": page_no, "hdr_rows": hdrs, "data_rows": data}
                    logical.append(open_tbl)
            elif data and open_tbl is not None:
                open_tbl["data_rows"].extend(data)
            else:
                open_tbl = None

    return [lt for lt in logical if lt["data_rows"]]


def _parse_comp_line(line: list) -> list[str] | None:
    """A 9-column row from a text line, or None."""
    raw_text = " ".join(str(c[1]) for c in line)
    toks = raw_text.split()
    if len(toks) < 7:
        return None
    tail = toks[-7:]
    if not (
        INT_RE.match(tail[0])
        and INT_RE.match(tail[1])
        and INT_RE.match(tail[2])
        and SIGNED_INT_RE.match(tail[3])
        and SIGNED_INT_RE.match(tail[4])
        and SIGNED_FLOAT_RE.match(tail[5])
        and SIGNED_FLOAT_RE.match(tail[6])
    ):
        return None
    c2, c3, c4 = _clean_int(tail[0]), _clean_int(tail[1]), _clean_int(tail[2])
    d1, d2 = int(tail[3].replace(",", "")), int(tail[4].replace(",", ""))
    if c2 is None or c3 is None or c4 is None:
        return None
    # only these tables print current minus each earlier count
    if (c4 - c2) != d1 or (c4 - c3) != d2:
        return None
    prefix = toks[:-7]
    sno = ""
    if prefix and re.fullmatch(r"\d{1,2}\.?", prefix[0]):
        sno = prefix[0].rstrip(".")
        prefix = prefix[1:]
    elif prefix and len(prefix[0]) <= 8 and re.fullmatch(r"(\d)\1{3,}", prefix[0]):
        sno = prefix[0]
        prefix = prefix[1:]
    label = " ".join(prefix).strip()
    return [sno, label, *tail]


def _extract_line_tables(page_list: list[tuple[int, list]]) -> list[dict[str, Any]]:
    """9-column tables from text lines, for pdftotext and tables without rules."""
    logical: list[dict[str, Any]] = []
    open_tbl: dict[str, Any] | None = None
    pending_hdrs: list[list[str]] = []

    for page_no, lines in page_list:
        non_data_streak = 0
        pending_hdrs = []
        n_lines = len(lines)
        i = 0
        while i < n_lines:
            line = lines[i]
            row = _parse_comp_line(line)
            if row is not None:
                # pdftotext can print a bold label after its counts
                if not row[1]:
                    for look in range(i + 1, min(i + 3, n_lines)):
                        nxt_txt = " ".join(str(c[1]) for c in lines[look]).strip()
                        if not nxt_txt or nxt_txt in ("•", "\uf0b7"):
                            continue
                        if _parse_comp_line(lines[look]) is None and len(nxt_txt.split()) <= 5:
                            toks = nxt_txt.split()
                            if re.fullmatch(r"\d{1,2}\.?", toks[0]):
                                row[0] = toks[0].rstrip(".")
                                row[1] = " ".join(toks[1:])
                            else:
                                row[1] = nxt_txt
                            i = look
                        break
                non_data_streak = 0
                if open_tbl is None:
                    open_tbl = {"page": page_no, "hdr_rows": pending_hdrs, "data_rows": []}
                    logical.append(open_tbl)
                    pending_hdrs = []
                open_tbl["data_rows"].append(row)
                i += 1
                continue

            txt = " ".join(str(c[1]) for c in line).strip()
            i += 1
            if not txt or re.fullmatch(r"\d{1,2}", txt):
                continue

            non_data_streak += 1
            toks = txt.split()
            years = [t for t in toks if YEAR_RE.match(t)]
            is_year_hdr = len(years) >= 3 and (
                int(years[1]) == int(years[0]) + 1 and int(years[2]) == int(years[1]) + 1
            )
            is_hdr_marker = (
                is_year_hdr
                or non_data_streak >= 2
                or "'kh" in txt
                or "ntZ" in txt
                or "deh@" in txt
                or "izfr'kr" in txt
                or 'o"kZokj' in txt
                or "ekgokj" in txt
                or "fuLrkj.k" in txt
                or "LFkkuh;" in txt
                or "efgyk" in txt
                or "vuqlwfpr" in txt
                or "(cid:" in txt
            )
            if is_hdr_marker:
                if open_tbl is not None and open_tbl["data_rows"]:
                    open_tbl = None
                    pending_hdrs = []
                if is_year_hdr:
                    pending_hdrs.append(["", "", years[0], years[1], years[2], "", "", "", ""])

    return [lt for lt in logical if lt["data_rows"]]


def _ipc_sum_holds(rows: list[list[str]]) -> bool:
    """Each count column's last row is the sum of the rows above."""
    if len(rows) < 3:
        return False
    for ci in (2, 3, 4):
        nums = [_clean_int(r[ci]) for r in rows]
        if any(v is None for v in nums):
            return False
        if sum(v for v in nums[:-1] if v is not None) != nums[-1]:
            return False
    return True


def _is_cid_document(logical: list[dict[str, Any]]) -> bool:
    """The January 2011 report, whose labels are CID codes."""
    if any(_classify_table_section(lt["data_rows"]) == "ipc" for lt in logical):
        return False
    has_11_ipc = any(
        len(lt["data_rows"]) == 11 and _ipc_sum_holds(lt["data_rows"]) for lt in logical
    )
    has_498_women = any(
        len(lt["data_rows"]) == 8 and any("498" in r[1] for r in lt["data_rows"]) for lt in logical
    )
    return has_11_ipc and has_498_women


def _assign_sections(
    logical: list[dict[str, Any]],
) -> tuple[dict[tuple[str, str], dict[str, Any]], bool]:
    """Tables by (section, monthly or ytd), and whether heads go by position."""
    is_cid = _is_cid_document(logical)
    assigned: dict[tuple[str, str], dict[str, Any]] = {}

    if is_cid:
        women_pages = [
            lt["page"]
            for lt in logical
            if len(lt["data_rows"]) == 8 and any("498" in r[1] for r in lt["data_rows"])
        ]
        women_min_page = min(women_pages) if women_pages else 999
        for lt in logical:
            n = len(lt["data_rows"])
            if n == 11 and _ipc_sum_holds(lt["data_rows"]):
                sec = "ipc"
            elif n == 8 and any("498" in r[1] for r in lt["data_rows"]):
                sec = "women"
            elif n == 8 and lt["page"] < women_min_page and _ipc_sum_holds(lt["data_rows"]):
                sec = "sll"
            else:
                continue
            kind = "monthly" if (sec, "monthly") not in assigned else "ytd"
            if (sec, kind) not in assigned:
                assigned[(sec, kind)] = lt
        return assigned, True

    for lt in logical:
        section = _classify_table_section(lt["data_rows"])
        if section is None:
            continue
        kind = "ytd" if _is_ytd_header(lt["hdr_rows"]) else "monthly"
        if (section, kind) in assigned:
            alt = "ytd" if kind == "monthly" else "monthly"
            if (section, alt) not in assigned:
                kind = alt
            else:
                continue
        assigned[(section, kind)] = lt

    return assigned, False


def parse(pages: Iterable) -> Iterator[dict]:
    """Yield one count per section, head and column."""
    page_list = list(pages)
    if not page_list:
        return

    has_boxes = any(grid.words(lines) for _, lines in page_list)
    tables: dict[int, list[grid.Table]] = {}
    if has_boxes:
        try:
            tables = grid.tables(grid.current_pdf())
        except RuntimeError:
            tables = {}

    logical = _extract_grid_tables(page_list, tables) if (has_boxes and tables) else []
    if not logical:
        logical = _extract_line_tables(page_list)
    if not logical:
        return

    assigned, is_cid = _assign_sections(logical)
    if not assigned:
        return

    for sec in SECTION_ORDER:
        monthly = assigned.get((sec, "monthly"))
        ytd = assigned.get((sec, "ytd"))
        if monthly is None and ytd is None:
            continue

        head_order: list[str] = []
        records: dict[str, dict[str, tuple[str, int]]] = {}

        for kind, lt in (("monthly", monthly), ("ytd", ytd)):
            if lt is None:
                continue
            page_no = int(lt["page"])
            for idx, row in enumerate(lt["data_rows"]):
                if is_cid:
                    cid_list = CID_HEADS.get(sec, ())
                    head = cid_list[idx] if idx < len(cid_list) else None
                else:
                    raw_lbl = row[1].strip() or re.sub(r"^\d{1,2}\.?\s*", "", row[0].strip())
                    head = _classify_head(sec, raw_lbl)
                if head is None:
                    continue
                vals = [_clean_int(row[2]), _clean_int(row[3]), _clean_int(row[4])]
                if all(v is None for v in vals):
                    continue  # blank row
                if head not in records:
                    head_order.append(head)
                    records[head] = {}
                if kind == "monthly":
                    if vals[2] is not None:
                        records[head]["cases_current"] = (str(vals[2]), page_no)
                    if vals[1] is not None:
                        records[head]["cases_prev"] = (str(vals[1]), page_no)
                    if vals[0] is not None:
                        records[head]["cases_prev_yr"] = (str(vals[0]), page_no)
                elif vals[2] is not None:
                    records[head]["cases_ytd"] = (str(vals[2]), page_no)

        for head in head_order:
            cols_map = records[head]
            for col in COLS:
                if col in cols_map:
                    val, page_no = cols_map[col]
                    yield {
                        "section": sec,
                        "head": head,
                        "col": col,
                        "value": val,
                        "page": page_no,
                    }


def _section_check(
    section: str, total: str, name: str, needs: str | None = None, skip: Collection[str] = ()
) -> Check:
    """Heads add up to total, or to at most total in a column without the needs head."""
    where = f"section == {section!r} and head not in {list(skip)}"
    exact = total_check("head", total, by=["col"], where=where)
    partial = total_check("head", total, by=["col"], where=where, op=">=")

    @check(name)
    def fn(df: pd.DataFrame) -> pd.Series:
        if needs is None:
            return exact(df)
        full_cols = df.loc[(df["section"] == section) & (df["head"] == needs), "col"]
        return exact(df).where(df["col"].isin(full_cols), partial(df))

    return fn


@check("totals match section totals")
def check_cross_section_totals(df: pd.DataFrame) -> pd.Series:
    """Fail when the Page 1 IPC/BNS or SLL total disagrees with its own section's total."""
    ipc = total_check("section", "totals", ["ipc"], ["col"], where="head == 'Total IPC/BNS'")
    sll = total_check("section", "totals", ["sll"], ["col"], where="head == 'Total SLL'")
    return ipc(df) | sll(df)


def checks() -> list[Check]:
    women_total = "Total Crimes Against Women"
    return [
        _section_check("ipc", "Total IPC/BNS", "ipc heads = Total IPC/BNS"),
        _section_check("totals", "Grand Total", "totals ipc + sll = Grand Total"),
        check_cross_section_totals,
        _section_check("sll", "Total SLL", "sll heads = Total SLL", "Other SLL", ["DISCOM"]),
        _section_check(
            "women", women_total, f"women heads = {women_total}", "Other Crimes Against Women"
        ),
    ]
