from pydantic import BaseModel, Field

MDF_NOMINAL = 18
FRONT_THICKNESS = 36
DIVIDER_THICKNESS = 36


class SatelliteSpec(BaseModel):
    width: float = Field(default=200, description="Largura externa (mm)")
    height: float = Field(default=470, description="Altura externa (mm)")
    depth: float = Field(default=235, description="Profundidade externa (mm)")
    panel: float = Field(default=MDF_NOMINAL, description="Espessura dos painéis (mm)")
    front: float = Field(default=FRONT_THICKNESS, description="Espessura da frente dupla (mm)")

    woofer_diameter: float = Field(default=166.1, description='Woofer 6" (Bomber 1.07.022) diâmetro externo (mm)')
    woofer_cutout: float = Field(default=142.3, description="Woofer furo passante (mm)")
    woofer_recess_diameter: float = Field(default=168, description="Woofer rebaixo diâmetro (mm)")
    woofer_recess_depth: float = Field(default=7, description="Woofer rebaixo profundidade (mm)")
    woofer_screw_count: int = Field(default=8, description="Woofer parafusos (multi-furações)")
    woofer_screw_size: str = Field(default="M5")
    woofer_screw_pcd: float = Field(default=157, description="Woofer PCD (mm)")

    tweeter_diameter: float = Field(default=25, description='Tweeter 1" diâmetro (mm)')
    tweeter_cutout: float = Field(default=74, description="Tweeter furo passante (mm)")
    tweeter_recess_diameter: float = Field(default=104, description="Tweeter rebaixo diâmetro (mm)")
    tweeter_recess_depth: float = Field(default=5, description="Tweeter rebaixo profundidade (mm)")
    tweeter_screw_count: int = Field(default=4, description="Tweeter parafusos")
    tweeter_screw_size: str = Field(default="M4")
    tweeter_screw_pcd: float = Field(default=92, description="Tweeter PCD (mm)")

    tweeter_center_y: float = Field(
        default=85, description="Tweeter centro Y a partir do topo (mm)"
    )
    woofer_center_y: float = Field(default=225, description="Woofer centro Y a partir do topo (mm)")

    corner_radius: float = Field(default=8, description="Raio dos cantos (mm)")
    chamfer_angle: float = Field(default=45, description="Chanfro traseiro (graus)")
    chamfer_width: float = Field(default=18, description="Largura do chanfro (mm)")

    brace_window_radius: float = Field(default=15, description="Raio dos cantos das janelas (mm)")
    brace_frame: float = Field(default=22, description="Espessura da moldura (mm)")
    brace_quantity: int = Field(default=2, description="Total de travessas por caixa")

    @property
    def brace_width(self):
        return self.internal_depth  # front-to-back span

    @property
    def brace_height(self):
        return self.internal_width  # left-to-right span

    @property
    def brace_window_w(self):
        return self.brace_width - 2 * self.brace_frame

    @property
    def brace_window_h(self):
        return self.brace_height - 2 * self.brace_frame

    @property
    def brace_pos_y1(self):
        return round(self.internal_height / 3)  # ~145 mm from bottom

    @property
    def brace_pos_y2(self):
        return round(2 * self.internal_height / 3)  # ~290 mm from bottom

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
    def woofer_center_x(self):
        return self.width / 2

    @property
    def tweeter_center_x(self):
        return self.width / 2

    @property
    def woofer_to_tweeter_cc(self):
        return self.woofer_center_y - self.tweeter_center_y

    @property
    def internal_volume_liters(self):
        return (self.internal_width * self.internal_height * self.internal_depth) / 1_000_000


class SubwooferSpec(BaseModel):
    width: float = Field(default=620, description="Largura externa (mm)")
    height: float = Field(default=420, description="Altura externa (mm)")
    depth: float = Field(default=340, description="Profundidade externa (mm)")
    panel: float = Field(default=MDF_NOMINAL, description="Espessura dos painéis (mm)")
    front: float = Field(default=FRONT_THICKNESS, description="Espessura da frente dupla (mm)")
    divider: float = Field(
        default=DIVIDER_THICKNESS, description="Espessura da divisória central (mm)"
    )

    driver_diameter: float = Field(default=254, description='Subwoofer 10" (Bomber 1.04.149) diâmetro externo (mm)')
    driver_cutout: float = Field(default=233, description="Subwoofer furo passante (mm)")
    driver_recess_diameter: float = Field(
        default=254, description="Subwoofer rebaixo diâmetro (mm)"
    )
    driver_recess_depth: float = Field(default=7, description="Subwoofer rebaixo profundidade (mm)")
    driver_screw_count: int = Field(default=8, description="Subwoofer parafusos")
    driver_screw_size: str = Field(default="M5")
    driver_screw_pcd: float = Field(default=242, description="Subwoofer PCD (mm) (não consta no manual — verificar)")

    driver_center_y: float = Field(
        default=210, description="Centro do subwoofer Y a partir do topo (mm)"
    )
    corner_radius: float = Field(default=8, description="Raio dos cantos (mm)")
    chamfer_angle: float = Field(default=45, description="Chanfro traseiro (graus)")
    chamfer_width: float = Field(default=18, description="Largura do chanfro (mm)")

    brace_window_radius: float = Field(default=15, description="Raio das janelas (mm)")
    brace_frame: float = Field(default=40, description="Espessura da moldura (mm)")
    brace_quantity: int = Field(default=4, description="Total de travessas (2 por câmara)")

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
    def chamber_width(self):
        return (self.internal_width - self.divider) / 2

    @property
    def chamber_height(self):
        return self.internal_height

    @property
    def chamber_depth(self):
        return self.internal_depth

    @property
    def driver_left_x(self):
        return self.width / 4

    @property
    def driver_right_x(self):
        return 3 * self.width / 4

    @property
    def driver_center_cc(self):
        return self.driver_right_x - self.driver_left_x

    @property
    def internal_volume_liters_per_chamber(self):
        return (self.chamber_width * self.chamber_height * self.chamber_depth) / 1_000_000

    # Brace: horizontal members parallel to bottom panel
    @property
    def brace_width(self):
        return self.internal_depth - 0.5  # front-to-back span

    @property
    def brace_height(self):
        return self.chamber_width  # left-to-right span

    @property
    def brace_window_w(self):
        return self.brace_width - 2 * self.brace_frame

    @property
    def brace_window_h(self):
        return self.brace_height - 2 * self.brace_frame

    @property
    def brace_pos_y1(self):
        return self.internal_height / 3  # 1/3 from bottom

    @property
    def brace_pos_y2(self):
        return 2 * self.internal_height / 3  # 2/3 from bottom
