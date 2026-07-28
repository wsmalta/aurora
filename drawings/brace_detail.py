from drawings.orthographic import OrthoView
from config.master_spec import SatelliteSpec, SubwooferSpec
from exporters.output_config import _SVG_FONTS as FONTS


def generate_satellite_brace(spec=None) -> OrthoView:
    s = spec if spec is not None else SatelliteSpec()
    p = 10
    view = OrthoView("Travessa Estrutural — Detalhamento", s.brace_width + 60, s.brace_height + 240)

    w, h = s.brace_width, s.brace_height  # front-to-back × left-to-right
    ww = s.brace_window_w
    wh = s.brace_window_h
    rr = s.brace_window_radius
    fm = s.brace_frame

    view.text(w / 2 + p, 5, "Figura A — Geometria da Travessa (vista superior)",
              font_size=FONTS.figure_title, font_weight="bold",
              fill="#1a5276", text_anchor="middle", font_family="Courier New")

    # Outer rectangle
    view.rect(p, p + 14, w, h, fill="#fafafa", stroke="#000", stroke_width=0.7)
    view.centerline(w / 2 + p, p + 14, w / 2 + p, h + p + 14)
    view.centerline(p, h / 2 + p + 14, w + p, h / 2 + p + 14)

    # Single large window
    view.rect(
        p + fm,
        p + 14 + fm,
        ww,
        wh,
        rx=rr,
        fill="none",
        stroke="#000",
        stroke_width=0.5,
    )

    # Overall dimensions
    view.dim_h(p, w + p, h + p + 14, f"{w:.0f} (prof)", offset=16)
    view.dim_v(p, p + 14, h + p + 14, f"{h:.0f} (larg)", offset=16)

    # Frame dimension
    view.dim_h(p, p + fm, p + 14 + fm + wh / 2, f"Moldura {fm:.0f}", offset=14)

    # Window dimensions
    y_dw = p + 14 + fm + wh + 10
    view.dim_h(p + fm, p + fm + ww, y_dw, f"{ww:.0f}", offset=6)
    x_dh = p + fm + ww + 10
    view.dim_v(x_dh, p + 14 + fm, p + 14 + fm + wh, f"{wh:.0f}", offset=6)

    view.leader(p + fm + 2, p + 14 + fm + 4, f"Raio R{rr:.0f}")

    y_note = h + p + 38
    view.text(w / 2 + p, y_note,
              f"Travessa horizontal — paralela ao fundo  |  Janela {ww:.0f}x{wh:.0f} mm",
              text_anchor="middle", font_size=FONTS.figure_subtitle, fill="#666")
    view.text(w / 2 + p, y_note + 10,
              "Area livre ~55%  |  Chanfro 45x6 mm (face woofer)  |  2 unidades por caixa",
              text_anchor="middle", font_size=FONTS.figure_subtitle, fill="#666")

    y_div = y_note + 24
    view.line(p, y_div, w + p, y_div, stroke="#999", stroke_width=0.2, stroke_dasharray="4,2")

    view.text(w / 2 + p, y_div + 8, "Figura B — Posicao no Gabinete (corte longitudinal A-A)",
              font_size=FONTS.figure_subtitle, font_weight="bold", fill="#1a5276", text_anchor="middle", font_family="Courier New")

    cab_w, cab_h = 50, 100
    cab_x = p + 20
    cab_y = y_div + 20
    view.rect(cab_x, cab_y, cab_w, cab_h, fill="none", stroke="#000", stroke_width=0.6)
    # Two horizontal braces at 1/3 and 2/3 height (measured from bottom)
    by1 = cab_y + cab_h - cab_h * s.brace_pos_y1 / s.internal_height
    by2 = cab_y + cab_h - cab_h * s.brace_pos_y2 / s.internal_height
    view.rect(cab_x + 2, by1 - 2, cab_w - 4, 4, fill="#d4edda", stroke="#000", stroke_width=0.3)
    view.rect(cab_x + 2, by2 - 2, cab_w - 4, 4, fill="#d4edda", stroke="#000", stroke_width=0.3)
    view.text(cab_x + cab_w / 2, by1 - 6, "T1 (~1/3 H)",
              font_size=FONTS.brace_label, fill="#155724", text_anchor="middle", font_family="Courier New")
    view.text(cab_x + cab_w / 2, by2 - 6, "T2 (~2/3 H)",
              font_size=FONTS.brace_label, fill="#155724", text_anchor="middle", font_family="Courier New")
    view.dim_v(cab_x - 10, cab_y, cab_y + cab_h, f"{s.height:.0f}", offset=6)
    view.dim_v(cab_x - 10, cab_y, by1, f"{s.brace_pos_y1:.0f}", offset=12)
    view.dim_v(cab_x - 10, by2, cab_y + cab_h, f"{s.internal_height - s.brace_pos_y2:.0f}", offset=12)

    view.text(w / 2 + p, cab_y + cab_h + 22,
              "Travessas acima e abaixo do woofer — unem frente ao fundo, reduzem flexao do painel frontal.",
              font_size=FONTS.brace_caption, fill="#666", text_anchor="middle", font_family="Courier New", font_style="italic")
    view.text(w / 2 + p, cab_y + cab_h + 32,
              "Woofer 'abracado' estruturalmente pelas duas travessas.",
              font_size=FONTS.brace_caption, fill="#666", text_anchor="middle", font_family="Courier New", font_style="italic")

    return view


def generate_subwoofer_brace(spec=None) -> OrthoView:
    s = spec if spec is not None else SubwooferSpec()
    p = 10
    view = OrthoView(
        "Travessa Estrutural — Detalhamento", s.brace_width + 60, s.brace_height + 320
    )

    w, h = s.brace_width, s.brace_height  # front-to-back × left-to-right
    ww = s.brace_window_w
    wh = s.brace_window_h
    rr = s.brace_window_radius
    fm = s.brace_frame
    dy = 40

    view.text(w / 2 + p, 5 + dy, "Figura A — Geometria da Travessa (vista superior)",
              font_size=FONTS.figure_title, font_weight="bold",
              fill="#1a5276", text_anchor="middle", font_family="Courier New")

    # Outer rectangle
    view.rect(p, p + 14 + dy, w, h, fill="#fafafa", stroke="#000", stroke_width=0.7)
    view.centerline(w / 2 + p, p + 14 + dy, w / 2 + p, h + p + 14 + dy)
    view.centerline(p, h / 2 + p + 14 + dy, w + p, h / 2 + p + 14 + dy)

    # Single large window
    view.rect(
        p + fm,
        p + 14 + fm + dy,
        ww,
        wh,
        rx=rr,
        fill="none",
        stroke="#000",
        stroke_width=0.5,
    )

    # Overall dimensions
    view.dim_h(p, w + p, h + p + 14 + dy, f"{w:.0f}", offset=16)
    view.dim_v(p, p + 14 + dy, h + p + 14 + dy, f"{h:.0f}", offset=16)

    # Frame dimension
    view.dim_h(p, p + fm, p + 14 + fm + wh / 2 + dy, f"Moldura {fm:.0f}", offset=14)

    # Window dimensions
    y_dw = p + 14 + fm + wh + 10 + dy
    view.dim_h(p + fm, p + fm + ww, y_dw, f"{ww:.0f}", offset=6)
    x_dh = p + fm + ww + 10
    view.dim_v(x_dh, p + 14 + fm + dy, p + 14 + fm + wh + dy, f"{wh:.0f}", offset=6)

    view.leader(p + fm + 2, p + 14 + fm + 4 + dy, f"Raio R{rr:.0f}")

    y_note = h + p + 38 + dy
    view.text(w / 2 + p, y_note,
              f"Travessa horizontal — paralela ao fundo  |  Janela {ww:.0f}x{wh:.0f} mm",
              text_anchor="middle", font_size=FONTS.figure_subtitle, fill="#666")
    view.text(w / 2 + p, y_note + 10,
              f"Area livre ~56%  |  Chanfro 45x8 mm  |  {s.brace_quantity} unidades ({s.brace_quantity // 2} por camara)",
              text_anchor="middle", font_size=FONTS.figure_subtitle, fill="#666")

    y_div = y_note + 24
    view.line(p, y_div, w + p, y_div, stroke="#999", stroke_width=0.2, stroke_dasharray="4,2")

    gap_before_b = 14
    gap_after_b = 28
    view.text(w / 2 + p, y_div + 8 + gap_before_b, "Figura B — Posicao no Gabinete (corte longitudinal A-A)",
              font_size=FONTS.figure_subtitle, font_weight="bold", fill="#1a5276", text_anchor="middle", font_family="Courier New")

    cab_w, cab_h = 80, 60
    cab_x = p + 10
    cab_y = y_div + 20 + gap_before_b
    view.rect(cab_x, cab_y, cab_w, cab_h, fill="none", stroke="#000", stroke_width=0.6)
    # Two horizontal braces at 1/3 and 2/3 height
    by1 = cab_y + cab_h / 3
    by2 = cab_y + 2 * cab_h / 3
    view.rect(cab_x + 2, by1 - 2, cab_w - 4, 4, fill="#fff3cd", stroke="#000", stroke_width=0.3)
    view.rect(cab_x + 2, by2 - 2, cab_w - 4, 4, fill="#fff3cd", stroke="#000", stroke_width=0.3)
    view.text(cab_x + cab_w / 2, by1 - 6, "T1 (1/3 H)",
              font_size=FONTS.brace_label, fill="#856404", text_anchor="middle", font_family="Courier New")
    view.text(cab_x + cab_w / 2, by2 - 6, "T2 (2/3 H)",
              font_size=FONTS.brace_label, fill="#856404", text_anchor="middle", font_family="Courier New")
    view.dim_v(cab_x - 10, cab_y, cab_y + cab_h, f"H int {s.internal_height:.0f}", offset=8)
    view.dim_v(cab_x - 10, cab_y, by1, f"{s.brace_pos_y1:.0f}", offset=14)
    view.dim_v(cab_x - 10, by2, cab_y + cab_h, f"{s.internal_height - s.brace_pos_y2:.0f}", offset=14)

    cab_x2 = cab_x + cab_w + 20
    view.rect(cab_x2, cab_y, cab_w, cab_h, fill="none", stroke="#000", stroke_width=0.6)
    view.rect(cab_x2 + 2, by1 - 2, cab_w - 4, 4, fill="#fff3cd", stroke="#000", stroke_width=0.3)
    view.rect(cab_x2 + 2, by2 - 2, cab_w - 4, 4, fill="#fff3cd", stroke="#000", stroke_width=0.3)
    view.text(cab_x2 + cab_w / 2, by1 - 6, "T1 (1/3 H)",
              font_size=FONTS.brace_label, fill="#856404", text_anchor="middle", font_family="Courier New")
    view.text(cab_x2 + cab_w / 2, by2 - 6, "T2 (2/3 H)",
              font_size=FONTS.brace_label, fill="#856404", text_anchor="middle", font_family="Courier New")
    view.dim_h(cab_x2, cab_x2 + cab_w, cab_y - 10, f"{s.chamber_depth:.0f}", offset=6)

    # Annotation at bottom
    view.text(w / 2 + p, cab_y + cab_h + 22 + gap_after_b,
              "Travessas unem frente e fundo, reduzindo flexao do painel frontal.",
              font_size=FONTS.brace_caption, fill="#666", text_anchor="middle", font_family="Courier New", font_style="italic")
    view.text(w / 2 + p, cab_y + cab_h + 32 + gap_after_b,
              "Divisoria central dupla (36 mm) completa a malha estrutural bidirecional.",
              font_size=FONTS.brace_caption, fill="#666", text_anchor="middle", font_family="Courier New", font_style="italic")
    view.text(w / 2 + p, cab_y + cab_h + 32,
              "Divisoria central dupla (36 mm) completa a malha estrutural bidirecional.",
              font_size=FONTS.brace_caption, fill="#666", text_anchor="middle", font_family="Courier New", font_style="italic")

    return view
