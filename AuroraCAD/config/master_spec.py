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
    woofer_screw_size: str = Field(default="M6")
    woofer_screw_pcd: float = Field(default=157, description="Woofer PCD (mm)")

    tweeter_diameter: float = Field(default=25, description='Tweeter 1" diâmetro (mm)')
    tweeter_cutout: float = Field(default=74, description="Tweeter furo passante (mm)")
    tweeter_recess_diameter: float = Field(default=104, description="Tweeter rebaixo diâmetro (mm)")
    tweeter_recess_depth: float = Field(default=5, description="Tweeter rebaixo profundidade (mm)")
    tweeter_screw_count: int = Field(default=4, description="Tweeter parafusos")
    tweeter_screw_size: str = Field(default="M4")
    tweeter_screw_pcd: float = Field(default=92, description="Tweeter PCD (mm)")
    tweeter_mount_style: str = Field(default="recessed", description="Montagem do tweeter: recessed (rebaixo+parafusos) ou press_fit (furo exato)")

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
    brace_type: str = Field(default="horizontal", description="Tipo de travessa: horizontal, vertical, window, none")
    brace_anchor_from_top: bool = Field(
        default=False, description="Posições de travessa (brace_pos_y1/y2) medidas do topo da caixa"
    )
    terminal_hole_diameter: float = Field(default=47.0, description="Diâmetro do furo para o terminal borne redondo (mm)")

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

    @property
    def net_internal_volume_liters(self):
        gross = self.internal_volume_liters
        driver_vol = 0.35  # Woofer + Tweeter displacement
        brace_vol = 0.0
        if self.brace_type != "none" and self.brace_quantity > 0:
            solid = (self.brace_width * self.brace_height * self.panel) / 1_000_000
            if self.brace_type in ("window", "horizontal"):
                windows = (self.brace_window_w * self.brace_window_h * self.panel * 4) / 1_000_000
                brace_vol = max(0.0, solid - windows) * self.brace_quantity
            else:
                brace_vol = solid * self.brace_quantity
        return max(0.5, round(gross - driver_vol - brace_vol, 2))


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
    driver_screw_size: str = Field(default="M6")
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
    brace_type: str = Field(default="horizontal", description="Tipo de travessa: horizontal, vertical, window, none")
    brace_anchor_from_top: bool = Field(
        default=True, description="Posições de travessa (brace_pos_y1/y2) medidas do topo da caixa"
    )
    brace_magnet_clearance: float = Field(
        default=25, description="Folga de engenharia ao redor do ímã do driver p/ janela da travessa (mm)"
    )
    brace_min_border: float = Field(
        default=50, description="Borda mínima da travessa p/ rigidez estrutural (mm)"
    )
    brace_default_magnet_diameter: float = Field(
        default=134, description="Diâmetro do ímã usado quando o driver não informa (mm)"
    )
    brace_strategy: str = Field(
        default="front",
        description="Estratégia de posicionamento da window brace no eixo de profundidade: "
        "front (contínua pela rigidez da frente ∝ t³: 25% simples → 37.5% dupla), "
        "center (50% — rigidez global), symmetric (frações i/(n+1)) ou custom (brace_custom_fractions)",
    )
    brace_custom_fractions: list[float] = Field(
        default_factory=list,
        description="Frações da profundidade interna (0-1) p/ estratégia 'custom' da window brace (ex: [0.25, 0.75])",
    )

    num_chambers: int = Field(
        default=2, description="Número de câmaras seladas do subwoofer (1 ou 2). 1 = driver único centralizado, sem divisória."
    )
    terminal_hole_diameter: float = Field(default=47.0, description="Diâmetro do furo para o terminal borne redondo (mm)")

    @property
    def has_dual_chambers(self) -> bool:
        return self.num_chambers >= 2

    @property
    def has_divider(self) -> bool:
        return self.num_chambers >= 2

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
        if self.num_chambers >= 2:
            return (self.internal_width - self.divider) / 2
        return self.internal_width

    @property
    def chamber_height(self):
        return self.internal_height

    @property
    def chamber_depth(self):
        return self.internal_depth

    @property
    def driver_centers_x(self) -> list[float]:
        """Centros X (mm) dos drivers montados na frente."""
        if self.num_chambers >= 2:
            return [self.width / 4, 3 * self.width / 4]
        return [self.width / 2]

    @property
    def driver_left_x(self):
        return self.driver_centers_x[0]

    @property
    def driver_right_x(self):
        return self.driver_centers_x[-1]

    @property
    def driver_center_cc(self):
        return self.driver_right_x - self.driver_left_x

    @property
    def num_drivers(self) -> int:
        return len(self.driver_centers_x)

    @property
    def internal_volume_liters(self):
        return (self.internal_width * self.internal_height * self.internal_depth) / 1_000_000

    @property
    def internal_volume_liters_per_chamber(self):
        return (self.chamber_width * self.chamber_height * self.chamber_depth) / 1_000_000

    @property
    def net_chamber_volume_liters(self):
        gross = self.internal_volume_liters_per_chamber
        driver_vol = 0.8  # Subwoofer 10" displacement
        brace_vol = 0.0
        if self.brace_type != "none" and self.brace_quantity > 0:
            braces_per_chamber = max(1, self.brace_quantity // max(1, self.num_chambers))
            solid = (self.brace_width * self.brace_height * self.panel) / 1_000_000
            if self.brace_type in ("window", "horizontal"):
                windows = (self.brace_window_w * self.brace_window_h * self.panel * 2) / 1_000_000
                brace_vol = max(0.0, solid - windows) * braces_per_chamber
            else:
                brace_vol = solid * braces_per_chamber
        return max(1.0, round(gross - driver_vol - brace_vol, 2))

    @property
    def total_volume_liters(self) -> float:
        """Volume total selado (todas as câmaras somadas) de acordo com num_chambers."""
        if self.num_chambers >= 2:
            return self.chamber_width * self.chamber_height * self.chamber_depth * 2 / 1_000_000
        return self.internal_volume_liters_per_chamber

    @property
    def net_total_volume_liters(self) -> float:
        if self.num_chambers >= 2:
            return round(self.net_chamber_volume_liters * 2, 2)
        return self.net_chamber_volume_liters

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
        # Top brace center from device center — clears the driver body (recess) above it
        r = self.driver_recess_diameter / 2
        return self.height / 2 - (r + self.panel / 2 + 14)

    @property
    def brace_pos_y2(self):
        # Bottom brace center from device center — clears the driver body (recess) below it
        r = self.driver_recess_diameter / 2
        return self.height / 2 + (r + self.panel / 2 + 9)


class AtmosSpec(SatelliteSpec):
    width: float = Field(default=200, description="Largura externa (mm)")
    height: float = Field(default=320, description="Altura externa (mm)")
    depth: float = Field(default=180, description="Profundidade externa (mm)")
    front: float = Field(default=18, description="Espessura da frente (mm) — single layer, not dual")
    tweeter_center_y: float = Field(default=60, description="Tweeter centro Y a partir do topo (mm)")
    woofer_center_y: float = Field(default=180, description="Woofer centro Y a partir do topo (mm)")
    brace_type: str = Field(default="none", description="Atmos não possui travessa estrutural")
    brace_quantity: int = Field(default=0, description="Sem travessa estrutural")

    @property
    def brace_width(self):
        return 0

    @property
    def brace_height(self):
        return 0

    @property
    def brace_window_w(self):
        return 0

    @property
    def brace_window_h(self):
        return 0
