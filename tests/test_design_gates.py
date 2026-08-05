"""Testes — gates reais de convergência do Goal-Driven Design Loop (3.x).

Cobre o módulo ``design/gates.py`` (mínimos por disciplina + verdict) e a
integração no ``OptimizationEngine``: sem gates, o loop converge com disciplina
abaixo do mínimo (regressão da lacuna corrigida); com gates, a convergência exige
verdict APROVADO E mínimos por goal; e o Optimization Report expõe ação + efeito
medido + motivos por iteração (transparência do loop).
"""
from config.profile import default_profile

from design.gates import (
    DEFAULT_MIN_SCORES,
    resolve_min_scores,
    gate_failures,
    convergence_gate,
)
from design.optimization import OptimizationEngine
from design.report import optimization_report, render_optimization_text
from design.synthesis import SynthesisEngine


# ── gates puros ──────────────────────────────────────────────────────────────

def test_resolve_min_scores_override_wins():
    assert resolve_min_scores("hifi", {"acoustic": 99})["acoustic"] == 99
    assert resolve_min_scores("hifi")["acoustic"] == DEFAULT_MIN_SCORES["acoustic"]
    assert resolve_min_scores("hifi", {}) == {}
    assert resolve_min_scores("unknown_goal")["acoustic"] == DEFAULT_MIN_SCORES["acoustic"]


def test_gate_failures_empty_when_above_min():
    report = _sat_report()
    assert gate_failures(report, goal="hifi") == []


def test_gate_failures_detect_low_discipline():
    report = _sat_report(manufacturing=50)
    fails = gate_failures(report, goal="hifi")
    assert any("manufacturing" in f for f in fails)
    assert convergence_gate(report, goal="hifi") is False


def test_gate_failures_detect_verdict():
    report = _sat_report(verdict="REQUER REVISÃO")
    fails = gate_failures(report, goal="hifi")
    assert any("verdict" in f for f in fails)


def _sat_report(manufacturing: float = 90.0, verdict: str = "APROVADO"):
    """EvaluationReport sintético (sem posições) para testar os gates."""
    from acoustic.report_builder import build_overall, EngineeringVerdict, EvaluationReport

    overall = build_overall(
        acoustic_score=85.0, structural_score=90.0, electrical_score_v=75.0,
        manufacturing_score=manufacturing, cost_score=80.0,
    )
    return EvaluationReport(
        goal="hifi", positions=[], system=None, overall=overall,
        verdict=EngineeringVerdict(status=verdict),
    )


# ── OptimizationEngine: convergência por gates ──────────────────────────────

def test_free_converges_only_when_gates_pass():
    p = default_profile()
    p.design.mode = "free"
    # Default hifi: acústica inicial 78 < 80 → muta até convergir (gates).
    r = OptimizationEngine(p).optimize("satellite")
    assert r.reason == "converged"
    assert r.converged is True
    assert r.reasons == []


def test_free_no_gates_converges_immediately():
    p = default_profile()
    p.design.mode = "free"
    r = OptimizationEngine(p, min_scores={}).optimize("satellite")
    assert r.reason == "converged"
    assert len(r.history) == 1


def test_stall_reports_converged_false_and_reasons():
    p = default_profile()
    p.design.mode = "free"
    # Gate impossível de atingir: exigimos manufacturing > 99 (nunca ocorre).
    r = OptimizationEngine(p, min_scores={"manufacturing": 100, "acoustic": 0,
                                          "structural": 0, "electrical": 0, "cost": 0},
                           stall_limit=2).optimize("satellite")
    assert r.converged is False
    assert any("manufacturing" in m for m in r.reasons)


# ── Optimization Report: ação + efeito + motivos ────────────────────────────

def test_optimization_report_has_action_effect_and_acoustic():
    p = default_profile()
    p.design.mode = "free"
    r = OptimizationEngine(p).optimize("satellite")
    rep = optimization_report(r)
    assert rep["reason"] == "converged"
    assert rep["reasons"] == []
    assert len(rep["history"]) >= 2
    row2 = rep["history"][1]
    assert row2["action"].startswith("Ação:")
    assert "satellite.ΔQtc" in row2["effect"]
    assert row2["acoustic"]["satellite"]["volume_liters"] is not None


def test_optimization_text_reports_impossible_reasons():
    from design.constraints import ConstraintSet, DesignConstraint, ConstraintMode
    from design.intent import build_design_intent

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
    text = render_optimization_text(r)
    assert "infeasible" in text
    assert "inalcançável" in text
    assert "MOTIVOS" in text.upper()
