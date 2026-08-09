"""Regression test for the Level-3 project golden (projeto 2.1 completo).

O golden em ``reference_projects/project_2_1/`` congela a cadeia completa do
perfil default em camadas (Engineering Reference Project):

  - L1 Reference Calculations  → reference_projects/sealed_*.json
  - L2 Reference Design        → design.json (candidato do loop)
  - L3 Reference Requirements  → requirements.json (contrato do modo frozen +
                                 registro transparente dos gates por goal)
  - L4 Reference Artifacts     → bom.txt, cutplan.json, drawings.json (SVG),
                                 dxf.json (entidades por tipo/camada)

Valida-se conteúdo e métricas, nunca bytes. A cadeia (volume, Qtc, travessas,
crossover, BOM, plano de corte, desenhos) deve reproduzir o snapshot ou a
alteração precisa ser intencional e atualizar o golden.
"""
import json
from pathlib import Path

from config.profile import default_profile, build_satellite_spec, build_subwoofer_spec
from design import OptimizationEngine
from design.gates import resolve_min_scores, gate_failures
from models.satellite import SatelliteCabinet
from models.subwoofer import SubwooferCabinet
from exporters.bom import format_bom_text
from exporters.dxf import generate_satellite_dxf, generate_subwoofer_dxf
from cut_plan.optimizer import optimize, apply_layout, plan_to_layout
from drawings.orthographic import generate_satellite_orthographic, generate_subwoofer_orthographic
from drawings.sections import generate_satellite_sections, generate_subwoofer_sections
from drawings.exploded import generate_satellite_exploded, generate_subwoofer_exploded
from exporters.svg import svg_from_ortho, svg_from_section, svg_from_exploded

GOLDEN_DIR = Path(__file__).resolve().parent.parent / "reference_projects" / "project_2_1"
TAGS = ["<path", "<circle", "<rect", "<line", "<text"]


def _load(name: str) -> object:
    text = (GOLDEN_DIR / name).read_text(encoding="utf-8")
    return text if name.endswith(".txt") else json.loads(text)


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


def test_golden_files_exist():
    files = {f.name for f in GOLDEN_DIR.iterdir()}
    assert {"design.json", "bom.txt", "cutplan.json", "drawings.json"} <= files


def test_design_snapshot_reproduced():
    g = _load("design.json")
    r = OptimizationEngine(default_profile()).optimize()
    c = r.final

    assert r.mode == g["mode"]
    assert r.reason == g["reason"]
    assert r.converged is g["converged"]
    assert len(r.history) == g["history_count"]

    s0 = r.history[0].scores
    for k, exp in g["scores"].items():
        assert abs(s0.get(k, 0.0) - exp) <= 0.01, f"score {k}: {s0.get(k)} != {exp}"
    assert (c.evaluation.verdict.status if c.evaluation else None) == g["verdict"]

    for name, cfg in g["cabinets"].items():
        spec = c.specs.get(name)
        assert spec is not None, f"sem spec '{name}'"
        assert (spec.width, spec.height, spec.depth) == tuple(cfg["dimensions_mm"])
        assert float(spec.panel) == cfg["panel_mm"]
        assert abs(c.volume_liters.get(name, 0.0) - cfg["volume_liters"]) <= 0.01

        ac = c.acoustic.get(name, {})
        exp_ac = cfg["acoustic"]
        assert abs(ac.get("volume_liters", 0.0) - exp_ac["volume_liters"]) <= 0.01
        assert abs(ac.get("qtc", 0.0) - exp_ac["qtc"]) <= 0.001
        assert round(ac.get("fc", 0.0), 1) == exp_ac["fc_hz"]
        assert round(ac.get("f3", 0.0), 1) == exp_ac["f3_hz"]
        assert bool(ac.get("is_valid")) is exp_ac["is_valid"]

        assert getattr(c.drivers.get(name), "name", None) == cfg["driver"]
        br = c.braces.get(name, {})
        for k, exp in cfg["braces"].items():
            assert br.get(k) == exp, f"{name}.braces.{k}: {br.get(k)} != {exp}"

        t = c.treatment.get(name, {})
        for k, exp in cfg["treatment"].items():
            got = t.get(k)
            if isinstance(exp, float):
                assert abs(got - exp) <= 0.001, f"{name}.treatment.{k}: {got} != {exp}"
            else:
                assert got == exp, f"{name}.treatment.{k}: {got} != {exp}"

        xo = c.crossover.get(name, {})
        for k, exp in cfg["crossover"].items():
            got = xo.get(k)
            assert abs(float(got) - exp) <= 0.01, f"{name}.crossover.{k}: {got} != {exp}"


def test_bom_text_reproduced():
    g = _load("bom.txt")
    _, sat, sub = _build_cabinets()
    bom = format_bom_text(sat) + "\n\n" + format_bom_text(sub)
    assert bom == g


def test_cutplan_reproduced():
    g = _load("cutplan.json")
    p, sat, sub = _build_cabinets()
    plan = optimize([sat, sat, sub])
    apply_layout(plan, p.cutplan_layout.get("sistema"))

    assert plan.total_parts == g["total_parts"]
    assert plan.sheet_count == g["sheet_count"]
    assert round(float(plan.utilization), 6) == g["utilization"]
    assert round(float(plan.waste_m2), 4) == g["waste_m2"]
    assert plan_to_layout(plan) == g["sheets"]


def test_drawings_metrics_reproduced():
    g = _load("drawings.json")
    p, sat, sub = _build_cabinets()
    sat_spec = build_satellite_spec(p)
    sub_spec = build_subwoofer_spec(p)

    drawings = {
        "satellite": {
            "ortho": _tag_counts(svg_from_ortho(generate_satellite_orthographic(sat_spec, sat_driver_key=p.satellite_driver), "", style=p.ortho_style)),
            "sections": _tag_counts(svg_from_section(generate_satellite_sections(sat_spec, p.satellite_driver), "", style=p.section_style)),
            "exploded": _tag_counts(svg_from_exploded(generate_satellite_exploded(sat_spec), "", style=p.exploded_style)),
        },
        "subwoofer": {
            "ortho": _tag_counts(svg_from_ortho(generate_subwoofer_orthographic(sub_spec), "", style=p.ortho_style)),
            "sections": _tag_counts(svg_from_section(generate_subwoofer_sections(sub_spec, p.subwoofer_driver), "", style=p.section_style)),
            "exploded": _tag_counts(svg_from_exploded(generate_subwoofer_exploded(sub_spec), "", style=p.exploded_style)),
        },
    }
    assert drawings == g


def test_requirements_reproduced():
    g = _load("requirements.json")
    r = OptimizationEngine(default_profile()).optimize()
    c = r.final
    ev = c.evaluation
    verdict = ev.verdict

    # ── Contrato do modo frozen (obrigatório no golden) ────────────────────
    assert r.mode == g["mode"]
    assert verdict.status == g["contract"]["verdict"]
    assert list(verdict.blockers) == g["contract"]["blockers"]
    assert list(verdict.warnings) == g["contract"]["warnings"]

    # ── Metas físicas reproduzíveis com tolerância ─────────────────────────
    tol = g["physical_tolerances"]
    for name, phy in g["physical"].items():
        ac = c.acoustic.get(name, {})
        got = {
            "volume_liters": c.volume_liters.get(name, 0.0),
            "qtc": ac.get("qtc", 0.0),
            "fc_hz": ac.get("fc", 0.0),
            "f3_hz": ac.get("f3", 0.0),
        }
        for k, exp in phy.items():
            assert abs(got[k] - exp) <= tol[k], f"{name}.{k}: {got[k]} != {exp}"

    # ── Gates por goal: recomputar e conferir que o registro é fiel ───────
    # (NÃO reprovam o golden — documentam lacunas de engenharia no frozen)
    comps = {getattr(x, "id", None): float(getattr(x, "score", 0.0) or 0.0) for x in ev.overall.components}
    min_scores = resolve_min_scores(g["goal"])
    assert min_scores == g["gates"]["min_scores"]
    assert comps == g["gates"]["scores"]
    passed = {k: comps.get(k, 0.0) >= min_scores.get(k, 0.0) for k in sorted(set(min_scores) | set(comps))}
    assert passed == g["gates"]["passed"]
    assert gate_failures(ev, g["goal"]) == g["gates"]["failures"]
    assert (not g["gates"]["failures"]) is g["gates"]["gate2_satisfied"]


def test_dxf_metrics_reproduced(tmp_path):
    g = _load("dxf.json")
    p, sat, sub = _build_cabinets()
    sat_spec = build_satellite_spec(p)
    sub_spec = build_subwoofer_spec(p)

    sat_dxf = tmp_path / "sat.dxf"
    sub_dxf = tmp_path / "sub.dxf"
    generate_satellite_dxf(str(sat_dxf), sat.name, "SAT-002", sat_spec)
    generate_subwoofer_dxf(str(sub_dxf), sub.name, "SUB-002", sub_spec)
    assert _dxf_counts(str(sat_dxf)) == g["satellite"]
    assert _dxf_counts(str(sub_dxf)) == g["subwoofer"]
