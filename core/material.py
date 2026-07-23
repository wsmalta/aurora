"""Material definitions for Projeto Aurora."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Material:
    name: str
    density_kgm3: float
    thickness_mm: float
    color: str = "#8B7355"


MDF_ULTRA = Material(name="MDF Ultra Premium", density_kgm3=760, thickness_mm=18, color="#8B7355")

PVA_D3 = "PVA D3 Premium"

ACRYLIC_PAINT = "PU Preto Acetinado"
