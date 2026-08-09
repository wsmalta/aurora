"""PDF layout engine — manages pages, margins, positioning, and common drawing operations."""

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor, black, white

from exporters.table import Table, Column, TableRenderer

from exporters.pdf_styles import (
    PAGE_A4_W, PAGE_A4_H, LINE_HEIGHT,
    FONT_MONO, FONT_MONO_BOLD,
    RED, DARK, GREY, LIGHT_GREY, MDF_COLOR, BLUE, BLACK,
    A4_MARGIN, GAP, GRID,
)

PAGE_W, PAGE_H = PAGE_A4_W, PAGE_A4_H
TOP_MARGIN = 6 * GRID
BOTTOM_MARGIN = 4 * GRID
LEFT_MARGIN = 20 * mm
RIGHT_MARGIN = 20 * mm

TITLE_FONT_SIZE = 14
BODY_FONT_SIZE = 8
TABLE_FONT_SIZE = 7
NOTE_FONT_SIZE = 7


class PdfLayout:
    """Layout engine for PDF pages with automatic page breaks and consistent spacing."""

    def __init__(self, canvas):
        self.c = canvas
        self.y = PAGE_H - TOP_MARGIN

    def check_page(self, required_height=None):
        """Check if page break is needed, perform it if so."""
        if required_height is None:
            required_height = LINE_HEIGHT

        if self.y - required_height < BOTTOM_MARGIN:
            self._new_page()

    def _new_page(self):
        """Start a new page with current page numbering if applicable."""
        self.c.showPage()
        self.y = PAGE_H - TOP_MARGIN

    def advance(self, lines=1):
        """Advance Y position by consistent line height."""
        self.y -= lines * LINE_HEIGHT

    def line(self, text, x=None, y=None, font_name=FONT_MONO, font_size=BODY_FONT_SIZE, color=DARK):
        """Draw a single line of text."""
        if x is None:
            x = LEFT_MARGIN + 3 * GRID
        if y is None:
            y = self.y

        self.check_page()
        self.c.setFont(font_name, font_size)
        self.c.setFillColor(color)
        self.c.drawString(x, y, text)
        self.advance()

    def multiline(self, lines, x=None, y=None, font_name=FONT_MONO, font_size=BODY_FONT_SIZE, leading=None):
        """Draw multiple lines of text using TextObject for proper leading."""
        if x is None:
            x = LEFT_MARGIN + 3 * GRID
        if y is None:
            y = self.y

        if leading is None:
            leading = LINE_HEIGHT

        self.check_page(lines * LINE_HEIGHT)

        text = self.c.beginText()
        text.setTextOrigin(x, y)
        text.setFont(font_name, font_size)
        text.setLeading(leading)

        for line in lines:
            text.textLine(line)

        self.c.drawText(text)
        self.y = text.getY()

    def header(self, text, x=None, y=None, color=BLUE):
        """Draw a section header with background."""
        if x is None:
            x = LEFT_MARGIN

        self.check_page()

        self.c.saveState()
        self.c.setFillColor(color)
        self.c.rect(x, y - 2 * GRID, PAGE_W - 2 * LEFT_MARGIN, 8 * GRID, fill=1, stroke=0)
        self.c.setFillColor(white)
        self.c.setFont(FONT_MONO_BOLD, 11)
        self.c.drawString(x + 3 * GRID, y + GRID, text.upper())
        self.c.restoreState()

        self.advance()
        return y - 14 * GRID

    def specification_row(self, label, value, x=None, y=None, label_w=45 * mm):
        """Draw a single specification row with label and value."""
        if x is None:
            x = LEFT_MARGIN + 3 * GRID
        if y is None:
            y = self.y

        self.check_page()

        self.c.setFont(FONT_MONO_BOLD, 8)
        self.c.setFillColor(DARK)
        self.c.drawString(x, y, label)

        self.c.setFont(FONT_MONO, 8)
        self.c.setFillColor(GREY)
        self.c.drawString(x + label_w, y, value)

        self.advance()
        return y

    def table(self, data, headers, widths, x=None, y=None, col_align=None):
        """Draw a table with headers and data, automatic page breaks."""
        if x is None:
            x = LEFT_MARGIN

        required_height = (len(headers) + len(data)) * LINE_HEIGHT
        self.check_page(required_height)

        if y is None:
            y = self.y

        col_align = col_align or ["left"] * len(headers)
        columns = [Column(h, w, a) for h, w, a in zip(headers, widths, col_align)]
        rows = [[str(c) for c in row] for row in data]
        table = Table(columns, rows)
        tr = TableRenderer(self.c, x, y)
        tr.draw(table)
        self.y = tr.y

    def paragraph(self, text, x=None, y=None, width=None, style=None):
        """Draw a paragraph with automatic text wrapping."""
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import Paragraph

        if x is None:
            x = LEFT_MARGIN
        if y is None:
            y = self.y
        if width is None:
            width = PAGE_W - 2 * LEFT_MARGIN - 2 * GRID

        styles = getSampleStyleSheet()
        paragraph_style = styles["Normal"]
        paragraph_style.fontName = FONT_MONO
        paragraph_style.fontSize = BODY_FONT_SIZE
        paragraph_style.leading = LINE_HEIGHT

        p = Paragraph(text, paragraph_style)
        w, h = p.wrap(width, 1000000)

        self.check_page(h + 2 * GRID)

        p.drawOn(self.c, x, y - h)
        self.y = y - h - 2 * GRID

    def spec_table(self, title, rows, x=None, y=None):
        """Draw a specification table with proper headers and formatting."""
        if x is None:
            x = LEFT_MARGIN
        if y is None:
            y = self.y

        headers = ["ATRIBUTO", "VALOR"]
        widths = [80 * mm, PAGE_W - 2 * LEFT_MARGIN - 80 * mm]
        col_align = ["left", "left"]

        self.header(title, y)
        y = self.y - LINE_HEIGHT

        self.table(rows, headers, widths, x, y, col_align)
        return y

    def bom_table(self, rows, x=None, y=None):
        """Draw a Bill of Materials table with repeated headers."""
        if x is None:
            x = LEFT_MARGIN

        headers = ["PECA", "DIMENSOES (mm)", "QTD", "AREA (m2)"]
        widths = [180 * mm, 400 * mm, 60 * mm, 120 * mm]
        col_align = ["left", "left", "right", "right"]

        self.header("LISTA DE MATERIAIS", self.y if y is None else y)
        table_y = self.y - GRID

        self.table(rows, headers, widths, x, table_y, col_align)
        self.y = table_y

    def footer(self, page_num=1, total_pages=1, x=None, y=None, project_name="PROJETO AURORA 2.1", project_subtitle="SISTEMA HI-FI 2.1 PASSIVO"):
        """Draw consistent footer on current page."""
        if x is None:
            x = LEFT_MARGIN
        if y is None:
            y = BOTTOM_MARGIN

        self.c.saveState()
        self.c.setStrokeColor(GREY)
        self.c.setLineWidth(0.3)
        self.c.line(x, y + GRID, PAGE_W - RIGHT_MARGIN, y + GRID)

        self.c.setFont(FONT_MONO, 7)
        self.c.setFillColor(GREY)
        self.c.drawString(x, y + 3 * GRID,
                         f"{project_name} — {project_subtitle}")
        self.c.drawRightString(PAGE_W - RIGHT_MARGIN, y + 3 * GRID,
                               f"Página {page_num}/{total_pages}")
        self.c.restoreState()

    def draw_view(self, elements, view_width, scale):
        """Draw technical drawing elements with proper coordinate system."""
        for elem in elements:
            t = elem.type
            p = elem.props

            if t == "rect":
                self._draw_rect(p, view_width, scale)
            elif t == "circle":
                self._draw_circle(p, view_width, scale)
            elif t == "line":
                self._draw_line(p, view_width, scale)
            elif t == "text":
                self._draw_text(p, view_width, scale)

    def _draw_rect(self, props, view_height, scale):
        x = props["x"] * scale
        y = (view_height - props["y"] - props["height"]) * scale
        w = props["width"] * scale
        h = props["height"] * scale

        fill = props.get("fill", "none")
        stroke = props.get("stroke", "#000")
        sw = float(props.get("stroke_width", 0.5))

        self.c.setStrokeColor(HexColor(stroke) if stroke.startswith("#") else black)

        if fill == "#fafafa":
            self.c.setFillColor(LIGHT_GREY)
        elif fill == "#e8dcc8" or fill.startswith("url(#"):
            self.c.setFillColor(MDF_COLOR)
        else:
            self.c.setFillColor(HexColor(fill) if fill.startswith("#") else white)

        self.c.setLineWidth(sw)
        self.c.rect(x, y, w, h, fill=1, stroke=1)

    def _draw_circle(self, props, view_height, scale):
        cx = props["cx"] * scale
        cy = (view_height - props["cy"]) * scale
        r = props["r"] * scale

        fill = props.get("fill", "none")
        stroke = props.get("stroke", "#000")
        sw = float(props.get("stroke_width", 0.5))

        self.c.setStrokeColor(HexColor(stroke) if stroke.startswith("#") else black)
        self.c.setFillColor(
            HexColor(fill) if fill.startswith("#") and fill != "none" else white
        )
        self.c.setLineWidth(sw)
        self.c.circle(cx, cy, r, fill=1, stroke=1)

    def _draw_line(self, props, view_height, scale):
        x1 = props["x1"] * scale
        y1 = (view_height - props["y1"]) * scale
        x2 = props["x2"] * scale
        y2 = (view_height - props["y2"]) * scale

        stroke = props.get("stroke", "#000")
        sw = float(props.get("stroke_width", 0.3))

        self.c.setStrokeColor(HexColor(stroke) if stroke.startswith("#") else black)
        self.c.setLineWidth(sw)

        if props.get("stroke_dasharray"):
            parts = props["stroke_dasharray"].split(",")
            self.c.setDash(int(parts[0]), int(parts[1]) if len(parts) > 1 else 2)
        else:
            self.c.setDash()

        self.c.line(x1, y1, x2, y2)

    def _draw_text(self, props, view_height, scale):
        x = props["x"] * scale
        y = (view_height - props["y"]) * scale
        text = props.get("text", "")
        fs = int(props.get("font_size", 10))

        fill = props.get("fill", "#000")
        self.c.setFont(FONT_MONO, fs)
        self.c.setFillColor(HexColor(fill) if fill.startswith("#") else black)

        if props.get("text_anchor") == "middle":
            self.c.drawCentredString(x, y, text)
        elif props.get("text_anchor") == "end":
            self.c.drawRightString(x, y, text)
        else:
            self.c.drawString(x, y, text)
