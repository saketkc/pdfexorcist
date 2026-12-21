"""Maharashtra city police monthly crime: Navi Mumbai and Pimpri-Chinchwad, through drawn cells.

Marathi labels are in legacy fonts whose vowel signs each engine orders differently, so heads
are found by serial number or by the label without its vowel signs.
"""
# ruff: noqa: RUF001  # DV-TT writes the letter va as U+00B4 (acute accent)

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Iterator
from itertools import pairwise

import pandas as pd

from pdfexorcist import check, grid
from pdfexorcist.checks import total_check
from pdfexorcist.grid import Word
from pdfexorcist.rows import unrecognized

INT_RE = re.compile(r"^-?\d[\d,]*$")
# spaces and the DV-TT vowel signs that engines order differently
DVTT_STRIP = re.compile(r"[\sÉÒÓÔÖÚäåæèéêëìíîïùúûüýþ÷¬ÆÊÇõöÎ]+")

# Navi Mumbai: (index, name) in the 8-column table
NM_COLS: list[tuple[int, str]] = [
    (4, "reg_current"),
    (5, "det_current"),
    (2, "reg_prev"),
    (3, "det_prev"),
    (6, "reg_same_ly"),
    (7, "det_same_ly"),
]

NM_SNO_HEAD: dict[str, str] = {
    "1": "Murder",
    "2": "Attempt to Murder",
    "3": "Culpable Homicide",
    "4": "Rape",
    "5": "Dacoity",
    "6": "Prep for Dacoity",
    "7": "Chain Snatching",
    "8": "Other Robbery",
    "9": "Burglary (Day)",
    "10": "Burglary (Night)",
    "11": "Heavy Vehicle Theft",
    "12": "Car/Jeep/Auto Theft",
    "13": "Motorcycle Theft",
    "14": "Other Theft",
    "16": "Rioting",
    "17": "Criminal Breach of Trust",
    "18": "Cheating",
    "19": "Counterfeiting",
    "20": "Kidnapping & Abduction",
    "21": "Extortion",
    "22": "House Trespass",
    "23": "Mischief",
    "24": "Hurt",
    "25": "Assault on Public Servant",
    "26": "Molestation",
    "27": "Abetment/Attempt to Suicide",
    "28": "Criminal Intimidation",
    "29": "Fatal Motor Accident",
    "30": "Motor Accident (Non-Fatal)",
    "31": "Other IPC/BNS",
}

NM_TOP_HEADS: tuple[str, ...] = (
    "Murder",
    "Attempt to Murder",
    "Culpable Homicide",
    "Rape",
    "Dacoity",
    "Prep for Dacoity",
    "Total Robbery",
    "Total Burglary",
    "Total Theft",
    "Rioting",
    "Criminal Breach of Trust",
    "Cheating",
    "Counterfeiting",
    "Kidnapping & Abduction",
    "Extortion",
    "House Trespass",
    "Mischief",
    "Hurt",
    "Assault on Public Servant",
    "Molestation",
    "Abetment/Attempt to Suicide",
    "Criminal Intimidation",
    "Fatal Motor Accident",
    "Motor Accident (Non-Fatal)",
    "Other IPC/BNS",
)

# Pimpri-Chinchwad: (index, name) in the 20-column table
PCPC_COLS: list[tuple[int, str]] = [
    (2, "reg_current"),
    (3, "det_current"),
    (5, "reg_prev"),
    (6, "det_prev"),
    (9, "reg_same_ly"),
    (10, "det_same_ly"),
    (13, "reg_ytd"),
    (14, "det_ytd"),
    (16, "reg_ytd_prev"),
    (17, "det_ytd_prev"),
]

# Prep for Dacoity and Attempt to Robbery count directly in Part I-V
PCPC_PROPERTY_HEADS: tuple[str, ...] = (
    "Dacoity",
    "Robbery",
    "Total Burglary",
    "Total Theft",
)

PCPC_PART1_5_HEADS: tuple[str, ...] = (
    "Murder",
    "Attempt to Murder",
    "Culpable Homicide",
    "Rape",
    "Prep for Dacoity",
    "Attempt to Robbery",
    "Total Property Crimes",
    "Rioting",
    "Criminal Breach of Trust",
    "Cheating",
    "Counterfeiting",
    "Kidnapping & Abduction",
    "Hurt",
    "Hurt by Poison (BNS 123)",
    "Assault on Public Servant",
    "Molestation",
    "Abetment/Attempt to Suicide",
    "Fatal Motor Accident",
    "Other IPC/BNS (Part I-V)",
)

# Prevention of Corruption Act is added in heads_sum_to_total
PCPC_PART6_BASE_HEADS: tuple[str, ...] = (
    "Arms Act (3/25)",
    "Gambling Act",
    "NDPS (Narcotics)",
    "Immoral Traffic (PITA)",
    "Essential Commodities Act",
    "Total Minor IPC/BNS (Part VI)",
    "Prohibition Act",
    "Motor Vehicles Act (Sec 185)",
    "Copyright Act",
    "Money Lending Act",
    "Other Part VI (SLL)",
)

ColSpans = list[tuple[float, float]]


def _clean_int(raw: str) -> str | None:
    s = raw.replace(",", "").replace(" ", "").strip()
    if not s:
        return None
    return s if INT_RE.match(s) else None


def _detect_format(
    words: list[Word], page1_tables: list[grid.Table]
) -> tuple[str, ColSpans] | None:
    """The format, with its column spans: 8 columns (Navi Mumbai) or 20 (Pimpri-Chinchwad)."""
    head_txt = grid.text(words[:120])
    head_norm = DVTT_STRIP.sub("", head_txt)

    for table in page1_tables:
        bands = list(pairwise(grid.bands(table)))
        col8: ColSpans | None = None
        col20: ColSpans | None = None
        for a, b in bands[:12]:
            rc = grid.row_cells(table, (a, b))
            if len(rc) == 8 and col8 is None:
                col8 = [(c[0], c[2]) for c in rc]
            elif len(rc) == 20 and col20 is None:
                col20 = [(c[0], c[2]) for c in rc]

        if col8 is not None and (
            "oxZokjh" in head_txt
            or ("nk[ky" in head_txt and "m?kM" in head_txt)
            or ("uoh" in head_txt and "vk;qDrky" in head_txt)
        ):
            return "navi_mumbai", col8

        if col20 is not None and (
            "nJ±" in head_norm
            or "=Pb" in head_norm
            or "S±¨½x" in head_norm
            or "+{®v" in head_norm
            or "{{®SS´b" in head_norm
        ):
            return "pcpc", col20

    return None


def _find_col_spans(table: grid.Table, expected_cols: int) -> ColSpans | None:
    for a, b in pairwise(grid.bands(table)):
        rc = grid.row_cells(table, (a, b))
        if len(rc) == expected_cols:
            return [(c[0], c[2]) for c in rc]
    return None


def _decode_nm_head(sno: str, label: str) -> str | None:
    s = sno.strip().rstrip(".")
    if s in NM_SNO_HEAD:
        return NM_SNO_HEAD[s]
    # total rows have no serial number
    compact = re.sub(r"\s+", "", label)
    if not compact:
        return None
    if "tcjh" in compact:
        return "Total Robbery"
    if "?kj" in compact:
        return "Total Burglary"
    if "okgu" in compact:
        return "Total Motor Vehicle Theft"
    if "pksjh" in compact or "pkjs" in compact or "pskjh" in compact:
        return "Total Theft"
    if "dq.k" in compact:
        return "Total IPC/BNS"
    return None


def _extract_pcpc_sno_and_sig(c0: str, c1: str) -> tuple[str, str]:
    """A Pimpri-Chinchwad row's serial number and its label without vowel signs.

    The label's first word can spill into the serial column (10.B.2 iÉÒxÉ); a merged total row
    has only the label there.
    """
    c0_s = c0.strip()
    c1_s = c1.strip()
    if not c1_s and c0_s:
        return "", DVTT_STRIP.sub("", c0_s)

    m = re.match(r"^(\d+(?:\.[A-Za-z0-9]+)*\.?)\s+(.+)$", c0_s)
    if m and not re.match(r"^[+¤É]+$", m.group(2).strip()):
        sno = m.group(1).rstrip(".")
        c1_s = m.group(2) + " " + c1_s
    else:
        sno = c0_s.rstrip(".")
    return sno, DVTT_STRIP.sub("", c1_s)


# matched by any signature part, or by a test of (serial, signature)
HeadRule = tuple[tuple[str, ...] | Callable[[str, str], bool], str]

_PART6_RULES: tuple[HeadRule, ...] = (
    (("BEòh¦n´",), "Total Minor IPC/BNS (Part VI)"),
    (("<i®¦M6",), "Other Part VI (SLL)"),
    (lambda sno, sig: "33.11" in sno or "33.1i33.10" in sig, "Other Part VI (Residual)"),
    (lambda sno, sig: "33.10" in sno or "V.V.+C]" in sig, "Juvenile Justice Act"),
    (("4/25",), "Arms Act (4/25)"),
    (("+¨+C]",), "Arms Act (3/25)"),
    (("VM®",), "Gambling Act"),
    (("x®Eò]Eò",), "NDPS (Narcotics)"),
    (
        (
            "´¶ª´ª´ºª",
            "{]",
        ),
        "Immoral Traffic (PITA)",
    ),
    (("V´x´¶ªEò",), "Essential Commodities Act"),
    (("±S±S{i",), "Prevention of Corruption Act"),
    (lambda sno, sig: "160" in sig and "¦n´" in sig, "Affray (IPC 160)"),
    (("BNS281,125",), "Minor Road Accident (BNS 281,125)"),
    (("(BNS281)",), "Rash Driving (BNS 281)"),
    (("(BNS285)",), "Danger/Obstruction in Public Way (BNS 285)"),
    (("(BNS287)",), "Negligent Conduct with Fire/Explosives (BNS 287)"),
    (("(BNS223)",), "Disobedience to Public Order (BNS 223)"),
    (
        (
            "BNS79",
            "IPC509",
        ),
        "Insult to Modesty (BNS 79/IPC 509)",
    ),
    (("BNS262",), "Escape from Custody (BNS 262)"),
    (("BNS296",), "Obscene Acts (BNS 296)"),
    (("28.1i28.9",), "Other Minor IPC/BNS (Residual)"),
    (("<i®¦n´",), "Other Minor IPC/BNS (Part VI)"),
    (("|´½¤¶x",), "Prohibition Act"),
    (("¨]®´½xEòªn",), "Motor Vehicles Act (Sec 185)"),
    (("Eò{®<]",), "Copyright Act"),
    (("º´Eò®+vxª¨",), "Money Lending Act"),
    (("142",), "Maharashtra Police Act (Sec 142)"),
    (("122",), "Maharashtra Police Act (Sec 122)"),
    (("+]º]",), "SC/ST Atrocities Act"),
    (("Eò]{",), "COTPA"),
    (("´tiEòªn",), "Electricity Act"),
    (("´p{Eò®h",), "Defacement of Property Act"),
    (("¤±´´½",), "Prohibition of Child Marriage Act"),
    (
        (
            "|hº®Ih",
            "|h®Ih",
        ),
        "Prevention of Cruelty to Animals Act",
    ),
)

# sub-rows and BNS sections before their broader parents
_PART1_5_RULES: tuple[HeadRule, ...] = (
    (lambda sno, sig: "|ªix" in sig and sig.startswith("Jx"), "Attempt to Murder"),
    (lambda sno, sig: sig == "Jx" or "BNS103" in sig, "Murder"),
    (("ºn¹¨x¹ª´v",), "Culpable Homicide"),
    (("¤±iEò®",), "Rape"),
    (lambda sno, sig: "18´¹´®±" in sig and sno.startswith("4"), "Rape (Adult 18+)"),
    (("18´¹´®±",), "Molestation (Adult 18+)"),
    (lambda sno, sig: "18´¹J±±" in sig and sno.startswith("4"), "Rape (Minor <18)"),
    (("18´¹J±±",), "Molestation (Minor <18)"),
    (("´ª´ºªEòn®b",), "Dacoity (Professional)"),
    (("ijEòn®b",), "Dacoity (Technical)"),
    (("n®bSiª®",), "Prep for Dacoity"),
    (("n®b(",), "Dacoity"),
    (
        lambda sno, sig: "BNS309(5)" in sig or ("V¤®S®" in sig and "|ªix" in sig),
        "Attempt to Robbery",
    ),
    (
        (
            "SxS®",
            "309(4)",
        ),
        "Chain Snatching",
    ),
    (("<i®V¤®S®",), "Other Robbery"),
    (("V¤®S®",), "Robbery"),
    (("n´ºP®¡òb",), "Burglary (Day)"),
    (("®jP®¡òb",), "Burglary (Night)"),
    (("P®¡òb",), "Total Burglary"),
    (("º´S®",), "Total Theft"),
    (("ºªEò±S®",), "Bicycle Theft"),
    (("nSEò´½x",), "Two-Wheeler Theft"),
    (
        lambda sno, sig: "ixSEò´½x" in sig or (sno.startswith("10.B.2") and "SEò´½x" in sig),
        "Three-Wheeler Theft",
    ),
    (("S®SEò´½x",), "Four-Wheeler Theft"),
    (("´½x{]S®",), "Vehicle Parts Theft"),
    (("´½xS®",), "Total Motor Vehicle Theft"),
    (("Eò{®",), "Copper Wire/Material Theft"),
    (("{Eò]S®",), "Pocket Picking"),
    (
        (
            "BNS304(2)",
            "ºxËSM",
        ),
        "Snatching (BNS 304(2))",
    ),
    (("<i®S®",), "Other Theft"),
    (lambda sno, sig: sig == "<i®" and sno.startswith("10.F"), "Other Theft (excl. Snatching)"),
    (lambda sno, sig: sig == "<i®", "Assault on Public Servant (Other)"),
    (("BNS189",), "Unlawful Assembly (BNS 189)"),
    (("BNS191",), "Rioting (BNS 191-193)"),
    (lambda sno, sig: sig == "nM", "Rioting"),
    (("BNS316",), "Criminal Breach of Trust (BNS 316(2))"),
    (("BNS319",), "Cheating by Personation (BNS 319)"),
    (("´¸´ºPi",), "Criminal Breach of Trust"),
    (("¡òº´hEò{±x",), "Cheating (Plain)"),
    (("¡òº´hEò+ª]",), "Cheating (IT/Cyber)"),
    (("¡òº´hEò",), "Cheating"),
    (("¤x´]xh/x]",), "Counterfeiting"),
    (("{³´xxh",), "Kidnapping & Abduction"),
    (("BNS117",), "Hurt (BNS 117,118)"),
    (
        lambda sno, sig: "BNS125(b)" in sig and "IPC338" in sig,
        "Grievous Hurt by Rash Act (BNS 125(b))",
    ),
    (lambda sno, sig: sig == "nJ{i", "Hurt"),
    (("BNS123",), "Hurt by Poison (BNS 123)"),
    (("º.x.½±±",), "Assault on Public Servant"),
    (lambda sno, sig: sig == "{±º", "Assault on Public Servant (Police)"),
    (("´xª¦M",), "Molestation"),
    (("+i¨½iª",), "Abetment/Attempt to Suicide"),
    (("½]+xb®x",), "Fatal Motor Accident (Hit & Run)"),
    (("<i®|hiEò+{Pi",), "Fatal Motor Accident (Other)"),
    (("|hiEò+{Pi",), "Fatal Motor Accident"),
    (("21.1i21.7",), "Other IPC/BNS (Residual)"),
    (("Jbh",), "Extortion"),
    (("Uô³´hEò",), "Cruelty by Husband/Relatives (498A)"),
    (("BNS281,125(b)",), "Serious Road Accident (BNS 281,125(b))"),
    (("BNS329",), "Criminal Trespass (BNS 329)"),
    (("BNS143",), "Human Trafficking (BNS 143)"),
    (("BNS324",), "Vehicle Vandalism/Arson (BNS 324-329)"),
    (("M¦{i",), "Miscarriage"),
    (("<i®Mx½",), "Other IPC/BNS (Part I-V)"),
)


def _decode_pcpc_head(sno: str, sig: str, in_part6: bool) -> tuple[str, str] | None:
    """(section, head) of a Pimpri-Chinchwad row, or None if unknown."""
    if not sig:
        return None
    if "¦M-5" in sig and "¦M-6" in sig:
        return "grand_total", "Grand Total (Part I-VI)"
    if "BEòh¦M-6" in sig:
        return "part_6", "Total Part VI (SLL & Minor)"
    if "BEòh¦M1i5" in sig:
        return "part_1_5", "Total IPC/BNS (Part I-V)"
    if "BEòh¨±¨k" in sig:
        return "part_1_5", "Total Property Crimes"

    section, rules = ("part_6", _PART6_RULES) if in_part6 else ("part_1_5", _PART1_5_RULES)
    for rule, head in rules:
        if rule(sno, sig) if callable(rule) else any(part in sig for part in rule):
            return section, head
    return None


def _read_row(
    words: list[Word], spans: ColSpans, cols: list[tuple[int, str]], band: tuple[float, float]
) -> dict[str, str] | None:
    """The row's counts by column, "-" where blank; None unless most filled cells are counts."""
    vals: dict[str, str] = {}
    for i, name in cols:
        raw = grid.text(grid.words_in(words, (spans[i][0], band[0], spans[i][1], band[1])))
        vals[name] = (_clean_int(raw) or unrecognized(raw)) if raw else "-"
    counts = sum(INT_RE.match(v) is not None for v in vals.values())
    return vals if 2 * counts > sum(v != "-" for v in vals.values()) else None


def _is_data_row(fmt: str, vals: dict[str, str]) -> bool:
    """Navi Mumbai prints every count; Pimpri-Chinchwad leaves some blank."""
    filled = sum(v != "-" for v in vals.values())
    if fmt == "navi_mumbai":
        return filled == len(vals)
    return filled >= 6 and vals["reg_current"] != "-" and vals["det_current"] != "-"


def parse(pages: Iterable) -> Iterator[dict]:
    """Yield one count per section, head and column."""
    tables = grid.tables(grid.current_pdf())
    fmt: str | None = None
    active_cols: ColSpans | None = None
    in_part6 = False

    for page_no, lines in pages:
        words = grid.words(lines)
        page_tables = tables.get(page_no, [])
        if not page_tables:
            continue

        if fmt is None:
            detected = _detect_format(words, page_tables)
            if detected is None:
                return
            fmt, active_cols = detected

        expected_ncols, cols = (8, NM_COLS) if fmt == "navi_mumbai" else (20, PCPC_COLS)

        for table in page_tables:
            page_cols = _find_col_spans(table, expected_ncols) or active_cols
            if page_cols is None:
                continue
            active_cols = page_cols

            for a, b in pairwise(grid.bands(table)):
                row = grid.in_band(words, a, b)
                vals = _read_row(row, page_cols, cols, (a, b))
                if vals is None or not _is_data_row(fmt, vals):
                    continue
                c0, c1 = (grid.text(grid.words_in(row, (x0, a, x1, b))) for x0, x1 in page_cols[:2])
                if fmt == "navi_mumbai":
                    nm_head = _decode_nm_head(c0, c1)
                    decoded = ("ipc", nm_head) if nm_head else None
                else:
                    decoded = _decode_pcpc_head(*_extract_pcpc_sno_and_sig(c0, c1), in_part6)
                if decoded is None:
                    part = "part_6" if in_part6 else "part_1_5"
                    section = "ipc" if fmt == "navi_mumbai" else part
                    decoded = section, unrecognized(f"{c0} {c1}")
                section, head = decoded
                if head == "Total IPC/BNS (Part I-V)":
                    in_part6 = True
                for _, col_name in cols:
                    yield {
                        "section": section,
                        "head": head,
                        "col": col_name,
                        "value": vals[col_name],
                        "page": page_no,
                    }


def _check_group_sum(
    df: pd.DataFrame,
    section: str,
    parts: Iterable[str],
    total_head: str,
    *,
    allow_optional: frozenset[str] = frozenset(),
) -> pd.Series:
    """Fail the columns where parts do not add to total_head; a blank counts as 0."""
    present = set(df.loc[df["section"] == section, "head"])
    need = [h for h in parts if h in present or h not in allow_optional]
    fn = total_check(
        "head", total_head, need, ["col"], where=f"section == {section!r}", missing="fail"
    )
    return fn(df.assign(value=df["value"].replace({"-": "0", "": "0"})))


@check("subtotals and total = sum of heads")
def heads_sum_to_total(df: pd.DataFrame) -> pd.Series:
    """Subtotals and totals equal the sum of their heads."""
    fail = pd.Series(False, index=df.index)
    sections = set(df["section"])

    if "ipc" in sections:
        fail |= _check_group_sum(df, "ipc", ("Chain Snatching", "Other Robbery"), "Total Robbery")
        fail |= _check_group_sum(
            df, "ipc", ("Burglary (Day)", "Burglary (Night)"), "Total Burglary"
        )
        fail |= _check_group_sum(
            df,
            "ipc",
            ("Heavy Vehicle Theft", "Car/Jeep/Auto Theft", "Motorcycle Theft"),
            "Total Motor Vehicle Theft",
        )
        fail |= _check_group_sum(
            df, "ipc", ("Total Motor Vehicle Theft", "Other Theft"), "Total Theft"
        )
        fail |= _check_group_sum(df, "ipc", NM_TOP_HEADS, "Total IPC/BNS")

    if "part_1_5" in sections:
        fail |= _check_group_sum(
            df,
            "part_1_5",
            PCPC_PROPERTY_HEADS,
            "Total Property Crimes",
        )
        fail |= _check_group_sum(
            df,
            "part_1_5",
            PCPC_PART1_5_HEADS,
            "Total IPC/BNS (Part I-V)",
            allow_optional=frozenset({"Attempt to Robbery", "Hurt by Poison (BNS 123)"}),
        )

    if "part_6" in sections:
        # tables with a residual row print it as its own head; others inside Minor IPC/BNS
        p6_heads = set(df.loc[df["section"] == "part_6", "head"])
        part6_top = list(PCPC_PART6_BASE_HEADS)
        if "Other Part VI (Residual)" in p6_heads:
            part6_top.append("Prevention of Corruption Act")
        fail |= _check_group_sum(df, "part_6", part6_top, "Total Part VI (SLL & Minor)")

    grand_total = total_check(
        "head",
        "Grand Total (Part I-VI)",
        ["Total IPC/BNS (Part I-V)", "Total Part VI (SLL & Minor)"],
        ["col"],
    )
    return fail | grand_total(df)


def checks() -> list:
    return [heads_sum_to_total]
