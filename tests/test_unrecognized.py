"""Labels, counts and repeated rows the police recipes cannot place are reported."""

import importlib
from collections.abc import Callable
from pathlib import Path

import pandas as pd
import pytest

from pdfexorcist import grid
from pdfexorcist._clean import clean_pdf
from pdfexorcist.checks import unplaced
from pdfexorcist.extractors import EXTRACTORS
from pdfexorcist.rows import UNRECOGNIZED, unrecognized
from pdfexorcist.vote import vote

FIXTURES = Path(__file__).parent / "fixtures"
KSP = ("karnataka_ksp_monthly", "ksp_2023_01_p20.pdf")
MUMBAI = ("mumbai_police_monthly", "mumbai_2026_10_p1-2.pdf")
UNRULED = ("mumbai_police_monthly", "mumbai_2020_04_p1-2.pdf")
HP = ("hp_police_monthly", "hp_head_wise_oct_2026.pdf")
NAVI = ("maharashtra_city_monthly", "navi_mumbai_2026_11.pdf")
RAJASTHAN = ("rajasthan_police_mcr", "rajasthan_mcr_2026_10_p1_2_4_5.pdf")


def _parse(
    source: tuple[str, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    change: Callable[[str], str] = str,
) -> pd.DataFrame:
    """The recipe's rows of a fixture, with each word passed through change."""
    recipe, name = source
    words = grid.words
    monkeypatch.setattr(grid, "words", lambda lines: [(change(t), b) for t, b in words(lines)])
    pdf = clean_pdf(FIXTURES / recipe / name, tmp_path)
    with grid.reading(pdf):
        return pd.DataFrame(importlib.import_module(recipe).parse(EXTRACTORS["pymupdf"](pdf)))


def _swap(old: str, new: str) -> Callable[[str], str]:
    return lambda t: new if t == old else t


LABELS = [
    (KSP, "RIOTS", "DACOITY", "col"),
    (MUMBAI, "Riots.", "Hurt", "head"),
    (UNRULED, "Riots.", "Hurt", "head"),
    (HP, "Rioting", "Hurt", "head"),
    (RAJASTHAN, "YkwV", "MdSrh", "head"),
]


@pytest.mark.parametrize(("source", "word", "other", "column"), LABELS)
def test_unknown_label_is_reported(source, word, other, column, tmp_path, monkeypatch) -> None:
    before = _parse(source, tmp_path / "a", monkeypatch)
    after = _parse(source, tmp_path / "b", monkeypatch, _swap(word, "Xyzzy"))
    assert not unplaced(before).any()
    marked = after[after[column].str.startswith(UNRECOGNIZED)]
    assert len(marked) and marked[column].str.contains("Xyzzy").all()
    assert unplaced(after).sum() == len(marked)
    assert len(after) == len(before)


@pytest.mark.parametrize(("source", "word", "other", "column"), LABELS)
def test_repeated_row_is_unresolved(source, word, other, column, tmp_path, monkeypatch) -> None:
    """Two rows with one head and different counts: neither is verified."""
    df = _parse(source, tmp_path, monkeypatch, _swap(word, other))
    key = [c for c in df.columns if c not in ("value", "page", "period")]
    res = vote(pd.concat(df.assign(method=m) for m in "abc"), key)
    twice = df.drop_duplicates([*key, "value"]).duplicated(key).sum()
    assert twice and (res.status == "unresolved").sum() == twice


@pytest.mark.parametrize("source", [KSP, MUMBAI, UNRULED, HP, NAVI])
def test_unreadable_count_is_reported(source, tmp_path, monkeypatch) -> None:
    seen: list[str] = []
    before = _parse(source, tmp_path / "a", monkeypatch, lambda t: seen.append(t) or t)
    once = {t for t in seen if t.isdigit() and int(t) > 99 and seen.count(t) == 1}
    values = before["value"].tolist()
    count = next(v for v in values if v in once and values.count(v) == 1)
    after = _parse(source, tmp_path / "b", monkeypatch, _swap(count, "l2x"))
    assert after.loc[unplaced(after), "value"].tolist() == [unrecognized("l2x")]
    assert len(after) == len(before)


def test_extract_fails_unrecognized_cells() -> None:
    from pdfexorcist import validate
    from pdfexorcist.checks import BUILT_IN

    df = pd.DataFrame({"head": ["Murder", unrecognized(" New  head ")], "value": ["1", "2"]})
    assert df["head"][1] == "Unrecognized: New head"
    assert validate(df, BUILT_IN)["failed"].tolist() == ["", "unrecognized"]
