"""JSON output model for an extracted PDF.

All coordinates are in PDF points (1/72 inch) with the origin at the
TOP-LEFT of the page (y grows downward), which is what most consumers expect.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

SCHEMA_VERSION = "1.4.0"

BlockType = Literal["heading", "paragraph", "list_item", "header", "footer"]
Status = Literal["ok", "partial", "failed"]


class BBox(BaseModel):
    x0: float
    top: float
    x1: float
    bottom: float

    @classmethod
    def of(cls, x0: float, top: float, x1: float, bottom: float) -> BBox:
        return cls(x0=round(x0, 2), top=round(top, 2), x1=round(x1, 2), bottom=round(bottom, 2))


class TextBlock(BaseModel):
    id: str
    type: BlockType
    text: str
    bbox: BBox
    font: str | None = None
    font_size: float | None = None
    bold: bool = False
    heading_level: int | None = Field(default=None, description="1 = largest heading")


class Segment(BaseModel):
    """A piece of a line separated from its neighbours by a wide gap (a cell, a label, a value)."""

    text: str
    bbox: BBox
    bold: bool = False


class TextLine(BaseModel):
    text: str
    bbox: BBox
    segments: list[Segment] = []


class Cell(BaseModel):
    row: int
    col: int
    text: str | None = None
    row_span: int = 1
    col_span: int = 1
    header: bool = False
    bbox: BBox | None = None


class Column(BaseModel):
    index: int
    name: str = Field(description="header text; multi-row headers joined, e.g. 'Q1 Sales'")
    type: Literal["number", "date", "text", "empty"] = "text"
    x0: float | None = None
    x1: float | None = None


class Table(BaseModel):
    id: str
    bbox: BBox
    strategy: Literal["lines", "text", "columns", "rows"] = Field(
        default="lines",
        description=(
            "lines: ruled cells; columns: ruled columns, rows from text lines; "
            "rows: horizontal rules only, columns from text alignment; text: no lines"
        ),
    )
    n_rows: int
    n_cols: int
    header_rows: int = Field(default=1, description="rows at the top that form the header")
    rows: list[list[str | None]] = Field(description="the grid; positions covered by a merged cell are null")
    columns: list[Column] = []
    cells: list[Cell] = Field(default=[], description="every cell with its span and box (merged areas once)")


class Image(BaseModel):
    id: str
    bbox: BBox
    width_px: int | None = None
    height_px: int | None = None


class Link(BaseModel):
    bbox: BBox | None = None
    uri: str | None = None
    dest_page: int | None = None


class Annotation(BaseModel):
    subtype: str
    contents: str | None = None
    bbox: BBox | None = None


class Page(BaseModel):
    number: int = Field(description="1-based page number")
    width: float
    height: float
    rotation: int = 0
    engine: str = Field(description="Engine that produced this page's text")
    text: str = ""
    char_count: int = 0
    needs_ocr: bool = Field(default=False, description="True if the page looks scanned / has no text layer")
    ocr_confidence: float | None = Field(default=None, description="mean OCR word confidence (0..1) when engine is ocr")
    blocks: list[TextBlock] = []
    lines: list[TextLine] = Field(default=[], description="visual lines split into segments at wide gaps")
    tables: list[Table] = []
    images: list[Image] = []
    links: list[Link] = []
    annotations: list[Annotation] = []
    warnings: list[str] = []


class OutlineItem(BaseModel):
    title: str
    level: int
    page: int | None = None


class FormField(BaseModel):
    name: str
    type: str | None = None
    value: str | None = None


class FieldValue(BaseModel):
    """A user-requested variable (see docs/FIELDS.md)."""

    name: str
    found: bool
    value: Any = None
    raw: str | None = Field(default=None, description="text the value was parsed from")
    page: int | None = None
    method: str | None = Field(default=None, description="how it was located, e.g. label:same-line, regex, table")
    bbox: BBox | None = Field(default=None, description="where on the page the value was read")
    confidence: float | None = Field(default=None, description="0..1, how sure the value belongs to this field")
    error: str | None = None


class Source(BaseModel):
    filename: str
    size_bytes: int
    sha256: str
    pdf_version: str | None = None
    encrypted: bool = False
    page_count: int = 0


class Extraction(BaseModel):
    tool: str = "pdfstruct"
    tool_version: str
    started_at: str
    duration_ms: int
    status: Status
    engines_used: list[str] = []
    pages_failed: list[int] = []
    missing_required_fields: list[str] = []
    template: str | None = Field(default=None, description="template applied by --auto-template")
    template_score: float | None = None


class Document(BaseModel):
    schema_version: str = SCHEMA_VERSION
    source: Source
    metadata: dict[str, str] = {}
    outline: list[OutlineItem] = []
    form_fields: list[FormField] = []
    fields: dict[str, FieldValue] = Field(default={}, description="variables requested by a spec file")
    pages: list[Page] = []
    warnings: list[str] = []
    extraction: Extraction
