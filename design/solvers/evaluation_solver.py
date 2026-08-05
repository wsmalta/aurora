"""EvaluationSolver — EngineeringVerdict (nível 2) por candidato (Fase 3.1, PLANO v6).

Monta o ``eval_positions`` no formato de ``build_evaluation_report`` a partir do
que os solvers anteriores produziram e armazena o relatório em
``candidate.evaluation`` (é o que o Optimization usa para decidir/convergir).

**Fast Evaluation:** nenhum artefato de desenho/PDF/DXF/BOM/STEP é gerado aqui.
"""
from __future__ import annotations

from design.solvers._base import Solver
from design.solvers._common import profile_of
from design.types import DesignCandidate

_CAB_CLS = {}


def _cab_class(cab_type: str):
    from models.atmos import AtmosCabinet
    from models.center import CenterCabinet
    from models.satellite import SatelliteCabinet
    from models.subwoofer import SubwooferCabinet

    return {
        "satellite": SatelliteCabinet,
        "subwoofer": SubwooferCabinet,
        "center": CenterCabinet,
        "atmos": AtmosCabinet,
    }.get(cab_type, SatelliteCabinet)


def _panel_and_weight(spec, cab_type: str) -> tuple[int, float]:
    try:
        cab = _cab_class(cab_type)(spec=spec)
        panel_count = len(getattr(cab, "panels", []))
        weight_kg = cab.estimate_weight_kg()
        return panel_count, weight_kg
    except Exception:
        return 6, 0.0


class EvaluationSolver(Solver):
    id: str = "evaluation"

    def solve(self, candidate: DesignCandidate) -> DesignCandidate:
        profile = profile_of(candidate)
        eval_positions = self._eval_positions(candidate)
        if not eval_positions:
            return candidate
        from acoustic.report_builder import build_evaluation_report

        goal = None
        if profile is not None:
            goal = getattr(profile, "goal", None)
        if not goal:
            goal = "general"
        candidate.evaluation = build_evaluation_report(eval_positions, goal=goal)
        return candidate

    def _eval_positions(self, candidate: DesignCandidate) -> list[dict]:
        from acoustic.calculations import sealed_box
        from structural.advisor import analyze_cabinet_structure

        profile = profile_of(candidate)
        amp_w = 220.0
        if profile is not None:
            amp_w = getattr(getattr(profile, "electronics", None), "amp_power_w", 220.0) or 220.0

        from config.builders import resolve_topology

        try:
            _, resolved = resolve_topology(profile)
        except Exception:
            resolved = []

        eval_positions = []
        for cab_type, spec in candidate.specs.items():
            driver = candidate.drivers.get(cab_type)
            if driver is None:
                continue
            rp = next((r for r in resolved if getattr(r, "cab_type", None) == cab_type), None)
            position_name = getattr(rp.position, "name", cab_type) if rp is not None else cab_type
            sr = analyze_cabinet_structure(spec, cab_type)
            panel_count, weight_kg = _panel_and_weight(spec, cab_type)
            vb = candidate.acoustic.get(cab_type, {}).get("volume_liters") or candidate.volume_liters.get(cab_type) or 0.0
            box = sealed_box(driver, vb)
            brace = candidate.braces.get(cab_type, {})
            has_brace = bool(
                brace.get("prescribed_brace_quantity", 0) > 0
                and brace.get("prescribed_brace_type", "none") != "none"
            )
            eval_positions.append({
                "box": box,
                "position": position_name,
                "cab_type": cab_type,
                "driver": getattr(driver, "name", None),
                "structural": sr,
                "panel_count": panel_count,
                "has_brace": has_brace,
                "weight_kg": weight_kg,
                "amp_power": amp_w,
                "est_cost": 0.0,
            })
        return eval_positions


__all__ = ["EvaluationSolver"]
