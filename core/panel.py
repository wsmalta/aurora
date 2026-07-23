"""Panel definitions — individual MDF panels with cutouts, recesses, and holes."""

import math
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Hole:
    x: float
    y: float
    diameter: float
    depth: Optional[float] = None
    through: bool = True


def screw_holes_on_pcd(
    center_x: float,
    center_y: float,
    pcd: float,
    count: int,
    diameter: float,
    start_angle: float = -90,
    through: bool = False,
) -> list[Hole]:
    return [
        Hole(
            x=center_x + (pcd / 2) * math.cos(math.radians(start_angle + i * 360 / count)),
            y=center_y + (pcd / 2) * math.sin(math.radians(start_angle + i * 360 / count)),
            diameter=diameter,
            through=through,
        )
        for i in range(count)
    ]


@dataclass
class Cutout:
    x: float
    y: float
    diameter: float
    description: str = ""


@dataclass
class Recess:
    x: float
    y: float
    diameter: float
    depth: float


@dataclass
class Panel:
    name: str
    width: float
    height: float
    thickness: float
    quantity: int = 1
    cutouts: list[Cutout] = field(default_factory=list)
    recesses: list[Recess] = field(default_factory=list)
    holes: list[Hole] = field(default_factory=list)
    chamfer: bool = False
    corner_radius: float = 0.0
    notes: str = ""

    @property
    def area_m2(self) -> float:
        return self.width * self.height / 1_000_000

    @property
    def volume_liters(self) -> float:
        return self.width * self.height * self.thickness / 1_000_000
