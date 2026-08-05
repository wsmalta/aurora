"""VariableState — derivação dos estados das variáveis de projeto.

Revisão v2 do plano (PLANO_GOAL_DESIGN_LOOP §3): substitui o bloco booleano
``free_vars`` por ``VariableState`` (AUTO / USER_DEFINED / LOCKED).

A derivação inicial **migra as flags atuais sem quebrar nada**:

- dimensão marcada em ``advanced_engineering[<cab>].custom_dimensions`` → USER_DEFINED;
- driver escolhido em ``profile.drivers[position]`` → USER_DEFINED;
- travessas: ``brace_auto=True`` → AUTO; senão USER_DEFINED;
- demais variáveis estruturais → AUTO.

O Optimization Engine nunca varia ``USER_DEFINED``/``LOCKED`` sem permissão explícita.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from config.system_topology import get_topology
from design.constraints import derive_constraints
from design.types import VariableState

# Variáveis estruturais reconhecidas por gabinete (usadas pelo loop 2.x)
STRUCTURAL_VARS = ("width", "height", "depth", "panel", "brace", "driver")


@dataclass
class FreedomState:
    """Liberdade de cada variável de cada caixa num dado momento.

    ``variables[cab_type][var] = VariableState``.
    """
    mode: str = "frozen"                 # frozen | free (de profile.design.mode)
    variables: dict[str, dict[str, VariableState]] = field(default_factory=dict)
    allow_driver_mutation: bool = False  # drivers só na 3.x (ficam bloqueados na 2.x)


def _cab_type_key(cab_type: str) -> str:
    return {
        "satellite": "satellite",
        "subwoofer": "subwoofer",
        "center": "center",
        "atmos": "atmos",
    }.get(cab_type, cab_type)


def derive_freedom(profile, constraints=None, allow_driver_mutation=None) -> FreedomState:
    """Deriva os estados de liberdade a partir das flags atuais do perfil.

    ``constraints`` (``ConstraintSet``, 3.x) é opcional e *reforça* o estado:
    variáveis FIXED/LOCKED do usuário viram ``VariableState.LOCKED`` (nunca mudam),
    mesmo que o perfil as marcasse como AUTO. Quando omitido, o ``ConstraintSet`` é
    derivado do próprio perfil (``profile.design.constraints`` + flags legadas).

    ``allow_driver_mutation`` (3.x): habilita a troca de driver pelo Optimization.
    Quando ``None``, deriva de ``profile.design.driver_auto``. Com driver_auto ativo,
    o driver escolhido no seletor deixa de travar a variável (``AUTO``).
    """
    if constraints is None:
        constraints = derive_constraints(profile)
    if allow_driver_mutation is None:
        allow_driver_mutation = bool(getattr(getattr(profile, "design", None),
                                             "driver_auto", False))
    mode = getattr(getattr(profile, "design", None), "mode", "frozen") or "frozen"
    adv = getattr(profile, "advanced_engineering", {}) or {}

    # Mapeia posições (positions) → cab_type, a partir da topologia.
    topo = get_topology(getattr(profile, "topology", "2.1"))
    pos_to_cab: dict[str, str] = {}
    cab_types: set[str] = set()
    for pos in getattr(topo, "positions", []):
        pos_to_cab[pos.name] = pos.cab_type
        cab_types.add(pos.cab_type)

    # Drivers escolhidos por posição.
    drivers = getattr(profile, "drivers", {}) or {}
    driver_set: set[str] = set()
    for pos_name, cab in pos_to_cab.items():
        drv = drivers.get(pos_name)
        if drv:
            driver_set.add(cab)

    variables: dict[str, dict[str, VariableState]] = {}
    for cab in cab_types:
        key = _cab_type_key(cab)
        cadv = adv.get(key, {}) or {}

        # Dimensões
        custom = bool(cadv.get("custom_dimensions"))
        dim_state = VariableState.USER_DEFINED if custom else VariableState.AUTO

        # Painel/espessura
        panel_state = VariableState.USER_DEFINED if cadv.get("wood_thickness") else VariableState.AUTO

        # Travessas
        brace_state = VariableState.AUTO if cadv.get("brace_auto") else VariableState.USER_DEFINED

        # Driver: com driver_auto, o driver é delegado ao otimizador (AUTO);
        # senão, driver escolhido no perfil fica USER_DEFINED (bloqueado).
        if allow_driver_mutation:
            driver_state = VariableState.AUTO
        else:
            driver_state = VariableState.USER_DEFINED if cab in driver_set else VariableState.AUTO

        states: dict[str, VariableState] = {
            "width": dim_state,
            "height": dim_state,
            "depth": dim_state,
            "panel": panel_state,
            "brace": brace_state,
            "driver": driver_state,
        }

        # 3.x: constraints do usuário reforçam o estado (FIXED/LOCKED nunca mudam),
        # convertendo AUTO → LOCKED (USER_DEFINED permanece bloqueado por default).
        if constraints is not None:
            for var in ("width", "height", "depth", "panel", "brace", "driver"):
                if constraints.is_blocking(key, var) and states[var] == VariableState.AUTO:
                    states[var] = VariableState.LOCKED

        variables[key] = states

    return FreedomState(
        mode=mode,
        variables=variables,
        allow_driver_mutation=allow_driver_mutation,
    )


def can_mutate(freedom: FreedomState, cab_type: str, var: str) -> bool:
    """O Optimization pode variar ``var`` na caixa ``cab_type``?

    - Nunca varia ``LOCKED``.
    - Só varia ``USER_DEFINED`` com permissão explícita (não há permissão na 2.x).
    - ``driver`` só muda se ``allow_driver_mutation`` (3.x).
    """
    if freedom.mode == "frozen":
        return False
    per_cab = freedom.variables.get(_cab_type_key(cab_type), {})
    st = per_cab.get(var)
    if st is None:
        return False
    if var == "driver" and not freedom.allow_driver_mutation:
        return False
    return st == VariableState.AUTO


__all__ = ["FreedomState", "derive_freedom", "can_mutate", "STRUCTURAL_VARS"]