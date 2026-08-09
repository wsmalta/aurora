"""Parametric 3D model using CadQuery — single source of truth for all dimensions.

Coordinate system (CadQuery box(l, w, h)):
  X axis: depth (front to back)
  Y axis: width (left to right)
  Z axis: height (bottom to top)

The box is centered at origin. Front face is at X=+depth/2, back face at X=-depth/2.
"""

try:
    import cadquery as cq
    _CQ_AVAILABLE = True
except ImportError:
    cq = None  # type: ignore
    _CQ_AVAILABLE = False

from config.master_spec import SatelliteSpec, SubwooferSpec, AtmosSpec
from models.center import CenterSpec


def _require_cq():
    if not _CQ_AVAILABLE:
        raise RuntimeError(
            "CadQuery não está instalado. Instale 'cadquery' e 'OCP' para exportar modelos 3D."
        )


def _spec_y_to_cq_z(spec_y: float, total_height: float) -> float:
    """Convert spec Y measured from top to CadQuery Z (origin at center)."""
    return total_height / 2 - spec_y


def _make_cylinder_x(cq, radius, length, center):
    """Create a cylinder oriented along X axis centered at a given center."""
    cx, cy, cz = center
    return (
        cq.Workplane("YZ")
        .circle(radius)
        .extrude(length)
        .translate((cx - length / 2, cy, cz))
    )


def _make_cone_x(cq, big_r, small_r, height, center):
    """Create a cone frustum along X axis (big end at X=center.x)."""
    return (
        cq.Workplane("YZ")
        .circle(big_r)
        .workplane(offset=height)
        .circle(small_r)
        .loft()
        .translate(center)
    )


def _cut_driver(shell, cq, spec, cutout_diam, spec_y, chamfer_width, spec_x=None):
    """Cut a driver hole through the front panel with optional 45° chamfer.

    spec_x is the driver center measured from the left edge (spec coordinate);
    when None the hole is centered on the panel (satellite/center layout).
    """
    d, w, h, ft = spec.depth, spec.width, spec.height, spec.front
    r = cutout_diam / 2
    cq_z = _spec_y_to_cq_z(spec_y, h)
    cq_y = 0.0 if spec_x is None else spec_x - w / 2
    cx = d / 2 - ft / 2

    cyl = _make_cylinder_x(cq, r, ft + 2, (cx, cq_y, cq_z))
    shell = shell.cut(cyl)

    if chamfer_width > 0:
        big_r = r + chamfer_width
        cone = _make_cone_x(cq, big_r, r, chamfer_width, (d / 2 - ft, cq_y, cq_z))
        shell = shell.cut(cone)

    return shell


def _cut_terminal(shell, cq, spec, cq_y):
    """Cut a round terminal (borne) hole through the back panel.

    cq_y is the CQ Y coordinate of the hole center (0 = panel center).
    Height follows the spec: 70 mm above the physical base.
    """
    d, h, pt = spec.depth, spec.height, spec.panel
    r = getattr(spec, "terminal_hole_diameter", 47.0) / 2
    cq_z = 70 - h / 2
    cx = -d / 2 + pt / 2

    cyl = _make_cylinder_x(cq, r, pt + 2, (cx, cq_y, cq_z))
    return shell.cut(cyl)


def _make_brace(shell, cq, spec, inner_cx, brace_y_pos):
    """Create internal brace with 4 window cutouts."""
    d, h = spec.depth, spec.height
    ft, pt = spec.front, spec.panel
    brace_z = _spec_y_to_cq_z(brace_y_pos, h)
    bw = spec.brace_width
    bh = spec.brace_height

    brace = (
        cq.Workplane("XY")
        .box(bw, bh, pt)
        .translate((inner_cx, 0, brace_z))
    )
    shell = shell.union(brace)

    fw = spec.brace_window_w
    fh = spec.brace_window_h
    rib = 25
    win_w = (fw - rib) / 2
    win_h = (fh - rib) / 2

    for col_sign in (-1, 1):
        for row_sign in (-1, 1):
            wx = col_sign * (win_w + rib) / 2
            wy = row_sign * (win_h + rib) / 2
            win = (
                cq.Workplane("XY")
                .box(win_w, win_h, pt + 2)
                .translate((inner_cx + wx, wy, brace_z))
            )
            shell = shell.cut(win)

    return shell


def build_satellite_3d(spec: SatelliteSpec):
    """Build the satellite cabinet as a CadQuery solid with cutouts, chamfer and brace."""
    _require_cq()
    d, w, h = spec.depth, spec.width, spec.height
    ft, pt = spec.front, spec.panel

    outer = cq.Workplane("XY").box(d, w, h)

    inner_d = d - ft - pt
    inner_w = w - 2 * pt
    inner_h = h - 2 * pt
    inner_cx = (pt - ft) / 2

    inner = cq.Workplane("XY").box(inner_d, inner_w, inner_h).translate((inner_cx, 0, 0))
    shell = outer.cut(inner)

    shell = _cut_driver(shell, cq, spec, spec.tweeter_cutout, spec.tweeter_center_y, 5)
    shell = _cut_driver(shell, cq, spec, spec.woofer_cutout, spec.woofer_center_y, spec.chamfer_width)
    shell = _cut_terminal(shell, cq, spec, 0.0)
    
    b_type = getattr(spec, "brace_type", "horizontal")
    b_qty = getattr(spec, "brace_quantity", 2)
    if b_type != "none" and b_qty > 0:
        shell = _make_brace(shell, cq, spec, inner_cx, spec.brace_pos_y1)
        if b_qty >= 2:
            shell = _make_brace(shell, cq, spec, inner_cx, spec.brace_pos_y2)

    return shell


def _subwoofer_chamber_centers(spec) -> list[float]:
    """CQ Y-coordinates of the chambers (one per driver center)."""
    return [cx - spec.width / 2 for cx in spec.driver_centers_x]


def _make_subwoofer_braces_cq(shell, cq, spec):
    from structural.braces import subwoofer_braces
    plates = subwoofer_braces(spec)
    for p in plates:
        brace = (
            cq.Workplane("XY")
            .box(p.dx, p.dy, p.dz)
            .translate((p.cx, p.cy, p.cz))
        )
        shell = shell.union(brace)
        if p.opening is not None:
            op = p.opening
            if op.thin_axis == "z":
                win = (
                    cq.Workplane("XY")
                    .rect(op.sz_a, op.sz_b)
                    .extrude(p.dz + 2, both=True)
                    .edges("|Z")
                    .fillet(op.radius)
                    .translate((p.cx, p.cy, p.cz))
                )
                shell = shell.cut(win)
            elif op.thin_axis == "x":
                win = (
                    cq.Workplane("YZ")
                    .rect(op.sz_a, op.sz_b)
                    .extrude(p.dx + 2, both=True)
                    .edges("|X")
                    .fillet(op.radius)
                    .translate((p.cx, p.cy, p.cz))
                )
                shell = shell.cut(win)
    return shell


def build_subwoofer_3d(spec: SubwooferSpec):
    """Build the subwoofer cabinet as a CadQuery solid.

    Includes the central divider so internal cavity volume matches the
    dual-chamber formula (2 x chamber volume).
    """
    _require_cq()
    d, w, h = spec.depth, spec.width, spec.height
    ft, pt = spec.front, spec.panel

    outer = cq.Workplane("XY").box(d, w, h)

    inner_d = d - ft - pt
    inner_w = w - 2 * pt
    inner_h = h - 2 * pt
    inner_cx = (pt - ft) / 2

    inner = cq.Workplane("XY").box(inner_d, inner_w, inner_h).translate((inner_cx, 0, 0))

    shell = outer.cut(inner)

    # Central divider (double-layer) — reduces cavity to two sealed chambers
    if spec.has_divider:
        divider = cq.Workplane("XY").box(inner_d, spec.divider, inner_h).translate((inner_cx, 0, 0))
        shell = shell.union(divider)

    # Driver pass-through holes + 45° chamfers on the double front panel
    for x in spec.driver_centers_x:
        shell = _cut_driver(shell, cq, spec, spec.driver_cutout, spec.driver_center_y,
                            spec.chamfer_width, x)

    # Terminal (borne) holes on the back panel — one per chamber
    for cy in _subwoofer_chamber_centers(spec):
        shell = _cut_terminal(shell, cq, spec, cy)

    # Travessas (Horizontal, Window ou Vertical)
    b_type = getattr(spec, "brace_type", "horizontal")
    b_qty = getattr(spec, "brace_quantity", 4)
    if b_type != "none" and b_qty > 0:
        shell = _make_subwoofer_braces_cq(shell, cq, spec)

    return shell


def build_center_3d(spec: CenterSpec):
    _require_cq()
    d, w, h = spec.depth, spec.width, spec.height
    ft, pt = spec.front, spec.panel

    outer = cq.Workplane("XY").box(d, w, h)

    inner_d = d - ft - pt
    inner_w = w - 2 * pt
    inner_h = h - 2 * pt
    inner_cx = (pt - ft) / 2

    inner = cq.Workplane("XY").box(inner_d, inner_w, inner_h).translate((inner_cx, 0, 0))
    shell = outer.cut(inner)

    # Driver pass-through holes on the double front panel
    for x in spec.woofer_center_xs:
        shell = _cut_driver(shell, cq, spec, spec.woofer_cutout, spec.transducer_center_y,
                            spec.woofer_cutout * 0.12, x)
    shell = _cut_driver(shell, cq, spec, spec.tweeter_cutout, spec.transducer_center_y, 5,
                        spec.tweeter_center_x)
    shell = _cut_terminal(shell, cq, spec, 0.0)

    return shell


def build_atmos_3d(spec: AtmosSpec):
    """Build the Atmos speaker as a CadQuery solid (smaller satellite cabinet)."""
    _require_cq()
    d, w, h = spec.depth, spec.width, spec.height
    ft, pt = spec.front, spec.panel

    outer = cq.Workplane("XY").box(d, w, h)

    inner_d = d - ft - pt
    inner_w = w - 2 * pt
    inner_h = h - 2 * pt
    inner_cx = (pt - ft) / 2

    inner = cq.Workplane("XY").box(inner_d, inner_w, inner_h).translate((inner_cx, 0, 0))
    shell = outer.cut(inner)
    shell = _cut_terminal(shell, cq, spec, 0.0)

    return shell


def _build_for_export(spec):
    if isinstance(spec, SubwooferSpec):
        return build_subwoofer_3d(spec)
    if isinstance(spec, AtmosSpec):
        return build_atmos_3d(spec)
    if isinstance(spec, SatelliteSpec):
        return build_satellite_3d(spec)
    if isinstance(spec, CenterSpec):
        return build_center_3d(spec)
    raise TypeError(f"No 3D model for {type(spec).__name__}")


def export_step(spec, filepath: str) -> None:
    """Export the 3D model as STEP."""
    import os

    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    solid = _build_for_export(spec)
    cq.exporters.export(solid, filepath, exportType="STEP")


def export_stl(spec, filepath: str) -> None:
    """Export the 3D model as STL."""
    import os

    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    solid = _build_for_export(spec)
    cq.exporters.export(solid, filepath, exportType="STL")
