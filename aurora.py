#!/usr/bin/env python3
"""AuroraCAD — Programa principal do Projeto Aurora 2.1."""

import sys
import os
import argparse
import copy
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Optional

from core.log import get_logger

log = get_logger(__name__)

from config.builders import CabinetGenConfig
from config.profile import (
    ProjectProfile, resolve_profile, init_default_profile, list_profiles,
    save_profile, default_profile, PROFILE_DIR,
    create_profile, delete_profile, duplicate_profile, show_profile,
    export_profile, import_profile, edit_profile, profile_exists,
    PRESETS, create_preset, profile_path,
)

OUTPUT = Path(__file__).parent / "output"
BACKUP_DIR = Path(__file__).parent / "output_backups"

_profile: Optional[ProjectProfile] = None


def get_profile() -> ProjectProfile:
    global _profile
    if _profile is None:
        _profile = default_profile()
    return _profile


def _topology_has(cab_type: str) -> bool:
    """True if the active profile's topology includes a position of cab_type."""
    from config.system_topology import get_topology
    topo = get_topology((get_profile().topology if get_profile() else "2.1") or "2.1")
    return any(p.cab_type == cab_type for p in topo.positions)


BACKUP_ZIP_LIMIT = 50  # max backup files before cleanup


def _backup_output(profile_name: str) -> Path | None:
    """Zip output/ contents into output_backups/<profile>_<timestamp>.zip."""
    if not OUTPUT.exists() or not any(OUTPUT.iterdir()):
        return None
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_name = profile_name.replace(" ", "_").replace("/", "-")
    zip_path = BACKUP_DIR / f"{safe_name}_{ts}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for fpath in OUTPUT.rglob("*"):
            if fpath.is_file():
                arcname = str(fpath.relative_to(OUTPUT.parent))
                zf.write(fpath, arcname)
    # rotate old backups
    backups = sorted(BACKUP_DIR.glob(f"{safe_name}_*.zip"))
    while len(backups) > BACKUP_ZIP_LIMIT:
        backups[0].unlink()
        backups = backups[1:]
    log.info("  Backup: %s", zip_path)
    return zip_path


def _generate_cabinet_docs(cfg: CabinetGenConfig, *, override_cab=None, override_spec=None, override_driver=None, override_base=None, position_label: str = "", driver_label: str = "") -> None:
    """Generic function to generate all documentation for a cabinet type."""
    from exporters.bom import format_bom_text
    from exporters.svg import (
        svg_from_ortho, svg_from_section, svg_from_exploded,
        write_svg, prancha_svg, wrap_for_prancha,
    )
    from exporters.pdf import (
        generate_cutlist_pdf, generate_orthographic_pdf,
        generate_document_pdf, generate_combined_views_pdf,
        generate_cutplan_pdf, generate_response_pdf,
    )
    from drawings.engine import DrawingContext
    from cut_plan.optimizer import optimize, report, plan_to_dxf, plan_to_svg, plan_to_png, plan_to_pdf_visual, apply_layout
    from acoustic.calculator import DRIVERS
    from acoustic.response import export_svg, export_csv
    from exporters.report import generate_report

    p = get_profile()
    spec = override_spec if override_spec is not None else cfg.spec_builder(p)
    cab = override_cab if override_cab is not None else cfg.cab_class(
        spec=spec,
        name=getattr(p, cfg.name_attr),
        code=getattr(p, cfg.code_attr),
    )
    base = Path(override_base) if override_base else OUTPUT / cfg.output_dir_name
    base.mkdir(parents=True, exist_ok=True)
    drv = override_driver if override_driver is not None else getattr(p, cfg.driver_attr)
    pr = cfg.prefix
    from config.system_topology import get_topology
    topo = get_topology(p.topology)
    ps = f"SISTEMA {topo.label.upper()} PASSIVO" if topo else p.project_subtitle
    pn = p.project_name
    if not position_label:
        from config.builders import get_driver_label
        if pr == "SAT":
            position_label = "Satélite Principal"
            driver_label = get_driver_label(p.satellite_driver)
        elif pr == "SUB":
            position_label = "Subwoofer Dual 10\""
            driver_label = get_driver_label(p.subwoofer_driver)
        elif pr == "CEN":
            position_label = "Canal Central C-100"
            driver_label = get_driver_label(p.center_driver)
        elif pr == "ATM":
            position_label = "Atmos A-100"
            driver_label = get_driver_label(p.satellite_driver)
        else:
            position_label = cab.name
            driver_label = "Driver Padrão"
    display_pn = f"{pn} — {position_label} ({driver_label})" if position_label else pn
    display_sub = f"{cab.name} — {position_label} ({driver_label})" if position_label else f"{pn} — {cab.name}"
    mat = f"{p.material.name} {spec.panel:.0f} mm"
    fin = p.finish if p.finish else "PU Preto Acetinado"
    vol = getattr(cab, cfg.volume_attr)
    cd = cfg.codes
    sc = cfg.scales

    def _fp(path: str) -> str:
        return str(base / path)

    def _code(doc_type: str) -> str:
        return f"{pr}-{cd[doc_type]}"

    # BOM
    log.info("[%s] Gerando lista de corte...", pr)
    bom_txt = format_bom_text(cab)
    Path(_fp(f"{_code('bom')}_lista_de_corte.txt")).write_text(bom_txt, encoding="utf-8")
    generate_cutlist_pdf(cab, _fp(f"{_code('bom')}_lista_de_corte.pdf"), pn)

    # Ortho views  (SAT/CEN: fn(spec, *_driver_key=X); SUB: fn(spec))
    log.info("[%s] Gerando vistas ortográficas SVG/PDF...", pr)
    if pr == "SAT":
        ortho_views = cfg.ortho_fn(spec, sat_driver_key=drv)
    elif pr == "CEN":
        ortho_views = cfg.ortho_fn(spec, center_driver_key=drv)
    else:
        ortho_views = cfg.ortho_fn(spec)
    svg_ortho = svg_from_ortho(ortho_views, f"{_code('ortho')} — VISTAS ORTOGRAFICAS", style=p.ortho_style)
    write_svg(_fp(f"{_code('ortho')}_vistas_ortograficas.svg"),
        wrap_for_prancha(svg_ortho, code=_code("ortho"), scale=sc["ortho"], project_name=display_pn, style=p.ortho_style))
    generate_orthographic_pdf(cab, _fp(f"{_code('ortho')}_vistas_ortograficas.pdf"), ortho_views, display_pn, mat)

    # Sections
    log.info("[%s] Gerando cortes SVG/PDF...", pr)
    sections = cfg.section_fn(spec, drv)
    svg_sec = svg_from_section(sections, f"{_code('sections')} — CORTES A-A E B-B", style=p.section_style)
    write_svg(_fp(f"{_code('sections')}_cortes.svg"),
        wrap_for_prancha(svg_sec, code=_code("sections"), scale=sc["sections"], project_name=display_pn, style=p.section_style))
    generate_combined_views_pdf(sections, _fp(f"{_code('sections')}_cortes.pdf"),
        code=_code("sections"), title=f"{_code('sections')} — CORTES A-A E B-B",
        subtitle=display_sub, scale=sc["sections"])

    # Exploded
    log.info("[%s] Gerando vista explodida SVG/PDF...", pr)
    ev = cfg.exploded_fn(spec)
    svg_ev = svg_from_exploded(ev, f"{_code('exploded')} — VISTA EXPLODIDA", style=p.exploded_style)
    write_svg(_fp(f"{_code('exploded')}_vista_explodida.svg"),
        wrap_for_prancha(svg_ev, code=_code("exploded"), scale=sc["exploded"], project_name=display_pn, style=p.exploded_style))
    generate_document_pdf(ev, _fp(f"{_code('exploded')}_vista_explodida.pdf"),
        code=_code("exploded"), title=f"{_code('exploded')} — VISTA EXPLODIDA",
        subtitle=display_sub, scale=sc["exploded"])

    # DXF
    log.info("[%s] Gerando DXF...", pr)
    cfg.dxf_fn(_fp(f"{_code('ortho')}_vistas_ortograficas.dxf"), cab.name, _code("ortho"), cab.spec)

    # Cut plan
    log.info("[%s] Gerando planta de corte...", pr)
    plan = optimize(cab)
    apply_layout(plan, p.cutplan_layout.get(pr.lower()))
    plan_to_dxf(plan, _fp(f"{_code('cut_plan')}_planta_de_corte.dxf"))
    plan_to_svg(plan, _fp(f"{_code('cut_plan')}_planta_de_corte.svg"),
        f"{_code('cut_plan')} — PLANTA DE CORTE", style=p.cutplan_style)
    plan_to_png(plan, _fp(f"{_code('cut_plan')}_planta_de_corte.png"),
        f"{_code('cut_plan')} — PLANTA DE CORTE")
    plan_to_pdf_visual(plan, _fp(f"{_code('cut_plan')}_planta_de_corte_visual.pdf"),
        f"{_code('cut_plan')} — PLANTA DE CORTE")
    Path(_fp(f"{_code('cut_plan')}_planta_de_corte.txt")).write_text(report(plan), encoding="utf-8")
    generate_cutplan_pdf(cab, plan, _fp(f"{_code('cut_plan')}_planta_de_corte.pdf"),
        code=_code("cut_plan"), project_name=display_pn)

    # Front panel  (SAT/CEN: fn(spec, *_driver_key=X); SUB: fn(spec))
    log.info("[%s] Gerando painel frontal (usinagem)...", pr)
    if pr == "SAT":
        fp_view = cfg.front_panel_fn(spec, sat_driver_key=drv)
    elif pr == "CEN":
        fp_view = cfg.front_panel_fn(spec, center_driver_key=drv)
    else:
        fp_view = cfg.front_panel_fn(spec)
    svg_front = svg_from_ortho({"front": fp_view}, f"{_code('front_panel')} — PAINEL FRONTAL (USINAGEM)", style=p.frontal_style)
    write_svg(_fp(f"{_code('front_panel')}_painel_frontal.svg"),
        wrap_for_prancha(svg_front, code=_code("front_panel"), scale=sc["front_panel"], project_name=display_pn, style=p.frontal_style))
    generate_document_pdf(fp_view, _fp(f"{_code('front_panel')}_painel_frontal.pdf"),
        code=_code("front_panel"), title=f"{_code('front_panel')} — PAINEL FRONTAL (USINAGEM)",
        subtitle=display_sub, scale=sc["front_panel"])
    with DrawingContext() as ctx:
        ctx.title_block.title = f"{_code('front_panel')} — PAINEL FRONTAL USINAGEM"
        ctx.title_block.drawing_number = _code("front_panel")
        ctx.title_block.scale = sc["front_panel"]
        ctx.add_ortho_view(fp_view, offset_x=20, offset_y=30)
        ctx.save_dxf(_fp(f"{_code('front_panel')}_painel_frontal.dxf"))

    # Brace (skip for cabinet types without brace — e.g. center)
    if cfg.brace_fn:
        log.info("[%s] Gerando travamento estrutural...", pr)
        sv_brace = cfg.brace_fn(spec)
        svg_brace = svg_from_ortho({"front": sv_brace}, f"{_code('brace')} — TRAVAMENTO ESTRUTURAL", style=p.brace_style)
        write_svg(_fp(f"{_code('brace')}_travamento_estrutural.svg"),
            wrap_for_prancha(svg_brace, code=_code("brace"), scale=sc["brace"], project_name=display_pn, style=p.brace_style))
        generate_document_pdf(sv_brace, _fp(f"{_code('brace')}_travamento_estrutural.pdf"),
            code=_code("brace"), title=f"{_code('brace')} — TRAVAMENTO ESTRUTURAL",
            subtitle=display_sub, scale=sc["brace"])

    # Assembly manual
    log.info("[%s] Gerando manual de montagem...", pr)
    sv_assembly = cfg.assembly_fn(spec, cab.name)
    write_svg(_fp(f"{_code('assembly')}_manual_montagem.svg"),
        prancha_svg(sv_assembly, f"{_code('assembly')} — MANUAL DE MONTAGEM",
            _code("assembly"), "N/A", project_name=display_pn))
    generate_document_pdf(sv_assembly, _fp(f"{_code('assembly')}_manual_montagem.pdf"),
        code=_code("assembly"), title=f"{_code('assembly')} — MANUAL DE MONTAGEM",
        subtitle=display_sub, scale="N/A")

    # Frequency response
    log.info("[%s] Gerando resposta em frequência...", pr)
    export_svg(DRIVERS[drv], vol, _fp(f"{_code('response')}_resposta_frequencia.svg"))
    export_csv(DRIVERS[drv], vol, _fp(f"{_code('response')}_resposta_frequencia.csv"))
    generate_response_pdf(DRIVERS[drv], vol, _fp(f"{_code('response')}_resposta_frequencia.pdf"),
        code=_code("response"), cabinet_name=DRIVERS[drv].name, project_name=pn)

    # Cover
    log.info("[%s] Gerando capa SVG/PDF...", pr)
    sv_cover = cfg.cover_fn(spec, drv, pn, ps)
    cover_code = _code("cover")
    write_svg(_fp(f"{cover_code}_capa.svg"),
        prancha_svg(sv_cover, f"{cover_code} — {cfg.cover_title}",
            cover_code, "N/A", project_name=pn))
    cover_sub = cfg.cover_subtitle.format(pn=pn, cab=cab, drv=DRIVERS[drv].name)
    generate_document_pdf(sv_cover, _fp(f"{cover_code}_capa.pdf"),
        code=cover_code, title=f"{cover_code} — {cfg.cover_title}",
        subtitle=cover_sub, scale="N/A")

    # Technical report
    log.info("[%s] Gerando relatório técnico PDF...", pr)
    generate_report(cab, _fp(f"{_code('report')}_relatorio_tecnico.pdf"), drv, mat, fin, pn, ps)

    log.info("[%s] Documentos gerados em: %s", pr, base)
    log.info("      Peso estimado: %.1f kg", cab.estimate_weight_kg())
    log.info("      Volume: %.1f L", vol)


_SAT_DOC_CFG = CabinetGenConfig(
    prefix="SAT",
    codes={
        "cover": "001", "ortho": "002", "sections": "003",
        "front_panel": "004", "brace": "005", "exploded": "006",
        "bom": "007", "cut_plan": "008", "assembly": "009",
        "response": "010", "report": "011",
    },
    scales={"ortho": "1:2", "sections": "1:2", "exploded": "1:3", "front_panel": "1:2", "brace": "1:1"},
    volume_attr="internal_volume_liters",
    cover_title="CAPA",
    cover_subtitle="PROJETO AURORA 2.1 — SATELITE ({drv})",
    output_dir_name="satelites",
    driver_attr="satellite_driver", name_attr="satellite_name", code_attr="satellite_code",
    has_brace=True,
)

_SUB_DOC_CFG = CabinetGenConfig(
    prefix="SUB",
    codes={
        "cover": "001", "ortho": "002", "sections": "003",
        "front_panel": "004", "brace": "005", "exploded": "006",
        "bom": "007", "cut_plan": "008", "assembly": "009",
        "response": "010", "report": "011",
    },
    scales={"ortho": "1:3", "sections": "1:3", "exploded": "1:4", "front_panel": "1:3", "brace": "1:2"},
    volume_attr="chamber_volume_liters",
    cover_title="ESPECIFICACAO GERAL",
    cover_subtitle="{pn} — {cab.name}",
    output_dir_name="subwoofer",
    driver_attr="subwoofer_driver", name_attr="subwoofer_name", code_attr="subwoofer_code",
    has_brace=True,
)

_CEN_DOC_CFG = CabinetGenConfig(
    prefix="CEN",
    codes={
        "cover": "001", "ortho": "002", "sections": "003",
        "front_panel": "004", "exploded": "005",
        "bom": "006", "cut_plan": "007", "assembly": "008",
        "response": "009", "report": "010",
    },
    scales={"ortho": "1:2", "sections": "1:2", "exploded": "1:2", "front_panel": "1:1"},
    volume_attr="internal_volume_liters",
    cover_title="ESPECIFICACAO GERAL",
    cover_subtitle="{pn} — {cab.name}",
    output_dir_name="center",
    driver_attr="center_driver", name_attr="center_name", code_attr="center_code",
    has_brace=False,
)

_ATM_DOC_CFG = CabinetGenConfig(
    prefix="ATM",
    codes={
        "cover": "001", "ortho": "002", "sections": "003",
        "front_panel": "004", "exploded": "005",
        "bom": "006", "cut_plan": "007", "assembly": "008",
        "response": "009", "report": "010",
    },
    scales={"ortho": "1:1", "sections": "1:1", "exploded": "1:2", "front_panel": "1:1"},
    volume_attr="internal_volume_liters",
    cover_title="ESPECIFICACAO GERAL",
    cover_subtitle="{pn} — {cab.name}",
    output_dir_name="atmos",
    driver_attr="satellite_driver", name_attr="atmos_name", code_attr="atmos_code",
    has_brace=False,
)


def _resolve_cfg(cfg: CabinetGenConfig) -> CabinetGenConfig:
    """Resolve lazy imports in config."""
    from models.satellite import SatelliteCabinet
    from models.subwoofer import SubwooferCabinet
    from models.center import CenterCabinet
    from models.atmos import AtmosCabinet
    from config.profile import build_satellite_spec, build_subwoofer_spec, build_center_spec, build_atmos_spec
    from drawings.orthographic import generate_satellite_orthographic, generate_subwoofer_orthographic, generate_center_orthographic
    from drawings.sections import generate_satellite_sections, generate_subwoofer_sections, generate_center_sections
    from drawings.exploded import generate_satellite_exploded, generate_subwoofer_exploded, generate_center_exploded
    from drawings.front_panel import generate_satellite_front_panel, generate_subwoofer_front_panel, generate_center_front_panel
    from drawings.brace_detail import generate_satellite_brace, generate_subwoofer_brace
    from drawings.assembly_manual import generate_satellite_assembly, generate_subwoofer_assembly, generate_center_assembly
    from drawings.covers import generate_satellite_cover, generate_subwoofer_cover, generate_center_cover
    from exporters.dxf import generate_satellite_dxf, generate_subwoofer_dxf, generate_center_dxf

    if cfg.prefix == "SAT":
        cfg.cab_class = SatelliteCabinet
        cfg.spec_builder = build_satellite_spec
        cfg.ortho_fn = generate_satellite_orthographic
        cfg.section_fn = generate_satellite_sections
        cfg.exploded_fn = generate_satellite_exploded
        cfg.front_panel_fn = generate_satellite_front_panel
        cfg.brace_fn = generate_satellite_brace
        cfg.assembly_fn = generate_satellite_assembly
        cfg.cover_fn = generate_satellite_cover
        cfg.dxf_fn = generate_satellite_dxf
    elif cfg.prefix == "CEN":
        cfg.cab_class = CenterCabinet
        cfg.spec_builder = build_center_spec
        cfg.ortho_fn = generate_center_orthographic
        cfg.section_fn = generate_center_sections
        cfg.exploded_fn = generate_center_exploded
        cfg.front_panel_fn = generate_center_front_panel
        cfg.brace_fn = None
        cfg.assembly_fn = generate_center_assembly
        cfg.cover_fn = generate_center_cover
        cfg.dxf_fn = generate_center_dxf
    elif cfg.prefix == "ATM":
        cfg.cab_class = AtmosCabinet
        cfg.spec_builder = build_atmos_spec
        cfg.ortho_fn = generate_satellite_orthographic
        cfg.section_fn = generate_satellite_sections
        cfg.exploded_fn = generate_satellite_exploded
        cfg.front_panel_fn = generate_satellite_front_panel
        cfg.brace_fn = None
        cfg.assembly_fn = generate_satellite_assembly
        cfg.cover_fn = generate_satellite_cover
        cfg.dxf_fn = generate_satellite_dxf
    else:
        cfg.cab_class = SubwooferCabinet
        cfg.spec_builder = build_subwoofer_spec
        cfg.ortho_fn = generate_subwoofer_orthographic
        cfg.section_fn = generate_subwoofer_sections
        cfg.exploded_fn = generate_subwoofer_exploded
        cfg.front_panel_fn = generate_subwoofer_front_panel
        cfg.brace_fn = generate_subwoofer_brace
        cfg.assembly_fn = generate_subwoofer_assembly
        cfg.cover_fn = generate_subwoofer_cover
        cfg.dxf_fn = generate_subwoofer_dxf
    return cfg


def generate_satellite_docs():
    _generate_cabinet_docs(_resolve_cfg(copy.copy(_SAT_DOC_CFG)))


def generate_subwoofer_docs():
    _generate_cabinet_docs(_resolve_cfg(copy.copy(_SUB_DOC_CFG)))


def generate_center_docs():
    _generate_cabinet_docs(_resolve_cfg(copy.copy(_CEN_DOC_CFG)))


def generate_atmos_docs():
    _generate_cabinet_docs(_resolve_cfg(copy.copy(_ATM_DOC_CFG)))


def generate_combined_cut_plan():
    """Generate combined SAT+SUB cut plan for the full 2.1 system."""
    from models.satellite import SatelliteCabinet
    from models.subwoofer import SubwooferCabinet
    from models.center import CenterCabinet
    from cut_plan.optimizer import optimize, report, plan_to_dxf, plan_to_svg, plan_to_png, plan_to_pdf_visual, apply_layout
    from config.profile import build_satellite_spec, build_subwoofer_spec, build_center_spec

    log.info("[SISTEMA] Gerando planta de corte combinada...")
    p = get_profile()
    sat1 = SatelliteCabinet(spec=build_satellite_spec(p), name=p.satellite_name, code=p.satellite_code)
    sat2 = SatelliteCabinet(spec=build_satellite_spec(p), name=p.satellite_name, code=p.satellite_code)
    sub = SubwooferCabinet(spec=build_subwoofer_spec(p), name=p.subwoofer_name, code=p.subwoofer_code)
    cabs = [sat1, sat2, sub]
    cen = None
    atm = None
    if _topology_has("center"):
        cen = CenterCabinet(spec=build_center_spec(p), name=p.center_name, code=p.center_code)
        cabs.append(cen)
    if _topology_has("atmos"):
        from models.atmos import AtmosCabinet
        from config.profile import build_atmos_spec
        atm = AtmosCabinet(spec=build_atmos_spec(p), name=p.atmos_name, code=p.atmos_code)
        cabs.append(atm)
    plan = optimize(cabs)
    apply_layout(plan, p.cutplan_layout.get("sistema"))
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
    log.info("      Chapas: %d | Aproveitamento: %.1f%%", plan.sheet_count, plan.utilization * 100)

    log.info("[SISTEMA] Gerando STEP 3D...")
    from core.cad import export_step as _step

    _step(sat1.spec, str(base / "SISTEMA-004_satelite.step"))
    _step(sub.spec, str(base / "SISTEMA-005_subwoofer.step"))
    if cen is not None:
        _step(cen.spec, str(base / "SISTEMA-006_center.step"))
    if atm is not None:
        _step(atm.spec, str(base / "SISTEMA-006_atmos.step"))
    log.info("      Modelos STEP salvos em output/combinado/")

    log.info("[SISTEMA] Gerando relatório técnico combinado...")
    from exporters.report import generate_report, generate_system_report

    pn = p.project_name
    ps = p.project_subtitle
    mat = f"{p.material.name} {sub.spec.panel:.0f} mm"
    fin = p.finish if p.finish else "PU Preto Acetinado"
    generate_report(sat1, str(base / "SISTEMA-002_relatorio_satelite.pdf"), p.satellite_driver, mat, fin, pn, ps)
    generate_report(sub, str(base / "SISTEMA-003_relatorio_subwoofer.pdf"), p.subwoofer_driver, mat, fin, pn, ps)
    generate_system_report(str(base / "SISTEMA-007_relatorio_unificado.pdf"), p.satellite_driver, p.subwoofer_driver, pn, ps, mat, fin)
    log.info("      Relatorios salvos em output/combinado/")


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
        log.info("[GEN] Gerando %s...", code)
        if code == "GEN-001":
            view = gen(sat_spec=sat_spec, sub_spec=sub_spec, sat_driver_key=p.satellite_driver, sub_driver_key=p.subwoofer_driver)
        elif code == "GEN-002":
            view = gen(sat_spec=sat_spec)
        elif code == "GEN-003":
            view = gen(sat_spec=sat_spec, sub_spec=sub_spec, sat_driver_key=p.satellite_driver, sub_driver_key=p.subwoofer_driver)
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
        log.info("[MEM] Gerando %s...", code)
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


def generate_topology_docs():
    """Generate per-position documentation for the profile's topology."""
    from config.builders import resolve_topology
    from config.profile import build_satellite_spec, build_subwoofer_spec, build_center_spec, build_atmos_spec
    from models.satellite import SatelliteCabinet
    from models.subwoofer import SubwooferCabinet
    from models.center import CenterCabinet
    from models.atmos import AtmosCabinet
    from cut_plan.optimizer import optimize, plan_to_dxf, plan_to_svg, report as cut_report

    p = get_profile()
    _topology, positions = resolve_topology(p)
    topo_name = p.topology

    log.info("[TOPO] Gerando documentos para topologia %s (%d posições)...", topo_name, len(positions))

    TYPE_CFG = {
        "satellite": (copy.copy(_SAT_DOC_CFG), "satellite_driver", "satellite_name", "satellite_code", build_satellite_spec, SatelliteCabinet),
        "subwoofer": (copy.copy(_SUB_DOC_CFG), "subwoofer_driver", "subwoofer_name", "subwoofer_code", build_subwoofer_spec, SubwooferCabinet),
        "center": (copy.copy(_CEN_DOC_CFG), "center_driver", "center_name", "center_code", build_center_spec, CenterCabinet),
        "atmos": (copy.copy(_ATM_DOC_CFG), "satellite_driver", "atmos_name", "atmos_code", build_atmos_spec, AtmosCabinet),
    }

    groups = {}
    for pos in positions:
        key = (pos.cab_type, pos.driver_key)
        groups.setdefault(key, []).append(pos)

    all_cabinets = []
    for (cab_type, driver_key), pos_list in groups.items():
        if cab_type not in TYPE_CFG:
            log.warning("[TOPO] Tipo de caixa desconhecido: %s", cab_type)
            continue
        cfg_template, driver_attr, name_attr, code_attr, spec_builder, cab_class = TYPE_CFG[cab_type]

        cfg = _resolve_cfg(cfg_template)
        spec = spec_builder(p)
        cab = cab_class(spec=spec, name=getattr(p, name_attr), code=getattr(p, code_attr))

        pos_names = "_".join(pos.position.name.replace("/", "_").replace(" ", "_") for pos in pos_list)
        pos_desc = ", ".join(pos.position.name for pos in pos_list)
        from config.builders import get_driver_label
        d_label = get_driver_label(driver_key)
        pos_label = pos_names if len(pos_names) <= 60 else f"{pos_names[:57]}..."
        sub_dir = OUTPUT / "topology" / f"{cab_type}_{driver_key}_{pos_label}"
        sub_dir.mkdir(parents=True, exist_ok=True)

        _generate_cabinet_docs(
            cfg,
            override_cab=cab,
            override_spec=spec,
            override_driver=driver_key,
            override_base=sub_dir,
            position_label=pos_desc,
            driver_label=d_label,
        )

        all_cabinets.append((cab, driver_key))

    # Combined cut plan for all unique cabinets
    log.info("[TOPO] Gerando planta de corte combinada...")
    cab_objects = [cab for cab, _ in all_cabinets]
    plan = optimize(cab_objects)
    plan_dir = OUTPUT / "topology" / "combinado"
    plan_dir.mkdir(parents=True, exist_ok=True)
    plan_to_dxf(plan, str(plan_dir / f"{topo_name}_planta_de_corte.dxf"))
    plan_to_svg(plan, str(plan_dir / f"{topo_name}_planta_de_corte.svg"),
                f"{topo_name} — PLANTA DE CORTE", style=p.cutplan_style)
    (plan_dir / f"{topo_name}_planta_de_corte.txt").write_text(cut_report(plan), encoding="utf-8")
    log.info("      Chapas: %d | Aproveitamento: %.1f%%", plan.sheet_count, plan.utilization * 100)

    log.info("[TOPO] Documentos gerados em: %s", OUTPUT / "topology")


def export_step_models():
    from core.cad import export_step
    from models.satellite import SatelliteCabinet
    from models.subwoofer import SubwooferCabinet
    from config.profile import build_satellite_spec, build_subwoofer_spec

    p = get_profile()
    base = OUTPUT / "step"
    base.mkdir(parents=True, exist_ok=True)
    export_step(build_satellite_spec(p), str(base / "SAT_satelite.step"))
    export_step(build_subwoofer_spec(p), str(base / "SUB_subwoofer.step"))
    if _topology_has("center"):
        from models.center import CenterCabinet
        from config.profile import build_center_spec
        export_step(build_center_spec(p), str(base / "CEN_center.step"))
    if _topology_has("atmos"):
        from models.atmos import AtmosCabinet
        from config.profile import build_atmos_spec
        export_step(build_atmos_spec(p), str(base / "ATM_atmos.step"))
    log.info("[STEP] Modelos exportados para %s", base)


def export_stl_models():
    from core.cad import export_stl
    from models.satellite import SatelliteCabinet
    from models.subwoofer import SubwooferCabinet
    from config.profile import build_satellite_spec, build_subwoofer_spec

    p = get_profile()
    base = OUTPUT / "stl"
    base.mkdir(parents=True, exist_ok=True)
    export_stl(build_satellite_spec(p), str(base / "SAT_satelite.stl"))
    export_stl(build_subwoofer_spec(p), str(base / "SUB_subwoofer.stl"))
    if _topology_has("center"):
        from models.center import CenterCabinet
        from config.profile import build_center_spec
        export_stl(build_center_spec(p), str(base / "CEN_center.stl"))
    if _topology_has("atmos"):
        from models.atmos import AtmosCabinet
        from config.profile import build_atmos_spec
        export_stl(build_atmos_spec(p), str(base / "ATM_atmos.stl"))
    log.info("[STL] Modelos exportados para %s", base)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aurora.py",
        description="AuroraCAD — Sistema de documentação técnica para o Projeto Aurora 2.1",
    )
    parser.add_argument(
        "comando",
        nargs="?",
        choices=["all", "sat", "sub", "cen", "atm", "gen", "mem", "sistema", "topo", "info", "step", "stl", "validate", "dossier", "optimize", "config", "profile"],
        help="all=tudo, sat=satélites, sub=subwoofer, cen=canal central, atm=atmos A-100, gen=GEN, mem=MEM, sistema=combinado, topo=por topologia, info=resumo, step=STEP, stl=STL, validate=validar specs, dossier=relatório consolidado PDF, optimize=Goal-Driven Design Loop, config=perfis (legado), profile=gerenciar perfis",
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


def _cmd_optimize(args, extra):
    from design import OptimizationEngine, render_optimization_text

    cab_type = extra[0].lower() if extra and extra[0] else ""
    log.info("  Goal-Driven Design Loop (optimize) — cab_type=%r", cab_type)
    eng = OptimizationEngine(_profile)
    result = eng.optimize(cab_type)
    text = render_optimization_text(result)
    try:
        import sys

        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    print(text)
    out = OUTPUT / "design" / "optimization_report.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    log.info("  Relatório de otimização salvo: %s", out)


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
    profile_name = _profile.name if _profile else "default"
    if cmd == "all":
        generate_satellite_docs()
        print()
        generate_subwoofer_docs()
        print()
        if _topology_has("center"):
            generate_center_docs()
            print()
        if _topology_has("atmos"):
            generate_atmos_docs()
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
        _backup_output(profile_name)
    elif cmd == "sat":
        generate_satellite_docs()
        _backup_output(profile_name)
    elif cmd == "sub":
        generate_subwoofer_docs()
        _backup_output(profile_name)
    elif cmd == "cen":
        generate_center_docs()
        _backup_output(profile_name)
    elif cmd == "atm":
        generate_atmos_docs()
        _backup_output(profile_name)
    elif cmd == "topo":
        generate_topology_docs()
        _backup_output(profile_name)
    elif cmd == "gen":
        generate_general_docs()
        _backup_output(profile_name)
    elif cmd == "mem":
        generate_memorial_docs()
        _backup_output(profile_name)
    elif cmd == "info":
        show_info()
    elif cmd == "sistema":
        generate_combined_cut_plan()
        _backup_output(profile_name)
    elif cmd == "step":
        export_step_models()
        _backup_output(profile_name)
    elif cmd == "stl":
        export_stl_models()
        _backup_output(profile_name)
    elif cmd == "dossier":
        from report.dossier import build_dossier, dossier_to_pdf
        d = build_dossier(_profile)
        out = OUTPUT / "dossier" / "relatorio_consolidado.pdf"
        out.parent.mkdir(parents=True, exist_ok=True)
        dossier_to_pdf(d, str(out))
        log.info("  Relatório consolidado gerado: %s", out)
        _backup_output(profile_name)
    elif cmd == "optimize":
        _cmd_optimize(args, extra)


if __name__ == "__main__":
    main()
