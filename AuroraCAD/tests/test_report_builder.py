"""Tests for the acoustic report builder (Camada 3 — report_builder.py)."""

import pytest

from acoustic.calculator import DRIVERS, sealed_box
from acoustic.evaluation import ListeningGoal, ConfidenceLevel
from acoustic.report_builder import (
    _cost_score,
    _decide_verdict,
    _manufacturing,
    build_evaluation_report,
    build_overall,
    electrical_score,
    FieldConfidence,
    ManufacturingScore,
    OverallEngineeringScore,
)


@pytest.fixture
def sub_box():
    return sealed_box(DRIVERS["DCS255-4"], 26.0)


@pytest.fixture
def sat_box():
    return sealed_box(DRIVERS["DC160-8"], 12.88)


def _pos(box, **kw):
    d = dict(
        box=box,
        position=kw.pop("position", "Satélite"),
        cab_type=kw.pop("cab_type", "satellite"),
        driver=kw.pop("driver", box.driver.name),
        structural=None,
        panel_count=6,
        has_brace=True,
        weight_kg=12.0,
        amp_power=kw.pop("amp_power", 220),
    )
    d.update(kw)
    return d


class TestManufacturability:
    def test_score_range(self):
        m = _manufacturing(6, True, 12.0)
        assert 0 <= m.score <= 100
        assert m.simple_parts == 100

    def test_more_panels_lower(self):
        small = _manufacturing(6, True, 0).score
        large = _manufacturing(15, True, 0).score
        assert large <= small


class TestElectricalScore:
    def test_missing_amp(self):
        assert electrical_score(None) == 60

    def test_safe_full(self):
        hs = type("H", (), {"safe": True, "status": "Seguro"})()
        assert electrical_score(hs) == 100

    def test_risk_low(self):
        hs = type("H", (), {"safe": False, "status": "Risco"})()
        assert electrical_score(hs) == 40


class TestCostScore:
    def test_within_budget(self):
        assert _cost_score(2000, 1500) == 85

    def test_over_budget(self):
        assert _cost_score(2000, 3400) == 25

    def test_no_data_neutral(self):
        assert _cost_score(None, None) == 70


class TestOverallAndVerdict:
    def test_approved_no_warnings(self):
        overall = build_overall(
            acoustic_score=90, structural_score=90, electrical_score_v=90,
            manufacturing_score=90, cost_score=90,
        )
        v = _decide_verdict(overall)
        assert v.approved is True
        assert v.blockers == []

    def test_warning_below_tolerance(self):
        overall = build_overall(
            acoustic_score=95, structural_score=70, electrical_score_v=95,
            manufacturing_score=50, cost_score=90,
        )
        v = _decide_verdict(overall)
        assert v.approved is True
        assert len(v.warnings) >= 1

    def test_critical_blocker_forces_review(self):
        overall = build_overall(
            acoustic_score=90, structural_score=20, electrical_score_v=90,
            manufacturing_score=90, cost_score=90,
        )
        v = _decide_verdict(overall)
        assert v.status == "REQUER REVISÃO"
        assert "structural" in v.blockers

    def test_partial_lookup(self):
        overall = build_overall(
            acoustic_score=80, structural_score=70, electrical_score_v=90,
            manufacturing_score=60, cost_score=50,
        )
        assert overall.partial("acoustic") == 80
        assert overall.partial("Acústica") == 80
        assert overall.partial("structural") == 70


class TestBuildReport:
    def test_builds_report_with_positions(self, sub_box, sat_box):
        r = build_evaluation_report(
            [_pos(sub_box, cab_type="subwoofer", position="Sub"),
             _pos(sat_box, position="Sat")],
            goal="home_theater",
        )
        assert len(r.positions) == 2
        assert r.goal is ListeningGoal.HOME_THEATER
        assert isinstance(r.overall, OverallEngineeringScore)
        assert r.overall.value >= 0

    def test_goal_via_goal_string(self, sub_box):
        r = build_evaluation_report([_pos(sub_box)], goal="hifi")
        assert r.goal is ListeningGoal.HIFI

    def test_goal_defaults_general(self, sub_box):
        r = build_evaluation_report([_pos(sub_box)])
        assert r.goal is ListeningGoal.GENERAL

    def test_all_scores_in_range(self, sub_box):
        r = build_evaluation_report([_pos(sub_box)], goal="home_theater")
        for c in r.overall.components:
            assert 0 <= c.score <= 100
        assert 0 <= r.overall.value <= 100

    def test_position_has_rich_evals(self, sub_box):
        r = build_evaluation_report([_pos(sub_box)], goal="home_theater")
        pe = r.positions[0]
        assert pe.alignment is not None
        assert pe.suitability is not None
        assert pe.tradeoffs.optimized_for is not None
        assert pe.audience.primary_use


class TestFieldConfidence:
    def test_stars(self):
        fc = FieldConfidence()
        assert fc.stars("qtc") == "\u2605\u2605\u2605\u2605\u2605"
        assert fc.stars("in_room") == "\u2605\u2606\u2606\u2606\u2606"