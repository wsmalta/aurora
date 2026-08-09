"""Centralized layout engine for scale computation and page geometry."""
from dataclasses import dataclass
from reportlab.lib.units import mm

@dataclass
class PageLayout:
    width: float
    height: float
    margin: float
    stamp_width: float
    stamp_height: float
    title_height: float = 30 * mm

    @property
    def content_x(self):
        return self.margin + 8 * mm

    @property
    def content_y(self):
        return self.stamp_height + 15 * mm

    @property
    def content_w(self):
        return self.width - 2 * self.margin - 16 * mm

    @property
    def content_h(self):
        return self.height - self.content_y - self.margin - 23 * mm

    def compute_scale(self, view_width, view_height):
        vw = view_width * mm
        vh = view_height * mm
        sw = self.content_w / vw if vw > 0 else 1.0
        sh = self.content_h / vh if vh > 0 else 1.0
        return max(min(sw, sh, 1.0), 0.01)

    def center_offset(self, view_width, view_height, scale):
        """scale is in points-per-mm (already includes the mm factor)."""
        return (
            self.content_x + (self.content_w - view_width * scale) / 2,
            self.content_y + (self.content_h - view_height * scale) / 2,
        )


A3_LAYOUT = PageLayout(420 * mm, 297 * mm, 10 * mm, 130 * mm, 60 * mm)
A4_LAYOUT = PageLayout(210 * mm, 297 * mm, 20 * mm, 130 * mm, 50 * mm)