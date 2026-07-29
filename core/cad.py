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

from config.master_spec import SatelliteSpec, SubwooferSpec
from models.center import CenterSpec


def _require_cq():
    if not _CQ_AVAILABLE:
        raise RuntimeError(
            "CadQuery não está instalado. Instale 'cadquery' e 'OCP' para exportar modelos 3D."
        )


def build_satellite_3d(spec: SatelliteSpec):
    """Build the satellite cabinet as a CadQuery solid.

    Construction:
      - Outer box: depth x width x height centered at origin
      - Inner cavity subtracted, offset toward back (front panel is 2x thicker)
    """
    _require_cq()
    d, w, h = spec.depth, spec.width, spec.height
    ft, pt = spec.front, spec.panel  # front thickness, panel thickness

    outer = cq.Workplane("XY").box(d, w, h)

    inner_d = d - ft - pt
    inner_w = w - 2 * pt
    inner_h = h - 2 * pt
    inner_cx = (pt - ft) / 2  # shift cavity toward back

    inner = cq.Workplane("XY").box(inner_d, inner_w, inner_h).translate((inner_cx, 0, 0))

    return outer.cut(inner)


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
    divider = cq.Workplane("XY").box(inner_d, spec.divider, inner_h).translate((inner_cx, 0, 0))

    return shell.union(divider)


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

    return outer.cut(inner)


def _build_for_export(spec):
    if isinstance(spec, SubwooferSpec):
        return build_subwoofer_3d(spec)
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
