"""Filled-rectangle cell-grid tables and header reconstruction."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, cast

from .cells import Box, _inside, union

if TYPE_CHECKING:
    from .grid import Table

SAME_PT = 1.5  # pt: box edges closer than this are the same edge
MIN_CELL_W = 8.0
MIN_CELL_H = 6.0
MAX_PAGE_SPAN = 0.92
MAX_CONTAINER_AREA_SHARE = 0.55
MAX_GUTTER_PT = 6.0
MIN_GRID_CELLS = 6
MIN_GRID_ROWS = 2
MIN_GRID_COLS = 3
TITLE_WIDTH_SHARE = 0.80


def _area(b: Box) -> float:
    return (b[2] - b[0]) * (b[3] - b[1])


def _dedupe_boxes(boxes: list[Box]) -> list[Box]:
    """Drop boxes within SAME_PT of one kept, sorted by top (in SAME_PT steps)."""
    seen: list[Box] = []
    for b in sorted(
        boxes, key=lambda c: (round(c[1] / SAME_PT), round(c[0] / SAME_PT), c[0] - c[2])
    ):
        # sorted by top: only boxes at nearly the same height can match
        for s in reversed(seen):
            if b[1] - s[1] > 2 * SAME_PT:
                seen.append(b)
                break
            if all(abs(p - q) <= SAME_PT for p, q in zip(b, s, strict=True)):
                break
        else:
            seen.append(b)
    return seen


def _contains(outer: Box, inner: Box) -> bool:
    return (
        outer[0] - SAME_PT <= inner[0]
        and outer[1] - SAME_PT <= inner[1]
        and outer[2] + SAME_PT >= inner[2]
        and outer[3] + SAME_PT >= inner[3]
    )


def _filter_leaf_rects(rects: list[Box], page_w: float, page_h: float) -> list[Box]:
    """Drop page wrappers, tiny specks, duplicates, and container boxes enclosing >=4 rects."""
    page = (0.0, 0.0, page_w, page_h)
    kept = _dedupe_boxes(
        [
            b
            for b in rects
            if MIN_CELL_W <= b[2] - b[0] <= MAX_PAGE_SPAN * page_w
            and MIN_CELL_H <= b[3] - b[1] <= MAX_PAGE_SPAN * page_h
            and _area(b) <= MAX_CONTAINER_AREA_SHARE * _area(page)
            and _inside(page, *b)
        ]
    )
    tops = [round(b[1] / SAME_PT) for b in kept]  # ascending, from _dedupe_boxes
    leaf: list[Box] = []
    for outer in kept:
        lo = bisect_left(tops, round((outer[1] - SAME_PT) / SAME_PT))
        hi = bisect_right(tops, round((outer[3] + SAME_PT) / SAME_PT))
        limit = 0.85 * _area(outer)
        if sum(_area(b) < limit and _contains(outer, b) for b in kept[lo:hi]) < 4:
            leaf.append(outer)
    return leaf


def _cluster_connected(boxes: list[Box]) -> list[list[Box]]:
    """Group boxes at most MAX_GUTTER_PT apart."""
    n = len(boxes)
    parent = list(range(n))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    # Sort by top edge so we can break early when inner boxes lie well below outer
    order = sorted(range(n), key=lambda k: boxes[k][1])
    for pos, i in enumerate(order):
        ax0, _, ax1, ay1 = boxes[i]
        for j in order[pos + 1 :]:
            bx0, by0, bx1, _ = boxes[j]
            if by0 > ay1 + MAX_GUTTER_PT:
                break
            if ax0 <= bx1 + MAX_GUTTER_PT and bx0 <= ax1 + MAX_GUTTER_PT:
                parent[find(i)] = find(j)

    groups: dict[int, list[Box]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(boxes[i])
    return list(groups.values())


def _is_rect_curve(c: Any) -> bool:
    """True if a pdfplumber curve represents an axis-aligned rectangle (e.g. compound re path)."""
    path = c.get("path") or ()
    if any(seg[0] not in ("m", "l", "h") for seg in path):
        return False
    pts = c.get("pts")
    if not pts or not (4 <= len(pts) <= 6):
        return False
    xs = [float(p[0]) for p in pts]
    ys = [float(p[1]) for p in pts]
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    return all(
        (abs(x - x0) <= 0.5 or abs(x - x1) <= 0.5) and (abs(y - y0) <= 0.5 or abs(y - y1) <= 0.5)
        for x, y in zip(xs, ys, strict=True)
    )


def filled_tables(page: Any) -> list[Table]:
    """Detect tiled filled-rectangle cell grids on a pdfplumber page.

    Many PDFs (e.g. InDesign/Quark exports such as NHP 2006–2012 and 2018) draw every
    table cell as an unstroked filled rectangle separated by a thin gutter instead of
    stroked ruling lines. Returns ``[]`` unless a cluster has at least ``MIN_GRID_CELLS``
    cells, ``MIN_GRID_ROWS`` rows, and ``MIN_GRID_COLS`` columns.
    """
    from .grid import SNAP, Table, bands, columns

    # pdfplumber classifies the trailing/compound rectangles in multi-rect paths as curves.
    raw: list[Box] = [
        (float(o["x0"]), float(o["top"]), float(o["x1"]), float(o["bottom"]))
        for o in [*page.rects, *filter(_is_rect_curve, page.curves)]
        if o.get("fill") and not o.get("stroke")
    ]
    out: list[Table] = []
    for comp in _cluster_connected(_filter_leaf_rects(raw, float(page.width), float(page.height))):
        if len(comp) < MIN_GRID_CELLS:
            continue
        cells = tuple(sorted(comp, key=lambda b: (round(b[1] / SNAP), b[0])))
        table = Table(bbox=cast(Box, union(comp)), cells=cells)
        if len(bands(table)) - 1 < MIN_GRID_ROWS or len(columns(table)) - 1 < MIN_GRID_COLS:
            continue
        # Reject sparse/scattered layouts (e.g. legend swatches or diagram boxes)
        # where cells cover less than 35% of the cluster bounding box.
        if sum(map(_area, comp)) / _area(table.bbox) >= 0.35:
            out.append(table)

    return sorted(out, key=lambda t: (t.bbox[1], t.bbox[0]))


def reconstruct_headers(
    table: Table,
    cell_map: Mapping[tuple[int, int], str],
    data_start: int,
) -> tuple[str, list[str]]:
    """Reconstruct ``(title_banner, leaf_column_headers)`` from merged header cells.

    Args:
        table: Geometry of a ruled or filled-rectangle table.
        cell_map: Mapping ``(band_row_idx, cell_idx_in_band) -> voted text`` for bands
            above ``data_start``.
        data_start: Index of the first data band in ``grid.bands(table)``.
    """
    from .grid import SNAP, bands, row_cells

    bs = bands(table)
    if data_start <= 0 or data_start >= len(bs) - 1:
        data_cells = row_cells(table, (bs[0], bs[1])) if len(bs) >= 2 else []
        return "", [f"col_{i}" for i in range(len(data_cells))]

    title_w = TITLE_WIDTH_SHARE * (table.bbox[2] - table.bbox[0])
    data_top = bs[data_start]

    box_text: dict[Box, str] = {}
    for ri in range(data_start):
        for ci, cell in enumerate(row_cells(table, (bs[ri], bs[ri + 1]))):
            txt, prev = cell_map.get((ri, ci), "").strip(), box_text.get(cell, "")
            if txt not in prev:
                box_text[cell] = f"{prev} {txt}".strip()

    head = [
        c
        for c in sorted(set(table.cells), key=lambda b: (b[1], b[0], b[2], b[3]))
        if c[3] <= data_top + SNAP and c in box_text
    ]
    title = " ".join(box_text[c] for c in head if c[2] - c[0] >= title_w)

    col_names: list[str] = []
    for ci, dc in enumerate(row_cells(table, (data_top, bs[data_start + 1]))):
        mid_x = (dc[0] + dc[2]) / 2.0
        parts: list[str] = []
        for c in head:
            ht = box_text[c]
            if c[2] - c[0] >= title_w or not c[0] - 1.0 <= mid_x <= c[2] + 1.0:
                continue
            if not parts or parts[-1] != ht:
                parts.append(ht)
        col_names.append(" - ".join(parts) or f"col_{ci}")

    return title, col_names
