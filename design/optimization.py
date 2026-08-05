"""OptimizationEngine — a camada de OTIMIZAÇÃO do Goal-Driven Design Loop (Fase B + 3.2 + 3.x).

Revisão v4 do plano (PLANO_GOAL_DESIGN_LOOP §2.2/§6/§10, pontos 3/4/6/7) + Fase 3.2 + 3.x:

- **Optimization conhece o OBJETIVO FÍSICO, não a geometria.** A Evaluation emite
  metas físicas (ex.: "volume +8%", "Qtc alvo"), nunca milímetros (ponto 4). O
  Optimization resolve a meta *dentro do envelope* das variáveis livres
  (``VariableState.AUTO``) via ``can_mutate``; o ``TargetBuilder`` (3.2) converte
  a ação em ``SynthesisRequest`` concreto e o GeometrySolver converte físico→
  geometria (3.2).
- **Hill climbing simples (ponto 3) + UMA mutação por iteração (3.2):** itera
  {sintetizar -> avaliar -> decidir -> aplicar UMA meta física}; a mutação é
  aceita/revertida pela melhoria REAL do score. **Neighborhood search (3.x):**
  quando ``profile.design.neighborhood_enabled``, cada iteração avalia um
  conjunto de vizinhos (``TargetBuilder.neighbors`` — variações de intensidade,
  dimensão e múltiplas mutações simultâneas) e aceita o melhor.
- **Gates reais de convergência (3.x):** o default passa a exigir *verdict
  APROVADO* **e** mínimos por disciplina (``design.gates``), corrigindo a lacuna
  do ``_default_verdict_pass`` que só olhava o status.
- **Constraints (3.x):** o loop respeita ``ConstraintSet`` (FIXED/MIN/MAX/RANGE/
  TARGET) na mutabilidade, na viabilidade e no diagnóstico de **impossibilidade**
  ("Impossível. Motivos: ..." — stress test). Candidatos que violem constraints
  são descartados a menos que ``allow_constraint_violation``.
- **Fast Evaluation** (ponto 6): em cada iteração roda apenas synthesis+evaluation
  (sem desenhos). A geração de artefatos ocorre UMA vez após convergência.
- **Dois níveis de validação** (ponto 7): GeometryValidation (candidato é aceito no
  histórico) e EngineeringVerdict (o projeto é bom → critério de convergência).

Determinístico e reproduzível; não gera artefatos.
"""

from __future__ import annotations

from typing import Any, Callable, Optional

from design.constraints import ConstraintSet, derive_constraints
from design.freedom import derive_freedom, can_mutate, STRUCTURAL_VARS
from design.gates import gate_failures, resolve_min_scores
from design.intent import build_design_intent
from design.solvers._common import net_volume_liters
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
    "driver_selection",   # 3.x: troca de driver (driver_auto)
)

# Mapa disciplina → (target físico, var física) — usado por _decide_actions.
_DISCIPLINE_ACTIONS = {
    "acoustic": ("volume_target", "volume"),
    "structural": ("structural_min", "brace"),
    "manufacturing": ("panel_min", "panel"),
    "electrical": ("qtc_target", "qtc"),
    "cost": ("volume_target", "volume"),
}


def _physical_target(var: str) -> str:
    return {
        "depth": "volume_target",
        "height": "volume_target",
        "width": "volume_target",
        "brace": "structural_min",
        "panel": "panel_min",
        "driver": "driver_selection",
        "manta": "absorption",
    }.get(var, "qtc_target")


class OptimizationEngine:
    """Roda o loop objetivo-físico até a convergência (frozen = só avalia).

    Parâmetros:
        profile:   ProjectProfile (contém ``design.mode`` frozen|free, constraints...).
        engine:    SynthesisEngine opcional (default cria a partir do profile).
        max_iterations: teto de iterações (de profile.design, padrão 20).
        stall_limit:    iterações sem melhoria de ``overall`` para declarar stall.
        verdict_pass:   callable(report) -> bool, critério de "APROVADO". Default:
                        gates reais (verdict + mínimos por disciplina).
        min_scores:     override explícito dos mínimos por disciplina (dict).
        constraints:    ``ConstraintSet`` explícito (default: derivado do perfil).
        intent:         ``DesignIntent`` explícito (default: derivado do perfil).
    """

    def __init__(
        self,
        profile: Any,
        engine: Optional[SynthesisEngine] = None,
        max_iterations: Optional[int] = None,
        stall_limit: int = 5,
        verdict_pass: Optional[Callable[[Any], bool]] = None,
        min_scores: Optional[dict[str, float]] = None,
        constraints: Optional[ConstraintSet] = None,
        intent: Any = None,
        neighborhood_enabled: Optional[bool] = None,
        neighborhood_size: Optional[int] = None,
        mutations_max: Optional[int] = None,
    ) -> None:
        self.profile = profile
        self.engine = engine or SynthesisEngine(profile)
        dc = getattr(profile, "design", None)
        self.max_iterations = max_iterations or getattr(dc, "max_iterations", 20) or 20
        self.stall_limit = stall_limit or getattr(dc, "stall_limit", 5) or 5
        self.mode = getattr(dc, "mode", "frozen") or "frozen"
        # {} explícito desliga o gate de mínimos (legado); None deriva do goal.
        self._min_scores = min_scores if min_scores is not None else (getattr(dc, "min_scores", None) or None)
        self._goal = getattr(profile, "goal", None) or "general"
        self._intent = intent if intent is not None else build_design_intent(profile)
        # 3.x: o DesignIntent é o contrato GUI→loop; as constraints do intent
        # (derivadas do perfil OU override da GUI) são a fonte do engine.
        self._constraints = constraints if constraints is not None else (
            getattr(self._intent, "constraints", None) or derive_constraints(profile))
        self._verdict_pass = verdict_pass or self._default_gate
        self._driver_rank: dict[str, list[str]] = {}  # 3.x: escada de drivers por caixa
        # 3.x: neighborhood search (múltiplas mutações simultâneas por iteração).
        self._neighborhood_enabled = (getattr(dc, "neighborhood_enabled", False)
                                      if neighborhood_enabled is None else bool(neighborhood_enabled))
        self._neighborhood_size = (int(getattr(dc, "neighborhood_size", 4) or 4)
                                   if neighborhood_size is None else max(1, int(neighborhood_size)))
        self._mutations_max = (int(getattr(dc, "mutations_max", 2) or 2)
                               if mutations_max is None else max(1, int(mutations_max)))

    # ── gates de convergência (3.x) ──────────────────────────────────────
    def _default_gate(self, report) -> bool:
        return not gate_failures(report, goal=self._goal, min_scores=self._min_scores)

    def _gate_failures(self, report) -> list[str]:
        return gate_failures(report, goal=self._goal, min_scores=self._min_scores)

    # ── utilidades ───────────────────────────────────────────────────────
    def _freedom(self):
        return derive_freedom(self.profile, self._constraints,
                              allow_driver_mutation=(self._intent.driver_policy == "auto"))

    def _mutable(self, cab_type: str) -> list[str]:
        freedom = self._freedom()
        return [v for v in STRUCTURAL_VARS if can_mutate(freedom, cab_type, v)]

    def _var_mutable(self, cab_type: str, var: str) -> bool:
        """A variável física ``var`` (volume/brace/panel/qtc/driver) é mutável?"""
        mutable = set(self._mutable(cab_type))
        if var in mutable:
            return True
        if var in ("volume", "qtc"):
            return bool({"width", "height", "depth"} & mutable)
        return False

    def _constraints_violated(self, candidate: DesignCandidate, cab_type: str) -> list[str]:
        """Violações de constraints da caixa candidata (dims/painel em mm)."""
        cs = self._constraints
        if not cs:
            return []
        spec = candidate.specs.get(cab_type)
        if spec is None:
            return []
        values = {d: float(getattr(spec, d, 0.0) or 0.0) for d in ("width", "height", "depth")}
        panel = getattr(spec, "panel", None)
        if panel:
            values["panel"] = float(panel)
        return cs.check_cab(cab_type, values)

    # ── 3.x: neighborhood search (múltiplas mutações simultâneas) ──────────
    def _neighborhood_best(self, builder: TargetBuilder, current: DesignCandidate,
                           current_request: SynthesisRequest, target_cab: str,
                           actions: list[SuggestedAction]):
        """Avalia a vizinhança (TargetBuilder.neighbors) e devolve o melhor vizinho.

        Cada vizinho é sintetizado + avaliado (Fast Evaluation); candidatos que
        violem constraints são descartados (a menos que ``allow_constraint_violation``).
        Devolve ``(score, request, candidate, report, action)`` do melhor, ou ``None``
        quando nenhum vizinho é viável. Determinístico — mesma ordem de avaliação.
        """
        allow = bool(getattr(getattr(self.profile, "design", None),
                             "allow_constraint_violation", False))
        best = None
        neighbors = builder.neighbors(current_request, actions, current, target_cab,
                                      size=self._neighborhood_size,
                                      mutations_max=self._mutations_max)
        for req, act in neighbors:
            proposed = self.engine.run(req)
            proposed_report = self.engine.evaluate(proposed)
            if not allow and self._constraints_violated(proposed, target_cab):
                continue
            score = self._score_overall_float(proposed_report)
            if best is None or score > best[0]:
                best = (score, req, proposed, proposed_report, act)
        return best

    # ── decisão por meta física ──────────────────────────────────────────
    def _decide_actions(self, report, failures: list[str], target_cab: str,
                        builder: TargetBuilder, current: DesignCandidate = None,
                        current_request: SynthesisRequest = None) -> list[SuggestedAction]:
        """Traduz veredito/gates em AÇÕES FÍSICAS (nunca milímetros).

        Ordem de prioridade (3.x):
        1. Disciplinas reprovadas no gate (abaixo do mínimo), ordenadas pela
           prioridade do DesignIntent (goal).
        2. Bloqueadores reais do EngineeringVerdict.
        3. Disciplina de menor score (tendência suave).
        Ações infeasíveis (target não suportado pelo TargetBuilder) ou sem
        variável mutável são descartadas — evita traps de "locked" enganoso.
        """
        priorities = getattr(self._intent, "priorities", {}) or {}
        ordering = {
            cid: -float(priorities.get(cid, 0.0) or 0.0)
            for cid, _ in _DISCIPLINE_ACTIONS.items()
        }

        # 3.x: constraint ``qtc`` TARGET explícita → objetivo físico Qtc dirige o
        # volume (inversão driver/Qtc/volume). Quando ativa, suprime volume_target
        # para não competir com o Qtc alvo (evita thrash volume↔qtc).
        qtc_cons = self._constraints.get(target_cab, "qtc") if self._constraints else None
        qtc_goal = (float(qtc_cons.target)
                    if qtc_cons is not None and qtc_cons.mode.value == "target"
                    and qtc_cons.target is not None else None)
        qtc_constrained = qtc_goal is not None

        def _emit(cid: str, priority: int) -> Optional[SuggestedAction]:
            entry = _DISCIPLINE_ACTIONS.get(cid)
            if entry is None:
                return None
            target, var = entry
            if qtc_constrained and target == "volume_target":
                return None
            if not self._var_mutable(target_cab, var):
                return None
            act = SuggestedAction(var=var, delta="melhorar " + cid,
                                  target=target, priority=priority)
            if not builder.feasible(act, candidate=current, cab_type=target_cab,
                                    request=current_request):
                return None
            return act

        out: list[SuggestedAction] = []
        verdict = getattr(report, "verdict", None)

        # 1) Gates (3.x) — disciplinas abaixo do mínimo, por prioridade do intent.
        for f in failures:
            cid = f.split()[0]
            act = _emit(cid, 0)
            if act is not None:
                out.append(act)
        out.sort(key=lambda a: (ordering.get(a.delta.replace("melhorar ", ""), 0), a.priority))

        # 1b) 3.x driver_auto: acústica abaixo do mínimo E driver mutável → tenta
        # trocar o driver antes de crescer o volume (maior alavancagem no Qtc).
        if any(f.startswith("acoustic") for f in failures) \
                and self._var_mutable(target_cab, "driver"):
            key = self._driver_candidate(target_cab, current, current_request)
            if key:
                dact = SuggestedAction(var="driver", delta=f"melhorar acoustic (driver: {key})",
                                       target="driver_selection", priority=-1)
                if builder.feasible(dact):
                    out.insert(0, dact)

        # 1c) 3.x qtc_target: constraint ``qtc`` TARGET explícita fora da
        # tolerância → objetivo físico Qtc (Qtc alvo → volume → geometria).
        if qtc_goal is not None and self._var_mutable(target_cab, "qtc"):
            cur_qtc = None
            ac = getattr(current, "acoustic", {}) or {} if current is not None else {}
            a = ac.get(target_cab, {}) if isinstance(ac, dict) else {}
            if isinstance(a, dict):
                cur_qtc = a.get("qtc")
            if cur_qtc is not None and not (qtc_goal - (qtc_cons.tolerance or 0.0)
                                            <= float(cur_qtc) <= qtc_goal + (qtc_cons.tolerance or 0.0)):
                qact = SuggestedAction(var="qtc",
                                       delta=f"qtc {float(cur_qtc):.2f} -> {qtc_goal:.2f}",
                                       target="qtc_target", priority=-1)
                if builder.feasible(qact, candidate=current, cab_type=target_cab,
                                    request=current_request):
                    out.insert(0, qact)

        # 2) Blockers reais do EngineeringVerdict.
        blockers = getattr(verdict, "blockers", []) or []
        for b in blockers:
            cid = str(b)
            act = _emit(cid, 1)
            if act is not None and act.target not in {x.target for x in out}:
                out.append(act)

        # 3) Tendência suave na disciplina de menor score (fallback).
        if not out:
            overall = getattr(report, "overall", None)
            comps = getattr(overall, "components", []) if overall else []
            if comps:
                worst = min(comps, key=lambda c: c.score)
                act = _emit(getattr(worst, "id", ""), 2)
                if act is not None:
                    out.append(act)
        return out

    def _score_overall(self, report) -> float:
        overall = getattr(report, "overall", None)
        return float(getattr(overall, "value", 0.0) or 0.0)

    def _score_overall_float(self, report) -> float:
        """Score global ponderado (float) — aceita/reverte melhoria REAl, não o int.

        ``overall.value`` é arredondado (int), o que descarta melhorias pequenas
        e causa reverts indevidos (ex.: 81.05 → 81, 81.25 → 81 => "sem melhoria").
        A decisão de aceite usa o somatório float (score × weight).
        """
        overall = getattr(report, "overall", None)
        comps = getattr(overall, "components", []) if overall else []
        return sum(float(getattr(c, "score", 0.0) or 0.0)
                   * float(getattr(c, "weight", 0.0) or 0.0) for c in comps)

    # ── escada de drivers (3.x, driver_auto) ─────────────────────────────
    def _driver_candidate(self, cab_type: str, current: DesignCandidate = None,
                          request: SynthesisRequest = None) -> str | None:
        """Próxima chave de driver do ranking para a caixa (avança mesmo se rejeitado).

        A escada é construída uma vez por caixa (a partir de ``recommend_best_drivers``
        na acústica atual), removendo o driver corrente; cada chamada consome a próxima.
        Determinístico e sem estado externo.
        """
        from acoustic.evaluation import ListeningGoal, recommend_best_drivers

        if cab_type not in self._driver_rank:
            spec = current.specs.get(cab_type) if current is not None else None
            vb = None
            if spec is not None:
                vb = net_volume_liters(spec, cab_type)
            if not vb:
                vb = getattr(request, "target_volume_l", None) or 0.0
            if not vb:
                self._driver_rank[cab_type] = []
                return None
            goal = getattr(request, "goal", None) or self._goal or "general"
            if not isinstance(goal, ListeningGoal):
                goal = ListeningGoal.from_profile(str(goal))
            recs = recommend_best_drivers(float(vb), goal, is_subwoofer=(cab_type == "subwoofer"))
            keys = [r["driver_key"] for r in recs]
            cur = self._current_driver_key(cab_type, current, request)
            if cur in keys:
                keys = keys[keys.index(cur) + 1:]
            self._driver_rank[cab_type] = keys
        rank = self._driver_rank[cab_type]
        return rank.pop(0) if rank else None

    def _current_driver_key(self, cab_type: str, current: DesignCandidate,
                            request: SynthesisRequest) -> str:
        """Chave atual do driver: request.driver > driver resolvido (por nome)."""
        cur = getattr(request, "driver", None) or ""
        if cur:
            return cur
        if current is not None:
            d = current.drivers.get(cab_type)
            if d is not None:
                name = getattr(d, "name", "") or ""
                if name:
                    return self._match_name_to_key(name)
        return ""

    @staticmethod
    def _match_name_to_key(name: str) -> str:
        from acoustic.calculator import DRIVERS

        for key, drv in DRIVERS.items():
            if getattr(drv, "name", "") == name:
                return key
        return ""

    # ── diagnóstico (motivos de não convergência / impossível) ───────────
    def _diagnose(self, candidate: DesignCandidate, report, cab_type: str) -> list[str]:
        reasons: list[str] = []
        failures = self._gate_failures(report)
        mins = resolve_min_scores(self._goal, self._min_scores)
        for f in failures:
            cid = f.split()[0] if f else ""
            minv = mins.get(cid)
            suffix = f" (mínimo do goal {self._goal}: {minv:.0f})" if minv is not None else ""
            reasons.append(f"gate: {f}{suffix}")
        reasons.extend(list(getattr(candidate, "infeasible", []) or []))
        cs = self._constraints
        if cs and cab_type:
            for var, c in cs.for_cab(cab_type).items():
                reasons.append(f"restrição: {c.describe()}")
        return reasons

    # ── loop principal ───────────────────────────────────────────────────
    def optimize(self, cab_type: str = "") -> DesignLoopResult:
        """Roda o loop. frozen = só avalia; free = hill climbing (uma mutação/iteração)."""
        history: list[IterationRecord] = []
        converged = False
        reason = ""
        final_cab = cab_type or ""
        neighbors_evaluated = 0

        # Candidato inicial (Fast Evaluation, sem artefatos), com o intent aplicado.
        intent = self._intent
        request = SynthesisRequest(
            goal=intent.goal or self._goal,
            cab_type=cab_type,
            driver="",
            profile=self.profile,
        )
        if self.mode != "frozen":
            request = intent.apply(request)
        candidate = self.engine.run(request)
        report = self.engine.evaluate(candidate)
        target_cab = final_cab or _first_cab(candidate)

        # modo frozen: só avalia (nunca muta).
        if self.mode == "frozen" or not self._mutable(target_cab):
            history.append(IterationRecord(seq=1, candidate=candidate,
                                           scores=_overall_by_component(report),
                                           verdict=_verdict_status(report),
                                           accepted=True))
            reason = "frozen" if self.mode == "frozen" else "locked"
            reasons = self._diagnose(candidate, report, target_cab) if reason == "locked" else []
            return DesignLoopResult(mode=self.mode, final=candidate, history=history,
                                    converged=False, reason=reason, best_so_far=candidate,
                                    reasons=reasons, neighborhood=self._neighborhood_enabled,
                                    neighbors_evaluated=neighbors_evaluated)

        # 3.x: meta de volume do usuário impossível de atingir sob as constraints
        # (ex.: stress test) → responde "infeasible" + motivos imediatamente.
        if getattr(candidate, "infeasible", []):
            history.append(IterationRecord(seq=1, candidate=candidate,
                                           scores=_overall_by_component(report),
                                           verdict=_verdict_status(report),
                                           accepted=True))
            return DesignLoopResult(mode=self.mode, final=candidate, history=history,
                                    converged=False, reason="infeasible", best_so_far=candidate,
                                    reasons=self._diagnose(candidate, report, target_cab),
                                    neighborhood=self._neighborhood_enabled,
                                    neighbors_evaluated=neighbors_evaluated)

        # hill climbing 3.2/3.x por meta física: o TargetBuilder converte a ação em
        # request concreto; a mutação é aceita/revertida pela melhoria REAL do score.
        builder = TargetBuilder(self.profile)
        current = candidate
        current_report = report
        current_request = request
        best, best_score = candidate, self._score_overall_float(report)
        stall_iters = 0
        history.append(IterationRecord(seq=1, candidate=current,
                                       scores=_overall_by_component(current_report),
                                       verdict=_verdict_status(current_report),
                                       accepted=True))

        for it in range(2, self.max_iterations + 2):
            # Convergência por GATES (verdict + mínimos por disciplina) em vez de média.
            if self._verdict_pass(current_report):
                converged, reason = True, "converged"
                break
            if stall_iters >= self.stall_limit:
                converged, reason = True, "stall"
                break

            failures = self._gate_failures(current_report)
            target_cab = final_cab or _first_cab(current)
            actions = self._decide_actions(current_report, failures, target_cab, builder,
                                           current=current, current_request=current_request)
            target_action = actions[0] if actions else None
            if target_action is None:
                converged, reason = True, "no_actions"
                break
            if not self._mutable(target_cab) or not builder.feasible(
                    target_action, candidate=current, cab_type=target_cab,
                    request=current_request):
                converged, reason = True, "locked"
                break

            if self._neighborhood_enabled:
                # 3.x: neighborhood search — avalia N vizinhos e fica com o melhor.
                best_neighbor = self._neighborhood_best(builder, current, current_request,
                                                        target_cab, actions)
                if best_neighbor is None:
                    converged, reason = True, "no_mutation"
                    break
                proposed_score, mut_request, proposed, proposed_report, target_action = best_neighbor
                neighbors_evaluated += self._neighborhood_size
            else:
                # UMA mutação física por iteração, acumulada no request (Fase 3.2).
                mut_request = builder.apply(current_request, target_action, current, cab_type=target_cab)
                if mut_request is current_request or mut_request == current_request:
                    converged, reason = True, "no_mutation"
                    break
                proposed = self.engine.run(mut_request)
                proposed_report = self.engine.evaluate(proposed)
                proposed_score = self._score_overall_float(proposed_report)

            # 3.x: candidato que viola constraints é descartado (default).
            allow = bool(getattr(getattr(self.profile, "design", None),
                                 "allow_constraint_violation", False))
            violated = self._constraints_violated(proposed, target_cab)
            accepted = (not violated or allow) and proposed_score > self._score_overall_float(current_report)

            history.append(IterationRecord(seq=it, candidate=proposed,
                                           scores=_overall_by_component(proposed_report),
                                           verdict=_verdict_status(proposed_report),
                                           action=target_action,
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

        # 3.x: "convergiu" só quando os gates passaram; stall/no_actions/locked/
        # max_iterations entregam best-so-far sem declarar convergência. Se as
        # constraints tornam a meta impossível, reason = "infeasible" + motivos.
        reasons: list[str] = []
        if reason != "converged":
            converged = False
            reasons = self._diagnose(current, current_report, target_cab)
            if getattr(current, "infeasible", []):
                reason = "infeasible"

        return DesignLoopResult(mode=self.mode, final=current, history=history,
                                converged=converged, reason=reason, best_so_far=best or current,
                                reasons=reasons, neighborhood=self._neighborhood_enabled,
                                neighbors_evaluated=neighbors_evaluated)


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


__all__ = ["OptimizationEngine", "_physical_target", "_PHYSICAL_ACTIONS"]
