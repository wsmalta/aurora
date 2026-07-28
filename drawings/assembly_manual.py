from drawings.orthographic import OrthoView
from config.master_spec import SatelliteSpec, SubwooferSpec
from exporters.output_config import _SVG_FONTS as FONTS


def _step(
    view: OrthoView,
    num: int,
    title: str,
    detail: str,
    x: float,
    y: float,
    w: float,
    h: float = 30,
) -> float:
    box_color = "#e8f0fe"
    view.rect(x, y, w, h, fill=box_color, stroke="#1a5276", stroke_width=0.4, rx=3)
    view.text(
        x + 4,
        y + 7,
        f"{num}. {title}",
        font_size=FONTS.step_title,
        font_weight="bold",
        fill="#1a5276",
        font_family="Courier New",
    )
    view.text(x + 4, y + 17, detail, font_size=FONTS.step_detail, fill="#333", font_family="Courier New")
    return y + h + 4


def _cabinet_outline(
    view: OrthoView, x: float, y: float, w: float, h: float, label: str = ""
) -> None:
    view.rect(x, y, w, h, fill="none", stroke="#000", stroke_width=0.6)
    view.centerline(x + w / 2, y, x + w / 2, y + h)
    view.centerline(x, y + h / 2, x + w, y + h / 2)
    if label:
        view.text(
            x + w / 2,
            y - 4,
            label,
            font_size=FONTS.annotation,
            fill="#666",
            text_anchor="middle",
            font_family="Courier New",
            font_style="italic",
        )


def generate_satellite_assembly(spec=None, cabinet_name: str = "SATELITE S-165") -> OrthoView:
    s = spec if spec is not None else SatelliteSpec()
    view = OrthoView("Manual de Montagem — SAT-009", 400, 350)
    w, h = 400, 350

    view.rect(0, 0, w, h, fill="white", stroke="none")

    view.text(
        w / 2,
        8,
        f"MANUAL DE MONTAGEM — {cabinet_name}",
        font_size=FONTS.manual_title,
        font_weight="bold",
        fill="#1a5276",
        text_anchor="middle",
        font_family="Courier New",
    )
    view.line(10, 13, w - 10, 13, stroke="#1a5276", stroke_width=0.5)

    view.text(
        w / 2,
        20,
        "Guia passo a passo para montagem do modulo satelite",
        font_size=FONTS.note,
        fill="#666",
        text_anchor="middle",
        font_family="Courier New",
        font_style="italic",
    )

    cw, ch = 70, 155
    cx, cy = 16, 30
    _cabinet_outline(view, cx, cy, cw, ch, "Gabinete")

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
        font_size=FONTS.note_small,
        fill="#155724",
        text_anchor="middle",
        font_family="Courier New",
    )

    view.circle(cx + cw / 2, cy + ch * 0.62, 10, fill="none", stroke="#000", stroke_width=0.4)
    view.text(
        cx + cw / 2,
        cy + ch * 0.62 + 3,
        "W",
        font_size=FONTS.annotation,
        fill="#000",
        text_anchor="middle",
        font_family="Courier New",
    )

    view.circle(cx + cw / 2, cy + ch * 0.18, 5, fill="none", stroke="#000", stroke_width=0.4)
    view.text(
        cx + cw / 2,
        cy + ch * 0.18 + 2,
        "T",
        font_size=FONTS.note_small,
        fill="#000",
        text_anchor="middle",
        font_family="Courier New",
    )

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
        font_size=FONTS.annotation,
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
        font_size=FONTS.annotation,
        fill="#d00",
        font_family="Courier New",
    )

    col_a_x = cx + cw + 30
    col_b_x = col_a_x + 150
    step_w = 118
    step_y_start = 36

    steps = [
        (
            1,
            "Pre-montagem base+laterais+fundo",
            "[ID 8,5,6,9] Esquadro < 0.5 mm. Cola PVA D3.",
        ),
        (
            2,
            "Colar topo",
            "[ID 1] Verificar alinhamento. Cantos sem excesso cola.",
        ),
        (3, "Instalar travessa", "[ID 7] Pela abertura frontal. Topo a topo."),
        (4, "Colar frente dupla", "[ID 4] Pre-usinada: cortes, chanfros, rebaixos."),
        (
            5,
            "Lixamento progressivo",
            "120 -> 180 -> 220 -> 320. Esmerilhar cantos.",
        ),
        (6, "Seladora 2x + lixar 320", "Primer PU antes da pintura."),
        (7, "Pintura PU Preto Acetinado", "48 h cura. Temp. 20-25 °C."),
        (
            8,
            "Instalar borne + crossover",
            "Borne no traseiro. Crossover fixado internamente.",
        ),
        (9, 'Instalar tweeter [ID 3]', "M4, torque 1.0 Nm. Polaridade +."),
        (
            10,
            'Instalar woofer [ID 2]',
            "M5, torque 2.0 Nm. Polaridade +. Apertar em cruz.",
        ),
    ]

    y_a = step_y_start
    y_b = step_y_start
    for i, (num, title, detail) in enumerate(steps):
        if i < 5:
            y_a = _step(view, num, title, detail, col_a_x, y_a, step_w)
        else:
            y_b = _step(view, num, title, detail, col_b_x, y_b, step_w)

    qc_y = 264
    view.rect(cx, qc_y, 385, 60, fill="#fce4ec", stroke="#c00", stroke_width=0.5, rx=3)
    view.text(
        cx + 8,
        qc_y + 9,
        "CONTROLE DE QUALIDADE",
        font_size=FONTS.qc_title,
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
        col = i % 2
        row = i // 2
        view.text(
            cx + 8 + col * 190,
            qc_y + 22 + row * 12,
            f"- {item}",
            font_size=FONTS.qc_item,
            fill="#333",
            font_family="Courier New",
        )

    return view


def generate_subwoofer_assembly(spec=None, cabinet_name: str = 'SUBWOOFER DUAL 10"') -> OrthoView:
    s = spec if spec is not None else SubwooferSpec()
    dy = 35
    view = OrthoView("Manual de Montagem — SUB-009", 400, 277 + dy)
    w, h = 400, 277 + dy

    view.rect(0, 0, w, h, fill="white", stroke="none")

    view.text(
        w / 2,
        8 + dy,
        f'MANUAL DE MONTAGEM — {cabinet_name}',
        font_size=FONTS.manual_title,
        font_weight="bold",
        fill="#1a5276",
        text_anchor="middle",
        font_family="Courier New",
    )
    view.line(10, 11 + dy, w - 10, 11 + dy, stroke="#1a5276", stroke_width=0.5)

    view.text(
        w / 2,
        24 + dy,
        "Guia passo a passo para montagem do subwoofer",
        font_size=FONTS.note,
        fill="#666",
        text_anchor="middle",
        font_family="Courier New",
        font_style="italic",
    )

    cw, ch = 105, 64
    cx, cy = 16, 38 + dy
    _cabinet_outline(view, cx, cy, cw, ch, "Vista superior")

    dx = cx + cw / 2 - 3
    view.rect(dx, cy, 6, ch, fill="#d4edda", stroke="#000", stroke_width=0.4)
    view.text(
        dx + 3,
        cy + ch / 2 + 3,
        "Divisoria",
        font_size=FONTS.diagram_sublabel,
        fill="#155724",
        text_anchor="middle",
        font_family="Courier New",
        transform=f"rotate(-90,{dx + 3},{cy + ch / 2})",
    )

    for x_off in [cw * 0.25, cw * 0.75]:
        view.circle(cx + x_off, cy + ch / 2, 8, fill="none", stroke="#000", stroke_width=0.4)
        view.text(
            cx + x_off,
            cy + ch / 2 + 3,
            '10"',
            font_size=FONTS.diagram_sublabel,
            fill="#000",
            text_anchor="middle",
            font_family="Courier New",
        )

    for y_off in [ch * 0.3, ch * 0.7]:
        bw_br = cw / 2 - 12
        bh_br = 6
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

    col_a_x = 120
    col_b_x = 260
    step_w = 125
    step_y_start = 38 + dy

    steps = [
        (
            1,
            "Pre-montagem base+laterais+div",
            "[ID 9,4,5,6] Div A+B = 36 mm. Esquadro.",
        ),
        (2, "Colar topo e fundo", "[ID 1,10] Verificar alinhamento."),
        (3, "Instalar travessas", "[ID 2] 4 pcs, 2 por camara. Topo a topo."),
        (4, "Colar frente dupla", "[ID 3] 36 mm pre-usinada. Rebaixos e furos."),
        (5, "Lixamento", "120 -> 180 -> 220 -> 320. Cantos vivos."),
        (6, "Seladora 2x + Pintura PU", "PU Preto Acetinado. 48 h de cura."),
        (7, "Instalar bornes", "2 pcs, um por camara. Y=70 mm da base."),
        (8, "Manta + cabos", "Poliester 40 mm. Cabos OFC 2.5 mm2."),
        (9, 'Instalar subwoofers [ID 7,8]', "Torque 2.5 Nm. Apertar em cruz."),
        (10, "Testes finais", "Estanqueidade, polaridade, 30-200 Hz."),
    ]

    y_a = step_y_start
    y_b = step_y_start
    for i, (num, title, detail) in enumerate(steps):
        if i < 5:
            y_a = _step(view, num, title, detail, col_a_x, y_a, step_w)
        else:
            y_b = _step(view, num, title, detail, col_b_x, y_b, step_w)

    qc_y = max(y_a, y_b) + 8
    qc_w = 190
    qc_h = 80
    view.rect(10, qc_y, qc_w, qc_h, fill="#fce4ec", stroke="#c00", stroke_width=0.5, rx=3)
    view.text(
        14,
        qc_y + 9,
        "CONTROLE DE QUALIDADE",
        font_size=FONTS.qc_title,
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
            14,
            qc_y + 22 + i * 14,
            f"- {item}",
            font_size=FONTS.qc_item_small,
            fill="#333",
            font_family="Courier New",
        )

    return view
