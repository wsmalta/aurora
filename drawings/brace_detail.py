"""Structural bracing detail — SAT-005 and SUB-005.

Shows the brace panel(s) with oval window cutouts and dimensions.
"""

from drawings.orthographic import OrthoView
from config.master_spec import SatelliteSpec, SubwooferSpec


def generate_satellite_brace() -> OrthoView:
    s = SatelliteSpec()
    p = 10
    view = OrthoView("Travessa Estrutural — Janelas Ovais", s.brace_width + 40, s.brace_height + 60)

    w, h = s.brace_width, s.brace_height
    rr = s.brace_window_radius
    rib = s.brace_min_rib

    view.rect(p, p, w, h, fill="#fafafa", stroke="#000", stroke_width=0.7)
    view.centerline(w / 2 + p, p, w / 2 + p, h + p)
    view.centerline(p, h / 2 + p, w + p, h / 2 + p)

    # 4 oval windows: 2 columns × 2 rows
    n_cols = 2
    n_rows = 2  # per spec: brace_window_count = 4
    gap_x = (w - 2 * rib - 2 * rib) / (n_cols + 1)  # space between windows
    gap_y = (h - 2 * rib - 2 * rib) / (n_rows + 1)

    for row in range(n_rows):
        for col in range(n_cols):
            ox = p + rib + gap_x * (col + 0.5)
            oy = p + rib + gap_y * (row + 0.5)
            ww = gap_x - 4  # window width (slightly less than spacing)
            wh = gap_y - 4  # window height
            if ww <= 0 or wh <= 0:
                continue
            # Oval = rect with rounded corners
            view.rect(
                ox - ww / 2,
                oy - wh / 2,
                ww,
                wh,
                rx=min(rr, ww / 2, wh / 2),
                fill="none",
                stroke="#000",
                stroke_width=0.5,
            )

    # Dimensions
    view.dim_h(p, w + p, h + p, f"{w:.0f}", offset=16)
    view.dim_v(p, p, h + p, f"{h:.0f}", offset=16)

    # Window spacing callout
    view.dim_h(p + rib, p + rib + gap_x, p + h / 2 - 12, f"{gap_x:.0f}", offset=12)

    # Notes
    view.text(
        w / 2 + p,
        h + p + 22,
        f"{s.brace_window_count} janelas ovais  |  "
        f"Nervura min: {rib:.0f} mm  |  "
        f"Raio: R{rr:.0f}",
        text_anchor="middle",
        font_size=7,
        fill="#666",
    )
    view.text(
        w / 2 + p,
        h + p + 32,
        "Area livre: ≈68%  |  Posicao: 2/3 altura interna, atras do woofer",
        text_anchor="middle",
        font_size=7,
        fill="#666",
    )

    return view


def generate_subwoofer_brace() -> OrthoView:
    s = SubwooferSpec()
    p = 10
    view = OrthoView(
        "Travessa Estrutural — Janelas", s.brace_actual_width + 40, s.brace_height + 60
    )

    w, h = s.brace_actual_width, s.brace_height

    view.rect(p, p, w, h, fill="#fafafa", stroke="#000", stroke_width=0.7)
    view.centerline(w / 2 + p, p, w / 2 + p, h + p)
    view.centerline(p, h / 2 + p, w + p, h / 2 + p)

    # 2 oval windows per brace (per spec)
    ww = w * 0.55  # window width ~55% of brace width
    wh = h * 0.5  # window height ~50% of brace height
    rr = min(17.5, ww / 2, wh / 2)

    for x_pos in [w / 2 - ww / 2 - 4, w / 2 + 4]:
        view.rect(
            p + x_pos,
            p + h / 2 - wh / 2,
            ww,
            wh,
            rx=rr,
            fill="none",
            stroke="#000",
            stroke_width=0.5,
        )

    # Dimensions
    view.dim_h(p, w + p, h + p, f"{w:.0f}", offset=16)
    view.dim_v(p, p, h + p, f"{h:.0f}", offset=16)

    # Notes
    view.text(
        w / 2 + p,
        h + p + 22,
        f"2 janelas por travessa  |  {s.brace_quantity} travessas no total",
        text_anchor="middle",
        font_size=7,
        fill="#666",
    )
    view.text(
        w / 2 + p,
        h + p + 32,
        "Posicao: 1/3 e 2/3 da altura interna  |  Colagem topo a topo",
        text_anchor="middle",
        font_size=7,
        fill="#666",
    )

    return view
