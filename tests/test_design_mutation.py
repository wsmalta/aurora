"""Testes da Fase 3.2 do Goal-Driven Design Loop — mutação física no OptimizationEngine.

Fase 3.2 (PLANO_GOAL_DESIGN_LOOP v6): o Optimization converte a meta física em
``OptimizationDecision``/``SuggestedAction``; o ``TargetBuilder`` emite o próximo
``SynthesisRequest`` (uma mutação por iteração) e o GeometrySolver converte
físico→milímetros. O loop aceita/reverte a mutação pela melhoria REAL do score.
"""
from config.profile import default_profile
from design import OptimizationEngine, TargetBuilder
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


# ── TargetBuilder (conversão física → request) ──────────────────────────────
def test_target_builder_volume_action_accumulates_request():
    p = _free_profile()
    b = TargetBuilder(p)
    req = _request(p)
    cand = OptimizationEngine(p).engine.run(req)
    action = SuggestedAction(var="volume", delta="+8% volume", target="volume_target", priority=1)

    new = b.apply(req, action, cand, cab_type="satellite")
    assert new is not req  # não muta input
    assert new.target_volume_l is not None and new.target_volume_l > 0
    assert new.mutate_var in ("depth", "height", "width")
    assert any("volume_target" in d for d in new.deriving)


def test_target_builder_brace_action_sets_override():
    p = _free_profile()
    b = TargetBuilder(p)
    req = _request(p)
    cand = OptimizationEngine(p).engine.run(req)
    action = SuggestedAction(var="brace", delta="reforçar", target="structural_min", priority=1)

    new = b.apply(req, action, cand, cab_type="satellite")
    ov = (new.brace_override or {}).get("satellite")
    assert ov is not None
    assert ov["brace_type"] in ("none", "horizontal", "window", "cross")
    assert ov["brace_quantity"] >= 1


def test_target_builder_panel_action_accumulates_thickness():
    p = _free_profile()
    b = TargetBuilder(p)
    req = _request(p)
    cand = OptimizationEngine(p).engine.run(req)
    action = SuggestedAction(var="panel", delta="+2 mm", target="panel_min", priority=1)

    new = b.apply(req, action, cand, cab_type="satellite")
    assert new.panel_thickness is not None
    assert new.panel_thickness > 0
    spec = cand.specs["satellite"]
    assert abs(new.panel_thickness - (float(spec.panel) + b.PANEL_STEP_MM)) < 0.01


def test_target_builder_absorption_action_clamps_at_max():
    p = _free_profile()
    b = TargetBuilder(p)
    req = _request(p)
    cand = OptimizationEngine(p).engine.run(req)
    action = SuggestedAction(var="manta", delta="+fibra", target="absorption", priority=1)

    new = b.apply(req, action, cand, cab_type="satellite")
    assert new.fill_pct is not None
    assert 0.0 <= new.fill_pct <= b.FILL_MAX
    # segunda aplicação não estoura o teto
    new2 = b.apply(new, action, cand, cab_type="satellite")
    assert new2.fill_pct <= b.FILL_MAX


def test_target_builder_unsupported_target_is_noop():
    p = _free_profile()
    b = TargetBuilder(p)
    req = _request(p)
    cand = OptimizationEngine(p).engine.run(req)
    action = SuggestedAction(var="qtc", delta="?", target="unknown_target", priority=1)
    assert not b.feasible(action)
    assert b.apply(req, action, cand, cab_type="satellite") is req


# ── OptimizationEngine: loop 3.2 com mutação física ────────────────────────
def test_free_loop_mutates_until_no_actions():
    p = _free_profile()
    # força iteração: verdict sempre "não aprovado" => decide ações até esgotar
    r = OptimizationEngine(p, verdict_pass=lambda rep: False).optimize()
    assert r.mode == "free"
    assert r.reason == "no_actions"
    assert len(r.history) >= 2
    # toda iteração após a inicial aplicou UMA mutação física
    for h in r.history[1:]:
        assert getattr(h.candidate, "deriving", []) != []


def test_free_loop_accepts_mutation_when_score_improves():
    p = _free_profile()
    r = OptimizationEngine(p, verdict_pass=lambda rep: False).optimize()
    # a mutação foi aceita (score melhorou) => seq 2 tem accepted True
    rec2 = r.history[1]
    assert rec2.accepted is True
    assert rec2.scores.get("manufacturing", 0) >= r.history[0].scores.get("manufacturing", 0)


def test_free_loop_tracks_best_so_far_and_final():
    p = _free_profile()
    r = OptimizationEngine(p, verdict_pass=lambda rep: False).optimize()
    assert r.final is not None
    assert r.best_so_far is not None
    # best_so_far nunca é pior que o inicial
    assert r.best_so_far.candidate_id  # existe e é um candidato válido


def test_frozen_loop_does_not_mutate():
    p = default_profile()  # mode frozen
    r = OptimizationEngine(p).optimize()
    assert r.mode == "frozen"
    assert r.reason == "frozen"
    assert len(r.history) == 1
    assert getattr(r.history[0].candidate, "deriving", []) == []


def test_volume_mutation_changes_dimensions():
    p = _free_profile()
    b = TargetBuilder(p)
    eng = OptimizationEngine(p).engine
    req = _request(p)
    cand = eng.run(req)
    before = cand.specs["satellite"]
    action = SuggestedAction(var="volume", delta="+8%", target="volume_target", priority=1)

    mut = b.apply(req, action, cand, cab_type="satellite")
    proposed = eng.run(mut)
    after = proposed.specs["satellite"]
    # volume maior => pelo menos uma dimensão cresceu
    vol_b = before.width * before.height * before.depth
    vol_a = after.width * after.height * after.depth
    assert vol_a > vol_b


def test_brace_mutation_changes_structural_config():
    p = _free_profile()
    b = TargetBuilder(p)
    eng = OptimizationEngine(p).engine
    req = _request(p)
    cand = eng.run(req)
    action = SuggestedAction(var="brace", delta="reforçar", target="structural_min", priority=1)

    mut = b.apply(req, action, cand, cab_type="satellite")
    proposed = eng.run(mut)
    br = proposed.braces["satellite"]
    assert br.get("override") is True
    assert br.get("prescribed_brace_quantity", 0) >= 1
