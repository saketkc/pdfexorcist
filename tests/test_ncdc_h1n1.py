"""NCDC Seasonal Influenza (H1N1) annual State/UT tables, 2010-2017 and 2019-2025."""

import json
import shutil
from pathlib import Path

import pandas as pd
import pytest
from cli_helpers import run

ROOT = Path(__file__).parent.parent
FIXTURES = Path(__file__).parent / "fixtures" / "ncdc_h1n1"
RECIPE = ROOT / "pdfexorcist" / "recipes" / "ncdc_h1n1" / "recipe.toml"

pytestmark = pytest.mark.usefixtures("wide_console")


def _extract(tmp: Path, fixture: str) -> tuple[int, dict, pd.DataFrame]:
    pdf = tmp / fixture
    shutil.copy(FIXTURES / fixture, pdf)
    r = run(["extract", str(pdf), "--recipe", str(RECIPE), "--json", "-q"])
    summary = json.loads(r.stdout)
    table = pd.read_csv(pdf.with_suffix(".csv"), dtype=str, keep_default_na=False)
    return r.exit_code, summary, table.set_index(["state", "year"])


def test_ncdc_h1n1_2010_2017(tmp_path: Path) -> None:
    """2010-2017: wrapped integers joined, pre-2014 Telangana dashes skipped, all 16 sums pass."""
    code, s, t = _extract(tmp_path, "ncdc_h1n1_2010_2017.pdf")
    assert code == 0 and s["cells"]["unresolved"] == 0 and s["cells"]["failed_checks"] == 0
    assert s["cells"]["verified"] == 584
    assert t.loc[("Chandigarh", "2010"), ["cases", "deaths"]].tolist() == ["75", "0"]
    assert t.loc[("Chhattisgarh", "2010"), ["cases", "deaths"]].tolist() == ["50", "12"]
    assert t.loc[("Total", "2010"), ["cases", "deaths"]].tolist() == ["20604", "1763"]
    assert t.loc[("Total", "2017"), ["cases", "deaths"]].tolist() == ["38811", "2270"]


def test_ncdc_h1n1_2019_2025(tmp_path: Path) -> None:
    """2019-2025: overflowing labels/cells stay in their own rows and all 14 sums pass."""
    code, s, t = _extract(tmp_path, "ncdc_h1n1_2019_2025.pdf")
    assert code == 0 and s["cells"]["unresolved"] == 0 and s["cells"]["failed_checks"] == 0
    assert s["cells"]["verified"] == 518
    assert t.loc[("Arunachal Pradesh", "2019"), ["cases", "deaths"]].tolist() == ["0", "0"]
    assert t.loc[("Assam", "2019"), ["cases", "deaths"]].tolist() == ["57", "2"]
    assert t.loc[("Gujarat", "2023"), ["cases", "deaths"]].tolist() == ["212", "3"]
    assert t.loc[("Haryana", "2023"), ["cases", "deaths"]].tolist() == ["30", "4"]
    assert t.loc[("West Bengal", "2023"), ["cases", "deaths"]].tolist() == ["556", "0"]
    assert t.loc[("Total", "2019"), ["cases", "deaths"]].tolist() == ["28798", "1218"]
    assert t.loc[("Total", "2024"), ["cases", "deaths"]].tolist() == ["20414", "347"]
    assert t.loc[("Total", "2025"), ["cases", "deaths"]].tolist() == ["3320", "14"]
