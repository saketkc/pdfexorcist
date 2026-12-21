"""Maharashtra city police monthly crime: Navi Mumbai and Pimpri-Chinchwad."""

from pathlib import Path

import pandas as pd
import pytest
from cli_helpers import extract

ROOT = Path(__file__).parent.parent
FIXTURES = Path(__file__).parent / "fixtures" / "maharashtra_city_monthly"
RECIPE = ROOT / "pdfexorcist" / "recipes" / "maharashtra_city_monthly" / "recipe.toml"

pytestmark = pytest.mark.usefixtures("wide_console")


def _extract(tmp: Path, fixture: str) -> tuple[int, dict, pd.DataFrame]:
    return extract(tmp, FIXTURES / fixture, RECIPE, ["section", "head"])


def test_navi_mumbai_2026_11(tmp_path: Path) -> None:
    """Navi Mumbai, November 2026."""
    code, s, t = _extract(tmp_path, "navi_mumbai_2026_11.pdf")
    assert code == 0
    assert s["cells"] == {"total": 210, "verified": 210, "unresolved": 0, "failed_checks": 0}
    assert s["agreement"] == {"3": 210}
    assert s["checks_run"] == ["subtotals and total = sum of heads"]
    assert len(t) == 35

    cols = ["reg_current", "det_current", "reg_prev", "det_prev", "reg_same_ly", "det_same_ly"]
    assert t.loc[("ipc", "Murder"), cols].tolist() == ["6", "5", "7", "7", "3", "3"]
    assert t.loc[("ipc", "Rape"), cols].tolist() == ["14", "14", "23", "23", "20", "19"]
    assert t.loc[("ipc", "Total Robbery"), cols].tolist() == ["18", "13", "14", "7", "17", "7"]
    assert t.loc[("ipc", "Total Motor Vehicle Theft"), cols].tolist() == [
        "72",
        "18",
        "95",
        "24",
        "78",
        "11",
    ]
    # pdfium swaps two letters in this label
    assert t.loc[("ipc", "Total Theft"), cols].tolist() == ["153", "45", "176", "64", "168", "43"]
    assert t.loc[("ipc", "Total IPC/BNS"), cols].tolist() == [
        "892",
        "646",
        "1076",
        "791",
        "800",
        "565",
    ]


def test_pcpc_2026_03(tmp_path: Path) -> None:
    """Pimpri-Chinchwad, March 2026."""
    code, s, t = _extract(tmp_path, "pcpc_2026_03.pdf")
    assert code == 0
    assert s["cells"] == {"total": 550, "verified": 550, "unresolved": 0, "failed_checks": 0}
    assert s["agreement"] == {"3": 550}
    assert s["checks_run"] == ["subtotals and total = sum of heads"]
    assert len(t) == 55

    cols = [
        "reg_current",
        "det_current",
        "reg_prev",
        "det_prev",
        "reg_same_ly",
        "det_same_ly",
        "reg_ytd",
        "det_ytd",
        "reg_ytd_prev",
        "det_ytd_prev",
    ]
    assert t.loc[("part_1_5", "Murder"), cols].tolist() == [
        "4",
        "4",
        "7",
        "7",
        "2",
        "2",
        "14",
        "14",
        "12",
        "12",
    ]
    assert t.loc[("part_1_5", "Total Property Crimes"), cols].tolist() == [
        "189",
        "82",
        "204",
        "80",
        "180",
        "74",
        "591",
        "262",
        "523",
        "237",
    ]
    assert t.loc[("part_1_5", "Total IPC/BNS (Part I-V)"), cols].tolist() == [
        "702",
        "535",
        "611",
        "432",
        "561",
        "405",
        "1883",
        "1392",
        "1663",
        "1238",
    ]
    assert t.loc[("part_6", "Total Part VI (SLL & Minor)"), cols].tolist() == [
        "449",
        "437",
        "360",
        "348",
        "441",
        "434",
        "1343",
        "1305",
        "1075",
        "1056",
    ]
    assert t.loc[("grand_total", "Grand Total (Part I-VI)"), cols].tolist() == [
        "1151",
        "972",
        "971",
        "780",
        "1002",
        "839",
        "3226",
        "2697",
        "2738",
        "2294",
    ]
    # serial 9 is printed again on page 2
    assert t.loc[("part_6", "Prohibition Act"), ["reg_current", "reg_ytd"]].tolist() == [
        "183",
        "655",
    ]
