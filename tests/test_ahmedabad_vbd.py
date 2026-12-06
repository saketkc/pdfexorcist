"""Ahmedabad Municipal Corporation (AMC) Health Malaria PAD 2021 tables (pp. 14-18)."""

import json
import shutil
from pathlib import Path

import pandas as pd
import pytest
from cli_helpers import run

ROOT = Path(__file__).parent.parent
FIXTURES = Path(__file__).parent / "fixtures" / "ahmedabad_vbd"
RECIPE = ROOT / "pdfexorcist" / "recipes" / "ahmedabad_vbd" / "recipe.toml"

pytestmark = pytest.mark.usefixtures("wide_console")


def test_ahmedabad_vbd(tmp_path: Path) -> None:
    """Pin 61-year Malaria, 16-year Dengue serology (incl. unruled 2021 May), and 6-zone sums."""
    pdf = tmp_path / "amc.pdf"
    shutil.copy(FIXTURES / "amc_malaria_dengue_p14-18.pdf", pdf)
    r = run(["extract", str(pdf), "--recipe", str(RECIPE), "--json", "-q"])
    s = json.loads(r.stdout)
    assert r.exit_code == 0 and s["cells"]["unresolved"] == 0 and s["cells"]["failed_checks"] == 0
    assert s["cells"]["verified"] == 752

    t = pd.read_csv(pdf.with_suffix(".csv"), dtype=str, keep_default_na=False)
    t = t.set_index(["table_type", "year", "zone"])
    assert t.loc[("malaria_annual", "1961", "Total"), "blood_smears_examined"] == "29920"
    assert t.loc[("malaria_annual", "1976", "Total"), "positive_cases"] == "44498"
    assert t.loc[("malaria_annual", "2021", "Total"), ["period", "pf_cases"]].tolist() == [
        "May",
        "2",
    ]
    assert t.loc[("dengue_serology", "2007", "Total"), "outdoor_igm_positive"] == "124"
    assert t.loc[("dengue_serology", "2021", "Total"), "total_serum_tested"] == "1315"
    assert t.loc[("dengue_serology", "2021", "Total"), "outdoor_igm_positive"] == "0"
    assert t.loc[("dengue_zone", "2019", "Total"), "igm_positive"] == "2973"
    assert t.loc[("dengue_zone", "2021", "Total"), "igm_positive"] == "51"
