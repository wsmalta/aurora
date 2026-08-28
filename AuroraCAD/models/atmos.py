"""ATM — Atmos / height speaker model for Projeto Aurora 2.1."""

from core.cabinet import Cabinet
from core.panel import Panel, Cutout, Recess, screw_holes_on_pcd
from core.material import MDF_ULTRA
from config.master_spec import AtmosSpec


class AtmosCabinet(Cabinet):
    def __init__(self, spec: AtmosSpec | None = None, name: str = "Atmos A-100", code: str = "ATM"):
        spec = spec or AtmosSpec()
        super().__init__(name=name, code=code, spec=spec)
        self.build_panels()
        self._solid_3d = self.build_3d()

    def build_3d(self):
        try:
            from core.cad import build_atmos_3d as _build
            return _build(self.spec)
        except (RuntimeError, ImportError):
            return None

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
                Recess(x=cx, y=woofer_y, diameter=s.woofer_recess_diameter, depth=s.woofer_recess_depth),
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
                        Cutout(x=cx, y=tweeter_y, diameter=s.tweeter_cutout, description="Tweeter passante")
                    ]
                    if not press_fit_tw
                    else []
                ),
                Cutout(x=cx, y=woofer_y, diameter=s.woofer_cutout, description="Woofer passante"),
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

    def estimate_weight_kg(self) -> float:
        mdf_mass = self.total_mdf_mass_kg
        drivers_mass = 1.5
        return round(mdf_mass + drivers_mass, 1)

    @property
    def internal_volume_liters(self) -> float:
        return round(self.spec.internal_volume_liters, 2)
