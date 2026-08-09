"""Cut plan optimizer â€” nests cabinet panels onto standard MDF sheets.

Uses rectpack with MaxRects BSSF algorithm. Produces:
  - Optimised nesting layout
  - Material utilisation report
  - DXF cutting plan (one file per sheet)
"""

from dataclasses import dataclass, field
import rectpack

from core.panel import Panel
from core.cabinet import Cabinet
from config.master_spec import MDF_NOMINAL

STOCK_SHEETS: list[tuple[float, float]] = [
    (2750, 1830),
    (2200, 1600),
    (1850, 1250),
    (1600, 600),
    (1200, 600),
]

KERF = 3


@dataclass
class CutPanel:
    name: str
    width: float
    height: float
    quantity: int = 1
    rid: int = 0

    @property
    def area_m2(self) -> float:
        return self.width * self.height / 1_000_000


@dataclass
class PlacedRect:
    name: str
    x: float
    y: float
    width: float
    height: float
    rotated: bool = False
    thickness: float = 18

    @property
    def area_m2(self) -> float:
        return self.width * self.height / 1_000_000


@dataclass
class CutSheet:
    sheet_index: int
    sheet_width: float
    sheet_height: float
    panels: list[PlacedRect] = field(default_factory=list)

    @property
    def used_area_m2(self) -> float:
        return sum(p.area_m2 for p in self.panels)

    @property
    def total_area_m2(self) -> float:
        return self.sheet_width * self.sheet_height / 1_000_000

    @property
    def utilization(self) -> float:
        return self.used_area_m2 / self.total_area_m2 if self.total_area_m2 > 0 else 0.0

    @property
    def part_count(self) -> int:
        return len(self.panels)


@dataclass
class CutPlan:
    cabinet_name: str
    sheets: list[CutSheet] = field(default_factory=list)
    stock_width: float = 2750
    stock_height: float = 1830
    total_parts: int = 0
    total_area_used_m2: float = 0.0
    total_area_stock_m2: float = 0.0

    @property
    def sheet_count(self) -> int:
        return len(self.sheets)

    @property
    def utilization(self) -> float:
        if self.total_area_stock_m2 == 0:
            return 0.0
        return self.total_area_used_m2 / self.total_area_stock_m2

    @property
    def waste_m2(self) -> float:
        return self.total_area_stock_m2 - self.total_area_used_m2

    @property
    def waste_percent(self) -> float:
        return (1.0 - self.utilization) * 100.0


def _build_cut_panels(cabinets: list[Cabinet]) -> list[CutPanel]:
    panels: list[CutPanel] = []
    code_counts = {}
    for cab in cabinets:
        code_counts[cab.code] = code_counts.get(cab.code, 0) + 1

    code_indices = {}
    for cab in cabinets:
        if code_counts[cab.code] > 1:
            idx = code_indices.get(cab.code, 0) + 1
            code_indices[cab.code] = idx
            prefix = f"{cab.code}{idx}"
        else:
            prefix = cab.code

        for p in cab.panels:
            w, h = p.width, p.height
            if w < h:
                w, h = h, w
            for _ in range(p.quantity):
                panels.append(
                    CutPanel(
                        name=f"{prefix}/{p.name}",
                        width=w + KERF,
                        height=h + KERF,
                    )
                )
    return panels


def _try_sheet(panels: list[CutPanel], sw: float, sh: float) -> CutPlan | None:
    packer = rectpack.newPacker(rotation=True)
    packer.add_bin(int(sw), int(sh))
    for i, p in enumerate(panels):
        packer.add_rect(int(p.width), int(p.height), rid=i)
    packer.pack()

    packer2 = rectpack.newPacker(rotation=True)
    packer2.add_bin(int(sh), int(sw))
    for i, p in enumerate(panels):
        packer2.add_rect(int(p.width), int(p.height), rid=i)
    packer2.pack()

    chosen = packer if len(list(packer)) <= len(list(packer2)) else packer2

    bins = list(chosen)
    if not bins:
        return None

    total_unplaced = sum(1 for b in bins for _ in b)

    if total_unplaced < len(panels):
        return None

    plan = CutPlan(
        cabinet_name=" + ".join(set(p.name.split("/")[0] for p in panels)),
        stock_width=sw,
        stock_height=sh,
        total_parts=len(panels),
        total_area_used_m2=sum((p.width - KERF) * (p.height - KERF) / 1_000_000 for p in panels),
        total_area_stock_m2=len(bins) * sw * sh / 1_000_000,
    )

    for sheet_idx, abin in enumerate(bins):
        sheet = CutSheet(
            sheet_index=sheet_idx,
            sheet_width=abin.width,
            sheet_height=abin.height,
        )
        for rect in abin:
            orig = panels[rect.rid]
            placed = PlacedRect(
                name=orig.name,
                x=rect.x,
                y=rect.y,
                width=rect.width - KERF,
                height=rect.height - KERF,
                rotated=(rect.width != orig.width) or (rect.height != orig.height),
                thickness=getattr(orig, "thickness", 18),
            )
            sheet.panels.append(placed)
        plan.sheets.append(sheet)

    return plan


def optimize(
    cabinets: Cabinet | list[Cabinet], sheet_width: float = 0, sheet_height: float = 0
) -> CutPlan:
    """Nest panels onto MDF sheets. Auto-selects best sheet size if not given."""
    if not isinstance(cabinets, list):
        cabinets = [cabinets]

    panels = _build_cut_panels(cabinets)
    if not panels:
        return CutPlan(cabinet_name="Sistema", sheets=[], total_parts=0, total_area_stock_m2=0.0, total_area_used_m2=0.0)

    total_net = sum((p.width - KERF) * (p.height - KERF) for p in panels)

    if sheet_width and sheet_height:
        candidates = [(sheet_width, sheet_height)]
    else:
        candidates = sorted(STOCK_SHEETS, key=lambda s: s[0] * s[1])

    plans: list[CutPlan] = []
    for sw, sh in candidates:
        if sw * sh < total_net:
            continue
        p = _try_sheet(panels, sw, sh)
        if p is not None:
            plans.append(p)

    if not plans:
        w = max(p.width for p in panels) + 20
        h = sum(p.height for p in panels) + len(panels) * KERF + 20
        if h > 3000:
            h = 1830
            w = max(w, 2750)
        fallback = _try_sheet(panels, w, h)
        if fallback:
            plans.append(fallback)

    if not plans:
        fallback = _try_sheet(panels, 2750, 1830)
        if fallback:
            plans.append(fallback)

    if not plans:
        return CutPlan(cabinet_name="Sistema", sheets=[], total_parts=len(panels), total_area_stock_m2=0.0, total_area_used_m2=0.0)

    best = min(plans, key=lambda p: p.total_area_stock_m2)
    return best


def plan_to_layout(plan: CutPlan) -> list[list[dict]]:
    """Serialize a CutPlan's panel positions for persistence in a profile."""
    return [
        [
            {
                "name": p.name,
                "x": p.x,
                "y": p.y,
                "width": p.width,
                "height": p.height,
                "rotated": p.rotated,
            }
            for p in sheet.panels
        ]
        for sheet in plan.sheets
    ]


def apply_layout(plan: CutPlan, layout: list[list[dict]] | None) -> None:
    """Re-apply a saved manual layout by matching panel names within each sheet index.

    Handles duplicate names (e.g. satellite braces with ``quantity=2``): panels are
    matched by name AND occurrence order, so every saved panel position is restored
    (a plain ``{name: panel}`` dict would collapse duplicates and lose positions).
    """
    if not layout:
        return
    for si, saved_sheet in enumerate(layout):
        if si >= len(plan.sheets):
            break
        by_name: dict[str, list] = {}
        for p in plan.sheets[si].panels:
            by_name.setdefault(p.name, []).append(p)
        seen: dict[str, int] = {}
        for sp in saved_sheet:
            name = sp.get("name")
            if not name or name not in by_name:
                continue
            occ = seen.get(name, 0)
            seen[name] = occ + 1
            if occ >= len(by_name[name]):
                continue
            panel = by_name[name][occ]
            panel.x = float(sp.get("x", panel.x))
            panel.y = float(sp.get("y", panel.y))
            panel.width = float(sp.get("width", panel.width))
            panel.height = float(sp.get("height", panel.height))
            panel.rotated = bool(sp.get("rotated", panel.rotated))


def _permissive_svg_validator(dwg):
    """Habilita atributos data-* (ex: data-pos-id) no svgwrite sem quebrar a validação."""
    from svgwrite.validator2 import Full11Validator

    class _PermissiveValidator(Full11Validator):
        def is_valid_svg_attribute(self, elementname, attributename):
            if attributename.startswith("data-"):
                return True
            return super().is_valid_svg_attribute(elementname, attributename)

        def check_svg_attribute_value(self, elementname, attributename, value):
            if attributename.startswith("data-"):
                return
            return super().check_svg_attribute_value(elementname, attributename, value)

    dwg.validator = _PermissiveValidator()
    return dwg


def _render_cutplan_svg(plan: CutPlan, title: str = "", style=None, interactive=False) -> str:
    """Render a CutPlan to SVG string. Returns SVG XML content."""
    import svgwrite
    import re
    from drawings.config import CutPlanStyle

    if style is None:
        style = CutPlanStyle()

    W = style.output_width
    H = style.output_height
    mx = style.margin
    ca_x, ca_y = mx, 32
    ca_w = W - 2 * mx
    ca_h = H - ca_y - 10 - 60 - 4

    dwg = svgwrite.Drawing(size=(f"{W}mm", f"{H}mm"), viewBox=f"0 0 {W} {H}")
    _permissive_svg_validator(dwg)
    dwg.defs.add(dwg.style("text { font-family: Courier New, monospace; }"))

    dwg.add(dwg.rect((mx, mx), (W - 2 * mx, H - 2 * mx), fill="none", stroke="#000", stroke_width=0.5))

    y_offset = ca_y
    margin = 10
    colors = style.colors
    panel_meta = []

    # titulo principal
    _ov_title = getattr(style, 'text_overrides', {}).get("title", {})
    _tx = _ov_title.get("x", W / 2 + _ov_title.get("dx", 0))
    _ty = _ov_title.get("y", 22 + _ov_title.get("dy", 0))
    _t_title = dwg.text(
        title or f"PLANTA DE CORTE — {plan.cabinet_name}",
        insert=(_tx, _ty),
        text_anchor="middle",
        font_size=_ov_title.get("font_size", style.font_size_title),
        font_weight="bold",
    )
    _t_title.attribs['data-text-id'] = 'title'
    _t_title.attribs['data-text-prop'] = 'font_size_title'
    _t_title.attribs['class'] = 'drg-text'
    dwg.add(_t_title)
    for sheet_idx, sheet in enumerate(plan.sheets):
        sw, sh = sheet.sheet_width, sheet.sheet_height
        scale = min((ca_w - margin) / sw, (ca_h - 5 - margin) / sh, 1.0)
        display_w = sw * scale
        display_h = sh * scale
        ox = ca_x
        oy = y_offset

        dwg.add(dwg.rect((ox, oy), (display_w, display_h), fill="none", stroke="#000", stroke_width=0.8))

        header_txt = (
            f"Chapa {sheet_idx + 1}: {sw:.0f}x{sh:.0f} mm"
            f"  |  {sheet.part_count} pecas  |  {sheet.utilization:.1%}"
        )
        _ov_hdr = getattr(style, 'text_overrides', {}).get(f"header_{sheet_idx}", {})
        _hx = _ov_hdr.get("x", ox + display_w / 2 + _ov_hdr.get("dx", 0))
        _hy = _ov_hdr.get("y", oy + display_h + 4 + _ov_hdr.get("dy", 0))
        _t_hdr = dwg.text(
            header_txt,
            insert=(_hx, _hy),
            text_anchor="middle",
            font_size=_ov_hdr.get("font_size", style.font_size_header),
            font_weight="bold",
        )
        _t_hdr.attribs['data-text-id'] = f'header_{sheet_idx}'
        _t_hdr.attribs['data-text-prop'] = 'font_size_header'
        _t_hdr.attribs['class'] = 'drg-text'
        dwg.add(_t_hdr)

        # legenda para painéis pequenos desta chapa: list of (num, name, w, h)
        sheet_legend = []
        panel_counter = [0]  # contador global de painéis numerados por chapa

        for pi, p in enumerate(sheet.panels):
            px = ox + p.x * scale
            py = oy + p.y * scale
            pw = p.width * scale
            ph = p.height * scale
            color = colors[pi % len(colors)]

            g = dwg.g(transform=f"translate({px}, {py})")
            g.attribs['class'] = 'drg-panel'
            g.add(dwg.rect((0, 0), (pw, ph), fill=color, fill_opacity=style.fill_opacity,
                           stroke=color, stroke_width=style.stroke_width))

            # classificação baseada em mm reais — estável, mas verifica se texto cabe
            w_mm, h_mm = p.width, p.height

            if style.show_labels:
                fs = style.font_size_label
                fs_dim = fs * 0.85

                # estimativa de largura do texto em unidades SVG (Courier ~0.6 * fs por char)
                name_txt = p.name[:22]
                dim_txt  = f"{w_mm:.0f}×{h_mm:.0f} mm"
                est_name_w = len(name_txt) * fs * 0.6
                est_dim_w  = len(dim_txt)  * fs_dim * 0.6
                text_fits = (est_name_w < pw * 0.92) and (ph > fs * 2.5)

                if w_mm > 100 and h_mm > 60 and text_fits:
                    # grande e texto cabe: nome (uma linha) + dimensões
                    name_y = ph / 2 - fs * 0.6
                    dim_y  = ph / 2 + fs * 0.8
                    _ovn = getattr(style, 'text_overrides', {}).get(f"label_{sheet_idx}_{pi}_name", {})
                    _t1 = dwg.text(
                        name_txt,
                        insert=(_ovn.get("x", pw / 2), _ovn.get("y", name_y)),
                        text_anchor="middle",
                        font_size=fs,
                        font_weight="bold",
                        fill=color, style="pointer-events: none;",
                    )
                    _t1.attribs['data-text-id'] = 'label'
                    _t1.attribs['data-text-prop'] = 'font_size_label'
                    _t1.attribs['data-pos-id'] = f'label_{sheet_idx}_{pi}_name'
                    _t1.attribs['class'] = 'drg-text'
                    g.add(_t1)
                    _ovd = getattr(style, 'text_overrides', {}).get(f"label_{sheet_idx}_{pi}_dim", {})
                    _t2 = dwg.text(
                        dim_txt,
                        insert=(_ovd.get("x", pw / 2), _ovd.get("y", dim_y)),
                        text_anchor="middle",
                        font_size=fs_dim,
                        font_weight="bold",
                        fill=color, style="pointer-events: none;",
                    )
                    _t2.attribs['data-text-id'] = 'label'
                    _t2.attribs['data-text-prop'] = 'font_size_label'
                    _t2.attribs['data-pos-id'] = f'label_{sheet_idx}_{pi}_dim'
                    _t2.attribs['class'] = 'drg-text'
                    g.add(_t2)
                elif w_mm > 8 and h_mm > 5:
                    # não coube ou peça pequena: número + legenda
                    panel_counter[0] += 1
                    num = panel_counter[0]
                    sheet_legend.append((num, p.name, w_mm, h_mm))
                    num_fs = max(min(pw * 0.35, ph * 0.35, fs), 1.2)
                    _ovn = getattr(style, 'text_overrides', {}).get(f"label_{sheet_idx}_{pi}_num", {})
                    _t3 = dwg.text(
                        str(num),
                        insert=(_ovn.get("x", pw / 2), _ovn.get("y", ph / 2 + num_fs * 0.35)),
                        text_anchor="middle",
                        font_size=num_fs,
                        font_weight="bold",
                        fill=color, style="pointer-events: none;",
                    )
                    _t3.attribs['data-text-id'] = 'label'
                    _t3.attribs['data-text-prop'] = 'font_size_label'
                    _t3.attribs['data-pos-id'] = f'label_{sheet_idx}_{pi}_num'
                    _t3.attribs['class'] = 'drg-text'
                    g.add(_t3)
                # menor que 8×5mm: sem texto

            dwg.add(g)
            panel_meta.append((sheet_idx, pi, f"{ox:.1f}", f"{oy:.1f}", f"{scale:.4f}", str(p.x), str(p.y), str(p.width), str(p.height), str(sw), str(sh)))

        # legenda abaixo da chapa (só se houver painéis numerados)
        if sheet_legend:
            leg_y = oy + display_h + 7  # abaixo do cabeçalho da chapa
            leg_x = ox
            leg_fs = style.font_size_label * 0.8
            leg_line_h = leg_fs * 1.6
            cols = 3
            col_w = display_w / cols
            for li, (num, name, w, h) in enumerate(sheet_legend):
                col = li % cols
                row_i = li // cols
                tx = leg_x + col * col_w + 2
                ty = leg_y + row_i * leg_line_h + leg_fs
                # abbreviate name
                short = name.split("/")[-1] if "/" in name else name
                short = short[:22]
                _ovl = getattr(style, 'text_overrides', {}).get(f"info_{sheet_idx}_{li}", {})
                _t4 = dwg.text(
                    f"{num}. {short} {w:.0f}×{h:.0f}mm",
                    insert=(_ovl.get("x", tx), _ovl.get("y", ty)),
                    font_size=leg_fs,
                    font_weight="bold",
                    fill="#444",
                    style="pointer-events: none;",
                )
                _t4.attribs['data-text-id'] = 'info'
                _t4.attribs['data-text-prop'] = 'font_size_info'
                _t4.attribs['data-pos-id'] = f'info_{sheet_idx}_{li}'
                _t4.attribs['class'] = 'drg-text'
                dwg.add(_t4)
            # extra space for legend
            leg_rows = (len(sheet_legend) + cols - 1) // cols
            y_offset += leg_rows * leg_line_h + 4
        else:
            pass  # y_offset updated below

        y_offset += display_h + style.sheet_spacing
        if y_offset > ca_h - 10:
            break

    tb_w = 130
    tb_h = 60
    x0 = W - mx - tb_w - 4
    y0 = H - mx - tb_h - 4
    dwg.add(dwg.rect((x0, y0), (tb_w, tb_h), fill="white", stroke="#000", stroke_width=0.4))
    rows = [
        ("PROJETO:", "AURORA 2.1"),
        ("PRANCHA:", title or f"CORTE-{plan.cabinet_name}"),
        ("CHAPAS:", str(plan.sheet_count)),
        ("APROVEIT.:", f"{plan.utilization:.1%}"),
        ("PERDA:", f"{plan.waste_percent:.1f}%"),
        ("FORMATO:", "A3"),
    ]
    row_h = tb_h / len(rows)
    label_col_w = tb_w * 0.38
    # grupo do carimbo — identificado via data-text-id no <g> para o modo texto
    stamp_g = dwg.g()
    stamp_g.attribs['class'] = 'drg-stamp'
    for i, (label, value) in enumerate(rows):
        ry = y0 + i * row_h
        if i > 0:
            dwg.add(dwg.line((x0, ry), (x0 + tb_w, ry), stroke="#000", stroke_width=0.15))
        stamp_g.add(
            dwg.text(label, insert=(x0 + 2, ry + row_h * 0.65),
                     font_size=style.font_size_stamp, font_weight="bold")
        )
        stamp_g.add(
            dwg.text(value, insert=(x0 + label_col_w + 2, ry + row_h * 0.65),
                     font_size=style.font_size_stamp, font_weight="bold")
        )
    dwg.add(stamp_g)

    svg_str = dwg.tostring()
    count = 0
    def _add_panel_attrs(m):
        nonlocal count
        s, i, ox, oy, sc, px, py, pw, ph, sw, sh = panel_meta[count]
        count += 1
        tag = m.group(0)
        return tag[:-1] + f' data-sheet="{s}" data-idx="{i}" data-ox="{ox}" data-oy="{oy}" data-scale="{sc}" data-x="{px}" data-y="{py}" data-width="{pw}" data-height="{ph}" data-sheet-width="{sw}" data-sheet-height="{sh}" >'
    svg_str = re.sub(r'<g\s[^>]*class="drg-panel"[^>]*>', _add_panel_attrs, svg_str)

    # inject data-text-id="stamp" into the drg-stamp group
    svg_str = svg_str.replace(
        '<g class="drg-stamp">',
        '<g class="drg-stamp" data-text-id="stamp" data-text-prop="font_size_stamp">'
    )
    return svg_str


def plan_to_svg(plan: CutPlan, filepath: str, title: str = "", style=None) -> None:
    """Export a CutPlan to SVG file."""
    svg_content = _render_cutplan_svg(plan, title, style)
    import os
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(svg_content)


def plan_to_png(plan: CutPlan, filepath: str, title: str = "") -> None:
    """Export a CutPlan to PNG using Pillow."""
    from PIL import Image, ImageDraw, ImageFont

    W, H = 1200, 900
    mx = 30
    img = Image.new("RGB", (W, H), "white")
    draw = ImageDraw.Draw(img)
    colors = [
        "#e74c3c", "#3498db", "#2ecc71", "#f39c12", "#9b59b6",
        "#1abc9c", "#e67e22", "#2c3e50", "#c0392b", "#16a085",
    ]
    try:
        font_sm = ImageFont.truetype("cour.ttf", 10)
        font_md = ImageFont.truetype("cour.ttf", 12)
        font_lg = ImageFont.truetype("cour.ttf", 14)
    except Exception:
        font_sm = ImageFont.load_default()
        font_md = font_sm
        font_lg = font_sm

    if title:
        tx = W / 2
        bb = draw.textbbox((0, 0), title, font=font_lg)
        draw.text((tx - (bb[2] - bb[0]) / 2, 8), title, fill="black", font=font_lg)

    y_offset = 45
    margin = 20
    ca_w = W - 2 * mx
    ca_h = H - 60

    for sheet_idx, sheet in enumerate(plan.sheets):
        sw, sh = sheet.sheet_width, sheet.sheet_height
        scale = min((ca_w - margin) / sw, (ca_h - 5 - margin) / sh, 1.0)
        display_w = sw * scale
        display_h = sh * scale
        ox = mx
        oy = y_offset

        draw.rectangle([ox, oy, ox + display_w, oy + display_h], outline="black", width=2)

        header = f"Chapa {sheet_idx + 1}: {sw:.0f}x{sh:.0f} mm  |  {sheet.part_count} pecas  |  {sheet.utilization:.1%}"
        hx = ox + display_w / 2
        bb = draw.textbbox((0, 0), header, font=font_md)
        draw.text((hx - (bb[2] - bb[0]) / 2, oy + display_h + 4), header, fill="black", font=font_md)

        for pi, p in enumerate(sheet.panels):
            px = ox + p.x * scale
            py = oy + p.y * scale
            pw = p.width * scale
            ph = p.height * scale
            color = colors[pi % len(colors)]

            draw.rectangle([px, py, px + pw, py + ph], fill=None, outline=color, width=2)
            draw.rectangle([px + 1, py + 1, px + pw - 1, py + ph - 1], fill=color, outline=None)

            label = p.name[:20]
            if pw > 30 and ph > 12:
                bb = draw.textbbox((0, 0), label, font=font_sm)
                lw = bb[2] - bb[0]
                lh = bb[3] - bb[1]
                lx = px + (pw - lw) / 2
                ly = py + (ph - lh) / 2
                draw.text((lx, ly), label, fill=color, font=font_sm)

        y_offset += display_h + 30
        if y_offset > H - 30:
            break

    img.save(filepath)


def plan_to_pdf_visual(plan: CutPlan, filepath: str, title: str = "") -> None:
    """Export a CutPlan to visual PDF using reportlab."""
    from reportlab.lib.pagesizes import A3
    from reportlab.pdfgen import canvas
    from reportlab.lib.colors import HexColor

    W, H = A3
    mx = 20
    c = canvas.Canvas(filepath, pagesize=A3)
    c.setFont("Courier", 8)
    c.setStrokeColor(HexColor("#000000"))

    if title:
        c.setFont("Courier", 10)
        c.drawCentredString(W / 2, H - 18, title)

    y_offset = H - 40
    margin = 20
    ca_w = W - 2 * mx
    ca_h = H - 80
    colors = [
        HexColor("#e74c3c"), HexColor("#3498db"), HexColor("#2ecc71"),
        HexColor("#f39c12"), HexColor("#9b59b6"), HexColor("#1abc9c"),
        HexColor("#e67e22"), HexColor("#2c3e50"), HexColor("#c0392b"),
        HexColor("#16a085"),
    ]

    for sheet_idx, sheet in enumerate(plan.sheets):
        sw, sh = sheet.sheet_width, sheet.sheet_height
        scale = min((ca_w - margin) / sw, (ca_h - 5 - margin) / sh, 1.0)
        display_w = sw * scale
        display_h = sh * scale
        ox = mx
        oy = y_offset - display_h

        if oy < 40:
            c.showPage()
            c.setFont("Courier", 8)
            y_offset = H - 40
            oy = y_offset - display_h

        c.setStrokeColor(HexColor("#000000"))
        c.setFillColor(HexColor("#ffffff"))
        c.setLineWidth(1.5)
        c.rect(ox, oy, display_w, display_h)

        c.setFont("Courier", 7)
        header = f"Chapa {sheet_idx + 1}: {sw:.0f}x{sh:.0f} mm  |  {sheet.part_count} pecas  |  {sheet.utilization:.1%}"
        c.drawCentredString(ox + display_w / 2, oy + display_h + 2, header)

        for pi, p in enumerate(sheet.panels):
            px = ox + p.x * scale
            py = oy + p.y * scale
            pw = p.width * scale
            ph = p.height * scale
            color = colors[pi % len(colors)]

            c.setStrokeColor(color)
            c.setFillColor(color)
            c.setLineWidth(1)
            c.rect(px, py, pw, ph, fill=1, stroke=1)

            label = p.name[:20]
            if pw > 20 and ph > 8:
                c.setFillColor(HexColor("#000000"))
                c.setFont("Courier", 5)
                c.drawCentredString(px + pw / 2, py + ph / 2 - 3, label)

        y_offset -= display_h + 20
        if y_offset < 50:
            break

    c.save()


def plan_to_dxf(plan: CutPlan, filepath: str, title: str = "") -> None:
    """Export a CutPlan to DXF."""
    from drawings.engine import DrawingContext

    with DrawingContext() as ctx:
        ctx.title_block.title = title or f"PLANTA DE CORTE â€” {plan.cabinet_name}"
        ctx.title_block.drawing_number = "CORTE-001"
        ctx.title_block.scale = "1:10"
        _panels = plan.sheets[0].panels if plan.sheets and plan.sheets[0].panels else []
        _thickness = getattr(_panels[0], 'thickness', 18) if _panels else 18
        ctx.title_block.material = f"MDF {_thickness:.0f} mm"

        y_offset = 60
        margin = 20

        for sheet in plan.sheets:
            sw, sh = sheet.sheet_width, sheet.sheet_height
            scale = min((380 - margin) / sw, (180 - margin) / sh, 1.0)
            display_w = sw * scale
            display_h = sh * scale
            ox = 20
            oy = y_offset

            ctx.rect(ox, oy, display_w, display_h, lay="THICK")
            ctx.text(
                f"Chapa {sheet.sheet_index + 1}: {sw:.0f}x{sh:.0f} mm"
                f"  |  {sheet.part_count} pecas  |  {sheet.utilization:.1%}",
                ox + display_w / 2,
                oy + display_h + 4,
                height=2.5,
                lay="TEXT",
            )

            for p in sheet.panels:
                px = ox + p.x * scale
                py = oy + p.y * scale
                pw = p.width * scale
                ph = p.height * scale

                ctx.rect(px, py, pw, ph, lay="CONTORNO")

                label = p.name
                for abbr, full in [
                    ("Frente", "Frt"),
                    ("Lateral", "Lat"),
                    ("Travessa", "Trav"),
                    ("Divisoria", "Div"),
                    ("Fundo", "Fnd"),
                    ("Topo", "Top"),
                    ("Base", "Bs"),
                    ("estrutural", "Estr"),
                    ("externa", "Ext"),
                    ("interna", "Int"),
                ]:
                    label = label.replace(full, abbr)
                label = label[:15]
                if pw > 15 and ph > 5:
                    ctx.text(label, px + pw / 2, py + ph / 2, height=1.8, lay="TEXT")

            y_offset += display_h + 20

        ctx.save_dxf(filepath)


def report(plan: CutPlan) -> str:
    lines = [
        f"  PLANTA DE CORTE â€” {plan.cabinet_name}",
        f"  {'=' * 50}",
        f"  PainÃ©is totais:  {plan.total_parts}",
        f"  Chapas ({plan.stock_width:.0f}x{plan.stock_height:.0f} mm): {plan.sheet_count}",
        f"  Ãrea Ãºtil:       {plan.total_area_used_m2:.2f} mÂ²",
        f"  Ãrea total:      {plan.total_area_stock_m2:.2f} mÂ²",
        f"  Aproveitamento:  {plan.utilization:.1%}",
        f"  Perda:           {plan.waste_m2:.2f} mÂ² ({plan.waste_percent:.1f}%)",
    ]
    for sheet in plan.sheets:
        lines.extend(
            [
                f"",
                f"  Chapa {sheet.sheet_index + 1}: {sheet.sheet_width:.0f}x{sheet.sheet_height:.0f} mm"
                f"  â€” {sheet.part_count} peÃ§as  â€”  {sheet.utilization:.1%}",
            ]
        )
        for p in sheet.panels:
            rot = " (R)" if p.rotated else ""
            lines.append(
                f"    {p.name:28s} {p.width:6.0f}x{p.height:<6.0f} mm  @ ({p.x:.0f},{p.y:.0f}){rot}"
            )
    lines.append("")
    return "\n".join(lines)

