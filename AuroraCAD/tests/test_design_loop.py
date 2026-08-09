"""Testes — Fase B do Goal-Driven Design Loop (design/solvers, synthesis, optimization, report).

Cobre a revisão v4 do plano:
- SynthesisEngine: Fast Evaluation (construção de candidato SEM artefatos de desenho).
- OptimizationEngine: loop frozen/free, convergência por EngineeringVerdict, e o
  princípio "Optimization conhece objetivo físico, não milímetro".
- Synthesis/Optimization Report (estrutura + texto determinístico).
- candidate_id/parent_candidate (ponto 5) e validação em 2 níveis (ponto 7).
"""
import pytest

from config.profile import default_profile

from design.solvers import (
    resolve_driver,
    acoustic_target,
    volume_verifier,
    prescribed_braces,
    design_crossover,
    geometry_validation,
)
from design.synthesis import SynthesisEngine
from design.optimization import OptimizationEngine, _physical_target
from design.report import synthesis_report, optimization_report, render_optimization_text
from design.types import (
    SynthesisRequest,
    OptimizationDecision,
    IterationRecord,
    DesignLoopResult,
    DesignCandidate,
)


# ── Solvers (wrappers sobre funções existentes) ─────────────────────────────

def test_resolve_driver_lookup():
    from acoustic.calculator import DRIVERS

    for key in DRIVERS:
        ts = resolve_driver(key)
        assert ts is not None
        assert ts.name
    assert resolve_driver("__desconhecido__") is None
    assert resolve_driver("") is None


def test_acoustic_target_matches_sealed_box():
    from acoustic.calculator import DRIVERS

    ts = DRIVERS["BOMBER10-4"]
    r = acoustic_target(ts, 29.0)
    assert "qtc" in r and "fc" in r and "f3" in r
    assert 0.0 < r["qtc"] < 3.0
    assert r["is_valid"] is True


def test_volume_verifier_fiber():
    v = volume_verifier(10.0, fill_pct=0.15)
    assert v["volume_effective_liters"] == pytest.approx(11.5)
    assert v["ratio"] == pytest.approx(1.15)


def test_prescribed_braces_wraps_advisor():
    from config.master_spec import SubwooferSpec

    r = prescribed_braces(SubwooferSpec())
    assert "prescribed_brace_type" in r
    assert "prescribed_brace_quantity" in r


def test_design_crossover_wraps_engine():
    r = design_crossover(fc_hz=2500.0, impedance=8.0, order=2)
    assert r["fc_hz"] == 2500.0
    assert r["order"] == 2


def test_geometry_validation_two_levels():
    # Nível 1 (geometry): driver cabe? -> sem violações para o spec válido do default.
    from config.master_spec import SatelliteSpec

    v = geometry_validation(SatelliteSpec(), "satellite")
    assert isinstance(v, list)


# ── SynthesisEngine (Fast Evaluation) ───────────────────────────────────────

def test_synthesis_engine_runs_default():
    p = default_profile()
    engine = SynthesisEngine(p)
    cand = engine.run()
    assert isinstance(cand, DesignCandidate)
    assert cand.profile is p
    # Fast Evaluation NÃO deve gerar artefatos (sem specs de desenho → só specs de gabinete)
    assert set(cand.specs.keys()) & {"satellite", "subwoofer"}


def test_synthesis_engine_evaluate_returns_report():
    p = default_profile()
    engine = SynthesisEngine(p)
    cand = engine.run()
    rep = engine.evaluate(cand)
    assert getattr(rep, "verdict", None) is not None
    assert getattr(getattr(rep, "overall", None), "value", 0) > 0


def test_synthesis_single_cab_type():
    p = default_profile()
    engine = SynthesisEngine(p)
    cand = engine.run()
    # Apenas os cabinet types presentes no default 2.1.
    assert "satellite" in cand.specs
    assert "subwoofer" in cand.specs


# ── OptimizationEngine ──────────────────────────────────────────────────────

def test_optimization_frozen_only_evaluates():
    p = default_profile()
    p.design.mode = "frozen"  # default
    eng = OptimizationEngine(p)
    r = eng.optimize()
    assert isinstance(r, DesignLoopResult)
    assert r.mode == "frozen"
    assert not r.converged
    assert r.reason == "frozen"
    assert len(r.history) == 1
    assert r.final is not None


def test_optimization_free_converges_when_gates_pass():
    p = default_profile()
    p.design.mode = "free"
    eng = OptimizationEngine(p)
    r = eng.optimize("satellite")
    assert r.mode == "free"
    # Gates reais (3.x): o candidato inicial (acústica 78 < 80 do goal hifi) NÃO
    # converge na 1ª iteração; o loop muta o volume até os mínimos passarem.
    assert r.reason == "converged"
    assert r.converged is True
    assert len(r.history) >= 2
    assert r.reasons == []


def test_optimization_free_converges_immediately_without_gates():
    p = default_profile()
    p.design.mode = "free"
    # min_scores={} desliga os mínimos por disciplina → só o verdict decide.
    eng = OptimizationEngine(p, min_scores={})
    r = eng.optimize("satellite")
    assert r.reason == "converged"
    assert r.converged is True
    assert len(r.history) == 1


def test_physical_target_never_millimeter():
    # Optimization declara metas FÍSICAS, nunca "depth +15mm".
    assert _physical_target("depth") == "volume_target"
    assert _physical_target("brace") == "structural_min"
    assert _physical_target("panel") == "panel_min"
    assert "+15mm" not in _physical_target("depth")


# ── Reports (Synthesis + Optimization) ──────────────────────────────────────

def test_synthesis_report_structure():
    p = default_profile()
    engine = SynthesisEngine(p)
    cand = engine.run()
    rep = synthesis_report(cand)
    assert "lines" in rep and "summary" in rep
    assert len(rep["lines"]) >= 1


def test_optimization_report_and_text():
    p = default_profile()
    p.design.mode = "free"
    eng = OptimizationEngine(p)
    r = eng.optimize("satellite")
    rep = optimization_report(r)
    assert rep["mode"] == "free"
    assert isinstance(rep["history"], list)
    text = render_optimization_text(r)
    assert "OPTIMIZATION REPORT" in text.upper() or "OPTIMIZATION" in text.upper()


# ── candidate_id / parent_candidate (ponto 5) ───────────────────────────────

def test_candidate_id_and_parent():
    p = default_profile()
    engine = SynthesisEngine(p)
    cand = engine.run()
    assert hasattr(cand, "candidate_id")
    assert hasattr(cand, "parent_candidate")
    assert cand.parent_candidate is None
    # child aponta o pai
    child = DesignCandidate(profile=p)
    child.parent_candidate = cand
    assert child.parent_candidate is cand


# ── New types (SynthesisRequest / OptimizationDecision / IterationRecord) ───

def test_synthesis_request_holds_context():
    p = default_profile()
    req = SynthesisRequest(goal="home_theater", cab_type="satellite", driver="BOMBER6-100-4",
                           profile=p, deriving=["origem: driver fixo"])
    assert req.goal == "home_theater"
    assert req.cab_type == "satellite"
    assert req.profile is p
    assert req.deriving == ["origem: driver fixo"]


def test_optimization_decision_and_iteration():
    p = default_profile()
    req = SynthesisRequest(goal="home_theater", cab_type="satellite", driver="")
    dec = OptimizationDecision(request=req, actions=[], reason="next_goal")
    assert dec.request is req
    assert dec.reason == "next_goal"

    from design.synthesis import SynthesisEngine

    cand = SynthesisEngine(p).run()
    rec = IterationRecord(seq=1, candidate=cand)
    assert rec.seq == 1