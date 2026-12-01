"""Turn any detected table into a full structure: rows, cells, columns.

Every table strategy (ruled cells, ruled columns, horizontal rules only, no
lines at all) ends in :func:`build_table`, so all tables look the same to
the rest of the program:

* ``rows``    - the grid; a position covered by a merged cell is ``None``
* ``cells``   - every real cell with its row/column, ``row_span``/``col_span``,
                ``header`` flag and its box on the page when known
* ``columns`` - one entry per column: a name (multi-row headers are joined,
                e.g. "Q1 Sales"), a type (number / date / text / empty) and
                its horizontal extent
* ``header_rows`` - how many rows at the top are header
"""

from __future__ import annotations

import re
from typing import Any

from .models import BBox, Cell, Column, Table

_AMOUNT = re.compile(r"^\(?[-+]?[฿$€]?\s*\d{1,3}(?:,\d{3})*(?:\.\d+)?\)?%?$|^\(?[-+]?\d+(?:\.\d+)?\)?%?$")
_DATE = re.compile(r"^\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}$|^\d{1,2}:\d{2}(:\d{2})?$|^\d{1,2}\s+\S+\.?\s+\d{2,4}$")
_LETTER = re.compile(r"[A-Za-zก-๛]")


def cell_kind(text: str | None) -> str:
    if text is None or not str(text).strip():
        return "empty"
    t = str(text).strip()
    if _DATE.match(t):
        return "date"
    if _AMOUNT.match(t.replace(" ", "")):
        return "number"
    return "text"


def _header_like(row: list[str | None]) -> bool:
    cells = [c for c in row if c and str(c).strip()]
    return bool(cells) and all(cell_kind(c) == "text" and len(str(c)) <= 60 for c in cells)


def ruled_spans(pl_table: Any, n_rows: int, n_cols: int) -> dict[tuple[int, int], tuple[int, int]]:
    """Merged cells of a ruled pdfplumber table: {(row, col): (row_span, col_span)}."""
    try:
        boxes = [list(r.cells) for r in pl_table.rows]
    except Exception:
        return {}
    xs = sorted({round(b[k], 1) for r in boxes for b in r if b for k in (0, 2)})
    ys = sorted({round(b[k], 1) for r in boxes for b in r if b for k in (1, 3)})

    def index(edges: list[float], v: float) -> int:
        return min(range(len(edges)), key=lambda i: abs(edges[i] - v))

    if len(xs) - 1 != n_cols or len(ys) - 1 != n_rows:
        return {}
    spans = {}
    for row in boxes:
        for b in row:
            if not b:
                continue
            c0, c1 = index(xs, b[0]), index(xs, b[2])
            r0, r1 = index(ys, b[1]), index(ys, b[3])
            if (r1 - r0, c1 - c0) != (1, 1) and r1 > r0 and c1 > c0:
                spans[(r0, c0)] = (r1 - r0, c1 - c0)
    return spans


def ruled_cell_boxes(pl_table: Any) -> dict[tuple[int, int], tuple[float, float, float, float]]:
    out = {}
    try:
        for r, row in enumerate(pl_table.rows):
            for c, b in enumerate(row.cells):
                if b:
                    out[(r, c)] = tuple(b)
    except Exception:
        return {}
    return out


def _detect_header_rows(rows: list[list], spans: dict) -> int:
    if not rows or not _header_like(rows[0]):
        return 0
    n = 1
    # more header rows: below cells of the header that span columns (Q1 over Sales | Units)
    while n < len(rows) - 1 and _header_like(rows[n]):
        spanning = any(c_span > 1 for (r, _), (_, c_span) in spans.items() if r < n)
        tall = any(r < n and r + r_span > n for (r, _), (r_span, _) in spans.items())
        if not (spanning or tall):
            break
        n += 1
    return n


def _column_names(rows: list[list], spans: dict, header_rows: int, n_cols: int) -> list[str]:
    parts: list[list[str]] = [[] for _ in range(n_cols)]
    for r in range(header_rows):
        for c in range(n_cols):
            text = rows[r][c] if c < len(rows[r]) else None
            if not text:
                continue
            _, c_span = spans.get((r, c), (1, 1))
            for k in range(c, min(c + c_span, n_cols)):
                label = re.sub(r"\s+", " ", str(text)).strip()
                if label not in parts[k]:
                    parts[k].append(label)
    return [" ".join(p) if p else f"คอลัมน์ {i + 1}" for i, p in enumerate(parts)]


def build_table(
    table_id: str,
    bbox: tuple[float, float, float, float],
    strategy: str,
    rows: list[list[str | None]],
    *,
    spans: dict[tuple[int, int], tuple[int, int]] | None = None,
    cell_boxes: dict[tuple[int, int], tuple[float, float, float, float]] | None = None,
    column_x: list[tuple[float, float]] | None = None,
) -> Table:
    n_cols = max((len(r) for r in rows), default=0)
    grid = [list(r) + [None] * (n_cols - len(r)) for r in rows]
    spans = dict(spans or {})
    covered = {
        (r + dr, c + dc)
        for (r, c), (rs, cs) in spans.items()
        for dr in range(rs)
        for dc in range(cs)
        if (dr, dc) != (0, 0)
    }
    for r, c in covered:  # a merged cell's area holds its text only once
        if r < len(grid):
            grid[r][c] = None
    header_rows = _detect_header_rows(grid, spans)
    names = _column_names(grid, spans, header_rows, n_cols)

    cells = []
    for r, row in enumerate(grid):
        for c, text in enumerate(row):
            if (r, c) in covered:
                continue
            rs, cs = spans.get((r, c), (1, 1))
            box = (cell_boxes or {}).get((r, c))
            cells.append(
                Cell(
                    row=r, col=c, text=text, row_span=rs, col_span=cs, header=r < header_rows,
                    bbox=BBox.of(*box) if box else None,
                )
            )  # fmt: skip

    columns = []
    for c in range(n_cols):
        kinds = {cell_kind(row[c]) for row in grid[header_rows:]} - {"empty"}
        kind = "empty" if not kinds else kinds.pop() if len(kinds) == 1 else "text"
        if column_x and c < len(column_x):
            x0, x1 = column_x[c]
        else:
            xs = [cl.bbox for cl in cells if cl.col == c and cl.col_span == 1 and cl.bbox]
            x0, x1 = (min(b.x0 for b in xs), max(b.x1 for b in xs)) if xs else (None, None)
        columns.append(
            Column(index=c, name=names[c], type=kind, x0=round(x0, 2) if x0 is not None else None,
                   x1=round(x1, 2) if x1 is not None else None)
        )  # fmt: skip

    return Table(
        id=table_id,
        bbox=BBox.of(*bbox),
        strategy=strategy,
        n_rows=len(grid),
        n_cols=n_cols,
        header_rows=header_rows,
        rows=grid,
        columns=columns,
        cells=cells,
    )


def data_rows(table: Table) -> list[list[str | None]]:
    return table.rows[table.header_rows :]


def header_names(table: Table) -> list[str]:
    if table.columns:
        return [c.name for c in table.columns]
    return [c or "" for c in (table.rows[0] if table.rows else [])]


# --------------------------------------------------------------------------- #
# Tables drawn with horizontal rules only
# --------------------------------------------------------------------------- #
def find_hline_tables(pl_page: Any, words: list, avoid: list[tuple[float, float, float, float]] = ()) -> list[tuple]:
    """Tables whose rows are separated by horizontal lines but that have no column lines.

    Three or more horizontal rules with the same left and right ends mark the
    rows; the columns come from how the text lines up under the first row
    (the header). Returns (rows, bbox, column_x) per table.
    """
    from .kv import _column_of
    from .layout import Line, group_lines, split_segments
    from .models import BBox as _BBox
    from .models import Segment

    try:
        edges = [e for e in pl_page.horizontal_edges if e["x1"] - e["x0"] >= 100]
    except Exception:
        return []
    clusters: list[dict] = []
    for e in sorted(edges, key=lambda e: e["top"]):
        for cl in clusters:
            if abs(cl["x0"] - e["x0"]) <= 6 and abs(cl["x1"] - e["x1"]) <= 6:
                if not cl["ys"] or e["top"] - cl["ys"][-1] > 1.5:
                    cl["ys"].append(e["top"])
                break
        else:
            clusters.append({"x0": e["x0"], "x1": e["x1"], "ys": [e["top"]]})

    def covered(x0: float, top: float, x1: float, bottom: float) -> bool:
        return any(not (x1 < a0 or x0 > a1 or bottom < t or top > b) for a0, t, a1, b in avoid)

    def to_segment(line: Line) -> Segment:
        return Segment(text=line.text, bbox=_BBox.of(line.x0, line.top, line.x1, line.bottom))

    tables = []
    for cl in clusters:
        ys = cl["ys"]
        # split into runs of evenly-ish spaced rules (a gap over 120 pt ends a table)
        runs, run = [], [ys[0]]
        for y in ys[1:]:
            if y - run[-1] <= 120:
                run.append(y)
            else:
                runs.append(run)
                run = [y]
        runs.append(run)
        for run in runs:
            if len(run) < 3 or covered(cl["x0"], run[0], cl["x1"], run[-1]):
                continue
            x0, x1 = cl["x0"] - 2, cl["x1"] + 2
            bands = []
            for top, bottom in zip(run, run[1:], strict=False):
                ws = [w for w in words if x0 <= w.x0 <= x1 and top <= (w.top + w.bottom) / 2 <= bottom]
                if ws:
                    bands.append(group_lines(ws))
            if len(bands) < 3:  # header + at least two rows
                continue
            header = [to_segment(sg) for ln in bands[0][:1] for sg in split_segments(ln)]
            if len(header) < 2:
                continue
            extra_header = [to_segment(sg) for ln in bands[0][1:] for sg in split_segments(ln)]
            names = [h.text for h in header]
            for sg in extra_header:  # a header cell written on two lines
                col = _column_of(sg, header)
                if col is not None:
                    names[col] = f"{names[col]} {sg.text}"
            rows: list[list[str | None]] = []
            ok = True
            for band in bands[1:]:
                band_rows: list[list[str | None]] = []
                for ln in band:
                    cells: list[str | None] = [None] * len(header)
                    for sg in split_segments(ln):
                        col = _column_of(to_segment(sg), header)
                        if col is None:
                            ok = False
                            break
                        cells[col] = sg.text if cells[col] is None else f"{cells[col]} {sg.text}"
                    if not ok:
                        break
                    starts_row = not band_rows or cells[0] or any(cell_kind(c) == "number" for c in cells)
                    if starts_row:
                        band_rows.append(cells)
                    else:  # wrapped text inside the same band
                        band_rows[-1] = [
                            a if not b else (b if not a else f"{a} {b}")
                            for a, b in zip(band_rows[-1], cells, strict=True)
                        ]
                if not ok:
                    break
                rows.extend(band_rows)
            if not ok or len(rows) < 2 or sum(1 for r in rows if sum(1 for c in r if c) >= 2) < 2:
                continue
            column_x = [(h.bbox.x0, h.bbox.x1) for h in header]
            tables.append(([names, *rows], (cl["x0"], run[0], cl["x1"], run[-1]), column_x))
    return tables
