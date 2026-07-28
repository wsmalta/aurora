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
        self.elements.append(DrawingElement("text", {"x": x, "y": y, "text": text, **kw}))

    def line(self, x1, y1, x2, y2, **kw):
        self.elements.append(DrawingElement("line", {"x1": x1, "y1": y1, "x2": x2, "y2": y2, **kw}))

    def circle(self, cx, cy, r, **kw):
        self.elements.append(DrawingElement("circle", {"cx": cx, "cy": cy, "r": r, **kw}))

    def balloon(self, part_cx, part_cy, bx, by, num):
        self.line(part_cx, part_cy, bx, by, stroke="#000", stroke_width=0.3)
        self.circle(bx, by, 7, fill=_CIRCLE_FILL, stroke="#000", stroke_width=0.5)
        self.text(bx, by + 2.5, str(num), font_size=FONTS.balloon, text_anchor="middle", font_weight="bold", fill="#000")


def _part_label(view, cx, y, text, font_size=None):
    view.text(cx, y, text, font_size=font_size or FONTS.annotation, text_anchor="middle", fill="#333")


def generate_satellite_exploded(spec=None) -> ExplodedView:
    from config.master_spec import SatelliteSpec

    s = spec if spec is not None else SatelliteSpec()
    ev = ExplodedView("Vista Explodida — Satélite", 480, 820)
    cx = 240
    half_w = s.width / 2
    lx = cx - half_w - 4 - _MDF
    rx = cx + half_w + 4

    y = 15
    ev.rect(cx - half_w, y, s.width, _MDF, fill="#e8dcc8", stroke="#000", stroke_width=0.5)
    _part_label(ev, cx, y + _MDF + 10, "TOPO", FONTS.part_label)
    ev.balloon(cx, y + _MDF / 2, cx + half_w + 30, y + 45, 1)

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
    ev.balloon(cx, y + 15, cx - 80, y - 10, 4)
    ev.balloon(cx, tweeter_y, cx + half_w + 35, tweeter_y - 20, 3)
    ev.balloon(cx, woofer_y, cx + half_w + 35, woofer_y - 30, 2)

    y_br = y + s.height + 24
    bw = s.brace_height
    bh = _MDF
    ev.rect(cx - bw / 2, y_br, bw, bh, fill="#c8b898", stroke="#000", stroke_width=0.5)
    _part_label(ev, cx, y_br + bh + 8, "TRAVESSA", FONTS.note)
    ev.balloon(cx, y_br + bh / 2, cx + bw / 2 + 30, y_br + 30, 7)

    y_fu = y_br + bh + 22
    ev.rect(cx - half_w, y_fu, s.width, _MDF, fill="#ddd0b8", stroke="#000", stroke_width=0.5)
    _part_label(ev, cx, y_fu + _MDF + 10, "FUNDO", FONTS.part_label)
    ev.balloon(cx, y_fu + _MDF / 2, cx + half_w + 30, y_fu + 45, 9)

    y_ba = y_fu + 42
    ev.rect(cx - half_w, y_ba, s.width, _MDF, fill="#e8dcc8", stroke="#000", stroke_width=0.5)
    _part_label(ev, cx, y_ba + _MDF + 10, "BASE", FONTS.part_label)
    ev.balloon(cx, y_ba + _MDF / 2, cx + half_w + 30, y_ba + 45, 8)

    legend_y = y_ba + 55
    ev.text(15, legend_y, "ORDEM DE MONTAGEM:", font_size=FONTS.legend, font_weight="bold")
    for i, step in enumerate([
        "1 (ID 8): Base + laterais (5,6) + travessa (7)",
        "2 (ID 1): Topo",
        "3 (ID 9): Fundo",
        "4 (ID 4): Frente dupla (pré-usinada)",
        "5: Acabamento (lixar, selar, pintar)",
        "6: Borne + crossover + manta",
        "7 (ID 2,3): Woofer + tweeter",
    ]):
        ev.text(15, legend_y + 14 + i * 11, step, font_size=FONTS.legend, fill="#555")

    return ev


def generate_subwoofer_exploded(spec=None) -> ExplodedView:
    from config.master_spec import SubwooferSpec

    s = spec if spec is not None else SubwooferSpec()
    ev = ExplodedView("Vista Explodida — Subwoofer", 700, 920)
    cx = 350
    half_w = s.width / 2
    chamber_ac = cx - s.chamber_width / 2 - s.divider / 2
    chamber_bc = cx + s.chamber_width / 2 + s.divider / 2
    lx = cx - half_w - 4 - _MDF
    rx = cx + half_w + 4

    y = 15
    ev.rect(cx - half_w, y, s.width, _MDF, fill="#e8dcc8", stroke="#000", stroke_width=0.5)
    _part_label(ev, cx, y + _MDF + 10, "TOPO", FONTS.part_label)
    ev.balloon(cx, y + _MDF / 2, cx + half_w + 40, y + 45, 1)

    y = 50
    ev.rect(lx, y, _MDF, s.height, fill="#e0d0b0", stroke="#000", stroke_width=0.5)
    ev.text(lx + _MDF / 2, y + 25, "LAT", font_size=FONTS.note_tiny, text_anchor="middle")
    ev.text(lx + _MDF / 2, y + 33, "ESQ", font_size=FONTS.note_tiny, text_anchor="middle")
    ev.rect(rx, y, _MDF, s.height, fill="#e0d0b0", stroke="#000", stroke_width=0.5)
    ev.text(rx + _MDF / 2, y + 25, "LAT", font_size=FONTS.note_tiny, text_anchor="middle")
    ev.text(rx + _MDF / 2, y + 33, "DIR", font_size=FONTS.note_tiny, text_anchor="middle")

    driver_y = y + 210
    ev.rect(cx - half_w, y, s.width, s.height, fill="#d8c8a8", stroke="#000", stroke_width=0.5)
    ev.circle(chamber_ac, driver_y, s.driver_cutout / 2, fill=_CIRCLE_FILL, stroke="#000", stroke_width=0.4)
    ev.text(chamber_ac, driver_y + 3, 'SUB A 10"', font_size=FONTS.driver_label, text_anchor="middle")
    ev.circle(chamber_bc, driver_y, s.driver_cutout / 2, fill=_CIRCLE_FILL, stroke="#000", stroke_width=0.4)
    ev.text(chamber_bc, driver_y + 3, 'SUB B 10"', font_size=FONTS.driver_label, text_anchor="middle")
    _part_label(ev, cx, y + s.height + 10, "FRENTE DUPLA ({:.0f} mm)".format(s.front))

    ev.balloon(lx + _MDF / 2, y + 30, lx - 12, y - 10, 5)
    ev.balloon(rx + _MDF / 2, y + 30, rx + _MDF + 12, y - 10, 6)
    ev.balloon(cx, y + 15, cx - 50, y - 10, 3)
    ev.balloon(chamber_ac, driver_y, chamber_ac - 50, driver_y + 40, 7)
    ev.balloon(chamber_bc, driver_y, chamber_bc + 50, driver_y + 40, 8)

    y_d = y + s.height + 25
    dh = 200
    ev.rect(cx - s.divider / 2, y_d, s.divider, dh, fill="#c0b090", stroke="#000", stroke_width=0.5)
    ev.text(cx, y_d + 20, "DIV", font_size=FONTS.driver_label, text_anchor="middle")
    ev.text(cx, y_d + 28, "36", font_size=FONTS.driver_label, text_anchor="middle")
    ev.text(cx, y_d + dh - 10, "ALT 420 mm", font_size=FONTS.note_tiny, text_anchor="middle", fill="#555")
    ev.balloon(cx, y_d + dh / 2, cx + 50, y_d + dh / 2 + 45, 4)

    y_tr = y_d + dh + 15
    tr_h = _MDF
    ev.rect(chamber_ac - s.chamber_width / 2, y_tr, s.chamber_width, tr_h, fill="#c8b898", stroke="#000", stroke_width=0.5)
    _part_label(ev, chamber_ac, y_tr + tr_h + 8, "TRAV 1 (A)", FONTS.driver_label)
    ev.rect(chamber_bc - s.chamber_width / 2, y_tr, s.chamber_width, tr_h, fill="#c8b898", stroke="#000", stroke_width=0.5)
    _part_label(ev, chamber_bc, y_tr + tr_h + 8, "TRAV 1 (B)", FONTS.driver_label)
    ev.balloon(chamber_ac, y_tr + tr_h / 2, chamber_ac - 35, y_tr + 30, 2)

    y_tr2 = y_tr + tr_h + 12
    ev.rect(chamber_ac - s.chamber_width / 2, y_tr2, s.chamber_width, tr_h, fill="#c8b898", stroke="#000", stroke_width=0.5)
    _part_label(ev, chamber_ac, y_tr2 + tr_h + 8, "TRAV 2 (A)", FONTS.driver_label)
    ev.rect(chamber_bc - s.chamber_width / 2, y_tr2, s.chamber_width, tr_h, fill="#c8b898", stroke="#000", stroke_width=0.5)
    _part_label(ev, chamber_bc, y_tr2 + tr_h + 8, "TRAV 2 (B)", FONTS.driver_label)

    y_fu = y_tr2 + tr_h + 20
    ev.rect(cx - half_w, y_fu, s.width, _MDF, fill="#ddd0b8", stroke="#000", stroke_width=0.5)
    _part_label(ev, cx, y_fu + _MDF + 10, "FUNDO", FONTS.part_label)
    ev.balloon(cx, y_fu + _MDF / 2, cx + half_w + 40, y_fu + 45, 10)

    y_ba = y_fu + 42
    ev.rect(cx - half_w, y_ba, s.width, _MDF, fill="#e8dcc8", stroke="#000", stroke_width=0.5)
    _part_label(ev, cx, y_ba + _MDF + 10, "BASE", FONTS.part_label)
    ev.balloon(cx, y_ba + _MDF / 2, cx + half_w + 40, y_ba + 45, 9)

    legend_y = y_ba + 55
    ev.text(20, legend_y, "ORDEM DE MONTAGEM:", font_size=FONTS.legend, font_weight="bold")
    for i, step in enumerate([
        "1 (ID 9): Base + laterais (5,6) + divisória (4)",
        "2 (ID 1): Topo",
        "3 (ID 10): Fundo",
        "4 (ID 2): Travessas (4x) pela abertura frontal",
        "5 (ID 3): Frente dupla (pré-usinada)",
        "6: Acabamento (lixar, selar, pintar)",
        "7: Bornes + cabos + manta",
        "8 (ID 7,8): Subwoofers (SUB A e SUB B)",
    ]):
        ev.text(20, legend_y + 14 + i * 11, step, font_size=FONTS.legend, fill="#555")

    return ev
