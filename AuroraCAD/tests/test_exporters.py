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


class TestTextOverridePersistence:
    """Text position overrides (data-pos-id) must persist across save/reload.

    Regression: `data-pos-id` was computed in `_render_element_styled` but never
    emitted as an SVG attribute. The drag JS then fell back to the group
    `data-text-id` (e.g. "info"), storing position under the group key, which the
    renderer ignores for position — moved texts reverted to default after reload.
    """

    def _ortho_svg(self, title="TESTE", style=None):
        from drawings.orthographic import generate_satellite_orthographic
        from exporters.svg import svg_from_ortho

        views = generate_satellite_orthographic()
        return svg_from_ortho(views, title, style=style)

    def test_data_pos_id_is_emitted(self):
        svg = self._ortho_svg()
        import re

        assert re.search(r'data-pos-id="[^"]+"', svg) is not None

    def test_pos_id_includes_group_and_coords(self):
        svg = self._ortho_svg()
        import re

        m = re.search(r'data-pos-id="(info_[^"]+)"', svg)
        assert m is not None
        pos_id = m.group(1)
        parts = pos_id.split("_")
        assert parts[0] == "info"
        assert float(parts[1]) >= 0
        assert float(parts[2]) >= 0

    def test_move_override_applied_after_reload(self):
        import re
        from dataclasses import asdict
        from drawings.config import OrthoStyle
        from exporters.svg import svg_from_ortho
        from drawings.orthographic import generate_satellite_orthographic

        # style copy like _tab_vistas
        style = OrthoStyle()
        svg = self._ortho_svg(style=style)
        m = re.search(r'<text ([^>]*data-pos-id="(info_[^"]+)")', svg)
        assert m, "expected an info text with data-pos-id"
        pos_id = m.group(2)

        # simulate a move (like _on_text_action_vistas)
        style.text_overrides[pos_id] = {"x": 999.0, "y": 888.0}

        # re-render must apply the override
        views = generate_satellite_orthographic()
        svg2 = svg_from_ortho(views, "TESTE", style=style)
        m2 = re.search(rf'<text ([^>]*data-pos-id="{pos_id}")[^>]*>([^<]*)</text>', svg2)
        assert m2, "moved text missing after re-render"
        attrs = m2.group(1)
        assert float(re.search(r'x="([\d.]+)"', attrs).group(1)) == 999.0
        assert float(re.search(r'y="([\d.]+)"', attrs).group(1)) == 888.0

        # save/load round-trip (OrthoStyle ** asdict → profile.json → OrthoStyle)
        import io, json
        saved = asdict(style)
        loaded_style = OrthoStyle(**json.loads(json.dumps(saved)))
        views3 = generate_satellite_orthographic()
        svg3 = svg_from_ortho(views3, "TESTE", style=loaded_style)
        m3 = re.search(rf'<text ([^>]*data-pos-id="{pos_id}")[^>]*>', svg3)
        assert m3, "moved text lost after save/load round-trip"
        attrs3 = m3.group(1)
        assert float(re.search(r'x="([\d.]+)"', attrs3).group(1)) == 999.0
        assert float(re.search(r'y="([\d.]+)"', attrs3).group(1)) == 888.0

    def test_title_and_view_label_have_pos_id(self):
        import re

        svg = self._ortho_svg()
        assert re.search(r'data-text-id="title"[^>]*data-pos-id="title_', svg)
        assert re.search(r'data-text-id="view_label"[^>]*data-pos-id="view_label_', svg)

    def test_wrap_prancha_still_extracts_title(self):
        from exporters.svg import wrap_for_prancha

        svg = self._ortho_svg("SAT-002 — VISTAS ORTOGRAFICAS")
        wrapped = wrap_for_prancha(svg, code="SAT-002", scale="1:5")
        assert wrapped.count("SAT-002 — VISTAS ORTOGRAFICAS") == 1
        assert "data-pos-id" in wrapped

    def test_group_font_override_still_applies(self):
        import re
        from drawings.config import OrthoStyle

        style = OrthoStyle()
        style.font_size_info = 12.5
        svg = self._ortho_svg(style=style)
        m = re.search(r'<text ([^>]*data-text-id="info")[^>]*>', svg)
        assert m
        assert 'font-size="12.5"' in m.group(1)


class TestDocumentEngineTweeterLabel:
    """O nome do tweeter nos documentos deriva do perfil (tweeter_driver), não é hard-coded."""

    @staticmethod
    def _flat_text(doc) -> str:
        from exporters.document_engine import TableBlock
        parts = []
        for b in getattr(doc, "blocks", []):
            if isinstance(b, TableBlock):
                for row in b.rows:
                    parts.extend(str(c) for c in row)
            else:
                parts.append(str(getattr(b, "text", "")))
        return " | ".join(parts)

    def test_default_profile_uses_dc28f(self):
        from config.profile import default_profile
        from exporters.document_engine import get_all_documents

        docs = get_all_documents(default_profile())
        for code in ("MEM-001", "MEM-002", "GEN-003"):
            text = self._flat_text(docs[code])
            assert "Bomber Tweeter" in text, f"{code} não exibe o tweeter do perfil"

    def test_changed_tweeter_reflected_in_documents(self):
        from config.profile import default_profile
        from exporters.document_engine import get_all_documents

        p = default_profile()
        p.tweeter_driver = "CAT378"
        docs = get_all_documents(p)
        for code in ("MEM-001", "MEM-002", "GEN-003"):
            text = self._flat_text(docs[code])
            assert "CAT 378" in text, f"{code} não refletiu o tweeter alterado ({text[:200]})"
            assert "DC28F-8" not in text


class TestDocumentSlug:
    """Nome de arquivo com código + título (GEN-00x/MEM-00x)."""

    def test_mem001_slug(self):
        from config.profile import default_profile, build_satellite_spec, build_subwoofer_spec
        from exporters.document_engine import document_slug, build_mem001

        p = default_profile()
        s = build_satellite_spec(p)
        w = build_subwoofer_spec(p)
        assert document_slug(build_mem001(p, s, w)) == "MEM-001_especificacoes_tecnicas"

    def test_gen005_slug(self):
        from config.profile import default_profile
        from exporters.document_engine import document_slug, build_gen005

        assert document_slug(build_gen005(default_profile())) == "GEN-005_glossario_de_termos_tecnicos"

    def test_slug_is_ascii_lowercase(self):
        from config.profile import default_profile, build_satellite_spec
        from exporters.document_engine import document_slug, build_gen002

        p = default_profile()
        slug = document_slug(build_gen002(p, build_satellite_spec(p)))
        assert slug == slug.encode("ascii", "ignore").decode("ascii")
        code, title = slug.split("_", 1)
        assert title.islower()


class TestGlossary:
    """Glossário de termos técnicos (GEN-005 + anexo do dossiê)."""

    def test_gen005_in_all_documents(self):
        from config.profile import default_profile
        from exporters.document_engine import get_all_documents

        docs = get_all_documents(default_profile())
        assert "GEN-005" in docs

    def test_gen005_has_glossary_tables(self):
        from config.profile import default_profile
        from exporters.document_engine import build_gen005

        doc = build_gen005(default_profile())
        tables = [b for b in doc.blocks if hasattr(b, "rows")]
        assert len(tables) >= 6  # 6 seções
        terms = {row[0].replace("<b>", "").replace("</b>", "") for t in tables for row in t.rows}
        for expected in ("Qtc", "Fs", "Vas", "MDF", "Travessa (brace)"):
            assert expected in terms, f"Glossário não cobre o termo {expected}"

    def test_glossary_annex_in_consolidated_dossier(self):
        from config.profile import default_profile
        from exporters.document_engine import build_consolidated_document

        doc = build_consolidated_document(default_profile())
        text = " ".join(str(getattr(b, "text", "")) for b in doc.blocks)
        assert "GLOSSÁRIO DE TERMOS TÉCNICOS" in text
        assert "Thiele-Small" in text
        assert "MDF" in text


class TestRelatorioConsolidado:
    """Relatório técnico consolidado PDF (botão 'Gerar Dossier PDF' da GUI)."""

    def test_dossier_to_pdf_generates(self, tmp_path):
        from report.dossier import build_dossier, dossier_to_pdf

        d = build_dossier("default")
        out = tmp_path / "relatorio_consolidado.pdf"
        dossier_to_pdf(d, out)
        assert out.exists()
        assert out.stat().st_size > 100_000  # inclui relatório + desenhos apensados

    def test_consolidated_dossier_append_drawings(self, tmp_path):
        from config.profile import default_profile
        from exporters.document_engine import build_consolidated_document, export_document_all_formats

        doc = build_consolidated_document(default_profile())
        base = tmp_path / "dossie"
        base.mkdir(parents=True, exist_ok=True)
        # Gera com apensamento; desenhos já existem em output/ (gerados pelo all)
        export_document_all_formats(doc, base / "Dossie", profile_name="default")
        pdf = base / "Dossie.pdf"
        assert pdf.exists()
        # Dossier 2 precisa ter mais que o texto puro (desenhos apensados tornam o PDF maior)
        assert pdf.stat().st_size > 500_000


class TestSvgRasterA4Fit:
    """Export dos desenhos do 'ajustar' em PDF A4 com enquadramento maximizado."""

    @staticmethod
    def _ortho_svg():
        from config.profile import default_profile, build_satellite_spec
        from exporters.svg import svg_from_ortho
        from drawings.orthographic import generate_satellite_orthographic

        p = default_profile()
        spec = build_satellite_spec(p)
        views = generate_satellite_orthographic(spec, p.satellite_driver)
        return svg_from_ortho(views, "TESTE", style=p.ortho_style)

    def test_render_svg_a4_pdf_page_size(self, tmp_path):
        import re
        from exporters.svg_raster import render_svg

        fp = str(tmp_path / "a4.pdf")
        render_svg(self._ortho_svg(), fp, "pdf", fit_page=(297, 210))
        raw = open(fp, "rb").read().decode("latin1")
        assert raw.startswith("%PDF")
        m = re.search(r"/MediaBox\s*\[([^\]]+)\]", raw)
        assert m, "PDF sem MediaBox"
        vals = [float(x) for x in m.group(1).split()]
        w, h = vals[2], vals[3]
        # A4 = 841.89 x 595.28 pt
        assert abs(w - 841.89) < 1.0 and abs(h - 595.28) < 1.0

    def test_render_svg_a4_png_matches_page_ratio(self, tmp_path):
        from exporters.svg_raster import render_svg
        from PIL import Image

        fp = str(tmp_path / "a4.png")
        render_svg(self._ortho_svg(), fp, "png", fit_page=(297, 210))
        with Image.open(fp) as im:
            w, h = im.size
        assert abs(w / h - 297 / 210) < 0.05

    def test_render_svg_default_keeps_native_size(self, tmp_path):
        import re
        from exporters.svg_raster import render_svg

        fp = str(tmp_path / "native.pdf")
        render_svg(self._ortho_svg(), fp, "pdf")
        raw = open(fp, "rb").read().decode("latin1")
        m = re.search(r"/MediaBox\s*\[([^\]]+)\]", raw)
        assert m
        vals = [float(x) for x in m.group(1).split()]
        w, h = vals[2], vals[3]
        # sem fit_page a página segue o tamanho natural do desenho (615 x 1166 mm)
        assert w > 800.0  # > A4 em largura (841pt no A4; natural ~1738pt)


class TestPriceDb:
    """Base de preços de projeto (config/price_db.py) + custos no dossier."""

    def test_default_prices_loaded(self, tmp_path):
        from config import price_db

        original = price_db.PRICES_DIR
        price_db.PRICES_DIR = tmp_path / "prices"
        try:
            price_db.ensure_default_prices()
            prices = price_db.load_all_prices()
            assert set(prices) >= {
                "mdf_m2", "acabamento_cab", "borne_cab", "parafuso_m4",
                "parafuso_m6", "bucha_americana", "manta_m2",
                "fibra_siliconada_kg", "cola_pva_l", "pptc_5a", "pptc_2_5a",
            }
            assert "mdf_per_m2" not in prices
            assert "hardware_per_cab" not in prices
            assert "finish_per_cab" not in prices
            assert price_db.get_price("mdf_m2", 0.0) == 180.0
            assert price_db.get_price("borne_cab", 0.0) == 25.0
            assert price_db.get_price("parafuso_m4", 0.0) == 0.8
            assert price_db.get_price("pptc_5a", 0.0) == 3.5
            assert price_db.get_price("pptc_2_5a", 0.0) == 3.0
        finally:
            price_db.PRICES_DIR = original

    def test_save_and_delete_price(self, tmp_path):
        from config import price_db

        original = price_db.PRICES_DIR
        price_db.PRICES_DIR = tmp_path / "prices"
        try:
            price_db.ensure_default_prices()
            price_db.save_price(price_db.PriceSpec(key="mdf_m2", label="MDF", unit="m²", price_brl=250.0))
            assert price_db.get_price("mdf_m2", 0.0) == 250.0
            assert price_db.delete_price("mdf_m2")
            assert price_db.get_price("mdf_m2", 99.0) == 99.0
        finally:
            price_db.PRICES_DIR = original

    def test_granular_hardware_cost_in_dossier(self):
        from report.dossier import build_dossier
        from config.profile import resolve_profile

        profile = resolve_profile("default")
        # A derivação usa DossierCabinet; testa via build_dossier (topologia 2.1)
        d = build_dossier(profile)
        assert d.hardware_items
        keys = {k for k, _, _ in d.hardware_items}
        assert keys == {"borne_cab", "parafuso_m4", "parafuso_m6", "bucha_americana",
                        "manta_m2", "fibra_siliconada_kg", "cola_pva_l", "pptc_5a", "pptc_2_5a"}
        qty_by_key = {k: q for k, q, _ in d.hardware_items}
        assert qty_by_key["borne_cab"] == 4.0   # 2 sat (1 cada) + 1 sub (2)
        assert qty_by_key["parafuso_m4"] == 8.0  # 2 tweeters × 4
        assert qty_by_key["parafuso_m6"] == 32.0  # (2 woofer + 2 sub) × 8
        assert qty_by_key["pptc_2_5a"] == 2.0
        assert qty_by_key["pptc_5a"] == 4.0
        assert d.hardware_cost > 0
        assert d.total_cost == d.mdf_cost + d.drivers_cost + d.hardware_cost + d.finish_cost

    def test_driver_price_brl_feeds_dossier(self):
        from acoustic.driver_db import load_all_specs
        from report.dossier import _driver_unit_price, _driver_fallback_price

        # Com price_brl preenchido na base, o custo unitário do driver vem do DB
        b6 = load_all_specs()["BOMBER6-100-4"]
        assert b6.price_brl == 280.0
        assert _driver_unit_price("BOMBER6-100-4") == 280.0
        assert _driver_unit_price("BOMBER10-4") == 380.0
        # Fallback per-type permanece para drivers sem preço
        assert _driver_fallback_price("subwoofer") == 380.0
        assert _driver_fallback_price("center") == 350.0
        assert _driver_fallback_price("satellite") == 280.0


