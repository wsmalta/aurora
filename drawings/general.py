"""General documents — GEN-001 (Matriz Mestra), GEN-002 (Fabricação),
GEN-003 (BOM), GEN-004 (Revisões).
"""

from datetime import date
from drawings.orthographic import OrthoView
from config.master_spec import (
    SatelliteSpec,
    SubwooferSpec,
    MDF_NOMINAL,
    FRONT_THICKNESS,
    DIVIDER_THICKNESS,
)
from acoustic.calculator import DRIVERS, sealed_box
from exporters.output_config import _SVG_FONTS as FONTS


def _hr(view: OrthoView, x1: float, x2: float, y: float) -> None:
    view.line(x1, y, x2, y, stroke="#999", stroke_width=0.3)


def _section(view: OrthoView, title: str, x: float, y: float, w: float = 380) -> float:
    """Draw a blue section banner at y (top-edge) and return the next y below it."""
    view.rect(x, y, w, 9, fill="#34495e", stroke="none", rx=2)
    view.text(
        x + 4,
        y + 7,
        title.upper(),
        font_size=FONTS.section_heading,
        font_weight="bold",
        fill="white",
        font_family="Courier New",
    )
    return y + 14  # banner height + gap


def _table_header(
    view: OrthoView,
    cols: list[str],
    x: float,
    y: float,
    col_widths: list[float],
    w: float = 380,
    rh: float = 9,
) -> float:
    view.rect(x, y, w, rh, fill="#34495e", stroke="none", rx=1)
    return _row(view, cols, x, y, col_widths, True, rh=rh)


def _row(
    view: OrthoView,
    cols: list[str],
    x: float,
    y: float,
    col_widths: list[float],
    header: bool = False,
    rh: float = 9,
) -> float:
    fs = FONTS.table_header if header else FONTS.table_cell
    fw = "bold" if header else "normal"
    fc = "#fff" if header else "#222"
    for i, (text, cw) in enumerate(zip(cols, col_widths)):
        view.text(
            x + sum(col_widths[:i]) + 2,
            y + rh * 0.75,
            text,
            font_size=fs,
            font_weight=fw,
            fill=fc,
            font_family="Courier New",
        )
    return y + rh


def _field(view: OrthoView, label: str, value: str, x: float, y: float, lw: float = 60) -> float:
    view.text(
        x,
        y + 7,
        label,
        font_size=FONTS.note,
        font_weight="bold",
        fill="#222",
        font_family="Courier New",
    )
    view.text(x + lw, y + 7, value, font_size=FONTS.note, fill="#444", font_family="Courier New")
    return y + 9


# ── GEN-001 ──────────────────────────────────────────────────────────────────


def generate_gen001(sat_spec=None, sub_spec=None, sat_driver_key="BOMBER6-100-4", sub_driver_key="BOMBER10-4") -> OrthoView:
    ss = sat_spec if sat_spec is not None else SatelliteSpec()
    sw = sub_spec if sub_spec is not None else SubwooferSpec()
    view = OrthoView("GEN-001 — Matriz Mestra de Dimensões", 400, 277)

    # Title at top
    view.text(
        200,
        12,
        "MATRIZ MESTRA DE DIMENSOES — GEN-001",
        font_size=FONTS.gen_title,
        font_weight="bold",
        fill="#34495e",
        text_anchor="middle",
        font_family="Courier New",
    )
    view.text(
        200,
        20,
        "Fonte unica oficial para todas as dimensoes do projeto",
        font_size=FONTS.note,
        fill="#888",
        text_anchor="middle",
        font_family="Courier New",
    )

    # ── Left column: Satellite (x=10, width=188) ──────────────────────────
    RH = 7  # compact row height to fit all content in 277 mm
    y_l = 26
    y_l = _section(view, f"Satelite ({DRIVERS[sat_driver_key].name})", 10, y_l, w=188)
    cw_l = [88, 40, 32, 28]
    y_l = _table_header(view, ["Descricao", "Valor", "Unidade", "ID"], 10, y_l, cw_l, w=188, rh=RH)
    for row in [
        ["Largura externa", f"{ss.width:.0f}", "mm", "SAT-EXT-W"],
        ["Altura externa", f"{ss.height:.0f}", "mm", "SAT-EXT-H"],
        ["Profundidade externa", f"{ss.depth:.0f}", "mm", "SAT-EXT-D"],
        ["Frente dupla", f"{ss.front:.0f}", "mm", "SAT-FR-T"],
        ["Painel MDF", f"{ss.panel:.0f}", "mm", "MDF-T"],
        ["Largura interna", f"{ss.internal_width:.0f}", "mm", "SAT-INT-W"],
        ["Altura interna", f"{ss.internal_height:.0f}", "mm", "SAT-INT-H"],
        ["Profundidade interna", f"{ss.internal_depth:.0f}", "mm", "SAT-INT-D"],
        ["Volume util", f"{ss.internal_volume_liters:.2f}", "L", "SAT-VOL"],
        ["Centro tweeter Y", f"{ss.tweeter_center_y:.0f}", "mm", "SAT-TW-Y"],
        ["Centro woofer Y", f"{ss.woofer_center_y:.0f}", "mm", "SAT-WF-Y"],
        ["Travessa largura", f"{ss.brace_width:.0f}", "mm", "SAT-BR-W"],
        ["Travessa altura", f"{ss.brace_height:.0f}", "mm", "SAT-BR-H"],
    ]:
        y_l = _row(view, row, 10, y_l, cw_l, rh=RH)

    # ── Right column: Subwoofer + Materials (x=204, width=188) ────────────
    y_r = 26
    y_r = _section(view, f'Subwoofer Dual 10" ({DRIVERS[sub_driver_key].name})', 204, y_r, w=188)
    cw_r = [88, 40, 32, 28]
    y_r = _table_header(view, ["Descricao", "Valor", "Unidade", "ID"], 204, y_r, cw_r, w=188, rh=RH)
    for row in [
        ["Largura externa", f"{sw.width:.0f}", "mm", "SUB-EXT-W"],
        ["Altura externa", f"{sw.height:.0f}", "mm", "SUB-EXT-H"],
        ["Profundidade externa", f"{sw.depth:.0f}", "mm", "SUB-EXT-D"],
        ["Frente dupla", f"{sw.front:.0f}", "mm", "SUB-FR-T"],
        ["Divisoria", f"{sw.divider:.0f}", "mm", "SUB-DIV-T"],
        ["Larg. interna total", f"{sw.internal_width:.0f}", "mm", "SUB-INT-W"],
        ["Largura por camara", f"{sw.chamber_width:.0f}", "mm", "SUB-CH-W"],
        ["Altura interna", f"{sw.internal_height:.0f}", "mm", "SUB-INT-H"],
        ["Profund. interna", f"{sw.internal_depth:.0f}", "mm", "SUB-INT-D"],
        ["Vol. por camara", f"{sw.internal_volume_liters_per_chamber:.2f}", "L", "SUB-CH-V"],
        ["Centro driver esq", f"{sw.driver_left_x:.0f}", "mm", "SUB-SPK-L-X"],
        ["Centro driver dir", f"{sw.driver_right_x:.0f}", "mm", "SUB-SPK-R-X"],
        ["CC drivers", f"{sw.driver_center_cc:.0f}", "mm", "SUB-SPK-CC"],
        ["Travessa altura", f"{sw.brace_height:.0f}", "mm", "SUB-BR-H"],
        ["Travessa largura", f"{sw.brace_width:.0f}", "mm", "SUB-BR-W"],
    ]:
        y_r = _row(view, row, 204, y_r, cw_r, rh=RH)

    y_r += 2
    y_r = _section(view, "Materiais", 204, y_r, w=188)
    for row in [
        ["MDF painel", f"{ss.panel:.0f}", "mm", "MDF-T"],
        ["Frente dupla (2x)", f"{ss.front:.0f}", "mm", "MDF-FR"],
        ["Divisoria (2x)", f"{sw.divider:.0f}", "mm", "MDF-DIV"],
    ]:
        y_r = _row(view, row, 204, y_r, cw_r, rh=RH)

    return view


# ── GEN-002 ──────────────────────────────────────────────────────────────────


def generate_gen002(sat_spec=None) -> OrthoView:
    view = OrthoView("GEN-002 — Especificação Geral de Fabricação", 400, 277)
    ss = sat_spec if sat_spec is not None else SatelliteSpec()

    view.text(
        200,
        12,
        "ESPECIFICACAO GERAL DE FABRICACAO — GEN-002",
        font_size=FONTS.gen_title,
        font_weight="bold",
        fill="#34495e",
        text_anchor="middle",
        font_family="Courier New",
    )

    y = 26
    y = _section(view, "Material", 10, y)
    for r in [
        f"MDF Ultra Premium, {ss.panel:.0f} mm nominal (tolerancia {ss.panel - 0.2:.1f}-{ss.panel + 0.3:.1f} mm)",
        "Densidade: 760 kg/m3. Classe E1. Mesmo lote para todo o projeto",
        'Compensacao de corte: usar fresa de 3.175 mm (1/8") diametro minimo',
    ]:
        view.text(14, y + 6, f"- {r}", font_size=FONTS.note_bullet, fill="#222", font_family="Courier New")
        y += 8
    y += 2

    y = _section(view, "Cortes", 10, y)
    for r in [
        "Tolerancia linear: ±0.3 mm. Esquadro: ±0.5 mm",
        "Bordas sem lascamento. Serra circular com dentes de metal duro",
        "Corte CNC preferencial. Se manual, guia reta obrigatoria",
    ]:
        view.text(14, y + 6, f"- {r}", font_size=FONTS.note_bullet, fill="#222", font_family="Courier New")
        y += 8
    y += 2

    y = _section(view, "Colagem", 10, y)
    for r in [
        "Adesivo: PVA D3 Premium. Aplicacao continua, sem juntas a seco",
        "Prensagem minima: 45 minutos. Cura estrutural: 24 horas",
        "Sem pregos/grampos metalicos estruturais",
        "Excesso de cola removido imediatamente com pano umido",
    ]:
        view.text(14, y + 6, f"- {r}", font_size=FONTS.note_bullet, fill="#222", font_family="Courier New")
        y += 8
    y += 2

    y = _section(view, "Usinagem", 10, y)
    for r in [
        "Recortes circulares: compasso para tupia ou CNC. Evitar serra tico-tico",
        "Rebaixos com profundidade controlada (±0.2 mm)",
        "Chanfro interno 45° em todos os recortes de alto-falantes",
        "Arestas: quebrar levemente (~0.5 mm) antes da pintura",
        "Travessas: cantos internos arredondados (raio ≥ 15 mm)",
    ]:
        view.text(14, y + 6, f"- {r}", font_size=FONTS.note_bullet, fill="#222", font_family="Courier New")
        y += 8
    y += 2

    y = _section(view, "Acabamento", 10, y)
    for r in [
        "Sequencia: Seladora -> Lixamento 320 -> Primer PU -> Lixamento fino",
        "Tinta PU preto acetinado, 2 demaos, 48 h de cura entre demaos",
        "Temperatura ambiente: 20-25 graus C. Umidade < 70%",
    ]:
        view.text(14, y + 6, f"- {r}", font_size=FONTS.note_bullet, fill="#222", font_family="Courier New")
        y += 8
    y += 2

    y = _section(view, "Montagem Final", 10, y)
    for r in [
        "Gabinete hermetico. Verificar estanqueidade apos montagem",
        "Parafusos: aco zincado, porcas-garra M5 para alto-falantes",
        'Torque: 2.0 Nm (woofer 6"), 2.5 Nm (subwoofer 10"), 1.0 Nm (tweeter)',
        "Cabo interno: OFC 2.5 mm² (woofer/sub), 1.5 mm² (tweeter)",
        "Material absorvente: manta poliester 40 mm (topo, laterais, fundo)",
    ]:
        view.text(14, y + 6, f"- {r}", font_size=FONTS.note_bullet, fill="#222", font_family="Courier New")
        y += 8

    return view


# ── GEN-003 ──────────────────────────────────────────────────────────────────


def generate_gen003(sat_spec=None, sub_spec=None, sat_driver_key="BOMBER6-100-4", sub_driver_key="BOMBER10-4") -> OrthoView:
    view = OrthoView("GEN-003 — Lista Geral de Materiais (BOM)", 400, 277)
    from config.master_spec import SatelliteSpec, SubwooferSpec
    ss = sat_spec if sat_spec is not None else SatelliteSpec()
    sw = sub_spec if sub_spec is not None else SubwooferSpec()
    sat_drv = DRIVERS[sat_driver_key]
    sub_drv = DRIVERS[sub_driver_key]
    bp = f"{ss.panel:.0f}"
    sp = f"{sw.panel:.0f}"

    view.text(
        200,
        12,
        "LISTA GERAL DE MATERIAIS — GEN-003",
        font_size=FONTS.gen_title,
        font_weight="bold",
        fill="#34495e",
        text_anchor="middle",
        font_family="Courier New",
    )

    y = 22
    y = _section(view, "MDF e Estrutura (por sistema completo 2.1)", 10, y, w=380)
    cw = [90, 70, 60, 80, 80]
    y = _table_header(view, ["Peca", "Dimensoes (mm)", "Qtde", "Material", "Obs"], 14, y, cw, rh=5.5)
    for row in [
        ["Frente ext SAT", f"{ss.width:.0f}x{ss.height:.0f}x{bp}", "2", "MDF Ultra", "Rebaixos"],
        ["Frente int SAT", f"{ss.width:.0f}x{ss.height:.0f}x{bp}", "2", "MDF Ultra", "Furos+chanfro"],
        ["Fundo SAT", f"{ss.internal_width:.0f}x{ss.internal_height:.0f}x{bp}", "2", "MDF Ultra", f"Furo borne Ø{ss.terminal_hole_diameter:.0f}mm"],
        ["Lateral SAT", f"{ss.height:.0f}x{ss.depth:.0f}x{bp}", "4", "MDF Ultra", "Estrutural"],
        ["Topo SAT", f"{ss.internal_width:.0f}x{ss.depth:.0f}x{bp}", "2", "MDF Ultra", "Entre laterais"],
        ["Base SAT", f"{ss.internal_width:.0f}x{ss.depth:.0f}x{bp}", "2", "MDF Ultra", "Entre laterais"],
        ["Travessa SAT", f"{ss.brace_width:.0f}x{ss.brace_height:.0f}x{bp}", f"{ss.brace_quantity or 0}", "MDF Ultra", f"{ss.brace_type}"] if ss.brace_type != "none" and (ss.brace_quantity or 0) > 0 else ["Travessa SAT", "-", "0", "MDF Ultra", "Sem travessa"],
        ["Frente ext SUB", f"{sw.width:.0f}x{sw.height:.0f}x{sp}", "1", "MDF Ultra", "Rebaixos"],
        ["Frente int SUB", f"{sw.width:.0f}x{sw.height:.0f}x{sp}", "1", "MDF Ultra", "Furos+chanfro"],
        ["Fundo SUB", f"{sw.internal_width:.0f}x{sw.internal_height:.0f}x{sp}", "1", "MDF Ultra", f"{sw.num_drivers} furos borne Ø{sw.terminal_hole_diameter:.0f}mm"],
        ["Lateral SUB", f"{sw.height:.0f}x{sw.depth:.0f}x{sp}", "2", "MDF Ultra", "Estrutural"],
        ["Topo SUB", f"{sw.internal_width:.0f}x{sw.depth:.0f}x{sp}", "1", "MDF Ultra", "Entre laterais"],
        ["Base SUB", f"{sw.internal_width:.0f}x{sw.depth:.0f}x{sp}", "1", "MDF Ultra", "Entre laterais"],
        ["Divisoria A/B", f"{sw.internal_height:.0f}x{sw.depth:.0f}x{sp}", "2", "MDF Ultra", f"Coladas={sw.divider:.0f}mm"],
        ["Travessa SUB", f"{sw.brace_width:.0f}x{sw.brace_height:.0f}x{sp}", f"{sw.brace_quantity or 0}", "MDF Ultra", f"{sw.brace_type}"] if sw.brace_type != "none" and (sw.brace_quantity or 0) > 0 else ["Travessa SUB", "-", "0", "MDF Ultra", "Sem travessa"],
    ]:
        y = _row(view, row, 14, y, cw, rh=5.5)

    y += 2
    y = _section(view, "Transdutores e Eletronica", 10, y, w=380)
    cw2 = [120, 110, 60, 90]
    y = _table_header(view, ["Componente", "Especificacao", "Qtde", "Obs"], 14, y, cw2, rh=5.5)
    for row in [
        [f'Woofer 6" ({sat_drv.name})', sat_driver_key, "2", f'{sat_drv.power_rms}W RMS, {sat_drv.re:.1f} ohms'],
        ['Tweeter 1"', "Dome poliester", "2", "Compativel 2 vias"],
        [f'Subwoofer 10" ({sub_drv.name})', sub_driver_key, "2", f'{sub_drv.power_rms}W RMS, {sub_drv.re:.1f} ohms'],
        ["Crossover", "Passivo 2 vias ~2.5 kHz", "2", "Sob encomenda"],
        ["Borne bananeira", "Duplo, prata/ouro", "4", "2 SAT + 2 SUB"],
        ["Cabo OFC", "2.5 mm2 (preto/vermelho)", "10 m", "Woofer/sub"],
        ["Cabo OFC", "1.5 mm2 (preto/vermelho)", "5 m", "Tweeter"],
    ]:
        y = _row(view, row, 14, y, cw2, rh=5.5)

    y += 2
    y = _section(view, "Ferragens e Consumiveis", 10, y, w=380)
    y = _table_header(view, ["Componente", "Especificacao", "Qtde", "Obs"], 14, y, cw2, rh=5.5)
    for row in [
        ["Parafuso M4", "Aco zincado 12 mm", "16", "Tweeter+porca-garra"],
        ["Parafuso M5", "Aco zincado 16 mm", "24", "Woofer/sub+porca-garra"],
        ["Cola PVA D3", "1 L", "1", "Todas as juntas"],
        ["Manta poliester", "40 mm esp., 1 m2", "1", "Interno"],
        ["Tinta PU preto", "Fosco/acetinado 1 L", "1", "Acabamento"],
        ["Seladora", "Base PU 0.5 L", "1", "Primer"],
        ["Lixa", "120/180/220/320", "Var.", "Progressivo"],
    ]:
        y = _row(view, row, 14, y, cw2, rh=5.5)

    return view


# ── GEN-004 ──────────────────────────────────────────────────────────────────


def generate_gen004() -> OrthoView:
    view = OrthoView("GEN-004 — Indice e Controle de Revisoes", 400, 277)

    view.text(
        200,
        12,
        "INDICE E CONTROLE DE REVISOES — GEN-004",
        font_size=FONTS.gen_title,
        font_weight="bold",
        fill="#34495e",
        text_anchor="middle",
        font_family="Courier New",
    )

    y_start = 22
    y_sec = _section(view, "Documentos do Projeto Aurora 2.1", 10, y_start, w=380)
    
    docs = [
        ("GEN-001", "Matriz Mestra de Dimensoes", "A", date.today().strftime("%d/%m/%Y")),
        ("GEN-002", "Especificacao Geral de Fabricacao", "A", date.today().strftime("%d/%m/%Y")),
        ("GEN-003", "Lista Geral de Materiais (BOM)", "A", date.today().strftime("%d/%m/%Y")),
        ("GEN-004", "Indice e Controle de Revisoes", "A", date.today().strftime("%d/%m/%Y")),
        ("SAT-001", "Capa", "A", date.today().strftime("%d/%m/%Y")),
        ("SAT-002", "Vistas ortograficas", "A", date.today().strftime("%d/%m/%Y")),
        ("SAT-003", "Cortes A-A, B-B e C-C", "A", date.today().strftime("%d/%m/%Y")),
        ("SAT-004", "Painel frontal (usinagem)", "A", date.today().strftime("%d/%m/%Y")),
        ("SAT-005", "Travamento estrutural", "A", date.today().strftime("%d/%m/%Y")),
        ("SAT-006", "Vista explodida", "A", date.today().strftime("%d/%m/%Y")),
        ("SAT-007", "Lista de pecas", "A", date.today().strftime("%d/%m/%Y")),
        ("SAT-008", "Plano de corte", "A", date.today().strftime("%d/%m/%Y")),
        ("SAT-009", "Manual de montagem", "A", date.today().strftime("%d/%m/%Y")),
        ("SAT-010", "Resposta em frequencia", "A", date.today().strftime("%d/%m/%Y")),
        ("SAT-011", "Relatorio tecnico", "A", date.today().strftime("%d/%m/%Y")),
        ("SUB-001", "Especificacao geral", "A", date.today().strftime("%d/%m/%Y")),
        ("SUB-002", "Vistas ortograficas", "A", date.today().strftime("%d/%m/%Y")),
        ("SUB-003", "Cortes A-A, B-B e C-C", "A", date.today().strftime("%d/%m/%Y")),
        ("SUB-004", "Painel frontal (usinagem)", "A", date.today().strftime("%d/%m/%Y")),
        ("SUB-005", "Travamento estrutural", "A", date.today().strftime("%d/%m/%Y")),
        ("SUB-006", "Vista explodida", "A", date.today().strftime("%d/%m/%Y")),
        ("SUB-007", "Lista de pecas", "A", date.today().strftime("%d/%m/%Y")),
        ("SUB-008", "Plano de corte", "A", date.today().strftime("%d/%m/%Y")),
        ("SUB-009", "Manual de montagem", "A", date.today().strftime("%d/%m/%Y")),
        ("SUB-010", "Resposta em frequencia", "A", date.today().strftime("%d/%m/%Y")),
        ("SUB-011", "Relatorio tecnico", "A", date.today().strftime("%d/%m/%Y")),
        ("MEM-001", "Especificacoes tecnicas", "A", date.today().strftime("%d/%m/%Y")),
        ("MEM-002", "Materiais e fornecedores", "A", date.today().strftime("%d/%m/%Y")),
        ("MEM-003", "Cabeamento e esquema eletrico", "A", date.today().strftime("%d/%m/%Y")),
        ("MEM-004", "Posicionamento no ambiente", "A", date.today().strftime("%d/%m/%Y")),
        ("MEM-005", "Checklist final e manutencao", "A", date.today().strftime("%d/%m/%Y")),
        ("SISTEMA-001", "Planta de corte combinada", "A", date.today().strftime("%d/%m/%Y")),
        ("SISTEMA-002", "Relatorio tecnico satelite", "A", date.today().strftime("%d/%m/%Y")),
        ("SISTEMA-003", "Relatorio tecnico subwoofer", "A", date.today().strftime("%d/%m/%Y")),
    ]

    half = (len(docs) + 1) // 2
    docs_left = docs[:half]
    docs_right = docs[half:]

    cw = [40, 90, 20, 35]
    rh = 5.2

    y_left = _table_header(view, ["Cod", "Nome", "Rev", "Data"], 10, y_sec, cw, w=185, rh=rh)
    for doc in docs_left:
        y_left = _row(view, doc, 10, y_left, cw, rh=rh)

    y_right = _table_header(view, ["Cod", "Nome", "Rev", "Data"], 205, y_sec, cw, w=185, rh=rh)
    for doc in docs_right:
        y_right = _row(view, doc, 205, y_right, cw, rh=rh)

    y = max(y_left, y_right) + 4
    y = _section(view, "Controle de Alteracoes", 10, y, w=380)
    cw2 = [40, 70, 70, 200]
    y = _table_header(view, ["Rev", "Documento", "Data", "Descricao"], 14, y, cw2, rh=6)
    for row in [
        ["A", "Todos", date.today().strftime("%d/%m/%Y"), "Revisao inicial — geometria congelada"],
    ]:
        y = _row(view, row, 14, y, cw2, rh=6)

    y += 3
    view.text(
        14,
        y + 5,
        "Proximo numero de revisao: B",
        font_size=FONTS.note,
        fill="#888",
        font_family="Courier New",
    )

    return view
