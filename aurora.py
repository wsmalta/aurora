#!/usr/bin/env python3
"""AuroraCAD — Programa principal do Projeto Aurora 2.1."""

import sys
import os
import argparse
from pathlib import Path

OUTPUT = Path(__file__).parent / "output"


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

    cab = SatelliteCabinet()
    base = OUTPUT / "satelites"
    base.mkdir(parents=True, exist_ok=True)

    print("[SAT] Gerando lista de corte...")
    bom_txt = format_bom_text(cab)
    (base / "SAT-007_lista_de_corte.txt").write_text(bom_txt, encoding="utf-8")

    print("[SAT] Gerando PDF lista de corte...")
    generate_cutlist_pdf(cab, str(base / "SAT-007_lista_de_corte.pdf"))

    print("[SAT] Gerando vistas ortográficas SVG...")
    ortho_views = generate_satellite_orthographic()
    svg_content = svg_from_ortho(ortho_views, "SAT-002 — VISTAS ORTOGRAFICAS")
    write_svg(
        str(base / "SAT-002_vistas_ortograficas.svg"),
        wrap_for_prancha(svg_content, code="SAT-002", scale="1:2"),
    )

    print("[SAT] Gerando PDF vistas ortográficas...")
    generate_orthographic_pdf(cab, str(base / "SAT-002_vistas_ortograficas.pdf"), ortho_views)

    print("[SAT] Gerando cortes SVG/PDF...")
    sections = generate_satellite_sections()
    svg_sections = svg_from_section(sections, "SAT-003 — CORTES A-A E B-B")
    write_svg(
        str(base / "SAT-003_cortes.svg"),
        wrap_for_prancha(svg_sections, code="SAT-003", scale="1:2"),
    )
    generate_combined_views_pdf(
        sections,
        str(base / "SAT-003_cortes.pdf"),
        code="SAT-003",
        title="SAT-003 — CORTES A-A E B-B",
        subtitle="PROJETO AURORA 2.1 — SATELITE S-165",
        scale="1:2",
    )

    print("[SAT] Gerando vista explodida SVG/PDF...")
    ev = generate_satellite_exploded()
    svg_ev = svg_from_exploded(ev, "SAT-006 — VISTA EXPLODIDA")
    write_svg(
        str(base / "SAT-006_vista_explodida.svg"),
        wrap_for_prancha(svg_ev, code="SAT-006", scale="1:3"),
    )
    generate_document_pdf(
        ev,
        str(base / "SAT-006_vista_explodida.pdf"),
        code="SAT-006",
        title="SAT-006 — VISTA EXPLODIDA",
        subtitle="PROJETO AURORA 2.1 — SATELITE S-165",
        scale="1:3",
    )

    print("[SAT] Gerando DXF...")
    generate_satellite_dxf(str(base / "SAT-002_vistas_ortograficas.dxf"))

    print("[SAT] Gerando planta de corte...")
    from cut_plan.optimizer import optimize, report, plan_to_dxf
    from exporters.pdf import generate_cutplan_pdf

    plan = optimize(cab)
    plan_to_dxf(plan, str(base / "SAT-008_planta_de_corte.dxf"))
    (base / "SAT-008_planta_de_corte.txt").write_text(report(plan), encoding="utf-8")
    generate_cutplan_pdf(cab, plan, str(base / "SAT-008_planta_de_corte.pdf"), code="SAT-008")

    print("[SAT] Gerando painel frontal (usinagem)...")
    from drawings.front_panel import generate_satellite_front_panel
    from drawings.engine import DrawingContext

    fp_view = generate_satellite_front_panel()
    write_svg(
        str(base / "SAT-004_painel_frontal.svg"),
        prancha_svg(
            fp_view,
            "SAT-004 — PAINEL FRONTAL (USINAGEM)",
            "SAT-004",
            "1:2",
        ),
    )
    generate_document_pdf(
        fp_view,
        str(base / "SAT-004_painel_frontal.pdf"),
        code="SAT-004",
        title="SAT-004 — PAINEL FRONTAL (USINAGEM)",
        subtitle="PROJETO AURORA 2.1 — SATELITE S-165",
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

    sv_brace = generate_satellite_brace()
    write_svg(
        str(base / "SAT-005_travamento_estrutural.svg"),
        prancha_svg(
            sv_brace,
            "SAT-005 — TRAVAMENTO ESTRUTURAL",
            "SAT-005",
            "1:1",
        ),
    )
    generate_document_pdf(
        sv_brace,
        str(base / "SAT-005_travamento_estrutural.pdf"),
        code="SAT-005",
        title="SAT-005 — TRAVAMENTO ESTRUTURAL",
        subtitle="PROJETO AURORA 2.1 — SATELITE S-165",
        scale="1:1",
    )

    print("[SAT] Gerando manual de montagem...")
    from drawings.assembly_manual import generate_satellite_assembly

    sv_assembly = generate_satellite_assembly()
    write_svg(
        str(base / "SAT-009_manual_montagem.svg"),
        prancha_svg(
            sv_assembly,
            "SAT-009 — MANUAL DE MONTAGEM",
            "SAT-009",
            "N/A",
        ),
    )
    generate_document_pdf(
        sv_assembly,
        str(base / "SAT-009_manual_montagem.pdf"),
        code="SAT-009",
        title="SAT-009 — MANUAL DE MONTAGEM",
        subtitle="PROJETO AURORA 2.1 — SATELITE S-165",
        scale="N/A",
    )

    print("[SAT] Gerando resposta em frequência...")
    from acoustic.calculator import DRIVERS
    from acoustic.response import export_svg, export_csv

    export_svg(
        DRIVERS["DC160-8"],
        cab.internal_volume_liters,
        str(base / "SAT-010_resposta_frequencia.svg"),
    )
    export_csv(
        DRIVERS["DC160-8"],
        cab.internal_volume_liters,
        str(base / "SAT-010_resposta_frequencia.csv"),
    )
    generate_response_pdf(
        DRIVERS["DC160-8"],
        cab.internal_volume_liters,
        str(base / "SAT-010_resposta_frequencia.pdf"),
        code="SAT-010",
        cabinet_name="SATELITE S-165",
    )

    print("[SAT] Gerando capa SVG/PDF...")
    from drawings.covers import generate_satellite_cover

    sat_cover = generate_satellite_cover()
    write_svg(
        str(base / "SAT-001_capa.svg"),
        prancha_svg(sat_cover, "SAT-001 — CAPA", "SAT-001", "N/A"),
    )
    generate_document_pdf(
        sat_cover,
        str(base / "SAT-001_capa.pdf"),
        code="SAT-001",
        title="SAT-001 — CAPA",
        subtitle="PROJETO AURORA 2.1 — SATELITE S-165",
        scale="N/A",
    )

    print("[SAT] Gerando relatório técnico PDF...")
    from exporters.report import generate_report

    generate_report(cab, str(base / "SAT-011_relatorio_tecnico.pdf"))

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

    cab = SubwooferCabinet()
    base = OUTPUT / "subwoofer"
    base.mkdir(parents=True, exist_ok=True)

    print("[SUB] Gerando lista de corte...")
    bom_txt = format_bom_text(cab)
    (base / "SUB-007_lista_de_corte.txt").write_text(bom_txt, encoding="utf-8")

    print("[SUB] Gerando PDF lista de corte...")
    generate_cutlist_pdf(cab, str(base / "SUB-007_lista_de_corte.pdf"))

    print("[SUB] Gerando vistas ortográficas SVG...")
    ortho_views = generate_subwoofer_orthographic()
    svg_content = svg_from_ortho(ortho_views, "SUB-002 — VISTAS ORTOGRAFICAS")
    write_svg(
        str(base / "SUB-002_vistas_ortograficas.svg"),
        wrap_for_prancha(svg_content, code="SUB-002", scale="1:3"),
    )

    print("[SUB] Gerando PDF vistas ortográficas...")
    generate_orthographic_pdf(cab, str(base / "SUB-002_vistas_ortograficas.pdf"), ortho_views)

    print("[SUB] Gerando cortes SVG/PDF...")
    sections = generate_subwoofer_sections()
    svg_sections = svg_from_section(sections, "SUB-003 — CORTES A-A E B-B")
    write_svg(
        str(base / "SUB-003_cortes.svg"),
        wrap_for_prancha(svg_sections, code="SUB-003", scale="1:3"),
    )
    generate_combined_views_pdf(
        sections,
        str(base / "SUB-003_cortes.pdf"),
        code="SUB-003",
        title="SUB-003 — CORTES A-A E B-B",
        subtitle="PROJETO AURORA 2.1 — SUBWOOFER DUAL 10",
        scale="1:3",
    )

    print("[SUB] Gerando vista explodida SVG/PDF...")
    ev = generate_subwoofer_exploded()
    svg_ev = svg_from_exploded(ev, "SUB-006 — VISTA EXPLODIDA")
    write_svg(
        str(base / "SUB-006_vista_explodida.svg"),
        wrap_for_prancha(svg_ev, code="SUB-006", scale="1:4"),
    )
    generate_document_pdf(
        ev,
        str(base / "SUB-006_vista_explodida.pdf"),
        code="SUB-006",
        title="SUB-006 — VISTA EXPLODIDA",
        subtitle="PROJETO AURORA 2.1 — SUBWOOFER DUAL 10",
        scale="1:4",
    )

    print("[SUB] Gerando DXF...")
    generate_subwoofer_dxf(str(base / "SUB-002_vistas_ortograficas.dxf"))

    print("[SUB] Gerando planta de corte...")
    from cut_plan.optimizer import optimize, report, plan_to_dxf

    plan = optimize(cab)
    plan_to_dxf(plan, str(base / "SUB-008_planta_de_corte.dxf"))
    (base / "SUB-008_planta_de_corte.txt").write_text(report(plan), encoding="utf-8")
    generate_cutplan_pdf(cab, plan, str(base / "SUB-008_planta_de_corte.pdf"), code="SUB-008")

    print("[SUB] Gerando painel frontal (usinagem)...")
    from drawings.front_panel import generate_subwoofer_front_panel
    from drawings.engine import DrawingContext

    sub_fp = generate_subwoofer_front_panel()
    write_svg(
        str(base / "SUB-004_painel_frontal.svg"),
        prancha_svg(sub_fp, "SUB-004 — PAINEL FRONTAL (USINAGEM)", "SUB-004", "1:3"),
    )
    generate_document_pdf(
        sub_fp,
        str(base / "SUB-004_painel_frontal.pdf"),
        code="SUB-004",
        title="SUB-004 — PAINEL FRONTAL (USINAGEM)",
        subtitle="PROJETO AURORA 2.1 — SUBWOOFER DUAL 10",
        scale="1:3",
    )
    with DrawingContext() as ctx:
        ctx.title_block.title = "SUB-004 — PAINEL FRONTAL USINAGEM"
        ctx.title_block.drawing_number = "SUB-004"
        ctx.title_block.scale = "1:3"
        ctx.add_ortho_view(sub_fp, offset_x=20, offset_y=30)
        ctx.save_dxf(str(base / "SUB-004_painel_frontal.dxf"))

    print("[SUB] Gerando travamento estrutural...")
    from drawings.brace_detail import generate_subwoofer_brace

    sv_brace = generate_subwoofer_brace()
    write_svg(
        str(base / "SUB-005_travamento_estrutural.svg"),
        prancha_svg(
            sv_brace,
            "SUB-005 — TRAVAMENTO ESTRUTURAL",
            "SUB-005",
            "1:2",
        ),
    )
    generate_document_pdf(
        sv_brace,
        str(base / "SUB-005_travamento_estrutural.pdf"),
        code="SUB-005",
        title="SUB-005 — TRAVAMENTO ESTRUTURAL",
        subtitle="PROJETO AURORA 2.1 — SUBWOOFER DUAL 10",
        scale="1:2",
    )

    print("[SUB] Gerando manual de montagem...")
    from drawings.assembly_manual import generate_subwoofer_assembly

    sv_assembly = generate_subwoofer_assembly()
    write_svg(
        str(base / "SUB-009_manual_montagem.svg"),
        prancha_svg(
            sv_assembly,
            "SUB-009 — MANUAL DE MONTAGEM",
            "SUB-009",
            "N/A",
        ),
    )
    generate_document_pdf(
        sv_assembly,
        str(base / "SUB-009_manual_montagem.pdf"),
        code="SUB-009",
        title="SUB-009 — MANUAL DE MONTAGEM",
        subtitle="PROJETO AURORA 2.1 — SUBWOOFER DUAL 10",
        scale="N/A",
    )

    print("[SUB] Gerando resposta em frequência...")
    from acoustic.calculator import DRIVERS
    from acoustic.response import export_svg, export_csv

    export_svg(
        DRIVERS["DCS255-4"],
        cab.chamber_volume_liters,
        str(base / "SUB-010_resposta_frequencia.svg"),
    )
    export_csv(
        DRIVERS["DCS255-4"],
        cab.chamber_volume_liters,
        str(base / "SUB-010_resposta_frequencia.csv"),
    )
    generate_response_pdf(
        DRIVERS["DCS255-4"],
        cab.chamber_volume_liters,
        str(base / "SUB-010_resposta_frequencia.pdf"),
        code="SUB-010",
        cabinet_name="SUBWOOFER DUAL 10",
    )

    print("[SUB] Gerando capa SVG/PDF...")
    from drawings.covers import generate_subwoofer_cover

    sub_cover = generate_subwoofer_cover()
    write_svg(
        str(base / "SUB-001_capa.svg"),
        prancha_svg(
            sub_cover,
            "SUB-001 — ESPECIFICACAO GERAL",
            "SUB-001",
            "N/A",
        ),
    )
    generate_document_pdf(
        sub_cover,
        str(base / "SUB-001_capa.pdf"),
        code="SUB-001",
        title="SUB-001 — ESPECIFICACAO GERAL",
        subtitle="PROJETO AURORA 2.1 — SUBWOOFER DUAL 10",
        scale="N/A",
    )

    print("[SUB] Gerando relatório técnico PDF...")
    from exporters.report import generate_report

    generate_report(cab, str(base / "SUB-011_relatorio_tecnico.pdf"))

    print(f"[SUB] Documentos gerados em: {base}")
    print(f"      Peso estimado: {cab.estimate_weight_kg()} kg")
    print(f"      Volume por câmara: {cab.chamber_volume_liters} L")


def generate_combined_cut_plan():
    """Generate combined SAT+SUB cut plan for the full 2.1 system."""
    from models.satellite import SatelliteCabinet
    from models.subwoofer import SubwooferCabinet
    from models.center import CenterCabinet
    from cut_plan.optimizer import optimize, report, plan_to_dxf

    print(
        "[SISTEMA] Gerando planta de corte combinada (2 Satélites + 1 Subwoofer + 1 Canal Central)..."
    )
    sat1 = SatelliteCabinet()
    sat2 = SatelliteCabinet()
    sub = SubwooferCabinet()
    cen = CenterCabinet()
    plan = optimize([sat1, sat2, sub, cen])
    base = OUTPUT / "combinado"
    base.mkdir(parents=True, exist_ok=True)
    plan_to_dxf(
        plan,
        str(base / "SISTEMA-001_planta_de_corte.dxf"),
        "SISTEMA AURORA 2.1 - PLANTA DE CORTE COMBINADA",
    )
    (base / "SISTEMA-001_planta_de_corte.txt").write_text(report(plan), encoding="utf-8")
    print(f"      Chapas: {plan.sheet_count} | Aproveitamento: {plan.utilization:.1%}")

    print("[SISTEMA] Gerando STEP 3D...")
    from core.cad import export_step as _step

    _step(sat1.spec, str(base / "SISTEMA-004_satelite.step"))
    _step(sub.spec, str(base / "SISTEMA-005_subwoofer.step"))
    try:
        _step(cen.spec, str(base / "SISTEMA-006_center.step"))
    except TypeError:
        print("      [AVISO] Canal Central sem modelo 3D — STEP não gerado")
    print("      Modelos STEP salvos em output/combinado/")

    print("[SISTEMA] Gerando relatório técnico combinado...")
    from exporters.report import generate_report, generate_system_report

    generate_report(sat1, str(base / "SISTEMA-002_relatorio_satelite.pdf"))
    generate_report(sub, str(base / "SISTEMA-003_relatorio_subwoofer.pdf"))
    generate_system_report(str(base / "SISTEMA-007_relatorio_unificado.pdf"))
    print("      Relatorios salvos em output/combinado/")


def show_info():
    from models.satellite import SatelliteCabinet
    from models.subwoofer import SubwooferCabinet
    from models.center import CenterCabinet
    from acoustic.calculator import sealed_box, system_summary, DRIVERS
    from acoustic.response import export_svg

    sat = SatelliteCabinet()
    sub = SubwooferCabinet()
    cen = CenterCabinet()

    print("=" * 65)
    print("  PROJETO AURORA 2.1 — SISTEMA HI-FI 2.1 PASSIVO")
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
    r_sat = sealed_box(DRIVERS["DC160-8"], sat.internal_volume_liters)
    print(system_summary(DRIVERS["DC160-8"], sat.internal_volume_liters))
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
    r_sub = sealed_box(DRIVERS["DCS255-4"], sub.chamber_volume_liters)
    print(system_summary(DRIVERS["DCS255-4"], sub.chamber_volume_liters))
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
    print("  [MATERIAL] MDF Ultra Premium 18 mm")
    print("  [ACABAMENTO] PU Preto Acetinado")
    print()

    # Export response curves
    export_svg(
        DRIVERS["DC160-8"],
        sat.internal_volume_liters,
        str(OUTPUT / "satelites" / "SAT-010_resposta_frequencia.svg"),
    )
    export_svg(
        DRIVERS["DCS255-4"],
        sub.chamber_volume_liters,
        str(OUTPUT / "subwoofer" / "SUB-010_resposta_frequencia.svg"),
    )
    from acoustic.response import export_csv

    (OUTPUT / "satelites").mkdir(parents=True, exist_ok=True)
    (OUTPUT / "subwoofer").mkdir(parents=True, exist_ok=True)
    export_csv(
        DRIVERS["DC160-8"],
        sat.internal_volume_liters,
        str(OUTPUT / "satelites" / "SAT-010_resposta_frequencia.csv"),
    )
    export_csv(
        DRIVERS["DCS255-4"],
        sub.chamber_volume_liters,
        str(OUTPUT / "subwoofer" / "SUB-010_resposta_frequencia.csv"),
    )


def generate_general_docs() -> None:
    """Generate GEN documents — general project documentation."""
    from exporters.svg import write_svg, prancha_svg
    from exporters.pdf import generate_document_pdf
    from drawings.general import (
        generate_gen001,
        generate_gen002,
        generate_gen003,
        generate_gen004,
    )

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
        view = gen()
        write_svg(
            str(base / f"{code}.svg"),
            prancha_svg(view, f"{code} — {title}", code, scale),
        )
        generate_document_pdf(
            view,
            str(base / f"{code}.pdf"),
            code=code,
            title=f"{code} — {title}",
            subtitle="PROJETO AURORA 2.1 — DOCUMENTACAO GERAL",
            scale=scale,
        )


def generate_memorial_docs() -> None:
    """Generate Volume III — Memorial documents (MEM-001 to MEM-005)."""
    from exporters.svg import write_svg, prancha_svg
    from exporters.pdf import generate_document_pdf
    from drawings.memorial import (
        generate_mem001,
        generate_mem002,
        generate_mem003,
        generate_mem004,
        generate_mem005,
    )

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
        view = gen()
        write_svg(
            str(base / f"{code}.svg"),
            prancha_svg(view, f"{code} — {title}", code, scale),
        )
        generate_document_pdf(
            view,
            str(base / f"{code}.pdf"),
            code=code,
            title=f"{code} — {title}",
            subtitle="PROJETO AURORA 2.1 — VOLUME III — MEMORIAL",
            scale=scale,
        )


def export_step_models():
    from core.cad import export_step
    from models.satellite import SatelliteCabinet
    from models.subwoofer import SubwooferCabinet
    from models.center import CenterCabinet

    base = OUTPUT / "step"
    base.mkdir(parents=True, exist_ok=True)
    export_step(SatelliteCabinet().spec, str(base / "SAT_satelite.step"))
    export_step(SubwooferCabinet().spec, str(base / "SUB_subwoofer.step"))
    export_step(CenterCabinet().spec, str(base / "CEN_center.step"))
    print(f"[STEP] Modelos exportados para {base}")


def export_stl_models():
    from core.cad import export_stl
    from models.satellite import SatelliteCabinet
    from models.subwoofer import SubwooferCabinet
    from models.center import CenterCabinet

    base = OUTPUT / "stl"
    base.mkdir(parents=True, exist_ok=True)
    export_stl(SatelliteCabinet().spec, str(base / "SAT_satelite.stl"))
    export_stl(SubwooferCabinet().spec, str(base / "SUB_subwoofer.stl"))
    export_stl(CenterCabinet().spec, str(base / "CEN_center.stl"))
    print(f"[STL] Modelos exportados para {base}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aurora.py",
        description="AuroraCAD — Sistema de documentação técnica para o Projeto Aurora 2.1",
    )
    parser.add_argument(
        "comando",
        nargs="?",
        choices=["all", "sat", "sub", "gen", "mem", "sistema", "info", "step", "stl"],
        help="all=tudo, sat=satélites, sub=subwoofer, gen=GEN, mem=MEM, sistema=combinado, info=resumo, step=STEP, stl=STL",
    )
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    if args.comando is None:
        parser.print_help()
        return

    cmd = args.comando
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


if __name__ == "__main__":
    main()
