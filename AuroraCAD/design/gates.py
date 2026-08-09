"""Gates de convergência do Goal-Driven Design Loop (3.x, PLANO §10).

O plano define convergência por **gates obrigatórios**, não por média:

    1) Verdict == APROVADO (sem blockers).
    2) Mínimos por disciplina (thresholds por goal): ex. CCI>=85, Structural>=85,
       Manufacturing>=80, app>=80.
    3) max_iterations (default 20).
    4) stall (sem melhoria por N iterações).

Este módulo implementa o gate (1)+(2): dado um ``EvaluationReport`` e o goal,
retorna a lista de falhas (vazia = convergiu). Os thresholds são por-goal e podem
ser sobrescritos via ``profile.design.min_scores``. Determinístico e puro.
"""
from __future__ import annotations

from typing import Any, Optional

from acoustic.evaluation import get_goal_weights

# Thresholds base por disciplina (ausência de goal específico).
DEFAULT_MIN_SCORES: dict[str, float] = {
    "acoustic": 80.0,
    "structural": 80.0,
    "electrical": 65.0,
    "manufacturing": 75.0,
    "cost": 60.0,
}

# Ajustes por goal (mesma ordem de prioridade dos pesos: goals com ênfase em
# extensão/SPL relaxam acústica; goals críticos elevam fabricação).
GOAL_MIN_SCORES: dict[str, dict[str, float]] = {
    "hifi": dict(DEFAULT_MIN_SCORES),
    "home_theater": {"acoustic": 78.0, "structural": 80.0, "electrical": 65.0,
                     "manufacturing": 75.0, "cost": 55.0},
    "movies": {"acoustic": 76.0, "structural": 80.0, "electrical": 65.0,
               "manufacturing": 75.0, "cost": 55.0},
    "studio": {"acoustic": 85.0, "structural": 78.0, "electrical": 65.0,
               "manufacturing": 70.0, "cost": 60.0},
    "party": {"acoustic": 72.0, "structural": 80.0, "electrical": 65.0,
              "manufacturing": 75.0, "cost": 60.0},
    "outdoor": {"acoustic": 72.0, "structural": 80.0, "electrical": 65.0,
                "manufacturing": 75.0, "cost": 60.0},
    "electronic_music": {"acoustic": 76.0, "structural": 80.0, "electrical": 65.0,
                         "manufacturing": 75.0, "cost": 60.0},
    "rock": {"acoustic": 76.0, "structural": 80.0, "electrical": 65.0,
             "manufacturing": 75.0, "cost": 60.0},
    "general": dict(DEFAULT_MIN_SCORES),
    "custom": dict(DEFAULT_MIN_SCORES),
}

_GATE_COMPONENT_KEYS = {
    "acoustic": "acoustic",
    "structural": "structural",
    "electrical": "electrical",
    "manufacturing": "manufacturing",
    "cost": "cost",
}


def resolve_min_scores(goal: str | None = None,
                       min_scores: Optional[dict[str, float]] = None) -> dict[str, float]:
    """Thresholds efetivos: override explícito > goal > default.

    ``min_scores={}`` (dict vazio) desliga o gate de mínimos → apenas o verdict
    decide a convergência (modo legado).
    """
    if min_scores is not None:
        return dict(min_scores)
    key = (goal or "general") if isinstance(goal, str) else str(goal or "general")
    key = key.lower().replace(" ", "_")
    return dict(GOAL_MIN_SCORES.get(key, DEFAULT_MIN_SCORES))


def gate_failures(report: Any, goal: str | None = None,
                  min_scores: Optional[dict[str, float]] = None) -> list[str]:
    """Lista de falhas do gate (vazia = convergiu). Cada falha é legível.

    Gate 1 — ``EngineeringVerdict`` APROVADO.
    Gate 2 — todas as disciplinas >= mínimos por goal.
    """
    failures: list[str] = []

    verdict = getattr(report, "verdict", None)
    if verdict is not None:
        status = getattr(verdict, "status", None)
        if status not in (None, "APROVADO", "approved", True):
            failures.append(f"verdict: {status}")

    overall = getattr(report, "overall", None)
    if overall is None:
        failures.append("sem avaliação (overall ausente)")
        return failures

    scores = {getattr(c, "id", "?"): float(getattr(c, "score", 0.0) or 0.0)
              for c in getattr(overall, "components", [])}
    for cid, minv in resolve_min_scores(goal, min_scores).items():
        key = _GATE_COMPONENT_KEYS.get(cid, cid)
        got = scores.get(key)
        if got is None:
            continue
        if got < minv:
            failures.append(f"{key} {got:.0f} < {minv:.0f}")
    return failures


def convergence_gate(report: Any, goal: str | None = None,
                     min_scores: Optional[dict[str, float]] = None) -> bool:
    """True se o candidato satisfaz todos os gates (convergiu)."""
    return not gate_failures(report, goal=goal, min_scores=min_scores)


def discipline_weights(goal: str | None = None) -> dict[str, float]:
    """Prioridades por disciplina derivadas dos pesos do goal (p/ ordenar ações)."""
    weights = get_goal_weights(goal or "general")
    # weights são por critério acústico; mapeamos para as disciplinas do painel.
    mapped: dict[str, float] = {
        "acoustic": weights.get("response", 0.4),
        "structural": 0.25,
        "electrical": 0.15,
        "manufacturing": 0.20,
        "cost": 0.10,
    }
    return mapped


__all__ = [
    "DEFAULT_MIN_SCORES", "GOAL_MIN_SCORES", "resolve_min_scores",
    "gate_failures", "convergence_gate", "discipline_weights",
]
