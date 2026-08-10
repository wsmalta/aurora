"""Camada de compatibilidade / fachada de cálculo acústico.

Refatorado: a lógica numérica foi movida para `acoustic/calculations.py` (Camada 1
do plano). Este módulo mantém a API legada (DRIVERS, SealedBoxResult, sealed_box,
frequency_response, system_summary) e o lazy-load do banco de drivers JSON, de modo
que consumidores existentes (`aurora.py`, `gui.py`, `report/`, testes) continuem
funcionando sem alteração.
"""

from __future__ import annotations

# Re-export da Camada 1 (fórmulas puras). Mantém compatibilidade de símbolos.
from acoustic.calculations import (
    DriverTS,
    EnclosureResult as SealedBoxResult,
    sealed_box,
    frequency_response,
    classify_alignment,
    effective_volume_with_fiber,
    fiber_nominal_pct,
    spl_max_at,
    spl_excursion_at,
    damping_metrics,
    f3_global_system,
    FIBER_NOMINAL,
)

__all__ = [
    "DriverTS",
    "SealedBoxResult",
    "sealed_box",
    "frequency_response",
    "system_summary",
    "DRIVERS",
    "net_driver_volume_liters",
    "classify_alignment",
    "effective_volume_with_fiber",
    "fiber_nominal_pct",
    "spl_max_at",
    "spl_excursion_at",
    "damping_metrics",
    "f3_global_system",
    "FIBER_NOMINAL",
]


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


def net_driver_volume_liters(spec) -> float:
    """Volume líquido que cada driver efetivamente carrega (por câmara no subwoofer).

    Fonte canônica de Vb para TODAS as análises acústicas dos documentos,
    alinhada ao Goal-Driven Design Loop e ao Dossiê Consolidado
    (design.json usa 12.53 L no satélite e 29.29 L por câmara no subwoofer).
    Para o subwoofer dual retorna o volume POR CÂMARA (líquido), nunca o
    total das duas câmaras — cada driver enxerga apenas a própria câmara.
    """
    for attr in (
        "net_chamber_volume_liters",
        "net_internal_volume_liters",
        "internal_volume_liters_per_chamber",
        "chamber_volume_liters",
        "internal_volume_liters",
    ):
        v = getattr(spec, attr, 0.0) or 0.0
        if v > 0:
            return float(v)
    return 0.0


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
        f"  Válido:        {'Sim' if r.is_valid else 'Não — Qtc fora da faixa 0.5-1.7'}",
    ]

    # Target ranges
    if 0.6 <= r.qtc <= 0.8:
        lines.append("  Qualidade:     Ótimo (Qtc próximo de 0.707)")
    elif 0.5 <= r.qtc < 0.6:
        lines.append("  Qualidade:     Aceitável (levemente subamortecido)")
    elif 0.8 < r.qtc <= 1.0:
        lines.append("  Qualidade:     Aceitável (levemente sobreamortecido)")
    elif 1.0 < r.qtc <= 1.7:
        lines.append("  Qualidade:     Otimizado para Home Theater (Qtc elevado, forte impacto)")
    else:
        lines.append("  Qualidade:     Fora da faixa ideal")

    return "\n".join(lines)


# Load JSON driver database into DRIVERS
_ensure_json_drivers()