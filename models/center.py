"""CEN — Center channel model for Projeto Aurora 2.1."""

from pydantic import BaseModel, Field
from core.cabinet import Cabinet
from core.panel import Panel, Cutout, Recess, screw_holes_on_pcd
from config.master_spec import MDF_NOMINAL

FRONT_THICKNESS = 36


class CenterSpec(BaseModel):
    width: float = Field(default=420, description="Largura externa (mm)")
    height: float = Field(default=150, description="Altura externa (mm)")
    depth: float = Field(default=200, description="Profundidade externa (mm)")
    panel: float = Field(default=MDF_NOMINAL, description="Espessura dos painéis (mm)")
    front: float = Field(default=FRONT_THICKNESS, description="Espessura da frente dupla (mm)")

    woofer_diameter: float = Field(default=100, description='Woofer 4" diâmetro (mm)')
    woofer_cutout: float = Field(default=85, description="Woofer furo passante (mm)")
    woofer_recess_diameter: float = Field(default=110, description="Woofer rebaixo diâmetro (mm)")
    woofer_recess_depth: float = Field(default=5, description="Woofer rebaixo profundidade (mm)")
    woofer_screw_count: int = Field(default=4, description="Woofer parafusos")
    woofer_screw_pcd: float = Field(default=95, description="Woofer PCD (mm)")
    woofer_center_x: float = Field(default=140, description="Woofer centro X (mm)")

    tweeter_diameter: float = Field(default=25, description='Tweeter 1" diâmetro (mm)')
    tweeter_cutout: float = Field(default=74, description="Tweeter furo passante (mm)")
    tweeter_recess_diameter: float = Field(default=104, description="Tweeter rebaixo diâmetro (mm)")
    tweeter_recess_depth: float = Field(default=5, description="Tweeter rebaixo profundidade (mm)")
    tweeter_screw_count: int = Field(default=4, description="Tweeter parafusos")
    tweeter_screw_pcd: float = Field(default=92, description="Tweeter PCD (mm)")
    tweeter_center_x: float = Field(default=280, description="Tweeter centro X (mm)")

    transducer_center_y: float = Field(default=48, description="Centro Y dos transdutores (mm)")
    corner_radius: float = Field(default=8, description="Raio dos cantos (mm)")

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
        from core.cad import build_center_3d

        return build_center_3d(self.spec)

    def build_panels(self) -> None:
        s = self.spec
        cx = s.woofer_center_x
        tx = s.tweeter_center_x
        cy = s.transducer_center_y
        body_depth = s.depth - s.front

        front_outer = Panel(
            name="Frente externa",
            width=s.width,
            height=s.height,
            thickness=MDF_NOMINAL,
            quantity=1,
            recesses=[
                Recess(x=cx, y=cy, diameter=s.woofer_recess_diameter, depth=s.woofer_recess_depth),
                Recess(
                    x=tx, y=cy, diameter=s.tweeter_recess_diameter, depth=s.tweeter_recess_depth
                ),
            ],
            holes=screw_holes_on_pcd(cx, cy, s.woofer_screw_pcd, s.woofer_screw_count, 3.5)
            + screw_holes_on_pcd(tx, cy, s.tweeter_screw_pcd, s.tweeter_screw_count, 3.5),
            corner_radius=s.corner_radius,
            notes="Rebaixos dos transdutores",
        )
        self.add_panel(front_outer)

        front_inner = Panel(
            name="Frente interna",
            width=s.width,
            height=s.height,
            thickness=MDF_NOMINAL,
            quantity=1,
            cutouts=[
                Cutout(x=cx, y=cy, diameter=s.woofer_cutout, description="Woofer passante"),
                Cutout(x=tx, y=cy, diameter=s.tweeter_cutout, description="Tweeter passante"),
            ],
            chamfer=True,
            notes="Furos passantes + chanfros",
        )
        self.add_panel(front_inner)

        back = Panel(
            name="Fundo",
            width=s.internal_width,
            height=s.internal_height,
            thickness=MDF_NOMINAL,
            quantity=1,
            notes="Furo do borne",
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

    def estimate_weight_kg(self) -> float:
        mdf_mass = self.total_mdf_mass_kg
        drivers_mass = 1.5
        return round(mdf_mass + drivers_mass, 1)

    @property
    def internal_volume_liters(self) -> float:
        return round(self.spec.internal_volume_liters, 2)
