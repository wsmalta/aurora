"""Centralized PDF style constants — shared across PDF generation modules."""

from dataclasses import dataclass
from reportlab.lib.pagesizes import A4, A3, landscape
from reportlab.lib.units import mm
from reportlab.lib.colors import HexColor

PAGE_A4_W, PAGE_A4_H = A4
PAGE_A3_W, PAGE_A3_H = landscape(A3)

# Colors
RED = HexColor("#cc0000")
DARK = HexColor("#222222")
GREY = HexColor("#666666")
LIGHT_GREY = HexColor("#f0f0f0")
BLUE = HexColor("#1a5276")
SOFT_YELLOW = HexColor("#f5e6a3")
WHITE = HexColor("#ffffff")
MDF_COLOR = HexColor("#e8dcc8")
LIGHT_BG = HexColor("#f5f5f5")
BLACK = HexColor("#000000")

# Spacing
LINE_HEIGHT = 6.5 * mm
GAP = 8 * mm          # standard gap between elements
GRID = 5 * mm         # fine grid unit
LINE_HEIGHT_SMALL = 5 * mm  # compact table rows
LINE_HEIGHT_LARGE = 7.5 * mm  # spacious text lines

# Fonts
try:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    pdfmetrics.registerFont(TTFont("CourierNew", r"C:\Windows\Fonts\cour.ttf"))
    pdfmetrics.registerFont(TTFont("CourierNew-Bold", r"C:\Windows\Fonts\courbd.ttf"))
    pdfmetrics.registerFont(TTFont("CourierNew-Oblique", r"C:\Windows\Fonts\couri.ttf"))
    FONT_MONO = "CourierNew"
    FONT_MONO_BOLD = "CourierNew-Bold"
    FONT_MONO_OBLIQUE = "CourierNew-Oblique"
except Exception:
    # Fallback to built-in Courier if TrueType registration fails
    FONT_MONO = "Courier"
    FONT_MONO_BOLD = "Courier-Bold"
    FONT_MONO_OBLIQUE = "Courier-Oblique"

A4_MARGIN = 20 * mm
A3_MARGIN = 10 * mm
STAMP_WIDTH = 130 * mm
STAMP_HEIGHT = 60 * mm
PAGE_BREAK_MARGIN = 35 * mm


@dataclass
class FontSpec:
    family: str
    size: float
    bold: bool = False
    oblique: bool = False
    color: HexColor = DARK

    @property
    def name(self) -> str:
        if self.bold:
            return FONT_MONO_BOLD
        if self.oblique:
            return FONT_MONO_OBLIQUE
        return FONT_MONO

    def apply(self, c) -> None:
        c.setFont(self.name, self.size)
        c.setFillColor(self.color)


TITLE = FontSpec(FONT_MONO_BOLD, 16, bold=True, color=BLUE)
SUBTITLE = FontSpec(FONT_MONO, 12, color=BLUE)
HEADING = FontSpec(FONT_MONO_BOLD, 10, bold=True, color=DARK)
BODY = FontSpec(FONT_MONO, 9, color=DARK)
TABLE_HEADER = FontSpec(FONT_MONO_BOLD, 8.5, bold=True, color=WHITE)
TABLE_CELL = FontSpec(FONT_MONO, 8.5, color=DARK)
NOTE = FontSpec(FONT_MONO, 7.5, color=GREY)
SMALL = FontSpec(FONT_MONO, 7, color=GREY)
STAMP_LABEL = FontSpec(FONT_MONO_BOLD, 12, bold=True, color=BLACK)
STAMP_VALUE = FontSpec(FONT_MONO, 12, color=BLACK)
DIM_TEXT = FontSpec(FONT_MONO, 7, color=RED)
LEADER_TEXT = FontSpec(FONT_MONO, 6, color=DARK)