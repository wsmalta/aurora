"""Orthographic view generator — professional technical drawings."""

from dataclasses import dataclass, field
from typing import Optional
from exporters.output_config import _SVG_FONTS as FONTS
from acoustic.calculator import DRIVERS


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
        self.elements.append(DrawingElement("circle", {"cx": cx, "cy": cy, "r": r, **kw}))

    def line(self, x1, y1, x2, y2, **kw):
        self.elements.append(DrawingElement("line", {"x1": x1, "y1": y1, "x2": x2, "y2": y2, **kw}))

    def text(self, x, y, text, **kw):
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
            x1,
            y1,
            x2,
            y2,
            stroke="#999",
            stroke_dasharray="12,3,2,3",
            stroke_width=0.25,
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

    def section_mark(self, x, y, label):
        self.text(
            x,
            y - 8,
            label,
            font_size=FONTS.section_mark,
            font_weight="bold",
            font_family="Courier New",
            text_anchor="middle",
        )
        self.line(x - 5, y - 3, x + 5, y - 3, stroke="#000", stroke_width=0.8)

    def cutting_plane_line(self, x1, y1, x2, y2, label_a, label_b, arrow_side_a="left", arrow_side_b="right"):
        """Desenha linha de corte (traço-ponto) com labels e setas nas extremidades."""
        self.line(x1, y1, x2, y2, stroke="#000", stroke_width=0.5, stroke_dasharray="14,4,2,4")
        fs = FONTS.section_mark
        if x1 == x2:
            self.text(x1, y1 - 8, label_a, font_size=fs, font_weight="bold",
                      font_family="Courier New", text_anchor="middle")
            dx = -6 if arrow_side_a == "left" else 6
            self.line(x1, y1, x1 + dx, y1 + 6, stroke="#000", stroke_width=0.8)
            self.line(x1, y1, x1 + dx, y1 - 6, stroke="#000", stroke_width=0.8)
            self.text(x2, y2 + 8, label_b, font_size=fs, font_weight="bold",
                      font_family="Courier New", text_anchor="middle")
            dx2 = -6 if arrow_side_b == "left" else 6
            self.line(x2, y2, x2 + dx2, y2 - 6, stroke="#000", stroke_width=0.8)
            self.line(x2, y2, x2 + dx2, y2 + 6, stroke="#000", stroke_width=0.8)
        else:
            self.text(x1, y1 - 8, label_a, font_size=fs, font_weight="bold",
                      font_family="Courier New", text_anchor="middle")
            self.line(x1, y1 - 5, x1 + 6, y1, stroke="#000", stroke_width=0.8)
            self.line(x1, y1 - 5, x1 - 6, y1, stroke="#000", stroke_width=0.8)
            self.text(x2, y2 - 8, label_b, font_size=fs, font_weight="bold",
                      font_family="Courier New", text_anchor="middle")
            self.line(x2, y2 - 5, x2 + 6, y2, stroke="#000", stroke_width=0.8)
            self.line(x2, y2 - 5, x2 - 6, y2, stroke="#000", stroke_width=0.8)

    def leader(self, x, y, text, direction="right", offset=10, font_size=None):
        fs = font_size or FONTS.leader
        if direction == "right":
            self.line(x, y, x + offset, y, stroke="#000", stroke_width=0.3)
            self.text(x + offset + 2, y + 3, text, font_size=fs, fill="#333", font_family="Courier New")
        else:
            self.line(x, y, x - offset, y, stroke="#000", stroke_width=0.3)
            self.text(
                x - offset - 2,
                y + 3,
                text,
                font_size=fs,
                fill="#333",
                text_anchor="end",
                font_family="Courier New",
            )

    def dim_r(self, cx, cy, r, label, offset=12):
        angle = -45
        import math
        ex = cx + (r + offset) * math.cos(math.radians(angle))
        ey = cy + (r + offset) * math.sin(math.radians(angle))
        self.line(cx, cy, ex, ey, stroke="#d00", stroke_width=0.3)
        self.text(ex + 3, ey + 3, label, font_size=FONTS.dimension, fill="#d00", font_family="Courier New")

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


def generate_satellite_orthographic(spec=None, sat_driver_key="BOMBER6-100-4") -> dict[str, OrthoView]:
    from config.master_spec import SatelliteSpec

    s = spec if spec is not None else SatelliteSpec()
    cx = s.width / 2
    p = 8

    front = OrthoView("Vista Frontal", s.width + 60, s.height + 90)
    front.rect(
        p,
        p,
        s.width,
        s.height,
        rx=s.corner_radius,
        fill="#fafafa",
        stroke="#000",
        stroke_width=1.0,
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
    if s.tweeter_recess_depth > 0:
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

    front.dim_h(p, s.width + p, s.height + p, f"{s.width:.0f}", offset=26)
    front.dim_v(p, p, s.height + p, f"{s.height:.0f}", offset=16)
    front.dim_v(s.width + p + 22, p, s.tweeter_center_y + p, f"Y tweeter {s.tweeter_center_y:.0f}", offset=14)
    front.dim_v(s.width + p + 22, s.tweeter_center_y + p, s.woofer_center_y + p, f"Y woofer {s.woofer_center_y:.0f}", offset=14)
    front.leader(cx + p, s.tweeter_center_y + p, f'Furo tweeter \u00d8{s.tweeter_cutout:.0f}')
    if s.tweeter_recess_depth > 0:
        front.leader(cx + p + 18, s.tweeter_center_y + p - 10, f'Rebaixo \u00d8{s.tweeter_recess_diameter:.0f} ({s.tweeter_recess_depth:.0f} mm)', direction="right")
    front.leader(cx + p, s.woofer_center_y + p, f'Furo woofer \u00d8{s.woofer_cutout:.0f}')
    front.leader(cx + p + 18, s.woofer_center_y + p - 10, f'Rebaixo \u00d8{s.woofer_recess_diameter:.0f} ({s.woofer_recess_depth:.0f} mm)', direction="right")
    if s.corner_radius > 0:
        front.dim_r(p + 2, p + s.corner_radius + 2, s.corner_radius, f"R{s.corner_radius:.0f}")
    front.note(
        cx + p,
        s.tweeter_center_y + p - s.tweeter_cutout / 2 - 12,
        'Tweeter \u00d8 1"',
        text_anchor="middle",
    )
    front.note(
        cx + p,
        s.woofer_center_y + p - s.woofer_cutout / 2 - 14,
        f'Woofer 6" ({DRIVERS[sat_driver_key].name})',
        text_anchor="middle",
    )
    # Corte A-A: linha vertical no centro (longitudinal / perfil)
    front.cutting_plane_line(cx + p, p, cx + p, s.height + p, "A", "A", arrow_side_a="right", arrow_side_b="right")
    # Corte B-B: linha horizontal no 1/3 inferior (atravessa a travessa inferior)
    bb_y = s.height - int(s.internal_height / 3)
    front.cutting_plane_line(p, bb_y + p, s.width + p, bb_y + p, "B", "B")
    front.note(5, s.height + p + 34, "Cortes A-A, B-B e C-C: ver SAT-003", font_size=FONTS.note, fill="#666")
    front.note(5, s.height + p + 52, "Usinagem frente: ver SAT-004", font_size=FONTS.note, fill="#666")
    front.note(5, s.height + p + 70, "Travessa: ver SAT-005", font_size=FONTS.note, fill="#666")
    front.note(5, s.height + p + 88, f"MDF {s.panel:.0f} mm | frente dupla {s.front:.0f} mm | raio {s.corner_radius:.0f} mm", font_size=FONTS.note, fill="#666")

    top = OrthoView("Vista Superior", s.depth + 40, s.width + 40)
    top.rect(p, p, s.depth, s.width, fill="#fafafa", stroke="#000", stroke_width=1.0)
    top.centerline(s.depth / 2 + p, p, s.depth / 2 + p, s.width + p)
    top.dim_h(p, s.depth + p, s.width + p, f"{s.depth:.0f}", offset=14)
    # Corte C-C: plano frontal paralelo à frente, na espessura da frente (plano dos transdutores)
    top.cutting_plane_line(p + s.front, p, p + s.front, s.width + p, "C", "C", arrow_side_a="right", arrow_side_b="right")
    top.note(p + s.front + 8, p - 4, "Frente", font_size=FONTS.note, fill="#666", font_style="italic")

    side = OrthoView("Vista Lateral Esquerda", s.depth + 40, s.height + 40)
    side.rect(p, p, s.depth, s.height, fill="#fafafa", stroke="#000", stroke_width=1.0)
    side.centerline(s.depth / 2 + p, p, s.depth / 2 + p, s.height + p)
    side.dim_v(p, p, s.height + p, f"{s.height:.0f}", offset=14)

    rear = OrthoView("Vista Traseira", s.width + 40, s.height + 40)
    rear.rect(p, p, s.width, s.height, rx=s.corner_radius, fill="#fafafa", stroke="#000", stroke_width=1.0)
    rear.centerline(s.width / 2 + p, p, s.width / 2 + p, s.height + p)
    thd = s.terminal_hole_diameter / 2
    rear.circle(s.width / 2 + p, p + s.height - 70, thd, fill="#fff", stroke="#000", stroke_width=0.4)
    rear.note(s.width / 2 + p, p + s.height - 70 - thd - 10, f"Borne \u00d8{s.terminal_hole_diameter:.0f}", text_anchor="middle")

    return {"front": front, "top": top, "side": side, "rear": rear}


def generate_subwoofer_orthographic(spec=None) -> dict[str, OrthoView]:
    from config.master_spec import SubwooferSpec

    s = spec if spec is not None else SubwooferSpec()
    p = 8
    lx = s.driver_left_x + p
    rx = s.driver_right_x + p
    cy = s.driver_center_y + p

    front = OrthoView("Vista Frontal", s.width + 70, s.height + 165)
    front.rect(p, p, s.width, s.height, rx=s.corner_radius, fill="#fafafa", stroke="#000", stroke_width=1.0)
    front.centerline(s.width / 2 + p, p, s.width / 2 + p, s.height + p)
    front.centerline(s.driver_left_x + p, p, s.driver_left_x + p, s.height + p)
    front.centerline(s.driver_right_x + p, p, s.driver_right_x + p, s.height + p)
    front.centerline(p, cy, s.width + p, cy)
    front.circle(lx, cy, s.driver_cutout / 2, fill="none", stroke="#000", stroke_width=0.5)
    front.circle(rx, cy, s.driver_cutout / 2, fill="none", stroke="#000", stroke_width=0.5)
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

    front.dim_h(p, s.width + p, s.height + p, f"{s.width:.0f}", offset=20)
    front.dim_v(p, p, s.height + p, f"{s.height:.0f}", offset=16)
    front.dim_h(p, lx, s.height + p + 30, f"X A {s.driver_left_x:.0f}", offset=22)
    front.dim_h(lx, rx, s.height + p + 52, f"CC {s.driver_center_cc:.0f}", offset=22)
    front.dim_v(s.width + p + 22, p, cy, f"Y {s.driver_center_y:.0f}", offset=14)
    front.note(lx, cy - s.driver_cutout / 2 - 14, 'Sub A 10"', text_anchor="middle")
    front.note(rx, cy - s.driver_cutout / 2 - 14, 'Sub B 10"', text_anchor="middle")
    front.leader(lx, cy - 14, f'Furo \u00d8{s.driver_cutout:.0f}')
    front.leader(rx, cy - 14, f'Furo \u00d8{s.driver_cutout:.0f}')
    front.leader(lx + 22, cy - 26, f'Rebaixo \u00d8{s.driver_recess_diameter:.0f} x {s.driver_recess_depth:.0f} mm', direction="right")
    front.leader(rx + 22, cy - 26, f'Rebaixo \u00d8{s.driver_recess_diameter:.0f} x {s.driver_recess_depth:.0f} mm', direction="right")
    front.dim_r(p + 3, p + 5, s.corner_radius, f"R{s.corner_radius:.0f}")
    front.note(
        s.width / 2 + p,
        s.height + p + 86,
        "Larg util por câmara: {:.0f} mm".format(s.chamber_width),
        text_anchor="middle",
        font_size=FONTS.note,
        fill="#666",
    )
    # Corte A-A: linha vertical no centro do driver esquerdo (longitudinal)
    front.cutting_plane_line(s.driver_left_x + p, p, s.driver_left_x + p, s.height + p, "A", "A", arrow_side_a="right", arrow_side_b="right")
    # Corte B-B: linha horizontal no centro dos drivers
    front.cutting_plane_line(p, cy, s.width + p, cy, "B", "B")
    front.note(5, s.height + p + 112, "Cortes A-A, B-B e C-C: ver SUB-003", font_size=FONTS.note, fill="#666")
    front.note(5, s.height + p + 130, "Usinagem frente: ver SUB-004", font_size=FONTS.note, fill="#666")
    front.note(5, s.height + p + 148, "Travessas: ver SUB-005", font_size=FONTS.note, fill="#666")
    front.note(5, s.height + p + 166, f"MDF {s.panel:.0f} mm | frente dupla {s.front:.0f} mm | divisória {s.divider:.0f} mm", font_size=FONTS.note, fill="#666")

    top = OrthoView("Vista Superior", s.depth + 40, s.width + 40)
    top.rect(p, p, s.depth, s.width, fill="#fafafa", stroke="#000", stroke_width=1.0)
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
    top.dim_h(p, s.depth + p, s.width + p, f"{s.depth:.0f}", offset=18)
    top.note(p + 2, p - 4, "Frente", font_size=FONTS.note, fill="#666", font_style="italic")
    # Corte C-C: plano frontal paralelo à frente, na espessura da frente (plano dos transdutores)
    top.cutting_plane_line(p + s.front, p, p + s.front, s.width + p, "C", "C", arrow_side_a="right", arrow_side_b="right")

    side = OrthoView("Vista Lateral Direita", s.depth + 40, s.height + 40)
    side.rect(p, p, s.depth, s.height, fill="#fafafa", stroke="#000", stroke_width=1.0)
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
    rear.rect(p, p, s.width, s.height, rx=s.corner_radius, fill="#fafafa", stroke="#000", stroke_width=1.0)
    rear.centerline(s.width / 2 + p, p, s.width / 2 + p, s.height + p)
    thd = s.terminal_hole_diameter / 2
    by = p + s.height - 70
    if s.num_drivers == 1:
        bx = p + s.width / 2
        rear.circle(bx, by, thd, fill="#fff", stroke="#000", stroke_width=0.4)
        rear.note(bx, by - thd - 10, f"Borne \u00d8{s.terminal_hole_diameter:.0f}", text_anchor="middle")
    else:
        bx1 = p + s.chamber_width / 2
        bx2 = p + s.width - s.chamber_width / 2
        rear.circle(bx1, by, thd, fill="#fff", stroke="#000", stroke_width=0.4)
        rear.circle(bx2, by, thd, fill="#fff", stroke="#000", stroke_width=0.4)
        rear.note(bx1, by - thd - 10, f"Borne A \u00d8{s.terminal_hole_diameter:.0f}", text_anchor="middle")
        rear.note(bx2, by - thd - 10, f"Borne B \u00d8{s.terminal_hole_diameter:.0f}", text_anchor="middle")

    return {"front": front, "top": top, "side": side, "rear": rear}


def generate_center_orthographic(spec=None, center_driver_key="BOMBER6-100-4") -> dict[str, OrthoView]:
    from models.center import CenterSpec
    s = spec if spec is not None else CenterSpec()
    p = 8

    front = OrthoView("Vista Frontal", s.width + 60, s.height + 90)
    front.rect(p, p, s.width, s.height, rx=s.corner_radius, fill="#fafafa", stroke="#000", stroke_width=1.0)
    front.centerline(s.width / 2 + p, p, s.width / 2 + p, s.height + p)
    front.centerline(p, s.transducer_center_y + p, s.width + p, s.transducer_center_y + p)

    # Woofers at transducer_center_y (vertical center)
    for x in s.woofer_center_xs:
        front.circle(x + p, s.transducer_center_y + p, s.woofer_cutout / 2, fill="none", stroke="#000", stroke_width=0.5)
        front.circle(x + p, s.transducer_center_y + p, s.woofer_recess_diameter / 2, fill="none", stroke="#666", stroke_width=0.3, stroke_dasharray="4,2")
        front.note(x + p, s.transducer_center_y + p - s.woofer_cutout / 2 - 10, s.woofer_label, text_anchor="middle")

    # Tweeter at transducer_center_y (vertical center)
    front.circle(s.tweeter_center_x + p, s.transducer_center_y + p, s.tweeter_cutout / 2, fill="none", stroke="#000", stroke_width=0.5)
    if s.tweeter_recess_depth > 0:
        front.circle(s.tweeter_center_x + p, s.transducer_center_y + p, s.tweeter_recess_diameter / 2, fill="none", stroke="#666", stroke_width=0.3, stroke_dasharray="4,2")
    front.note(s.tweeter_center_x + p, s.transducer_center_y + p - s.tweeter_cutout / 2 - 10, 'Tweeter 1"', text_anchor="middle")

    for x in s.woofer_center_xs:
        front.leader(x + p, s.transducer_center_y + p - 12, f'Furo woofer \u00d8{s.woofer_cutout:.0f}')
        front.leader(x + p + 18, s.transducer_center_y + p - 22, f'Rebaixo \u00d8{s.woofer_recess_diameter:.0f} ({s.woofer_recess_depth:.0f} mm)', direction="right")
    front.leader(s.tweeter_center_x + p, s.transducer_center_y + p - 12, f'Furo tweeter \u00d8{s.tweeter_cutout:.0f}')
    if s.tweeter_recess_depth > 0:
        front.leader(s.tweeter_center_x + p + 18, s.transducer_center_y + p - 22, f'Rebaixo \u00d8{s.tweeter_recess_diameter:.0f} ({s.tweeter_recess_depth:.0f} mm)', direction="right")

    front.dim_h(p, s.width + p, s.height + p, f"{s.width:.0f}", offset=26)
    front.dim_v(p, p, s.height + p, f"{s.height:.0f}", offset=16)
    front.dim_h(p, s.woofer_center_x + p, s.height + p + 14, f"Woofer X {s.woofer_center_x:.0f}", offset=14)
    front.dim_h(s.woofer_center_x + p, s.tweeter_center_x + p, s.height + p + 26, f"CC {s.tweeter_center_x - s.woofer_center_x:.0f}", offset=14)
    if s.layout == "mtm":
        front.dim_h(s.woofer_center_x + p, s.woofer_center_x2 + p, s.height + p + 38, f"2x CC {s.woofer_center_x2 - s.woofer_center_x:.0f}", offset=14)
    if s.corner_radius > 0:
        front.dim_r(p + 2, p + s.corner_radius + 2, s.corner_radius, f"R{s.corner_radius:.0f}")
    # Cutting planes
    front.cutting_plane_line(s.width / 2 + p, p, s.width / 2 + p, s.height + p, "A", "A", arrow_side_a="right", arrow_side_b="right")
    front.cutting_plane_line(p, s.transducer_center_y + p, s.width + p, s.transducer_center_y + p, "B", "B")
    front.note(5, s.height + p + 34, "Cortes A-A, B-B e C-C: ver CEN-003", font_size=FONTS.note, fill="#666")
    front.note(5, s.height + p + 52, "Usinagem frente: ver CEN-004", font_size=FONTS.note, fill="#666")

    top = OrthoView("Vista Superior", s.depth + 40, s.width + 40)
    top.rect(p, p, s.depth, s.width, fill="#fafafa", stroke="#000", stroke_width=1.0)
    top.centerline(s.depth / 2 + p, p, s.depth / 2 + p, s.width + p)
    top.dim_h(p, s.depth + p, s.width + p, f"{s.depth:.0f}", offset=14)
    # Corte C-C: plano frontal paralelo à frente, na espessura da frente (plano dos transdutores)
    top.cutting_plane_line(p + s.front, p, p + s.front, s.width + p, "C", "C", arrow_side_a="right", arrow_side_b="right")
    top.note(p + s.front + 8, p - 4, "Frente", font_size=FONTS.note, fill="#666", font_style="italic")

    side = OrthoView("Vista Lateral Esquerda", s.depth + 40, s.height + 40)
    side.rect(p, p, s.depth, s.height, fill="#fafafa", stroke="#000", stroke_width=1.0)
    side.centerline(s.depth / 2 + p, p, s.depth / 2 + p, s.height + p)
    side.dim_v(p, p, s.height + p, f"{s.height:.0f}", offset=14)

    rear = OrthoView("Vista Traseira", s.width + 40, s.height + 40)
    rear.rect(p, p, s.width, s.height, rx=s.corner_radius, fill="#fafafa", stroke="#000", stroke_width=1.0)
    rear.centerline(s.width / 2 + p, p, s.width / 2 + p, s.height + p)
    thd = s.terminal_hole_diameter / 2
    rear.circle(s.width / 2 + p, p + s.height - 70, thd, fill="#fff", stroke="#000", stroke_width=0.4)
    rear.note(s.width / 2 + p, p + s.height - 70 - thd - 10, f"Borne \u00d8{s.terminal_hole_diameter:.0f}", text_anchor="middle")

    return {"front": front, "top": top, "side": side, "rear": rear}
