"""Title block (carimbo) generator — A3 landscape format (420 × 297 mm).

Layout follows NBR 10068 standard with fields for:
  - Project name and drawing title
  - Scale and drawing number
  - Material, finish, date, designer
"""

from dataclasses import dataclass, field
from datetime import date
from drawings.layers import setup_layers

A3_W = 420  # mm
A3_H = 297

MARGIN = 10  # inner margin


@dataclass
class TitleBlock:
    project: str = "PROJETO AURORA 2.1"
    subtitle: str = "SISTEMA HI-FI 2.1 PASSIVO"
    title: str = ""
    drawing_number: str = "---"
    scale: str = "1:1"
    material: str = "MDF 18 mm"
    finish: str = "PU Preto Acetinado"
    designer: str = "Aurora Audio"
    date_str: str = ""
    sheet: str = "1/1"
    format_size: str = "A3"

    def __post_init__(self):
        if not self.date_str:
            self.date_str = date.today().strftime("%Y-%m-%d")


def draw_title_block(doc, tb: TitleBlock = None) -> None:
    """Draw the title block into an ezdxf Drawing.

    Title block is placed in the bottom-right corner of an A3 sheet,
    180 mm wide × 56 mm tall, with a secondary info column above it.
    """
    if tb is None:
        tb = TitleBlock()

    msp = doc.modelspace()

    # ── Sheet border (inner margin) ─────────────────────────────────────────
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

    # ── Constants for the title block ───────────────────────────────────────
    tb_x0 = A3_W - MARGIN - 180
    tb_y0 = MARGIN
    tb_w = 180
    tb_h = 56

    def _rect(x, y, w, h, lay="CONTORNO"):
        msp.add_lwpolyline(
            [(x, y), (x + w, y), (x + w, y + h), (x, y + h)], close=True, dxfattribs={"layer": lay}
        )

    def _text(txt, x, y, w, h, style="TEXT"):
        msp.add_text(
            txt,
            dxfattribs={
                "layer": style,
                "height": 2.5 if style == "TEXT" else 3.5,
                "insert": (x + w / 2, y + h / 2),
                "halign": 1,
                "valign": 2,
            },
        )

    # ── Main title block frame ──────────────────────────────────────────────
    _rect(tb_x0, tb_y0, tb_w, tb_h)

    r1 = 8
    r2 = 16
    r3 = 16
    r4 = 16

    c0_w = 40
    c1_w = 40
    c2_w = 60
    c3_w = tb_w - c0_w - c1_w - c2_w

    # ── Row 1: project name ────────────────────────────────────────────────
    _rect(tb_x0, tb_y0 + tb_h - r1, tb_w, r1)
    _text(tb.project, tb_x0, tb_y0 + tb_h - r1, tb_w, r1, style="TITLE")

    # ── Row 2: title | scale | material ─────────────────────────────────────
    col_x = tb_x0
    _rect(col_x, tb_y0 + tb_h - r1 - r2, c3_w, r2)
    _text(tb.title, col_x, tb_y0 + tb_h - r1 - r2, c3_w, r2)

    col_x += c3_w
    _rect(col_x, tb_y0 + tb_h - r1 - r2, c1_w, r2)
    _text(f"ESC {tb.scale}", col_x, tb_y0 + tb_h - r1 - r2, c1_w, r2)

    col_x += c1_w
    _rect(col_x, tb_y0 + tb_h - r1 - r2, c2_w, r2)
    _text(tb.material, col_x, tb_y0 + tb_h - r1 - r2, c2_w, r2)

    col_x += c2_w
    _rect(col_x, tb_y0 + tb_h - r1 - r2, c0_w, r2)
    _text(tb.drawing_number, col_x, tb_y0 + tb_h - r1 - r2, c0_w, r2)

    # ── Row 3: finish | designer | date ─────────────────────────────────────
    col_x = tb_x0
    _rect(col_x, tb_y0 + tb_h - r1 - r2 - r3, c3_w, r3)
    _text(tb.finish, col_x, tb_y0 + tb_h - r1 - r2 - r3, c3_w, r3)

    col_x += c3_w
    _rect(col_x, tb_y0 + tb_h - r1 - r2 - r3, c2_w, r3)
    _text(tb.designer, col_x, tb_y0 + tb_h - r1 - r2 - r3, c2_w, r3)

    col_x += c2_w
    _rect(col_x, tb_y0 + tb_h - r1 - r2 - r3, c0_w + c1_w, r3)
    _text(tb.date_str, col_x, tb_y0 + tb_h - r1 - r2 - r3, c0_w + c1_w, r3)

    # ── Row 4 (bottom): subtitle | format | sheet ──────────────────────────
    col_x = tb_x0
    _rect(col_x, tb_y0, c3_w, r4)
    _text(tb.subtitle, col_x, tb_y0, c3_w, r4)

    col_x += c3_w
    _rect(col_x, tb_y0, c1_w, r4)
    _text(tb.format_size, col_x, tb_y0, c1_w, r4)

    col_x += c1_w
    _rect(col_x, tb_y0, c2_w, r4)
    _text(tb.sheet, col_x, tb_y0, c2_w, r4)

    col_x += c2_w
    _rect(col_x, tb_y0, c0_w, r4)
    _text("Aurora", col_x, tb_y0, c0_w, r4, style="TITLE")

    # ── Info column (above title block, same width) ─────────────────────────
    info_h = 12
    info_top = tb_y0 + tb_h + info_h
    for i, (label, value) in enumerate(
        [
            ("PROJETO", tb.project),
            ("CONTEUDO", tb.title),
        ]
    ):
        y = info_top + i * info_h
        _rect(tb_x0, y, 180, info_h)
        _text(f"{label}: {value}", tb_x0, y, 180, info_h)


def new_drawing() -> object:
    """Create a new ezdxf Drawing with layers and title block set up."""
    import ezdxf

    doc = ezdxf.new("AC1032")
    setup_layers(doc)
    return doc


def save_dxf(doc, filepath: str) -> None:
    import os

    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    doc.saveas(filepath)
