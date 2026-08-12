"""Interoperability tests: CadQuery STEP -> FreeCAD.

These tests are skipped when FreeCAD is not installed. They validate that the
STEP files produced by the Aurora 3D kernel open in FreeCAD as valid single
solids with the exact external dimensions of the spec.
"""

import os
import pytest

from exporters.freecad_check import (
    find_freecad_cmd, run_check, compare_against_specs,
    save_freecad_cmd, get_persisted_freecad_cmd, find_freecad_app
)


def test_freecad_path_persistence(tmp_path):
    """FreeCAD path persistence saves and loads correctly."""
    from exporters.freecad_check import FREECAD_PATH_FILE
    old_content = None
    if FREECAD_PATH_FILE.exists():
        old_content = FREECAD_PATH_FILE.read_text(encoding="utf-8")
    try:
        dummy_exe = tmp_path / "freecad.exe"
        dummy_exe.write_text("dummy", encoding="utf-8")
        save_freecad_cmd(str(dummy_exe))
        assert get_persisted_freecad_cmd() == str(dummy_exe)
    finally:
        if old_content is not None:
            FREECAD_PATH_FILE.write_text(old_content, encoding="utf-8")
        elif FREECAD_PATH_FILE.exists():
            FREECAD_PATH_FILE.unlink()


def _cabinet_models():
    from config.master_spec import SatelliteSpec, SubwooferSpec, AtmosSpec
    from models.center import CenterSpec

    return [
        ("sat", SatelliteSpec()),
        ("sub", SubwooferSpec()),
        ("cen", CenterSpec()),
        ("atm", AtmosSpec()),
    ]


def _export_all(tmp_path, include_elements=False):
    from core.cad import export_step

    step_files = {}
    specs = {}
    for name, spec in _cabinet_models():
        path = tmp_path / f"{name}.step"
        export_step(spec, str(path), include_elements=include_elements)
        step_files[name] = str(path)
        specs[name] = spec
    return step_files, specs


@pytest.mark.skipif(
    find_freecad_cmd() is None,
    reason="FreeCAD não instalado",
)
def test_find_freecad_cmd():
    assert find_freecad_cmd() is not None


@pytest.mark.skipif(
    find_freecad_cmd() is None,
    reason="FreeCAD não instalado",
)
def test_freecad_import_and_dimensions(tmp_path):
    """Structure STEP opens as ONE solid with exact external dims.

    The strict single-solid/dim check applies to the MDF structure
    (include_elements=False); the elements assembly is validated separately in
    test_freecad_elements_assembly_import.
    """
    step_files, specs = _export_all(tmp_path, include_elements=False)
    results = run_check(step_files)
    verdicts = compare_against_specs(results, specs)

    for name, spec in specs.items():
        rec = results[name]
        assert "error" not in rec, f"{name}: erro no import FreeCAD: {rec.get('error')}"
        assert rec["valid"], f"{name}: sólido inválido"
        assert rec["solids"] == 1, f"{name}: esperado 1 sólido, obtido {rec['solids']}"
        assert abs(rec["xlen"] - spec.depth) < 0.1, f"{name}: depth {rec['xlen']} != {spec.depth}"
        assert abs(rec["ylen"] - spec.width) < 0.1, f"{name}: width {rec['ylen']} != {spec.width}"
        assert abs(rec["zlen"] - spec.height) < 0.1, f"{name}: height {rec['zlen']} != {spec.height}"
        assert verdicts[name]["ok"], f"{name}: {verdicts[name]['issues']}"


@pytest.mark.skipif(
    find_freecad_cmd() is None,
    reason="FreeCAD não instalado",
)
def test_freecad_elements_assembly_import(tmp_path):
    """Assembly (cabinet + drivers + terminals) opens valid with >=1 solid.

    The bbox may exceed the outer box only on the depth axis, where the
    terminal binding posts protrude ~8 mm beyond the rear panel.
    """
    step_files, specs = _export_all(tmp_path, include_elements=True)
    results = run_check(step_files)

    for name, spec in specs.items():
        rec = results[name]
        assert "error" not in rec, f"{name}: erro no import FreeCAD: {rec.get('error')}"
        assert rec["valid"], f"{name}: sólido inválido"
        assert rec["solids"] >= 1, f"{name}: sem sólidos"
        assert abs(rec["ylen"] - spec.width) < 0.1, f"{name}: width {rec['ylen']} != {spec.width}"
        assert abs(rec["zlen"] - spec.height) < 0.1, f"{name}: height {rec['zlen']} != {spec.height}"
        assert rec["xlen"] <= spec.depth + 12, \
            f"{name}: depth {rec['xlen']} além da caixa + bornes ({spec.depth})"
        outer_vol = spec.depth * spec.width * spec.height
        assert 0 < rec["volume"] < outer_vol + 1e7, \
            f"{name}: volume {rec['volume'] / 1e6:.3f} L implausível"


@pytest.mark.skipif(
    find_freecad_cmd() is None,
    reason="FreeCAD não instalado",
)
def test_freecad_report_clean(tmp_path):
    """The report flags all models OK."""
    from exporters.freecad_check import report

    step_files, specs = _export_all(tmp_path)
    results = run_check(step_files)
    text = report(results, specs)
    assert "TODOS OS MODELOS OK" in text
    assert "FALHA" not in text
