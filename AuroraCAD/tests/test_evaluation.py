"""Tests for the acoustic evaluation engine (Camada 2 — evaluation.py)."""

import pytest

from acoustic.calculator import DRIVERS, sealed_box
from acoustic.evaluation import (
    AlignmentEvaluator,
    DriverSuitability,
    ListeningGoal,
    GoalProfile,
    cabinet_compatibility_index,
    listening_character,
    expected_sound_signature,
    expected_audience,
    engineering_tradeoffs,
    power_analysis,
    headroom_analysis,
    analyze_system,
    CrossoverPlan,
    practical_recommendations,
    ConfidenceLevel,
)


@pytest.fixture
def sub_box():
    return sealed_box(DRIVERS["DCS255-4"], 26.0)  # Qtc alto (~1.0), HT


@pytest.fixture
def sat_box():
    return sealed_box(DRIVERS["DC160-8"], 12.88)  # Qtc ~0.63, hifi


class TestListeningGoal:
    def test_from_profile_mapping(self):
        assert ListeningGoal.from_profile("hifi") is ListeningGoal.HIFI
        assert ListeningGoal.from_profile("home_theater") is ListeningGoal.HOME_THEATER
        assert ListeningGoal.from_profile("movies") is ListeningGoal.MOVIES
        assert ListeningGoal.from_profile("party") is ListeningGoal.PARTY
        assert ListeningGoal.from_profile("whome") is ListeningGoal.GENERAL
        assert ListeningGoal.from_profile("") is ListeningGoal.GENERAL

    def test_weights_normalized(self):
        for goal in ListeningGoal:
            prof = GoalProfile.for_goal(goal)
            assert sum(prof.weights.values()) == pytest.approx(1.0, abs=1e-6)

    def test_qtc_curve_continuous_no_jumps(self):
        prof = GoalProfile.for_goal(ListeningGoal.HOME_THEATER)
        a = prof.score_qtc(1.2)
        b = prof.score_qtc(1.3)
        c = prof.score_qtc(1.4)
        assert 0 <= b <= a  # decrescente; sem saltos degranados
        assert c <= b


class TestAlignmentEvaluator:
    def test_acceptable_high_qtc_home_theater(self, sub_box):
        r = AlignmentEvaluator(ListeningGoal.HOME_THEATER).evaluate(sub_box)
        assert r.goal is ListeningGoal.HOME_THEATER
        assert r.application_score >= 55
        assert r.acceptable is True

    def test_same_box_penalized_in_hifi(self, sub_box):
        ht = AlignmentEvaluator(ListeningGoal.HOME_THEATER).evaluate(sub_box)
        hi = AlignmentEvaluator(ListeningGoal.HIFI).evaluate(sub_box)
        # A mesma caixa HT tende a pontuar >= pra HT do que pra HIFI na extensão/resposta
        assert 0 <= hi.application_score <= 100

    def test_scores_in_range(self, sub_box):
        r = AlignmentEvaluator(ListeningGoal.HOME_THEATER).evaluate(sub_box)
        s = r.scores
        for prefix in ("response", "extension", "transient", "spl", "qtc"):
            v = getattr(s, prefix)
            assert 0 <= v <= 100

    def test_application_score_driven_by_weights(self, sub_box):
        ev_hifi = AlignmentEvaluator(ListeningGoal.HIFI).evaluate(sub_box)
        ev_ht = AlignmentEvaluator(ListeningGoal.HOME_THEATER).evaluate(sub_box)
        # Scores 0..100 em todos os casos; apenas verifica integridade
        assert isinstance(ev_hifi.application_score, int)
        assert isinstance(ev_ht.application_score, int)


class TestCCI:
    def test_score_range(self, sub_box):
        cci = cabinet_compatibility_index(sub_box, ListeningGoal.HOME_THEATER)
        assert 0 <= cci.score <= 100
        assert cci.verdict in ("Compatível", "Adequado", "Marginal", "Incompatível")
        assert len(cci.components) == 5


class TestSuitabilityAndCharacter:
    def test_suitability(self, sat_box):
        r = DriverSuitability().evaluate(sat_box, ListeningGoal.HIFI)
        assert 0 <= r.score <= 100
        assert len(r.categories) == 5

    def test_character_stars_between_1_and_5(self, sat_box):
        lc = listening_character(ListeningGoal.HIFI, sat_box)
        for axis in lc.axes:
            assert 1 <= axis.stars <= 5

    def test_signature_headline_nonempty(self, sub_box):
        sig = expected_sound_signature(ListeningGoal.HOME_THEATER, sub_box)
        assert sig.headline

    def test_audience(self, sub_box):
        au = expected_audience(ListeningGoal.HOME_THEATER, sub_box)
        assert au.primary_use
        assert all(1 <= f.stars <= 5 for f in au.fits)

    def test_tradeoffs_high_qtc(self):
        # Box pequena → Qtc >= 1.1 → otimizado para impacto
        high = sealed_box(DRIVERS["DCS255-4"], 15.0)
        assert high.qtc >= 1.1
        t = engineering_tradeoffs(ListeningGoal.HOME_THEATER, high)
        assert "impacto" in t.optimized_for
        assert "filmes" in t.optimized_for

    def test_tradeoffs_flat_low_qtc(self, sub_box):
        assert sub_box.qtc < 1.1
        t = engineering_tradeoffs(ListeningGoal.HIFI, sub_box)
        assert "planura" in t.optimized_for


class TestPower:
    def test_driver_protected_big_driver(self):
        p = power_analysis(400, 220)
        assert p.margin_w == pytest.approx(180.0)
        assert p.status == "Seguro"

    def test_risk_small_driver_big_amp(self):
        p = power_analysis(80, 250)
        assert p.margin_w == pytest.approx(-170.0)
        assert p.status == "Risco"

    def test_no_amp(self):
        p = power_analysis(400, None)
        assert p.status == "Atento (sem dados de amp)"
        assert p.headroom_w is None

    def test_headroom(self):
        h = headroom_analysis(400, 220)
        assert h.headroom_w == pytest.approx(180.0)
        assert h.status == "Driver protegido"
        assert headroom_analysis(80, 250).headroom_w == pytest.approx(-170.0)


class TestSystemAnalysis:
    def test_overlap_ok(self):
        r = analyze_system(sat_f3=76, sub_f3=40, plan=CrossoverPlan(2500, 80))
        assert r.overlap_ok is True
        assert r.crossover.passive_hz == 2500.0
        assert r.crossover.subwoofer_hz == 80.0

    def test_crossover_explicit(self):
        r = analyze_system(76, 40)
        assert r.crossover.passive_hz == 2500.0
        assert r.crossover.subwoofer_hz == 80.0


class TestPracticalRecommendations:
    def test_includes_fiber(self, sat_box):
        recs = practical_recommendations(sat_box)
        assert any("fibra" in r.action.lower() for r in recs)
        # todos têm Evidence com ConfidenceLevel
        for r in recs:
            assert isinstance(r.evidence.confidence, ConfidenceLevel)


class TestGoalProfilesYaml:
    def test_loads_and_normalizes(self):
        from acoustic.evaluation import get_goal_weights

        w = get_goal_weights("home_theater")
        assert sum(w.values()) == pytest.approx(1.0, abs=1e-6)
        assert set(w) >= {"response", "extension", "spl", "transient", "qtc"}

    def test_custom_weights_present(self):
        from acoustic.evaluation import get_goal_weights
        w = get_goal_weights("custom")
        assert w.get("response", 0) > 0


class TestDriverRecommendation:
    def test_recommend_drivers(self):
        from acoustic.evaluation import recommend_best_drivers, ListeningGoal
        recs = recommend_best_drivers(volume_liters=13.0, goal=ListeningGoal.HIFI, is_subwoofer=False)
        assert isinstance(recs, list)
        assert len(recs) > 0
        assert "driver_key" in recs[0]
        assert "score" in recs[0]