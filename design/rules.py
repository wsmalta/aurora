"""DesignRules — registry determinístico das regras geométricas/construtivas.

Concentra as regras hoje espalhadas em ``master_spec.py``, ``core/validation.py``,
``structural/braces.py`` e ``drawings/brace_detail.py`` (PLANO_GOAL_DESIGN_LOOP v2, §5).

Esta Fase A cadastra **apenas regras já existentes** no código — nada de geometria nova.
O Optimization Engine consulta ``DesignRules.feasible(...)`` antes de aplicar uma
mutação, e ``DesignRules.check(...)`` valida um candidato (nunca há inválido no histórico).

As regras operam sobre as **specs** (SatelliteSpec/SubwooferSpec/CenterSpec/AtmosSpec)
de forma genérica via ``getattr``, sem acoplar a modelos concretos.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

# Espessuras mínimas de engenharia (core/validation.py — sessão 100/107)
MIN_PANEL_MM = 10.0

# Margem mínima driver→borda usada em core/validation.py
MIN_EDGE_MARGIN_MM = 10.0

# Folga mínima do ímã nas travessas (structural/braces.py)
BRACE_MAGNET_CLEARANCE_MM = 25.0


@dataclass(frozen=True)
class RuleViolation:
    """Uma violação concreta de uma regra sobre uma spec/candidato."""
    rule: str
    message: str
    severity: str = "ERROR"


@dataclass
class DesignRule:
    """Uma regra construtiva registrada.

    - ``id``: identificador estável (usado no Registry, em relatórios e logs).
    - ``applies_to``: conjunto de cab types a que a regra se aplica; vazio = todos.
    - ``check(spec) -> list[str]``: retorna mensagens vazias se a regra é satisfeita.
    - ``push``: onde a regra original vive (rastreabilidade).
    """
    id: str
    description: str
    check: Callable[[object], list[str]]
    applies_to: tuple[str, ...] = ()
    push: str = ""


def _msg(rule_id: str, text: str) -> str:
    return f"[{rule_id}] {text}"


# ── Regras espessuras ─────────────────────────────────────────────────────────

def _rule_panel_min(spec) -> list[str]:
    panel = getattr(spec, "panel", None)
    if panel is not None and panel < MIN_PANEL_MM:
        return [_msg("panel_min", f"panel={panel:.1f} < {MIN_PANEL_MM:.0f} mm")]
    return []


def _rule_front_dupla(spec) -> list[str]:
    panel = getattr(spec, "panel", None)
    front = getattr(spec, "front", None)
    if panel is not None and front is not None and front < panel:
        return [_msg("front_dupla", f"front={front:.1f} < panel={panel:.1f} (frente dupla)")]
    return []


def _rule_divider_min(spec) -> list[str]:
    panel = getattr(spec, "panel", None)
    divider = getattr(spec, "divider", None)
    if panel is not None and divider is not None and divider < panel:
        return [_msg("divider_min", f"divider={divider:.1f} < panel={panel:.1f} (divisória dupla)")]
    return []


# ── Regras drivers dentro da caixa ────────────────────────────────────────────

def _driver_edges_in_bounds(cx, cy, recess, width, height) -> list[str]:
    out = []
    if recess and cx is not None:
        if cx - recess / 2 < 0 or cx + recess / 2 > width:
            out.append(f"rebaixo Ø{recess:.0f} em X={cx:.0f} excede largura {width:.0f}")
    if recess and cy is not None and cy > 0:
        if cy - recess / 2 < 0 or cy + recess / 2 > height:
            out.append(f"rebaixo Ø{recess:.0f} em Y={cy:.0f} excede altura {height:.0f}")
    return out


def _rule_satellite_drivers(spec) -> list[str]:
    width = getattr(spec, "width", None)
    height = getattr(spec, "height", None)
    if not width or not height:
        return []
    out = []
    # Woofer
    out += _driver_edges_in_bounds(
        getattr(spec, "woofer_center_x", None),
        getattr(spec, "woofer_center_y", None),
        getattr(spec, "woofer_recess_diameter", 0),
        width, height,
    )
    # Tweeter
    out += _driver_edges_in_bounds(
        getattr(spec, "tweeter_center_x", None),
        getattr(spec, "tweeter_center_y", None),
        getattr(spec, "tweeter_recess_diameter", 0),
        width, height,
    )
    return [_msg("drivers_in_cab", t) for t in out]


def _rule_center_drivers(spec) -> list[str]:
    width = getattr(spec, "width", None)
    height = getattr(spec, "height", None)
    if not width or not height:
        return []
    out = []
    cxs = getattr(spec, "woofer_center_xs", None) or [getattr(spec, "woofer_center_x", None)]
    wob = getattr(spec, "woofer_recess_diameter", 0)
    for cx in cxs:
        out += _driver_edges_in_bounds(cx, 0, wob, width, height)
    out += _driver_edges_in_bounds(
        getattr(spec, "tweeter_center_x", None), None,
        getattr(spec, "tweeter_recess_diameter", 0), width, height,
    )
    return [_msg("drivers_in_cab", t) for t in out]


def _rule_subwoofer_drivers(spec) -> list[str]:
    width = getattr(spec, "width", None)
    height = getattr(spec, "height", None)
    if not width or not height:
        return []
    out = []
    for x in getattr(spec, "driver_centers_x", []):
        out += _driver_edges_in_bounds(
            x, getattr(spec, "driver_center_y", None),
            getattr(spec, "driver_recess_diameter", 0), width, height,
        )
    return [_msg("drivers_in_cab", t) for t in out]


# ── Regras travessas ──────────────────────────────────────────────────────────

def _rule_brace_window_open(spec) -> list[str]:
    """Window/abertura da travessa não menor que ímã + folga (structural/braces.py).

    Regra já existente: a abertura da travessa deve acomodar o ímã do driver mais a
    folga de engenharia (``brace_magnet_clearance``), respeitando a borda mínima.
    """
    btype = getattr(spec, "brace_type", "none")
    qty = getattr(spec, "brace_quantity", 0)
    if btype == "none" or (qty or 0) <= 0:
        return []
    out = []
    if btype == "horizontal":
        bww = getattr(spec, "brace_window_w", None)
        bwh = getattr(spec, "brace_window_h", None)
        bw = getattr(spec, "brace_width", None)
        bh = getattr(spec, "brace_height", None)
        if bww is not None and bw is not None and bww >= bw:
            out.append(f"janela X {bww:.0f} >= brace_width {bw:.0f}")
        if bwh is not None and bh is not None and bwh >= bh:
            out.append(f"janela Y {bwh:.0f} >= brace_height {bh:.0f}")
    elif btype == "window":
        magnet = getattr(spec, "brace_default_magnet_diameter", 134.0)
        clearance = getattr(spec, "brace_magnet_clearance", BRACE_MAGNET_CLEARANCE_MM)
        need = magnet + 2 * clearance
        min_border = getattr(spec, "brace_min_border", 50.0)
        chamber_w = getattr(spec, "chamber_width", None)
        if chamber_w is not None and need > chamber_w - 2 * min_border:
            out.append(
                f"abertura window necessária {need:.0f} > câmara {chamber_w:.0f} - 2*{min_border:.0f}"
            )
    return [_msg("brace_window_open", t) for t in out]


# ── Registry determinístico ───────────────────────────────────────────────────

@dataclass
class DesignRules:
    """Registry imutável de ``DesignRule`` + helpers ``check``/``feasible``.

    - ``check(spec, cab_type)`` → lista de ``RuleViolation`` (usada pela Validation).
    - ``feasible(spec, cab_type, mutation_var)`` → bool (usada pelo Optimization).
    """
    rules: list[DesignRule] = field(default_factory=list)

    _BY_INDEX: dict[str, DesignRule] = field(default_factory=dict, init=False)

    def __post_init__(self):
        self._BY_INDEX = {r.id: r for r in self.rules}

    def add_rule(self, rule: DesignRule) -> "DesignRules":
        d = dict.fromkeys([r.id for r in self.rules] + [rule.id])
        new = []
        for r in self.rules + [rule]:
            if r.id in d and r.id not in {x.id for x in new}:
                new.append(r)
        return DesignRules(rules=new)

    def applies(self, rule: DesignRule, cab_type: str) -> bool:
        if not rule.applies_to:
            return True
        return cab_type in rule.applies_to

    def check(self, spec: object, cab_type: str = "satellite") -> list[RuleViolation]:
        violations: list[RuleViolation] = []
        for rule in self.rules:
            if not self.applies(rule, cab_type):
                continue
            for msg in rule.check(spec):
                violations.append(RuleViolation(rule=rule.id, message=msg))
        return violations

    def feasible(self, mutation_var: str, cab_type: str = "satellite") -> bool:
        """Feasibility de uma *variável de mutação* (não de um valor).

        Na 2.x, apenas variáveis estruturais candidatas no Optimization. Aqui definimos
        o conjunto de variáveis que *podem* ser mutadas por uma regra (regra de decisão):
        driver nunca é viável nesta fase (sem mutações de driver na 2.x).
        """
        if mutation_var == "driver":
            return False
        return True

    def get(self, rule_id: str) -> Optional[DesignRule]:
        return self._BY_INDEX.get(rule_id)


# Regras já existentes no projeto (Fase A — nada de geometria nova)
DEFAULT_RULES = DesignRules(rules=[
    DesignRule("panel_min", "Espessura mínima do painel ≥ 10 mm", _rule_panel_min,
               push="core/validation.py"),
    DesignRule("front_dupla", "Frente dupla ≥ a espessura do painel (front >= panel)",
               _rule_front_dupla, push="config/profile.py builders / master_spec"),
    DesignRule("divider_min", "Divisória dupla ≥ a espessura do painel (divider >= panel)",
               _rule_divider_min, push="config/profile.py builders / master_spec"),
    DesignRule("drivers_in_cab", "Drivers (rebaixo) dentro das dimensões da caixa/câmara",
               _rule_satellite_drivers, applies_to=("satellite", "atmos"),
               push="core/validation.py"),
    DesignRule("drivers_in_cab", "Drivers (rebaixo) dentro das dimensões da caixa/câmara",
               _rule_center_drivers, applies_to=("center",),
               push="core/validation.py"),
    DesignRule("drivers_in_cab", "Drivers (rebaixo) dentro das dimensões da caixa/câmara",
               _rule_subwoofer_drivers, applies_to=("subwoofer",),
               push="core/validation.py"),
    DesignRule("brace_window_open", "Abertura da travessa acomoda o ímã + folga + borda mínima",
               _rule_brace_window_open, push="structural/braces.py"),
])


__all__ = ["DesignRule", "RuleViolation", "DesignRules", "DEFAULT_RULES",
           "MIN_PANEL_MM", "MIN_EDGE_MARGIN_MM", "BRACE_MAGNET_CLEARANCE_MM"]