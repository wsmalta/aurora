"""Testes — Fase A do Goal-Driven Design Loop (design/ + DesignConfig no perfil).

Cobre tipos centrais, registry de DesignRules (regras já existentes), derivação de
estado (VariableState) e a persistência do bloco ``design`` do perfil (frozen default).
"""
import pytest

from config.profile import ProjectProfile, default_profile, DesignConfig, _profile_to_dict, _dict_to_profile
from config.master_spec import SatelliteSpec, SubwooferSpec
from design.types import (
    VariableState, DesignConstraints, DesignCandidate, SuggestedAction,
    IterationRecord, DesignLoopResult,
)
from design.rules import DEFAULT_RULES, RuleViolation
from design.freedom import derive_freedom, can_mutate, FreedomState


# ── Tipos centrais ─────────────────────────────────────────────────────────────

def test_variable_state_enum_values():
    assert VariableState.AUTO.value == "auto"
    assert VariableState.USER_DEFINED.value == "user"
    assert VariableState.LOCKED.value == "locked"


def test_design_constraints_defaults_all_none():
    c = DesignConstraints()
    assert c.max_width is None
    assert c.max_height is None
    assert c.max_cost is None


def test_design_candidate_holds_synthesis_trail():
    p = default_profile()
    cand = DesignCandidate(
        profile=p,
        specs={"Front L/R": SatelliteSpec(), "Subwoofer": SubwooferSpec()},
        volume_liters={"Front L/R": 13.0},
        braces={"Front L/R": {"type": "horizontal", "qty": 2}},
        deriving=[
            "Driver escolhido (BOMBER6-100-4)",
            "Volume ideal (by goal) -> 13.0 L",
            "Corrigido espessura -> 12.6 L",
            "Volume líquido -> 12.1 L",
        ],
    )
    assert cand.deriving[-1].startswith("Volume líquido")
    assert cand.volume_liters["Front L/R"] == 13.0


def test_suggested_action_declares_physical_goal():
    a = SuggestedAction(var="depth", delta="volume +8%", target="qtc_target", priority=0)
    assert a.target == "qtc_target"
    # declara a meta física, não o milímetro
    assert "mm" not in a.delta


def test_typings_are_unique_objects():
    r1 = DesignLoopResult()
    r2 = DesignLoopResult()
    assert r1.history is not r2.history


# ── DesignRules (registry determinístico) ─────────────────────────────────────

def test_default_rules_satellite_ok_with_valid_spec():
    spec = SatelliteSpec()
    assert DEFAULT_RULES.check(spec, "satellite") == []


def test_default_rules_detect_thin_panel():
    spec = SatelliteSpec()
    spec.panel = 6.0
    violations = DEFAULT_RULES.check(spec, "satellite")
    assert any(v.rule == "panel_min" for v in violations)


def test_front_dupla_violation():
    spec = SatelliteSpec()
    spec.panel = 18.0
    spec.front = 18.0  # frente < 2× no builder, mas regra exige front >= panel
    assert DEFAULT_RULES.check(spec, "satellite") == []

    spec.front = 5.0  # front < panel -> violação (frente dupla)
    assert any(v.rule == "front_dupla" for v in DEFAULT_RULES.check(spec, "satellite"))


def test_subwoofer_drivers_out_of_bounds_detected():
    spec = SubwooferSpec()
    # driver_centers_x é propriedade computada (derivada da largura); forçamos o
    # rebaixo do driver a exceder os limites da câmara/gabinete.
    spec.driver_recess_diameter = spec.width  # Ø620 > largura da caixa 620 (raio 310 > 155)
    violations = DEFAULT_RULES.check(spec, "subwoofer")
    assert any(v.rule == "drivers_in_cab" for v in violations)


def test_rules_check_returns_ruleviolation():
    spec = SatelliteSpec()
    spec.panel = 4.0
    vs = DEFAULT_RULES.check(spec, "satellite")
    assert vs and isinstance(vs[0], RuleViolation)


def test_feasible_driver_false_in_2x():
    # drivers automáticos só na 3.x
    assert DEFAULT_RULES.feasible("driver", "satellite") is False
    assert DEFAULT_RULES.feasible("depth", "satellite") is True


# ── Freedom (VariableState) ───────────────────────────────────────────────────

def test_default_freedom_mode_frozen_no_mutation():
    p = default_profile()  # mode frozen
    f = derive_freedom(p)
    assert f.mode == "frozen"
    # em frozen, nada pode ser mutado
    assert can_mutate(f, "satellite", "depth") is False
    assert can_mutate(f, "subwoofer", "brace") is False


def test_freedom_dims_auto_when_no_custom_dimensions():
    p = default_profile()
    p.design.mode = "free"
    f = derive_freedom(p)
    assert f.variables["satellite"]["width"] == VariableState.AUTO


def test_freedom_dims_user_defined_when_custom():
    p = default_profile()
    p.design.mode = "free"
    p.advanced_engineering["satellite"]["custom_dimensions"] = True
    f = derive_freedom(p)
    assert f.variables["satellite"]["width"] == VariableState.USER_DEFINED
    # USER_DEFINED não é mutado sem permissão explícita (2.x)
    assert can_mutate(f, "satellite", "width") is False


def test_freedom_brace_auto_is_auto():
    p = default_profile()
    p.design.mode = "free"
    p.advanced_engineering["subwoofer"]["brace_auto"] = True
    f = derive_freedom(p)
    assert f.variables["subwoofer"]["brace"] == VariableState.AUTO
    assert can_mutate(f, "subwoofer", "brace") is True


def test_freedom_brace_manual_user_defined():
    p = default_profile()
    p.design.mode = "free"
    # brace_auto default False -> USER_DEFINED
    f = derive_freedom(p)
    assert f.variables["subwoofer"]["brace"] == VariableState.USER_DEFINED


def test_freedom_driver_blocked_in_2x():
    p = default_profile()
    p.design.mode = "free"
    f = derive_freedom(p)
    # drivers[position] presente -> USER_DEFINED, e não mutável na 2.x
    assert can_mutate(f, "satellite", "driver") is False


# ── Persistência do DesignConfig ──────────────────────────────────────────────

def test_design_default_frozen_round_trip():
    p = default_profile()
    assert p.design.mode == "frozen"
    assert p.design.max_iterations == 20
    assert p.design.stall_limit == 5
    assert p.design.allow_constraint_violation is False

    d = _profile_to_dict(p)
    p2 = _dict_to_profile(d.copy())
    assert isinstance(p2.design, DesignConfig)
    assert p2.design.mode == "frozen"
    assert p2.design.max_iterations == 20


def test_design_config_rebuilt_from_dict():
    p = default_profile()
    p.design.mode = "free"
    p.design.allow_constraint_violation = True
    p.design.max_iterations = 8
    p.design.stall_limit = 3
    d = _profile_to_dict(p)
    p2 = _dict_to_profile(d.copy())
    assert p2.design.mode == "free"
    assert p2.design.allow_constraint_violation is True
    assert p2.design.max_iterations == 8
    assert p2.design.stall_limit == 3