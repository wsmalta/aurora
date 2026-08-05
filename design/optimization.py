"""OptimizationEngine — a camada de OTIMIZAÇÃO do Goal-Driven Design Loop (Fase B + 3.2).

Revisão v4 do plano (PLANO_GOAL_DESIGN_LOOP §2.2/§6/§10, pontos 3/4/6/7) + Fase 3.2:

- **Optimization conhece o OBJETIVO FÍSICO, não a geometria.** A Evaluation emite
  metas físicas (ex.: "volume +8%", "Qtc alvo"), nunca milímetros (ponto 4). O
  Optimization resolve a meta *dentro do envelope* das variáveis livres
  (``VariableState.AUTO``) via ``can_mutate``; o ``TargetBuilder`` (3.2) converte
  a ação em ``SynthesisRequest`` concreto e o GeometrySolver converte físico→
  geometria (3.2).
- **Hill climbing simples (ponto 3) + UMA mutação por iteração (3.2):** itera
  {sintetizar -> avaliar -> decidir -> aplicar UMA meta física}; a mutação é
  aceita/revertida pela melhoria REAL do score. Neighborhood search fica p/ 3.x.
- **Fast Evaluation** (ponto 6): em cada iteração roda apenas synthesis+evaluation
  (sem desenhos). A geração de artefatos ocorre UMA vez após convergência.
- **Dois níveis de validação** (ponto 7): GeometryValidation (candidato é aceito no
  histórico) e EngineeringVerdict (o projeto é bom → critério de convergência).
- **Convergência** (§10): gates obrigatórios (verdict APROVADO + mínimos por
  disciplina) e ``overall`` somando como *sinal auxiliar* de stall (Δ <= 0).

Determinístico e reproduzível; não gera artefatos.
"""

from __future__ import annotations

from typing import Any, Callable, Optional

from design.freedom import derive_freedom, can_mutate, STRUCTURAL_VARS
from design.synthesis import SynthesisEngine
from design.target_builder import TargetBuilder
from design.types import (
    DesignCandidate,
    DesignLoopResult,
    IterationRecord,
    OptimizationDecision,
    SuggestedAction,
    SynthesisRequest,
    VariableState,
)

# Metas físicas críveis: nunca milímetros (ponto 4).
_PHYSICAL_ACTIONS = (
    "volume_target",      # volume/caixa
    "qtc_target",         # fator de qualidade
    "structural_min",     # reforço estrutural
    "panel_min",          # espessura de parede
)


def _physical_target(var: str) -> str:
    return {
        "depth": "volume_target",
        "height": "volume_target",
        "width": "volume_target",
        "brace": "structural_min",
        "panel": "panel_min",
        "driver": "qtc_target",
        "manta": "absorption",
    }.get(var, "qtc_target")


class OptimizationEngine:
    """Roda o loop objetivo-físico até a convergência (frozen = só avalia).

    Parâmetros:
        profile:  ProjectProfile (contém ``design.mode`` frozen|free, constraints...)
        engine:   SynthesisEngine opcional (default cria a partir do profile).
        max_iterations: teto de iterações (de profile.design, padrão 20).
        stall_limit:    iterações sem melhoria de ``overall`` para declarar stall.
        verdict_pass:   callable(report) -> bool, critério de "APROVADO".
    """

    def __init__(
        self,
        profile: Any,
        engine: Optional[SynthesisEngine] = None,
        max_iterations: Optional[int] = None,
        stall_limit: int = 5,
        verdict_pass: Optional[Callable[[Any], bool]] = None,
    ) -> None:
        self.profile = profile
        self.engine = engine or SynthesisEngine(profile)
        dc = getattr(profile, "design", None)
        self.max_iterations = max_iterations or getattr(dc, "max_iterations", 20) or 20
        self.stall_limit = stall_limit or getattr(dc, "stall_limit", 5) or 5
        self.mode = getattr(dc, "mode", "frozen") or "frozen"
        self._verdict_pass = verdict_pass or _default_verdict_pass

    # ── utilidades ───────────────────────────────────────────────────────
    def _freedom(self):
        return derive_freedom(self.profile)

    def _mutable(self, cab_type: str) -> list[str]:
        freedom = self._freedom()
        return [v for v in STRUCTURAL_VARS if can_mutate(freedom, cab_type, v)]

    # ── decisão por meta física ──────────────────────────────────────────
    def _decide_actions(self, report) -> list[SuggestedAction]:
        """Traduz o veredito/bloqueadores em AÇÕES FÍSICAS (nunca milímetros)."""
        out: list[SuggestedAction] = []
        verdict = getattr(report, "verdict", None)
        if verdict is None:
            return out

        # Bloqueadores reais do EngineeringVerdict (disciplina crítica < limiar).
        blockers = getattr(verdict, "blockers", []) or []
        for b in blockers:
            cid = getattr(b, "id", None) or (getattr(b, "component", None) if hasattr(b, "component") else "") or str(b)
            act = {
                "acoustic": ("qtc_target", "qtc"),
                "structural": ("structural_min", "structural"),
                "manufacturing": ("panel_min", "panel"),
                "electrical": ("qtc_target", "qtc"),
                "cost": ("volume_target", "volume"),
            }.get(cid)
            if act:
                out.append(SuggestedAction(var=act[1], delta="melhorar " + cid, target=act[0], priority=1))

        # Sem bloqueadores: tendências suaves nas disciplinas com menor score.
        overall = getattr(report, "overall", None)
        comps = getattr(overall, "components", []) if overall else []
        if not out and comps:
            worst = min(comps, key=lambda c: c.score)
            cid = getattr(worst, "id", "")
            act = {
                "acoustic": ("qtc_target", "qtc"),
                "structural": ("structural_min", "structural"),
                "manufacturing": ("panel_min", "panel"),
            }.get(cid)
            if act:
                out.append(SuggestedAction(var=act[1], delta=f"elevar {cid}", target=act[0], priority=2))
        return out

    def _score_overall(self, report) -> float:
        overall = getattr(report, "overall", None)
        return float(getattr(overall, "value", 0.0) or 0.0)

    # ── loop principal ───────────────────────────────────────────────────
    def optimize(self, cab_type: str = "") -> DesignLoopResult:
        """Roda o loop. frozen = só avalia; free = hill climbing 3.2 (uma mutação/iteração)."""
        history: list[IterationRecord] = []
        converged = False
        reason = ""

        # Candidato inicial (Fast Evaluation, sem artefatos).
        request = SynthesisRequest(
            goal=getattr(self.profile, "goal", None) or "general",
            cab_type=cab_type,
            driver="",
            profile=self.profile,
        )
        candidate = self.engine.run(request)
        report = self.engine.evaluate(candidate)

        # modo frozen: só avalia (nunca muta).
        if self.mode == "frozen" or not self._mutable(cab_type or _first_cab(candidate)):
            history.append(IterationRecord(seq=1, candidate=candidate,
                                           scores=_overall_by_component(report),
                                           verdict=_verdict_status(report),
                                           accepted=True))
            reason = "frozen" if self.mode == "frozen" else "locked"
            return DesignLoopResult(mode=self.mode, final=candidate, history=history,
                                    converged=False, reason=reason, best_so_far=candidate)

        # hill climbing 3.2 por meta física (ponto 3/4/6 do plano): o TargetBuilder
        # converte a ação em request concreto; a mutação é aceita/revertida pela
        # melhoria REAL do score (físico → geometria só no GeometrySolver).
        builder = TargetBuilder(self.profile)
        current = candidate
        current_report = report
        current_request = request
        best, best_score = candidate, self._score_overall(report)
        stall_iters = 0
        history.append(IterationRecord(seq=1, candidate=current,
                                       scores=_overall_by_component(current_report),
                                       verdict=_verdict_status(current_report),
                                       accepted=True))

        for it in range(2, self.max_iterations + 2):
            # Convergência por GATES (EngineeringVerdict + mínimos) em vez de média.
            if self._verdict_pass(current_report):
                converged, reason = True, "converged"
                break
            if stall_iters >= self.stall_limit:
                converged, reason = True, "stall"
                break

            actions = self._decide_actions(current_report)
            target_cab = cab_type or _first_cab(current)
            target_action = actions[0] if actions else None
            if target_action is None:
                converged, reason = True, "no_actions"
                break
            if not self._mutable(target_cab) or not builder.feasible(target_action):
                converged, reason = True, "locked"
                break

            # UMA mutação física por iteração, acumulada no request (Fase 3.2).
            mut_request = builder.apply(current_request, target_action, current, cab_type=target_cab)
            if mut_request is current_request or mut_request == current_request:
                converged, reason = True, "no_mutation"
                break

            proposed = self.engine.run(mut_request)
            proposed_report = self.engine.evaluate(proposed)
            proposed_score = self._score_overall(proposed_report)
            accepted = proposed_score > self._score_overall(current_report)

            history.append(IterationRecord(seq=it, candidate=proposed,
                                           scores=_overall_by_component(proposed_report),
                                           verdict=_verdict_status(proposed_report),
                                           accepted=accepted))
            if accepted:
                current, current_report, current_request = proposed, proposed_report, mut_request
                if proposed_score > best_score:
                    best, best_score = proposed, proposed_score
                stall_iters = 0
            else:
                stall_iters += 1
        else:
            reason = "max_iterations"

        return DesignLoopResult(mode=self.mode, final=current, history=history,
                                converged=converged, reason=reason, best_so_far=best or current)


def _default_verdict_pass(report) -> bool:
    verdict = getattr(report, "verdict", None)
    return bool(verdict is not None and getattr(verdict, "status", verdict) in (None, "APROVADO", "approved", True))


def _verdict_status(report) -> str:
    verdict = getattr(report, "verdict", None)
    if verdict is None:
        return ""
    return str(getattr(verdict, "status", verdict))


def _overall_by_component(report) -> dict[str, float]:
    overall = getattr(report, "overall", None)
    out: dict[str, float] = {}
    for c in getattr(overall, "components", []) if overall else []:
        out[getattr(c, "id", "?")] = float(getattr(c, "score", 0.0) or 0.0)
    return out


def _first_cab(candidate: DesignCandidate) -> str:
    for key in ("satellite", "subwoofer", "center", "atmos"):
        if key in candidate.specs:
            return key
    return next(iter(candidate.specs), "satellite")


__all__ = ["OptimizationEngine", "_physical_target"]