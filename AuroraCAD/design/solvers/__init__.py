"""Package ``design/solvers`` — solvers do Goal-Driven Design Loop (Fase 3.1, PLANO v6).

Refatoração da sessão 115: o antigo módulo ``design/solvers.py`` virou um package,
com um arquivo por solver e uma ordem explícita de pipeline:

- ``legacy``           → API de funções puras da 2.x (intocada, re-exportada).
- ``_pipeline``        → a ordem dos solvers (lista determinística ``PIPELINE``).
- ``driver_solver``    → resolve o DriverTS de cada posição (fixo ou automático).
- ``volume_solver``    → alvo de volume/acústica (Qtc/Fc/F3) por gabinete.
- ``geometry_solver``  → geometria (dimensões) a partir dos alvos físicos.
- ``structural_solver``→ travessas prescritas (Structural Prescriber).
- ``treatment_solver`` → manta/fibra + volume efetivo.
- ``crossover_solver`` → crossover passivo (primeira classe).
- ``evaluation_solver``→ EngineeringVerdict (nível 2) via report_builder.
- ``validation_solver``→ validação geométrica (nível 1) por gabinete.

**Fast Evaluation:** nenhum solver importa desenhos/PDF/DXF/BOM/STEP/STL.
"""
from __future__ import annotations

from design.solvers.legacy import (
    resolve_driver,
    acoustic_target,
    volume_verifier,
    prescribed_braces,
    design_crossover,
    geometry_validation,
    free_variable_map,
    mutate_capable,
    synthesize_cabinet,
)

from design.solvers._pipeline import Solver, PIPELINE, build_pipeline
from design.solvers.driver_solver import DriverSolver
from design.solvers.volume_solver import VolumeSolver
from design.solvers.geometry_solver import GeometrySolver
from design.solvers.structural_solver import StructuralSolver
from design.solvers.treatment_solver import TreatmentSolver
from design.solvers.crossover_solver import CrossoverSolver
from design.solvers.evaluation_solver import EvaluationSolver
from design.solvers.validation_solver import ValidationSolver

__all__ = [
    # legacy (2.x)
    "resolve_driver",
    "acoustic_target",
    "volume_verifier",
    "prescribed_braces",
    "design_crossover",
    "geometry_validation",
    "free_variable_map",
    "mutate_capable",
    "synthesize_cabinet",
    # pipeline 3.1
    "Solver",
    "PIPELINE",
    "build_pipeline",
    "DriverSolver",
    "VolumeSolver",
    "GeometrySolver",
    "StructuralSolver",
    "TreatmentSolver",
    "CrossoverSolver",
    "EvaluationSolver",
    "ValidationSolver",
]
