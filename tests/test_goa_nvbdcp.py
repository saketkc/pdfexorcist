"""Goa DHS NVBDCP surveillance reports (annual 2000-2009 and monthly/YTD 2010-2017)."""

import json
import shutil
from pathlib import Path

import pandas as pd
import pytest
from cli_helpers import run

ROOT = Path(__file__).parent.parent
FIXTURES = Path(__file__).parent / "fixtures" / "goa_nvbdcp"
RECIPE = ROOT / "pdfexorcist" / "recipes" / "goa_nvbdcp" / "recipe.toml"

pytestmark = pytest.mark.usefixtures("wide_console")


def _extract(tmp: Path, fixture: str) -> tuple[int, dict, pd.DataFrame]:
    pdf = tmp / fixture
    shutil.copy(FIXTURES / fixture, pdf)
    r = run(["extract", str(pdf), "--recipe", str(RECIPE), "--json", "-q"])
    summary = json.loads(r.stdout)
    table = pd.read_csv(pdf.with_suffix(".csv"), dtype=str, keep_default_na=False)
    return r.exit_code, summary, table.set_index(["disease", "granularity", "year", "month"])


def test_goa_annual_2009(tmp_path: Path) -> None:
    """Annual 2000-2008 + 2009 YTD across all 5 VBDs with Pv + Pf == Total checks."""
    code, s, t = _extract(tmp_path, "nvbdcp-stat-2009.pdf")
    assert code == 0 and s["cells"]["unresolved"] == 0 and s["cells"]["failed_checks"] == 0
    assert s["cells"]["verified"] == 115
    assert t.loc[("Malaria", "annual", "2000", ""), ["pv", "pf", "cases"]].tolist() == [
        "6664",
        "2500",
        "9164",
    ]
    assert t.loc[("Dengue", "ytd", "2009", "10"), ["suspected", "cases"]].tolist() == ["875", "74"]
    assert t.loc[("Japanese Encephalitis", "annual", "2000", ""), "cases"] == "16"


def test_goa_aug_dec_2011(tmp_path: Path) -> None:
    """Multi-month Aug-Dec 2011 + YTD across all 5 VBDs."""
    code, s, t = _extract(tmp_path, "nvbdcp_aug_dec_11.pdf")
    assert code == 0 and s["cells"]["unresolved"] == 0 and s["cells"]["failed_checks"] == 0
    assert s["cells"]["verified"] == 102
    assert t.loc[("Malaria", "ytd", "2011", "12"), ["pv", "pf", "cases"]].tolist() == [
        "1052",
        "135",
        "1187",
    ]
    assert t.loc[("Dengue", "ytd", "2011", "12"), "cases"] == "26"


def test_goa_aug_dec_2017(tmp_path: Path) -> None:
    """Multi-page sequential blocks (Aug-Dec 2017) with page-split tables & banner months."""
    code, s, t = _extract(tmp_path, "nvbdcp_aug_dec_17.pdf")
    assert code == 0 and s["cells"]["unresolved"] == 0 and s["cells"]["failed_checks"] == 0
    assert s["cells"]["verified"] == 170
    assert t.loc[("Malaria", "ytd", "2017", "12"), ["pv", "pf", "cases"]].tolist() == [
        "578",
        "75",
        "653",
    ]
    assert t.loc[("Dengue", "ytd", "2017", "12"), "cases"] == "235"
    assert t.loc[("Chikungunya", "ytd", "2017", "12"), "cases"] == "48"
