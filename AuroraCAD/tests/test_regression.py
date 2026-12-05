"""Regression tests — verifies the full pipeline runs without errors."""

import pytest
import os
import sys
import tempfile


def test_import_all_modules():
    """All project modules import cleanly."""
    import models.satellite
    import models.subwoofer
    import core.cabinet
    import core.cad
    import core.panel
    import core.material
    import config.master_spec
    import drawings.orthographic
    import drawings.sections
    import drawings.exploded
    import drawings.layers
    import drawings.title_block
    import drawings.engine
    import exporters.dxf
    import exporters.bom
    import exporters.svg
    import exporters.pdf
    import exporters.report
    import acoustic.calculator
    import acoustic.response
    import cut_plan.optimizer


def test_satellite_all_docs(tmp_path):
    """Generate satellite document set."""
    from models.satellite import SatelliteCabinet
    from exporters.bom import format_bom_text
    from drawings.orthographic import generate_satellite_orthographic
    from drawings.sections import generate_satellite_sections
    from drawings.exploded import generate_satellite_exploded
    from exporters.svg import svg_from_ortho, svg_from_section, svg_from_exploded, write_svg
    from exporters.pdf import generate_cutlist_pdf, generate_orthographic_pdf
    from exporters.dxf import generate_satellite_dxf
    from cut_plan.optimizer import optimize, plan_to_dxf

    cab = SatelliteCabinet()
    base = tmp_path / "sat"
    base.mkdir()

    # BOM
    bom_txt = format_bom_text(cab)
    (base / "SAT-007_lista_de_corte.txt").write_text(bom_txt, encoding="utf-8")
    generate_cutlist_pdf(cab, str(base / "SAT-007_lista_de_corte.pdf"))

    # Ortho
    ortho = generate_satellite_orthographic()
    svg = svg_from_ortho(ortho, "VISTAS")
    write_svg(str(base / "SAT-002_vistas.svg"), svg)
    generate_orthographic_pdf(cab, str(base / "SAT-002_vistas.pdf"), ortho)

    # Sections
    sec = generate_satellite_sections()
    write_svg(str(base / "SAT-003_cortes.svg"), svg_from_section(sec, "CORTES"))

    # Exploded
    ev = generate_satellite_exploded()
    write_svg(str(base / "SAT-006_explodida.svg"), svg_from_exploded(ev, "EXPLODIDA"))

    # DXF
    generate_satellite_dxf(str(base / "SAT-002_vistas_ortograficas.dxf"))

    # Cut plan
    plan = optimize(cab)
    plan_to_dxf(plan, str(base / "SAT-008_planta_de_corte.dxf"))

    assert len(list(base.iterdir())) == 8


def test_subwoofer_all_docs(tmp_path):
    """Generate subwoofer document set."""
    from models.subwoofer import SubwooferCabinet
    from exporters.bom import format_bom_text
    from drawings.orthographic import generate_subwoofer_orthographic
    from drawings.sections import generate_subwoofer_sections
    from drawings.exploded import generate_subwoofer_exploded
    from exporters.svg import svg_from_ortho, svg_from_section, svg_from_exploded, write_svg
    from exporters.pdf import generate_cutlist_pdf, generate_orthographic_pdf
    from exporters.dxf import generate_subwoofer_dxf
    from cut_plan.optimizer import optimize, plan_to_dxf

    cab = SubwooferCabinet()
    base = tmp_path / "sub"
    base.mkdir()

    bom_txt = format_bom_text(cab)
    (base / "SUB-007_lista_de_corte.txt").write_text(bom_txt, encoding="utf-8")
    generate_cutlist_pdf(cab, str(base / "SUB-007_lista_de_corte.pdf"))

    ortho = generate_subwoofer_orthographic()
    svg = svg_from_ortho(ortho, "VISTAS")
    write_svg(str(base / "SUB-002_vistas.svg"), svg)
    generate_orthographic_pdf(cab, str(base / "SUB-002_vistas.pdf"), ortho)

    sec = generate_subwoofer_sections()
    write_svg(str(base / "SUB-003_cortes.svg"), svg_from_section(sec, "CORTES"))

    ev = generate_subwoofer_exploded()
    write_svg(str(base / "SUB-006_explodida.svg"), svg_from_exploded(ev, "EXPLODIDA"))

    generate_subwoofer_dxf(str(base / "SUB-002_vistas_ortograficas.dxf"))

    plan = optimize(cab)
    plan_to_dxf(plan, str(base / "SUB-008_planta_de_corte.dxf"))

    assert len(list(base.iterdir())) == 8


def test_acoustic_response_generation(tmp_path):
    """Acoustic SVG and CSV exports work."""
    from acoustic.calculator import DRIVERS
    from acoustic.response import export_svg, export_csv

    driver = DRIVERS["DC160-8"]
    svg_path = str(tmp_path / "response.svg")
    csv_path = str(tmp_path / "response.csv")
    export_svg(driver, 12.88, svg_path)
    export_csv(driver, 12.88, csv_path)
    assert os.path.getsize(svg_path) > 500
    assert os.path.getsize(csv_path) > 200

    with open(csv_path) as f:
        header = f.readline().strip()
        assert header == "Freq_Hz,SPL_dB"
        data = f.readline().strip()
        assert len(data.split(",")) == 2


def test_info_command_runs(tmp_path, monkeypatch):
    """The info command executes without errors."""
    import aurora as aurora_mod

    monkeypatch.setattr(aurora_mod, "OUTPUT", tmp_path)
    aurora_mod.show_info()


def test_sistema_command_runs(tmp_path, monkeypatch):
    """Combined cut plan command executes without errors."""
    from aurora import generate_combined_cut_plan, OUTPUT
    import aurora as aurora_mod

    monkeypatch.setattr(aurora_mod, "OUTPUT", tmp_path)
    generate_combined_cut_plan()
    combinado = tmp_path / "combinado"
    assert combinado.exists()
    assert (combinado / "SISTEMA-001_planta_de_corte.dxf").exists()
    assert (combinado / "SISTEMA-002_relatorio_satelite.pdf").exists()
    assert (combinado / "SISTEMA-003_relatorio_subwoofer.pdf").exists()
    assert (combinado / "SISTEMA-007_relatorio_unificado.pdf").exists()
    assert (combinado / "SISTEMA-004_satelite.step").exists()
    assert (combinado / "SISTEMA-005_subwoofer.step").exists()
    # Topology-aware: default 2.1 profile has no center channel.
    assert not (combinado / "SISTEMA-006_center.step").exists()
    assert not (combinado / "SISTEMA-006_atmos.step").exists()


def test_gen_mem_generators():
    """GEN and MEM SVG generators produce valid content."""
    from drawings.general import generate_gen001, generate_gen004
    from drawings.memorial import generate_mem001
    from exporters.svg import prancha_svg

    for gen in (generate_gen001, generate_gen004, generate_mem001):
        svg = prancha_svg(gen(), "TEST", "T-001", "N/A")
        assert "<svg" in svg


def test_svg_generators():
    """Orthographic, section and exploded SVG generators produce valid content."""
    from drawings.orthographic import generate_satellite_orthographic
    from drawings.sections import generate_satellite_sections
    from drawings.exploded import generate_satellite_exploded
    from exporters.svg import svg_from_ortho, svg_from_section, svg_from_exploded

    ortho = generate_satellite_orthographic()
    svg = svg_from_ortho(ortho, "TEST")
    assert "<svg" in svg
    assert "TEST" in svg

    sec = generate_satellite_sections()
    svg = svg_from_section(sec, "CORTES")
    assert "<svg" in svg

    ev = generate_satellite_exploded()
    svg = svg_from_exploded(ev, "EXPLODIDA")
    assert "<svg" in svg


def test_cad_3d_model():
    """CadQuery model builds correctly for all cabinets."""
    from models.satellite import SatelliteCabinet
    from models.subwoofer import SubwooferCabinet
    from models.center import CenterCabinet

    for cls in [SatelliteCabinet, SubwooferCabinet]:
        cab = cls()
        assert cab._solid_3d is not None
        assert cab.cad_volume_liters > 0

    cen = CenterCabinet()
    assert cen._solid_3d is not None
    assert cen.cad_volume_liters > 0


def test_center_cabinet():
    """Center channel cabinet builds correctly."""
    from models.center import CenterCabinet, CenterSpec

    cab = CenterCabinet()
    assert cab.name == "Canal Central C-100"
    assert cab.code == "CEN"
    assert len(cab.panels) == 7
    assert cab.estimate_weight_kg() > 0
    assert cab.internal_volume_liters > 0


def test_screw_pcd():
    """Screw holes are generated on PCD, not all at center."""
    from core.panel import screw_holes_on_pcd

    holes = screw_holes_on_pcd(100, 100, 50, 4, 4.0)
    assert len(holes) == 4
    # All should be at different positions
    positions = set((round(h.x, 2), round(h.y, 2)) for h in holes)
    assert len(positions) == 4
    # First hole at start_angle=-90: sin(-90)=-1 -> below center
    assert abs(holes[0].x - 100) < 0.01
    assert holes[0].y < 100


def test_gen_mem_pdf_generation(tmp_path):
    """GEN and MEM PDF documents generate without errors."""
    from exporters.pdf import generate_document_pdf
    from drawings.general import generate_gen001, generate_gen002, generate_gen003, generate_gen004
    from drawings.memorial import (
        generate_mem001,
        generate_mem002,
        generate_mem003,
        generate_mem004,
        generate_mem005,
    )

    for i, gen in enumerate(
        [
            generate_gen001,
            generate_gen002,
            generate_gen003,
            generate_gen004,
            generate_mem001,
            generate_mem002,
            generate_mem003,
            generate_mem004,
            generate_mem005,
        ]
    ):
        view = gen()
        path = str(tmp_path / f"doc_{i}.pdf")
        generate_document_pdf(view, path, code="TEST", title="TEST")
        assert os.path.getsize(path) > 500


def test_all_gen_mem_generators():
    """All 9 GEN/MEM SVG generators produce valid content."""
    from drawings.general import generate_gen001, generate_gen002, generate_gen003, generate_gen004
    from drawings.memorial import (
        generate_mem001,
        generate_mem002,
        generate_mem003,
        generate_mem004,
        generate_mem005,
    )
    from exporters.svg import prancha_svg

    generators = [
        generate_gen001,
        generate_gen002,
        generate_gen003,
        generate_gen004,
        generate_mem001,
        generate_mem002,
        generate_mem003,
        generate_mem004,
        generate_mem005,
    ]
    for gen in generators:
        svg = prancha_svg(gen(), "TEST", "T-001", "N/A")
        assert "<svg" in svg


def test_step_stl_export(tmp_path):
    """STEP and STL export work for satellite, subwoofer, and center."""
    from core.cad import export_step, export_stl
    from config.master_spec import SatelliteSpec, SubwooferSpec
    from models.center import CenterSpec

    step_path = str(tmp_path / "test.step")
    stl_path = str(tmp_path / "test.stl")
    export_step(SatelliteSpec(), step_path)
    export_stl(SubwooferSpec(), stl_path)
    assert os.path.getsize(step_path) > 100
    assert os.path.getsize(stl_path) > 100

    cen_step = str(tmp_path / "test_center.step")
    cen_stl = str(tmp_path / "test_center.stl")
    export_step(CenterSpec(), cen_step)
    export_stl(CenterSpec(), cen_stl)
    assert os.path.getsize(cen_step) > 100
    assert os.path.getsize(cen_stl) > 100


def test_satellite_pdf_generation(tmp_path):
    """Individual SAT PDF drawings generate without errors."""
    from exporters.pdf import generate_document_pdf, generate_combined_views_pdf
    from drawings.front_panel import generate_satellite_front_panel
    from drawings.brace_detail import generate_satellite_brace
    from drawings.assembly_manual import generate_satellite_assembly
    from drawings.sections import generate_satellite_sections
    from drawings.exploded import generate_satellite_exploded
    from drawings.covers import generate_satellite_cover

    for view in [
        generate_satellite_front_panel(),
        generate_satellite_brace(),
        generate_satellite_assembly(),
        generate_satellite_exploded(),
        generate_satellite_cover(),
    ]:
        path = str(tmp_path / f"{view.name.replace(' ', '_')}.pdf")
        generate_document_pdf(view, path, code="TEST", title="TEST")
        assert os.path.getsize(path) > 200

    # Sections are a dict of views
    sections = generate_satellite_sections()
    path = str(tmp_path / "sections.pdf")
    generate_combined_views_pdf(sections, path, code="TEST", title="TEST")
    assert os.path.getsize(path) > 200


def test_subwoofer_bb_shows_brace_in_both_chambers():
    """B-B section renders one window brace in EACH chamber (regression fix: the
    Y-slice check meant for the A-A view also filtered the second chamber in B-B)."""
    from config.master_spec import SubwooferSpec
    from drawings.sections import generate_subwoofer_sections

    s = SubwooferSpec()
    s.brace_type = "window"
    s.brace_quantity = 2
    assert s.num_chambers == 2

    views = generate_subwoofer_sections(spec=s, sub_driver_key="BOMBER10-4")
    plate_fills = {"#d8c8a8", "#e8dfd0"}

    bb = views["bb"]
    bb_plates = [e for e in bb.elements if e.type == "rect" and e.props.get("fill") in plate_fills]
    assert len(bb_plates) == 2, f"expected 1 brace plate per chamber, got {len(bb_plates)}"

    aa = views["aa"]
    aa_plates = [e for e in aa.elements if e.type == "rect" and e.props.get("fill") in plate_fills]
    assert len(aa_plates) == 1, "A-A cuts through the first chamber only"


def _dim_labels(view) -> list[str]:
    return [e.props["text"] for e in view.elements if e.type == "text" and e.props.get("fill") == "#d00"]


def test_subwoofer_window_brace_has_front_back_dims():
    """Window brace sections show depth-position dims to front and back planes."""
    from config.master_spec import SubwooferSpec
    from drawings.sections import generate_subwoofer_sections

    s = SubwooferSpec()
    s.brace_type = "window"
    s.brace_quantity = 2
    views = generate_subwoofer_sections(spec=s, sub_driver_key="BOMBER10-4")

    # A-A and B-B must show the depth position of the brace plane
    for key in ("aa", "bb"):
        labels = _dim_labels(views[key])
        front = [lb for lb in labels if lb.startswith("frente ")]
        back = [lb for lb in labels if lb.startswith("fundo ")]
        assert front and back, f"{key}: missing front/back dims -> {labels}"

    # Values must match the cavity geometry: front gap + brace + back gap = internal depth
    int_d = s.internal_depth
    labels = _dim_labels(views["bb"])
    front_val = float(next(lb.split(" ")[1] for lb in labels if lb.startswith("frente ")))
    back_val = float(next(lb.split(" ")[1] for lb in labels if lb.startswith("fundo ")))
    assert abs((front_val + s.panel + back_val) - int_d) < 0.1, (front_val, back_val, int_d)

    # No bogus height dims (T1/T2) for full-height window braces
    assert not any(lb.startswith("T1") or lb.startswith("T2") for lb in labels)


def test_subwoofer_horizontal_brace_keeps_t1_t2_dims():
    """Horizontal braces keep the T1/T2 height dims in A-A."""
    from config.master_spec import SubwooferSpec
    from drawings.sections import generate_subwoofer_sections

    s = SubwooferSpec(brace_type="horizontal", brace_quantity=4)  # explicit horizontal for T1/T2 dims
    views = generate_subwoofer_sections(spec=s, sub_driver_key="BOMBER10-4")
    labels = _dim_labels(views["aa"])
    assert any(lb.startswith("T1") for lb in labels)
    assert any(lb.startswith("T2") for lb in labels)
