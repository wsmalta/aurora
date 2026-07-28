from dataclasses import dataclass, field
from drawings.orthographic import DrawingElement
from exporters.output_config import _SVG_FONTS as FONTS
from acoustic.calculator import DRIVERS


@dataclass
class SectionView:
    name: str
    width: float
    height: float
    elements: list[DrawingElement] = field(default_factory=list)

    def translate(self, dx=0, dy=0):
        for el in self.elements:
            if "x" in el.props:
                el.props["x"] += dx
            if "y" in el.props:
                el.props["y"] += dy
            if "cx" in el.props:
                el.props["cx"] += dx
            if "cy" in el.props:
                el.props["cy"] += dy
            if "x1" in el.props:
                el.props["x1"] += dx
            if "x2" in el.props:
                el.props["x2"] += dx
            if "y1" in el.props:
                el.props["y1"] += dy
            if "y2" in el.props:
                el.props["y2"] += dy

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

    def dim_h(self, x1, x2, y, label, offset=12, dim_engine=None):
        min_offset = max(offset, 8 + 8)
        if dim_engine:
            min_offset = dim_engine.fit_offset_h(x1, x2, y, label, base_offset=min_offset, font_size=FONTS.dimension_section)
        y_line = y + min_offset
        self.line(x1, y, x2, y, stroke="#d00", stroke_width=0.3)
        self.line(x1, y, x1, y_line, stroke="#d00", stroke_width=0.3)
        self.line(x2, y, x2, y_line, stroke="#d00", stroke_width=0.3)
        self.line(x1, y_line - 3, x1, y_line + 3, stroke="#d00", stroke_width=0.5)
        self.line(x2, y_line - 3, x2, y_line + 3, stroke="#d00", stroke_width=0.5)
        fs = FONTS.dimension_section
        cx = (x1 + x2) / 2
        cy = y_line - 5
        self.text(cx, cy, label, font_size=fs, fill="#d00", text_anchor="middle", font_family="Courier New")

    def dim_v(self, x, y1, y2, label, offset=12, dim_engine=None):
        min_offset = max(offset, 8 + 8)
        if dim_engine:
            min_offset = dim_engine.fit_offset_v(x, y1, y2, label, base_offset=min_offset, font_size=FONTS.dimension_section)
        x_line = x - min_offset
        self.line(x, y1, x, y2, stroke="#d00", stroke_width=0.3)
        self.line(x, y1, x_line, y1, stroke="#d00", stroke_width=0.3)
        self.line(x, y2, x_line, y2, stroke="#d00", stroke_width=0.3)
        self.line(x_line - 3, y1, x_line + 3, y1, stroke="#d00", stroke_width=0.5)
        self.line(x_line - 3, y2, x_line + 3, y2, stroke="#d00", stroke_width=0.5)
        fs = FONTS.dimension_section
        cx = x_line - 10
        cy = (y1 + y2) / 2 + 3
        self.text(cx, cy, label, font_size=fs, fill="#d00", text_anchor="end", font_family="Courier New")

    def manta_strip(self, x, y, w, h):
        self.rect(x, y, w, h, fill="#f4d03f", stroke="#d4ac0d", stroke_width=0.6)

    def leader(self, x, y, text, direction="right"):
        if direction == "right":
            self.line(x, y, x + 10, y, stroke="#000", stroke_width=0.3)
            self.text(x + 12, y + 3, text, font_size=FONTS.leader, fill="#333", font_family="Courier New")
        else:
            self.line(x, y, x - 10, y, stroke="#000", stroke_width=0.3)
            self.text(
                x - 12,
                y + 3,
                text,
                font_size=FONTS.leader,
                fill="#333",
                text_anchor="end",
                font_family="Courier New",
            )


def generate_satellite_sections(spec=None, sat_driver_key="BOMBER6-100-4") -> dict[str, SectionView]:
    from config.master_spec import SatelliteSpec

    s = spec if spec is not None else SatelliteSpec()

    # ── Corte A-A (Longitudinal) ──────────────────────────────────────────────
    aa = SectionView("Corte A-A (Longitudinal)", s.depth + 60, s.height + 60)

    # Top and bottom panels
    aa.mdf_section(10, 10, s.depth, s.panel)
    aa.mdf_section(10, 10 + s.height - s.panel, s.depth, s.panel)
    # Front panel
    aa.mdf_section(10, 10, s.front, s.height)
    # Back panel
    aa.mdf_section(10 + s.depth - s.panel, 10, s.panel, s.height)

    # Internal volume
    int_x = 10 + s.front
    int_y = 10 + s.panel
    int_w = s.depth - s.front - s.panel
    int_h = s.height - 2 * s.panel
    aa.rect(int_x, int_y, int_w, int_h, fill="#f5f0e8", stroke="#000", stroke_width=0.5)

    # Brace positions (calculated early for manta splitting)
    by1 = int_y + int_h - s.brace_pos_y1
    by2 = int_y + int_h - s.brace_pos_y2

    # Manta poliester (internal perimeter)
    m_h = 7
    m_w = int_w - 4
    for my in [int_y + 5, int_y + int_h - m_h - 5]:
        aa.manta_strip(int_x + 2, my, m_w, m_h)
    # Left/right manta strips split by braces
    _upper = min(by1, by2)
    _lower = max(by1, by2)
    _u_top = _upper - s.panel / 2
    _u_bot = _upper + s.panel / 2
    _l_top = _lower - s.panel / 2
    _l_bot = _lower + s.panel / 2
    for x_pos in [int_x + 2, int_x + int_w - 2 - m_h]:
        _h1 = _u_top - (int_y + 2)
        if _h1 > 0:
            aa.manta_strip(x_pos, int_y + 2, m_h, _h1)
        _h2 = _l_top - _u_bot
        if _h2 > 0:
            aa.manta_strip(x_pos, _u_bot, m_h, _h2)
        _h3 = (int_y + int_h - 2) - _l_bot
        if _h3 > 0:
            aa.manta_strip(x_pos, _l_bot, m_h, _h3)
    aa.leader(int_x + m_w + 4, int_y + 9, "Manta poliester 40 mm")

    # Braces — horizontal members above and below woofer
    brace_x = int_x + 4
    brace_w = int_w - 8

    for by in [by1, by2]:
        aa.rect(brace_x, by - s.panel / 2, brace_w, s.panel, fill="#d8c8a8", stroke="#000", stroke_width=0.4)
    aa.text(int_x + int_w / 2, by2 + 12, "Travessa sup.", font_size=FONTS.annotation, text_anchor="middle")
    aa.text(int_x + int_w / 2, by1 - 10, "Travessa inf.", font_size=FONTS.annotation, text_anchor="middle")

    # Driver on top of manta
    tweeter_y = 10 + s.tweeter_center_y
    woofer_y = 10 + s.woofer_center_y
    aa.circle(int_x + 15, tweeter_y, 12, fill="#fff", stroke="#000", stroke_width=0.5)
    aa.text(int_x + 15, tweeter_y + 20, "Tweeter", font_size=FONTS.annotation, text_anchor="middle")
    aa.circle(int_x + 15, woofer_y, 30, fill="#fff", stroke="#000", stroke_width=0.5)
    aa.text(int_x + 15, woofer_y + 38, f'Woofer 6" ({DRIVERS[sat_driver_key].name})', font_size=FONTS.annotation, text_anchor="middle")

    terminal_y = woofer_y
    aa.rect(10 + s.depth - s.panel - 4, terminal_y - 7, 8, 14, fill="#d5f5e3", stroke="#1e8449", stroke_width=0.4)
    aa.leader(10 + s.depth - s.panel - 4, terminal_y + 7, "Borne (painel traseiro)", direction="left")

    aa.leader(10 + s.front - 2, woofer_y, "Chanfro 45° atras", direction="left")

    aa.text(
        int_x + int_w / 2, s.height + 35,
        "Prof. util: {:.0f} mm (235-36-18)".format(s.internal_depth),
        font_size=FONTS.note, fill="#666", text_anchor="middle",
    )

    # ── Corte B-B (Horizontal / Top View) ──────────────────────────────────────
    bb = SectionView("Corte B-B (Horizontal)", s.depth + 40, s.width + 40)

    # Left and right side panels
    bb.mdf_section(10, 10, s.depth, s.panel)
    bb.mdf_section(10, 10 + s.width - s.panel, s.depth, s.panel)
    # Front panel
    bb.mdf_section(10, 10, s.front, s.width)
    # Back panel
    bb.mdf_section(10 + s.depth - s.panel, 10, s.panel, s.width)

    # Internal space
    bb_int_x = 10 + s.front
    bb_int_y = 10 + s.panel
    bb_int_w = s.depth - s.front - s.panel
    bb_int_h = s.width - 2 * s.panel
    bb.rect(bb_int_x, bb_int_y, bb_int_w, bb_int_h, fill="#f5f0e8", stroke="#000", stroke_width=0.5)

    # Manta along internal perimeter
    m_b = 7
    bb.manta_strip(bb_int_x + 2, bb_int_y + 2, bb_int_w - 4, m_b)
    bb.manta_strip(bb_int_x + 2, bb_int_y + bb_int_h - 2 - m_b, bb_int_w - 4, m_b)
    bb.manta_strip(bb_int_x + 2, bb_int_y + 2, m_b, bb_int_h - 4)
    bb.manta_strip(bb_int_x + bb_int_w - 2 - m_b, bb_int_y + 2, m_b, bb_int_h - 4)

    # Braces — horizontal members (not in cut plane), shown as dashed outlines
    bbx = bb_int_x + 4
    bby = bb_int_y + (bb_int_h - s.brace_height) / 2
    bb.rect(bbx, bby, int_w - 8, s.brace_height, fill="none", stroke="#999", stroke_width=0.3, stroke_dasharray="6,3")
    bb.leader(bbx + int_w - 8 + 4, bby + s.brace_height / 2, "Travessas horizontais (fora do plano)", direction="right")

    # Woofer and tweeter near front panel (matching A-A position)
    cx = bb_int_x + 20
    cy_bb = bb_int_y + bb_int_h / 2
    bb.circle(cx, cy_bb, 30, fill="#fff", stroke="#000", stroke_width=0.5)
    bb.circle(cx, cy_bb - 25, 12, fill="#fff", stroke="#000", stroke_width=0.5)
    bb.text(cx, cy_bb + 38, "Woofer + Tweeter", font_size=FONTS.annotation, text_anchor="middle")

    bb.leader(cx + 30 + 4, cy_bb, "Montados no painel frontal")

    bb.dim_h(10, 10 + s.depth, s.width + 10, f"{s.depth:.0f}")
    bb.dim_h(10, 10 + s.front, s.width + 22, f"{s.front:.0f}")
    bb.dim_h(10 + s.depth - s.panel, 10 + s.depth, s.width + 22, f"{s.panel:.0f}")

    return {"aa": aa, "bb": bb}


def generate_subwoofer_sections(spec=None, sub_driver_key="BOMBER10-4") -> dict[str, SectionView]:
    from config.master_spec import SubwooferSpec

    s = spec if spec is not None else SubwooferSpec()

    # ── Corte A-A (Longitudinal) ──────────────────────────────────────────────
    # View: depth (X) × height (Y).  Shows front/back/top/bottom panels,
    # internal volume, braces, driver, manta, bornes.
    aa = SectionView("Corte A-A (Longitudinal)", s.depth + 75, s.height + 60)

    # Top and bottom panels (span full depth)
    aa.mdf_section(10, 10, s.depth, s.panel)
    aa.mdf_section(10, 10 + s.height - s.panel, s.depth, s.panel)
    # Front panel (full height)
    aa.mdf_section(10, 10, s.front, s.height)
    # Back panel (full height)
    aa.mdf_section(10 + s.depth - s.panel, 10, s.panel, s.height)

    # Internal volume (between top/bottom panels, between front/back panels)
    int_x = 10 + s.front
    int_y = 10 + s.panel
    int_w = s.depth - s.front - s.panel
    int_h = s.height - 2 * s.panel
    aa.rect(int_x, int_y, int_w, int_h, fill="#f5f0e8", stroke="#000", stroke_width=0.5)

    # Brace positions (calculated early for manta splitting)
    by1 = int_y + s.brace_pos_y1
    by2 = int_y + s.brace_pos_y2
    b_thick = s.panel

    # Manta poliester first (background)
    m_h = 7
    m_w = int_w - 4
    for my2 in [int_y + 5, int_y + int_h - m_h - 5]:
        aa.manta_strip(int_x + 2, my2, m_w, m_h)
    # Left/right manta strips split by braces T1 and T2
    _t1_top = by1 - b_thick / 2
    _t1_bot = by1 + b_thick / 2
    _t2_top = by2 - b_thick / 2
    _t2_bot = by2 + b_thick / 2
    for x_pos in [int_x + 2, int_x + int_w - 2 - m_h]:
        _h1 = _t1_top - (int_y + 2)
        if _h1 > 0:
            aa.manta_strip(x_pos, int_y + 2, m_h, _h1)
        _h2 = _t2_top - _t1_bot
        if _h2 > 0:
            aa.manta_strip(x_pos, _t1_bot, m_h, _h2)
        _h3 = (int_y + int_h - 2) - _t2_bot
        if _h3 > 0:
            aa.manta_strip(x_pos, _t2_bot, m_h, _h3)
    aa.leader(int_x + m_w + 4, int_y + 9, "Manta poliester 40 mm")

    # Driver position on top of manta
    cy = 10 + s.driver_center_y
    aa.circle(int_x + 20, cy, 50, fill="#fff", stroke="#000", stroke_width=0.5)
    aa.text(int_x + 20, cy + 58, f'Sub 10" ({DRIVERS[sub_driver_key].name})', font_size=FONTS.annotation, text_anchor="middle")

    # Braces — horizontal members at 1/3 and 2/3 of internal height
    brace_x = int_x + 5
    brace_w = int_w - 10

    for by in [by1, by2]:
        aa.rect(brace_x, by - b_thick / 2, brace_w, b_thick, fill="#d8c8a8", stroke="#000", stroke_width=0.4)
    aa.text(brace_x + brace_w / 2, by1 - 8, "T1 (1/3 H)", font_size=FONTS.annotation, text_anchor="middle")
    aa.text(brace_x + brace_w / 2, by2 - 8, "T2 (2/3 H)", font_size=FONTS.annotation, text_anchor="middle")

    # Guidelines
    aa.line(10, cy, 10 + s.front + 15, cy, stroke="#999", stroke_width=0.3, stroke_dasharray="6,2")
    aa.line(10 + s.depth, cy, 10 + s.depth - s.panel - 15, cy, stroke="#999", stroke_width=0.3, stroke_dasharray="6,2")

    # Horizontal dimensions
    aa.dim_h(10, 10 + s.depth, s.height + 10, f"{s.depth:.0f}")
    aa.dim_h(10, 10 + s.front, s.height + 22, f"{s.front:.0f}")
    aa.dim_h(10 + s.depth - s.panel, 10 + s.depth, s.height + 22, f"{s.panel:.0f}")
    # Vertical dimensions
    aa.dim_v(10, 10, s.height + 10, f"{s.height:.0f}")
    aa.dim_v(10 + s.depth + 8, int_y, int_y + int_h, f"{int_h:.0f} mm util")
    aa.leader(int_x + 5, int_y + int_h - 5, "Chanfro 45° atras")

    # Panel thickness dimensions
    y_ref = int_y + int_h / 2
    aa.dim_v(10 + s.front - 6, 10, 10 + s.panel, f"{s.panel:.0f}")
    aa.dim_v(10 + s.front - 6, 10 + s.height - s.panel, 10 + s.height, f"{s.panel:.0f}")
    aa.dim_v(10 + s.front + s.internal_depth + 6, 10, 10 + s.panel, f"{s.panel:.0f}")
    aa.dim_v(10 + s.front + s.internal_depth + 6, 10 + s.height - s.panel, 10 + s.height, f"{s.panel:.0f}")
    aa.dim_h(10 + s.front - 6, 10 + s.front, y_ref - 20, f"{s.front:.0f}")
    aa.dim_h(10 + s.front + s.internal_depth, 10 + s.front + s.internal_depth + 6, y_ref - 20, f"{s.panel:.0f}")

    # Brace vertical positions
    aa.dim_v(10 + s.depth + 20, int_y, by1, f"T1 = {s.brace_pos_y1:.0f}", offset=10)
    aa.dim_v(10 + s.depth + 20, by2, int_y + int_h, f"T2 = {int_h - s.brace_pos_y2:.0f}", offset=10)

    # Bornes (on back panel, at driver height)
    term_y2 = cy
    aa.rect(10 + s.depth - s.panel - 4, term_y2 - 7, 8, 14, fill="#d5f5e3", stroke="#1e8449", stroke_width=0.4)
    aa.leader(10 + s.depth - s.panel - 4, term_y2, "Borne (painel traseiro)", direction="left")

    # Chamfer note
    aa.leader(10 + s.front - 2, cy, "Chanfro 45° atras ambos drivers", direction="left")

    aa.text(int_x + int_w / 2, s.height + 35, "Prof. util: {:.0f} mm".format(s.internal_depth),
            font_size=FONTS.note, fill="#666", text_anchor="middle")

    aa.translate(15, 0)

    # ── Corte B-B (Horizontal / Top View) ─────────────────────────────────────
    # View: depth (X) × width (Y).  Shows front/back/left/right panels,
    # divider, both subs, bornes on back panel.
    bb_sec = SectionView("Corte B-B (Horizontal)", s.depth + 40, s.width + 60)
    bb_y0 = 14

    # Left and right side panels (span full depth)
    bb_sec.mdf_section(10, bb_y0, s.depth, s.panel)
    bb_sec.mdf_section(10, bb_y0 + s.width - s.panel, s.depth, s.panel)
    # Front panel (full width)
    bb_sec.mdf_section(10, bb_y0, s.front, s.width)
    # Back panel (full width)
    bb_sec.mdf_section(10 + s.depth - s.panel, bb_y0, s.panel, s.width)

    # Internal space
    bb_int_x = 10 + s.front
    bb_int_y = bb_y0 + s.panel
    bb_int_w = s.depth - s.front - s.panel
    bb_int_h = s.width - 2 * s.panel
    bb_sec.rect(bb_int_x, bb_int_y, bb_int_w, bb_int_h, fill="#f5f0e8", stroke="#000", stroke_width=0.5)

    # Divider (vertical wall between chambers, runs front to back)
    div_y = bb_y0 + (s.width - s.divider) / 2
    bb_sec.mdf_section(bb_int_x, div_y, bb_int_w, s.divider)

    # Manta along internal perimeter
    m_b = 12
    bb_sec.manta_strip(bb_int_x + 2, bb_int_y + 2, bb_int_w - 4, m_b)
    bb_sec.manta_strip(bb_int_x + 2, bb_int_y + bb_int_h - 2 - m_b, bb_int_w - 4, m_b)
    # Left/right manta strips split by divider
    _div_top = div_y
    _div_bot = div_y + s.divider
    for x_pos in [bb_int_x + 2, bb_int_x + bb_int_w - 2 - m_b]:
        _h_top = _div_top - (bb_int_y + 2)
        if _h_top > 0:
            bb_sec.manta_strip(x_pos, bb_int_y + 2, m_b, _h_top)
        _h_bot = (bb_int_y + bb_int_h - 2) - _div_bot
        if _h_bot > 0:
            bb_sec.manta_strip(x_pos, _div_bot, m_b, _h_bot)
    bb_sec.leader(bb_int_x + 2, bb_int_y + m_b + 4, "Manta poliester 40 mm")

    # Braces — horizontal members at 1/3 and 2/3 internal height (not in cut plane)
    # Shown as dashed outlines in plan view
    b_width = s.brace_width
    b_height = s.brace_height
    ch_y0 = div_y + s.divider           # right chamber top edge
    for ch_y in [bb_int_y, ch_y0]:      # left chamber, right chamber
        bb_sec.rect(bb_int_x + (bb_int_w - b_width) / 2, ch_y + (s.chamber_width - b_height) / 2,
                    b_width, b_height, fill="none", stroke="#999", stroke_width=0.3, stroke_dasharray="6,3")
    bb_sec.leader(bb_int_x + bb_int_w - 10, bb_int_y + 10,
                  "Travessas horizontais (fora do plano de corte)", direction="right")

    # Both subs near front panel (same as A-A: int_x + 20)
    cx = bb_int_x + 20
    ly = bb_y0 + s.driver_left_x
    ry = bb_y0 + s.driver_right_x

    bb_sec.circle(cx, ly, 50, fill="#fff", stroke="#000", stroke_width=0.5)
    bb_sec.text(cx, ly + 58, "Sub A (esquerdo)", font_size=FONTS.annotation, text_anchor="middle")
    bb_sec.circle(cx, ry, 50, fill="#fff", stroke="#000", stroke_width=0.5)
    bb_sec.text(cx, ry + 58, "Sub B (direito)", font_size=FONTS.annotation, text_anchor="middle")

    bb_sec.leader(cx + 50 + 4, ly, "Montados no painel frontal")

    # Bornes: one per chamber, on back panel inner edge
    bb_term_x = 10 + s.depth - s.panel - 6
    for chamber_y in [ly, ry]:
        bb_sec.rect(bb_term_x - 4, chamber_y - 6, 8, 12, fill="#d5f5e3", stroke="#1e8449", stroke_width=0.4)
    bb_sec.leader(bb_term_x, ly + 14, "Bornes (1 por camara)")

    # Dimensions
    bb_sec.dim_h(10, 10 + s.depth, bb_y0 + s.width, f"{s.depth:.0f}")
    bb_sec.dim_h(10, 10 + s.front, bb_y0 + s.width + 12, f"{s.front:.0f}")
    bb_sec.dim_h(10 + s.depth - s.panel, 10 + s.depth, bb_y0 + s.width + 12, f"{s.panel:.0f}")
    # Divider position dimension
    bb_sec.dim_v(10 + s.depth + 12, bb_y0 + s.panel, div_y, f"Y divisoria {div_y - bb_y0:.0f}")
    bb_sec.dim_v(10 + s.depth + 12, div_y + s.divider, bb_y0 + s.width - s.panel, f"Y livre {bb_y0 + s.width - s.panel - div_y - s.divider:.0f}")

    return {"aa": aa, "bb": bb_sec}
