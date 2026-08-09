"""SynthesisEngine (v6 / Fase 3.1) — a camada de SÍNTESE do Goal-Driven Design Loop.

Roteiro do PLANO_GOAL_DESIGN_LOOP v5->v6 (prioridade 1 do 3.x):

  DriverSolver -> VolumeSolver -> GeometrySolver -> StructuralSolver ->
  TreatmentSolver -> CrossoverSolver -> EvaluationSolver -> ValidationSolver

- Synthesis **gera**, nunca julga. Cada solver do pipeline recebe o mesmo
  ``DesignCandidate``, muta seus campos e devolve o candidato atualizado.
- **Fast Evaluation**: o engine constrói specs e calcula acústica/estrutural/
  crossover/tratamento/validação. NUNCA gera desenhos/PDF/DXF/BOM/STEP/STL —
  esses artefatos rodam apenas após a convergência, no pipeline normal.
- ``run()`` executa o pipeline **uma única vez** (sem loop); a iteração por
  metas físicas fica no OptimizationEngine (Fase 3.2).
- ``evaluate()`` devolve o ``EvaluationReport`` já computado pelo
  EvaluationSolver (ou recalcula via ``build_evaluation_report`` se ausente).
"""

from __future__ import annotations

from typing import Any, Optional

from config.builders import resolve_topology
from design.solvers import PIPELINE
from design.solvers._common import select_spec
from design.types import DesignCandidate, SynthesisRequest


class SynthesisEngine:
    """Constrói candidatos (sistema completo) por Fast Evaluation, em uma passada.

    Uso:
        engine = SynthesisEngine(profile)
        cand = engine.run(request)          # -> DesignCandidate (todas as posições)
        report = engine.evaluate(cand)      # -> EvaluationReport (EngineeringVerdict)
    """

    def __init__(self, profile: Any) -> None:
        self.profile = profile

    # ── construção do candidato (Fast Evaluation, sem artefatos) ─────────
    def run(self, request: Optional[SynthesisRequest] = None) -> DesignCandidate:
        _, resolved = resolve_topology(self.profile)
        cab_types = list(dict.fromkeys(rp.cab_type for rp in resolved))
        targets = cab_types if request is None or not request.cab_type else [request.cab_type]

        specs: dict[str, Any] = {}
        deriving: list[str] = []
        for ct in targets:
            rp = next((r for r in resolved if r.cab_type == ct), None)
            if rp is None:
                continue
            spec = select_spec(rp, ct)
            if spec is None:
                continue
            specs[ct] = spec
            if request is not None:
                deriving.extend(request.deriving)

        candidate = DesignCandidate(
            profile=self.profile,
            candidate_id=id(self),
            request=request,
            specs=specs,
            deriving=list(dict.fromkeys(deriving)),
        )

        for solver in PIPELINE:
            candidate = solver.solve(candidate)
        return candidate

    # ── avaliação (nível 2 de validação + scores) ────────────────────────
    def evaluate(self, candidate: DesignCandidate, **report_kwargs: Any):
        """Devolve o ``EvaluationReport`` do candidato.

        O EvaluationSolver já computou e persistiu em ``candidate.evaluation``.
        Fallback: monta na hora via ``build_evaluation_report`` (compatibilidade
        com a 2.x quando o pipeline não rodou por completo).
        """
        if candidate.evaluation is not None and not report_kwargs:
            return candidate.evaluation
        from acoustic.report_builder import build_evaluation_report

        from design.solvers.evaluation_solver import EvaluationSolver

        positions = EvaluationSolver()._eval_positions(candidate)
        goal = getattr(self.profile, "goal", None) or "general"
        return build_evaluation_report(positions, goal=goal, **report_kwargs)


__all__ = ["SynthesisEngine"]
