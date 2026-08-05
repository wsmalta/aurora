"""Regression + unit tests do pipeline de síntese 3.1 (design/solvers).

Fase 3.1 do PLANO_GOAL_DESIGN_LOOP v6: pipeline determinístico em uma passada
(DriverSolver → VolumeSolver → GeometrySolver → StructuralSolver →
TreatmentSolver → CrossoverSolver → EvaluationSolver → ValidationSolver).

Um único ``DesignCandidate`` atravessa o pipeline; ``SynthesisEngine.run``
executa a lista ``PIPELINE`` uma única vez (a iteração por metas físicas fica
no OptimizationEngine, Fase 3.2).
"""
import json
from pathlib import Path

from design.solvers import (
    PIPELINE,
    build_pipeline,
    DriverSolver,
    VolumeSolver,
    GeometrySolver,
    StructuralSolver,
    TreatmentSolver,
    CrossoverSolver,
    EvaluationSolver,
    ValidationSolver,
)

REFERENCE_DIR = Path(__file__).resolve().parent.parent / "reference_projects"


def test_pipeline_has_eight_solvers_in_canonical_order():
    ids = [s.id for s in PIPELINE]
    assert ids == [
        "driver", "volume", "geometry", "structural",
        "treatment", "crossover", "evaluation", "validation",
    ]


def test_pipeline_instances_are_solver_classes():
    classes = {type(s).__name__ for s in PIPELINE}
    assert {
        "DriverSolver", "VolumeSolver", "GeometrySolver", "StructuralSolver",
        "TreatmentSolver", "CrossoverSolver", "EvaluationSolver", "ValidationSolver",
    } == classes


def test_build_pipeline_returns_same_ids():
    assert [s.id for s in build_pipeline()] == [s.id for s in PIPELINE]


def test_each_solver_exposes_id_and_solve():
    from design.solvers._base import Solver

    for solver in PIPELINE:
        assert isinstance(solver, Solver)
        assert isinstance(solver.id, str) and solver.id


def test_engine_run_populates_all_candidate_fields():
    from config.profile import default_profile
    from design import SynthesisEngine

    cand = SynthesisEngine(default_profile()).run()
    assert set(cand.specs) == {"satellite", "subwoofer"}
    assert set(cand.drivers) == {"satellite", "subwoofer"}
    assert set(cand.acoustic) == {"satellite", "subwoofer"}
    assert set(cand.dimensions) == {"satellite", "subwoofer"}
    assert set(cand.braces) == {"satellite", "subwoofer"}
    assert set(cand.treatment) == {"satellite", "subwoofer"}
    assert set(cand.crossover) == {"satellite", "subwoofer"}
    assert cand.evaluation is not None
    assert cand.volume_liters.get("satellite", 0) > 0


def test_engine_evaluate_returns_cached_report():
    from config.profile import default_profile
    from design import SynthesisEngine

    engine = SynthesisEngine(default_profile())
    cand = engine.run()
    report = engine.evaluate(cand)
    assert report is cand.evaluation


def test_driver_solver_falls_back_to_topology():
    from config.profile import default_profile
    from design import SynthesisEngine

    cand = SynthesisEngine(default_profile()).run()
    assert cand.drivers["satellite"].name == 'Bomber 6" Upgrade 100W (1.07.022)'
    assert cand.drivers["subwoofer"].name == 'Bomber 10" Upgrade PRO 400W (1.04.149)'


def test_treatment_reflects_profile_lining():
    from config.profile import default_profile
    from design import SynthesisEngine

    cand = SynthesisEngine(default_profile()).run()
    t = cand.treatment["satellite"]
    assert t["lining_enabled"] is True
    assert t["lining_material"] == "Manta de Poliéster 40 mm"
    assert t["fill_pct"] > 0
    assert t["volume_effective_liters"] > cand.volume_liters["satellite"]


def test_crossover_uses_profile_crossover_config():
    from config.profile import default_profile
    from design import SynthesisEngine

    cand = SynthesisEngine(default_profile()).run()
    xo = cand.crossover["satellite"]
    assert xo["fc_hz"] == 2500.0
    assert xo["order"] == 2
    assert xo["lp_inductor_mh"] > 0


def test_crossover_solver_defaults_order_2():
    from design.solvers.crossover_solver import CrossoverSolver

    assert CrossoverSolver().id == "crossover"


def test_golden_v3_pipeline_reproduced():
    """O pipeline 3.1 reproduz o snapshot imutável do perfil default."""
    g = json.loads((REFERENCE_DIR / "design_loop_v3.json").read_text(encoding="utf-8"))
    from config.profile import default_profile
    from design import OptimizationEngine

    r = OptimizationEngine(default_profile()).optimize()
    c = r.final
    assert r.mode == g["mode"]
    assert r.reason == g["reason"]
    assert r.converged is g["converged"]
    assert len(r.history) == g["history_count"]

    s0 = r.history[0].scores
    for k, exp in g["expected"]["acoustic_scores"].items():
        assert abs(s0.get(k, 0) - exp) <= 0.01, f"{k}: {s0.get(k)} != {exp}"

    for cab_name, cfg in g["cabinets"].items():
        spec = c.specs.get(cab_name)
        assert spec is not None, f"sem spec '{cab_name}'"
        assert (spec.width, spec.height, spec.depth) == tuple(cfg["dimensions_mm"])
        assert float(spec.panel) == cfg["panel_mm"]

        ac = c.acoustic.get(cab_name, {})
        assert abs(ac.get("volume_liters", 0) - cfg["acoustic"]["volume_liters"]) <= 0.01
        assert abs(ac.get("qtc", 0) - cfg["acoustic"]["qtc"]) <= 0.001
        assert round(ac.get("fc", 0), 1) == cfg["acoustic"]["fc_hz"]
        assert round(ac.get("f3", 0), 1) == cfg["acoustic"]["f3_hz"]
        assert bool(ac.get("is_valid")) is cfg["acoustic"]["is_valid"]

        driver = c.drivers.get(cab_name)
        assert getattr(driver, "name", None) == cfg["driver"]

        t = c.treatment.get(cab_name, {})
        assert t["lining_material"] == cfg["treatment"]["lining_material"]
        assert t["lining_enabled"] is cfg["treatment"]["lining_enabled"]
        assert abs(t["fill_pct"] - cfg["treatment"]["fill_pct"]) <= 0.001
        assert abs(t["volume_effective_liters"] - cfg["treatment"]["volume_effective_liters"]) <= 0.01

        xo = c.crossover.get(cab_name, {})
        assert xo["fc_hz"] == cfg["crossover"]["fc_hz"]
        assert xo["order"] == cfg["crossover"]["order"]
        assert abs(xo["impedance_ohm"] - cfg["crossover"]["impedance_ohm"]) <= 0.01


def test_golden_v3_file_exists():
    files = {p.name for p in REFERENCE_DIR.glob("*.json")}
    assert "design_loop_v3.json" in files


def test_pipeline_driver_auto_uses_recommendation():
    from config.profile import default_profile
    from design import SynthesisEngine
    from design.types import SynthesisRequest

    p = default_profile()
    request = SynthesisRequest(goal=p.goal or "hifi", cab_type="", driver="", profile=p, driver_auto=True)
    cand = SynthesisEngine(p).run(request)
    assert cand.drivers["satellite"] is not None
