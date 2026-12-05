"""Memorial documents — MEM-001 through MEM-005.

Volume III: technical specs, materials, wiring, positioning, QA/QC.
"""

from drawings.orthographic import OrthoView
from config.master_spec import SatelliteSpec, SubwooferSpec
from acoustic.calculator import DRIVERS, sealed_box, net_driver_volume_liters
from exporters.output_config import _SVG_FONTS as FONTS

# ── helpers ──────────────────────────────────────────────────────────────────


def _header(view: OrthoView, w: float, title: str) -> None:
    """Draw centered title near the top of the page."""
    view.text(
        w / 2,
        12,
        title,
        font_size=FONTS.memorial_title,
        font_weight="bold",
        fill="#34495e",
        text_anchor="middle",
        font_family="Courier New",
    )


def _hr(view: OrthoView, x1: float, x2: float, y: float) -> None:
    view.line(x1, y, x2, y, stroke="#999", stroke_width=0.3)


def _field(
    view: OrthoView,
    label: str,
    value: str,
    x: float,
    y: float,
    lw: float = 55,
    rh: float = 10,
) -> float:
    view.text(
        x,
        y + 7,
        label,
        font_size=FONTS.field_label,
        font_weight="bold",
        fill="#222",
        font_family="Courier New",
    )
    view.text(x + lw, y + 7, value, font_size=FONTS.field_label, fill="#444", font_family="Courier New")
    return y + rh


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
    return y + 14


def _table_row(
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
    return _table_row(view, cols, x, y, col_widths, header=True, rh=rh)


# ── MEM-001 ──────────────────────────────────────────────────────────────────


def generate_mem001(sat_spec=None, sub_spec=None, sat_driver_key="BOMBER6-100-4", sub_driver_key="BOMBER10-4", project_name="Aurora 2.1", project_subtitle="Sistema Hi-Fi 2.1 Passivo", material_name="MDF Ultra Premium 18 mm (760 kg/m3)", finish="PU Preto Acetinado") -> OrthoView:
    ss = sat_spec if sat_spec is not None else SatelliteSpec()
    sw = sub_spec if sub_spec is not None else SubwooferSpec()
    ds = DRIVERS[sat_driver_key]
    dw = DRIVERS[sub_driver_key]
    rs = sealed_box(ds, net_driver_volume_liters(ss))
    rw = sealed_box(dw, net_driver_volume_liters(sw))

    view = OrthoView("MEM-001 — Especificações Técnicas", 400, 277)
    _header(view, 400, "ESPECIFICACOES TECNICAS — MEM-001")
    y = 22  # flow downward from here

    y = _section(view, "Sistema", 10, y)
    y = _field(view, "Projeto:", f"{project_name} — {project_subtitle}", 14, y)
    y = _field(view, "Configuracao:", "2 satelites + 1 subwoofer dual-camara", 14, y)
    y = _field(view, "Tipo:", "Selado (acusticamente), amplificacao externa", 14, y)
    y = _field(view, "Material:", material_name, 14, y)
    y = _field(view, "Acabamento:", finish, 14, y)
    _hr(view, 14, 386, y)
    y += 2

    y = _section(view, f"Satelite ({ds.name})", 10, y)
    y = _field(
        view,
        "Dimensoes (LxAxP):",
        f"{ss.width:.0f} x {ss.height:.0f} x {ss.depth:.0f} mm",
        14,
        y,
    )
    y = _field(view, "Volume interno:", f"{ss.internal_volume_liters:.2f} L", 14, y)
    y = _field(view, "Frente:", f"{ss.front:.0f} mm (2x{ss.panel:.0f} coladas)", 14, y)
    y = _field(
        view,
        "Woofer:",
        f'{ds.name} / fs={ds.fs:.0f} Hz / Qts={ds.qts:.3f} / Vas={ds.vas:.1f} L',
        14,
        y,
    )
    y = _field(view, "Tweeter:", 'Dome 1" (poliéster)', 14, y)
    y = _field(view, "Crossover:", "Passivo 2 vias (~2.5 kHz)", 14, y)
    y = _field(
        view,
        "Fc / Qtc / F3:",
        f"{rs.fc:.1f} Hz / {rs.qtc:.3f} / {rs.f3:.1f} Hz ({rs.alignment})",
        14,
        y,
    )
    y = _field(view, "Massa estimada:", "~11.5 kg (satelite)", 14, y)
    _hr(view, 14, 386, y)
    y += 2

    y = _section(view, 'Subwoofer Dual 10"', 10, y)
    y = _field(
        view,
        "Dimensoes (LxAxP):",
        f"{sw.width:.0f} x {sw.height:.0f} x {sw.depth:.0f} mm",
        14,
        y,
    )
    y = _field(
        view,
        "Volume por camara:",
        f"{sw.internal_volume_liters_per_chamber:.2f} L",
        14,
        y,
    )
    y = _field(view, "Divisoria:", f"{sw.divider:.0f} mm (2x{sw.panel:.0f} coladas)", 14, y)
    y = _field(
        view,
        "Driver:",
        f'{dw.name} / fs={dw.fs:.0f} Hz / Qts={dw.qts:.3f} / Vas={dw.vas:.1f} L',
        14,
        y,
    )
    y = _field(view, "Potencia RMS:", f"{dw.power_rms:.0f} W por driver", 14, y)
    y = _field(
        view,
        "Fc / Qtc / F3:",
        f"{rw.fc:.1f} Hz / {rw.qtc:.3f} / {rw.f3:.1f} Hz ({rw.alignment})",
        14,
        y,
    )
    y = _field(view, "Massa estimada:", "~33.7 kg (subwoofer)", 14, y)
    _hr(view, 14, 386, y)
    y += 2

    y = _section(view, "Acustica — Comparativo", 10, y)
    cw = [130, 125, 125]
    y = _table_header(view, ["Parametro", "SAT BOMBER6-100-4", 'SUB BOMBER10-4'], 14, y, cw, 380)
    for row in [
        ["Fs (livre)", f"{ds.fs:.0f} Hz", f"{dw.fs:.0f} Hz"],
        ["Qts", f"{ds.qts:.3f}", f"{dw.qts:.3f}"],
        ["Vas", f"{ds.vas:.1f} L", f"{dw.vas:.1f} L"],
        ["Fc (sistema)", f"{rs.fc:.1f} Hz", f"{rw.fc:.1f} Hz"],
        ["Qtc", f"{rs.qtc:.3f}", f"{rw.qtc:.3f}"],
        ["F3 (-3 dB)", f"{rs.f3:.1f} Hz", f"{rw.f3:.1f} Hz"],
        ["Alinhamento", rs.alignment, rw.alignment],
    ]:
        y = _table_row(view, row, 14, y, cw)

    y += 4
    view.text(
        14,
        y + 6,
        "Observacao: Qtc SAT otimizado para resposta rapida (underdamped leve).",
        font_size=FONTS.note_small,
        fill="#888",
        font_family="Courier New",
    )

    return view


# ── MEM-002 ──────────────────────────────────────────────────────────────────


def generate_mem002(sat_spec=None) -> OrthoView:
    from config.master_spec import SatelliteSpec
    ss = sat_spec if sat_spec is not None else SatelliteSpec()
    view = OrthoView("MEM-002 — Materiais e Fornecedores", 400, 277)
    _header(view, 400, "MATERIAIS E FORNECEDORES — MEM-002")
    y = 22

    y = _section(view, "Materiais Estruturais", 10, y)
    cw = [95, 100, 95, 90]
    y = _table_header(
        view,
        ["Material", "Especificacao", "Fornecedor Sugerido", "Obs"],
        14,
        y,
        cw,
        380,
    )
    for row in [
        ["MDF Ultra Premium", f"{ss.panel:.0f} mm, 760 kg/m3", "Duratex / Berneck", "Classe E1"],
        [
            "MDF frente dupla",
            f"2x{ss.panel:.0f} mm coladas={ss.front:.0f} mm",
            "Duratex / Berneck",
            "Usinagem CNC",
        ],
        [
            "Cola PVA D3",
            "Premium, impermeavel",
            "Tecbond / Cascola",
            "Aplicacao continua",
        ],
        ["Manta acustica", "Poliester 40 mm", "Sonex / Termicol", "Corte facil"],
        ["Primer PU", "Primer poliuretano", "Sayerlack / Renner", "1 demao"],
        ["Tinta PU", "Preto acetinado", "Sayerlack / Renner", "2 demaos + 48h cura"],
    ]:
        y = _table_row(view, row, 14, y, cw)

    _hr(view, 14, 386, y)
    y += 2
    y = _section(view, "Transdutores e Eletronica", 10, y)
    for row in [
        ['Woofer 6"', "Kit Upgrade 100W (1.07.022)", "Bomber Speakers", "100 W RMS, 4 ohms"],
        ['Tweeter 1"', "Dome poliester", "Dayton Audio / Parts Express", "Compativel 2 vias"],
        ['Subwoofer 10"', "Upgrade PRO 400W (1.04.149)", "Bomber Speakers", "400 W RMS, 4 ohms"],
        ["Crossover", "Passivo 2 vias ~2.5 kHz", "Soma / Mondial", "Sob encomenda"],
        ["Borne", "Terminal bananeira duplo", "Som Innov / Navo", "Bornes prata/ouro"],
        [
            "Cabo interno OFC",
            "2.5 mm2 (woofer/sub)",
            "Starke / Nextel",
            "Cobre OFC puro",
        ],
        ["Cabo interno OFC", "1.5 mm2 (tweeter)", "Starke / Nextel", "Cobre OFC puro"],
    ]:
        y = _table_row(view, row, 14, y, [95, 130, 110, 45])

    _hr(view, 14, 386, y)
    y += 2
    y = _section(view, "Ferragens e Acabamento", 10, y)
    for row in [
        ["Parafuso M4", "Aco zincado, 12 mm", "Tigre / Ciser", "Tweeter + porca-garra"],
        [
            "Parafuso M6",
            "Aco zincado, 16 mm",
            "Tigre / Ciser",
            "Woofer/sub + porca-garra",
        ],
        [
            "Pino de alinhamento",
            "6 mm x 30 mm",
            "Tigre / Ciser",
            "Frente dupla (4 pcs)",
        ],
        ["Pe de borracha", "30 mm diam.", "3M / diversos", "Base do subwoofer (4 pcs)"],
        [
            "Manta acustica poliester",
            "40 mm esp.",
            "Sonex / Termicol",
            "Paredes internas (forramento)",
        ],
    ]:
        y = _table_row(view, row, 14, y, [130, 105, 100, 45])

    y += 4
    view.text(
        14,
        y + 6,
        "Nota: todos os fornecedores sao sugestoes — verificar disponibilidade local.",
        font_size=FONTS.note_small,
        fill="#888",
        font_family="Courier New",
    )

    return view


# ── MEM-003 ──────────────────────────────────────────────────────────────────


def generate_mem003() -> OrthoView:
    view = OrthoView("MEM-003 — Cabeamento e Esquema Eletrico", 400, 277)
    _header(view, 400, "CABEAMENTO E ESQUEMA ELETRICO — MEM-003")
    y = 22

    y = _section(view, "Diagrama de Ligacao — Satelite (2 vias passivo)", 10, y)
    # Simple schematic representation using boxes and lines
    # Born -> Crossover -> Woofer/Tweeter
    by = y + 6
    bx0 = 30

    # Terminal box
    view.rect(bx0, by - 8, 40, 16, fill="#e8f0fe", stroke="#34495e", stroke_width=0.5, rx=3)
    view.text(
        bx0 + 20,
        by + 3,
        "BORNE",
        font_size=FONTS.diagram_label,
        fill="#34495e",
        text_anchor="middle",
        font_family="Courier New",
    )

    # Line to crossover
    view.line(bx0 + 40, by, bx0 + 70, by, stroke="#000", stroke_width=0.5)
    view.text(
        bx0 + 55,
        by - 9,
                "2x2.5mm2",
        font_size=FONTS.diagram_sublabel,
        fill="#888",
        font_family="Courier New",
    )

    # Crossover box
    cx0 = bx0 + 70
    view.rect(cx0, by - 12, 50, 24, fill="#fff3cd", stroke="#856404", stroke_width=0.5, rx=3)
    view.text(
        cx0 + 25,
        by - 3,
        "CROSSOVER",
        font_size=FONTS.diagram_label,
        fill="#856404",
        text_anchor="middle",
        font_family="Courier New",
    )
    view.text(
        cx0 + 25,
        by + 6,
        "2 vias ~2.5 kHz",
        font_size=FONTS.diagram_sublabel,
        fill="#856404",
        text_anchor="middle",
        font_family="Courier New",
    )

    # Two branches out
    view.line(cx0 + 50, by - 5, cx0 + 85, by - 5, stroke="#000", stroke_width=0.5)
    view.text(cx0 + 65, by - 15, "1.5mm2", font_size=FONTS.diagram_sublabel, fill="#888", font_family="Courier New")
    view.line(cx0 + 50, by + 5, cx0 + 85, by + 5, stroke="#000", stroke_width=0.5)
    view.text(cx0 + 65, by + 11, "2.5mm2", font_size=FONTS.diagram_sublabel, fill="#888", font_family="Courier New")

    # Tweeter
    tx0 = cx0 + 85
    view.rect(tx0, by - 14, 40, 18, fill="#fce4ec", stroke="#c00", stroke_width=0.5, rx=3)
    view.text(
        tx0 + 20,
        by - 5,
        "TWEETER",
        font_size=FONTS.diagram_label,
        fill="#c00",
        text_anchor="middle",
        font_family="Courier New",
    )
    view.text(
        tx0 + 20,
        by + 3,
        '1" dome',
        font_size=FONTS.diagram_sublabel,
        fill="#c00",
        text_anchor="middle",
        font_family="Courier New",
    )

    # Woofer
    wx0 = cx0 + 85
    wy = by + 5
    view.rect(wx0, wy - 6, 40, 18, fill="#d4edda", stroke="#155724", stroke_width=0.5, rx=3)
    view.text(
        wx0 + 20,
        wy + 3,
        "WOOFER",
        font_size=FONTS.diagram_label,
        fill="#155724",
        text_anchor="middle",
        font_family="Courier New",
    )
    view.text(
        wx0 + 20,
        wy + 11,
        '6"',
        font_size=FONTS.diagram_sublabel,
        fill="#155724",
        text_anchor="middle",
        font_family="Courier New",
    )

    y = by + 22
    _hr(view, 14, 386, y)
    y += 4

    y = _section(view, "Diagrama de Ligacao — Subwoofer (dual mono)", 10, y)
    by2 = y + 6
    x_start = 14
    for ch in range(2):
        cx = x_start + ch * 170
        view.rect(
            cx,
            by2 - 6,
            36,
            16,
            fill="#e8f0fe",
            stroke="#34495e",
            stroke_width=0.5,
            rx=3,
        )
        view.text(
            cx + 18,
            by2 + 3,
            "BORNE",
            font_size=FONTS.diagram_label,
            fill="#34495e",
            text_anchor="middle",
            font_family="Courier New",
        )
        view.line(cx + 36, by2, cx + 55, by2, stroke="#000", stroke_width=0.5)
        view.text(
            cx + 40,
            by2 - 8,
            "2.5mm2",
            font_size=FONTS.diagram_sublabel,
            fill="#888",
            font_family="Courier New",
        )
        view.rect(
            cx + 55,
            by2 - 7,
            42,
            18,
            fill="#d4edda",
            stroke="#155724",
            stroke_width=0.5,
            rx=3,
        )
        view.text(
            cx + 76,
            by2 + 2,
        'SUB 10"',
        font_size=FONTS.diagram_label,
        fill="#155724",
        text_anchor="middle",
        font_family="Courier New",
    )
    view.text(
        cx + 76,
        by2 + 10,
        f"Camara {'A' if ch == 0 else 'B'}",
        font_size=FONTS.diagram_sublabel,
            fill="#155724",
            text_anchor="middle",
            font_family="Courier New",
        )

    y = by2 + 18
    _hr(view, 14, 386, y)
    y += 4

    y = _section(view, "Especificacao de Cabos", 10, y)
    cw2 = [90, 100, 80, 110]
    y = _table_header(view, ["Trecho", "Cabo", "Comprimento", "Obs"], 14, y, cw2, 380)
    for row in [
        [
            "Woofer -> crossover",
            "OFC 2.5 mm2",
            "Minimo possivel",
            "Terminal solda/garra",
        ],
        [
            "Tweeter -> crossover",
            "OFC 1.5 mm2",
            "Minimo possivel",
            "Terminal solda/garra",
        ],
        ["Borne -> crossover", "OFC 2.5 mm2", "Minimo possivel", "Nao trançar"],
        ["Sub A -> borne", "OFC 2.5 mm2", "Minimo possivel", "Polaridade marcada"],
        ["Sub B -> borne", "OFC 2.5 mm2", "Minimo possivel", "Polaridade marcada"],
    ]:
        y = _table_row(view, row, 14, y, cw2)

    y += 4
    view.text(
        14,
        y + 6,
        "Polaridade: fase (+) no borne positivo. Subwoofer A = canal esquerdo, B = direito.",
        font_size=FONTS.note_small,
        fill="#888",
        font_family="Courier New",
    )

    return view


# ── MEM-004 ──────────────────────────────────────────────────────────────────


def generate_mem004() -> OrthoView:
    view = OrthoView("MEM-004 — Posicionamento no Ambiente", 400, 277)
    _header(view, 400, "POSICIONAMENTO NO AMBIENTE — MEM-004")
    y = 22

    y = _section(view, "Recomendacoes Gerais", 10, y)
    recs = [
        "Sistema 2.1 projetado para salas de 12 a 30 m2",
        "Satelites: distancia minima de 50 cm da parede traseira",
        "Subwoofer: posicionar no terco da sala, longe de cantos se possivel",
        "Altura dos satelites: tweeter na altura do ouvido (sentado: ~1.1-1.2 m)",
        "Distancia entre satelites: 2 a 3 metros (triangulo equilatero com o ouvinte)",
        "Toe-in: 15 a 30 graus em direcao ao ponto de escuta",
    ]
    for r in recs:
        view.text(18, y + 6, f"- {r}", font_size=FONTS.note_bullet, fill="#222", font_family="Courier New")
        y += 8

    _hr(view, 14, 386, y)
    y += 2
    y = _section(view, "Posicionamento do Subwoofer", 10, y)
    sub_recs = [
        "Evitar cantos — reduz resposta de 40-80 Hz (boominess)",
        "Posicao recomendada: entre os satelites ou no terco lateral",
        "Subwoofer com 2 camaras: orientar drivers para frente",
        "Distancia minima de 20 cm de paredes para fluxo de ar",
        "Teste de posicao: colocar no ponto de escuta e andar pela sala",
        "Onde o grave soar mais uniforme = melhor local para o sub",
    ]
    for r in sub_recs:
        view.text(18, y + 6, f"- {r}", font_size=FONTS.note_bullet, fill="#222", font_family="Courier New")
        y += 8

    _hr(view, 14, 386, y)
    y += 2
    y = _section(view, "Dimensoes e Afastamentos Minimos", 10, y)
    dims = [
        ["Largura minima da sala", "3.0 m"],
        ["Profundidade minima da sala", "4.0 m"],
        ["Distancia satelite-parede lateral", "> 0.5 m"],
        ["Distancia satelite-parede traseira", "> 0.5 m"],
        ["Altura do tweeter (sentado)", "1.1-1.2 m"],
        ["Distancia ouvinte-satelite", "2.0-3.0 m"],
        ["Angulo de toe-in", "15-30 graus"],
        ["Subwoofer-parede (min)", "0.2 m"],
    ]
    y = _table_header(view, ["Parametro", "Valor Recomendado"], 14, y, [250, 130], 380)
    for row in dims:
        y = _table_row(view, row, 14, y, [250, 130])

    y += 4
    view.text(
        14,
        y + 6,
        "Nota: o tratamento acustico (absorcao/difusao) melhora significativamente a resposta.",
        font_size=FONTS.note_small,
        fill="#888",
        font_family="Courier New",
    )

    return view


# ── MEM-005 ──────────────────────────────────────────────────────────────────


def generate_mem005(sat_spec=None, sub_spec=None) -> OrthoView:
    from config.master_spec import SatelliteSpec, SubwooferSpec
    ss = sat_spec if sat_spec is not None else SatelliteSpec()
    sw = sub_spec if sub_spec is not None else SubwooferSpec()
    view = OrthoView("MEM-005 — Checklist Final e Manutencao", 400, 277)
    _header(view, 400, "CHECKLIST FINAL E MANUTENCAO — MEM-005")
    y = 22

    y = _section(view, "Checklist de Fabricacao — Satelite", 10, y)
    cw = [250, 130]
    y = _table_header(view, ["Item de Verificacao", "Status"], 14, y, cw, 380, rh=7)
    sat_qc = [
        f"Dimensões externas {ss.width:.0f}x{ss.height:.0f}x{ss.depth:.0f} mm (±0.3 mm)",
        "Esquadro geral < 0.5 mm",
        f"Frente dupla {ss.front:.0f} mm bem colada (sem bolhas)",
    ]
    if ss.tweeter_recess_depth > 0:
        sat_qc.append(f"Rebaixo tweeter Ø{ss.tweeter_recess_diameter:.0f} x {ss.tweeter_recess_depth:.0f} mm (±0.2 mm)")
    sat_qc.append(f"Furo tweeter Ø{ss.tweeter_cutout:.0f} mm (±0.2 mm)")
    if ss.tweeter_recess_depth <= 0:
        sat_qc.append("Tweeter de montagem em superfície (sem rebaixo)")
    sat_qc += [
        f"Rebaixo woofer Ø{ss.woofer_recess_diameter:.0f} x {ss.woofer_recess_depth:.0f} mm (±0.2 mm)",
        f"Furo woofer Ø{ss.woofer_cutout:.0f} mm (±0.2 mm)",
        f"Chanfro traseiro 45°, ~{ss.chamfer_width:.0f} mm largura",
        "Travessa com 4 janelas ovais, nervura min. 25 mm",
        "Acabamento PU: 2 demaos + 48 h cura",
        "Massa dos satelites pareada (< 100 g diferenca)",
        "Teste de estanqueidade (retorno lento/controlado)",
        "Polaridade correta (fase + no borne positivo)",
        "Varredura 50 Hz - 20 kHz (sem vibracoes)",
        "Torque tweeter: 1.0 Nm, apertar em cruz",
        "Torque woofer: 2.5 Nm, apertar em cruz",
    ]
    for row in sat_qc:
        y = _table_row(view, [row, "[ ] OK / [ ] NOK"], 14, y, cw, rh=7)

    _hr(view, 14, 386, y)
    y += 2
    y = _section(view, "Checklist de Fabricacao — Subwoofer", 10, y)
    sub_qc = [
        f"Dimensões externas {sw.width:.0f}x{sw.height:.0f}x{sw.depth:.0f} mm (±0.3 mm)",
        f"Divisória dupla {sw.divider:.0f} mm centralizada",
        "2 camaras com volumes identicos (±0.5 L)",
        f"Rebaixo driver Ø{sw.driver_recess_diameter:.0f} x {sw.driver_recess_depth:.0f} mm (±0.2 mm)",
        f"Furo driver Ø{sw.driver_cutout:.0f} mm (±0.2 mm)",
        f"Travessas ({sw.brace_quantity or 0} pcs) posicionadas: acima e abaixo do driver",
        "Bornes no painel traseiro, Y=70 mm base",
        "Teste de estanqueidade em cada camara",
        "Polaridade individual e em fase (sub A + B)",
        "Varredura 30-200 Hz (sem vibracoes)",
        "Torque driver: 2.5 Nm, apertar em cruz",
    ]
    for row in sub_qc:
        y = _table_row(view, [row, "[ ] OK / [ ] NOK"], 14, y, cw, rh=7)

    _hr(view, 14, 386, y)
    y += 2
    y = _section(view, "Manutencao Periodica", 10, y)
    maint = [
        "A cada 6 meses: reapertar para 2.5 Nm (woofer/sub) e 1.0 Nm (tweeter)",
        "Anualmente: inspecionar cabos internos e bornes (oxidacao)",
        "Anualmente: limpar terminais com contato limpo",
        "A cada 2 anos: reaplicar selante nos bornes se necessario",
        "Evitar exposicao prolongada ao sol (UV degrada PU)",
        "Umidade relativa ideal: 40-70% (evitar MDF danificado)",
        "Nao apoiar objetos sobre os cabinets",
        "Transporte: proteger frente dupla (usinagem sensivel)",
    ]
    for r in maint:
        view.text(18, y + 5, f"- {r}", font_size=FONTS.note_bullet, fill="#222", font_family="Courier New")
        y += 7

    return view
