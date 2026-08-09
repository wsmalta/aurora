"""Base cabinet class — shared logic for satellite and subwoofer."""

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from core.panel import Panel
from core.material import MDF_ULTRA, Material

logger = logging.getLogger(__name__)


@dataclass
class Cabinet(ABC):
    name: str
    code: str
    material: Material = MDF_ULTRA
    spec: object = None
    _panels: list[Panel] = field(default_factory=list, init=False)
    _solid_3d: object = field(default=None, init=False)

    def add_panel(self, panel: Panel) -> None:
        self._panels.append(panel)

    @property
    def panels(self) -> list[Panel]:
        return list(self._panels)

    @property
    def total_mdf_area_m2(self) -> float:
        return sum(p.area_m2 * p.quantity for p in self._panels)

    @property
    def total_mdf_volume_liters(self) -> float:
        return sum(p.volume_liters * p.quantity for p in self._panels)

    @property
    def total_mdf_mass_kg(self) -> float:
        return self.total_mdf_volume_liters * self.material.density_kgm3 / 1000

    @abstractmethod
    def build_panels(self) -> None: ...

    @abstractmethod
    def build_3d(self):
        """Build the CadQuery 3D solid model. Returns the Workplane object."""
        ...

    @abstractmethod
    def estimate_weight_kg(self) -> float: ...

    @property
    def cad_volume_liters(self) -> float | None:
        """Volume of the 3D solid (MDF material), in liters."""
        if self._solid_3d is None:
            return None
        try:
            volume_mm3 = self._solid_3d.val().Volume()
            return round(volume_mm3 / 1_000_000, 2)
        except Exception as e:
            logger.warning("cad_volume_liters failed for %s: %s", self.name, e)
            return None

    @property
    def cad_internal_volume_liters(self) -> float | None:
        """Internal cavity volume computed from the 3D model, in liters."""
        if self._solid_3d is None:
            return None
        try:
            solid_vol = self._solid_3d.val().Volume()
            d = self.spec.depth
            w = self.spec.width
            h = self.spec.height
            outer_vol = d * w * h
            return round((outer_vol - solid_vol) / 1_000_000, 2)
        except Exception as e:
            logger.warning("cad_internal_volume_liters failed for %s: %s", self.name, e)
            return None
