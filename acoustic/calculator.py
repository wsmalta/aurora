"""Acoustic calculator for sealed enclosures — Fc, Qtc, -3dB point, response curve.

Formulas (sealed box, small-signal):
  Fc  = Fs * sqrt(1 + Vas / Vb)        — system resonance
  Qtc = Qts * sqrt(1 + Vas / Vb)       — system Q
  F3  = Fc * sqrt(1/(2*Qtc²) - 1 + sqrt((1/(2*Qtc²) - 1)² + 1))
  F3  ≈ Fc / sqrt(2)  (when Qtc = 0.707, Butterworth alignment)
"""

from dataclasses import dataclass
from math import sqrt, pi, log10


@dataclass
class DriverTS:
    """Thiele-Small parameters for a driver."""

    name: str
    fs: float  # Free-air resonance (Hz)
    qts: float  # Total Q
    qes: float  # Electrical Q
    qms: float  # Mechanical Q
    vas: float  # Equivalent compliance volume (L)
    sd_cm2: float  # Effective cone area (cm²)
    xmax: float  # Linear excursion (mm, one-way)
    re: float  # DC resistance (ohms)
    le: float  # Voice coil inductance (mH)
    sensitivity: float  # dB @ 2.83V/1m
    power_rms: int  # Rated power (W RMS)
    diameter_mm: float = 0

    @property
    def sd_m2(self) -> float:
        return self.sd_cm2 / 10_000


# ── Driver database ─────────────────────────────────────────────────────────

DRIVERS: dict[str, DriverTS] = {
    "DC160-8": DriverTS(
        name="Dayton Audio DC160-8",
        fs=47,
        qts=0.44,
        qes=0.48,
        qms=5.2,
        vas=13.4,
        sd_cm2=89.0,
        xmax=5.5,
        re=6.3,
        le=0.58,
        sensitivity=88.5,
        power_rms=50,
        diameter_mm=165,
    ),
    "DCS255-4": DriverTS(
        name="Dayton Audio DCS255-4",
        fs=28,
        qts=0.45,
        qes=0.48,
        qms=5.2,
        vas=86.0,
        sd_cm2=322.0,
        xmax=9.5,
        re=3.2,
        le=1.10,
        sensitivity=88.0,
        power_rms=350,
        diameter_mm=250,
    ),
    "BOMBER10-4": DriverTS(
        name='Bomber 10" Upgrade PRO 400W',
        fs=28,
        qts=0.91,
        qes=1.16,
        qms=4.21,
        vas=67.0,
        sd_cm2=366.0,
        xmax=9.5,
        re=3.33,
        le=2.27,
        sensitivity=83.2,
        power_rms=400,
        diameter_mm=254,
    ),
}

# ── Lazy merge from JSON driver database ───────────────────────────────────

def _ensure_json_drivers():
    """Merge JSON driver specs into DRIVERS (called lazily to avoid circular import)."""
    global _json_loaded
    if _json_loaded:
        return
    try:
        from acoustic.driver_db import build_drivers_dict

        DRIVERS.update(build_drivers_dict())
    except Exception:
        pass
    _json_loaded = True


_json_loaded = False


@dataclass
class SealedBoxResult:
    driver: DriverTS
    vb_liters: float  # Box volume (L)
    fc: float  # System resonance (Hz)
    qtc: float  # System Q
    f3: float  # -3 dB frequency (Hz)
    alignment: str  # Butterworth / Chebyshev / Overdamped

    def __post_init__(self):
        if abs(self.qtc - 0.707) < 0.05:
            self.alignment = "Butterworth (Qtc=0.707)"
        elif self.qtc < 0.707:
            self.alignment = "Chebyshev (underdamped)"
        else:
            self.alignment = "Overdamped"

    @property
    def is_valid(self) -> bool:
        return 0.5 <= self.qtc <= 1.2


def sealed_box(driver: DriverTS, vb_liters: float) -> SealedBoxResult:
    """Calculate sealed box parameters for a given driver and box volume.

    Uses small-signal analysis:
      alpha = Vas / Vb
      Fc  = Fs * sqrt(1 + alpha)
      Qtc = Qts * sqrt(1 + alpha)
      F3  = Fc / sqrt(1/Qtc² - 2 + sqrt((1/Qtc² - 2)² + 4)) * sqrt(0.5)
    """
    alpha = driver.vas / vb_liters
    fc = driver.fs * sqrt(1 + alpha)
    qtc = driver.qts * sqrt(1 + alpha)

    # F3 calculation: solve for the -3dB point
    # |H(f)|² = 1 / ((1 - f²/fc²)² + f²/(fc² * Qtc²))
    import math

    a = 1 / (2 * qtc**2) - 1
    f3 = fc * math.sqrt(a + math.sqrt(a**2 + 1))

    return SealedBoxResult(
        driver=driver,
        vb_liters=round(vb_liters, 2),
        fc=round(fc, 1),
        qtc=round(qtc, 3),
        f3=round(f3, 1),
        alignment="",
    )


def frequency_response(
    result: SealedBoxResult,
    f_start: float = 10,
    f_end: float = 500,
    points: int = 200,
) -> list[tuple[float, float]]:
    """Generate frequency response curve (Hz, dB) for a sealed box.

    Uses the 2nd-order high-pass transfer function:
      H(f) = f² / (f² - fc² + j*f*fc/Qtc)
      |H(f)|² = f⁴ / ((f² - fc²)² + f²*fc²/Qtc²)
    """
    import math

    fc = result.fc
    qtc = result.qtc
    curve: list[tuple[float, float]] = []
    for i in range(points):
        f = f_start * (f_end / f_start) ** (i / (points - 1))
        f2 = f**2
        fc2 = fc**2
        num = f2**2
        den = (f2 - fc2) ** 2 + f2 * fc2 / qtc**2
        h2 = num / den if den > 0 else 0
        db = 10 * math.log10(h2) if h2 > 0 else -100
        curve.append((round(f, 1), round(db, 2)))
    return curve


def system_summary(driver: DriverTS, vb_liters: float) -> str:
    """Generate a formatted acoustic summary."""
    r = sealed_box(driver, vb_liters)
    lines = [
        f"  Driver:        {driver.name}",
        f"  Caixa:         {r.vb_liters:.1f} L (selada)",
        f"  Fc:            {r.fc:.1f} Hz",
        f"  Qtc:           {r.qtc:.3f}",
        f"  F3 (-3 dB):    {r.f3:.1f} Hz",
        f"  Alinhamento:   {r.alignment}",
        f"  Válido:        {'Sim' if r.is_valid else 'Não — Qtc fora da faixa 0.5-1.2'}",
    ]

    # Target ranges
    if 0.6 <= r.qtc <= 0.8:
        lines.append("  Qualidade:     Ótimo (Qtc próximo de 0.707)")
    elif 0.5 <= r.qtc < 0.6:
        lines.append("  Qualidade:     Aceitável (levemente subamortecido)")
    elif 0.8 < r.qtc <= 1.0:
        lines.append("  Qualidade:     Aceitável (levemente sobreamortecido)")
    else:
        lines.append("  Qualidade:     Fora da faixa ideal")

    return "\n".join(lines)


# Load JSON driver database into DRIVERS
_ensure_json_drivers()
