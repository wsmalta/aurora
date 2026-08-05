"""Pipeline determinístico de síntese 3.1 (Fase 3.1, PLANO v6).

Ordem fixa (declarada no PLANO_GOAL_DESIGN_LOOP v6 §4):

    DriverSolver → VolumeSolver → GeometrySolver → StructuralSolver
    → TreatmentSolver → CrossoverSolver → EvaluationSolver → ValidationSolver

- ``PIPELINE``     — lista de instâncias prontas na ordem canônica.
- ``build_pipeline`` — reconstrói a lista (útil para testes/report sem estado global).

Um único ``DesignCandidate`` trafega pelo pipeline; cada solver lê o que os
anteriores produziram (``candidate.specs``, ``.drivers``, ``.acoustic``, ...).
"""
from __future__ import annotations

from typing import Optional

from design.solvers._base import Solver
from design.solvers.driver_solver import DriverSolver
from design.solvers.volume_solver import VolumeSolver
from design.solvers.geometry_solver import GeometrySolver
from design.solvers.structural_solver import StructuralSolver
from design.solvers.treatment_solver import TreatmentSolver
from design.solvers.crossover_solver import CrossoverSolver
from design.solvers.evaluation_solver import EvaluationSolver
from design.solvers.validation_solver import ValidationSolver


PIPELINE: list[Solver] = [
    DriverSolver(),
    VolumeSolver(),
    GeometrySolver(),
    StructuralSolver(),
    TreatmentSolver(),
    CrossoverSolver(),
    EvaluationSolver(),
    ValidationSolver(),
]


def build_pipeline() -> list[Solver]:
    """Retorna uma cópia limpa da ordem canônica do pipeline."""
    return [type(s)() for s in PIPELINE]


def pipeline_ids() -> list[str]:
    """IDs na ordem canônica (rastreio/report)."""
    return [s.id for s in PIPELINE]


__all__ = ["Solver", "PIPELINE", "build_pipeline", "pipeline_ids"]
