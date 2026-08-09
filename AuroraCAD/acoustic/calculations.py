"""Camada 1 — fórmulas puras do motor de avaliação acústica (AuroraCAD).

Concentra TODAS as fórmulas físicas sem formatação/persistência, para que a camada
de avaliação (`evaluation.py`, Fase 2) e o relatório (`report_builder.py`, Fase 3)
consumam um conjunto determinístico e testável.

Fórmulas de caixa selada (small-signal):
  alpha = Vas / Vb
  Fc    = Fs * sqrt(1 + alpha)           — ressonância do sistema
  Qtc   = Qts * sqrt(1 + alpha)          — Q do sistema
  F3    = Fc * sqrt(1/(2 Qtc²) - 1 + sqrt((1/(2 Qtc²) - 1)² + 1))
  F3    ≈ Fc / sqrt(2)                   — quando Qtc = 0.707 (Butterworth)

Resposta (passa-alta de 2ª ordem):
  |H(f)|² = f⁴ / ((f² - fc²)² + f² fc² / Qtc²)

Convenções:
  * Dimensões em milímetros, volumes em litros, frequências em Hz.
  * SPL em dB; Xmax (excursão) é tratado como pico de um lado.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import sqrt, pi, log10, exp


@dataclass
class DriverTS:
    """Parâmetros Thiele-Small de um transdutor."""

    name: str
    fs: float  # Ressonância em ar livre (Hz)
    qts: float  # Q total
    qes: float  # Q elétrica
    qms: float  # Q mecânica
    vas: float  # Volume equivalente de compliance (L)
    sd_cm2: float  # Área efetiva do cone (cm²)
    xmax: float  # Excursão linear (mm, pico de um lado)
    re: float  # Resistência DC (ohm)
    le: float  # Indutância da bobina (mH)
    sensitivity: float  # dB @ 2.83V/1m
    power_rms: int  # Potência nominal (W RMS)
    diameter_mm: float = 0

    @property
    def sd_m2(self) -> float:
        return self.sd_cm2 / 10_000


@dataclass
class EnclosureResult:
    """Resultado completo da caixa selada — evolui o antigo SealedBoxResult.

    Mantém os campos legados (alignment, is_valid) para não quebrar consumidores
    existentes; adiciona `alpha` (Vas/Vb, útil para fibra) e `curve` (resposta).
    """

    driver: DriverTS
    vb_liters: float
    fc: float  # Hz
    qtc: float  # adimensional
    f3: float  # Hz (-3 dB)
    alpha: float = 0.0
    curve: list[tuple[float, float]] = field(default_factory=list)
    alignment: str = ""

    def __post_init__(self) -> None:
        if not self.alignment:
            self.alignment = classify_alignment(self.qtc)

    @property
    def is_valid(self) -> bool:
        return 0.5 <= self.qtc <= 1.7


def classify_alignment(qtc: float) -> str:
    if abs(qtc - 0.707) < 0.05:
        return "Butterworth (Qtc = 0.707)"
    if qtc < 0.707:
        return "Overdamped (Amortecido / Extendido)"
    if qtc <= 1.0:
        return "Levemente subamortecido"
    if qtc <= 1.6:
        return "Underdamped (Subamortecido / Otimizado para Home Theater)"
    return "Underdamped (Qtc Elevado / Ressonante)"


# ── Caixa selada ────────────────────────────────────────────────────────────

def sealed_box(driver: DriverTS, vb_liters: float) -> EnclosureResult:
    """Calcula parâmetros da caixa selada e a curva de resposta.

    alpha = Vas / Vb; Fc = Fs (1+α)^0.5; Qtc = Qts (1+α)^0.5; F3 por fórmula do
    passa-alta de 2ª ordem.
    """
    if vb_liters <= 0:
        raise ValueError(f"Volume de caixa deve ser > 0 (recebido {vb_liters})")

    alpha = driver.vas / vb_liters
    fc = driver.fs * sqrt(1 + alpha)
    qtc = driver.qts * sqrt(1 + alpha)

    # F3 — solução de |H(f)|² = 0.5
    a = 1 / (2 * qtc**2) - 1
    f3 = fc * sqrt(a + sqrt(a**2 + 1))

    en = EnclosureResult(
        driver=driver,
        vb_liters=round(vb_liters, 2),
        fc=round(fc, 1),
        qtc=round(qtc, 3),
        f3=round(f3, 1),
        alpha=alpha,
        alignment=classify_alignment(qtc),
    )
    en.curve = frequency_response(en, f_start=10, f_end=500, points=96)
    return en


def volume_for_qtc(driver: DriverTS, qtc_target: float) -> float | None:
    """Inverte a caixa selada: Qtc alvo → volume interno líquido (L).

    De `alpha = Vas / Vb` e `Qtc = Qts * sqrt(1 + alpha)`:
        alpha = (Qtc/Qts)² − 1 ;  Vb = Vas / alpha

    Retorna ``None`` quando o alvo é inalcançável numa caixa selada — Qtc <= Qts
    (não há volume que reduza o Q abaixo do Qts do driver), dados inválidos ou
    alvo não-positivo. Determinístico e puro (Goal-Driven Design Loop 3.x:
    objetivo físico Qtc → volume → geometria).
    """
    qts = float(getattr(driver, "qts", 0.0) or 0.0)
    vas = float(getattr(driver, "vas", 0.0) or 0.0)
    if qts <= 0 or vas <= 0 or not qtc_target or float(qtc_target) <= qts:
        return None
    alpha = (float(qtc_target) / qts) ** 2 - 1.0
    if alpha <= 0:
        return None
    return round(max(0.5, vas / alpha), 2)


def frequency_response(
    result: EnclosureResult,
    f_start: float = 10,
    f_end: float = 500,
    points: int = 200,
) -> list[tuple[float, float]]:
    """Gera a curva de resposta (Hz, dB) do selado — passa-alta de 2ª ordem."""
    fc = result.fc
    qtc = result.qtc
    curve: list[tuple[float, float]] = []
    for i in range(points):
        f = f_start * (f_end / f_start) ** (i / (points - 1))
        f2 = f * f
        fc2 = fc * fc
        num = f2 * f2
        den = (f2 - fc2) ** 2 + f2 * fc2 / (qtc * qtc) if qtc else 0.0
        h2 = num / den if den > 0 else 0.0
        db = 10 * log10(h2) if h2 > 0 else -100.0
        curve.append((round(f, 1), round(db, 2)))
    return curve


# ── Utilidades (fibra, SPL, transientes, F3 global) ────────────────────────

FIBER_NOMINAL = {
    "leve": 0.05,
    "media": 0.10,
    "alta": 0.15,
    "muito alta": 0.20,
}


def fiber_nominal_pct(density: str) -> float:
    """Fração de aumento aparente de volume nominal pela densidade de fibra."""
    return FIBER_NOMINAL.get(density, 0.15)


def effective_volume_with_fiber(vb_liters: float, fill_pct: float) -> float:
    """Volume equivalente estimado com preenchimento de fibra.

    ATENÇÃO: efeito de fibra NÃO é lei física — é aproximação de literatura
    (Confidence baixa). `fill_pct` usa padrão 0.15 (~15%); o chamador pode usar
    `fiber_nominal_pct(density)` para derivar.
    """
    return vb_liters * (1.0 + fill_pct)


def spl_max_at(
    driver: DriverTS,
    power_w: float,
    distance_m: float = 1.0,
) -> float:
    """SPL máximo estimado (térmico/potência) a partir da sensibilidade @2.83V/1m.

    P_ref = 2.83² / re (potência que aplica 2.83 V sobre `re`). SPL(P) =
    SPL_sens + 10 log10(P / P_ref) - 20 log10(dist). Se dados inválidos → 0.
    """
    if power_w <= 0 or driver.re <= 0 or driver.sensitivity <= 0:
        return 0.0
    p_ref = (2.83 ** 2) / driver.re
    spl = driver.sensitivity + 10 * log10(power_w / p_ref)
    if distance_m != 1.0:
        spl -= 20 * log10(distance_m)
    return round(spl, 1)


def spl_excursion_at(
    driver: DriverTS,
    freq_hz: float,
    distance_m: float = 1.0,
) -> float:
    """SPL máximo limitado por Xmax (excursão) — piston no baffle (hemiespaço).

    p_rms = (ρ0 · Sd · X · 2π f²) / (d · √2), X em m (pico), Sd em m², f em Hz, d em m.
    SPL = 20 log10(p_rms / 20e-6). Aplica-se a baixa frequência, onde a excursão
    (não a térmica) é o gargalo.
    """
    if freq_hz <= 0 or driver.sd_m2 <= 0 or driver.xmax <= 0:
        return 0.0
    rho0 = 1.2  # kg/m³, ar a ~20°C
    x_m = driver.xmax / 1000.0  # mm → m
    p_rms = (rho0 * driver.sd_m2 * x_m * 2 * pi * freq_hz**2) / (
        distance_m * sqrt(2)
    )
    if p_rms <= 0:
        return 0.0
    return round(20 * log10(p_rms / 20e-6), 1)


@dataclass
class DampingMetrics:
    """Propriedades de transitório do sistema de 2ª ordem."""

    damping_ratio: float  # ζ = 1/(2 Qc)
    overshoot: float  # sobresinal (fração; 0 = sem)
    settling_time_ms: float  # tempo de acomodação ms = 4/(ζ·ω₀)


def damping_metrics(qtc: float, fc_hz: float) -> DampingMetrics:
    """Overshoot/amortecimento/tempo de acomodação de uma caixa selada.

    ω₀ = 2π·fc; ζ = 1/(1·Qc). Para ζ < 1 subamortecido (há overshoot); ζ ≥ 1 → 0.
    Always determinístico (fórmula fechada).
    """
    if qtc <= 0 or fc_hz <= 0:
        return DampingMetrics(damping_ratio=1.0, overshoot=0.0, settling_time_ms=0.0)
    zeta = 1.0 / (2.0 * qtc)
    omega0 = 2.0 * pi * fc_hz
    overshoot = exp(-pi * zeta / sqrt(1 - zeta**2)) if zeta < 1.0 else 0.0
    settle_s = 4.0 / (zeta * omega0) if zeta > 0 else float("inf")
    return DampingMetrics(
        damping_ratio=round(zeta, 4),
        overshoot=round(overshoot, 4),
        settling_time_ms=round(settle_s * 1000.0, 2),
    )


def f3_global_system(sub_f3: float, sat_f3: float, xover_hz: float) -> float:
    """F3 global aproximado do conjunto 2.1 (heurística determinística).

    Abaixo do crossover o subwoofer domina; sustentação útil até o min(sub_f3, xover).
    `Confidence` baixa (heurística de integração), não lei física.
    """
    if sub_f3 <= 0:
        return round(sat_f3, 1)
    low = min(sub_f3, xover_hz)
    return round(low, 1)