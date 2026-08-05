"""Testes da inversão plena driver/volume/Qtc/dimensões (3.x, Núcleo 3.0).

O objetivo físico Qtc (constraint ``qtc`` TARGET explícita OU pico da curva do
goal) é invertido em volume líquido (``acoustic.calculations.volume_for_qtc``),
que o GeometrySolver converte em geometria. Cobre:
- ``volume_for_qtc`` (inversão pura da caixa selada; None quando Qtc<=Qts).
- ``TargetBuilder._goal_qtc_target`` (picos hifi ≈0.7 / home_theater ≈0.9).
- ``apply`` com ``qtc_target`` → target_volume_l = Vas / ((Qtc/Qts)^2 − 1).
- Loop convergindo para o Qtc alvo (constraint TARGET), com supressão de
  ``volume_target`` quando a constraint ``qtc`` TARGET está ativa.
- Fallback ``qtc_target`` fisicamente impossível (Qtc<=Qts) não gera no-op.
"""
import pytest

from acoustic.calculations import sealed_box, volume_for_qtc
from config.profile import default_profile
from design.constraints import ConstraintMode, DesignConstraint, ConstraintSet
from design.intent import build_design_intent
from design.optimization import OptimizationEngine
from design.target_builder import TargetBuilder
from design.types import SuggestedAction, SynthesisRequest


def _free_profile(**overrides):
    p = default_profile()
    p.design.mode = "free"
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


# ── inversão pura da caixa selada ────────────────────────────────────────────
def test_volume_for_qtc_inverts_sealed_box():
    from acoustic.calculator import DRIVERS

    d = DRIVERS["DCS255-4"]  # qts 0.45, vas 86 L
    target = 0.9
    vb = volume_for_qtc(d, target)
    assert vb is not None
    expected = d.vas / ((target / d.qts) ** 2 - 1.0)
    assert vb == pytest.approx(expected, rel=1e-3)  # volume_for_qtc arredonda p/ 2 casas
    # verificação inversa: caixa selada nesse volume reproduz o Qtc alvo
    assert sealed_box(d, vb).qtc == pytest.approx(target, abs=1e-3)


def test_volume_for_qtc_none_when_below_or_equal_qts():
    from acoustic.calculator import DRIVERS

    d = DRIVERS["BOMBER6-100-4"]  # qts 1.07
    assert volume_for_qtc(d, 0.7) is None      # alvo abaixo do Qts
    assert volume_for_qtc(d, d.qts) is None    # igual ao Qts → divisão por zero
    assert volume_for_qtc(d, d.qts - 0.1) is None
    assert volume_for_qtc(d, 0.0) is None      # alvo não-positivo


def test_volume_for_qtc_none_on_invalid_driver():
    from types import SimpleNamespace

    bogus = SimpleNamespace(qts=None, vas=10.0)
    assert volume_for_qtc(bogus, 0.8) is None
    assert volume_for_qtc(None, 0.8) is None
    assert volume_for_qtc(object(), None) is None


# ── pico da curva por goal (fallback sem constraint explícita) ───────────────
def test_goal_qtc_target_uses_curve_peak():
    b = TargetBuilder(_free_profile())
    assert b._goal_qtc_target("hifi") == pytest.approx(0.7)
    assert b._goal_qtc_target("home_theater") == pytest.approx(0.9)
    assert b._goal_qtc_target("studio") == pytest.approx(0.6)


# ── TargetBuilder.apply com qtc_target ──────────────────────────────────────
def test_apply_qtc_target_sets_volume_from_driver():
    p = _free_profile()
    b = TargetBuilder(p)
    req = _request(p)
    cand = OptimizationEngine(p).engine.run(req)
    d = cand.drivers["satellite"]  # BOMBER6-100-4 (qts 1.07)
    action = SuggestedAction(var="qtc", delta="?",
                             target="qtc_target", priority=-1)

    # com um alvo ALCANÇÁVEL (acima do Qts) via request.target_qtc
    achievable = 1.3
    req.target_qtc = achievable
    new = b.apply(req, action, cand, cab_type="satellite")
    assert new is not req
    expected = d.vas / ((achievable / d.qts) ** 2 - 1.0)
    assert new.target_volume_l == pytest.approx(expected, rel=1e-3)
    assert new.mutate_var in ("depth", "height", "width")
    assert any("qtc_target" in dd for dd in new.deriving)


def test_apply_qtc_target_noop_when_impossible():
    p = _free_profile()
    b = TargetBuilder(p)
    req = _request(p)
    cand = OptimizationEngine(p).engine.run(req)
    req.target_qtc = 0.5  # abaixo do Qts do BOMBER6 (1.07)
    action = SuggestedAction(var="qtc", delta="?", target="qtc_target", priority=-1)
    assert b.apply(req, action, cand, cab_type="satellite") is req
    assert not b.feasible(action, candidate=cand, cab_type="satellite", request=req)


def test_feasible_qtc_target_requires_achievable_target():
    p = _free_profile()
    b = TargetBuilder(p)
    req = _request(p)
    cand = OptimizationEngine(p).engine.run(req)
    d = cand.drivers["satellite"]
    action = SuggestedAction(var="qtc", delta="?", target="qtc_target", priority=-1)

    req.target_qtc = d.qts + 0.2
    assert b.feasible(action, candidate=cand, cab_type="satellite", request=req)
    req.target_qtc = d.qts - 0.1
    assert not b.feasible(action, candidate=cand, cab_type="satellite", request=req)
    # sem request/driver resolvido → alvo via goal; hifi 0.7 < Qts → infeasível
    assert not b.feasible(action, candidate=cand, cab_type="satellite")


# ── loop com constraint ``qtc`` TARGET (inversão plena) ─────────────────────
def test_loop_converges_to_qtc_target_constraint():
    p = _free_profile()
    p.design.max_iterations = 10
    cs = ConstraintSet().set(
        "satellite",
        DesignConstraint("qtc", ConstraintMode.TARGET, target=1.25, tolerance=0.03),
    )
    intent = build_design_intent(p, overrides={"constraints": cs})
    r = OptimizationEngine(p, intent=intent).optimize("satellite")
    assert r.converged
    assert r.reason == "converged"
    final_qtc = r.final.acoustic["satellite"].get("qtc")
    assert abs(final_qtc - 1.25) <= 0.03
    # o último passo foi a inversão Qtc→volume (não crescimento de volume cego)
    assert r.history[-1].action is not None
    assert r.history[-1].action.target == "qtc_target"
    # volume final corresponde à inversão: Vas / ((Qtc/Qts)^2 − 1)
    d = r.final.drivers["satellite"]
    expected = d.vas / ((final_qtc / d.qts) ** 2 - 1.0)
    assert r.final.acoustic["satellite"].get("volume_liters") == pytest.approx(expected, rel=0.02)


def test_qtc_target_constraint_suppresses_volume_target():
    p = _free_profile()
    cs = ConstraintSet().set(
        "satellite",
        DesignConstraint("qtc", ConstraintMode.TARGET, target=1.25, tolerance=0.03),
    )
    intent = build_design_intent(p, overrides={"constraints": cs})
    eng = OptimizationEngine(p, intent=intent)
    req = SynthesisRequest(goal=intent.goal, cab_type="", driver="", profile=p)
    req = intent.apply(req)
    cand = eng.engine.run(req)
    rep = eng.engine.evaluate(cand)
    failures = eng._gate_failures(rep)
    actions = eng._decide_actions(rep, failures, "satellite", TargetBuilder(p),
                                  current=cand, current_request=req)
    assert actions
    # qtc_constrained ativo → nenhuma ação de volume cego compete com o Qtc
    assert all(a.target != "volume_target" for a in actions)
    assert any(a.target == "qtc_target" for a in actions)


def test_loop_qtc_target_unachievable_reports_locked_not_noop():
    p = _free_profile()
    p.design.max_iterations = 6
    cs = ConstraintSet().set(
        "satellite",
        DesignConstraint("qtc", ConstraintMode.TARGET, target=0.5, tolerance=0.05),
    )
    intent = build_design_intent(p, overrides={"constraints": cs})
    r = OptimizationEngine(p, intent=intent).optimize("satellite")
    # alvo Qtc 0.5 < Qts 1.07 é impossível → não pode convergir; e não gera no-op
    assert not r.converged
    assert r.reason in ("no_actions", "locked", "stall", "max_iterations")
    # todas as iterações após a inicial aplicaram mutação real (nada de no-op)
    for h in r.history[1:]:
        assert getattr(h.candidate, "deriving", []) != []


def test_neighborhood_with_qtc_constraint_converges():
    p = _free_profile()
    p.design.max_iterations = 10
    p.design.neighborhood_enabled = True
    p.design.neighborhood_size = 3
    cs = ConstraintSet().set(
        "satellite",
        DesignConstraint("qtc", ConstraintMode.TARGET, target=1.25, tolerance=0.03),
    )
    intent = build_design_intent(p, overrides={"constraints": cs})
    r = OptimizationEngine(p, intent=intent).optimize("satellite")
    assert r.neighborhood is True
    assert r.neighbors_evaluated >= 1
    assert r.converged
    final_qtc = r.final.acoustic["satellite"].get("qtc")
    assert abs(final_qtc - 1.25) <= 0.03
