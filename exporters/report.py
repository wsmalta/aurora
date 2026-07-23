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
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph

from core.cabinet import Cabinet
from models.satellite import SatelliteCabinet
from models.subwoofer import SubwooferCabinet
from cut_plan.optimizer import optimize, report as cutplan_report
from acoustic.calculator import sealed_box, system_summary, DRIVERS

PAGE_W, PAGE_H = A4
MARGIN = 20 * mm
RED = HexColor("#cc0000")
DARK = HexColor("#222222")
GREY = HexColor("#666666")
LIGHT = HexColor("#f5f5f5")
BLUE = HexColor("#1a5276")

styles = getSampleStyleSheet()


def _footer(c: canvas.Canvas, page_num: int, total: int) -> None:
    c.saveState()
    c.setStrokeColor(GREY)
    c.setLineWidth(0.3)
    c.line(MARGIN, 12 * mm, PAGE_W - MARGIN, 12 * mm)
    c.setFont("Courier", 7)
    c.setFillColor(GREY)
    c.drawString(MARGIN, 5 * mm, "PROJETO AURORA 2.1 — SISTEMA HI-FI 2.1 PASSIVO")
    c.drawRightString(PAGE_W - MARGIN, 5 * mm, f"Pagina {page_num}/{total}")
    c.restoreState()


def _cover(c: canvas.Canvas, cabinet: Cabinet) -> None:
    c.saveState()
    c.setFillColor(BLUE)
    c.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)
    c.setFillColor(white)
    c.setFont("Courier-Bold", 28)
    c.drawCentredString(PAGE_W / 2, PAGE_H - 70 * mm, "PROJETO AURORA 2.1")
    c.setFont("Courier", 14)
    c.drawCentredString(PAGE_W / 2, PAGE_H - 85 * mm, "SISTEMA HI-FI 2.1 PASSIVO")
    c.line(60 * mm, PAGE_H - 95 * mm, PAGE_W - 60 * mm, PAGE_H - 95 * mm)
    c.setFont("Courier-Bold", 22)
    c.drawCentredString(PAGE_W / 2, PAGE_H - 120 * mm, cabinet.name)
    c.setFont("Courier", 11)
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
    c.setFont("Courier-Bold", 11)
    c.drawString(MARGIN + 3 * mm, y + 1 * mm, text.upper())
    c.restoreState()
    return y - 14 * mm


def _field(
    c: canvas.Canvas, label: str, value: str, x: float, y: float, label_w: float = 45 * mm
) -> float:
    c.setFont("Courier-Bold", 8)
    c.setFillColor(DARK)
    c.drawString(x, y, label)
    c.setFont("Courier", 8)
    c.setFillColor(GREY)
    c.drawString(x + label_w, y, value)
    return y - 4.5 * mm


def _body_text(c: canvas.Canvas, text: str, x: float, y: float, font_size: int = 8) -> float:
    c.setFont("Courier", font_size)
    c.setFillColor(DARK)
    c.drawString(x, y, text)
    return y - font_size - 2


def generate_report(cabinet: Cabinet, filepath: str) -> None:
    """Generate technical report PDF for a cabinet."""
    from cut_plan.optimizer import optimize
    from acoustic.calculator import sealed_box, system_summary, DRIVERS

    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    spec = cabinet.spec
    is_sat = isinstance(cabinet, SatelliteCabinet)
    driver_key = "DC160-8" if is_sat else "DCS255-4"
    vol = cabinet.internal_volume_liters if is_sat else cabinet.chamber_volume_liters
    driver = DRIVERS[driver_key]
    ac_r = sealed_box(driver, vol)

    total_pages = 3
    c = canvas.Canvas(filepath, pagesize=A4)
    c.setTitle(f"RELATORIO TECNICO — {cabinet.name}")

    # ── Page 1: Cover ──────────────────────────────────────────────────────
    _cover(c, cabinet)
    c.showPage()

    # ── Page 2: Technical specs ────────────────────────────────────────────
    y = PAGE_H - MARGIN - 5 * mm
    y = _section_title(c, "Especificacoes Tecnicas", y)
    y -= 3 * mm

    x = MARGIN + 3 * mm
    y = _field(c, "Modelo:", cabinet.name, x, y)
    y = _field(c, "Codigo:", cabinet.code, x, y)
    y = _field(c, "Tipo:", "Selado (acusticamente)", x, y)
    y = _field(c, "Material:", "MDF Ultra Premium 18 mm", x, y)
    y = _field(c, "Acabamento:", "PU Preto Acetinado", x, y)
    y -= 2 * mm

    y = _field(c, "Largura:", f"{spec.width:.0f} mm", x, y)
    y = _field(c, "Altura:", f"{spec.height:.0f} mm", x, y)
    y = _field(c, "Profundidade:", f"{spec.depth:.0f} mm", x, y)
    y = _field(c, "Frente dupla:", f"{spec.front:.0f} mm", x, y)
    y -= 2 * mm

    if is_sat:
        y = _field(c, "Woofer:", 'Dayton Audio DC160-8 (6.5")', x, y)
        y = _field(c, "Tweeter:", 'Dome 1"', x, y)
    else:
        y = _field(c, "Driver:", 'Dayton Audio DCS255-4 (10")', x, y)
        y = _field(c, "Configuracao:", 'Dual 10", 2 camaras seladas', x, y)
        y = _field(c, "Volume/camara:", f"{cabinet.chamber_volume_liters:.1f} L", x, y)
    y -= 2 * mm

    vol_formula = cabinet.internal_volume_liters if is_sat else cabinet.chamber_volume_liters * 2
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

    # ── Acoustic section ───────────────────────────────────────────────────
    y -= 4 * mm
    y = _section_title(c, "Analise Acustica", y)
    y -= 3 * mm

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

    note = (
        "O alinhamento Butterworth (Qtc = 0.707) oferece a melhor relacao entre "
        "extensao e transient response. Valores entre 0.6 e 0.8 sao considerados "
        "otimos para uso domestico."
    )
    y = _body_text(c, "Nota:", x, y, 7)
    c.setFont("Courier-Oblique", 7)
    c.setFillColor(GREY)
    c.drawString(x + 10 * mm, y + 2, note[:90])
    c.drawString(x + 10 * mm, y - 4, note[90:])
    _footer(c, 2, total_pages)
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
    y = _body_text(c, "Lista de materiais:", x, y, 8)
    y -= 2 * mm
    c.setFont("Courier", 6.5)
    c.setFillColor(DARK)
    cab_to_list = cabinet
    panel_list = cab_to_list.panels
    for p in panel_list:
        label = (
            f"  {p.name:25s} {p.width:5.0f}x{p.height:<5.0f}x{p.thickness:.0f} mm  x{p.quantity}"
        )
        c.drawString(x + 3 * mm, y, label)
        y -= 3.5 * mm
        if y < 40 * mm:
            break

    y -= 3 * mm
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
    c.setFont("Courier", 7)
    for step in steps:
        c.drawString(x + 3 * mm, y, step)
        y -= 3.5 * mm

    _footer(c, 3, total_pages)
    c.save()


def generate_system_report(filepath: str) -> None:
    """Generate a unified A4 PDF report for the complete Aurora 2.1 system."""
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    sat = SatelliteCabinet()
    sub = SubwooferCabinet()
    total_pages = 5
    c = canvas.Canvas(filepath, pagesize=A4)
    c.setTitle("RELATORIO TECNICO — SISTEMA AURORA 2.1")

    # ── Page 1: System cover ────────────────────────────────────────────────
    c.saveState()
    c.setFillColor(BLUE)
    c.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)
    c.setFillColor(white)
    c.setFont("Courier-Bold", 28)
    c.drawCentredString(PAGE_W / 2, PAGE_H - 60 * mm, "PROJETO AURORA 2.1")
    c.setFont("Courier", 14)
    c.drawCentredString(PAGE_W / 2, PAGE_H - 75 * mm, "SISTEMA HI-FI 2.1 PASSIVO")
    c.line(60 * mm, PAGE_H - 85 * mm, PAGE_W - 60 * mm, PAGE_H - 85 * mm)
    c.setFont("Courier-Bold", 18)
    c.drawCentredString(PAGE_W / 2, PAGE_H - 110 * mm, "RELATORIO TECNICO UNIFICADO")
    c.setFont("Courier", 11)
    y = PAGE_H - 135 * mm
    for line in [
        f"Data: {date.today().strftime('%d/%m/%Y')}",
        "Revisao: A",
        "",
        "Composicao do sistema:",
        "  2x Satelite S-165 (Dayton DC160-8)",
        "  1x Subwoofer Dual 10 (Dayton DCS255-4)",
        "  1x Canal Central C-100",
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
    _footer(c, 1, total_pages)
    c.showPage()

    # ── Page 2: Satellite specs ─────────────────────────────────────────────
    y = PAGE_H - MARGIN - 5 * mm
    y = _section_title(c, "Satelite S-165 — Especificacoes Tecnicas", y)
    y -= 3 * mm
    x = MARGIN + 3 * mm
    s = sat.spec
    for row in [
        ("Largura:", f"{s.width:.0f} mm"),
        ("Altura:", f"{s.height:.0f} mm"),
        ("Profundidade:", f"{s.depth:.0f} mm"),
        ("Volume interno:", f"{sat.internal_volume_liters:.1f} L"),
        ("Woofer:", 'Dayton Audio DC160-8 (6.5")'),
        ("Tweeter:", 'Dome 1" poliester'),
        ("Massa total:", f"{sat.estimate_weight_kg():.1f} kg"),
        ("Painéis:", str(len(sat.panels))),
    ]:
        y = _field(c, row[0], row[1], x, y)
    y -= 3 * mm
    ac_sat = sealed_box(DRIVERS["DC160-8"], sat.internal_volume_liters)
    y = _section_title(c, "Satelite — Analise Acustica", y)
    y -= 3 * mm
    for row in [
        ("Fc:", f"{ac_sat.fc:.1f} Hz"),
        ("Qtc:", f"{ac_sat.qtc:.3f}"),
        ("F3:", f"{ac_sat.f3:.1f} Hz"),
        ("Alinhamento:", ac_sat.alignment),
    ]:
        y = _field(c, row[0], row[1], x, y)
    _footer(c, 2, total_pages)
    c.showPage()

    # ── Page 3: Subwoofer specs ─────────────────────────────────────────────
    y = PAGE_H - MARGIN - 5 * mm
    y = _section_title(c, "Subwoofer Dual 10 — Especificacoes Tecnicas", y)
    y -= 3 * mm
    s = sub.spec
    for row in [
        ("Largura:", f"{s.width:.0f} mm"),
        ("Altura:", f"{s.height:.0f} mm"),
        ("Profundidade:", f"{s.depth:.0f} mm"),
        ("Volume por camara:", f"{sub.chamber_volume_liters:.1f} L"),
        ("Driver:", 'Dayton Audio DCS255-4 (10")'),
        ("Configuracao:", "2 camaras seladas, divisoria dupla 36 mm"),
        ("Massa total:", f"{sub.estimate_weight_kg():.1f} kg"),
        ("Paineis:", str(len(sub.panels))),
    ]:
        y = _field(c, row[0], row[1], x, y)
    y -= 3 * mm
    ac_sub = sealed_box(DRIVERS["DCS255-4"], sub.chamber_volume_liters)
    y = _section_title(c, "Subwoofer — Analise Acustica", y)
    y -= 3 * mm
    for row in [
        ("Fc:", f"{ac_sub.fc:.1f} Hz"),
        ("Qtc:", f"{ac_sub.qtc:.3f}"),
        ("F3:", f"{ac_sub.f3:.1f} Hz"),
        ("Alinhamento:", ac_sub.alignment),
    ]:
        y = _field(c, row[0], row[1], x, y)
    _footer(c, 3, total_pages)
    c.showPage()

    # ── Page 4: System acoustic overview ────────────────────────────────────
    y = PAGE_H - MARGIN - 5 * mm
    y = _section_title(c, "Resposta em Frequencia do Sistema", y)
    y -= 5 * mm
    x = MARGIN + 3 * mm
    c.setFont("Courier", 8)
    c.setFillColor(DARK)
    for line in [
        f"Satelite (DC160-8) em {sat.internal_volume_liters:.1f} L:",
        f"  Fc={ac_sat.fc:.1f} Hz  Qtc={ac_sat.qtc:.3f}  F3={ac_sat.f3:.1f} Hz  [{ac_sat.alignment}]",
        "",
        f"Subwoofer (DCS255-4) em {sub.chamber_volume_liters:.1f} L por camara:",
        f"  Fc={ac_sub.fc:.1f} Hz  Qtc={ac_sub.qtc:.3f}  F3={ac_sub.f3:.1f} Hz  [{ac_sub.alignment}]",
        "",
        "Crossover sugerido: 80-100 Hz (ativo)",
        "Crossover satelite: ~2.5 kHz (passivo, 12 dB/otava)",
        "",
        "O subwoofer opera em estereo (2 canais) com crossover",
        "ativo externo. Cada canal alimenta uma camara selada",
        "com um driver DCS255-4. Os satelites sao full-range",
        "com crossover passivo interno para tweeter.",
    ]:
        c.drawString(x, y, line)
        y -= 4.5 * mm
    y -= 3 * mm

    y = _section_title(c, "Dados Mecanicos", y)
    y -= 3 * mm
    total_mdf = sat.total_mdf_area_m2 * 2 + sub.total_mdf_area_m2
    total_mass = sat.estimate_weight_kg() * 2 + sub.estimate_weight_kg()
    for row in [
        ("MDF total (sistema):", f"{total_mdf:.2f} m2"),
        ("Massa total (sistema):", f"{total_mass:.1f} kg"),
        ("Amplificacao:", "Externa (nao inclusa)"),
        ("Acabamento:", "PU Preto Acetinado"),
    ]:
        y = _field(c, row[0], row[1], x, y)
    _footer(c, 4, total_pages)
    c.showPage()

    # ── Page 5: System cut plan ─────────────────────────────────────────────
    y = PAGE_H - MARGIN - 5 * mm
    y = _section_title(c, "Planta de Corte Combinada — Sistema 2.1", y)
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
    y -= 3 * mm
    c.setFont("Courier-Bold", 8)
    c.drawString(x, y, "Notas finais:")
    c.setFont("Courier", 7)
    c.setFillColor(GREY)
    y -= 4 * mm
    for line in [
        "Todas as cotas em milimetros. Tolerancia geral: +/- 0.3 mm",
        "MDF Ultra Premium 18 mm. Frente dupla (36 mm) em todos os modulos",
        "Este relatorio substitui as versoes individuais SAT-011, SUB-011",
    ]:
        c.drawString(x + 3 * mm, y, line)
        y -= 4 * mm
    _footer(c, 5, total_pages)
    c.save()
