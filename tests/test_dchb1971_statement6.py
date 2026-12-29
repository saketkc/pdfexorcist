"""District Census Handbooks 1971, Town Directory Statement VI (scans read by OCR)."""

import csv
import importlib
import importlib.util
import os
import shutil
import sys
from pathlib import Path
from types import ModuleType

import pandas as pd
import pytest
from cli_helpers import need_ocr, run

from pdfexorcist.cells import BoxCell

ROOT = Path(__file__).parent.parent
FIXTURES = Path(__file__).parent / "fixtures" / "dchb1971_statement6"
FOLDER = ROOT / "pdfexorcist" / "recipes" / "dchb1971_statement6"
NOT_VALUES = {"fixture", "row"}


def _module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("statement6", FOLDER / "dchb1971_statement6.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _line(y: float, *cells: tuple[float, str]) -> list[BoxCell]:
    return [BoxCell(x, text, (x - 8, y - 4, x + 8, y + 4)) for x, text in cells]


NUMBERS = [(10 + 40 * n, str(n)) for n in range(1, 9)]
RIGHT_NUMBERS = [(40 * (n - 8), str(n)) for n in range(9, 15)]


def _cells(pages: list) -> dict[tuple[int, str], str]:
    return {(c["row"], c["column"]): c["value"] for c in _module().parse(pages)}


def test_a_cell_with_nothing_read_has_no_vote() -> None:
    lines = [
        _line(10, (160, "TRADE, COMMERCE, INDUSTRY")),
        _line(30, *NUMBERS),
        _line(60, (50, "1"), (90, "Town"), (130, "Rice"), (170, "...")),
    ]
    got = _cells([(1, lines)])
    assert got[(1, "imported_1")] == "Rice"
    assert got[(1, "imported_2")] == "-"  # printed dots
    assert (1, "imported_3") not in got  # nothing read: a missed digit must not become a blank


def test_a_right_page_is_placed_by_height_when_a_row_has_no_counts() -> None:
    left = [
        _line(10, (160, "TRADE, COMMERCE")),
        _line(30, *NUMBERS),
        _line(60, (50, "1"), (90, "Ayt"), (130, "Rice")),
        _line(80, (50, "2"), (90, "Byt"), (130, "Salt")),
        _line(100, (50, "3"), (90, "Cyt"), (130, "Tea")),
    ]
    right = [
        _line(10, (160, "AND BANKING")),
        _line(30, *RIGHT_NUMBERS),
        _line(61, (40, "Beedi"), (160, "7")),
        _line(81, (40, "Coir")),  # no count read on this line
        _line(99, (40, "Mat"), (160, "2")),
    ]
    got = _cells([(1, left), (2, right)])
    assert got[(2, "manufactured_1")] == "Coir"
    assert got[(3, "manufactured_1")] == "Mat"
    assert got[(3, "banks")] == "2"


def test_a_row_sending_the_reader_elsewhere_is_marked() -> None:
    lines = [
        _line(10, (160, "TRADE, COMMERCE")),
        _line(30, *NUMBERS),
        _line(
            60, (50, "1"), (90, "Allahabad"), (130, "see"), (170, "City"), (250, "Agglomeration")
        ),
    ]
    got = _cells([(1, lines)])
    assert got == {(1, "town"): "Allahabad", (1, "note"): "see other row"}


@pytest.mark.skipif(
    not os.environ.get("PDFEXORCIST_OCR_TESTS"), reason="slow OCR test; set PDFEXORCIST_OCR_TESTS=1"
)
def test_verified_cells_match_a_hand_transcription(tmp_path: Path) -> None:
    need_ocr(4, "tesseract", "ocrmac", "doctr", "indra")
    with (FIXTURES / "truth.csv").open(newline="") as f:
        truth = list(csv.DictReader(f))
    verified = wrong = printed = 0
    misses = []
    for fixture in sorted({t["fixture"] for t in truth}):
        pdf = tmp_path / f"{fixture}.pdf"
        shutil.copy(FIXTURES / pdf.name, pdf)
        r = run(
            [
                "extract",
                str(pdf),
                "--recipe",
                str(FOLDER / "recipe.toml"),
                "--json",
                "-q",
                "-j",
                "1",
            ]
        )
        assert r.exit_code == 0, r.stdout
        with pdf.with_suffix(".csv").open(newline="") as f:  # an unresolved cell is left blank
            read = {
                (int(row["row"]), column): value
                for row in csv.DictReader(f)
                for column, value in row.items()
                if value
            }
        for t in (t for t in truth if t["fixture"] == fixture):
            for column, want in t.items():
                if column in NOT_VALUES or not want:
                    continue
                printed += 1
                got = read.get((int(t["row"]), column))
                if got is None:
                    continue
                verified += 1
                if got != want:
                    wrong += 1
                    misses.append((fixture, t["row"], column, want, got))
    print(f"\nprinted {printed}, verified {verified}, wrong {wrong}\n{misses}")
    assert verified >= 0.75 * printed, misses
    assert wrong <= 0.03 * verified, misses


def _town_directory() -> ModuleType:
    sys.path.insert(0, str(FOLDER))
    return importlib.import_module("town_directory")


def test_village_rows_keep_their_code_when_ocr_breaks_the_punctuation() -> None:
    td = _town_directory()
    for read in ("7/1/2", "7:1/2", "71/2"):
        assert td._code({1: [read]}) == "712"
    assert td._code({1: ["221221"]}) == "221"  # a serial and a code read as one


def test_total_check_finds_the_columns_and_flags_only_the_bad_row() -> None:
    td = _town_directory()
    rows = []
    for row, (p, m, f) in enumerate([(10, 6, 4), (20, 9, 11), (30, 15, 15), (40, 21, 18)], 1):
        rows += [
            {"statement": "PCA", "page": 1, "row": str(row), "col": c, "value": str(v)}
            for c, v in ((5, p), (6, m), (7, f))
        ]
    df = pd.DataFrame(rows)
    assert set(df[td.males_and_females(df)].row) == {"4"}
