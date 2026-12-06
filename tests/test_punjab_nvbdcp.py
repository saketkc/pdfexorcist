"""Punjab Health NVBDCP surveillance archive (monthly district, trends, annual dengue)."""

import json
import shutil
from pathlib import Path

import pandas as pd
import pytest
from cli_helpers import run

ROOT = Path(__file__).parent.parent
FIXTURES = Path(__file__).parent / "fixtures" / "punjab_nvbdcp"
RECIPE = ROOT / "pdfexorcist" / "recipes" / "punjab_nvbdcp" / "recipe.toml"

pytestmark = pytest.mark.usefixtures("wide_console")


def _extract(tmp: Path, fixture: str) -> tuple[int, dict, pd.DataFrame]:
    pdf = tmp / fixture
    shutil.copy(FIXTURES / fixture, pdf)
    r = run(["extract", str(pdf), "--recipe", str(RECIPE), "--json", "-q"])
    summary = json.loads(r.stdout)
    table = pd.read_csv(pdf.with_suffix(".csv"), dtype=str, keep_default_na=False)
    return r.exit_code, summary, table


def test_punjab_monthly_june_2013(tmp_path: Path) -> None:
    """Monthly 20-district Malaria + Dengue agenda with 3/3 agreement and 0 failed checks."""
    code, s, t = _extract(tmp_path, "nvbdcp_june_2013.pdf")
    assert code == 0 and s["cells"]["unresolved"] == 0 and s["cells"]["failed_checks"] == 0
    assert s["cells"]["verified"] == 524
    idx = t.set_index(["table_type", "granularity", "year", "month", "district"])
    assert idx.loc[("monthly_malaria", "monthly", "2013", "6", "Total"), "cases"] == "159"
    assert idx.loc[("monthly_malaria", "ytd", "2013", "6", "Total"), "tested"] == "1427034"
    assert idx.loc[("monthly_dengue", "ytd", "2013", "6", "Total"), "cases"] == "3"


def test_punjab_monthwise_trends(tmp_path: Path) -> None:
    """State monthly Malaria & Dengue 2010-2013: all monthly sums == printed totals."""
    code, s, t = _extract(tmp_path, "monthwise_trends_malaria_dengue.pdf")
    assert code == 0 and s["cells"]["unresolved"] == 0 and s["cells"]["failed_checks"] == 0
    assert s["cells"]["verified"] == 105
    idx = t.set_index(["table_type", "disease", "year", "month"])
    assert idx.loc[("monthwise_trends", "Malaria", "2010", "Total"), "cases"] == "3476"
    assert idx.loc[("monthwise_trends", "Dengue", "2010", "Total"), "cases"] == "4012"
    assert idx.loc[("monthwise_trends", "Dengue", "2013", "Total"), "cases"] == "393"


def test_punjab_per_dengue(tmp_path: Path) -> None:
    """20-district annual Dengue 2008-2011: all 8 count columns sum to Total Punjab."""
    code, s, t = _extract(tmp_path, "per_dengue.pdf")
    assert code == 0 and s["cells"]["unresolved"] == 0 and s["cells"]["failed_checks"] == 0
    assert s["cells"]["verified"] == 168
    idx = t.set_index(["year", "district"])
    assert idx.loc[("2008", "Total"), ["cases", "deaths"]].tolist() == ["4349", "21"]
    assert idx.loc[("2011", "Ludhiana"), ["cases", "deaths"]].tolist() == ["1662", "23"]
