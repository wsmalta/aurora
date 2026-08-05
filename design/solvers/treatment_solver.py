"""TreatmentSolver — manta/fibra + volume efetivo por gabinete (Fase 3.1, PLANO v6).

Envolve ``acoustic.calculations.fiber_nominal_pct`` e
``effective_volume_with_fiber``. A densidade de fibra vem do perfil
(``advanced_engineering[<cab>].lining_material`` → ``fiber_nominal_pct``).

Escreve em ``candidate.treatment[cab_type] = {lining_*, fill_pct, volume_effective_liters}``.
"""
from __future__ import annotations

from design.solvers._base import Solver
from design.solvers._common import net_volume_liters, profile_of
from design.types import DesignCandidate

DEFAULT_LINING = "Manta de Poliéster 40 mm"

# Mapa determinístico material -> densidade (chaves de fiber_nominal_pct).
_DENSITY_BY_MATERIAL: dict[str, str] = {
    "manta de poliéster 40 mm": "media",
    "lã de rocha": "alta",
    "lã de vidro": "alta",
    "espuma": "leve",
    "feltro": "media",
}


def _density(material: str) -> str:
    m = (material or "").strip().lower()
    for key, density in _DENSITY_BY_MATERIAL.items():
        if key in m:
            return density
    return "media"


class TreatmentSolver(Solver):
    id: str = "treatment"

    def solve(self, candidate: DesignCandidate) -> DesignCandidate:
        profile = profile_of(candidate)
        ae = {}
        if profile is not None:
            ae = getattr(profile, "advanced_engineering", None) or {}
        for cab_type, spec in candidate.specs.items():
            cfg = ae.get(cab_type, None) or {}
            lining_enabled = bool(cfg.get("lining_enabled", True))
            material = cfg.get("lining_material", DEFAULT_LINING) or DEFAULT_LINING
            fill_pct = 0.0
            if lining_enabled:
                from acoustic.calculations import fiber_nominal_pct

                fill_pct = float(fiber_nominal_pct(_density(material)))
            # Fase 3.2: override do Optimization (ação "absorption") — meta física
            # de fibra, clampada no teto determinístico do TargetBuilder.
            req = candidate.request
            if req is not None and getattr(req, "fill_pct", None) is not None:
                fill_pct = float(req.fill_pct)
                lining_enabled = fill_pct > 0.0
            vb = candidate.volume_liters.get(cab_type) or net_volume_liters(spec, cab_type)
            candidate.treatment[cab_type] = {
                "lining_material": material,
                "lining_enabled": lining_enabled,
                "fill_pct": round(fill_pct, 4),
                "volume_effective_liters": round(float(vb) * (1.0 + fill_pct), 2),
            }
        return candidate


__all__ = ["TreatmentSolver"]
