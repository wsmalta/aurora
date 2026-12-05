"""SUB — Subwoofer model for Projeto Aurora 2.1 (dual 10\")."""

import logging
from core.cabinet import Cabinet
from core.panel import Panel, Cutout, Recess, Hole, screw_holes_on_pcd
from core.material import MDF_ULTRA
from config.master_spec import SubwooferSpec

logger = logging.getLogger(__name__)


class SubwooferCabinet(Cabinet):
    def __init__(self, spec: SubwooferSpec | None = None, name: str = 'Subwoofer Dual 10"', code: str = "SUB"):
        spec = spec or SubwooferSpec()
        super().__init__(name=name, code=code, spec=spec)
        self.build_panels()
        self._solid_3d = self.build_3d()
        self._validate_3d_consistency()

    def build_3d(self):
        try:
            from core.cad import build_subwoofer_3d as _build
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
        centers = s.driver_centers_x
        cy = s.driver_center_y
        body_depth = s.depth - s.front

        front_outer = Panel(
            name="Frente externa",
            width=s.width,
            height=s.height,
            thickness=s.panel,
            quantity=1,
            recesses=[
                Recess(
                    x=cx,
                    y=cy,
                    diameter=s.driver_recess_diameter,
                    depth=s.driver_recess_depth,
                )
                for cx in centers
            ],
            holes=[
                h
                for cx in centers
                for h in screw_holes_on_pcd(cx, cy, s.driver_screw_pcd, s.driver_screw_count, 5.5)
            ],
            corner_radius=s.corner_radius,
            notes="Rebaixos dos subwoofers",
        )
        self.add_panel(front_outer)

        front_inner = Panel(
            name="Frente interna",
            width=s.width,
            height=s.height,
            thickness=s.panel,
            quantity=1,
            cutouts=[
                Cutout(
                    x=cx,
                    y=cy,
                    diameter=s.driver_cutout,
                    description=("Sub passante" if len(centers) == 1 else "Sub A passante"
                                  if i == 0 else "Sub B passante"),
                )
                for i, cx in enumerate(centers)
            ],
            chamfer=True,
            notes="Cortes passantes + chanfros",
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
            ]
            if len(centers) == 1
            else [
                Cutout(
                    x=s.internal_width / 4,
                    y=s.internal_height - 70,
                    diameter=s.terminal_hole_diameter,
                    description=f"Furo do borne A Ø{s.terminal_hole_diameter:.0f}mm",
                ),
                Cutout(
                    x=3 * s.internal_width / 4,
                    y=s.internal_height - 70,
                    diameter=s.terminal_hole_diameter,
                    description=f"Furo do borne B Ø{s.terminal_hole_diameter:.0f}mm",
                ),
            ],
            notes=("Furo para borne" if len(centers) == 1 else "Dois furos para bornes"),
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
            chamber_width = s.chamber_width
            inner_d = s.depth - s.front - s.panel
            for i in range(s.brace_quantity):
                if s.brace_type == "window":
                    bw, bh = chamber_width, s.internal_height
                    note = "Window brace — com furo central"
                elif s.brace_type == "vertical":
                    bw, bh = inner_d - 20, s.chamber_height - 20
                    note = "Travessa vertical"
                else:
                    bw, bh = s.brace_width, s.brace_height
                    note = "Travessa horizontal com janela"
                brace = Panel(
                    name=f"Travessa estrutural {i + 1}",
                    width=bw,
                    height=bh,
                    thickness=s.panel,
                    quantity=1,
                    notes=note,
                )
                self.add_panel(brace)

        if s.has_divider:
            inner_d = s.depth - s.front - s.panel
            div_a = Panel(
                name="Divisória A",
                width=s.internal_height,
                height=inner_d,
                thickness=s.panel,
                quantity=1,
                notes="Metade da divisória dupla",
            )
            self.add_panel(div_a)

            div_b = Panel(
                name="Divisória B",
                width=s.internal_height,
                height=inner_d,
                thickness=s.panel,
                quantity=1,
                notes="Metade da divisória dupla",
            )
            self.add_panel(div_b)

    def estimate_weight_kg(self) -> float:
        mdf_mass = self.total_mdf_mass_kg
        drivers_mass = 4.5 * self.spec.num_drivers
        hardware_mass = 0.5
        return round(mdf_mass + drivers_mass + hardware_mass, 1)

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
    def chamber_volume_liters(self) -> float:
        return round(self.spec.internal_volume_liters_per_chamber, 2)

    @property
    def total_volume_liters(self) -> float:
        return round(self.spec.total_volume_liters, 2)
