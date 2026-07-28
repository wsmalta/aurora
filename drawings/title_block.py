"""Parametrized title block — shared across DXF and PDF generators.

Uses relative proportions instead of hardcoded coordinates.
Supports both DXF (via ezdxf) and PDF (via ReportLab) rendering.
"""

from dataclasses import dataclass, field
from datetime import date
from reportlab.lib.units import mm

A3_W = 420
A3_H = 297
MARGIN = 10
STAMP_W = 180
STAMP_H = 56


@dataclass
class TitleBlockData:
    project: str = "PROJETO AURORA 2.1"
    subtitle: str = "SISTEMA HI-FI 2.1 PASSIVO"
    title: str = ""
    drawing_number: str = "---"
    scale: str = "1:1"
    material: str = "MDF 18 mm"
    tolerance: str = "+-0.5 mm"
    finish: str = "PU Preto Acetinado"
    designer: str = "Aurora Audio"
    date_str: str = ""
    sheet: str = "1/1"
    format_size: str = "A3"

    def __post_init__(self):
        if not self.date_str:
            self.date_str = date.today().strftime("%Y-%m-%d")


# ── DXF rendering ─────────────────────────────────────────────────────────────


def draw_title_block(doc, tb: TitleBlockData = None) -> None:
    from drawings.layers import setup_layers

    if tb is None:
        tb = TitleBlockData()

    msp = doc.modelspace()
    setup_layers(doc)

    # Border
    msp.add_lwpolyline(
        [
            (MARGIN, MARGIN),
            (A3_W - MARGIN, MARGIN),
            (A3_W - MARGIN, A3_H - MARGIN),
            (MARGIN, A3_H - MARGIN),
        ],
        close=True,
        dxfattribs={"layer": "BORDER"},
    )

    tb_x0 = A3_W - MARGIN - STAMP_W
    tb_y0 = MARGIN

    def _rect(x, y, w, h, lay="CONTORNO"):
        msp.add_lwpolyline(
            [(x, y), (x + w, y), (x + w, y + h), (x, y + h)],
            close=True,
            dxfattribs={"layer": lay},
        )

    def _text(txt, x, y, w, h, bold=False):
        height = 3.5 if bold else 2.5
        msp.add_text(
            txt,
            dxfattribs={
                "layer": "TITLE" if bold else "TEXT",
                "height": height,
                "insert": (x + w / 2, y + h / 2),
                "halign": 1,
                "valign": 2,
            },
        )

    _rect(tb_x0, tb_y0, STAMP_W, STAMP_H)

    col_w = [STAMP_W * 0.22, STAMP_W * 0.22, STAMP_W * 0.33, STAMP_W * 0.23]
    row_h = [8, 16, 16, 16]

    # Row 1 - Project name
    _rect(tb_x0, tb_y0 + STAMP_H - row_h[0], STAMP_W, row_h[0])
    _text(tb.project, tb_x0, tb_y0 + STAMP_H - row_h[0], STAMP_W, row_h[0], bold=True)

    # Row 2 - Title, Scale, Material, Number
    y2 = tb_y0 + STAMP_H - row_h[0] - row_h[1]
    cx = tb_x0
    for ri in range(4):
        _rect(cx, y2, col_w[ri], row_h[1])
        cx += col_w[ri]
    _text(tb.title, tb_x0 + col_w[3], y2, col_w[0], row_h[1])
    _text(f"ESC {tb.scale}", tb_x0 + col_w[3] + col_w[0], y2, col_w[1], row_h[1])
    _text(tb.material, tb_x0 + col_w[3] + col_w[0] + col_w[1], y2, col_w[2], row_h[1])
    _text(tb.drawing_number, tb_x0 + col_w[3] + col_w[0] + col_w[1] + col_w[2], y2, col_w[3], row_h[1])

    # Row 3 - Finish, Designer, Date
    y3 = y2 - row_h[2]
    cx = tb_x0
    for ri in range(3):
        _rect(cx, y3, col_w[ri], row_h[2])
        cx += col_w[ri]
    _rect(cx, y3, col_w[2] + col_w[3], row_h[2])
    _text(tb.finish, tb_x0, y3, col_w[3], row_h[2])
    _text(tb.designer, tb_x0 + col_w[3], y3, col_w[1], row_h[2])
    _text(tb.date_str, tb_x0 + col_w[3] + col_w[1], y3, col_w[2] + col_w[3], row_h[2])

    # Row 4 - Tolerance, Format, Sheet, Brand
    y4 = tb_y0
    cx = tb_x0
    for ri in range(4):
        _rect(cx, y4, col_w[ri], row_h[3])
        cx += col_w[ri]
    _text(f"TOL: {tb.tolerance}", tb_x0, y4, col_w[3], row_h[3])
    _text(tb.format_size, tb_x0 + col_w[3], y4, col_w[0], row_h[3])
    _text(tb.sheet, tb_x0 + col_w[3] + col_w[0], y4, col_w[1], row_h[3])
    _text("Aurora", tb_x0 + col_w[3] + col_w[0] + col_w[1], y4, col_w[2], row_h[3], bold=True)


# ── PDF rendering ─────────────────────────────────────────────────────────────


def draw_pdf_stamp(c, tb: TitleBlockData, page_width: float = 420) -> None:
    from reportlab.lib.units import mm
    from reportlab.lib.colors import black

    stamp_w = 130 * mm
    stamp_h = 60 * mm
    x = page_width - MARGIN * mm - stamp_w
    y = MARGIN * mm

    c.setStrokeColor(black)
    c.setLineWidth(0.6)
    c.rect(x, y, stamp_w, stamp_h)

    rows = [
        ("PROJETO:", tb.project),
        ("PRANCHA:", tb.drawing_number),
        ("REVISAO:", "A"),
        ("ESCALA:", tb.scale),
        ("FORMATO:", tb.format_size),
        ("UNIDADE:", "mm"),
    ]
    row_h = stamp_h / len(rows)
    label_col_w = stamp_w * 0.38

    from exporters.pdf_styles import FONT_MONO, FONT_MONO_BOLD

    for i, (label, value) in enumerate(rows):
        ry = y + i * row_h
        if i > 0:
            c.setStrokeColor(black)
            c.setLineWidth(0.2)
            c.line(x, ry, x + stamp_w, ry)
        c.setFont(FONT_MONO_BOLD, 12)
        c.drawString(x + 3, ry + row_h * 0.3, label)
        c.setFont(FONT_MONO, 12)
        c.drawString(x + label_col_w, ry + row_h * 0.3, value)


def new_drawing() -> object:
    import ezdxf
    from drawings.layers import setup_layers

    doc = ezdxf.new("AC1032")
    setup_layers(doc)
    return doc


def save_dxf(doc, filepath: str) -> None:
    import os
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    doc.saveas(filepath)
