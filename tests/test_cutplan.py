"""Tests for cut plan optimizer — nesting and utilization."""

import pytest
from models.satellite import SatelliteCabinet
from models.subwoofer import SubwooferCabinet
from cut_plan.optimizer import optimize, report


class TestCutPlan:
    @pytest.fixture
    def sat(self):
        return SatelliteCabinet()

    @pytest.fixture
    def sub(self):
        return SubwooferCabinet()

    def test_satellite_single_sheet(self, sat):
        plan = optimize(sat)
        assert plan.sheet_count >= 1
        assert plan.total_parts == 9

    def test_subwoofer_single_sheet(self, sub):
        plan = optimize(sub)
        assert plan.sheet_count >= 1
        assert plan.total_parts == 13

    def test_combined_system(self, sat, sub):
        plan = optimize([sat, sat, sub])
        assert plan.sheet_count >= 1
        assert plan.total_parts == 31

    def test_utilization_positive(self, sat):
        plan = optimize(sat)
        assert plan.utilization > 0

    def test_utilization_reasonable(self, sat):
        plan = optimize(sat)
        assert plan.utilization > 0.3

    def test_all_panels_placed(self, sat):
        plan = optimize(sat)
        placed = sum(s.part_count for s in plan.sheets)
        assert placed == plan.total_parts

    def test_no_overlap(self, sat):
        plan = optimize(sat)
        for sheet in plan.sheets:
            rects = [(p.x, p.y, p.x + p.width, p.y + p.height) for p in sheet.panels]
            for i, (x1, y1, x2, y2) in enumerate(rects):
                for j, (x3, y3, x4, y4) in enumerate(rects):
                    if i >= j:
                        continue
                    overlap = max(0, min(x2, x4) - max(x1, x3)) * max(0, min(y2, y4) - max(y1, y3))
                    assert overlap == 0, f"Overlap between rect {i} and {j}"

    def test_auto_selects_smallest_sheet(self, sat):
        plan = optimize(sat)
        assert plan.stock_width < 2000

    def test_report_contains_key_info(self, sat):
        plan = optimize(sat)
        text = report(plan)
        assert "PLANTA DE CORTE" in text
        assert "Aproveitamento" in text
        assert "Chapa" in text

    def test_forces_specific_sheet(self, sat):
        plan = optimize(sat, sheet_width=2750, sheet_height=1830)
        assert plan.stock_width == 2750
        assert plan.stock_height == 1830

    def test_interactive_svg_renders(self, sat):
        from cut_plan.optimizer import _render_cutplan_svg

        plan = optimize(sat)
        svg = _render_cutplan_svg(plan, "TEST", interactive=True)
        assert "<svg" in svg
        assert 'class="drg-panel"' in svg or 'class="drg-panel' in svg
        assert "data-sheet" in svg
        assert "data-idx" in svg

    def test_noninteractive_svg_no_drg(self, sat):
        from cut_plan.optimizer import _render_cutplan_svg

        plan = optimize(sat)
        svg = _render_cutplan_svg(plan, "TEST", interactive=False)
        assert "<svg" in svg
        # drg-panel e data-* attributes now always present; non-interactive
        # mode controls the wrapper's data-manual-mode instead.
        assert "drg-panel" in svg
