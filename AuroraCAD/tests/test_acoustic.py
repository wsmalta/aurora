"""Tests for acoustic module — sealed box calculator and response."""

import pytest
from acoustic.calculator import (
    sealed_box,
    system_summary,
    frequency_response,
    DRIVERS,
    fiber_nominal_pct,
    effective_volume_with_fiber,
    spl_max_at,
    spl_excursion_at,
    damping_metrics,
    f3_global_system,
)


class TestSealedBox:
    def test_satellite_result(self):
        driver = DRIVERS["DC160-8"]
        r = sealed_box(driver, 12.88)
        assert r.fc == pytest.approx(67.1, abs=2)
        assert r.qtc == pytest.approx(0.629, abs=0.05)
        assert r.f3 == pytest.approx(76.6, abs=5)
        assert r.vb_liters == pytest.approx(12.9, abs=0.1)
        assert r.is_valid is True

    def test_subwoofer_result(self):
        driver = DRIVERS["DCS255-4"]
        r = sealed_box(driver, 30.09)
        assert r.fc == pytest.approx(55.0, abs=2)
        assert r.qtc == pytest.approx(0.884, abs=0.05)
        assert r.f3 == pytest.approx(46.1, abs=3)
        assert r.vb_liters == pytest.approx(30.1, abs=0.1)
        assert r.is_valid is True

    def test_larger_box_lowers_fc(self):
        driver = DRIVERS["DC160-8"]
        r_small = sealed_box(driver, 10)
        r_large = sealed_box(driver, 20)
        assert r_large.fc < r_small.fc
        assert r_large.qtc < r_small.qtc

    def test_invalid_when_wrong_volume(self):
        driver = DRIVERS["DC160-8"]
        r = sealed_box(driver, 0.2)
        assert r.is_valid is False  # Qtc will be way too high

    def test_alignment_classification(self):
        driver = DRIVERS["DCS255-4"]
        r = sealed_box(driver, 15)
        assert "underdamped" in r.alignment.lower()
        r2 = sealed_box(driver, 300)
        assert "overdamped" in r2.alignment.lower()

    def test_butterworth_near_707(self):
        driver = DRIVERS["DC160-8"]
        r = sealed_box(driver, driver.vas)
        assert abs(r.qtc - 0.707) < 0.1

    def test_frequency_response_curve(self):
        driver = DRIVERS["DC160-8"]
        r = sealed_box(driver, 12.88)
        curve = frequency_response(r, 20, 200, 50)
        assert len(curve) == 50
        freqs, dbs = zip(*curve)
        assert freqs[0] > 0
        assert dbs[0] < 0  # below cutoff
        assert dbs[-1] == pytest.approx(0, abs=0.5)  # flat at high freq

    def test_frequency_response_monotonic(self):
        driver = DRIVERS["DCS255-4"]
        r = sealed_box(driver, 30.09)
        curve = frequency_response(r, 10, 500, 200)
        dbs = [db for _, db in curve]
        peak_idx = dbs.index(max(dbs))

        # Below Fc: 2nd-order high-pass → monotonically rising SPL
        if peak_idx > 2:
            rising = all(dbs[i] < dbs[i + 1] for i in range(peak_idx - 1))
            assert rising, "Response must rise monotonically below cutoff"

        # Above peak: monotonically decreasing toward 0 dB
        above = dbs[peak_idx:]
        for i in range(len(above) - 2):
            # Small wiggles of up to 0.3 dB are numerical noise
            assert above[i] + 0.3 >= above[i + 1], (
                f"Non-monotonic above peak at index {peak_idx + i}"
            )

        # High-frequency asymptote should approach 0 dB
        assert abs(dbs[-1]) < 0.1, "High-freq response should approach 0 dB"

        for driver_key, vol in [("DC160-8", 12.88), ("DCS255-4", 30.09)]:
            d = DRIVERS[driver_key]
            r2 = sealed_box(d, vol)
            c2 = frequency_response(r2, 10, 500, 200)
            dbs2 = [db for _, db in c2]
            p2 = dbs2.index(max(dbs2))
            assert p2 > 10, "Peak should not be at extreme low frequency"

    def test_system_summary_contains_key_values(self):
        driver = DRIVERS["DC160-8"]
        summary = system_summary(driver, 12.88)
        assert "DC160-8" in summary
        assert "Fc" in summary
        assert "Qtc" in summary
        assert "F3" in summary

    def test_driver_vas_positive(self):
        for name, d in DRIVERS.items():
            assert d.vas > 0
            assert d.fs > 0
            assert d.qts > 0
            assert d.sd_cm2 > 0


class TestAcousticUtilities:
    def test_fiber_nominal_pct(self):
        assert fiber_nominal_pct("leve") == pytest.approx(0.05)
        assert fiber_nominal_pct("media") == pytest.approx(0.10)
        assert fiber_nominal_pct("alta") == pytest.approx(0.15)
        assert fiber_nominal_pct("muito alta") == pytest.approx(0.20)
        # Desconhecido cai no default 15%
        assert fiber_nominal_pct("desconhecida") == pytest.approx(0.15)

    def test_effective_volume_with_fiber(self):
        assert effective_volume_with_fiber(30, 0.0) == pytest.approx(30.0)
        assert effective_volume_with_fiber(30, 0.15) == pytest.approx(34.5)

    def test_spl_max_positive_and_increases_with_power(self):
        d = DRIVERS["DCS255-4"]
        s1 = spl_max_at(d, 100, 1.0)
        s2 = spl_max_at(d, 350, 1.0)
        assert s1 > 0
        assert s2 > s1

    def test_spl_max_invalid_driver_returns_zero(self):
        d = DRIVERS["DCS255-4"]
        # driver nulo / potência inválida
        assert spl_max_at(d, 0, 1.0) == 0.0

    def test_spl_excursion_decreases_with_low_freq(self):
        d = DRIVERS["DCS255-4"]
        high = spl_excursion_at(d, 80, 1.0)
        low = spl_excursion_at(d, 30, 1.0)
        assert high > 0
        assert high > low  # excursão limita mais em baixa frequência

    def test_damping_metrics_butterworth(self):
        # Qtc = 0.707 → ζ = 1/(2·0.707) ≈ 0.707 → overshoot ≈ 4.3%
        m = damping_metrics(0.707, 45.0)
        assert m.damping_ratio == pytest.approx(0.7071, abs=0.01)
        assert 0.0 < m.overshoot < 0.1
        assert m.settling_time_ms > 0

    def test_damping_metrics_critical_no_overshoot(self):
        m = damping_metrics(0.5, 45.0)
        assert m.damping_ratio == pytest.approx(1.0, abs=0.01)
        assert m.overshoot == 0.0

    def test_f3_global_system(self):
        # Sub sustenta até o menor entre F3 do sub e o crossover
        assert f3_global_system(40, 76, 80) == pytest.approx(40.0)
        assert f3_global_system(40, 76, 80) == pytest.approx(min(40, 80))
        assert f3_global_system(0, 76, 80) == pytest.approx(76.0)
