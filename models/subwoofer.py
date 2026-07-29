"""SUB — Subwoofer model for Projeto Aurora 2.1 (dual 10\")."""

from core.cabinet import Cabinet
from core.panel import Panel, Cutout, Recess, Hole, screw_holes_on_pcd
from core.material import MDF_ULTRA
from config.master_spec import SubwooferSpec, MDF_NOMINAL


class SubwooferCabinet(Cabinet):
    def __init__(self, spec: SubwooferSpec | None = None, name: str = 'Subwoofer Dual 10"', code: str = "SUB"):
        spec = spec or SubwooferSpec()
        super().__init__(name=name, code=code, spec=spec)
        self.build_panels()
        self._solid_3d = self.build_3d()

    def build_3d(self):
        try:
            from core.cad import build_subwoofer_3d as _build
            return _build(self.spec)
        except (RuntimeError, ImportError):
            return None

    def build_panels(self) -> None:
        s = self.spec
        lx = s.driver_left_x
        rx = s.driver_right_x
        cy = s.driver_center_y
        body_depth = s.depth - s.front

        front_outer = Panel(
            name="Frente externa",
            width=s.width,
            height=s.height,
            thickness=MDF_NOMINAL,
            quantity=1,
            recesses=[
                Recess(
                    x=lx,
                    y=cy,
                    diameter=s.driver_recess_diameter,
                    depth=s.driver_recess_depth,
                ),
                Recess(
                    x=rx,
                    y=cy,
                    diameter=s.driver_recess_diameter,
                    depth=s.driver_recess_depth,
                ),
            ],
            holes=screw_holes_on_pcd(lx, cy, s.driver_screw_pcd, s.driver_screw_count, 5.5)
            + screw_holes_on_pcd(rx, cy, s.driver_screw_pcd, s.driver_screw_count, 5.5),
            corner_radius=s.corner_radius,
            notes="Rebaixos dos subwoofers",
        )
        self.add_panel(front_outer)

        front_inner = Panel(
            name="Frente interna",
            width=s.width,
            height=s.height,
            thickness=MDF_NOMINAL,
            quantity=1,
            cutouts=[
                Cutout(
                    x=lx,
                    y=cy,
                    diameter=s.driver_cutout,
                    description="Sub A passante",
                ),
                Cutout(
                    x=rx,
                    y=cy,
                    diameter=s.driver_cutout,
                    description="Sub B passante",
                ),
            ],
            chamfer=True,
            notes="Cortes passantes + chanfros",
        )
        self.add_panel(front_inner)

        back = Panel(
            name="Fundo",
            width=s.internal_width,
            height=s.internal_height,
            thickness=MDF_NOMINAL,
            quantity=1,
            notes="Dois furos para bornes",
        )
        self.add_panel(back)

        side_l = Panel(
            name="Lateral esquerda",
            width=s.height,
            height=body_depth,
            thickness=MDF_NOMINAL,
            quantity=1,
            notes="Painel estrutural",
        )
        self.add_panel(side_l)

        side_r = Panel(
            name="Lateral direita",
            width=s.height,
            height=body_depth,
            thickness=MDF_NOMINAL,
            quantity=1,
            notes="Painel estrutural",
        )
        self.add_panel(side_r)

        top = Panel(
            name="Topo",
            width=s.internal_width,
            height=body_depth,
            thickness=MDF_NOMINAL,
            quantity=1,
            notes="Entre laterais",
        )
        self.add_panel(top)

        bottom = Panel(
            name="Base",
            width=s.internal_width,
            height=body_depth,
            thickness=MDF_NOMINAL,
            quantity=1,
            notes="Entre laterais",
        )
        self.add_panel(bottom)

        for i in range(s.brace_quantity):
            brace = Panel(
                name=f"Travessa estrutural {i + 1}",
                width=s.brace_width,
                height=s.brace_height,
                thickness=MDF_NOMINAL,
                quantity=1,
                notes="Uma janela central",
            )
            self.add_panel(brace)

        div_a = Panel(
            name="Divisória A",
            width=s.internal_height,
            height=body_depth,
            thickness=MDF_NOMINAL,
            quantity=1,
            notes="Metade da divisória dupla",
        )
        self.add_panel(div_a)

        div_b = Panel(
            name="Divisória B",
            width=s.internal_height,
            height=body_depth,
            thickness=MDF_NOMINAL,
            quantity=1,
            notes="Metade da divisória dupla",
        )
        self.add_panel(div_b)

    def estimate_weight_kg(self) -> float:
        mdf_mass = self.total_mdf_mass_kg
        drivers_mass = 9.0
        hardware_mass = 0.5
        return round(mdf_mass + drivers_mass + hardware_mass, 1)

    @property
    def chamber_volume_liters(self) -> float:
        return round(self.spec.internal_volume_liters_per_chamber, 2)
