"""Tests for cut plan optimizer — nesting and utilization."""

import pytest
from models.satellite import SatelliteCabinet
from models.subwoofer import SubwooferCabinet
from cut_plan.optimizer import optimize, report, plan_to_layout, apply_layout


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
        assert plan.total_parts == 11

    def test_combined_system(self, sat, sub):
        plan = optimize([sat, sat, sub])
        assert plan.sheet_count >= 1
        assert plan.total_parts == 29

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

    def test_layout_roundtrip_preserves_manual_positions(self, sat):
        plan = optimize(sat)
        layout = plan_to_layout(plan)
        assert len(layout) == plan.sheet_count
        assert sum(len(s) for s in layout) == plan.total_parts

        panel = plan.sheets[0].panels[0]
        panel.x = 100.0
        panel.y = 200.0
        saved = plan_to_layout(plan)

        fresh = optimize(sat)
        apply_layout(fresh, saved)
        target = next(p for p in fresh.sheets[0].panels if p.name == panel.name)
        assert target.x == 100.0
        assert target.y == 200.0

    def test_layout_apply_without_layout_is_noop(self, sat):
        plan = optimize(sat)
        before = plan_to_layout(plan)
        apply_layout(plan, None)
        assert plan_to_layout(plan) == before

    def test_layout_restores_duplicate_named_panels(self, sat):
        """Satellite produces 2 braces named 'SAT/Travessa estrutural'.

        apply_layout must restore BOTH by name+occurrence — a {name: panel}
        dict would collapse duplicates and lose the first brace's position.
        """
        plan = optimize(sat)
        dup = [p for sh in plan.sheets for p in sh.panels if p.name == "SAT/Travessa estrutural"]
        assert len(dup) == 2, f"expected 2 duplicate brace panels, got {len(dup)}"

        first = dup[0]
        first.x += 50.0
        first.y += 30.0
        saved = plan_to_layout(plan)

        fresh = optimize(sat)
        apply_layout(fresh, saved)

        fresh_dup = [p for sh in fresh.sheets for p in sh.panels if p.name == "SAT/Travessa estrutural"]
        assert len(fresh_dup) == 2
        # primeira ocorrência = painel movido; segunda = posição otimizada preservada
        moved = [p for p in fresh_dup if p.x == first.x and p.y == first.y]
        assert len(moved) == 1, f"moved brace position not restored: {[(p.x, p.y) for p in fresh_dup]}"
        # verifica que as duas posições salvas bateram com as reaplicadas
        saved_pos = sorted((round(sp["x"], 1), round(sp["y"], 1)) for sp in saved[0] if sp["name"] == "SAT/Travessa estrutural")
        fresh_pos = sorted((round(p.x, 1), round(p.y, 1)) for p in fresh_dup)
        assert fresh_pos == saved_pos, f"{fresh_pos} != {saved_pos}"


class TestCutPlanTextOverrides:
    """Text position overrides (data-pos-id) must persist in the cut plan SVG.

    Regression: the cut plan only injected `data-text-id` positionally via regex,
    which mis-tagged stamp texts as "label" and left panel labels without any
    data attributes (so individual label moves reverted on re-render).
    """

    def _render(self, style=None):
        from cut_plan.optimizer import _render_cutplan_svg
        from drawings.config import CutPlanStyle

        if style is None:
            style = CutPlanStyle()
        cab = SatelliteCabinet()
        plan = optimize([cab])
        return _render_cutplan_svg(plan, "PLANTA DE CORTE", style=style, interactive=True)

    def test_labels_have_individual_pos_id(self):
        import re

        svg = self._render()
        ids = re.findall(r'data-pos-id="(label_\d+_\d+_(?:name|dim|num))"', svg)
        assert len(ids) >= 2, f"expected panel labels with pos_ids, got {ids}"
        assert len(set(ids)) == len(ids), "pos_ids must be unique per label"

    def test_stamp_group_not_mistagged_as_label(self):
        import re

        svg = self._render()
        # o grupo do carimbo mantém data-text-id="stamp"
        assert re.search(r'<g\b[^>]*data-text-id="stamp"[^>]*>', svg) is not None
        # todos os data-text-id="label" agora estão em textos com data-pos-id
        label_tags = re.findall(r'<text\b[^>]*data-text-id="label"[^>]*>', svg)
        assert all('data-pos-id=' in t for t in label_tags), "label tids must carry a pos_id"

    def test_label_position_override_applied_on_render(self):
        import re
        from drawings.config import CutPlanStyle

        style = CutPlanStyle()
        style.text_overrides = {"label_0_0_name": {"x": 40.0, "y": 70.0}}
        svg = self._render(style)
        m = re.search(r'<text\b[^>]*data-pos-id="label_0_0_name"[^>]*>', svg)
        assert m, "label_0_0_name missing"
        assert 'x="40.0"' in m.group(0)
        assert 'y="70.0"' in m.group(0)

    def test_label_position_override_roundtrip(self):
        import json
        import re
        from dataclasses import asdict
        from drawings.config import CutPlanStyle

        style = CutPlanStyle()
        style.text_overrides = {"label_0_1_dim": {"x": 33.0, "y": 44.0}}
        saved = json.loads(json.dumps(asdict(style)))
        loaded = CutPlanStyle(**saved)
        svg = self._render(loaded)
        m = re.search(r'<text\b[^>]*data-pos-id="label_0_1_dim"[^>]*>', svg)
        assert m and 'x="33.0"' in m.group(0) and 'y="44.0"' in m.group(0)

    def test_title_and_header_override_applied(self):
        import re
        from drawings.config import CutPlanStyle

        style = CutPlanStyle()
        style.text_overrides = {"title": {"x": 150.0, "y": 40.0}, "header_0": {"x": 120.0, "y": 200.0}}
        svg = self._render(style)
        t = re.search(r'<text\b[^>]*data-text-id="title"[^>]*>', svg)
        assert t and 'x="150.0"' in t.group(0) and 'y="40.0"' in t.group(0)
        h = re.search(r'<text\b[^>]*data-text-id="header_0"[^>]*>', svg)
        assert h and 'x="120.0"' in h.group(0) and 'y="200.0"' in h.group(0)

    def test_labels_all_share_label_group_for_font(self):
        import re

        svg = self._render()
        label_tags = re.findall(r'<text\b[^>]*data-text-id="label"[^>]*>', svg)
        assert len(label_tags) >= 2
        assert all('data-text-prop="font_size_label"' in t for t in label_tags)
        assert all('data-pos-id=' in t for t in label_tags)
