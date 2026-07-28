"""Font application helpers — single point for all setFont calls.

Usage:
    from exporters.fonts import use
    use.title(c)
    use.body(c)
    use.table_cell(c)
"""

from reportlab.pdfgen import canvas
from exporters.pdf_styles import (
    FONT_MONO, FONT_MONO_BOLD, FONT_MONO_OBLIQUE,
    TITLE, SUBTITLE, HEADING, BODY, NOTE, SMALL,
    TABLE_HEADER, TABLE_CELL,
    STAMP_LABEL, STAMP_VALUE,
    DIM_TEXT, LEADER_TEXT,
    DARK, GREY, BLACK,
)


def _set(c: canvas.Canvas, font_name: str, size: float, color=DARK) -> None:
    c.setFont(font_name, size)
    c.setFillColor(color)


class _Use:
    @staticmethod
    def title(c):
        TITLE.apply(c)

    @staticmethod
    def subtitle(c):
        SUBTITLE.apply(c)

    @staticmethod
    def heading(c):
        HEADING.apply(c)

    @staticmethod
    def body(c, size: float = 8):
        _set(c, FONT_MONO, size, DARK)

    @staticmethod
    def body_bold(c, size: float = 8):
        _set(c, FONT_MONO_BOLD, size, DARK)

    @staticmethod
    def note(c):
        NOTE.apply(c)

    @staticmethod
    def small(c):
        SMALL.apply(c)

    @staticmethod
    def table_header(c):
        TABLE_HEADER.apply(c)

    @staticmethod
    def table_cell(c):
        TABLE_CELL.apply(c)

    @staticmethod
    def stamp_label(c):
        STAMP_LABEL.apply(c)

    @staticmethod
    def stamp_value(c):
        STAMP_VALUE.apply(c)

    @staticmethod
    def dim(c):
        DIM_TEXT.apply(c)

    @staticmethod
    def leader(c):
        LEADER_TEXT.apply(c)

    @staticmethod
    def cover_title(c):
        _set(c, FONT_MONO_BOLD, 28, BLACK)

    @staticmethod
    def cover_subtitle(c):
        _set(c, FONT_MONO, 14, BLACK)

    @staticmethod
    def cover_name(c):
        _set(c, FONT_MONO_BOLD, 22, BLACK)

    @staticmethod
    def cover_body(c):
        _set(c, FONT_MONO, 11, BLACK)

    @staticmethod
    def section_title(c):
        _set(c, FONT_MONO_BOLD, 12, BLACK)

    @staticmethod
    def field_label(c):
        _set(c, FONT_MONO_BOLD, 9, DARK)

    @staticmethod
    def raw(c, font_name: str, size: float, color=DARK):
        _set(c, font_name, size, color)


use = _Use()