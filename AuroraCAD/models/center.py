"""CEN — Center channel model for Projeto Aurora 2.1."""

from pydantic import BaseModel, Field
from core.cabinet import Cabinet
from core.panel import Panel, Cutout, Recess, screw_holes_on_pcd
from config.master_spec import MDF_NOMINAL

FRONT_THICKNESS = 36


class CenterSpec(BaseModel):
    """Spec do Canal Central C-100.

    Suporta dois formatos (campo ``layout``):

    - ``side_by_side`` (default): 1 woofer 6.5" (BOMBER6-100-4, timbre matching
      com o satélite) + 1 tweeter, caixa 420x210x200.
    - ``mtm``: 2 woofers 4" + 1 tweeter (MTM horizontal), caixa 420x150x200;
      os dois woofers são posicionados em ``woofer_center_x`` e
      ``woofer_center_x2``.
    """

    layout: str = Field(default="side_by_side", description="Formato: side_by_side | mtm")

    width: float = Field(default=420, description="Largura externa (mm)")
    height: float = Field(default=210, description="Altura externa (mm)")
    depth: float = Field(default=200, description="Profundidade externa (mm)")
    panel: float = Field(default=MDF_NOMINAL, description="Espessura dos painéis (mm)")
    front: float = Field(default=FRONT_THICKNESS, description="Espessura da frente dupla (mm)")

    woofer_diameter: float = Field(default=166.1, description='Woofer 6.5" diâmetro (mm)')
    woofer_cutout: float = Field(default=142.3, description="Woofer furo passante (mm)")
    woofer_recess_diameter: float = Field(default=168, description="Woofer rebaixo diâmetro (mm)")
    woofer_recess_depth: float = Field(default=7, description="Woofer rebaixo profundidade (mm)")
    woofer_screw_count: int = Field(default=8, description="Woofer parafusos")
    woofer_screw_pcd: float = Field(default=157, description="Woofer PCD (mm)")
    woofer_center_x: float = Field(default=140, description="Woofer 1º centro X (mm)")
    woofer_center_x2: float = Field(default=0, description="Woofer 2º centro X (mm, só MTM)")

    tweeter_diameter: float = Field(default=25, description='Tweeter 1" diâmetro (mm)')
    tweeter_cutout: float = Field(default=74, description="Tweeter furo passante (mm)")
    tweeter_recess_diameter: float = Field(default=104, description="Tweeter rebaixo diâmetro (mm)")
    tweeter_recess_depth: float = Field(default=5, description="Tweeter rebaixo profundidade (mm)")
    tweeter_screw_count: int = Field(default=4, description="Tweeter parafusos")
    tweeter_screw_pcd: float = Field(default=92, description="Tweeter PCD (mm)")
    tweeter_mount_style: str = Field(default="recessed", description="Montagem do tweeter: recessed (rebaixo+parafusos) ou press_fit (furo exato)")
    tweeter_center_x: float = Field(default=280, description="Tweeter centro X (mm)")

    transducer_center_y: float = Field(default=105, description="Centro Y dos transdutores (mm)")
    corner_radius: float = Field(default=8, description="Raio dos cantos (mm)")
    brace_type: str = Field(default="none", description="Tipo de travessa: horizontal, vertical, window, none")
    brace_quantity: int = Field(default=0, description="Total de travessas")
    terminal_hole_diameter: float = Field(default=47.0, description="Diâmetro do furo para o terminal borne redondo (mm)")

    @property
    def woofer_count(self) -> int:
        return 2 if self.layout == "mtm" else 1

    @property
    def woofer_center_xs(self) -> list[float]:
        xs = [self.woofer_center_x]
        if self.layout == "mtm" and self.woofer_center_x2 > 0:
            xs.append(self.woofer_center_x2)
        return xs

    @property
    def woofer_label(self) -> str:
        return 'Woofer 6.5"' if self.layout != "mtm" else 'Woofer 4"'

    @property
    def cabinet_label(self) -> str:
        return "Canal Central C-100"

    @property
    def internal_width(self):
        return self.width - 2 * self.panel

    @property
    def internal_height(self):
        return self.height - 2 * self.panel

    @property
    def internal_depth(self):
        return self.depth - self.front - self.panel

    @property
    def internal_volume_liters(self):
        return (self.internal_width * self.internal_height * self.internal_depth) / 1_000_000


class CenterCabinet(Cabinet):
    def __init__(self, spec: CenterSpec | None = None, name: str = "Canal Central C-100", code: str = "CEN"):
        spec = spec or CenterSpec()
        super().__init__(name=name, code=code, spec=spec)
        self.build_panels()
        self._solid_3d = self.build_3d()

    def build_3d(self):
        try:
            from core.cad import build_center_3d
            return build_center_3d(self.spec)
        except (RuntimeError, ImportError):
            return None

    def build_panels(self) -> None:
        s = self.spec
        tx = s.tweeter_center_x
        cy = s.transducer_center_y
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
                            x=tx, y=cy, diameter=s.tweeter_cutout, description="Tweeter press-fit"
                        )
                    ]
                    if press_fit_tw
                    else []
                ),
            ],
            recesses=[
                Recess(x=x, y=cy, diameter=s.woofer_recess_diameter, depth=s.woofer_recess_depth)
                for x in s.woofer_center_xs
            ]
            + (
                [
                    Recess(
                        x=tx, y=cy, diameter=s.tweeter_recess_diameter, depth=s.tweeter_recess_depth
                    )
                ]
                if (s.tweeter_recess_depth > 0 and not press_fit_tw)
                else []
            ),
            holes=[
                hole
                for x in s.woofer_center_xs
                for hole in screw_holes_on_pcd(x, cy, s.woofer_screw_pcd, s.woofer_screw_count, 3.5)
            ]
            + screw_holes_on_pcd(tx, cy, s.tweeter_screw_pcd, s.tweeter_screw_count, 3.5),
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
                Cutout(x=x, y=cy, diameter=s.woofer_cutout, description="Woofer passante")
                for x in s.woofer_center_xs
            ]
            + (
                [Cutout(x=tx, y=cy, diameter=s.tweeter_cutout, description="Tweeter passante")]
                if not press_fit_tw
                else []
            ),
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
