"""Panel export from CadQuery 3D assembly.

Extracts panel geometry from a CadQuery solid by analyzing faces and
validates panel dimensions against spec-based Panel objects.
"""

from dataclasses import dataclass
from typing import Optional
from core.panel import Panel


def validate_panels_against_3d(solid, spec_panels: list[Panel]) -> list[str]:
    """Validate that spec-based Panel dimensions match the 3D solid.

    Returns a list of warning/error messages.
    """
    import math
    warnings = []
    try:
        bb = solid.val().BoundingBox()
        outer_w = bb.ymax - bb.ymin
        outer_h = bb.zmax - bb.zmin
        outer_d = bb.xmax - bb.xmin
    except Exception as e:
        return [f"Erro ao obter bounding box 3D: {e}"]

    for p in spec_panels:
        if p.name == "Frente externa" or p.name == "Frente interna":
            if not math.isclose(p.width, outer_w, abs_tol=5):
                warnings.append(f"{p.name}: largura {p.width:.0f} mm, 3D {outer_w:.0f} mm")
            if not math.isclose(p.height, outer_h, abs_tol=5):
                warnings.append(f"{p.name}: altura {p.height:.0f} mm, 3D {outer_h:.0f} mm")

    return warnings
