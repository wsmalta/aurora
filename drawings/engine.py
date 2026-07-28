"""Professional drawing engine — ezdxf-based DXF generation with layers and title block.

Provides a DrawingContext that wraps ezdxf with:
  - NBR-compliant layers (from layers.py)
  - A3 title block (from title_block.py)
  - High-level helpers for common CAD entities
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Self, TYPE_CHECKING
from drawings.layers import LAYERS
from drawings.title_block import TitleBlockData, draw_title_block

if TYPE_CHECKING:
    from drawings.orthographic import OrthoView, DrawingElement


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

    # ── Ortho view import ──────────────────────────────────────────────────

    def add_ortho_view(self, view: OrthoView, offset_x: float = 0, offset_y: float = 0) -> None:
        """Render an OrthoView into the DXF with an (x, y) offset."""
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
