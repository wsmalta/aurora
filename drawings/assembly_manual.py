"""Assembly manual — SAT-009 and SUB-009 illustrated step-by-step.

Generates an A3 prancha with exploded-style assembly instructions.
"""

from drawings.orthographic import OrthoView
from config.master_spec import SatelliteSpec, SubwooferSpec


def _step(
    view: OrthoView,
    num: int,
    title: str,
    detail: str,
    x: float,
    y: float,
    w: float,
    h: float = 22,
) -> float:
    """Draw one step box with top-left at (x, y). Returns y of next row."""
    box_color = "#e8f0fe"
    view.rect(x, y, w, h, fill=box_color, stroke="#1a5276", stroke_width=0.4, rx=3)
    view.text(
        x + 4,
        y + 9,
        f"{num}. {title}",
        font_size=8,
        font_weight="bold",
        fill="#1a5276",
        font_family="Courier New",
    )
    view.text(
        x + 4, y + 17, detail, font_size=6.5, fill="#333", font_family="Courier New"
    )
    return y + h + 3


def _cabinet_outline(
    view: OrthoView, x: float, y: float, w: float, h: float, label: str = ""
) -> None:
    view.rect(x, y, w, h, fill="none", stroke="#000", stroke_width=0.6)
    view.centerline(x + w / 2, y, x + w / 2, y + h)
    view.centerline(x, y + h / 2, x + w, y + h / 2)
    if label:
        view.text(
            x + w / 2,
            y + h / 2 + 3,
            label,
            font_size=9,
            fill="#888",
            text_anchor="middle",
            font_family="Courier New",
        )


def generate_satellite_assembly() -> OrthoView:
    s = SatelliteSpec()
    view = OrthoView("Manual de Montagem — SAT-009", 400, 277)
    w, h = 400, 277

    view.rect(0, 0, w, h, fill="white", stroke="none")

    # ── Title at top ──────────────────────────────────────────────────────
    view.text(
        w / 2,
        11,
        "MANUAL DE MONTAGEM — SATELITE S-165",
        font_size=11,
        font_weight="bold",
        fill="#1a5276",
        text_anchor="middle",
        font_family="Courier New",
    )
    view.line(10, 14, w - 10, 14, stroke="#1a5276", stroke_width=0.5)

    # ── Cabinet outline (simple side view) — top-left at (16, 20) ────────
    cw, ch = 70, 155
    cx, cy = 16, 20
    _cabinet_outline(view, cx, cy, cw, ch, "Gabinete")

    # Internal brace
    bx = cx + cw * 0.35
    bw = cw * 0.3
    bh = 38
    view.rect(
        bx,
        cy + ch * 0.5 - bh / 2,
        bw,
        bh,
        fill="#d4edda",
        stroke="#000",
        stroke_width=0.4,
    )
    view.text(
        bx + bw / 2,
        cy + ch * 0.5 + 3,
        "Travessa",
        font_size=6,
        fill="#155724",
        text_anchor="middle",
        font_family="Courier New",
    )

    # Woofer indicator
    view.circle(
        cx + cw / 2, cy + ch * 0.62, 10, fill="none", stroke="#000", stroke_width=0.4
    )
    view.text(
        cx + cw / 2,
        cy + ch * 0.62 + 3,
        "W",
        font_size=7,
        fill="#000",
        text_anchor="middle",
        font_family="Courier New",
    )

    # Tweeter indicator
    view.circle(
        cx + cw / 2, cy + ch * 0.18, 5, fill="none", stroke="#000", stroke_width=0.4
    )
    view.text(
        cx + cw / 2,
        cy + ch * 0.18 + 2,
        "T",
        font_size=6,
        fill="#000",
        text_anchor="middle",
        font_family="Courier New",
    )

    # Step callout leaders
    view.line(
        cx + cw + 6,
        cy + ch * 0.12,
        cx + cw + 14,
        cy + ch * 0.12,
        stroke="#d00",
        stroke_width=0.3,
    )
    view.text(
        cx + cw + 16,
        cy + ch * 0.12 + 3,
        "1",
        font_size=7,
        fill="#d00",
        font_family="Courier New",
    )
    view.line(
        cx + cw + 6,
        cy + ch * 0.45,
        cx + cw + 14,
        cy + ch * 0.45,
        stroke="#d00",
        stroke_width=0.3,
    )
    view.text(
        cx + cw + 16,
        cy + ch * 0.45 + 3,
        "3",
        font_size=7,
        fill="#d00",
        font_family="Courier New",
    )

    # ── Steps in 2 columns (5 steps each) ────────────────────────────────
    #   Col A: x=116, Col B: x=258, starting at y=18
    col_a_x = cx + cw + 30  # ≈ 116
    col_b_x = col_a_x + 136  # ≈ 252
    step_w = 128
    step_y_start = 18

    steps = [
        (
            1,
            "Base + laterais + fundo",
            "Pre-montagem sem cola. Conferir esquadro (tol. 0.5 mm).",
        ),
        (
            2,
            "Colagem estrutural",
            "PVA D3, aplicacao continua. Colar todos os paineis.",
        ),
        (3, "Instalar travessa", "Inserir pela abertura frontal. Colar topo a topo."),
        (4, "Colar frente dupla", "Frente pre-usinada (cortes, chanfros, rebaixos)."),
        (
            5,
            "Lixamento progressivo",
            "120 -> 180 -> 220 -> 320. Esmerilhar cantos vivos.",
        ),
        (6, "Seladora (2 demaos)", "Lixar 320 entre demaos. Primer PU antes pintura."),
        (7, "Pintura PU Preto Acetinado", "48 h de cura. Temp. ambiente 20-25 °C."),
        (
            8,
            "Instalar borne+crossover",
            "Borne no painel traseiro. Crossover fixado intern.",
        ),
        (9, 'Instalar tweeter (1")', "Torque uniforme, apertar em cruz. Parafusos M4."),
        (
            10,
            'Instalar woofer (6.5")',
            "Torque uniforme, apertar em cruz. Parafusos M5.",
        ),
    ]

    y_a = step_y_start
    y_b = step_y_start
    for i, (num, title, detail) in enumerate(steps):
        if i < 5:
            y_a = _step(view, num, title, detail, col_a_x, y_a, step_w)
        else:
            y_b = _step(view, num, title, detail, col_b_x, y_b, step_w)

    # ── QC box below the illustration ─────────────────────────────────────
    qc_y = cy + ch + 8  # just below cabinet illustration
    view.rect(
        cx, qc_y, cw + 14, 52, fill="#fce4ec", stroke="#c00", stroke_width=0.5, rx=3
    )
    view.text(
        cx + 4,
        qc_y + 9,
        "CONTROLE DE QUALIDADE",
        font_size=7,
        font_weight="bold",
        fill="#c00",
        font_family="Courier New",
    )
    qc_items = [
        "Diferenca dimensional < 0.5 mm",
        "Diferenca de massa < 100 g",
        "Estanqueidade (retorno lento)",
        "Teste de polaridade",
        "Varredura 50 Hz - 20 kHz",
        "Torque: 2.0 Nm woofer, 1.0 Nm tw.",
    ]
    for i, item in enumerate(qc_items):
        view.text(
            cx + 4,
            qc_y + 18 + i * 5.5,
            f"- {item}",
            font_size=5.5,
            fill="#333",
            font_family="Courier New",
        )

    return view


def generate_subwoofer_assembly() -> OrthoView:
    s = SubwooferSpec()
    view = OrthoView("Manual de Montagem — SUB-009", 400, 277)
    w, h = 400, 277

    view.rect(0, 0, w, h, fill="white", stroke="none")

    # ── Title at top ──────────────────────────────────────────────────────
    view.text(
        w / 2,
        11,
        'MANUAL DE MONTAGEM — SUBWOOFER DUAL 10"',
        font_size=11,
        font_weight="bold",
        fill="#1a5276",
        text_anchor="middle",
        font_family="Courier New",
    )
    view.line(10, 14, w - 10, 14, stroke="#1a5276", stroke_width=0.5)

    # ── Cabinet outline (top view) — top-left at (16, 18) ─────────────────
    cw, ch = 155, 95
    cx, cy = 16, 18
    _cabinet_outline(view, cx, cy, cw, ch, "Vista superior")

    # Divider
    dx = cx + cw / 2 - 3
    view.rect(dx, cy, 6, ch, fill="#d4edda", stroke="#000", stroke_width=0.4)
    view.text(
        dx + 3,
        cy + ch / 2 + 3,
        "Divisoria",
        font_size=5,
        fill="#155724",
        text_anchor="middle",
        font_family="Courier New",
        transform=f"rotate(-90,{dx + 3},{cy + ch / 2})",
    )

    # Driver indicators
    for x_off in [cw * 0.25, cw * 0.75]:
        view.circle(
            cx + x_off, cy + ch / 2, 10, fill="none", stroke="#000", stroke_width=0.4
        )
        view.text(
            cx + x_off,
            cy + ch / 2 + 3,
            '10"',
            font_size=6,
            fill="#000",
            text_anchor="middle",
            font_family="Courier New",
        )

    # Brace positions
    for y_off in [ch * 0.3, ch * 0.7]:
        bw_br = cw / 2 - 12
        bh_br = 8
        bxx = cx + 6
        view.rect(
            bxx,
            cy + y_off - bh_br / 2,
            bw_br,
            bh_br,
            fill="#fff3cd",
            stroke="#000",
            stroke_width=0.3,
        )
        view.rect(
            cx + cw / 2 + 6,
            cy + y_off - bh_br / 2,
            bw_br,
            bh_br,
            fill="#fff3cd",
            stroke="#000",
            stroke_width=0.3,
        )

    # ── Steps in 2 columns (5 steps each) ────────────────────────────────
    col_a_x = cx + cw + 18  # ≈ 189
    col_b_x = col_a_x + 110  # ≈ 299
    step_w = 104
    step_y_start = 18

    steps = [
        (
            1,
            "Base + laterais + divisoria",
            "Div A+B coladas=36 mm. Pre-montagem sem cola.",
        ),
        (2, "Colagem estrutural", "Colar base, laterais, divisoria, topo, fundo."),
        (3, "Instalar travessas (4 pcs)", "2 por camara. 1/3 e 2/3 da altura interna."),
        (4, "Colar frente dupla", "Frente 36 mm pre-usinada com furos e rebaixos."),
        (5, "Lixamento progressivo", "120 -> 180 -> 220 -> 320."),
        (6, "Seladora + Pintura PU", "2 demaos seladora, PU preto acetinado, 48 h."),
        (7, "Instalar bornes (2 pcs)", "Um por camara, painel traseiro, Y=70 mm base."),
        (8, "Manta acustica + cabos", "Manta poliester 40 mm. Cabos OFC 2.5 mm2."),
        (9, 'Instalar subwoofers (10")', "Apertar em cruz. Torque 2.5 Nm. Polaridade."),
        (10, "Testes finais", "Estanqueidade, polaridade, varredura 30-200 Hz."),
    ]

    y_a = step_y_start
    y_b = step_y_start
    for i, (num, title, detail) in enumerate(steps):
        if i < 5:
            y_a = _step(view, num, title, detail, col_a_x, y_a, step_w)
        else:
            y_b = _step(view, num, title, detail, col_b_x, y_b, step_w)

    # ── QC box below the illustration ─────────────────────────────────────
    qc_y = cy + ch + 8
    view.rect(cx, qc_y, cw, 45, fill="#fce4ec", stroke="#c00", stroke_width=0.5, rx=3)
    view.text(
        cx + 4,
        qc_y + 9,
        "CONTROLE DE QUALIDADE",
        font_size=7,
        font_weight="bold",
        fill="#c00",
        font_family="Courier New",
    )
    qc_items = [
        "2 camaras identicas em volume: tol. < 0.5 L",
        "Torque uniforme, apertar em cruz",
        "Teste de polaridade individual e em fase",
        "Varredura 30-200 Hz, conferir vazamentos",
    ]
    for i, item in enumerate(qc_items):
        view.text(
            cx + 8,
            qc_y + 18 + i * 6.5,
            f"- {item}",
            font_size=6,
            fill="#333",
            font_family="Courier New",
        )

    return view
