"""Tests for cabinet models — 3D volume, mass, panels."""

import pytest
from models.satellite import SatelliteCabinet
from models.subwoofer import SubwooferCabinet


class TestSatelliteCabinet:
    @pytest.fixture
    def cab(self):
        return SatelliteCabinet()

    def test_panel_count(self, cab):
        assert len(cab.panels) == 8

    def test_internal_volume(self, cab):
        assert cab.internal_volume_liters == pytest.approx(12.88, abs=0.1)

    def test_3d_volume_matches_formula(self, cab):
        assert cab.cad_internal_volume_liters == pytest.approx(cab.internal_volume_liters, abs=0.3)

    def test_mdf_volume_positive(self, cab):
        assert cab.cad_volume_liters > 0
        assert cab.total_mdf_volume_liters > 0

    def test_mass_reasonable(self, cab):
        mass = cab.estimate_weight_kg()
        assert 5 < mass < 20

    def test_mdf_area_positive(self, cab):
        assert cab.total_mdf_area_m2 > 0.1

    def test_build_3d_returns_solid(self, cab):
        assert cab._solid_3d is not None
        vol = cab._solid_3d.val().Volume()
        assert vol > 0

    def test_panel_dimensions_match_spec(self, cab):
        s = cab.spec
        front = cab.panels[0]
        assert front.width == s.width
        assert front.height == s.height
        assert front.thickness == s.panel
        side = [p for p in cab.panels if "Lateral" in p.name][0]
        assert side.height == s.depth - s.front
        top = [p for p in cab.panels if p.name == "Topo"][0]
        assert top.height == s.depth - s.front

    def test_woofer_center(self, cab):
        cx = cab.spec.woofer_center_x
        assert cx == pytest.approx(cab.spec.width / 2, abs=0.1)


class TestSubwooferCabinet:
    @pytest.fixture
    def cab(self):
        return SubwooferCabinet()

    def test_panel_count(self, cab):
        assert len(cab.panels) == 13

    def test_chamber_volume(self, cab):
        assert cab.chamber_volume_liters == pytest.approx(30.09, abs=0.1)

    def test_3d_volume_positive(self, cab):
        assert cab.cad_internal_volume_liters > 0
        assert cab.cad_volume_liters > 0

    def test_3d_volume_matches_dual_chamber_formula(self, cab):
        expected = cab.chamber_volume_liters * 2
        assert cab.cad_internal_volume_liters == pytest.approx(expected, abs=0.5)

    def test_mass_reasonable(self, cab):
        mass = cab.estimate_weight_kg()
        assert 20 < mass < 50

    def test_mdf_area_positive(self, cab):
        assert cab.total_mdf_area_m2 > 0.5

    def test_build_3d_returns_solid(self, cab):
        assert cab._solid_3d is not None
        vol = cab._solid_3d.val().Volume()
        assert vol > 0

    def test_dual_drivers(self, cab):
        s = cab.spec
        assert s.driver_left_x == pytest.approx(s.width / 4, abs=0.1)
        assert s.driver_right_x == pytest.approx(3 * s.width / 4, abs=0.1)

    def test_braces_count(self, cab):
        braces = [p for p in cab.panels if "Travessa" in p.name]
        assert len(braces) == cab.spec.brace_quantity

    def test_dividers_count(self, cab):
        dividers = [p for p in cab.panels if "ivis" in p.name]
        assert len(dividers) == 2


class TestCenterCabinet:
    @pytest.fixture
    def cab(self):
        from models.center import CenterCabinet

        return CenterCabinet()

    def test_panel_count(self, cab):
        assert len(cab.panels) == 7

    def test_internal_volume(self, cab):
        expected = (
            (cab.spec.internal_width * cab.spec.internal_height * cab.spec.internal_depth)
            / 1_000_000
        )
        assert cab.internal_volume_liters == pytest.approx(expected, abs=0.01)

    def test_3d_volume_positive(self, cab):
        assert cab.cad_internal_volume_liters is not None
        assert cab.cad_internal_volume_liters > 0
        assert cab.cad_volume_liters > 0

    def test_3d_volume_matches_formula(self, cab):
        assert cab.cad_internal_volume_liters == pytest.approx(
            cab.internal_volume_liters, abs=0.3
        )

    def test_mass_reasonable(self, cab):
        mass = cab.estimate_weight_kg()
        assert 4 < mass < 15

    def test_mdf_area_positive(self, cab):
        assert cab.total_mdf_area_m2 > 0.1

    def test_build_3d_returns_solid(self, cab):
        assert cab._solid_3d is not None
        vol = cab._solid_3d.val().Volume()
        assert vol > 0

    def test_woofer_and_tweeter_on_front(self, cab):
        front = [p for p in cab.panels if "Frente" in p.name]
        assert len(front) == 2
        assert all(len(p.cutouts) > 0 or len(p.recesses) > 0 for p in front)

    def test_side_panels_height(self, cab):
        sides = [p for p in cab.panels if "Lateral" in p.name]
        assert len(sides) == 2
        body_depth = cab.spec.depth - cab.spec.front
        for s in sides:
            assert s.height == body_depth

    def test_internal_panels_fit_inside(self, cab):
        s = cab.spec
        top = [p for p in cab.panels if p.name == "Topo"][0]
        assert top.width == s.internal_width
        back = [p for p in cab.panels if p.name == "Fundo"][0]
        assert back.width == s.internal_width
        assert back.height == s.internal_height
