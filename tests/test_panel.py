"""Tests for panel module — Panel, Hole, Cutout, Recess, screw_holes_on_pcd."""

import pytest
from core.panel import Panel, Hole, Cutout, Recess, screw_holes_on_pcd
from math import sqrt


class TestScrewHolesOnPCD:
    def test_four_holes(self):
        holes = screw_holes_on_pcd(100, 100, 50, 4, 4.0)
        assert len(holes) == 4
        for h in holes:
            assert h.diameter == 4.0

    def test_all_positions_distinct(self):
        holes = screw_holes_on_pcd(0, 0, 100, 6, 3.0)
        positions = {(round(h.x, 2), round(h.y, 2)) for h in holes}
        assert len(positions) == 6

    def test_eight_holes(self):
        holes = screw_holes_on_pcd(200, 150, 100, 8, 5.0)
        assert len(holes) == 8

    def test_single_hole(self):
        holes = screw_holes_on_pcd(50, 50, 0, 1, 3.0)
        assert len(holes) == 1

    def test_zero_holes_returns_empty(self):
        holes = screw_holes_on_pcd(100, 100, 50, 0, 4.0)
        assert holes == []

    def test_start_angle_default(self):
        holes = screw_holes_on_pcd(100, 100, 50, 4, 4.0)
        assert abs(holes[0].x - 100) < 0.01
        assert holes[0].y < 100

    def test_custom_start_angle(self):
        holes = screw_holes_on_pcd(0, 0, 100, 4, 4.0, start_angle=0)
        dist = sqrt(holes[0].x ** 2 + holes[0].y ** 2)
        assert dist == pytest.approx(50, abs=0.01)

    def test_through_false_by_default(self):
        holes = screw_holes_on_pcd(100, 100, 50, 4, 4.0)
        assert all(h.through is False for h in holes)


class TestPanel:
    @pytest.fixture
    def panel(self):
        return Panel(name="Test", width=384, height=114, thickness=18)

    def test_area_m2(self, panel):
        assert panel.area_m2 == pytest.approx(0.0438, abs=0.001)

    def test_volume_liters(self, panel):
        expected = (384 * 114 * 18) / 1_000_000
        assert panel.volume_liters == pytest.approx(expected, abs=0.001)

    def test_volume_liters_single(self):
        p = Panel(name="Test", width=384, height=114, thickness=18, quantity=1)
        expected = 384 * 114 * 18 / 1_000_000
        assert p.volume_liters == pytest.approx(expected, abs=0.001)

    def test_with_cutout(self):
        p = Panel(
            name="Front",
            width=420, height=150, thickness=18, quantity=1,
            cutouts=[Cutout(x=140, y=48, diameter=85, description="Woofer")],
        )
        assert len(p.cutouts) == 1
        assert p.cutouts[0].diameter == 85

    def test_with_recess(self):
        p = Panel(
            name="Front",
            width=420, height=150, thickness=18, quantity=1,
            recesses=[Recess(x=140, y=48, diameter=110, depth=5)],
        )
        assert len(p.recesses) == 1
        assert p.recesses[0].depth == 5

    def test_with_holes(self):
        holes = [Hole(x=10, y=20, diameter=3.5)]
        p = Panel(name="Test", width=100, height=100, thickness=18, holes=holes)
        assert len(p.holes) == 1
        assert p.holes[0].diameter == 3.5

    def test_corner_radius_default_zero(self, panel):
        assert panel.corner_radius == 0.0

    def test_default_quantity_one(self, panel):
        assert panel.quantity == 1


class TestCutout:
    def test_default_description(self):
        c = Cutout(x=50, y=50, diameter=100)
        assert c.description == ""

    def test_repr(self):
        c = Cutout(x=50, y=50, diameter=100, description="test")
        assert "test" in repr(c)


class TestRecess:
    def test_recess_attributes(self):
        r = Recess(x=50, y=50, diameter=100, depth=5)
        assert r.depth == 5
        assert r.diameter == 100
        assert r.x == 50
        assert r.y == 50


class TestHole:
    def test_default_through_is_true(self):
        h = Hole(x=10, y=20, diameter=3.5)
        assert h.through is True

    def test_default_depth_none(self):
        h = Hole(x=10, y=20, diameter=3.5)
        assert h.depth is None
