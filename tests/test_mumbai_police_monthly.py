"""Mumbai Police monthly crime statistics: IPC/BNS and crime against women."""

import csv
from pathlib import Path

import pandas as pd
import pytest
from cli_helpers import extract

ROOT = Path(__file__).parent.parent
FIXTURES = Path(__file__).parent / "fixtures" / "mumbai_police_monthly"
RECIPE = ROOT / "pdfexorcist" / "recipes" / "mumbai_police_monthly" / "recipe.toml"
MANIFEST = list(csv.DictReader((FIXTURES / "manifest.csv").open(encoding="utf-8")))

pytestmark = pytest.mark.usefixtures("wide_console")


def _extract(tmp: Path, fixture: str) -> tuple[dict, pd.DataFrame]:
    code, summary, table = extract(tmp, FIXTURES / fixture, RECIPE, ["section", "head"])
    assert code == 0, summary
    return summary, table


@pytest.fixture(scope="module")
def results(tmp_path_factory: pytest.TempPathFactory) -> dict[str, tuple[dict, pd.DataFrame]]:
    tmp = tmp_path_factory.mktemp("mumbai")
    return {m["fixture"]: _extract(tmp, m["fixture"]) for m in MANIFEST}


def test_every_cell_unanimous_and_balances(results) -> None:
    """Every layout reads without disagreement and passes its checks."""
    totals = {}
    for fixture, (s, _) in results.items():
        c = s["cells"]
        assert c["verified"] == c["total"] and c["unresolved"] == 0, fixture
        assert c["failed_checks"] == 0, fixture
        assert s["agreement"] == {"3": c["total"]}, fixture
        assert len(s["checks_run"]) == 3, fixture
        totals[fixture] = c["total"]
    assert totals == {
        "mumbai_2020_04_p1-2.pdf": 370,
        "mumbai_2023_10_p1-2.pdf": 420,
        "mumbai_2026_10_p1-2.pdf": 440,
    }


def test_2020_04_unruled_p1_and_overflowing_p2(results) -> None:
    """April 2020: page 1 without rules, page 2 labels running into the next row."""
    t = results["mumbai_2020_04_p1-2.pdf"][1]
    cols = ["reg_current", "det_current", "reg_prev", "det_prev", "reg_ytd"]

    assert t.loc[("ipc", "Murder"), cols].tolist() == ["8", "7", "12", "10", "47"]
    assert t.loc[("ipc", "Dacoity"), cols].tolist() == ["0", "0", "1", "0", "4"]
    assert t.loc[("ipc", "Robbery"), cols].tolist() == ["17", "12", "55", "47", "237"]
    assert t.loc[("ipc", "Chain Snatching"), cols].tolist() == ["0", "0", "14", "9", "42"]
    assert t.loc[("ipc", "Other IPC/BNS"), cols].tolist() == [
        "5278",
        "4955",
        "2260",
        "1731",
        "11118",
    ]
    assert t.loc[("ipc", "Total IPC/BNS"), cols].tolist() == [
        "5703",
        "5113",
        "3660",
        "2461",
        "16518",
    ]

    assert t.loc[("women", "Insult to Modesty (509)"), cols].tolist() == [
        "9",
        "3",
        "40",
        "18",
        "157",
    ]
    assert t.loc[("women", "Dowry Prohibition Act"), cols].tolist() == ["0", "0", "1", "0", "3"]
    assert t.loc[("women", "Cruelty by Husband - Dowry (498A)"), cols].tolist() == [
        "4", "1", "30", "6", "148"
    ]  # fmt: skip
    assert t.loc[("women", "Murder - Other Reasons"), cols].tolist() == ["0", "0", "0", "0", "9"]
    assert t.loc[("women", "Cruelty by Husband - Other Reasons (498A)"), cols].tolist() == [
        "0", "0", "0", "0", "19"
    ]  # fmt: skip
    assert t.loc[("women", "Total Crime Against Women"), cols].tolist() == [
        "89", "34", "452", "291", "1621"
    ]  # fmt: skip


def test_2023_10_oversized_cambria_fontmetrics(results) -> None:
    """October 2023: rows stay apart once the font metrics are repaired."""
    t = results["mumbai_2023_10_p1-2.pdf"][1]
    cols = ["reg_current", "det_current", "reg_prev", "det_prev", "reg_ytd"]

    assert t.loc[("ipc", "Murder"), cols].tolist() == ["12", "11", "5", "3", "105"]
    assert t.loc[("ipc", "Chain Snatching"), cols].tolist() == ["18", "13", "9", "8", "105"]
    # Robbery - Chain Snatching is wrapped
    assert ("ipc", "Snatching") not in t.index
    assert t.loc[("ipc", "Total IPC/BNS"), cols].tolist() == [
        "4492", "2843", "4157", "2575", "36170"
    ]  # fmt: skip

    assert t.loc[("women", "Rape (Minor)"), cols].tolist() == ["39", "36", "28", "27", "490"]
    assert t.loc[("women", "Rape (Major)"), cols].tolist() == ["44", "25", "32", "16", "324"]
    assert t.loc[("women", "Total Rape"), cols].tolist() == ["83", "61", "60", "43", "814"]
    assert t.loc[("women", "Kidnapping (Minor)"), cols].tolist() == ["119", "86", "86", "61", "988"]
    assert t.loc[("women", "Kidnapping (Major)"), cols].tolist() == ["4", "4", "0", "0", "10"]
    assert t.loc[("women", "Total Kidnapping"), cols].tolist() == ["123", "90", "86", "61", "998"]
    assert t.loc[("women", "Cruelty by Husband - Dowry (498A)"), cols].tolist() == [
        "65", "43", "52", "26", "637"
    ]  # fmt: skip
    assert t.loc[("women", "Cruelty by Husband - Other Reasons (498A)"), cols].tolist() == [
        "16", "8", "10", "5", "139"
    ]  # fmt: skip
    assert t.loc[("women", "Rape with POCSO"), cols].tolist() == ["39", "36", "28", "27", "490"]
    assert t.loc[("women", "Molestation with POCSO"), cols].tolist() == [
        "55", "49", "34", "31", "415"
    ]  # fmt: skip
    assert t.loc[("women", "Total Crime Against Women"), cols].tolist() == [
        "568", "433", "418", "298", "4968"
    ]  # fmt: skip


def test_2026_10_bns_sec69_overflow_and_snatching(results) -> None:
    """October 2026: a label running into its count."""
    t = results["mumbai_2026_10_p1-2.pdf"][1]
    cols = ["reg_current", "det_current", "reg_prev", "det_prev", "reg_ytd"]

    # printed "Mejor)28"
    assert t.loc[("ipc", "Sexual Offences (BNS 69)"), cols].tolist() == [
        "28", "20", "33", "21", "300"
    ]  # fmt: skip
    assert t.loc[("women", "Sexual Offences (BNS 69)"), cols].tolist() == [
        "28", "20", "33", "21", "300"
    ]  # fmt: skip

    assert t.loc[("ipc", "Chain Snatching"), cols].tolist() == ["6", "5", "16", "15", "93"]
    assert t.loc[("ipc", "Snatching"), cols].tolist() == ["9", "7", "12", "9", "126"]
    assert t.loc[("ipc", "Total IPC/BNS"), cols].tolist() == [
        "7544", "5967", "5652", "4230", "68668"
    ]  # fmt: skip

    assert t.loc[("women", "Rape (Minor)"), cols].tolist() == ["55", "50", "49", "45", "570"]
    assert t.loc[("women", "Rape (Major)"), cols].tolist() == ["11", "10", "5", "0", "160"]
    assert t.loc[("women", "Total Rape"), cols].tolist() == ["66", "60", "54", "45", "730"]
    assert t.loc[("women", "Kidnapping (Minor)"), cols].tolist() == [
        "145", "122", "130", "107", "1140"
    ]  # fmt: skip
    assert t.loc[("women", "Kidnapping (Major)"), cols].tolist() == [
        "271", "169", "149", "77", "431"
    ]  # fmt: skip
    assert t.loc[("women", "Total Kidnapping"), cols].tolist() == [
        "416", "291", "279", "184", "1571"
    ]  # fmt: skip
    assert t.loc[("women", "Cruelty by Husband - Dowry (498A)"), cols].tolist() == [
        "47", "33", "32", "22", "427"
    ]  # fmt: skip
    assert t.loc[("women", "Cruelty by Husband - Other Reasons (498A)"), cols].tolist() == [
        "44", "27", "42", "31", "406"
    ]  # fmt: skip
    assert t.loc[("women", "Total Crime Against Women"), cols].tolist() == [
        "870", "678", "677", "515", "5913"
    ]  # fmt: skip


def test_expand_glued_splits_section_numbered_counts() -> None:
    """Counts equal to a section number still split from a label; real citations do not."""
    from mumbai_police_monthly import _expand_glued

    words = [
        ("Snatching)302", (100.0, 10.0, 210.0, 20.0)),
        ("Mejor)354", (100.0, 25.0, 210.0, 35.0)),
        ("IPC302", (100.0, 40.0, 210.0, 50.0)),
        ("BNS69", (100.0, 55.0, 210.0, 65.0)),
        ("Sec.354", (100.0, 70.0, 210.0, 80.0)),
        ("Section376", (100.0, 85.0, 210.0, 95.0)),
        ("POCSO12", (100.0, 100.0, 210.0, 110.0)),
        ("Modesty(u/s354)", (100.0, 115.0, 210.0, 125.0)),
    ]
    out = [t for t, _ in _expand_glued(words, data_x0=200.0)]
    assert out == [
        "Snatching)",
        "302",
        "Mejor)",
        "354",
        "IPC302",
        "BNS69",
        "Sec.354",
        "Section376",
        "POCSO12",
        "Modesty(u/s354)",
    ]
