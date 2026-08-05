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
              fill="#1a5276", text_anchor="middle", font_family="Courier New")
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
        # Window-to-edge distance
        view.dim_v(p + w + 8, base_y + fm_h, base_y + fm_h + wh, f"Janela a borda {fm_h:.0f}", offset=6)


def _draw_cabinet(view, p, cab_x, cab_y, cab_w, cab_h, rows_frac, fill, fill_txt, label_prefix, two_row_labels, int_h):
    """Figura B — posição das travessas no quadro (corte A-A).

    `rows_frac` são frações de 0 (base) a 1 (topo); `int_h` é a altura interna
    em mm usada nas cotas.
    """
    view.rect(cab_x, cab_y, cab_w, cab_h, fill="none", stroke="#000", stroke_width=0.6)
    ys = sorted(rows_frac, reverse=True)  # topo primeiro
    for i, f in enumerate(ys):
        bar_y = cab_y + cab_h * (1 - f)
        view.rect(cab_x + 2, bar_y - 2, cab_w - 4, 4, fill=fill, stroke="#000", stroke_width=0.3)
        if len(ys) == 2 and two_row_labels:
            lbl = two_row_labels[0] if i == 0 else two_row_labels[1]
        else:
            lbl = f"{label_prefix} {i + 1}"
        view.text(cab_x + cab_w / 2, bar_y - 6, lbl,
                  font_size=FONTS.brace_label, fill=fill_txt, text_anchor="middle", font_family="Courier New")
        # Cota da posição da travessa do topo (mm do topo) e da base (mm da base)
        if i == 0:
            view.dim_v(cab_x - 10, cab_y, bar_y, f"{(1 - f) * int_h:.0f}", offset=14)
        if i == len(ys) - 1:
            view.dim_v(cab_x - 10, bar_y, cab_y + cab_h, f"{f * int_h:.0f}", offset=14)


def generate_satellite_brace(spec=None) -> OrthoView:
    s = spec if spec is not None else SatelliteSpec()
    p = 10
    b_type = getattr(s, "brace_type", "horizontal")
    qty = s.brace_quantity or 0
    if b_type == "none" or qty <= 0:
        return _empty_brace_view()

    w, h = s.brace_width, s.brace_height  # front-to-back × left-to-right
    ww, wh = s.brace_window_w, s.brace_window_h
    rr, fm = s.brace_window_radius, s.brace_frame

    view = OrthoView("Travessa Estrutural — Detalhamento", w + 100, 560)

    base_y = p + 24
    _draw_geometry(view, p, base_y, w, h, s, b_type, fm, ww, wh, rr)

    # Notas técnicas dinâmicas
    y_note = base_y + h + 20
    links = {
        "horizontal": f"Travessa horizontal — paralela ao fundo  |  janela {ww:.0f}x{wh:.0f} mm",
        "window": "Window Brace — paralela ao defletor frontal, com janela central para o imã",
        "vertical": "Travessa vertical — paralela às laterais",
    }
    view.text(w / 2 + p, y_note,
              links.get(b_type, "Travessa estrutural"),
              text_anchor="middle", font_size=FONTS.figure_subtitle, fill="#666")
    view.text(w / 2 + p, y_note + 10,
              f"{qty} unidade(s) por caixa  |  MDF {s.panel:.0f} mm  |  chanfro 45° na face do woofer",
              text_anchor="middle", font_size=FONTS.figure_subtitle, fill="#666")

    y_div = y_note + 28
    view.line(p, y_div, w + p, y_div, stroke="#999", stroke_width=0.2, stroke_dasharray="4,2")
    view.text(w / 2 + p, y_div + 8, "Figura B — Posição no Gabinete (corte longitudinal A-A)",
              font_size=FONTS.figure_subtitle, font_weight="bold", fill="#1a5276", text_anchor="middle", font_family="Courier New")

    cab_w, cab_h = 60, 130
    cab_x = p + 15
    cab_y = y_div + 24
    rows = _cab_rows(s, qty)
    _draw_cabinet(view, p, cab_x, cab_y, cab_w, cab_h, rows, "#d4edda", "#155724",
                  "Travessa", ("T1 (superior)", "T2 (inferior)"), s.internal_height)
    view.dim_v(cab_x - 10, cab_y, cab_y + cab_h, f"{s.height:.0f}", offset=6)
    view.text(w / 2 + p, cab_y + cab_h + 22,
              "Travessas unem frente ao fundo, reduzindo a flexão do painel frontal.",
              font_size=FONTS.brace_caption, fill="#666", text_anchor="middle", font_family="Courier New", font_style="italic")
    if len(rows) >= 2:
        view.text(w / 2 + p, cab_y + cab_h + 32,
                  "Woofer 'abraçado' estruturalmente pelas travessas acima e abaixo.",
                  font_size=FONTS.brace_caption, fill="#666", text_anchor="middle", font_family="Courier New", font_style="italic")
    return view


def generate_subwoofer_brace(spec=None) -> OrthoView:
    from structural.braces import subwoofer_braces
    s = spec if spec is not None else SubwooferSpec()
    p = 10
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

    view = OrthoView("Travessa Estrutural — Detalhamento", w + 100, 620)

    dy = 40
    base_y = p + 24 + dy
    _draw_geometry(view, p, base_y, w, h, s, b_type, fm, ww, wh, rr)

    y_note = base_y + h + 20
    links = {
        "horizontal": f"Travessa horizontal — paralela ao fundo  |  janela {ww:.0f}x{wh:.0f} mm",
        "window": f"Window Brace — paralela ao frontal  |  janela {ww:.0f}x{wh:.0f} mm (ímã Ø{s.brace_default_magnet_diameter:.0f}mm)",
        "vertical": "Travessa vertical — paralela às laterais",
    }
    view.text(w / 2 + p, y_note,
              links.get(b_type, "Travessa estrutural"),
              text_anchor="middle", font_size=FONTS.figure_subtitle, fill="#666")
    view.text(w / 2 + p, y_note + 10,
              f"{qty} unidade(s) no total ({max(1, -(-qty // 2))} por câmara)  |  MDF {s.panel:.0f} mm",
              text_anchor="middle", font_size=FONTS.figure_subtitle, fill="#666")

    y_div = y_note + 28
    view.line(p, y_div, w + p, y_div, stroke="#999", stroke_width=0.2, stroke_dasharray="4,2")
    view.text(w / 2 + p, y_div + 8, "Figura B — Posição no Gabinete (corte longitudinal A-A)",
              font_size=FONTS.figure_subtitle, font_weight="bold", fill="#1a5276", text_anchor="middle", font_family="Courier New")

    rows = _cab_rows(s, max(1, -(-qty // 2)))
    cab_w, cab_h = 70, 70
    cab_y = y_div + 26
    for cab_x in [p + 8, p + 8 + cab_w + 20]:
        _draw_cabinet(view, p, cab_x, cab_y, cab_w, cab_h, rows, "#fff3cd", "#856404",
                      "Travessa", ("T1 (acima do driver)", "T2 (abaixo do driver)"), s.internal_height)
        view.dim_v(cab_x - 10, cab_y, cab_y + cab_h, f"H int {s.internal_height:.0f}", offset=8)
    view.dim_h(p + 8, p + 8 + cab_w, cab_y - 10, f"{s.chamber_depth:.0f}", offset=6)

    view.text(w / 2 + p, cab_y + cab_h + 22,
              "Travessas unem frente e fundo, reduzindo a flexão do painel frontal.",
              font_size=FONTS.brace_caption, fill="#666", text_anchor="middle", font_family="Courier New", font_style="italic")
    view.text(w / 2 + p, cab_y + cab_h + 32,
              "Divisória central dupla (36 mm) completa a malha estrutural bidirecional.",
              font_size=FONTS.brace_caption, fill="#666", text_anchor="middle", font_family="Courier New", font_style="italic")
    return view
