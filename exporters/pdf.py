"""PDF exporter — generates professional A3 technical drawings via ReportLab."""

import os
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor, black, grey, red, white

from core.cabinet import Cabinet
from exporters.bom import generate_bom

A3_W, A3_H = landscape(A3)
MARGIN = 10 * mm
STAMP_WIDTH = 130 * mm
STAMP_HEIGHT = 60 * mm

RED = HexColor("#cc0000")
GREY = HexColor("#999999")
LIGHT_GREY = HexColor("#f0f0f0")
MDF_COLOR = HexColor("#e8dcc8")


def _draw_stamp(c: canvas.Canvas, code: str = "",
                scale: str = "1:1") -> None:
    x = A3_W - MARGIN - STAMP_WIDTH
    y = MARGIN
    c.setStrokeColor(black)
    c.setLineWidth(0.6)
    c.rect(x, y, STAMP_WIDTH, STAMP_HEIGHT)
    rows = [
        ("PROJETO:", "AURORA 2.1"),
        ("PRANCHA:", code),
        ("REVISAO:", "A"),
        ("ESCALA:", scale),
        ("FORMATO:", "A3"),
        ("UNIDADE:", "mm"),
    ]
    row_h = STAMP_HEIGHT / len(rows)
    c.setFont("Courier-Bold", 6)
    for i, (label, value) in enumerate(rows):
        ry = y + i * row_h
        if i > 0:
            c.setStrokeColor(black)
            c.setLineWidth(0.2)
            c.line(x, ry, x + STAMP_WIDTH, ry)
        c.drawString(x + 3, ry + row_h * 0.3, label)
        c.setFont("Courier", 6)
        c.drawString(x + STAMP_WIDTH * 0.45, ry + row_h * 0.3, value)
        c.setFont("Courier-Bold", 6)


def _draw_page_border(c: canvas.Canvas) -> None:
    c.setStrokeColor(black)
    c.setLineWidth(0.5)
    c.rect(MARGIN, MARGIN, A3_W - 2 * MARGIN, A3_H - 2 * MARGIN)
    c.setStrokeColor(grey)
    c.setLineWidth(0.2)
    c.rect(MARGIN + 5 * mm, MARGIN + 5 * mm,
           A3_W - 2 * MARGIN - 10 * mm, A3_H - 2 * MARGIN - 10 * mm)


def _draw_sheet_title(c: canvas.Canvas, text: str, subtitle: str = "") -> None:
    c.setFont("Courier-Bold", 18)
    c.drawCentredString(A3_W / 2, A3_H - 25 * mm, text)
    if subtitle:
        c.setFont("Courier", 10)
        c.drawCentredString(A3_W / 2, A3_H - 35 * mm, subtitle)


def generate_cutlist_pdf(cabinet: Cabinet, filepath: str) -> None:
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    c = canvas.Canvas(filepath, pagesize=landscape(A3))
    _draw_page_border(c)
    _draw_sheet_title(c, f"{cabinet.code} — LISTA DE CORTE",
                      f"PROJETO AURORA 2.1 — {cabinet.name}")

    rows = generate_bom(cabinet)
    c.setFont("Courier-Bold", 7)
    x0 = MARGIN + 8 * mm
    y_start = A3_H - 55 * mm
    y = y_start
    headers = ["CODIGO", "PECA", "QTD", "DIMENSOES (mm)", "OBSERVACOES"]
    col_widths = [180, 600, 80, 500, 500]
    for i, h in enumerate(headers):
        c.drawString(x0 + sum(col_widths[:i]), y, h)
    c.setStrokeColor(black)
    c.setLineWidth(0.3)
    c.line(x0, y - 3, x0 + sum(col_widths), y - 3)
    y -= 12

    c.setFont("Courier", 6.5)
    for r in rows:
        dims = f"{r['width']:.0f}x{r['height']:.0f}x{r['thickness']:.0f}"
        vals = [r['code'], r['name'], str(r['qty']), dims, r['notes']]
        for i, v in enumerate(vals):
            c.drawString(x0 + sum(col_widths[:i]), y, v)
        y -= 9
        if y < 35 * mm:
            c.showPage()
            _draw_page_border(c)
            y = A3_H - 40 * mm

    y -= 15
    c.setFont("Courier-Bold", 8)
    c.drawString(x0, y, f"Area total de MDF: {cabinet.total_mdf_area_m2:.2f} m2")
    y -= 10
    c.drawString(x0, y, f"Massa estimada do MDF: {cabinet.total_mdf_mass_kg:.1f} kg")
    y -= 10
    c.drawString(x0, y, f"Massa total estimada: {cabinet.estimate_weight_kg():.1f} kg")

    _draw_stamp(c, code=f"{cabinet.code}-007", scale="N/A")
    c.showPage()
    c.save()


def generate_document_pdf(view, filepath: str, code: str = "",
                          title: str = "", subtitle: str = "",
                          scale: str = "N/A") -> None:
    """Render any OrthoView-based document into an A3 PDF with border and stamp."""
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    c = canvas.Canvas(filepath, pagesize=landscape(A3))
    _draw_page_border(c)
    if title:
        _draw_sheet_title(c, title, subtitle)

    content_x = MARGIN + 8 * mm
    content_y = STAMP_HEIGHT + 15 * mm
    content_w = A3_W - 2 * MARGIN - 2 * 8 * mm
    content_h = A3_H - content_y - MARGIN - 15 * mm - 8 * mm

    vscale = min(content_w / view.width, content_h / view.height, 1.0)
    vscale = max(vscale, 0.01)
    scale_f = vscale * mm

    ox = content_x + (content_w - view.width * scale_f) / 2
    oy = content_y + (content_h - view.height * scale_f) / 2

    c.saveState()
    c.translate(ox, oy)
    _draw_view_on_canvas(c, view, scale_f)
    c.restoreState()

    _draw_stamp(c, code=code, scale=scale)
    c.showPage()
    c.save()


def generate_combined_views_pdf(
    views: dict, filepath: str,
    code: str = "", title: str = "", subtitle: str = "",
    scale: str = "1:1", cols: int = 2,
) -> None:
    """Render multiple views (OrthoView/SectionView/ExplodedView) into one A3 PDF page."""
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    c = canvas.Canvas(filepath, pagesize=landscape(A3))
    _draw_page_border(c)
    if title:
        _draw_sheet_title(c, title, subtitle)

    content_x = MARGIN + 8 * mm
    content_y = STAMP_HEIGHT + 15 * mm
    content_w = A3_W - 2 * MARGIN - 2 * 8 * mm
    content_h = A3_H - content_y - MARGIN - 15 * mm - 8 * mm

    vw_list = [v.width for v in views.values()]
    vh_list = [v.height for v in views.values()]
    max_vw = max(vw_list)
    max_vh = max(vh_list)
    n = len(views)
    ncols = min(n, cols)
    rows_layout = (n + ncols - 1) // ncols
    spacing = 8 * mm

    total_w = ncols * max_vw + (ncols - 1) * 8
    scale_mm = min(content_w / (total_w * mm), content_h / ((rows_layout * max_vh + (rows_layout - 1) * 8) * mm), 1.0)
    scale_mm = max(scale_mm, 0.01)
    scale_f = scale_mm * mm

    names_order = list(views.keys())
    for idx, name in enumerate(names_order):
        view = views[name]
        col = idx % ncols
        row = idx // ncols
        ox = content_x + col * (max_vw * scale_f + spacing)
        oy = content_y + (rows_layout - 1 - row) * (max_vh * scale_f + spacing)

        c.saveState()
        c.translate(ox, oy)
        _draw_view_on_canvas(c, view, scale_f)
        c.restoreState()

        c.setFont("Courier-Bold", 8)
        label_x = ox + view.width * scale_f / 2
        label_y = oy + view.height * scale_f + 3
        c.drawCentredString(label_x, label_y, view.name)

    _draw_stamp(c, code=code, scale=scale)
    c.showPage()
    c.save()


def generate_cutplan_pdf(cabinet: Cabinet, plan, filepath: str,
                         code: str = "") -> None:
    """Render a cut plan summary as a single A3 PDF page."""
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    c = canvas.Canvas(filepath, pagesize=landscape(A3))
    _draw_page_border(c)
    title = f"{code} — PLANTA DE CORTE"
    subtitle = f"PROJETO AURORA 2.1 — {cabinet.name}"
    _draw_sheet_title(c, title, subtitle)

    x = MARGIN + 10 * mm
    y = A3_H - MARGIN - 20 * mm

    c.setFont("Courier-Bold", 10)
    c.drawString(x, y, "RESUMO DO PLANO DE CORTE")
    y -= 8 * mm

    c.setFont("Courier", 8)
    for row in [
        f"Chapa: {plan.stock_width:.0f} x {plan.stock_height:.0f} mm",
        f"Chapas necessarias: {plan.sheet_count}",
        f"Total de pecas: {plan.total_parts}",
        f"Aproveitamento: {plan.utilization:.1%}",
        f"Perda: {plan.waste_m2:.2f} m2 ({plan.waste_percent:.1f}%)",
    ]:
        c.drawString(x, y, row)
        y -= 6 * mm

    y -= 4 * mm
    c.setFont("Courier-Bold", 10)
    c.drawString(x, y, "LISTA DE PECAS")
    y -= 6 * mm

    c.setFont("Courier", 6.5)
    headers = ["Peca", "Dimensoes (mm)", "Qtd", "Area (m2)"]
    for i, h in enumerate(headers):
        c.drawString(x + i * 60, y, h)
    y -= 4 * mm
    c.line(x, y, x + 240, y)
    y -= 3 * mm

    for p in cabinet.panels:
        dims = f"{p.width:.0f}x{p.height:.0f}x{p.thickness:.0f}"
        c.drawString(x, y, p.name[:30])
        c.drawString(x + 60, y, dims)
        c.drawString(x + 130, y, str(p.quantity))
        c.drawString(x + 170, y, f"{p.area_m2 * p.quantity:.3f}")
        y -= 4 * mm
        if y < 35 * mm:
            c.showPage()
            _draw_page_border(c)
            y = A3_H - 40 * mm

    _draw_stamp(c, code=code, scale="N/A")
    c.showPage()
    c.save()


def generate_response_pdf(driver_data, volume_liters: float,
                          filepath: str, code: str = "",
                          cabinet_name: str = "") -> None:
    """Render frequency response data as a simple A3 PDF page."""
    from acoustic.calculator import sealed_box, frequency_response

    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    ac_r = sealed_box(driver_data, volume_liters)
    curve = frequency_response(ac_r, f_start=10, f_end=500, points=60)
    c = canvas.Canvas(filepath, pagesize=landscape(A3))
    _draw_page_border(c)
    title = f"{code} — RESPOSTA EM FREQUENCIA"
    _draw_sheet_title(c, title, f"PROJETO AURORA 2.1 — {cabinet_name}")

    x = MARGIN + 10 * mm
    y = A3_H - MARGIN - 20 * mm

    c.setFont("Courier-Bold", 10)
    c.drawString(x, y, "PARAMETROS DO SISTEMA")
    y -= 7 * mm
    c.setFont("Courier", 8)
    for row in [
        f"Driver: {driver_data.name}",
        f"Volume: {volume_liters:.1f} L",
        f"Fc: {ac_r.fc:.1f} Hz",
        f"Qtc: {ac_r.qtc:.3f}",
        f"F3: {ac_r.f3:.1f} Hz",
        f"Alinhamento: {ac_r.alignment}",
    ]:
        c.drawString(x, y, row)
        y -= 5 * mm

    y -= 4 * mm
    c.setFont("Courier-Bold", 10)
    c.drawString(x, y, "RESPOSTA EM FREQUENCIA (10 Hz - 500 Hz)")
    y -= 6 * mm
    c.setFont("Courier", 6.5)
    cols_x = [x, x + 80, x + 160]
    c.drawString(cols_x[0], y, "Freq (Hz)")
    c.drawString(cols_x[1], y, "SPL (dB)")
    c.drawString(cols_x[2], y, "Freq (Hz)")
    c.drawString(cols_x[1] + 80, y, "SPL (dB)")
    y -= 4 * mm
    c.line(x, y, cols_x[2] + 80, y)
    y -= 3 * mm

    half = len(curve) // 2
    for i in range(half):
        f1, spl1 = curve[i]
        f2, spl2 = curve[half + i] if half + i < len(curve) else (0, 0)
        c.drawString(cols_x[0], y, f"{f1:.0f}")
        c.drawString(cols_x[1], y, f"{spl1:.1f}")
        if f2:
            c.drawString(cols_x[2], y, f"{f2:.0f}")
            c.drawString(cols_x[1] + 80, y, f"{spl2:.1f}")
        y -= 3.5 * mm

    _draw_stamp(c, code=code, scale="N/A")
    c.showPage()
    c.save()


def generate_orthographic_pdf(cabinet: Cabinet, filepath: str,
                              views_data: dict) -> None:
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    c = canvas.Canvas(filepath, pagesize=landscape(A3))
    _draw_page_border(c)

    title = f"{cabinet.code} — VISTAS ORTOGRAFICAS"
    subtitle = f"PROJETO AURORA 2.1 — {cabinet.name}"
    _draw_sheet_title(c, title, subtitle)

    content_x = MARGIN + 8 * mm
    content_y = STAMP_HEIGHT + 15 * mm
    content_w = A3_W - 2 * MARGIN - 2 * 8 * mm
    content_h = A3_H - content_y - MARGIN - 15 * mm - 8 * mm

    vw_list = [v.width for v in views_data.values()]
    vh_list = [v.height for v in views_data.values()]
    max_vw = max(vw_list)
    max_vh = max(vh_list)
    n = len(views_data)
    cols = min(n, 2)
    rows_layout = (n + cols - 1) // cols
    spacing_mm = 8
    spacing = spacing_mm * mm

    total_w_mm = cols * max_vw + (cols - 1) * spacing_mm
    scale_mm = min((content_w / mm) / total_w_mm, 1.0)
    scale_mm = min(scale_mm,
                   ((content_h / mm) - (rows_layout - 1) * spacing_mm) / (rows_layout * max_vh))
    scale_mm = max(scale_mm, 0.01)
    scale = scale_mm * mm

    names_order = ["front", "side", "top", "rear"]
    available = [name for name in names_order if name in views_data]

    for idx, name in enumerate(available):
        view = views_data[name]
        col = idx % cols
        row = idx // cols
        ox = content_x + col * (max_vw * scale + spacing)
        oy = content_y + (rows_layout - 1 - row) * (max_vh * scale + spacing)

        c.saveState()
        c.translate(ox, oy)
        _draw_view_on_canvas(c, view, scale)
        c.restoreState()

        c.setFont("Courier-Bold", 8)
        label_x = ox + view.width * scale / 2
        label_y = oy + view.height * scale + 3
        c.drawCentredString(label_x, label_y, view.name)

    spec = cabinet.spec
    notes_y = content_y - 3 * mm
    c.setFont("Courier-Bold", 8)
    c.drawString(MARGIN + 8 * mm, notes_y, "NOTAS TECNICAS:")
    c.setFont("Courier", 7)
    note_lines = [
        f"MDF Ultra Premium 18 mm | Frente dupla: {spec.front:.0f} mm",
        f"Unidade: mm | Tolerancia geral: +/- 0.3 mm | Esquadro: +/- 0.5 mm",
        f"ESTA PRANCHA SUBSTITUI QUALQUER VERSAO ANTERIOR",
    ]
    for i, line in enumerate(note_lines):
        c.drawString(MARGIN + 8 * mm, notes_y - 10 - i * 8, line)

    _draw_stamp(c, code=f"{cabinet.code}-002", scale="1:2")
    c.showPage()
    c.save()


def _draw_view_on_canvas(c: canvas.Canvas, view, scale: float) -> None:
    vh = view.height

    for elem in view.elements:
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
            c.setStrokeColor(HexColor(stroke) if stroke.startswith("#") else black)
            if fill == "#fafafa":
                c.setFillColor(LIGHT_GREY)
            elif fill == "#e8dcc8" or fill.startswith("url(#"):
                c.setFillColor(MDF_COLOR)
            else:
                c.setFillColor(HexColor(fill) if fill.startswith("#") else white)
            c.setLineWidth(sw)
            c.rect(x, y, w, h, fill=1, stroke=1)

        elif t == "circle":
            cx = p["cx"] * scale
            cy = (vh - p["cy"]) * scale
            r = p["r"] * scale
            fill = p.get("fill", "none")
            stroke = p.get("stroke", "#000")
            sw = float(p.get("stroke_width", 0.5))
            c.setStrokeColor(HexColor(stroke) if stroke.startswith("#") else black)
            c.setFillColor(HexColor(fill) if fill.startswith("#") and fill != "none" else white)
            c.setLineWidth(sw)
            c.circle(cx, cy, r, fill=1, stroke=1)

        elif t == "line":
            x1 = p["x1"] * scale
            y1 = (vh - p["y1"]) * scale
            x2 = p["x2"] * scale
            y2 = (vh - p["y2"]) * scale
            stroke = p.get("stroke", "#000")
            sw = float(p.get("stroke_width", 0.3))
            c.setStrokeColor(HexColor(stroke) if stroke.startswith("#") else black)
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
            fs = int(p.get("font_size", 10))
            fill = p.get("fill", "#000")
            c.setFont("Courier", max(fs - 2, 6))
            c.setFillColor(HexColor(fill) if fill.startswith("#") else black)
            if p.get("text_anchor") == "middle":
                c.drawCentredString(x, y, text)
            elif p.get("text_anchor") == "end":
                c.drawRightString(x, y, text)
            else:
                c.drawString(x, y, text)

    c.setDash()
