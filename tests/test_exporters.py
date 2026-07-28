"""Tests for exporters — SVG, PDF, BOM, report."""

import pytest
import os


class TestBOM:
    def test_format_bom_text_contains_panel_info(self):
        from models.satellite import SatelliteCabinet
        from exporters.bom import format_bom_text

        cab = SatelliteCabinet()
        text = format_bom_text(cab)
        assert "SAT" in text
        assert len(text) > 200

    def test_bom_mentions_all_panels(self):
        from models.satellite import SatelliteCabinet
        from exporters.bom import format_bom_text

        cab = SatelliteCabinet()
        text = format_bom_text(cab)
        for p in cab.panels:
            assert p.name.split(" (")[0] in text

    def test_subwoofer_bom(self):
        from models.subwoofer import SubwooferCabinet
        from exporters.bom import format_bom_text

        cab = SubwooferCabinet()
        text = format_bom_text(cab)
        assert "SUB" in text
        assert len(text) > 200


class TestSVG:
    def test_prancha_svg_valid_xml(self):
        from drawings.orthographic import OrthoView
        from exporters.svg import prancha_svg

        view = OrthoView(name="Test", width=400, height=300)
        view.rect(0, 0, 100, 100)
        view.line(0, 0, 100, 100)
        svg = prancha_svg(view, "TEST", "T-001", "N/A")
        assert "<svg" in svg
        assert "</svg>" in svg
        assert "TEST" in svg

    def test_write_svg_creates_file(self, tmp_path):
        from exporters.svg import write_svg

        path = str(tmp_path / "test.svg")
        write_svg(path, "<svg></svg>")
        assert os.path.getsize(path) > 0

    def test_ortho_svg_generates(self):
        from drawings.orthographic import generate_satellite_orthographic
        from exporters.svg import svg_from_ortho, prancha_svg

        ortho = generate_satellite_orthographic()
        svg = svg_from_ortho(ortho, "VISTAS")
        assert "<svg" in svg

    def test_exploded_svg_generates(self):
        from drawings.exploded import generate_satellite_exploded
        from exporters.svg import svg_from_exploded

        ev = generate_satellite_exploded()
        svg = svg_from_exploded(ev, "EXPLODIDA")
        assert "<svg" in svg

    def test_section_svg_generates(self):
        from drawings.sections import generate_satellite_sections
        from exporters.svg import svg_from_section

        sec = generate_satellite_sections()
        svg = svg_from_section(sec, "CORTES")
        assert "<svg" in svg


class TestPDF:
    def test_generate_document_pdf(self, tmp_path):
        from drawings.orthographic import OrthoView
        from exporters.pdf import generate_document_pdf

        view = OrthoView(name="Test", width=400, height=300)
        view.rect(0, 0, 100, 100)
        path = str(tmp_path / "test.pdf")
        generate_document_pdf(view, path, code="TEST", title="TEST")
        assert os.path.getsize(path) > 500

    def test_generate_cutlist_pdf(self, tmp_path):
        from models.satellite import SatelliteCabinet
        from exporters.pdf import generate_cutlist_pdf

        cab = SatelliteCabinet()
        path = str(tmp_path / "cutlist.pdf")
        generate_cutlist_pdf(cab, path)
        assert os.path.getsize(path) > 500

    def test_generate_response_pdf(self, tmp_path):
        from acoustic.calculator import DRIVERS
        from exporters.pdf import generate_response_pdf

        path = str(tmp_path / "response.pdf")
        generate_response_pdf(DRIVERS["DC160-8"], 12.88, path, code="TEST", cabinet_name="TEST")
        assert os.path.getsize(path) > 500

    def test_generate_cutplan_pdf(self, tmp_path):
        from models.satellite import SatelliteCabinet
        from cut_plan.optimizer import optimize
        from exporters.pdf import generate_cutplan_pdf

        cab = SatelliteCabinet()
        plan = optimize(cab)
        path = str(tmp_path / "cutplan.pdf")
        generate_cutplan_pdf(cab, plan, path, code="TEST")
        assert os.path.getsize(path) > 500


class TestReport:
    def test_generate_report_satellite(self, tmp_path):
        from models.satellite import SatelliteCabinet
        from exporters.report import generate_report

        cab = SatelliteCabinet()
        path = str(tmp_path / "report.pdf")
        generate_report(cab, path)
        assert os.path.getsize(path) > 1000

    def test_generate_report_subwoofer(self, tmp_path):
        from models.subwoofer import SubwooferCabinet
        from exporters.report import generate_report

        cab = SubwooferCabinet()
        path = str(tmp_path / "report.pdf")
        generate_report(cab, path)
        assert os.path.getsize(path) > 1000

    def test_generate_system_report(self, tmp_path):
        from exporters.report import generate_system_report

        path = str(tmp_path / "system.pdf")
        generate_system_report(path)
        assert os.path.getsize(path) > 1000


class TestDrawingStyles:
    """Drawing style dataclasses serialize/deserialize correctly."""

    def test_cutplan_style_defaults(self):
        from drawings.config import CutPlanStyle

        s = CutPlanStyle()
        assert s.fill_opacity > 0
        assert s.stroke_width > 0
        assert s.margin > 0
        assert len(s.colors) >= 5
        assert s.color_scheme.lower() in ("default", "monotone", "pastel", "high_contrast")

    def test_ortho_style_defaults(self):
        from drawings.config import OrthoStyle

        s = OrthoStyle()
        assert s.spacing >= 0
        assert s.scale > 0
        assert s.pad >= 0
        assert s.page_size in ("A3", "A4")
        assert s.margin >= 0

    def test_section_style_defaults(self):
        from drawings.config import SectionStyle

        s = SectionStyle()
        assert s.columns >= 1
        assert s.spacing >= 0
        assert s.pad >= 0
        assert s.page_size in ("A3", "A4")

    def test_exploded_style_defaults(self):
        from drawings.config import ExplodedStyle

        s = ExplodedStyle()
        assert s.pad >= 0
        assert s.balloon_radius > 0
        assert s.balloon_fill.startswith("#")

    def test_technical_style_defaults(self):
        from drawings.config import TechnicalStyle

        s = TechnicalStyle()
        assert s.table_header_bg.startswith("#")
        assert s.section_bg.startswith("#")
        assert s.body_text.startswith("#")

    def test_cutplan_style_roundtrip(self):
        from dataclasses import asdict
        from drawings.config import CutPlanStyle

        s1 = CutPlanStyle(fill_opacity=0.5, stroke_width=2.0, margin=20)
        d = asdict(s1)
        s2 = CutPlanStyle(**d)
        assert s2.fill_opacity == 0.5
        assert s2.stroke_width == 2.0
        assert s2.margin == 20
        assert s2.color_scheme == s1.color_scheme


class TestSvgStyles:
    """SVG generators accept optional style parameter."""

    def test_ortho_svg_with_style(self):
        from drawings.orthographic import generate_satellite_orthographic
        from exporters.svg import svg_from_ortho
        from drawings.config import OrthoStyle

        view = generate_satellite_orthographic()
        style = OrthoStyle(spacing=8, page_size="A4")
        svg = svg_from_ortho(view, "TEST", style=style)
        assert "<svg" in svg
        assert "A4" in svg or "TEST" in svg

    def test_section_svg_with_style(self):
        from drawings.sections import generate_satellite_sections
        from exporters.svg import svg_from_section
        from drawings.config import SectionStyle

        view = generate_satellite_sections()
        style = SectionStyle(columns=1, spacing=30)
        svg = svg_from_section(view, "CORTES", style=style)
        assert "<svg" in svg

    def test_exploded_svg_with_style(self):
        from drawings.exploded import generate_satellite_exploded
        from exporters.svg import svg_from_exploded
        from drawings.config import ExplodedStyle

        view = generate_satellite_exploded()
        style = ExplodedStyle(pad=10, balloon_radius=6)
        svg = svg_from_exploded(view, "EXPLODIDA", style=style)
        assert "<svg" in svg
