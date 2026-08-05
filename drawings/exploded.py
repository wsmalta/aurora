from dataclasses import dataclass, field
from drawings.orthographic import DrawingElement
from exporters.output_config import _SVG_FONTS as FONTS

_CIRCLE_FILL = "#f5e6a3"
_MDF = 18


@dataclass
class ExplodedView:
    name: str
    width: float
    height: float
    elements: list[DrawingElement] = field(default_factory=list)

    def rect(self, x, y, w, h, **kw):
        self.elements.append(
            DrawingElement("rect", {"x": x, "y": y, "width": w, "height": h, **kw})
        )

    def text(self, x, y, text, **kw):
        if "data_text_id" not in kw:
            safe_id = "".join(c if c.isalnum() else "_" for c in str(text)).lower()[:30]
            kw["data_text_id"] = f"txt_{safe_id}"
        self.elements.append(DrawingElement("text", {"x": x, "y": y, "text": text, **kw}))

    def line(self, x1, y1, x2, y2, **kw):
        self.elements.append(DrawingElement("line", {"x1": x1, "y1": y1, "x2": x2, "y2": y2, **kw}))

    def circle(self, cx, cy, r, **kw):
        self.elements.append(DrawingElement("circle", {"cx": cx, "cy": cy, "r": r, **kw}))

    def balloon(self, part_cx, part_cy, bx, by, num, leader=True):
        if leader:
            self.line(part_cx, part_cy, bx, by, stroke="#000", stroke_width=0.3)
            cx, cy = bx, by
        else:
            cx, cy = part_cx, part_cy
        self.circle(cx, cy, 7, fill=_CIRCLE_FILL, stroke="#000", stroke_width=0.5)
        self.text(cx, cy + 2.5, str(num), font_size=FONTS.balloon, text_anchor="middle", font_weight="bold", fill="#000")

    def assembly_arrow(self, x, y, label: str, direction: str = "down"):
        """Seta direcional de montagem (como nos manuais JBL/Klipsch)."""
        color = "#1a5276"
        if direction == "down":
            self.line(x, y, x, y + 10, stroke=color, stroke_width=0.6)
            self.line(x, y, x - 3.5, y + 5, stroke=color, stroke_width=0.6)
            self.line(x, y, x + 3.5, y + 5, stroke=color, stroke_width=0.6)
            self.text(x, y - 4, label, font_size=FONTS.note_small, fill=color, text_anchor="middle", font_weight="bold", font_family="Courier New")
        else:  # up
            self.line(x, y, x, y - 10, stroke=color, stroke_width=0.6)
            self.line(x, y, x - 3.5, y - 5, stroke=color, stroke_width=0.6)
            self.line(x, y, x + 3.5, y - 5, stroke=color, stroke_width=0.6)
            self.text(x, y + 9, label, font_size=FONTS.note_small, fill=color, text_anchor="middle", font_weight="bold", font_family="Courier New")


def _part_label(view, cx, y, text, font_size=None):
    view.text(cx, y, text, font_size=font_size or FONTS.annotation, text_anchor="middle", fill="#333")


def generate_satellite_exploded(spec=None) -> ExplodedView:
    from config.master_spec import SatelliteSpec

    s = spec if spec is not None else SatelliteSpec()
    global _MDF
    _MDF = float(s.panel)
    ev = ExplodedView("Vista Explodida — Satélite", 480, 820)
    cx = 240
    half_w = s.width / 2
    lx = cx - half_w - 4 - _MDF
    rx = cx + half_w + 4

    y = 15
    ev.rect(cx - half_w, y, s.width, _MDF, fill="#e8dcc8", stroke="#000", stroke_width=0.5)
    _part_label(ev, cx, y + _MDF + 10, "TOPO", FONTS.part_label)
    ev.balloon(cx, y + _MDF / 2, cx, y + _MDF / 2, 1, leader=False)

    y = 50
    ev.rect(lx, y, _MDF, s.height, fill="#e0d0b0", stroke="#000", stroke_width=0.5)
    ev.text(lx + _MDF / 2, y + 25, "LAT", font_size=FONTS.note_tiny, text_anchor="middle")
    ev.text(lx + _MDF / 2, y + 33, "ESQ", font_size=FONTS.note_tiny, text_anchor="middle")
    ev.rect(rx, y, _MDF, s.height, fill="#e0d0b0", stroke="#000", stroke_width=0.5)
    ev.text(rx + _MDF / 2, y + 25, "LAT", font_size=FONTS.note_tiny, text_anchor="middle")
    ev.text(rx + _MDF / 2, y + 33, "DIR", font_size=FONTS.note_tiny, text_anchor="middle")

    ev.rect(cx - half_w, y, s.width, s.height, fill="#d8c8a8", stroke="#000", stroke_width=0.5)
    tweeter_y = y + 85
    woofer_y = y + 225
    ev.circle(cx, woofer_y, s.woofer_cutout / 2, fill=_CIRCLE_FILL, stroke="#000", stroke_width=0.4)
    ev.text(cx, woofer_y + 3, 'W 6"', font_size=FONTS.driver_label, text_anchor="middle")
    ev.circle(cx, tweeter_y, s.tweeter_cutout / 2, fill=_CIRCLE_FILL, stroke="#000", stroke_width=0.4)
    ev.text(cx, tweeter_y + 3, 'T 1"', font_size=FONTS.driver_label, text_anchor="middle")
    _part_label(ev, cx, y + s.height + 10, "FRENTE DUPLA ({:.0f} mm)".format(s.front))

    ev.balloon(lx + _MDF / 2, y + 30, lx - 12, y - 10, 5)
    ev.balloon(rx + _MDF / 2, y + 30, rx + _MDF + 12, y - 10, 6)
    ev.balloon(cx, y + 15, cx, y + 15, 4, leader=False)
    ev.balloon(cx, tweeter_y, cx + half_w + 35, tweeter_y - 20, 3)
    ev.balloon(cx, woofer_y, cx + half_w + 35, woofer_y - 30, 2)

    # Setas direcionais de montagem
    ev.assembly_arrow(cx, y + 2, "TOPO", "up")
    ev.assembly_arrow(cx, y + s.height + 12, "FRENTE", "down")

    y_br = y + s.height + 24
    has_brace = (
        s.brace_height > 0
        and getattr(s, "brace_type", "horizontal") != "none"
        and (getattr(s, "brace_quantity", 1) or 1) > 0
    )
    if has_brace:
        bw = s.brace_height
        bh = _MDF
        ev.rect(cx - bw / 2, y_br, bw, bh, fill="#c8b898", stroke="#000", stroke_width=0.5)
        _part_label(ev, cx, y_br + bh + 8, "TRAVESSA", FONTS.note)
        ev.balloon(cx, y_br + bh / 2, cx, y_br + bh / 2, 7, leader=False)
        y_fu = y_br + bh + 22
    else:
        y_fu = y_br + 4
    ev.rect(cx - half_w, y_fu, s.width, _MDF, fill="#ddd0b8", stroke="#000", stroke_width=0.5)
    _part_label(ev, cx, y_fu + _MDF + 10, "FUNDO", FONTS.part_label)
    ev.balloon(cx, y_fu + _MDF / 2, cx, y_fu + _MDF / 2, 9, leader=False)
    ev.assembly_arrow(cx, y_fu + 4, "FUNDO", "up")

    y_ba = y_fu + 42
    ev.rect(cx - half_w, y_ba, s.width, _MDF, fill="#e8dcc8", stroke="#000", stroke_width=0.5)
    _part_label(ev, cx, y_ba + _MDF + 10, "BASE", FONTS.part_label)
    ev.balloon(cx, y_ba + _MDF / 2, cx, y_ba + _MDF / 2, 8, leader=False)

    legend_y = y_ba + 55
    ev.text(15, legend_y, "ORDEM DE MONTAGEM:", font_size=FONTS.legend, font_weight="bold")
    if has_brace:
        steps = [
            "1 (ID 8): Base + laterais (5,6) + travessa (7)",
            "2 (ID 1): Topo",
            "3 (ID 9): Fundo",
            "4 (ID 4): Frente dupla (pré-usinada)",
            "5: Acabamento (lixar, selar, pintar)",
            "6: Borne + crossover + manta",
            "7 (ID 2,3): Woofer + tweeter",
        ]
    else:
        steps = [
            "1 (ID 8): Base + laterais (5,6)",
            "2 (ID 1): Topo",
            "3 (ID 9): Fundo",
            "4 (ID 4): Frente dupla (pré-usinada)",
            "5: Acabamento (lixar, selar, pintar)",
            "6: Borne + crossover + manta",
            "7 (ID 2,3): Woofer + tweeter",
        ]
    for i, step in enumerate(steps):
        ev.text(15, legend_y + 14 + i * 11, step, font_size=FONTS.legend, fill="#555")

    return ev


def generate_subwoofer_exploded(spec=None) -> ExplodedView:
    from config.master_spec import SubwooferSpec

    s = spec if spec is not None else SubwooferSpec()
    global _MDF
    _MDF = float(s.panel)
    ev = ExplodedView("Vista Explodida — Subwoofer", 700, 920)
    has_brace = (
        getattr(s, "brace_type", "horizontal") != "none"
        and (getattr(s, "brace_quantity", 1) or 1) > 0
    )
    rows_per_ch = max(0, -(-s.brace_quantity // 2)) if has_brace else 0
    cx = 350
    half_w = s.width / 2
    chamber_ac = cx - s.chamber_width / 2 - (s.divider / 2 if s.has_divider else 0)
    chamber_bc = cx + s.chamber_width / 2 + (s.divider / 2 if s.has_divider else 0)
    lx = cx - half_w - 4 - _MDF
    rx = cx + half_w + 4

    y = 15
    ev.rect(cx - half_w, y, s.width, _MDF, fill="#e8dcc8", stroke="#000", stroke_width=0.5)
    _part_label(ev, cx, y + _MDF + 10, "TOPO", FONTS.part_label)
    ev.balloon(cx, y + _MDF / 2, cx, y + _MDF / 2, 1, leader=False)

    y = 50
    ev.rect(lx, y, _MDF, s.height, fill="#e0d0b0", stroke="#000", stroke_width=0.5)
    ev.text(lx + _MDF / 2, y + 25, "LAT", font_size=FONTS.note_tiny, text_anchor="middle")
    ev.text(lx + _MDF / 2, y + 33, "ESQ", font_size=FONTS.note_tiny, text_anchor="middle")
    ev.rect(rx, y, _MDF, s.height, fill="#e0d0b0", stroke="#000", stroke_width=0.5)
    ev.text(rx + _MDF / 2, y + 25, "LAT", font_size=FONTS.note_tiny, text_anchor="middle")
    ev.text(rx + _MDF / 2, y + 33, "DIR", font_size=FONTS.note_tiny, text_anchor="middle")

    driver_y = y + 210
    ev.rect(cx - half_w, y, s.width, s.height, fill="#d8c8a8", stroke="#000", stroke_width=0.5)
    if s.num_drivers == 1:
        ev.circle(chamber_ac, driver_y, s.driver_cutout / 2, fill=_CIRCLE_FILL, stroke="#000", stroke_width=0.4)
        ev.text(chamber_ac, driver_y + 3, 'SUB 10"', font_size=FONTS.driver_label, text_anchor="middle")
    else:
        ev.circle(chamber_ac, driver_y, s.driver_cutout / 2, fill=_CIRCLE_FILL, stroke="#000", stroke_width=0.4)
        ev.text(chamber_ac, driver_y + 3, 'SUB A 10"', font_size=FONTS.driver_label, text_anchor="middle")
        ev.circle(chamber_bc, driver_y, s.driver_cutout / 2, fill=_CIRCLE_FILL, stroke="#000", stroke_width=0.4)
        ev.text(chamber_bc, driver_y + 3, 'SUB B 10"', font_size=FONTS.driver_label, text_anchor="middle")
    _part_label(ev, cx, y + s.height + 10, "FRENTE DUPLA ({:.0f} mm)".format(s.front))

    ev.balloon(lx + _MDF / 2, y + 30, lx - 12, y - 10, 5)
    ev.balloon(rx + _MDF / 2, y + 30, rx + _MDF + 12, y - 10, 6)
    ev.balloon(cx, y + 15, cx, y + 15, 3, leader=False)
    if s.num_drivers == 1:
        ev.balloon(chamber_ac, driver_y, chamber_ac - 50, driver_y + 40, 7)
    else:
        ev.balloon(chamber_ac, driver_y, chamber_ac - 50, driver_y + 40, 7)
        ev.balloon(chamber_bc, driver_y, chamber_bc + 50, driver_y + 40, 8)

    y_d = y + s.height + 25
    if s.has_divider:
        dh = 200
        ev.rect(cx - s.divider / 2, y_d, s.divider, dh, fill="#c0b090", stroke="#000", stroke_width=0.5)
        ev.text(cx, y_d + 20, "DIV", font_size=FONTS.driver_label, text_anchor="middle")
        ev.text(cx, y_d + 28, f"{s.divider:.0f}", font_size=FONTS.driver_label, text_anchor="middle")
        ev.text(cx, y_d + dh - 10, f"ALT {s.height:.0f} mm", font_size=FONTS.note_tiny, text_anchor="middle", fill="#555")
        ev.balloon(cx, y_d + dh / 2, cx, y_d + dh / 2, 4, leader=False)
        divider_bottom = y_d + dh
    else:
        dh = 0
        divider_bottom = y_d

    y_tr = divider_bottom + 15
    tr_h = _MDF
    if rows_per_ch:
        for r in range(rows_per_ch):
            yy = y_tr + r * (tr_h + 12)
            suff = str(r + 1)
            if s.num_drivers == 1:
                chambers = [(cx, "")]
            else:
                chambers = ((chamber_ac, "A"), (chamber_bc, "B"))
            for ch_cx, ch_name in chambers:
                ev.rect(ch_cx - s.chamber_width / 2, yy, s.chamber_width, tr_h,
                        fill="#c8b898", stroke="#000", stroke_width=0.5)
                _part_label(ev, ch_cx, yy + tr_h + 8, f"TRAV {suff} ({ch_name})" if ch_name else f"TRAV {suff}", FONTS.driver_label)
            if r == 0:
                ev.balloon(chamber_ac, yy + tr_h / 2, chamber_ac, yy + tr_h / 2, 2, leader=False)
        y_fu = y_tr + rows_per_ch * (tr_h + 12) + 8
    else:
        y_fu = y_tr

    ev.rect(cx - half_w, y_fu, s.width, _MDF, fill="#ddd0b8", stroke="#000", stroke_width=0.5)
    _part_label(ev, cx, y_fu + _MDF + 10, "FUNDO", FONTS.part_label)
    ev.balloon(cx, y_fu + _MDF / 2, cx, y_fu + _MDF / 2, 10, leader=False)

    y_ba = y_fu + 42
    ev.rect(cx - half_w, y_ba, s.width, _MDF, fill="#e8dcc8", stroke="#000", stroke_width=0.5)
    _part_label(ev, cx, y_ba + _MDF + 10, "BASE", FONTS.part_label)
    ev.balloon(cx, y_ba + _MDF / 2, cx, y_ba + _MDF / 2, 9, leader=False)

    legend_y = y_ba + 55
    ev.text(20, legend_y, "ORDEM DE MONTAGEM:", font_size=FONTS.legend, font_weight="bold")
    if rows_per_ch:
        steps = [
            "1 (ID 9): Base + laterais (5,6) + divisória (4)",
            "2 (ID 1): Topo",
            "3 (ID 10): Fundo",
            f"4 (ID 2): Travessas ({s.brace_quantity}x) pela abertura frontal",
            "5 (ID 3): Frente dupla (pré-usinada)",
            "6: Acabamento (lixar, selar, pintar)",
            "7: Bornes + cabos + manta",
            "8 (ID 7,8): Subwoofers (SUB A e SUB B)",
        ]
    else:
        steps = [
            "1 (ID 9): Base + laterais (5,6) + divisória (4)",
            "2 (ID 1): Topo",
            "3 (ID 10): Fundo",
            "4 (ID 3): Frente dupla (pré-usinada)",
            "5: Acabamento (lixar, selar, pintar)",
            "6: Bornes + cabos + manta",
            "7 (ID 7,8): Subwoofers (SUB A e SUB B)",
        ]
    for i, step in enumerate(steps):
        ev.text(20, legend_y + 14 + i * 11, step, font_size=FONTS.legend, fill="#555")

    return ev


def generate_center_exploded(spec=None) -> ExplodedView:
    from models.center import CenterSpec
    s = spec if spec is not None else CenterSpec()
    global _MDF
    _MDF = float(s.panel)
    ev = ExplodedView("Vista Explodida — Canal Central", 480, 350)
    cx = 240
    half_w = s.width / 2
    lx = cx - half_w - 4 - _MDF
    rx = cx + half_w + 4
    y = 15

    ev.rect(cx - half_w, y, s.width, _MDF, fill="#e8dcc8", stroke="#000", stroke_width=0.5)
    _part_label(ev, cx, y + _MDF + 10, "TOPO", FONTS.part_label)
    ev.balloon(cx, y + _MDF / 2, cx, y + _MDF / 2, 1, leader=False)

    y = 50
    ev.rect(lx, y, _MDF, s.height, fill="#e0d0b0", stroke="#000", stroke_width=0.5)
    ev.text(lx + _MDF / 2, y + 25, "LAT ESQ", font_size=FONTS.note_tiny, text_anchor="middle")
    ev.rect(rx, y, _MDF, s.height, fill="#e0d0b0", stroke="#000", stroke_width=0.5)
    ev.text(rx + _MDF / 2, y + 25, "LAT DIR", font_size=FONTS.note_tiny, text_anchor="middle")

    ev.rect(cx - half_w, y, s.width, s.height, fill="#d8c8a8", stroke="#000", stroke_width=0.5)
    t_y = y + s.transducer_center_y
    woofer_tag = 'W 4"' if s.layout == "mtm" else 'W 6.5"'
    for x in s.woofer_center_xs:
        ev.circle(x, t_y, s.woofer_cutout / 2, fill=_CIRCLE_FILL, stroke="#000", stroke_width=0.4)
        ev.text(x, t_y + 3, woofer_tag, font_size=FONTS.driver_label, text_anchor="middle")
    ev.circle(s.tweeter_center_x, t_y, s.tweeter_cutout / 2, fill=_CIRCLE_FILL, stroke="#000", stroke_width=0.4)
    ev.text(s.tweeter_center_x, t_y + 3, 'T 1"', font_size=FONTS.driver_label, text_anchor="middle")
    _part_label(ev, cx, y + s.height + 10, "FRENTE DUPLA ({:.0f} mm)".format(s.front))

    if s.layout == "mtm":
        ev.balloon(lx + _MDF / 2, y + 15, lx - 12, y - 10, 6)
        ev.balloon(rx + _MDF / 2, y + 15, rx + _MDF + 12, y - 10, 7)
        ev.balloon(cx, y + 15, cx, y + 15, 5, leader=False)
        ev.balloon(s.woofer_center_x, t_y, s.woofer_center_x + 50, t_y - 20, 2)
        ev.balloon(s.tweeter_center_x, t_y, s.tweeter_center_x + 50, t_y - 20, 3)
        ev.balloon(s.woofer_center_x2, t_y, s.woofer_center_x2 + 50, t_y - 20, 4)
    else:
        ev.balloon(lx + _MDF / 2, y + 15, lx - 12, y - 10, 5)
        ev.balloon(rx + _MDF / 2, y + 15, rx + _MDF + 12, y - 10, 6)
        ev.balloon(cx, y + 15, cx, y + 15, 4, leader=False)
        ev.balloon(s.woofer_center_x, t_y, s.woofer_center_x + 50, t_y - 20, 2)
        ev.balloon(s.tweeter_center_x, t_y, s.tweeter_center_x + 50, t_y - 20, 3)

    y_fu = y + s.height + 24
    ev.rect(cx - half_w, y_fu, s.width, _MDF, fill="#ddd0b8", stroke="#000", stroke_width=0.5)
    _part_label(ev, cx, y_fu + _MDF + 10, "FUNDO", FONTS.part_label)
    ev.balloon(cx, y_fu + _MDF / 2, cx, y_fu + _MDF / 2, 9, leader=False)

    y_ba = y_fu + 42
    ev.rect(cx - half_w, y_ba, s.width, _MDF, fill="#e8dcc8", stroke="#000", stroke_width=0.5)
    _part_label(ev, cx, y_ba + _MDF + 10, "BASE", FONTS.part_label)
    ev.balloon(cx, y_ba + _MDF / 2, cx, y_ba + _MDF / 2, 8, leader=False)

    legend_y = y_ba + 55
    ev.text(15, legend_y, "ORDEM DE MONTAGEM:", font_size=FONTS.legend, font_weight="bold")
    if s.layout == "mtm":
        legend_steps = [
            "1 (ID 6,7): Laterais + fundo",
            "2 (ID 1): Topo",
            "3 (ID 5): Frente dupla (pre-usinada)",
            "4: Acabamento (lixar, selar, pintar)",
            "5: Borne + manta acustica",
            "6 (ID 2,3,4): 2x Woofer 4\" + tweeter",
        ]
    else:
        legend_steps = [
            "1 (ID 5,6): Laterais + fundo",
            "2 (ID 1): Topo",
            "3 (ID 4): Frente dupla (pre-usinada)",
            "4: Acabamento (lixar, selar, pintar)",
            "5: Borne + manta acustica",
            "6 (ID 2,3): Woofer + tweeter",
        ]
    for i, step in enumerate(legend_steps):
        ev.text(15, legend_y + 14 + i * 11, step, font_size=FONTS.legend, fill="#555")

    return ev
