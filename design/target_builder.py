"""TargetBuilder — converte metas FÍSICAS em SynthesisRequest concreto (Fase 3.2).

A diretriz do Optimization (PLANO_GOAL_DESIGN_LOOP §6/§11, item 2 do 3.x) é: o
Optimization só produz ``SuggestedAction``/**``OptimizationDecision``** com objetivos
físicos (volume +8%, reforço estrutural, espessura de parede, fibra de absorção) —
**nunca milímetros**. A conversão físico→geometria é responsabilidade EXCLUSIVA
deste builder:

    Optimization → OptimizationDecision (físico)
        → TargetBuilder.apply(request, action, candidate) → SynthesisRequest
        → SynthesisEngine.run(request) → GeometrySolver (físico→mm, só vars AUTO)

Cada chamada a ``apply`` aplica **UMA** ação sobre o ``SynthesisRequest`` corrente
acumulando a meta (ex.: volume +8% por passo, espessura +2 mm, fibra +5 pontos).
É determinístico e puro: não toca em perfil/spec, apenas emite o próximo request.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from design.solvers._common import net_volume_liters
from design.types import SuggestedAction, SynthesisRequest

# Metas físicas suportadas pelo builder (extensível na 3.x).
_SUPPORTED_TARGETS = (
    "volume_target",
    "structural_min",
    "panel_min",
    "absorption",
)

_BRACE_ESCALATION = ("none", "horizontal", "window", "cross")


class TargetBuilder:
    """Traduz ações físicas em um ``SynthesisRequest`` acumulado para a próxima iteração.

    Parâmetros:
        profile: ProjectProfile (para ``derive_freedom``/``can_mutate`` na escolha
                 da dimensão de volume e para ler a espessura atual do painel).
    """

    VOLUME_STEP = 0.08        # +8% de volume por passo (depth preferida)
    PANEL_STEP_MM = 2.0       # +2 mm de espessura de parede por passo
    FILL_STEP = 0.05          # +5 pontos percentuais de fibra por passo
    FILL_MAX = 0.20           # teto de fibra (corresponde a "muito alta")

    def __init__(self, profile: Any) -> None:
        self.profile = profile

    # ── API pública ─────────────────────────────────────────────────────
    def apply(
        self,
        request: SynthesisRequest,
        action: SuggestedAction,
        candidate: Any,
        cab_type: str | None = None,
    ) -> SynthesisRequest:
        """Aplica UMA ação física ao request, acumulando a meta. Não muta input."""
        if action is None or action.target not in _SUPPORTED_TARGETS:
            return request
        new = replace(request)
        cab = cab_type or new.cab_type
        if cab:
            new.cab_type = cab
        new.deriving = list(getattr(request, "deriving", []))
        spec = candidate.specs.get(cab) if candidate is not None and cab else None

        if action.target == "volume_target":
            cur = net_volume_liters(spec, cab) if spec is not None else 0.0
            new.target_volume_l = round(max(0.5, float(cur) * (1.0 + self.VOLUME_STEP)), 2)
            new.mutate_var = self._volume_dim(cab)
        elif action.target == "structural_min":
            bt, bq = self._next_brace(spec, request)
            ov = dict(getattr(new, "brace_override", None) or {})
            ov[cab] = {"brace_type": bt, "brace_quantity": bq}
            new.brace_override = ov
        elif action.target == "panel_min":
            cur = float(getattr(spec, "panel", 0.0)) if spec is not None else 0.0
            new.panel_thickness = round(max(0.0, cur) + self.PANEL_STEP_MM, 1)
        elif action.target == "absorption":
            cur = float(getattr(request, "fill_pct", None) or 0.0)
            new.fill_pct = round(min(self.FILL_MAX, cur + self.FILL_STEP), 2)
        else:  # pragma: no cover — guarda de segurança
            return request

        new.deriving.append(f"iter: {action.target} <- {action.delta}")
        return new

    def feasible(self, action: SuggestedAction) -> bool:
        """O builder consegue aplicar a ação (meta suportada)?"""
        return bool(action is not None and getattr(action, "target", None) in _SUPPORTED_TARGETS)

    # ── internos determinísticos ─────────────────────────────────────────
    def _volume_dim(self, cab_type: str) -> str:
        """Dimensão preferida para aumentar volume (depth > height > width), respeitando can_mutate."""
        from design.freedom import can_mutate, derive_freedom

        freedom = derive_freedom(self.profile)
        for dim in ("depth", "height", "width"):
            if can_mutate(freedom, cab_type, dim):
                return dim
        return "depth"

    def _next_brace(self, spec: Any, request: SynthesisRequest) -> tuple[str, int]:
        """Escalada determinística de travessas (none→horizontal→window→cross→+1)."""
        cur_type = "none"
        cur_qty = 0
        if spec is not None:
            cur_type = getattr(spec, "brace_type", "none") or "none"
            cur_qty = int(getattr(spec, "brace_quantity", 0) or 0)
        ov = getattr(request, "brace_override", None) or None
        if isinstance(ov, dict):
            cab_ov = ov.get(request.cab_type) if request.cab_type else None
            if isinstance(cab_ov, dict):
                cur_type = cab_ov.get("brace_type", cur_type) or cur_type
                cur_qty = int(cab_ov.get("brace_quantity", cur_qty) or cur_qty)
        idx = _BRACE_ESCALATION.index(cur_type) if cur_type in _BRACE_ESCALATION else 0
        if idx < len(_BRACE_ESCALATION) - 1:
            n_type = _BRACE_ESCALATION[idx + 1]
        else:
            n_type = cur_type
        n_qty = max(1, cur_qty if cur_qty > 0 else 1)
        if n_type == cur_type:
            n_qty += 1
        return n_type, n_qty


__all__ = ["TargetBuilder", "_SUPPORTED_TARGETS"]
