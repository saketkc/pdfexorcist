"""Himachal Pradesh Police monthly crime trends."""

from pathlib import Path

import pandas as pd
import pytest
from cli_helpers import extract

ROOT = Path(__file__).parent.parent
FIXTURES = Path(__file__).parent / "fixtures" / "hp_police_monthly"
RECIPE = ROOT / "pdfexorcist" / "recipes" / "hp_police_monthly" / "recipe.toml"

pytestmark = pytest.mark.usefixtures("wide_console")


def _extract(tmp: Path, fixture: str) -> tuple[int, dict, pd.DataFrame]:
    return extract(tmp, FIXTURES / fixture, RECIPE, ["cutoff_date", "section", "head"])


def test_hp_oct_2026(tmp_path: Path) -> None:
    """October 2026, a page of the merged report."""
    code, s, t = _extract(tmp_path, "hp_head_wise_oct_2026.pdf")
    assert code == 0 and s["cells"]["unresolved"] == 0 and s["cells"]["failed_checks"] == 0
    assert s["cells"]["verified"] == 286
    assert t.loc[("2026-10-31", "IPC", "Murder"), "2026"] == "69"
    assert t.loc[("2026-10-31", "IPC", "Road Accidents"), "2026"] == "1895"
    assert t.loc[("2026-10-31", "IPC", "Total IPC"), "2026"] == "11915"
    assert t.loc[("2026-10-31", "SLL", "NDPS Act"), "2026"] == "1942"
    assert t.loc[("2026-10-31", "SLL", "Excise Act"), "2026"] == "1741"
    assert t.loc[("2026-10-31", "SLL", "Total SLL"), "2026"] == "4645"
    assert t.loc[("2026-10-31", "Grand Total", "Grand Total"), "2026"] == "16560"


def test_hp_sep_2025(tmp_path: Path) -> None:
    """September 2025, a standalone PDF."""
    code, s, t = _extract(tmp_path, "hp_head_wise_sep_2025.pdf")
    assert code == 0 and s["cells"]["unresolved"] == 0 and s["cells"]["failed_checks"] == 0
    assert s["cells"]["verified"] == 286
    assert t.loc[("2025-09-30", "IPC", "Murder"), "2025"] == "62"
    assert t.loc[("2025-09-30", "IPC", "Rape"), "2025"] == "306"
    assert t.loc[("2025-09-30", "IPC", "Total IPC"), "2025"] == "9720"
    assert t.loc[("2025-09-30", "SLL", "Total SLL"), "2025"] == "4600"
    assert t.loc[("2025-09-30", "Grand Total", "Grand Total"), "2025"] == "14320"


def test_hp_oct_2016_pre_it_act(tmp_path: Path) -> None:
    """October 2016, before the IT Act row."""
    code, s, t = _extract(tmp_path, "hp_head_wise_oct_2016.pdf")
    assert code == 0 and s["cells"]["unresolved"] == 0 and s["cells"]["failed_checks"] == 0
    assert s["cells"]["verified"] == 275
    assert t.loc[("2016-10-31", "IPC", "Murder"), "2016"] == "87"
    assert t.loc[("2016-10-31", "IPC", "Total IPC"), "2016"] == "11278"
    assert t.loc[("2016-10-31", "SLL", "NDPS Act"), "2016"] == "773"
    assert t.loc[("2016-10-31", "SLL", "Total SLL"), "2016"] == "3319"
    assert t.loc[("2016-10-31", "Grand Total", "Grand Total"), "2016"] == "14597"


def test_canon_head_rejects_unrecognized_noise() -> None:
    """A footer or note is not a crime head."""
    from hp_police_monthly import _canon_head

    assert _canon_head("Murder", "IPC") == "Murder"
    assert _canon_head("Total (A)", "IPC") == "Total IPC"
    assert _canon_head("Total (B)", "SLL") == "Total SLL"
    assert _canon_head("G. Total", "SLL") == "Grand Total"
    assert _canon_head("Note: Provisional figures", "IPC") is None
    assert _canon_head("Source: SCRB Shimla", "SLL") is None
