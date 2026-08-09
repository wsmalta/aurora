"""Testes — seleção automática de drivers no Design Loop (3.x, driver_auto).

Cobre a liberação do ``driver`` no ``derive_freedom`` quando ``driver_auto``,
a escada determinística de drivers no ``TargetBuilder``/``OptimizationEngine``
(ele avança mesmo com mutação rejeitada), a convergência quando o melhor driver
satisfaz os gates e a preservação do modo frozen (nunca troca driver).
"""
import pytest

from config.profile import default_profile

from design.freedom import derive_freedom, can_mutate, VariableState
from design.intent import build_design_intent
from design.optimization import OptimizationEngine, _physical_target, _PHYSICAL_ACTIONS
from design.synthesis import SynthesisEngine
from design.target_builder import TargetBuilder, _driver_key_from_delta
from design.types import SynthesisRequest, SuggestedAction


def _free_profile(driver_auto: bool = True):
    p = default_profile()
    p.design.mode = "free"
    p.design.driver_auto = driver_auto
    return p


# ── liberdade do driver ─────────────────────────────────────────────────────

def test_freedom_driver_auto_unlocks_driver():
    p = _free_profile(driver_auto=True)
    f = derive_freedom(p)
    assert f.allow_driver_mutation is True
    assert f.variables["satellite"]["driver"] == VariableState.AUTO
    assert can_mutate(f, "satellite", "driver") is True


def test_freedom_default_driver_still_locked():
    p = _free_profile(driver_auto=False)
    f = derive_freedom(p)
    assert f.allow_driver_mutation is False
    assert can_mutate(f, "satellite", "driver") is False


def test_freedom_driver_auto_derives_from_profile():
    p = default_profile()  # driver_auto=False por default
    assert derive_freedom(p).allow_driver_mutation is False


def test_physical_target_driver_is_selection():
    assert _physical_target("driver") == "driver_selection"
    assert "driver_selection" in _PHYSICAL_ACTIONS


# ── TargetBuilder: escada de drivers ────────────────────────────────────────

def test_driver_key_from_delta_parses():
    assert _driver_key_from_delta("melhorar acoustic (driver: UM8-22)") == "UM8-22"
    assert _driver_key_from_delta("volume +8%") is None


def test_target_builder_next_driver_advances_ladder():
    p = _free_profile()
    cand = SynthesisEngine(p).run(SynthesisRequest(
        goal=p.goal, cab_type="satellite", driver="", profile=p, driver_auto=True))
    spec = cand.specs["satellite"]
    req = SynthesisRequest(goal=p.goal, cab_type="satellite", driver="",
                           profile=p, driver_auto=True)
    first = TargetBuilder(p)._next_driver("satellite", spec, req)
    assert first is not None
    second_req = SynthesisRequest(goal=p.goal, cab_type="satellite", driver=first,
                                  profile=p, driver_auto=True)
    second = TargetBuilder(p)._next_driver("satellite", spec, second_req)
    assert second is not None
    assert second != first  # ranking não se repete


def test_target_builder_apply_driver_selection():
    p = _free_profile()
    cand = SynthesisEngine(p).run(SynthesisRequest(
        goal=p.goal, cab_type="satellite", driver="", profile=p, driver_auto=True))
    req = SynthesisRequest(goal=p.goal, cab_type="satellite", driver="",
                           profile=p, driver_auto=True)
    act = SuggestedAction(var="driver", delta="melhorar acoustic (driver: UM8-22)",
                          target="driver_selection", priority=-1)
    new = TargetBuilder(p).apply(req, act, cand, cab_type="satellite")
    assert new.driver == "UM8-22"
    assert new.driver_auto is True
    assert any("driver" in d for d in new.deriving)


def test_target_builder_driver_selection_exhausted_returns_request():
    p = _free_profile()
    cand = SynthesisEngine(p).run(SynthesisRequest(
        goal=p.goal, cab_type="satellite", driver="", profile=p, driver_auto=True))
    spec = cand.specs["satellite"]
    # Último do ranking → próximo é None → apply devolve o request intacto.
    from acoustic.evaluation import ListeningGoal, recommend_best_drivers
    recs = recommend_best_drivers(13.0, ListeningGoal.from_profile(p.goal))
    last_key = recs[-1]["driver_key"]
    req = SynthesisRequest(goal=p.goal, cab_type="satellite", driver=last_key,
                           profile=p, driver_auto=True)
    assert TargetBuilder(p)._next_driver("satellite", spec, req) is None
    # delta sem chave explícita → fallback para a escada (esgotada) → request intacto.
    act = SuggestedAction(var="driver", delta="melhorar acoustic (driver)",
                          target="driver_selection", priority=-1)
    new = TargetBuilder(p).apply(req, act, cand, cab_type="satellite")
    assert new is req


# ── OptimizationEngine: convergência por driver ─────────────────────────────

def test_driver_auto_converges_when_best_driver_passes_gates():
    p = _free_profile()
    r = OptimizationEngine(p).optimize("satellite")
    # O melhor driver recomendado já passa os gates hifi na 1ª iteração.
    assert r.reason == "converged"
    assert r.converged is True
    assert r.history[0].scores["acoustic"] >= 80
    assert len(r.history) == 1


def test_driver_auto_walks_ladder_when_gate_unreachable():
    p = _free_profile()
    mins = {"acoustic": 100.0, "structural": 0, "electrical": 0,
            "manufacturing": 0, "cost": 0}
    r = OptimizationEngine(p, min_scores=mins, stall_limit=6).optimize("satellite")
    assert r.converged is False
    assert r.reason in ("stall", "max_iterations")
    # A escada tentou drivers DIFERENTES (avança mesmo com rejeição).
    tried = [getattr(rec.candidate.drivers.get("satellite"), "name", "")
             for rec in r.history[1:]]
    distinct = [t for t in tried if t]
    assert len(set(distinct)) >= 3
    # Cada mutação declarou a meta driver_selection.
    driver_actions = [rec.action.delta for rec in r.history if getattr(rec.action, "target", None) == "driver_selection"]
    assert driver_actions
    # Motivos incluem o gate acústico (diagnóstico honesto).
    assert any("acoustic" in m for m in r.reasons)


def test_driver_auto_mutation_changes_driver_across_history():
    p = _free_profile()
    mins = {"acoustic": 100.0, "structural": 0, "electrical": 0,
            "manufacturing": 0, "cost": 0}
    r = OptimizationEngine(p, min_scores=mins, stall_limit=4).optimize("satellite")
    names = [getattr(rec.candidate.drivers.get("satellite"), "name", "")
             for rec in r.history]
    assert len({n for n in names if n}) >= 3


def test_driver_auto_frozen_never_mutates():
    p = default_profile()
    p.design.mode = "frozen"
    p.design.driver_auto = True
    r = OptimizationEngine(p).optimize("satellite")
    assert r.reason == "frozen"
    assert len(r.history) == 1
    assert getattr(r.history[0].candidate.drivers.get("satellite"), "name", None) \
        == getattr(r.final.drivers.get("satellite"), "name", None)


# ── intent ↔ driver_policy ──────────────────────────────────────────────────

def test_intent_driver_policy_auto_enables_mutation():
    p = _free_profile(driver_auto=True)
    intent = build_design_intent(p)
    assert intent.driver_policy == "auto"
    eng = OptimizationEngine(p)
    assert eng._freedom().allow_driver_mutation is True


def test_intent_driver_policy_fixed_keeps_driver_locked():
    p = _free_profile(driver_auto=False)
    assert build_design_intent(p).driver_policy == "fixed"
    eng = OptimizationEngine(p)
    assert eng._freedom().allow_driver_mutation is False
