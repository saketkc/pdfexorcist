"""Karnataka daily Influenza-A (H1N1) report: labs, summary, districts and annual history."""

import json
import shutil
from pathlib import Path

import pandas as pd
import pytest
from cli_helpers import run

ROOT = Path(__file__).parent.parent
FIXTURES = Path(__file__).parent / "fixtures" / "karnataka_h1n1"
RECIPE = ROOT / "pdfexorcist" / "recipes" / "karnataka_h1n1" / "recipe.toml"

pytestmark = pytest.mark.usefixtures("wide_console")


def _extract(tmp: Path, fixture: str) -> tuple[int, dict, pd.DataFrame]:
    pdf = tmp / fixture
    shutil.copy(FIXTURES / fixture, pdf)
    r = run(["extract", str(pdf), "--recipe", str(RECIPE), "--json", "-q"])
    summary = json.loads(r.stdout)
    table = pd.read_csv(pdf.with_suffix(".csv"), dtype=str, keep_default_na=False)
    return r.exit_code, summary, table.set_index(["table", "entity"])


def test_karnataka_h1n1_2023(tmp_path: Path) -> None:
    """2023 report: all four sub-tables verified with zero unresolved cells or check failures."""
    code, s, t = _extract(tmp_path, "ka_h1n1_2023-10-20.pdf")
    assert code == 0 and s["cells"]["unresolved"] == 0 and s["cells"]["failed_checks"] == 0
    assert len(s["checks_run"]) == 5
    assert t.loc[("lab", "MCVR, Udupi"), "day_samples"] == "10"
    assert t.loc[("lab", "Anand Diagnostic Lab, Bangalore"), "day_samples"] == "11"
    assert t.loc[("lab", "Total"), "day_samples"] == "21"
    assert t.loc[
        ("summary", "Karnataka"), ["day_samples", "prev_samples", "cum_samples"]
    ].tolist() == [
        "21",
        "3797",
        "3818",
    ]
    assert t.loc[("district", "BBMP"), ["day_positives", "cum_positives"]].tolist() == ["1", "55"]
    assert t.loc[("district", "Bangalore Urban"), "cum_positives"] == "16"
    assert t.loc[
        ("district", "Total"), ["day_positives", "cum_positives", "cum_deaths"]
    ].tolist() == [
        "1",
        "81",
        "0",
    ]
    assert t.loc[("annual", "2009"), ["tests", "positives", "deaths"]].tolist() == [
        "8504",
        "1799",
        "135",
    ]
    assert t.loc[("annual", "Total"), ["tests", "positives", "deaths"]].tolist() == [
        "106073",
        "17529",
        "681",
    ]


def test_karnataka_h1n1_2024(tmp_path: Path) -> None:
    """2024 report: includes 2024 annual row and passes all five checks."""
    code, s, t = _extract(tmp_path, "ka_h1n1_2024-02-21.pdf")
    assert code == 0 and s["cells"]["unresolved"] == 0 and s["cells"]["failed_checks"] == 0
    assert t.loc[("district", "BBMP"), "cum_positives"] == "9"
    assert t.loc[("district", "Total"), "cum_positives"] == "10"
    assert t.loc[("annual", "2023"), ["tests", "positives", "deaths"]].tolist() == [
        "4803",
        "118",
        "0",
    ]
    assert t.loc[("annual", "2024"), ["tests", "positives", "deaths"]].tolist() == [
        "477",
        "10",
        "0",
    ]
    assert t.loc[("annual", "Total"), ["tests", "positives", "deaths"]].tolist() == [
        "107535",
        "17576",
        "681",
    ]
