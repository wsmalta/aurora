"""Testes — modelo de Design Constraints (3.x) e Design Intent.

Cobre o modelo FIXED/MIN/MAX/RANGE/TARGET/AUTO por variável (design/constraints.py),
a derivação a partir do perfil, o Design Intent (design/intent.py) como contrato de
entrada, o respeito às constraints no GeometrySolver/OptimizationEngine e o
diagnóstico de impossibilidade (stress test "Impossível. Motivos: ...").
"""
import pytest

from config.profile import default_profile

from design.constraints import (
    ConstraintMode,
    DesignConstraint,
    ConstraintSet,
    constraint,
    derive_constraints,
)
from design.intent import build_design_intent
from design.optimization import OptimizationEngine
from design.synthesis import SynthesisEngine
from design.types import SynthesisRequest
from design.freedom import derive_freedom, can_mutate, VariableState


# ── DesignConstraint (modos) ─────────────────────────────────────────────────

def test_constraint_modes_values():
    assert ConstraintMode.FIXED.value == "fixed"
    assert ConstraintMode.RANGE.value == "range"
    assert ConstraintMode.TARGET.value == "target"
    assert ConstraintMode.AUTO.value == "auto"


def test_constraint_bounds_per_mode():
    assert constraint("width", "fixed", value=220).bounds() == (220, 220)
    assert constraint("width", "min", min=180).bounds() == (180, None)
    assert constraint("width", "max", max=240).bounds() == (None, 240)
    assert constraint("width", "range", min=180, max=240).bounds() == (180, 240)
    c = constraint("volume", "target", target=32, tolerance=0.5)
    assert c.bounds() == (31.5, 32.5)
    assert constraint("width", "auto").bounds() == (None, None)


def test_constraint_violation():
    c = constraint("width", "fixed", value=220)
    assert c.violation(220) is None
    assert "!= fixo 220" in c.violation(221)
    r = constraint("height", "range", min=400, max=500)
    assert r.violation(450) is None
    assert "mínimo" in r.violation(350)
    assert "máximo" in r.violation(550)
    t = constraint("volume", "target", target=30, tolerance=0.5)
    assert t.violation(30.2) is None
    assert t.violation(31.0) is not None


def test_constraint_default_unit():
    assert constraint("width", "fixed", value=220).unit == "mm"
    assert constraint("volume", "target", target=30).unit == "L"


# ── ConstraintSet ────────────────────────────────────────────────────────────

def test_constraint_set_get_limits_free_dims():
    cs = ConstraintSet().set(
        "satellite",
        DesignConstraint("width", ConstraintMode.FIXED, value=200),
        DesignConstraint("height", ConstraintMode.RANGE, min=400, max=500),
    )
    assert cs.get("satellite", "width").mode == ConstraintMode.FIXED
    assert cs.limits("satellite", "height") == (400, 500)
    # FIXED bloqueia; RANGE continua mutável (dentro dos limites).
    assert cs.free_dims("satellite") == ["height", "depth"]
    assert cs.is_blocking("satellite", "width") is True
    assert cs.is_blocking("satellite", "depth") is False


def test_constraint_set_check_cab():
    cs = ConstraintSet().set(
        "satellite",
        DesignConstraint("width", ConstraintMode.FIXED, value=200),
    )
    assert cs.check_cab("satellite", {"width": 200}) == []
    assert cs.check_cab("satellite", {"width": 210}) != []


def test_constraint_set_pure_immutability():
    cs = ConstraintSet()
    cs2 = cs.set("satellite", DesignConstraint("width", ConstraintMode.FIXED, value=200))
    assert cs.per_cab == {}
    assert "satellite" in cs2.per_cab


# ── Derivação a partir do perfil ─────────────────────────────────────────────

def test_derive_constraints_from_legacy_flags():
    p = default_profile()
    p.advanced_engineering["satellite"]["custom_dimensions"] = True
    p.advanced_engineering["satellite"]["width"] = 220
    p.advanced_engineering["satellite"]["height"] = 480
    p.advanced_engineering["satellite"]["depth"] = 250
    cs = derive_constraints(p)
    assert cs.get("satellite", "width").mode == ConstraintMode.FIXED
    assert cs.get("satellite", "width").value == 220
    assert cs.get("satellite", "height").value == 480
    # wood_thickness presente por default → panel FIXED.
    assert cs.get("satellite", "panel").mode == ConstraintMode.FIXED
    # subwoofer sem custom_dimensions → sem constraints de dims.
    assert cs.get("subwoofer", "width") is None


def test_derive_constraints_from_user_dict():
    p = default_profile()
    p.design.constraints = {
        "satellite": {
            "width": {"mode": "fixed", "value": 200},
            "height": {"mode": "range", "min": 400, "max": 500},
        }
    }
    cs = derive_constraints(p)
    assert cs.get("satellite", "width").value == 200
    assert cs.limits("satellite", "height") == (400, 500)


# ── Integração com a liberdade (VariableState) ──────────────────────────────

def test_freedom_locks_constrained_dims():
    p = default_profile()
    p.design.mode = "free"
    p.design.constraints = {"satellite": {"width": {"mode": "fixed", "value": 200}}}
    f = derive_freedom(p)
    assert f.variables["satellite"]["width"] == VariableState.LOCKED
    assert can_mutate(f, "satellite", "width") is False
    assert can_mutate(f, "satellite", "depth") is True


# ── Design Intent ────────────────────────────────────────────────────────────

def test_build_design_intent_from_profile():
    p = default_profile()
    p.goal = "home_theater"
    intent = build_design_intent(p)
    assert intent.mode == "frozen"
    assert intent.goal == "home_theater"
    assert intent.priorities.get("acoustic", 0) > 0
    assert intent.constraints.per_cab.get("satellite", {}).get("panel") is not None


def test_intent_overrides_constraints_dict():
    p = default_profile()
    p.design.mode = "free"
    intent = build_design_intent(p, overrides={
        "constraints": {
            "satellite": {
                "width": {"mode": "fixed", "value": 210},
                "depth": {"mode": "max", "max": 260},
            }
        }
    })
    assert intent.constraints.get("satellite", "width").value == 210
    assert intent.constraints.limits("satellite", "depth") == (None, 260)


def test_intent_apply_sets_volume_target():
    p = default_profile()
    intent = build_design_intent(p, overrides={
        "constraints": {
            "satellite": {"volume": {"mode": "target", "target": 30.0, "tolerance": 0.5}}
        }
    })
    req = intent.apply(SynthesisRequest(goal=p.goal, cab_type="satellite", driver="", profile=p))
    assert req.target_volume_l == 30.0
    assert req.constraints is intent.constraints


# ── OptimizationEngine + GeometrySolver: constraints respeitadas ────────────

def _free_engine(**overrides):
    p = default_profile()
    p.design.mode = "free"
    return p


def test_geometry_solver_keeps_fixed_width_while_scaling():
    p = default_profile()
    cs = ConstraintSet().set(
        "satellite",
        DesignConstraint("width", ConstraintMode.FIXED, value=200),
    )
    req = SynthesisRequest(goal=p.goal, cab_type="satellite", driver="",
                           profile=p, target_volume_l=16.0, constraints=cs)
    cand = SynthesisEngine(p).run(req)
    spec = cand.specs["satellite"]
    assert spec.width == 200  # width FIXED nunca muda
    assert cand.volume_liters["satellite"] > 13.0


def test_loop_respects_fixed_width_and_height_range():
    p = default_profile()
    p.design.mode = "free"
    cs = ConstraintSet().set(
        "satellite",
        DesignConstraint("width", ConstraintMode.FIXED, value=200),
        DesignConstraint("height", ConstraintMode.RANGE, min=400, max=500),
    )
    r = OptimizationEngine(p, intent=build_design_intent(p, overrides={"constraints": cs})) \
        .optimize("satellite")
    final = r.final.specs["satellite"]
    assert final.width == 200
    assert 400 <= final.height <= 500
    # Nenhum candidato do histórico viola as constraints (descarte por default).
    for rec in r.history:
        spec = rec.candidate.specs["satellite"]
        assert spec.width == 200
        assert 400 <= spec.height <= 500


def test_stress_impossible_volume_target_reports_infeasible():
    p = default_profile()
    p.design.mode = "free"
    cs = ConstraintSet().set(
        "satellite",
        DesignConstraint("width", ConstraintMode.FIXED, value=200),
        DesignConstraint("height", ConstraintMode.MAX, max=470),
        DesignConstraint("depth", ConstraintMode.MAX, max=235),
        DesignConstraint("volume", ConstraintMode.TARGET, target=40.0, tolerance=0.5),
    )
    r = OptimizationEngine(p, intent=build_design_intent(p, overrides={"constraints": cs})) \
        .optimize("satellite")
    assert r.converged is False
    assert r.reason == "infeasible"
    assert any("inalcançável" in m for m in r.reasons)
    assert len(r.history) == 1  # detecção precoce, sem queimar iterações


def test_constraint_violating_candidate_is_discarded():
    p = default_profile()
    p.design.mode = "free"
    cs = ConstraintSet().set(
        "satellite",
        DesignConstraint("width", ConstraintMode.FIXED, value=200),
    )
    eng = OptimizationEngine(p, intent=build_design_intent(p, overrides={"constraints": cs}))
    # Candidato que viole a constraint NÃO é aceito por default.
    assert eng._constraints_violated(eng.engine.run(
        SynthesisRequest(goal=p.goal, cab_type="satellite", driver="", profile=p)), "satellite") == []


def test_design_intent_driver_policy_auto():
    p = default_profile()
    intent = build_design_intent(p, overrides={"driver_policy": "auto"})
    assert intent.driver_policy == "auto"
    req = intent.apply(SynthesisRequest(goal=p.goal, cab_type="satellite", driver="", profile=p))
    assert req.driver_auto is True
