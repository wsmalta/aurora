"""Room acoustics simulator for AuroraCAD — calculates room modes, Schroeder frequency, and placement."""

from __future__ import annotations
import math
from dataclasses import dataclass, field


@dataclass
class RoomAcousticsResult:
    width: float   # meters
    length: float  # meters
    height: float  # meters
    volume_m3: float
    schroeder_hz: float
    axial_modes_width: list[float] = field(default_factory=list)
    axial_modes_length: list[float] = field(default_factory=list)
    axial_modes_height: list[float] = field(default_factory=list)
    recommended_speaker_dist_m: float = 0.0
    recommended_listener_dist_m: float = 0.0


def simulate_room(width: float, length: float, height: float, t60: float = 0.5) -> RoomAcousticsResult:
    vol = width * length * height
    # Schroeder frequency: fs = 2000 * sqrt(T60 / V)
    schroeder = 2000.0 * math.sqrt(t60 / vol) if vol > 0 else 250.0

    c = 344.0  # speed of sound in m/s
    modes_w = [round(n * c / (2.0 * width), 1) for n in range(1, 5)] if width > 0 else []
    modes_l = [round(n * c / (2.0 * length), 1) for n in range(1, 5)] if length > 0 else []
    modes_h = [round(n * c / (2.0 * height), 1) for n in range(1, 4)] if height > 0 else []

    # Rule of 38% for listener position and 20-30% for speakers from front wall
    listener_dist = round(length * 0.38, 2)
    speaker_dist = round(length * 0.25, 2)

    return RoomAcousticsResult(
        width=width,
        length=length,
        height=height,
        volume_m3=round(vol, 2),
        schroeder_hz=round(schroeder, 1),
        axial_modes_width=modes_w,
        axial_modes_length=modes_l,
        axial_modes_height=modes_h,
        recommended_speaker_dist_m=speaker_dist,
        recommended_listener_dist_m=listener_dist,
    )
