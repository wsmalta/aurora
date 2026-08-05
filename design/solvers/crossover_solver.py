"""CrossoverSolver — crossover passivo de primeira classe (Fase 3.1, PLANO v6).

Envolve ``acoustic.crossover.design_crossover`` usando os parâmetros do perfil
(``profile.crossover.passive_hz/order``) e a impedância do driver.

Escreve em ``candidate.crossover[cab_type] = {design, fc_hz, ...}``.
"""
from __future__ import annotations

from design.solvers._base import Solver
from design.solvers._common import driver_impedance, profile_of
from design.types import DesignCandidate


class CrossoverSolver(Solver):
    id: str = "crossover"

    def solve(self, candidate: DesignCandidate) -> DesignCandidate:
        from acoustic.crossover import design_crossover

        profile = profile_of(candidate)
        cc = None
        if profile is not None:
            cc = getattr(profile, "crossover", None)
        passive_hz = float(getattr(cc, "passive_hz", None) or 2500.0)
        order = int(getattr(cc, "order", None) or 2)
        for cab_type, spec in candidate.specs.items():
            driver = candidate.drivers.get(cab_type)
            impedance = driver_impedance(driver)
            baffle = float(getattr(spec, "width", None) or 200.0)
            try:
                design = design_crossover(
                    fc_hz=passive_hz,
                    impedance=impedance,
                    order=order,
                    baffle_width_mm=baffle,
                )
            except Exception:
                design = None
            if design is None:
                continue
            candidate.crossover[cab_type] = {
                "design": design,
                "fc_hz": float(getattr(design, "fc", passive_hz)),
                "impedance_ohm": impedance,
                "order": order,
                "lp_inductor_mh": getattr(design, "lp_inductor_mH", None),
                "lp_capacitor_uf": getattr(design, "lp_capacitor_uF", None),
                "hp_capacitor_uf": getattr(design, "hp_capacitor_uF", None),
                "hp_inductor_mh": getattr(design, "hp_inductor_mH", None),
            }
        return candidate


__all__ = ["CrossoverSolver"]
