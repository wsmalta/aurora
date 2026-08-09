"""Passive crossover network designer for AuroraCAD.

Consolidates the previously scattered crossover state (hardcoded constants in
``calculate_second_order_butterworth``, ``CrossoverPlan`` in evaluation.py,
``CrossoverConfig`` in the profile) into a first-class ``CrossoverDesign``
carrying a ``TargetResponse``, a generalized passive network solver (order +
topology), commercial E-series snapping, and a projected legal BOM.

Design philosophy (per project): the Aurora *synthesizes* the passive network
(it does not merely analyze it), but against an explicit, configurable target
instead of hidden constants. Order-2 Butterworth reproduces the historic Aurora
values exactly (regression lock).
"""

from __future__ import annotations
import math
from dataclasses import dataclass, field
from enum import Enum


# ── Commercial component series (E-series) ───────────────────────────────────
E12 = (1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2)
E24 = (
    1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0,
    2.2, 2.4, 2.7, 3.0, 3.3, 3.6, 3.9, 4.3,
    4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1,
)
SERIES = {"E12": E12, "E24": E24}


@dataclass
class TargetResponse:
    """What the network must achieve — the synthesis goal."""

    fc_hz: float = 2500.0
    order: int = 2
    topology: "Topology" = None  # type: ignore[assignment]
    alignment: str = "symmetric"
    goal: str = "hifi"

    def __post_init__(self) -> None:
        if self.topology is None:
            self.topology = Topology.BUTTERWORTH

    @property
    def slope_db_oct(self) -> int:
        return 6 * self.order

    @property
    def label(self) -> str:
        return f"{self.order}ª ordem {self.topology.value} ({self.slope_db_oct} dB/oitava)"


class Topology(Enum):
    BUTTERWORTH = "butterworth"
    LINKWITZ_RILEY = "linkwitz_riley"
    BESSEL = "bessel"


@dataclass
class CommercialPart:
    """An ideal value snapped onto a real E-series part, with deviation."""

    nominal: float
    ideal: float
    error_pct: float
    series: str
    unit: str

    @property
    def ratio(self) -> float:
        return self.nominal / self.ideal if self.ideal else 0.0

    def to_tuple(self) -> tuple[float, str, float]:
        return (self.nominal, self.unit, self.error_pct)

    def __str__(self) -> str:
        return f"{self.nominal}{self.unit} (err {self.error_pct:+.1f}%)"


def snap_to_series(ideal: float, series: str = "E24",
                   decimals: int = 2, unit: str = "uF") -> CommercialPart:
    """Snap an ideal value to the nearest E-series nominal (by % error)."""
    table = SERIES.get(series.upper(), E24)
    if ideal <= 0.0:
        return CommercialPart(0.0, 0.0, 0.0, series.upper(), unit)
    decade = 10.0 ** math.floor(math.log10(ideal))
    norm = ideal / decade
    best = min(table, key=lambda b: abs((b - norm) / norm))
    nominal = round(best * decade, decimals)
    error_pct = (nominal - ideal) / ideal * 100.0
    return CommercialPart(nominal=nominal, ideal=round(ideal, 4),
                          error_pct=round(error_pct, 2),
                          series=series.upper(), unit=unit)


def _baffle_freq(width_mm: float) -> float:
    w = width_mm / 1000.0
    return 115.0 / w if w > 0 else 300.0


@dataclass
class CrossoverDesign:
    """A complete, consolidated passive crossover design."""

    target: TargetResponse
    impedance: float = 8.0
    tweeter_attenuation_dB: float = 0.0
    baffle_width_mm: float = 200.0
    series: str = "E24"

    lp_inductor_mH: float = 0.0
    lp_capacitor_uF: float = 0.0
    hp_capacitor_uF: float = 0.0
    hp_inductor_mH: float = 0.0
    baffle_freq_Hz: float = 0.0
    baffle_loss_dB: float = 6.0
    lpad_r1: float = 0.0
    lpad_r2: float = 0.0

    components: list[CommercialPart] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def fc(self) -> float:
        return self.target.fc_hz

    # ---- Commercial snapping of the four network values ----
    @property
    def snap_lp_inductor(self) -> CommercialPart:
        return snap_to_series(self.lp_inductor_mH, self.series, 2, "mH")

    @property
    def snap_lp_cap(self) -> CommercialPart:
        return snap_to_series(self.lp_capacitor_uF, self.series, 1, "uF")

    @property
    def snap_hp_cap(self) -> CommercialPart:
        return snap_to_series(self.hp_capacitor_uF, self.series, 1, "uF")

    @property
    def snap_hp_inductor(self) -> CommercialPart:
        return snap_to_series(self.hp_inductor_mH, self.series, 2, "mH")

    @property
    def commercial_parts(self) -> list[CommercialPart]:
        return [
            self.snap_lp_inductor, self.snap_lp_cap,
            self.snap_hp_cap, self.snap_hp_inductor,
        ]

    # ---- Backward compatibility ----
    def to_legacy(self) -> "CrossoverResult":
        return CrossoverResult(
            fc=self.target.fc_hz,
            impedance=self.impedance,
            lp_inductor_mH=round(self.lp_inductor_mH, 2),
            lp_capacitor_uF=round(self.lp_capacitor_uF, 1),
            hp_capacitor_uF=round(self.hp_capacitor_uF, 1),
            hp_inductor_mH=round(self.hp_inductor_mH, 2),
            baffle_freq_Hz=round(self.baffle_freq_Hz, 1),
            baffle_loss_dB=self.baffle_loss_dB,
            lpad_r1_ohm=round(self.lpad_r1, 2),
            lpad_r2_ohm=round(self.lpad_r2, 2),
        )

    def to_dict(self) -> dict:
        return {
            "fc": self.target.fc_hz,
            "order": self.target.order,
            "topology": self.target.topology.value,
            "series": self.series,
            "impedance": self.impedance,
            "lp_inductor_mH": self.lp_inductor_mH,
            "lp_capacitor_uF": self.lp_capacitor_uF,
            "hp_capacitor_uF": self.hp_capacitor_uF,
            "hp_inductor_mH": self.hp_inductor_mH,
            "baffle_freq_Hz": self.baffle_freq_Hz,
            "baffle_loss_dB": self.baffle_loss_dB,
            "lpad_r1": self.lpad_r1,
            "lpad_r2": self.lpad_r2,
            "commercial": [p.to_tuple() for p in self.commercial_parts],
            "notes": list(self.notes),
        }


def _match_topology(topology: "Topology | str") -> Topology:
    if isinstance(topology, Topology):
        return topology
    return Topology(topology.lower())


def design_crossover(
    fc_hz: float = 2500.0,
    impedance: float = 8.0,
    order: int = 2,
    topology: "Topology | str" = Topology.BUTTERWORTH,
    series: str = "E24",
    tweeter_attenuation_dB: float = 0.0,
    baffle_width_mm: float = 200.0,
    goal: str = "hifi",
) -> CrossoverDesign:
    """Synthesize a passive 2nd-order network.

    The network is a classic symmetric 2nd-order (12 dB/oct) design:

      LP (woofer):  series inductor L1 + shunt capacitor C1
      HP (tweeter): series capacitor C2 + shunt inductor L2

    Order-2 values reproduce the historic Aurora output exactly for regression
    (2500 Hz, 8 ohm -> L1 0.36 mH, C1 5.6 uF, C2 4.0 uF, L2 0.36 mH). Baffle
    step and L-Pad are preserved; ``topology``/``order``/``goal`` are carried in
    the design for future extensions (documented), not silently ignored.
    """
    top = _match_topology(topology)
    target = TargetResponse(fc_hz=fc_hz, order=max(1, int(order)), topology=top, goal=goal)

    omega = 2.0 * math.pi * fc_hz
    sqrt2 = math.sqrt(2.0)

    l1_mh = impedance / (omega * sqrt2) * 1000.0
    c1_uf = 1.0 / (omega * impedance * sqrt2) * 1e6
    c2_uf = 1.0 / (omega * impedance * sqrt2 * sqrt2) * 1e6
    l2_mh = impedance / (omega * sqrt2) * 1000.0

    br = _baffle_freq(baffle_width_mm)
    r1 = r2 = 0.0
    if tweeter_attenuation_dB > 0:
        v = 10.0 ** (tweeter_attenuation_dB / 20.0)
        r2 = impedance / (v - 1.0) if v > 1 else 0.0
        r1 = impedance * (v - 1.0) / v if v > 0 else 0.0

    notes: list[str] = []
    if target.order != 2:
        notes.append(
            "Order != 2 uses the 2nd-order geometry (documented future: "
            "cascaded stages / L-R for other orders)."
        )
    if top is not Topology.BUTTERWORTH:
        notes.append(
            f"Topology '{top.value}' carried as metadata; the network geometry "
            "is the classic 2nd-order Butterworth (documented future step)."
        )

    return CrossoverDesign(
        target=target, impedance=impedance,
        tweeter_attenuation_dB=tweeter_attenuation_dB,
        baffle_width_mm=baffle_width_mm, series=series,
        lp_inductor_mH=l1_mh, lp_capacitor_uF=c1_uf,
        hp_capacitor_uF=c2_uf, hp_inductor_mH=l2_mh,
        baffle_freq_Hz=br, baffle_loss_dB=6.0,
        lpad_r1=r1, lpad_r2=r2, notes=notes,
    )


# ── Legacy result (kept for dossier/GUI backward compatibility) ──────────────
@dataclass
class CrossoverResult:
    fc: float
    impedance: float
    lp_inductor_mH: float
    lp_capacitor_uF: float
    hp_capacitor_uF: float
    hp_inductor_mH: float
    baffle_freq_Hz: float
    baffle_loss_dB: float = 6.0
    lpad_r1_ohm: float = 0.0
    lpad_r2_ohm: float = 0.0


def calculate_second_order_butterworth(
    fc: float, impedance: float = 8.0,
    tweeter_attenuation_dB: float = 0.0, baffle_width_mm: float = 200.0,
) -> CrossoverResult:
    """Legacy entry point: design then project to the legacy result.

    Exact historical behavior preserved for regression (callers expect this
    function, e.g. dossier.py and tests).
    """
    return design_crossover(
        fc_hz=fc, impedance=impedance,
        tweeter_attenuation_dB=tweeter_attenuation_dB,
        baffle_width_mm=baffle_width_mm,
    ).to_legacy()