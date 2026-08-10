from dataclasses import dataclass, field
from drawings.orthographic import DrawingElement
from exporters.output_config import _SVG_FONTS as FONTS
from acoustic.calculator import DRIVERS


_MANTA_T = 7  # espessura visual da manta (40 mm nominal) em todos os cortes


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
        if "data_text_id" not in kw:
            safe_id = "".join(c if c.isalnum() else "_" for c in str(text)).lower()[:30]
            kw["data_text_id"] = f"txt_{safe_id}"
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

    def part_id(self, cx, cy, code: str, label: str, direction: str = "right"):
        """Identifica um painel no corte com o ID da BOM (ex: P04 → Frente)."""
        text = f"{code} · {label}"
        leader_len = 16
        if direction == "right":
            self.line(cx, cy, cx + leader_len, cy, stroke="#000", stroke_width=0.3, stroke_dasharray="3,3")
            self.text(cx + leader_len + 5, cy + 3, text, font_size=FONTS.annotation, fill="#111", font_family="Courier New")
        elif direction == "left":
            self.line(cx, cy, cx - leader_len, cy, stroke="#000", stroke_width=0.3, stroke_dasharray="3,3")
            self.text(cx - leader_len - 5, cy + 3, text, font_size=FONTS.annotation, fill="#111", font_family="Courier New", text_anchor="end")
        elif direction == "up":
            self.line(cx, cy, cx, cy - leader_len, stroke="#000", stroke_width=0.3, stroke_dasharray="3,3")
            self.text(cx, cy - leader_len - 4, text, font_size=FONTS.annotation, fill="#111", font_family="Courier New", text_anchor="middle")
        else:  # down
            self.line(cx, cy, cx, cy + leader_len, stroke="#000", stroke_width=0.3, stroke_dasharray="3,3")
            self.text(cx, cy + leader_len + 4, text, font_size=FONTS.annotation, fill="#111", font_family="Courier New", text_anchor="middle")


def _brace_type_label(brace_type: str) -> str:
    """Rótulo descritivo de um tipo de travessa para notas técnicas."""
    return {
        "horizontal": "horizontais (shelf)",
        "window": "Window Brace (com janela central)",
        "vertical": "verticais",
        "none": "ausentes",
    }.get(brace_type, "horizontais")


def _brace_callout(view, cx, y_top, text):
    """Chamada vertical acima da travessa no corte B-B (evita texto cortado)."""
    view.line(cx, y_top, cx, y_top - 14, stroke="#999", stroke_width=0.3, stroke_dasharray="6,3")
    view.text(cx, y_top - 18, text, font_size=FONTS.leader, fill="#333", font_family="Courier New", text_anchor="middle")


def _brace_rows(spec, rows: int, int_h: float, b_thick: float) -> list[float]:
    """Centros verticais (medidos da base interna) das travessas horizontais.

    Quando `rows` == 2 usa os âncoras T1/T2 da spec (a SubwooferSpec armazena
    as posições medidas do topo e a conversão é feita aqui via
    `brace_anchor_from_top`); demais quantidades distribuem uniformemente.
    """
    if rows <= 0:
        return []
    y1 = getattr(spec, "brace_pos_y1", 0) or 0
    y2 = getattr(spec, "brace_pos_y2", 0) or 0
    if rows == 2 and y1 and y2:
        if getattr(spec, "brace_anchor_from_top", False):
            return [int_h - y1, int_h - y2]
        return [float(y1), float(y2)]
    margin = b_thick / 2 + 10
    usable = max(int_h - 2 * margin, 0)
    return [margin + usable * (i + 1) / (rows + 1) for i in range(rows)]


def _generate_frontal_section(spec, driver_key=None) -> SectionView:
    """Corte C-C (frontal) — seção num plano paralelo ao painel frontal.

    Projeção largura × altura com o painel frontal removido: os painéis de
    contorno (topo/base/laterais) aparecem cortados (hatch MDF), a cavidade e o
    painel traseiro são vistos de frente, com a manta, a divisória (SUB dual),
    as travessas e a posição de montagem dos transdutores (tracejado — montados
    na frente removida).
    """
    s = spec
    w, h, p = s.width, s.height, s.panel
    off, m_top, m_bottom, m_left, m_right = 10, 32, 38, 14, 34
    view = SectionView("Corte C-C (Frontal)", w + m_left + m_right, h + m_top + m_bottom)
    x0 = off + m_left
    y0 = off + m_top
    dash = dict(stroke="#666", stroke_width=0.3, stroke_dasharray="4,2", fill="none")

    # ── Painéis de contorno cortados pelo plano ───────────────────────────
    view.mdf_section(x0, y0, w, p)              # topo
    view.mdf_section(x0, y0 + h - p, w, p)      # base
    view.mdf_section(x0, y0, p, h)              # lateral esquerda
    view.mdf_section(x0 + w - p, y0, p, h)      # lateral direita

    # ── Cavidade interna (painel traseiro ao fundo) ───────────────────────
    ix, iy, iw, ih = x0 + p, y0 + p, w - 2 * p, h - 2 * p
    view.rect(ix, iy, iw, ih, fill="#f5f0e8", stroke="#000", stroke_width=0.5)
    view.leader(x0 + w - p - 2, y0 + h - p - 20, "Painel traseiro", direction="left")

    # ── Manta poliester (perímetro interno) ───────────────────────────────
    m = _MANTA_T
    view.manta_strip(ix + 2, iy + 2, iw - 4, m)
    view.manta_strip(ix + 2, iy + ih - m - 2, iw - 4, m)
    view.manta_strip(ix + 2, iy + 2, m, ih - 4)
    view.manta_strip(ix + iw - m - 2, iy + 2, m, ih - 4)
    view.leader(x0 + w - p - m - 2, iy + m + 8, "Manta poliester 40 mm", direction="left")

    # ── Divisória central (SUB dual) ──────────────────────────────────────
    if getattr(s, "has_divider", False):
        d = getattr(s, "divider", 0)
        view.mdf_section(x0 + w / 2 - d / 2, iy, d, ih)

    # ── Travessas ─────────────────────────────────────────────────────────
    if hasattr(s, "driver_centers_x"):
        # SUB: geometria única compartilhada com o 3D e os cortes A-A/B-B
        from structural.braces import subwoofer_braces

        _drv = DRIVERS.get(driver_key)
        magnet = getattr(_drv, "magnet_diameter_mm", None) or getattr(
            s, "brace_default_magnet_diameter", 134.0
        )
        plates = subwoofer_braces(s, magnet_diameter=magnet)
        labeled: set = set()
        for pl in plates:
            xA = x0 + w / 2 + (pl.cy - pl.dy / 2)
            xB = x0 + w / 2 + (pl.cy + pl.dy / 2)
            yT = y0 + h / 2 - (pl.cz + pl.dz / 2)
            yB = y0 + h / 2 - (pl.cz - pl.dz / 2)
            if pl.kind == "window":
                view.rect(xA, yT, xB - xA, yB - yT, fill="#e8dfd0", stroke="#333", stroke_width=0.4)
                op = pl.opening
                if op is not None:
                    gxA = x0 + w / 2 + (pl.cy - op.sz_a / 2)
                    gxB = x0 + w / 2 + (pl.cy + op.sz_a / 2)
                    gyT = y0 + h / 2 - (pl.cz + op.sz_b / 2)
                    gyB = y0 + h / 2 - (pl.cz - op.sz_b / 2)
                    view.rect(gxA, gyT, gxB - gxA, gyB - gyT, fill="#f5f0e8", stroke="#666", stroke_width=0.3, stroke_dasharray="3,3")
            else:
                view.rect(xA, yT, xB - xA, yB - yT, fill="#d8c8a8", stroke="#000", stroke_width=0.4)
            key = round(pl.cz, 1)
            if key in labeled:
                continue
            labeled.add(key)
            if pl.kind == "window":
                lbl = "Window Brace"
            elif pl.kind == "vertical":
                lbl = "Travessa vertical"
            else:
                lbl = "Travessa sup." if pl.cz >= 0 else "Travessa inf."
            view.text(x0 + w / 2, yT - 6, lbl, font_size=FONTS.annotation, text_anchor="middle")
    else:
        # SAT/CEN/ATM: travessas horizontais (shelf) — mesmas posições do A-A
        b_type = getattr(s, "brace_type", "horizontal")
        if b_type != "none" and (getattr(s, "brace_quantity", 0) or 0) > 0:
            ys = sorted(_brace_rows(s, s.brace_quantity, ih, p))
            for i, yy in enumerate(ys):
                cy_top = p + yy
                view.rect(x0 + p, y0 + cy_top - p / 2, iw, p, fill="#d8c8a8", stroke="#000", stroke_width=0.4)
                lbl = ("Travessa inf." if i == 0 else "Travessa sup.") if len(ys) == 2 else f"Travessa {i + 1}"
                view.text(x0 + w / 2, y0 + cy_top + 12, lbl, font_size=FONTS.annotation, text_anchor="middle")

    # ── Transdutores (posição de montagem — tracejado, frente removida) ──
    if hasattr(s, "driver_centers_x"):
        driver_specs = [
            (cx, s.driver_center_y, s.driver_cutout / 2,
             f"Sub {'A' if i == 0 else 'B'}" if len(s.driver_centers_x) > 1 else 'Sub 10"')
            for i, cx in enumerate(s.driver_centers_x)
        ]
    elif hasattr(s, "woofer_center_xs"):
        driver_specs = [(x, s.transducer_center_y, s.woofer_cutout / 2, "Woofer") for x in s.woofer_center_xs]
        driver_specs.append((s.tweeter_center_x, s.transducer_center_y, s.tweeter_cutout / 2, "Tweeter"))
    else:
        driver_specs = [
            (s.woofer_center_x, s.woofer_center_y, s.woofer_cutout / 2, "Woofer"),
            (s.tweeter_center_x, s.tweeter_center_y, s.tweeter_cutout / 2, "Tweeter"),
        ]
    for cx, cy_top, r, lbl in driver_specs:
        view.circle(x0 + cx, y0 + cy_top, r, **dash)
        view.text(x0 + cx, y0 + cy_top + r + 12, lbl, font_size=FONTS.annotation, text_anchor="middle")
    view.text(ix + 4, iy + m + 30, "Vista interna - frente removida", font_size=FONTS.note, fill="#666")

    # ── Furos dos bornes (painel traseiro, visto de frente) ───────────────
    term_d = getattr(s, "terminal_hole_diameter", 47.0)
    term_xs = list(s.driver_centers_x) if hasattr(s, "driver_centers_x") else [w / 2]
    term_y = h - p - 70
    for tx in term_xs:
        view.circle(x0 + tx, y0 + term_y, term_d / 2, **dash)
    view.leader(x0 + term_xs[0], y0 + term_y + term_d / 2 + 4,
                f"Furo do borne Ø{term_d:.0f} (traseiro)", direction="left")

    # ── Cotas principais ──────────────────────────────────────────────────
    view.dim_h(x0, x0 + w, y0 + h, f"{w:.0f}")
    view.dim_h(x0 + p, x0 + w - p, y0 + h + 16, f"interno {iw:.0f}")
    view.dim_v(x0 + w, y0, y0 + h, f"{h:.0f}")

    return view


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

    # Identificação de peças (IDs da BOM)
    aa.part_id(10 + s.depth / 2, 10, "P06", "Topo", "up")
    aa.part_id(10 + s.depth / 2, 10 + s.height, "P07", "Base", "down")
    aa.part_id(10 + s.front / 2, 10 + s.height / 2 - 30, "P01", f"Frente (2×{s.panel:.0f})", "right")
    aa.part_id(10 + s.depth - s.panel / 2, 10 + s.height / 2, "P03", "Fundo", "left")

    # Internal volume
    int_x = 10 + s.front
    int_y = 10 + s.panel
    int_w = s.depth - s.front - s.panel
    int_h = s.height - 2 * s.panel
    aa.rect(int_x, int_y, int_w, int_h, fill="#f5f0e8", stroke="#000", stroke_width=0.5)

    # Posições das travessas (calculadas cedo para divisão da manta)
    b_thick = s.panel
    b_type = getattr(s, "brace_type", "horizontal")
    b_rows = _brace_rows(s, s.brace_quantity, int_h, b_thick) if b_type != "none" and (s.brace_quantity or 0) > 0 else []

    # Manta poliester (internal perimeter)
    m_h = _MANTA_T
    m_w = int_w - 4
    for my in [int_y + 5, int_y + int_h - m_h - 5]:
        aa.manta_strip(int_x + 2, my, m_w, m_h)
    if b_rows:
        # Laterais divididas pelas travessas horizontais
        ys = sorted(b_rows)
        for x_pos in [int_x + 2, int_x + int_w - 2 - m_h]:
            y_cursor = int_y + 2
            for yy in ys:
                _top = int_y + yy - b_thick / 2
                _bot = int_y + yy + b_thick / 2
                _h = _top - y_cursor
                if _h > 0:
                    aa.manta_strip(x_pos, y_cursor, m_h, _h)
                y_cursor = _bot
            _h = (int_y + int_h - 2) - y_cursor
            if _h > 0:
                aa.manta_strip(x_pos, y_cursor, m_h, _h)
    else:
        for x_pos in [int_x + 2, int_x + int_w - 2 - m_h]:
            aa.manta_strip(x_pos, int_y + 2, m_h, int_h - 4)
    aa.leader(int_x + m_w + 4, int_y + 9, "Manta poliester 40 mm")

    if b_rows:
        # Travessas — barras horizontais acima e abaixo do woofer
        brace_x = int_x + 4
        brace_w = int_w - 8
        ys = sorted(b_rows)
        for i, yy in enumerate(ys):
            cy = int_y + yy
            aa.rect(brace_x, cy - b_thick / 2, brace_w, b_thick, fill="#d8c8a8", stroke="#000", stroke_width=0.4)
            lbl = ("Travessa inf." if i == 0 else "Travessa sup.") if len(ys) == 2 else f"Travessa {i+1}"
            aa.text(int_x + int_w / 2, cy + 12, lbl, font_size=FONTS.annotation, text_anchor="middle")
        # Cotas das posições das travessas no corte A-A longitudinal
        for i, yy in enumerate(ys):
            cy = int_y + yy
            if len(ys) == 2 and i == 0:
                aa.dim_v(int_x - 12, int_y, cy, f"{s.brace_pos_y1:.0f}", offset=8)
            elif len(ys) == 2 and i == 1:
                aa.dim_v(int_x - 12, cy, int_y + int_h, f"{s.internal_height - s.brace_pos_y2:.0f}", offset=8)
            else:
                aa.dim_v(int_x - 12, int_y, cy, f"{yy:.0f}", offset=8)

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
        int_x + int_w / 2, s.height + 50,
        "Prof. util: {:.0f} mm ({:.0f}-{:.0f}-{:.0f})".format(s.internal_depth, s.depth, s.front, s.panel),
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

    # Identificação de peças (IDs da BOM) — vista B-B
    bb.part_id(10 + s.depth / 2, 10, "P04", "Lat. esq.", "up")
    bb.part_id(10 + s.depth / 2, 10 + s.width, "P05", "Lat. dir.", "down")
    bb.part_id(10 + s.front / 2, 10 + s.width / 2, "P01", "Frente", "right")
    bb.part_id(10 + s.depth - s.panel / 2, 10 + s.width / 2, "P03", "Fundo", "left")

    # Internal space
    bb_int_x = 10 + s.front
    bb_int_y = 10 + s.panel
    bb_int_w = s.depth - s.front - s.panel
    bb_int_h = s.width - 2 * s.panel
    bb.rect(bb_int_x, bb_int_y, bb_int_w, bb_int_h, fill="#f5f0e8", stroke="#000", stroke_width=0.5)

    # Travessas — o plano B-B cruza a travessa inferior (shelf): ela cobre a
    # face interna (depth × width) e aparece como seção cheia com a janela
    # central (furo). Vertical/window continuam fora do plano (tracejadas).
    b_type = getattr(s, "brace_type", "horizontal")
    if b_type != "none" and (s.brace_quantity or 0) > 0:
        bbx = bb_int_x + 2
        bby = bb_int_y + 2
        bbw = bb_int_w - 4
        bbh = bb_int_h - 4
        if b_type == "vertical":
            bby = bb_int_y + (bb_int_h - s.panel) / 2
            bb.rect(bbx, bby, int_w - 8, s.panel, fill="none", stroke="#999", stroke_width=0.3, stroke_dasharray="6,3")
            _brace_callout(bb, bbx + int_w / 2, bby, f"Travessas {_brace_type_label(b_type)} (fora do plano)")
        elif b_type == "window":
            bby = bb_int_y + (bb_int_h - s.brace_height) / 2
            bb.rect(bbx, bby, int_w - 8, s.brace_height, fill="#e8dfd0", stroke="#333", stroke_width=0.4)
            win_w = getattr(s, "brace_window_w", (int_w - 8) * 0.6)
            win_h = getattr(s, "brace_window_h", s.brace_height * 0.5)
            win_x = bbx + ((int_w - 8) - win_w) / 2
            win_y = bby + (s.brace_height - win_h) / 2
            bb.rect(win_x, win_y, win_w, win_h, fill="#f5f0e8", stroke="#666", stroke_width=0.3, stroke_dasharray="3,3")
            _brace_callout(bb, bbx + int_w / 2, bby, f"Travessas {_brace_type_label(b_type)}")
        else:
            # horizontal (shelf): placa cortada cobrindo a face interna
            rr = getattr(s, "brace_window_radius", 15)
            bb.rect(bbx, bby, bbw, bbh, fill="#d8c8a8", stroke="#000", stroke_width=0.4)
            ww = getattr(s, "brace_window_w", bbw * 0.6)
            wh = getattr(s, "brace_window_h", bbh * 0.5)
            win_x = bbx + (bbw - ww) / 2
            win_y = bby + (bbh - wh) / 2
            bb.rect(win_x, win_y, ww, wh, rx=rr, fill="#f5f0e8", stroke="#666", stroke_width=0.3, stroke_dasharray="3,3")
            _brace_callout(bb, bbx + bbw / 2, bby, f"Travessa inferior (corte) — janela {ww:.0f}x{wh:.0f} mm")

    # Manta along internal perimeter (por cima da placa, para continuar visível)
    m_b = _MANTA_T
    bb.manta_strip(bb_int_x + 2, bb_int_y + 2, bb_int_w - 4, m_b)
    bb.manta_strip(bb_int_x + 2, bb_int_y + bb_int_h - 2 - m_b, bb_int_w - 4, m_b)
    bb.manta_strip(bb_int_x + 2, bb_int_y + 2, m_b, bb_int_h - 4)
    bb.manta_strip(bb_int_x + bb_int_w - 2 - m_b, bb_int_y + 2, m_b, bb_int_h - 4)

    # Woofer and tweeter near front panel (matching A-A position)
    cx = bb_int_x + 20
    cy_bb = bb_int_y + bb_int_h / 2
    bb.circle(cx, cy_bb, 30, fill="#fff", stroke="#000", stroke_width=0.5)
    bb.circle(cx, cy_bb - 25, 12, fill="#fff", stroke="#000", stroke_width=0.5)
    bb.text(cx, cy_bb + 38, "Woofer + Tweeter", font_size=FONTS.annotation, text_anchor="middle")

    bb.line(cx, cy_bb - 25 - 12, cx, cy_bb - 25 - 12 - 12, stroke="#000", stroke_width=0.3)
    bb.text(cx + 4, cy_bb - 25 - 12 - 14, "Montados no painel frontal", font_size=FONTS.leader, fill="#333", font_family="Courier New")

    bb.dim_h(10, 10 + s.depth, s.width + 10, f"{s.depth:.0f}")
    bb.dim_h(10, 10 + s.front, s.width + 22, f"{s.front:.0f}")
    bb.dim_h(10 + s.depth - s.panel, 10 + s.depth, s.width + 22, f"{s.panel:.0f}")

    return {"aa": aa, "bb": bb, "cc": _generate_frontal_section(s)}


def _draw_subwoofer_braces_2d(view, s, view_type, sub_driver_key):
    from structural.braces import subwoofer_braces
    driver = DRIVERS.get(sub_driver_key)
    magnet = getattr(driver, "magnet_diameter_mm", None) or s.brace_default_magnet_diameter
    plates = subwoofer_braces(s, magnet_diameter=magnet)
    if not plates:
        return

    b_type = getattr(s, "brace_type", "horizontal")
    qty = getattr(s, "brace_quantity", 4)
    leader_drawn = False
    depth_dim_drawn = False

    for i, p in enumerate(plates):
        if view_type == "aa":
            # Y-slice check for A-A view: we cut through the center of the first chamber
            slice_y = s.driver_centers_x[0] - s.width / 2
            if not (p.cy - p.dy / 2 - 1.0 <= slice_y <= p.cy + p.dy / 2 + 1.0):
                continue

            bx = 10 + s.depth / 2 - (p.cx + p.dx / 2)
            by = 10 + s.height / 2 - (p.cz + p.dz / 2)
            bw = p.dx
            bh = p.dz

            view.rect(bx, by, bw, bh, fill="#d8c8a8", stroke="#000", stroke_width=0.4)

            if p.opening is not None:
                op = p.opening
                if op.thin_axis == "x":
                    gx = bx
                    gw = bw
                    gy = 10 + s.height / 2 - (p.cz + op.sz_b / 2)
                    gh = op.sz_b
                    view.rect(gx, gy, gw, gh, fill="#f5f0e8", stroke="#666", stroke_width=0.3, stroke_dasharray="3,3")

                    if not leader_drawn:
                        view.text(bx + bw / 2, by + bh / 2 - 42, "Window Brace (paralela ao frontal)", font_size=FONTS.annotation, text_anchor="middle")
                        view.line(bx + bw / 2, gy + gh / 2, bx + bw / 2, gy + gh / 2 - 78, stroke="#999", stroke_width=0.3, stroke_dasharray="6,3")
                        view.text(bx + bw / 2, gy + gh / 2 - 82, f"Janela {op.sz_a:.0f}x{op.sz_b:.0f} mm (ímã Ø{magnet:.0f}mm)", font_size=FONTS.leader, fill="#333", font_family="Courier New", text_anchor="middle")
                        leader_drawn = True

                    if not depth_dim_drawn:
                        front_inner_x = 10 + s.front
                        back_inner_x = 10 + s.depth - s.panel
                        dim_y = 10 + s.panel + 16
                        view.dim_h(front_inner_x, bx, dim_y, f"frente {bx - front_inner_x:.1f}")
                        view.dim_h(bx + bw, back_inner_x, dim_y, f"fundo {back_inner_x - (bx + bw):.1f}")
                        depth_dim_drawn = True
                elif op.thin_axis == "z":
                    gx = 10 + s.depth / 2 - (p.cx + op.sz_a / 2)
                    gw = op.sz_a
                    gy = by
                    gh = bh
                    view.rect(gx, gy, gw, gh, fill="#f5f0e8", stroke="#666", stroke_width=0.3, stroke_dasharray="3,3")

                    if not leader_drawn:
                        view.text(bx + bw / 2, by - 6, f"Horizontal Shelf Braces ({qty:.0f} total)", font_size=FONTS.annotation, text_anchor="middle")
                        leader_drawn = True

        elif view_type == "bb":
            # Mid-height slice check for B-B view
            if not (p.cz - p.dz / 2 - 1.0 <= 0.0 <= p.cz + p.dz / 2 + 1.0):
                continue

            bx = 10 + s.depth / 2 - (p.cx + p.dx / 2)
            by = 14 + s.width / 2 + (p.cy - p.dy / 2)
            bw = p.dx
            bh = p.dy

            view.rect(bx, by, bw, bh, fill="#e8dfd0", stroke="#333", stroke_width=0.4)

            if p.opening is not None:
                op = p.opening
                if op.thin_axis == "x":
                    gx = bx
                    gw = bw
                    gy = 14 + s.width / 2 + (p.cy - op.sz_a / 2)
                    gh = op.sz_a
                    view.rect(gx, gy, gw, gh, fill="#f5f0e8", stroke="#666", stroke_width=0.3, stroke_dasharray="3,3")

                    if not leader_drawn:
                        view.leader(bx + bw, by + bh / 2, f"Window Brace (ímã Ø{magnet:.0f}mm)", direction="right")
                        leader_drawn = True

                    if not depth_dim_drawn:
                        front_inner_x = 10 + s.front
                        back_inner_x = 10 + s.depth - s.panel
                        dim_y = 14 + s.panel + 12
                        view.dim_h(front_inner_x, bx, dim_y, f"frente {bx - front_inner_x:.1f}")
                        view.dim_h(bx + bw, back_inner_x, dim_y, f"fundo {back_inner_x - (bx + bw):.1f}")
                        depth_dim_drawn = True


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

    # Identificação de peças (IDs da BOM) — corte A-A
    aa.part_id(10 + s.depth / 2, 10, "P06", "Topo", "up")
    aa.part_id(10 + s.depth / 2, 10 + s.height, "P07", "Base", "down")
    aa.part_id(10 + s.front / 2, 10 + s.height / 2, "P01", f"Frente (2×{s.panel:.0f})", "right")
    aa.part_id(10 + s.depth - s.panel / 2, 10 + s.height / 2, "P03", "Fundo", "down")

    # Internal volume (between top/bottom panels, between front/back panels)
    int_x = 10 + s.front
    int_y = 10 + s.panel
    int_w = s.depth - s.front - s.panel
    int_h = s.height - 2 * s.panel
    aa.rect(int_x, int_y, int_w, int_h, fill="#f5f0e8", stroke="#000", stroke_width=0.5)

    # Posições das travessas (calculadas cedo para divisão da manta).
    # A SubwooferSpec armazena T1/T2 medidas do topo; _brace_rows converte.
    # Só travessas horizontais dividem a manta / têm cota de altura (T1/T2);
    # window e vertical atravessam toda a altura interna.
    b_thick = s.panel
    b_type = getattr(s, "brace_type", "horizontal")
    if b_type != "horizontal" or (s.brace_quantity or 0) <= 0:
        b_rows = []
    else:
        b_rows = _brace_rows(s, max(1, -(-s.brace_quantity // 2)), int_h, b_thick)

    # Manta poliester first (background)
    m_h = _MANTA_T
    m_w = int_w - 4
    for my2 in [int_y + 5, int_y + int_h - m_h - 5]:
        aa.manta_strip(int_x + 2, my2, m_w, m_h)
    if b_rows:
        # Laterais divididas pelas travessas
        ys = sorted(b_rows)
        for x_pos in [int_x + 2, int_x + int_w - 2 - m_h]:
            y_cursor = int_y + 2
            for yy in ys:
                _top = int_y + yy - b_thick / 2
                _bot = int_y + yy + b_thick / 2
                _h = _top - y_cursor
                if _h > 0:
                    aa.manta_strip(x_pos, y_cursor, m_h, _h)
                y_cursor = _bot
            _h = (int_y + int_h - 2) - y_cursor
            if _h > 0:
                aa.manta_strip(x_pos, y_cursor, m_h, _h)
    else:
        for x_pos in [int_x + 2, int_x + int_w - 2 - m_h]:
            aa.manta_strip(x_pos, int_y + 2, m_h, int_h - 4)
    aa.leader(int_x + m_w + 4, int_y + 9, "Manta poliester 40 mm")

    # Driver position on top of manta
    cy = 10 + s.driver_center_y
    aa.circle(int_x + 20, cy, 50, fill="#fff", stroke="#000", stroke_width=0.5)
    aa.text(int_x + 20, cy + 58, f'Sub 10" ({DRIVERS[sub_driver_key].name})', font_size=FONTS.annotation, text_anchor="middle")

    # Travessas — desenhadas genericamente a partir da geometria única compartilhada
    _draw_subwoofer_braces_2d(aa, s, "aa", sub_driver_key)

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

    # Posições verticais das travessas
    if b_rows:
        ys = sorted(b_rows)
        for i, yy in enumerate(ys):
            cy = int_y + yy
            if len(ys) == 2 and i == 0:
                aa.dim_v(10 + s.depth + 20, int_y, cy, f"T2 = {int_h - s.brace_pos_y2:.0f}", offset=10)
            elif len(ys) == 2 and i == 1:
                aa.dim_v(10 + s.depth + 20, cy, int_y + int_h, f"T1 = {s.brace_pos_y1:.0f}", offset=10)
            else:
                aa.dim_v(10 + s.depth + 20, int_y, cy, f"{yy:.0f}", offset=10)

    # Bornes (on back panel, at driver height)
    term_y2 = cy
    aa.rect(10 + s.depth - s.panel - 4, term_y2 - 7, 8, 14, fill="#d5f5e3", stroke="#1e8449", stroke_width=0.4)
    aa.line(10 + s.depth - s.panel - 4, term_y2, 10 + s.depth - s.panel - 4, term_y2 - 45, stroke="#999", stroke_width=0.3, stroke_dasharray="6,3")
    aa.text(10 + s.depth - s.panel - 4, term_y2 - 49, "Borne (painel traseiro)", font_size=FONTS.leader, fill="#333", font_family="Courier New", text_anchor="middle")

    # Chamfer note
    aa.leader(10 + s.front - 2, cy, "Chanfro 45° atras ambos drivers", direction="left")

    aa.text(int_x + int_w / 2, s.height + 50, "Prof. util: {:.0f} mm".format(s.internal_depth),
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

    # Identificação de peças (IDs da BOM) — vista B-B
    bb_sec.part_id(10 + s.depth / 2, bb_y0, "P04", "Lat. esq.", "up")
    bb_sec.part_id(10 + s.depth / 2, bb_y0 + s.width, "P05", "Lat. dir.", "down")
    bb_sec.part_id(10 + s.front / 2, bb_y0 + s.width / 2, "P01", "Frente", "right")
    bb_sec.part_id(10 + s.depth - s.panel / 2, bb_y0 + s.width / 2, "P03", "Fundo", "left")

    # Internal space
    bb_int_x = 10 + s.front
    bb_int_y = bb_y0 + s.panel
    bb_int_w = s.depth - s.front - s.panel
    bb_int_h = s.width - 2 * s.panel
    bb_sec.rect(bb_int_x, bb_int_y, bb_int_w, bb_int_h, fill="#f5f0e8", stroke="#000", stroke_width=0.5)

    # Divider (vertical wall between chambers, runs front to back) — only when dual chamber
    if s.has_divider:
        div_y = bb_y0 + (s.width - s.divider) / 2
        bb_sec.mdf_section(bb_int_x, div_y, bb_int_w, s.divider)
    else:
        div_y = None

    # Manta along internal perimeter
    m_b = _MANTA_T
    bb_sec.manta_strip(bb_int_x + 2, bb_int_y + 2, bb_int_w - 4, m_b)
    bb_sec.manta_strip(bb_int_x + 2, bb_int_y + bb_int_h - 2 - m_b, bb_int_w - 4, m_b)
    if s.has_divider:
        _div_top = div_y
        _div_bot = div_y + s.divider
        for x_pos in [bb_int_x + 2, bb_int_x + bb_int_w - 2 - m_b]:
            _h_top = _div_top - (bb_int_y + 2)
            if _h_top > 0:
                bb_sec.manta_strip(x_pos, bb_int_y + 2, m_b, _h_top)
            _h_bot = (bb_int_y + bb_int_h - 2) - _div_bot
            if _h_bot > 0:
                bb_sec.manta_strip(x_pos, _div_bot, m_b, _h_bot)
    else:
        for x_pos in [bb_int_x + 2, bb_int_x + bb_int_w - 2 - m_b]:
            bb_sec.manta_strip(x_pos, bb_int_y + 2, m_b, bb_int_h - 4)
    bb_sec.leader(bb_int_x + bb_int_w - 2 - m_b, bb_int_y + m_b + 55, "Manta poliester 40 mm", direction="left")

    # Travessas — desenhadas genericamente a partir da geometria única compartilhada
    _draw_subwoofer_braces_2d(bb_sec, s, "bb", sub_driver_key)

    # Sub driver(s) near front panel (same as A-A: int_x + 20)
    cx = bb_int_x + 20
    # Bornes: one per driver/chamber, on back panel inner edge
    bb_term_x = 10 + s.depth - s.panel - 6
    for i, x in enumerate(s.driver_centers_x):
        cy = bb_y0 + x
        bb_sec.circle(cx, cy, 50, fill="#fff", stroke="#000", stroke_width=0.5)
        label = "Sub (central)" if s.num_drivers == 1 else f"Sub {'A' if i == 0 else 'B'} ({'esquerdo' if i == 0 else 'direito'})"
        bb_sec.text(cx, cy + 58, label, font_size=FONTS.annotation, text_anchor="middle")
        bb_sec.rect(bb_term_x - 4, cy - 6, 8, 12, fill="#d5f5e3", stroke="#1e8449", stroke_width=0.4)
    if s.num_drivers == 1:
        bb_sec.line(cx, bb_y0 + s.driver_centers_x[0] - 50, cx, bb_y0 + s.driver_centers_x[0] - 56, stroke="#999", stroke_width=0.3, stroke_dasharray="6,3")
        bb_sec.text(cx, bb_y0 + s.driver_centers_x[0] - 60, "Montado no painel frontal", font_size=FONTS.leader, fill="#333", font_family="Courier New", text_anchor="middle")
        bb_sec.leader(bb_term_x, bb_y0 + s.driver_centers_x[0] + 14, "Borne (1)")
    else:
        bb_sec.line(cx, bb_y0 + s.driver_centers_x[0] - 50, cx, bb_y0 + s.driver_centers_x[0] - 56, stroke="#999", stroke_width=0.3, stroke_dasharray="6,3")
        bb_sec.text(cx, bb_y0 + s.driver_centers_x[0] - 60, "Montados no painel frontal", font_size=FONTS.leader, fill="#333", font_family="Courier New", text_anchor="middle")
        bb_sec.leader(bb_term_x, bb_y0 + s.driver_centers_x[0] + 14, "Bornes (1 por camara)")

    # Dimensions
    bb_sec.dim_h(10, 10 + s.depth, bb_y0 + s.width, f"{s.depth:.0f}")
    bb_sec.dim_h(10, 10 + s.front, bb_y0 + s.width + 12, f"{s.front:.0f}")
    bb_sec.dim_h(10 + s.depth - s.panel, 10 + s.depth, bb_y0 + s.width + 12, f"{s.panel:.0f}")
    # Divider position dimension (dual chamber only)
    if s.has_divider:
        bb_sec.dim_v(10 + s.depth + 12, bb_y0 + s.panel, div_y, f"Y divisoria {div_y - bb_y0:.0f}")
        bb_sec.dim_v(10 + s.depth + 12, div_y + s.divider, bb_y0 + s.width - s.panel, f"Y livre {bb_y0 + s.width - s.panel - div_y - s.divider:.0f}")

    return {"aa": aa, "bb": bb_sec, "cc": _generate_frontal_section(s, sub_driver_key)}


def generate_center_sections(spec=None, center_driver_key="BOMBER6-100-4") -> dict[str, SectionView]:
    from models.center import CenterSpec
    s = spec if spec is not None else CenterSpec()

    # ── Corte A-A (Longitudinal) — depth × height ────────────────────────────
    aa = SectionView("Corte A-A (Longitudinal)", s.depth + 60, s.height + 60)
    aa.mdf_section(10, 10, s.depth, s.panel)
    aa.mdf_section(10, 10 + s.height - s.panel, s.depth, s.panel)
    aa.mdf_section(10, 10, s.front, s.height)
    aa.mdf_section(10 + s.depth - s.panel, 10, s.panel, s.height)

    int_x = 10 + s.front
    int_y = 10 + s.panel
    int_w = s.depth - s.front - s.panel
    int_h = s.height - 2 * s.panel
    aa.rect(int_x, int_y, int_w, int_h, fill="#f5f0e8", stroke="#000", stroke_width=0.5)

    # Manta
    m_h = _MANTA_T
    m_w = int_w - 4
    for my in [int_y + 5, int_y + int_h - m_h - 5]:
        aa.manta_strip(int_x + 2, my, m_w, m_h)
    for x_pos in [int_x + 2, int_x + int_w - 2 - m_h]:
        _h = int_h - 2 * m_h - 14
        if _h > 0:
            aa.manta_strip(x_pos, int_y + m_h + 9, m_h, _h)
    aa.leader(int_x + m_w + 4, int_y + 9, "Manta poliester 40 mm")

    driver_y = 10 + s.transducer_center_y
    aa.circle(int_x + 15, driver_y - 8, 20, fill="#fff", stroke="#000", stroke_width=0.5)
    aa.text(int_x + 15, driver_y + 18, f'{s.woofer_label} + Tweeter 1"', font_size=FONTS.annotation, text_anchor="middle")

    terminal_y = driver_y
    aa.rect(10 + s.depth - s.panel - 4, terminal_y - 7, 8, 14, fill="#d5f5e3", stroke="#1e8449", stroke_width=0.4)
    aa.line(10 + s.depth - s.panel - 4, terminal_y + 7, 10 + s.depth - s.panel - 4, terminal_y - 38, stroke="#999", stroke_width=0.3, stroke_dasharray="6,3")
    aa.text(10 + s.depth - s.panel - 4, terminal_y - 42, "Borne (painel traseiro)", font_size=FONTS.leader, fill="#333", font_family="Courier New", text_anchor="middle")
    aa.leader(10 + s.front - 2, driver_y, "Chanfro 45° atras", direction="left")
    aa.text(int_x + int_w / 2, s.height + 35, "Prof. util: {:.0f} mm ({:.0f}-{:.0f}-{:.0f})".format(s.internal_depth, s.depth, s.front, s.panel), font_size=FONTS.note, fill="#666", text_anchor="middle")

    # ── Corte B-B (Horizontal / Top) — depth × width ─────────────────────────
    bb = SectionView("Corte B-B (Horizontal)", s.depth + 40, s.width + 40)
    bb.mdf_section(10, 10, s.depth, s.panel)
    bb.mdf_section(10, 10 + s.width - s.panel, s.depth, s.panel)
    bb.mdf_section(10, 10, s.front, s.width)
    bb.mdf_section(10 + s.depth - s.panel, 10, s.panel, s.width)

    bb_int_x = 10 + s.front
    bb_int_y = 10 + s.panel
    bb_int_w = s.depth - s.front - s.panel
    bb_int_h = s.width - 2 * s.panel
    bb.rect(bb_int_x, bb_int_y, bb_int_w, bb_int_h, fill="#f5f0e8", stroke="#000", stroke_width=0.5)

    m_b = _MANTA_T
    bb.manta_strip(bb_int_x + 2, bb_int_y + 2, bb_int_w - 4, m_b)
    bb.manta_strip(bb_int_x + 2, bb_int_y + bb_int_h - 2 - m_b, bb_int_w - 4, m_b)
    bb.manta_strip(bb_int_x + 2, bb_int_y + 2, m_b, bb_int_h - 4)
    bb.manta_strip(bb_int_x + bb_int_w - 2 - m_b, bb_int_y + 2, m_b, bb_int_h - 4)

    # Drivers near front (layout-aware)
    cx_bb = bb_int_x + 30
    cy_bb = bb_int_y + bb_int_h / 2
    if s.layout == "mtm":
        bb.circle(cx_bb, cy_bb, 16, fill="#fff", stroke="#000", stroke_width=0.5)
        bb.text(cx_bb, cy_bb + 28, "Woofer L", font_size=FONTS.annotation, text_anchor="middle")
        bb.circle(cx_bb + 55, cy_bb, 12, fill="#fff", stroke="#000", stroke_width=0.5)
        bb.text(cx_bb + 55, cy_bb + 28, "Tweeter C", font_size=FONTS.annotation, text_anchor="middle")
        bb.circle(cx_bb + 110, cy_bb, 16, fill="#fff", stroke="#000", stroke_width=0.5)
        bb.text(cx_bb + 110, cy_bb + 28, "Woofer R", font_size=FONTS.annotation, text_anchor="middle")
    else:
        bb.circle(cx_bb, cy_bb, 22, fill="#fff", stroke="#000", stroke_width=0.5)
        bb.text(cx_bb, cy_bb + 28, "Woofer", font_size=FONTS.annotation, text_anchor="middle")
        bb.circle(cx_bb + 55, cy_bb, 12, fill="#fff", stroke="#000", stroke_width=0.5)
        bb.text(cx_bb + 55, cy_bb + 28, "Tweeter", font_size=FONTS.annotation, text_anchor="middle")
    bb.leader(cx_bb + 22 + 4, cy_bb, "Montados no painel frontal")
    bb.dim_h(10, 10 + s.depth, s.width + 10, f"{s.depth:.0f}")
    bb.dim_h(10, 10 + s.front, s.width + 22, f"{s.front:.0f}")

    return {"aa": aa, "bb": bb, "cc": _generate_frontal_section(s)}
