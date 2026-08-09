"""Tests for crossover and room acoustics simulator."""

import pytest
from acoustic.crossover import (
    CrossoverDesign,
    TargetResponse,
    Topology,
    calculate_second_order_butterworth,
    design_crossover,
    snap_to_series,
)
from acoustic.room import simulate_room


class TestCrossover:
    def test_crossover_calculation(self):
        res = calculate_second_order_butterworth(fc=2000, impedance=8.0, tweeter_attenuation_dB=3.0, baffle_width_mm=200.0)
        assert res.fc == 2000
        assert res.impedance == 8.0
        assert res.lp_inductor_mH > 0
        assert res.lp_capacitor_uF > 0
        assert res.hp_capacitor_uF > 0
        assert res.baffle_freq_Hz > 0
        assert res.lpad_r1_ohm > 0


class TestCrossoverDesign:
    def test_default_design_rounded_values(self):
        d = design_crossover(fc_hz=2500, impedance=8.0)
        assert isinstance(d, CrossoverDesign)
        assert round(d.lp_inductor_mH, 2) == 0.36
        assert round(d.lp_capacitor_uF, 1) == 5.6
        assert round(d.hp_capacitor_uF, 1) == 4.0
        assert round(d.hp_inductor_mH, 2) == 0.36

    def test_legacy_roundtrip_identical(self):
        legacy = calculate_second_order_butterworth(2500, 8.0)
        d = design_crossover(fc_hz=2500, impedance=8.0).to_legacy()
        assert (legacy.lp_inductor_mH, legacy.lp_capacitor_uF,
                legacy.hp_capacitor_uF, legacy.hp_inductor_mH) == \
               (d.lp_inductor_mH, d.lp_capacitor_uF, d.hp_capacitor_uF, d.hp_inductor_mH)

    def test_target_response_metadata(self):
        d = design_crossover(fc_hz=2500, order=2, topology="linkwitz_riley", goal="home_theater")
        assert d.target.fc_hz == 2500
        assert d.target.order == 2
        assert d.target.topology is Topology.LINKWITZ_RILEY
        assert d.target.slope_db_oct == 12
        assert d.target.goal == "home_theater"

    def test_non_default_order_emits_note(self):
        d = design_crossover(fc_hz=2500, order=4)
        assert any("future" in n.lower() or "documented" in n.lower() for n in d.notes)

    def test_slope_scales_with_order(self):
        assert design_crossover(order=1).target.slope_db_oct == 6
        assert design_crossover(order=2).target.slope_db_oct == 12


class TestSnapToSeries:
    def test_snap_e12_nearest(self):
        p = snap_to_series(0.36, "E12", 2, "mH")
        # E12 has 0.33 and 0.47; 0.36 is closest to 0.33
        assert p.nominal == 0.33
        assert p.series == "E12"

    def test_snap_e24_capacitor(self):
        p = snap_to_series(5.626976975981912, "E24", 1, "uF")
        assert p.nominal in (5.6, 5.6)  # 5.6 is an E24 value
        assert p.error_pct < 1.0

    def test_snap_invalid_series_falls_back(self):
        p = snap_to_series(1.0, "ZZZ")
        assert p.series == "ZZZ"  # unknown falls back to E24 table but keeps name
        assert p.nominal > 0

    def test_snap_nonpositive(self):
        p = snap_to_series(0.0, "E12", 2, "uF")
        assert p.nominal == 0.0

    def test_commercial_parts_in_design(self):
        d = design_crossover(fc_hz=2500, series="E24")
        parts = d.commercial_parts
        assert len(parts) == 4
        assert parts[0].unit == "mH"
        assert parts[2].unit == "uF"
        # fallback: hp_cap ideal 3.98 -> E24 3.9uF, error < 5%
        assert abs(parts[2].error_pct) < 5.0

    def test_to_dict(self):
        d = design_crossover(fc_hz=2500, series="E12")
        dct = d.to_dict()
        assert dct["topology"] == "butterworth"
        assert dct["order"] == 2
        assert len(dct["commercial"]) == 4


class TestRoomAcoustics:
    def test_room_simulation(self):
        r = simulate_room(width=4.0, length=5.0, height=2.8)
        assert r.volume_m3 == pytest.approx(56.0, abs=0.1)
        assert r.schroeder_hz > 0
        assert len(r.axial_modes_width) > 0
        assert len(r.axial_modes_length) > 0
        assert r.recommended_listener_dist_m > 0
        assert r.recommended_speaker_dist_m > 0
