"""Parametric 3D model using CadQuery — single source of truth for all dimensions.

Coordinate system (CadQuery box(l, w, h)):
  X axis: depth (front to back)
  Y axis: width (left to right)
  Z axis: height (bottom to top)

The box is centered at origin. Front face is at X=+depth/2, back face at X=-depth/2.
"""

import math
import sys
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


def _get_active_driver_key(role: str, default: str = "") -> str:
    _ROLE_DEFAULTS = {
        "tweeter": "BOMBER-TW-60-4",
        "subwoofer": "BOMBER10-4",
        "woofer": "BOMBER6-100-4",
        "satellite": "BOMBER6-100-4",
    }
    for mod_name in ("gui", "aurora"):
        try:
            mod = sys.modules.get(mod_name)
            if mod is None:
                continue
            gp = getattr(mod, "get_profile", None)
            if not gp:
                continue
            p = gp()
            if p is not None:
                if role == "tweeter":
                    return getattr(p, "tweeter_driver", "") or default or "BOMBER-TW-60-4"
                elif role == "subwoofer":
                    return getattr(p, "subwoofer_driver", "") or default or "BOMBER10-4"
                elif role == "woofer" or role == "satellite":
                    return getattr(p, "satellite_driver", "") or default or "BOMBER6-100-4"
        except Exception:
            pass
    return default or _ROLE_DEFAULTS.get(role, "")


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
                           is_terminal: bool = False,
                           offset_xyz: tuple | None = None,
                           rotation_xyz: tuple | None = None) -> None | object:
    """Try loading a STEP model for a driver or terminal.

    Convention: STEP origin at mounting face center, driver axis along +X.
    The model is placed with its origin at the target position, then
    adjusted by step_model_offset_{x,y,z} and step_model_rotation fields.

    ``offset_xyz``/``rotation_xyz`` override the driver's saved fields (used by
    the "Ajustar" dialog live preview, where slider values replace them).

    Returns a translated Workplane, or None.
    """
    _require_cq()
    if is_terminal:
        rel = "terminal.step"
        if driver_key:
            # Borne real do catálogo — usa o STEP do borne (não o placeholder)
            try:
                from config.components.borne_db import get_borne
                bs = get_borne(driver_key)
                if bs is not None and bs.step_model_path:
                    rel = bs.step_model_path
            except Exception:
                pass
        wp = _load_step(rel)
        if wp is None:
            return None
        d, h, pt = spec.depth, spec.height, spec.panel
        cq_z = 70 - h / 2
        cq_y = spec_x if spec_x is not None else 0.0
        # Offsets/rotação: overrides do diálogo "Ajustar" têm precedência;
        # senão usa os campos salvos do BorneSpec.
        if offset_xyz is not None:
            ox, oy, oz = offset_xyz
        elif driver_key:
            try:
                from config.components.borne_db import get_borne
                bs = get_borne(driver_key)
            except Exception:
                bs = None
            if bs is not None:
                ox = bs.step_model_offset_x if bs.step_model_offset_x is not None else (bs.step_model_offset_mm or 0.0)
                oy = bs.step_model_offset_y or 0.0
                oz = bs.step_model_offset_z or 0.0
            else:
                ox = oy = oz = 0.0
        else:
            ox = oy = oz = 0.0
        if rotation_xyz is not None:
            rx, ry, rz = rotation_xyz
        elif driver_key:
            try:
                from config.components.borne_db import get_borne
                bs = get_borne(driver_key)
            except Exception:
                bs = None
            if bs is not None:
                rx = bs.step_model_rotation_x or 0.0
                ry = bs.step_model_rotation_y or 0.0
                rz = bs.step_model_rotation_z or 0.0
            else:
                rx = ry = rz = 0.0
        else:
            rx = ry = rz = 0.0
        try:
            if rx: wp = wp.rotate((0, 0, 0), (1, 0, 0), rx)
            if ry: wp = wp.rotate((0, 0, 0), (0, 1, 0), ry)
            if rz: wp = wp.rotate((0, 0, 0), (0, 0, 1), rz)
        except Exception:
            pass
        # Face de montagem do borne rente à face EXTERNA do painel traseiro
        # (x=-d/2): o rebaixo Ø77×4 do painel recebe o aro do borne. A fórmula
        # antiga (-d/2 + recess_depth) enterrava a placa 4 mm dentro do MDF e o
        # borne colidia com o painel (~9,2 L de interseção na spec do SUB).
        pos = (-d / 2 + ox, cq_y + oy, cq_z + oz)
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
    target_x = d / 2.0  # mounting face at the outer front panel surface
    if offset_xyz is not None:
        ox, oy, oz = offset_xyz
    else:
        ox = ds.step_model_offset_x if ds.step_model_offset_x is not None else (ds.step_model_offset_mm or 0.0)
        oy = ds.step_model_offset_y or 0.0
        oz = ds.step_model_offset_z or 0.0
    if rotation_xyz is not None:
        rx, ry, rz = rotation_xyz
    else:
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


def _make_dome_x(cq, radius, base_x, cap_height=None):
    """Spherical cap (calotte) bulging toward +X with its flat base in the plane X=base_x.

    A spherical cap is the segment of a sphere cut by a plane behind its center —
    which is exactly what a woofer dust cap or a tweeter dome looks like (a shallow
    dome), not a full hemisphere. ``radius`` is the cap's base (rim) radius;
    ``cap_height`` is how far the apex bulges toward +X. Defaults to ``radius``,
    reproducing the old hemisphere (for backward compatibility).

    Built as a solid of revolution (2D circular-arc profile revolved 360° about the
    X axis) instead of cutting a full sphere, so the cap surface is a single clean
    lathe turn with no tessellation seam through the apex — a cut sphere leaves a
    visible crease across the middle of the cap.
    """
    h = max(0.01, radius if cap_height is None else cap_height)
    R = (radius * radius + h * h) / (2 * h)
    cx = base_x + h - R
    # Arc from the rim (base_x, radius) to the apex (base_x+h, 0), centered on (cx,0).
    cos_a = (base_x - cx) / R          # rim point angle from sphere centre
    th_mid = (math.acos(max(-1.0, min(1.0, cos_a))) + 0.0) / 2.0
    mid = (cx + R * math.cos(th_mid), R * math.sin(th_mid))
    profile = (
        cq.Workplane("XZ")
        .moveTo(base_x, radius)
        .threePointArc((mid[0], mid[1]), (base_x + h, 0.0))
        .lineTo(base_x, 0.0)
        .close()
    )
    return profile.revolve(360.0, (cx, 0, 0), (1, 0, 0)).val()


def _make_vented_cylinder_x(cq, radius, vent_r, length, center):
    """Cylinder along X with a concentric through-hole (pole-piece vent)."""
    cyl = _make_cylinder_x(cq, radius, length, center)
    if vent_r > 0 and vent_r < radius:
        hole = _make_cylinder_x(cq, vent_r, length + 6, (center[0], center[1], center[2]))
        cyl = cyl.cut(hole)
    return cyl.val()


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


def _clip(v: float, lo: float, hi: float) -> float:
    """Clamp a value to [lo, hi]."""
    return max(lo, min(hi, v))


def _as_compound_workplane(*shapes):
    """Group several shapes into a single Workplane holding a Compound.

    Skips the expensive boolean unions — the parts are disjoint (shell + elements
    seated in their cutouts), so a Compound renders and exports identically while
    building much faster.
    """
    vals = [s.val() if hasattr(s, "val") else s for s in shapes]
    vals = [v for v in vals if v is not None]
    if not vals:
        return None
    if len(vals) == 1:
        return cq.Workplane("XY").newObject([vals[0]])
    return cq.Workplane("XY").newObject([cq.Compound.makeCompound(vals)])


_DRIVER_SPEC_CACHE: dict[str, object] = {}


def _driver_spec(key: str):
    """Look up a DriverSpec by key, with a module-level cache (avoids re-reading
    the drivers/ directory on every cabinet build)."""
    if not key:
        return None
    if key in _DRIVER_SPEC_CACHE:
        return _DRIVER_SPEC_CACHE[key]
    try:
        from acoustic.driver_db import load_all_specs
        specs = load_all_specs()
        _DRIVER_SPEC_CACHE.update(specs)
        return specs.get(key)
    except Exception:
        return None


def _driver_style(key: str) -> str:
    """Classify a driver key as ``tweeter`` or ``woofer`` (incl. subwoofer)."""
    ds = _driver_spec(key)
    if ds is not None and getattr(ds, "driver_type", "") == "tweeter":
        return "tweeter"
    return "woofer"


def _build_realistic_woofer_parts(cq, r_out, r_in, depth, recess_depth, coil_diam, magnet_diam,
                                  screw_count, screw_pcd):
    """Build a realistic woofer/subwoofer split into color-grouped parts.

    Local frame: mounting face at X=0, body extending toward -X (into the cabinet).
    Components: flange ring with screw holes, rubber surround roll (torus), curved
    cone (split into an exterior shell and an interior shell so they can be colored
    differently), dust cap (calotte), voice-coil former, magnet stack (top plate +
    ferrite + back plate) and an open stamped basket with ventilation windows.

    Returns ``dict[str, Shape]`` keyed by color group:
      flange, suspensao (surround roll), cone_externo, cone_interno, calota,
      ima (magnet stack), bobina (voice-coil former), cesta (basket).

    The parts are disjoint / only touching, so the expensive boolean unions are
    skipped — the cabinet union and the STL/STEP exporters handle compounds
    natively. Splitting the cone into two nested shells keeps the exterior wall
    (dark gray) visually distinct from the interior wall (lighter gray), which a
    single shell can't express in a per-part colored viewer.
    """
    cutout = r_in * 2 + 0.8
    roll = _clip(cutout * 0.03, 2.5, 6.0)
    t_fl = recess_depth if recess_depth > 0 else _clip(cutout * 0.02, 2.0, 3.0)
    parts: dict[str, object] = {}

    # 1) Flange ring (mounting face at X=0, spanning [-t_fl, 0])
    flange = cq.Workplane("YZ").circle(r_out).circle(r_in).extrude(-t_fl)
    sc = int(screw_count) if screw_count else (8 if cutout >= 160 else 4)
    pcd = float(screw_pcd) if screw_pcd else r_in * 1.95
    if sc > 0 and pcd > 0:
        for i in range(sc):
            ang = 2 * math.pi * i / sc
            hy = (pcd / 2) * math.cos(ang)
            hz = (pcd / 2) * math.sin(ang)
            hole = _make_cylinder_x(cq, 2.0, t_fl + 2, (-t_fl / 2, hy, hz))
            flange = flange.cut(hole)
    parts["flange"] = flange.val()

    # 2) Surround roll — torus on the rim of the basket
    torus_major = r_in - roll
    torus = cq.Solid.makeTorus(torus_major, roll)
    torus = torus.rotate((0, 0, 0), (0, 1, 0), 90).translate((-t_fl - roll * 0.9, 0, 0))
    parts["suspensao"] = torus

    # 3) Cone — curved profile, widest at the surround, narrowing toward the motor.
    #    Hollowed to a thin shell and split into TWO nested shells: the exterior
    #    wall (visible from the front, dark gray) and the interior wall (visible
    #    through the basket, lighter gray). The wall thickness is preserved.
    rm = max(1.0, r_in - 2 * roll)
    rtip = max(1.0, (coil_diam / 2 if coil_diam else _clip(cutout * 0.26, 8, 30)) + 1.5)
    cone_start = t_fl + 2 * roll
    cone_len = _clip(depth * 0.45, 8.0, 80.0)
    cone_len = min(cone_len, max(8.0, depth - cone_start - 5.0))
    cone_end = cone_start + cone_len
    mid_r = rm - (rm - rtip) * 0.55
    wall = _clip(rtip * 0.10, 1.2, 3.5)
    w_half = wall * 0.5

    def _cone_loft(big_r, mid_r_, small_r):
        return (
            cq.Workplane("YZ")
            .circle(big_r)
            .workplane(offset=-cone_len * 0.45).circle(mid_r_)
            .workplane(offset=-cone_len * 0.55).circle(small_r)
            .loft()
            .translate((-cone_start, 0, 0))
        )

    cone_outer = _cone_loft(rm, mid_r, rtip).cut(_cone_loft(rm - w_half, mid_r - w_half, rtip - w_half))
    cone_inner = _cone_loft(rm - w_half, mid_r - w_half, rtip - w_half).cut(
        _cone_loft(rm - wall, mid_r - wall, rtip - wall))
    parts["cone_externo"] = cone_outer.val()
    parts["cone_interno"] = cone_inner.val()

    # 4) Dust cap — shallow spherical cap (calotte) sealed over the cone's apex
    #    opening (the voice-coil hole). Seating the cap at the apex instead of
    #    mid-wall keeps the hollow bowl's cavity out of sight (a mid-wall cap
    #    leaves the cone interior visible around it, which reads as the cap "cut
    #    in half"). Real dust caps sit at the center of the cone and bulge only
    #    ~35% of their base radius.
    dome_r = max(2.0, rtip)
    dome_h = max(1.0, dome_r * 0.35)
    base_x = -cone_end + _clip(dome_h * 0.15, 0.5, 4.0)
    parts["calota"] = _make_dome_x(cq, dome_r, base_x, cap_height=dome_h)

    # 5) Magnet stack (top plate + ferrite + back plate) at the back
    magnet_front = min(cone_end + 3.0, depth - 1.0)
    front_len, back_len = 5.0, 5.0
    mag_len = depth - magnet_front - front_len - back_len
    if mag_len < 8:
        front_len = back_len = 3.0
        mag_len = depth - magnet_front - front_len - back_len
    mag_len = max(4.0, mag_len)
    mag_r = magnet_diam / 2 if magnet_diam else _clip(cutout * 0.30, 20, 80)
    front_r = (coil_diam / 2 + 5) if coil_diam else rtip + 4
    back_r = mag_r + 6
    vent_r = _clip(rtip * 0.5, 3.0, 16.0)
    ima = [
        _make_vented_cylinder_x(cq, front_r, vent_r, front_len, (-magnet_front + front_len / 2, 0, 0)),
        _make_vented_cylinder_x(cq, mag_r, vent_r, mag_len, (-depth + back_len + mag_len / 2, 0, 0)),
        _make_vented_cylinder_x(cq, back_r, vent_r, back_len, (-depth + back_len / 2, 0, 0)),
    ]
    parts["ima"] = cq.Compound.makeCompound(ima)

    # 6) Voice-coil former between the cone tip and the magnet
    fl = max(1.0, magnet_front - cone_end)
    parts["bobina"] = _make_cylinder_x(cq, max(1.0, rtip - 1.0), fl, (-(cone_end + fl / 2), 0, 0)).val()

    # 7) Stamped basket — hollow tapered shell with radial ventilation windows
    #    (classic stamped-steel woofer basket: wide at the flange, narrowing to
    #    the magnet, with rounded slots cut through the wall).
    b_wall = _clip(cutout * 0.014, 1.2, 2.4)
    b_front_r = max(1.0, r_in - 1.5)
    b_back_r = max(2.0, mag_r + 6)
    bx0 = -t_fl - 1.0
    b_len = max(2.0, bx0 + magnet_front)          # positive depth of the basket
    basket = _make_cone_x(cq, b_front_r, b_back_r, -b_len, (bx0, 0, 0))
    basket = basket.cut(_make_cone_x(
        cq, max(1.0, b_front_r - b_wall), max(1.0, b_back_r - b_wall), -b_len, (bx0, 0, 0),
    ))
    srad = lambda d: b_front_r + (b_back_r - b_front_r) * (d / b_len)
    b_windows = 6 if cutout < 180 else 4
    d_w = b_len * 0.60
    w_ax = _clip(b_len * 0.40, 14, 55)
    w_ax_h = w_ax / 2.0
    d_lo, d_hi = d_w - w_ax_h, d_w + w_ax_h
    cbase = cone_start - (t_fl + 1.0)             # cone base, measured from the basket front
    ctip = cone_end - (t_fl + 1.0)                # cone tip, measured from the basket front

    def _cone_r(d):
        cd = max(cbase, min(d, ctip))
        return rm + (rtip - rm) * (cd - cbase) / max(cone_len, 1.0)

    start_y = max(_cone_r(d_lo), _cone_r(d_hi)) + _clip(cutout * 0.02, 2.0, 6.0)
    end_y = max(srad(d_lo), srad(d_hi)) + b_wall + 6.0
    w_tan = _clip(srad(d_w) * 0.60, 18, 80)
    w_rad = _clip(w_ax * 0.5, 3.0, 14.0)
    w_rad = max(0.1, min(w_rad, w_ax / 2 - 0.4, w_tan / 2 - 0.4, (end_y - start_y) / 2 - 0.4))
    for i in range(b_windows):
        th = 90.0 / b_windows + i * (360.0 / b_windows)
        win = (
            cq.Workplane("XZ")
            .placeSketch(cq.Sketch().rect(w_ax, w_tan).vertices().fillet(w_rad))
            .extrude(max(0.5, end_y - start_y))
            .translate((bx0 - d_w, end_y, 0))
            .rotate((0, 0, 0), (1, 0, 0), th)
        )
        basket = basket.cut(win)
    parts["cesta"] = basket.val()

    return parts


def _build_realistic_woofer_3d(cq, r_out, r_in, depth, recess_depth, coil_diam, magnet_diam,
                               screw_count, screw_pcd):
    """Build a realistic woofer/subwoofer solid as a single Compound."""
    parts = _build_realistic_woofer_parts(cq, r_out, r_in, depth, recess_depth,
                                          coil_diam, magnet_diam, screw_count, screw_pcd)
    return cq.Compound.makeCompound(list(parts.values()))


def _build_realistic_tweeter_parts(cq, r_out, r_in, depth, recess_depth, screw_count, screw_pcd):
    """Build a realistic dome tweeter split into color-grouped parts.

    Returns ``dict[str, Shape]`` keyed by color group: flange (faceplate ring),
    corpo (rear body), calota (dome).

    Press-fit (``r_out <= r_in`` — body diameter equals the hole): no separate
    flange ring, the body is a full-diameter cylinder with no screw holes.
    """
    t_fl = recess_depth if recess_depth > 0 else 2.0
    dome_r = _clip(r_in * 0.6, 12, 26)
    parts: dict[str, object] = {}

    press_fit = r_out <= r_in + 1e-9
    if press_fit:
        body_r = r_in
        body_len = max(4.0, depth)
        parts["corpo"] = _make_cylinder_x(cq, body_r, body_len, (-body_len / 2, 0, 0)).val()
    else:
        body_r = max(6.0, r_in - 3)
        flange = cq.Workplane("YZ").circle(r_out).circle(r_in).extrude(-t_fl)
        sc = int(screw_count) if screw_count is not None else 4
        pcd = float(screw_pcd) if screw_pcd else r_in * 1.7
        if sc > 0 and pcd > 0:
            for i in range(sc):
                ang = 2 * math.pi * i / sc
                hy = (pcd / 2) * math.cos(ang)
                hz = (pcd / 2) * math.sin(ang)
                hole = _make_cylinder_x(cq, 1.6, t_fl + 2, (-t_fl / 2, hy, hz))
                flange = flange.cut(hole)
        parts["flange"] = flange.val()
        body_len = max(4.0, depth - t_fl - 2)
        parts["corpo"] = _make_cylinder_x(cq, body_r, body_len, (-(t_fl + body_len / 2), 0, 0)).val()

    if press_fit:
        dome_recess = min(1.5, dome_r * 0.1)
        base_x = -(dome_recess + dome_r * 0.25)
    else:
        dome_recess = min(3.0, t_fl * 0.5)
        base_x = -(dome_recess + dome_r)
    parts["calota"] = _make_dome_x(cq, dome_r, base_x, cap_height=dome_r * 0.45)

    return parts


def _build_realistic_tweeter_3d(cq, r_out, r_in, depth, recess_depth, screw_count, screw_pcd):
    """Build a realistic dome tweeter solid (faceplate ring + rear body + dome)."""
    parts = _build_realistic_tweeter_parts(cq, r_out, r_in, depth, recess_depth,
                                           screw_count, screw_pcd)
    return cq.Compound.makeCompound(list(parts.values()))


def _build_realistic_driver_3d(cq, *, cutout, outer, depth, recess_depth,
                               style="woofer", coil_diam=None, magnet_diam=None,
                               screw_count=None, screw_pcd=None):
    """Build a realistic parametric driver along the -X axis.

    Mounting face at X=0 (flush with the outer front panel surface); the driver
    body extends toward -X (into the cabinet) and the motor sits at X=-depth.
    Returns a CadQuery solid, or None if the geometry could not be built.
    """
    try:
        r_out = max(1.0, outer / 2 - 0.4)
        r_in = max(1.0, cutout / 2 - 0.4)
        if style == "tweeter":
            return _build_realistic_tweeter_3d(cq, r_out, r_in, depth, recess_depth,
                                               screw_count, screw_pcd)
        return _build_realistic_woofer_3d(cq, r_out, r_in, depth, recess_depth,
                                          coil_diam, magnet_diam, screw_count, screw_pcd)
    except Exception:
        return None


def _simple_driver_3d(cq, spec, cutout_diam, recess_diam, recess_depth, spec_y, spec_x=None):
    """Legacy simple placeholder (flange + cone + magnet) — fallback only."""
    d, w, h, ft = spec.depth, spec.width, spec.height, spec.front
    r = cutout_diam / 2
    rec_r = recess_diam / 2
    cq_z = _spec_y_to_cq_z(spec_y, h)
    cq_y = 0.0 if spec_x is None else spec_x - w / 2

    # Flange sitting in counterbore recess on outside face.
    # With recess_depth <= 0 the driver mounts flush: flange centered on the outer face.
    if recess_depth > 0:
        flange_cx = d / 2 - recess_depth / 2
        flange = _make_cylinder_x(cq, rec_r - 0.5, recess_depth, (flange_cx, cq_y, cq_z))
        cone_len = max(5.0, ft - recess_depth)
        cone = _make_cone_x(cq, r - 0.5, r * 0.6, cone_len, (d / 2 - ft, cq_y, cq_z))
    else:
        flange = _make_cylinder_x(cq, rec_r - 0.5, 2.0, (d / 2, cq_y, cq_z))
        cone = _make_cone_x(cq, r - 0.5, r * 0.6, ft, (d / 2 - ft, cq_y, cq_z))

    # Magnet structure at back
    magnet_r = min(r * 0.7, 40.0)
    magnet_len = 25.0
    magnet_cx = d / 2 - ft - magnet_len / 2
    magnet = _make_cylinder_x(cq, magnet_r, magnet_len, (magnet_cx, cq_y, cq_z))

    try:
        return flange.union(cone).union(magnet)
    except Exception:
        return flange


def _make_driver_3d(cq, spec, cutout_diam, recess_diam, recess_depth, spec_y, spec_x=None,
                    driver_key="", style=""):
    """Create a 3D solid representation of a driver fitted into the cutout/recess.

    Uses the realistic parametric driver (cone, surround, dust cap, basket spokes and
    magnet) when possible — driven by the driver's own mounting dimensions from the
    database — and falls back to the legacy simple placeholder on any failure.

    ``style`` ("tweeter"/"woofer") is usually inferred from the driver key; pass it
    explicitly when the key is unknown (e.g. empty in tests) so the tweeter is never
    mistaken for a woofer.
    """
    d, w, h, ft = spec.depth, spec.width, spec.height, spec.front
    cq_z = _spec_y_to_cq_z(spec_y, h)
    cq_y = 0.0 if spec_x is None else spec_x - w / 2

    ds = _driver_spec(driver_key)
    depth = float(getattr(ds, "depth_mm", 0) or 0) if ds is not None else 0.0
    if depth <= 0:
        depth = _clip(cutout_diam * 0.55, 25.0, 130.0)
    drv = _build_realistic_driver_3d(
        cq,
        cutout=cutout_diam,
        outer=recess_diam or (cutout_diam * 1.2),
        depth=depth,
        recess_depth=recess_depth,
        style=style or _driver_style(driver_key),
        coil_diam=float(getattr(ds, "coil_diameter_mm", 0) or 0) if ds is not None else None,
        magnet_diam=float(getattr(ds, "magnet_diameter_mm", 0) or 0) if ds is not None else None,
        screw_count=getattr(ds, "screw_count", None) if ds is not None else None,
        screw_pcd=float(getattr(ds, "screw_pcd_mm", 0) or 0) if ds is not None else None,
    )
    if drv is None:
        return _simple_driver_3d(cq, spec, cutout_diam, recess_diam, recess_depth, spec_y, spec_x)
    # Mounting face (X=0 of the local model) goes flush with the outer front face.
    # Press-fit drivers protrude out of the panel by the excess of the body depth
    # over the external panel thickness (e.g. 23.5mm body vs 18mm panel = +5.5mm).
    mount_style = getattr(ds, "mount_style", "recessed") if ds is not None else None
    if mount_style is None and style == "tweeter":
        mount_style = getattr(spec, "tweeter_mount_style", "recessed")
    protrude = 0.0
    if mount_style == "press_fit":
        protrude = max(0.0, depth - spec.panel)
    return drv.translate((d / 2 + protrude, cq_y, cq_z))


def build_generic_driver_3d(ds) -> object | None:
    """Parametric placeholder driver solid for preview when no real STEP/STL exists.

    Builds a single monochromatic solid (flange, surround, cone, dust cap, basket
    and magnet stack merged as a Compound) using the driver's mounting dimensions
    (cutout/faceplate/depth) with sane defaults, so the "Ajustar" dialog works for
    ANY element. The absolute position is irrelevant — the three.js viewer
    recenters the geometry on its bounding box.
    """
    _require_cq()
    if ds is None:
        return None
    try:
        cutout = float(ds.cutout_mm or 100.0)
        outer = float(ds.faceplate_diameter_mm or cutout * 1.08)
        depth = float(ds.depth_mm or max(40.0, cutout * 0.5))
        if getattr(ds, "recess_required", True) is False:
            recess_depth = 0.0
        else:
            recess_depth = float(ds.recess_depth_mm or 7.0)
    except (TypeError, ValueError):
        cutout, outer, depth, recess_depth = 100.0, 108.0, 50.0, 7.0
    style = "tweeter" if getattr(ds, "driver_type", "") == "tweeter" else "woofer"
    drv = _build_realistic_driver_3d(
        cq,
        cutout=cutout,
        outer=outer,
        depth=depth,
        recess_depth=recess_depth,
        style=style,
        coil_diam=float(ds.coil_diameter_mm or 0) or None,
        magnet_diam=float(ds.magnet_diameter_mm or 0) or None,
        screw_count=int(ds.screw_count) if ds.screw_count else None,
        screw_pcd=float(ds.screw_pcd_mm or 0) or None,
    )
    if drv is not None:
        return drv
    # Fallback: legacy flange + cone + magnet (mounting face at X=0).
    try:
        cutout = float(ds.cutout_mm or 100.0)
        outer = float(ds.faceplate_diameter_mm or cutout * 1.08)
        depth = float(ds.depth_mm or max(40.0, cutout * 0.5))
        if getattr(ds, "recess_required", True) is False:
            recess_depth = 0.0
        else:
            recess_depth = float(ds.recess_depth_mm or 7.0)
    except (TypeError, ValueError):
        cutout, outer, depth, recess_depth = 100.0, 108.0, 50.0, 7.0
    r = cutout / 2 - 0.4
    rec_r = outer / 2 - 0.4
    flange_len = recess_depth if recess_depth > 0 else 2.0
    flange = _make_cylinder_x(cq, rec_r, flange_len, (0.0, 0.0, 0.0))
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


def build_generic_borne_3d(bs) -> object | None:
    """Parametric placeholder borne solid for preview when no real STEP/STL exists.

    Axis convention matches ``_make_terminal_3d``: X is depth (flange seated at
    X≈0 on the back panel, body extending inward, negative X).
    """
    _require_cq()
    if bs is None:
        return None
    try:
        r = float(bs.hole_diameter_mm or 47.0) / 2
        depth = float(bs.depth_mm or 35.0)
    except (TypeError, ValueError):
        r, depth = 23.5, 35.0
    flange = _make_cylinder_x(cq, r + 13.0, 4.0, (0.0, 0.0, 0.0))
    body = _make_cylinder_x(cq, r + 2.0, max(6.0, depth - 4.0), (-2.0, 0.0, 0.0))
    try:
        return flange.union(body)
    except Exception:
        return flange


def _cut_driver(
    shell, cq, spec, cutout_diam, recess_diam, recess_depth, spec_y, chamfer_width, spec_x=None,
    hole_depth=None,
):
    """Cut a driver hole through the front panel with outside flange recess and inside (rear) 45° chamfer.

    ``hole_depth`` (mm) overrides the default full-front through-hole: press-fit
    drivers only pass through the external panel (hole_depth = pt), leaving the
    internal panel solid.
    """
    d, w, h, ft = spec.depth, spec.width, spec.height, spec.front
    r = cutout_diam / 2
    rec_r = recess_diam / 2
    cq_z = _spec_y_to_cq_z(spec_y, h)
    cq_y = 0.0 if spec_x is None else spec_x - w / 2

    # Through-hole
    through_len = (hole_depth + 2) if hole_depth else ft + 2
    through_cx = d / 2 - (hole_depth or ft) / 2
    cyl = _make_cylinder_x(cq, r, through_len, (through_cx, cq_y, cq_z))
    shell = shell.cut(cyl)

    # Flange recess (counterbore) on the outside face (X = d / 2 inward by recess_depth)
    # Skipped when recess_depth <= 0 (drivers that mount flush without a recess).
    if recess_depth > 0:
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
    tweeter_key = tweeter_key or _get_active_driver_key("tweeter")
    woofer_key = woofer_key or _get_active_driver_key("woofer")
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
        0 if spec.tweeter_mount_style == "press_fit" else 5,
        hole_depth=pt if spec.tweeter_mount_style == "press_fit" else None,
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
                spec.tweeter_recess_depth, spec.tweeter_center_y, driver_key=tweeter_key,
                style="tweeter",
            )
            wo_step = _try_load_element_step(woofer_key, spec, spec.woofer_center_y)
            wo = wo_step if wo_step is not None else _make_driver_3d(
                cq, spec, spec.woofer_cutout, spec.woofer_recess_diameter,
                spec.woofer_recess_depth, spec.woofer_center_y, driver_key=woofer_key,
                style="woofer",
            )
            te_step = _try_load_element_step("", spec, 0, is_terminal=True)
            te = te_step if te_step is not None else _make_terminal_3d(cq, spec, 0.0)
            return _as_compound_workplane(shell, tw, wo, te)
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
    driver_key = driver_key or _get_active_driver_key("subwoofer")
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
            parts = [shell]
            for x in spec.driver_centers_x:
                drv_step = _try_load_element_step(driver_key, spec, spec.driver_center_y, x)
                drv = drv_step if drv_step is not None else _make_driver_3d(
                    cq, spec, spec.driver_cutout, spec.driver_recess_diameter,
                    spec.driver_recess_depth, spec.driver_center_y, x, driver_key=driver_key,
                )
                parts.append(drv)
            for cy in _subwoofer_chamber_centers(spec):
                te_step = _try_load_element_step("", spec, 0, cy, is_terminal=True)
                te = te_step if te_step is not None else _make_terminal_3d(cq, spec, cy)
                parts.append(te)
            return _as_compound_workplane(*parts)
        except Exception as e:
            logger.warning("Failed to add elements to subwoofer 3D: %s", e)

    return shell


def build_center_3d(spec: CenterSpec, include_elements: bool = True,
                    tweeter_key: str = "", woofer_key: str = ""):
    _require_cq()
    tweeter_key = tweeter_key or _get_active_driver_key("tweeter")
    woofer_key = woofer_key or _get_active_driver_key("woofer")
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
        0 if spec.tweeter_mount_style == "press_fit" else 5,
        spec.tweeter_center_x,
        hole_depth=pt if spec.tweeter_mount_style == "press_fit" else None,
    )
    shell = _cut_terminal(shell, cq, spec, 0.0)

    if include_elements:
        try:
            parts = [shell]
            for x in spec.woofer_center_xs:
                wo_step = _try_load_element_step(woofer_key, spec, spec.transducer_center_y, x)
                wo = wo_step if wo_step is not None else _make_driver_3d(
                    cq, spec, spec.woofer_cutout, spec.woofer_recess_diameter,
                    spec.woofer_recess_depth, spec.transducer_center_y, x, driver_key=woofer_key,
                    style="woofer",
                )
                parts.append(wo)
            tw_step = _try_load_element_step(tweeter_key, spec, spec.transducer_center_y, spec.tweeter_center_x)
            tw = tw_step if tw_step is not None else _make_driver_3d(
                cq, spec, spec.tweeter_cutout, spec.tweeter_recess_diameter,
                spec.tweeter_recess_depth, spec.transducer_center_y, spec.tweeter_center_x,
                driver_key=tweeter_key, style="tweeter",
            )
            parts.append(tw)
            te_step = _try_load_element_step("", spec, 0, is_terminal=True)
            te = te_step if te_step is not None else _make_terminal_3d(cq, spec, 0.0)
            parts.append(te)
            return _as_compound_workplane(*parts)
        except Exception as e:
            logger.warning("Failed to add elements to center 3D: %s", e)

    return shell


def build_atmos_3d(spec: AtmosSpec, include_elements: bool = True,
                   tweeter_key: str = "", woofer_key: str = ""):
    """Build the Atmos speaker as a CadQuery solid (smaller satellite cabinet)."""
    _require_cq()
    tweeter_key = tweeter_key or _get_active_driver_key("tweeter")
    woofer_key = woofer_key or _get_active_driver_key("woofer")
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
        0 if spec.tweeter_mount_style == "press_fit" else 5,
        hole_depth=pt if spec.tweeter_mount_style == "press_fit" else None,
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
                spec.tweeter_recess_depth, spec.tweeter_center_y, driver_key=tweeter_key,
                style="tweeter",
            )
            wo_step = _try_load_element_step(woofer_key, spec, spec.woofer_center_y)
            wo = wo_step if wo_step is not None else _make_driver_3d(
                cq, spec, spec.woofer_cutout, spec.woofer_recess_diameter,
                spec.woofer_recess_depth, spec.woofer_center_y, driver_key=woofer_key,
                style="woofer",
            )
            te_step = _try_load_element_step("", spec, 0, is_terminal=True)
            te = te_step if te_step is not None else _make_terminal_3d(cq, spec, 0.0)
            return _as_compound_workplane(shell, tw, wo, te)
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

    def _add_driver(driver_key, cutout, recess_diam, recess_depth, spec_y, spec_x=None, style=""):
        wp = _try_load_element_step(driver_key, spec, spec_y, spec_x)
        if wp is not None:
            return wp
        return _make_driver_3d(cq, spec, cutout, recess_diam, recess_depth, spec_y, spec_x,
                               driver_key=driver_key, style=style)

    def _add_terminal(cq_y):
        wp = _try_load_element_step("", spec, 0, cq_y, is_terminal=True)
        if wp is not None:
            return wp
        return _make_terminal_3d(cq, spec, cq_y)

    if isinstance(spec, (SatelliteSpec, AtmosSpec)):
        elements.append(_add_driver(tweeter_key, spec.tweeter_cutout, spec.tweeter_recess_diameter,
                                     spec.tweeter_recess_depth, spec.tweeter_center_y, style="tweeter"))
        elements.append(_add_driver(woofer_key, spec.woofer_cutout, spec.woofer_recess_diameter,
                                     spec.woofer_recess_depth, spec.woofer_center_y, style="woofer"))
        elements.append(_add_terminal(0.0))
    elif isinstance(spec, SubwooferSpec):
        for x in spec.driver_centers_x:
            elements.append(_add_driver(driver_key, spec.driver_cutout, spec.driver_recess_diameter,
                                         spec.driver_recess_depth, spec.driver_center_y, x, style="woofer"))
        for cy in _subwoofer_chamber_centers(spec):
            elements.append(_add_terminal(cy))
    elif isinstance(spec, CenterSpec):
        for x in spec.woofer_center_xs:
            elements.append(_add_driver(woofer_key, spec.woofer_cutout, spec.woofer_recess_diameter,
                                         spec.woofer_recess_depth, spec.transducer_center_y, x, style="woofer"))
        elements.append(_add_driver(tweeter_key, spec.tweeter_cutout, spec.tweeter_recess_diameter,
                                     spec.tweeter_recess_depth, spec.transducer_center_y, spec.tweeter_center_x,
                                     style="tweeter"))
        elements.append(_add_terminal(0.0))

    if not elements:
        return None
    return _as_compound_workplane(*elements)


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
    """Export the 3D model as STL (fine mesh for MDF, coarse for combined).

    The coarse mesh for the cabinet file uses deflection 6.0, matching the
    ``/api/preview_box`` routine used by the "Ajustar" dialog — the main
    ``<name>.stl`` is the MDF shell (no elements), same as that preview.
    """
    import os
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    solid = _build_for_export(spec, include_elements=include_elements,
                               tweeter_key=tweeter_key, woofer_key=woofer_key, driver_key=driver_key)
    from pathlib import PurePath
    fname = PurePath(filepath).stem
    if fname.endswith("_mdf") or fname.endswith("_elements"):
        cq.exporters.export(solid, filepath, exportType="STL")
    else:
        # Arquivo principal: modelo completo (drivers embutidos) precisa de mesh
        # mais fino (3.0) para os transdutores ficarem reconhecíveis; caixa MDF
        # pura pode usar 6.0 (leve).
        deflection = 3.0 if include_elements else 6.0
        _export_stl_coarse(solid, filepath, deflection=deflection)


def _stl_mark_gray(filepath: str) -> None:
    """Tint an ASCII STL gray via the Materialise COLOR extension (r,g,b in 0..1).

    Standard ASCII STL carries no color; tools like MeshLab / Windows 3D Viewer
    honor the ``COLOR r g b`` header line to display the part with a base color.
    The three.js viewer ignores it (the material is applied client-side by the
    diagram/SAÍDA preview), so this only affects STL viewers that read the tag.
    """
    from pathlib import Path

    p = Path(filepath)
    try:
        text = p.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return
    if "COLOR" in text or not text.lstrip().lower().startswith("solid"):
        return
    nl = text.find("\n")
    if nl < 0:
        return
    head, tail = text[: nl + 1], text[nl + 1 :]
    p.write_text(head + "  COLOR 0.5 0.5 0.5\n" + tail, encoding="utf-8")


def export_stl_elements(spec, filepath: str,
                        tweeter_key: str = "", woofer_key: str = "", driver_key: str = "") -> None:
    """Export only the elements (drivers, terminals) as coarse STL (lightweight preview).

    Uses the same routines as the "Ajustar" element preview (real STEP loaded via
    ``_try_load_element_step`` positioned in the cutout, coarse mesh with
    deflection 3.0) and marks the ASCII STL with a gray color header.
    """
    import os
    from pathlib import Path

    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    elems = _build_elements_only(spec, tweeter_key=tweeter_key, woofer_key=woofer_key, driver_key=driver_key)
    if elems is not None:
        _export_stl_coarse(elems, filepath, deflection=3.0)
        _stl_mark_gray(filepath)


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
