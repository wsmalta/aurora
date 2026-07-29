#!/usr/bin/env python3
"""AuroraCAD — Programa principal do Projeto Aurora 2.1."""

import sys
import os
import argparse
from pathlib import Path
from typing import Optional

from config.profile import (
    ProjectProfile, resolve_profile, init_default_profile, list_profiles,
    save_profile, default_profile, PROFILE_DIR,
    create_profile, delete_profile, duplicate_profile, show_profile,
    export_profile, import_profile, edit_profile, profile_exists,
    PRESETS, create_preset, profile_path,
)

OUTPUT = Path(__file__).parent / "output"

_profile: Optional[ProjectProfile] = None


def get_profile() -> ProjectProfile:
    global _profile
    if _profile is None:
        _profile = default_profile()
    return _profile


def generate_satellite_docs():
    from models.satellite import SatelliteCabinet
    from exporters.bom import format_bom_text
    from exporters.svg import (
        svg_from_ortho,
        svg_from_section,
        svg_from_exploded,
        write_svg,
        prancha_svg,
        wrap_for_prancha,
    )
    from exporters.dxf import generate_satellite_dxf
    from exporters.pdf import (
        generate_cutlist_pdf,
        generate_orthographic_pdf,
        generate_document_pdf,
        generate_combined_views_pdf,
        generate_cutplan_pdf,
        generate_response_pdf,
    )
    from drawings.orthographic import generate_satellite_orthographic
    from drawings.sections import generate_satellite_sections
    from drawings.exploded import generate_satellite_exploded
    from config.profile import build_satellite_spec

    p = get_profile()
    sat_spec = build_satellite_spec(p)
    cab = SatelliteCabinet(spec=sat_spec, name=p.satellite_name, code=p.satellite_code)
    base = OUTPUT / "satelites"
    base.mkdir(parents=True, exist_ok=True)

    pn = p.project_name
    ps = p.project_subtitle
    mat = f"{p.material.name} {sat_spec.panel:.0f} mm"
    fin = p.finish if p.finish else "PU Preto Acetinado"
    sat_drv = p.satellite_driver

    print("[SAT] Gerando lista de corte...")
    bom_txt = format_bom_text(cab)
    (base / "SAT-007_lista_de_corte.txt").write_text(bom_txt, encoding="utf-8")

    print("[SAT] Gerando PDF lista de corte...")
    generate_cutlist_pdf(cab, str(base / "SAT-007_lista_de_corte.pdf"), pn)

    print("[SAT] Gerando vistas ortográficas SVG...")
    ortho_views = generate_satellite_orthographic(sat_spec, sat_drv)
    svg_content = svg_from_ortho(ortho_views, "SAT-002 — VISTAS ORTOGRAFICAS", style=p.ortho_style)
    write_svg(
        str(base / "SAT-002_vistas_ortograficas.svg"),
        wrap_for_prancha(svg_content, code="SAT-002", scale="1:2", project_name=pn, style=p.ortho_style),
    )

    print("[SAT] Gerando PDF vistas ortográficas...")
    generate_orthographic_pdf(cab, str(base / "SAT-002_vistas_ortograficas.pdf"), ortho_views, pn, mat)

    print("[SAT] Gerando cortes SVG/PDF...")
    sections = generate_satellite_sections(sat_spec, sat_drv)
    svg_sections = svg_from_section(sections, "SAT-003 — CORTES A-A E B-B", style=p.section_style)
    write_svg(
        str(base / "SAT-003_cortes.svg"),
        wrap_for_prancha(svg_sections, code="SAT-003", scale="1:2", project_name=pn, style=p.section_style),
    )
    generate_combined_views_pdf(
        sections,
        str(base / "SAT-003_cortes.pdf"),
        code="SAT-003",
        title="SAT-003 — CORTES A-A E B-B",
        subtitle=f"{pn} — {cab.name}",
        scale="1:2",
    )

    print("[SAT] Gerando vista explodida SVG/PDF...")
    ev = generate_satellite_exploded(sat_spec)
    svg_ev = svg_from_exploded(ev, "SAT-006 — VISTA EXPLODIDA", style=p.exploded_style)
    write_svg(
        str(base / "SAT-006_vista_explodida.svg"),
        wrap_for_prancha(svg_ev, code="SAT-006", scale="1:3", project_name=pn, style=p.exploded_style),
    )
    generate_document_pdf(
        ev,
        str(base / "SAT-006_vista_explodida.pdf"),
        code="SAT-006",
        title="SAT-006 — VISTA EXPLODIDA",
        subtitle=f"{pn} — {cab.name}",
        scale="1:3",
    )

    print("[SAT] Gerando DXF...")
    generate_satellite_dxf(str(base / "SAT-002_vistas_ortograficas.dxf"), cab.name, "SAT-002")

    print("[SAT] Gerando planta de corte...")
    from cut_plan.optimizer import optimize, report, plan_to_dxf, plan_to_svg, plan_to_png, plan_to_pdf_visual
    from exporters.pdf import generate_cutplan_pdf

    plan = optimize(cab)
    plan_to_dxf(plan, str(base / "SAT-008_planta_de_corte.dxf"))
    plan_to_svg(plan, str(base / "SAT-008_planta_de_corte.svg"), "SAT-008 — PLANTA DE CORTE", style=p.cutplan_style)
    plan_to_png(plan, str(base / "SAT-008_planta_de_corte.png"), "SAT-008 — PLANTA DE CORTE")
    plan_to_pdf_visual(plan, str(base / "SAT-008_planta_de_corte_visual.pdf"), "SAT-008 — PLANTA DE CORTE")
    (base / "SAT-008_planta_de_corte.txt").write_text(report(plan), encoding="utf-8")
    generate_cutplan_pdf(cab, plan, str(base / "SAT-008_planta_de_corte.pdf"), code="SAT-008", project_name=pn)

    print("[SAT] Gerando painel frontal (usinagem)...")
    from drawings.front_panel import generate_satellite_front_panel
    from drawings.engine import DrawingContext

    fp_view = generate_satellite_front_panel(sat_spec, sat_drv)
    write_svg(
        str(base / "SAT-004_painel_frontal.svg"),
        prancha_svg(
            fp_view,
            "SAT-004 — PAINEL FRONTAL (USINAGEM)",
            "SAT-004",
            "1:2",
            project_name=pn,
        ),
    )
    generate_document_pdf(
        fp_view,
        str(base / "SAT-004_painel_frontal.pdf"),
        code="SAT-004",
        title="SAT-004 — PAINEL FRONTAL (USINAGEM)",
        subtitle=f"{pn} — {cab.name}",
        scale="1:2",
    )
    with DrawingContext() as ctx:
        ctx.title_block.title = "SAT-004 — PAINEL FRONTAL USINAGEM"
        ctx.title_block.drawing_number = "SAT-004"
        ctx.title_block.scale = "1:2"
        ctx.add_ortho_view(fp_view, offset_x=20, offset_y=30)
        ctx.save_dxf(str(base / "SAT-004_painel_frontal.dxf"))

    print("[SAT] Gerando travamento estrutural...")
    from drawings.brace_detail import generate_satellite_brace

    sv_brace = generate_satellite_brace(sat_spec)
    write_svg(
        str(base / "SAT-005_travamento_estrutural.svg"),
        prancha_svg(
            sv_brace,
            "SAT-005 — TRAVAMENTO ESTRUTURAL",
            "SAT-005",
            "1:1",
            project_name=pn,
        ),
    )
    generate_document_pdf(
        sv_brace,
        str(base / "SAT-005_travamento_estrutural.pdf"),
        code="SAT-005",
        title="SAT-005 — TRAVAMENTO ESTRUTURAL",
        subtitle=f"{pn} — {cab.name}",
        scale="1:1",
    )

    print("[SAT] Gerando manual de montagem...")
    from drawings.assembly_manual import generate_satellite_assembly

    sv_assembly = generate_satellite_assembly(sat_spec, cab.name)
    write_svg(
        str(base / "SAT-009_manual_montagem.svg"),
        prancha_svg(
            sv_assembly,
            "SAT-009 — MANUAL DE MONTAGEM",
            "SAT-009",
            "N/A",
            project_name=pn,
        ),
    )
    generate_document_pdf(
        sv_assembly,
        str(base / "SAT-009_manual_montagem.pdf"),
        code="SAT-009",
        title="SAT-009 — MANUAL DE MONTAGEM",
        subtitle=f"{pn} — {cab.name}",
        scale="N/A",
    )

    print("[SAT] Gerando resposta em frequência...")
    from acoustic.calculator import DRIVERS
    from acoustic.response import export_svg, export_csv

    sat_driver = DRIVERS[sat_drv]
    export_svg(
        sat_driver,
        cab.internal_volume_liters,
        str(base / "SAT-010_resposta_frequencia.svg"),
    )
    export_csv(
        sat_driver,
        cab.internal_volume_liters,
        str(base / "SAT-010_resposta_frequencia.csv"),
    )
    generate_response_pdf(
        sat_driver,
        cab.internal_volume_liters,
        str(base / "SAT-010_resposta_frequencia.pdf"),
        code="SAT-010",
        cabinet_name=DRIVERS[sat_drv].name,
        project_name=pn,
    )

    print("[SAT] Gerando capa SVG/PDF...")
    from drawings.covers import generate_satellite_cover

    sat_cover = generate_satellite_cover(sat_spec, sat_drv, pn, ps)
    write_svg(
        str(base / "SAT-001_capa.svg"),
        prancha_svg(sat_cover, "SAT-001 — CAPA", "SAT-001", "N/A", project_name=pn),
    )
    generate_document_pdf(
        sat_cover,
        str(base / "SAT-001_capa.pdf"),
        code="SAT-001",
        title="SAT-001 — CAPA",
        subtitle=f'PROJETO AURORA 2.1 — SATELITE ({DRIVERS[p.satellite_driver].name})',
        scale="N/A",
    )

    print("[SAT] Gerando relatório técnico PDF...")
    from exporters.report import generate_report

    generate_report(cab, str(base / "SAT-011_relatorio_tecnico.pdf"), sat_drv, mat, fin, pn, ps)

    print(f"[SAT] Documentos gerados em: {base}")
    print(f"      Peso estimado: {cab.estimate_weight_kg()} kg")
    print(f"      Volume interno: {cab.internal_volume_liters} L")


def generate_subwoofer_docs():
    from models.subwoofer import SubwooferCabinet
    from exporters.bom import format_bom_text
    from exporters.svg import (
        svg_from_ortho,
        svg_from_section,
        svg_from_exploded,
        write_svg,
        prancha_svg,
        wrap_for_prancha,
    )
    from exporters.dxf import generate_subwoofer_dxf
    from exporters.pdf import (
        generate_cutlist_pdf,
        generate_orthographic_pdf,
        generate_document_pdf,
        generate_combined_views_pdf,
        generate_cutplan_pdf,
        generate_response_pdf,
    )
    from drawings.orthographic import generate_subwoofer_orthographic
    from drawings.sections import generate_subwoofer_sections
    from drawings.exploded import generate_subwoofer_exploded
    from config.profile import build_subwoofer_spec

    p = get_profile()
    sub_spec = build_subwoofer_spec(p)
    cab = SubwooferCabinet(spec=sub_spec, name=p.subwoofer_name, code=p.subwoofer_code)
    base = OUTPUT / "subwoofer"
    base.mkdir(parents=True, exist_ok=True)

    pn = p.project_name
    ps = p.project_subtitle
    mat = f"{p.material.name} {sub_spec.panel:.0f} mm"
    fin = p.finish if p.finish else "PU Preto Acetinado"
    sub_drv = p.subwoofer_driver

    print("[SUB] Gerando lista de corte...")
    bom_txt = format_bom_text(cab)
    (base / "SUB-007_lista_de_corte.txt").write_text(bom_txt, encoding="utf-8")

    print("[SUB] Gerando PDF lista de corte...")
    generate_cutlist_pdf(cab, str(base / "SUB-007_lista_de_corte.pdf"), pn)

    print("[SUB] Gerando vistas ortográficas SVG...")
    ortho_views = generate_subwoofer_orthographic(sub_spec)
    svg_content = svg_from_ortho(ortho_views, "SUB-002 — VISTAS ORTOGRAFICAS", style=p.ortho_style)
    write_svg(str(base / "SUB-002_vistas_ortograficas.svg"), wrap_for_prancha(svg_content, code="SUB-002", scale="1:3", project_name=pn, style=p.ortho_style))

    print("[SUB] Gerando PDF vistas ortográficas...")
    generate_orthographic_pdf(cab, str(base / "SUB-002_vistas_ortograficas.pdf"), ortho_views, pn, mat)

    print("[SUB] Gerando cortes SVG/PDF...")
    sections = generate_subwoofer_sections(sub_spec, sub_drv)
    svg_sections = svg_from_section(sections, "SUB-003 — CORTES A-A E B-B", style=p.section_style)
    write_svg(str(base / "SUB-003_cortes.svg"), wrap_for_prancha(svg_sections, code="SUB-003", scale="1:3", project_name=pn, style=p.section_style))
    generate_combined_views_pdf(sections, str(base / "SUB-003_cortes.pdf"), code="SUB-003", title="SUB-003 — CORTES A-A E B-B", subtitle=f"{pn} — {cab.name}", scale="1:3")

    print("[SUB] Gerando vista explodida SVG/PDF...")
    ev = generate_subwoofer_exploded(sub_spec)
    svg_ev = svg_from_exploded(ev, "SUB-006 — VISTA EXPLODIDA", style=p.exploded_style)
    write_svg(str(base / "SUB-006_vista_explodida.svg"), wrap_for_prancha(svg_ev, code="SUB-006", scale="1:4", project_name=pn, style=p.exploded_style))
    generate_document_pdf(ev, str(base / "SUB-006_vista_explodida.pdf"), code="SUB-006", title="SUB-006 — VISTA EXPLODIDA", subtitle=f"{pn} — {cab.name}", scale="1:4")

    print("[SUB] Gerando DXF...")
    generate_subwoofer_dxf(str(base / "SUB-002_vistas_ortograficas.dxf"), cab.name, "SUB-002")

    print("[SUB] Gerando planta de corte...")
    from cut_plan.optimizer import optimize, report, plan_to_dxf, plan_to_svg, plan_to_png, plan_to_pdf_visual
    plan = optimize(cab)
    plan_to_dxf(plan, str(base / "SUB-008_planta_de_corte.dxf"))
    plan_to_svg(plan, str(base / "SUB-008_planta_de_corte.svg"), "SUB-008 — PLANTA DE CORTE", style=p.cutplan_style)
    plan_to_png(plan, str(base / "SUB-008_planta_de_corte.png"), "SUB-008 — PLANTA DE CORTE")
    plan_to_pdf_visual(plan, str(base / "SUB-008_planta_de_corte_visual.pdf"), "SUB-008 — PLANTA DE CORTE")
    (base / "SUB-008_planta_de_corte.txt").write_text(report(plan), encoding="utf-8")
    generate_cutplan_pdf(cab, plan, str(base / "SUB-008_planta_de_corte.pdf"), code="SUB-008", project_name=pn)

    print("[SUB] Gerando painel frontal (usinagem)...")
    from drawings.front_panel import generate_subwoofer_front_panel
    from drawings.engine import DrawingContext
    sub_fp = generate_subwoofer_front_panel(sub_spec)
    write_svg(str(base / "SUB-004_painel_frontal.svg"), prancha_svg(sub_fp, "SUB-004 — PAINEL FRONTAL (USINAGEM)", "SUB-004", "1:3", project_name=pn))
    generate_document_pdf(sub_fp, str(base / "SUB-004_painel_frontal.pdf"), code="SUB-004", title="SUB-004 — PAINEL FRONTAL (USINAGEM)", subtitle=f"{pn} — {cab.name}", scale="1:3")
    with DrawingContext() as ctx:
        ctx.title_block.title = "SUB-004 — PAINEL FRONTAL USINAGEM"
        ctx.title_block.drawing_number = "SUB-004"
        ctx.title_block.scale = "1:3"
        ctx.add_ortho_view(sub_fp, offset_x=20, offset_y=30)
        ctx.save_dxf(str(base / "SUB-004_painel_frontal.dxf"))

    print("[SUB] Gerando travamento estrutural...")
    from drawings.brace_detail import generate_subwoofer_brace
    sv_brace = generate_subwoofer_brace(sub_spec)
    write_svg(str(base / "SUB-005_travamento_estrutural.svg"), prancha_svg(sv_brace, "SUB-005 — TRAVAMENTO ESTRUTURAL", "SUB-005", "1:2", project_name=pn))
    generate_document_pdf(sv_brace, str(base / "SUB-005_travamento_estrutural.pdf"), code="SUB-005", title="SUB-005 — TRAVAMENTO ESTRUTURAL", subtitle=f"{pn} — {cab.name}", scale="1:2")

    print("[SUB] Gerando manual de montagem...")
    from drawings.assembly_manual import generate_subwoofer_assembly
    sv_assembly = generate_subwoofer_assembly(sub_spec, cab.name)
    write_svg(str(base / "SUB-009_manual_montagem.svg"), prancha_svg(sv_assembly, "SUB-009 — MANUAL DE MONTAGEM", "SUB-009", "N/A", project_name=pn))
    generate_document_pdf(sv_assembly, str(base / "SUB-009_manual_montagem.pdf"), code="SUB-009", title="SUB-009 — MANUAL DE MONTAGEM", subtitle=f"{pn} — {cab.name}", scale="N/A")

    print("[SUB] Gerando resposta em frequência...")
    from acoustic.calculator import DRIVERS
    from acoustic.response import export_svg, export_csv
    sub_driver = DRIVERS[sub_drv]
    export_svg(sub_driver, cab.chamber_volume_liters, str(base / "SUB-010_resposta_frequencia.svg"))
    export_csv(sub_driver, cab.chamber_volume_liters, str(base / "SUB-010_resposta_frequencia.csv"))
    generate_response_pdf(sub_driver, cab.chamber_volume_liters, str(base / "SUB-010_resposta_frequencia.pdf"), code="SUB-010", cabinet_name=DRIVERS[sub_drv].name, project_name=pn)

    print("[SUB] Gerando capa SVG/PDF...")
    from drawings.covers import generate_subwoofer_cover
    sub_cover = generate_subwoofer_cover(sub_spec, sub_drv, pn, ps)
    write_svg(str(base / "SUB-001_capa.svg"), prancha_svg(sub_cover, "SUB-001 — ESPECIFICACAO GERAL", "SUB-001", "N/A", project_name=pn))
    generate_document_pdf(sub_cover, str(base / "SUB-001_capa.pdf"), code="SUB-001", title="SUB-001 — ESPECIFICACAO GERAL", subtitle=f"{pn} — {cab.name}", scale="N/A")

    print("[SUB] Gerando relatório técnico PDF...")
    from exporters.report import generate_report
    generate_report(cab, str(base / "SUB-011_relatorio_tecnico.pdf"), sub_drv, mat, fin, pn, ps)

    print(f"[SUB] Documentos gerados em: {base}")
    print(f"      Peso estimado: {cab.estimate_weight_kg()} kg")
    print(f"      Volume por câmara: {cab.chamber_volume_liters} L")


def generate_combined_cut_plan():
    """Generate combined SAT+SUB cut plan for the full 2.1 system."""
    from models.satellite import SatelliteCabinet
    from models.subwoofer import SubwooferCabinet
    from models.center import CenterCabinet
    from cut_plan.optimizer import optimize, report, plan_to_dxf, plan_to_svg, plan_to_png, plan_to_pdf_visual
    from config.profile import build_satellite_spec, build_subwoofer_spec, build_center_spec

    print(
        "[SISTEMA] Gerando planta de corte combinada (2 Satélites + 1 Subwoofer + 1 Canal Central)..."
    )
    p = get_profile()
    sat1 = SatelliteCabinet(spec=build_satellite_spec(p), name=p.satellite_name, code=p.satellite_code)
    sat2 = SatelliteCabinet(spec=build_satellite_spec(p), name=p.satellite_name, code=p.satellite_code)
    sub = SubwooferCabinet(spec=build_subwoofer_spec(p), name=p.subwoofer_name, code=p.subwoofer_code)
    cen = CenterCabinet(spec=build_center_spec(p), name=p.center_name, code=p.center_code)
    plan = optimize([sat1, sat2, sub, cen])
    base = OUTPUT / "combinado"
    base.mkdir(parents=True, exist_ok=True)
    plan_to_dxf(
        plan,
        str(base / "SISTEMA-001_planta_de_corte.dxf"),
        f"{p.project_name} - PLANTA DE CORTE COMBINADA",
    )
    p_sys = get_profile()
    plan_to_svg(plan, str(base / "SISTEMA-001_planta_de_corte.svg"), "SISTEMA-001 — PLANTA DE CORTE COMBINADA", style=p_sys.cutplan_style)
    plan_to_png(plan, str(base / "SISTEMA-001_planta_de_corte.png"), "SISTEMA-001 — PLANTA DE CORTE COMBINADA")
    plan_to_pdf_visual(plan, str(base / "SISTEMA-001_planta_de_corte_visual.pdf"), "SISTEMA-001 — PLANTA DE CORTE COMBINADA")
    (base / "SISTEMA-001_planta_de_corte.txt").write_text(report(plan), encoding="utf-8")
    print(f"      Chapas: {plan.sheet_count} | Aproveitamento: {plan.utilization:.1%}")

    print("[SISTEMA] Gerando STEP 3D...")
    from core.cad import export_step as _step

    _step(sat1.spec, str(base / "SISTEMA-004_satelite.step"))
    _step(sub.spec, str(base / "SISTEMA-005_subwoofer.step"))
    _step(cen.spec, str(base / "SISTEMA-006_center.step"))
    print("      Modelos STEP salvos em output/combinado/")

    print("[SISTEMA] Gerando relatório técnico combinado...")
    from exporters.report import generate_report, generate_system_report

    pn = p.project_name
    ps = p.project_subtitle
    mat = f"{p.material.name} 18 mm"
    fin = p.finish if p.finish else "PU Preto Acetinado"
    generate_report(sat1, str(base / "SISTEMA-002_relatorio_satelite.pdf"), p.satellite_driver, mat, fin, pn, ps)
    generate_report(sub, str(base / "SISTEMA-003_relatorio_subwoofer.pdf"), p.subwoofer_driver, mat, fin, pn, ps)
    generate_system_report(str(base / "SISTEMA-007_relatorio_unificado.pdf"), p.satellite_driver, p.subwoofer_driver, pn, ps, mat, fin)
    print("      Relatorios salvos em output/combinado/")


def show_info():
    from models.satellite import SatelliteCabinet
    from models.subwoofer import SubwooferCabinet
    from models.center import CenterCabinet
    from acoustic.calculator import sealed_box, system_summary, DRIVERS
    from acoustic.response import export_svg
    from config.profile import build_satellite_spec, build_subwoofer_spec, build_center_spec

    p = get_profile()
    sat = SatelliteCabinet(spec=build_satellite_spec(p), name=p.satellite_name, code=p.satellite_code)
    sub = SubwooferCabinet(spec=build_subwoofer_spec(p), name=p.subwoofer_name, code=p.subwoofer_code)
    cen = CenterCabinet(spec=build_center_spec(p), name=p.center_name, code=p.center_code)

    print("=" * 65)
    print(f"  {p.project_name} — {p.project_subtitle}")
    print("=" * 65)
    print()
    print("  [SATÉLITES]")
    print(f"  Dimensões externas: {sat.spec.width} x {sat.spec.height} x {sat.spec.depth} mm")
    print(
        f"  Volume interno:     {sat.internal_volume_liters} L  (3D: {sat.cad_internal_volume_liters} L)"
    )
    print(f"  Volume MDF (3D):    {sat.cad_volume_liters} L")
    print(f"  Peso estimado:      {sat.estimate_weight_kg()} kg")
    print(f"  Painéis:            {len(sat.panels)}")
    print(f"  Área MDF:           {sat.total_mdf_area_m2:.2f} m²")
    print()
    r_sat = sealed_box(DRIVERS[p.satellite_driver], sat.internal_volume_liters)
    print(system_summary(DRIVERS[p.satellite_driver], sat.internal_volume_liters))
    print()
    print("  [SUBWOOFER]")
    print(f"  Dimensões externas: {sub.spec.width} x {sub.spec.height} x {sub.spec.depth} mm")
    print(
        f"  Volume total (3D):  {sub.cad_internal_volume_liters} L  (fórmula: {sub.chamber_volume_liters * 2:.1f} L)"
    )
    print(f"  Volume por câmara:  {sub.chamber_volume_liters} L")
    print(f"  Volume MDF (3D):    {sub.cad_volume_liters} L")
    print(f"  Peso estimado:      {sub.estimate_weight_kg()} kg")
    print(f"  Painéis:            {len(sub.panels)}")
    print(f"  Área MDF:           {sub.total_mdf_area_m2:.2f} m²")
    print()
    r_sub = sealed_box(DRIVERS[p.subwoofer_driver], sub.chamber_volume_liters)
    print(system_summary(DRIVERS[p.subwoofer_driver], sub.chamber_volume_liters))
    print()
    print()
    print("  [CANAL CENTRAL]")
    print(f"  Dimensões externas: {cen.spec.width} x {cen.spec.height} x {cen.spec.depth} mm")
    print(f"  Volume interno:     {cen.internal_volume_liters} L")
    print(f"  Peso estimado:      {cen.estimate_weight_kg()} kg")
    print(f"  Painéis:            {len(cen.panels)}")
    print(f"  Área MDF:           {cen.total_mdf_area_m2:.2f} m²")
    print()
    print("  [AMPLIFICAÇÃO] Externa")
    print("  [TIPO] Selado")
    print(f"  [MATERIAL] {p.material.name} {sat.spec.panel:.0f} mm")
    print(f"  [ACABAMENTO] {p.finish if p.finish else 'PU Preto Acetinado'}")
    print()

    # Export response curves
    from acoustic.response import export_csv

    (OUTPUT / "satelites").mkdir(parents=True, exist_ok=True)
    (OUTPUT / "subwoofer").mkdir(parents=True, exist_ok=True)
    export_svg(DRIVERS[p.satellite_driver], sat.internal_volume_liters, str(OUTPUT / "satelites" / "SAT-010_resposta_frequencia.svg"))
    export_svg(DRIVERS[p.subwoofer_driver], sub.chamber_volume_liters, str(OUTPUT / "subwoofer" / "SUB-010_resposta_frequencia.svg"))
    export_csv(DRIVERS[p.satellite_driver], sat.internal_volume_liters, str(OUTPUT / "satelites" / "SAT-010_resposta_frequencia.csv"))
    export_csv(DRIVERS[p.subwoofer_driver], sub.chamber_volume_liters, str(OUTPUT / "subwoofer" / "SUB-010_resposta_frequencia.csv"))


def generate_general_docs() -> None:
    """Generate GEN documents — general project documentation."""
    from config.profile import build_satellite_spec, build_subwoofer_spec
    from exporters.svg import write_svg, prancha_svg
    from exporters.pdf import generate_document_pdf
    from drawings.general import (
        generate_gen001,
        generate_gen002,
        generate_gen003,
        generate_gen004,
    )

    p = get_profile()
    sat_spec = build_satellite_spec(p)
    sub_spec = build_subwoofer_spec(p)
    pn = p.project_name

    base = OUTPUT / "general"
    base.mkdir(parents=True, exist_ok=True)

    generators = [
        ("GEN-001", generate_gen001, "Matriz Mestra de Dimensoes", "N/A"),
        ("GEN-002", generate_gen002, "Especificacao Geral de Fabricacao", "N/A"),
        ("GEN-003", generate_gen003, "Lista Geral de Materiais (BOM)", "N/A"),
        ("GEN-004", generate_gen004, "Indice e Controle de Revisoes", "N/A"),
    ]

    for code, gen, title, scale in generators:
        print(f"[GEN] Gerando {code}...")
        if code == "GEN-001":
            view = gen(sat_spec=sat_spec, sub_spec=sub_spec, sat_driver_key=p.satellite_driver, sub_driver_key=p.subwoofer_driver)
        elif code == "GEN-003":
            view = gen(sat_driver_key=p.satellite_driver, sub_driver_key=p.subwoofer_driver)
        else:
            view = gen()
        write_svg(
            str(base / f"{code}.svg"),
            prancha_svg(view, f"{code} — {title}", code, scale, project_name=pn),
        )
        generate_document_pdf(
            view,
            str(base / f"{code}.pdf"),
            code=code,
            title=f"{code} — {title}",
            subtitle=f"{pn} — DOCUMENTACAO GERAL",
            scale=scale,
        )


def generate_memorial_docs() -> None:
    """Generate Volume III — Memorial documents (MEM-001 to MEM-005)."""
    from config.profile import build_satellite_spec, build_subwoofer_spec
    from exporters.svg import write_svg, prancha_svg
    from exporters.pdf import generate_document_pdf
    from drawings.memorial import (
        generate_mem001,
        generate_mem002,
        generate_mem003,
        generate_mem004,
        generate_mem005,
    )

    p = get_profile()
    sat_spec = build_satellite_spec(p)
    sub_spec = build_subwoofer_spec(p)
    pn = p.project_name
    fin = p.finish if p.finish else "PU Preto Acetinado"
    mat = f"{p.material.name} {sat_spec.panel:.0f} mm ({p.material.density_kgm3:.0f} kg/m3)"

    base = OUTPUT / "memorial"
    base.mkdir(parents=True, exist_ok=True)

    generators = [
        ("MEM-001", generate_mem001, "Especificacoes Tecnicas", "N/A"),
        ("MEM-002", generate_mem002, "Materiais e Fornecedores", "N/A"),
        ("MEM-003", generate_mem003, "Cabeamento e Esquema Eletrico", "N/A"),
        ("MEM-004", generate_mem004, "Posicionamento no Ambiente", "N/A"),
        ("MEM-005", generate_mem005, "Checklist Final e Manutencao", "N/A"),
    ]

    for code, gen, title, scale in generators:
        print(f"[MEM] Gerando {code}...")
        if code == "MEM-001":
            view = gen(sat_spec=sat_spec, sub_spec=sub_spec, sat_driver_key=p.satellite_driver, sub_driver_key=p.subwoofer_driver, project_name=pn, project_subtitle=p.project_subtitle, material_name=mat, finish=fin)
        else:
            view = gen()
        write_svg(
            str(base / f"{code}.svg"),
            prancha_svg(view, f"{code} — {title}", code, scale, project_name=pn),
        )
        generate_document_pdf(
            view,
            str(base / f"{code}.pdf"),
            code=code,
            title=f"{code} — {title}",
            subtitle=f"{pn} — VOLUME III — MEMORIAL",
            scale=scale,
        )


def export_step_models():
    from core.cad import export_step
    from models.satellite import SatelliteCabinet
    from models.subwoofer import SubwooferCabinet
    from models.center import CenterCabinet
    from config.profile import build_satellite_spec, build_subwoofer_spec, build_center_spec

    p = get_profile()
    base = OUTPUT / "step"
    base.mkdir(parents=True, exist_ok=True)
    export_step(build_satellite_spec(p), str(base / "SAT_satelite.step"))
    export_step(build_subwoofer_spec(p), str(base / "SUB_subwoofer.step"))
    export_step(build_center_spec(p), str(base / "CEN_center.step"))
    print(f"[STEP] Modelos exportados para {base}")


def export_stl_models():
    from core.cad import export_stl
    from models.satellite import SatelliteCabinet
    from models.subwoofer import SubwooferCabinet
    from models.center import CenterCabinet
    from config.profile import build_satellite_spec, build_subwoofer_spec, build_center_spec

    p = get_profile()
    base = OUTPUT / "stl"
    base.mkdir(parents=True, exist_ok=True)
    export_stl(build_satellite_spec(p), str(base / "SAT_satelite.stl"))
    export_stl(build_subwoofer_spec(p), str(base / "SUB_subwoofer.stl"))
    export_stl(build_center_spec(p), str(base / "CEN_center.stl"))
    print(f"[STL] Modelos exportados para {base}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aurora.py",
        description="AuroraCAD — Sistema de documentação técnica para o Projeto Aurora 2.1",
    )
    parser.add_argument(
        "comando",
        nargs="?",
        choices=["all", "sat", "sub", "gen", "mem", "sistema", "info", "step", "stl", "validate", "dossier", "config", "profile"],
        help="all=tudo, sat=satélites, sub=subwoofer, gen=GEN, mem=MEM, sistema=combinado, info=resumo, step=STEP, stl=STL, validate=validar specs, dossier=relatório consolidado PDF, config=perfis (legado), profile=gerenciar perfis",
    )
    parser.add_argument(
        "--profile", "-p",
        default=None,
        help="Nome do perfil (em config/profiles/) ou caminho para arquivo .json",
    )
    return parser


def _cmd_profile(args, sub_args):
    """Handle 'profile' command for full profile management."""
    if not sub_args:
        print("  Uso: aurora.py profile <subcomando> [args...]")
        print("  Subcomandos:")
        print("    init                     — Recria perfil default")
        print("    list                     — Lista perfis")
        print("    show <nome>              — Exibe detalhes do perfil")
        print("    new  <nome> [base]       — Cria novo perfil (opcional: baseado em outro)")
        print("    edit <nome>              — Edita perfil no editor de texto")
        print("    delete <nome>            — Remove perfil")
        print("    duplicate <nome> <novo>  — Duplica perfil")
        print("    export <nome> <destino>  — Exporta para arquivo .json")
        print("    import <caminho>         — Importa de arquivo .json")
        print("    preset <nome>            — Cria perfil a partir de um preset")
        print("    presets                  — Lista presets disponíveis")
        return True
    sub = sub_args[0].lower()
    rest = sub_args[1:]

    if sub == "init":
        init_default_profile(force=True)
        print("  Perfil default recriado.")

    elif sub == "list":
        profiles = list_profiles()
        if profiles:
            print("  Perfis disponíveis:")
            for pf in profiles:
                print(f"    {pf.stem}")
        else:
            print("  Nenhum perfil encontrado.")

    elif sub == "show":
        if not rest:
            print("  Uso: aurora.py profile show <nome>")
            return True
        show_profile(rest[0])

    elif sub == "new":
        if not rest:
            print("  Uso: aurora.py profile new <nome> [base]")
            return True
        name = rest[0]
        base = rest[1] if len(rest) > 1 else None
        create_profile(name, based_on=base)

    elif sub == "edit":
        if not rest:
            print("  Uso: aurora.py profile edit <nome>")
            return True
        edit_profile(rest[0])

    elif sub == "delete":
        if not rest:
            print("  Uso: aurora.py profile delete <nome>")
            return True
        delete_profile(rest[0])

    elif sub == "duplicate":
        if len(rest) < 2:
            print("  Uso: aurora.py profile duplicate <nome> <novo>")
            return True
        duplicate_profile(rest[0], rest[1])

    elif sub == "export":
        if len(rest) < 2:
            print("  Uso: aurora.py profile export <nome> <destino>")
            return True
        export_profile(rest[0], rest[1])

    elif sub == "import":
        if not rest:
            print("  Uso: aurora.py profile import <caminho>")
            return True
        import_profile(rest[0])

    elif sub == "presets":
        print("  Presets disponíveis:")
        for name, info in PRESETS.items():
            desc = info.get("description", "")
            print(f"    {name}: {desc}")

    elif sub == "preset":
        if not rest:
            print("  Uso: aurora.py profile preset <nome>")
            return True
        if rest[0] in PRESETS:
            create_preset(rest[0])
        else:
            print(f"  Preset desconhecido: {rest[0]}")
            print(f"  Disponíveis: {', '.join(PRESETS)}")

    else:
        print(f"  Subcomando desconhecido: '{sub}'")
        print("  Use: aurora.py profile")
    return True


def _run_validation():
    from core.validation import run_all, report
    from config.master_spec import SatelliteSpec, SubwooferSpec
    for name, spec_cls in [("SAT (Satélite)", SatelliteSpec), ("SUB (Subwoofer)", SubwooferSpec)]:
        spec = spec_cls()
        errs = run_all(spec)
        print(f"\n  {name}")
        for line in report(errs).split("\n"):
            print(f"    {line}")


def main():
    parser = build_parser()
    args, extra = parser.parse_known_args()

    if args.comando is None:
        parser.print_help()
        return

    # Load profile
    global _profile
    _profile = resolve_profile(args.profile)

    # Profile subcommand (new)
    if args.comando == "profile":
        _cmd_profile(args, extra)
        return

    # Config subcommand (legacy)
    if args.comando == "config":
        if extra and extra[0] in ("init", "list"):
            _cmd_profile(args, extra)
        else:
            print("  Use: aurora.py config init | aurora.py config list")
            print("  (ou use 'aurora.py profile' para gerenciamento completo)")
        return

    cmd = args.comando
    if cmd == "validate":
        _run_validation()
        return
    if cmd == "all":
        generate_satellite_docs()
        print()
        generate_subwoofer_docs()
        print()
        generate_general_docs()
        print()
        generate_memorial_docs()
        print()
        generate_combined_cut_plan()
        print()
        export_step_models()
        print()
        export_stl_models()
    elif cmd == "sat":
        generate_satellite_docs()
    elif cmd == "sub":
        generate_subwoofer_docs()
    elif cmd == "gen":
        generate_general_docs()
    elif cmd == "mem":
        generate_memorial_docs()
    elif cmd == "info":
        show_info()
    elif cmd == "sistema":
        generate_combined_cut_plan()
    elif cmd == "step":
        export_step_models()
    elif cmd == "stl":
        export_stl_models()
    elif cmd == "dossier":
        from report.dossier import build_dossier, dossier_to_pdf
        d = build_dossier(_profile)
        out = OUTPUT / "dossier" / "relatorio_consolidado.pdf"
        out.parent.mkdir(parents=True, exist_ok=True)
        dossier_to_pdf(d, str(out))
        print(f"  Relatório consolidado gerado: {out}")


if __name__ == "__main__":
    main()
