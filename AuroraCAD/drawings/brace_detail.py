from drawings.orthographic import OrthoView
from config.master_spec import SatelliteSpec, SubwooferSpec
from drawings.sections import _brace_rows
from exporters.output_config import _SVG_FONTS as FONTS


def _empty_brace_view(note: str = "Sem travessa estrutural") -> OrthoView:
    view = OrthoView("Travessa Estrutural — Detalhamento", 420, 260)
    view.text(210, 108, note, font_size=FONTS.figure_title, fill="#666",
              text_anchor="middle", font_family="Courier New")
    view.text(210, 132,
              "Configure o Tipo de Travessa ou a Quantidade nas configurações avançadas do perfil",
              font_size=FONTS.figure_subtitle, fill="#888", text_anchor="middle", font_family="Courier New")
    view.text(210, 146,
              "para gerar este detalhamento.",
              font_size=FONTS.figure_subtitle, fill="#888", text_anchor="middle", font_family="Courier New")
    return view


def _cab_rows(spec, rows_count: int) -> list[float]:
    """Frações (0=base, 1=topo) de cada travessa para a figura de posição no gabinete."""
    n = max(int(rows_count), 1)
    rows = _brace_rows(spec, n, spec.internal_height, float(spec.panel))
    return [r / spec.internal_height for r in rows]


def _draw_geometry(view, p, base_y, w, h, s, b_type, fm, ww, wh, rr):
    """Figura A — geometria da travessa (vista superior), por tipo."""
    view.text(w / 2 + p, base_y - 11, "Figura A — Geometria da Travessa (vista superior)",
              font_size=FONTS.figure_title, font_weight="bold",
              fill="#34495e", text_anchor="middle", font_family="Courier New")
    if b_type == "vertical":
        # Placa vertical — barra fina atravessando a profundidade
        th = max(10.0, float(s.panel))
        yc = base_y + h / 2
        view.rect(p, yc - th / 2, w, th, fill="#fafafa", stroke="#000", stroke_width=0.7)
        view.centerline(w / 2 + p, yc - th / 2, w / 2 + p, yc + th / 2)
        view.centerline(p, yc, w + p, yc)
        view.dim_h(p, w + p, h + base_y + 10, f"{w:.0f} (prof)", offset=16)
        view.dim_v(p, yc - th / 2, yc + th / 2, f"{th:.0f}", offset=16)
        return
    # Calculate different border dimensions for width and height (support rectangular openings)
    fm_w = (w - ww) / 2
    fm_h = (h - wh) / 2
    view.rect(p, base_y, w, h, fill="#fafafa", stroke="#000", stroke_width=0.7)
    view.centerline(w / 2 + p, base_y, w / 2 + p, h + base_y)
    view.centerline(p, h / 2 + base_y, w + p, h / 2 + base_y)
    if ww > 0 and wh > 0:
        view.rect(p + fm_w, base_y + fm_h, ww, wh, rx=rr, fill="none", stroke="#000", stroke_width=0.5)
        # Overall dimensions
        view.dim_h(p, w + p, h + base_y + 4, f"{w:.0f}", offset=18)
        view.dim_v(p, base_y, h + base_y, f"{h:.0f}", offset=18)
        # Frame dimensions
        view.dim_h(p, p + fm_w, base_y + fm_h + wh / 2, f"Borda {fm_w:.0f}", offset=14)
        view.dim_v(p + fm_w + ww / 2, base_y, base_y + fm_h, f"Borda {fm_h:.0f}", offset=14)
        # Window dimensions
        y_dw = base_y + fm_h + wh + 10
        view.dim_h(p + fm_w, p + fm_w + ww, y_dw, f"Janela {ww:.0f}", offset=6)
        x_dh = p + fm_w + ww + 10
        view.dim_v(x_dh, base_y + fm_h, base_y + fm_h + wh, f"Janela {wh:.0f}", offset=6)
        view.leader(p + fm_w + 2, base_y + fm_h + 4, f"Raio R{rr:.0f}")
        # Window-to-edge distance (bottom border: panel base → window bottom)
        view.dim_v(p + w + 8, base_y, base_y + fm_h, f"Janela a borda {fm_h:.0f}", offset=6)


def _draw_cabinet(view, p, cab_x, cab_y, cab_w, cab_h, rows_frac, fill, fill_txt, label_prefix, two_row_labels, int_h, label_y=None, dim_side="left"):
    """Figura B — posição das travessas no quadro (corte A-A).

    `rows_frac` são frações de 0 (base) a 1 (topo); `int_h` é a altura interna
    em mm usada nas cotas. `label_y` fixa a altura do rótulo da travessa
    (default: acima da barra); `dim_side` posiciona as cotas de posição à
    esquerda (`"left"`) ou à direita (`"right"`) do quadro.
    """
    view.rect(cab_x, cab_y, cab_w, cab_h, fill="none", stroke="#000", stroke_width=0.6)
    ys = sorted(rows_frac, reverse=True)  # topo primeiro
    side_x = cab_x - 10 if dim_side == "left" else cab_x + cab_w + 10
    for i, f in enumerate(ys):
        bar_y = cab_y + cab_h * (1 - f)
        view.rect(cab_x + 2, bar_y - 2, cab_w - 4, 4, fill=fill, stroke="#000", stroke_width=0.3)
        if len(ys) == 2 and two_row_labels:
            lbl = two_row_labels[0] if i == 0 else two_row_labels[1]
        else:
            lbl = f"{label_prefix} {i + 1}"
        ly = label_y if (label_y is not None and len(ys) == 1) else bar_y - 6
        view.text(cab_x + cab_w / 2, ly, lbl,
                  font_size=FONTS.brace_label, fill=fill_txt, text_anchor="middle", font_family="Courier New")
        # Cota da posição da travessa do topo (mm do topo) e da base (mm da base)
        off = 14 if dim_side == "left" else -24
        if i == 0:
            view.dim_v(side_x, cab_y, bar_y, f"{(1 - f) * int_h:.0f}", offset=off)
        if i == len(ys) - 1:
            view.dim_v(side_x, bar_y, cab_y + cab_h, f"{f * int_h:.0f}", offset=off)


def generate_satellite_brace(spec=None) -> OrthoView:
    s = spec if spec is not None else SatelliteSpec()
    b_type = getattr(s, "brace_type", "horizontal")
    qty = s.brace_quantity or 0
    if b_type == "none" or qty <= 0:
        return _empty_brace_view()

    w, h = s.brace_width, s.brace_height  # front-to-back × left-to-right
    ww, wh = s.brace_window_w, s.brace_window_h
    rr, fm = s.brace_window_radius, s.brace_frame

    canvas_w = 420
    cx = canvas_w / 2
    p = cx - w / 2

    view = OrthoView("Travessa Estrutural — Detalhamento", canvas_w, 560)

    base_y = 34
    _draw_geometry(view, p, base_y, w, h, s, b_type, fm, ww, wh, rr)

    # Notas técnicas dinâmicas
    y_note = base_y + h + 34
    links = {
        "horizontal": f"Travessa horizontal — paralela ao fundo  |  janela {ww:.0f}x{wh:.0f} mm",
        "window": "Window Brace — paralela ao defletor frontal, com janela central para o imã",
        "vertical": "Travessa vertical — paralela às laterais",
    }
    view.text(cx, y_note,
              links.get(b_type, "Travessa estrutural"),
              text_anchor="middle", font_size=FONTS.figure_subtitle, fill="#666")
    view.text(cx, y_note + 10,
              f"{qty} unidade(s) por caixa  |  MDF {s.panel:.0f} mm  |  chanfro 45° na face do woofer",
              text_anchor="middle", font_size=FONTS.figure_subtitle, fill="#666")

    y_div = y_note + 28
    view.line(p, y_div, w + p, y_div, stroke="#999", stroke_width=0.2, stroke_dasharray="4,2")
    view.text(cx, y_div + 8, "Figura B — Posição no Gabinete (corte longitudinal A-A)",
              font_size=FONTS.figure_subtitle, font_weight="bold", fill="#34495e", text_anchor="middle", font_family="Courier New")

    cab_w, cab_h = 60, 130
    cab_x = cx - cab_w / 2
    cab_y = y_div + 24
    rows = _cab_rows(s, qty)
    _draw_cabinet(view, p, cab_x, cab_y, cab_w, cab_h, rows, "#d4edda", "#155724",
                  "Travessa", ("T1 (superior)", "T2 (inferior)"), s.internal_height)
    view.dim_v(cab_x - 10, cab_y, cab_y + cab_h, f"{s.height:.0f}", offset=6)
    view.text(cx, cab_y + cab_h + 22,
              "Travessas unem frente ao fundo, reduzindo a flexão do painel frontal.",
              font_size=FONTS.brace_caption, fill="#666", text_anchor="middle", font_family="Courier New", font_style="italic")
    if len(rows) >= 2:
        view.text(cx, cab_y + cab_h + 32,
                  "Woofer 'abraçado' estruturalmente pelas travessas acima e abaixo.",
                  font_size=FONTS.brace_caption, fill="#666", text_anchor="middle", font_family="Courier New", font_style="italic")
    return view


def generate_subwoofer_brace(spec=None) -> OrthoView:
    from structural.braces import subwoofer_braces
    s = spec if spec is not None else SubwooferSpec()
    b_type = getattr(s, "brace_type", "horizontal")
    qty = s.brace_quantity or 0
    if b_type == "none" or qty <= 0:
        return _empty_brace_view()

    # Get single source of truth braces list
    plates = subwoofer_braces(s)
    if not plates:
        return _empty_brace_view()
    plate0 = plates[0]

    # Face-on dimension mapping
    if b_type == "horizontal":
        w, h = plate0.dx, plate0.dy
    elif b_type == "window":
        w, h = plate0.dy, plate0.dz
    else:  # vertical
        w, h = plate0.dx, plate0.dz

    if plate0.opening is not None:
        op = plate0.opening
        ww, wh = op.sz_a, op.sz_b
        rr = op.radius
        fm = (w - ww) / 2
    else:
        ww, wh, rr, fm = 0.0, 0.0, 0.0, 0.0

    canvas_w = 420
    cx = canvas_w / 2
    p = cx - w / 2

    view = OrthoView("Travessa Estrutural — Detalhamento", canvas_w, 700)

    dy = 20
    base_y = 24 + dy
    _draw_geometry(view, p, base_y, w, h, s, b_type, fm, ww, wh, rr)

    y_note = base_y + h + 34
    links = {
        "horizontal": f"Travessa horizontal — paralela ao fundo  |  janela {ww:.0f}x{wh:.0f} mm",
        "window": f"Window Brace — paralela ao frontal  |  janela {ww:.0f}x{wh:.0f} mm (ímã Ø{s.brace_default_magnet_diameter:.0f}mm)",
        "vertical": "Travessa vertical — paralela às laterais",
    }
    view.text(cx, y_note,
              links.get(b_type, "Travessa estrutural"),
              text_anchor="middle", font_size=FONTS.figure_subtitle, fill="#666")
    view.text(cx, y_note + 10,
              f"{qty} unidade(s) no total ({max(1, -(-qty // 2))} por câmara)  |  MDF {s.panel:.0f} mm",
              text_anchor="middle", font_size=FONTS.figure_subtitle, fill="#666")

    y_div = y_note + 28
    view.line(p, y_div, w + p, y_div, stroke="#999", stroke_width=0.2, stroke_dasharray="4,2")
    view.text(cx, y_div + 8, "Figura B — Posição no Gabinete (corte longitudinal A-A)",
              font_size=FONTS.figure_subtitle, font_weight="bold", fill="#34495e", text_anchor="middle", font_family="Courier New")

    chamber_ys = [ch_cx - s.width / 2 for ch_cx in s.driver_centers_x]
    num_ch = len(chamber_ys)
    cab_w, cab_h = 100, 75
    cab_y = y_div + 34
    total_w = cab_w * num_ch + 50 * (num_ch - 1)
    start_x = cx - total_w / 2
    scale_x = cab_w / s.depth
    scale_y = cab_h / s.height

    for i, cq_y in enumerate(chamber_ys):
        cab_x = start_x + i * (cab_w + 50)
        # Outline cavity / box
        view.rect(cab_x, cab_y, cab_w, cab_h, fill="#f5f0e8", stroke="#000", stroke_width=0.5)
        # Top/bottom panels
        view.rect(cab_x, cab_y, cab_w, s.panel * scale_y, fill="#d8c8a8", stroke="#000", stroke_width=0.3)
        view.rect(cab_x, cab_y + cab_h - s.panel * scale_y, cab_w, s.panel * scale_y, fill="#d8c8a8", stroke="#000", stroke_width=0.3)
        # Front/back panels
        view.rect(cab_x, cab_y, s.front * scale_x, cab_h, fill="#d8c8a8", stroke="#000", stroke_width=0.3)
        view.rect(cab_x + (s.depth - s.panel) * scale_x, cab_y, s.panel * scale_x, cab_h, fill="#d8c8a8", stroke="#000", stroke_width=0.3)

        # Draw plates belonging to this chamber
        ch_plates = [pl for pl in plates if abs(pl.cy - cq_y) < 1.0]
        for pl in ch_plates:
            bx = cab_x + (s.depth / 2 - (pl.cx + pl.dx / 2)) * scale_x
            by = cab_y + (s.height / 2 - (pl.cz + pl.dz / 2)) * scale_y
            bw = pl.dx * scale_x
            bh = pl.dz * scale_y
            view.rect(bx, by, bw, bh, fill="#d8c8a8", stroke="#000", stroke_width=0.4)
            if pl.opening is not None:
                op = pl.opening
                if op.thin_axis == "x":
                    gx = bx
                    gw = bw
                    gy = cab_y + (s.height / 2 - (pl.cz + op.sz_b / 2)) * scale_y
                    gh = op.sz_b * scale_y
                    view.rect(gx, gy, gw, gh, fill="#f5f0e8", stroke="#666", stroke_width=0.3, stroke_dasharray="3,3")
                elif op.thin_axis == "z":
                    gx = cab_x + (s.depth / 2 - (pl.cx + op.sz_a / 2)) * scale_x
                    gw = op.sz_a * scale_x
                    gy = by
                    gh = bh
                    view.rect(gx, gy, gw, gh, fill="#f5f0e8", stroke="#666", stroke_width=0.3, stroke_dasharray="3,3")

        # Dimensions
        if i == 0:
            view.dim_v(cab_x - 10, cab_y + s.panel * scale_y, cab_y + cab_h - s.panel * scale_y, f"H int {s.internal_height:.0f}", offset=8)
        else:
            view.dim_v(cab_x + cab_w + 10, cab_y + s.panel * scale_y, cab_y + cab_h - s.panel * scale_y, f"H int {s.internal_height:.0f}", offset=-8)
        view.dim_h(cab_x, cab_x + cab_w, cab_y + cab_h + 8, f"{s.depth:.0f}", offset=6)

    view.text(cx, cab_y + cab_h + 28,
              "Travessas unem frente e fundo, reduzindo a flexão do painel frontal.",
              font_size=FONTS.brace_caption, fill="#666", text_anchor="middle", font_family="Courier New", font_style="italic")
    view.text(cx, cab_y + cab_h + 38,
              "Posicionamento estrutural em profundidade otimizado pelo motor acústico-mecânico.",
              font_size=FONTS.brace_caption, fill="#666", text_anchor="middle", font_family="Courier New", font_style="italic")
    return view
