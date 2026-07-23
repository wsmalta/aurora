"""Section view generators — professional A-A and B-B cuts with hatching."""

from dataclasses import dataclass, field
from drawings.orthographic import DrawingElement


@dataclass
class SectionView:
    name: str
    width: float
    height: float
    elements: list[DrawingElement] = field(default_factory=list)

    def rect(self, x, y, w, h, **kw):
        self.elements.append(
            DrawingElement("rect", {"x": x, "y": y, "width": w, "height": h, **kw})
        )

    def circle(self, cx, cy, r, **kw):
        self.elements.append(DrawingElement("circle", {"cx": cx, "cy": cy, "r": r, **kw}))

    def line(self, x1, y1, x2, y2, **kw):
        self.elements.append(DrawingElement("line", {"x1": x1, "y1": y1, "x2": x2, "y2": y2, **kw}))

    def text(self, x, y, text, **kw):
        self.elements.append(DrawingElement("text", {"x": x, "y": y, "text": text, **kw}))

    def hatch(self, x, y, w, h, **kw):
        self.elements.append(
            DrawingElement("hatch", {"x": x, "y": y, "width": w, "height": h, **kw})
        )

    def mdf_section(self, x, y, w, h):
        self.elements.append(
            DrawingElement(
                "rect",
                {
                    "x": x,
                    "y": y,
                    "width": w,
                    "height": h,
                    "fill": "url(#mdf-hatch)",
                    "stroke": "#000",
                    "stroke_width": 0.5,
                },
            )
        )

    def dim_h(self, x1, x2, y, label):
        self.line(x1, y, x2, y, stroke="#d00", stroke_width=0.3)
        self.line(x1, y - 3, x1, y + 3, stroke="#d00", stroke_width=0.5)
        self.line(x2, y - 3, x2, y + 3, stroke="#d00", stroke_width=0.5)
        self.text(
            (x1 + x2) / 2,
            y + 10,
            label,
            font_size=8,
            fill="#d00",
            text_anchor="middle",
            font_family="Courier New",
        )

    def dim_v(self, x, y1, y2, label):
        self.line(x, y1, x, y2, stroke="#d00", stroke_width=0.3)
        self.line(x - 3, y1, x + 3, y1, stroke="#d00", stroke_width=0.5)
        self.line(x - 3, y2, x + 3, y2, stroke="#d00", stroke_width=0.5)
        self.text(
            x - 10,
            (y1 + y2) / 2 + 3,
            label,
            font_size=8,
            fill="#d00",
            text_anchor="end",
            font_family="Courier New",
        )

    def leader(self, x, y, text, direction="right"):
        if direction == "right":
            self.line(x, y, x + 10, y, stroke="#000", stroke_width=0.3)
            self.text(x + 12, y + 3, text, font_size=7, fill="#333", font_family="Courier New")
        else:
            self.line(x, y, x - 10, y, stroke="#000", stroke_width=0.3)
            self.text(
                x - 12,
                y + 3,
                text,
                font_size=7,
                fill="#333",
                text_anchor="end",
                font_family="Courier New",
            )


def generate_satellite_sections() -> dict[str, SectionView]:
    from config.master_spec import SatelliteSpec

    s = SatelliteSpec()

    aa = SectionView("Corte A-A (Longitudinal)", s.depth + 60, s.height + 60)
    aa.mdf_section(10, 10, s.front, s.height)
    aa.rect(
        10 + s.front,
        10,
        s.depth - s.front - s.panel,
        s.height,
        fill="#f5f0e8",
        stroke="#000",
        stroke_width=0.5,
    )
    aa.mdf_section(10 + s.depth - s.panel, 10, s.panel, s.height)

    tweeter_y = 10 + s.tweeter_center_y
    woofer_y = 10 + s.woofer_center_y
    aa.circle(10 + s.front + 15, tweeter_y, 12, fill="#fff", stroke="#000", stroke_width=0.5)
    aa.text(10 + s.front + 15, tweeter_y + 20, "Tweeter", font_size=7, text_anchor="middle")
    aa.circle(10 + s.front + 15, woofer_y, 30, fill="#fff", stroke="#000", stroke_width=0.5)
    aa.text(10 + s.front + 15, woofer_y + 38, 'Woofer 6.5"', font_size=7, text_anchor="middle")

    brace_y = 10 + s.height - 60
    aa.rect(
        10 + s.front + 5,
        brace_y,
        s.depth - s.front - s.panel - 10,
        s.panel,
        fill="#d8c8a8",
        stroke="#000",
        stroke_width=0.4,
    )
    aa.text(
        10 + s.front + (s.depth - s.front - s.panel) / 2,
        brace_y + s.panel + 12,
        "Travessa estrutural 18 mm",
        font_size=7,
        text_anchor="middle",
    )

    aa.dim_h(10, 10 + s.depth, s.height + 10, f"{s.depth:.0f}")
    aa.dim_h(10, 10 + s.front, s.height + 22, f"{s.front:.0f}")
    aa.dim_h(10 + s.depth - s.panel, 10 + s.depth, s.height + 22, f"{s.panel:.0f}")
    aa.dim_v(10, 10, s.height + 10, f"{s.height:.0f}")
    aa.leader(10 + s.front + 5, brace_y + s.panel / 2, "MDF 18 mm")

    # Crossover position (base)
    xo_x = 10 + s.front + 5
    xo_y = brace_y - 30
    aa.rect(xo_x, xo_y, 22, 16, fill="#e8d4f0", stroke="#6c3483", stroke_width=0.4, rx=2)
    aa.leader(xo_x + 22, xo_y + 8, "Crossover (base interna)")

    # Acoustic material (manta)
    manta_w = s.depth - s.front - s.panel - 4
    manta_h = 7
    for my in [10 + 5, brace_y + s.panel + 10, 10 + s.height - s.panel - manta_h - 5]:
        aa.rect(
            10 + s.front + 2,
            my,
            manta_w,
            manta_h,
            fill="#f9e79f",
            stroke="#b7950b",
            stroke_width=0.3,
        )
    aa.leader(10 + s.front + manta_w + 4, 10 + 9, "Manta poliester 40 mm")

    # Back terminal
    terminal_y = 10 + s.height - 40
    aa.rect(
        10 + s.depth - s.panel - 4,
        terminal_y,
        8,
        14,
        fill="#d5f5e3",
        stroke="#1e8449",
        stroke_width=0.4,
    )
    aa.leader(
        10 + s.depth - s.panel - 4, terminal_y + 7, "Borne (painel traseiro)", direction="left"
    )

    # Chamfer note
    aa.leader(10 + s.front - 2, woofer_y, "Chanfro 45° atras", direction="left")

    aa.text(
        10 + s.front + (s.depth - s.front - s.panel) / 2,
        s.height + 35,
        "Prof. util: {:.0f} mm (235-36-18)".format(s.internal_depth),
        font_size=7,
        fill="#666",
        text_anchor="middle",
    )

    bb = SectionView("Corte B-B (Horizontal)", s.depth + 40, s.width + 40)
    bb.mdf_section(10, 10, s.front, s.width)
    bb.rect(
        10 + s.front,
        10,
        s.depth - s.front - s.panel,
        s.width,
        fill="#f5f0e8",
        stroke="#000",
        stroke_width=0.5,
    )
    bb.mdf_section(10 + s.depth - s.panel, 10, s.panel, s.width)
    bb.circle(10 + s.front + 15, 10 + s.width / 2, 30, fill="#fff", stroke="#000", stroke_width=0.5)
    bb.circle(10 + s.front + 15, 10 + s.width / 2, 12, fill="#fff", stroke="#000", stroke_width=0.5)
    bb.dim_h(10, 10 + s.depth, s.width + 10, f"{s.depth:.0f}")
    bb.dim_h(10, 10 + s.front, s.width + 22, f"{s.front:.0f}")
    bb.dim_h(10 + s.depth - s.panel, 10 + s.depth, s.width + 22, f"{s.panel:.0f}")

    return {"aa": aa, "bb": bb}


def generate_subwoofer_sections() -> dict[str, SectionView]:
    from config.master_spec import SubwooferSpec

    s = SubwooferSpec()

    aa = SectionView("Corte A-A (Longitudinal)", s.depth + 60, s.height + 60)
    aa.mdf_section(10, 10, s.front, s.height)
    aa.rect(
        10 + s.front,
        10,
        s.depth - s.front - s.panel,
        s.height,
        fill="#f5f0e8",
        stroke="#000",
        stroke_width=0.5,
    )
    aa.mdf_section(10 + s.depth - s.panel, 10, s.panel, s.height)

    cy = 10 + s.driver_center_y
    aa.circle(10 + s.front + 20, cy, 50, fill="#fff", stroke="#000", stroke_width=0.5)
    aa.text(10 + s.front + 20, cy + 58, 'Subwoofer 10"', font_size=7, text_anchor="middle")

    bt = 10 + 95
    bb = 10 + s.height - 95
    brace_x = 10 + s.front + 5
    brace_w = s.depth - s.front - s.panel - 10

    aa.rect(
        brace_x, bt - s.panel / 2, brace_w, s.panel, fill="#d8c8a8", stroke="#000", stroke_width=0.4
    )
    aa.text(
        brace_x + brace_w / 2, bt + 12, "Travessa superior 18 mm", font_size=7, text_anchor="middle"
    )
    aa.rect(
        brace_x, bb - s.panel / 2, brace_w, s.panel, fill="#d8c8a8", stroke="#000", stroke_width=0.4
    )
    aa.text(
        brace_x + brace_w / 2, bb + 12, "Travessa inferior 18 mm", font_size=7, text_anchor="middle"
    )

    aa.line(10, cy, 10 + s.front + 15, cy, stroke="#999", stroke_width=0.3, stroke_dasharray="6,2")
    aa.line(
        10 + s.depth,
        cy,
        10 + s.depth - s.panel - 15,
        cy,
        stroke="#999",
        stroke_width=0.3,
        stroke_dasharray="6,2",
    )
    aa.line(
        10 + s.front + 15,
        bt,
        10 + s.front + 15,
        bb,
        stroke="#999",
        stroke_width=0.3,
        stroke_dasharray="6,2",
    )

    aa.dim_h(10, 10 + s.depth, s.height + 10, f"{s.depth:.0f}")
    aa.dim_h(10, 10 + s.front, s.height + 22, f"{s.front:.0f}")
    aa.dim_h(10 + s.depth - s.panel, 10 + s.depth, s.height + 22, f"{s.panel:.0f}")
    aa.dim_v(10, 10, s.height + 10, f"{s.height:.0f}")
    aa.dim_v(10 + s.depth + 8, bt, bb, "107 mm livre")
    aa.leader(10 + s.front + 5, bt - 5, "Chanfro 45° atras")

    # Acoustic material (manta)
    manta_w2 = s.depth - s.front - s.panel - 4
    manta_h2 = 7
    for my2 in [10 + 5, 10 + s.height - s.panel - manta_h2 - 5]:
        aa.rect(
            10 + s.front + 2,
            my2,
            manta_w2,
            manta_h2,
            fill="#f9e79f",
            stroke="#b7950b",
            stroke_width=0.3,
        )
    aa.leader(10 + s.front + manta_w2 + 4, 10 + 9, "Manta poliester 40 mm")

    # Back terminal (borne) — Y=70mm above base
    term_y2 = 10 + s.height - 70
    aa.rect(
        10 + s.depth - s.panel - 4,
        term_y2 - 7,
        8,
        14,
        fill="#d5f5e3",
        stroke="#1e8449",
        stroke_width=0.4,
    )
    aa.leader(10 + s.depth - s.panel - 4, term_y2, "Borne (Y=70mm base)", direction="left")

    aa.leader(10 + s.front - 2, cy, "Chanfro 45° atras ambos drivers", direction="left")

    aa.text(
        10 + s.front + brace_w / 2,
        s.height + 35,
        "Prof. util: {:.0f} mm".format(s.internal_depth),
        font_size=7,
        fill="#666",
        text_anchor="middle",
    )

    bb_sec = SectionView("Corte B-B (Horizontal)", s.depth + 40, s.width + 40)
    bb_sec.mdf_section(10, 10, s.front, s.width)
    bb_sec.rect(
        10 + s.front,
        10,
        s.depth - s.front - s.panel,
        s.width,
        fill="#f5f0e8",
        stroke="#000",
        stroke_width=0.5,
    )
    bb_sec.mdf_section(10 + s.depth - s.panel, 10, s.panel, s.width)

    div_x = 10 + (s.width - s.divider) / 2
    bb_sec.mdf_section(div_x, 10, s.divider, s.depth)

    lx = 10 + s.front + (s.depth - s.front - s.panel) / 4
    rx = 10 + s.front + 3 * (s.depth - s.front - s.panel) / 4

    bb_sec.circle(lx, 10 + s.driver_left_x, 50, fill="#fff", stroke="#000", stroke_width=0.5)
    bb_sec.text(lx, 10 + s.driver_left_x + 58, "Sub A", font_size=7, text_anchor="middle")
    bb_sec.circle(rx, 10 + s.driver_right_x, 50, fill="#fff", stroke="#000", stroke_width=0.5)
    bb_sec.text(rx, 10 + s.driver_right_x + 58, "Sub B", font_size=7, text_anchor="middle")

    # Bornes in B-B (rear panel)
    bb_term_y = 10 + s.depth - s.panel - 6
    for bx in [10 + s.driver_left_x, 10 + s.driver_right_x]:
        bb_sec.rect(bx - 4, bb_term_y, 8, 12, fill="#d5f5e3", stroke="#1e8449", stroke_width=0.4)
    bb_sec.leader(10 + s.driver_left_x, bb_term_y + 14, "Bornes (1 por camara)")

    bb_sec.dim_h(10, 10 + s.depth, s.width + 10, f"{s.depth:.0f}")
    bb_sec.dim_h(10, 10 + s.front, s.width + 22, f"{s.front:.0f}")
    bb_sec.dim_h(10 + s.depth - s.panel, 10 + s.depth, s.width + 22, f"{s.panel:.0f}")

    return {"aa": aa, "bb": bb_sec}
