"""Table layouts found in real documents, with the exact grid a reader should return.

Each builder returns (pdf_path, expected) where ``expected`` has:
  rows        - the grid, one list per row, spanned positions repeated as None
  spans       - {(row, col): (row_span, col_span)} for merged cells
  header_rows - how many rows form the header
"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

W, H = A4


def _t(c, x, y, s, font="Helvetica", size=9):
    c.setFont(font, size)
    c.drawString(x, H - y, s)


def _r(c, x, y, s, font="Helvetica", size=9):
    c.setFont(font, size)
    c.drawRightString(x, H - y, s)


def _hline(c, x0, x1, y):
    c.line(x0, H - y, x1, H - y)


def _vline(c, x, y0, y1):
    c.line(x, H - y0, x, H - y1)


# --------------------------------------------------------------------------- #
# A. Full grid with merged header cells (column span and row span)
# --------------------------------------------------------------------------- #
def merged_header(path: Path) -> tuple[Path, dict]:
    c = canvas.Canvas(str(path), pagesize=A4)
    _t(c, 50, 50, "Sales by region", "Helvetica-Bold", 14)
    xs = [50, 150, 230, 310, 390, 470]
    top, h = 80, 20
    data = [
        ["North", "1,200", "30", "1,450", "34"],
        ["South", "980", "22", "1,010", "25"],
        ["East", "1,530", "41", "1,600", "43"],
        ["West", "870", "19", "905", "20"],
    ]
    n_rows = 2 + len(data)
    bottom = top + n_rows * h
    # outer box and row lines; header row 1 line only under Q1/Q2 (Region spans both header rows)
    c.rect(xs[0], H - bottom, xs[-1] - xs[0], bottom - top)
    _hline(c, xs[1], xs[-1], top + h)
    for r in range(2, n_rows):
        _hline(c, xs[0], xs[-1], top + r * h)
    # vertical lines: between Sales/Units of each quarter only below the first header row
    _vline(c, xs[1], top, bottom)
    _vline(c, xs[3], top, bottom)
    _vline(c, xs[2], top + h, bottom)
    _vline(c, xs[4], top + h, bottom)
    b = "Helvetica-Bold"
    _t(c, xs[0] + 5, top + h + 4, "Region", b)  # vertically centred in its 2-row cell
    _t(c, (xs[1] + xs[3]) / 2 - 6, top + 14, "Q1", b)
    _t(c, (xs[3] + xs[5]) / 2 - 6, top + 14, "Q2", b)
    for i, label in enumerate(["Sales", "Units", "Sales", "Units"]):
        _t(c, xs[1 + i] + 5, top + h + 14, label, b)
    for r, row in enumerate(data):
        y = top + (2 + r) * h + 14
        _t(c, xs[0] + 5, y, row[0])
        for k, v in enumerate(row[1:]):
            _r(c, xs[2 + k] - 5, y, v)
    c.save()
    rows = [
        ["Region", "Q1", None, "Q2", None],
        [None, "Sales", "Units", "Sales", "Units"],
        *data,
    ]
    return path, {"rows": rows, "spans": {(0, 0): (2, 1), (0, 1): (1, 2), (0, 3): (1, 2)}, "header_rows": 2}


# --------------------------------------------------------------------------- #
# B. Only horizontal lines (very common in reports / quotations)
# --------------------------------------------------------------------------- #
def hlines_only(path: Path) -> tuple[Path, dict]:
    c = canvas.Canvas(str(path), pagesize=A4)
    _t(c, 50, 50, "QUOTATION Q-2026-118", "Helvetica-Bold", 14)
    header = ["No.", "Description", "Qty", "Unit Price", "Amount"]
    data = [
        ["1", "Laser printer A3", "2", "18,500.00", "37,000.00"],
        ["2", "Toner black", "10", "2,150.00", "21,500.00"],
        ["3", "Installation service", "1", "3,000.00", "3,000.00"],
        ["4", "Paper tray 500 sheets", "2", "1,250.00", "2,500.00"],
    ]
    left, right, top, h = 50, 540, 80, 22
    cols_left = [55, 90]
    cols_right = [330, 430, 535]
    _hline(c, left, right, top)
    for r, row in enumerate([header, *data]):
        y = top + r * h + 15
        font = "Helvetica-Bold" if r == 0 else "Helvetica"
        _t(c, cols_left[0], y, row[0], font)
        _t(c, cols_left[1], y, row[1], font)
        for k, v in enumerate(row[2:]):
            _r(c, cols_right[k], y, v, font)
        _hline(c, left, right, top + (r + 1) * h)
    _t(c, 380, top + 6 * h + 10, "Total", "Helvetica-Bold")
    _r(c, 535, top + 6 * h + 10, "64,000.00", "Helvetica-Bold")
    c.save()
    return path, {"rows": [header, *data], "spans": {}, "header_rows": 1}


# --------------------------------------------------------------------------- #
# C. No lines, long descriptions wrapping to a second line, empty cells
# --------------------------------------------------------------------------- #
def wrapped_borderless(path: Path) -> tuple[Path, dict]:
    c = canvas.Canvas(str(path), pagesize=A4)
    _t(c, 50, 50, "Work log", "Helvetica-Bold", 14)
    header = ["Date", "Task", "Hours", "Rate", "Cost"]
    rows = [
        ("02/03/2026", ["Site survey and measurement"], "4", "500.00", "2,000.00"),
        ("03/03/2026", ["Drafting of floor plan, three", "revisions with the client"], "6", "650.00", "3,900.00"),
        ("04/03/2026", ["Travel"], "2", "", "300.00"),
        ("05/03/2026", ["Final report and handover of", "all drawings in PDF and DWG"], "3", "650.00", "1,950.00"),
    ]
    xs = {"Date": 50, "Task": 130}
    right = {"Hours": 380, "Rate": 450, "Cost": 530}
    y = 90
    for label in header:
        if label in xs:
            _t(c, xs[label], y, label, "Helvetica-Bold")
        else:
            _r(c, right[label], y, label, "Helvetica-Bold")
    y += 20
    truth = []
    for date, task_lines, hours, rate, cost in rows:
        _t(c, xs["Date"], y, date)
        for j, part in enumerate(task_lines):
            _t(c, xs["Task"], y + j * 12, part)
        _r(c, right["Hours"], y, hours)
        if rate:
            _r(c, right["Rate"], y, rate)
        _r(c, right["Cost"], y, cost)
        truth.append([date, " ".join(task_lines), hours, rate or None, cost])
        y += 12 * len(task_lines) + 8
    c.save()
    return path, {"rows": [header, *truth], "spans": {}, "header_rows": 1}


# --------------------------------------------------------------------------- #
# D. Full grid where a cell holds two lines of text
# --------------------------------------------------------------------------- #
def ruled_multiline_cells(path: Path) -> tuple[Path, dict]:
    c = canvas.Canvas(str(path), pagesize=A4)
    xs = [50, 140, 380, 470]
    header = ["Code", "Item", "Price"]
    data = [
        ["A-01", ["Steel bolt M8 x 40", "zinc plated, box of 100"], "450.00"],
        ["A-02", ["Washer M8"], "120.00"],
        ["B-11", ["Hex nut M8", "stainless steel A2"], "380.00"],
    ]
    top = 80
    heights = [20] + [16 + 11 * (len(d[1]) - 1) + 6 for d in data]
    ys = [top]
    for hgt in heights:
        ys.append(ys[-1] + hgt)
    for y in ys:
        _hline(c, xs[0], xs[-1], y)
    for x in xs:
        _vline(c, x, ys[0], ys[-1])
    for k, label in enumerate(header):
        _t(c, xs[k] + 4, top + 14, label, "Helvetica-Bold")
    for r, (code, lines, price) in enumerate(data):
        y = ys[r + 1] + 14
        _t(c, xs[0] + 4, y, code)
        for j, part in enumerate(lines):
            _t(c, xs[1] + 4, y + j * 11, part)
        _r(c, xs[3] - 4, y, price)
    c.save()
    truth = [header] + [[code, " ".join(lines), price] for code, lines, price in data]
    return path, {"rows": truth, "spans": {}, "header_rows": 1}


# --------------------------------------------------------------------------- #
# E. Full grid with a body cell spanning two rows (a category column)
# --------------------------------------------------------------------------- #
def body_rowspan(path: Path) -> tuple[Path, dict]:
    c = canvas.Canvas(str(path), pagesize=A4)
    xs = [50, 170, 330, 430]
    top, h = 80, 20
    header = ["Category", "Product", "Stock"]
    body = [["Fruit", "Apple", "120"], [None, "Banana", "85"], ["Dairy", "Milk", "40"], [None, "Cheese", "12"]]
    n = 1 + len(body)
    bottom = top + n * h
    c.rect(xs[0], H - bottom, xs[-1] - xs[0], bottom - top)
    _hline(c, xs[0], xs[-1], top + h)
    _hline(c, xs[0], xs[-1], top + 3 * h)  # between Fruit and Dairy groups (full width)
    for r in (2, 4):  # inside a group the line skips the Category column
        _hline(c, xs[1], xs[-1], top + r * h)
    for x in xs[1:-1]:
        _vline(c, x, top, bottom)
    for k, label in enumerate(header):
        _t(c, xs[k] + 5, top + 14, label, "Helvetica-Bold")
    _t(c, xs[0] + 5, top + 2 * h + 4, "Fruit")
    _t(c, xs[0] + 5, top + 4 * h + 4, "Dairy")
    for r, (_, product, stock) in enumerate(body):
        _t(c, xs[1] + 5, top + (1 + r) * h + 14, product)
        _r(c, xs[3] - 5, top + (1 + r) * h + 14, stock)
    c.save()
    return path, {"rows": [header, *body], "spans": {(1, 0): (2, 1), (3, 0): (2, 1)}, "header_rows": 1}


# --------------------------------------------------------------------------- #
# F. Not a table: section separators across the page between paragraphs
# --------------------------------------------------------------------------- #
def separators_not_table(path: Path) -> tuple[Path, dict]:
    c = canvas.Canvas(str(path), pagesize=A4)
    y = 80
    for k in range(4):
        _hline(c, 50, 545, y)
        _t(c, 55, y + 20, f"Section {k + 1}", "Helvetica-Bold", 12)
        _t(c, 55, y + 38, "This paragraph explains the terms of the agreement in plain words.")
        _t(c, 55, y + 52, "It continues on a second line and has no columns at all.")
        y += 80
    c.save()
    return path, {"rows": [], "spans": {}, "header_rows": 0}


CASES = {
    "merged_header": merged_header,
    "hlines_only": hlines_only,
    "wrapped_borderless": wrapped_borderless,
    "ruled_multiline_cells": ruled_multiline_cells,
    "body_rowspan": body_rowspan,
}
