"""SAT — Satellite speaker model for Projeto Aurora 2.1."""

import logging
from core.cabinet import Cabinet
from core.panel import Panel, Cutout, Recess, Hole, screw_holes_on_pcd
from core.material import MDF_ULTRA
from core.cad import build_satellite_3d
from config.master_spec import SatelliteSpec

logger = logging.getLogger(__name__)


class SatelliteCabinet(Cabinet):
    def __init__(self, spec: SatelliteSpec | None = None, name: str = "Satélite S-165", code: str = "SAT"):
        spec = spec or SatelliteSpec()
        super().__init__(name=name, code=code, spec=spec)
        self.build_panels()
        self._solid_3d = self.build_3d()
        self._validate_3d_consistency()

    def build_3d(self):
        try:
            from core.cad import build_satellite_3d as _build
            return _build(self.spec)
        except (RuntimeError, ImportError):
            return None

    def _validate_3d_consistency(self):
        if self._solid_3d is not None:
            try:
                from core.panel_export import validate_panels_against_3d
                warns = validate_panels_against_3d(self._solid_3d, self._panels)
                if warns:
                    for w in warns:
                        logger.warning("3D/panel mismatch [%s]: %s", self.name, w)
            except Exception:
                pass

    def build_panels(self) -> None:
        s = self.spec
        cx = s.woofer_center_x
        tweeter_y = s.tweeter_center_y
        woofer_y = s.woofer_center_y
        body_depth = s.depth - s.front

        press_fit_tw = s.tweeter_mount_style == "press_fit"

        front_outer = Panel(
            name="Frente externa",
            width=s.width,
            height=s.height,
            thickness=s.panel,
            quantity=1,
            cutouts=[
                *(
                    [
                        Cutout(
                            x=cx,
                            y=tweeter_y,
                            diameter=s.tweeter_cutout,
                            description="Tweeter press-fit",
                        )
                    ]
                    if press_fit_tw
                    else []
                ),
            ],
            recesses=[
                *(
                    [
                        Recess(
                            x=cx,
                            y=tweeter_y,
                            diameter=s.tweeter_recess_diameter,
                            depth=s.tweeter_recess_depth,
                        )
                    ]
                    if (s.tweeter_recess_depth > 0 and not press_fit_tw)
                    else []
                ),
                Recess(
                    x=cx,
                    y=woofer_y,
                    diameter=s.woofer_recess_diameter,
                    depth=s.woofer_recess_depth,
                ),
            ],
            holes=screw_holes_on_pcd(cx, tweeter_y, s.tweeter_screw_pcd, s.tweeter_screw_count, 3.5)
            + screw_holes_on_pcd(cx, woofer_y, s.woofer_screw_pcd, s.woofer_screw_count, 5.5),
            corner_radius=s.corner_radius,
            notes="Rebaixos dos transdutores",
        )
        self.add_panel(front_outer)

        front_inner = Panel(
            name="Frente interna",
            width=s.width,
            height=s.height,
            thickness=s.panel,
            quantity=1,
            cutouts=[
                *(
                    [
                        Cutout(
                            x=cx,
                            y=tweeter_y,
                            diameter=s.tweeter_cutout,
                            description="Tweeter passante",
                        )
                    ]
                    if not press_fit_tw
                    else []
                ),
                Cutout(
                    x=cx,
                    y=woofer_y,
                    diameter=s.woofer_cutout,
                    description="Woofer passante",
                ),
            ],
            chamfer=True,
            notes="Furos passantes + chanfros",
        )
        self.add_panel(front_inner)

        back = Panel(
            name="Fundo",
            width=s.internal_width,
            height=s.internal_height,
            thickness=s.panel,
            quantity=1,
            cutouts=[
                Cutout(
                    x=s.internal_width / 2,
                    y=s.internal_height - 70,
                    diameter=s.terminal_hole_diameter,
                    description=f"Furo do borne Ø{s.terminal_hole_diameter:.0f}mm",
                )
            ],
            notes=f"Furo do borne Ø{s.terminal_hole_diameter:.0f}mm",
        )
        self.add_panel(back)

        side_l = Panel(
            name="Lateral esquerda",
            width=s.height,
            height=body_depth,
            thickness=s.panel,
            quantity=1,
            notes="Painel estrutural",
        )
        self.add_panel(side_l)

        side_r = Panel(
            name="Lateral direita",
            width=s.height,
            height=body_depth,
            thickness=s.panel,
            quantity=1,
            notes="Painel estrutural",
        )
        self.add_panel(side_r)

        top = Panel(
            name="Topo",
            width=s.internal_width,
            height=body_depth,
            thickness=s.panel,
            quantity=1,
            notes="Entre laterais",
        )
        self.add_panel(top)

        bottom = Panel(
            name="Base",
            width=s.internal_width,
            height=body_depth,
            thickness=s.panel,
            quantity=1,
            notes="Entre laterais",
        )
        self.add_panel(bottom)

        if s.brace_type != "none" and s.brace_quantity > 0:
            b_w = s.brace_width if s.brace_type == "horizontal" else (s.depth - s.front - s.panel if s.brace_type == "vertical" else s.internal_width)
            b_h = s.brace_height if s.brace_type == "horizontal" else s.internal_height
            notes = f"Travessa {s.brace_type}"
            brace = Panel(
                name="Travessa estrutural",
                width=b_w,
                height=b_h,
                thickness=s.panel,
                quantity=s.brace_quantity,
                notes=notes,
            )
            self.add_panel(brace)

    def estimate_weight_kg(self) -> float:
        mdf_mass = self.total_mdf_mass_kg
        drivers_mass = 3.0
        crossover_mass = 0.5
        return round(mdf_mass + drivers_mass + crossover_mass, 1)

    @property
    def width(self) -> float:
        return self.spec.width

    @property
    def height(self) -> float:
        return self.spec.height

    @property
    def depth(self) -> float:
        return self.spec.depth

    @property
    def internal_volume_liters(self) -> float:
        return round(self.spec.internal_volume_liters, 2)
