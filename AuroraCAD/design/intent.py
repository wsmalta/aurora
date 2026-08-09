"""Design Intent — contrato de entrada do Goal-Driven Design Loop (3.x).

Hoje o ``SynthesisRequest`` alcança o ``Profile`` diretamente (``request.profile``),
acoplando o loop à configuração completa do projeto (identidade, sala, eletrônica,
specs de todas as caixas...). O **Design Intent** é a camada intermediária que
traduz a intenção do usuário em algo que o loop realmente consome:

    ProjectProfile ──► DesignIntent ──► SynthesisRequest ──► DesignCandidate

O intent **não é uma terceira fonte de verdade persistida**: é um objeto derivado
de ``build_design_intent(profile)`` (função pura) que agrega apenas o que o motor
precisa — objetivo, prioridades, constraints por caixa e política de driver — e que
**serializa em** ``DesignConstraints`` + ``VariableState`` (os únicos objetos que o
loop lê). A GUI pode construí-lo com overrides explícitos sem tocar no perfil.

Determinístico e puro; nenhum desenho/PDF/DXF é gerado aqui (Fast Evaluation).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from design.constraints import ConstraintSet, _constraint_from_dict, derive_constraints
from design.gates import discipline_weights


@dataclass
class DesignIntent:
    """Contrato GUI → Synthesis Engine (o que o usuário quer, não como construir).

    - ``mode``: ``frozen`` (só avalia) | ``free`` (otimiza até convergir).
    - ``goal`` / ``sound_signature``: objetivo acústico e assinatura sonora.
    - ``priorities``: pesos por disciplina (acoustic/structural/electrical/
      manufacturing/cost) — ordena as ações do Optimization.
    - ``constraints``: limites por caixa (ConstraintSet).
    - ``driver_policy``: ``"fixed"`` (nunca troca) | ``"auto"`` (3.x).
    """
    mode: str = "frozen"
    goal: str = "general"
    sound_signature: str = "neutral"
    priorities: dict[str, float] = field(default_factory=dict)
    constraints: ConstraintSet = field(default_factory=ConstraintSet)
    driver_policy: str = "fixed"
    budget: float = 0.0
    notes: list[str] = field(default_factory=list)

    def apply(self, request: Any) -> Any:
        """Aplica o intent ao ``SynthesisRequest`` (novo objeto, input intacto)."""
        from dataclasses import replace

        new = replace(request)
        new.goal = self.goal or getattr(request, "goal", None)
        new.constraints = self.constraints
        for cab, per in self.constraints.per_cab.items():
            for var, c in per.items():
                if var == "volume" and c.mode.value == "target" and c.target is not None:
                    new.target_volume_l = float(c.target)
                elif var == "qtc" and c.mode.value == "target" and c.target is not None:
                    new.target_qtc = float(c.target)
        if self.driver_policy == "auto":
            new.driver_auto = True
        new.deriving = list(getattr(request, "deriving", []))
        new.deriving.append("intent: " + " | ".join(self.summary_lines()[:4]))
        return new

    def to_freedom(self, profile: Any = None):
        """FreedomState derivado do intent (usa ``derive_freedom`` com constraints)."""
        from design.freedom import derive_freedom

        return derive_freedom(profile, self.constraints)

    def summary_lines(self) -> list[str]:
        lines = [f"modo={self.mode}", f"goal={self.goal}"]
        if self.priorities:
            top = sorted(self.priorities.items(), key=lambda kv: kv[1], reverse=True)[:3]
            lines.append("prioridades: " + ", ".join(f"{k}" for k, _ in top))
        for cab, per in self.constraints.per_cab.items():
            for var, c in per.items():
                lines.append(f"{cab}.{var}: {c.describe()}")
        return lines


def build_design_intent(profile: Any,
                        overrides: Optional[dict] = None) -> DesignIntent:
    """Deriva o DesignIntent a partir do perfil (+ overrides opcionais da GUI).

    Overrides aceitos (chaves opcionais): ``mode``, ``goal``, ``sound_signature``,
    ``constraints`` (ConstraintSet ou dict por caixa), ``driver_policy``,
    ``priorities`` (dict por disciplina).
    """
    design = getattr(profile, "design", None)
    mode = getattr(design, "mode", "frozen") or "frozen"
    goal = getattr(profile, "goal", None) or "general"
    signature = getattr(profile, "sound_signature", None) or "neutral"
    budget = float(getattr(profile, "budget", 0.0) or 0.0)

    constraints = derive_constraints(profile)
    priorities = discipline_weights(goal)

    intent = DesignIntent(
        mode=mode,
        goal=goal,
        sound_signature=signature,
        priorities=priorities,
        constraints=constraints,
        driver_policy="auto" if getattr(design, "driver_auto", False) else "fixed",
        budget=budget,
    )

    if overrides:
        _apply_overrides(intent, overrides)
    return intent


def _apply_overrides(intent: DesignIntent, overrides: dict) -> None:
    if "mode" in overrides:
        intent.mode = str(overrides["mode"])
    if "goal" in overrides:
        intent.goal = str(overrides["goal"])
        intent.priorities = discipline_weights(intent.goal)
    if "sound_signature" in overrides:
        intent.sound_signature = str(overrides["sound_signature"])
    if "driver_policy" in overrides:
        intent.driver_policy = str(overrides["driver_policy"])
    if "priorities" in overrides and isinstance(overrides["priorities"], dict):
        intent.priorities = dict(overrides["priorities"])
    if "constraints" in overrides:
        c = overrides["constraints"]
        if isinstance(c, ConstraintSet):
            intent.constraints = c
        elif isinstance(c, dict):
            per = {}
            for cab, user in c.items():
                if not isinstance(user, dict):
                    continue
                per[cab] = {
                    var: _constraint_from_dict(cab, var, data)
                    for var, data in user.items() if isinstance(data, dict)
                }
            intent.constraints = ConstraintSet(per_cab={k: {kk: v for kk, v in vv.items() if v}
                                                       for k, vv in per.items() if vv})


__all__ = ["DesignIntent", "build_design_intent"]
