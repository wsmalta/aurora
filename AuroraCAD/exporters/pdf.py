import os
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor, black, white

from core.cabinet import Cabinet
from exporters.bom import generate_bom
from exporters.pdf_styles import (
    PAGE_A3_W, PAGE_A3_H, PAGE_A4_W, PAGE_A4_H, LINE_HEIGHT, FONT_MONO, FONT_MONO_BOLD,
    RED, GREY, LIGHT_GREY, MDF_COLOR, BLACK, BLUE, SOFT_YELLOW,
    A3_MARGIN, A4_MARGIN, PAGE_BREAK_MARGIN, GAP, GRID,
)
from reportlab.lib.pagesizes import A3, A4, landscape
from drawings.title_block import TitleBlockData, draw_pdf_stamp
from drawings.layout_engine import A3_LAYOUT, A4_LAYOUT
from exporters.fonts import use
from exporters.table import Table, Column, TableRenderer
from exporters.output_config import DEFAULT_CONFIG

PAGE_SIZE = DEFAULT_CONFIG.page_size
MARGIN = A3_MARGIN
A3_W = PAGE_A3_W
A3_H = PAGE_A3_H
_LAYOUT = A3_LAYOUT


def set_page_size(size: str = "A3") -> None:
    global MARGIN, A3_W, A3_H, _LAYOUT, PAGE_SIZE
    PAGE_SIZE = size
    if size == "A4":
        MARGIN = A4_MARGIN
        A3_W = PAGE_A4_W
        A3_H = PAGE_A4_H
        _LAYOUT = A4_LAYOUT
    else:
        MARGIN = A3_MARGIN
        A3_W = PAGE_A3_W
        A3_H = PAGE_A3_H
        _LAYOUT = A3_LAYOUT


def advance(y: float, lines: int = 1) -> float:
    return y - lines * LINE_HEIGHT


def estimate_table_height(rows: list, header_lines: int = 2) -> float:
    return (len(rows) + header_lines) * LINE_HEIGHT


def _check_page_break(c: canvas.Canvas, y: float, margin: float = None) -> float:
    if margin is None:
        margin = PAGE_BREAK_MARGIN
    if y < margin:
        _draw_page_border(c)
        tb = TitleBlockData()
        draw_pdf_stamp(c, tb, A3_W)
        c.showPage()
        y = A3_H - MARGIN - 4 * GRID
    return y


def _check_page_break_table(c: canvas.Canvas, y: float, table_rows: list, row_height: float = None) -> float:
    if row_height is None:
        row_height = LINE_HEIGHT
    total = len(table_rows) * row_height + 2 * LINE_HEIGHT
    if y - total < PAGE_BREAK_MARGIN:
        _draw_page_border(c)
        tb = TitleBlockData()
        draw_pdf_stamp(c, tb, A3_W)
        c.showPage()
        y = A3_H - MARGIN - 4 * GRID
    return y


def _draw_graphic_scale(c: canvas.Canvas) -> None:
    """Draw a 100 mm graphic scale bar at the bottom-left of the sheet."""
    from reportlab.lib.units import mm
    x0 = MARGIN + 10 * mm
    y0 = MARGIN + 10 * mm
    total_len = 100 * mm
    c.setStrokeColor(black)
    c.setLineWidth(0.3)
    c.line(x0, y0, x0 + total_len, y0)
    c.line(x0, y0 - 1 * mm, x0, y0 + 2 * mm)
    c.line(x0 + total_len, y0 - 1 * mm, x0 + total_len, y0 + 2 * mm)
    c.setFont("Helvetica", 7)
    for i in range(0, 101, 10):
        x = x0 + i * mm
        tick_h = 2 * mm if i % 20 == 0 else 1 * mm
        c.line(x, y0 - tick_h, x, y0 + tick_h)
        if i % 40 == 0:
            c.drawCentredString(x, y0 - 4 * mm, str(i))
    c.drawString(x0 + total_len + 2, y0 - 4, "mm")


def _draw_stamp(c: canvas.Canvas, code: str = "", scale: str = "1:1") -> None:
    tb = TitleBlockData(drawing_number=code, scale=scale)
    draw_pdf_stamp(c, tb, A3_W)
    _draw_graphic_scale(c)


def _draw_page_border(c: canvas.Canvas) -> None:
    c.setStrokeColor(black)
    c.setLineWidth(0.5)
    c.rect(MARGIN, MARGIN, A3_W - 2 * MARGIN, A3_H - 2 * MARGIN)


def _draw_sheet_title(c: canvas.Canvas, text: str, subtitle: str = "",
                      title_color=None, subtitle_color=None) -> None:
    if title_color:
        use.raw(c, FONT_MONO_BOLD, 16, title_color)
    else:
        use.title(c)
    c.drawCentredString(A3_W / 2, A3_H - 5 * GRID, text)
    if subtitle:
        if subtitle_color:
            use.raw(c, FONT_MONO, 12, subtitle_color)
        else:
            use.subtitle(c)
        c.drawCentredString(A3_W / 2, A3_H - 7 * GRID, subtitle)


def _make_canvas(filepath: str) -> canvas.Canvas:
    ps = landscape(A4) if PAGE_SIZE == "A4" else landscape(A3)
    return canvas.Canvas(filepath, pagesize=ps)


def generate_cutlist_pdf(cabinet: Cabinet, filepath: str, project_name: str = "PROJETO AURORA 2.1") -> None:
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    c = _make_canvas(filepath)
    _draw_page_border(c)
    _draw_sheet_title(c, f"{cabinet.code} — LISTA DE CORTE", f"{project_name} — {cabinet.name}")

    rows_data = generate_bom(cabinet)
    x0 = MARGIN + GAP
    y = A3_H - 11 * GRID

    table = Table(
        columns=[
            Column("CODIGO", 180),
            Column("PECA", 600),
            Column("QTD", 80),
            Column("DIMENSOES (mm)", 500),
            Column("OBSERVACOES", 500),
        ],
        rows=[
            [
                r["code"],
                r["name"],
                str(r["qty"]),
                f"{r['width']:.0f}x{r['height']:.0f}x{r['thickness']:.0f}",
                r["notes"],
            ]
            for r in rows_data
        ],
    )
    y = _check_page_break_table(c, y, rows_data)
    tr = TableRenderer(c, x0, y)
    tr.draw(table)
    y = tr.y

    y = _check_page_break(c, y)
    y = advance(y, 3)
    use.body_bold(c, 9)
    c.drawString(x0, y, f"Area total de MDF: {cabinet.total_mdf_area_m2:.2f} m2")
    y = advance(y, 2)
    c.drawString(x0, y, f"Massa estimada do MDF: {cabinet.total_mdf_mass_kg:.1f} kg")
    y = advance(y, 2)
    c.drawString(x0, y, f"Massa total estimada: {cabinet.estimate_weight_kg():.1f} kg")

    _draw_stamp(c, code=f"{cabinet.code}-007", scale="N/A")
    c.showPage()
    c.save()


def _content_bbox(view):
    """Bounding box (view coords, y-down) of every element, floored to the view box.

    Labels/leaders/part_id que saem para fora do view box (ex: P0x acima da
    borda nos cortes) são incluídos para que o enquadramento no PDF não os
    jogue por cima do título da prancha.
    """
    x0 = y0 = float("inf")
    x1 = y1 = float("-inf")
    for elem in view.elements:
        p = elem.props
        if elem.type == "rect":
            ex0, ey0 = p["x"], p["y"]
            ex1, ey1 = ex0 + p["width"], ey0 + p["height"]
        elif elem.type == "circle":
            ex0, ey0 = p["cx"] - p["r"], p["cy"] - p["r"]
            ex1, ey1 = p["cx"] + p["r"], p["cy"] + p["r"]
        elif elem.type == "line":
            ex0, ey0 = min(p["x1"], p["x2"]), min(p["y1"], p["y2"])
            ex1, ey1 = max(p["x1"], p["x2"]), max(p["y1"], p["y2"])
        elif elem.type == "text":
            fs = p.get("font_size", 10)
            w = len(p.get("text", "")) * fs * 0.6
            anchor = p.get("text_anchor")
            if anchor == "middle":
                ex0, ex1 = p["x"] - w / 2, p["x"] + w / 2
            elif anchor == "end":
                ex0, ex1 = p["x"] - w, p["x"]
            else:
                ex0, ex1 = p["x"], p["x"] + w
            ey0, ey1 = p["y"] - fs, p["y"] + fs * 0.3
        elif elem.type == "hatch":
            ex0, ey0 = p["x"], p["y"]
            ex1, ey1 = ex0 + p["width"], ey0 + p["height"]
        else:
            continue
        x0 = min(x0, ex0)
        y0 = min(y0, ey0)
        x1 = max(x1, ex1)
        y1 = max(y1, ey1)
    if x0 == float("inf"):
        return 0.0, 0.0, view.width, view.height
    x0 = min(x0, 0.0)
    y0 = min(y0, 0.0)
    x1 = max(x1, view.width)
    y1 = max(y1, view.height)
    return x0, y0, x1, y1


def generate_document_pdf(
    view, filepath: str, code: str = "", title: str = "", subtitle: str = "", scale: str = "N/A",
    title_color=None, subtitle_color=None,
) -> None:
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    c = _make_canvas(filepath)
    _draw_page_border(c)
    if title:
        _draw_sheet_title(c, title, subtitle, title_color, subtitle_color)

    x0, y0, x1, y1 = _content_bbox(view)
    cw = max(x1 - x0, 1.0)
    ch = max(y1 - y0, 1.0)
    scale_f = _LAYOUT.compute_scale(cw, ch) * mm
    ox = _LAYOUT.content_x + (_LAYOUT.content_w - cw * scale_f) / 2 - x0 * scale_f
    oy = _LAYOUT.content_y + (_LAYOUT.content_h - ch * scale_f) / 2

    c.saveState()
    c.translate(ox, oy)
    _draw_view_on_canvas(c, view, scale_f, vh=y1)
    c.restoreState()

    _draw_stamp(c, code=code, scale=scale)
    c.showPage()
    c.save()


def generate_combined_views_pdf(
    views: dict,
    filepath: str,
    code: str = "",
    title: str = "",
    subtitle: str = "",
    scale: str = "1:1",
    cols: int = 2,
) -> None:
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    c = _make_canvas(filepath)
    _draw_page_border(c)
    if title:
        _draw_sheet_title(c, title, subtitle)

    cw = _LAYOUT.content_w
    ch = _LAYOUT.content_h
    cx = _LAYOUT.content_x
    cy = _LAYOUT.content_y

    bboxes = {name: _content_bbox(v) for name, v in views.items()}
    vw_list = [b[2] - b[0] for b in bboxes.values()]
    vh_list = [b[3] - b[1] for b in bboxes.values()]
    max_vw = max(vw_list)
    max_vh = max(vh_list)
    n = len(views)
    ncols = min(n, cols)
    rows_layout = (n + ncols - 1) // ncols
    spacing = GAP

    total_w = ncols * max_vw + (ncols - 1) * 8
    scale_mm = min(
        cw / (total_w * mm),
        ch / ((rows_layout * max_vh + (rows_layout - 1) * 8) * mm),
        1.0,
    )
    scale_mm = max(scale_mm, 0.01)
    scale_f = scale_mm * mm

    names_order = list(views.keys())
    for idx, name in enumerate(names_order):
        view = views[name]
        x0, y0, x1, y1 = bboxes[name]
        col = idx % ncols
        row = idx // ncols
        ox = cx + col * (max_vw * scale_f + spacing) - x0 * scale_f
        oy = cy + (rows_layout - 1 - row) * (max_vh * scale_f + spacing)

        c.saveState()
        c.translate(ox, oy)
        _draw_view_on_canvas(c, view, scale_f, vh=y1)
        c.restoreState()

        use.body_bold(c, 8)
        label_x = ox + (x1 - x0) * scale_f / 2
        label_y = oy + (y1 - y0) * scale_f + 3
        c.drawCentredString(label_x, label_y, view.name)

    _draw_stamp(c, code=code, scale=scale)
    c.showPage()
    c.save()


def generate_cutplan_pdf(cabinet: Cabinet, plan, filepath: str, code: str = "", project_name: str = "PROJETO AURORA 2.1") -> None:
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    c = _make_canvas(filepath)
    _draw_page_border(c)
    title = f"{code} — PLANTA DE CORTE"
    subtitle = f"{project_name} — {cabinet.name}"
    _draw_sheet_title(c, title, subtitle)

    x = MARGIN + 2 * GRID
    y = A3_H - MARGIN - 4 * GRID

    use.heading(c)
    c.drawString(x, y, "RESUMO DO PLANO DE CORTE")
    y = advance(y, 2)

    use.body(c, 9)
    for row in [
        f"Chapa: {plan.stock_width:.0f} x {plan.stock_height:.0f} mm",
        f"Chapas necessarias: {plan.sheet_count}",
        f"Total de pecas: {plan.total_parts}",
        f"Aproveitamento: {plan.utilization:.1%}",
        f"Perda: {plan.waste_m2:.2f} m2 ({plan.waste_percent:.1f}%)",
    ]:
        y = _check_page_break(c, y)
        c.drawString(x, y, row)
        y = advance(y, 1.5)

    y = _check_page_break(c, y)
    y = advance(y, 1)
    use.heading(c)
    c.drawString(x, y, "LISTA DE PECAS")
    y = advance(y, 2)

    table = Table(
        columns=[
            Column("Peca", 120),
            Column("Dimensoes (mm)", 70),
            Column("Qtd", 40),
            Column("Area (m2)", 70),
        ],
        rows=[
            [
                p.name[:30],
                f"{p.width:.0f}x{p.height:.0f}x{p.thickness:.0f}",
                str(p.quantity),
                f"{p.area_m2 * p.quantity:.3f}",
            ]
            for p in cabinet.panels
        ],
    )
    y = _check_page_break_table(c, y, cabinet.panels)
    tr = TableRenderer(c, x, y)
    tr.draw(table)
    y = tr.y

    _draw_stamp(c, code=code, scale="N/A")
    c.showPage()
    c.save()


def generate_response_pdf(
    driver_data, volume_liters: float, filepath: str, code: str = "", cabinet_name: str = "", project_name: str = "PROJETO AURORA 2.1"
) -> None:
    from acoustic.calculator import sealed_box, frequency_response

    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    ac_r = sealed_box(driver_data, volume_liters)
    curve = frequency_response(ac_r, f_start=10, f_end=500, points=60)
    c = _make_canvas(filepath)
    _draw_page_border(c)
    title = f"{code} — RESPOSTA EM FREQUENCIA"
    _draw_sheet_title(c, title, f"{project_name} — {cabinet_name}")

    x_left = MARGIN + 2 * GRID
    x_right = x_left + 290
    y0 = A3_H - MARGIN - 4 * GRID - 48

    # ── Left column: system parameters ──────────────────────────────────────
    use.heading(c)
    c.drawString(x_left, y0, "PARAMETROS DO SISTEMA")
    y = advance(y0, 2)
    use.body(c, 9)
    for row in [
        f"Driver: {driver_data.name}",
        f"Volume: {volume_liters:.1f} L",
        f"Fc: {ac_r.fc:.1f} Hz",
        f"Qtc: {ac_r.qtc:.3f}",
        f"F3: {ac_r.f3:.1f} Hz",
        f"Alinhamento: {ac_r.alignment}",
    ]:
        c.drawString(x_left, y, row)
        y = advance(y, 1.8)

    # ── Right column: frequency table ──────────────────────────────────────
    half = len(curve) // 2
    freq_rows = []
    for i in range(half):
        f1, spl1 = curve[i]
        f2, spl2 = curve[half + i] if half + i < len(curve) else ("", "")
        freq_rows.append([f"{f1:.0f}", f"{spl1:.1f}", f"{f2:.0f}", f"{spl2:.1f}" if f2 else ""])

    use.heading(c)
    c.drawString(x_right, y0, "RESPOSTA EM FREQUENCIA (10 Hz - 500 Hz)")
    y2 = advance(y0, 2)

    table = Table(
        columns=[
            Column("Freq (Hz)", 27, align="right"),
            Column("SPL (dB)", 27, align="right"),
            Column("Freq (Hz)", 27, align="right"),
            Column("SPL (dB)", 27, align="right"),
        ],
        rows=freq_rows,
    )
    tr = TableRenderer(c, x_right, y2, row_height=3.5 * mm)
    tr.draw(table)

    _draw_stamp(c, code=code, scale="N/A")
    c.showPage()
    c.save()


def generate_orthographic_pdf(cabinet: Cabinet, filepath: str, views_data: dict, project_name: str = "PROJETO AURORA 2.1", material: str = "MDF Ultra Premium 18 mm") -> None:
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    c = _make_canvas(filepath)
    _draw_page_border(c)

    title = f"{cabinet.code} — VISTAS ORTOGRAFICAS"
    subtitle = f"{project_name} — {cabinet.name}"
    _draw_sheet_title(c, title, subtitle)

    cw = _LAYOUT.content_w
    ch = _LAYOUT.content_h
    cx = _LAYOUT.content_x
    cy = _LAYOUT.content_y

    row_gap = 14 * mm
    vw_list = [v.width for v in views_data.values()]
    vh_list = [v.height for v in views_data.values()]
    max_vw = max(vw_list)
    max_vh = max(vh_list)
    n = len(views_data)
    ncols = min(n, 2)
    rows_layout = (n + ncols - 1) // ncols

    total_w_mm = ncols * max_vw + (ncols - 1) * GAP / mm
    scale_mm = min((cw / mm) / total_w_mm, 1.0)
    scale_mm = min(
        scale_mm, ((ch / mm) - (rows_layout - 1) * row_gap / mm) / (rows_layout * max_vh)
    )
    scale_mm = max(scale_mm, 0.01)
    scale = scale_mm * mm

    names_order = ["front", "side", "top", "rear"]
    available = [name for name in names_order if name in views_data]

    for idx, name in enumerate(available):
        view = views_data[name]
        col = idx % ncols
        row = idx // ncols
        ox = cx + col * (max_vw * scale + GAP)
        oy = cy + (rows_layout - 1 - row) * (max_vh * scale + row_gap)

        c.saveState()
        c.translate(ox, oy)
        _draw_view_on_canvas(c, view, scale)
        c.restoreState()

        use.body_bold(c, 8)
        label_x = ox + view.width * scale / 2
        label_y = oy + view.height * scale + 3
        c.drawCentredString(label_x, label_y, view.name)

    spec = cabinet.spec
    notes_y = cy - 6 * mm
    use.body_bold(c, 8)
    c.drawString(MARGIN + GAP, notes_y, "NOTAS TECNICAS:")
    use.note(c)
    note_lines = [
        f"{material} | Frente dupla: {spec.front:.0f} mm",
        f"Unidade: mm | Tolerancia geral: +/- 0.3 mm | Esquadro: +/- 0.5 mm",
        f"ESTA PRANCHA SUBSTITUI QUALQUER VERSAO ANTERIOR",
    ]
    for i, line in enumerate(note_lines):
        c.drawString(MARGIN + GAP, notes_y - 10 - i * 9, line)

    _draw_stamp(c, code=f"{cabinet.code}-002", scale="1:2")
    c.showPage()
    c.save()


def _safe_hex(color_str: str, default=white):
    if not color_str or not isinstance(color_str, str) or not color_str.startswith("#"):
        return default
    c = color_str.strip()
    if len(c) == 4:
        c = f"#{c[1]*2}{c[2]*2}{c[3]*2}"
    try:
        return HexColor(c)
    except Exception:
        return default


def _draw_view_on_canvas(c: canvas.Canvas, view, scale: float, vh: float = None) -> None:
    if vh is None:
        vh = view.height

    def _draw(elem) -> None:
        t = elem.type
        p = elem.props

        if t == "rect":
            x = p["x"] * scale
            y = (vh - p["y"] - p["height"]) * scale
            w = p["width"] * scale
            h = p["height"] * scale
            fill = p.get("fill", "none")
            stroke = p.get("stroke", "#000")
            sw = float(p.get("stroke_width", 0.5))
            # fill="none" deve desenhar apenas o contorno — antes virava um
            # retângulo branco opaco que cobria a manta/as travessas atrás.
            if fill in (None, "none", "transparent"):
                if stroke != "none":
                    c.setStrokeColor(_safe_hex(stroke, black))
                    c.setLineWidth(sw)
                    c.rect(x, y, w, h, fill=0, stroke=1)
                else:
                    c.rect(x, y, w, h, fill=0, stroke=0)
                return
            if fill == "#fafafa":
                c.setFillColor(LIGHT_GREY)
            elif fill == "#e8dcc8" or fill.startswith("url(#"):
                c.setFillColor(MDF_COLOR)
            else:
                c.setFillColor(_safe_hex(fill, white))
            if stroke != "none":
                c.setStrokeColor(_safe_hex(stroke, black))
                c.setLineWidth(sw)
                c.rect(x, y, w, h, fill=1, stroke=1)
            else:
                c.rect(x, y, w, h, fill=1, stroke=0)

        elif t == "circle":
            cx = p["cx"] * scale
            cy = (vh - p["cy"]) * scale
            r = p["r"] * scale
            fill = p.get("fill", "none")
            stroke = p.get("stroke", "#000")
            sw = float(p.get("stroke_width", 0.5))
            c.setStrokeColor(_safe_hex(stroke, black))
            c.setLineWidth(sw)
            if p.get("stroke_dasharray"):
                parts = p["stroke_dasharray"].split(",")
                c.setDash(int(parts[0]), int(parts[1]) if len(parts) > 1 else 2)
            else:
                c.setDash()
            if fill == "none":
                c.circle(cx, cy, r, fill=0, stroke=1)
            else:
                c.setFillColor(_safe_hex(fill, white))
                c.circle(cx, cy, r, fill=1, stroke=1)

        elif t == "line":
            x1 = p["x1"] * scale
            y1 = (vh - p["y1"]) * scale
            x2 = p["x2"] * scale
            y2 = (vh - p["y2"]) * scale
            stroke = p.get("stroke", "#000")
            sw = float(p.get("stroke_width", 0.3))
            c.setStrokeColor(_safe_hex(stroke, black))
            c.setLineWidth(sw)
            if p.get("stroke_dasharray"):
                parts = p["stroke_dasharray"].split(",")
                c.setDash(int(parts[0]), int(parts[1]) if len(parts) > 1 else 2)
            else:
                c.setDash()
            c.line(x1, y1, x2, y2)

        elif t == "text":
            x = p["x"] * scale
            y = (vh - p["y"]) * scale
            text = p.get("text", "")
            fs = max(int(round(p.get("font_size", 10) * scale)), 1)
            fill = p.get("fill", "#000")
            use.raw(c, FONT_MONO_BOLD, fs)
            c.setFillColor(_safe_hex(fill, black))
            if p.get("text_anchor") == "middle":
                c.drawCentredString(x, y, text)
            elif p.get("text_anchor") == "end":
                c.drawRightString(x, y, text)
            else:
                c.drawString(x, y, text)

    def _elem_type(elem) -> str:
        return elem.type if hasattr(elem, "type") else elem.get("type", "")

    for elem in view.elements:
        if _elem_type(elem) != "text":
            _draw(elem)
    for elem in view.elements:
        if _elem_type(elem) == "text":
            _draw(elem)

    c.setDash()
