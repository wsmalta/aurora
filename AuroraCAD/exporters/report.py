"""Relatório técnico — Professional A4 technical report via ReportLab.

Generates a multi-page PDF with:
  - Cover page
  - Technical specifications
  - Acoustic analysis
  - Materials / finishing info
  - Cut plan summary
  - Assembly notes
"""

import os
from datetime import date
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.colors import HexColor, black, white
from reportlab.pdfgen import canvas
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import Paragraph
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from core.cabinet import Cabinet
from models.satellite import SatelliteCabinet
from models.subwoofer import SubwooferCabinet
from models.center import CenterCabinet
from models.atmos import AtmosCabinet
from cut_plan.optimizer import optimize, report as cutplan_report
from acoustic.calculator import sealed_box, system_summary, DRIVERS, net_driver_volume_liters
from exporters.fonts import use
from exporters.fonts import use
from exporters.pdf_styles import (
    PAGE_A4_W, PAGE_A4_H, LINE_HEIGHT,
    FONT_MONO, FONT_MONO_BOLD, FONT_MONO_OBLIQUE,
    RED, DARK, GREY, LIGHT_BG, BLUE, A4_MARGIN,
)

PAGE_W, PAGE_H = PAGE_A4_W, PAGE_A4_H
MARGIN = A4_MARGIN
LIGHT = LIGHT_BG

PARAGRAPH_STYLE = ParagraphStyle(
    "BodyText",
    fontName=FONT_MONO,
    fontSize=8,
    leading=LINE_HEIGHT,
    textColor=DARK,
)

styles = getSampleStyleSheet()


def advance(y: float, lines: int = 1) -> float:
    """Advance Y position by consistent line height."""
    return y - lines * LINE_HEIGHT


def _check_page_break(c: canvas.Canvas, y: float, min_y: float, page_num: int, total: int) -> float:
    """Check if page break needed, add footer and new page if so."""
    if y < min_y:
        _footer(c, page_num, total)
        c.showPage()
        return PAGE_H - MARGIN - 5 * mm
    return y


def _draw_multiline(c: canvas.Canvas, lines: list, x: float, y: float, font_name: str = FONT_MONO, font_size: int = 8, leading: float = None) -> float:
    """Draw multiple lines using TextObject with proper leading."""
    if leading is None:
        leading = font_size * 1.3
    text = c.beginText()
    text.setTextOrigin(x, y)
    text.setFont(font_name, font_size)
    text.setLeading(leading)
    for line in lines:
        text.textLine(line)
    c.drawText(text)
    return text.getY()


def _footer(c: canvas.Canvas, page_num: int, total: int, project_name: str = "PROJETO AURORA 2.1", project_subtitle: str = "SISTEMA HI-FI 2.1 PASSIVO") -> None:
    c.saveState()
    c.setStrokeColor(GREY)
    c.setLineWidth(0.3)
    c.line(MARGIN, 12 * mm, PAGE_W - MARGIN, 12 * mm)
    use.note(c)
    c.setFillColor(GREY)
    c.drawString(MARGIN, 5 * mm, f"{project_name} — {project_subtitle}")
    c.drawRightString(PAGE_W - MARGIN, 5 * mm, f"Pagina {page_num}/{total}")
    c.restoreState()


def _check_page_break(c: canvas.Canvas, y: float, min_y: float, page_num: int, total: int, project_name: str = "PROJETO AURORA 2.1", project_subtitle: str = "SISTEMA HI-FI 2.1 PASSIVO") -> float:
    """Check if page break needed, add footer and new page if so."""
    if y < min_y:
        _footer(c, page_num, total, project_name, project_subtitle)
        c.showPage()
        return PAGE_H - MARGIN - 5 * mm
    return y


def _cover(c: canvas.Canvas, cabinet: Cabinet, project_name: str = "PROJETO AURORA 2.1", project_subtitle: str = "SISTEMA HI-FI 2.1 PASSIVO") -> None:
    c.saveState()
    c.setFillColor(BLUE)
    c.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)
    c.setFillColor(white)
    use.cover_title(c)
    c.drawCentredString(PAGE_W / 2, PAGE_H - 70 * mm, project_name)
    use.cover_subtitle(c)
    c.drawCentredString(PAGE_W / 2, PAGE_H - 85 * mm, project_subtitle)
    c.line(60 * mm, PAGE_H - 95 * mm, PAGE_W - 60 * mm, PAGE_H - 95 * mm)
    use.cover_name(c)
    c.drawCentredString(PAGE_W / 2, PAGE_H - 120 * mm, cabinet.name)
    use.cover_body(c)
    y = PAGE_H - 145 * mm
    for line in [
        f"Codigo: {cabinet.code}",
        f"Data: {date.today().strftime('%d/%m/%Y')}",
        "Revisao: A",
        "",
        "RELATORIO TECNICO",
        "Especificacoes de Projeto",
    ]:
        c.drawCentredString(PAGE_W / 2, y, line)
        y -= 7 * mm
    c.restoreState()


def _section_title(c: canvas.Canvas, text: str, y: float) -> float:
    c.saveState()
    c.setFillColor(BLUE)
    c.rect(MARGIN, y - 2 * mm, PAGE_W - 2 * MARGIN, 8 * mm, fill=1, stroke=0)
    c.setFillColor(white)
    use.section_title(c)
    c.drawString(MARGIN + 3 * mm, y + 1 * mm, text.upper())
    c.restoreState()
    return y - 14 * mm


def _field(
    c: canvas.Canvas, label: str, value: str, x: float, y: float, label_w: float = 45 * mm
) -> float:
    from reportlab.platypus import Paragraph

    use.field_label(c)
    use.body(c, 9)
    c.drawString(x, y, label)

    style = styles["Normal"]
    style.fontName = FONT_MONO
    style.fontSize = 9
    style.textColor = GREY
    style.leading = 12

    p = Paragraph(value, style)
    w, h = p.wrap(PAGE_W - 2 * MARGIN - label_w - 6 * mm, 100 * mm)
    p.drawOn(c, x + label_w, y - h + 10)
    return y - max(10, h) - 2 * mm


def _body_text(c: canvas.Canvas, text: str, x: float, y: float, font_size: int = 9) -> float:
    c.setFont(FONT_MONO, font_size)
    use.body(c, 9)
    c.drawString(x, y, text)
    return y - font_size - 2


def _draw_multiline(c: canvas.Canvas, lines: list, x: float, y: float, font_name: str = FONT_MONO, font_size: int = 8, leading: float = None) -> float:
    """Draw multiple lines using TextObject with proper leading."""
    if leading is None:
        leading = font_size * 1.3
    text = c.beginText()
    text.setTextOrigin(x, y)
    text.setFont(font_name, font_size)
    text.setLeading(leading)
    for line in lines:
        text.textLine(line)
    c.drawText(text)
    return text.getY()


def generate_report(cabinet: Cabinet, filepath: str, driver_key: str = None, material_name: str = "MDF Ultra Premium 18 mm", finish: str = "PU Preto Acetinado", project_name: str = "PROJETO AURORA 2.1", project_subtitle: str = "SISTEMA HI-FI 2.1 PASSIVO") -> None:
    """Generate technical report PDF for a cabinet."""
    from cut_plan.optimizer import optimize
    # acoustic imported at module level

    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    spec = cabinet.spec
    is_sat = isinstance(cabinet, SatelliteCabinet)
    is_cen = isinstance(cabinet, CenterCabinet)
    is_atm = isinstance(cabinet, AtmosCabinet)
    single_cab = is_sat or is_cen or is_atm
    if driver_key is None:
        driver_key = "BOMBER6-100-4" if single_cab else "BOMBER10-4"
    vol = net_driver_volume_liters(cabinet.spec)
    driver = DRIVERS[driver_key]
    ac_r = sealed_box(driver, vol)

    total_pages = 3
    c = canvas.Canvas(filepath, pagesize=A4)
    c.setTitle(f"RELATORIO TECNICO — {cabinet.name}")

    # ── Page 1: Cover ──────────────────────────────────────────────────────
    _cover(c, cabinet, project_name, project_subtitle)
    c.showPage()

    # ── Page 2: Technical specs ────────────────────────────────────────────
    y = PAGE_H - MARGIN - 5 * mm
    y = _section_title(c, "Especificacoes Tecnicas", y)
    y -= 3 * mm

    x = MARGIN + 3 * mm
    y = _field(c, "Modelo:", cabinet.name, x, y)
    y = _field(c, "Codigo:", cabinet.code, x, y)
    y = _field(c, "Tipo:", "Selado (acusticamente)", x, y)
    y = _field(c, "Material:", material_name, x, y)
    y = _field(c, "Acabamento:", finish, x, y)
    y -= 2 * mm

    y = _field(c, "Largura:", f"{spec.width:.0f} mm", x, y)
    y = _field(c, "Altura:", f"{spec.height:.0f} mm", x, y)
    y = _field(c, "Profundidade:", f"{spec.depth:.0f} mm", x, y)
    y = _field(c, "Frente dupla:", f"{spec.front:.0f} mm", x, y)
    y -= 2 * mm

    if is_sat:
        y = _field(c, "Woofer:", f'{DRIVERS[driver_key].name} (6")', x, y)
        y = _field(c, "Tweeter:", 'Dome 1"', x, y)
    elif is_cen:
        y = _field(c, "Driver:", f'{DRIVERS[driver_key].name} (6.5")', x, y)
        y = _field(c, "Configuracao:", 'Woofer + Tweeter, caixa selada', x, y)
        y = _field(c, "Volume interno:", f"{cabinet.internal_volume_liters:.1f} L", x, y)
    elif is_atm:
        y = _field(c, "Driver:", f'{DRIVERS[driver_key].name} (6.5")', x, y)
        y = _field(c, "Configuracao:", 'Atmos de teto, caixa selada compacta', x, y)
        y = _field(c, "Volume interno:", f"{cabinet.internal_volume_liters:.1f} L", x, y)
    else:
        y = _field(c, "Driver:", f'{DRIVERS[driver_key].name} (10")', x, y)
        y = _field(c, "Configuracao:", 'Dual 10", 2 camaras seladas', x, y)
        y = _field(c, "Volume/camara:", f"{cabinet.chamber_volume_liters:.1f} L", x, y)
    y -= 2 * mm

    vol_formula = cabinet.internal_volume_liters if single_cab else cabinet.chamber_volume_liters * 2
    y = _field(
        c,
        "Volume interno:",
        f"{vol_formula:.1f} L (3D: {cabinet.cad_internal_volume_liters:.1f} L)",
        x,
        y,
    )
    y = _field(c, "Volume MDF (3D):", f"{cabinet.cad_volume_liters:.1f} L", x, y)
    y = _field(c, "Area MDF:", f"{cabinet.total_mdf_area_m2:.2f} m2", x, y)
    y = _field(c, "Massa MDF:", f"{cabinet.total_mdf_mass_kg:.1f} kg", x, y)
    y = _field(c, "Massa total:", f"{cabinet.estimate_weight_kg():.1f} kg", x, y)

    y = _check_page_break(c, y, 50 * mm, 2, total_pages, project_name, project_subtitle)

    # ── Acoustic section ───────────────────────────────────────────────────
    y = advance(y, 2)
    y = _section_title(c, "Analise Acustica", y)
    y = advance(y, 1)

    y = _field(c, "Driver:", driver.name, x, y)
    y = _field(c, "Fs (livre):", f"{driver.fs:.0f} Hz", x, y)
    y = _field(c, "Qts:", f"{driver.qts:.3f}", x, y)
    y = _field(c, "Vas:", f"{driver.vas:.1f} L", x, y)
    y -= 2 * mm

    y = _field(c, "Fc (sistema):", f"{ac_r.fc:.1f} Hz", x, y)
    y = _field(c, "Qtc:", f"{ac_r.qtc:.3f}", x, y)
    y = _field(c, "F3 (-3 dB):", f"{ac_r.f3:.1f} Hz", x, y)
    y = _field(c, "Alinhamento:", ac_r.alignment, x, y)
    val = "OK" if ac_r.is_valid else "Fora da faixa ideal"
    y = _field(c, "Validacao:", val, x, y)
    y -= 3 * mm

    note_lines = [
        "O alinhamento Butterworth (Qtc = 0.707) oferece a melhor relacao entre ",
        "extensao e transient response. Valores entre 0.6 e 0.8 sao considerados ",
        "otimos para uso domestico."
    ]
    y = _body_text(c, "Nota:", x, y, 7.5)
    y = _draw_multiline(c, note_lines, x + 10 * mm, y + 2, font_name=FONT_MONO_OBLIQUE, font_size=7.5, leading=10)
    y = _check_page_break(c, y, 35 * mm, 2, total_pages, project_name, project_subtitle)
    _footer(c, 2, total_pages, project_name, project_subtitle)
    c.showPage()

    # ── Page 3: Cut plan + BOM + assembly ──────────────────────────────────
    y = PAGE_H - MARGIN - 5 * mm
    y = _section_title(c, "Planta de Corte e Montagem", y)
    y -= 3 * mm

    plan = optimize(cabinet)
    y = _field(c, "Chapa:", f"{plan.stock_width:.0f}x{plan.stock_height:.0f} mm", x, y)
    y = _field(c, "Chapas necessarias:", str(plan.sheet_count), x, y)
    y = _field(c, "Total de pecas:", str(plan.total_parts), x, y)
    y = _field(c, "Aproveitamento:", f"{plan.utilization:.1%}", x, y)
    y = _field(c, "Perda:", f"{plan.waste_m2:.2f} m2 ({plan.waste_percent:.1f}%)", x, y)
    y -= 2 * mm

    # BOM summary
    y = _check_page_break(c, y, 60 * mm, 3, total_pages, project_name, project_subtitle)
    y = _body_text(c, "Lista de materiais:", x, y, 8)
    y = advance(y, 1)
    panel_lines = []
    for p in cabinet.panels:
        panel_lines.append(f"  {p.name:25s} {p.width:5.0f}x{p.height:<5.0f}x{p.thickness:.0f} mm  x{p.quantity}")
    y = _draw_multiline(c, panel_lines, x + 3 * mm, y, font_size=7.5, leading=10)

    y = advance(y, 2)
    y = _check_page_break(c, y, 50 * mm, 3, total_pages, project_name, project_subtitle)
    y = _body_text(c, "Ordem de montagem:", x, y, 8)
    steps = [
        "1. Base + laterais + divisoria (se aplicavel)",
        "2. Topo",
        "3. Fundo",
        "4. Travessas pela abertura frontal",
        "5. Frente dupla (pre-usinada: cortes, chanfros, rebaixos)",
        "6. Acabamento: lixar, selar, pintar (PU Preto Acetinado)",
        "7. Bornes + cabos + manta acustica",
        "8. Drivers: woofer/tweeter (SAT) ou subwoofers (SUB)",
    ]
    y = _draw_multiline(c, steps, x + 3 * mm, y, font_size=7.5, leading=10)

    _footer(c, 3, total_pages)
    c.save()


def generate_system_report(filepath: str, sat_driver_key="BOMBER6-100-4", sub_driver_key="BOMBER10-4", project_name: str = "PROJETO AURORA 2.1", project_subtitle: str = "SISTEMA HI-FI 2.1 PASSIVO", material_name: str = "MDF Ultra Premium", finish: str = "PU Preto Acetinado", center_qty: int = 0, atmos_qty: int = 0, center_driver_key: str = None) -> None:
    """Generate a unified A4 PDF report for the complete Aurora 2.1 system."""
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    sat = SatelliteCabinet()
    sub = SubwooferCabinet()
    total_pages = 5
    c = canvas.Canvas(filepath, pagesize=A4)
    c.setTitle(f"RELATORIO TECNICO — {project_name}")

    composition_lines = [
        f"  2x Satelite ({DRIVERS[sat_driver_key].name})",
        f"  1x Subwoofer Dual 10 ({DRIVERS[sub_driver_key].name})",
    ]
    if center_qty and center_qty > 0:
        cen_name = DRIVERS[center_driver_key].name if center_driver_key and center_driver_key in DRIVERS else "BOMBER6-100-4"
        composition_lines.append(f"  {center_qty}x Canal Central C-100 ({cen_name})")
    if atmos_qty and atmos_qty > 0:
        composition_lines.append(f"  {atmos_qty}x Atmos A-100")

    # ── Page 1: System cover ────────────────────────────────────────────────
    c.saveState()
    c.setFillColor(BLUE)
    c.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)
    c.setFillColor(white)
    use.cover_title(c)
    c.drawCentredString(PAGE_W / 2, PAGE_H - 60 * mm, project_name)
    use.cover_subtitle(c)
    c.drawCentredString(PAGE_W / 2, PAGE_H - 75 * mm, project_subtitle)
    c.line(60 * mm, PAGE_H - 85 * mm, PAGE_W - 60 * mm, PAGE_H - 85 * mm)
    use.heading(c)
    c.drawCentredString(PAGE_W / 2, PAGE_H - 110 * mm, "RELATORIO TECNICO UNIFICADO")
    use.cover_body(c)
    y = PAGE_H - 135 * mm
    for line in [
        f"Data: {date.today().strftime('%d/%m/%Y')}",
        "Revisao: A",
        "",
        "Composicao do sistema:",
    ] + composition_lines + [
        "",
        "Documentos inclusos:",
        "  Pagina 2: Especificacoes — Satelite",
        "  Pagina 3: Especificacoes — Subwoofer",
        "  Pagina 4: Acustica e Resposta em Frequencia",
        "  Pagina 5: Planta de Corte e Montagem",
    ]:
        c.drawCentredString(PAGE_W / 2, y, line)
        y -= 6 * mm
    c.restoreState()
    _footer(c, 1, total_pages, project_name, project_subtitle)
    c.showPage()

    # ── Page 2: Satellite specs ─────────────────────────────────────────────
    y = PAGE_H - MARGIN - 5 * mm
    y = _section_title(c, f"Satelite ({DRIVERS[sat_driver_key].name}) — Especificacoes Tecnicas", y)
    y -= 3 * mm
    x = MARGIN + 3 * mm
    s = sat.spec
    for row in [
        ("Largura:", f"{s.width:.0f} mm"),
        ("Altura:", f"{s.height:.0f} mm"),
        ("Profundidade:", f"{s.depth:.0f} mm"),
        ("Volume interno:", f"{net_driver_volume_liters(sat.spec):.2f} L"),
        ("Woofer:", f'{DRIVERS[sat_driver_key].name}'),
        ("Tweeter:", 'Dome 1" poliester'),
        ("Massa total:", f"{sat.estimate_weight_kg():.1f} kg"),
        ("Painéis:", str(len(sat.panels))),
    ]:
        y = _field(c, row[0], row[1], x, y)
    y -= 3 * mm
    ac_sat = sealed_box(DRIVERS[sat_driver_key], net_driver_volume_liters(sat.spec))
    y = _section_title(c, "Satelite — Analise Acustica", y)
    y -= 3 * mm
    for row in [
        ("Fc:", f"{ac_sat.fc:.1f} Hz"),
        ("Qtc:", f"{ac_sat.qtc:.3f}"),
        ("F3:", f"{ac_sat.f3:.1f} Hz"),
        ("Alinhamento:", ac_sat.alignment),
    ]:
        y = _field(c, row[0], row[1], x, y)
    _footer(c, 2, total_pages, project_name, project_subtitle)
    c.showPage()

    # ── Page 3: Subwoofer specs ─────────────────────────────────────────────
    y = PAGE_H - MARGIN - 5 * mm
    y = _section_title(c, f"Subwoofer ({DRIVERS[sub_driver_key].name}) — Especificacoes Tecnicas", y)
    y -= 3 * mm
    s = sub.spec
    for row in [
        ("Largura:", f"{s.width:.0f} mm"),
        ("Altura:", f"{s.height:.0f} mm"),
        ("Profundidade:", f"{s.depth:.0f} mm"),
        ("Volume por camara:", f"{net_driver_volume_liters(sub.spec):.2f} L"),
        ("Driver:", f'{DRIVERS[sub_driver_key].name}'),
        ("Configuracao:", "2 camaras seladas, divisoria dupla 36 mm"),
        ("Massa total:", f"{sub.estimate_weight_kg():.1f} kg"),
        ("Paineis:", str(len(sub.panels))),
    ]:
        y = _field(c, row[0], row[1], x, y)
    y -= 3 * mm
    ac_sub = sealed_box(DRIVERS[sub_driver_key], net_driver_volume_liters(sub.spec))
    y = _section_title(c, "Subwoofer — Analise Acustica", y)
    y -= 3 * mm
    for row in [
        ("Fc:", f"{ac_sub.fc:.1f} Hz"),
        ("Qtc:", f"{ac_sub.qtc:.3f}"),
        ("F3:", f"{ac_sub.f3:.1f} Hz"),
        ("Alinhamento:", ac_sub.alignment),
    ]:
        y = _field(c, row[0], row[1], x, y)
    _footer(c, 3, total_pages, project_name, project_subtitle)
    c.showPage()

    # ── Page 4: System acoustic overview ────────────────────────────────────
    y = PAGE_H - MARGIN - 5 * mm
    y = _section_title(c, "Resposta em Frequencia do Sistema", y)
    y = advance(y, 2)
    x = MARGIN + 3 * mm
    use.body(c, 8)
    use.body(c, 8)
    acoustic_lines = [
        f"Satelite ({DRIVERS[sat_driver_key].name}) em {net_driver_volume_liters(sat.spec):.2f} L:",
        f"  Fc={ac_sat.fc:.1f} Hz  Qtc={ac_sat.qtc:.3f}  F3={ac_sat.f3:.1f} Hz  [{ac_sat.alignment}]",
        "",
        f"Subwoofer ({DRIVERS[sub_driver_key].name}) em {net_driver_volume_liters(sub.spec):.2f} L por camara:",
        f"  Fc={ac_sub.fc:.1f} Hz  Qtc={ac_sub.qtc:.3f}  F3={ac_sub.f3:.1f} Hz  [{ac_sub.alignment}]",
        "",
        "Crossover sugerido: 80-100 Hz (ativo)",
        "Crossover satelite: ~2.5 kHz (passivo, 12 dB/otava)",
        "",
        "O subwoofer opera em estereo (2 canais) com crossover",
        f"ativo externo. Cada canal alimenta uma camara selada",
        "com um driver dedicado. Os satelites sao full-range",
        "com crossover passivo interno para tweeter.",
    ]
    y = _draw_multiline(c, acoustic_lines, x, y, leading=11)
    y = advance(y, 2)

    y = _check_page_break(c, y, 50 * mm, 4, total_pages, project_name, project_subtitle)
    y = _section_title(c, "Dados Mecanicos", y)
    y = advance(y, 1)
    total_mdf = sat.total_mdf_area_m2 * 2 + sub.total_mdf_area_m2
    total_mass = sat.estimate_weight_kg() * 2 + sub.estimate_weight_kg()
    for row in [
        ("MDF total (sistema):", f"{total_mdf:.2f} m2"),
        ("Massa total (sistema):", f"{total_mass:.1f} kg"),
        ("Amplificacao:", "Externa (nao inclusa)"),
        ("Acabamento:", finish),
    ]:
        y = _field(c, row[0], row[1], x, y)
    _footer(c, 4, total_pages, project_name, project_subtitle)
    c.showPage()

    # ── Page 5: System cut plan ─────────────────────────────────────────────
    y = PAGE_H - MARGIN - 5 * mm
    y = _section_title(c, f"Planta de Corte Combinada — {project_name}", y)
    y -= 3 * mm
    from cut_plan.optimizer import optimize

    plan = optimize([sat, SatelliteCabinet(), sub])
    for row in [
        ("Chapa:", f"{plan.stock_width:.0f}x{plan.stock_height:.0f} mm"),
        ("Chapas:", str(plan.sheet_count)),
        ("Total de pecas:", str(plan.total_parts)),
        ("Aproveitamento:", f"{plan.utilization:.1%}"),
    ]:
        y = _field(c, row[0], row[1], x, y)
    y = advance(y, 2)
    use.field_label(c)
    c.drawString(x, y, "Notas finais:")
    y = advance(y, 1)
    use.note(c)
    c.setFillColor(GREY)
    notes = [
        "Todas as cotas em milimetros. Tolerancia geral: +/- 0.3 mm",
        f"{material_name}. Frente dupla em todos os modulos",
        "Este relatorio substitui as versoes individuais SAT-011, SUB-011",
    ]
    y = _draw_multiline(c, notes, x + 3 * mm, y, font_size=7, leading=9)
    _footer(c, 5, total_pages, project_name, project_subtitle)
    c.save()
