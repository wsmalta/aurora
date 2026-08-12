"""Interoperability check: CadQuery STEP -> FreeCAD.

Validates that every STEP exported by the Aurora 3D kernel opens in the
FreeCAD geometry kernel (OCCT) as a valid solid, with the exact external
dimensions and a plausible volume. This is an independent cross-check of the
CadQuery/OCP export against a separate OpenCascade-based application.

FreeCAD ships its own Python interpreter, so the probe script runs isolated
from the Aurora venv. If FreeCAD is not installed the functions degrade
gracefully (find_freecad_cmd() returns None) and tests are skipped.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

PROBE_OUTPUT = "aurora_probe.json"

CONFIG_DIR = Path(__file__).parent.parent / "config"
FREECAD_PATH_FILE = CONFIG_DIR / "freecad_path.json"

_KNOWN_PATHS = [
    r"D:\mega (backup)\FreeCAD\bin\FreeCADCmd.exe",
    r"D:\mega (backup)\FreeCAD\bin\freecad.exe",
    r"D:\Programas\FreeCAD\bin\FreeCADCmd.exe",
    r"D:\Programas\FreeCAD\bin\freecad.exe",
    r"C:\Program Files\FreeCAD\bin\FreeCADCmd.exe",
    r"C:\Program Files\FreeCAD\bin\freecad.exe",
    r"C:\Program Files (x86)\FreeCAD\bin\FreeCADCmd.exe",
    r"C:\Program Files (x86)\FreeCAD\bin\freecad.exe",
]


def get_persisted_freecad_cmd() -> str | None:
    """Retrieve persisted FreeCAD executable path from config/freecad_path.json."""
    try:
        if FREECAD_PATH_FILE.exists():
            data = json.loads(FREECAD_PATH_FILE.read_text(encoding="utf-8"))
            p = data.get("path")
            if p and Path(p).exists():
                return p
    except Exception:
        pass
    return None


def save_freecad_cmd(path: str) -> None:
    """Persist FreeCAD executable path to config/freecad_path.json."""
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        FREECAD_PATH_FILE.write_text(json.dumps({"path": str(path)}), encoding="utf-8")
    except Exception as e:
        print(f"Erro ao salvar caminho do FreeCAD: {e}")


def find_freecad_cmd() -> str | None:
    """Locate the FreeCAD console/executable (FreeCADCmd.exe or freecad.exe)."""
    env = os.environ.get("FREECAD_CMD")
    if env:
        if Path(env).exists():
            return env
        return None
    persisted = get_persisted_freecad_cmd()
    if persisted:
        return persisted
    for candidate in _KNOWN_PATHS:
        if Path(candidate).exists():
            save_freecad_cmd(candidate)
            return candidate
    found = shutil.which("FreeCADCmd") or shutil.which("freecadcmd") or shutil.which("freecad")
    if found:
        save_freecad_cmd(found)
        return found
    return None


def find_freecad_app() -> str | None:
    """Locate the FreeCAD GUI application executable (freecad.exe)."""
    cmd = find_freecad_cmd()
    if not cmd:
        return None
    p = Path(cmd)
    # If console cmd, look for freecad.exe in same directory
    if p.name.lower() == "freecadcmd.exe":
        gui = p.parent / "freecad.exe"
        if gui.exists():
            return str(gui)
    return cmd


def _build_probe_script(step_paths: list[str], out_json: str) -> str:
    """Generate a FreeCAD Python script that probes each STEP file.

    FreeCAD executes the script with its bundled Python. The script reads each
    STEP into a Part.Shape and writes a JSON report to out_json.
    """
    paths_literal = json.dumps([str(p) for p in step_paths])
    out_json_literal = json.dumps(str(out_json))
    return (
        "import json, traceback\n"
        "import Part\n"
        "\n"
        f"paths = {paths_literal}\n"
        f"out_path = {out_json_literal}\n"
        'models = []\n'
        "for p in paths:\n"
        "    rec = {'file': p}\n"
        "    try:\n"
        "        shape = Part.Shape()\n"
        "        shape.read(p)\n"
        "        bb = shape.BoundBox\n"
        "        rec.update({\n"
        "            'valid': bool(shape.isValid()),\n"
        "            'solids': len(shape.Solids),\n"
        "            'xlen': bb.XLength,\n"
        "            'ylen': bb.YLength,\n"
        "            'zlen': bb.ZLength,\n"
        "            'volume': shape.Volume,\n"
        "        })\n"
        "    except Exception:\n"
        "        rec['error'] = traceback.format_exc(limit=2)\n"
        "    models.append(rec)\n"
        "\n"
        "with open(out_path, 'w', encoding='utf-8') as fh:\n"
        "    json.dump({'models': models}, fh)\n"
    )


def run_check(step_files: dict[str, str], timeout: int = 300) -> dict[str, dict]:
    """Run the FreeCAD probe on the given STEP files.

    step_files maps a human-friendly name (e.g. 'sat') to a STEP file path.
    Returns a dict name -> probe result record.
    """
    freecad = find_freecad_cmd()
    if freecad is None:
        raise RuntimeError(
            "FreeCAD não encontrado. Defina FREECAD_CMD ou instale o FreeCAD."
        )

    names = list(step_files)
    paths = [step_files[n] for n in names]

    with tempfile.TemporaryDirectory(prefix="aurora_fc_") as tmp:
        tmp_dir = Path(tmp)
        script = tmp_dir / "probe.py"
        out_json = tmp_dir / PROBE_OUTPUT
        script.write_text(_build_probe_script(paths, str(out_json)), encoding="utf-8")

        proc = subprocess.run(
            [freecad, str(script)],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if not out_json.exists():
            detail = proc.stderr.strip() or proc.stdout.strip()
            raise RuntimeError(
                f"FreeCAD probe falhou (exit {proc.returncode}): {detail[:500]}"
            )
        data = json.loads(out_json.read_text(encoding="utf-8"))

    records = data.get("models", [])
    return {name: rec for name, rec in zip(names, records)}


def compare_against_specs(results: dict[str, dict], specs: dict[str, object],
                          tol: float = 0.1) -> dict[str, dict]:
    """Compare probe results against the spec external dimensions.

    Box axes (CadQuery/FreeCAD): X = depth, Y = width, Z = height.
    Checks: valid solid, exactly one solid, bbox within tolerance of the spec,
    and volume strictly between 0 and the outer box volume.
    Returns a dict name -> verdict record with 'ok' and 'issues' keys.
    """
    out: dict[str, dict] = {}
    for name, spec in specs.items():
        rec = results.get(name)
        issues: list[str] = []
        if rec is None:
            issues.append("modelo não reportado pelo FreeCAD")
        elif "error" in rec:
            issues.append(f"erro no import: {rec['error'].splitlines()[-1] if rec['error'] else '?'}")
        else:
            if not rec["valid"]:
                issues.append("sólido inválido (isValid=False)")
            if rec["solids"] != 1:
                issues.append(f"esperado 1 sólido, obtido {rec['solids']}")
            expected = {"depth": spec.depth, "width": spec.width, "height": spec.height}
            got = {"depth": rec["xlen"], "width": rec["ylen"], "height": rec["zlen"]}
            for axis in ("depth", "width", "height"):
                if abs(got[axis] - expected[axis]) > tol:
                    issues.append(
                        f"{axis}: {got[axis]:.3f} mm != spec {expected[axis]:.3f} mm"
                    )
            outer_vol = spec.depth * spec.width * spec.height
            if not (0 < rec["volume"] < outer_vol):
                issues.append(
                    f"volume {rec['volume'] / 1e6:.3f} L fora do esperado (0, "
                    f"{outer_vol / 1e6:.3f} L)"
                )
        out[name] = {"ok": len(issues) == 0, "issues": issues, "record": rec or {}}
    return out


def report(results: dict[str, dict], specs: dict[str, object]) -> str:
    """Human-readable report of the interoperability check."""
    lines = ["INTEROP 3D - CadQuery -> FreeCAD", "=" * 72]
    lines.append(
        f"{'Modelo':<8} {'Status':<8} {'Prof':>9} {'Larg':>9} {'Alt':>9} {'Solids':>7} {'Vol (L)':>9}"
    )
    lines.append("-" * 72)
    verdicts = compare_against_specs(results, specs)
    all_ok = True
    for name in specs:
        v = verdicts[name]
        rec = v["record"]
        if v["ok"]:
            status = "OK"
        else:
            status = "FALHA"
            all_ok = False
        if rec and "error" not in rec and rec.get("xlen") is not None:
            lines.append(
                f"{name:<8} {status:<8} {rec['xlen']:>9.3f} {rec['ylen']:>9.3f} "
                f"{rec['zlen']:>9.3f} {rec['solids']:>7} {rec['volume'] / 1e6:>9.3f}"
            )
        else:
            lines.append(f"{name:<8} {status:<8} {'-':>9} {'-':>9} {'-':>9} {'-':>7} {'-':>9}")
        for issue in v["issues"]:
            lines.append(f"    - {issue}")
    lines.append("-" * 72)
    lines.append(f"FreeCAD: {find_freecad_cmd() or 'NAO ENCONTRADO'}")
    lines.append(f"Resultado: {'TODOS OS MODELOS OK' if all_ok else 'FALHAS DETECTADAS'}")
    return "\n".join(lines)
