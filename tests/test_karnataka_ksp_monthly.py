"""Karnataka State Police Monthly Crime Review: both matrices."""

from pathlib import Path

import pandas as pd
import pytest
from cli_helpers import extract

ROOT = Path(__file__).parent.parent
FIXTURES = Path(__file__).parent / "fixtures" / "karnataka_ksp_monthly"
RECIPE = ROOT / "pdfexorcist" / "recipes" / "karnataka_ksp_monthly" / "recipe.toml"

COMMISSIONERATES = [
    "Bengaluru City",
    "Mysuru City",
    "Mangaluru City",
    "Hubballi-Dharwad City",
    "Belagavi City",
    "Kalaburagi City",
]

pytestmark = pytest.mark.usefixtures("wide_console")


def _extract(tmp: Path, fixture: str) -> tuple[int, dict, pd.DataFrame]:
    return extract(tmp, FIXTURES / fixture, RECIPE, ["table", "unit"])


def test_ksp_2026_10_both_tables(tmp_path: Path) -> None:
    """October 2026: both matrices."""
    code, s, t = _extract(tmp_path, "ksp_2026_10_sample.pdf")
    assert code == 0
    assert s["cells"] == {"total": 1872, "verified": 1872, "unresolved": 0, "failed_checks": 0}
    assert s["agreement"] == {"3": 1872}
    assert s["checks_run"] == ["units = state total"]

    for tbl in ("district_review", "major_heads"):
        sub = t.loc[tbl]
        assert len(sub) == 39
        for unit in [*COMMISSIONERATES, "Bengaluru South", "Karnataka Railways", "Total"]:
            assert unit in sub.index

    assert t.loc[
        ("district_review", "Bengaluru City"),
        ["murder", "robbery", "theft", "snatching", "cyber_crime", "pocso", "ndps", "mv_theft"],
    ].tolist() == ["16", "18", "670", "29", "892", "53", "184", "368"]
    assert t.loc[
        ("district_review", "Total"),
        ["murder", "robbery", "theft", "snatching", "cyber_crime", "pocso", "ndps", "sll"],
    ].tolist() == ["92", "53", "1588", "31", "1249", "326", "547", "5129"]

    # hurt, cruelty_by_husband and dp_act have shifted headers
    assert t.loc[
        ("major_heads", "Bengaluru City"),
        [
            "murder",
            "attempt_to_murder",
            "rape",
            "hurt",
            "cruelty_by_husband",
            "fatal_accidents",
            "non_fatal_accidents",
            "molestation",
            "dp_act",
            "cyber_crime",
            "pocso_rape",
            "pocso_others",
        ],
    ].tolist() == ["16", "38", "11", "309", "47", "96", "426", "66", "90", "892", "39", "14"]
    assert t.loc[
        ("major_heads", "Total"),
        ["murder", "attempt_to_murder", "hurt", "cruelty_by_husband", "pocso_rape", "pocso_others"],
    ].tolist() == ["92", "317", "1496", "281", "242", "84"]
    # printed blank
    assert t.loc[("major_heads", "Karnataka Railways"), "gambling"] == "0"


def test_ksp_2023_01_district_review(tmp_path: Path) -> None:
    """January 2023, before major_heads was printed."""
    code, s, t = _extract(tmp_path, "ksp_2023_01_p20.pdf")
    assert code == 0
    assert s["cells"] == {"total": 975, "verified": 975, "unresolved": 0, "failed_checks": 0}
    assert s["agreement"] == {"3": 975}
    sub = t.loc["district_review"]
    assert len(sub) == 39
    assert "Ramanagara" in sub.index
    assert sub.loc[
        "Bengaluru City",
        ["murder", "dacoity", "robbery", "chain_snatching", "theft", "cyber_crime", "ndps"],
    ].tolist() == ["14", "3", "52", "15", "643", "1077", "217"]
    assert sub.loc[
        "Total",
        ["murder", "dacoity", "robbery", "chain_snatching", "theft", "cyber_crime", "ndps"],
    ].tolist() == ["104", "11", "98", "54", "1646", "1325", "362"]


def test_ksp_2024_12_major_heads(tmp_path: Path) -> None:
    """December 2024: title inside the table, a Coastal Security Police row, a blank CID row."""
    code, s, t = _extract(tmp_path, "ksp_2024_12_p41.pdf")
    assert code == 0
    assert s["cells"] == {"total": 840, "verified": 840, "unresolved": 0, "failed_checks": 0}
    assert s["agreement"] == {"3": 840}
    sub = t.loc["major_heads"]
    assert len(sub) == 40
    assert "CID" not in sub.index
    assert "Coastal Security Police" in sub.index
    cols = [
        "murder",
        "attempt_to_murder",
        "hurt",
        "cruelty_by_husband",
        "dowry_deaths",
        "cyber_crime",
        "pocso",
        "pocso_rape",
    ]
    assert sub.loc["Bengaluru City", cols].tolist() == [
        "7",
        "28",
        "276",
        "32",
        "0",
        "1202",
        "35",
        "25",
    ]
    assert sub.loc["Total", cols].tolist() == [
        "94",
        "256",
        "1300",
        "217",
        "5",
        "1494",
        "293",
        "203",
    ]


def test_int_value_handles_space_separated_thousands() -> None:
    """A count with spaces for thousands is read whole."""
    from karnataka_ksp_monthly import _int_value

    box = (0.0, 0.0, 100.0, 20.0)
    assert _int_value([("1", (10.0, 5.0, 20.0, 15.0)), ("234", (25.0, 5.0, 50.0, 15.0))], box) == (
        "1234"
    )
    assert _int_value([("1,", (10.0, 5.0, 22.0, 15.0)), ("234", (25.0, 5.0, 50.0, 15.0))], box) == (
        "1234"
    )
    assert _int_value([("1 23 456", (10.0, 5.0, 60.0, 15.0))], box) == "123456"
    assert _int_value([("-", (10.0, 5.0, 20.0, 15.0))], box) is None
