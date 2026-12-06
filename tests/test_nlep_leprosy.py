"""DGHS NLEP leprosy annual report annexures (2024-25, 2025-26) and 2013-14 district tables."""

import json
import shutil
from pathlib import Path

import pandas as pd
import pytest
from cli_helpers import run

ROOT = Path(__file__).parent.parent
FIXTURES = Path(__file__).parent / "fixtures" / "nlep_leprosy"
ANNUAL_RECIPE = ROOT / "pdfexorcist" / "recipes" / "nlep_leprosy" / "recipe.toml"
DISTRICT_RECIPE = ROOT / "pdfexorcist" / "recipes" / "nlep_leprosy" / "district.toml"

pytestmark = pytest.mark.usefixtures("wide_console")


def _extract(tmp: Path, fixture: str, recipe: Path) -> tuple[int, dict, pd.DataFrame]:
    pdf = tmp / fixture
    shutil.copy(FIXTURES / fixture, pdf)
    r = run(["extract", str(pdf), "--recipe", str(recipe), "--json", "-q"])
    summary = json.loads(r.stdout)
    table = pd.read_csv(pdf.with_suffix(".csv"), dtype=str, keep_default_na=False)
    return r.exit_code, summary, table


def test_nlep_2025_26_all_annexures(tmp_path: Path) -> None:
    """2025-26 Annexures 1.1, 1.4, 7 and 8: 1,241 cells verified, zero check failures."""
    code, s, t = _extract(tmp_path, "nlep_2025_26_annexures.pdf", ANNUAL_RECIPE)
    assert code == 0 and s["cells"]["unresolved"] == 0 and s["cells"]["failed_checks"] == 0
    assert s["cells"]["verified"] == 1241
    t = t.set_index(["annexure", "state"])
    assert t.loc[
        ("ann1_1", "Total"),
        ["population", "new_pb", "new_mb", "new_total", "prev_total", "pr", "ancdr"],
    ].tolist() == [
        "1453896642",
        "30490",
        "61293",
        "91783",
        "80836",
        "0.56",
        "6.31",
    ]
    assert t.loc[
        ("ann1_4", "Total"), ["new_total", "g1d", "g2d", "rft", "deleted_total"]
    ].tolist() == [
        "91783",
        "5005",
        "1945",
        "89714",
        "93053",
    ]
    assert t.loc[
        ("ann7", "Total"), ["index_cases", "contacts_examined", "sdr_administered", "flc_new_cases"]
    ].tolist() == [
        "91783",
        "2363732",
        "1544383",
        "219",
    ]
    assert t.loc[
        ("ann8", "Total"), ["lcdc_districts", "lcdc_screened_pop", "lcdc_cases_confirmed"]
    ].tolist() == [
        "458",
        "747689097",
        "24367",
    ]


def test_nlep_2024_25_ann1_1_flags_printed_total(tmp_path: Path) -> None:
    """2024-25 Ann 1.1: space-grouped integers read; flags printed India prev +3 gap."""
    code, s, t = _extract(tmp_path, "nlep_2024_25_ann1_1.pdf", ANNUAL_RECIPE)
    assert code == 1 and s["cells"]["unresolved"] == 0
    assert s["checks"] == {"states = total": 74}  # 37 rows x (prev_pb, prev_total)
    t = t.set_index(["annexure", "state"])
    assert t.loc[
        ("ann1_1", "Andhra Pradesh"), ["population", "new_total", "prev_total", "pr", "ancdr"]
    ].tolist() == [
        "54239725",
        "3403",
        "2503",
        "0.46",
        "6.27",
    ]
    assert t.loc[
        ("ann1_1", "Total"), ["population", "new_total", "prev_total", "pr", "ancdr"]
    ].tolist() == [
        "1443042584",
        "100957",
        "82297",
        "0.57",
        "7.00",
    ]


def test_nlep_2013_14_district_ancdr(tmp_path: Path) -> None:
    """2013-14 District ANCDR: AP and Arunachal (incl. blank-ANCDR Longding) sum cleanly."""
    code, s, t = _extract(tmp_path, "nlep_2013_14_ancdr_p1-2.pdf", DISTRICT_RECIPE)
    assert code == 0 and s["cells"]["unresolved"] == 0 and s["cells"]["failed_checks"] == 0
    t = t.set_index(["state", "row"])
    assert t.loc[
        ("ANDHRA PRADESH", "1"),
        ["district", "population", "new_cases", "ancdr", "prevalence", "pr"],
    ].tolist() == [
        "Adilabad",
        "2825725",
        "321",
        "11.36",
        "237",
        "0.84",
    ]
    assert t.loc[
        ("ANDHRA PRADESH", "Total"), ["population", "new_cases", "prevalence"]
    ].tolist() == [
        "87386542",
        "7108",
        "4809",
    ]
    assert t.loc[
        ("ARUNACHAL PRADESH", "40"), ["district", "population", "new_cases", "prevalence", "pr"]
    ].tolist() == [
        "Longding",
        "56372",
        "0",
        "1",
        "0.18",
    ]
    assert t.loc[
        ("ARUNACHAL PRADESH", "Total"), ["population", "new_cases", "prevalence"]
    ].tolist() == [
        "1481527",
        "23",
        "29",
    ]


def test_nlep_2013_14_district_deformity(tmp_path: Path) -> None:
    """2013-14 District Deformity: Andhra Pradesh and Arunachal Pradesh G2D sums pass."""
    code, s, t = _extract(tmp_path, "nlep_2013_14_deformity_p1-2.pdf", DISTRICT_RECIPE)
    assert code == 0 and s["cells"]["unresolved"] == 0 and s["cells"]["failed_checks"] == 0
    t = t.set_index(["state", "row"])
    assert t.loc[("ANDHRA PRADESH", "2"), ["district", "g2d", "g2d_rate_per_million"]].tolist() == [
        "Ananthapur",
        "44",
        "10.44",
    ]
    assert t.loc[
        ("ANDHRA PRADESH", "Total"), ["population", "g2d", "g2d_rate_per_million"]
    ].tolist() == [
        "87386542",
        "418",
        "4.78",
    ]
