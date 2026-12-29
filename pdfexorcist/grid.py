"""Drawn table cells, for parsers whose rows text alone cannot place.

A merged cell prints its text once, in the middle of the rows it spans. The ruling lines
are the same for every engine, so words placed into drawn cells give votes that line up.

A custom parser takes only pages, so extract() publishes the PDF it is reading:

    from pdfexorcist import grid

    def parse(pages):
        tables = grid.tables(grid.current_pdf())   # {page: [Table]}
        for page_no, lines in pages:
            for table in tables.get(page_no, []):
                ...  # table.cells, table.at(x, y); words carry .box (see cells.BoxCell)

Boxes are (x0, top, x1, bottom) in points from the top-left, as BoxCell boxes are.
"""

import math
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, cast

from ._grid_boxes import (
    filled_tables,
    reconstruct_headers,
)
from ._prepare import open_pdfplumber_safe
from .cells import Box, _inside, token_boxes

_PDF: ContextVar[Path | None] = ContextVar("pdfexorcist_grid_pdf", default=None)

__all__ = ["SNAP", "Table", "Word", "bands", "current_pdf", "reading", "snap", "tables"]
__all__ += ["by_line", "columns", "in_band", "row_cells", "text", "words", "words_in"]
__all__ += ["filled_tables", "open_pdfplumber_safe", "reconstruct_headers"]

SNAP = 2.5  # pt: drawn edges closer than this are one edge
Word = tuple[str, Box]


@dataclass(frozen=True)
class Table:
    """One ruled table: its box and every drawn cell, merged cells included."""

    bbox: Box
    cells: tuple[Box, ...]

    def at(self, x: float, y: float) -> Box | None:
        """The smallest drawn cell holding the point: a row's own cell, or one merged over it."""
        hits = [
            c for c in self.cells if c[0] - 0.5 <= x <= c[2] + 0.5 and c[1] - 0.5 <= y <= c[3] + 0.5
        ]
        return min(hits, key=lambda c: (c[2] - c[0]) * (c[3] - c[1])) if hits else None


def snap(values: Iterable[float], tol: float = SNAP) -> list[float]:
    """Sorted values, dropping each within tol of the last one kept."""
    out: list[float] = []
    for v in sorted(values):
        if not out or v - out[-1] > tol:
            out.append(v)
    return out


def bands(table: Table) -> list[float]:
    """The table's row edges: the top and bottom of every drawn cell, snapped."""
    return snap([c[1] for c in table.cells] + [c[3] for c in table.cells])


def columns(table: Table) -> list[float]:
    """The table's column edges: the left and right of every drawn cell, snapped."""
    return snap([c[0] for c in table.cells] + [c[2] for c in table.cells])


def words(lines: Sequence[Sequence]) -> list[Word]:
    """An engine's words on one page that carry a box."""
    return [(t, tb) for line in lines for _, t, tb in token_boxes(line) if tb is not None]


def words_in(ws: Sequence[Word], box: Box, pad: float = 0.0) -> list[Word]:
    """The words whose centre lies in box (padded by pad pt), top to bottom then left to right."""
    target = (box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad)
    inside = [w for w in ws if _inside(target, *w[1])]
    return sorted(inside, key=lambda w: (round(w[1][1] / 4), w[1][0]))


def text(ws: Sequence[Word]) -> str:
    """The words' texts joined by single spaces."""
    return " ".join(" ".join(w[0] for w in ws).split())


def row_cells(table: Table, band: tuple[float, float]) -> list[Box]:
    """The drawn cells at band's vertical middle, left to right."""
    cy = (band[0] + band[1]) / 2
    return sorted((c for c in table.cells if c[1] <= cy <= c[3]), key=lambda c: c[0])


def in_band(ws: Sequence[Word], top: float, bottom: float) -> list[Word]:
    """The words whose centre lies between top and bottom."""
    return [w for w in ws if top <= (w[1][1] + w[1][3]) / 2 <= bottom]


def by_line(ws: Sequence[Word], tol: float) -> list[list[Word]]:
    """Words whose middle is within tol pt of a line's first word, as lines top to bottom."""
    out: list[list[Word]] = []
    first = 0.0
    for w in sorted(ws, key=lambda w: (w[1][1] + w[1][3], w[1][0])):
        mid = (w[1][1] + w[1][3]) / 2
        if out and abs(mid - first) <= tol:
            out[-1].append(w)
        else:
            out.append([w])
            first = mid
    return [sorted(line, key=lambda w: w[1][0]) for line in out]


def current_pdf() -> Path:
    """The PDF extract() is reading (after cleaning), for a parser to read geometry from.

    Raises:
        RuntimeError: Outside extract(), where there is no such PDF.
    """
    pdf = _PDF.get()
    if pdf is None:
        raise RuntimeError("grid.current_pdf() is only set while extract() runs a parser")
    return pdf


@contextmanager
def reading(pdf: Path) -> Iterator[Path]:
    """Publish pdf as current_pdf() for the duration of a with block."""
    token = _PDF.set(pdf)
    try:
        yield pdf
    finally:
        _PDF.reset(token)


def tables(pdf: Path | str, *, filled: bool = False) -> dict[int, list[Table]]:
    """Every ruled table in pdf, by page number (from 1), read once per file.

    With ``filled=True``, pages without stroked ruling lines are also scanned for
    tiled filled-rectangle cell grids (e.g. NHP 2006–2012 and 2018).
    """
    from .fetch import resolve_url

    p = resolve_url(pdf)
    return _tables(str(p.resolve()), p.stat().st_mtime_ns, filled)


@lru_cache(maxsize=8)
def _tables(path: str, _mtime: int, filled: bool = False) -> dict[int, list[Table]]:
    out: dict[int, list[Table]] = {}
    with open_pdfplumber_safe(path) as doc:
        for page_no, page in enumerate(doc.pages, start=1):
            found = _page_tables(page, filled=filled)
            if found:
                out[page_no] = found
    return out


def _page_tables(page: Any, *, filled: bool = False) -> list[Table]:
    rules = _rules(page)
    vertical = [r for r in rules if r["orientation"] == "v"]
    horizontal = [r for r in rules if r["orientation"] == "h"]
    found: list[Table] = []
    if len(vertical) >= 2 and len(horizontal) >= 2:
        settings = {
            "vertical_strategy": "explicit",
            "horizontal_strategy": "explicit",
            "explicit_vertical_lines": vertical,
            "explicit_horizontal_lines": horizontal,
        }
        found = [
            Table(cast(Box, tuple(t.bbox)), tuple(cast(Box, tuple(c)) for c in t.cells))
            for t in page.find_tables(settings)
            if 0 <= (t.bbox[0] + t.bbox[2]) / 2 <= page.width
            and 0 <= (t.bbox[1] + t.bbox[3]) / 2 <= page.height
        ]
    if not found and filled:
        found = filled_tables(page)
    return found


RULE_PT = 2.0  # a filled rectangle thinner than this is a drawn rule, not a cell's shading
MIN_EDGE_PT = (
    6.0  # shorter unjoined edges are end caps or glyph strokes; they snap tight rows together
)


def _rules(page: Any) -> list[dict]:
    """The page's ruling lines: line objects, and rectangles or paths stroked or hairline thin.

    Word and Excel exports often draw rules as thin filled rectangles and shade cells with
    large ones. pdfplumber's default finder takes every rectangle's sides as edges, so a
    shaded band inside a merged cell cuts it into rows that are not drawn (IDSP 2012). Some
    rules are paths instead (IDSP 2011, the Disease column), kept by the same test.
    """
    from pdfplumber.utils import obj_to_edges

    def rule(obj: dict) -> bool:
        return bool(obj.get("stroke")) or min(obj["width"], obj["height"]) < RULE_PT

    def dot(obj: dict) -> bool:
        return (
            min(obj["width"], obj["height"]) <= RULE_PT
            and max(obj["width"], obj["height"]) <= DASH_PT
        )

    rects = [r for r in page.rects if not dot(r)]
    keep = [*page.lines, *filter(rule, rects), *filter(rule, page.curves)]
    edges = [e for obj in keep for e in obj_to_edges(obj)]  # _tables keeps the h and v ones

    def long(e: dict) -> bool:
        return max(e["width"], e["height"]) >= MIN_EDGE_PT

    pieces = _dotted([e for e in edges if not long(e)], PIECE_GAP)
    dots = _dotted([r for r in page.rects if dot(r)], DASH_GAP)
    return [*filter(long, edges), *filter(long, pieces), *dots]


DOT_PT = 0.6  # a rectangle this small on both sides is a dot of a dotted rule
DASH_PT = 3.0  # a thin rectangle up to this long is a dash of a dashed rule
DASH_GAP = 2.0  # pt; largest gap between dots or dashes of one rule
PIECE_GAP = 3.0  # pt; the same for short lines, as pdfplumber joins them


def _dotted(dots: list[dict], gap: float) -> list[dict]:
    """Edges from rules drawn as rows or columns of pieces up to gap pt apart."""
    out: list[dict] = []
    for vertical in (True, False):
        lines: dict[float, list[tuple[float, float]]] = {}
        for d in dots:
            along, across = (d["height"], d["width"]) if vertical else (d["width"], d["height"])
            if across > DOT_PT and along - across <= 0.1:  # a square, or a dash the other way
                continue
            at, span = (
                (d["x0"], (d["top"], d["bottom"])) if vertical else (d["top"], (d["x0"], d["x1"]))
            )
            lines.setdefault(round(at * 2) / 2, []).append(span)
        for at, spans in lines.items():
            spans.sort()
            lo, hi = spans[0]
            for a, b in [*spans[1:], (math.inf, math.inf)]:
                if a - hi <= gap:
                    hi = max(hi, b)
                    continue
                if hi - lo >= 3:  # pt; shorter runs are specks
                    out.append(_edge(at, lo, hi, vertical))
                lo, hi = a, b
    return out


def _edge(at: float, lo: float, hi: float, vertical: bool) -> dict:
    x0, x1, top, bottom = (at, at, lo, hi) if vertical else (lo, hi, at, at)
    return {
        "x0": x0,
        "x1": x1,
        "top": top,
        "bottom": bottom,
        "width": x1 - x0,
        "height": bottom - top,
        "orientation": "v" if vertical else "h",
        "object_type": "dot_edge",
    }
