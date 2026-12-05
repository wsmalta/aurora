"""Professional drawing engine — ezdxf-based DXF generation with layers and title block.

Provides a DrawingContext that wraps ezdxf with:
  - NBR-compliant layers (from layers.py)
  - A3 title block (from title_block.py)
  - High-level helpers for common CAD entities

Also provides a BaseView class shared by OrthoView, SectionView and ExplodedView,
eliminating duplicated drawing primitives.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Self, TYPE_CHECKING
from drawings.layers import LAYERS
from drawings.title_block import TitleBlockData, draw_title_block
from exporters.output_config import _SVG_FONTS as FONTS

if TYPE_CHECKING:
    from drawings.orthographic import DrawingElement


@dataclass
class BaseView:
    """Shared drawing primitives for all view types (ortho, sections, exploded).

    Subclasses add domain-specific methods (balloon, part_id, mdf_section, etc.)
    while the core rect/circle/line/text/dim_h/dim_v/leader/note are reusable.
    """

    name: str
    width: float
    height: float
    elements: list[DrawingElement] = field(default_factory=list)

    def rect(self, x, y, w, h, **kw):
        from drawings.orthographic import DrawingElement
        self.elements.append(
            DrawingElement("rect", {"x": x, "y": y, "width": w, "height": h, **kw})
        )

    def circle(self, cx, cy, r, **kw):
        from drawings.orthographic import DrawingElement
        self.elements.append(DrawingElement("circle", {"cx": cx, "cy": cy, "r": r, **kw}))

    def line(self, x1, y1, x2, y2, **kw):
        from drawings.orthographic import DrawingElement
        self.elements.append(DrawingElement("line", {"x1": x1, "y1": y1, "x2": x2, "y2": y2, **kw}))

    def text(self, x, y, text, **kw):
        from drawings.orthographic import DrawingElement
        if "data_text_id" not in kw:
            fill = kw.get("fill", "#000")
            if fill == "#d00":
                kw["data_text_id"] = "dimension"
                kw["data_text_prop"] = "font_size_dim"
            else:
                kw["data_text_id"] = "info"
                kw["data_text_prop"] = "font_size_info"
        self.elements.append(DrawingElement("text", {"x": x, "y": y, "text": text, **kw}))

    def centerline(self, x1, y1, x2, y2):
        self.line(
            x1, y1, x2, y2,
            stroke="#999", stroke_dasharray="12,3,2,3", stroke_width=0.25,
        )

    def dim_h(self, x1, x2, y, label, offset=16, dim_engine=None):
        if dim_engine:
            offset = dim_engine.fit_offset_h(x1, x2, y, label, base_offset=offset, font_size=FONTS.dimension)
        y_line = y + offset
        self.line(x1, y, x2, y, stroke="#d00", stroke_width=0.3)
        self.line(x1, y, x1, y_line, stroke="#d00", stroke_width=0.3)
        self.line(x2, y, x2, y_line, stroke="#d00", stroke_width=0.3)
        self.line(x1, y_line - 3, x1, y_line + 3, stroke="#d00", stroke_width=0.5)
        self.line(x2, y_line - 3, x2, y_line + 3, stroke="#d00", stroke_width=0.5)
        fs = FONTS.dimension
        cx = (x1 + x2) / 2
        cy = y_line - 5
        self.text(cx, cy, label, font_size=fs, fill="#d00", text_anchor="middle", font_family="Courier New")

    def dim_v(self, x, y1, y2, label, offset=16, dim_engine=None):
        if dim_engine:
            offset = dim_engine.fit_offset_v(x, y1, y2, label, base_offset=offset, font_size=FONTS.dimension)
        x_line = x - offset
        self.line(x, y1, x, y2, stroke="#d00", stroke_width=0.3)
        self.line(x, y1, x_line, y1, stroke="#d00", stroke_width=0.3)
        self.line(x, y2, x_line, y2, stroke="#d00", stroke_width=0.3)
        self.line(x_line - 3, y1, x_line + 3, y1, stroke="#d00", stroke_width=0.5)
        self.line(x_line - 3, y2, x_line + 3, y2, stroke="#d00", stroke_width=0.5)
        fs = FONTS.dimension
        cx = x_line - 10
        cy = (y1 + y2) / 2 + 3
        self.text(cx, cy, label, font_size=fs, fill="#d00", text_anchor="end", font_family="Courier New")

    def leader(self, x, y, text, direction="right"):
        if direction == "right":
            self.line(x, y, x + 10, y, stroke="#000", stroke_width=0.3)
            self.text(x + 12, y + 3, text, font_size=FONTS.leader, fill="#333", font_family="Courier New")
        else:
            self.line(x, y, x - 10, y, stroke="#000", stroke_width=0.3)
            self.text(
                x - 12, y + 3, text,
                font_size=FONTS.leader, fill="#333", text_anchor="end", font_family="Courier New",
            )

    def note(self, x, y, text, data_text_id=None, **kw):
        defaults = {
            "font_size": FONTS.note,
            "fill": "#333",
            "font_family": "Courier New, monospace",
        }
        if data_text_id:
            defaults["data_text_id"] = data_text_id
        elif "Corte" in text:
            defaults["data_text_id"] = "note_corte"
        elif "Usinagem" in text:
            defaults["data_text_id"] = "note_usinagem"
        elif "Travessa" in text:
            defaults["data_text_id"] = "note_travessa"
        defaults.update(kw)
        self.text(x, y, text, **defaults)


@dataclass
class DrawingContext:
    doc: object = None  # ezdxf Drawing
    msp: object = None  # Model space
    title_block: TitleBlockData = field(default_factory=TitleBlockData)
    _initialized: bool = False

    def __enter__(self) -> Self:
        import ezdxf

        self.doc = ezdxf.new("AC1032")
        self.msp = self.doc.modelspace()

        # Setup layers and title block
        from drawings.layers import setup_layers

        setup_layers(self.doc)
        draw_title_block(self.doc, self.title_block)

        self._initialized = True
        return self

    def __exit__(self, *args) -> None:
        pass

    def _check(self):
        if not self._initialized:
            raise RuntimeError(
                "DrawingContext not initialized. Use 'with DrawingContext() as ctx:'"
            )

    # ── Primitive entity helpers ─────────────────────────────────────────────

    def line(self, x1, y1, x2, y2, lay="CONTORNO") -> None:
        self._check()
        self.msp.add_line((x1, y1), (x2, y2), dxfattribs={"layer": lay})

    def circle(self, cx, cy, r, lay="CONTORNO") -> None:
        self._check()
        self.msp.add_circle((cx, cy), r, dxfattribs={"layer": lay})

    def rect(self, x, y, w, h, lay="CONTORNO") -> None:
        self._check()
        self.msp.add_lwpolyline(
            [(x, y), (x + w, y), (x + w, y + h), (x, y + h)], close=True, dxfattribs={"layer": lay}
        )

    def text(self, txt, x, y, height=2.5, lay="TEXT") -> None:
        self._check()
        self.msp.add_text(
            txt,
            dxfattribs={
                "layer": lay,
                "height": height,
                "insert": (x, y),
                "halign": 1,
                "valign": 2,
            },
        )

    # ── High-level helpers ──────────────────────────────────────────────────

    def centerline(self, x1, y1, x2, y2) -> None:
        self.line(x1, y1, x2, y2, lay="CENTER")

    def dim_h(self, x1, x2, y, label, offset=14, dim_engine=None) -> None:
        if dim_engine:
            offset = dim_engine.fit_offset_h(x1, x2, y, label, base_offset=offset, font_size=7)
        y_line = y + offset
        self.line(x1, y, x2, y, lay="DIM")
        self.line(x1, y, x1, y_line, lay="DIM")
        self.line(x2, y, x2, y_line, lay="DIM")
        cx = (x1 + x2) / 2
        self.text(label, cx, y_line + 2, height=2.5, lay="DIM")
        # arrow ticks
        self.line(x1, y_line - 2, x1, y_line + 2, lay="DIM")
        self.line(x2, y_line - 2, x2, y_line + 2, lay="DIM")

    def dim_v(self, x, y1, y2, label, offset=14, dim_engine=None) -> None:
        if dim_engine:
            offset = dim_engine.fit_offset_v(x, y1, y2, label, base_offset=offset, font_size=7)
        x_line = x - offset
        self.line(x, y1, x, y2, lay="DIM")
        self.line(x, y1, x_line, y1, lay="DIM")
        self.line(x, y2, x_line, y2, lay="DIM")
        cy = (y1 + y2) / 2
        self.text(label, x_line - 4, cy, height=2.5, lay="DIM")
        self.line(x_line - 2, y1, x_line + 2, y1, lay="DIM")
        self.line(x_line - 2, y2, x_line + 2, y2, lay="DIM")

    def section_mark(self, x, y, label) -> None:
        self.text(label, x, y - 4, height=3.5, lay="SYMBOL")
        self.line(x - 5, y - 1, x + 5, y - 1, lay="CORTE")

    def leader(self, x, y, text, direction="right") -> None:
        if direction == "right":
            self.line(x, y, x + 10, y, lay="LEADER")
            self.text(text, x + 12, y, height=2.0, lay="LEADER")
        else:
            self.line(x, y, x - 10, y, lay="LEADER")
            self.text(text, x - 12, y, height=2.0, lay="LEADER")

    def hatch_rect(self, x, y, w, h, angle=45) -> None:
        """Add a rectangular hatch pattern (simplifed as a filled rect for DXF)."""
        self.rect(x, y, w, h, lay="HATCH")

    def mdf_section(self, x, y, w, h) -> None:
        """MDF section with hatching indicator (rect + hatch layer)."""
        self.rect(x, y, w, h, lay="HATCH")
        self.rect(x, y, w, h, lay="CONTORNO")

    # ── View import ─────────────────────────────────────────────────────────

    def add_view(self, view: BaseView, offset_x: float = 0, offset_y: float = 0) -> None:
        """Render a BaseView (OrthoView, SectionView, ExplodedView) into the DXF."""
        for el in view.elements:
            p = el.props
            ox = p.get("x", 0) + offset_x
            oy = p.get("y", 0) + offset_y
            lay = self._svg_to_layer(el)

            if el.type == "rect":
                w, h = p.get("width", 0), p.get("height", 0)
                self.rect(ox, oy, w, h, lay=lay)
            elif el.type == "circle":
                cx, cy, r = p.get("cx", 0) + offset_x, p.get("cy", 0) + offset_y, p.get("r", 0)
                self.circle(cx, cy, r, lay=lay)
            elif el.type == "line":
                self.line(
                    p.get("x1", 0) + offset_x,
                    p.get("y1", 0) + offset_y,
                    p.get("x2", 0) + offset_x,
                    p.get("y2", 0) + offset_y,
                    lay=lay,
                )

    def add_ortho_view(self, view: BaseView, offset_x: float = 0, offset_y: float = 0) -> None:
        """Backward-compatible alias for add_view."""
        self.add_view(view, offset_x, offset_y)

    def _svg_to_layer(self, el: DrawingElement) -> str:
        """Map SVG stroke/class attributes to DXF layer names."""
        p = el.props
        stroke = p.get("stroke", "#000")
        dash = p.get("stroke_dasharray", "")
        width = p.get("stroke_width", 0.6)

        if stroke == "#d00" or stroke == "red":
            return "DIM"
        if stroke == "#999" or stroke == "#666" or stroke == "#555":
            return "HIDDEN_FINE"
        if dash:
            return "CENTER" if "10" in dash else "HIDDEN"
        if width >= 0.7:
            return "CONTORNO"
        if el.type == "hatch":
            return "HATCH"
        if el.type == "circle" and p.get("fill", "") == "none":
            return "CUTOUT"
        return "CONTORNO"

    # ── Save ────────────────────────────────────────────────────────────────

    def save_dxf(self, filepath: str) -> None:
        import os

        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        self.doc.saveas(filepath)

    def save_svg(self, filepath: str) -> None:
        """Export as SVG via ezdxf (limited, use the SVG pipeline for rich output)."""
        import os
        import logging

        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        try:
            self.doc.saveas(filepath)
        except Exception as e:
            logging.warning(f"save_svg failed for {filepath}: {e}")
