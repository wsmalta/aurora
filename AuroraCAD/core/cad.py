"""Parametric 3D model using CadQuery — single source of truth for all dimensions.

Coordinate system (CadQuery box(l, w, h)):
  X axis: depth (front to back)
  Y axis: width (left to right)
  Z axis: height (bottom to top)

The box is centered at origin. Front face is at X=+depth/2, back face at X=-depth/2.
"""

from pathlib import Path

from core.log import get_logger

logger = get_logger(__name__)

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


_ELEMENTS_DIR = Path(__file__).parent.parent / "models" / "step_elements"


def _load_step(rel_path: str):
    """Load a STEP file from models/step_elements/. Returns a CQ Workplane or None."""
    _require_cq()
    full = _ELEMENTS_DIR / rel_path
    if not full.exists():
        return None
    try:
        return cq.importers.importStep(str(full))
    except Exception:
        logger.warning("Falha ao importar STEP: %s", full)
        return None


def _place_step_at_origin(wp, position: tuple[float, float, float]):
    """Translate a loaded Workplane so its origin (0,0,0) is at position."""
    return wp.translate(position)


def _try_load_element_step(driver_key: str, spec, spec_y: float, spec_x: float | None = None,
                           is_terminal: bool = False) -> None | object:
    """Try loading a STEP model for a driver or terminal.

    Convention: STEP origin at mounting face center, driver axis along +X.
    The model is placed with its origin at the target position, then
    adjusted by step_model_offset_{x,y,z} and step_model_rotation fields.

    Returns a translated Workplane, or None.
    """
    _require_cq()
    if is_terminal:
        wp = _load_step("terminal.step")
        if wp is None:
            return None
        d, h, pt = spec.depth, spec.height, spec.panel
        cq_z = 70 - h / 2
        cq_y = spec_x if spec_x is not None else 0.0
        recess_depth = getattr(spec, "terminal_recess_depth", 4.0)
        pos = (-d / 2 + recess_depth, cq_y, cq_z)
        return _place_step_at_origin(wp, pos)

    if not driver_key:
        return None
    from acoustic.driver_db import load_all_specs
    specs = load_all_specs()
    ds = specs.get(driver_key)
    if ds is None or not ds.step_model_path:
        return None
    wp = _load_step(ds.step_model_path)
    if wp is None:
        return None
    d, w, h, ft = spec.depth, spec.width, spec.height, spec.front
    cq_z = _spec_y_to_cq_z(spec_y, h)
    cq_y = 0.0 if spec_x is None else spec_x - w / 2
    target_x = d / 2 - 3.0  # default: 3mm into the front panel
    ox = ds.step_model_offset_x if ds.step_model_offset_x is not None else (ds.step_model_offset_mm or 0.0)
    oy = ds.step_model_offset_y or 0.0
    oz = ds.step_model_offset_z or 0.0
    rx = ds.step_model_rotation_x or 0.0
    ry = ds.step_model_rotation_y or 0.0
    rz = ds.step_model_rotation_z or 0.0
    try:
        if rx: wp = wp.rotate((0, 0, 0), (1, 0, 0), rx)
        if ry: wp = wp.rotate((0, 0, 0), (0, 1, 0), ry)
        if rz: wp = wp.rotate((0, 0, 0), (0, 0, 1), rz)
    except Exception:
        pass
    return _place_step_at_origin(wp, (target_x + ox, cq_y + oy, cq_z + oz))


def _spec_y_to_cq_z(spec_y: float, total_height: float) -> float:
    """Convert spec Y measured from top to CadQuery Z (origin at center)."""
    return total_height / 2 - spec_y


def _make_cylinder_x(cq, radius, length, center):
    """Create a cylinder oriented along X axis centered at a given center."""
    cx, cy, cz = center
    return cq.Workplane("YZ").circle(radius).extrude(length).translate((cx - length / 2, cy, cz))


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


def _make_chamfer_x(cq, outer_r, inner_r, depth, center_x, cy, cz):
    """Create a cone frustum for an outside chamfer starting at outer_x = center_x and going inward by depth."""
    return (
        cq.Workplane("YZ")
        .circle(inner_r)
        .workplane(offset=depth)
        .circle(outer_r)
        .loft()
        .translate((center_x - depth, cy, cz))
    )


def _make_driver_3d(cq, spec, cutout_diam, recess_diam, recess_depth, spec_y, spec_x=None):
    """Create a 3D solid representation of a driver fitted into the cutout/recess."""
    d, w, h, ft = spec.depth, spec.width, spec.height, spec.front
    r = cutout_diam / 2
    rec_r = recess_diam / 2
    cq_z = _spec_y_to_cq_z(spec_y, h)
    cq_y = 0.0 if spec_x is None else spec_x - w / 2

    # Flange sitting in counterbore recess on outside face
    flange_cx = d / 2 - recess_depth / 2
    flange = _make_cylinder_x(cq, rec_r - 0.5, recess_depth, (flange_cx, cq_y, cq_z))

    # Cone basket going inward
    cone_len = max(5.0, ft - recess_depth)
    cone = _make_cone_x(cq, r - 0.5, r * 0.6, cone_len, (d / 2 - ft, cq_y, cq_z))

    # Magnet structure at back
    magnet_r = min(r * 0.7, 40.0)
    magnet_len = 25.0
    magnet_cx = d / 2 - ft - magnet_len / 2
    magnet = _make_cylinder_x(cq, magnet_r, magnet_len, (magnet_cx, cq_y, cq_z))

    try:
        return flange.union(cone).union(magnet)
    except Exception:
        return flange


def build_generic_driver_3d(ds) -> object | None:
    """Parametric placeholder driver solid for preview when no real STEP/STL exists.

    Builds a flange + cone basket + magnet similar to ``_make_driver_3d`` using the
    driver's mounting dimensions (cutout/faceplate/depth) with sane defaults, so the
    "Ajustar" dialog works for ANY element. The absolute position is irrelevant — the
    three.js viewer recenters the geometry on its bounding box.
    """
    _require_cq()
    if ds is None:
        return None
    try:
        cutout = float(ds.cutout_mm or 100.0)
        outer = float(ds.faceplate_diameter_mm or cutout * 1.08)
        depth = float(ds.depth_mm or max(40.0, cutout * 0.5))
        recess_depth = float(ds.recess_depth_mm or 7.0)
    except (TypeError, ValueError):
        cutout, outer, depth, recess_depth = 100.0, 108.0, 50.0, 7.0
    r = cutout / 2 - 0.4
    rec_r = outer / 2 - 0.4
    flange = _make_cylinder_x(cq, rec_r, recess_depth, (0.0, 0.0, 0.0))
    cone_len = max(5.0, depth - recess_depth)
    cone = _make_cone_x(cq, r, max(1.0, r * 0.6), cone_len, (recess_depth, 0.0, 0.0))
    magnet_r = min(r * 0.7, 40.0)
    magnet_len = 25.0
    magnet = _make_cylinder_x(
        cq, magnet_r, magnet_len,
        (recess_depth + cone_len + magnet_len / 2 - 0.5, 0.0, 0.0),
    )
    try:
        return flange.union(cone).union(magnet)
    except Exception:
        return flange


def _make_terminal_3d(cq, spec, cq_y):
    """Create a 3D solid representation of a terminal cup in the back panel."""
    d, h, pt = spec.depth, spec.height, spec.panel
    r = getattr(spec, "terminal_hole_diameter", 47.0) / 2
    recess_depth = 4.0
    recess_r = r + 15.0
    rec_cx = -d / 2 + recess_depth / 2
    term_cup = _make_cylinder_x(cq, recess_r, recess_depth, (rec_cx, cq_y, cq_z := (70 - h / 2)))
    post = _make_cylinder_x(cq, 5.0, 10.0, (-d / 2 - 3.0, cq_y, cq_z))
    try:
        return term_cup.union(post)
    except Exception:
        return term_cup


def _cut_driver(
    shell, cq, spec, cutout_diam, recess_diam, recess_depth, spec_y, chamfer_width, spec_x=None
):
    """Cut a driver hole through the front panel with outside flange recess and inside (rear) 45° chamfer."""
    d, w, h, ft = spec.depth, spec.width, spec.height, spec.front
    r = cutout_diam / 2
    rec_r = recess_diam / 2
    cq_z = _spec_y_to_cq_z(spec_y, h)
    cq_y = 0.0 if spec_x is None else spec_x - w / 2

    # Through-hole
    through_len = ft + 2
    through_cx = d / 2 - ft / 2
    cyl = _make_cylinder_x(cq, r, through_len, (through_cx, cq_y, cq_z))
    shell = shell.cut(cyl)

    # Flange recess (counterbore) on the outside face (X = d / 2 inward by recess_depth)
    rec_cx = d / 2 - recess_depth / 2
    rec_cyl = _make_cylinder_x(cq, rec_r, recess_depth + 0.1, (rec_cx, cq_y, cq_z))
    shell = shell.cut(rec_cyl)

    # Rear chamfer on the INSIDE face of the front panel (X = d/2 - ft going INTO the panel)
    # Conforms to "Chanfro traseiro 45°" specification: widens the hole at the inner face
    if chamfer_width > 0:
        inner_face_x = d / 2 - ft
        cone = _make_cone_x(cq, r + chamfer_width, r, chamfer_width, (inner_face_x, cq_y, cq_z))
        shell = shell.cut(cone)

    return shell


def _cut_terminal(shell, cq, spec, cq_y):
    """Cut a round terminal (borne) hole through the back panel with outside recess and outside chamfer."""
    d, h, pt = spec.depth, spec.height, spec.panel
    r = getattr(spec, "terminal_hole_diameter", 47.0) / 2
    cq_z = 70 - h / 2
    cx = -d / 2 + pt / 2

    # Through-hole
    cyl = _make_cylinder_x(cq, r, pt + 2, (cx, cq_y, cq_z))
    shell = shell.cut(cyl)

    # Outside recess (counterbore for terminal cup) on the outside rear face (-d / 2)
    recess_depth = 4.0
    recess_r = r + 15.0
    rec_cx = -d / 2 + recess_depth / 2
    rec_cyl = _make_cylinder_x(cq, recess_r, recess_depth + 0.1, (rec_cx, cq_y, cq_z))
    shell = shell.cut(rec_cyl)

    # Outside chamfer on terminal hole
    chamfer_w = 3.0
    cone = _make_cone_x(cq, recess_r + chamfer_w, recess_r, chamfer_w, (-d / 2, cq_y, cq_z))
    shell = shell.cut(cone)

    return shell


def _make_brace(shell, cq, spec, inner_cx, brace_y_pos):
    """Create internal brace with 4 window cutouts."""
    d, h = spec.depth, spec.height
    ft, pt = spec.front, spec.panel
    brace_z = _spec_y_to_cq_z(brace_y_pos, h)
    bw = spec.brace_width
    bh = spec.brace_height

    brace = cq.Workplane("XY").box(bw, bh, pt).translate((inner_cx, 0, brace_z))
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
                cq.Workplane("XY").box(win_w, win_h, pt + 2).translate((inner_cx + wx, wy, brace_z))
            )
            shell = shell.cut(win)

    return shell


def build_satellite_3d(spec: SatelliteSpec, include_elements: bool = True,
                       tweeter_key: str = "", woofer_key: str = ""):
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

    shell = _cut_driver(
        shell,
        cq,
        spec,
        spec.tweeter_cutout,
        spec.tweeter_recess_diameter,
        spec.tweeter_recess_depth,
        spec.tweeter_center_y,
        5,
    )
    shell = _cut_driver(
        shell,
        cq,
        spec,
        spec.woofer_cutout,
        spec.woofer_recess_diameter,
        spec.woofer_recess_depth,
        spec.woofer_center_y,
        spec.chamfer_width,
    )
    shell = _cut_terminal(shell, cq, spec, 0.0)

    b_type = getattr(spec, "brace_type", "horizontal")
    b_qty = getattr(spec, "brace_quantity", 2)
    if b_type != "none" and b_qty > 0:
        shell = _make_brace(shell, cq, spec, inner_cx, spec.brace_pos_y1)
        if b_qty >= 2:
            shell = _make_brace(shell, cq, spec, inner_cx, spec.brace_pos_y2)

    if include_elements:
        try:
            tw_step = _try_load_element_step(tweeter_key, spec, spec.tweeter_center_y)
            tw = tw_step if tw_step is not None else _make_driver_3d(
                cq, spec, spec.tweeter_cutout, spec.tweeter_recess_diameter,
                spec.tweeter_recess_depth, spec.tweeter_center_y,
            )
            wo_step = _try_load_element_step(woofer_key, spec, spec.woofer_center_y)
            wo = wo_step if wo_step is not None else _make_driver_3d(
                cq, spec, spec.woofer_cutout, spec.woofer_recess_diameter,
                spec.woofer_recess_depth, spec.woofer_center_y,
            )
            te_step = _try_load_element_step("", spec, 0, is_terminal=True)
            te = te_step if te_step is not None else _make_terminal_3d(cq, spec, 0.0)
            shell = shell.union(tw).union(wo).union(te)
        except Exception as e:
            logger.warning("Failed to add elements to satellite 3D: %s", e)

    return shell


def _subwoofer_chamber_centers(spec) -> list[float]:
    """CQ Y-coordinates of the chambers (one per driver center)."""
    return [cx - spec.width / 2 for cx in spec.driver_centers_x]


def _make_subwoofer_braces_cq(shell, cq, spec):
    from structural.braces import subwoofer_braces

    plates = subwoofer_braces(spec)
    for p in plates:
        brace = cq.Workplane("XY").box(p.dx, p.dy, p.dz).translate((p.cx, p.cy, p.cz))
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


def build_subwoofer_3d(spec: SubwooferSpec, include_elements: bool = True, driver_key: str = ""):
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
        shell = _cut_driver(
            shell,
            cq,
            spec,
            spec.driver_cutout,
            spec.driver_recess_diameter,
            spec.driver_recess_depth,
            spec.driver_center_y,
            spec.chamfer_width,
            x,
        )

    # Terminal (borne) holes on the back panel — one per chamber
    for cy in _subwoofer_chamber_centers(spec):
        shell = _cut_terminal(shell, cq, spec, cy)

    # Travessas (Horizontal, Window ou Vertical)
    b_type = getattr(spec, "brace_type", "horizontal")
    b_qty = getattr(spec, "brace_quantity", 4)
    if b_type != "none" and b_qty > 0:
        shell = _make_subwoofer_braces_cq(shell, cq, spec)

    if include_elements:
        try:
            for x in spec.driver_centers_x:
                drv_step = _try_load_element_step(driver_key, spec, spec.driver_center_y, x)
                drv = drv_step if drv_step is not None else _make_driver_3d(
                    cq, spec, spec.driver_cutout, spec.driver_recess_diameter,
                    spec.driver_recess_depth, spec.driver_center_y, x,
                )
                shell = shell.union(drv)
            for cy in _subwoofer_chamber_centers(spec):
                te_step = _try_load_element_step("", spec, 0, cy, is_terminal=True)
                te = te_step if te_step is not None else _make_terminal_3d(cq, spec, cy)
                shell = shell.union(te)
        except Exception as e:
            logger.warning("Failed to add elements to subwoofer 3D: %s", e)

    return shell


def build_center_3d(spec: CenterSpec, include_elements: bool = True,
                    tweeter_key: str = "", woofer_key: str = ""):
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
        shell = _cut_driver(
            shell,
            cq,
            spec,
            spec.woofer_cutout,
            spec.woofer_recess_diameter,
            spec.woofer_recess_depth,
            spec.transducer_center_y,
            spec.woofer_cutout * 0.12,
            x,
        )
    shell = _cut_driver(
        shell,
        cq,
        spec,
        spec.tweeter_cutout,
        spec.tweeter_recess_diameter,
        spec.tweeter_recess_depth,
        spec.transducer_center_y,
        5,
        spec.tweeter_center_x,
    )
    shell = _cut_terminal(shell, cq, spec, 0.0)

    if include_elements:
        try:
            for x in spec.woofer_center_xs:
                wo_step = _try_load_element_step(woofer_key, spec, spec.transducer_center_y, x)
                wo = wo_step if wo_step is not None else _make_driver_3d(
                    cq, spec, spec.woofer_cutout, spec.woofer_recess_diameter,
                    spec.woofer_recess_depth, spec.transducer_center_y, x,
                )
                shell = shell.union(wo)
            tw_step = _try_load_element_step(tweeter_key, spec, spec.transducer_center_y, spec.tweeter_center_x)
            tw = tw_step if tw_step is not None else _make_driver_3d(
                cq, spec, spec.tweeter_cutout, spec.tweeter_recess_diameter,
                spec.tweeter_recess_depth, spec.transducer_center_y, spec.tweeter_center_x,
            )
            te_step = _try_load_element_step("", spec, 0, is_terminal=True)
            te = te_step if te_step is not None else _make_terminal_3d(cq, spec, 0.0)
            shell = shell.union(tw).union(te)
        except Exception as e:
            logger.warning("Failed to add elements to center 3D: %s", e)

    return shell


def build_atmos_3d(spec: AtmosSpec, include_elements: bool = True,
                   tweeter_key: str = "", woofer_key: str = ""):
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
    shell = _cut_driver(
        shell,
        cq,
        spec,
        spec.tweeter_cutout,
        spec.tweeter_recess_diameter,
        spec.tweeter_recess_depth,
        spec.tweeter_center_y,
        5,
    )
    shell = _cut_driver(
        shell,
        cq,
        spec,
        spec.woofer_cutout,
        spec.woofer_recess_diameter,
        spec.woofer_recess_depth,
        spec.woofer_center_y,
        spec.chamfer_width,
    )
    shell = _cut_terminal(shell, cq, spec, 0.0)

    if include_elements:
        try:
            tw_step = _try_load_element_step(tweeter_key, spec, spec.tweeter_center_y)
            tw = tw_step if tw_step is not None else _make_driver_3d(
                cq, spec, spec.tweeter_cutout, spec.tweeter_recess_diameter,
                spec.tweeter_recess_depth, spec.tweeter_center_y,
            )
            wo_step = _try_load_element_step(woofer_key, spec, spec.woofer_center_y)
            wo = wo_step if wo_step is not None else _make_driver_3d(
                cq, spec, spec.woofer_cutout, spec.woofer_recess_diameter,
                spec.woofer_recess_depth, spec.woofer_center_y,
            )
            te_step = _try_load_element_step("", spec, 0, is_terminal=True)
            te = te_step if te_step is not None else _make_terminal_3d(cq, spec, 0.0)
            shell = shell.union(tw).union(wo).union(te)
        except Exception as e:
            logger.warning("Failed to add elements to atmos 3D: %s", e)

    return shell


def _build_for_export(spec, include_elements: bool = True,
                       tweeter_key: str = "", woofer_key: str = "", driver_key: str = ""):
    if isinstance(spec, SubwooferSpec):
        return build_subwoofer_3d(spec, include_elements=include_elements, driver_key=driver_key)
    if isinstance(spec, AtmosSpec):
        return build_atmos_3d(spec, include_elements=include_elements, tweeter_key=tweeter_key, woofer_key=woofer_key)
    if isinstance(spec, SatelliteSpec):
        return build_satellite_3d(spec, include_elements=include_elements, tweeter_key=tweeter_key, woofer_key=woofer_key)
    if isinstance(spec, CenterSpec):
        return build_center_3d(spec, include_elements=include_elements, tweeter_key=tweeter_key, woofer_key=woofer_key)
    raise TypeError(f"No 3D model for {type(spec).__name__}")


def _build_elements_only(spec, tweeter_key="", woofer_key="", driver_key=""):
    """Build only the parametric elements (drivers + terminals) as a single solid, without the cabinet."""
    _require_cq()
    elements = []

    def _add_driver(driver_key, cutout, recess_diam, recess_depth, spec_y, spec_x=None):
        wp = _try_load_element_step(driver_key, spec, spec_y, spec_x)
        if wp is not None:
            return wp
        return _make_driver_3d(cq, spec, cutout, recess_diam, recess_depth, spec_y, spec_x)

    def _add_terminal(cq_y):
        wp = _try_load_element_step("", spec, 0, cq_y, is_terminal=True)
        if wp is not None:
            return wp
        return _make_terminal_3d(cq, spec, cq_y)

    if isinstance(spec, (SatelliteSpec, AtmosSpec)):
        elements.append(_add_driver(tweeter_key, spec.tweeter_cutout, spec.tweeter_recess_diameter,
                                     spec.tweeter_recess_depth, spec.tweeter_center_y))
        elements.append(_add_driver(woofer_key, spec.woofer_cutout, spec.woofer_recess_diameter,
                                     spec.woofer_recess_depth, spec.woofer_center_y))
        elements.append(_add_terminal(0.0))
    elif isinstance(spec, SubwooferSpec):
        for x in spec.driver_centers_x:
            elements.append(_add_driver(driver_key, spec.driver_cutout, spec.driver_recess_diameter,
                                         spec.driver_recess_depth, spec.driver_center_y, x))
        for cy in _subwoofer_chamber_centers(spec):
            elements.append(_add_terminal(cy))
    elif isinstance(spec, CenterSpec):
        for x in spec.woofer_center_xs:
            elements.append(_add_driver(woofer_key, spec.woofer_cutout, spec.woofer_recess_diameter,
                                         spec.woofer_recess_depth, spec.transducer_center_y, x))
        elements.append(_add_driver(tweeter_key, spec.tweeter_cutout, spec.tweeter_recess_diameter,
                                     spec.tweeter_recess_depth, spec.transducer_center_y, spec.tweeter_center_x))
        elements.append(_add_terminal(0.0))

    if not elements:
        return None
    result = elements[0]
    for e in elements[1:]:
        result = result.union(e)
    return result


def export_step(spec, filepath: str, include_elements: bool = True,
                tweeter_key: str = "", woofer_key: str = "", driver_key: str = "") -> None:
    """Export the 3D model as STEP."""
    import os

    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    solid = _build_for_export(spec, include_elements=include_elements,
                               tweeter_key=tweeter_key, woofer_key=woofer_key, driver_key=driver_key)
    cq.exporters.export(solid, filepath, exportType="STEP")


def export_stl(spec, filepath: str, include_elements: bool = True,
               tweeter_key: str = "", woofer_key: str = "", driver_key: str = "") -> None:
    """Export the 3D model as STL."""
    import os

    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    solid = _build_for_export(spec, include_elements=include_elements,
                               tweeter_key=tweeter_key, woofer_key=woofer_key, driver_key=driver_key)
    cq.exporters.export(solid, filepath, exportType="STL")


def export_stl_elements(spec, filepath: str,
                        tweeter_key: str = "", woofer_key: str = "", driver_key: str = "") -> None:
    """Export only the elements (drivers, terminals) as coarse STL (lightweight preview)."""
    import os
    from pathlib import Path

    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    elems = _build_elements_only(spec, tweeter_key=tweeter_key, woofer_key=woofer_key, driver_key=driver_key)
    if elems is not None:
        _export_stl_coarse(elems, filepath, deflection=5.0)


def export_step_elements(spec, filepath: str,
                         tweeter_key: str = "", woofer_key: str = "", driver_key: str = "") -> None:
    """Export only the elements (drivers, terminals) as STEP, without the cabinet."""
    import os
    from pathlib import Path

    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    elems = _build_elements_only(spec, tweeter_key=tweeter_key, woofer_key=woofer_key, driver_key=driver_key)
    if elems is not None:
        cq.exporters.export(elems, filepath, exportType="STEP")


def _export_stl_coarse(shape, filepath: str, deflection: float = 5.0) -> bool:
    """Export a CadQuery Workplane/Shape as STL with a coarse mesh (for lightweight preview).

    Uses OCC's BRepMesh with the given linear deflection (mm).
    Larger deflection = fewer triangles = lighter file.
    Default 5.0mm gives ~10-50x fewer triangles than default export.
    """
    try:
        from OCP.BRepMesh import BRepMesh_IncrementalMesh
        from OCP.StlAPI import StlAPI_Writer
        topo = shape.val().wrapped if hasattr(shape, 'val') else shape
        if hasattr(topo, 'wrapped'):
            topo = topo.wrapped
        mesh = BRepMesh_IncrementalMesh(topo, deflection)
        mesh.Perform()
        writer = StlAPI_Writer()
        writer.Write(topo, str(filepath))
        return True
    except Exception:
        return False


def _build_lighter_elements(spec, tweeter_key="", woofer_key="", driver_key=""):
    """Build elements using real STEP models where available, then export as coarse STL.

    Returns the path to the generated STL file, or None.
    """
    import tempfile
    elems = _build_elements_only(spec, tweeter_key=tweeter_key, woofer_key=woofer_key, driver_key=driver_key)
    if elems is None:
        return None
    with tempfile.NamedTemporaryFile(suffix=".stl", delete=False) as tmp:
        tmp_path = tmp.name
    try:
        _export_stl_coarse(elems, tmp_path, deflection=5.0)
        return Path(tmp_path)
    except Exception:
        if Path(tmp_path).exists():
            Path(tmp_path).unlink()
        return None


def convert_step_to_stl(step_path: str, stl_path: str) -> bool:
    """Convert a STEP file to STL using CadQuery. Returns True on success."""
    _require_cq()
    try:
        wp = cq.importers.importStep(step_path)
        cq.exporters.export(wp, stl_path, exportType="STL")
        return True
    except Exception:
        return False


def export_step_combined(spec, filepath: str,
                         tweeter_key: str = "", woofer_key: str = "", driver_key: str = "") -> None:
    """Export a single STEP with cabinet + real elements (boolean union).

    STEP format handles complex boolean operations better than STL (no mesh triangulation).
    This file is intended for CAD software (FreeCAD) where real driver STEPs are visible.
    """
    import os
    from pathlib import Path

    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    solid = _build_for_export(spec, include_elements=True,
                               tweeter_key=tweeter_key, woofer_key=woofer_key, driver_key=driver_key)
    cq.exporters.export(solid, filepath, exportType="STEP")
