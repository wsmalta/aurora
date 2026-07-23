"""Tests for acoustic module — sealed box calculator and response."""

import pytest
from acoustic.calculator import sealed_box, system_summary, frequency_response, DRIVERS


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
        r = sealed_box(driver, 1.0)
        assert r.is_valid is False  # Qtc will be way too high

    def test_alignment_classification(self):
        driver = DRIVERS["DCS255-4"]
        r = sealed_box(driver, 15)
        assert "overdamped" in r.alignment.lower()
        r2 = sealed_box(driver, 300)
        assert "underdamped" in r2.alignment.lower()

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
