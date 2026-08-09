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

Na **3.x** o builder também suporta o **neighborhood search** (PLANO §7/§11):
``apply`` aceita ``scale`` (intensidade do passo: 2.0 = dobro) e ``mutate_var``
(escolher o eixo do volume), e o método ``neighbors()`` gera o conjunto
determinístico de candidatos vizinhos (single, variações de intensidade/dimensão
e combinações de múltiplas mutações simultâneas) que o Optimization avalia e
escolhe o melhor.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from design.solvers._common import net_volume_liters
from design.types import SuggestedAction, SynthesisRequest

# Metas físicas suportadas pelo builder (extensível na 3.x).
_SUPPORTED_TARGETS = (
    "volume_target",
    "qtc_target",
    "structural_min",
    "panel_min",
    "absorption",
    "driver_selection",
)

_BRACE_ESCALATION = ("none", "horizontal", "window", "cross")


def _driver_key_from_delta(delta: str) -> str | None:
    """Extrai a chave de driver da ``delta`` (ex.: "melhorar acoustic (driver: bomber_6)")."""
    if not delta or "driver: " not in delta:
        return None
    key = delta.split("driver: ", 1)[-1].strip().rstrip(")")
    return key or None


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
        scale: float = 1.0,
        mutate_var: str | None = None,
    ) -> SynthesisRequest:
        """Aplica UMA ação física ao request, acumulando a meta. Não muta input.

        ``scale`` (3.x): multiplicador da intensidade do passo (2.0 = dobro —
        usado no neighborhood para gerar vizinhos mais agressivos).
        ``mutate_var`` (3.x): força o eixo da mutação de volume (depth/height/
        width) em vez da dimensão preferida — explorado pelo neighborhood.
        """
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
            step = self.VOLUME_STEP * max(0.0, float(scale))
            new.target_volume_l = round(max(0.5, float(cur) * (1.0 + step)), 2)
            new.mutate_var = mutate_var or self._volume_dim(cab, request)
        elif action.target == "qtc_target":
            # Objetivo físico Qtc → volume → geometria (3.x): inverte a caixa
            # selada para o Qtc alvo (explícito no request ou pico do goal).
            driver = candidate.drivers.get(cab) if candidate is not None and cab else None
            target = getattr(request, "target_qtc", None) or self._goal_qtc_target(getattr(request, "goal", None))
            vb = self._volume_from_qtc(driver, target) if target else None
            if vb is None:
                return request
            new.target_volume_l = vb
            new.mutate_var = mutate_var or self._volume_dim(cab, request)
        elif action.target == "driver_selection":
            key = _driver_key_from_delta(action.delta) or self._next_driver(cab, spec, request)
            if key is None:
                return request
            new.driver = key
            new.driver_auto = True
        elif action.target == "structural_min":
            levels = max(1, int(round(float(scale))))
            bt, bq = self._next_brace(spec, request, levels=levels)
            ov = dict(getattr(new, "brace_override", None) or {})
            ov[cab] = {"brace_type": bt, "brace_quantity": bq}
            new.brace_override = ov
        elif action.target == "panel_min":
            cur = float(getattr(spec, "panel", 0.0)) if spec is not None else 0.0
            new.panel_thickness = round(max(0.0, cur) + self.PANEL_STEP_MM * max(0.0, float(scale)), 1)
        elif action.target == "absorption":
            cur = float(getattr(request, "fill_pct", None) or 0.0)
            new.fill_pct = round(min(self.FILL_MAX, cur + self.FILL_STEP * max(0.0, float(scale))), 2)
        else:  # pragma: no cover — guarda de segurança
            return request

        new.deriving.append(f"iter: {action.target} <- {action.delta}")
        return new

    def feasible(self, action: SuggestedAction, candidate=None, cab_type: str = "",
                 request=None) -> bool:
        """O builder consegue aplicar a ação (meta suportada E fisicamente atingível)?"""
        if action is None or getattr(action, "target", None) not in _SUPPORTED_TARGETS:
            return False
        if action.target == "qtc_target":
            # Objetivo Qtc é atingível só se o Qtc alvo > Qts do driver (caixa
            # selada). Caso contrário, a ação vira no-op e o loop travaria.
            driver = candidate.drivers.get(cab_type) if candidate is not None and cab_type else None
            target = (getattr(request, "target_qtc", None)
                      or self._goal_qtc_target(getattr(request, "goal", None)))
            return bool(target and self._volume_from_qtc(driver, target) is not None)
        return True

    # ── 3.x: neighborhood search ────────────────────────────────────────────
    def neighbors(
        self,
        request: SynthesisRequest,
        actions: list[SuggestedAction],
        candidate: Any,
        cab_type: str,
        size: int = 4,
        mutations_max: int = 2,
    ) -> list[tuple[SynthesisRequest, SuggestedAction]]:
        """Vizinhança determinística de candidatos (requests) para a iteração.

        A partir das ``actions`` já priorizadas pelo Optimization, gera o conjunto
        de vizinhos (PLANO §7): sempre inclui o **single** (fallback 3.2), varia a
        **intensidade** do passo (scale 2.0) e a **dimensão** de volume (cada eixo
        livre), e combina **múltiplas mutações simultâneas** (ação primária +
        secundárias, até ``mutations_max``). Duplicatas e no-ops são descartados.

        Retorna ``[(request, ação_de_origem), ...]`` (puro e determinístico).
        """
        out: list[tuple[SynthesisRequest, SuggestedAction]] = []
        seen: set[tuple] = set()

        def _try(req: SynthesisRequest, act: SuggestedAction) -> None:
            if req is request:
                return
            key = (
                req.driver, req.target_volume_l, req.panel_thickness, req.fill_pct,
                repr(req.brace_override), req.mutate_var,
            )
            if key in seen:
                return
            seen.add(key)
            out.append((req, act))

        if not actions:
            return out

        from design.freedom import can_mutate, derive_freedom

        primary = actions[0]
        freedom = derive_freedom(self.profile)
        free_dims = [d for d in ("depth", "height", "width")
                     if can_mutate(freedom, cab_type, d)]
        chosen_dim = self._volume_dim(cab_type, request) if primary.target == "volume_target" else ""

        # 1) Single (fallback 3.2) — passo base.
        _try(self.apply(request, primary, candidate, cab_type), primary)
        # 2) Múltiplas mutações simultâneas (primária + secundária) — o
        #    diferencial do neighborhood, avaliado logo após o single.
        if mutations_max >= 2:
            for sec in actions[1:]:
                combo = self.apply(request, primary, candidate, cab_type)
                combo = self.apply(combo, sec, candidate, cab_type)
                _try(combo, primary)
        # 3) Intensidade dupla (mesma meta, passo 2x).
        _try(self.apply(request, primary, candidate, cab_type, scale=2.0), primary)
        # 4) Variação de dimensão (volume/Qtc em cada eixo livre alternativo).
        if primary.target in ("volume_target", "qtc_target"):
            for d in free_dims:
                if d and d != chosen_dim:
                    _try(self.apply(request, primary, candidate, cab_type, mutate_var=d), primary)
        # 5) Secundárias isoladas.
        for sec in actions[1:]:
            _try(self.apply(request, sec, candidate, cab_type), sec)
        return out[:size]

    # ── internos determinísticos ─────────────────────────────────────────
    def _volume_dim(self, cab_type: str, request: SynthesisRequest | None = None) -> str:
        """Dimensão preferida para aumentar volume (depth > height > width).

        Respeita ``can_mutate`` (freedom) **e** as constraints do request
        (3.x): uma dimensão FIXED/LOCKED nunca é escolhida.
        """
        from design.freedom import can_mutate, derive_freedom

        freedom = derive_freedom(self.profile)
        constraints = getattr(request, "constraints", None) if request else None
        for dim in ("depth", "height", "width"):
            if not can_mutate(freedom, cab_type, dim):
                continue
            if constraints is not None and constraints.is_blocking(cab_type, dim):
                continue
            return dim
        for dim in ("depth", "height", "width"):
            if can_mutate(freedom, cab_type, dim):
                return dim
        return "depth"

    # ── 3.x: objetivo físico Qtc → volume ─────────────────────────────────
    @staticmethod
    def _volume_from_qtc(driver: Any, target_qtc: float) -> float | None:
        """Inverte a caixa selada: Qtc alvo → volume líquido (L).

        Delega a física a ``acoustic.calculations.volume_for_qtc`` (fonte única).
        ``None`` quando o alvo é inalcançável (Qtc <= Qts do driver) ou sem dados.
        """
        if driver is None or not target_qtc:
            return None
        from acoustic.calculations import volume_for_qtc

        try:
            return volume_for_qtc(driver, float(target_qtc))
        except Exception:
            return None

    @staticmethod
    def _goal_qtc_target(goal: Any) -> float | None:
        """Qtc de pico do goal — a Qtc com maior score na curva do GoalProfile.

        Ex.: hifi → ≈0.7, home_theater → ≈0.9. Usado como fallback quando não há
        constraint ``qtc`` TARGET explícita. Determinístico (curva fixa por goal).
        """
        from acoustic.evaluation import GoalProfile, ListeningGoal

        g = goal if isinstance(goal, ListeningGoal) else None
        try:
            if g is None:
                g = ListeningGoal.from_profile(str(goal or "general"))
            prof = GoalProfile.for_goal(g)
        except Exception:
            return None
        curve = prof.qtc_curve or []
        if not curve:
            return None
        return float(max(curve, key=lambda p: p[1])[0])

    def _next_brace(self, spec: Any, request: SynthesisRequest,
                    levels: int = 1) -> tuple[str, int]:
        """Escalada determinística de travessas (none→horizontal→window→cross→+qtd).

        ``levels`` (3.x): número de degraus a avançar na escada de uma vez
        (usado pelo neighborhood para gerar reforços mais agressivos).
        """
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
        n_idx = min(len(_BRACE_ESCALATION) - 1, idx + max(1, levels))
        n_type = _BRACE_ESCALATION[n_idx]
        n_qty = max(1, cur_qty if cur_qty > 0 else 1)
        if n_type == cur_type:
            n_qty += max(1, levels)
        return n_type, n_qty

    def _next_driver(self, cab_type: str, spec: Any, request: SynthesisRequest) -> str | None:
        """Próximo driver do ranking (3.x, driver_auto) — ladder determinística.

        Ranking via ``recommend_best_drivers`` (VolumeSolver em acústica). Devolve
        o driver logo após o atual no ranking; ``None`` quando esgotado (o loop
        para de tentar). Nunca repete um driver já tentado nesta escalada.
        """
        from acoustic.evaluation import ListeningGoal, recommend_best_drivers

        vb = None
        if spec is not None:
            vb = net_volume_liters(spec, cab_type)
        if not vb:
            vb = getattr(request, "target_volume_l", None) or 0.0
        if not vb:
            return None
        goal = getattr(request, "goal", None) or getattr(self.profile, "goal", None) or "general"
        if not isinstance(goal, ListeningGoal):
            goal = ListeningGoal.from_profile(str(goal))
        recs = recommend_best_drivers(float(vb), goal, is_subwoofer=(cab_type == "subwoofer"))
        if not recs:
            return None
        keys = [r["driver_key"] for r in recs]

        cur_key = getattr(request, "driver", None) or ""
        if not cur_key and spec is not None:
            cur_name = getattr(getattr(spec, "driver", None), "name", "")
            cur_key = self._match_key(cur_name, recs)
        if cur_key in keys:
            idx = keys.index(cur_key)
            if idx + 1 < len(keys):
                return keys[idx + 1]
            return None
        return keys[0]

    @staticmethod
    def _match_key(name: str, recs: list[dict]) -> str:
        for r in recs:
            if r["driver_name"] == name or name in (r["driver_key"],):
                return r["driver_key"]
        return ""


__all__ = ["TargetBuilder", "_SUPPORTED_TARGETS"]
