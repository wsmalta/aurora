"""Orthographic view generator — professional technical drawings."""

from dataclasses import dataclass, field


@dataclass
class DrawingElement:
    type: str
    props: dict = field(default_factory=dict)


@dataclass
class OrthoView:
    name: str
    width: float
    height: float
    elements: list[DrawingElement] = field(default_factory=list)

    def rect(self, x, y, w, h, **kw):
        self.elements.append(
            DrawingElement("rect", {"x": x, "y": y, "width": w, "height": h, **kw})
        )

    def circle(self, cx, cy, r, **kw):
        self.elements.append(
            DrawingElement("circle", {"cx": cx, "cy": cy, "r": r, **kw})
        )

    def line(self, x1, y1, x2, y2, **kw):
        self.elements.append(
            DrawingElement("line", {"x1": x1, "y1": y1, "x2": x2, "y2": y2, **kw})
        )

    def text(self, x, y, text, **kw):
        self.elements.append(
            DrawingElement("text", {"x": x, "y": y, "text": text, **kw})
        )

    def centerline(self, x1, y1, x2, y2):
        self.line(
            x1,
            y1,
            x2,
            y2,
            stroke="#999",
            stroke_dasharray="12,3,2,3",
            stroke_width=0.25,
        )

    def dim_h(self, x1, x2, y, label, offset=14):
        y_line = y + offset
        self.line(x1, y, x2, y, stroke="#d00", stroke_width=0.3)
        self.line(x1, y, x1, y_line, stroke="#d00", stroke_width=0.3)
        self.line(x2, y, x2, y_line, stroke="#d00", stroke_width=0.3)
        self.line(x1, y_line - 3, x1, y_line + 3, stroke="#d00", stroke_width=0.5)
        self.line(x2, y_line - 3, x2, y_line + 3, stroke="#d00", stroke_width=0.5)
        self.text(
            (x1 + x2) / 2,
            y_line - 5,
            label,
            font_size=9,
            fill="#d00",
            text_anchor="middle",
            font_family="Courier New",
        )

    def dim_v(self, x, y1, y2, label, offset=14):
        x_line = x - offset
        self.line(x, y1, x, y2, stroke="#d00", stroke_width=0.3)
        self.line(x, y1, x_line, y1, stroke="#d00", stroke_width=0.3)
        self.line(x, y2, x_line, y2, stroke="#d00", stroke_width=0.3)
        self.line(x_line - 3, y1, x_line + 3, y1, stroke="#d00", stroke_width=0.5)
        self.line(x_line - 3, y2, x_line + 3, y2, stroke="#d00", stroke_width=0.5)
        self.text(
            x_line - 10,
            (y1 + y2) / 2 + 3,
            label,
            font_size=9,
            fill="#d00",
            text_anchor="end",
            font_family="Courier New",
        )

    def section_mark(self, x, y, label):
        """Place section mark above the drawing (y negative = above rect)"""
        self.text(
            x,
            y - 8,
            label,
            font_size=12,
            font_weight="bold",
            font_family="Courier New",
            text_anchor="middle",
        )
        self.line(x - 5, y - 3, x + 5, y - 3, stroke="#000", stroke_width=0.8)

    def note(self, x, y, text, **kw):
        defaults = {
            "font_size": 8,
            "fill": "#333",
            "font_family": "Courier New, monospace",
        }
        defaults.update(kw)
        self.text(x, y, text, **defaults)


def generate_satellite_orthographic() -> dict[str, OrthoView]:
    from config.master_spec import SatelliteSpec

    s = SatelliteSpec()
    cx = s.width / 2
    p = 8

    front = OrthoView("Vista Frontal", s.width + 60, s.height + 60)
    front.rect(
        p,
        p,
        s.width,
        s.height,
        rx=s.corner_radius,
        fill="#fafafa",
        stroke="#000",
        stroke_width=0.6,
    )
    front.centerline(cx + p, p, cx + p, s.height + p)
    front.centerline(p, s.tweeter_center_y + p, s.width + p, s.tweeter_center_y + p)
    front.centerline(p, s.woofer_center_y + p, s.width + p, s.woofer_center_y + p)
    front.circle(
        cx + p,
        s.tweeter_center_y + p,
        s.tweeter_cutout / 2,
        fill="none",
        stroke="#000",
        stroke_width=0.5,
    )
    front.circle(
        cx + p,
        s.woofer_center_y + p,
        s.woofer_cutout / 2,
        fill="none",
        stroke="#000",
        stroke_width=0.5,
    )
    front.circle(
        cx + p,
        s.tweeter_center_y + p,
        s.tweeter_recess_diameter / 2,
        fill="none",
        stroke="#666",
        stroke_width=0.3,
        stroke_dasharray="4,2",
    )
    front.circle(
        cx + p,
        s.woofer_center_y + p,
        s.woofer_recess_diameter / 2,
        fill="none",
        stroke="#666",
        stroke_width=0.3,
        stroke_dasharray="4,2",
    )

    front.dim_h(p, s.width + p, s.height + p, f"{s.width:.0f}", offset=16)
    front.dim_v(p, p, s.height + p, f"{s.height:.0f}", offset=16)
    front.note(
        cx + p,
        s.tweeter_center_y + p - s.tweeter_cutout / 2 - 12,
        'Tweeter \u00d8 1"',
        text_anchor="middle",
    )
    front.note(
        cx + p,
        s.woofer_center_y + p - s.woofer_cutout / 2 - 14,
        'Woofer 6.5"',
        text_anchor="middle",
    )
    front.section_mark(cx + p, p, "A")
    front.section_mark(cx + p + 30, p, "B")
    front.note(
        5, s.height + p + 28, "Corte A-A / B-B: ver SAT-003", font_size=7, fill="#666"
    )
    front.note(
        5, s.height + p + 37, "Usinagem frente: ver SAT-004", font_size=7, fill="#666"
    )
    front.note(5, s.height + p + 46, "Travessa: ver SAT-005", font_size=7, fill="#666")

    top = OrthoView("Vista Superior", s.depth + 40, s.width + 40)
    top.rect(p, p, s.depth, s.width, fill="#fafafa", stroke="#000", stroke_width=0.6)
    top.centerline(s.depth / 2 + p, p, s.depth / 2 + p, s.width + p)
    top.dim_h(p, s.depth + p, s.width + p, f"{s.depth:.0f}", offset=14)
    top.note(p + 2, p - 4, "Frente", font_size=7, fill="#666", font_style="italic")

    side = OrthoView("Vista Lateral Esquerda", s.depth + 40, s.height + 40)
    side.rect(p, p, s.depth, s.height, fill="#fafafa", stroke="#000", stroke_width=0.6)
    side.centerline(s.depth / 2 + p, p, s.depth / 2 + p, s.height + p)
    side.dim_v(p, p, s.height + p, f"{s.height:.0f}", offset=14)

    return {"front": front, "top": top, "side": side}


def generate_subwoofer_orthographic() -> dict[str, OrthoView]:
    from config.master_spec import SubwooferSpec

    s = SubwooferSpec()
    p = 8
    lx = s.driver_left_x + p
    rx = s.driver_right_x + p
    cy = s.driver_center_y + p

    front = OrthoView("Vista Frontal", s.width + 70, s.height + 70)
    front.rect(
        p, p, s.width, s.height, rx=8, fill="#fafafa", stroke="#000", stroke_width=0.6
    )
    front.centerline(s.width / 2 + p, p, s.width / 2 + p, s.height + p)
    front.centerline(s.driver_left_x + p, p, s.driver_left_x + p, s.height + p)
    front.centerline(s.driver_right_x + p, p, s.driver_right_x + p, s.height + p)
    front.centerline(p, cy, s.width + p, cy)
    front.circle(
        lx, cy, s.driver_cutout / 2, fill="none", stroke="#000", stroke_width=0.5
    )
    front.circle(
        rx, cy, s.driver_cutout / 2, fill="none", stroke="#000", stroke_width=0.5
    )
    front.circle(
        lx,
        cy,
        s.driver_recess_diameter / 2,
        fill="none",
        stroke="#666",
        stroke_width=0.3,
        stroke_dasharray="4,2",
    )
    front.circle(
        rx,
        cy,
        s.driver_recess_diameter / 2,
        fill="none",
        stroke="#666",
        stroke_width=0.3,
        stroke_dasharray="4,2",
    )

    front.dim_h(p, s.width + p, s.height + p, f"{s.width:.0f}", offset=16)
    front.dim_v(p, p, s.height + p, f"{s.height:.0f}", offset=16)
    front.dim_h(lx, rx, s.height + p + 22, f"{s.driver_center_cc:.0f}", offset=14)
    front.dim_v(s.width + p + 22, p, cy, f"{s.driver_center_y:.0f}", offset=14)
    front.note(lx, cy - s.driver_cutout / 2 - 14, 'Sub A 10"', text_anchor="middle")
    front.note(rx, cy - s.driver_cutout / 2 - 14, 'Sub B 10"', text_anchor="middle")
    front.note(
        s.width / 2 + p,
        s.height + p + 50,
        "Larg util por câmara: {:.0f} mm".format(s.chamber_width),
        text_anchor="middle",
        font_size=7,
        fill="#666",
    )
    front.section_mark(s.driver_left_x + p, p, "A")
    front.section_mark(s.driver_right_x + p, s.height + p, "B")
    front.note(
        5, s.height + p + 62, "Corte A-A / B-B: ver SUB-003", font_size=7, fill="#666"
    )
    front.note(
        5, s.height + p + 71, "Usinagem frente: ver SUB-004", font_size=7, fill="#666"
    )
    front.note(5, s.height + p + 80, "Travessas: ver SUB-005", font_size=7, fill="#666")

    top = OrthoView("Vista Superior", s.depth + 40, s.width + 40)
    top.rect(p, p, s.depth, s.width, fill="#fafafa", stroke="#000", stroke_width=0.6)
    top.centerline(s.depth / 2 + p, p, s.depth / 2 + p, s.width + p)
    top.line(
        s.depth * 0.15 + p,
        p,
        s.depth * 0.15 + p,
        s.width + p,
        stroke="#999",
        stroke_width=0.2,
        stroke_dasharray="3,2",
    )
    top.line(
        s.depth * 0.85 + p,
        p,
        s.depth * 0.85 + p,
        s.width + p,
        stroke="#999",
        stroke_width=0.2,
        stroke_dasharray="3,2",
    )
    top.dim_h(p, s.depth + p, s.width + p, f"{s.depth:.0f}", offset=14)
    top.note(p + 2, p - 4, "Frente", font_size=7, fill="#666", font_style="italic")

    side = OrthoView("Vista Lateral Direita", s.depth + 40, s.height + 40)
    side.rect(p, p, s.depth, s.height, fill="#fafafa", stroke="#000", stroke_width=0.6)
    side.centerline(s.depth / 2 + p, p, s.depth / 2 + p, s.height + p)
    side.line(
        p,
        s.height * 0.05 + p,
        s.depth + p,
        s.height * 0.05 + p,
        stroke="#999",
        stroke_width=0.2,
        stroke_dasharray="3,2",
    )
    side.line(
        p,
        s.height * 0.95 + p,
        s.depth + p,
        s.height * 0.95 + p,
        stroke="#999",
        stroke_width=0.2,
        stroke_dasharray="3,2",
    )
    side.dim_v(p, p, s.height + p, f"{s.height:.0f}", offset=14)

    rear = OrthoView("Vista Traseira", s.width + 40, s.height + 40)
    rear.rect(
        p, p, s.width, s.height, rx=8, fill="#fafafa", stroke="#000", stroke_width=0.6
    )
    rear.centerline(s.width / 2 + p, p, s.width / 2 + p, s.height + p)
    bx1 = p + s.chamber_width / 2
    bx2 = p + s.width - s.chamber_width / 2
    by = p + s.height - 70
    rear.circle(bx1, by, 5, fill="#fff", stroke="#000", stroke_width=0.4)
    rear.circle(bx2, by, 5, fill="#fff", stroke="#000", stroke_width=0.4)
    rear.note(bx1, by - 10, "Borne A", text_anchor="middle")
    rear.note(bx2, by - 10, "Borne B", text_anchor="middle")

    return {"front": front, "top": top, "side": side, "rear": rear}
