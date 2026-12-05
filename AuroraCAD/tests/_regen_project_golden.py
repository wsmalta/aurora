"""Regenera os golden files (L4 Artifacts) a partir do estado atual do código.

USO: python -m tests._regen_project_golden

Cuidados:
- Rodar com a versão do código que **deve virar o novo golden**.
- Conferir o diff dos arquivos em ``reference_projects/project_2_1/`` antes
  de commitar — qualquer mudança é intencional e precisa ser justificada
  (ex.: "furo do borne configurável adicionado em drawings.json").
"""
import json
import tempfile
from pathlib import Path

from config.profile import default_profile, build_satellite_spec, build_subwoofer_spec
from exporters.bom import format_bom_text
from cut_plan.optimizer import optimize, plan_to_layout
from exporters.dxf import generate_satellite_dxf, generate_subwoofer_dxf
from drawings.orthographic import generate_satellite_orthographic, generate_subwoofer_orthographic
from drawings.sections import generate_satellite_sections, generate_subwoofer_sections
from drawings.exploded import generate_satellite_exploded, generate_subwoofer_exploded
from exporters.svg import svg_from_ortho, svg_from_section, svg_from_exploded
from models.satellite import SatelliteCabinet
from models.subwoofer import SubwooferCabinet

GOLDEN_DIR = Path(__file__).resolve().parent.parent / "reference_projects" / "project_2_1"
TAGS = ["<path", "<circle", "<rect", "<line", "<text"]


def _tag_counts(svg: str) -> dict:
    return {t[1:]: svg.count(t) for t in TAGS}


def _dxf_counts(filepath: str) -> dict:
    import ezdxf

    doc = ezdxf.readfile(filepath)
    counts: dict = {}
    for e in doc.modelspace():
        lay = getattr(e.dxf, "layer", None) or "?"
        counts.setdefault(e.dxftype(), {}).setdefault(lay, 0)
        counts[e.dxftype()][lay] += 1
    return counts


def _build_cabinets():
    p = default_profile()
    sat = SatelliteCabinet(spec=build_satellite_spec(p), name=p.satellite_name, code=p.satellite_code)
    sub = SubwooferCabinet(spec=build_subwoofer_spec(p), name=p.subwoofer_name, code=p.subwoofer_code)
    return p, sat, sub


def regen():
    p, sat, sub = _build_cabinets()

    # bom.txt
    bom = format_bom_text(sat) + "\n\n" + format_bom_text(sub)
    (GOLDEN_DIR / "bom.txt").write_text(bom, encoding="utf-8")
    print(f"[ok] bom.txt ({len(bom)} chars)")

    # cutplan.json
    plan = optimize([sat, sat, sub])
    cutplan = {
        "total_parts": plan.total_parts,
        "sheet_count": plan.sheet_count,
        "utilization": round(float(plan.utilization), 6),
        "waste_m2": round(float(plan.waste_m2), 4),
        "sheets": plan_to_layout(plan),
    }
    (GOLDEN_DIR / "cutplan.json").write_text(
        json.dumps(cutplan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"[ok] cutplan.json ({plan.total_parts} parts, {plan.sheet_count} sheets)")

    # drawings.json
    drawings = {
        "satellite": {
            "ortho": _tag_counts(svg_from_ortho(generate_satellite_orthographic(sat.spec, sat_driver_key=p.satellite_driver), "", style=p.ortho_style)),
            "sections": _tag_counts(svg_from_section(generate_satellite_sections(sat.spec, p.satellite_driver), "", style=p.section_style)),
            "exploded": _tag_counts(svg_from_exploded(generate_satellite_exploded(sat.spec), "", style=p.exploded_style)),
        },
        "subwoofer": {
            "ortho": _tag_counts(svg_from_ortho(generate_subwoofer_orthographic(sub.spec), "", style=p.ortho_style)),
            "sections": _tag_counts(svg_from_section(generate_subwoofer_sections(sub.spec, p.subwoofer_driver), "", style=p.section_style)),
            "exploded": _tag_counts(svg_from_exploded(generate_subwoofer_exploded(sub.spec), "", style=p.exploded_style)),
        },
    }
    (GOLDEN_DIR / "drawings.json").write_text(
        json.dumps(drawings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"[ok] drawings.json (sat/sub ortho/sections/exploded contagens)")

    # dxf.json
    with tempfile.TemporaryDirectory() as tmp:
        sat_dxf = Path(tmp) / "sat.dxf"
        sub_dxf = Path(tmp) / "sub.dxf"
        generate_satellite_dxf(str(sat_dxf), sat.name, "SAT-002", sat.spec)
        generate_subwoofer_dxf(str(sub_dxf), sub.name, "SUB-002", sub.spec)
        dxf = {
            "satellite": _dxf_counts(str(sat_dxf)),
            "subwoofer": _dxf_counts(str(sub_dxf)),
        }
    (GOLDEN_DIR / "dxf.json").write_text(
        json.dumps(dxf, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"[ok] dxf.json (sat + sub DXF contagens)")


if __name__ == "__main__":
    regen()
