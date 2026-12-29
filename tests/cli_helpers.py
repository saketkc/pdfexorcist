"""CLI runner and a synthetic PDF."""

import json
import shutil
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pandas as pd
import pymupdf
import pytest
from typer.testing import CliRunner, Result

from pdfexorcist.cli import app
from pdfexorcist.doctor import installed_ocr

runner = CliRunner()

STATES = [
    ("Kerala", "1,020", "7", "8.0"),
    ("Goa", "12", "3", "4.5"),
    ("Total", "1,032", "10", "12.5"),
]


def need_ocr(n: int, *engines: str) -> None:
    """Skip the test unless n of the OCR engines it was measured with are installed."""
    here = set(engines) & set(installed_ocr())
    if len(here) < n:
        pytest.skip(f"needs {n} of {', '.join(engines)}; installed: {', '.join(here) or 'none'}")


def make_pdf(path: Path, pages: Sequence[Sequence[tuple]], titles: Sequence[str] = ()) -> Path:
    """A text-layer PDF: each page a title line and rows of (label, values...)."""
    doc = pymupdf.open()
    for i, rows in enumerate(pages):
        page = doc.new_page()
        if i < len(titles):
            page.insert_text((50, 60), titles[i])
        for j, row in enumerate(rows):
            for x, text in zip((50, 250, 330, 410), row, strict=False):
                page.insert_text((x, 100 + 20 * j), text)
    doc.save(path)
    return path


def run(args: list[str], **kw: Any) -> Result:
    return runner.invoke(app, args, **kw)


def extract(
    tmp: Path, fixture: Path, recipe: Path, index: list[str]
) -> tuple[int, dict, pd.DataFrame]:
    """Run a recipe on a copy of fixture: exit code, JSON summary, table as text by index."""
    pdf = Path(shutil.copy(fixture, tmp))
    r = run(["extract", str(pdf), "--recipe", str(recipe), "--json", "-q"])
    table = pd.read_csv(pdf.with_suffix(".csv"), dtype=str, keep_default_na=False)
    return r.exit_code, json.loads(r.stdout), table.set_index(index)
