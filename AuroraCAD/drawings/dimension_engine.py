"""Dimension engine — bounding box collision avoidance for technical drawings.

Usage:
    engine = DimensionEngine()
    view.dim_h(10, 200, 50, "100 mm", dim_engine=engine)
"""

from dataclasses import dataclass, field
from typing import Optional, Union


@dataclass
class BoundingBox:
    x: float
    y: float
    w: float
    h: float


@dataclass
class DimensionEngine:
    boxes: list[BoundingBox] = field(default_factory=list)
    max_attempts: int = 10
    step: float = 5

    def clear(self) -> None:
        self.boxes.clear()

    def add_box(self, box: BoundingBox) -> None:
        self.boxes.append(box)

    def overlaps(self, box: BoundingBox) -> bool:
        for other in self.boxes:
            if (box.x < other.x + other.w
                    and box.x + box.w > other.x
                    and box.y < other.y + other.h
                    and box.y + box.h > other.y):
                return True
        return False

    def fit_offset_h(self, x1: float, x2: float, y: float, label: str,
                     base_offset: float = 16, font_size: float = 7) -> float:
        label_w = len(label) * font_size * 0.6
        offset = base_offset
        for _ in range(self.max_attempts):
            y_line = y + offset
            test = BoundingBox(
                x=(x1 + x2) / 2 - label_w / 2 - 2,
                y=y_line - font_size,
                w=label_w + 4,
                h=font_size + 3,
            )
            leader = BoundingBox(
                x=x1, y=y, w=x2 - x1, h=y_line - y,
            )
            if not self.overlaps(test) and not self.overlaps(leader):
                self.add_box(test)
                self.add_box(leader)
                return offset
            offset += self.step
        return base_offset

    def fit_offset_v(self, x: float, y1: float, y2: float, label: str,
                     base_offset: float = 16, font_size: float = 7) -> float:
        label_w = len(label) * font_size * 0.6
        y_lo, y_hi = min(y1, y2), max(y1, y2)
        offset = base_offset
        for _ in range(self.max_attempts):
            x_line = x - offset
            cx = x_line - 10
            cy = (y1 + y2) / 2 + 3
            test = BoundingBox(
                x=cx - label_w - 2,
                y=cy - font_size / 2 - 1,
                w=label_w + 4,
                h=font_size + 2,
            )
            leader = BoundingBox(
                x=x_line, y=y_lo, w=x - x_line, h=y_hi - y_lo,
            )
            if not self.overlaps(test) and not self.overlaps(leader):
                self.add_box(test)
                self.add_box(leader)
                return offset
            offset += self.step
        return base_offset