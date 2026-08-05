"""ValidationSolver — validação geométrica (nível 1) por gabinete (Fase 3.1, PLANO v6).

Envolve ``design.rules.DEFAULT_RULES.check`` + ``core.validation.run_all``
(GeometryValidation). Acumula em ``candidate.violations``.
"""
from __future__ import annotations

from design.solvers._base import Solver
from design.solvers.legacy import geometry_validation
from design.types import DesignCandidate


class ValidationSolver(Solver):
    id: str = "validation"

    def solve(self, candidate: DesignCandidate) -> DesignCandidate:
        for cab_type, spec in candidate.specs.items():
            candidate.violations.extend(geometry_validation(spec, cab_type))
        return candidate


__all__ = ["ValidationSolver"]
