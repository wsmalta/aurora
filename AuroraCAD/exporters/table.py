"""Unified table renderer for PDF canvases."""

from dataclasses import dataclass, field
from typing import Optional, Callable

from reportlab.pdfgen import canvas
from reportlab.lib.colors import black

from exporters.pdf_styles import LINE_HEIGHT, FONT_MONO, FONT_MONO_BOLD, GREY
from exporters.fonts import use


@dataclass
class Column:
    header: str
    width: float
    align: str = "left"


@dataclass
class Table:
    columns: list[Column]
    rows: list[list[str]]

    def total_width(self) -> float:
        return sum(c.width for c in self.columns)


class TableRenderer:
    def __init__(self, c: canvas.Canvas, x: float, y: float,
                 row_height: float = None, font_size: float = 7):
        self.c = c
        self.x = x
        self.y = y
        self.row_height = row_height or LINE_HEIGHT
        self.font_size = font_size

    def draw_headers(self, table: Table) -> None:
        use.table_header(self.c)
        x = self.x
        for col in table.columns:
            self.c.drawString(x, self.y, col.header)
            x += col.width
        self.c.setStrokeColor(black)
        self.c.setLineWidth(0.3)
        self.c.line(self.x, self.y - 3, self.x + table.total_width(), self.y - 3)
        self.y -= 2 * self.row_height

    def draw_rows(self, table: Table) -> None:
        use.table_cell(self.c)
        x_base = self.x
        for row in table.rows:
            x = x_base
            for i, cell in enumerate(row):
                col = table.columns[i]
                if col.align == "right":
                    self.c.drawRightString(x + col.width, self.y, cell)
                elif col.align == "center":
                    self.c.drawCentredString(x + col.width / 2, self.y, cell)
                else:
                    self.c.drawString(x, self.y, cell)
                x += col.width
            self.y -= self.row_height * 1.2

    def draw(self, table: Table) -> None:
        self.draw_headers(table)
        self.draw_rows(table)
