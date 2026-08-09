from dataclasses import dataclass
from typing import Optional, List
import math

@dataclass(frozen=True)
class Opening:
    thin_axis: str     # "x" | "y" | "z" (through-axis of opening, same as plate's thin_axis)
    sz_a: float        # size along the first in-plane perpendicular axis
    sz_b: float        # size along the second in-plane perpendicular axis
    radius: float      # corner radius of the rounded-rectangle opening

@dataclass(frozen=True)
class BracePlate:
    kind: str          # "horizontal" | "window" | "vertical"
    cx: float          # center coordinate X in cabinet frame
    cy: float          # center coordinate Y in cabinet frame
    cz: float          # center coordinate Z in cabinet frame
    dx: float          # extent along X (depth)
    dy: float          # extent along Y (width)
    dz: float          # extent along Z (height)
    thin_axis: str     # "x" | "y" | "z"
    opening: Optional[Opening] = None


def _front_strategy_fraction(spec, pt: float) -> float:
    """Continuous 'front' placement fraction (of inner_d, from the front inner face).

    Plate bending rigidity scales with the thickness cubed, so the front/panel
    thickness ratio R maps through R**3 to a fraction between 1/4 (single front —
    reinforcement hugs the driver line) and 3/8 (double front — already stiff, so
    the reinforcement spreads stiffness through the rest of the cabinet). This is
    a documented heuristic; FEA/measurement would be needed for a definitive value.
    """
    R = spec.front / pt
    t = (R ** 3 - 1.0) / (8.0 - 1.0)   # 0 at R=1 (single), 1 at R=2 (double)
    t = max(0.0, min(1.0, t))
    return 0.25 + 0.125 * t


def subwoofer_braces(spec, magnet_diameter=None) -> List[BracePlate]:
    """Generate subwoofer braces as a list of BracePlate geometries.
    
    This is the single source of truth for both 3D CAD modeling and 2D section drawing.
    """
    kind = getattr(spec, "brace_type", "horizontal")
    qty = getattr(spec, "brace_quantity", 4)
    if kind == "none" or qty <= 0:
        return []
        
    pt = spec.panel
    d, w, h = spec.depth, spec.width, spec.height
    ft = spec.front
    inner_d = d - ft - pt
    inner_w = w - 2 * pt
    inner_h = h - 2 * pt
    inner_cx = (pt - ft) / 2
    
    # Chamber centers
    # cq_y = driver_x - width/2
    chamber_ys = [cx - w/2 for cx in spec.driver_centers_x]
    num_chambers = len(chamber_ys)
    
    # Braces are placed per chamber
    per_chamber = max(1, math.ceil(qty / num_chambers))
    
    braces = []
    
    # Magnet diameter for window opening
    magnet = magnet_diameter or getattr(spec, "brace_default_magnet_diameter", 134.0)
    clearance = getattr(spec, "brace_magnet_clearance", 25.0)
    min_border = getattr(spec, "brace_min_border", 50.0)
    
    for cq_y in chamber_ys:
        if kind == "horizontal":
            # Plates in XY plane, thin along Z (dz = panel)
            # Extents: X is brace_width, Y is brace_height (chamber_width)
            dx = spec.brace_width
            dy = spec.brace_height
            dz = pt
            
            # Position heights
            y1 = getattr(spec, "brace_pos_y1", 0) or 0
            y2 = getattr(spec, "brace_pos_y2", 0) or 0
            
            if per_chamber == 2 and y1 and y2:
                positions = [y1, y2]
            else:
                # Distribute evenly using the exact same logic as sections.py
                margin = pt / 2 + 10
                usable = max(inner_h - 2 * margin, 0)
                v_rows = [margin + usable * (i + 1) / (per_chamber + 1) for i in range(per_chamber)]
                # v_rows are from base internal; convert to from_top equivalent for height/2 - pos:
                # v = inner_h - y_from_top -> pos = inner_h - v
                positions = [inner_h - v for v in v_rows]
            
            for pos in positions:
                bz = h / 2 - pos
                op = Opening(
                    thin_axis="z",
                    sz_a=spec.brace_window_w,  # X
                    sz_b=spec.brace_window_h,  # Y
                    radius=spec.brace_window_radius
                )
                braces.append(BracePlate(
                    kind="horizontal",
                    cx=inner_cx, cy=cq_y, cz=bz,
                    dx=dx, dy=dy, dz=dz,
                    thin_axis="z",
                    opening=op
                ))
                
        elif kind == "window":
            # Plates in YZ plane, thin along X (dx = panel)
            # Spans Y=chamber_width, Z=chamber_height (inner_h)
            dx = pt
            dy = spec.chamber_width
            dz = inner_h
            
            # Openings are rounded rectangles in YZ
            sz_y = min(magnet + 2 * clearance, dy - 2 * min_border)
            sz_z = min(magnet + 2 * clearance, dz - 2 * min_border)
            sz_y = max(10.0, sz_y)
            sz_z = max(10.0, sz_z)
            radius = min(getattr(spec, "brace_window_radius", 15.0), sz_y / 2 - 1.0, sz_z / 2 - 1.0)
            radius = max(5.0, radius)

            op = Opening(
                thin_axis="x",
                sz_a=sz_y,  # Y (width)
                sz_b=sz_z,  # Z (height)
                radius=radius
            )

            # Depth placement strategy for window braces (fractions of inner_d
            # measured FROM the physical FRONT inner face into the cavity).
            #   - "front" (default, single plate): continuous in front rigidity.
            #     Plate bending rigidity scales with thickness cubed, so the
            #     front/panel thickness ratio maps to a fraction between 1/4
            #     (single front — reinforcement hugs the driver line) and 3/8
            #     (double front — already stiff, so the reinforcement spreads
            #     stiffness through the rest of the cabinet).
            #   - "center" (single plate): 1/2 depth — maximizes global rigidity.
            #   - "symmetric" (or any strategy with n>=2): fractions i/(n+1) —
            #     even distribution, e.g. 1/3 and 2/3 for two plates.
            #   - "custom": explicit fractions from brace_custom_fractions.
            strategy = getattr(spec, "brace_strategy", "front")
            custom_fracs = list(getattr(spec, "brace_custom_fractions", None) or [])
            # Physical front inner face of the cavity in the cabinet frame
            # (+X toward the front). `inner_cx` is the cavity CENTER, so the
            # face sits half the internal depth ahead of it.
            front_inner = inner_cx + inner_d / 2

            for i in range(per_chamber):
                if strategy == "custom" and custom_fracs:
                    frac = custom_fracs[i % len(custom_fracs)]
                elif per_chamber == 1 and strategy == "center":
                    frac = 0.5
                elif per_chamber == 1 and strategy == "front":
                    frac = _front_strategy_fraction(spec, pt)
                else:
                    frac = (i + 1) / (per_chamber + 1)
                frac = max(0.0, min(1.0, frac))
                bx = front_inner - inner_d * frac

                braces.append(BracePlate(
                    kind="window",
                    cx=bx, cy=cq_y, cz=0.0,
                    dx=dx, dy=dy, dz=dz,
                    thin_axis="x",
                    opening=op
                ))
                
        elif kind == "vertical":
            # Plates in XZ plane, thin along Y (dy = panel)
            # Spans X=inner_d-20, Z=inner_h-20
            dx = inner_d - 20
            dy = pt
            dz = inner_h - 20
            
            for i in range(per_chamber):
                if per_chamber == 1:
                    by = cq_y + spec.chamber_width / 4
                else:
                    by = cq_y - spec.chamber_width / 2 + (spec.chamber_width / (per_chamber + 1)) * (i + 1)
                    
                braces.append(BracePlate(
                    kind="vertical",
                    cx=inner_cx, cy=by, cz=0.0,
                    dx=dx, dy=dy, dz=dz,
                    thin_axis="y",
                    opening=None
                ))
                
    return braces
