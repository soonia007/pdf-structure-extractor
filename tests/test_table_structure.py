"""Rows, cells and columns of every kind of table; merged cells; Excel and templates use the structure."""

import io
import sys
from pathlib import Path

import pytest
from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).parent))

import corpus_tables  # noqa: E402

from pdfstruct import TemplateStore, extract, extract_auto  # noqa: E402
from pdfstruct.export import merged_tables, xlsx_export  # noqa: E402
from pdfstruct.tables import cell_kind  # noqa: E402


def _norm(rows):
    return [[(c or "").replace("\n", " ").strip() or None for c in r] for r in rows]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    work = tmp_path_factory.mktemp("tables")
    out = {}
    for name, build in corpus_tables.CASES.items():
        path, expected = build(work / f"{name}.pdf")
        out[name] = (path, expected, extract(path))
    return out


@pytest.mark.parametrize(
    ("case", "strategy"),
    [
        ("merged_header", "lines"),
        ("hlines_only", "rows"),
        ("wrapped_borderless", "text"),
        ("ruled_multiline_cells", "lines"),
        ("body_rowspan", "lines"),
    ],
)
def test_grid_is_exact(built, case, strategy):
    _, expected, doc = built[case]
    tables = [t for p in doc.pages for t in p.tables]
    assert len(tables) == 1
    t = tables[0]
    assert t.strategy == strategy
    assert _norm(t.rows) == _norm(expected["rows"])
    assert t.header_rows == expected["header_rows"]
    spans = {(c.row, c.col): (c.row_span, c.col_span) for c in t.cells if c.row_span > 1 or c.col_span > 1}
    assert spans == expected["spans"]
    assert len(t.columns) == t.n_cols


def test_cells_cover_the_grid_once(built):
    _, _, doc = built["merged_header"]
    t = doc.pages[0].tables[0]
    area = sum(c.row_span * c.col_span for c in t.cells)
    assert area == t.n_rows * t.n_cols  # every position belongs to exactly one cell
    region = next(c for c in t.cells if c.text == "Region")
    assert (region.row_span, region.col_span, region.header) == (2, 1, True)
    assert all(c.bbox is not None for c in t.cells)  # ruled cells know where they are on the page


def test_multi_row_header_column_names_and_types(built):
    t = built["merged_header"][2].pages[0].tables[0]
    assert [c.name for c in t.columns] == ["Region", "Q1 Sales", "Q1 Units", "Q2 Sales", "Q2 Units"]
    assert [c.type for c in t.columns] == ["text", "number", "number", "number", "number"]
    t2 = built["hlines_only"][2].pages[0].tables[0]
    assert [c.type for c in t2.columns] == ["number", "text", "number", "number", "number"]
    assert all(c.x0 is not None and c.x1 is not None for c in t2.columns)


def test_wrapped_text_joins_its_row(built):
    t = built["wrapped_borderless"][2].pages[0].tables[0]
    assert t.rows[2][1] == "Drafting of floor plan, three revisions with the client"
    assert t.rows[3] == ["04/03/2026", "Travel", "2", None, "300.00"]  # empty cell stays empty


def test_lines_that_are_not_a_table(tmp_path):
    path, _ = corpus_tables.separators_not_table(tmp_path / "s.pdf")
    assert extract(path).pages[0].tables == []


def test_excel_header_merges_and_body_fill(built):
    wb = load_workbook(io.BytesIO(xlsx_export(built["merged_header"][2])))
    ws = wb[wb.sheetnames[-1]]
    assert {str(r) for r in ws.merged_cells.ranges} == {"A1:A2", "B1:C1", "D1:E1"}
    assert ws.freeze_panes == "A3"  # both header rows stay visible
    assert [c.value for c in ws[3]] == ["North", 1200, 30, 1450, 34]

    merged = merged_tables(built["body_rowspan"][2])[0]
    # a category merged over two rows is repeated in each row, so each row is complete
    assert merged["rows"] == [["Fruit", "Apple", "120"], ["Fruit", "Banana", "85"],
                              ["Dairy", "Milk", "40"], ["Dairy", "Cheese", "12"]]  # fmt: skip


def test_template_learns_multi_row_header_table(built, tmp_path):
    path, _, doc = built["merged_header"]
    store = TemplateStore(tmp_path)
    t = store.learn("sales", [doc])
    table_field = next(f for f in t.spec.fields if f.type == "table")
    assert list(table_field.columns) == ["Region", "Q1 Sales", "Q1 Units", "Q2 Sales", "Q2 Units"]
    out = extract_auto(path, store)
    assert out.extraction.template == "sales"
    assert out.fields["items"].value[0] == {"region": "North", "q1_sales": 1200, "q1_units": 30,
                                            "q2_sales": 1450, "q2_units": 34}  # fmt: skip


@pytest.mark.parametrize(
    ("text", "kind"),
    [("1,200", "number"), ("(500.00)", "number"), ("12%", "number"), ("06-11-26", "date"), ("12:04", "date"),
     ("5 มีนาคม 2569", "date"), ("Apple", "text"), ("", "empty"), (None, "empty")],
)  # fmt: skip
def test_cell_kind(text, kind):
    assert cell_kind(text) == kind
