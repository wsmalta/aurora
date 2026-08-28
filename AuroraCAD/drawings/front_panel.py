import math
from drawings.orthographic import OrthoView
from config.master_spec import SatelliteSpec, SubwooferSpec
from exporters.output_config import _SVG_FONTS as FONTS
from acoustic.calculator import DRIVERS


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
    for i in range(count):
        angle = math.radians(offset_deg + i * 360 / count)
        sx = cx + radius * math.cos(angle)
        sy = cy + radius * math.sin(angle)
        view.circle(sx, sy, diameter / 2, fill="#fff", stroke="#000", stroke_width=0.3)


def compute_scale(view_w: float, view_h: float, area_w: float, area_h: float) -> float:
    return min(area_w / view_w, area_h / view_h, 1.0)


def generate_satellite_front_panel(spec=None, sat_driver_key="BOMBER6-100-4") -> OrthoView:
    s = spec if spec is not None else SatelliteSpec()
    cx = s.woofer_center_x
    tw_y = s.tweeter_center_y
    wf_y = s.woofer_center_y
    p = 10
    margin_extra = 60

    view = OrthoView("Painel Frontal — Usinagem", s.width + margin_extra, s.height + 80)

    view.rect(
        p, p, s.width, s.height, rx=s.corner_radius, fill="#fafafa", stroke="#000", stroke_width=0.7
    )

    view.centerline(cx + p, p, cx + p, s.height + p)
    view.centerline(p, tw_y + p, s.width + p, tw_y + p)
    view.centerline(p, wf_y + p, s.width + p, wf_y + p)

    if s.tweeter_recess_depth > 0:
        view.circle(
            cx + p,
            tw_y + p,
            s.tweeter_recess_diameter / 2,
            fill="none",
            stroke="#666",
            stroke_width=0.3,
            stroke_dasharray="4,2",
        )
    view.circle(
        cx + p, tw_y + p, s.tweeter_cutout / 2, fill="none", stroke="#000", stroke_width=0.5
    )
    tw_pcd = s.tweeter_screw_pcd / 2
    _screw_circle(
        view, cx + p, tw_y + p, tw_pcd, s.tweeter_screw_count, offset_deg=45, diameter=3.5
    )
    view.text(
        cx + p,
        tw_y + p - s.tweeter_cutout / 2 - 10,
        'Tweeter 1"',
        text_anchor="middle",
font_size=FONTS.annotation,
                fill="#555",
            )

    view.circle(
        cx + p,
        wf_y + p,
        s.woofer_recess_diameter / 2,
        fill="none",
        stroke="#666",
        stroke_width=0.3,
        stroke_dasharray="4,2",
    )
    view.circle(cx + p, wf_y + p, s.woofer_cutout / 2, fill="none", stroke="#000", stroke_width=0.5)
    wf_pcd = s.woofer_screw_pcd / 2
    _screw_circle(
        view, cx + p, wf_y + p, wf_pcd, s.woofer_screw_count, offset_deg=22.5, diameter=5.5
    )
    view.text(
        cx + p,
        wf_y + p - s.woofer_cutout / 2 - 12,
        f'Woofer 6" ({DRIVERS[sat_driver_key].name})',
        text_anchor="middle",
font_size=FONTS.annotation,
                fill="#555",
            )

    view.dim_h(p, s.width + p, s.height + p, f"{s.width:.0f}", offset=16)
    view.dim_v(p, p, s.height + p, f"{s.height:.0f}", offset=16)

    cc = s.woofer_to_tweeter_cc
    view.dim_v(cx + p + 22, tw_y + p, wf_y + p, f"CC {cc:.0f}", offset=14)

    view.leader(cx + p, tw_y + p, f'Furo tweeter Ø{s.tweeter_cutout:.0f}')
    view.leader(cx + p, wf_y + p, f'Furo woofer Ø{s.woofer_cutout:.0f}')

    if s.tweeter_recess_depth > 0:
        view.leader(cx + p + 18, tw_y + p - 10, f'Rebaixo Ø{s.tweeter_recess_diameter:.0f} ({s.tweeter_recess_depth:.0f} mm)', direction="right")
    view.leader(cx + p + 18, wf_y + p - 10, f'Rebaixo Ø{s.woofer_recess_diameter:.0f} ({s.woofer_recess_depth:.0f} mm)', direction="right")

    tw_pcd = s.tweeter_screw_pcd / 2
    wf_pcd = s.woofer_screw_pcd / 2
    if s.tweeter_screw_count > 0 and tw_pcd > 0:
        view.leader(cx + p + tw_pcd + 6, tw_y + p + 24, f'PCD {tw_pcd*2:.0f} ({s.tweeter_screw_count}x M{s.tweeter_screw_size.replace("M","")})', direction="right")
    view.leader(cx + p + wf_pcd + 6, wf_y + p, f'PCD {wf_pcd*2:.0f} ({s.woofer_screw_count}x M{s.woofer_screw_size.replace("M","")})', direction="right")

    view.dim_v(s.width + p + 14, p, tw_y + p, f"Y {s.tweeter_center_y:.0f}", offset=12)
    view.dim_v(s.width + p + 26, tw_y + p, wf_y + p, f"Y {s.woofer_center_y:.0f}", offset=12)

    rebaixo_note = f"Rebaixo prof. {s.woofer_recess_depth:.0f} mm"
    if s.tweeter_recess_depth > 0:
        rebaixo_note += f" / tweeter {s.tweeter_recess_depth:.0f} mm"
    view.leader(p + s.width + 6, p + s.height - 10, rebaixo_note, direction="right")

    y_note = s.height + p + 38
    view.text(
        cx + p,
        y_note,
        f"Frente dupla: 2×{s.panel:.0f} mm coladas ({s.front:.0f} mm total)",
        text_anchor="middle",
font_size=FONTS.note,
                fill="#666",
    )
    view.text(
        cx + p,
        y_note + 10,
        "Chanfro traseiro 45° em todos os furos passantes",
        text_anchor="middle",
font_size=FONTS.note,
                fill="#666",
    )
    view.text(
        cx + p,
        y_note + 20,
        "Tolerancia geral: ±0.3 mm  |  Esquadro: ±0.5 mm",
        text_anchor="middle",
font_size=FONTS.note,
                fill="#666",
    )

    if s.tweeter_screw_count > 0:
        view.text(p + 2, tw_y + p - 2, f"{s.tweeter_screw_count}x M4 90°", font_size=FONTS.note_small, fill="#888")
    view.text(p + 2, wf_y + p - 2, f"{s.woofer_screw_count}x M6 (bucha americana)", font_size=FONTS.note_small, fill="#888")

    return view


def generate_subwoofer_front_panel(spec=None) -> OrthoView:
    s = spec if spec is not None else SubwooferSpec()
    centers = s.driver_centers_x
    cy = s.driver_center_y
    p = 10
    margin_extra = 60

    view = OrthoView("Painel Frontal — Usinagem", s.width + margin_extra, s.height + 100)

    view.rect(
        p, p, s.width, s.height, rx=s.corner_radius, fill="#fafafa", stroke="#000", stroke_width=0.7
    )

    view.centerline(s.width / 2 + p, p, s.width / 2 + p, s.height + p)
    for x in centers:
        view.centerline(x + p, p, x + p, s.height + p)
    view.centerline(p, cy + p, s.width + p, cy + p)

    pcd = s.driver_screw_pcd / 2
    for i, x in enumerate(centers):
        cx = x + p
        view.circle(
            cx,
            cy + p,
            s.driver_recess_diameter / 2,
            fill="none",
            stroke="#666",
            stroke_width=0.3,
            stroke_dasharray="4,2",
        )
        view.circle(cx, cy + p, s.driver_cutout / 2, fill="none", stroke="#000", stroke_width=0.5)
        _screw_circle(view, cx, cy + p, pcd, s.driver_screw_count, offset_deg=22.5, diameter=5.5)
        num = "Sub" if len(centers) == 1 else f"Sub {'A' if i == 0 else 'B'}"
        view.text(
            cx,
            cy + p - s.driver_cutout / 2 - 14,
            f'{num} 10"',
            text_anchor="middle",
            font_size=9,
            fill="#555",
        )

    view.dim_h(p, s.width + p, s.height + p, f"{s.width:.0f}", offset=16)
    view.dim_v(p, p, s.height + p, f"{s.height:.0f}", offset=16)
    if len(centers) > 1:
        view.dim_h(centers[0] + p, centers[-1] + p, s.height + p + 22, f"CC {s.driver_center_cc:.0f}", offset=14)
        view.dim_h(p, centers[0] + p, s.height + p + 36, f"X {centers[0]:.0f} (borda esq.)", offset=14)
        view.dim_h(centers[-1] + p, s.width + p, s.height + p + 36, f"X {s.width - centers[-1]:.0f} (borda dir.)", offset=14)
    else:
        view.dim_h(p, centers[0] + p, s.height + p + 22, f"X {centers[0]:.0f} (borda)", offset=14)

    view.dim_v(s.width + p + 14, p, cy + p, f"Y {s.driver_center_y:.0f}", offset=12)
    view.dim_v(s.width + p + 14, cy + p, s.height + p, f"Y {s.height - s.driver_center_y:.0f}", offset=12)

    pcd_r = s.driver_screw_pcd / 2
    for x in centers:
        cx = x + p
        view.leader(cx, cy + p, f"Furo passante Ø{s.driver_cutout:.0f}", font_size=9)
        view.leader(cx + 22, cy + p - 12, f"Rebaixo Ø{s.driver_recess_diameter:.0f} x {s.driver_recess_depth:.0f} mm", direction="right", font_size=9)
        view.leader(cx + pcd_r + 8, cy + p, f"PCD {pcd_r*2:.0f} ({s.driver_screw_count}x M{s.driver_screw_size.replace('M','')})", direction="right", font_size=9)

    y_note = s.height + p + 40
    view.text(
        s.width / 2 + p,
        y_note,
        f"Frente dupla: 2×{s.panel:.0f} mm coladas ({s.front:.0f} mm total)",
        text_anchor="middle",
        font_size=9,
        fill="#666",
    )
    view.text(
        s.width / 2 + p,
        y_note + 14,
        "Chanfro traseiro 45° em todos os furos passantes",
        text_anchor="middle",
        font_size=9,
        fill="#666",
    )
    view.text(
        s.width / 2 + p,
        y_note + 28,
        ("Cada camara: bornes no painel traseiro (ver SUB-002)"
         if s.num_drivers > 1 else "Borne no painel traseiro (ver SUB-002)"),
        text_anchor="middle",
        font_size=9,
        fill="#666",
    )

    view.text(p + 2, cy + p - 2, f"{s.driver_screw_count}x M6 (bucha americana)", font_size=8, fill="#888")

    return view


def generate_center_front_panel(spec=None, center_driver_key="BOMBER6-100-4") -> OrthoView:
    from models.center import CenterSpec
    s = spec if spec is not None else CenterSpec()
    p = 10
    view = OrthoView("Painel Frontal — Usinagem", s.width + 60, s.height + 115)

    view.rect(p, p, s.width, s.height, rx=s.corner_radius, fill="#fafafa", stroke="#000", stroke_width=0.7)
    view.centerline(s.width / 2 + p, p, s.width / 2 + p, s.height + p)
    view.centerline(p, s.transducer_center_y + p, s.width + p, s.transducer_center_y + p)

    # Woofers (left / right no MTM)
    for x in s.woofer_center_xs:
        view.circle(x + p, s.transducer_center_y + p, s.woofer_recess_diameter / 2, fill="none", stroke="#666", stroke_width=0.3, stroke_dasharray="4,2")
        view.circle(x + p, s.transducer_center_y + p, s.woofer_cutout / 2, fill="none", stroke="#000", stroke_width=0.5)
        _screw_circle(view, x + p, s.transducer_center_y + p, s.woofer_screw_pcd, s.woofer_screw_count, offset_deg=45, diameter=4.5)
        view.text(x + p, s.transducer_center_y + p - s.woofer_cutout / 2 - 8, s.woofer_label, text_anchor="middle", font_size=FONTS.annotation, fill="#555")
        view.leader(x + p, s.transducer_center_y + p, f'Furo woofer Ø{s.woofer_cutout:.0f}')
        view.leader(x + p + 18, s.transducer_center_y + p - 10, f'Rebaixo Ø{s.woofer_recess_diameter:.0f} ({s.woofer_recess_depth:.0f} mm)', direction="right")
        view.leader(x + p + s.woofer_screw_pcd / 2 + 6, s.transducer_center_y + p + 14, f'PCD {s.woofer_screw_pcd:.0f} ({s.woofer_screw_count}x M6)', direction="right")

    # Tweeter (right / center no MTM)
    if s.tweeter_recess_depth > 0:
        view.circle(s.tweeter_center_x + p, s.transducer_center_y + p, s.tweeter_recess_diameter / 2, fill="none", stroke="#666", stroke_width=0.3, stroke_dasharray="4,2")
    view.circle(s.tweeter_center_x + p, s.transducer_center_y + p, s.tweeter_cutout / 2, fill="none", stroke="#000", stroke_width=0.5)
    _screw_circle(view, s.tweeter_center_x + p, s.transducer_center_y + p, s.tweeter_screw_pcd, s.tweeter_screw_count, offset_deg=45, diameter=3.5)
    view.text(s.tweeter_center_x + p, s.transducer_center_y + p - s.tweeter_cutout / 2 - 8, 'Tweeter 1"', text_anchor="middle", font_size=FONTS.annotation, fill="#555")

    view.dim_h(p, s.width + p, s.height + p, f"{s.width:.0f}", offset=16)
    view.dim_v(p, p, s.height + p, f"{s.height:.0f}", offset=16)
    view.dim_h(p, s.woofer_center_x + p, s.height + p + 14, f"X {s.woofer_center_x:.0f}", offset=14)
    view.dim_h(s.woofer_center_x + p, s.tweeter_center_x + p, s.height + p + 26, f"CC {s.tweeter_center_x - s.woofer_center_x:.0f}", offset=14)
    if s.layout == "mtm":
        view.dim_h(s.woofer_center_x + p, s.woofer_center_x2 + p, s.height + p + 38, f"2x CC {s.woofer_center_x2 - s.woofer_center_x:.0f}", offset=14)

    view.leader(s.tweeter_center_x + p, s.transducer_center_y + p, f'Furo tweeter Ø{s.tweeter_cutout:.0f}')
    if s.tweeter_recess_depth > 0:
        view.leader(s.tweeter_center_x + p + 18, s.transducer_center_y + p - 10, f'Rebaixo Ø{s.tweeter_recess_diameter:.0f} ({s.tweeter_recess_depth:.0f} mm)', direction="right")
    if s.tweeter_screw_count > 0 and s.tweeter_screw_pcd > 0:
        view.leader(s.tweeter_center_x + p + s.tweeter_screw_pcd / 2 + 6, s.transducer_center_y + p + 14, f'PCD {s.tweeter_screw_pcd:.0f} ({s.tweeter_screw_count}x M4)', direction="right")

    y_note = s.height + p + 64
    view.text(s.width / 2 + p, y_note, f"Frente dupla: 2x{s.panel:.0f} mm coladas ({s.front:.0f} mm total)", text_anchor="middle", font_size=FONTS.note, fill="#666")
    view.text(s.width / 2 + p, y_note + 10, "Chanfro traseiro 45° em todos os furos passantes", text_anchor="middle", font_size=FONTS.note, fill="#666")
    view.text(s.width / 2 + p, y_note + 20, "Tolerancia geral: ±0.3 mm  |  Esquadro: ±0.5 mm", text_anchor="middle", font_size=FONTS.note, fill="#666")

    return view
