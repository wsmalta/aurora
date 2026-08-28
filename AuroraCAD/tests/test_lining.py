"""Testes do plano de corte da manta de forramento acústico.

Cobre o helper ``models.lining`` (recortes derivados das dimensões internas
do gabinete, com folga de 5 mm) e a integração com o BOM por caixa
(SAT-007 / SUB-007 / CEN-007 / ATM-007) e com o CLI ``aurora.py info``.
"""

from __future__ import annotations

import io
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pytest

from models.lining import (
    DEFAULT_LINING_MATERIAL,
    LINING_CUT_MARGIN_MM,
    LiningCutPlan,
    LiningPiece,
    format_lining_plans,
    format_lining_table,
    lining_cut_plan,
    lining_note,
)
from config.profile import build_satellite_spec, build_subwoofer_spec, build_center_spec
from models.satellite import SatelliteCabinet
from models.subwoofer import SubwooferCabinet
from models.center import CenterCabinet
from config.profile import ProjectProfile


# ── 1. Helper puro ──────────────────────────────────────────────────────────

class TestLiningHelper:
    def test_satellite_default_dimensions(self):
        """Satélite S-165: 200×470×235 com painel 18 e frente 36.
        Int = 164×434×181. Folga 5 → 159×429 / 176×429 / 159×176."""
        plan = lining_cut_plan(
            cab_type="satellite",
            int_w=164, int_h=434, int_d=181,
            position_name="Satélite",
        )
        assert plan.cab_type == "satellite"
        assert plan.position_name == "Satélite"
        assert plan.material == DEFAULT_LINING_MATERIAL
        assert plan.margin_mm == LINING_CUT_MARGIN_MM
        # 3 faces: Fundo (1 pç), Laterais (2 pçs), Topo/Base (2 pçs) = 5 recortes
        assert plan.total_pieces == 5
        # Verifica dimensões por face
        by_face = {p.face: p for p in plan.pieces}
        assert by_face["Painel de Fundo"].width_mm == pytest.approx(159)
        assert by_face["Painel de Fundo"].height_mm == pytest.approx(429)
        assert by_face["Laterais (Esq/Dir)"].width_mm == pytest.approx(176)
        assert by_face["Laterais (Esq/Dir)"].height_mm == pytest.approx(429)
        assert by_face["Topo / Base"].width_mm == pytest.approx(159)
        assert by_face["Topo / Base"].height_mm == pytest.approx(176)

    def test_subwoofer_uses_chamber_width(self):
        """Subwoofer 620×420×340: int=584×384×286, chamber_w=274.
        Peças por câmara: Fundo 269×379, Laterais 281×379, Topo/Base 269×281."""
        plan = lining_cut_plan(
            cab_type="subwoofer",
            int_w=584, int_h=384, int_d=286,
            position_name="Subwoofer",
            chamber_w=274,
            per_chamber=True,
        )
        assert plan.per_chamber is True
        by_face = {p.face: p for p in plan.pieces}
        # Fundo e Topo/Base usam chamber_w
        assert by_face["Painel de Fundo"].width_mm == pytest.approx(269)
        assert by_face["Topo / Base"].width_mm == pytest.approx(269)
        # Laterais usam profundidade interna
        assert by_face["Laterais (Esq/Dir)"].width_mm == pytest.approx(281)
        # 1 + 2 + 2 = 5 recortes POR câmara
        assert plan.total_pieces == 5
        # Área por câmara
        assert plan.total_area_m2 == pytest.approx(
            (269 * 379 + 2 * 281 * 379 + 2 * 269 * 281) / 1_000_000,
            rel=1e-3,
        )

    def test_subwoofer_no_chamber_uses_internal_width(self):
        """Sem chamber_w, peças usam L_int (não por câmara) — fallback."""
        plan = lining_cut_plan(
            cab_type="subwoofer",
            int_w=584, int_h=384, int_d=286,
            position_name="Subwoofer",
        )
        by_face = {p.face: p for p in plan.pieces}
        assert by_face["Painel de Fundo"].width_mm == pytest.approx(579)

    def test_zero_dimensions_yield_no_pieces(self):
        plan = lining_cut_plan(
            cab_type="satellite",
            int_w=0, int_h=0, int_d=0,
        )
        assert plan.pieces == ()
        assert plan.total_pieces == 0
        assert plan.total_area_m2 == 0.0

    def test_negative_dimensions_clamped(self):
        plan = lining_cut_plan(
            cab_type="satellite",
            int_w=-10, int_h=-5, int_d=2,
        )
        # int_w/int_h ficam 0 após clamp → nenhuma peça
        assert plan.pieces == ()

    def test_custom_margin(self):
        plan = lining_cut_plan(
            cab_type="satellite",
            int_w=164, int_h=434, int_d=181,
            margin_mm=10.0,
        )
        by_face = {p.face: p for p in plan.pieces}
        assert by_face["Painel de Fundo"].width_mm == pytest.approx(154)
        assert by_face["Painel de Fundo"].height_mm == pytest.approx(424)

    def test_custom_material(self):
        plan = lining_cut_plan(
            cab_type="satellite",
            int_w=164, int_h=434, int_d=181,
            material="Lã de Rocha 50 mm",
        )
        assert plan.material == "Lã de Rocha 50 mm"

    def test_piece_label_with_qty(self):
        p1 = LiningPiece(face="Fundo", width_mm=159, height_mm=429, qty=1)
        p2 = LiningPiece(face="Laterais", width_mm=176, height_mm=429, qty=2)
        assert p1.label_with_qty == "159 × 429 mm (1 pç)"
        assert p2.label_with_qty == "176 × 429 mm (2 pçs)"

    def test_piece_area(self):
        p = LiningPiece(face="Fundo", width_mm=159, height_mm=429, qty=2)
        # 159 * 429 * 2 / 1e6 = 0.1364
        assert p.area_m2 == pytest.approx(0.1364, rel=1e-3)

    def test_lining_note_mentions_subwoofer_chambers(self):
        n = lining_note("subwoofer")
        assert "câmara" in n.lower() or "câmaras" in n.lower()
        assert "5 mm" in n
        assert "frontal" in n.lower()

    def test_lining_note_generic(self):
        n = lining_note()
        assert "5 mm" in n
        assert "frontal" in n.lower()


# ── 2. Formatadores de tabela ──────────────────────────────────────────────

class TestLiningFormatters:
    def test_format_lining_table_satellite(self):
        plan = lining_cut_plan(
            cab_type="satellite", int_w=164, int_h=434, int_d=181,
            position_name="Satélite",
        )
        headers, rows = format_lining_table(plan, include_total=True)
        assert headers == ["Painel", "Dimensões de corte (folga 5 mm)"]
        assert len(rows) == 4  # 3 faces + total
        # Última linha é o total
        assert "Total" in rows[-1][0]
        assert "5 recortes" in rows[-1][1]
        assert "m²" in rows[-1][1]

    def test_format_lining_table_no_total(self):
        plan = lining_cut_plan(
            cab_type="satellite", int_w=164, int_h=434, int_d=181,
        )
        headers, rows = format_lining_table(plan, include_total=False)
        assert len(rows) == 3  # só as faces

    def test_format_lining_plans_aggregates(self):
        plans = [
            lining_cut_plan("satellite", 164, 434, 181, "Sat"),
            lining_cut_plan("center", 384, 174, 164, "Cen"),
        ]
        headers, rows = format_lining_plans(plans, include_total=True)
        assert headers[0] == "Gabinete"
        assert "TOTAL" in rows[-1][0] or "Total" in rows[-1][0]
        assert "m²" in rows[-1][2]

    def test_format_lining_plans_empty(self):
        headers, rows = format_lining_plans([], include_total=True)
        # Sem planos, retorna apenas a linha de total zerada
        assert len(rows) == 1
        assert "Total" in rows[0][0] or "TOTAL" in rows[0][0]
        assert "0 recortes" in rows[0][1]


# ── 3. Integração com BOM por caixa (SAT-007 / SUB-007 / CEN-007 / ATM-007) ──

class TestBomDocumentHasLining:
    """A lista de peças por caixa deve incluir a seção de recortes da manta."""

    def _build(self, builder, profile, factory):
        return factory(spec=builder(profile))

    def test_sat_bom_has_lining_section(self):
        from exporters.document_engine import build_bom_document
        p = ProjectProfile()
        cab = SatelliteCabinet(spec=build_satellite_spec(p))
        doc = build_bom_document("SAT", cab)
        # Serializa os blocos para verificar conteúdo
        text = _dump_doc(doc)
        assert "MANTA" in text.upper()
        assert "159" in text and "429" in text  # dimensões dos recortes do satélite
        assert "frontal" in text.lower()
        assert "Poliéster" in text or "poliéster" in text.lower()

    def test_sub_bom_has_lining_section_per_chamber(self):
        from exporters.document_engine import build_bom_document
        p = ProjectProfile()
        cab = SubwooferCabinet(spec=build_subwoofer_spec(p))
        doc = build_bom_document("SUB", cab)
        text = _dump_doc(doc)
        assert "MANTA" in text.upper()
        # chamber_w=274 → 269 mm
        assert "269" in text
        # depth 286 → 281
        assert "281" in text
        assert "frontal" in text.lower()

    def test_cen_bom_has_lining_section(self):
        from exporters.document_engine import build_bom_document
        p = ProjectProfile()
        cab = CenterCabinet(spec=build_center_spec(p))
        doc = build_bom_document("CEN", cab)
        text = _dump_doc(doc)
        assert "MANTA" in text.upper()
        # Central: int_w = 420-2*18 = 384, int_h = 210-2*18 = 174, int_d = 200-18-18 = 146
        # Folga 5: 379×169 (Painel de Fundo)
        assert "379" in text


# ── 4. CLI info ────────────────────────────────────────────────────────────

class TestCliInfoHasLining:
    def test_cli_info_prints_lining_block(self, tmp_path, monkeypatch):
        """Roda ``aurora.py info`` e verifica que o bloco MANTA aparece."""
        import aurora
        # show_info chama vários atributos do cab. Para isolar o teste do MANTA,
        # criamos subclasses leves que sobrescrevem as properties/propriedades
        # que o teste não precisa exercitar.
        from models.satellite import SatelliteCabinet as _Sat
        from models.subwoofer import SubwooferCabinet as _Sub
        from models.center import CenterCabinet as _Cen

        class _StubSat(_Sat):
            internal_volume_liters = 10.0
            cad_internal_volume_liters = 10.0
            cad_volume_liters = 12.0
            panels = []
            def estimate_weight_kg(self_inner):
                return 10.0

        class _StubSub(_Sub):
            internal_volume_liters = 30.0
            cad_internal_volume_liters = 60.0
            cad_volume_liters = 50.0
            panels = []
            chamber_volume_liters = 30.0
            def estimate_weight_kg(self_inner):
                return 30.0

        class _StubCen(_Cen):
            internal_volume_liters = 10.0
            panels = []
            def estimate_weight_kg(self_inner):
                return 7.5

        monkeypatch.setattr("models.satellite.SatelliteCabinet", _StubSat)
        monkeypatch.setattr("models.subwoofer.SubwooferCabinet", _StubSub)
        monkeypatch.setattr("models.center.CenterCabinet", _StubCen)
        # Mock do sealed_box/system_summary (evita cálculo acústico)
        import acoustic.calculator as _calc
        monkeypatch.setattr(_calc, "sealed_box", lambda *a, **k: None)
        monkeypatch.setattr(_calc, "system_summary", lambda *a, **k: "(stub)")

        # Mock do export de curvas (evita I/O)
        monkeypatch.setattr("acoustic.response.export_svg", lambda *a, **k: None)
        monkeypatch.setattr("acoustic.response.export_csv", lambda *a, **k: None)
        monkeypatch.chdir(tmp_path)

        buf = io.StringIO()
        with redirect_stdout(buf):
            aurora.show_info()
        out = buf.getvalue()

        assert "MANTA" in out
        assert "159" in out and "429" in out  # satélite
        assert "269" in out  # subwoofer (chamber_w - 5)
        assert "281" in out  # subwoofer (depth - 5)


# ── Helpers de serialização ─────────────────────────────────────────────────

def _dump_doc(doc) -> str:
    """Serializa os blocos do Document para uma string textual (para asserts)."""
    parts: list[str] = []
    for b in doc.blocks:
        t = type(b).__name__
        if hasattr(b, "text"):
            parts.append(f"[{t}] {b.text}")
        if hasattr(b, "title"):
            parts.append(f"[{t}] {b.title}")
        if hasattr(b, "rows"):
            for r in b.rows:
                parts.append("  " + " | ".join(str(c) for c in r))
        if hasattr(b, "items"):
            for it in b.items:
                parts.append("  - " + str(it))
    return "\n".join(parts)
