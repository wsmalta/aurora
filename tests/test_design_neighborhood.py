"""Testes — neighborhood search / múltiplas mutações simultâneas (3.x, PLANO §7/§11).

Cobre os parâmetros no ``DesignConfig`` (neighborhood_enabled/size/mutations_max),
a extensão do ``TargetBuilder`` (``scale``/``mutate_var`` no ``apply`` e o método
``neighbors``), o branch de neighborhood no ``OptimizationEngine`` (avalia N vizinhos
por iteração e aceita o melhor) e a transparência no Optimization Report.
"""
import pytest

from config.profile import DesignConfig, default_profile

from design.constraints import ConstraintMode, DesignConstraint, ConstraintSet
from design.freedom import can_mutate, derive_freedom
from design.intent import build_design_intent
from design.optimization import OptimizationEngine
from design.report import optimization_report, render_optimization_text
from design.synthesis import SynthesisEngine
from design.target_builder import TargetBuilder
from design.types import SuggestedAction, SynthesisRequest


def _free_profile(neighborhood_enabled=False, **overrides):
    p = default_profile()
    p.design.mode = "free"
    p.design.neighborhood_enabled = bool(neighborhood_enabled)
    for k, v in overrides.items():
        setattr(p, k, v)
    return p


def _request(profile, cab_type="satellite"):
    return SynthesisRequest(
        goal=getattr(profile, "goal", None) or "general",
        cab_type=cab_type,
        driver="",
        profile=profile,
    )


def _volume_action(priority=1):
    return SuggestedAction(var="volume", delta="+8% volume",
                           target="volume_target", priority=priority)


def _brace_action(priority=2):
    return SuggestedAction(var="brace", delta="reforçar",
                           target="structural_min", priority=priority)


# ── DesignConfig: parâmetros do neighborhood ────────────────────────────────

def test_design_config_neighborhood_defaults():
    dc = DesignConfig()
    assert dc.neighborhood_enabled is False
    assert dc.neighborhood_size == 4
    assert dc.mutations_max == 2


def test_design_config_neighborhood_round_trip():
    from config.profile import _dict_to_profile, _profile_to_dict

    p = default_profile()
    p.design.neighborhood_enabled = True
    p.design.neighborhood_size = 6
    p.design.mutations_max = 3
    p2 = _dict_to_profile(_profile_to_dict(p).copy())
    assert p2.design.neighborhood_enabled is True
    assert p2.design.neighborhood_size == 6
    assert p2.design.mutations_max == 3


# ── TargetBuilder.apply: scale e mutate_var (3.x) ───────────────────────────

def test_apply_volume_scale_doubles_step():
    p = _free_profile()
    b = TargetBuilder(p)
    req = _request(p)
    cand = SynthesisEngine(p).run(req)
    base = b.apply(req, _volume_action(), cand, cab_type="satellite")
    strong = b.apply(req, _volume_action(), cand, cab_type="satellite", scale=2.0)
    spec = cand.specs["satellite"]
    cur = spec.net_internal_volume_liters
    assert base.target_volume_l == pytest.approx(round(cur * 1.08, 2), abs=0.01)
    assert strong.target_volume_l == pytest.approx(round(cur * 1.16, 2), abs=0.01)
    assert strong.target_volume_l > base.target_volume_l


def test_apply_volume_mutate_var_forces_axis():
    p = _free_profile()
    b = TargetBuilder(p)
    req = _request(p)
    cand = SynthesisEngine(p).run(req)
    mut = b.apply(req, _volume_action(), cand, cab_type="satellite", mutate_var="height")
    assert mut.mutate_var == "height"


def test_apply_panel_scale_doubles_step():
    p = _free_profile()
    b = TargetBuilder(p)
    req = _request(p)
    cand = SynthesisEngine(p).run(req)
    base = b.apply(req, SuggestedAction(var="panel", delta="+2 mm",
                                        target="panel_min"), cand, cab_type="satellite")
    strong = b.apply(req, SuggestedAction(var="panel", delta="+2 mm",
                                          target="panel_min"), cand, cab_type="satellite",
                     scale=2.0)
    spec = cand.specs["satellite"]
    assert base.panel_thickness == pytest.approx(float(spec.panel) + b.PANEL_STEP_MM, abs=0.01)
    assert strong.panel_thickness == pytest.approx(float(spec.panel) + 2 * b.PANEL_STEP_MM, abs=0.01)


def test_apply_brace_scale_skips_levels():
    p = _free_profile()
    b = TargetBuilder(p)
    req = _request(p)
    cand = SynthesisEngine(p).run(req)
    one = b.apply(req, _brace_action(), cand, cab_type="satellite")
    two = b.apply(req, _brace_action(), cand, cab_type="satellite", scale=2.0)
    ov1 = (one.brace_override or {}).get("satellite", {})
    ov2 = (two.brace_override or {}).get("satellite", {})
    assert ov1["brace_type"] != ov2["brace_type"]


# ── TargetBuilder.neighbors (vizinhança determinística) ─────────────────────

def test_neighbors_returns_multiple_distinct_candidates():
    p = _free_profile()
    b = TargetBuilder(p)
    req = _request(p)
    cand = SynthesisEngine(p).run(req)
    nb = b.neighbors(req, [_volume_action(), _brace_action()], cand, "satellite")
    assert len(nb) >= 2
    vols = {r.target_volume_l for r, _ in nb if r.target_volume_l}
    assert len(vols) >= 2  # single + variações de intensidade/dimensão


def test_neighbors_is_deterministic():
    p = _free_profile()
    b = TargetBuilder(p)
    req = _request(p)
    cand = SynthesisEngine(p).run(req)
    actions = [_volume_action(), _brace_action()]
    keys = lambda nb: [(r.target_volume_l, r.panel_thickness, repr(r.brace_override),
                        r.mutate_var) for r, _ in nb]
    assert keys(b.neighbors(req, actions, cand, "satellite")) \
        == keys(b.neighbors(req, actions, cand, "satellite"))


def test_neighbors_includes_single_fallback():
    p = _free_profile()
    b = TargetBuilder(p)
    req = _request(p)
    cand = SynthesisEngine(p).run(req)
    nb = b.neighbors(req, [_volume_action()], cand, "satellite")
    single = b.apply(req, _volume_action(), cand, cab_type="satellite")
    assert any(r.target_volume_l == single.target_volume_l for r, _ in nb)


def test_neighbors_combines_simultaneous_mutations():
    p = _free_profile()
    b = TargetBuilder(p)
    req = _request(p)
    cand = SynthesisEngine(p).run(req)
    actions = [_volume_action(), _brace_action()]
    nb = b.neighbors(req, actions, cand, "satellite", mutations_max=2)
    combined = [r for r, _ in nb if r.target_volume_l
                and (r.brace_override or {}).get("satellite")]
    assert combined, "esperava um vizinho com volume + travessa simultâneos"


def test_neighbors_empty_without_actions():
    p = _free_profile()
    b = TargetBuilder(p)
    req = _request(p)
    cand = SynthesisEngine(p).run(req)
    assert b.neighbors(req, [], cand, "satellite") == []


def test_neighbors_cap_respects_size():
    p = _free_profile()
    b = TargetBuilder(p)
    req = _request(p)
    cand = SynthesisEngine(p).run(req)
    nb = b.neighbors(req, [_volume_action(), _brace_action()], cand, "satellite", size=2)
    assert len(nb) == 2


# ── OptimizationEngine: branch de neighborhood ──────────────────────────────

def test_neighborhood_loop_converges_and_reports():
    p = _free_profile(neighborhood_enabled=True)
    r = OptimizationEngine(p).optimize("satellite")
    assert r.reason == "converged"
    assert r.converged is True
    assert r.neighborhood is True
    assert r.neighbors_evaluated > 0
    assert len(r.history) >= 2
    # Report expõe o neighborhood.
    rep = optimization_report(r)
    assert rep["neighborhood"] is True
    assert rep["neighbors_evaluated"] > 0
    assert "Neighborhood: SIM" in render_optimization_text(r)


def test_neighborhood_disabled_preserves_single_mutation():
    p = _free_profile()  # neighborhood_enabled default False
    r = OptimizationEngine(p).optimize("satellite")
    assert r.neighborhood is False
    assert r.neighbors_evaluated == 0


def test_neighborhood_walks_until_unreachable_gate():
    p = _free_profile(neighborhood_enabled=True)
    mins = {"acoustic": 100.0, "structural": 0, "electrical": 0,
            "manufacturing": 0, "cost": 0}
    r = OptimizationEngine(p, min_scores=mins, stall_limit=4).optimize("satellite")
    assert r.converged is False
    assert r.reason in ("stall", "max_iterations")
    assert r.neighbors_evaluated > 0
    assert any("acoustic" in m for m in r.reasons)


def test_neighborhood_respects_constraints():
    p = _free_profile(neighborhood_enabled=True)
    cs = ConstraintSet().set(
        "satellite",
        DesignConstraint("width", ConstraintMode.FIXED, value=200),
    )
    r = OptimizationEngine(p, intent=build_design_intent(p, overrides={"constraints": cs})) \
        .optimize("satellite")
    for rec in r.history:
        spec = rec.candidate.specs["satellite"]
        assert spec.width == 200  # nenhum vizinho violador foi aceito
    assert r.final.specs["satellite"].width == 200


def test_neighborhood_frozen_never_mutates():
    p = default_profile()
    p.design.mode = "frozen"
    p.design.neighborhood_enabled = True
    r = OptimizationEngine(p).optimize("satellite")
    assert r.reason == "frozen"
    assert len(r.history) == 1
    assert r.neighbors_evaluated == 0
