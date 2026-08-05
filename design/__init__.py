"""Goal-Driven Design Loop (AuroraCAD/design).

Fases A/B do PLANO_GOAL_DESIGN_LOOP v3 + Fase 3.1 (v6) — tipos centrais,
DesignRules (só regras já existentes), derivação de estado (VariableState),
pipeline de solvers em uma passada, Synthesis Engine e o loop Optimization
por objetivos físicos.

- ``types``    → VariableState, DesignConstraints, DesignCandidate, SuggestedAction,
                 SynthesisRequest, OptimizationDecision, IterationRecord,
                 DesignLoopResult.
- ``rules``    → DesignRules (registry determinístico), RuleViolation, DEFAULT_RULES.
- ``freedom``  → FreedomState, derive_freedom, can_mutate (AUTO/USER_DEFINED/LOCKED).
- ``solvers``  → API pura da 2.x (legacy) + pipeline 3.1 por-solver:
                 DriverSolver → VolumeSolver → GeometrySolver → StructuralSolver →
                 TreatmentSolver → CrossoverSolver → EvaluationSolver → ValidationSolver
                 (``PIPELINE``/``build_pipeline``).
- ``synthesis``→ SynthesisEngine.run(request) → DesignCandidate (Fast Evaluation).
- ``optimization`` → OptimizationEngine (loop frozen/free hill climbing por objetivos
                 físicos; nunca gera artefatos).
- ``report``   → Synthesis + Optimization Report (texto/estrutura p/ CLI/GUI/PDF).
"""
from design.types import (
    VariableState,
    DesignConstraints,
    DesignCandidate,
    SuggestedAction,
    SynthesisRequest,
    OptimizationDecision,
    IterationRecord,
    DesignLoopResult,
)
from design.rules import (
    DesignRule,
    RuleViolation,
    DesignRules,
    DEFAULT_RULES,
    MIN_PANEL_MM,
)
from design.freedom import (
    FreedomState,
    derive_freedom,
    can_mutate,
    STRUCTURAL_VARS,
)
from design.solvers import (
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
from design.synthesis import SynthesisEngine
from design.optimization import OptimizationEngine
from design.target_builder import TargetBuilder
from design.report import synthesis_report, optimization_report, render_optimization_text

__all__ = [
    # types
    "VariableState",
    "DesignConstraints",
    "DesignCandidate",
    "SuggestedAction",
    "SynthesisRequest",
    "OptimizationDecision",
    "IterationRecord",
    "DesignLoopResult",
    # rules
    "DesignRule",
    "RuleViolation",
    "DesignRules",
    "DEFAULT_RULES",
    "MIN_PANEL_MM",
    # freedom
    "FreedomState",
    "derive_freedom",
    "can_mutate",
    "STRUCTURAL_VARS",
    # solvers
    "resolve_driver",
    "acoustic_target",
    "volume_verifier",
    "prescribed_braces",
    "design_crossover",
    "geometry_validation",
    "free_variable_map",
    "mutate_capable",
    "synthesize_cabinet",
    # synthesis / optimization / report
    "SynthesisEngine",
    "OptimizationEngine",
    "TargetBuilder",
    "synthesis_report",
    "optimization_report",
    "render_optimization_text",
]