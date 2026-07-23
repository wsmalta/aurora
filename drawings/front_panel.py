"""Front panel machining details — SAT-004 and SUB-004.

Shows the front panel with:
  - Outer dimensions + corner radius
  - Driver cutouts (through holes)
  - Recess outlines (dashed)
  - Screw hole patterns (pcd circles)
  - Chamfer indicators
  - Dimension lines
"""

import math
from drawings.orthographic import OrthoView
from config.master_spec import SatelliteSpec, SubwooferSpec


def _screw_circle(
    view: OrthoView,
    cx: float,
    cy: float,
    radius: float,
    count: int,
    offset_deg: float = 0,
    diameter: float = 3.5,
    layer: str = "CUTOUT",
) -> None:
    """Draw screw holes evenly spaced on a bolt circle."""
    for i in range(count):
        angle = math.radians(offset_deg + i * 360 / count)
        sx = cx + radius * math.cos(angle)
        sy = cy + radius * math.sin(angle)
        view.circle(sx, sy, diameter / 2, fill="#fff", stroke="#000", stroke_width=0.3)


def generate_satellite_front_panel() -> OrthoView:
    s = SatelliteSpec()
    cx = s.woofer_center_x
    tw_y = s.tweeter_center_y
    wf_y = s.woofer_center_y
    p = 10

    view = OrthoView("Painel Frontal — Usinagem", s.width + 60, s.height + 80)

    # Outer panel
    view.rect(
        p, p, s.width, s.height, rx=s.corner_radius, fill="#fafafa", stroke="#000", stroke_width=0.7
    )

    # Center lines
    view.centerline(cx + p, p, cx + p, s.height + p)
    view.centerline(p, tw_y + p, s.width + p, tw_y + p)
    view.centerline(p, wf_y + p, s.width + p, wf_y + p)

    # ── Tweeter ────────────────────────────────────────────────────────────
    # Recess (dashed)
    view.circle(
        cx + p,
        tw_y + p,
        s.tweeter_recess_diameter / 2,
        fill="none",
        stroke="#666",
        stroke_width=0.3,
        stroke_dasharray="4,2",
    )
    # Cutout (through hole)
    view.circle(
        cx + p, tw_y + p, s.tweeter_cutout / 2, fill="none", stroke="#000", stroke_width=0.5
    )
    # Screws — PCD ≈ 0.8 × recess diameter
    tw_pcd = s.tweeter_recess_diameter * 0.38
    _screw_circle(
        view, cx + p, tw_y + p, tw_pcd, s.tweeter_screw_count, offset_deg=45, diameter=3.5
    )
    # Label
    view.text(
        cx + p,
        tw_y + p - s.tweeter_cutout / 2 - 10,
        'Tweeter 1"',
        text_anchor="middle",
        font_size=7,
        fill="#555",
    )

    # ── Woofer ─────────────────────────────────────────────────────────────
    # Recess (dashed)
    view.circle(
        cx + p,
        wf_y + p,
        s.woofer_recess_diameter / 2,
        fill="none",
        stroke="#666",
        stroke_width=0.3,
        stroke_dasharray="4,2",
    )
    # Cutout (through hole)
    view.circle(cx + p, wf_y + p, s.woofer_cutout / 2, fill="none", stroke="#000", stroke_width=0.5)
    # Screws — PCD ≈ 0.75 × recess diameter
    wf_pcd = s.woofer_recess_diameter * 0.45
    _screw_circle(
        view, cx + p, wf_y + p, wf_pcd, s.woofer_screw_count, offset_deg=22.5, diameter=5.5
    )
    # Label
    view.text(
        cx + p,
        wf_y + p - s.woofer_cutout / 2 - 12,
        'Woofer 6.5"',
        text_anchor="middle",
        font_size=7,
        fill="#555",
    )

    # ── Dimensions ─────────────────────────────────────────────────────────
    view.dim_h(p, s.width + p, s.height + p, f"{s.width:.0f}", offset=16)
    view.dim_v(p, p, s.height + p, f"{s.height:.0f}", offset=16)

    # CC distance
    cc = s.woofer_to_tweeter_cc
    view.dim_v(cx + p + 22, tw_y + p, wf_y + p, f"CC {cc:.0f}", offset=14)

    # ── Notes ──────────────────────────────────────────────────────────────
    y_note = s.height + p + 38
    view.text(
        cx + p,
        y_note,
        "Frente dupla: 2×18 mm coladas (36 mm total)",
        text_anchor="middle",
        font_size=7,
        fill="#666",
    )
    view.text(
        cx + p,
        y_note + 10,
        "Chanfro traseiro 45° em todos os furos passantes",
        text_anchor="middle",
        font_size=7,
        fill="#666",
    )
    view.text(
        cx + p,
        y_note + 20,
        "Tolerancia geral: ±0.3 mm  |  Esquadro: ±0.5 mm",
        text_anchor="middle",
        font_size=7,
        fill="#666",
    )

    # Screw pattern callouts
    view.text(p + 2, tw_y + p - 2, f"{s.tweeter_screw_count}x M4 90°", font_size=6, fill="#888")
    view.text(p + 2, wf_y + p - 2, f"{s.woofer_screw_count}x M5 45°", font_size=6, fill="#888")

    return view


def generate_subwoofer_front_panel() -> OrthoView:
    s = SubwooferSpec()
    lx = s.driver_left_x
    rx = s.driver_right_x
    cy = s.driver_center_y
    p = 10

    view = OrthoView("Painel Frontal — Usinagem", s.width + 60, s.height + 80)

    # Outer panel
    view.rect(
        p, p, s.width, s.height, rx=s.corner_radius, fill="#fafafa", stroke="#000", stroke_width=0.7
    )

    # Center lines
    view.centerline(s.width / 2 + p, p, s.width / 2 + p, s.height + p)
    view.centerline(lx + p, p, lx + p, s.height + p)
    view.centerline(rx + p, p, rx + p, s.height + p)
    view.centerline(p, cy + p, s.width + p, cy + p)

    # ── Driver A ───────────────────────────────────────────────────────────
    view.circle(
        lx + p,
        cy + p,
        s.driver_recess_diameter / 2,
        fill="none",
        stroke="#666",
        stroke_width=0.3,
        stroke_dasharray="4,2",
    )
    view.circle(lx + p, cy + p, s.driver_cutout / 2, fill="none", stroke="#000", stroke_width=0.5)
    pcd = s.driver_recess_diameter * 0.42
    _screw_circle(view, lx + p, cy + p, pcd, s.driver_screw_count, offset_deg=22.5, diameter=5.5)
    view.text(
        lx + p,
        cy + p - s.driver_cutout / 2 - 12,
        'Sub A 10"',
        text_anchor="middle",
        font_size=7,
        fill="#555",
    )

    # ── Driver B ───────────────────────────────────────────────────────────
    view.circle(
        rx + p,
        cy + p,
        s.driver_recess_diameter / 2,
        fill="none",
        stroke="#666",
        stroke_width=0.3,
        stroke_dasharray="4,2",
    )
    view.circle(rx + p, cy + p, s.driver_cutout / 2, fill="none", stroke="#000", stroke_width=0.5)
    _screw_circle(view, rx + p, cy + p, pcd, s.driver_screw_count, offset_deg=22.5, diameter=5.5)
    view.text(
        rx + p,
        cy + p - s.driver_cutout / 2 - 12,
        'Sub B 10"',
        text_anchor="middle",
        font_size=7,
        fill="#555",
    )

    # ── Dimensions ─────────────────────────────────────────────────────────
    view.dim_h(p, s.width + p, s.height + p, f"{s.width:.0f}", offset=16)
    view.dim_v(p, p, s.height + p, f"{s.height:.0f}", offset=16)
    view.dim_h(lx + p, rx + p, s.height + p + 22, f"CC {s.driver_center_cc:.0f}", offset=14)

    # ── Notes ──────────────────────────────────────────────────────────────
    y_note = s.height + p + 40
    view.text(
        s.width / 2 + p,
        y_note,
        "Frente dupla: 2×18 mm coladas (36 mm total)",
        text_anchor="middle",
        font_size=7,
        fill="#666",
    )
    view.text(
        s.width / 2 + p,
        y_note + 10,
        "Chanfro traseiro 45° em todos os furos passantes",
        text_anchor="middle",
        font_size=7,
        fill="#666",
    )
    view.text(
        s.width / 2 + p,
        y_note + 20,
        "Cada camara: bornes no painel traseiro (ver SUB-002)",
        text_anchor="middle",
        font_size=7,
        fill="#666",
    )

    view.text(p + 2, cy + p - 2, f"{s.driver_screw_count}x M5", font_size=6, fill="#888")

    return view
