"""Regression tests for the acoustic engine golden reference projects.

The files under `reference_projects/` are the calibration anchor (AJUSTE v4):
any change to the Aurora that alters an evaluation outcome must update the
snapshot intentionally. These tests assert that the current engine reproduces
exactly the recorded expected values.
"""
import json
from pathlib import Path

from acoustic.calculator import DRIVERS, sealed_box
from acoustic.report_builder import build_evaluation_report

REFERENCE_DIR = Path(__file__).resolve().parent.parent / "reference_projects"


def _load(name: str) -> dict:
    return json.loads((REFERENCE_DIR / name).read_text(encoding="utf-8"))


def _eval(g: dict):
    box = sealed_box(DRIVERS[g["driver"]], g["vb_liters"])
    r = build_evaluation_report(
        [dict(
            box=box,
            position="REFPROJ",
            cab_type=g["cab_type"],
            driver=DRIVERS[g["driver"]].name,
            panel_count=8,
            has_brace=True,
            weight_kg=16.0,
            amp_power=220.0,
            est_cost=0.0,
        )],
        goal=g["goal"],
    )
    return box, r


def _assert_against_golden(filename: str, tol_qtc: float = 0.01):
    g = _load(filename)
    exp = g["expected"]
    box, r = _eval(g)
    assert abs(box.qtc - exp["qtc"]) <= tol_qtc, f"{filename}: Qtc {box.qtc:.3f} != {exp['qtc']}"
    assert round(box.fc, 1) == exp["fc_hz"], f"{filename}: Fc {box.fc:.1f} != {exp['fc_hz']}"
    assert round(box.f3, 1) == exp["f3_hz"], f"{filename}: F3 {box.f3:.1f} != {exp['f3_hz']}"
    app = r.positions[0].alignment.application_score
    assert app == exp["application_score"], f"{filename}: app {app} != {exp['application_score']}"
    assert round(r.overall.value) == exp["overall"], f"{filename}: overall {r.overall.value} != {exp['overall']}"
    assert r.verdict.status == exp["verdict"], f"{filename}: verdict {r.verdict.status} != {exp['verdict']}"


def test_reference_projects_exist():
    files = {p.name for p in REFERENCE_DIR.glob("*.json")}
    assert {"sealed_bw_0707.json", "sealed_qtc09.json", "sealed_qtc12.json"} <= files


def test_sealed_bw_0707():
    _assert_against_golden("sealed_bw_0707.json")


def test_sealed_qtc09():
    _assert_against_golden("sealed_qtc09.json")


def test_sealed_qtc12():
    _assert_against_golden("sealed_qtc12.json")


# ── Goal-Driven Design Loop (sessão 112) ────────────────────────────────────

def test_design_loop_golden_reproduced():
    from config.profile import default_profile
    from design import OptimizationEngine

    g = _load("design_loop_default.json")
    p = default_profile()
    eng = OptimizationEngine(p)
    r = eng.optimize()
    c = r.final

    # Loop header
    assert r.mode == g["mode"]
    assert r.reason == g["reason"]
    assert r.converged is g["converged"]
    assert len(r.history) == g["history_count"]

    # Scores da 1ª iteração
    s0 = max((x.scores for x in r.history), key=lambda s: s.get("seq", 0)) if r.history else {}
    exp_scores = g["expected"]["acoustic_scores"]
    for k, exp in exp_scores.items():
        assert abs(s0.get(k, 0) - exp) <= 0.01, f"{k}: {s0.get(k)} != {exp}"
    assert g["expected"]["verdict"] == "APROVADO"

    # Gabinetes (dimensões, painel, acústica)
    for cab_name, cfg in g["cabinets"].items():
        spec = c.specs.get(cab_name)
        assert spec is not None, f"candidato sem spec '{cab_name}'"
        dims = (spec.width, spec.height, spec.depth)
        assert dims == tuple(cfg["dimensions_mm"]), f"{cab_name}: dims {dims}"
        assert float(spec.panel) == cfg["panel_mm"], f"{cab_name}: panel {spec.panel}"

        ac = c.acoustic.get(cab_name, {})
        exp_ac = cfg["acoustic"]
        assert abs(ac.get("volume_liters", 0) - exp_ac["volume_liters"]) <= 0.01
        assert abs(ac.get("qtc", 0) - exp_ac["qtc"]) <= 0.001
        assert round(ac.get("fc", 0), 1) == exp_ac["fc_hz"]
        assert round(ac.get("f3", 0), 1) == exp_ac["f3_hz"]
        assert bool(ac.get("is_valid")) is exp_ac["is_valid"]


def test_design_loop_golden_file_exists():
    files = {p.name for p in REFERENCE_DIR.glob("*.json")}
    assert "design_loop_default.json" in files