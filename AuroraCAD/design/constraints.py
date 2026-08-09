"""Design Constraints — modelo FIXED/MIN/MAX/RANGE/TARGET por variável (3.x, PLANO §4/§11 item 4).

Completa o modelo ``VariableState`` (AUTO/USER_DEFINED/LOCKED — *o que* pode mudar)
com limites *até onde* pode mudar, por variável e por caixa:

    width:
      mode = FIXED
      value = 220

    width:
      mode = RANGE
      min = 180
      max = 240

    volume:
      mode = TARGET
      target = 32 L
      tolerance = 0.5 L

As constraints alimentam (1) a derivação de liberdade (``derive_freedom``), (2) o
``OptimizationEngine`` (feasibility + diagnóstico de impossibilidade) e (3) o
``GeometrySolver`` (limites por eixo na conversão físico→geometria). São dados puros
e determinísticos — nenhum desenho/PDF/DXF é gerado aqui (Fast Evaluation).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

# Variáveis reconhecidas pelo modelo de constraints (unidades entre parênteses).
VARIABLE_UNITS = {
    "width": "mm",
    "height": "mm",
    "depth": "mm",
    "panel": "mm",
    "volume": "L",
    "qtc": "—",
    "weight": "kg",
    "cost": "R$",
    "brace": "—",
    "driver": "—",
}


class ConstraintMode(Enum):
    """Modo de uma constraint sobre uma variável de projeto.

    - ``AUTO``   → livre para o otimizador (sem limite).
    - ``FIXED``  → valor congelado no ``value`` (nunca muda).
    - ``MIN``    → valor >= ``min``.
    - ``MAX``    → valor <= ``max``.
    - ``RANGE``  → ``min`` <= valor <= ``max``.
    - ``TARGET`` → valor ~ ``target`` (tolerância em ``tolerance``).
    - ``LOCKED`` → imutável, sem valor explícito (freeze global do perfil).
    """
    AUTO = "auto"
    FIXED = "fixed"
    MIN = "min"
    MAX = "max"
    RANGE = "range"
    TARGET = "target"
    LOCKED = "locked"


@dataclass(frozen=True)
class DesignConstraint:
    """Uma restrição concreta sobre ``variable`` (determinística e imutável)."""
    variable: str
    mode: ConstraintMode = ConstraintMode.AUTO
    value: Optional[float] = None     # FIXED
    min: Optional[float] = None       # MIN / RANGE
    max: Optional[float] = None       # MAX / RANGE
    target: Optional[float] = None    # TARGET
    tolerance: float = 0.0            # TARGET
    unit: str = ""

    def __post_init__(self) -> None:
        if not self.unit:
            object.__setattr__(self, "unit", VARIABLE_UNITS.get(self.variable, ""))

    # ── limites efetivos ────────────────────────────────────────────────
    def bounds(self) -> tuple[Optional[float], Optional[float]]:
        """Limites (lo, hi) enforcáveis pela constraint (None = sem limite)."""
        m = self.mode
        if m == ConstraintMode.FIXED:
            v = self.value
            return (v, v)
        if m == ConstraintMode.MIN:
            return (self.min, None)
        if m == ConstraintMode.MAX:
            return (None, self.max)
        if m == ConstraintMode.RANGE:
            return (self.min, self.max)
        if m == ConstraintMode.TARGET:
            lo = (self.target - self.tolerance) if self.target is not None else None
            hi = (self.target + self.tolerance) if self.target is not None else None
            return (lo, hi)
        return (None, None)

    def is_blocking(self) -> bool:
        """A variável está bloqueada para mutação por esta constraint?"""
        return self.mode in (ConstraintMode.FIXED, ConstraintMode.LOCKED)

    def violation(self, value: float) -> Optional[str]:
        """Retorna a razão de violação (ou None se ``value`` satisfaz a constraint)."""
        lo, hi = self.bounds()
        if lo is not None and hi is not None and lo == hi:
            if abs(float(value) - lo) > 1e-6:
                return f"{self.variable}={value:g} {self.unit} != fixo {lo:g} {self.unit}"
            return None
        if lo is not None and float(value) < lo:
            return f"{self.variable}={value:g} {self.unit} < mínimo {lo:g} {self.unit}"
        if hi is not None and float(value) > hi:
            return f"{self.variable}={value:g} {self.unit} > máximo {hi:g} {self.unit}"
        return None

    def describe(self) -> str:
        """Texto curto e legível da constraint (p/ relatórios e GUI)."""
        if self.mode == ConstraintMode.AUTO:
            return f"{self.variable} livre"
        if self.mode == ConstraintMode.LOCKED:
            return f"{self.variable} bloqueada"
        if self.mode == ConstraintMode.FIXED:
            return f"{self.variable} fixa em {self.value:g} {self.unit}"
        if self.mode == ConstraintMode.MIN:
            return f"{self.variable} >= {self.min:g} {self.unit}"
        if self.mode == ConstraintMode.MAX:
            return f"{self.variable} <= {self.max:g} {self.unit}"
        if self.mode == ConstraintMode.RANGE:
            return f"{self.min:g} <= {self.variable} <= {self.max:g} {self.unit}"
        if self.mode == ConstraintMode.TARGET:
            tol = f" ±{self.tolerance:g}" if self.tolerance else ""
            return f"{self.variable} ≈ {self.target:g} {self.unit}{tol}"
        return f"{self.variable} ({self.mode.value})"


def constraint(variable: str, mode: str | ConstraintMode = "auto",
               value: float | None = None, min: float | None = None,
               max: float | None = None, target: float | None = None,
               tolerance: float = 0.0) -> DesignConstraint:
    """Construtor conveniente de ``DesignConstraint`` (aceita str ou enum)."""
    m = mode if isinstance(mode, ConstraintMode) else ConstraintMode(mode)
    return DesignConstraint(
        variable=variable, mode=m, value=value, min=min, max=max,
        target=target, tolerance=tolerance,
    )


@dataclass
class ConstraintSet:
    """Constraints por caixa: ``per_cab[cab_type][var] = DesignConstraint``."""
    per_cab: dict[str, dict[str, DesignConstraint]] = field(default_factory=dict)

    def __bool__(self) -> bool:
        return bool(self.per_cab)

    def for_cab(self, cab_type: str) -> dict[str, DesignConstraint]:
        return dict(self.per_cab.get(cab_type) or {})

    def get(self, cab_type: str, var: str) -> Optional[DesignConstraint]:
        return (self.per_cab.get(cab_type) or {}).get(var)

    def is_blocking(self, cab_type: str, var: str) -> bool:
        c = self.get(cab_type, var)
        return bool(c and c.is_blocking())

    def limits(self, cab_type: str, var: str) -> tuple[Optional[float], Optional[float]]:
        c = self.get(cab_type, var)
        if c is None:
            return (None, None)
        return c.bounds()

    def free_dims(self, cab_type: str) -> list[str]:
        """Dimensões externas NÃO bloqueadas por FIXED/LOCKED (ordem estável)."""
        out = []
        for d in ("width", "height", "depth"):
            if not self.is_blocking(cab_type, d):
                out.append(d)
        return out

    def check_cab(self, cab_type: str, values: dict[str, float]) -> list[str]:
        """Violações de todas as constraints da caixa contra ``values`` (dims em mm)."""
        out: list[str] = []
        for var, c in self.for_cab(cab_type).items():
            v = values.get(var)
            if v is None:
                continue
            reason = c.violation(float(v))
            if reason:
                out.append(reason)
        return out

    def set(self, cab_type: str, *constraints: DesignConstraint) -> "ConstraintSet":
        """Retorna um novo ConstraintSet com constraints adicionadas (puro)."""
        merged: dict[str, dict[str, DesignConstraint]] = {
            k: dict(v) for k, v in self.per_cab.items()
        }
        per = dict(merged.get(cab_type) or {})
        for c in constraints:
            per[c.variable] = c
        merged[cab_type] = per
        return ConstraintSet(per_cab=merged)


def _constraint_from_dict(cab_type: str, var: str, data: Any) -> Optional[DesignConstraint]:
    """Reconstrói uma DesignConstraint a partir de um dict (perfil/GUI)."""
    if not isinstance(data, dict):
        return None
    mode = data.get("mode", "auto")
    try:
        m = mode if isinstance(mode, ConstraintMode) else ConstraintMode(str(mode).lower())
    except ValueError:
        return None
    return DesignConstraint(
        variable=var,
        mode=m,
        value=_num(data.get("value")),
        min=_num(data.get("min")),
        max=_num(data.get("max")),
        target=_num(data.get("target")),
        tolerance=_num(data.get("tolerance")) or 0.0,
        unit=str(data.get("unit") or ""),
    )


def _num(v: Any) -> Optional[float]:
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def derive_constraints(profile: Any) -> ConstraintSet:
    """Deriva o ``ConstraintSet`` a partir do perfil.

    Fontes (em ordem de precedência, maior vence):
    1. ``profile.design.constraints`` — constraints do usuário, por caixa e variável
       (formato: {cab_type: {var: {mode, value/min/max/target, tolerance}}}).
    2. Flags legadas: ``custom_dimensions`` → width/height/depth FIXED;
       ``wood_thickness`` → panel FIXED.
    """
    per_cab: dict[str, dict[str, DesignConstraint]] = {}

    design = getattr(profile, "design", None)
    user = getattr(design, "constraints", None) or {}
    adv = getattr(profile, "advanced_engineering", {}) or {}
    cab_types = ("satellite", "subwoofer", "center", "atmos")

    for cab in cab_types:
        merged: dict[str, DesignConstraint] = {}
        cadv = adv.get(cab, {}) or {}

        if cadv.get("custom_dimensions"):
            for d in ("width", "height", "depth"):
                v = cadv.get(d)
                if v:
                    merged[d] = DesignConstraint(d, ConstraintMode.FIXED, value=float(v))
        if cadv.get("wood_thickness"):
            v = cadv.get("wood_thickness")
            merged["panel"] = DesignConstraint("panel", ConstraintMode.FIXED, value=float(v))

        # Constraints do usuário (maior precedência).
        cab_user = user.get(cab, {}) if isinstance(user, dict) else {}
        if isinstance(cab_user, dict):
            for var, data in cab_user.items():
                c = _constraint_from_dict(cab, var, data)
                if c is not None:
                    merged[var] = c

        if merged:
            per_cab[cab] = merged

    return ConstraintSet(per_cab=per_cab)


__all__ = [
    "ConstraintMode", "DesignConstraint", "ConstraintSet", "constraint",
    "derive_constraints", "VARIABLE_UNITS",
]
