"""Rajasthan Police Monthly Crime Report."""

from pathlib import Path

import pandas as pd
import pytest
from cli_helpers import extract

from pdfexorcist import recipe

ROOT = Path(__file__).parent.parent
FIXTURES = Path(__file__).parent / "fixtures" / "rajasthan_police_mcr"
RECIPE = ROOT / "pdfexorcist" / "recipes" / "rajasthan_police_mcr" / "recipe.toml"
ALL_COLS = ["cases_current", "cases_prev", "cases_prev_yr", "cases_ytd"]

pytestmark = pytest.mark.usefixtures("wide_console")


def _extract(tmp: Path, fixture: str) -> tuple[int, dict, pd.DataFrame]:
    return extract(tmp, FIXTURES / fixture, RECIPE, ["section", "head"])


def test_rajasthan_mcr_oct_2026(tmp_path: Path) -> None:
    """October 2026: all four sections."""
    code, s, t = _extract(tmp_path, "rajasthan_mcr_2026_10_p1_2_4_5.pdf")
    assert code == 0
    assert s["cells"] == {"total": 136, "verified": 136, "unresolved": 0, "failed_checks": 0}
    assert s["agreement"] == {"3": 136}
    assert len(s["checks_run"]) == 5
    assert len(t) == 34

    assert t.loc[("totals", "Total IPC/BNS"), ALL_COLS].tolist() == [
        "16129",
        "16403",
        "15604",
        "161911",
    ]
    assert t.loc[("totals", "Total SLL"), ALL_COLS].tolist() == [
        "6706",
        "4868",
        "7364",
        "76741",
    ]
    assert t.loc[("totals", "Grand Total"), ALL_COLS].tolist() == [
        "22835",
        "21271",
        "22968",
        "238652",
    ]

    assert t.loc[("ipc", "Murder"), ALL_COLS].tolist() == ["100", "90", "101", "1106"]
    assert t.loc[("ipc", "Kidnapping & Abduction"), ALL_COLS].tolist() == [
        "1981",
        "2356",
        "719",
        "11411",
    ]
    assert t.loc[("ipc", "Rape"), ALL_COLS].tolist() == ["244", "287", "303", "3025"]
    assert t.loc[("ipc", "Other IPC/BNS"), ALL_COLS].tolist() == [
        "10755",
        "10291",
        "11067",
        "111434",
    ]
    assert t.loc[("ipc", "Total IPC/BNS"), "cases_current"] == "16129"
    assert t.loc[("ipc", "Total IPC/BNS"), "cases_ytd"] == "161911"

    assert t.loc[("sll", "Excise Act"), ALL_COLS].tolist() == ["2084", "1283", "2404", "21433"]
    assert t.loc[("sll", "NDPS Act"), ALL_COLS].tolist() == ["706", "483", "331", "7687"]
    assert t.loc[("sll", "IT Act"), ALL_COLS].tolist() == ["33", "33", "32", "329"]
    assert t.loc[("sll", "Noise Pollution Act"), ALL_COLS].tolist() == [
        "698",
        "433",
        "762",
        "8324",
    ]
    assert t.loc[("sll", "Total SLL"), "cases_current"] == "6706"

    assert t.loc[("women", "Dowry Death"), ALL_COLS].tolist() == ["36", "36", "41", "315"]
    assert t.loc[("women", "Cruelty by Husband (498A/85 BNS)"), "cases_current"] == "1068"
    cur_ytd = ["cases_current", "cases_ytd"]
    assert t.loc[("women", "Total Crimes Against Women"), cur_ytd].tolist() == ["3556", "34484"]


def test_rajasthan_mcr_dec_2020_legacy_layout(tmp_path: Path) -> None:
    """December 2020: no totals table, DISCOM printed below Total SLL."""
    code, s, t = _extract(tmp_path, "rajasthan_mcr_2020_12_p1_3_4.pdf")
    assert code == 0
    assert s["cells"] == {"total": 112, "verified": 112, "unresolved": 0, "failed_checks": 0}
    assert s["agreement"] == {"3": 112}
    assert len(t) == 28

    assert t.loc[("ipc", "Murder"), ALL_COLS].tolist() == ["119", "141", "105", "1719"]
    assert t.loc[("ipc", "Total IPC/BNS"), ALL_COLS].tolist() == [
        "13722",
        "16686",
        "12235",
        "193279",
    ]

    # DISCOM is outside Total SLL
    assert t.loc[("sll", "Total SLL"), ["cases_current", "cases_ytd"]].tolist() == ["5178", "67099"]
    assert t.loc[("sll", "DISCOM"), ["cases_current", "cases_ytd"]].tolist() == ["1696", "27079"]

    cur_ytd = ["cases_current", "cases_ytd"]
    assert t.loc[("women", "Total Crimes Against Women"), cur_ytd].tolist() == ["2262", "34368"]


def test_accounting_checks_catch_discrepancies() -> None:
    """Each check catches its own kind of mismatch."""
    r = recipe.load(RECIPE)
    check_fns = {fn.__name__: fn for fn in r.check_functions()}

    df = pd.DataFrame(
        [
            # 100 + 50 is not 160
            {"section": "totals", "head": "Total IPC/BNS", "col": "cases_current", "value": "100"},
            {"section": "totals", "head": "Total SLL", "col": "cases_current", "value": "50"},
            {"section": "totals", "head": "Grand Total", "col": "cases_current", "value": "160"},
            # 10 + 85 is not 105, and 105 is not the 100 above
            {"section": "ipc", "head": "Murder", "col": "cases_current", "value": "10"},
            {"section": "ipc", "head": "Other IPC/BNS", "col": "cases_current", "value": "85"},
            {"section": "ipc", "head": "Total IPC/BNS", "col": "cases_current", "value": "105"},
        ]
    )
    assert check_fns["totals ipc + sll = Grand Total"](df).sum() == 3
    assert check_fns["ipc heads = Total IPC/BNS"](df).sum() == 3
    assert check_fns["totals match section totals"](df).sum() == 2
