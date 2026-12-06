"""IRDAI Form NL-47: Profile & Performance of Health, PA & Travel Insurance Products."""

import json
import shutil
from pathlib import Path

import pandas as pd
import pytest
from cli_helpers import run

ROOT = Path(__file__).parent.parent
FIXTURES = Path(__file__).parent / "fixtures" / "irdai_nl47"
RECIPE = ROOT / "pdfexorcist" / "recipes" / "irdai_nl47" / "recipe.toml"

pytestmark = pytest.mark.usefixtures("wide_console")


def _extract(tmp: Path, fixture: str) -> tuple[int, dict, pd.DataFrame]:
    pdf = tmp / fixture
    shutil.copy(FIXTURES / fixture, pdf)
    r = run(["extract", str(pdf), "--recipe", str(RECIPE), "--json", "-q"])
    summary = json.loads(r.stdout)
    table = pd.read_csv(pdf.with_suffix(".csv"), dtype=str, keep_default_na=False)
    return r.exit_code, summary, table.set_index("sno")


def test_hdfc_ergo_nl47_fy25_26(tmp_path: Path) -> None:
    """HDFC ERGO FY 2025-26 Form NL-47: 63 products, 3/3 agreement, 0 failed checks."""
    code, s, t = _extract(tmp_path, "hdfc_ergo_nl47_fy25_26.pdf")
    assert code == 0
    assert s["cells"] == {"total": 1071, "verified": 1071, "unresolved": 0, "failed_checks": 0}
    assert s["agreement"] == {"3": 1071}
    assert len(s["checks_run"]) == 2
    assert len(t) == 63

    # Row 1: tiny 3.37 pt font with negative combined ratio and all five policy-age buckets
    assert t.loc["1", "uin"] == "101Y115V05"
    assert t.loc["1", "product"] == "Click 2 Protect Health"
    assert t.loc[
        "1", ["lives_insured", "incurred_claims_ratio_pct", "combined_ratio_pct"]
    ].tolist() == [
        "21202",
        "76",
        "-77",
    ]
    assert t.loc["1", "policies_total"] == "8836"

    # Row 15: overflowing product name ("Co Ltd") overprinted on "6,593" in Lives Insured
    assert t.loc["15", "uin"] == "HDFHLIP20175V011920"
    assert t.loc["15", "lives_insured"] == "6593"
    assert t.loc["15", "policies_total"] == "2826"

    # Row 25: IRDAI 2023 statutory PWD / HIV / Mental Illness product
    assert t.loc["25", "uin"] == "HDFHLIP23192V012223"
    assert t.loc["25", "product"] == "HDFC ERGO Equicover Health"
    assert t.loc[
        "25", ["lives_insured", "policies_lt_1yr", "policies_1_3yr", "policies_total"]
    ].tolist() == [
        "5",
        "10",
        "3",
        "13",
    ]

    # Row 26: flagship retail product (1.37M policies)
    assert t.loc["26", "uin"] == "HDFHLIP25041V062425"
    assert t.loc["26", "lives_insured"] == "3283841"
    assert t.loc["26", "policies_total"] == "1371213"

    # Row 35: product literally named "Travel Insurance" must not be dropped as a section banner
    assert t.loc["35", "uin"] == "HDFTIOP22056V022122"
    assert t.loc["35", "product"] == "Travel Insurance"
    assert t.loc["35", "policies_total"] == "1734"


def test_suggest_matches_hdfc_ergo_nl47() -> None:
    """`pdfexorcist recipe suggest` identifies irdai_nl47 on the HDFC ERGO fixture."""
    r = run(["recipe", "suggest", str(FIXTURES / "hdfc_ergo_nl47_fy25_26.pdf"), "--json"])
    assert r.exit_code == 0, r.output
    found = json.loads(r.stdout)["recipes"]
    assert found[0]["recipe"] == "irdai_nl47" and found[0]["fits"]
    assert found[0]["cells"] == 1071 and found[0]["failed_checks"] == []
