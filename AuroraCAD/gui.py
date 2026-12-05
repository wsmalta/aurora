"""AuroraCAD — Web GUI powered by NiceGUI."""

import sys
import subprocess
import webbrowser
import asyncio
import time
import argparse
import shutil
from pathlib import Path
from typing import Optional

from dataclasses import asdict
import traceback as _traceback
from core.log import get_logger

log = get_logger(__name__)


def _install_exception_hook() -> None:
    """Registra exceções não capturadas (NiceGUI/threads/asyncio) no log em arquivo
    (logs/aurora.log), persistindo tracebacks que, de outra forma, só iriam ao console."""
    def _hook(exc_type, exc_value, exc_tb):
        msg = "".join(_traceback.format_exception(exc_type, exc_value, exc_tb))
        log.error("EXCEÇÃO NÃO CAPTURADA:\n%s", msg)
        print(msg, file=sys.stderr)

    sys.excepthook = _hook
    try:
        threading.excepthook = _hook
    except Exception:
        pass


import threading

_install_exception_hook()

from nicegui import ui, app, Client
from nicegui import core as nicegui_core
from starlette.requests import Request

sys.path.insert(0, str(Path(__file__).parent))

from config.profile import (
    ProjectProfile, load_profile, save_profile, resolve_profile,
    list_profiles, profile_path, profile_exists, create_profile,
    delete_profile, duplicate_profile, rename_profile, PRESETS, create_preset,
    init_default_profile, PROFILE_DIR, ElectronicsConfig, RoomConfig, CrossoverConfig,
    DesignConfig,
)
from acoustic.driver_db import load_all_specs, save_spec, delete_spec, load_spec, DriverSpec, DRIVERS_DIR
from config.price_db import load_all_prices, save_price, PriceSpec
from cut_plan.optimizer import _render_cutplan_svg, plan_to_layout, apply_layout
from config.profile import build_satellite_spec, build_subwoofer_spec
from report.dossier import build_dossier
from config.system_topology import topology_choices, get_topology
from config.amp_db import (
    AmplifierSpec, list_amplifiers, get_amplifier, apply_amplifier_preset,
    validate_amp_vs_topology, save_amplifier, delete_amplifier, is_builtin_amplifier,
)

OUTPUT_DIR = Path(__file__).parent / "output"


def _write_export(svg: str, fmt: str, filepath: Path, label: str, fit_page=None) -> None:
    """Grava um SVG gerado em svg/png/pdf (rasterização via matplotlib).

    ``fit_page`` (ex: (297, 210) para A4) faz o PDF caber na página, escalando
    o desenho para maximizar o tamanho e compensando as fontes."""
    filepath.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "svg":
        filepath.write_text(svg, encoding="utf-8")
    else:
        from exporters.svg_raster import render_svg
        render_svg(svg, str(filepath), fmt, fit_page=fit_page)
    ui.notify(f"{label} exportado", type="positive")


def _get_title_prefix(cab_type: str) -> str:
    p = get_profile()
    if cab_type == "sub":
        return f"SUBWOOFER DUAL 10\" — {p.subwoofer_driver}"
    elif cab_type == "cen":
        return f"CANAL CENTRAL C-100 — {p.center_driver}"
    elif cab_type == "atm":
        return f"ATMOS A-100 — {p.satellite_driver}"
    elif cab_type == "sistema":
        return f"SISTEMA COMPLETO 2.1 — {p.topology}"
    else:
        return f"SATÉLITE S-165 — {p.satellite_driver}"


STATIC_DIR = Path(__file__).parent / "static"
app.add_static_files("/threejs", STATIC_DIR / "threejs")

# three.js precisa estar disponível em TODAS as páginas (o popup "Ajustar" em /elements
# e os viewers STL da SAÍDA em /generate). Registrado no contexto compartilhado para
# que seja carregado mesmo se o usuário abrir /elements sem passar por /generate antes.
ui.add_head_html(
    '<script src="/threejs/three.min.js"></script>'
    '<script src="/threejs/STLLoader.js"></script>'
    '<script src="/threejs/OrbitControls.js"></script>',
    shared=True,
)

MANUAL_STATIC_REL = "MANUAL_AURORACAD.html"
MANUAL_SOURCE = Path(__file__).resolve().parent.parent / MANUAL_STATIC_REL
MANUAL_DIR = STATIC_DIR / "manual"


def _sync_manual_file() -> Path:
    """Garante que o manual HTML esteja disponível em static/manual/ para servir
    em /manual. Em ambiente de desenvolvimento o arquivo-fonte é o da raiz do
    projeto (MANUAL_AURORACAD.html); no pacote .exe a cópia já vem embutida."""
    dest = MANUAL_DIR / MANUAL_STATIC_REL
    try:
        # Garante a existência do diretório para que add_static_files não falhe
        MANUAL_DIR.mkdir(parents=True, exist_ok=True)
        if MANUAL_SOURCE.exists():
            if not dest.exists() or dest.stat().st_mtime_ns != MANUAL_SOURCE.stat().st_mtime_ns:
                shutil.copy2(MANUAL_SOURCE, dest)
        elif not dest.exists():
            log.warning("Manual HTML não encontrado (origem nem cópia em static/manual).")
    except Exception as e:
        log.error("[manual] falha ao sincronizar arquivo: %s", e, exc_info=True)
    return dest


_sync_manual_file()
app.add_static_files("/manual", MANUAL_DIR)

@app.get("/api/stl_file/{filepath:path}")
def _get_stl_file(filepath: str):
    from fastapi.responses import FileResponse
    full_path = (OUTPUT_DIR / filepath).resolve()
    if full_path.exists() and full_path.is_file():
        return FileResponse(full_path)
    return {"error": "Not found"}, 404


@app.get("/api/preview_element/{driver_key}")
def _preview_element(driver_key: str, ox: float = 0, oy: float = 0, oz: float = 0,
                     rx: float = 0, ry: float = 0, rz: float = 0, mode: str = "auto",
                     cab: str = "", category: str = "drivers"):
    """Generate a lightweight STL preview of an element with given offset/rotation.

    ``mode`` controls the source of the 3D geometry:
      - "auto" (default): uses the real STEP/STL model when uploaded, otherwise the
        generic parametric placeholder;
      - "generic": always the parametric placeholder;
      - "stl": the real uploaded model (falls back to generic if unavailable).
    """
    if cab:
        return _preview_element_context(driver_key, ox, oy, oz, rx, ry, rz, mode, cab)
    from core.cad import _load_step, _export_stl_coarse
    if category == "bornes":
        from config.components.borne_db import get_borne
        spec = get_borne(driver_key)
    else:
        from acoustic.driver_db import load_all_specs
        spec = load_all_specs().get(driver_key)
    if not spec:
        return {"error": "No model"}, 404
    wp = None
    if mode != "generic" and spec.step_model_path and (_STEP_ELEMENTS_DIR / spec.step_model_path).exists():
        wp = _load_step(spec.step_model_path)
    if wp is None:
        if category == "bornes":
            from core.cad import build_generic_borne_3d
            wp = build_generic_borne_3d(spec)
        else:
            from core.cad import build_generic_driver_3d
            wp = build_generic_driver_3d(spec)
    if wp is None:
        return {"error": "Failed to load or build model"}, 500
    try:
        if rx: wp = wp.rotate((0, 0, 0), (1, 0, 0), rx)
        if ry: wp = wp.rotate((0, 0, 0), (0, 1, 0), ry)
        if rz: wp = wp.rotate((0, 0, 0), (0, 0, 1), rz)
        wp = wp.translate((ox, oy, oz))
    except Exception:
        pass
    import hashlib
    fp = "|".join(str(round(v, 3)) for v in (ox, oy, oz, rx, ry, rz)) + f"|{mode}"
    fname = _PREVIEW_STL_CACHE.get((driver_key, fp))
    preview_dir = Path(__file__).parent / "output" / "stl" / "_preview_cache"
    if fname:
        cached = preview_dir / fname
        if cached.exists():
            from fastapi.responses import FileResponse
            return FileResponse(str(cached))
    preview_dir.mkdir(parents=True, exist_ok=True)
    fname = f"_preview_{driver_key}_{hashlib.sha1(fp.encode()).hexdigest()[:10]}.stl"
    stl_path = preview_dir / fname
    _export_stl_coarse(wp, str(stl_path), deflection=3.0)
    _PREVIEW_STL_CACHE[(driver_key, fp)] = fname
    if len(_PREVIEW_STL_CACHE) > 40:
        for k in [k for k in _PREVIEW_STL_CACHE if k != (driver_key, fp)]:
            old = preview_dir / _PREVIEW_STL_CACHE.pop(k)
            try:
                if old.exists() and old.stem.startswith("_preview_"):
                    old.unlink()
            except OSError:
                pass
    from fastapi.responses import FileResponse
    return FileResponse(str(stl_path))


def _element_role(profile, driver_key: str, cab: str) -> str:
    """Map an element to its mounting role inside a cabinet context.

    "sub" for the subwoofer driver, "tweeter" for the profile's tweeter driver,
    "woofer" otherwise, "terminal" for the back-panel cup (borne catalog key or
    the legacy "terminal" magic key).
    """
    if driver_key == "terminal":
        return "terminal"
    try:
        from config.components.borne_db import load_all_bornes
        if driver_key in load_all_bornes():
            return "terminal"
    except Exception:
        pass
    if cab == "sub":
        return "sub"
    if driver_key == (getattr(profile, "tweeter_driver", "") or "BOMBER-TW-60-4"):
        return "tweeter"
    return "woofer"


def _role_mount(spec, role: str) -> tuple:
    """Return (spec_y, spec_x, cutout, recess_diam, recess_depth) for a mounting role."""
    if role == "sub":
        xs = getattr(spec, "driver_centers_x", None) or []
        return (
            spec.driver_center_y,
            xs[0] if xs else None,
            spec.driver_cutout,
            spec.driver_recess_diameter,
            spec.driver_recess_depth,
        )
    if role == "tweeter":
        return (
            getattr(spec, "tweeter_center_y", getattr(spec, "transducer_center_y", 0.0)),
            getattr(spec, "tweeter_center_x", None),
            spec.tweeter_cutout,
            spec.tweeter_recess_diameter,
            spec.tweeter_recess_depth,
        )
    xs = getattr(spec, "woofer_center_xs", None)
    return (
        getattr(spec, "woofer_center_y", getattr(spec, "transducer_center_y", 0.0)),
        xs[0] if xs else None,
        spec.woofer_cutout,
        spec.woofer_recess_diameter,
        spec.woofer_recess_depth,
    )


def _cab_spec(cab: str):
    """Build the cabinet spec for a context key (sat/sub/cen/atm) from the active profile."""
    p = get_profile()
    if cab == "sub":
        return build_subwoofer_spec(p)
    if cab == "cen":
        from config.profile import build_center_spec
        return build_center_spec(p)
    if cab == "atm":
        from config.profile import build_atmos_spec
        return build_atmos_spec(p)
    return build_satellite_spec(p)


def _build_context_element(driver_key: str, cab: str, role: str, mode: str,
                           ox: float, oy: float, oz: float,
                           rx: float, ry: float, rz: float):
    """Build the element seated in its cabinet cutout (same CAD frame as the box).

    Prefers the real STEP/STL (mode != "generic"), falling back to the parametric
    placeholder. Returns a CadQuery solid, or None on failure.
    """
    from core.cad import (
        cq as _cq, _try_load_element_step, _make_driver_3d, _make_terminal_3d,
        _spec_y_to_cq_z, _subwoofer_chamber_centers,
    )
    spec = _cab_spec(cab)

    if role == "terminal":
        cq_y = 0.0
        if cab == "sub":
            cq_y = _subwoofer_chamber_centers(spec)[0]
        wp = None
        if mode != "generic":
            wp = _try_load_element_step(driver_key, spec, 0, cq_y, is_terminal=True,
                                        offset_xyz=(ox, oy, oz), rotation_xyz=(rx, ry, rz))
        if wp is None:
            wp = _make_terminal_3d(_cq, spec, cq_y)
            try:
                mcx = (-spec.depth / 2, cq_y, 70 - spec.height / 2)
                if rx: wp = wp.rotate(mcx, (1, 0, 0), rx)
                if ry: wp = wp.rotate(mcx, (0, 1, 0), ry)
                if rz: wp = wp.rotate(mcx, (0, 0, 1), rz)
            except Exception:
                pass
            wp = wp.translate((ox, oy, oz))
        # STEP real: offsets/rotações já foram aplicados dentro de
        # _try_load_element_step via offset_xyz/rotation_xyz. NÃO reaplicar —
        # duplicava o deslocamento (slider 10 mm movia 20 mm) e rotacionava o
        # borne sobre a origem do mundo, jogando-o para longe do furo.
        return wp

    spec_y, spec_x, cutout, rec_d, rec_depth = _role_mount(spec, role)
    wp = None
    if mode != "generic":
        wp = _try_load_element_step(driver_key, spec, spec_y, spec_x,
                                    offset_xyz=(ox, oy, oz), rotation_xyz=(rx, ry, rz))
    if wp is None:
        d, w, h = spec.depth, spec.width, spec.height
        cq_z = _spec_y_to_cq_z(spec_y, h)
        cq_y = 0.0 if spec_x is None else spec_x - w / 2
        wp = _make_driver_3d(_cq, spec, cutout, rec_d, rec_depth, spec_y, spec_x, driver_key=driver_key)
        try:
            # Rotate about the mounting face center (matches the STEP convention)
            mcx = (d / 2, cq_y, cq_z)
            if rx: wp = wp.rotate(mcx, (1, 0, 0), rx)
            if ry: wp = wp.rotate(mcx, (0, 1, 0), ry)
            if rz: wp = wp.rotate(mcx, (0, 0, 1), rz)
        except Exception:
            pass
        wp = wp.translate((ox, oy, oz))
    return wp


def _preview_element_context(driver_key: str, ox: float, oy: float, oz: float,
                             rx: float, ry: float, rz: float, mode: str, cab: str):
    """STL of the element seated in its cabinet cutout (pair with /api/preview_box)."""
    import hashlib
    from core.cad import _export_stl_coarse
    wp = _build_context_element(driver_key, cab, _element_role(get_profile(), driver_key, cab),
                                mode, ox, oy, oz, rx, ry, rz)
    if wp is None:
        return {"error": "Failed to load or build model"}, 500
    fp = "|".join(str(round(v, 3)) for v in (ox, oy, oz, rx, ry, rz)) + f"|{mode}|{cab}"
    fname = _PREVIEW_STL_CACHE.get((driver_key, fp))
    preview_dir = Path(__file__).parent / "output" / "stl" / "_preview_cache"
    if fname:
        cached = preview_dir / fname
        if cached.exists():
            from fastapi.responses import FileResponse
            return FileResponse(str(cached))
    preview_dir.mkdir(parents=True, exist_ok=True)
    fname = f"_preview_{driver_key}_{hashlib.sha1(fp.encode()).hexdigest()[:10]}.stl"
    stl_path = preview_dir / fname
    _export_stl_coarse(wp, str(stl_path), deflection=3.0)
    _PREVIEW_STL_CACHE[(driver_key, fp)] = fname
    if len(_PREVIEW_STL_CACHE) > 40:
        for k in [k for k in _PREVIEW_STL_CACHE if k != (driver_key, fp)]:
            old = preview_dir / _PREVIEW_STL_CACHE.pop(k)
            try:
                if old.exists() and old.stem.startswith("_preview_"):
                    old.unlink()
            except OSError:
                pass
    from fastapi.responses import FileResponse
    return FileResponse(str(stl_path))


@app.get("/api/preview_box/{cab}")
def _preview_box(cab: str):
    """Coarse STL of the MDF cabinet shell (cutouts, no elements) for a context key.

    Used as the main model in the "Ajustar" dialog context view, paired with the
    element built by ``/api/preview_element?cab=...`` in the same CAD frame.
    """
    import hashlib
    from core.cad import _build_for_export, _export_stl_coarse
    spec = _cab_spec(cab)
    profile_name = _get_active_profile_name()
    key = (f"box:{cab}", profile_name)
    fname = _PREVIEW_STL_CACHE.get(key)
    preview_dir = Path(__file__).parent / "output" / "stl" / "_preview_cache"
    if fname:
        cached = preview_dir / fname
        if cached.exists():
            from fastapi.responses import FileResponse
            return FileResponse(str(cached))
    preview_dir.mkdir(parents=True, exist_ok=True)
    fname = f"_preview_box_{cab}_{hashlib.sha1(profile_name.encode()).hexdigest()[:8]}.stl"
    stl_path = preview_dir / fname
    try:
        solid = _build_for_export(spec, include_elements=False)
    except Exception as e:
        log.error("[preview_box] falha ao construir %s: %s", cab, e)
        return {"error": str(e)}, 500
    _export_stl_coarse(solid, str(stl_path), deflection=6.0)
    _PREVIEW_STL_CACHE[key] = fname
    from fastapi.responses import FileResponse
    return FileResponse(str(stl_path))


@app.post("/api/upload_model")
async def _upload_model(request: Request):
    from fastapi import UploadFile
    form = await request.form()
    driver_key = form.get("driver_key", "")
    category = form.get("category", "drivers")
    file: UploadFile | None = form.get("file")
    if not file or not driver_key:
        return {"status": "error", "msg": "Missing file or key"}
    content = await file.read()
    ext = Path(file.filename).suffix.lower().replace(".stp", ".step")
    
    prefix = "borne_" if category == "bornes" else ""
    filename = f"{prefix}{driver_key}{ext}"
    dest = _STEP_ELEMENTS_DIR / filename
    dest.parent.mkdir(parents=True, exist_ok=True)
    with open(dest, "wb") as f:
        f.write(content)
        
    if category == "bornes":
        from config.components.borne_db import get_borne, save_borne
        b = get_borne(driver_key)
        if b:
            old_path = b.step_model_path
            b.step_model_path = filename
            save_borne(b)
            if old_path and old_path != filename:
                old_file = _STEP_ELEMENTS_DIR / old_path
                if old_file.exists():
                    try: old_file.unlink()
                    except OSError: pass
    elif driver_key != "terminal":
        from acoustic.driver_db import load_all_specs, load_spec, save_spec, DRIVERS_DIR
        specs = load_all_specs()
        spec = specs.get(driver_key)
        if spec:
            new_path = f"{driver_key}{ext}"
            old_path = spec.step_model_path
            spec.step_model_path = new_path
            saved = save_spec(spec)
            # Remove old STEP file if the path actually changed
            if old_path and old_path != new_path:
                old_file = _STEP_ELEMENTS_DIR / old_path
                if old_file.exists():
                    old_file.unlink()
            # Remove stale JSON files with the same key (different filenames)
            for jf in DRIVERS_DIR.glob("*.json"):
                if jf.resolve() == saved.resolve():
                    continue
                try:
                    other = load_spec(jf)
                    if other.driver_key() == driver_key:
                        jf.unlink()
                except Exception:
                    pass
    return {"status": "ok", "filename": dest.name}


@app.get("/api/output_file/{filepath:path}")
def _get_output_file(filepath: str):
    from fastapi.responses import FileResponse
    full_path = (OUTPUT_DIR / filepath).resolve()
    if full_path.exists() and full_path.is_file():
        return FileResponse(full_path)
    return {"error": "Not found"}, 404


_STL_PREVIEW_CACHE: dict[str, bytes] = {}
_PREVIEW_STL_CACHE: dict[tuple[str, str], str] = {}
_STL_RENDER_VERSION = "v3"


@app.get("/api/stl_preview/{filepath:path}")
def _get_stl_preview(filepath: str):
    """Renders an STL to PNG server-side (fallback when WebGL is unavailable)."""
    from fastapi.responses import Response
    full_path = (OUTPUT_DIR / filepath).resolve()
    if not (full_path.exists() and full_path.is_file()):
        return {"error": "Not found"}, 404
    st = full_path.stat()
    key = f"{_STL_RENDER_VERSION}:{filepath}:{st.st_size}:{st.st_mtime_ns}"
    if key not in _STL_PREVIEW_CACHE:
        try:
            _STL_PREVIEW_CACHE[key] = _render_stl_to_png(full_path)
        except Exception as e:
            log.warning("[STL-preview] erro renderizando %s: %s", filepath, e)
            return {"error": str(e)}, 500
    return Response(
        content=_STL_PREVIEW_CACHE[key],
        media_type="image/png",
        headers={"Cache-Control": "no-store"},
    )


def _render_stl_to_png(filepath: Path) -> bytes:
    import io
    import struct
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    data = filepath.read_bytes()
    if len(data) < 84:
        raise ValueError("arquivo STL muito curto")
    n_tris = struct.unpack("<I", data[80:84])[0]
    need = 84 + n_tris * 50
    if len(data) < need:
        raise ValueError("arquivo STL truncado")
    tris = np.frombuffer(
        data[84:need], dtype=np.dtype([("n", "<f4", (3,)), ("v", "<f4", (3, 3)), ("attr", "<u2")]), count=n_tris
    )
    faces = tris["v"]

    mn = faces.min(axis=(0, 1))
    mx = faces.max(axis=(0, 1))
    rng = mx - mn
    scale = 1.0 / (rng.max() or 1.0)
    pts = (faces - mn) * scale
    bx, by, bz = (rng * scale).clip(0.02, 1.0)

    fig = plt.figure(figsize=(7, 7), dpi=110)
    ax = fig.add_subplot(111, projection="3d")
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")
    ax.add_collection3d(
        Poly3DCollection(
            pts,
            facecolor="#2563eb",
            edgecolor="#1e293b",
            linewidths=0.3,
            alpha=0.95,
        )
    )
    ax.set_xlim(0, bx)
    ax.set_ylim(0, by)
    ax.set_zlim(0, bz)
    ax.set_box_aspect((bx, by, bz))
    ax.set_axis_off()
    ax.view_init(elev=20, azim=-55)

    fig.canvas.draw()
    arr = np.asarray(fig.canvas.buffer_rgba())
    ys, xs = np.where(arr[:, :, :3].sum(axis=2) < 720)
    if xs.size:
        pad = 40
        y0 = max(int(ys.min()) - pad, 0)
        y1 = min(int(ys.max()) + pad, arr.shape[0])
        x0 = max(int(xs.min()) - pad, 0)
        x1 = min(int(xs.max()) + pad, arr.shape[1])
        arr = arr[y0:y1, x0:x1]
    from PIL import Image
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="PNG")
    plt.close(fig)
    return buf.getvalue()

current_profile_name: Optional[str] = None
current_profile: Optional[ProjectProfile] = None
log_lines: list[str] = []

# Registry de handlers para ações de painel (drag/rotate) por client_id
_panel_action_handlers: dict[str, callable] = {}

# Fila de ações pendentes por client_id para processamento no loop NiceGUI
_panel_action_queue: dict[str, list[str]] = {}

# Fila de ações de texto por client_id
_text_action_handlers: dict[str, callable] = {}
_text_action_queue: dict[str, list[str]] = {}

# Rastreamento de última atividade por client_id (para limpeza de stale)
_client_activity: dict[str, float] = {}


@app.post("/api/text-action")
async def _text_action_endpoint(request: Request):
    """Recebe ações de texto (resize/move) do JS — coloca na fila."""
    import json
    try:
        body = await request.body()
        data = json.loads(body)
        client_id = data.get("clientId", "")
        if client_id and client_id in _text_action_handlers:
            if client_id not in _text_action_queue:
                _text_action_queue[client_id] = []
            _text_action_queue[client_id].append(json.dumps(data))
            _client_activity[client_id] = time.time()
        return {"ok": True}
    except Exception as e:
        log.error("[text-action] erro: %s", e, exc_info=True)
        return {"ok": False, "error": str(e)}


@app.post("/api/panel-action")
async def _panel_action_endpoint(request: Request):
    """Recebe ações de drag/rotate do JS — coloca na fila para processar no loop NiceGUI."""
    import json
    try:
        body = await request.body()
        data = json.loads(body)
        client_id = data.get("clientId", "")
        if client_id and client_id in _panel_action_handlers:
            if client_id not in _panel_action_queue:
                _panel_action_queue[client_id] = []
            _panel_action_queue[client_id].append(json.dumps(data))
            _client_activity[client_id] = time.time()
        else:
            log.warning("[panel-action] nenhum handler para client_id=%r", client_id)
        return {"ok": True}
    except Exception as e:
        log.error("[panel-action] erro: %s", e, exc_info=True)
        return {"ok": False, "error": str(e)}


def get_profile() -> ProjectProfile:
    global current_profile, current_profile_name
    saved_name = 'default'
    try:
        saved_name = app.storage.user.get('profile_name', current_profile_name or 'default')
    except Exception:
        saved_name = current_profile_name or 'default'
    
    if current_profile is None or current_profile_name != saved_name:
        from config.profile import init_default_profile, load_profile, profile_path, profile_exists
        init_default_profile()
        if saved_name and profile_exists(saved_name):
            current_profile_name = saved_name
            current_profile = load_profile(profile_path(saved_name))
        else:
            current_profile_name = 'default'
            current_profile = load_profile(profile_path("default"))
    return current_profile


def _get_active_profile_name() -> str:
    try:
        return app.storage.user.get('profile_name', current_profile_name or 'default')
    except Exception:
        return current_profile_name or 'default'


def _persist_style(p: ProjectProfile, style, attr: str, label: str) -> None:
    """Persist a style dataclass onto the profile and write to disk, with a
    read-back verification so silent persistence failures are visible in the log."""
    from config.profile import save_profile, load_profile, profile_path

    setattr(p, attr, type(style)(**asdict(style)))
    name = _get_active_profile_name()
    path = profile_path(name)
    save_profile(p, path)
    msg = f"[SAVE {label}] profile={name} overrides={len(getattr(style, 'text_overrides', {}))}"
    log.info("%s", msg)
    push_log(msg)
    try:
        reloaded = load_profile(path)
        saved_ov = getattr(getattr(p, attr), "text_overrides", {})
        reloaded_ov = getattr(getattr(reloaded, attr), "text_overrides", {})
        if saved_ov == reloaded_ov:
            push_log(f"[SAVE {label}] VERIFICAÇÃO OK — {len(reloaded_ov)} override(s) no arquivo")
        else:
            log.error("[SAVE %s] MISMATCH saved=%s reloaded=%s", label, saved_ov, reloaded_ov)
            push_log(f"[SAVE {label}] ERRO: overrides divergem do arquivo salvo")
    except Exception as e:
        log.error("[SAVE %s] verificação falhou: %s", label, e)
        push_log(f"[SAVE {label}] verificação falhou: {e}")

def _navigate(href: str):
    ui.run_javascript(f"window.location.href='{href}'")


def _select_profile(name: str):
    from config.profile import profile_exists
    if not profile_exists(name):
        return
    _load_profile(name)
    _navigate("/profiles")


def push_log(msg: str):
    log_lines.append(msg)
    if len(log_lines) > 500:
        log_lines[:] = log_lines[-500:]


def _refresh_profile_list():
    return sorted(p.stem for p in PROFILE_DIR.glob("*.json"))


_GOAL_LABELS = [
    "Home Theater", "Filmes", "Hi-Fi", "Studio", "Rock",
    "Electronic Music", "Party", "Outdoor", "Geral", "Custom",
]


def _driver_options(exclude_types: tuple[str, ...] = ()):
    specs = load_all_specs()
    opts = {}
    for key in sorted(specs):
        s = specs[key]
        if s.driver_type in exclude_types:
            continue
        parts = [s.manufacturer, s.model]
        if s.diameter:
            parts.append(s.diameter)
        if s.power_rms:
            parts.append(f"{s.power_rms}W")
        if s.impedance:
            parts.append(f"{s.impedance:.0f}\u03a9")
        opts[" ".join(parts)] = key
    return opts


def _driver_keys():
    return sorted(load_all_specs().keys())


def _load_profile(name: str):
    global current_profile_name, current_profile
    current_profile_name = name
    current_profile = load_profile(profile_path(name))
    app.storage.user['profile_name'] = name


def _change_profile(name: str):
    _load_profile(name)
    ui.run_javascript("window.location.reload()")


def run_command(cmd: str, profile_name: str = None):
    import threading
    is_frozen = getattr(sys, "frozen", False)
    if is_frozen:
        push_log(f"$ AuroraCAD {cmd}" + (f" --profile {profile_name}" if profile_name else ""))
        args = [sys.executable, cmd]
    else:
        push_log(f"$ py aurora.py {cmd}" + (f" --profile {profile_name}" if profile_name else ""))
        python = sys.executable
        args = [python, "aurora.py", cmd]
    if profile_name:
        args += ["--profile", profile_name]

    status = {"running": True, "success": False, "msg": ""}

    def _run():
        try:
            result = subprocess.run(args, capture_output=True, text=True, timeout=600,
                                    cwd=Path(__file__).parent)
            if result.stdout:
                push_log(result.stdout)
            if result.stderr:
                push_log(result.stderr)
            if result.returncode == 0:
                push_log("[OK] Concluído")
                status["success"] = True
                status["msg"] = f"Comando '{cmd}' concluído com sucesso!"
            else:
                push_log(f"[ERRO] Código {result.returncode}")
                status["success"] = False
                status["msg"] = f"Erro ao executar '{cmd}' (código {result.returncode})"
        except subprocess.TimeoutExpired:
            push_log("[ERRO] Comando excedeu o tempo limite (600s)")
            status["success"] = False
            status["msg"] = f"Comando '{cmd}' excedeu o tempo limite"
        except Exception as e:
            push_log(f"[ERRO] {e}")
            status["success"] = False
            status["msg"] = f"Erro ao executar '{cmd}': {e}"
        finally:
            status["running"] = False

    threading.Thread(target=_run, daemon=True).start()

    timer = None
    def _check():
        nonlocal timer
        if not status["running"]:
            if status["success"]:
                ui.notify(status["msg"], type="positive")
            else:
                ui.notify(status["msg"], type="negative" if "Erro" in status["msg"] or "código" in status["msg"] else "warning")
            if timer:
                timer.cancel()

    timer = ui.timer(0.5, _check)


def open_output_folder(subdir: str = ""):
    target = OUTPUT_DIR / subdir if subdir else OUTPUT_DIR
    if target.exists():
        webbrowser.open(str(target.resolve()))


def _view_design_report():
    """Exibe o último Optimization Report (output/design/optimization_report.txt) numa nova aba."""
    rel = "design/optimization_report.txt"
    if (OUTPUT_DIR / rel).exists():
        ui.run_javascript(f"window.open('/api/output_file/{rel}', '_blank');")
    else:
        ui.notify("Nenhum relatório de otimização encontrado. Execute 'Optimizar' primeiro.", type="warning")


def _topology_cab_types() -> list[str]:
    """Caixas presentes na topologia do perfil ativo (satellite/subwoofer/center/atmos)."""
    try:
        p = load_profile(profile_path(_get_active_profile_name()))
        topo = get_topology(getattr(p, "topology", "2.1"))
        order = ["satellite", "subwoofer", "center", "atmos"]
        present = [pos.cab_type for pos in getattr(topo, "positions", [])]
        return [c for c in order if c in present]
    except Exception:
        return ["satellite"]


def _open_project_wizard():
    from config.profile import create_profile, resolve_profile, save_profile
    from config.system_topology import list_topologies
    d = ui.dialog()
    state = {"step": 1, "name": "Novo_Projeto_DIY", "topology": "2.1", "goal": "Home Theater", "sat": "BOMBER6-100-4", "sub": "BOMBER10-4", "finish": "PU Preto Acetinado"}

    with d, ui.card().props("flat bordered").classes("min-w-[480px] q-pa-lg"):
        title_lbl = ui.label("Assistente de Projeto — Passo 1: Topologia & Objetivo").classes("text-lg font-bold text-primary")
        ui.separator().classes("q-my-md")

        c_col = ui.column().classes("w-full gap-3")

        def render():
            c_col.clear()
            with c_col:
                if state["step"] == 1:
                    title_lbl.set_text("Assistente de Projeto — Passo 1: Topologia & Objetivo")
                    ui.input("Nome do Projeto", value=state["name"]).props("outlined dense").classes("w-full") \
                        .on("blur", lambda e: state.update({"name": e.value}))
                    ui.select(list_topologies(), value=state["topology"], label="Topologia do Sistema").props("outlined dense").classes("w-full") \
                        .on("change", lambda e: state.update({"topology": e.value}))
                    ui.select(_GOAL_LABELS, value=state["goal"], label="Objetivo Principal").props("outlined dense").classes("w-full") \
                        .on("change", lambda e: state.update({"goal": e.value}))
                elif state["step"] == 2:
                    title_lbl.set_text("Assistente de Projeto — Passo 2: Seleção de Transdutores")
                    ui.select(_driver_options(exclude_types=("tweeter", "subwoofer")), value=state["sat"], label="Driver Satélite / Central").props("outlined dense").classes("w-full") \
                        .on("change", lambda e: state.update({"sat": e.value}))
                    ui.select(_driver_options(exclude_types=("tweeter",)), value=state["sub"], label="Driver Subwoofer").props("outlined dense").classes("w-full q-mt-sm") \
                        .on("change", lambda e: state.update({"sub": e.value}))
                else:
                    title_lbl.set_text("Assistente de Projeto — Passo 3: Conclusão")
                    ui.select(["PU Preto Acetinado", "Lâmina de Madeira Natural", "Verniz Fosco", "Textura Emborrachada"], value=state["finish"], label="Acabamento Externo").props("outlined dense").classes("w-full") \
                        .on("change", lambda e: state.update({"finish": e.value}))
                    ui.label("Tudo pronto! Clique em Concluir para criar o perfil e abrir o editor de projeto.").classes("text-sm text-gray-500 q-mt-sm")

        render()

        with ui.row().classes("w-full justify-between q-mt-lg"):
            def on_back():
                if state["step"] > 1:
                    state["step"] -= 1
                    render()
            def on_next():
                if state["step"] < 3:
                    state["step"] += 1
                    render()
                else:
                    pname = state["name"].replace(" ", "_") or "Projeto"
                    create_profile(pname)
                    pf = resolve_profile(pname)
                    pf.topology = state["topology"]
                    pf.goal = state["goal"]
                    pf.satellite_driver = state["sat"]
                    pf.subwoofer_driver = state["sub"]
                    pf.finish = state["finish"]
                    save_profile(pf)
                    d.close()
                    ui.notify(f"Projeto '{pname}' criado com sucesso!", type="positive")
                    ui.run_javascript(f"window.location.href='/profile_edit/{pname}'")

            ui.button("Voltar", on_click=on_back).props("outline color=grey size=sm")
            ui.button("Avançar / Concluir", on_click=on_next).props("color=primary size=sm")
    d.open()


def _qtc_explanation(qtc: float) -> str:
    if qtc < 0.5:
        return "Atenção: sistema subamortecido (Qtc baixo) — resposta com ondulação e possível impacto fraco."
    if qtc <= 0.707:
        return "Atingimento crítico (Butterworth): resposta plana e transiente rápido, ótimo para precisão."
    if qtc <= 1.0:
        return "Levemente subamortecido: pequena ênfase nos graves médios, bom equilíbrio para música."
    if qtc <= 1.2:
        return "Graves cheios com maior impacto — ideal para home theater, à custa de menor transparência."
    if qtc <= 1.5:
        return "Subamortecido elevado: impacto forte mas resposta menos plana e transiente mais lento."
    return "Muito alto: impacto e pressão máximos nos graves, porém fidelidade e definição comprometidas."

def _diagnostic_cards():
    """Grilla de diagnóstico do sistema no Dashboard (Estrutura/Acústica/Fabricação/Elétrica/Documentação)."""
    try:
        d = build_dossier(_get_active_profile_name())
    except Exception:
        return

    def _level(score):
        if score >= 80:
            return ("#2e7d32", "text-green-700", "bg-green-100", "✓ Boa")
        if score >= 65:
            return ("#f9a825", "text-amber-600", "bg-amber-100", "⚠ Atenção")
        return ("#c62828", "text-red-700", "bg-red-100", "✕ Crítica")

    er = getattr(d, "evaluation_report", None)
    components = {}
    if er is not None and getattr(er, "overall", None) is not None:
        components = {c.id: c for c in er.overall.components}

    order = [
        ("structural", "Estrutura", "construction"),
        ("acoustic", "Acústica", "graphic_eq"),
        ("manufacturing", "Fabricação", "precision_manufacturing"),
        ("electrical", "Elétrica", "bolt"),
        ("cost", "Custo", "payments"),
    ]

    disciplines = []
    for cid, label, icon in order:
        comp = components.get(cid)
        if comp is not None and comp.score is not None:
            disciplines.append((cid, label, icon, comp))

    def _verdict_for(cid, comp_name):
        """Avisos/bloqueadores do veredito relacionados à disciplina."""
        if er is None or er.verdict is None:
            return [], []
        blocks = [b for b in er.verdict.blockers if b == cid]
        warns = [w for w in er.verdict.warnings if comp_name.lower() in w.lower() or w.startswith(comp_name + ":")]
        return blocks, warns

    with ui.card().props("flat bordered").classes("w-full q-mb-2"):
        with ui.row().classes("w-full items-center justify-between q-mb-sm"):
            ui.label("Diagnóstico do Projeto").classes("text-sm font-bold uppercase text-gray-500")
            comp = getattr(d, "completeness_score", 100)
            ui.badge(f"Documentação {comp}% completa").props("color=primary")
        with ui.row().classes("w-full gap-3 flex-wrap items-stretch"):
            for cid, label, icon, comp_obj in disciplines:
                score = comp_obj.score
                color, text_cls, bg_cls, tag = _level(score)
                blocks, warns = _verdict_for(cid, comp_obj.name)

                with ui.dialog() as dlg, ui.card().classes(f"{bg_cls}").props("flat").style("min-width:360px; max-width:520px"):
                    with ui.row().classes("w-full items-center justify-between q-mb-xs"):
                        ui.label(f"{label} — {score}/100").classes("text-base font-bold").style(f"color:{color}")
                        ui.button(icon="close", on_click=dlg.close).props("flat dense round size=sm").classes("text-gray-500")
                    ui.label(f"Origem: {comp_obj.source}").classes("text-xs text-gray-600")
                    ui.label(f"Peso no índice: {comp_obj.weight:.0%}").classes("text-xs text-gray-600")
                    ui.separator().classes("q-my-xs")
                    if blocks:
                        for b in blocks:
                            ui.label(f"🔴 Bloqueador: {b}").classes("text-xs text-red-400")
                    if warns:
                        for w in warns:
                            ui.label(f"⚠ {w}").classes("text-xs text-yellow-600")
                    if not blocks and not warns:
                        ui.label("Dentro da tolerância — sem bloqueadores nem avisos nesta disciplina.").classes("text-xs text-green-600")
                    if cid == "acoustic" and getattr(er, "positions", None):
                        ui.separator().classes("q-my-xs")
                        ui.label("Por posição (Qtc/Fc/F3/App):").classes("text-xs font-bold text-gray-700")
                        for pe in er.positions:
                            a = getattr(pe, "alignment", None)
                            if a is None:
                                continue
                            ui.label(
                                f"• {pe.position} ({pe.cab_type}) — Qtc {a.qtc:.2f} | Fc {a.fc:.1f} Hz | "
                                f"F3 {a.f3:.1f} Hz | App {a.application_score:.0f}"
                            ).classes("text-xs text-gray-600")
                            ui.label(_qtc_explanation(a.qtc)).classes("text-xs text-gray-400 q-ml-sm")

                with ui.card().props("flat bordered").classes(f"q-pa-sm {bg_cls}").style("width:250px; flex-shrink:0; border-left:4px solid " + color):
                    with ui.row().classes("items-center justify-between q-mb-xs"):
                        ui.icon(icon, size="18px").style(f"color:{color}")
                        with ui.row().classes("items-center gap-1"):
                            ui.label(f"{score}/100").classes("text-sm font-bold").style(f"color:{color}")
                            ui.icon("info", size="20px").classes("cursor-pointer").style(f"color:{color}").on("click", dlg.open)
                    ui.label(label).classes("text-sm font-bold")
                    with ui.element("div").classes("diag-meter w-full q-mt-xs"):
                        ui.element("span").style(f"width:{score}%; background:{color}")
                    ui.label(tag).classes(f"text-2xs {text_cls}")


@ui.page("/")
def home():
    _header("AuroraCAD — Dashboard")
    with ui.row().classes("w-full items-stretch"):
        _sidebar()
        with ui.column().classes("flex-1 p-6 gap-4"):

            # Perfil Ativo
            with ui.card().props("flat bordered").classes("w-full"):
                with ui.row().classes("items-center gap-2 q-mb-md"):
                    ui.icon("badge", size="24px").classes("text-primary")
                    ui.label("Perfil Ativo").classes("text-lg font-bold")
                if current_profile:
                    p = current_profile
                    info_cards = [
                        ("Objetivo", p.goal, "track_changes"),
                        ("Assinatura", p.sound_signature, "graphic_eq"),
                        ("Satélite", p.satellite_driver, "speaker"),
                        ("Subwoofer", p.subwoofer_driver, "surround_sound"),
                        ("Tweeter", p.tweeter_driver, "tune"),
                        ("Sala", f"{p.room.width:.1f}×{p.room.length:.1f}×{p.room.height:.1f} m", "meeting_room"),
                        ("Acabamento", p.finish or "—", "palette"),
                    ]
                    with ui.row().classes("w-full gap-3 flex-wrap"):
                        for label, value, icon_name in info_cards:
                            with ui.card().props("flat bordered").classes("q-pa-sm").style("width:180px; flex-shrink:0"):
                                with ui.row().classes("items-center gap-1 q-mb-xs"):
                                    ui.icon(icon_name, size="16px").classes("text-gray-400")
                                    ui.label(label).classes("text-xs text-gray-500")
                                ui.label(value).classes("text-sm font-bold")
                else:
                    ui.label("Nenhum perfil carregado.").classes("text-gray-400")

            # Diagnóstico do sistema
            _diagnostic_cards()

            # Ações rápidas
            with ui.card().props("flat bordered").classes("w-full"):
                ui.label("Ações Rápidas").classes("text-sm font-bold uppercase text-gray-500 q-mb-sm")
                with ui.row().classes("w-full gap-3 flex-wrap"):
                    with ui.card().props("flat bordered").classes("q-pa-md").style("width:260px; flex-shrink:0"):
                        with ui.row().classes("items-center gap-2 q-mb-xs"):
                            ui.icon("auto_awesome", size="20px").classes("text-amber-500")
                            ui.label("Assistente de Projeto").classes("text-sm font-bold")
                        ui.label("Crie um novo projeto de áudio guiado passo a passo (Topologia, Drivers e Acabamento).").classes("text-xs text-gray-400 q-mb-sm")\
                            .style("min-height:6.5rem; line-height:1.4")
                        ui.button("Iniciar Wizard", on_click=_open_project_wizard,
                                  icon="auto_awesome").props("color=amber unelevated size=sm").classes("w-full")

                    for cmd, label, icon, color, description in [
                        ("all", "Gerar Tudo", "play_arrow", "primary", "Executa todos os geradores em sequência: satélites, subwoofer, GEN, MEM, sistema combinado e modelos 3D."),
                        ("info", "Info Técnica", "info", "secondary", "Exibe resumo técnico no log: dimensões, volumes, pesos e curvas de resposta."),
                        (None, "Abrir Saída", "folder_open", "grey", "Abre a pasta de saída no explorador de arquivos."),
                    ]:
                        with ui.card().props("flat bordered").classes("q-pa-md").style("width:260px; flex-shrink:0"):
                            with ui.row().classes("items-center gap-2 q-mb-xs"):
                                ui.icon(icon, size="20px").classes(f"text-{color}")
                                ui.label(label).classes("text-sm font-bold")
                            ui.label(description).classes("text-xs text-gray-400 q-mb-sm")\
                                .style("min-height:6.5rem; line-height:1.4")
                            if cmd:
                                ui.button("Executar", on_click=lambda c=cmd: run_command(c, _get_active_profile_name()),
                                          icon="play_arrow").props(f"color={color} unelevated size=sm").classes("w-full")
                            else:
                                ui.button("Abrir", on_click=open_output_folder,
                                          icon="folder_open").props("outline size=sm").classes("w-full")


@ui.page("/generate")
def generate():
    _header("AuroraCAD — Gerar Documentos")
    ui.add_head_html(f"<script>{VIEWER_PAN_JS}</script>", shared=False)

    sections = [
        ("Principal", [
            ("all",      "Tudo",     "play_arrow", "primary",   "Executa todos os geradores em sequência: satélites, subwoofer, GEN, MEM, sistema combinado e modelos 3D."),
            ("info",     "Info",     "info",       "secondary", "Exibe resumo técnico no log: dimensões, volumes, pesos e curvas de resposta. Não gera arquivos."),
            ("validate", "Validar",  "check_circle","teal",     "Verifica se as especificações estão dentro dos limites de fabricação e acústica."),
        ]),
        ("Satélite / Subwoofer", [
            ("sat", "Satélites",  "speaker",      "primary", "Gera todos os documentos do satélite S-165: vistas ortográficas, cortes, explodida, painel frontal, planta de corte, BOM, relatório e curva de resposta."),
            ("sub", "Subwoofer",  "surround_sound","primary", "Gera todos os documentos do subwoofer dual 10\": mesmos tipos de documento do satélite adaptados para o gabinete do subwoofer."),
        ]),
        ("Documentação", [
            ("gen", "Geral (GEN)",    "description", "primary", "Gera os documentos gerais do projeto: GEN-001 Matriz de Dimensões, GEN-002 Especificação de Fabricação, GEN-003 BOM geral, GEN-004 Índice de Revisões."),
            ("mem", "Memorial (MEM)", "menu_book",   "primary", "Gera o Volume III — Memorial: MEM-001 Especificações, MEM-002 Materiais, MEM-003 Cabeamento, MEM-004 Posicionamento, MEM-005 Checklist."),
        ]),
        ("Sistema / Modelos 3D", [
            ("sistema", "Sistema 2.1", "view_in_ar",   "primary", "Planta de corte combinada (2 satélites + subwoofer + canal central numa única chapa), modelos STEP 3D e relatórios técnicos unificados do sistema completo."),
            ("step",    "STEP 3D",     "view_in_ar",   "indigo",  "Exporta os modelos 3D dos gabinetes em formato STEP (CAD). Compatível com Fusion 360, SolidWorks, FreeCAD."),
            ("stl",     "STL 3D",      "print",        "purple",  "Exporta os modelos 3D em formato STL para impressão 3D ou visualização."),
        ]),
        ("Relatório Técnico / Dossier", [
            ("dossier_pdf", "Gerar Dossier PDF", "description", "primary", "Gera e exporta o Relatório Técnico Consolidado (Dossier) em PDF com especificações, acústica, BOM e plano de corte."),
            ("dossier_all", "Dossiê Consolidado Multi-Formato", "library_books", "teal", "Gera o dossiê completo de engenharia reunindo toda a documentação com saídas nos formatos .pdf (A4), .txt, .md, .docx e .rtf."),
            ("dossier_view", "Ver Relatório Online", "visibility", "info", "Abre a página web interativa do Relatório Consolidado (Dossier)."),
        ]),
        ("Goal-Driven Design Loop", [
            ("optimize", "Optimizar", "auto_graph", "teal", "Executa o motor de síntese orientada por objetivo (frozen avalia / free otimiza). Salva o Optimization Report em output/design/. Modo e afinações vêm do perfil."),
            ("optimize_cab", "Otimizar por Caixa", "tune", "teal", "Roda o design loop em UMA caixa da topologia (satélite, subwoofer, central ou atmos) — mais rápido e focado que otimizar o sistema inteiro."),
            ("design_report", "Ver Relatório de Design", "receipt_long", "teal", "Lê e exibe o último Optimization Report gerado (output/design/optimization_report.txt) em uma nova aba."),
        ]),
    ]

    with ui.row().classes("w-full items-stretch"):
        _sidebar()
        with ui.column().classes("flex-1 p-6 gap-4"):
            with ui.tabs().classes("w-full") as tabs:
                t_principal = ui.tab("PRINCIPAL", icon="play_circle")
                t_saida = ui.tab("SAÍDA", icon="folder")

            with ui.tab_panels(tabs, value=t_principal).classes("w-full bg-transparent"):
                with ui.tab_panel(t_principal):
                    for section_title, commands in sections:
                        with ui.card().props("flat bordered").classes("w-full q-mb-md"):
                            ui.label(section_title).classes("text-sm font-bold uppercase text-gray-500 q-mb-sm")
                            with ui.row().classes("w-full gap-3 flex-wrap items-stretch"):
                                for cmd, label, icon, color, description in commands:
                                    with ui.card().props("flat bordered").classes("q-pa-md h-full").style("width:260px; flex-shrink:0; display:flex; flex-direction:column;"):
                                        with ui.row().classes("items-center gap-2 q-mb-xs"):
                                            ui.icon(icon, size="20px").classes(f"text-{color}")
                                            ui.label(label).classes("text-sm font-bold")
                                        ui.label(description).classes("text-xs text-gray-400 q-mb-sm flex-1")\
                                            .style("min-height:6.5rem; line-height:1.4")
                                        if cmd == "dossier_pdf":
                                            ui.button("Gerar", on_click=lambda: _export_dossier_pdf(build_dossier(_get_active_profile_name())),
                                                      icon="description").props("color=primary unelevated size=sm").classes("w-full")
                                        elif cmd == "dossier_all":
                                            ui.button("Gerar Todos", on_click=_export_consolidated_all_formats,
                                                      icon="library_books").props("color=teal unelevated size=sm").classes("w-full")
                                        elif cmd == "dossier_view":
                                            ui.button("Visualizar", on_click=lambda: _navigate("/dossier"),
                                                      icon="visibility").props("color=info unelevated size=sm").classes("w-full")
                                        elif cmd == "design_report":
                                            ui.button("Ver Relatório", on_click=_view_design_report,
                                                      icon="receipt_long").props("color=dark unelevated size=sm").classes("w-full")
                                        elif cmd == "optimize_cab":
                                            cab_labels = {"satellite": "Satélite", "subwoofer": "Subwoofer",
                                                          "center": "Canal Central", "atmos": "Atmos A-100"}
                                            with ui.column().classes("w-full gap-1"):
                                                for cab in _topology_cab_types():
                                                    ui.button(f"Otimizar {cab_labels.get(cab, cab)}",
                                                              on_click=lambda c=cab: run_command(f"optimize {c}", _get_active_profile_name()),
                                                              icon="auto_graph").props("color=teal unelevated size=sm").classes("w-full")
                                        else:
                                            ui.button("Executar", on_click=lambda c=cmd: run_command(c, _get_active_profile_name()),
                                                      icon="play_arrow").props(f"color={color} unelevated size=sm").classes("w-full")

                with ui.tab_panel(t_saida):
                    PREVIEWABLE = (".svg", ".png", ".stl", ".pdf", ".txt", ".step", ".stp")
                    preview_card = [None]

                    async def _browse_freecad_exe(input_field):
                        def _pick():
                            try:
                                import tkinter as tk
                                from tkinter import filedialog
                                root = tk.Tk()
                                root.withdraw()
                                root.attributes("-topmost", True)
                                p = filedialog.askopenfilename(
                                    title="Selecione o executável do FreeCAD (freecad.exe ou FreeCADCmd.exe)",
                                    filetypes=[("Executável", "*.exe"), ("Todos", "*.*")]
                                )
                                root.destroy()
                                return p
                            except Exception:
                                return ""
                        loop = asyncio.get_running_loop()
                        path = await loop.run_in_executor(None, _pick)
                        if path:
                            input_field.set_value(path)

                    fc_dialog = ui.dialog()
                    fc_input = [None]
                    target_file_for_fc = [None]

                    with fc_dialog, ui.card().classes("q-pa-lg min-w-[480px]"):
                        ui.label("FreeCAD não encontrado automaticamente").classes("text-base font-bold text-negative q-mb-xs")
                        ui.label("Por favor, indique o caminho completo para o executável do FreeCAD (ex: D:\\...\\freecad.exe ou FreeCADCmd.exe):").classes("text-sm text-gray-700 dark:text-gray-100 q-mb-md")
                        with ui.row().classes("w-full items-center gap-2 q-mb-md"):
                            inp = ui.input("Caminho do .exe").classes("flex-1")
                            fc_input[0] = inp
                            ui.button("Procurar...", icon="folder_open", on_click=lambda: asyncio.create_task(_browse_freecad_exe(inp))).props("outline size=sm")
                        with ui.row().classes("w-full justify-end gap-2"):
                            ui.button("Cancelar", on_click=fc_dialog.close).props("outline color=grey")
                            def _save_and_launch():
                                val = fc_input[0].value.strip()
                                if not val or not Path(val).exists():
                                    ui.notify("Caminho inválido ou arquivo não encontrado.", type="negative")
                                    return
                                from exporters.freecad_check import save_freecad_cmd
                                save_freecad_cmd(val)
                                ui.notify("Caminho do FreeCAD salvo com sucesso!", type="positive")
                                fc_dialog.close()
                                f_path = target_file_for_fc[0]
                                if f_path and f_path.exists():
                                    try:
                                        subprocess.Popen([val, str(f_path.resolve())])
                                        ui.notify(f"Abrindo no FreeCAD: {f_path.name}", type="positive")
                                    except Exception as e:
                                        ui.notify(f"Erro ao abrir FreeCAD: {e}", type="negative")
                            ui.button("Salvar e Abrir", on_click=_save_and_launch).props("color=primary unelevated")

                    def open_in_freecad(filepath):
                        from exporters.freecad_check import find_freecad_app
                        exe = find_freecad_app()
                        if exe and Path(exe).exists():
                            try:
                                subprocess.Popen([exe, str(filepath.resolve())])
                                ui.notify(f"Abrindo no FreeCAD: {filepath.name}", type="positive")
                            except Exception as e:
                                ui.notify(f"Erro ao abrir FreeCAD: {e}", type="negative")
                        else:
                            target_file_for_fc[0] = filepath
                            if fc_input[0] is not None:
                                fc_input[0].set_value("")
                            fc_dialog.open()

                    panel_state = {"folders": True, "files": True}
                    panel_btns: dict[str, ui.button] = {}
                    panel_visible = [True]
                    current_view = ["folders"]  # "folders" or "files"
                    folders_card = [None]
                    files_card = [None]
                    files_title_label = [None]
                    current_file = [None]
                    current_file_label = [None]

                    def _style_panel_btn(btn, visible):
                        if visible:
                            btn.props(remove="outline").props("color=primary")
                        else:
                            btn.props("outline").props("color=grey")

                    def _update_panel_display():
                        if folders_card[0] is not None:
                            folders_card[0].set_visibility(panel_visible[0] and current_view[0] == "folders")
                        if files_card[0] is not None:
                            files_card[0].set_visibility(panel_visible[0] and current_view[0] == "files")

                    def _toggle_pastas_btn():
                        panel_visible[0] = not panel_visible[0]
                        _update_panel_display()
                        _style_panel_btn(panel_btns.get("folders"), panel_visible[0])

                    def select_folder(name):
                        selected_folder[0] = name
                        current_view[0] = "files"
                        if files_title_label[0] is not None:
                            files_title_label[0].set_text(f"Arquivos: {name}" if name else "Arquivos (Todas)")
                        refresh_folders()
                        refresh_files()
                        _auto_load_first()
                        _update_panel_display()

                    def back_to_folders():
                        current_view[0] = "folders"
                        _update_panel_display()

                    def _open_exclusive():
                        f = current_file[0]
                        if not f:
                            return
                        rel = str(f.relative_to(OUTPUT_DIR)).replace("\\", "/")
                        ui.run_javascript(f"window.open('/api/output_file/{rel}', '_blank');")

                    def _load_file(filepath):
                        if not filepath:
                            return
                        current_file[0] = filepath
                        if current_file_label[0] is not None:
                            current_file_label[0].set_text(filepath.name)
                        if filepath.suffix not in PREVIEWABLE:
                            rel = str(filepath.relative_to(OUTPUT_DIR)).replace("\\", "/")
                            ui.run_javascript(f"window.open('/api/output_file/{rel}', '_blank');")
                            return
                        preview_card[0].clear()
                        with preview_card[0]:
                            if filepath.suffix == ".svg":
                                try:
                                    import re as _re
                                    content = filepath.read_text(encoding="utf-8")
                                    svg_clean = _re.sub(r'^<\?xml[^>]*>\s*', '', content)
                                    with ui.element('div').classes("w-full h-full").style("height: 100%; background: #ffffff; box-sizing: border-box; overflow: hidden;"):
                                        ui.html(
                                            f'<div id="svg-scroller" style="width:100%;height:100%;min-height:400px;overflow:auto;background:#ffffff;'
                                            f'user-select:none;cursor:grab;line-height:0;touch-action:none;">'
                                            f'<div id="svg-viewer" style="display:inline-block;line-height:0;min-width:100%;min-height:100%;">'
                                            f'{svg_clean}</div></div>'
                                        )
                                        ui.run_javascript("viewerAttach()")
                                except Exception as e:
                                    ui.label(f"Erro: {e}").classes("text-negative")
                            elif filepath.suffix == ".png":
                                with ui.element('div').classes("w-full h-full flex items-center justify-center p-2").style("min-height: 450px; height: 100%; overflow: auto;"):
                                    ui.image(str(filepath.resolve())).style("max-width: 100%; max-height: 100%; object-fit: contain;")
                            elif filepath.suffix == ".pdf":
                                rel_path = str(filepath.relative_to(OUTPUT_DIR)).replace("\\", "/")
                                with ui.element('div').classes("w-full h-full flex flex-col items-center justify-center gap-4 p-8").style("min-height: 450px; height: 100%; background: #f8fafc; border-radius: 8px;"):
                                    ui.icon("picture_as_pdf", size="64px").classes("text-red-500")
                                    ui.label(filepath.name).classes("text-lg font-bold text-gray-800")
                                    ui.label("Documento PDF pronto para visualização ou download.").classes("text-sm text-gray-500")
                                    with ui.row().classes("gap-3 q-mt-md"):
                                        ui.button("Abrir em Janela Exclusiva", icon="open_in_new",
                                                  on_click=lambda r=rel_path: ui.run_javascript(f"window.open('/api/output_file/{r}', '_blank');"))\
                                            .props("color=primary unelevated size=md")
                            elif filepath.suffix in (".step", ".stp"):
                                rel_path = str(filepath.relative_to(OUTPUT_DIR)).replace("\\", "/")
                                with ui.element('div').classes("w-full h-full flex flex-col items-center justify-center gap-4 p-8").style("min-height: 450px; height: 100%; background: #f8fafc; border-radius: 8px;"):
                                    ui.icon("view_in_ar", size="64px").classes("text-deep-purple-500")
                                    ui.label(filepath.name).classes("text-lg font-bold text-gray-800")
                                    ui.label("Modelo STEP — abra no FreeCAD para visualização completa.").classes("text-sm text-gray-500")
                                    with ui.row().classes("gap-3 q-mt-md"):
                                        ui.button("Download", icon="download",
                                                  on_click=lambda r=rel_path: ui.run_javascript(f"window.open('/api/output_file/{r}', '_blank');"))\
                                            .props("color=primary unelevated size=md")
                            elif filepath.suffix == ".stl":
                                rel_path = str(filepath.relative_to(OUTPUT_DIR)).replace("\\", "/")
                                _stl_viewer_seq[0] += 1
                                cid = f"stl_viewer_{_stl_viewer_seq[0]}"
                                with ui.column().classes("w-full h-full items-stretch p-2").style("min-height: 520px; height: 100%; background: #ffffff; overflow: auto;"):
                                    with ui.row().classes("w-full items-center justify-between gap-2 q-px-md q-pt-xs q-mb-sm"):
                                        with ui.row().classes("items-center gap-1"):
                                            ui.label("Modelo 3D").classes("text-md font-bold text-gray-700")
                                        is_elements_only = "_elements" in filepath.stem
                                        sel_mat = ui.select({
                                            "black": "Preto acetinado",
                                            "mdf": "Madeira / MDF Premium",
                                            "blue": "Azul",
                                            "gray": "Cinza",
                                        }, value="gray" if is_elements_only else "mdf",
                                            on_change=lambda e: ui.run_javascript(f"setStlMaterial_{cid}('{e.value}')"))
                                        sel_mat.props("dense outlined options-dense").classes("w-[190px]").props('title="Material/textura do modelo"')
                                        # Arquivo principal (<name>.stl) = modelo COMPLETO (caixa + drivers
                                        # embutidos). No preview, para exibir os drivers em CINZA sobre a caixa
                                        # MDF, carregamos a caixa _mdf (madeira) como mesh principal + o companion
                                        # _elements (cinza) no mesmo referencial CAD (preserve_frame). Os botões
                                        # Download/FreeCAD continuam apontando para o arquivo completo real.
                                        is_mdf_view = filepath.stem.endswith("_mdf")
                                        base_stem = filepath.stem.replace("_mdf", "").replace("_elements", "")
                                        elements_rel = str((filepath.parent / f"{base_stem}_elements.stl").relative_to(OUTPUT_DIR)).replace("\\", "/") if (filepath.parent / f"{base_stem}_elements.stl").exists() else ""
                                        mdf_rel = str((filepath.parent / f"{base_stem}_mdf.stl").relative_to(OUTPUT_DIR)).replace("\\", "/") if (filepath.parent / f"{base_stem}_mdf.stl").exists() else ""
                                        viewer_main = rel_path
                                        viewer_elements = ""
                                        viewer_preserve = False
                                        if not is_mdf_view and not is_elements_only and mdf_rel and elements_rel:
                                            # Preview do principal: caixa MDF (madeira) como mesh principal +
                                            # companion _elements (cinza) no mesmo referencial CAD.
                                            viewer_main = mdf_rel
                                            viewer_elements = elements_rel
                                            viewer_preserve = True
                                        with ui.row().classes("items-center gap-2"):
                                            ui.button("Baixar Arquivo STL", icon="download",
                                                      on_click=lambda r=rel_path: ui.run_javascript(f"window.open('/api/output_file/{r}', '_blank');"))\
                                                .props("unelevated size=sm color=primary").props('title="Baixar arquivo 3D STL"')
                                            ui.button("Abrir no FreeCAD", icon="open_in_new",
                                                      on_click=lambda p=filepath: open_in_freecad(p))\
                                                .props("unelevated size=sm color=deep-purple").props('title="Abrir modelo no FreeCAD"')
                                    with ui.column().classes("w-full flex-1 items-stretch").style("min-height: 400px; background: #ffffff; border-radius: 8px; position: relative;") as stl_3d_box:
                                        ui.html(f'<div id="{cid}" style="width:100%;height:100%;min-height:400px;position:relative"></div>')
                                ui.run_javascript(_stl_viewer_js(cid, viewer_main, viewer_elements, is_elements_only, viewer_preserve))
                            elif filepath.suffix == ".txt":
                                try:
                                    txt_content = filepath.read_text(encoding="utf-8")
                                    with ui.element('div').classes("w-full h-full flex flex-col p-4 overflow-auto bg-white dark:bg-gray-900 rounded").style("min-height: 450px; height: 100%; box-sizing: border-box;"):
                                        ui.code(txt_content, language="text").classes("w-full flex-1 bg-transparent")
                                except Exception as e:
                                    ui.label(f"Erro ao ler arquivo: {e}").classes("text-negative")

                    def _auto_load_first():
                        if preview_card[0] is None:
                            return
                        sf = selected_folder[0]
                        target_dir = OUTPUT_DIR / sf if sf else OUTPUT_DIR
                        files = [f for f in sorted(target_dir.rglob("*")) if f.is_file()
                                 and "output_backups" not in f.parts and f.suffix in PREVIEWABLE] if target_dir.exists() else []
                        if files:
                            _load_file(files[0])

                    with ui.row().classes("w-full items-center justify-between q-mb-md"):
                        with ui.row().classes("gap-2"):
                            ui.button("ZOOM", icon="fit_screen", on_click=lambda: ui.run_javascript("viewerReset()")).props("outline size=sm title=Resetar zoom")
                            ui.button("Atualizar", icon="refresh", on_click=lambda: refresh_output_view()).props("outline size=sm")
                            panel_btns["folders"] = ui.button("Pastas", icon="folder", on_click=_toggle_pastas_btn).props("color=primary size=sm title='Mostra/oculta os quadros de Pastas e Arquivos'")
                            ui.button("Gerar Backup (ZIP)", on_click=lambda: make_backup(), icon="archive").props("color=secondary size=sm")
                        _clear_all_dlg = ui.dialog()
                        with _clear_all_dlg, ui.card().classes("q-pa-lg min-w-[420px]"):
                            ui.label("Confirmação de Limpeza Geral").classes("text-base font-bold q-mb-sm")
                            ui.label("Tem certeza que deseja apagar todos os arquivos e pastas gerados? Esta ação não pode ser desfeita.").classes("text-sm text-gray-700 dark:text-gray-100 q-mb-md")
                            with ui.row().classes("w-full justify-end gap-2"):
                                ui.button("Cancelar", on_click=_clear_all_dlg.close).props("outline color=grey")
                                ui.button("Sim, limpar tudo", on_click=lambda: (clear_all_outputs(refresh_output_view), _clear_all_dlg.close())).props("color=negative")

                        ui.button("Limpeza Geral", on_click=_clear_all_dlg.open, icon="delete_sweep").props("color=negative size=sm")

                    selected_folder = [None]
                    folders_container = [None]
                    files_container = [None]

                    def refresh_files():
                        if files_container[0] is not None:
                            files_container[0].clear()
                            with files_container[0]:
                                sf = selected_folder[0]
                                if sf:
                                    target_dir = OUTPUT_DIR / sf
                                    all_files = sorted(target_dir.rglob("*")) if target_dir.exists() else []
                                else:
                                    all_files = sorted(OUTPUT_DIR.rglob("*")) if OUTPUT_DIR.exists() else []
                                files = [f for f in all_files if f.is_file() and "output_backups" not in f.parts]
                                if not files:
                                    ui.label("Nenhum arquivo encontrado.").classes("text-sm text-gray-500 dark:text-gray-300 q-pa-md")
                                else:
                                    ui.label(f"Exibindo {len(files)} arquivo(s)" + (f" em '{sf}'" if sf else " (Todas as pastas)")).classes("text-xs text-gray-500 dark:text-gray-300 q-mb-sm")
                                    for f in files:
                                        rel = f.relative_to(OUTPUT_DIR)
                                        rel_str = str(rel).replace("\\", "/")
                                        size = f.stat().st_size
                                        size_str = f"{size/1024:.1f} KB" if size > 1024 else f"{size} B"
                                        previewable = f.suffix in PREVIEWABLE
                                        icon = {"svg": "code", "png": "image", "pdf": "picture_as_pdf", "stl": "view_in_ar", "txt": "description"}.get(f.suffix.lstrip("."), "insert_drive_file")
                                        with ui.row().classes("items-center justify-between w-full q-py-xs q-px-sm rounded hover:bg-gray-100 dark:hover:bg-gray-800"):
                                            with ui.row().classes("items-center gap-2 flex-1 cursor-pointer").on("click", lambda p=f: _load_file(p)):
                                                ui.icon(icon, size="16px").classes("text-primary")
                                                ui.label(rel_str).classes("text-sm text-gray-900 dark:text-gray-100 font-medium")
                                            with ui.row().classes("items-center gap-1"):
                                                with ui.column().classes("items-end gap-0 cursor-pointer").on("click", lambda p=f: _load_file(p)):
                                                    ui.label(size_str).classes("text-xs text-gray-600 dark:text-gray-400")
                                                    if previewable:
                                                        ui.label("prévia").classes("text-[10px] text-teal-600 dark:text-teal-300")
                                                ui.button(icon="open_in_new", on_click=lambda r=rel_str: ui.run_javascript(f"window.open('/api/output_file/{r}', '_blank');")).props("flat dense round size=xs title='Abrir em janela exclusiva'").classes("text-gray-400 hover:text-primary")

                    def select_folder(name):
                        selected_folder[0] = name
                        current_view[0] = "files"
                        if files_title_label[0] is not None:
                            files_title_label[0].set_text(f"Arquivos: {name}" if name else "Arquivos (Todas)")
                        _update_panel_display()
                        refresh_folders()
                        refresh_files()
                        _auto_load_first()

                    _clear_folder_dlg = ui.dialog()
                    folder_to_clear = [None]
                    folder_confirm_lbl = [None]
                    with _clear_folder_dlg, ui.card().classes("q-pa-lg min-w-[420px]"):
                        ui.label("Confirmação de Limpeza de Pasta").classes("text-base font-bold q-mb-sm")
                        folder_confirm_lbl[0] = ui.label("Deseja realmente limpar esta pasta?").classes("text-sm text-gray-700 dark:text-gray-100 q-mb-md")
                        with ui.row().classes("w-full justify-end gap-2"):
                            ui.button("Cancelar", on_click=_clear_folder_dlg.close).props("outline color=grey")
                            ui.button("Sim, limpar pasta", on_click=lambda: (do_clear_folder(folder_to_clear[0]), _clear_folder_dlg.close())).props("color=negative")

                    def confirm_clear_folder(name):
                        folder_to_clear[0] = name
                        if folder_confirm_lbl[0] is not None:
                            folder_confirm_lbl[0].set_text(f"Deseja realmente limpar a pasta '{name}' e apagar todo o seu conteúdo?")
                        _clear_folder_dlg.open()

                    def do_clear_folder(name):
                        folder = OUTPUT_DIR / name
                        if folder.exists() and folder.is_dir():
                            for item in folder.glob("*"):
                                if item.is_file():
                                    item.unlink()
                                elif item.is_dir():
                                    shutil.rmtree(item)
                            ui.notify(f"Pasta '{name}' limpa com sucesso!", type="positive")
                            refresh_output_view()

                    def clear_all_outputs(refresh_cb):
                        if OUTPUT_DIR.exists():
                            for item in OUTPUT_DIR.glob("*"):
                                if item.is_file():
                                    item.unlink()
                                elif item.is_dir():
                                    shutil.rmtree(item)
                            ui.notify("Limpeza geral realizada com sucesso!", type="positive")
                            refresh_cb()

                    def make_backup():
                        from aurora import _backup_output
                        pname = _get_active_profile_name()
                        zip_path = _backup_output(pname)
                        if zip_path:
                            ui.notify(f"Backup gerado: {zip_path.name}", type="positive")
                        else:
                            ui.notify("Pasta de saída vazia.", type="warning")

                    def refresh_folders():
                        if folders_container[0] is not None:
                            folders_container[0].clear()
                            with folders_container[0]:
                                is_all = selected_folder[0] is None
                                with ui.row().classes(f"items-center justify-between w-full q-py-xs q-px-sm rounded cursor-pointer {'bg-primary text-white' if is_all else 'hover:bg-gray-100 dark:hover:bg-gray-800'}").on("click", lambda: select_folder(None)):
                                    ui.label("📁 Todas as pastas").classes("text-sm font-bold")
                                ui.separator().classes("q-my-xs")
                                subdirs = sorted([d for d in OUTPUT_DIR.iterdir() if d.is_dir()]) if OUTPUT_DIR.exists() else []
                                if not subdirs:
                                    ui.label("Nenhuma pasta.").classes("text-sm text-gray-400 q-pa-sm")
                                for sd in subdirs:
                                    is_sel = selected_folder[0] == sd.name
                                    with ui.row().classes(f"items-center justify-between w-full q-py-xs q-px-sm rounded cursor-pointer {'bg-primary text-white' if is_sel else 'hover:bg-gray-100 dark:hover:bg-gray-800'}"):
                                        with ui.row().classes("items-center gap-2 flex-1").on("click", lambda s=sd.name: select_folder(s)):
                                            ui.icon("folder", size="16px").classes("text-amber-500" if not is_sel else "text-white")
                                            ui.label(sd.name).classes("text-sm")
                                        with ui.row().classes("gap-1"):
                                             ui.button(icon="open_in_new", on_click=lambda s=sd.name: open_output_folder(s)).props("flat dense round size=xs title='Abrir pasta no Explorer'").classes("text-gray-400 hover:text-primary")
                                             ui.button(icon="delete", on_click=lambda s=sd.name: confirm_clear_folder(s)).props("flat dense round size=xs title='Limpar pasta'").classes("text-gray-400 hover:text-negative")

                    def refresh_output_view():
                        refresh_folders()
                        refresh_files()
                        _auto_load_first()

                    with ui.row().classes("w-full items-stretch gap-4"):
                        with ui.card().props("flat bordered").classes("w-[320px] flex-none") as f_card:
                            folders_card[0] = f_card
                            with ui.row().classes("w-full items-center justify-between q-mb-sm"):
                                ui.label("Pastas").classes("text-base font-bold")
                                ui.button("Recolher", icon="chevron_left", on_click=_toggle_pastas_btn).props("flat dense size=sm title='Recolher Pastas'").classes("text-gray-500")
                            folders_container[0] = ui.column().classes("w-full gap-1 overflow-y-auto").style("max-height: calc(100vh - 360px)")
                        with ui.card().props("flat bordered").classes("w-[320px] flex-none") as arq_card:
                            files_card[0] = arq_card
                            with ui.row().classes("w-full items-center justify-between q-mb-sm"):
                                with ui.row().classes("items-center gap-2 flex-1 min-w-0"):
                                    ui.button(icon="arrow_back", on_click=back_to_folders).props("flat dense round size=sm title='Voltar para Pastas'")
                                    files_title_label[0] = ui.label("Arquivos").classes("text-base font-bold truncate")
                                ui.button("Recolher", icon="chevron_left", on_click=_toggle_pastas_btn).props("flat dense size=sm title='Recolher painel'").classes("text-gray-500")
                            files_container[0] = ui.column().classes("w-full gap-1 overflow-y-auto").style("max-height: calc(100vh - 360px)")
                        # Iniciar exibindo apenas o de pastas
                        if files_card[0] is not None:
                            files_card[0].set_visibility(False)
                        with ui.column().classes("flex-1 min-w-0").style("min-height: 480px"):
                            with ui.row().classes("w-full items-center justify-between q-mb-sm"):
                                current_file_label[0] = ui.label("Nenhum arquivo selecionado").classes("text-sm font-bold truncate")
                                with ui.row().classes("items-center gap-1 flex-none"):
                                    ui.button("Janela exclusiva", icon="open_in_new",
                                              on_click=_open_exclusive).props("outline size=sm title='Abre o arquivo em nova aba, janela exclusiva com visualização total'")
                                    ui.button("Baixar", icon="download",
                                              on_click=lambda: ui.run_javascript(
                                                  f"window.open('/api/output_file/{(current_file[0].relative_to(OUTPUT_DIR).as_posix()) if current_file[0] else ''}', '_blank');"
                                              )).props("outline size=sm title='Baixa o arquivo atual'")
                            preview_card[0] = ui.card().props("flat bordered")\
                                .classes("w-full flex-1 overflow-hidden min-w-0").style("height: calc(100vh - 440px); min-height: 430px;")
                            with preview_card[0]:
                                ui.label("Clique em um arquivo SVG/PNG/PDF/STL para pré-visualizar. Demais formatos abrem em nova aba.").classes("text-gray-400 q-pa-md")

                    refresh_output_view()


@ui.page("/profiles")
def profiles():
    _header("AuroraCAD — Perfis e Presets")
    with ui.row().classes("w-full items-stretch"):
        _sidebar()
        with ui.column().classes("flex-1 p-6 gap-4"):
            with ui.tabs().classes("w-full") as tabs:
                t_profiles = ui.tab("MEUS PERFIS", icon="manage_accounts")
                t_presets = ui.tab("PRESETS OFICIAIS", icon="auto_awesome")
            with ui.tab_panels(tabs, value=t_profiles, keep_alive=True).classes("w-full"):
                with ui.tab_panel(t_profiles):
                    with ui.row().classes("w-full items-stretch gap-6"):
                        with ui.card().props("flat bordered").classes("w-[280px]"):
                            ui.label("Perfis").classes("text-base font-bold q-mb-sm")
                            with ui.column().classes("w-full gap-0 overflow-y-auto").style("max-height: calc(100vh - 280px)"):
                                for name in _refresh_profile_list():
                                    is_active = name == current_profile_name
                                    with ui.row().classes("items-center justify-between w-full q-py-xs cursor-pointer").on("click", lambda n=name: _select_profile(n)):
                                        with ui.row().classes("items-center gap-2"):
                                            ui.icon("radio_button_checked" if is_active else "radio_button_unchecked",
                                                    size="18px").classes("text-primary" if is_active else "text-gray-500")
                                            ui.label(name).classes("text-sm" + (" text-bold text-primary" if is_active else ""))
                            ui.separator().classes("q-my-sm")
                            with ui.row().classes("w-full gap-2 items-stretch"):
                                ui.button("Novo Perfil", on_click=lambda: _navigate("/profile_new"),
                                          icon="add").props("color=primary unelevated").classes("w-full")
                        with ui.card().props("flat bordered").classes("flex-1"):
                            ui.label("Detalhes do Perfil Ativo").classes("text-base font-bold q-mb-sm")
                            if current_profile:
                                p = current_profile
                                topo_label = next((v for k, v in topology_choices() if k == p.topology), p.topology)
                                fields = [
                                    ("Nome", p.name), ("Descrição", p.description or "—"),
                                    ("Cliente", p.client or "—"), ("Objetivo", p.goal),
                                    ("Assinatura", p.sound_signature), ("Topologia", topo_label),
                                    ("Acabamento", p.finish or "—"),
                                    ("Driver Sat", p.satellite_driver), ("Driver Sub", p.subwoofer_driver),
                                    ("Tweeter", p.tweeter_driver),
                                    ("Sala", f"{p.room.width}×{p.room.length}×{p.room.height} m"),
                                    ("Orçamento", f"R$ {p.budget:.0f}" if p.budget else "—"),
                                    ("Tags", ", ".join(p.tags) if p.tags else "—"),
                                    ("Versão", str(p.version)), ("Criado", p.created or "—"), ("Modificado", p.modified or "—"),
                                ]
                                mid = (len(fields) + 1) // 2
                                col1 = fields[:mid]
                                col2 = fields[mid:]
                                with ui.row().classes("w-full gap-4 items-start"):
                                    with ui.column().classes("flex-1 gap-1"):
                                        for label, value in col1:
                                            with ui.row().classes("w-full"):
                                                ui.label(f"{label}:").classes("text-sm w-[90px] text-gray-400 font-bold")
                                                ui.label(str(value)).classes("text-sm")
                                    with ui.column().classes("flex-1 gap-1"):
                                        for label, value in col2:
                                            with ui.row().classes("w-full"):
                                                ui.label(f"{label}:").classes("text-sm w-[90px] text-gray-400 font-bold")
                                                ui.label(str(value)).classes("text-sm")
                                with ui.row().classes("gap-2 q-mt-md"):
                                    ui.button("Editar", on_click=lambda: _navigate(f"/profile_edit/{current_profile_name}"),
                                              icon="edit").props("outline color=primary")
                                    if current_profile_name != "default":
                                        ui.button("Renomear", on_click=lambda n=current_profile_name: _rename_profile(n),
                                                  icon="drive_file_rename_outline").props("outline color=info")
                                    ui.button("Clonar", on_click=lambda: _clone_profile(current_profile_name),
                                              icon="content_copy").props("outline color=primary")
                                    if current_profile_name != "default":
                                        ui.button("Excluir", on_click=lambda: _confirm_delete(current_profile_name),
                                                  icon="delete").props("outline color=negative")
                            else:
                                ui.label("Selecione um perfil.").classes("text-gray-400")

                with ui.tab_panel(t_presets):
                    # Presets view
                    preset_details_desc = {
                        "Audiophile": "Foco total na fidelidade e resposta em frequência linear. Ideal para audição crítica de gravações acústicas e vocais. Utiliza drivers selecionados de baixa distorção, gabinete selado otimizado para transientes perfeitos e acabamento em nogueira escovada.",
                        "Home Theater": "Projetado para impacto dinâmico e imersão em filmes e séries. Configuração 2.1 ou 5.1 robusta com reforços estruturais extras, assinatura sonora 'warm' (graves encorpados) e alto SPL para efeitos cinematográficos.",
                        "Bookshelf": "Solução compacta para estantes ou uso nearfield em mesas. Equilíbrio perfeito entre tamanho reduzido e resposta de graves estendida, com assinatura brilhante e detalhada.",
                        "Studio": "Monitor de referência analítico para produção musical e mixagem. Resposta cirúrgica e sem coloração sonora (assinatura clínica), permitindo identificar falhas na mixagem com precisão absoluta.",
                        "Party": "Desenvolvido para eventos, festas e sonorização de ambientes amplos. Prioriza alta eficiência, SPL máximo, gabinetes reforçados e graves profundos (bass-heavy).",
                        "Outdoor": "Projetado para áreas externas, varandas e jardins. Utiliza materiais e acabamentos resistentes a intempéries (poliuretano marinho) e assinatura sonora energizada para ambientes abertos.",
                    }

                    def _show_preset_detail(name: str):
                        info = PRESETS.get(name, {})
                        desc = preset_details_desc.get(name, info.get("description", ""))
                        d = ui.dialog()
                        with d, ui.card().props("flat bordered").classes("min-w-[450px] q-pa-lg"):
                            ui.label(f"Preset: {name}").classes("text-lg font-bold text-primary")
                            ui.separator().classes("q-my-md")
                            ui.label(desc).classes("text-sm text-gray-700 dark:text-gray-200 q-mb-md")
                            ui.label(f"Objetivo (Goal): {info.get('goal', '—')}").classes("text-xs font-bold")
                            ui.label(f"Assinatura Sonora: {info.get('sound_signature', '—')}").classes("text-xs font-bold")
                            ui.label(f"Acabamento Padrão: {info.get('finish', '—')}").classes("text-xs font-bold")
                            if info.get('tags'):
                                ui.label(f"Tags: {', '.join(info.get('tags'))}").classes("text-xs text-gray-500 q-mt-sm")
                            ui.button("Fechar", on_click=d.close).props("color=primary flat").classes("w-full q-mt-md")
                        d.open()

                    with ui.row().classes("w-full gap-4 items-stretch flex-wrap"):
                        for name, info in PRESETS.items():
                            with ui.card().props("flat bordered").classes("flex-1 min-w-[280px] max-w-[350px] flex flex-col"):
                                ui.label(name).classes("text-base font-bold")
                                ui.label(info.get("description", "")).classes("text-sm text-gray-700 dark:text-gray-200 q-mt-sm").style("min-height: 2.8rem")
                                ui.separator().classes("q-my-sm")
                                for k, v in [("Goal", info.get("goal")), ("Assinatura", info.get("sound_signature")),
                                             ("Acabamento", info.get("finish"))]:
                                    ui.label(f"{k}: {v}").classes("text-xs")
                                tags = info.get("tags", [])
                                if tags:
                                    ui.label(f"Tags: {', '.join(tags)}").classes("text-xs")
                                ui.space()
                                with ui.row().classes("w-full gap-2 q-mt-sm items-center"):
                                    ui.button("Detalhes", on_click=lambda n=name: _show_preset_detail(n),
                                              icon="info").props("outline color=info size=sm").classes("flex-1").style("height: 38px;")
                                    ui.button("Criar Perfil", on_click=lambda n=name: _apply_preset(n),
                                              icon="add").props("color=primary size=sm").classes("flex-1").style("height: 38px;")


@ui.page("/presets")
def presets_page():
    ui.navigate.to("/profiles")


@ui.page("/dossier")
def dossier_page():
    from report.dossier import dossier_to_pdf
    _header("AuroraCAD — Relatório Consolidado")
    with ui.row().classes("w-full items-stretch"):
        _sidebar()
        def _card(title, rows, extra=None):
            with ui.card().props("flat bordered").classes("flex-1"):
                ui.label(title).classes("text-base font-bold")
                ui.separator().classes("q-my-xs")
                for k, v in rows:
                    with ui.row().classes("w-full justify-between"):
                        ui.label(k).classes("text-xs text-gray-400")
                        ui.label(str(v)).classes("text-xs font-medium")
                if extra:
                    extra()

        def _driver_card(d_i):
            rows = [("Qtd", str(d_i.qty)), ("Fs", f"{d_i.fs:.1f} Hz")]
            if d_i.qts:
                rows += [("Qts", f"{d_i.qts:.3f}"), ("Vas", f"{d_i.vas:.1f} L")]
            if d_i.vb > 0:
                rows += [
                    ("Vb", f"{d_i.vb:.1f} L"), ("Qtc", f"{d_i.qtc:.2f}"),
                    ("Fc", f"{d_i.fc:.1f} Hz"), ("F3", f"{d_i.f3:.1f} Hz"),
                    ("Alinhamento", d_i.alignment),
                ]
            def _badge():
                if d_i.cab_type == "subwoofer" and d_i.vb > 0:
                    ok = 0.5 <= d_i.qtc <= 1.2
                    cls = "text-green-400" if ok else "text-yellow-400"
                    txt = "✓ Qtc ideal" if ok else f"⚠ Qtc={d_i.qtc:.2f}"
                    ui.label(txt).classes(f"{cls} text-xs q-mt-xs")
            _card(f"{d_i.position_name}: {d_i.model[:20]}", rows, _badge)

        def _cab_card(cab):
            _card(f"{cab.position_name} x{cab.qty}", [
                ("Tipo", cab.cab_type),
                ("Dimensões", cab.dimensions),
                ("Volume", f"{cab.internal_volume:.1f} L"),
                ("Peso", f"{cab.weight_kg:.0f} kg"),
                ("Painéis", str(cab.panel_count)),
                ("Área MDF", f"{cab.mdf_area_m2:.2f} m²"),
            ])

        d = build_dossier(current_profile_name)

        with ui.column().classes("flex-1 p-6").style("max-width: 860px"):
            with ui.row().classes("w-full items-center justify-between q-mb-md"):
                ui.label(f"Relatório Consolidado — {d.topology_label}").classes("text-xl font-bold")
                ui.button("Exportar PDF", icon="picture_as_pdf",
                          on_click=lambda: _export_dossier_pdf(d)).props("color=primary unelevated")

            ui.separator().classes("q-mb-md")

            # Row 1: Sistema + first cabinet
            items = [("Sistema", [
                ("Projeto", d.project_name),
                ("Perfil", d.profile_name),
                ("Topologia", d.topology_name),
                ("Goal", d.goal),
                ("Assinatura", d.sound_signature),
            ])]
            if d.cabinets:
                cab = d.cabinets[0]
                items.append((f"{cab.position_name} x{cab.qty}", [
                    ("Tipo", cab.cab_type),
                    ("Dimensões", cab.dimensions),
                    ("Volume", f"{cab.internal_volume:.1f} L"),
                    ("Peso", f"{cab.weight_kg:.0f} kg"),
                    ("Painéis", str(cab.panel_count)),
                ]))
            with ui.row().classes("w-full gap-3"):
                for title, rows in items:
                    _card(title, rows)

            # Financial Budget Card
            ui.label("Orçamento Estimado do Projeto").classes("text-lg font-bold q-mt-md")
            with ui.row().classes("w-full gap-3"):
                _card("Composição de Custos (Estimativa)", [
                    ("MDF Ultra (Corte e Chapas)", f"R$ {d.mdf_cost:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")),
                    ("Transdutores (Drivers)", f"R$ {d.drivers_cost:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")),
                    ("Ferragens & Acessórios (Bornes/Parafusos/Manta)", f"R$ {d.hardware_cost:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")),
                    ("Acabamento (Seladora & PU Acetinado)", f"R$ {d.finish_cost:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")),
                    ("Custo Total Estimado", f"R$ {d.total_cost:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")),
                ])

            # Structural Advisor Card
            ui.label("Structural Advisor — Análise Estrutural e Diagnóstico").classes("text-lg font-bold q-mt-md")
            for sr in d.structural_reports:
                with ui.card().props("flat bordered").classes("w-full q-pa-md q-mb-sm"):
                    with ui.row().classes("w-full justify-between items-center"):
                        ui.label(f"{sr.cabinet_name} ({sr.cabinet_type.upper()})").classes("text-base font-bold text-blue-900")
                        ui.badge(f"Structural Score: {sr.structural_score}/100").props("color=green")
                    for p in sr.panels:
                        ui.separator().classes("q-my-xs")
                        ui.label(f"• {p.name}").classes("text-xs font-bold text-gray-700")
                        with ui.row().classes("w-full gap-4"):
                            ui.label(f"Vão livre: {p.free_span:.1f} mm").classes("text-xs text-gray-500")
                            ui.label(f"Rigidez: {p.stiffness_score * 100:.0f}%").classes("text-xs text-gray-500")
                            ui.label(f"Modo: {p.resonance_mode}").classes("text-xs text-gray-500")
                        ui.label(f"Recomendação: {p.recommendation}").classes("text-2xs text-gray-400 italic")

            # Engineering Verdict Card (Motor Acústico)
            if d.evaluation_report:
                er = d.evaluation_report
                ui.label(f"Avaliação de Engenharia — Motor Acústico ({er.goal.value.title()})").classes("text-lg font-bold q-mt-md")
                verdict_color = "green" if er.verdict.status == "APROVADO" else "red"
                with ui.card().props("flat bordered").classes("w-full q-pa-md q-mb-sm"):
                    with ui.row().classes("w-full justify-between items-center"):
                        ui.label(f"VEREDITO: {er.verdict.status}").classes("text-base font-bold text-blue-900")
                        ui.badge(f"Índice Geral: {er.overall.value}/100 — {er.overall.grade}").props(f"color={verdict_color}")
                    ui.separator().classes("q-my-xs")
                    ui.label(er.verdict.explanation).classes("text-xs text-gray-600 italic")
                    for blk in er.verdict.blockers:
                        ui.label(f"🔴 Bloqueador: {blk}").classes("text-xs text-red-400")
                    for w in er.verdict.warnings:
                        ui.label(f"⚠ Aviso: {w}").classes("text-xs text-yellow-500")
                    ui.separator().classes("q-my-xs")
                    c_fmt = ", ".join(f"{c.name}: {c.score}" for c in er.overall.components)
                    ui.label(f"Scores por disciplina: {c_fmt}").classes("text-xs text-gray-700")
                    ui.separator().classes("q-my-xs")
                    for pe in er.positions:
                        with ui.row().classes("w-full justify-between items-center q-mt-xs"):
                            ui.label(f"• {pe.position} ({pe.cab_type})").classes("text-xs font-bold text-gray-700")
                            with ui.row().classes("items-center gap-1"):
                                ui.label(f"Driver: {pe.driver}").classes("text-xs text-gray-500")
                                ui.icon("help_outline", size="14px").classes("text-gray-400 cursor-pointer").props(f'title="{_qtc_explanation(pe.alignment.qtc)}"')
                        with ui.expansion(f"Qtc {pe.alignment.qtc:.2f} — contexto do resultado"):
                            ui.label(f"Fc {pe.alignment.fc:.1f} Hz | F3 {pe.alignment.f3:.1f} Hz | App {pe.alignment.application_score}/100").classes("text-2xs text-gray-500")
                            ui.label(_qtc_explanation(pe.alignment.qtc)).classes("text-xs text-gray-600 q-mt-xs")
                            perfil = getattr(pe, "character", None)
                            if perfil is not None and getattr(perfil, "axes", None):
                                ax_str = " | ".join(f"{a.name} {'★'*a.stars}{'☆'*(5-a.stars)}" for a in perfil.axes)
                                ui.label(f"Caráter: {ax_str}").classes("text-xs text-gray-600 q-mt-xs")
                            ausc = getattr(pe, "audience", None)
                            if ausc is not None and getattr(ausc, "primary_use", None):
                                ui.label(f"Adequação: {ausc.primary_use}").classes("text-xs text-gray-500 q-mt-xs")

            # Crossover Calculator Card
            if d.crossover_result:
                cr = d.crossover_result
                cd = getattr(d, "crossover_design", None)
                ui.label("Rede de Crossover Passiva").classes("text-lg font-bold q-mt-md")
                with ui.card().props("flat bordered").classes("w-full q-pa-md q-mb-sm"):
                    with ui.row().classes("w-full justify-between items-center"):
                        target_label = cd.target.label if cd else "2ª Ordem Butterworth (12 dB/oitava)"
                        ui.label(f"Frequência de Corte (fc): {cr.fc:.0f} Hz | {target_label} | Impedância: {cr.impedance} Ω").classes("text-base font-bold text-blue-900")
                        ui.badge("Série E24 / Snapping").props("color=primary")
                    ui.separator().classes("q-my-xs")
                    with ui.row().classes("w-full gap-6"):
                        with ui.column().classes("flex-1"):
                            ui.label("Filtro Passa-Baixa (Woofer)").classes("text-xs font-bold text-gray-700")
                            ui.label(f"Indutor L1: {cr.lp_inductor_mH} mH").classes("text-xs text-gray-600")
                            ui.label(f"Capacitor C1: {cr.lp_capacitor_uF} µF").classes("text-xs text-gray-600")
                        with ui.column().classes("flex-1"):
                            ui.label("Filtro Passa-Alta (Tweeter)").classes("text-xs font-bold text-gray-700")
                            ui.label(f"Capacitor C2: {cr.hp_capacitor_uF} µF").classes("text-xs text-gray-600")
                            ui.label(f"Indutor L2: {cr.hp_inductor_mH} mH").classes("text-xs text-gray-600")
                        with ui.column().classes("flex-1"):
                            ui.label("Correção Baffle Step & L-Pad").classes("text-xs font-bold text-gray-700")
                            ui.label(f"Baffle Freq: {cr.baffle_freq_Hz:.1f} Hz (6dB)").classes("text-xs text-gray-600")
                            if cr.lpad_r1_ohm > 0 or cr.lpad_r2_ohm > 0:
                                ui.label(f"L-Pad R1: {cr.lpad_r1_ohm} Ω | R2: {cr.lpad_r2_ohm} Ω").classes("text-xs text-gray-600")
                            else:
                                ui.label("L-Pad: Não necessário (0 dB)").classes("text-xs text-gray-600")
                    if cd and cd.commercial_parts:
                        ui.separator().classes("q-my-xs")
                        parts_str = " | ".join(f"{p.nominal}{p.unit} (err {p.error_pct:+.1f}%)" for p in cd.commercial_parts)
                        ui.label(f"BOM Comercial E24: {parts_str}").classes("text-xs font-medium text-blue-800")

            # Remaining cabinets + drivers in pairs
            cabs = d.cabinets[1:] if len(d.cabinets) > 1 else []
            drivers = list(d.drivers)
            remaining = []
            i, j = 0, 0
            while i < len(cabs) or j < len(drivers):
                pair = []
                if i < len(cabs):
                    cab = cabs[i]; i += 1
                    pair.append(("cab", cab))
                if j < len(drivers):
                    dr = drivers[j]; j += 1
                    pair.append(("drv", dr))
                if len(pair) == 1 and (i < len(cabs) or j < len(drivers)):
                    if i < len(cabs):
                        pair.append(("cab", cabs[i])); i += 1
                    elif j < len(drivers):
                        pair.append(("drv", drivers[j])); j += 1
                if pair:
                    with ui.row().classes("w-full gap-3"):
                        for typ, obj in pair:
                            if typ == "cab":
                                r = [("Tipo", obj.cab_type), ("Dimensões", obj.dimensions),
                                     ("Volume", f"{obj.internal_volume:.1f} L"),
                                     ("Peso", f"{obj.weight_kg:.0f} kg")]
                                _card(f"{obj.position_name} x{obj.qty}", r)
                            else:
                                r = [("Qtd", str(obj.qty)), ("Fs", f"{obj.fs:.1f} Hz")]
                                if obj.qts:
                                    r += [("Qts", f"{obj.qts:.3f}"), ("Vas", f"{obj.vas:.1f} L")]
                                if obj.vb > 0:
                                    r += [("Vb", f"{obj.vb:.1f} L"), ("Qtc", f"{obj.qtc:.2f}"),
                                          ("Fc", f"{obj.fc:.1f} Hz"), ("F3", f"{obj.f3:.1f} Hz"),
                                          ("Alinhamento", obj.alignment)]
                                def badge(obj=obj):
                                    if obj.cab_type == "subwoofer" and obj.vb > 0:
                                        ok = 0.5 <= obj.qtc <= 1.2
                                        t = "✓ Qtc ideal" if ok else f"⚠ Qtc={obj.qtc:.2f}"
                                        ui.label(t).classes(f"{'text-green-400' if ok else 'text-yellow-400'} text-xs q-mt-xs")
                                _card(f"{obj.position_name}: {obj.model[:20]}", r, badge)

            # Notes + Cut Plan
            with ui.row().classes("w-full gap-3"):
                if d.notes:
                    with ui.card().props("flat bordered").classes("flex-1"):
                        ui.label("Observações").classes("text-base font-bold")
                        ui.separator().classes("q-my-xs")
                        for n in d.notes:
                            ui.label(f"⚠ {n}").classes("text-xs text-yellow-400")

                _card("Plano de Corte", [
                    ("Peças totais", str(d.cut_plan.total_parts)),
                    ("Chapas", str(d.cut_plan.sheet_count)),
                    ("Área usada", f"{d.cut_plan.total_area_used_m2:.2f} m²"),
                    ("Área chapa", f"{d.cut_plan.total_area_stock_m2:.2f} m²"),
                    ("Aproveitamento", f"{d.cut_plan.utilization * 100:.1f}%"),
                    ("Sobra", f"{d.cut_plan.waste_m2:.2f} m² ({d.cut_plan.waste_percent:.1f}%)"),
                ])

            # Isolamento Acústico / Manta
            with ui.card().props("flat bordered").classes("w-full q-mt-md"):
                ui.label("Isolamento Acústico (Manta de Poliéster 40 mm)").classes("text-base font-bold")
                ui.separator().classes("q-my-xs")
                ui.label("Material: Manta de Poliéster 40 mm (alta densidade, absorção de ondas estacionárias)").classes("text-xs text-gray-500 q-mb-xs")
                ui.label("Aplicação: Revestimento interno nas paredes (fundo, laterais, topo e base).").classes("text-xs text-gray-500 q-mb-sm")
                
                with ui.row().classes("w-full gap-4"):
                    with ui.column().classes("flex-1"):
                        ui.label("Satélite S-165 (por unidade)").classes("text-xs font-bold text-primary")
                        for k, v in [
                            ("Painel de Fundo", "160 × 430 mm (1 pç)"),
                            ("Laterais (Esq/Dir)", "175 × 430 mm (2 pçs)"),
                            ("Topo / Base", "160 × 175 mm (2 pçs)"),
                            ("Área Total Manta", "≈ 0.35 m²"),
                        ]:
                            with ui.row().classes("w-full justify-between"):
                                ui.label(k).classes("text-xs text-gray-400")
                                ui.label(v).classes("text-xs font-medium")
                    with ui.column().classes("flex-1"):
                        ui.label("Subwoofer Dual 10\" (por câmara)").classes("text-xs font-bold text-primary")
                        for k, v in [
                            ("Painel de Fundo", "270 × 380 mm (1 pç)"),
                            ("Laterais", "280 × 380 mm (2 pçs)"),
                            ("Topo / Base", "270 × 280 mm (2 pçs)"),
                            ("Área Total Manta", "≈ 0.60 m² (por câmara) / 1.20 m² (total)"),
                        ]:
                            with ui.row().classes("w-full justify-between"):
                                ui.label(k).classes("text-xs text-gray-400")
                                ui.label(v).classes("text-xs font-medium")

            # BOM — full width
            with ui.card().props("flat bordered").classes("w-full"):
                ui.label("Lista de Peças (BOM)").classes("text-base font-bold")
                ui.separator().classes("q-my-xs")
                for pos_name, rows in d.bom_parts:
                    ui.label(f"Módulo: {pos_name}").classes("text-sm font-bold text-primary q-mt-sm q-mb-xs")
                    for r in rows:
                        with ui.row().classes("w-full justify-between items-center q-py-xs"):
                            ui.label(f"[{r.get('code','')}] {r.get('name','')}").classes("text-xs font-medium")
                            ui.label(f"{r.get('width',0):.0f} × {r.get('height',0):.0f} × {r.get('thickness',0):.0f} mm (Qtd: {r.get('qty',1)})").classes("text-xs text-gray-600 dark:text-gray-300")

            # Documentation Completeness Card
            with ui.card().props("flat bordered").classes("w-full q-mt-md q-mb-xl"):
                with ui.row().classes("w-full justify-between items-center q-mb-sm"):
                    ui.label("Índice de Completude do Projeto (Dossiê Executivo)").classes("text-base font-bold")
                    ui.badge(f"{d.completeness_score}% Completo").props("color=green")
                ui.separator().classes("q-my-xs")
                for title, status in d.completeness_items:
                    with ui.row().classes("w-full justify-between items-center q-py-xs"):
                        ui.label(title).classes("text-xs text-gray-700 dark:text-gray-300")
                        ui.icon("check_circle" if status else "cancel", size="16px").classes("text-green-600" if status else "text-red-500")


@ui.page("/profile_new")
def profile_new():
    _header("AuroraCAD — Novo Perfil")
    with ui.row().classes("w-full items-stretch"):
        _sidebar()
        with ui.column().classes("flex-1 items-center p-6"):
            with ui.card().props("flat bordered").classes("w-full max-w-md"):
                ui.label("Novo Perfil").classes("text-base font-bold")
                ui.label("Crie um novo perfil do zero ou baseado em um existente.").classes("text-sm text-gray-400 q-mt-sm")
                ui.separator().classes("q-my-sm")
                name_input = ui.input("Nome do Perfil").props("outlined").classes("w-full")
                base_select = ui.select([None] + _refresh_profile_list(), value=None,
                                        label="Baseado em (opcional)").props("outlined clearable").classes("w-full")

                def create():
                    n = name_input.value.strip()
                    if not n:
                        ui.notify("Informe um nome", type="negative")
                        return
                    if profile_exists(n):
                        ui.notify(f"Perfil '{n}' já existe", type="warning")
                        return
                    create_profile(n, based_on=base_select.value)
                    _load_profile(n)
                    ui.notify(f"Perfil '{n}' criado!", type="positive")
                    _navigate("/profiles")

                ui.button("Criar", on_click=create, icon="add").props("color=primary").classes("w-full q-mt-md")


def _build_constraint(mode, value, minv, maxv, target, tol):
    """Constrói a constraint dict vinda da GUI (None = sem constraint / AUTO)."""
    def _f(s):
        if s in ("", None):
            return None
        try:
            return float(s)
        except (TypeError, ValueError):
            return None

    if mode == "auto":
        return None
    v, lo, hi, tg = _f(value), _f(minv), _f(maxv), _f(target)
    t = _f(tol) or 0.0
    if mode == "fixed":
        return {"mode": "fixed", "value": v} if v is not None else None
    if mode == "min":
        return {"mode": "min", "min": lo} if lo is not None else None
    if mode == "max":
        return {"mode": "max", "max": hi} if hi is not None else None
    if mode == "range":
        if lo is None or hi is None:
            return None
        return {"mode": "range", "min": lo, "max": hi}
    if mode == "target":
        return {"mode": "target", "target": tg, "tolerance": t} if tg is not None else None
    return None


@ui.page("/profile_edit/{name}")
def profile_edit(name: str):
    if not profile_exists(name):
        ui.label("Perfil não encontrado").classes("text-lg text-negative")
        ui.link("Voltar", "/profiles").classes("block q-mt-md")
        return

    p = load_profile(profile_path(name))
    edited_data = {
        "use_advanced_specs": getattr(p, 'use_advanced_specs', False),
        "advanced_engineering": dict(getattr(p, 'advanced_engineering', {})),
        "design": asdict(p.design) if getattr(p, 'design', None) else {},
        "borne": getattr(p, 'borne', "") or "",
    }

    cb_adv = [None]
    _flush_design = None  # atribuído pela seção do Design Loop abaixo

    # ── Estado das abas: sujeira + badges ─────────────────────────────────
    _TABS = (
        ("projeto", "Projeto", "folder_open"),
        ("sistema", "Sistema", "speaker_group"),
        ("engenharia", "Engenharia", "engineering"),
        ("otimizacao", "Otimização", "psychology"),
        ("constraints", "Constraints", "tune"),
    )
    dirty = {k: False for k, _, _ in _TABS}
    tab_widgets: dict = {}
    current_tab = {"value": "projeto"}
    _suppress = {"on": False}

    def _saved():
        return load_profile(profile_path(name))

    def _refresh_badges():
        for key, label, _ in _TABS:
            t = tab_widgets.get(key)
            if t is None:
                continue
            t.set_label(f"{label} ●" if dirty.get(key) else label)

    def mark_dirty(tab: str, value: bool = True):
        if _suppress["on"]:
            return
        if dirty.get(tab) == value:
            return
        dirty[tab] = value
        _refresh_badges()

    def persist():
        profile = load_profile(profile_path(name))
        if _flush_design is not None:
            _flush_design()
        if cb_adv[0] is not None:
            edited_data["use_advanced_specs"] = bool(cb_adv[0].value)
        for k, v in edited_data.items():
            if not hasattr(profile, k):
                continue
            if k == "electronics" and isinstance(v, dict):
                setattr(profile, k, ElectronicsConfig(**v))
            elif k == "crossover" and isinstance(v, dict):
                setattr(profile, k, CrossoverConfig(**v))
            elif k == "room" and isinstance(v, dict):
                setattr(profile, k, RoomConfig(**v))
            elif k == "design" and isinstance(v, dict):
                setattr(profile, k, DesignConfig(**v))
            else:
                setattr(profile, k, v)
        save_profile(profile, profile_path(name))
        _load_profile(name)
        for k in dirty:
            dirty[k] = False
        _refresh_badges()

    def save_and_leave():
        persist()
        ui.notify("Perfil salvo!", type="positive")
        _navigate("/profiles")

    def save_and_stay():
        persist()
        ui.notify("Perfil salvo!", type="positive")

    _header("AuroraCAD — Editar")
    with ui.row().classes("w-full items-stretch"):
        _sidebar()
        with ui.column().classes("flex-1 p-6 gap-6"):
            with ui.card().props("flat bordered dark").classes("w-full q-pa-md"):
                with ui.row().classes("items-center justify-between w-full"):
                    ui.label(f"Perfil: {name}").classes("text-xl font-bold text-white")
                    ui.button("Salvar", on_click=save_and_leave, icon="save").props("color=positive")

            with ui.tabs().classes("w-full") as tabs_ui:
                for key, label, icon in _TABS:
                    tab_widgets[key] = ui.tab(key, label=label, icon=icon)

            tab_reset: dict = {k: [] for k, _, _ in _TABS}

            def bind(field, label, tab, help=None):
                with ui.column().classes("w-full gap-0"):
                    with ui.row().classes("w-full items-center gap-1 q-mb-xs"):
                        ui.label(label).classes("text-sm text-gray-700 dark:text-gray-100")
                        if help:
                            _info(help)
                    inp = ui.input(placeholder=label, value=str(getattr(p, field, ""))).props("outlined").classes("w-full")
                def _capture(e):
                    edited_data.__setitem__(field, e.sender.value)
                    mark_dirty(tab)
                inp.on("blur", _capture)
                inp.on("update:model-value", _capture)
                tab_reset[tab].append(lambda f=field, w=inp: _restore_str(w, _saved(), f))
                return inp

            def bind_room(field, label, tab, help=None):
                with ui.column().classes("w-full gap-0"):
                    with ui.row().classes("w-full items-center gap-1 q-mb-xs"):
                        ui.label(label).classes("text-sm text-gray-700 dark:text-gray-100")
                        if help:
                            _info(help)
                    inp = ui.input(placeholder=label, value=str(getattr(p.room, field, ""))).props("outlined").classes("w-full")
                def on_room(e, f=field):
                    edited_data.setdefault("room", {})[f] = float(e.sender.value)
                    mark_dirty(tab)
                inp.on("blur", on_room)
                tab_reset[tab].append(lambda f=field, w=inp: _restore_room(w, _saved(), f))
                return inp

            def bind_elec(field, label, tab="sistema", is_num=False, help=None):
                el = p.electronics
                val = getattr(el, field, "")
                with ui.column().classes("w-full gap-0"):
                    with ui.row().classes("w-full items-center gap-1 q-mb-xs"):
                        ui.label(label).classes("text-sm text-gray-700 dark:text-gray-100")
                        if help:
                            _info(help)
                    inp = ui.input(placeholder=label, value=str(val)).props("outlined").classes("w-full")
                def _capture(e, f=field, num=is_num):
                    v = e.sender.value
                    edited_data.setdefault("electronics", {})[f] = float(v) if num else v
                    mark_dirty(tab)
                inp.on("blur", _capture)
                inp.on("update:model-value", _capture)
                tab_reset[tab].append(lambda w=inp, f=field, n=is_num: _restore_elec(w, _saved(), f, n))
                return inp

            def bind_xo(field, label, tab="sistema", help=None):
                val = getattr(p.crossover, field, "")
                with ui.column().classes("w-full gap-0"):
                    with ui.row().classes("w-full items-center gap-1 q-mb-xs"):
                        ui.label(label).classes("text-sm text-gray-700 dark:text-gray-100")
                        if help:
                            _info(help)
                    inp = ui.input(placeholder=label, value=str(val)).props("outlined").classes("w-full")
                def _capture(e, f=field):
                    edited_data.setdefault("crossover", {})[f] = float(e.sender.value)
                    mark_dirty(tab)
                inp.on("blur", _capture)
                inp.on("update:model-value", _capture)
                tab_reset[tab].append(lambda w=inp, f=field: _restore_xo(w, _saved(), f))
                return inp

            def _restore_str(widget, profile, field):
                widget.set_value(str(getattr(profile, field, "")))
                edited_data.__setitem__(field, getattr(profile, field, ""))

            def _restore_room(widget, profile, field):
                widget.set_value(str(getattr(profile.room, field, "")))
                edited_data.setdefault("room", {})[field] = getattr(profile.room, field, "")

            def _restore_elec(widget, profile, field, num):
                widget.set_value(str(getattr(profile.electronics, field, "")))
                v = getattr(profile.electronics, field, "")
                edited_data.setdefault("electronics", {})[field] = float(v) if num and v not in ("", None) else v

            def _restore_xo(widget, profile, field):
                widget.set_value(str(getattr(profile.crossover, field, "")))
                edited_data.setdefault("crossover", {})[field] = getattr(profile.crossover, field, "")

            def _restore_budget(widget, profile):
                widget.set_value(str(profile.budget) if profile.budget else "0")
                edited_data.__setitem__("budget", profile.budget)

            def _restore_tags(widget, profile):
                widget.set_value(", ".join(profile.tags) if profile.tags else "")
                edited_data.__setitem__("tags", list(profile.tags))

            # ── Ajuda contextual: ícone 'i' abre popup explicativo ─────────
            help_dlg = ui.dialog()

            def _show_help(text: str):
                help_dlg.clear()
                with help_dlg, ui.card().props("flat bordered").classes("max-w-[480px] q-pa-lg"):
                    ui.label("Ajuda").classes("text-base font-bold q-mb-xs")
                    ui.label(text).classes("text-sm text-gray-700 dark:text-gray-100 q-mb-md")
                    with ui.row().classes("w-full justify-end"):
                        ui.button("Fechar", on_click=help_dlg.close).props("outline size=sm")
                help_dlg.open()

            def _info(text: str):
                return ui.icon("info_outline").classes(
                    "cursor-pointer text-gray-600 text-lg hover:text-blue-600 dark:text-gray-200 dark:hover:text-blue-300 self-center").on(
                    "click", lambda: _show_help(text))

            switch_target = {"old": None, "new": None}
            with ui.dialog() as switch_dlg:
                with ui.card().props("flat bordered").classes("min-w-[440px] q-pa-lg"):
                    ui.label("Alterações não salvas").classes("text-lg font-bold q-mb-sm")
                    ui.label("Você alterou informações nesta seção. Deseja salvar antes de continuar?").classes("text-sm text-gray-400 q-mb-md")
                    with ui.row().classes("w-full justify-end gap-2"):
                        ui.button("Cancelar", on_click=lambda: _resolve_switch("cancel")).props("outline")
                        ui.button("Descartar", on_click=lambda: _resolve_switch("discard")).props("outline color=negative")
                        ui.button("Salvar", on_click=lambda: _resolve_switch("save")).props("color=positive")

            def _on_tab_change(e):
                new = e.value
                if new == current_tab["value"]:
                    return
                old = current_tab["value"]
                if dirty.get(old):
                    switch_target["old"] = old
                    switch_target["new"] = new
                    switch_dlg.open()
                else:
                    current_tab["value"] = new

            def _resolve_switch(action):
                switch_dlg.close()
                old, new = switch_target["old"], switch_target["new"]
                if action == "save":
                    persist()
                elif action == "discard":
                    _suppress["on"] = True
                    try:
                        for fn in tab_reset.get(old, []):
                            fn()
                    finally:
                        _suppress["on"] = False
                    mark_dirty(old, False)
                else:
                    tabs_ui.set_value(old)
                    return
                current_tab["value"] = new

            with ui.tab_panels(tabs_ui, value="projeto").classes("w-full bg-transparent") as tab_panels:
                tab_panels.on("change", _on_tab_change)

                # ── Aba Projeto ────────────────────────────────────────────
                with ui.tab_panel("projeto").classes("q-pa-none"):
                    with ui.card().props("flat bordered").classes("w-full q-pa-lg"):
                        ui.label("Identidade").classes("text-lg font-bold q-mb-md")
                        bind("description", "Descrição", "projeto")
                        bind("client", "Cliente", "projeto")
                        bind("goal", "Objetivo", "projeto",
                             help="Define o uso principal do sistema. 'hifi' busca resposta neutra e equilibrada "
                                  "(Qtc alvo ≈0,7). 'home_theater' busca mais impacto em graves (Qtc ≈0,9). "
                                  "'studio'/'party'/'outdoor' ajustam o compromisso. Isso orienta o motor acústico "
                                  "ao calcular volume e afinação das caixas.")
                        bind("sound_signature", "Assinatura", "projeto",
                             help="Assinatura sonora desejada: 'neutral' (neutra), 'warm' (quente), 'bright' (brilhante), "
                                  "'bass_heavy' (graves enfatizados) ou 'clinical' (analítica). Usada como referência "
                                  "de design e no relatório — não muda a física das caixas.")
                        topo_opts = {k: v for k, v in topology_choices()}
                        _pos_table = ui.column().classes("w-full gap-0 q-mt-sm")

                        def _render_profile_topo_positions():
                            _pos_table.clear()
                            with _pos_table:
                                topo = get_topology(edited_data.get("topology", p.topology))
                                _cab_labels = {"satellite": "Satélite", "subwoofer": "Sub", "center": "Central", "atmos": "Atmos"}
                                drv_dict = edited_data.setdefault("drivers", dict(p.drivers))
                                ui.label("Composição do sistema (por posição)").classes("text-sm font-bold q-mb-xs")
                                with ui.card().props("flat bordered dense").classes("w-full q-pa-md"):
                                    with ui.row().classes("w-full items-center gap-2 no-wrap q-mb-xs"):
                                        ui.label("POSIÇÃO").classes("text-2xs font-bold text-gray-500 w-[130px]")
                                        ui.label("TIPO").classes("text-2xs font-bold text-gray-500 w-[70px]")
                                        ui.label("DRIVER").classes("text-2xs font-bold text-gray-500 w-[150px]")
                                        ui.label("QTD.").classes("text-2xs font-bold text-gray-500 w-[40px]")
                                    for i, pos in enumerate(topo.positions):
                                        drv = drv_dict.get(pos.name, pos.default_driver)
                                        if i:
                                            ui.separator().classes("q-my-xs")
                                        with ui.row().classes("w-full items-center gap-2 no-wrap"):
                                            ui.label(pos.name).classes("text-sm w-[130px]")
                                            ui.label(_cab_labels.get(pos.cab_type, pos.cab_type)).classes("text-sm text-gray-400 w-[70px]")
                                            ui.label(drv).classes("text-sm text-primary w-[150px]")
                                            ui.label(f"x{pos.qty}").classes("text-sm text-gray-400 w-[40px]")
                                    ui.separator().classes("q-my-xs")
                                    with ui.row().classes("w-full items-center gap-2 no-wrap"):
                                        ui.label("Tweeter").classes("text-sm w-[130px]")
                                        ui.label("Tweeter").classes("text-sm text-gray-400 w-[70px]")
                                        ui.label(edited_data.get("tweeter_driver", getattr(p, "tweeter_driver", "BOMBER-TW-60-4"))).classes("text-sm text-primary w-[150px]")
                                        ui.label("—").classes("text-sm text-gray-400 w-[40px]")
                                ui.label("Timbre matching ativo em todas as posições correspondentes.").classes("text-2xs text-gray-400 italic q-mt-xs")
                        _render_profile_topo_positions()
                        with ui.column().classes("w-full gap-0"):
                            with ui.row().classes("w-full items-center gap-1 q-mb-xs"):
                                ui.label("Topologia").classes("text-sm text-gray-700 dark:text-gray-100")
                                _info("Quantos canais o sistema tem. Ex: '2.1' = 2 satélites (frente L/R) + 1 subwoofer; "
                                      "'5.1' acrescenta central e surrounds. Isso define quantas caixas e de quais "
                                      "tipos o Aurora gera a documentação.")
                            _topo_select = ui.select(topo_opts, value=p.topology,
                                      on_change=lambda e: (
                                          edited_data.__setitem__("topology", e.value),
                                          edited_data.__setitem__("drivers", {pos.name: pos.default_driver for pos in get_topology(e.value).positions}),
                                          mark_dirty("projeto"),
                                          mark_dirty("sistema"),
                                          _render_profile_topo_positions(),
                                          _render_profile_drivers(),
                                          _refresh_amp_channels()
                                      )).props("outlined").classes("w-full")
                        def _reset_projeto_topo():
                            sv = _saved()
                            edited_data["topology"] = sv.topology
                            edited_data["drivers"] = dict(sv.drivers)
                            _topo_select.set_value(sv.topology)
                            _render_profile_topo_positions()
                            _render_profile_drivers()
                        tab_reset["projeto"].append(_reset_projeto_topo)
                        bind("finish", "Acabamento", "projeto",
                             help="Acabamento externo das caixas (ex: PU Preto Acetinado). Afeta custo e estética, "
                                  "não a acústica.")
                        budget_inp = ui.input("Orçamento (R$)", value=str(p.budget) if p.budget else "0").props("outlined").classes("w-full")
                        budget_inp.on("blur", lambda e: (edited_data.__setitem__("budget", float(e.sender.value or 0)), mark_dirty("projeto")))
                        tab_reset["projeto"].append(lambda w=budget_inp: _restore_budget(w, _saved()))
                        ui.separator().classes("q-my-md")
                        ui.label("Tags").classes("text-sm font-bold q-mb-sm")
                        tags_str = ", ".join(p.tags) if p.tags else ""
                        tags_inp = ui.input("Tags (separadas por vírgula)", value=tags_str).props("outlined").classes("w-full")
                        tags_inp.on("blur", lambda e: (edited_data.__setitem__("tags", [t.strip() for t in e.sender.value.split(",") if t.strip()]), mark_dirty("projeto")))
                        tab_reset["projeto"].append(lambda w=tags_inp: _restore_tags(w, _saved()))

                # ── Aba Sistema ────────────────────────────────────────────
                with ui.tab_panel("sistema").classes("q-pa-none"):
                    with ui.element('div').classes('grid grid-cols-12 gap-6 w-full'):
                        with ui.card().props("flat bordered").classes("col-span-12 xl:col-span-4 q-pa-lg"):
                            ui.label("Ambiente (Sala)").classes("text-base font-bold q-mb-md")
                            bind_room("width", "Largura (m)", "sistema",
                                      help="Dimensões da sala em metros. Usadas para estimar o ganho de sala "
                                           "(pressurização dos graves nas baixas frequências) e o posicionamento "
                                           "sugerido dos módulos.")
                            bind_room("length", "Comprimento (m)", "sistema",
                                      help="Comprimento da sala em metros. Entra na estimativa do ganho de sala "
                                           "e no posicionamento.")
                            bind_room("height", "Altura (m)", "sistema",
                                      help="Pé-direito da sala em metros. Entra na estimativa do ganho de sala.")

                        with ui.card().props("flat bordered").classes("col-span-12 xl:col-span-4 q-pa-lg"):
                            ui.label("Amplificação / Eletrônica").classes("text-base font-bold q-mb-md")

                            # Amplificador — preset de hardware real ou modelo próprio (digitação livre)
                            with ui.column().classes("w-full gap-0"):
                                with ui.row().classes("w-full items-center gap-1 q-mb-xs"):
                                    ui.label("Amplificador").classes("text-sm text-gray-700 dark:text-gray-100")
                                    _info("Selecione um preset de hardware real (XY-DP600H 2.1, TPA3255 estéreo, "
                                          "AVR Denon/Yamaha...) ou digite um modelo próprio. O preset preenche "
                                          "automaticamente canais oferecidos, potência RMS/canal, tensão alvo, "
                                          "classe e eficiência.")
                                _amp_opts = list_amplifiers()
                                _cur_amp = getattr(p.electronics, "amplifier", "") or ""
                                if _cur_amp and _cur_amp not in _amp_opts:
                                    _amp_opts = [_cur_amp] + _amp_opts
                                amp_sel = ui.select(_amp_opts, value=_cur_amp, new_value_mode="add").props("outlined").classes("w-full")

                            # Canais — informativo: derivado da topologia vs oferecido pelo amp
                            with ui.column().classes("w-full gap-0 q-mt-sm"):
                                with ui.row().classes("w-full items-center gap-1 q-mb-xs"):
                                    ui.label("Canais amplificados").classes("text-sm text-gray-700 dark:text-gray-100")
                                    _info("Os canais necessários são derivados da topologia do sistema: "
                                          "2.0→2, 2.1→3, 5.1→6, 7.1→8, 7.1.4→12. Eles NÃO são digitáveis — "
                                          "o Aurora compara o exigido com os canais que o amplificador oferece "
                                          "e avisa se o hardware for insuficiente.")
                                _amp_channels_note = ui.label("").classes("text-sm w-full")
                                _amp_meta = ui.label("").classes("text-2xs text-gray-500 dark:text-gray-400 italic w-full q-mt-xs")

                            power_inp = bind_elec("amp_power_w", "Potência RMS/canal (W)", is_num=True,
                                                  help="Potência RMS por canal do amplificador (W). Usada para conferir se há "
                                                       "margem de potência (headroom) para o sistema tocar forte sem distorcer.")
                            volt_inp = bind_elec("target_voltage_v", "Tensão alvo (V)", is_num=True,
                                                 help="Tensão alvo na saída do amplificador (V). A partir dela o Aurora estima o "
                                                      "SPL máximo alcançável e a folga em relação ao limite de excursão do driver.")
                            gain_inp = bind_elec("gain_limit_db", "Limite de ganho (dB)", is_num=True,
                                                 help="Limite de ganho em dB aplicado no processador/amplificador para proteger o "
                                                      "driver de sobre-excursão. Deixe vazio para usar o padrão.")
                            ui.label("Alimenta Headroom/Power; ausente → confiança baixa.").classes("text-2xs text-gray-400 italic q-mt-sm")

                            def _refresh_amp_channels():
                                el = edited_data.setdefault("electronics", {})
                                topo = get_topology(edited_data.get("topology", p.topology))
                                offered = el.get("channels", getattr(p.electronics, "channels", 0))
                                req = topo.amplified_channels
                                warns = validate_amp_vs_topology(offered, topo)
                                label_text = f"Canais necessários: {req} ({topo.label_short}) · Amp oferece: {offered}"
                                _amp_channels_note.set_text(label_text + ((" — " + "; ".join(warns)) if warns else ""))
                                _amp_channels_note.classes(
                                    remove="text-orange-600 dark:text-orange-400 text-gray-600 dark:text-gray-300",
                                    add=("text-orange-600 dark:text-orange-400" if warns else "text-gray-600 dark:text-gray-300"))
                                cls_ = el.get("amp_class", getattr(p.electronics, "amp_class", "")) or ""
                                eff = el.get("amp_efficiency", getattr(p.electronics, "amp_efficiency", 0.0)) or 0.0
                                _amp_meta.set_text(f"Classe {cls_} · Eficiência típica {eff:.0%}".strip())

                            def _on_amp_change(name):
                                el = edited_data.setdefault("electronics", {})
                                apply_amplifier_preset(el, name)
                                spec = get_amplifier(name)
                                if spec:
                                    power_inp.set_value(str(spec.power_w))
                                    volt_inp.set_value(str(spec.target_voltage_v))
                                _refresh_amp_channels()
                                mark_dirty("sistema")

                            amp_sel.on("change", lambda e: _on_amp_change(e.value))
                            _refresh_amp_channels()

                            def _reset_amp():
                                sv = _saved()
                                edited_data["electronics"] = vars(sv.electronics)
                                amp_sel.set_value(getattr(sv.electronics, "amplifier", "") or "")
                                _refresh_amp_channels()
                            tab_reset["sistema"].append(_reset_amp)

                            # ── Gestão de presets de amplificador ──────────────
                            def _refresh_amp_options(value=None):
                                opts = list_amplifiers()
                                cur = value if value is not None else amp_sel.value
                                if cur and cur not in opts:
                                    opts = [cur] + opts
                                amp_sel.set_options(opts)
                                if cur:
                                    amp_sel.set_value(cur)

                            def _save_amp_as_preset():
                                name = amp_sel.value
                                if not name:
                                    ui.notify("Informe o modelo do amplificador.", type="warning")
                                    return
                                if is_builtin_amplifier(name):
                                    ui.notify("Esse já é um preset padrão do Aurora.", type="warning")
                                    return
                                el = edited_data.setdefault("electronics", {})
                                def _f(v, fb):
                                    try:
                                        return float(v)
                                    except (TypeError, ValueError):
                                        return fb
                                spec = AmplifierSpec(
                                    name=name,
                                    channels=int(_f(el.get("channels", getattr(p.electronics, "channels", 0)), 0) or 0),
                                    power_w=_f(power_inp.value or el.get("amp_power_w", 0.0), 0.0),
                                    target_voltage_v=_f(volt_inp.value or el.get("target_voltage_v", 0.0), 0.0),
                                    amp_class=el.get("amp_class", getattr(p.electronics, "amp_class", "")) or "D",
                                    efficiency=_f(el.get("amp_efficiency", getattr(p.electronics, "amp_efficiency", 0.0)), 0.9) or 0.9,
                                )
                                if spec.channels <= 0 or spec.power_w <= 0:
                                    ui.notify("Canais e potência são necessários para salvar o preset.", type="warning")
                                    return
                                if save_amplifier(spec):
                                    _refresh_amp_options(name)
                                    ui.notify(f"Preset '{name}' salvo.", type="positive")

                            def _open_remove_amp():
                                name = amp_sel.value
                                if not name or is_builtin_amplifier(name):
                                    ui.notify("Preset padrão do Aurora não pode ser removido.", type="warning")
                                    return
                                _amp_del_title.set_text(f"Remover preset '{name}'?")
                                _amp_del_msg.set_text("Este preset será excluído da base de amplificadores. "
                                                      "O perfil atual não é alterado.")
                                _amp_del_dlg.open()

                            def _remove_amp_preset_confirm():
                                name = amp_sel.value
                                if name and delete_amplifier(name):
                                    _refresh_amp_options("XY-DP600H Bluetooth 2.1")
                                    _on_amp_change("XY-DP600H Bluetooth 2.1")
                                    ui.notify(f"Preset '{name}' removido.", type="positive")

                            _amp_del_dlg = ui.dialog()
                            with _amp_del_dlg, ui.card().classes("q-pa-lg min-w-[420px]"):
                                _amp_del_title = ui.label("").classes("text-base font-bold q-mb-sm")
                                _amp_del_msg = ui.label("").classes("text-sm text-gray-700 dark:text-gray-100 q-mb-md")
                                with ui.row().classes("w-full justify-end gap-2"):
                                    ui.button("Cancelar", on_click=_amp_del_dlg.close).props("outline color=negative")
                                    ui.button("Sim, remover", on_click=lambda: (_remove_amp_preset_confirm(), _amp_del_dlg.close())).props("color=negative")

                            with ui.row().classes("w-full items-center gap-2 q-mt-sm"):
                                ui.button("Salvar como preset", on_click=_save_amp_as_preset).props("flat dense size=sm color=primary")
                                ui.button("Remover preset", on_click=_open_remove_amp).props("flat dense size=sm color=negative")

                        with ui.card().props("flat bordered").classes("col-span-12 xl:col-span-4 q-pa-lg"):
                            ui.label("Crossovers").classes("text-base font-bold q-mb-md")
                            bind_xo("passive_hz", "Crossover passivo woofer↔tweeter (Hz)",
                                    help="Frequência em que o filtro passivo divide o sinal entre woofer e tweeter (Hz). "
                                         "Acima dela o tweeter assume, abaixo o woofer. Típico: 2000–3500 Hz. O Aurora "
                                         "calcula os componentes (indutores/capacitores) a partir deste valor.")
                            bind_xo("subwoofer_hz", "Crossover ativo satélite→sub (Hz)",
                                    help="Frequência em que o processador divide o sinal entre os satélites e o "
                                         "subwoofer (Hz). Típico: 60–100 Hz.")
                            bind_xo("order", "Ordem do filtro passivo",
                                    help="Ordem do filtro do crossover. Ordem 2 = 12 dB por oitava (Butterworth), o "
                                         "padrão do projeto. Define a inclinação da divisão entre woofer e tweeter.")
                            ui.label("Projetado pelo motor acústico: componentes calculados (L1/C1/C2/L2) + BOM comercial (E12/E24) no dossiê (MEM-003).").classes("text-2xs text-gray-400 italic q-mt-sm")

                    with ui.card().props("flat bordered").classes("w-full q-pa-lg"):
                        with ui.row().classes("w-full items-center justify-between q-mb-md"):
                            with ui.row().classes("items-center gap-1"):
                                ui.label("Drivers por Posição").classes("text-lg font-bold")
                                _info("Timbre matching: o Aurora usa exatamente os mesmos drivers em todas as posições "
                                      "para o som ser uniforme entre os canais (essencial em sistemas multicanal). "
                                      "Troque o driver de uma posição apenas se souber o que está fazendo — o Aurora "
                                      "recalcula as caixas para o driver selecionado.")
                            ui.label("Timbre matching — mesmos drivers em todas as posições do sistema.").classes("text-2xs text-gray-400 italic")
                        driver_opts = _driver_options()
                        driver_opts_inv = {v: k for k, v in driver_opts.items()}
                        _specs_all = load_all_specs()
                        tweeter_opts = {}
                        for _tk in sorted(_specs_all):
                            _ts = _specs_all[_tk]
                            if _ts.driver_type != "tweeter":
                                continue
                            _parts = [_ts.manufacturer, _ts.model]
                            if _ts.diameter:
                                _parts.append(_ts.diameter)
                            if _ts.power_rms:
                                _parts.append(f"{_ts.power_rms}W")
                            if _ts.impedance:
                                _parts.append(f"{_ts.impedance:.0f}\u03a9")
                            tweeter_opts[" ".join(_parts)] = _tk
                        tweeter_opts_inv = {v: k for k, v in tweeter_opts.items()}
                        _drivers_container = [None]

                        def _render_profile_drivers():
                            if _drivers_container[0] is not None:
                                _drivers_container[0].clear()
                                with _drivers_container[0]:
                                    topo = get_topology(edited_data.get("topology", p.topology))
                                    drv_dict = edited_data.setdefault("drivers", dict(p.drivers))
                                    for pos in topo.positions:
                                        current_key = drv_dict.get(pos.name, pos.default_driver)
                                        current_label = driver_opts_inv.get(current_key, list(driver_opts.keys())[0] if driver_opts else current_key)
                                        def make_on_change(pos_name):
                                            return lambda e: (
                                                edited_data.setdefault("drivers", {}).update({pos_name: driver_opts.get(e.value, e.value)}),
                                                mark_dirty("sistema"),
                                                _render_profile_topo_positions()
                                            )
                                        ui.select(list(driver_opts.keys()), value=current_label,
                                                  on_change=make_on_change(pos.name),
                                                  label=f"Driver — {pos.name}").props("outlined dense").classes("flex-1 min-w-[260px]")

                                    if tweeter_opts:
                                        ui.separator().classes("w-full")
                                        with ui.row().classes("w-full items-center gap-1 flex-1"):
                                            ui.label("Tweeter (todas as caixas 2-vias)").classes("text-sm text-gray-700 dark:text-gray-100 min-w-[180px]")
                                            _info("Driver tweeter comum a todas as caixas de 2 vias (satélite, central e "
                                                  "atmos). O furo passante Ø vem do banco de drivers — você pode sobrepor "
                                                  "o diâmetro no Modo Avançado (campo 'Diâmetro do Furo do Tweeter').")
                                        _tw_key = edited_data.get("tweeter_driver", getattr(p, "tweeter_driver", "BOMBER-TW-60-4"))
                                        _tw_label = tweeter_opts_inv.get(_tw_key, _tw_key)

                                        def make_tw_change():
                                            return lambda e: (
                                                edited_data.__setitem__("tweeter_driver", tweeter_opts.get(e.value, e.value)),
                                                mark_dirty("sistema"),
                                                _render_profile_topo_positions()
                                            )
                                        ui.select(list(tweeter_opts.keys()), value=_tw_label,
                                                  on_change=make_tw_change(),
                                                  label="Driver — Tweeter").props("outlined dense").classes("flex-1 min-w-[260px]")

                        _drivers_container[0] = ui.element('div').classes("w-full flex flex-wrap gap-4")
                        _render_profile_drivers()

                        def _reset_sistema_drivers():
                            sv = _saved()
                            edited_data["drivers"] = dict(sv.drivers)
                            edited_data["tweeter_driver"] = sv.tweeter_driver
                            _render_profile_drivers()
                        tab_reset["sistema"].append(_reset_sistema_drivers)

                    # ── Borne do Sistema (optativo) ──────────────────────────
                    with ui.card().props("flat bordered").classes("w-full q-pa-lg"):
                        with ui.row().classes("w-full items-center justify-between q-mb-md"):
                            with ui.row().classes("items-center gap-1"):
                                ui.label("Borne / Terminal do Sistema").classes("text-lg font-bold")
                                _info("Selecione o borne/terminal do painel traseiro usado no sistema. "
                                      "A seleção vale para TODAS as caixas: o Ø do furo passante vem do "
                                      "catálogo de bornes. Deixe em 'Padrão por caixa' para cada caixa usar "
                                      "o borne/furo definido no Modo Avançado.")
                        from config.components.borne_db import load_all_bornes
                        _bornes_cat = load_all_bornes()
                        _borne_cur = edited_data.get("borne", "") or ""
                        _borne_opts = [("Padrão por caixa", "")]
                        for _bk, _bs in sorted(_bornes_cat.items()):
                            _borne_opts.append(
                                (f"{_bs.display_name()} · Ø {_bs.hole_diameter_mm:.0f} mm", _bk))
                        _borne_label_of = {v: l for l, v in _borne_opts}
                        _borne_val = _borne_label_of.get(_borne_cur, "Padrão por caixa")

                        _borne_sel = ui.select([l for l, _ in _borne_opts], value=_borne_val,
                                               label="Borne / Terminal do sistema").props("outlined dense").classes("w-full")

                        def _on_borne_change(e):
                            edited_data["borne"] = dict((v, l) for l, v in _borne_opts).get(e.value, "") or ""
                            mark_dirty("sistema")
                        _borne_sel.on("change", _on_borne_change)
                        ui.label("O Ø do furo passante no desenho técnico (fundo da caixa) é derivado "
                                 "do borne selecionado; para um furo diferente numa caixa específica, "
                                 "use o campo 'Diâmetro do Furo do Borne' do Modo Avançado.")\
                            .classes("text-2xs text-gray-400 italic q-mt-xs")

                        def _reset_sistema_borne():
                            sv = _saved()
                            edited_data["borne"] = getattr(sv, "borne", "") or ""
                            _borne_sel.set_value(_borne_label_of.get(edited_data["borne"], "Padrão por caixa"))
                        tab_reset["sistema"].append(_reset_sistema_borne)

                # ── Estado avançado + resets das abas seguintes ───────────
                edited_adv = dict(getattr(p, 'advanced_engineering', {}))
                design_map = edited_data["design"]
                design_widgets: dict = {}
                min_widgets: dict = {}
                cons_widgets: dict = {}

                def _apply_constraints_to_widgets():
                    cons = dict(design_map.get("constraints") or {})
                    for ckey, rowmap in cons_widgets.items():
                        cmap = dict(cons.get(ckey) or {})
                        for var, (msel, v_inp, mn_inp, mx_inp, tg_inp, tl_inp) in rowmap.items():
                            cur = cmap.get(var) or {}
                            msel.set_value(cur.get("mode", "auto"))
                            def _s(v): return str(v) if v is not None else ""
                            v_inp.set_value(_s(cur.get("value")))
                            mn_inp.set_value(_s(cur.get("min")))
                            mx_inp.set_value(_s(cur.get("max")))
                            tg_inp.set_value(_s(cur.get("target")))
                            tl_inp.set_value(_s(cur.get("tolerance")))

                def _apply_design_to_widgets():
                    dm = edited_data["design"]
                    design_widgets["mode"].set_value(dm.get("mode", "frozen"))
                    design_widgets["driver_auto"].set_value(bool(dm.get("driver_auto", False)))
                    design_widgets["allow_constraint_violation"].set_value(bool(dm.get("allow_constraint_violation", False)))
                    design_widgets["neighborhood_enabled"].set_value(bool(dm.get("neighborhood_enabled", False)))
                    design_widgets["neighborhood_size"].set_value(str(dm.get("neighborhood_size", 4)))
                    design_widgets["mutations_max"].set_value(str(dm.get("mutations_max", 2)))
                    mins = dict(dm.get("min_scores") or {})
                    for disc, w in min_widgets.items():
                        v = mins.get(disc)
                        w.set_value(str(v) if v is not None else "")
                    design_widgets["disable_gates"].set_value(dm.get("min_scores") == {})
                    _apply_constraints_to_widgets()

                def _reset_engenharia():
                    sv = _saved()
                    edited_data["use_advanced_specs"] = getattr(sv, 'use_advanced_specs', False)
                    edited_data["advanced_engineering"] = dict(getattr(sv, 'advanced_engineering', {}))
                    if cb_adv[0] is not None:
                        cb_adv[0].set_value(bool(edited_data["use_advanced_specs"]))
                    edited_adv.clear()
                    edited_adv.update(edited_data["advanced_engineering"])
                tab_reset["engenharia"].append(_reset_engenharia)

                def _reset_otimizacao():
                    sv = _saved()
                    dm = asdict(sv.design) if getattr(sv, 'design', None) else {}
                    design_map.clear()
                    design_map.update(dm)
                    _apply_design_to_widgets()

                def _reset_constraints():
                    sv = _saved()
                    design_map["constraints"] = dict(getattr(sv.design, "constraints", {}) or {})
                    _apply_constraints_to_widgets()

                def _open_advanced_dialog():
                    d = ui.dialog()
                    with d, ui.card().props("flat bordered").classes("min-w-[540px] w-[540px] q-pa-none flex flex-col h-[80vh] max-h-[750px]"):
                        with ui.column().classes("w-full q-pa-lg q-pb-sm"):
                            ui.label("Parâmetros Técnicos Avançados por Caixa").classes("text-lg font-bold text-primary")
                            current_cab_label = ui.label("Configurações para: Satélite").classes("text-sm font-bold text-primary q-mb-xs")
                            ui.separator().classes("q-my-md")
                            cab_choice = [("satellite", "Satélite"), ("subwoofer", "Subwoofer"), ("center", "Canal Central"), ("atmos", "Atmos")]
                            with ui.row().classes("w-full gap-2"):
                                for key, label in cab_choice:
                                    ui.button(label, on_click=lambda k=key: render_cab_adv(k)).props("outline size=sm color=primary")

                        container = ui.column().classes("w-full gap-2 q-px-lg flex-1 overflow-y-auto")
                        adv_widgets: dict[str, dict[str, tuple]] = {}
                        rendered_key: list[str | None] = [None]

                        def flush_cab(key):
                            for fname, (w, conv) in adv_widgets.get(key, {}).items():
                                amap = edited_adv.setdefault(key, {})
                                val = w.value
                                if conv is not None:
                                    try:
                                        val = conv(val)
                                    except (TypeError, ValueError):
                                        continue
                                amap[fname] = val

                        def render_cab_adv(cab_key):
                            current_cab_label.set_text(f"Configurações para: {dict(cab_choice).get(cab_key, cab_key.capitalize())}")
                            if rendered_key[0] is not None and rendered_key[0] != cab_key:
                                flush_cab(rendered_key[0])
                            rendered_key[0] = cab_key
                            container.clear()
                            adv_map = edited_adv.setdefault(cab_key, {})
                            wd: dict[str, tuple] = {}
                            with container:
                                with ui.row().classes("w-full items-center gap-1"):
                                    wd["custom_dimensions"] = (ui.checkbox("Habilitar dimensões personalizadas", value=adv_map.get("custom_dimensions", False)), None)
                                    _info("Usa dimensões próprias em vez das padrões do Aurora (satélite 200×470×235 mm, "
                                          "etc.). Útil para adaptar a caixa a um espaço/woofer específico.")
                                with ui.column().classes("w-full gap-0 q-mt-xs"):
                                    with ui.row().classes("w-full items-center gap-1"):
                                        ui.label("Largura Externa (mm)").classes("text-sm text-gray-700 dark:text-gray-100")
                                        _info("Largura externa da caixa em mm (com os painéis).")
                                    wd["width"] = (ui.input(placeholder="Largura Externa (mm)", value=str(adv_map.get("width", 200))).props("outlined dense").classes("w-full"), float)
                                with ui.column().classes("w-full gap-0 q-mt-xs"):
                                    with ui.row().classes("w-full items-center gap-1"):
                                        ui.label("Altura Externa (mm)").classes("text-sm text-gray-700 dark:text-gray-100")
                                        _info("Altura externa da caixa em mm (com os painéis).")
                                    wd["height"] = (ui.input(placeholder="Altura Externa (mm)", value=str(adv_map.get("height", 470))).props("outlined dense").classes("w-full"), float)
                                with ui.column().classes("w-full gap-0 q-mt-xs"):
                                    with ui.row().classes("w-full items-center gap-1"):
                                        ui.label("Profundidade Externa (mm)").classes("text-sm text-gray-700 dark:text-gray-100")
                                        _info("Profundidade externa da caixa em mm (com os painéis).")
                                    wd["depth"] = (ui.input(placeholder="Profundidade Externa (mm)", value=str(adv_map.get("depth", 235))).props("outlined dense").classes("w-full"), float)
                                with ui.column().classes("w-full gap-0 q-mt-xs"):
                                    with ui.row().classes("w-full items-center gap-1"):
                                        ui.label("Tipo de Material").classes("text-sm text-gray-700 dark:text-gray-100")
                                        _info("Material do gabinete. 'MDF Ultra Premium' é o padrão do projeto: mais denso, "
                                              "menos ressonância de painel.")
                                    wd["wood_type"] = (ui.select(["MDF Ultra Premium", "Compensado Naval", "HDF", "MDF Standard"],
                                              value=adv_map.get("wood_type", "MDF Ultra Premium"), ).props("outlined dense").classes("w-full"), None)
                                with ui.column().classes("w-full gap-0 q-mt-xs"):
                                    with ui.row().classes("w-full items-center gap-1"):
                                        ui.label("Espessura da Madeira (mm)").classes("text-sm text-gray-700 dark:text-gray-100")
                                        _info("Espessura dos painéis em mm (padrão do projeto: 18 mm).")
                                    wd["wood_thickness"] = (ui.input(placeholder="Espessura da Madeira (mm)", value=str(adv_map.get("wood_thickness", 18))).props("outlined dense").classes("w-full"), float)

                                with ui.row().classes("w-full items-center gap-1"):
                                    wd["brace_auto"] = (ui.checkbox("Calcular travessas automaticamente (Prescrição por vão livre)",
                                              value=adv_map.get("brace_auto", False)).props(""), None)
                                    _info("Calcula automaticamente as travessas internas (placas que reforçam os painéis e "
                                          "reduzem vibração/ressonância) conforme as dimensões da caixa. Recomendado deixar ativo.")
                                ui.label("Quando ativo, o tipo/quantidade abaixo é estimado pelas dimensões do perfil (Structural Prescriber); os valores manuais são usados somente se desativar.").classes("text-2xs text-gray-400 italic q-mt-2xs")
                                with ui.column().classes("w-full gap-0 q-mt-sm"):
                                    with ui.row().classes("w-full items-center gap-1"):
                                        ui.label("Tipo de Travessa (Brace)").classes("text-sm text-gray-700 dark:text-gray-100")
                                        _info("Formato da travessa interna: horizontal (entre topo e base), vertical (paralela à "
                                              "lateral), 'window' (placa com furo central para o woofer) ou nenhuma.")
                                    wd["brace_type"] = (ui.select({"horizontal": "Horizontal (Topo/Base)", "vertical": "Vertical (Paralela à lateral)", "window": "Window Brace (Furo central)", "none": "Sem travessa"},
                                              value=adv_map.get("brace_type", "horizontal"), ).props("outlined dense").classes("w-full"), None)
                                with ui.column().classes("w-full gap-0 q-mt-xs"):
                                    with ui.row().classes("w-full items-center gap-1"):
                                        ui.label("Quantidade Total de Travessas na Caixa").classes("text-sm text-gray-700 dark:text-gray-100")
                                        _info("Quantidade de travessas no gabinete inteiro. Ex: o subwoofer dual usa 4, sendo "
                                              "2 por câmara.")
                                    wd["brace_quantity"] = (ui.input(placeholder="Quantidade Total de Travessas na Caixa", value=str(adv_map.get("brace_quantity", 2))).props("outlined dense type=number step=1 min=0 max=8").classes("w-full"), int)
                                ui.label("Total para o gabinete inteiro (ex: subwoofer dual usa 4, sendo 2 por câmara)").classes("text-2xs text-gray-400 italic q-mt-2xs")

                                with ui.column().classes("w-full gap-0 q-mt-sm"):
                                    with ui.row().classes("w-full items-center gap-1"):
                                        ui.label("Diâmetro do Furo do Borne (mm)").classes("text-sm text-gray-700 dark:text-gray-100")
                                        _info("Furo CUSTOMIZADO para o borne no painel traseiro (override). "
                                              "Quando o borne do Sistema está selecionado (aba Sistema), o Ø "
                                              "vem do catálogo; preencha aqui apenas para forçar um diâmetro "
                                              "diferente nesta caixa. Deixe como está para usar o borne/furo padrão.")
                                    wd["terminal_hole_diameter"] = (ui.input(placeholder="Diâmetro do Furo do Borne (mm)", value=str(adv_map.get("terminal_hole_diameter", 47.0))).props("outlined dense type=number step=0.5 min=10 max=120").classes("w-full"), float)

                                if cab_key in ("satellite", "center", "atmos"):
                                    with ui.column().classes("w-full gap-0 q-mt-sm"):
                                        with ui.row().classes("w-full items-center gap-1"):
                                            ui.label("Diâmetro do Furo do Tweeter (mm)").classes("text-sm text-gray-700 dark:text-gray-100")
                                            _info("Diâmetro do furo passante para o tweeter no painel frontal. "
                                                  "Se definido, sobrepõe o valor padrão do banco de drivers (default 74 mm).")
                                        val_tc = adv_map.get("tweeter_cutout")
                                        wd["tweeter_cutout"] = (ui.input(placeholder="Diâmetro do Furo do Tweeter (mm)", value=str(val_tc) if val_tc is not None else "").props("outlined dense type=number step=0.5 min=10 max=150").classes("w-full"), float)

                                if cab_key == "subwoofer":
                                    with ui.column().classes("w-full gap-0 q-mt-sm"):
                                        with ui.row().classes("w-full items-center gap-1"):
                                            ui.label("Estratégia de Posição da Window Brace").classes("text-sm text-gray-700 dark:text-gray-100")
                                            _info("Posição da placa da window brace no eixo de profundidade interna. "
                                                  "'Próxima ao driver' é contínua na rigidez da frente (∝ espessura³): "
                                                  "frente simples fica em 25%, frente dupla em ~37.5%, intermediários no meio-termo. "
                                                  "'Central' (50%) maximiza a rigidez global, reduzindo o maior vão. "
                                                  "'Simétrica' distribui n placas em frações i/(n+1) (ex: 1/3 e 2/3). "
                                                  "'Personalizada' usa as frações digitadas no campo abaixo. "
                                                  "Recomendado: 'Simétrica' com 2+ placas; 'Próxima ao driver' com 1 placa.")
                                        wd["brace_strategy"] = (ui.select(
                                            {"front": "Próxima ao driver (contínua pela rigidez da frente: 25% → 37.5%)",
                                             "center": "Central (50%) — rigidez global",
                                             "symmetric": "Simétrica (i/(n+1))",
                                             "custom": "Personalizada (frações próprias)"},
                                            value=adv_map.get("brace_strategy", "front"), ).props("outlined dense").classes("w-full"), None)
                                    with ui.column().classes("w-full gap-0 q-mt-xs"):
                                        with ui.row().classes("w-full items-center gap-1"):
                                            ui.label("Frações Personalizadas (0-1, separadas por vírgula)").classes("text-sm text-gray-700 dark:text-gray-100")
                                            _info("Lista de frações da profundidade interna (0 = frente, 1 = fundo) usadas "
                                                  "quando a estratégia é 'Personalizada'. Ex: '0.25, 0.75' coloca duas placas "
                                                  "a 25% e 75% da profundidade. Deixe vazio para usar as frações padrão.")
                                        wd["brace_custom_fractions"] = (ui.input(
                                            placeholder="Ex: 0.25, 0.75",
                                            value=", ".join(str(x) for x in adv_map.get("brace_custom_fractions", [])),
                                        ).props("outlined dense").classes("w-full"),
                                            lambda v: [float(x.strip()) for x in v.split(",") if x.strip()])

                                if cab_key == "center":
                                    with ui.column().classes("w-full gap-0 q-mt-sm"):
                                        with ui.row().classes("w-full items-center gap-1"):
                                            ui.label("Layout do Canal Central").classes("text-sm text-gray-700 dark:text-gray-100")
                                            _info("'Lado a Lado' evita a interferência fora do eixo típica de centrais "
                                                  "horizontais; 'MTM' (2 woofers) tem mais potência, mas sofre de lobing vertical.")
                                        wd["layout"] = (ui.select(["Lado a Lado (1 Woofer + 1 Tweeter)", "MTM Horizontal (2 Woofers + 1 Tweeter)"],
                                                  value=adv_map.get("layout", "Lado a Lado (1 Woofer + 1 Tweeter)"), ).props("outlined dense").classes("w-full"), None)
                                elif cab_key == "subwoofer":
                                    with ui.column().classes("w-full gap-0 q-mt-sm"):
                                        with ui.row().classes("w-full items-center gap-1"):
                                            ui.label("Configuração do Subwoofer").classes("text-sm text-gray-700 dark:text-gray-100")
                                            _info("'Dual' = 2 drivers em 2 câmaras seladas (configuração padrão do Aurora); "
                                                  "'Simples' = 1 driver em 1 câmara.")
                                        wd["sub_mode"] = (ui.select(["Dual 10\" (Duas Câmaras / 2 Drivers)", "Simples 10\" (Uma Câmara / 1 Driver)"],
                                                  value=adv_map.get("sub_mode", "Dual 10\" (Duas Câmaras / 2 Drivers)"), ).props("outlined dense").classes("w-full"), None)

                                with ui.row().classes("w-full items-center gap-1 q-mt-xs"):
                                    wd["lining_enabled"] = (ui.checkbox("Usar Forro Acústico Interno", value=adv_map.get("lining_enabled", True)), None)
                                    _info("Adiciona forro acústico (manta) nas paredes internas para amortecer as ondas "
                                          "estacionárias dentro da caixa. Recomendado manter ativo.")
                                with ui.column().classes("w-full gap-0 q-mt-xs"):
                                    with ui.row().classes("w-full items-center gap-1"):
                                        ui.label("Material do Forro").classes("text-sm text-gray-700 dark:text-gray-100")
                                        _info("Material do forro acústico. 'Manta de Poliéster 40 mm' é o padrão do projeto.")
                                    wd["lining_material"] = (ui.select(["Manta de Poliéster 40 mm", "Lã de Rocha 50 mm", "Lã de Vidro", "Espuma Piramidal 35 mm", "Feltro Betumado"],
                                              value=adv_map.get("lining_material", "Manta de Poliéster 40 mm"), ).props("outlined dense").classes("w-full"), None)
                                with ui.column().classes("w-full gap-0 q-mt-xs"):
                                    with ui.row().classes("w-full items-center gap-1"):
                                        ui.label("Volume Recomendado pelo Fabricante (L - opc.)").classes("text-sm text-gray-700 dark:text-gray-100")
                                        _info("Volume interno recomendado pelo fabricante do driver (litros). Se preenchido, o "
                                              "Aurora o usa como referência ao dimensionar a caixa.")
                                    wd["manufacturer_volume_l"] = (ui.input(placeholder="Volume Recomendado pelo Fabricante (L - opc.)", value=str(adv_map.get("manufacturer_volume_l", 0.0))).props("outlined dense").classes("w-full"), float)
                            adv_widgets[cab_key] = wd

                        render_cab_adv("satellite")

                        with ui.column().classes("w-full q-pa-lg q-pt-sm"):
                            def conclude():
                                for k in list(adv_widgets.keys()):
                                    flush_cab(k)
                                edited_data.__setitem__("advanced_engineering", edited_adv)
                                mark_dirty("engenharia")
                                d.close()
                            ui.button("Concluir", on_click=conclude).props("color=primary").classes("w-full")
                    d.open()

                # ── Aba Engenharia ─────────────────────────────────────────
                with ui.tab_panel("engenharia").classes("q-pa-none"):
                    with ui.card().props("flat bordered").classes("w-full q-pa-lg"):
                        with ui.row().classes("w-full items-center justify-between gap-4"):
                            with ui.column().classes("gap-1"):
                                ui.label("Engenharia — Modo Avançado").classes("text-lg font-bold")
                                with ui.row().classes("items-center gap-1"):
                                    ui.label("Specs customizadas por caixa: dimensões, materiais, travessas e forro acústico.").classes("text-2xs text-gray-400")
                                    _info("Ajustes técnicos avançados por tipo de caixa (satélite, subwoofer, central, atmos): "
                                          "dimensões, material e espessura do painel, travessas internas e forro acústico. "
                                          "Destinado a usuários avançados — os valores padrão já são calculados "
                                          "automaticamente pelo Aurora. Ative o checkbox para habilitar.")
                            with ui.row().classes("items-center gap-4"):
                                cb_adv[0] = ui.checkbox("Habilitar Modo Avançado (Specs Customizadas)", value=getattr(p, 'use_advanced_specs', False),
                                                        on_change=lambda e: mark_dirty("engenharia"))
                                ui.button("Configurar Parâmetros Avançados...", on_click=_open_advanced_dialog, icon="engineering") \
                                    .props("outline color=primary size=sm")

                # ── Aba Otimização ─────────────────────────────────────────
                with ui.tab_panel("otimizacao").classes("q-pa-none"):
                    with ui.row().classes("w-full items-center gap-1"):
                        ui.label("Goal-Driven Design Loop (Núcleo 3.0)").classes("text-lg font-bold q-mb-sm")
                        _info("O Aurora pode otimizar as caixas para um objetivo físico. Em 'Frozen' ele apenas avalia a "
                              "geometria atual; em 'Free' ele varia dimensões/volume até convergir para o alvo "
                              "(ex: Qtc, volume). Para a maioria dos usuários, 'Frozen' já basta — a geometria "
                              "padrão do projeto é congelada e validada.")
                    ui.label("Gates de convergência (verdict + mínimos por disciplina), constraints "
                             "FIXED/MIN/MAX/RANGE/TARGET, Design Intent e neighborhood search. "
                             "Em frozen o loop só avalia (preserva a geometria congelada).").classes("text-2xs text-gray-400 italic q-mb-md")
                    with ui.element('div').classes('grid grid-cols-12 gap-6 w-full'):
                        with ui.card().props("flat bordered").classes("col-span-12 xl:col-span-5"):
                            with ui.row().classes("w-full items-center gap-1 q-mb-xs"):
                                ui.label("Modo do Loop").classes("text-sm font-bold")
                                _info("'Frozen': o loop só avalia a geometria atual, sem alterá-la (padrão, preserva o "
                                      "design congelado). 'Free': o Aurora varia dimensões/volume até convergir para o "
                                      "objetivo físico do projeto.")
                            design_widgets["mode"] = ui.select(
                                {"frozen": "Frozen — só avalia (preserva geometria)",
                                 "free": "Free — otimiza até convergir"},
                                value=design_map.get("mode", "frozen"), label="Modo",
                                on_change=lambda e: mark_dirty("otimizacao")).props("outlined dense").classes("w-full")
                            with ui.row().classes("w-full items-center gap-1"):
                                design_widgets["driver_auto"] = ui.checkbox(
                                    "Seleção automática de drivers (driver_auto)",
                                    value=bool(design_map.get("driver_auto", False)),
                                    on_change=lambda e: mark_dirty("otimizacao"))
                                _info("Deixa o Aurora escolher automaticamente o melhor driver do banco de dados para "
                                      "cada posição, com base nas metas do projeto.")
                            with ui.row().classes("w-full items-center gap-1"):
                                design_widgets["allow_constraint_violation"] = ui.checkbox(
                                    "Permitir violar constraints (default: descarta o candidato)",
                                    value=bool(design_map.get("allow_constraint_violation", False)),
                                    on_change=lambda e: mark_dirty("otimizacao"))
                                _info("Se desmarcado (padrão), candidatos que violem as constraints (aba Constraints) "
                                      "são descartados. Se marcado, são aceitos com aviso.")
                            ui.separator().classes("q-my-sm")
                            with ui.row().classes("w-full items-center gap-1"):
                                design_widgets["neighborhood_enabled"] = ui.checkbox(
                                    "Neighborhood search (múltiplas mutações simultâneas)",
                                    value=bool(design_map.get("neighborhood_enabled", False)),
                                    on_change=lambda e: mark_dirty("otimizacao"))
                                _info("Em modo 'Free', testa várias combinações de mudanças por iteração e aceita a "
                                      "melhor. Convergência mais rápida, porém com mais custo de cálculo. Recomendado "
                                      "somente para usuários avançados.")
                            with ui.row().classes("w-full gap-2"):
                                design_widgets["neighborhood_size"] = ui.input(
                                    "Vizinhos/iteração", value=str(design_map.get("neighborhood_size", 4))).props(
                                    "outlined dense type=number min=1").classes("w-full").on("blur", lambda e: mark_dirty("otimizacao"))
                                design_widgets["mutations_max"] = ui.input(
                                    "Mutações simultâneas", value=str(design_map.get("mutations_max", 2))).props(
                                    "outlined dense type=number min=1").classes("w-full").on("blur", lambda e: mark_dirty("otimizacao"))

                        with ui.card().props("flat bordered").classes("col-span-12 xl:col-span-7"):
                            with ui.row().classes("w-full items-center gap-1 q-mb-xs"):
                                ui.label("Gates — mínimos por disciplina (vazio = default do goal)").classes("text-sm font-bold")
                                _info("Mínimos de score que o design deve atingir em cada disciplina (acústica, estrutural, "
                                      "elétrica, fabricação, custo) para ser aprovado pelo loop. Vazio = usa o padrão "
                                      "definido pelo objetivo do projeto. Os scores vão de 0 a 100.")
                            mins_map = dict(design_map.get("min_scores") or {})
                            with ui.element('div').classes("grid grid-cols-12 gap-4"):
                                for disc, lab in (("acoustic", "Acústica"), ("structural", "Estrutural"),
                                                  ("electrical", "Elétrica"), ("manufacturing", "Fabricação"),
                                                  ("cost", "Custo")):
                                    v = mins_map.get(disc)
                                    min_widgets[disc] = ui.input(lab, value=str(v) if v is not None else "").props(
                                        "outlined dense type=number min=0 max=100").classes("col-span-12 sm:col-span-4").on(
                                        "blur", lambda e: mark_dirty("otimizacao"))
                            with ui.row().classes("w-full items-center gap-1"):
                                design_widgets["disable_gates"] = ui.checkbox(
                                    "Desativar gates de mínimos (legado: só o verdict decide)",
                                    value=design_map.get("min_scores") == {},
                                    on_change=lambda e: mark_dirty("otimizacao"))
                                _info("Ignora os mínimos por disciplina e aprova/reprova o design apenas pelo veredito "
                                      "geral do motor acústico. Compatibilidade com versões anteriores — para a maioria "
                                      "dos casos, mantenha os gates ativos.")
                    tab_reset["otimizacao"].append(_reset_otimizacao)

                # ── Aba Constraints ────────────────────────────────────────
                with ui.tab_panel("constraints").classes("q-pa-none"):
                    with ui.row().classes("w-full items-center gap-1 q-mb-sm"):
                        ui.label("Constraints por Caixa (AUTO = livre)").classes("text-base font-bold")
                        _info("Trave dimensões específicas de cada caixa durante a otimização (largura, altura, "
                              "profundidade, espessura do painel, volume interno ou Qtc). 'AUTO' deixa o Aurora livre; "
                              "'FIXED' fixa o valor; 'MIN ≥'/'MAX ≤' limitam; 'RANGE' define um intervalo; "
                              "'TARGET ≈' mira num valor com tolerância. Para quem não quer travar nada, mantenha "
                              "tudo em AUTO.")
                    _CONS_VARS = (("width", "Largura (mm)"), ("height", "Altura (mm)"),
                                  ("depth", "Profundidade (mm)"), ("panel", "Painel (mm)"),
                                  ("volume", "Volume (L)"), ("qtc", "Qtc"))
                    _CONS_MODES = {"auto": "AUTO", "fixed": "FIXED", "min": "MIN ≥",
                                   "max": "MAX ≤", "range": "RANGE", "target": "TARGET ≈"}
                    cons_map = dict(design_map.get("constraints") or {})
                    for ckey, clab in (("satellite", "Satélite"), ("subwoofer", "Subwoofer"),
                                       ("center", "Canal Central"), ("atmos", "Atmos")):
                        cmap = dict(cons_map.get(ckey) or {})
                        with ui.expansion(clab).classes("w-full"):
                            with ui.column().classes("w-full gap-1"):
                                for var, vlab in _CONS_VARS:
                                    cur = cmap.get(var) or {}
                                    mode = cur.get("mode", "auto")
                                    def _s(v): return str(v) if v is not None else ""
                                    with ui.row().classes("w-full items-center gap-2"):
                                        ui.label(vlab).classes("text-xs w-[120px]")
                                        msel = ui.select(_CONS_MODES, value=mode, label="modo",
                                                         on_change=lambda e: mark_dirty("constraints")).props(
                                            "outlined dense").classes("w-[110px]")
                                        v_inp = ui.input("valor", value=_s(cur.get("value"))).props(
                                            "outlined dense type=number").classes("w-[80px]").on(
                                            "blur", lambda e: mark_dirty("constraints"))
                                        mn_inp = ui.input("min", value=_s(cur.get("min"))).props(
                                            "outlined dense type=number").classes("w-[70px]").on(
                                            "blur", lambda e: mark_dirty("constraints"))
                                        mx_inp = ui.input("max", value=_s(cur.get("max"))).props(
                                            "outlined dense type=number").classes("w-[70px]").on(
                                            "blur", lambda e: mark_dirty("constraints"))
                                        tg_inp = ui.input("alvo", value=_s(cur.get("target"))).props(
                                            "outlined dense type=number").classes("w-[70px]").on(
                                            "blur", lambda e: mark_dirty("constraints"))
                                        tl_inp = ui.input("tol", value=_s(cur.get("tolerance"))).props(
                                            "outlined dense type=number").classes("w-[60px]").on(
                                            "blur", lambda e: mark_dirty("constraints"))
                                        cons_widgets.setdefault(ckey, {})[var] = \
                                            (msel, v_inp, mn_inp, mx_inp, tg_inp, tl_inp)
                    ui.label("Interpretação por modo: FIXED usa 'valor'; MIN/MAX/RANGE usam 'min'/'max'; "
                             "TARGET usa 'alvo' ± 'tol'. Campo fora do modo é ignorado.").classes(
                        "text-2xs text-gray-400 italic q-mt-sm")
                    tab_reset["constraints"].append(_reset_constraints)

                def _flush_design():
                    d = edited_data["design"]
                    d["mode"] = design_widgets["mode"].value
                    d["driver_auto"] = bool(design_widgets["driver_auto"].value)
                    d["allow_constraint_violation"] = bool(design_widgets["allow_constraint_violation"].value)
                    d["neighborhood_enabled"] = bool(design_widgets["neighborhood_enabled"].value)
                    try:
                        d["neighborhood_size"] = int(float(design_widgets["neighborhood_size"].value or 4))
                    except (TypeError, ValueError):
                        d["neighborhood_size"] = 4
                    try:
                        d["mutations_max"] = int(float(design_widgets["mutations_max"].value or 2))
                    except (TypeError, ValueError):
                        d["mutations_max"] = 2
                    if bool(design_widgets["disable_gates"].value):
                        d["min_scores"] = {}
                    else:
                        mins = {}
                        for disc, w in min_widgets.items():
                            if w.value not in ("", None):
                                mins[disc] = float(w.value)
                        d["min_scores"] = mins or None
                    cons = {}
                    for ckey, rowmap in cons_widgets.items():
                        per = {}
                        for var, (msel, v_inp, mn_inp, mx_inp, tg_inp, tl_inp) in rowmap.items():
                            cfg = _build_constraint(msel.value, v_inp.value, mn_inp.value,
                                                    mx_inp.value, tg_inp.value, tl_inp.value)
                            if cfg is not None:
                                per[var] = cfg
                        if per:
                            cons[ckey] = per
                    d["constraints"] = cons


@ui.page("/output")
def output_page():
    ui.run_javascript("window.location.href='/generate'")


# ── Configure ────────────────────────────────────────────────────────────────

CONFIGURE_PREVIEW_JS = r"""
let configureViewer = null;
let dragState = null;
let _manualMode = false;

function initConfigureViewer() {
  console.log('[Corte] initConfigureViewer');
  configureViewer = { scale: 1, panX: 0, panY: 0, dragging: false, startX: 0, startY: 0 };
  document.addEventListener('mouseup', function() { if (configureViewer) configureViewer.dragging = false; });
}

function _findPanel(el) {
  let depth = 0;
  while (el && el !== document && el !== null && depth < 20) {
    if (el.getAttribute && el.getAttribute('data-sheet') !== null) {
      console.log('[Corte] _findPanel found panel at depth', depth, el.tagName, 'data-sheet=', el.getAttribute('data-sheet'));
      return el;
    }
    el = el.parentNode;
    depth++;
  }
  console.log('[Corte] _findPanel: no panel found (depth=' + depth + ')');
  return null;
}

function confViewerUpdate() {
  const el = document.getElementById('svg-conf-preview');
  if (el) {
    el.style.transform = 'translate(' + configureViewer.panX + 'px,' + configureViewer.panY + 'px) scale(' + configureViewer.scale + ')';
    el.style.transformOrigin = '0 0';
  }
}

function _confViewerSyncSlider(val) {
  var el = document.querySelector('.conf-zoom-slider');
  if (!el) return;
  var inp = el.querySelector('input');
  if (!inp) return;
  var setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
  setter.call(inp, String(val));
  inp.dispatchEvent(new Event('input', { bubbles: true }));
}

function confViewerReset() {
  if (!configureViewer) initConfigureViewer();
  configureViewer.scale = 1; configureViewer.panX = 0; configureViewer.panY = 0;
  confViewerUpdate();
  _confViewerSyncSlider(1);
}

function confViewerZoom(val) {
  if (!configureViewer) initConfigureViewer();
  configureViewer.scale = parseFloat(val);
  confViewerUpdate();
  _confViewerSyncSlider(parseFloat(val));
}

// ── Style injection for drag feedback ──────────────────────────────
(function injectDragStyles() {
  var style = document.createElement('style');
  style.textContent =
    '#svg-conf-preview[data-manual-mode="true"] g.drg-panel { cursor: move; }' +
    '#svg-conf-preview[data-manual-mode="true"] g.drg-panel:hover rect { stroke-width: 2 !important; stroke: #000 !important; }' +
    '#svg-conf-preview g.drg-panel.drg-active rect { stroke-width: 2.5 !important; stroke: #ff4444 !important; }' +
    '#svg-conf-preview g.drg-panel.drg-drag rect { stroke-width: 3 !important; stroke: #00aaff !important; }' +
    '.manual-active { border-bottom: 2px solid currentColor !important; }';
  document.head.appendChild(style);
  console.log('[Corte] drag styles injected');
})();

// ── Event listeners (delegated) — ÚNICO mousedown unificado ───────
document.addEventListener('mousedown', function(ev) {
  var preview = document.getElementById('svg-conf-preview');
  if (!preview || !preview.contains(ev.target)) return;

  // MODO TEXTO tem prioridade máxima
  if (isTextMode()) {
    // Ctrl+drag → pan (passa para o handler de pan abaixo)
    if (ev.ctrlKey) {
      if (!configureViewer) initConfigureViewer();
      configureViewer.dragging = true;
      configureViewer.startX = ev.clientX - configureViewer.panX;
      configureViewer.startY = ev.clientY - configureViewer.panY;
      preview.style.cursor = 'grabbing';
      return;
    }
    ev.preventDefault();
    ev.stopPropagation();
    var textEl = _findText(ev.target);
    if (textEl) {
      _selectText(textEl);
      var tid = textEl.getAttribute('data-text-id') || textEl._virtual_tid;
      var canDrag = textEl.getAttribute('data-text-id') !== null;
      if (canDrag) {
        var curX = parseFloat(textEl.getAttribute('x') || 0);
        var curY = parseFloat(textEl.getAttribute('y') || 0);
        _textDragState = {
          el: textEl,
          startMouseX: ev.clientX,
          startMouseY: ev.clientY,
          startX: curX,
          startY: curY,
          tid: textEl.getAttribute('data-pos-id') || textEl.getAttribute('data-text-id'),
          prop: textEl.getAttribute('data-text-prop'),
        };
      }
    } else {
      _deselectText();
    }
    return;
  }

  var panel = _findPanel(ev.target);

  // MODO MANUAL + Alt → rotacionar painel
  if (panel && ev.altKey && isManualMode()) {
    ev.preventDefault();
    ev.stopPropagation();
    console.log('[Corte] Panel rotate 90°, sheet=' + panel.getAttribute('data-sheet') + ' idx=' + panel.getAttribute('data-idx'));
    _sendPanelAction({
      action: 'rotate',
      sheet: parseInt(panel.getAttribute('data-sheet')),
      idx: parseInt(panel.getAttribute('data-idx')),
    });
    return;
  }

  // MODO MANUAL → drag de painel (sem modificadores)
  if (isManualMode() && panel && !ev.ctrlKey) {
    ev.preventDefault();
    ev.stopPropagation();
    console.log('[Corte] Panel drag START, sheet=' + panel.getAttribute('data-sheet') + ' idx=' + panel.getAttribute('data-idx'));
    panelDragStart(ev, panel);
    return;
  }

  // MODO NORMAL ou Ctrl+click → pan do viewer
  if (!configureViewer) initConfigureViewer();
  configureViewer.dragging = true;
  configureViewer.startX = ev.clientX - configureViewer.panX;
  configureViewer.startY = ev.clientY - configureViewer.panY;
  preview.style.cursor = 'grabbing';
});
document.addEventListener('mousemove', function(ev) {
  if (dragState) { panelDragMove(ev); return; }
  if (!configureViewer || !configureViewer.dragging) return;
  var preview = document.getElementById('svg-conf-preview');
  if (!preview) return;
  configureViewer.panX = ev.clientX - configureViewer.startX;
  configureViewer.panY = ev.clientY - configureViewer.startY;
  confViewerUpdate();
});
document.addEventListener('mouseup', function(ev) {
  if (dragState) { panelDragEnd(ev); return; }
  if (configureViewer) {
    configureViewer.dragging = false;
    var preview = document.getElementById('svg-conf-preview');
    if (preview) preview.style.cursor = 'grab';
  }
});
document.addEventListener('mouseleave', function(ev) {
  if (!dragState) return;
  var preview = document.getElementById('svg-conf-preview');
  if (preview && preview.contains(ev.target)) return;
  console.log('[Corte] mouseleave — cancelling drag');
  panelDragEnd(ev);
});
document.addEventListener('wheel', function(ev) {
  var preview = document.getElementById('svg-conf-preview');
  if (!preview || !preview.contains(ev.target)) return;
  if (!ev.ctrlKey) return;
  ev.preventDefault();
  if (!configureViewer) initConfigureViewer();
  const factor = ev.deltaY > 0 ? 0.9 : 1.1;
  const newScale = Math.max(0.1, Math.min(10, configureViewer.scale * factor));
  confViewerZoom(newScale);
}, { passive: false });

initConfigureViewer();

function isManualMode() { return _manualMode; }

function _getClientId() {
  if (window.__nicegui_client_id) return window.__nicegui_client_id;
  // NiceGUI 2.x injeta o client id como variável JS global via _nicegui
  if (window._nicegui && window._nicegui.client_id) return window._nicegui.client_id;
  // fallback: tenta extrair do cookie
  var m = document.cookie.match(/(?:^|;\s*)client_id=([^;]+)/);
  if (m) return decodeURIComponent(m[1]);
  return '';
}

function _sendPanelAction(data) {
  data.t = Date.now();
  data.clientId = _getClientId();
  // salva estado do viewer antes de re-render
  window._savedViewer = configureViewer ? {
    scale: configureViewer.scale,
    panX: configureViewer.panX,
    panY: configureViewer.panY
  } : null;
  console.log('[Corte] sendPanelAction', JSON.stringify(data));
  fetch('/api/panel-action', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data)
  }).catch(function(e) { console.error('[Corte] sendPanelAction fetch error', e); });
}

// ── Panel Drag & Drop ──────────────────────────────────────────────
function panelDragStart(ev, panel) {
  if (!configureViewer) initConfigureViewer();
  const ox = parseFloat(panel.getAttribute('data-ox') || 0);
  const oy = parseFloat(panel.getAttribute('data-oy') || 0);
  const scale = parseFloat(panel.getAttribute('data-scale') || 1);
  const width = parseFloat(panel.getAttribute('data-width') || 0);
  const height = parseFloat(panel.getAttribute('data-height') || 0);
  const sheetWidth = parseFloat(panel.getAttribute('data-sheet-width') || 0);
  const sheetHeight = parseFloat(panel.getAttribute('data-sheet-height') || 0);
  const transform = panel.getAttribute('transform');
  const tMatch = transform ? transform.match(/translate\(([^,]+),\s*([^)]+)\)/) : null;
  const currentTx = tMatch ? parseFloat(tMatch[1]) : 0;
  const currentTy = tMatch ? parseFloat(tMatch[2]) : 0;
  console.log('[Corte] DragStart attrs: ox='+ox+' oy='+oy+' scale='+scale+' w='+width+' h='+height+' tx='+currentTx+' ty='+currentTy+' sheetW='+sheetWidth+' sheetH='+sheetHeight);
  console.log('[Corte] DragStart calc: mmX='+((currentTx-ox)/scale)+' mmY='+((currentTy-oy)/scale));
  dragState = {
    sheet: parseInt(panel.getAttribute('data-sheet')),
    idx: parseInt(panel.getAttribute('data-idx')),
    element: panel,
    startX: ev.clientX,
    startY: ev.clientY,
    initialTx: currentTx,
    initialTy: currentTy,
    scale: scale,
    ox: ox,
    oy: oy,
    width: width,
    height: height,
    sheetWidth: sheetWidth,
    sheetHeight: sheetHeight,
  };
  panel.classList.add('drg-drag');
}

function panelDragMove(ev) {
  if (!dragState) return;
  ev.preventDefault();
  const svgEl = document.querySelector('#svg-conf-preview svg');
  if (!svgEl) return;
  const vb = svgEl.getAttribute('viewBox').split(' ').map(Number);
  const vbW = vb[2];
  const bcr = svgEl.getBoundingClientRect();
  const pxPerVbUnit = bcr.width / vbW;

  const dx = (ev.clientX - dragState.startX) / pxPerVbUnit;
  const dy = (ev.clientY - dragState.startY) / pxPerVbUnit;

  let newTx = dragState.initialTx + dx;
  let newTy = dragState.initialTy + dy;

  let mmX = (newTx - dragState.ox) / dragState.scale;
  let mmY = (newTy - dragState.oy) / dragState.scale;

  const w = dragState.width;
  const h = dragState.height;
  const sheetW = dragState.sheetWidth;
  const sheetH = dragState.sheetHeight;

  const SNAP_THRESHOLD = 4.0; // mm

  let targetsX = [0, sheetW, sheetW - w];
  let targetsY = [0, sheetH, sheetH - h];

  const allPanels = svgEl.querySelectorAll('g.drg-panel');
  allPanels.forEach(p => {
    if (p === dragState.element) return;
    if (parseInt(p.getAttribute('data-sheet')) !== dragState.sheet) return;
    const px = parseFloat(p.getAttribute('data-x') || 0);
    const py = parseFloat(p.getAttribute('data-y') || 0);
    const pw = parseFloat(p.getAttribute('data-width') || 0);
    const ph = parseFloat(p.getAttribute('data-height') || 0);

    // snap com KERF: espaço uniforme de corte entre peças
    const KERF = 3.0;
    targetsX.push(px, px + pw + KERF, px - w - KERF, px + pw / 2);
    targetsY.push(py, py + ph + KERF, py - h - KERF, py + ph / 2);
  });

  let bestDistX = SNAP_THRESHOLD + 1;
  let bestMmX = mmX;
  targetsX.forEach(tx => {
    const d1 = Math.abs(mmX - tx);
    if (d1 < bestDistX) { bestDistX = d1; bestMmX = tx; }
    const d2 = Math.abs((mmX + w) - tx);
    if (d2 < bestDistX) { bestDistX = d2; bestMmX = tx - w; }
    const d3 = Math.abs((mmX + w / 2) - tx);
    if (d3 < bestDistX) { bestDistX = d3; bestMmX = tx - w / 2; }
  });
  if (bestDistX <= SNAP_THRESHOLD) mmX = bestMmX;

  let bestDistY = SNAP_THRESHOLD + 1;
  let bestMmY = mmY;
  targetsY.forEach(ty => {
    const d1 = Math.abs(mmY - ty);
    if (d1 < bestDistY) { bestDistY = d1; bestMmY = ty; }
    const d2 = Math.abs((mmY + h) - ty);
    if (d2 < bestDistY) { bestDistY = d2; bestMmY = ty - h; }
    const d3 = Math.abs((mmY + h / 2) - ty);
    if (d3 < bestDistY) { bestDistY = d3; bestMmY = ty - h / 2; }
  });
  if (bestDistY <= SNAP_THRESHOLD) mmY = bestMmY;

  newTx = mmX * dragState.scale + dragState.ox;
  newTy = mmY * dragState.scale + dragState.oy;

  dragState.element.setAttribute('transform', 'translate(' + newTx + ', ' + newTy + ')');

  dragState.currentTx = newTx;
  dragState.currentTy = newTy;
}

function panelDragEnd(ev) {
  if (!dragState) return;
  dragState.element.classList.remove('drg-drag');
  dragState.element.classList.add('drg-active');
  setTimeout(function() { if (dragState && dragState.element) dragState.element.classList.remove('drg-active'); }, 1500);
  var tx = dragState.currentTx !== undefined ? dragState.currentTx : dragState.initialTx;
  var ty = dragState.currentTy !== undefined ? dragState.currentTy : dragState.initialTy;
  var mmX = (tx - dragState.ox) / dragState.scale;
  var mmY = (ty - dragState.oy) / dragState.scale;
  _sendPanelAction({
    action: 'drop',
    sheet: dragState.sheet,
    idx: dragState.idx,
    x: mmX,
    y: mmY
  });
  dragState = null;
}

// ── Text Mode ─────────────────────────────────────────────────────
let _textMode = false;
let _selectedText = null;
let _textDragState = null;

function isTextMode() { return _textMode; }

function _setTextMode(val) {
  _textMode = val;
  // update cursor on preview
  var preview = document.getElementById('svg-conf-preview');
  if (preview) preview.style.cursor = val ? 'crosshair' : 'grab';
  document.querySelectorAll('[data-text-id]').forEach(function(el) {
    el.style.cursor = val ? 'pointer' : 'default';
  });
}

function _selectText(el) {
  // deselect previous
  if (_selectedText && _selectedText !== el) {
    _selectedText.removeAttribute('data-text-selected');
    _selectedText.style.textDecoration = '';
  }
  _selectedText = el;
  if (el) {
    el.setAttribute('data-text-selected', '1');
    // para <text> normal sublinha; para <g> do carimbo a cor vem do CSS
    if (el.tagName && el.tagName.toLowerCase() === 'text') {
      el.style.textDecoration = 'underline';
    }
    var tid = el.getAttribute('data-text-id') || el._virtual_tid || '?';
    var prop = el.getAttribute('data-text-prop') || el._virtual_prop || '?';
    var fs = parseFloat(el.getAttribute('font-size') || el.style.fontSize || 3.5);
    console.log('[Texto] selecionado: id=' + tid + ' prop=' + prop + ' font-size=' + fs);
  }
}

function _deselectText() {
  if (_selectedText) {
    _selectedText.removeAttribute('data-text-selected');
    _selectedText.style.textDecoration = '';
    _selectedText = null;
  }
}

function _sendTextAction(data) {
  data.t = Date.now();
  data.clientId = _getClientId();
  console.log('[Texto] action', JSON.stringify(data));
  fetch('/api/text-action', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data)
  }).catch(function(e) { console.error('[Texto] fetch error', e); });
}

function _findText(el) {
  let depth = 0;
  while (el && depth < 15) {
    // texto com data-text-id direto
    if (el.tagName && el.tagName.toLowerCase() === 'text' &&
        el.getAttribute && el.getAttribute('data-text-id')) {
      return el;
    }
    // grupo do carimbo (drg-stamp) — qualquer texto filho representa stamp
    if (el.getAttribute && el.getAttribute('data-text-id') === 'stamp') {
      // retorna o el como proxy — pode ser o <g> ou um <text> filho
      // usamos o <g> mesmo, guardando virtual attrs
      el._virtual_tid = 'stamp';
      el._virtual_prop = 'font_size_stamp';
      return el;
    }
    // texto dentro de um painel (rótulo) — representa font_size_label
    if (el.tagName && el.tagName.toLowerCase() === 'text') {
      let parent = el.parentNode;
      while (parent && parent !== document) {
        if (parent.classList && parent.classList.contains('drg-panel')) {
          el._virtual_tid = 'label';
          el._virtual_prop = 'font_size_label';
          return el;
        }
        parent = parent.parentNode;
      }
    }
    el = el.parentNode;
    depth++;
  }
  return null;
}


document.addEventListener('mousemove', function(ev) {
  if (!_textDragState) return;
  ev.preventDefault();
  var svgEl = document.querySelector('#svg-conf-preview svg');
  if (!svgEl) return;
  var vb = svgEl.getAttribute('viewBox').split(' ').map(Number);
  var bcr = svgEl.getBoundingClientRect();
  var pxPerUnit = bcr.width / vb[2];
  var dx = (ev.clientX - _textDragState.startMouseX) / pxPerUnit;
  var dy = (ev.clientY - _textDragState.startMouseY) / pxPerUnit;
  // move element visually
  _textDragState.el.setAttribute('x', _textDragState.startX + dx);
  _textDragState.el.setAttribute('y', _textDragState.startY + dy);
  _textDragState.currentDx = dx;
  _textDragState.currentDy = dy;
});

document.addEventListener('mouseup', function(ev) {
  if (!_textDragState) return;
  var ds = _textDragState;
  var finalX = parseFloat(ds.el.getAttribute('x') || 0);
  var finalY = parseFloat(ds.el.getAttribute('y') || 0);
  ds.el.style.cursor = '';
  _textDragState = null;
  // clique simples (sem arrastar) = apenas seleção — não envia 'move'
  if (Math.abs(finalX - ds.startX) < 0.001 && Math.abs(finalY - ds.startY) < 0.001) return;
  _sendTextAction({
    action: 'move',
    tid: ds.tid,
    prop: ds.prop,
    x: finalX,
    y: finalY,
  });
});

// Scroll over preview in text mode — prevent page scroll, and resize font if text is selected
document.addEventListener('wheel', function(ev) {
  if (!isTextMode()) return;
  var preview = document.getElementById('svg-conf-preview');
  if (!preview || !preview.contains(ev.target)) return;
  if (ev.ctrlKey) return;
  ev.preventDefault();
  ev.stopPropagation();
  if (!_selectedText) return;
  var fs = parseFloat(_selectedText.getAttribute('font-size') ||
    (_selectedText.querySelector && _selectedText.querySelector('text') ?
      _selectedText.querySelector('text').getAttribute('font-size') : null) || 3.5);
  var delta = ev.deltaY > 0 ? -0.25 : 0.25;
  var newFs = Math.max(1.5, Math.round((fs + delta) * 4) / 4);  // 0.25 step, min 1.5
  var tid = _selectedText.getAttribute('data-text-id') || _selectedText._virtual_tid;
  window._lastSelectedTid = tid;
  if (tid) {
    document.querySelectorAll('[data-text-id="' + tid + '"]').forEach(function(el) {
      el.setAttribute('font-size', newFs);
    });
  } else {
    _selectedText.setAttribute('font-size', newFs);
  }
  _sendTextAction({
    action: 'resize',
    tid: tid,
    prop: _selectedText.getAttribute('data-text-prop') || _selectedText._virtual_prop,
    font_size: newFs,
  });
}, { capture: true, passive: false });

// Inject text mode styles
(function injectTextStyles() {
  var s = document.createElement('style');
  s.textContent =
    '#svg-conf-preview[data-text-mode="true"] text[data-text-id] { cursor: move !important; pointer-events: all !important; }' +
    '#svg-conf-preview[data-text-mode="true"] text[data-text-id]:hover { opacity: 0.6; }' +
    '#svg-conf-preview[data-text-mode="true"] g.drg-panel text { cursor: ns-resize !important; pointer-events: all !important; }' +
    '#svg-conf-preview[data-text-mode="true"] g.drg-panel text:hover { opacity: 0.6; }' +
    '#svg-conf-preview[data-text-mode="true"] g.drg-stamp { cursor: ns-resize !important; pointer-events: all !important; }' +
    '#svg-conf-preview[data-text-mode="true"] g.drg-stamp:hover text { opacity: 0.6; }' +
    '#svg-conf-preview text[data-text-selected="1"] { text-decoration: underline; fill: #1565c0 !important; }' +
    '#svg-conf-preview g[data-text-selected="1"] text { fill: #1565c0 !important; }' +
    '.text-mode-active { border-bottom: 2px solid currentColor !important; }';
  document.head.appendChild(s);
})();
"""


def _preview_svg_with_zoom(svg_content: str, manual_mode: bool = False, text_mode: bool = False) -> str:
    mode_attr = ' data-manual-mode="true"' if manual_mode else ''
    text_attr = ' data-text-mode="true"' if text_mode else ''
    return (
        f'<div id="svg-conf-preview" class="conf-svg-preview"'
        f'  style="transform-origin:0 0;cursor:grab;user-select:none;display:inline-block;border:2px solid #1976D2;box-shadow:0 2px 8px rgba(25,118,210,0.15)"{mode_attr}{text_attr}>'
        f'{svg_content}</div>'
    )


# Re-seleciona o texto previamente selecionado (data-text-id) após o preview ser
# re-renderizado. O re-render destrói o nó DOM selecionado, fazendo o scroll
# (resize de fonte) parar de funcionar após a 1ª alteração. Usa retry pois o novo
# DOM chega de forma assíncrona ao cliente.
_PREVIEW_RESELECT_JS = """if (window._lastSelectedTid) { (function retrySel(tid, tries) { var el = document.querySelector('[data-text-id="' + tid + '"]'); if (el && typeof _selectText === 'function') { _selectText(el); return; } if (tries > 0) { setTimeout(function() { retrySel(tid, tries - 1); }, 100); } })(window._lastSelectedTid, 20); }"""

def _tab_corte(plan_ref, style, p_ref, action_reg, cab_type_ref, on_cabinet_change=None, refresh_preview=None, preview_updaters=None, tab_handlers=None):
    from drawings.config import CutPlanStyle, COLOR_SCHEMES, PAGE_DIMENSIONS
    cabinet_opts = {"Satélite S-165": "sat", "Subwoofer Dual 10": "sub", "Sistema 2.1": "sistema"}
    color_pickers = []
    color_select_ref = [None]
    preview = [None]

    def _sync_colors():
        for pi, inp in enumerate(color_pickers):
            if pi < len(style.colors):
                style.colors[pi] = inp.value

    manual_mode = [False]
    text_mode = [False]

    def _update_preview():
        _sync_colors()
        ui.run_javascript("""
            window._savedViewer = configureViewer ? {scale: configureViewer.scale, panX: configureViewer.panX, panY: configureViewer.panY} : null;
            var el = document.getElementById('svg-conf-preview');
            if (el) el.style.visibility = 'hidden';
        """)
        svg = _render_cutplan_svg(plan_ref[0], "PREVIEW — PLANTA DE CORTE", style, interactive=manual_mode[0])
        if preview[0] is not None:
            preview[0].clear()
            with preview[0]:
                ui.html(_preview_svg_with_zoom(svg, manual_mode=manual_mode[0], text_mode=text_mode[0]))
            ui.run_javascript("""
                if (window._savedViewer) {
                    setTimeout(function() {
                        if (configureViewer) {
                            configureViewer.scale = window._savedViewer.scale;
                            configureViewer.panX  = window._savedViewer.panX;
                            configureViewer.panY  = window._savedViewer.panY;
                            confViewerUpdate();
                        }
                        window._savedViewer = null;
                        var el = document.getElementById('svg-conf-preview');
                        if (el) el.style.visibility = 'visible';
                    }, 50);
                } else {
                    var el = document.getElementById('svg-conf-preview');
                    if (el) el.style.visibility = 'visible';
                }
                if (window._lastSelectedTid) {
                    setTimeout(function() {
                        var el = document.querySelector('[data-text-id="' + window._lastSelectedTid + '"]');
                        if (el && typeof _selectText === 'function') _selectText(el);
                    }, 100);
                }
            """)
    if refresh_preview is not None:
        refresh_preview[0] = _update_preview
    if preview_updaters is not None:
        preview_updaters.append(_update_preview)

    def _check_overlap(plan, sheet_idx, moved_idx) -> bool:
        sheet = plan.sheets[sheet_idx]
        mp = sheet.panels[moved_idx]
        gap = 0.5
        for i, other in enumerate(sheet.panels):
            if i == moved_idx:
                continue
            if (mp.x < other.x + other.width + gap and
                mp.x + mp.width + gap > other.x and
                mp.y < other.y + other.height + gap and
                mp.y + mp.height + gap > other.y):
                return True
        return False

    def _on_panel_drop(data: str):
        if not data:
            return
        try:
            import json
            msg = json.loads(data)
            plan = plan_ref[0]
            sheet = plan.sheets[msg["sheet"]]
            panel = sheet.panels[msg["idx"]]
            sheet = plan.sheets[msg["sheet"]]
            panel = sheet.panels[msg["idx"]]
            if msg.get("action") == "rotate":
                cx = panel.x + panel.width / 2
                cy = panel.y + panel.height / 2
                panel.width, panel.height = panel.height, panel.width
                panel.x = cx - panel.width / 2
                panel.y = cy - panel.height / 2
                panel.rotated = not panel.rotated
                if _check_overlap(plan, msg["sheet"], msg["idx"]):
                    panel.width, panel.height = panel.height, panel.width
                    panel.x = cx - panel.width / 2
                    panel.y = cy - panel.height / 2
                    panel.rotated = not panel.rotated
                    ui.notify("Sobreposição ao rotacionar!", type="warning")
                else:
                    ui.notify("Painel rotacionado 90°", type="positive")
                _update_preview()
                return

            if msg.get("action") != "drop":
                return
            new_x = float(msg.get("x", panel.x))
            new_y = float(msg.get("y", panel.y))
            old_x, old_y = panel.x, panel.y
            panel.x, panel.y = new_x, new_y
            if _check_overlap(plan, msg["sheet"], msg["idx"]):
                panel.x, panel.y = old_x, old_y
                ui.notify("Sobreposição detectada! Posição revertida.", type="warning")
            _update_preview()
        except Exception:
            pass

    def _on_color_scheme(scheme: str):
        style.set_color_scheme(scheme)
        for pi, inp in enumerate(color_pickers):
            if pi < len(style.colors):
                inp.value = style.colors[pi]
        _update_preview()

    def _reset_defaults():
        defaults = CutPlanStyle()
        for k in CutPlanStyle.__dataclass_fields__:
            setattr(style, k, getattr(defaults, k))
        color_select_ref[0].value = style.color_scheme
        for pi, inp in enumerate(color_pickers):
            if pi < len(defaults.colors):
                inp.value = defaults.colors[pi]
        _update_preview()

    def _save_to_profile():
        _sync_colors()
        p = p_ref[0]
        p.cutplan_style = CutPlanStyle(**asdict(style))
        p.cutplan_layout[cab_type_ref[0]] = plan_to_layout(plan_ref[0])
        name = _get_active_profile_name()
        log.info("[SAVE Corte] profile=%s, cutplan_layout keys=%s", name, list(p.cutplan_layout.keys()))
        save_profile(p, profile_path(name))
        ui.notify("Estilo e layout salvos no perfil!", type="positive")
    def _load_from_profile():
        p = p_ref[0]
        for k in CutPlanStyle.__dataclass_fields__:
            setattr(style, k, getattr(p.cutplan_style, k))
        color_select_ref[0].value = style.color_scheme
        for pi, inp in enumerate(color_pickers):
            if pi < len(p.cutplan_style.colors):
                inp.value = p.cutplan_style.colors[pi]
        if on_cabinet_change is not None:
            on_cabinet_change()
        _update_preview()
        ui.notify("Estilo e layout carregados do perfil!", type="info")

    def _export_svg():
        _sync_colors()
        ct = cab_type_ref[0]
        out = OUTPUT_DIR / "exportado" / f"{ct}_planta_de_corte_configurada.svg"
        out.parent.mkdir(parents=True, exist_ok=True)
        svg = _render_cutplan_svg(plan_ref[0], f"EXPORTADO — PLANTA DE CORTE | {_get_title_prefix(ct)}", style)
        out.write_text(svg, encoding="utf-8")
        ui.notify("SVG exportado", type="positive")

    def _export_png():
        _sync_colors()
        ct = cab_type_ref[0]
        out = OUTPUT_DIR / "exportado" / f"{ct}_planta_de_corte_configurada.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        plan_to_png(plan_ref[0], str(out), f"EXPORTADO — PLANTA DE CORTE | {_get_title_prefix(ct)}")
        ui.notify("PNG exportado", type="positive")

    def _export_pdf():
        _sync_colors()
        ct = cab_type_ref[0]
        out = OUTPUT_DIR / "exportado" / f"{ct}_planta_de_corte_configurada.pdf"
        out.parent.mkdir(parents=True, exist_ok=True)
        plan_to_pdf_visual(plan_ref[0], str(out), f"EXPORTADO — PLANTA DE CORTE | {_get_title_prefix(ct)}")
        ui.notify("PDF exportado", type="positive")

    _cfg_dialog = [None]
    # Referências aos inputs de fonte para sincronização bidirecional
    _font_inputs: dict[str, object] = {}

    def _sync_font_inputs():
        """Atualiza os inputs do CONFIG com os valores atuais do estilo."""
        mapping = {
            "font_size_title": "font_size_title",
            "font_size_label": "font_size_label",
            "font_size_header": "font_size_header",
            "font_size_stamp": "font_size_stamp",
        }
        for key, prop in mapping.items():
            inp = _font_inputs.get(key)
            if inp is not None:
                try:
                    inp.value = str(getattr(style, prop))
                except Exception:
                    pass

    def _open_config():
        nonlocal color_pickers, color_select_ref
        color_pickers = []
        color_select_ref = [None]
        d = ui.dialog()
        _cfg_dialog[0] = d
        with d, ui.card().props("flat bordered").classes("min-w-[400px] max-h-[80vh] overflow-y-auto"):
            with ui.column().classes("w-full gap-4"):
                with ui.expansion("Interativo", icon="touch_app", value=True, group="config").classes("w-full"):
                    ui.label("Ative com o botão MANUAL na barra superior.").classes("text-xs text-gray-400")

                    def _auto_optimize():
                        from cut_plan.optimizer import CutPlan, CutSheet, PlacedRect
                        plan = plan_ref[0]
                        sheet_dims = [(s.sheet_width, s.sheet_height) for s in plan.sheets]
                        all_panels = [p for s in plan.sheets for p in s.panels]
                        rects = [PlacedRect(p.width, p.height, p.label, p.part_name) for p in all_panels]
                        plan = CutPlan.optimize(rects, sheet_dims, plan.cabinet_name)
                        plan_ref[0] = plan
                        _update_preview()
                        ui.notify("Re-otimizado!", type="positive")

                    ui.button("Auto-otimizar", on_click=_auto_optimize,
                              icon="auto_fix_high").props("color=secondary").classes("w-full q-mt-sm")
                    ui.label("Arraste os painéis para reposicionar manualmente.").classes("text-xs text-gray-400")

                with ui.expansion("Fontes", icon="font_download", group="config").classes("w-full"):
                    inp_title = ui.input("Título", value=str(style.font_size_title)).props("outlined dense type=number step=0.25") \
                        .on("blur", lambda e: (setattr(style, "font_size_title", float(e.value)), _update_preview()))
                    _font_inputs["font_size_title"] = inp_title

                    inp_label = ui.input("Rótulo", value=str(style.font_size_label)).props("outlined dense type=number step=0.25") \
                        .on("blur", lambda e: (setattr(style, "font_size_label", float(e.value)), _update_preview()))
                    _font_inputs["font_size_label"] = inp_label

                    inp_header = ui.input("Cabeçalho", value=str(style.font_size_header)).props("outlined dense type=number step=0.25") \
                        .on("blur", lambda e: (setattr(style, "font_size_header", float(e.value)), _update_preview()))
                    _font_inputs["font_size_header"] = inp_header

                    inp_stamp = ui.input("Legenda", value=str(style.font_size_stamp)).props("outlined dense type=number step=0.25") \
                        .on("blur", lambda e: (setattr(style, "font_size_stamp", float(e.value)), _update_preview()))
                    _font_inputs["font_size_stamp"] = inp_stamp

                with ui.expansion("Layout", icon="grid_view", group="config").classes("w-full"):
                    ui.input("Espaçamento", value=str(style.sheet_spacing)).props("outlined dense type=number step=1") \
                        .on("blur", lambda e: (setattr(style, "sheet_spacing", float(e.value)), _update_preview()))
                    ui.input("Margem", value=str(style.margin)).props("outlined dense type=number step=1") \
                        .on("blur", lambda e: (setattr(style, "margin", float(e.value)), _update_preview()))
                    ui.input("Opacidade", value=str(style.fill_opacity)).props("outlined dense type=number step=0.05 min=0 max=1") \
                        .on("blur", lambda e: (setattr(style, "fill_opacity", float(e.value)), _update_preview()))
                    ui.input("Traço", value=str(style.stroke_width)).props("outlined dense type=number step=0.1 min=0.1") \
                        .on("blur", lambda e: (setattr(style, "stroke_width", float(e.value)), _update_preview()))
                    ui.checkbox("Mostrar rótulos", value=style.show_labels) \
                        .on("change", lambda e: (setattr(style, "show_labels", e.value), _update_preview()))

                with ui.expansion("Cores", icon="palette", group="config").classes("w-full"):
                    color_select_ref[0] = ui.select(list(COLOR_SCHEMES.keys()), value=style.color_scheme,
                                                    on_change=lambda e: _on_color_scheme(e.value),
                                                    label="Esquema").props("outlined").classes("w-full")
                    with ui.column().classes("gap-1 q-mt-sm"):
                        for pi in range(min(10, len(style.colors))):
                            with ui.row().classes("items-center gap-2 w-full"):
                                ui.label(f"C{pi+1}").classes("text-xs w-[20px] text-gray-400")
                                inp = ui.color_picker(value=style.colors[pi]) \
                                    .on("change", lambda e, idx=pi: (
                                        style.colors.__setitem__(idx, e.value) if idx < len(style.colors) else None,
                                        _update_preview()
                                    )).props("flat dense").classes("flex-1")
                                color_pickers.append(inp)

                with ui.expansion("Resetar", icon="restart_alt", group="config").classes("w-full"):
                    ui.label("Restaura todas as configurações para os valores padrão.").classes("text-xs text-gray-400 q-mb-sm")
                    ui.button("Restaurar Padrão", on_click=_reset_defaults,
                              icon="restart_alt").props("color=negative").classes("w-full")

        d.open()
    def _restore_defaults_save():
        _reset_defaults()
        p = p_ref[0]
        p.cutplan_layout.pop(cab_type_ref[0], None)
        if on_cabinet_change is not None:
            on_cabinet_change()
        _save_to_profile()
        _update_preview()

    action_reg["config"] = _open_config
    action_reg["preview"] = _update_preview
    action_reg["perfil"] = _save_to_profile
    action_reg["reset"] = _reset_defaults
    action_reg["svg"] = _export_svg
    action_reg["png"] = _export_png
    action_reg["pdf"] = _export_pdf
    action_reg["load"] = _load_from_profile
    action_reg["restore_profile"] = _load_from_profile
    action_reg["restore_defaults"] = _restore_defaults_save

    def _toggle_mode():
        manual_mode[0] = not manual_mode[0]
        if manual_mode[0]:
            text_mode[0] = False
            ui.run_javascript("_setTextMode(false); var tb = document.querySelector('.text-mode-btn'); if(tb) tb.classList.remove('text-mode-active');")
        val = "true" if manual_mode[0] else "false"
        ui.run_javascript(f"_manualMode = {val}; document.querySelector('.manual-btn').classList.toggle('manual-active');")
        _update_preview()
    action_reg["manual"] = _toggle_mode

    def _on_text_action(data: str):
        if not data:
            return
        try:
            import json
            msg = json.loads(data)
            tid = msg.get("tid", "")
            action = msg.get("action", "")
            prop = msg.get("prop", "")
            overrides = style.text_overrides
            if tid not in overrides:
                overrides[tid] = {}
            if action == "resize" and prop:
                new_fs = float(msg.get("font_size", getattr(style, prop, 7)))
                overrides[tid]["font_size"] = new_fs
                if hasattr(style, prop):
                    setattr(style, prop, new_fs)
                _sync_font_inputs()
                ui.notify(f"Fonte '{tid}': {new_fs:.2f}pt", type="positive", timeout=1500)
                _update_preview()
            elif action == "move":
                if "x" in msg and "y" in msg:
                    overrides[tid]["x"] = float(msg.get("x", 0))
                    overrides[tid]["y"] = float(msg.get("y", 0))
                else:
                    overrides[tid]["dx"] = overrides[tid].get("dx", 0) + float(msg.get("dx", 0))
                    overrides[tid]["dy"] = overrides[tid].get("dy", 0) + float(msg.get("dy", 0))
                ui.notify(f"Texto '{tid}' movido", type="positive", timeout=1500)
                _update_preview()
        except Exception as e:
            log.error("[text-action] handler erro: %s", e, exc_info=True)
    if tab_handlers is not None:
        tab_handlers["Corte"] = _on_text_action

    def _toggle_text_mode():
        text_mode[0] = not text_mode[0]
        if text_mode[0]:
            manual_mode[0] = False
            ui.run_javascript("_manualMode = false; var mb = document.querySelector('.manual-btn'); if(mb) mb.classList.remove('manual-active');")
        val = "true" if text_mode[0] else "false"
        ui.run_javascript(f"_setTextMode({val}); var tb = document.querySelector('.text-mode-btn'); if(tb) tb.classList.toggle('text-mode-active');")
        _update_preview()
    action_reg["texto"] = _toggle_text_mode

    with ui.column().classes("w-full flex-1 gap-0"):
        # Registra handler para este client via endpoint HTTP
        client_id = ui.context.client.id
        _panel_action_handlers[client_id] = _on_panel_drop
        _text_action_handlers[client_id] = _on_text_action
        # Injeta o client_id no JS para que fetch possa identificar a sessão
        ui.add_body_html(f'<script>window.__nicegui_client_id = "{client_id}";</script>')

        # Timer que processa as filas no loop correto do NiceGUI.
        # A fila de texto é compartilhada entre todas as abas (mesmo client_id);
        # cada aba só pode consumi-la quando for a aba ativa — caso contrário o
        # primeiro timer registrado (Corte) roubaria as ações das demais abas.
        def _process_queue():
            for item in _panel_action_queue.pop(client_id, []):
                _on_panel_drop(item)
            if _text_action_handlers.get(client_id) is not _on_text_action:
                return
            for item in _text_action_queue.pop(client_id, []):
                _on_text_action(item)

        ui.timer(0.1, _process_queue)

        sz = PAGE_DIMENSIONS.get(style.page_size, (420, 297))
        with ui.row().classes("w-full items-center justify-between"):
            ui.label(f"Preview Corte • {sz[0]}×{sz[1]} mm").classes("text-xs text-gray-400")
            ui.label("Ctrl+scroll=zoom").classes("text-xs text-gray-400 italic")
        with ui.card().props("flat bordered no-padding").classes("w-full flex-1 overflow-auto").style("min-height: 500px"):
            preview[0] = ui.column()

    _update_preview()


def _tab_vistas(style, p_ref, action_reg, cab_type_ref, preview_updaters=None, tab_handlers=None):
    from drawings.config import OrthoStyle, FONT_CHOICES, PAGE_DIMENSIONS
    from exporters.svg import svg_from_ortho, write_svg
    from drawings.orthographic import generate_satellite_orthographic, generate_subwoofer_orthographic
    preview = [None]
    text_mode = [False]

    def _gen_ortho():
        p = get_profile()
        if cab_type_ref[0] == "sub":
            sub_specs = build_subwoofer_spec(p)
            return generate_subwoofer_orthographic(sub_specs)
        elif cab_type_ref[0] == "cen":
            from config.profile import build_center_spec
            from drawings.orthographic import generate_center_orthographic
            spec = build_center_spec(p)
            return generate_center_orthographic(spec, p.center_driver)
        elif cab_type_ref[0] == "atm":
            from config.profile import build_atmos_spec
            spec = build_atmos_spec(p)
            return generate_satellite_orthographic(spec, p.satellite_driver)
        else:
            specs = build_satellite_spec(p)
            return generate_satellite_orthographic(specs, p.satellite_driver)

    def _update_preview():
        p = get_profile()
        ct = cab_type_ref[0]
        prefix = (
            f"SUBWOOFER DUAL 10\" — {p.subwoofer_driver}" if ct == "sub"
            else f"CANAL CENTRAL C-100 — {p.center_driver}" if ct == "cen"
            else f"ATMOS A-100 — {p.satellite_driver}" if ct == "atm"
            else f"SATÉLITE S-165 — {p.satellite_driver}"
        )
        views = _gen_ortho()
        svg = svg_from_ortho(views, f"PREVIEW — VISTAS ORTOGRÁFICAS | {prefix}", style=style)
        if preview[0] is not None:
            ui.run_javascript("window._savedViewer = configureViewer ? {scale: configureViewer.scale, panX: configureViewer.panX, panY: configureViewer.panY} : null; var el = document.getElementById('svg-conf-preview'); if(el) el.style.visibility='hidden';")
            preview[0].clear()
            with preview[0]:
                ui.html(_preview_svg_with_zoom(svg, text_mode=text_mode[0]))
            ui.run_javascript("""
                if (window._savedViewer) {
                    setTimeout(function() {
                        if (configureViewer) { configureViewer.scale = window._savedViewer.scale; configureViewer.panX = window._savedViewer.panX; configureViewer.panY = window._savedViewer.panY; confViewerUpdate(); }
                        window._savedViewer = null;
                        var el = document.getElementById('svg-conf-preview'); if(el) el.style.visibility='visible';
                    }, 50);
                } else { var el = document.getElementById('svg-conf-preview'); if(el) el.style.visibility='visible'; }
            """ + _PREVIEW_RESELECT_JS)

    def _on_text_action_vistas(data: str):
        if not data:
            return
        try:
            import json
            msg = json.loads(data)
            tid = msg.get("tid", "")
            action = msg.get("action", "")
            prop = msg.get("prop", "")
            overrides = style.text_overrides
            if tid not in overrides:
                overrides[tid] = {}
            if action == "resize":
                new_fs = float(msg.get("font_size", 7))
                overrides[tid]["font_size"] = new_fs
                if prop and hasattr(style, prop):
                    setattr(style, prop, new_fs)
                ui.notify(f"Fonte '{tid}': {new_fs:.2f}pt", type="positive", timeout=1500)
                _update_preview()
            elif action == "move":
                if "x" in msg and "y" in msg:
                    overrides[tid]["x"] = float(msg.get("x", 0))
                    overrides[tid]["y"] = float(msg.get("y", 0))
                else:
                    overrides[tid]["dx"] = overrides[tid].get("dx", 0) + float(msg.get("dx", 0))
                    overrides[tid]["dy"] = overrides[tid].get("dy", 0) + float(msg.get("dy", 0))
                ui.notify(f"Texto '{tid}' movido", type="positive", timeout=1500)
                _update_preview()
        except Exception as e:
            log.error("[text-vistas] erro: %s", e, exc_info=True)
    if tab_handlers is not None:
        tab_handlers["Vistas"] = _on_text_action_vistas

    def _toggle_text_mode_vistas():
        text_mode[0] = not text_mode[0]
        val = "true" if text_mode[0] else "false"
        ui.run_javascript(f"_setTextMode({val}); var tb = document.querySelector('.text-mode-btn'); if(tb) tb.classList.toggle('text-mode-active');")
        _update_preview()
    action_reg["texto"] = _toggle_text_mode_vistas

    def _save():
        _persist_style(p_ref[0], style, "ortho_style", "Vistas")

    def _export_svg():
        ct = cab_type_ref[0]
        views = _gen_ortho()
        svg = svg_from_ortho(views, f"EXPORTADO — VISTAS ORTOGRÁFICAS | {_get_title_prefix(ct)}", style=style)
        _write_export(svg, "svg", OUTPUT_DIR / "exportado" / f"{ct}_vistas_ortograficas_configurada.svg", "SVG")

    def _export_png():
        ct = cab_type_ref[0]
        views = _gen_ortho()
        svg = svg_from_ortho(views, f"EXPORTADO — VISTAS ORTOGRÁFICAS | {_get_title_prefix(ct)}", style=style)
        _write_export(svg, "png", OUTPUT_DIR / "exportado" / f"{ct}_vistas_ortograficas_configurada.png", "PNG")

    def _export_pdf():
        ct = cab_type_ref[0]
        views = _gen_ortho()
        svg = svg_from_ortho(views, f"EXPORTADO — VISTAS ORTOGRÁFICAS | {_get_title_prefix(ct)}", style=style)
        _write_export(svg, "pdf", OUTPUT_DIR / "exportado" / f"{ct}_vistas_ortograficas_configurada.pdf", "PDF", fit_page=(297, 210))

    _cfg_dialog = [None]

    def _open_config():
        d = ui.dialog()
        _cfg_dialog[0] = d
        with d, ui.card().props("flat bordered").classes("min-w-[400px] max-h-[80vh] overflow-y-auto"):
            with ui.column().classes("w-full gap-4"):
                with ui.expansion("Margem e Espaçamento", icon="space_bar", group="config").classes("w-full"):
                    ui.input("Margem", value=str(style.margin)).props("outlined dense type=number step=1") \
                        .on("blur", lambda e: setattr(style, "margin", float(e.value)) or _update_preview())
                    ui.input("Espaçamento", value=str(style.spacing)).props("outlined dense type=number step=1") \
                        .on("blur", lambda e: setattr(style, "spacing", float(e.value)) or _update_preview())
                with ui.expansion("Aparência", icon="palette", group="config").classes("w-full"):
                    ui.select(FONT_CHOICES, value=style.font_family,
                              on_change=lambda e: setattr(style, "font_family", e.value) or _update_preview(),
                              label="Fonte").props("outlined").classes("w-full")
                    ui.color_picker(value=style.dimension_color) \
                        .on("change", lambda e: setattr(style, "dimension_color", e.value) or _update_preview()) \
                        .props("flat dense").classes("w-full")
                    ui.checkbox("Mostrar cotas", value=style.show_dimensions) \
                        .on("change", lambda e: setattr(style, "show_dimensions", e.value) or _update_preview())
                    ui.checkbox("Mostrar eixos", value=style.show_centerlines) \
                        .on("change", lambda e: setattr(style, "show_centerlines", e.value) or _update_preview())
                    ui.checkbox("Mostrar notas", value=style.show_notes) \
                        .on("change", lambda e: setattr(style, "show_notes", e.value) or _update_preview())
                with ui.expansion("Texto (data-text-id)", icon="text_fields", group="config").classes("w-full"):
                    ov = style.text_overrides
                    def _text_config(tid, prop_name, label, default_fs):
                        with ui.card().props("flat bordered dense").classes("w-full q-pa-xs q-mb-xs"):
                            ui.label(label).classes("text-xs font-bold")
                            cur_fs = getattr(style, prop_name, default_fs)
                            def _on_fs(e, _tid=tid, _prop=prop_name):
                                val = float(e.value)
                                if hasattr(style, _prop):
                                    setattr(style, _prop, val)
                                if _tid not in ov:
                                    ov[_tid] = {}
                                ov[_tid]["font_size"] = val
                                _update_preview()
                            ui.input("Tamanho (pt)", value=str(cur_fs)).props("outlined dense type=number step=0.5 min=2 max=48") \
                                .on("blur", _on_fs)
                    _text_config("title", "font_size_title", "Título Principal", 6)
                    _text_config("view_label", "font_size_view_label", "Labels de Vistas", 9)
                    _text_config("info", "font_size_info", "Informações / Notas (Preto)", 7)
                    _text_config("dimension", "font_size_dim", "Cotas / Valores (Vermelho)", 9)
        d.open()

    def _reset_defaults():
        defaults = OrthoStyle()
        for k in OrthoStyle.__dataclass_fields__:
            setattr(style, k, getattr(defaults, k))
        _update_preview()

    def _load_from_profile():
        p = p_ref[0]
        for k in OrthoStyle.__dataclass_fields__:
            setattr(style, k, getattr(p.ortho_style, k))
        _update_preview()
        ui.notify("Estilo carregado do perfil!", type="info")

    def _restore_defaults_save():
        _reset_defaults()
        _save()

    action_reg["config"] = _open_config
    action_reg["preview"] = _update_preview
    action_reg["perfil"] = _save
    action_reg["reset"] = _reset_defaults
    action_reg["svg"] = _export_svg
    action_reg["png"] = _export_png
    action_reg["pdf"] = _export_pdf
    action_reg["restore_profile"] = _load_from_profile
    action_reg["restore_defaults"] = _restore_defaults_save
    if preview_updaters is not None:
        preview_updaters.append(_update_preview)

    # registra handler de texto
    client_id = ui.context.client.id
    _text_action_handlers[client_id] = _on_text_action_vistas

    def _process_queue_vistas():
        if _text_action_handlers.get(client_id) is not _on_text_action_vistas:
            return
        for item in _text_action_queue.pop(client_id, []):
            _on_text_action_vistas(item)
    ui.timer(0.1, _process_queue_vistas)

    with ui.column().classes("w-full flex-1 gap-3"):
        with ui.card().props("flat bordered no-padding").classes("w-full flex-1 overflow-auto").style("min-height: 500px"):
            preview[0] = ui.column()

    _update_preview()


def _tab_cortes(style, p_ref, action_reg, cab_type_ref, preview_updaters=None, tab_handlers=None):
    from drawings.config import SectionStyle, FONT_CHOICES, PAGE_DIMENSIONS
    from exporters.svg import svg_from_section
    from drawings.sections import generate_satellite_sections, generate_subwoofer_sections
    preview = [None]
    text_mode = [False]

    def _gen_sections():
        p = get_profile()
        if cab_type_ref[0] == "sub":
            sub_specs = build_subwoofer_spec(p)
            return generate_subwoofer_sections(sub_specs, p.subwoofer_driver)
        elif cab_type_ref[0] == "cen":
            from config.profile import build_center_spec
            from drawings.sections import generate_center_sections
            spec = build_center_spec(p)
            return generate_center_sections(spec, p.center_driver)
        elif cab_type_ref[0] == "atm":
            from config.profile import build_atmos_spec
            spec = build_atmos_spec(p)
            return generate_satellite_sections(spec, p.satellite_driver)
        else:
            specs = build_satellite_spec(p)
            return generate_satellite_sections(specs, p.satellite_driver)

    def _update_preview():
        p = get_profile()
        ct = cab_type_ref[0]
        prefix = (
            f"SUBWOOFER DUAL 10\" — {p.subwoofer_driver}" if ct == "sub"
            else f"CANAL CENTRAL C-100 — {p.center_driver}" if ct == "cen"
            else f"ATMOS A-100 — {p.satellite_driver}" if ct == "atm"
            else f"SATÉLITE S-165 — {p.satellite_driver}"
        )
        sections = _gen_sections()
        svg = svg_from_section(sections, f"PREVIEW — CORTES | {prefix}", style=style)
        if preview[0] is not None:
            preview[0].clear()
            with preview[0]:
                ui.html(_preview_svg_with_zoom(svg, text_mode=text_mode[0]))
            ui.run_javascript(_PREVIEW_RESELECT_JS)

    def _save():
        _persist_style(p_ref[0], style, "section_style", "Cortes")

    def _export_svg():
        ct = cab_type_ref[0]
        sections = _gen_sections()
        svg = svg_from_section(sections, f"EXPORTADO — CORTES | {_get_title_prefix(ct)}", style=style)
        _write_export(svg, "svg", OUTPUT_DIR / "exportado" / f"{ct}_cortes_configurados.svg", "SVG")

    def _export_png():
        ct = cab_type_ref[0]
        sections = _gen_sections()
        svg = svg_from_section(sections, f"EXPORTADO — CORTES | {_get_title_prefix(ct)}", style=style)
        _write_export(svg, "png", OUTPUT_DIR / "exportado" / f"{ct}_cortes_configurados.png", "PNG")

    def _export_pdf():
        ct = cab_type_ref[0]
        sections = _gen_sections()
        svg = svg_from_section(sections, f"EXPORTADO — CORTES | {_get_title_prefix(ct)}", style=style)
        _write_export(svg, "pdf", OUTPUT_DIR / "exportado" / f"{ct}_cortes_configurados.pdf", "PDF", fit_page=(297, 210))

    _cfg_dialog = [None]

    def _open_config():
        d = ui.dialog()
        _cfg_dialog[0] = d
        with d, ui.card().props("flat bordered").classes("min-w-[400px] max-h-[80vh] overflow-y-auto"):
            with ui.column().classes("w-full gap-4"):
                with ui.expansion("Margem e Espaçamento", icon="space_bar", group="config").classes("w-full"):
                    ui.label("Margem e Espaçamento").classes("text-base font-bold q-mb-sm")
                    ui.input("Margem", value=str(style.margin)).props("outlined dense type=number step=1") \
                        .on("blur", lambda e: setattr(style, "margin", float(e.value)) or _update_preview())
                    ui.input("Espaçamento", value=str(style.spacing)).props("outlined dense type=number step=1") \
                        .on("blur", lambda e: setattr(style, "spacing", float(e.value)) or _update_preview())
                    ui.input("Colunas", value=str(style.columns)).props("outlined dense type=number step=1 min=1 max=4") \
                        .on("blur", lambda e: setattr(style, "columns", int(e.value)) or _update_preview())
                    ui.input("Largura min.", value=str(style.min_width)).props("outlined dense type=number step=5") \
                        .on("blur", lambda e: setattr(style, "min_width", float(e.value)) or _update_preview())

                with ui.expansion("Aparência", icon="palette", group="config").classes("w-full"):
                    ui.label("Aparência").classes("text-base font-bold q-mb-sm")
                    ui.select(FONT_CHOICES, value=style.font_family,
                              on_change=lambda e: setattr(style, "font_family", e.value) or _update_preview(),
                              label="Fonte").props("outlined").classes("w-full")
                    ui.color_picker(value=style.dimension_color) \
                        .on("change", lambda e: setattr(style, "dimension_color", e.value) or _update_preview()) \
                        .props("flat dense").classes("w-full")
                with ui.expansion("Texto (data-text-id)", icon="text_fields", group="config").classes("w-full"):
                    ov = style.text_overrides
                    def _fs_input(tid, label, default_fs):
                        cur = ov.get(tid, {}).get("font_size", default_fs)
                        def _on_change(e, _tid=tid, _default=default_fs):
                            if _tid not in ov:
                                ov[_tid] = {}
                            ov[_tid]["font_size"] = float(e.value)
                            _update_preview()
                        ui.input(label, value=str(cur)).props("outlined dense type=number step=0.5 min=2 max=48") \
                            .on("blur", _on_change)
                    _fs_input("title", "Título (pt)", 6)
                    _fs_input("section_label_A-A", "Label Corte A-A (pt)", 9)
                    _fs_input("section_label_B-B", "Label Corte B-B (pt)", 9)

        d.open()
    def _reset_defaults():
        defaults = SectionStyle()
        for k in SectionStyle.__dataclass_fields__:
            setattr(style, k, getattr(defaults, k))
        _update_preview()

    def _load_from_profile():
        p = p_ref[0]
        for k in OrthoStyle.__dataclass_fields__:
            setattr(style, k, getattr(p.brace_style, k))
        _update_preview()
        ui.notify("Estilo carregado do perfil!", type="info")

    def _restore_defaults_save():
        _reset_defaults()
        _save()

    action_reg["config"] = _open_config
    action_reg["preview"] = _update_preview
    action_reg["perfil"] = _save
    action_reg["reset"] = _reset_defaults
    action_reg["svg"] = _export_svg
    action_reg["png"] = _export_png
    action_reg["pdf"] = _export_pdf
    action_reg["restore_profile"] = _load_from_profile
    action_reg["restore_defaults"] = _restore_defaults_save
    if preview_updaters is not None:
        preview_updaters.append(_update_preview)

    def _on_text_action_cortes(data: str):
        if not data:
            return
        try:
            import json
            msg = json.loads(data)
            tid = msg.get("tid", "")
            action = msg.get("action", "")
            prop = msg.get("prop", "")
            overrides = style.text_overrides
            if tid not in overrides:
                overrides[tid] = {}
            if action == "resize":
                new_fs = float(msg.get("font_size", 7))
                overrides[tid]["font_size"] = new_fs
                if prop and hasattr(style, prop):
                    setattr(style, prop, new_fs)
                _update_preview()
            elif action == "move":
                if "x" in msg and "y" in msg:
                    overrides[tid]["x"] = float(msg.get("x", 0))
                    overrides[tid]["y"] = float(msg.get("y", 0))
                else:
                    overrides[tid]["dx"] = overrides[tid].get("dx", 0) + float(msg.get("dx", 0))
                    overrides[tid]["dy"] = overrides[tid].get("dy", 0) + float(msg.get("dy", 0))
                _update_preview()
        except Exception as e:
            log.error("[text-cortes] erro: %s", e, exc_info=True)
    if tab_handlers is not None:
        tab_handlers["Cortes"] = _on_text_action_cortes

    def _toggle_text_mode_cortes():
        text_mode[0] = not text_mode[0]
        val = "true" if text_mode[0] else "false"
        ui.run_javascript(f"_setTextMode({val}); var tb = document.querySelector('.text-mode-btn'); if(tb) tb.classList.toggle('text-mode-active');")
        _update_preview()
    action_reg["texto"] = _toggle_text_mode_cortes

    client_id = ui.context.client.id
    _text_action_handlers[client_id] = _on_text_action_cortes

    def _process_queue_cortes():
        if _text_action_handlers.get(client_id) is not _on_text_action_cortes:
            return
        for item in _text_action_queue.pop(client_id, []):
            _on_text_action_cortes(item)
    ui.timer(0.1, _process_queue_cortes)

    with ui.column().classes("w-full flex-1 gap-3"):
        ui.label("Preview Cortes").classes("text-xs text-gray-400")
        with ui.card().props("flat bordered").classes("w-full flex-1 overflow-auto").style("min-height: 500px"):
            preview[0] = ui.column()

    _update_preview()


def _tab_explodida(style, p_ref, action_reg, cab_type_ref, preview_updaters=None, tab_handlers=None):
    from drawings.config import ExplodedStyle, FONT_CHOICES, PAGE_DIMENSIONS
    from exporters.svg import svg_from_exploded
    from drawings.exploded import generate_satellite_exploded, generate_subwoofer_exploded
    preview = [None]
    text_mode = [False]

    def _gen_exploded():
        p = get_profile()
        if cab_type_ref[0] == "sub":
            sub_specs = build_subwoofer_spec(p)
            return generate_subwoofer_exploded(sub_specs)
        elif cab_type_ref[0] == "cen":
            from config.profile import build_center_spec
            from drawings.exploded import generate_center_exploded
            spec = build_center_spec(p)
            return generate_center_exploded(spec)
        elif cab_type_ref[0] == "atm":
            from config.profile import build_atmos_spec
            spec = build_atmos_spec(p)
            return generate_satellite_exploded(spec)
        else:
            specs = build_satellite_spec(p)
            return generate_satellite_exploded(specs)

    def _update_preview():
        p = get_profile()
        ct = cab_type_ref[0]
        prefix = (
            f"SUBWOOFER DUAL 10\" — {p.subwoofer_driver}" if ct == "sub"
            else f"CANAL CENTRAL C-100 — {p.center_driver}" if ct == "cen"
            else f"ATMOS A-100 — {p.satellite_driver}" if ct == "atm"
            else f"SATÉLITE S-165 — {p.satellite_driver}"
        )
        ev = _gen_exploded()
        svg = svg_from_exploded(ev, f"PREVIEW — VISTA EXPLODIDA | {prefix}", style=style)
        if preview[0] is not None:
            preview[0].clear()
            with preview[0]:
                ui.html(_preview_svg_with_zoom(svg, text_mode=text_mode[0]))
            ui.run_javascript(_PREVIEW_RESELECT_JS)

    def _save():
        _persist_style(p_ref[0], style, "exploded_style", "Explodida")

    def _export_svg():
        ct = cab_type_ref[0]
        ev = _gen_exploded()
        svg = svg_from_exploded(ev, f"EXPORTADO — VISTA EXPLODIDA | {_get_title_prefix(ct)}", style=style)
        _write_export(svg, "svg", OUTPUT_DIR / "exportado" / f"{ct}_vista_explodida_configurada.svg", "SVG")

    def _export_png():
        ct = cab_type_ref[0]
        ev = _gen_exploded()
        svg = svg_from_exploded(ev, f"EXPORTADO — VISTA EXPLODIDA | {_get_title_prefix(ct)}", style=style)
        _write_export(svg, "png", OUTPUT_DIR / "exportado" / f"{ct}_vista_explodida_configurada.png", "PNG")

    def _export_pdf():
        ct = cab_type_ref[0]
        ev = _gen_exploded()
        svg = svg_from_exploded(ev, f"EXPORTADO — VISTA EXPLODIDA | {_get_title_prefix(ct)}", style=style)
        _write_export(svg, "pdf", OUTPUT_DIR / "exportado" / f"{ct}_vista_explodida_configurada.pdf", "PDF", fit_page=(297, 210))

    _cfg_dialog = [None]

    def _open_config():
        d = ui.dialog()
        _cfg_dialog[0] = d
        with d, ui.card().props("flat bordered").classes("min-w-[400px] max-h-[80vh] overflow-y-auto"):
            with ui.column().classes("w-full gap-4"):
                with ui.expansion("Margem e Balões", icon="space_bar", group="config").classes("w-full"):
                    ui.label("Margem e Balões").classes("text-base font-bold q-mb-sm")
                    ui.input("Margem", value=str(style.margin)).props("outlined dense type=number step=1") \
                        .on("blur", lambda e: setattr(style, "margin", float(e.value)) or _update_preview())
                    ui.input("Raio balão", value=str(style.balloon_radius)).props("outlined dense type=number step=0.5") \
                        .on("blur", lambda e: setattr(style, "balloon_radius", float(e.value)) or _update_preview())

                with ui.expansion("Aparência", icon="palette", group="config").classes("w-full"):
                    ui.label("Aparência").classes("text-base font-bold q-mb-sm")
                    ui.select(FONT_CHOICES, value=style.font_family,
                              on_change=lambda e: setattr(style, "font_family", e.value) or _update_preview(),
                              label="Fonte").props("outlined").classes("w-full")
                    ui.color_picker(value=style.balloon_fill) \
                        .on("change", lambda e: setattr(style, "balloon_fill", e.value) or _update_preview()) \
                        .props("flat dense").classes("w-full")
                with ui.expansion("Texto (data-text-id)", icon="text_fields", group="config").classes("w-full"):
                    ov = style.text_overrides
                    def _fs_input(tid, label, default_fs):
                        cur = ov.get(tid, {}).get("font_size", default_fs)
                        def _on_change(e, _tid=tid, _default=default_fs):
                            if _tid not in ov:
                                ov[_tid] = {}
                            ov[_tid]["font_size"] = float(e.value)
                            _update_preview()
                        ui.input(label, value=str(cur)).props("outlined dense type=number step=0.5 min=2 max=48") \
                            .on("blur", _on_change)
                    _fs_input("title", "Título (pt)", 6)

        d.open()
    def _reset_defaults():
        defaults = ExplodedStyle()
        for k in ExplodedStyle.__dataclass_fields__:
            setattr(style, k, getattr(defaults, k))
        _update_preview()

    def _load_from_profile():
        p = p_ref[0]
        for k in ExplodedStyle.__dataclass_fields__:
            setattr(style, k, getattr(p.exploded_style, k))
        _update_preview()
        ui.notify("Estilo carregado do perfil!", type="info")

    def _restore_defaults_save():
        _reset_defaults()
        _save()

    action_reg["config"] = _open_config
    action_reg["preview"] = _update_preview
    action_reg["perfil"] = _save
    action_reg["reset"] = _reset_defaults
    action_reg["svg"] = _export_svg
    action_reg["png"] = _export_png
    action_reg["pdf"] = _export_pdf
    action_reg["restore_profile"] = _load_from_profile
    action_reg["restore_defaults"] = _restore_defaults_save
    if preview_updaters is not None:
        preview_updaters.append(_update_preview)

    def _on_text_action_explodida(data: str):
        if not data:
            return
        try:
            import json
            msg = json.loads(data)
            tid = msg.get("tid", "")
            action = msg.get("action", "")
            prop = msg.get("prop", "")
            overrides = style.text_overrides
            if tid not in overrides:
                overrides[tid] = {}
            if action == "resize":
                new_fs = float(msg.get("font_size", 7))
                overrides[tid]["font_size"] = new_fs
                if prop and hasattr(style, prop):
                    setattr(style, prop, new_fs)
                _update_preview()
            elif action == "move":
                if "x" in msg and "y" in msg:
                    overrides[tid]["x"] = float(msg.get("x", 0))
                    overrides[tid]["y"] = float(msg.get("y", 0))
                else:
                    overrides[tid]["dx"] = overrides[tid].get("dx", 0) + float(msg.get("dx", 0))
                    overrides[tid]["dy"] = overrides[tid].get("dy", 0) + float(msg.get("dy", 0))
                _update_preview()
        except Exception as e:
            log.error("[text-explodida] erro: %s", e, exc_info=True)
    if tab_handlers is not None:
        tab_handlers["Explodida"] = _on_text_action_explodida

    def _toggle_text_mode_explodida():
        text_mode[0] = not text_mode[0]
        val = "true" if text_mode[0] else "false"
        ui.run_javascript(f"_setTextMode({val}); var tb = document.querySelector('.text-mode-btn'); if(tb) tb.classList.toggle('text-mode-active');")
        _update_preview()
    action_reg["texto"] = _toggle_text_mode_explodida

    client_id = ui.context.client.id
    _text_action_handlers[client_id] = _on_text_action_explodida

    def _process_queue_explodida():
        if _text_action_handlers.get(client_id) is not _on_text_action_explodida:
            return
        for item in _text_action_queue.pop(client_id, []):
            _on_text_action_explodida(item)
    ui.timer(0.1, _process_queue_explodida)

    with ui.column().classes("w-full flex-1 gap-3"):
        ui.label("Preview Vista Explodida").classes("text-xs text-gray-400")
        with ui.card().props("flat bordered no-padding").classes("w-full flex-1 overflow-auto").style("min-height: 500px"):
            preview[0] = ui.column()

    _update_preview()


def _tab_frontal(style, p_ref, action_reg, cab_type_ref, preview_updaters=None, tab_handlers=None):
    from drawings.config import OrthoStyle, FONT_CHOICES, PAGE_DIMENSIONS
    from exporters.svg import svg_from_ortho
    from drawings.front_panel import generate_satellite_front_panel, generate_subwoofer_front_panel, generate_center_front_panel
    from drawings.orthographic import OrthoView
    from config.profile import build_center_spec, build_atmos_spec
    preview = [None]
    text_mode = [False]

    def _gen_view():
        p = get_profile()
        if cab_type_ref[0] == "sub":
            spec = build_subwoofer_spec(p)
            view = generate_subwoofer_front_panel(spec)
        elif cab_type_ref[0] == "cen":
            spec = build_center_spec(p)
            view = generate_center_front_panel(spec, p.center_driver)
        elif cab_type_ref[0] == "atm":
            spec = build_atmos_spec(p)
            view = generate_satellite_front_panel(spec, p.satellite_driver)
        else:
            spec = build_satellite_spec(p)
            view = generate_satellite_front_panel(spec, p.satellite_driver)
        return {"front": view}

    def _update_preview():
        p = get_profile()
        ct = cab_type_ref[0]
        prefix = (
            f"SUBWOOFER DUAL 10\" — {p.subwoofer_driver}" if ct == "sub"
            else f"CANAL CENTRAL C-100 — {p.center_driver}" if ct == "cen"
            else f"ATMOS A-100 — {p.satellite_driver}" if ct == "atm"
            else f"SATÉLITE S-165 — {p.satellite_driver}"
        )
        views = _gen_view()
        svg = svg_from_ortho(views, f"PREVIEW — PAINEL FRONTAL | {prefix}", style=style)
        if preview[0] is not None:
            ui.run_javascript("window._savedViewer = configureViewer ? {scale: configureViewer.scale, panX: configureViewer.panX, panY: configureViewer.panY} : null; var el = document.getElementById('svg-conf-preview'); if(el) el.style.visibility='hidden';")
            preview[0].clear()
            with preview[0]:
                ui.html(_preview_svg_with_zoom(svg, text_mode=text_mode[0]))
            ui.run_javascript("""
                if (window._savedViewer) {
                    setTimeout(function() {
                        if (configureViewer) { configureViewer.scale = window._savedViewer.scale; configureViewer.panX = window._savedViewer.panX; configureViewer.panY = window._savedViewer.panY; confViewerUpdate(); }
                        window._savedViewer = null;
                        var el = document.getElementById('svg-conf-preview'); if(el) el.style.visibility='visible';
                    }, 50);
                } else { var el = document.getElementById('svg-conf-preview'); if(el) el.style.visibility='visible'; }
            """ + _PREVIEW_RESELECT_JS)

    def _on_text_action(data: str):
        if not data:
            return
        try:
            import json
            msg = json.loads(data)
            tid = msg.get("tid", "")
            action = msg.get("action", "")
            prop = msg.get("prop", "")
            overrides = style.text_overrides
            if tid not in overrides:
                overrides[tid] = {}
            if action == "resize":
                new_fs = float(msg.get("font_size", 7))
                overrides[tid]["font_size"] = new_fs
                if prop and hasattr(style, prop):
                    setattr(style, prop, new_fs)
                _update_preview()
            elif action == "move":
                if "x" in msg and "y" in msg:
                    overrides[tid]["x"] = float(msg.get("x", 0))
                    overrides[tid]["y"] = float(msg.get("y", 0))
                else:
                    overrides[tid]["dx"] = overrides[tid].get("dx", 0) + float(msg.get("dx", 0))
                    overrides[tid]["dy"] = overrides[tid].get("dy", 0) + float(msg.get("dy", 0))
                _update_preview()
        except Exception as e:
            log.error("[text-frontal] erro: %s", e, exc_info=True)
    if tab_handlers is not None:
        tab_handlers["Frontal"] = _on_text_action

    def _toggle_text_mode():
        text_mode[0] = not text_mode[0]
        val = "true" if text_mode[0] else "false"
        ui.run_javascript(f"_setTextMode({val}); var tb = document.querySelector('.text-mode-btn'); if(tb) tb.classList.toggle('text-mode-active');")
        _update_preview()
    action_reg["texto"] = _toggle_text_mode

    def _save():
        _persist_style(p_ref[0], style, "frontal_style", "Frontal")

    def _export_svg():
        ct = cab_type_ref[0]
        views = _gen_view()
        svg = svg_from_ortho(views, f"EXPORTADO — PAINEL FRONTAL | {_get_title_prefix(ct)}", style=style)
        _write_export(svg, "svg", OUTPUT_DIR / "exportado" / f"{ct}_painel_frontal_configurado.svg", "SVG")
    def _export_png():
        ct = cab_type_ref[0]
        views = _gen_view()
        svg = svg_from_ortho(views, f"EXPORTADO — PAINEL FRONTAL | {_get_title_prefix(ct)}", style=style)
        _write_export(svg, "png", OUTPUT_DIR / "exportado" / f"{ct}_painel_frontal_configurado.png", "PNG")
    def _export_pdf():
        ct = cab_type_ref[0]
        views = _gen_view()
        svg = svg_from_ortho(views, f"EXPORTADO — PAINEL FRONTAL | {_get_title_prefix(ct)}", style=style)
        _write_export(svg, "pdf", OUTPUT_DIR / "exportado" / f"{ct}_painel_frontal_configurado.pdf", "PDF", fit_page=(297, 210))

    _cfg_dialog = [None]
    def _open_config():
        d = ui.dialog()
        _cfg_dialog[0] = d
        with d, ui.card().props("flat bordered").classes("min-w-[400px] max-h-[80vh] overflow-y-auto"):
            with ui.column().classes("w-full gap-4"):
                with ui.expansion("Margem e Espaçamento", icon="space_bar", group="config").classes("w-full"):
                    ui.input("Margem", value=str(style.margin)).props("outlined dense type=number step=1") \
                        .on("blur", lambda e: setattr(style, "margin", float(e.value)) or _update_preview())
                with ui.expansion("Texto", icon="text_fields", group="config").classes("w-full"):
                    ov = style.text_overrides
                    def _text_config(tid, prop_name, label, default_fs):
                        cur_fs = getattr(style, prop_name, default_fs)
                        def _on_fs(e, _tid=tid, _prop=prop_name):
                            val = float(e.value)
                            if hasattr(style, _prop):
                                setattr(style, _prop, val)
                            if _tid not in ov:
                                ov[_tid] = {}
                            ov[_tid]["font_size"] = val
                            _update_preview()
                        ui.input(label, value=str(cur_fs)).props("outlined dense type=number step=0.5 min=2 max=48") \
                            .on("blur", _on_fs)
                    _text_config("title", "font_size_title", "Título Principal", 6)
                    _text_config("view_label", "font_size_view_label", "Labels", 9)
                    _text_config("info", "font_size_info", "Informações (Preto)", 7)
                    _text_config("dimension", "font_size_dim", "Cotas (Vermelho)", 9)
        d.open()

    def _reset_defaults():
        defaults = OrthoStyle()
        for k in OrthoStyle.__dataclass_fields__:
            setattr(style, k, getattr(defaults, k))
        _update_preview()

    def _load_from_profile():
        p = p_ref[0]
        for k in OrthoStyle.__dataclass_fields__:
            setattr(style, k, getattr(p.ortho_style, k))
        _update_preview()
        ui.notify("Estilo carregado do perfil!", type="info")

    def _restore_defaults_save():
        _reset_defaults()
        _save()

    action_reg["config"] = _open_config
    action_reg["preview"] = _update_preview
    action_reg["perfil"] = _save
    action_reg["reset"] = _reset_defaults
    action_reg["svg"] = _export_svg
    action_reg["png"] = _export_png
    action_reg["pdf"] = _export_pdf
    action_reg["restore_profile"] = _load_from_profile
    action_reg["restore_defaults"] = _restore_defaults_save
    if preview_updaters is not None:
        preview_updaters.append(_update_preview)

    client_id = ui.context.client.id
    _text_action_handlers[client_id] = _on_text_action
    def _process_queue():
        if _text_action_handlers.get(client_id) is not _on_text_action:
            return
        for item in _text_action_queue.pop(client_id, []):
            _on_text_action(item)
    ui.timer(0.1, _process_queue)

    with ui.column().classes("w-full flex-1 gap-3"):
        with ui.card().props("flat bordered no-padding").classes("w-full flex-1 overflow-auto").style("min-height: 500px"):
            preview[0] = ui.column()

    _update_preview()


def _tab_travamento(style, p_ref, action_reg, cab_type_ref, preview_updaters=None, tab_handlers=None):
    from drawings.config import OrthoStyle, FONT_CHOICES, PAGE_DIMENSIONS
    from exporters.svg import svg_from_ortho
    from drawings.brace_detail import generate_satellite_brace, generate_subwoofer_brace
    from drawings.orthographic import OrthoView
    preview = [None]
    text_mode = [False]

    def _gen_view():
        p = get_profile()
        if cab_type_ref[0] == "sub":
            spec = build_subwoofer_spec(p)
            view = generate_subwoofer_brace(spec)
        elif cab_type_ref[0] in ("cen", "atm"):
            view = OrthoView("Sem travessa estrutural", 400, 200)
            view.text(200, 100, "Esta topologia / tipo de caixa não possui travessa estrutural.", text_anchor="middle", font_size=10, fill="#666")
        else:
            spec = build_satellite_spec(p)
            view = generate_satellite_brace(spec)
        return {"front": view}

    def _update_preview():
        p = get_profile()
        ct = cab_type_ref[0]
        prefix = (
            f"SUBWOOFER DUAL 10\" — {p.subwoofer_driver}" if ct == "sub"
            else f"CANAL CENTRAL C-100 — {p.center_driver}" if ct == "cen"
            else f"ATMOS A-100 — {p.satellite_driver}" if ct == "atm"
            else f"SATÉLITE S-165 — {p.satellite_driver}"
        )
        views = _gen_view()
        svg = svg_from_ortho(views, f"PREVIEW — TRAVAMENTO ESTRUTURAL | {prefix}", style=style)
        if preview[0] is not None:
            ui.run_javascript("window._savedViewer = configureViewer ? {scale: configureViewer.scale, panX: configureViewer.panX, panY: configureViewer.panY} : null; var el = document.getElementById('svg-conf-preview'); if(el) el.style.visibility='hidden';")
            preview[0].clear()
            with preview[0]:
                ui.html(_preview_svg_with_zoom(svg, text_mode=text_mode[0]))
            ui.run_javascript("""
                if (window._savedViewer) {
                    setTimeout(function() {
                        if (configureViewer) { configureViewer.scale = window._savedViewer.scale; configureViewer.panX = window._savedViewer.panX; configureViewer.panY = window._savedViewer.panY; confViewerUpdate(); }
                        window._savedViewer = null;
                        var el = document.getElementById('svg-conf-preview'); if(el) el.style.visibility='visible';
                    }, 50);
                } else { var el = document.getElementById('svg-conf-preview'); if(el) el.style.visibility='visible'; }
            """ + _PREVIEW_RESELECT_JS)

    def _on_text_action(data: str):
        if not data:
            return
        try:
            import json
            msg = json.loads(data)
            tid = msg.get("tid", "")
            action = msg.get("action", "")
            prop = msg.get("prop", "")
            overrides = style.text_overrides
            if tid not in overrides:
                overrides[tid] = {}
            if action == "resize":
                new_fs = float(msg.get("font_size", 7))
                overrides[tid]["font_size"] = new_fs
                if prop and hasattr(style, prop):
                    setattr(style, prop, new_fs)
                _update_preview()
            elif action == "move":
                if "x" in msg and "y" in msg:
                    overrides[tid]["x"] = float(msg.get("x", 0))
                    overrides[tid]["y"] = float(msg.get("y", 0))
                else:
                    overrides[tid]["dx"] = overrides[tid].get("dx", 0) + float(msg.get("dx", 0))
                    overrides[tid]["dy"] = overrides[tid].get("dy", 0) + float(msg.get("dy", 0))
                _update_preview()
        except Exception as e:
            log.error("[text-travamento] erro: %s", e, exc_info=True)
    if tab_handlers is not None:
        tab_handlers["Travamento"] = _on_text_action

    def _toggle_text_mode():
        text_mode[0] = not text_mode[0]
        val = "true" if text_mode[0] else "false"
        ui.run_javascript(f"_setTextMode({val}); var tb = document.querySelector('.text-mode-btn'); if(tb) tb.classList.toggle('text-mode-active');")
        _update_preview()
    action_reg["texto"] = _toggle_text_mode

    def _save():
        _persist_style(p_ref[0], style, "brace_style", "Travamento")

    def _export_svg():
        ct = cab_type_ref[0]
        views = _gen_view()
        svg = svg_from_ortho(views, f"EXPORTADO — TRAVAMENTO ESTRUTURAL | {_get_title_prefix(ct)}", style=style)
        _write_export(svg, "svg", OUTPUT_DIR / "exportado" / f"{ct}_travamento_configurado.svg", "SVG")
    def _export_png():
        ct = cab_type_ref[0]
        views = _gen_view()
        svg = svg_from_ortho(views, f"EXPORTADO — TRAVAMENTO ESTRUTURAL | {_get_title_prefix(ct)}", style=style)
        _write_export(svg, "png", OUTPUT_DIR / "exportado" / f"{ct}_travamento_configurado.png", "PNG")
    def _export_pdf():
        ct = cab_type_ref[0]
        views = _gen_view()
        svg = svg_from_ortho(views, f"EXPORTADO — TRAVAMENTO ESTRUTURAL | {_get_title_prefix(ct)}", style=style)
        _write_export(svg, "pdf", OUTPUT_DIR / "exportado" / f"{ct}_travamento_configurado.pdf", "PDF", fit_page=(297, 210))

    _cfg_dialog = [None]
    def _open_config():
        d = ui.dialog()
        _cfg_dialog[0] = d
        with d, ui.card().props("flat bordered").classes("min-w-[400px] max-h-[80vh] overflow-y-auto"):
            with ui.column().classes("w-full gap-4"):
                with ui.expansion("Margem e Espaçamento", icon="space_bar", group="config").classes("w-full"):
                    ui.input("Margem", value=str(style.margin)).props("outlined dense type=number step=1") \
                        .on("blur", lambda e: setattr(style, "margin", float(e.value)) or _update_preview())
                with ui.expansion("Texto", icon="text_fields", group="config").classes("w-full"):
                    ov = style.text_overrides
                    def _text_config(tid, prop_name, label, default_fs):
                        cur_fs = getattr(style, prop_name, default_fs)
                        def _on_fs(e, _tid=tid, _prop=prop_name):
                            val = float(e.value)
                            if hasattr(style, _prop):
                                setattr(style, _prop, val)
                            if _tid not in ov:
                                ov[_tid] = {}
                            ov[_tid]["font_size"] = val
                            _update_preview()
                        ui.input(label, value=str(cur_fs)).props("outlined dense type=number step=0.5 min=2 max=48") \
                            .on("blur", _on_fs)
                    _text_config("title", "font_size_title", "Título Principal", 6)
                    _text_config("view_label", "font_size_view_label", "Labels", 9)
                    _text_config("info", "font_size_info", "Informações (Preto)", 7)
                    _text_config("dimension", "font_size_dim", "Cotas (Vermelho)", 9)
        d.open()

    def _reset_defaults():
        defaults = OrthoStyle()
        for k in OrthoStyle.__dataclass_fields__:
            setattr(style, k, getattr(defaults, k))
        _update_preview()

    def _load_from_profile():
        p = p_ref[0]
        for k in OrthoStyle.__dataclass_fields__:
            setattr(style, k, getattr(p.ortho_style, k))
        _update_preview()
        ui.notify("Estilo carregado do perfil!", type="info")

    def _restore_defaults_save():
        _reset_defaults()
        _save()

    action_reg["config"] = _open_config
    action_reg["preview"] = _update_preview
    action_reg["perfil"] = _save
    action_reg["reset"] = _reset_defaults
    action_reg["svg"] = _export_svg
    action_reg["png"] = _export_png
    action_reg["pdf"] = _export_pdf
    action_reg["restore_profile"] = _load_from_profile
    action_reg["restore_defaults"] = _restore_defaults_save
    if preview_updaters is not None:
        preview_updaters.append(_update_preview)

    client_id = ui.context.client.id
    _text_action_handlers[client_id] = _on_text_action
    def _process_queue():
        if _text_action_handlers.get(client_id) is not _on_text_action:
            return
        for item in _text_action_queue.pop(client_id, []):
            _on_text_action(item)
    ui.timer(0.1, _process_queue)

    with ui.column().classes("w-full flex-1 gap-3"):
        with ui.card().props("flat bordered no-padding").classes("w-full flex-1 overflow-auto").style("min-height: 500px"):
            preview[0] = ui.column()

    _update_preview()


@ui.page("/configure")
def configure_page():
    from nicegui import app
    ui.dark_mode().bind_value(app.storage.user, 'dark_mode')
    ui.add_head_html(f"<script>{CONFIGURE_PREVIEW_JS}</script>", shared=False)
    ui.add_head_html("""<style>
      .status-select .q-field__control { min-height: 0 !important; height: 24px !important; padding: 0 4px !important; }
      .status-select .q-field__native { min-height: 0 !important; padding: 0 !important; }
      .status-select .q-field__marginal { height: 24px !important; min-height: 24px !important; }
      .status-card { min-height: 58px !important; display: flex; align-items: center; padding-top: 16px !important; }
      .status-card.status-card-data { padding-top: 20px !important; }
      .status-card .q-card__section { display: flex; align-items: center; justify-content: center; }
      [data-text-id] { cursor: pointer; }
      [data-text-id]:hover { opacity: 0.8; }
    </style>""", shared=False)
    _header("AuroraCAD — Ajustar Desenho")
    from dataclasses import asdict
    from drawings.config import (
        CutPlanStyle, OrthoStyle, SectionStyle, ExplodedStyle,
        COLOR_SCHEMES, PAGE_DIMENSIONS,
    )
    from cut_plan.optimizer import optimize, plan_to_png, plan_to_pdf_visual, plan_to_layout, apply_layout
    from models.satellite import SatelliteCabinet
    from models.subwoofer import SubwooferCabinet
    from config.profile import save_profile, profile_path
    from config.system_topology import list_topologies, get_topology, topology_choices
    from config.builders import resolve_topology
    import os

    p = get_profile()
    cutplan_style = CutPlanStyle(**asdict(p.cutplan_style))
    ortho_style = OrthoStyle(**asdict(p.ortho_style))
    section_style = SectionStyle(**asdict(p.section_style))
    exploded_style = ExplodedStyle(**asdict(p.exploded_style))
    frontal_style = OrthoStyle(**asdict(p.frontal_style))
    brace_style = OrthoStyle(**asdict(p.brace_style))

    plan = None
    plan_ref = [None]
    p_ref = [p]

    def _build_cab_labels() -> dict[str, str]:
        """Opções do combobox 'Tipo' conforme a topologia ativa do perfil."""
        from config.system_topology import get_topology
        topo = get_topology((get_profile().topology or "2.1") or "2.1")
        present = {pos.cab_type for pos in topo.positions}
        labels: dict[str, str] = {}
        if "satellite" in present:
            labels["sat"] = "Satélite S-165"
        if "subwoofer" in present:
            labels["sub"] = "Subwoofer Dual 10"
        if "center" in present:
            labels["cen"] = "Canal Central C-100"
        if "atmos" in present:
            labels["atm"] = "Atmos A-100"
        if len(present) >= 2:
            labels["sistema"] = "Sistema Inteiro"
        return labels

    cab_labels = _build_cab_labels()
    cabinet_label = [cab_labels.get("sat", "Satélite S-165")]
    cab_type_ref = ["sat"]
    cab_select_ref = [None]
    _status_labels = {}
    _preview_updaters = []
    _live_vol_lbl = [None]
    _live_weight_lbl = [None]
    _live_cost_lbl = [None]

    def _update_live_stats():
        try:
            if _live_vol_lbl[0] is None:
                return
            from config.system_topology import get_topology
            from config.profile import (
                build_satellite_spec, build_subwoofer_spec,
                build_center_spec, build_atmos_spec,
            )
            from models.satellite import SatelliteCabinet
            from models.subwoofer import SubwooferCabinet
            from models.center import CenterCabinet
            from models.atmos import AtmosCabinet

            p_curr = p_ref[0]
            topo = get_topology((p_curr.topology or "2.1") or "2.1")
            counts: dict[str, int] = {}
            for pos in topo.positions:
                counts[pos.cab_type] = counts.get(pos.cab_type, 0) + pos.qty

            v = w = area = 0.0
            if counts.get("satellite"):
                sat = SatelliteCabinet(spec=build_satellite_spec(p_curr), name=p_curr.satellite_name, code=p_curr.satellite_code)
                v += sat.internal_volume_liters * counts["satellite"]
                w += sat.estimate_weight_kg() * counts["satellite"]
                area += sat.total_mdf_area_m2 * counts["satellite"]
            if counts.get("subwoofer"):
                sub = SubwooferCabinet(spec=build_subwoofer_spec(p_curr), name=p_curr.subwoofer_name, code=p_curr.subwoofer_code)
                v += sub.chamber_volume_liters * 2 * counts["subwoofer"]
                w += sub.estimate_weight_kg() * counts["subwoofer"]
                area += sub.total_mdf_area_m2 * counts["subwoofer"]
            if counts.get("center"):
                cen = CenterCabinet(spec=build_center_spec(p_curr), name=p_curr.center_name, code=p_curr.center_code)
                v += cen.internal_volume_liters * counts["center"]
                w += cen.estimate_weight_kg() * counts["center"]
                area += cen.total_mdf_area_m2 * counts["center"]
            if counts.get("atmos"):
                atm = AtmosCabinet(spec=build_atmos_spec(p_curr), name=p_curr.atmos_name, code=p_curr.atmos_code)
                v += atm.internal_volume_liters * counts["atmos"]
                w += atm.estimate_weight_kg() * counts["atmos"]
                area += atm.total_mdf_area_m2 * counts["atmos"]
            cost = area * 180.0 + 800.0
            _live_vol_lbl[0].set_text(f"Volume Total: {v:.1f} L")
            _live_weight_lbl[0].set_text(f"Peso Total: {w:.1f} kg")
            _live_cost_lbl[0].set_text(f"Custo Est.: R$ {cost:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
        except Exception:
            pass

    def _update_status_bar():
        p = plan_ref[0]
        cab = cabinet_label[0]
        fmt = cutplan_style.page_size
        if p and p.sheets:
            n = p.sheet_count
            u = f"{p.utilization:.1%}"
        else:
            n = 0
            u = "—"
        for k, v in _status_labels.items():
            if k == "cab":
                v.set_text(cab)
            elif k == "fmt":
                v.set_text(fmt)
            elif k == "sheets":
                v.set_text(str(n))
            elif k == "util":
                v.set_text(u)

    def _gen_plan(cab_type: str):
        nonlocal plan
        p = get_profile()
        p_ref[0] = p
        cabinet_label[0] = cab_labels.get(cab_type, cab_type)
        if cab_type == "sat":
            specs = build_satellite_spec(p)
            cab = SatelliteCabinet(spec=specs, name=p.satellite_name, code=p.satellite_code)
            plan = optimize(cab)
        elif cab_type == "sub":
            specs = build_subwoofer_spec(p)
            cab = SubwooferCabinet(spec=specs, name=p.subwoofer_name, code=p.subwoofer_code)
            plan = optimize(cab)
        elif cab_type == "cen":
            from models.center import CenterCabinet
            from config.profile import build_center_spec
            specs = build_center_spec(p)
            cab = CenterCabinet(spec=specs, name=p.center_name, code=p.center_code)
            plan = optimize(cab)
        elif cab_type == "atm":
            from models.atmos import AtmosCabinet
            from config.profile import build_atmos_spec
            specs = build_atmos_spec(p)
            cab = AtmosCabinet(spec=specs, name=p.atmos_name, code=p.atmos_code)
            plan = optimize(cab)
        else:
            from models.center import CenterCabinet
            from config.system_topology import get_topology
            topo = get_topology((p.topology or "2.1") or "2.1")
            present = {pos.cab_type for pos in topo.positions}
            sat1 = SatelliteCabinet(spec=build_satellite_spec(p), name=p.satellite_name, code=p.satellite_code)
            sat2 = SatelliteCabinet(spec=build_satellite_spec(p), name=p.satellite_name, code=p.satellite_code)
            cabs = [sat1, sat2]
            if "subwoofer" in present:
                cabs.append(SubwooferCabinet(spec=build_subwoofer_spec(p), name=p.subwoofer_name, code=p.subwoofer_code))
            if "center" in present:
                from config.profile import build_center_spec
                cabs.append(CenterCabinet(spec=build_center_spec(p), name=p.center_name, code=p.center_code))
            if "atmos" in present:
                from models.atmos import AtmosCabinet
                from config.profile import build_atmos_spec
                cabs.append(AtmosCabinet(spec=build_atmos_spec(p), name=p.atmos_name, code=p.atmos_code))
            plan = optimize(cabs)
        apply_layout(plan, p.cutplan_layout.get(cab_type))
        plan_ref[0] = plan
        _update_status_bar()
        _update_live_stats()

    _gen_plan("sat")

    actions = {"Corte": {}, "Vistas": {}, "Cortes": {}, "Explodida": {}, "Frontal": {}, "Travamento": {}}
    current_tab = ["Corte"]

    def _call(name):
        fn = actions.get(current_tab[0], {}).get(name)
        if fn:
            fn()

    with ui.row().classes("w-full items-stretch flex-nowrap").style("min-height: calc(100vh - 50px)"):
        # Sidebar com navegação + sub-menu de Ajustar
        with ui.column().classes("w-[200px] p-3 gap-1 items-stretch sidebar-bg").style("min-height: calc(100vh - 50px)"):
            ui.label("Navegação").classes("text-xs font-bold uppercase tracking-wider text-gray-500 mb-2 q-px-sm")
            for href, icon, label in [
                ("/", "dashboard", "Dashboard"),
                ("/generate", "play_circle", "Gerar"),
                ("/profiles", "manage_accounts", "Perfis"),
                ("/dossier", "description", "Relatório"),
                ("/drivers", "widgets", "Componentes"),
            ]:
                def nav(h=href):
                    ui.run_javascript(f"window.location.href='{h}'")
                with ui.row().classes("items-center gap-3 q-px-md q-py-sm cursor-pointer rounded nav-item").on("click", nav):
                    ui.icon(icon, size="20px").classes("nav-icon")
                    ui.label(label).classes("text-sm nav-label")

            ui.separator().classes("q-my-xs")
            ui.label("Ajustar").classes("text-xs font-bold uppercase tracking-wider text-gray-500 q-px-sm q-mt-xs q-mb-xs")

            # Sub-menu das abas — integrado no sidebar
            tab_items = [
                ("Corte",     "content_cut",  "Planta de corte"),
                ("Vistas",    "visibility",   "Vistas ortográficas"),
                ("Cortes",    "call_split",   "Cortes transversais"),
                ("Explodida", "open_in_full", "Vista explodida"),
                ("Frontal",   "crop_portrait", "Painel frontal"),
                ("Travamento","grid_view",    "Travamento"),
            ]
            active_tab_ref = [current_tab[0]]
            manual_btn_ref = [None]
            texto_btn_ref  = [None]

            def _switch_tab(tab_name):
                current_tab[0] = tab_name
                active_tab_ref[0] = tab_name
                # Atualiza o handler de texto imediatamente: a troca via set_value()
                # NÃO dispara o evento 'change' de forma confiável no NiceGUI, então
                # sem isto o handler ficaria preso na aba anterior (Corte) e o timer
                # do Corte roubaria as ações de texto das demais abas.
                try:
                    _text_action_handlers[ui.context.client.id] = tab_handlers.get(tab_name)
                except Exception:
                    pass
                tabs_with_manual = {"Corte"}
                tabs_with_texto  = {"Corte", "Vistas", "Cortes", "Explodida", "Frontal", "Travamento"}
                if manual_btn_ref[0]:
                    manual_btn_ref[0].set_visibility(tab_name in tabs_with_manual)
                if texto_btn_ref[0]:
                    texto_btn_ref[0].set_visibility(tab_name in tabs_with_texto)
                # filtrar opções do select Tipo conforme aba
                if cab_select_ref[0] is not None:
                    all_opts = list(cab_labels.values())
                    if tab_name == "Corte":
                        cab_select_ref[0].options = all_opts
                    else:
                        cab_select_ref[0].options = [v for k, v in cab_labels.items() if k != "sistema"]
                    if cab_select_ref[0].value not in cab_select_ref[0].options:
                        cab_select_ref[0].value = all_opts[0]
                    cab_select_ref[0].update()
                ui.run_javascript("""
                    _manualMode = false;
                    _setTextMode(false);
                    var mb = document.querySelector('.manual-btn'); if(mb) mb.classList.remove('manual-active');
                    var tb = document.querySelector('.text-mode-btn'); if(tb) tb.classList.remove('text-mode-active');
                """)
                ui.run_javascript(f"""
                    document.querySelectorAll('.ajustar-tab-item').forEach(function(el) {{
                        el.classList.remove('ajustar-tab-active');
                    }});
                    var el = document.getElementById('ajustar-tab-{{}}'.replace('{{}}', '{tab_name}'));
                    if (el) el.classList.add('ajustar-tab-active');
                """)
                tab_panels.set_value(tab_name)

            for tab_name, tab_icon, tab_label in tab_items:
                is_active = tab_name == current_tab[0]
                with ui.row().classes(
                    "items-center gap-3 q-px-md q-py-xs cursor-pointer rounded nav-item ajustar-tab-item" +
                    (" ajustar-tab-active" if is_active else "")
                ).props(f'id="ajustar-tab-{tab_name}"').on("click", lambda t=tab_name: _switch_tab(t)):
                    ui.icon(tab_icon, size="18px").classes("nav-icon")
                    ui.label(tab_label).classes("text-xs nav-label")

            ui.separator().classes("q-my-md")
            ui.label("Resumo em Tempo Real").classes("text-xs font-bold uppercase tracking-wider text-gray-500 q-px-sm q-mb-xs")
            _live_vol_lbl[0] = ui.label("Volume Total: — L").classes("text-xs q-px-sm text-gray-400 font-medium")
            _live_weight_lbl[0] = ui.label("Peso Total: — kg").classes("text-xs q-px-sm text-gray-400 font-medium")
            _live_cost_lbl[0] = ui.label("Custo Est.: —").classes("text-xs q-px-sm text-gray-400 font-medium")
            _update_live_stats()

        with ui.column().classes("flex-1 p-4 gap-3 overflow-hidden min-w-0"):
            # Toolbar compacta só com botões de ação + status
            with ui.row().classes("w-full items-end gap-2 flex-nowrap").props('id="configure-toolbar"'):
                with ui.card().props("flat bordered dense").classes("q-pa-xs q-pb-none"):
                    with ui.row().classes("items-center gap-0 no-wrap"):
                        manual_btn_ref[0] = ui.button("MANUAL", icon="pan_tool",
                                  on_click=lambda: _call("manual")).props('flat color=black stack title="Modo manual — arrastar painéis"')\
                            .classes("manual-btn toolbar-btn")
                        texto_btn_ref[0] = ui.button("TEXTO", icon="text_fields",
                                  on_click=lambda: _call("texto")).props('flat color=black stack title="Modo texto — resize/mover textos"')\
                            .classes("text-mode-btn toolbar-btn")
                        ui.button("CONFIG", icon="tune",
                                  on_click=lambda: _call("config")).props('flat color=black stack title="Configurações de estilo"')\
                            .classes("toolbar-btn")
                        ui.button("PREVIEW", icon="refresh",
                                  on_click=lambda: _call("preview")).props('flat color=black stack title="Atualizar preview"')\
                            .classes("toolbar-btn")
                        ui.button("SALVAR", icon="save",
                                  on_click=lambda: _call("perfil")).props('flat color=black stack title="Salvar no perfil"')\
                            .classes("toolbar-btn")
                        with ui.button("EXPORTAR", icon="download").props('flat color=black stack title="Exportar prancha"')\
                            .classes("toolbar-btn"):
                            with ui.menu():
                                ui.menu_item("Exportar SVG", on_click=lambda: _call("svg"))
                                ui.menu_item("Exportar PNG", on_click=lambda: _call("png"))
                                ui.menu_item("Exportar PDF", on_click=lambda: _call("pdf"))
                        with ui.button("RESTAURAR", icon="restore").props('flat color=black stack title="Restaurar estilo"')\
                            .classes("toolbar-btn"):
                            with ui.menu():
                                ui.menu_item("Reverter para o salvo no perfil",
                                             on_click=lambda: _call("restore_profile"))
                                ui.menu_item("Restaurar padrões (geração automática)",
                                             on_click=lambda: _call("restore_defaults"))
                        ui.button("ZOOM", icon="fit_screen",
                                  on_click=lambda: ui.run_javascript("confViewerReset()"))\
                            .props('flat color=black stack title="Resetar zoom"').classes("toolbar-btn")
                _status_labels.clear()
                refresh_preview = [None]
                with ui.row().classes("items-end gap-2 flex-1 min-w-0"):
                    with ui.card().props("flat bordered dense").classes("status-card q-pa-xs q-px-sm"):
                        with ui.column().classes("gap-0 no-wrap items-start"):
                            with ui.row().classes("items-center gap-1 no-wrap"):
                                ui.icon("dashboard", size="12px").classes("text-gray-400")
                                ui.label("Tipo").classes("text-xs text-gray-400")
                            def _switch_cab(e):
                                cab = {v: k for k, v in cab_labels.items()}[e.value]
                                cab_type_ref[0] = cab
                                cabinet_label[0] = e.value
                                _gen_plan(cab)
                                _update_status_bar()
                                for fn in _preview_updaters:
                                    fn()
                            _cab_select = ui.select(list(cab_labels.values()), value=cabinet_label[0],
                                       on_change=_switch_cab,
                                       ).props("borderless dense").classes("status-select text-xs font-bold")
                            cab_select_ref[0] = _cab_select
                    with ui.card().props("flat bordered dense").classes("status-card q-pa-xs q-px-sm"):
                        with ui.column().classes("gap-0 no-wrap items-start"):
                            with ui.row().classes("items-center gap-1 no-wrap"):
                                ui.icon("lan", size="12px").classes("text-gray-400")
                                ui.label("Topologia").classes("text-xs text-gray-400")
                            def _switch_topology(e):
                                nonlocal cab_labels
                                p = get_profile()
                                p.topology = e.value
                                topo = get_topology(e.value)
                                p.drivers = {pos.name: pos.default_driver for pos in topo.positions}
                                save_profile(p, profile_path(p.name) if p.name else profile_path("default"))
                                ui.notify(f"Topologia alterada para {e.value}", type="positive")
                                cab_labels = _build_cab_labels()
                                if cab_select_ref[0] is not None:
                                    cab_select_ref[0].options = list(cab_labels.values())
                                    if cabinet_label[0] not in cab_select_ref[0].options:
                                        new_val = list(cab_labels.values())[0]
                                        cab_select_ref[0].value = new_val
                                        cab = {v: k for k, v in cab_labels.items()}[new_val]
                                        cab_type_ref[0] = cab
                                        cabinet_label[0] = new_val
                                        _gen_plan(cab)
                                    cab_select_ref[0].update()
                                _render_topo_positions()
                                for fn in _preview_updaters:
                                    fn()
                            topo_opts = {k: v for k, v in topology_choices()}
                            ui.select(topo_opts, value=p.topology,
                                       on_change=_switch_topology,
                                       ).props("borderless dense").classes("status-select text-xs font-bold")
                    with ui.card().props("flat bordered dense").classes("status-card q-pa-xs q-px-sm"):
                        with ui.column().classes("gap-0 no-wrap items-start"):
                            with ui.row().classes("items-center gap-1 no-wrap"):
                                ui.icon("description", size="12px").classes("text-gray-400")
                                ui.label("Formato").classes("text-xs text-gray-400")
                            ui.select(["A3", "A4"], value=cutplan_style.page_size,
                                       on_change=lambda e: (
                                           setattr(cutplan_style, "page_size", e.value),
                                           _update_status_bar(),
                                           refresh_preview[0]() if refresh_preview[0] else None
                                       ),
                                       ).props("borderless dense").classes("status-select text-xs font-bold")
                    with ui.card().props("flat bordered dense").classes("status-card status-card-data q-pa-xs q-px-sm"):
                        with ui.column().classes("gap-0 no-wrap items-start"):
                            with ui.row().classes("items-center gap-1 no-wrap"):
                                ui.icon("content_copy", size="12px").classes("text-gray-400")
                                ui.label("Nr Chapas").classes("text-xs text-gray-400")
                            _status_labels["sheets"] = ui.label("0").classes("text-xs font-bold text-black q-pl-xs")
                    with ui.card().props("flat bordered dense").classes("status-card status-card-data q-pa-xs q-px-sm"):
                        with ui.column().classes("gap-0 no-wrap items-start"):
                            with ui.row().classes("items-center gap-1 no-wrap"):
                                ui.icon("trending_up", size="12px").classes("text-gray-400")
                                ui.label("Aproveit.").classes("text-xs text-gray-400")
                            _status_labels["util"] = ui.label("—").classes("text-xs font-bold text-black q-pl-xs")
                _update_status_bar()

            # ── Topology position mapping + timbre matching note ──
            _topo_pos_ref = {}
            with ui.row().classes("w-full gap-2 items-stretch flex-wrap").props('id="topology-mapping-row"'):
                with ui.card().props("flat bordered dense").classes("flex-1 min-w-[300px] q-pa-sm"):
                    with ui.column().classes("gap-1"):
                        with ui.row().classes("items-center gap-1 no-wrap"):
                            ui.icon("lan", size="14px").classes("text-gray-400")
                            ui.label("Posições da Topologia").classes("text-xs font-bold text-gray-500")
                        _cab_type_labels = {"satellite": "Satélite", "subwoofer": "Subwoofer", "center": "Central"}
                        _topo_container = ui.column().classes("w-full gap-0")
                        def _render_topo_positions():
                            _topo_container.clear()
                            with _topo_container:
                                with ui.row().classes("w-full items-center gap-2 no-wrap"):
                                    ui.label("Posição").classes("text-2xs text-gray-400 w-[120px]")
                                    ui.label("Tipo").classes("text-2xs text-gray-400 w-[80px]")
                                    ui.label("Driver").classes("text-2xs text-gray-400 w-[100px]")
                                    ui.label("Qtd").classes("text-2xs text-gray-400 w-[30px]")
                                p = get_profile()
                                topo = get_topology(p.topology)
                                for pos in topo.positions:
                                    drv = p.drivers.get(pos.name, pos.default_driver)
                                    with ui.row().classes("w-full items-center gap-2 no-wrap"):
                                        ui.label(pos.name).classes("text-xs w-[120px]")
                                        ui.label(_cab_type_labels.get(pos.cab_type, pos.cab_type)).classes("text-xs text-gray-600 w-[80px]")
                                        ui.label(drv).classes("text-xs text-gray-600 w-[100px]")
                                        ui.label(str(pos.qty)).classes("text-xs text-gray-600 w-[30px]")
                        _render_topo_positions()
                with ui.card().props("flat bordered dense").classes("flex-1 min-w-[200px] q-pa-sm"):
                    with ui.column().classes("gap-1"):
                        with ui.row().classes("items-center gap-1 no-wrap"):
                            ui.icon("music_note", size="14px").classes("text-gray-400")
                            ui.label("Timbre Matching").classes("text-xs font-bold text-gray-500")
                        ui.label("Todas as posições satélite e central compartilham os mesmos drivers (midwoofer BOMBER6-100-4 + tweeter BOMBER-TW-60-4), garantindo timbre uniforme entre todos os canais.").classes("text-2xs text-gray-500")
                        ui.label("O subwoofer usa driver dedicado de 10\" (BOMBER10-4) para subgraves.").classes("text-2xs text-gray-500")
                        ui.label("Dica: ao expandir para Atmos, use o mesmo conjunto de drivers em gabinete reduzido para manter a assinatura sonora.").classes("text-2xs text-gray-400 italic")

            tab_handlers = {}
            with ui.tab_panels(value="Corte").classes("w-full flex-1") as tab_panels:
                def _on_tab_change(e):
                    ui.run_javascript("if (typeof _deselectText === 'function') _deselectText(); window._lastSelectedTid = null;")
                    client_id = ui.context.client.id
                    if e.value in tab_handlers:
                        _text_action_handlers[client_id] = tab_handlers[e.value]
                tab_panels.on("change", _on_tab_change)
                with ui.tab_panel("Corte"):
                    _tab_corte(plan_ref, cutplan_style, p_ref, actions["Corte"], cab_type_ref, on_cabinet_change=_gen_plan, refresh_preview=refresh_preview, preview_updaters=_preview_updaters, tab_handlers=tab_handlers)
                with ui.tab_panel("Vistas"):
                    _tab_vistas(ortho_style, p_ref, actions["Vistas"], cab_type_ref, preview_updaters=_preview_updaters, tab_handlers=tab_handlers)
                with ui.tab_panel("Cortes"):
                    _tab_cortes(section_style, p_ref, actions["Cortes"], cab_type_ref, preview_updaters=_preview_updaters, tab_handlers=tab_handlers)
                with ui.tab_panel("Explodida"):
                    _tab_explodida(exploded_style, p_ref, actions["Explodida"], cab_type_ref, preview_updaters=_preview_updaters, tab_handlers=tab_handlers)
                with ui.tab_panel("Frontal"):
                    _tab_frontal(frontal_style, p_ref, actions["Frontal"], cab_type_ref, preview_updaters=_preview_updaters, tab_handlers=tab_handlers)
                with ui.tab_panel("Travamento"):
                    _tab_travamento(brace_style, p_ref, actions["Travamento"], cab_type_ref, preview_updaters=_preview_updaters, tab_handlers=tab_handlers)

            # Handler inicial = aba ativa (Corte). As abas sobrescrevem o handler
            # ao serem criadas (a última fica por último), então redefinimos aqui.
            client_id = ui.context.client.id
            _text_action_handlers[client_id] = tab_handlers.get("Corte") or _text_action_handlers.get(client_id)


# ── Viewer ───────────────────────────────────────────────────────────────────

VIEWER_PAN_JS = """
let viewerState = { scale: 1, baseW: 100, baseH: 100, dragging: false, startX: 0, startY: 0, scrollLeft: 0, scrollTop: 0 };
function viewerHost() {
  var el = document.getElementById('svg-viewer');
  if (!el) return null;
  return { content: el, scroller: el.parentElement };
}
function viewerApply() {
  var v = viewerHost();
  if (!v) return;
  var svg = v.content.querySelector('svg');
  if (!svg) return;
  svg.style.width = Math.round(viewerState.baseW * viewerState.scale) + 'px';
  svg.style.height = Math.round(viewerState.baseH * viewerState.scale) + 'px';
  v.content.style.minWidth = '100%';
  v.content.style.minHeight = '100%';
}
function viewerFitWidth() {
  var v = viewerHost();
  if (!v) return;
  var scw = v.scroller.clientWidth || 400;
  if (viewerState.baseW > 0) viewerState.scale = scw / viewerState.baseW;
  viewerApply();
}
function viewerAttach() {
  var v = viewerHost();
  if (!v) return;
  var svg = v.content.querySelector('svg');
  if (!svg) return;
  svg.setAttribute('draggable', 'false');
  svg.style.webkitUserDrag = 'none';
  var vb = (svg.getAttribute('viewBox') || '').trim().split(/[\\s,]+/).map(Number);
  if (vb.length >= 4 && vb[2] > 0 && vb[3] > 0) {
    viewerState.baseW = vb[2];
    viewerState.baseH = vb[3];
  }
  v.scroller.addEventListener('mousedown', viewerPanStart);
  v.scroller.scrollLeft = 0;
  v.scroller.scrollTop = 0;
  viewerFitWidth();
}
function viewerReset() {
  var v = viewerHost();
  if (v) { v.scroller.scrollLeft = 0; v.scroller.scrollTop = 0; }
  viewerFitWidth();
}
function viewerZoom(val) { viewerState.scale = val; viewerApply(); }
function viewerPanStart(ev) {
  var v = viewerHost();
  if (!v) return;
  if (ev.preventDefault) ev.preventDefault();
  viewerState.dragging = true;
  viewerState.startX = ev.clientX;
  viewerState.startY = ev.clientY;
  viewerState.scrollLeft = v.scroller.scrollLeft;
  viewerState.scrollTop = v.scroller.scrollTop;
  if (v.scroller.style) v.scroller.style.cursor = 'grabbing';
}
function viewerPanMove(ev) {
  var v = viewerHost();
  if (!v || !viewerState.dragging) return;
  v.scroller.scrollLeft = viewerState.scrollLeft - (ev.clientX - viewerState.startX);
  v.scroller.scrollTop = viewerState.scrollTop - (ev.clientY - viewerState.startY);
}
function viewerPanEnd() {
  viewerState.dragging = false;
  var v = viewerHost();
  if (v && v.scroller.style) v.scroller.style.cursor = 'grab';
}
document.addEventListener('mousemove', function(ev) { viewerPanMove(ev); });
document.addEventListener('mouseup', function() { viewerPanEnd(); });
// Ctrl+scroll = zoom | scroll simples = rolar o desenho (scrollbars reais)
document.addEventListener('wheel', function(ev) {
  var v = viewerHost();
  if (!v || !v.scroller.contains(ev.target)) return;
  if (!ev.ctrlKey) return;
  ev.preventDefault();
  var factor = ev.deltaY > 0 ? 0.9 : 1.1;
  viewerState.scale = Math.max(0.05, Math.min(20, viewerState.scale * factor));
  viewerApply();
}, { passive: false });
"""

# Contador para IDs únicos de container do visualizador STL (evita corrida entre cargas)
_stl_viewer_seq = [0]


def _stl_file_version(rel_path: str) -> str:
    """Cache-busting version for an STL under output/, from the file's stat.

    Browsers and THREE.Cache (FileLoader) reuse responses with the same URL;
    this makes the URL change whenever the file is regenerated, so the SAÍDA
    preview never shows a stale mesh.
    """
    try:
        st = (OUTPUT_DIR / rel_path).stat()
        return f"{st.st_size}-{st.st_mtime_ns & 0xFFFFFFFFFFFFFFFF}"
    except OSError:
        return "0"


def _stl_viewer_js(cid: str, rel_path: str, elements_rel: str = "",
                   is_elements_only: bool = False, preserve_frame: bool = False) -> str:
    """Builds the three.js viewer script for STL containers.

    Supports a companion elements STL (e.g. SAT_satelite_elements.stl)
    loaded with a dark metallic material distinct from the cabinet's MDF texture.

    When is_elements_only=True, the loaded file is itself an elements STL
    and gets a dark gray material instead of the MDF wood texture.

    When preserve_frame=True both STLs share the same CAD frame (e.g. a driver
    seated in its cabinet cutout): geometries are NOT recentered on their own
    bounding boxes, so the relative position is kept exact. The camera still
    frames the main geometry (the cabinet).

    NiceGUI rejects <script> inside ui.html(), so the logic runs via
    ui.run_javascript() against a unique container id.
    """
    has_elements = bool(elements_rel)
    initial_mat = "'gray'" if is_elements_only else "'mdf'"
    if rel_path.startswith("/"):
        stl_url = rel_path
        preview_url = rel_path
    else:
        stl_url = f"/api/stl_file/{rel_path}"
        preview_url = f"/api/stl_preview/{rel_path}?v={_STL_RENDER_VERSION}"
    if elements_rel:
        elements_url = elements_rel if elements_rel.startswith("/") else f"/api/stl_file/{elements_rel}"
    else:
        elements_url = ""
    if not rel_path.startswith("/"):
        stl_url = f"{stl_url}?v={_stl_file_version(rel_path)}"
        if has_elements and not elements_url.startswith("/"):
            elements_url = f"{elements_url}?v={_stl_file_version(elements_url.split('?')[0])}"
    return f"""(function() {{
  const CONTAINER_ID = '{cid}';
  const STL_URL = '{stl_url}';
  const ELEMENTS_URL = '{elements_url}';
  let currentElementsUrl = ELEMENTS_URL;
  const PREVIEW_URL = '{preview_url}';
  const INITIAL_MAT = {initial_mat};
  const IS_ELEMENTS_ONLY = {str(is_elements_only).lower()};
  const PRESERVE_FRAME = {str(preserve_frame).lower()};
  function showFallback(container, why) {{
    container.innerHTML = '<div style="position:relative;width:100%;height:100%">'
      + '<img src="' + PREVIEW_URL + '&t=' + Date.now() + '" alt="Prévia 3D renderizada no servidor" '
      + 'style="width:100%;height:100%;object-fit:contain;display:block">'
      + '<div style="position:absolute;top:10px;left:14px;right:14px;color:#e0e0e0;font-family:sans-serif;'
      + 'font-size:13px;background:rgba(0,0,0,0.6);border-radius:6px;padding:8px 12px">'
      + (why ? why + ' ' : '')
      + 'Mostrando prévia renderizada pelo servidor (WebGL indisponível).</div>'
      + '</div>';
    console.log('[stl-viewer] fallback:', why || 'WebGL indisponível');
  }}
  function webglSupported() {{
    try {{
      const c = document.createElement('canvas');
      return !!(window.WebGLRenderingContext
        && (c.getContext('webgl') || c.getContext('experimental-webgl')));
    }} catch (e) {{ return false; }}
  }}
  function makeWoodTexture() {{
    try {{
      const canvas = document.createElement('canvas');
      canvas.width = 512; canvas.height = 512;
      const ctx = canvas.getContext('2d');
      if (!ctx) return null;
      // Rich walnut / acoustic teak veneer base tone
      ctx.fillStyle = '#8a5830';
      ctx.fillRect(0, 0, 512, 512);
      for (let i = 0; i < 110; i++) {{
        const y = Math.random() * 512;
        ctx.strokeStyle = 'rgba(' + (50 + Math.floor(Math.random() * 50)) + ','
          + (30 + Math.floor(Math.random() * 30)) + ',15,'
          + (0.12 + Math.random() * 0.3) + ')';
        ctx.lineWidth = 1.0 + Math.random() * 3.0;
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.bezierCurveTo(128, y + Math.random() * 14 - 7, 384, y + Math.random() * 14 - 7, 512, y);
        ctx.stroke();
      }}
      const tex = new THREE.CanvasTexture(canvas);
      tex.wrapS = THREE.RepeatWrapping;
      tex.wrapT = THREE.RepeatWrapping;
      tex.anisotropy = 4;
      tex.needsUpdate = true;
      return tex;
    }} catch (e) {{
      console.log('[stl-viewer] falha ao gerar textura', e.message);
      return null;
    }}
  }}
  function addPlanarUVs(geom, repeat) {{
    try {{
      const pos = geom.attributes.position;
      if (!pos) return;
      const b = new THREE.Box3();
      b.setFromBufferAttribute(pos);
      const size = new THREE.Vector3();
      b.getSize(size);
      const sx = size.x > 0 ? size.x : 1;
      const sy = size.y > 0 ? size.y : 1;
      const uvs = new Float32Array(pos.count * 2);
      for (let i = 0; i < pos.count; i++) {{
        uvs[i * 2]     = (pos.getX(i) - b.min.x) / sx * repeat;
        uvs[i * 2 + 1] = (pos.getY(i) - b.min.y) / sy * repeat;
      }}
      geom.setAttribute('uv', new THREE.BufferAttribute(uvs, 2));
    }} catch (e) {{
      console.log('[stl-viewer] falha ao gerar UVs', e.message);
    }}
  }}
  function showLoading(container, msg) {{
    let el = container.querySelector('.stl-loading');
    if (!el) {{
      el = document.createElement('div');
      el.className = 'stl-loading';
      el.style.cssText = 'position:absolute;top:0;left:0;width:100%;height:100%;'
        + 'display:flex;align-items:center;justify-content:center;'
        + 'color:#64748b;font-family:sans-serif;font-size:14px;'
        + 'background:#f8fafc;z-index:5;';
      container.appendChild(el);
    }}
    el.textContent = msg || 'Carregando modelo 3D...';
  }}
  function hideLoading(container) {{
    const el = container.querySelector('.stl-loading');
    if (el) el.remove();
  }}
  function initStlViewer() {{
    const container = document.getElementById(CONTAINER_ID);
    if (!container || container._initialized) return;
    container._initialized = true;
    showLoading(container, 'Carregando modelo 3D...');
    if (typeof THREE === 'undefined' || typeof THREE.STLLoader === 'undefined') {{
      showFallback(container, 'Bibliotecas 3D three.js / STLLoader não carregaram.');
      return;
    }}
    if (!webglSupported()) {{
      showFallback(container, 'WebGL não está ativo neste navegador.');
      return;
    }}
    let renderer;
    let camera;
    let mat = null;
    let geometryRef = null;
    let edgeLinesRef = null;
    let frameOk = false;
    let stopped = false;
    let meshRef = null;
    let elemMeshRef = null;
    let companionAdded = false;
    let companionReframed = false;
    let firstFrameChecked = false;
    try {{
      renderer = new THREE.WebGLRenderer({{ antialias: true, preserveDrawingBuffer: true }});
    }} catch (err) {{
      showFallback(container, 'Falha ao criar contexto WebGL: ' + err.message);
      return;
    }}
    const gl = renderer.getContext();
    let glErr = null;
    try {{ if (gl && gl.getError) glErr = gl.getError(); }} catch (e) {{ glErr = '?'; }}
    if (glErr) {{
      showFallback(container, 'Erro WebGL ' + glErr);
      return;
    }}
    let w = container.clientWidth, h = container.clientHeight;
    if (w < 10) w = container.offsetWidth || 800;
    if (h < 10) h = 600;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(w, h);
    container.innerHTML = '';
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0xffffff);

    camera = new THREE.PerspectiveCamera(45, w / h, 1, 100000);
    camera.position.set(300, 300, 500);

    const controls = new THREE.OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;

    scene.add(new THREE.AmbientLight(0xffffff, 0.8));
    const dl = new THREE.DirectionalLight(0xffffff, 1.0);
    dl.position.set(1, 2, 1).normalize();
    scene.add(dl);

    function applyMaterial(type) {{
      try {{
        if (!mat) return;
        mat.wireframe = false;
        if (type === 'mdf') {{
          const tex = makeWoodTexture();
          if (tex) {{
            if (geometryRef) addPlanarUVs(geometryRef, 3);
            mat.map = tex;
            mat.color.setHex(0xffffff);
            mat.roughness = 0.65;
            mat.metalness = 0.05;
          }} else {{
            mat.map = null;
            mat.color.setHex(0x8b5a2b);
            mat.roughness = 0.7;
            mat.metalness = 0.1;
          }}
        }} else if (type === 'black') {{
          mat.map = null;
          mat.color.setHex(0x1e293b);
          mat.roughness = 0.3;
          mat.metalness = 0.3;
        }} else if (type === 'blue') {{
          mat.map = null;
          mat.color.setHex(0x3b82f6);
          mat.roughness = 0.5;
          mat.metalness = 0.2;
        }} else if (type === 'gray') {{
          mat.map = null;
          mat.color.setHex(0x8899aa);
          mat.roughness = 0.3;
          mat.metalness = 0.35;
        }}
        if (edgeLinesRef) {{
          edgeLinesRef.visible = true;
        }}
        mat.needsUpdate = true;
      }} catch (e) {{
        console.log('[stl-viewer] applyMaterial falhou', e.message);
        if (mat) {{
          mat.map = null;
          mat.color.setHex(0x1e293b);
          mat.needsUpdate = true;
        }}
      }}
    }}
    window.setStlMaterial_{cid} = applyMaterial;

    const loader = new THREE.STLLoader();

    function clearCompanion() {{
      if (elemMeshRef) {{
        scene.remove(elemMeshRef);
        try {{ elemMeshRef.geometry.dispose(); }} catch (ee) {{}}
        elemMeshRef = null;
      }}
    }}

    function loadCompanion(url) {{
      if (!url) {{ clearCompanion(); return; }}
      const elemLoader = new THREE.STLLoader();
      elemLoader.load(url,
        function (elemGeom) {{
          try {{
            elemGeom.rotateX(-Math.PI / 2);
            if (!PRESERVE_FRAME) {{
              elemGeom.computeBoundingBox();
              const eb = elemGeom.boundingBox;
              const eCenter = new THREE.Vector3();
              eb.getCenter(eCenter);
              elemGeom.translate(-eCenter.x, -eCenter.y, -eCenter.z);
            }}
            const elemMat = new THREE.MeshStandardMaterial({{
              color: 0x8899aa, roughness: 0.4, metalness: 0.3,
            }});
            clearCompanion();
            elemMeshRef = new THREE.Mesh(elemGeom, elemMat);
            const elemEdges = new THREE.EdgesGeometry(elemGeom, 15);
            const elemEdgeMat = new THREE.LineBasicMaterial({{ color: 0x2a2a2a, linewidth: 1 }});
            elemMeshRef.add(new THREE.LineSegments(elemEdges, elemEdgeMat));
            scene.add(elemMeshRef);
            // Enquadra a cena UMA única vez (no 1º carregamento do elemento, ex.
            // após trocar o contexto). Reloads ao vivo (setElementsUrl, sliders do
            // "Ajustar") mantêm a câmera fixa — sem isso cada ajuste re-enquadrava
            // a câmera e o cenário inteiro parecia se mover (rotação parecia translação).
            if (!companionReframed) {{
              companionReframed = true;
              _reframeScene();
            }}
            console.log('[stl-viewer] elementos carregados:', elemGeom.attributes.position.count, 'verts');
          }} catch (ee) {{
            console.log('[stl-viewer] erro ao processar elementos:', ee.message);
          }}
        }},
        undefined,
        function (err) {{
          console.log('[stl-viewer] erro ao carregar elementos:', (err && err.message) || err);
        }}
      );
    }}

    function loadModel(url, finalMat) {{
      showLoading(container, 'Carregando modelo 3D...');
      if (meshRef) {{
        scene.remove(meshRef);
        try {{ meshRef.geometry.dispose(); }} catch (ee) {{}}
        meshRef = null;
      }}
      loader.load(url,
        function (geometry) {{
          hideLoading(container);
          try {{
            geometry.rotateX(-Math.PI / 2);
            geometry.computeBoundingBox();
            const box = geometry.boundingBox;
            const size = new THREE.Vector3();
            box.getSize(size);
            const center = new THREE.Vector3();
            box.getCenter(center);
            if (!PRESERVE_FRAME) {{
              geometry.translate(-center.x, -center.y, -center.z);
            }}
            geometryRef = geometry;
            mat = new THREE.MeshStandardMaterial({{ color: 0x1e293b, roughness: 0.3, metalness: 0.3 }});
            const mesh = new THREE.Mesh(geometry, mat);
            const edges = new THREE.EdgesGeometry(geometry, 15);
            const edgeMat = new THREE.LineBasicMaterial({{ color: 0x0f172a, linewidth: 1 }});
            const edgeLines = new THREE.LineSegments(edges, edgeMat);
            edgeLinesRef = edgeLines;
            mesh.add(edgeLines);
            scene.add(mesh);
            meshRef = mesh;
            applyMaterial(finalMat || INITIAL_MAT);
            console.log('[stl-viewer] modelo carregado:', geometry.attributes.position.count, 'verts');

            // Load companion elements STL (drivers, terminals) once, with a dark metallic material
            if (currentElementsUrl && !IS_ELEMENTS_ONLY && !companionAdded) {{
              companionAdded = true;
              loadCompanion(currentElementsUrl);
            }}

            // Reframe camera on the model (accounting for preserve_frame offsets)
            const radius = size.length() / 2;
            const dist = (radius * 2.4) / Math.tan((Math.PI / 180) * 22.5);
            if (PRESERVE_FRAME) {{
              box.getCenter(center);
              controls.target.copy(center);
              camera.position.set(center.x + dist * 0.6, center.y + dist * 0.8, center.z + dist * 0.7);
            }} else {{
              controls.target.set(0, 0, 0);
              camera.position.set(dist * 0.6, dist * 0.8, dist * 0.7);
            }}
            camera.near = Math.max(radius / 100, 0.1);
            camera.far = dist * 20;
            camera.updateProjectionMatrix();
            controls.update();
            if (!firstFrameChecked) {{
              firstFrameChecked = true;
              setTimeout(function () {{
                if (!frameOk) {{
                  stopped = true;
                  showFallback(container, 'WebGL não produziu quadro (GPU intermitente).');
                }}
              }}, 1500);
            }}
          }} catch (e) {{
            container.innerHTML = '<div style="color:#ef5350;padding:20px;font-family:sans-serif;font-size:14px">Erro ao processar STL: ' + e.message + '</div>';
          }}
        }},
        undefined,
        function (err) {{
          const msg = (err && err.message) ? err.message : ('HTTP ' + ((err && err.status) || '?'));
          container.innerHTML = '<div style="color:#ef5350;padding:20px;font-family:sans-serif;font-size:14px">Erro ao carregar STL: ' + msg + '</div>';
        }}
      );
    }}

    loadModel(STL_URL);

    // Live reload for the "Ajustar" dialog (offset / rotation sliders and source mode).
    // Each call swaps the main model, keeping it lightweight (one mesh at a time).
    window.setStlUrl_{cid} = function(url) {{
      loadModel(url);
    }};

    // Live reload of ONLY the companion (driver seated in the cabinet context).
    window.setElementsUrl_{cid} = function(url) {{
      currentElementsUrl = url;
      if (!url) {{
        if (elemMeshRef) elemMeshRef.visible = false;
        return;
      }}
      if (elemMeshRef) elemMeshRef.visible = true;
      loadCompanion(url);
    }};

    // Swap the whole scene (main + companion) when the user changes the cabinet
    // context in the "Ajustar" dialog. materialType ('mdf'/'gray'/'black') is
    // passed to loadModel, overriding INITIAL_MAT.
    window.setScene_{cid} = function(mainUrl, elemUrl, materialType) {{
      currentElementsUrl = elemUrl || '';
      companionAdded = false;
      companionReframed = false;
      clearCompanion();
      loadModel(mainUrl, materialType);
    }};

    function _reframeScene() {{
      try {{
        const combined = new THREE.Box3();
        if (meshRef) combined.expandByObject(meshRef);
        if (elemMeshRef) combined.expandByObject(elemMeshRef);
        if (combined.isEmpty()) return;
        const ctr = new THREE.Vector3();
        combined.getCenter(ctr);
        const sz = new THREE.Vector3();
        combined.getSize(sz);
        const r = Math.max(sz.length() / 2, 1);
        const dist = (r * 2.4) / Math.tan((Math.PI / 180) * 22.5);
        controls.target.copy(ctr);
        camera.position.set(ctr.x + dist * 0.6, ctr.y + dist * 0.8, ctr.z + dist * 0.7);
        camera.near = Math.max(r / 100, 0.1);
        camera.far = dist * 20;
        camera.updateProjectionMatrix();
        controls.update();
      }} catch (ee) {{ console.log('[stl-viewer] erro reframe:', ee.message); }}
    }}
    // Forçar reframe após todos os modelos carregarem
    setTimeout(_reframeScene, 800);

    function animate() {{
      if (stopped) return;
      requestAnimationFrame(animate);
      controls.update();
      try {{
        renderer.render(scene, camera);
        frameOk = true;
      }} catch (e) {{ console.error('[stl-viewer] render:', e.message); }}
    }}
    animate();

    function resize() {{
      const w2 = container.clientWidth || container.offsetWidth || w;
      const h2 = container.clientHeight || h;
      camera.aspect = w2 / h2;
      camera.updateProjectionMatrix();
      renderer.setSize(w2, h2);
    }}
    window.resizeStl_{cid} = resize;
    window.addEventListener('resize', resize);
  }}
  (function waitStl() {{
    const c = document.getElementById(CONTAINER_ID);
    if (!c) {{ setTimeout(waitStl, 100); return; }}
    if (c.clientWidth > 10) {{ initStlViewer(); }}
    else setTimeout(waitStl, 100);
  }})();
}})();
"""





def _progress_indicator():
    spinner = ui.spinner(size="sm").props("color=primary").classes("q-mr-xs")
    spinner.set_visibility(False)
    return spinner

def _header(title: str):
    profile_names = _refresh_profile_list()
    pname = _get_active_profile_name()
    with ui.header(elevated=True).classes("items-center justify-between q-px-md"):
        with ui.row().classes("items-center gap-2"):
            ui.icon("graphic_eq", size="28px").classes("text-primary")
            ui.label(title).classes("text-base font-bold")
        ui.space()
        with ui.row().classes("items-center gap-2"):
            ui.icon("badge", size="18px").classes("text-gray-400")
            ui.select(profile_names, value=pname, label="Perfil",
                      on_change=lambda e: _change_profile(e.value))\
                .props("outlined dense options-dense").classes("w-[180px] header-profile-select")


def _sidebar(dark_toggle=None):
    from nicegui import app
    with ui.column().classes("w-[200px] p-3 gap-1 items-stretch sidebar-bg").style("min-height: calc(100vh - 50px)"):
        ui.label("Navegação").classes("text-xs font-bold uppercase tracking-wider text-gray-500 mb-2 q-px-sm")
        for href, icon, label in [
            ("/", "dashboard", "Dashboard"),
            ("/generate", "play_circle", "Gerar"),
            ("/acoustic", "graphic_eq", "Acústica"),
            ("/configure", "tune", "Ajustar"),
            ("/profiles", "manage_accounts", "Perfis"),
            ("/dossier", "description", "Relatório"),
            ("/drivers", "widgets", "Componentes"),
            (f"/manual/{MANUAL_STATIC_REL}", "menu_book", "Manual"),
        ]:
            def nav(h=href):
                ui.run_javascript(f"window.location.href='{h}'")
            with ui.row().classes("items-center gap-3 q-px-md q-py-sm cursor-pointer rounded nav-item").on("click", nav):
                ui.icon(icon, size="20px").classes("nav-icon")
                ui.label(label).classes("text-sm nav-label")
        ui.separator().classes("q-my-md")
        with ui.row().classes("items-center gap-3 q-px-md q-py-sm cursor-pointer rounded nav-item").on("click", lambda: _log_dialog().open()):
            ui.icon("terminal", size="20px").classes("nav-icon")
            ui.label("Log de atividades").classes("text-sm nav-label")
        ui.separator().classes("q-my-md")
        ui.label("Tema").classes("text-xs font-bold uppercase tracking-wider text-gray-500 mb-1 q-px-sm")
        ui.dark_mode().bind_value(app.storage.user, 'dark_mode')
        with ui.row().classes("items-center gap-2 q-px-sm"):
            ui.icon("light_mode", size="16px").classes("text-gray-400")
            ui.switch(value=False).bind_value(app.storage.user, 'dark_mode').props("size=sm")
            ui.icon("dark_mode", size="16px").classes("text-gray-400")


def _log_dialog() -> ui.dialog:
    # Log de atividades em janela popup. O timer só é ativado quando a janela
    # é aberta pelo usuário, evitando consumo na event loop e travamentos de
    # teardown em testes automatizados.
    with ui.dialog() as dlg, ui.card().classes("w-[820px] max-w-[92vw] flex flex-col").style("height: 560px; max-height: 88vh"):
        with ui.row().classes("w-full items-center justify-between q-pb-sm"):
            with ui.row().classes("items-center gap-2"):
                ui.icon("terminal", size="20px").classes("text-primary")
                ui.label("Log de atividades").classes("text-base font-bold")
            with ui.row().classes("items-center gap-1"):
                ui.button("Limpar", on_click=lambda: log_lines.clear(), icon="delete_sweep") \
                    .props("flat dense size=sm color=negative title='Limpa o histórico do log'")
                ui.button("Fechar", on_click=dlg.close, icon="close").props("flat dense size=sm")
        ui.separator().classes("q-mb-sm")
        log_widget = ui.log().classes("w-full flex-1 min-h-[300px]").props("dark")

        sync = {"index": 0}

        def _sync_log():
            try:
                if sync["index"] < len(log_lines):
                    with log_widget:
                        for line in log_lines[sync["index"]:]:
                            log_widget.push(line)
                        sync["index"] = len(log_lines)
            except RuntimeError:
                pass  # client disconnected

        _sync_log()
        timer = ui.timer(0.4, _sync_log, active=False)
        dlg.on('open', timer.activate)
        dlg.on('close', timer.deactivate)
    return dlg


# ── Component Hub Management ──────────────────────────────────────────────────

@ui.page("/drivers")
def drivers_page():
    _header("AuroraCAD — Catálogo de Componentes e Materiais")
    with ui.row().classes("w-full items-stretch"):
        _sidebar()
        with ui.column().classes("flex-1 p-6 gap-4"):
            with ui.tabs().classes("w-full") as tabs:
                t_drivers = ui.tab("DRIVERS", icon="speaker")
                t_bornes = ui.tab("BORNES", icon="cable")
                t_prices = ui.tab("PREÇOS", icon="payments")
                t_amps = ui.tab("AMPLIFICADORES", icon="power")

            with ui.tab_panels(tabs, value=t_drivers, keep_alive=True).classes("w-full"):
                with ui.tab_panel(t_drivers):
                    with ui.row().classes("w-full items-center justify-between q-mb-md"):
                        with ui.column().classes("gap-0"):
                            ui.label("Base de Drivers").classes("text-xl font-bold")
                            ui.label("Drivers e modelos 3D (STEP/STL): upload, ajuste de posição/rotação e contexto na caixa.")\
                                .classes("text-sm text-gray-400")
                        ui.button("Novo Driver", on_click=lambda: _navigate("/driver_new"),
                                  icon="add").props("color=primary unelevated")
                    specs = load_all_specs()
                    for key in sorted(specs):
                        spec = specs[key]
                        with ui.card().props("flat bordered").classes("w-full"):
                            with ui.row().classes("items-center justify-between w-full"):
                                with ui.column().classes("gap-0"):
                                    ui.label(f"{spec.manufacturer} {spec.model}").classes("text-sm font-bold text-primary")
                                    parts = [key]
                                    if spec.diameter:
                                        parts.append(spec.diameter)
                                    if spec.power_rms:
                                        parts.append(f"{spec.power_rms}W RMS")
                                    if spec.impedance:
                                        parts.append(f"{spec.impedance:.0f}\u03a9")
                                    if spec.recess_required is False:
                                        parts.append("s/ rebaixo")
                                    ui.label(" | ".join(parts)).classes("text-xs text-gray-400")
                                with ui.column().classes("gap-1 items-end"):
                                    with ui.row().classes("gap-1 items-center"):
                                        if spec.price_brl:
                                            ui.label(f"R$ {spec.price_brl:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")).classes("text-xs font-bold text-green-700 q-mr-md")
                                        mdl_path = spec.step_model_path or ""
                                        full_path = _STEP_ELEMENTS_DIR / mdl_path if mdl_path else None
                                        has_model = full_path is not None and full_path.exists()
                                        if has_model:
                                            ui.icon("check_circle", size="14px").classes("text-green-600")
                                            ui.label("3D").classes("text-xs text-green-600")
                                            ui.button(icon="delete_outline", on_click=lambda k=key: _remove_element_model(k))\
                                                .props("dense outline size=sm color=negative title='Remover modelo 3D'")
                                        else:
                                            ui.label("s/ 3D").classes("text-xs text-gray-400")
                                        ui.button(icon="tune", on_click=lambda k=key, cat="drivers": _adjust_element_model(k, cat))\
                                            .props("dense outline size=sm color=primary title='Ajustar posicao/rotacao'")
                                        _plus_upload(key, "drivers")
                                        ui.button(on_click=lambda k=key: _navigate(f"/driver_edit/{k}"),
                                                  icon="edit").props("dense outline size=sm title='Editar driver'")
                                        ui.button(on_click=lambda k=key: _confirm_driver_delete(k),
                                                  icon="delete").props("dense outline size=sm color=negative title='Excluir'")
                                    # Parâmetros T/S na linha de baixo, no lado dos ícones
                                    ui.label(f"Fs={spec.fs:.1f}Hz  Qts={spec.qts:.2f}  Vas={spec.vas:.1f}L  Sd={spec.sd_cm2:.1f}cm\u00b2").classes("text-xs text-gray-400")

                with ui.tab_panel(t_bornes):
                    from config.components.borne_db import load_all_bornes, delete_borne, BorneSpec, save_borne
                    
                    def _open_borne_dlg(existing_key: str | None = None):
                        b_spec = load_all_bornes().get(existing_key) if existing_key else BorneSpec(key="borne_novo", manufacturer="", model="Borne", hole_diameter_mm=47.0)
                        with ui.dialog() as d, ui.card().props("flat bordered").classes("p-6 w-[500px]"):
                            ui.label("Editar Borne" if existing_key else "Novo Borne").classes("text-lg font-bold text-primary")
                            ui.separator().classes("q-my-sm")
                            data = {
                                "key": b_spec.key,
                                "manufacturer": b_spec.manufacturer,
                                "model": b_spec.model,
                                "hole_diameter_mm": b_spec.hole_diameter_mm,
                                "depth_mm": b_spec.depth_mm,
                                "price_brl": b_spec.price_brl or 0.0,
                                "notes": b_spec.notes,
                            }
                            ui.input("Key (ex: borne_duplo)", value=data["key"]).props("outlined").classes("w-full q-my-xs") \
                                .on("blur", lambda e: data.update(key=e.value))
                            ui.input("Fabricante", value=data["manufacturer"]).props("outlined").classes("w-full q-my-xs") \
                                .on("blur", lambda e: data.update(manufacturer=e.value))
                            ui.input("Modelo / Descrição", value=data["model"]).props("outlined").classes("w-full q-my-xs") \
                                .on("blur", lambda e: data.update(model=e.value))
                            ui.input("Diâmetro do Furo (mm)", value=str(data["hole_diameter_mm"])).props("outlined type=number").classes("w-full q-my-xs") \
                                .on("blur", lambda e: data.update(hole_diameter_mm=float(e.value or 47)))
                            ui.input("Profundidade (mm)", value=str(data["depth_mm"])).props("outlined type=number").classes("w-full q-my-xs") \
                                .on("blur", lambda e: data.update(depth_mm=float(e.value or 35)))
                            ui.input("Preço unitário (R$)", value=str(data["price_brl"])).props("outlined type=number").classes("w-full q-my-xs") \
                                .on("blur", lambda e: data.update(price_brl=float(e.value or 0)))
                            ui.input("Notas", value=data["notes"]).props("outlined").classes("w-full q-my-xs") \
                                .on("blur", lambda e: data.update(notes=e.value))

                            def _save_b():
                                k = data["key"].strip()
                                if not k:
                                    ui.notify("Key é obrigatória", type="negative")
                                    return
                                nb = BorneSpec(
                                    key=k, manufacturer=data["manufacturer"], model=data["model"],
                                    hole_diameter_mm=data["hole_diameter_mm"], depth_mm=data["depth_mm"],
                                    price_brl=data["price_brl"] or None, notes=data["notes"],
                                    step_model_path=b_spec.step_model_path,
                                    step_model_offset_x=b_spec.step_model_offset_x,
                                    step_model_offset_y=b_spec.step_model_offset_y,
                                    step_model_offset_z=b_spec.step_model_offset_z,
                                    step_model_rotation_x=b_spec.step_model_rotation_x,
                                    step_model_rotation_y=b_spec.step_model_rotation_y,
                                    step_model_rotation_z=b_spec.step_model_rotation_z,
                                )
                                save_borne(nb)
                                ui.notify(f"Borne '{k}' salvo!", type="positive")
                                d.close()
                                _navigate("/drivers")

                            with ui.row().classes("gap-2 justify-end w-full q-mt-md"):
                                ui.button("Cancelar", on_click=d.close).props("flat")
                                ui.button("Salvar", on_click=_save_b, icon="save").props("color=positive")
                        d.open()

                    def _confirm_b_delete(k: str):
                        def do_del():
                            delete_borne(k)
                            ui.notify(f"Borne '{k}' removido!", type="positive")
                            d.close()
                            _navigate("/drivers")
                        with ui.dialog() as d, ui.card().props("flat bordered"):
                            ui.label(f"Excluir borne '{k}'?").classes("text-base")
                            with ui.row().classes("gap-2 q-mt-md"):
                                ui.button("Cancelar", on_click=d.close).props("flat")
                                ui.button("Excluir", on_click=do_del, icon="delete").props("color=negative")
                        d.open()

                    def _remove_borne_model(k: str):
                        b = load_all_bornes().get(k)
                        if b and b.step_model_path:
                            mp = _STEP_ELEMENTS_DIR / b.step_model_path
                            if mp.exists():
                                try: mp.unlink()
                                except OSError: pass
                            b.step_model_path = None
                            save_borne(b)
                            ui.notify("Modelo 3D do borne removido", type="positive")
                            _navigate("/drivers")

                    with ui.row().classes("w-full items-center justify-between q-mb-md"):
                        with ui.column().classes("gap-0"):
                            ui.label("Catálogo de Bornes / Terminais").classes("text-xl font-bold")
                            ui.label("Terminais do painel traseiro e seus furos passantes para montagem.").classes("text-sm text-gray-400")
                        ui.button("Novo Borne", on_click=lambda: _open_borne_dlg(),
                                  icon="add").props("color=primary unelevated")

                    bornes = load_all_bornes()
                    for b_key, b_spec in sorted(bornes.items()):
                        with ui.card().props("flat bordered").classes("w-full"):
                            with ui.row().classes("items-center justify-between w-full"):
                                with ui.column().classes("gap-0"):
                                    ui.label(f"{b_spec.manufacturer} {b_spec.model}").classes("text-sm font-bold text-primary")
                                    ui.label(f"Key: {b_key} | Furo: Ø{b_spec.hole_diameter_mm:.1f} mm | Prof: {b_spec.depth_mm} mm").classes("text-xs text-gray-400")
                                with ui.row().classes("gap-1 items-center"):
                                    if b_spec.price_brl:
                                        ui.label(f"R$ {b_spec.price_brl:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")).classes("text-xs font-bold text-green-700 q-mr-md")
                                    b_path = b_spec.step_model_path or ""
                                    b_full = (_STEP_ELEMENTS_DIR / b_path) if b_path else None
                                    has_bm = b_full is not None and b_full.exists()
                                    if has_bm:
                                        ui.icon("check_circle", size="14px").classes("text-green-600")
                                        ui.label("3D").classes("text-xs text-green-600")
                                        ui.button(icon="delete_outline", on_click=lambda bk=b_key: _remove_borne_model(bk))\
                                            .props("dense outline size=sm color=negative title='Remover modelo 3D'")
                                    else:
                                        ui.label("s/ 3D").classes("text-xs text-gray-400")
                                    ui.button(icon="tune", on_click=lambda bk=b_key: _adjust_element_model(bk, "bornes"))\
                                        .props("dense outline size=sm color=primary title='Ajustar posicao/rotacao'")
                                    _plus_upload(b_key, "bornes")
                                    ui.button(on_click=lambda bk=b_key: _open_borne_dlg(bk),
                                              icon="edit").props("dense outline size=sm title='Editar borne'")
                                    ui.button(on_click=lambda bk=b_key: _confirm_b_delete(bk),
                                              icon="delete").props("dense outline size=sm color=negative title='Excluir'")

                with ui.tab_panel(t_prices):
                    from config.price_db import load_all_prices, save_price, PriceSpec
                    with ui.row().classes("w-full items-center justify-between q-mb-md"):
                        with ui.column().classes("gap-0"):
                            ui.label("Preços e Insumos do Projeto").classes("text-xl font-bold")
                            ui.label("Valores unitários de referência para estimativa de custos no Dossiê.").classes("text-sm text-gray-400")

                    def _open_price_edit_dialog(key: str, spec: PriceSpec):
                        with ui.dialog() as d, ui.card().props("flat bordered").classes("p-6 w-[420px]"):
                            ui.label("Editar Preço").classes("text-lg font-bold text-primary")
                            ui.label(spec.label).classes("text-sm font-medium text-gray-700 q-mt-sm")
                            ui.label(f"{key} — {spec.unit}").classes("text-xs text-gray-400 q-mb-md")
                            inp = ui.input(
                                "Preço (R$)",
                                value=f"{spec.price_brl:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."),
                            ).props("outlined dense style=max-width:200px")

                            def _save_pr(k=key, s=spec, v=inp):
                                try:
                                    val = float(v.value.replace(".", "").replace(",", "."))
                                except (ValueError, TypeError):
                                    ui.notify(f"Preço inválido para '{s.label}'", type="negative")
                                    return
                                save_price(PriceSpec(key=k, label=s.label, unit=s.unit, price_brl=val))
                                ui.notify(f"'{s.label}' atualizado!", type="positive")
                                d.close()
                                _navigate("/drivers")

                            with ui.row().classes("gap-2 justify-end w-full q-mt-md"):
                                ui.button("Cancelar", on_click=d.close).props("flat")
                                ui.button("Salvar", on_click=_save_pr, icon="save").props("color=positive")
                        d.open()

                    prices = load_all_prices()
                    for p_key, p_spec in sorted(prices.items()):
                        with ui.card().props("flat bordered").classes("w-full"):
                            with ui.row().classes("items-center justify-between w-full"):
                                with ui.column().classes("gap-0 flex-1"):
                                    ui.label(p_spec.label).classes("text-sm font-bold text-primary")
                                    ui.label(f"{p_key} — {p_spec.unit}").classes("text-xs text-gray-400")
                                with ui.row().classes("items-center gap-3"):
                                    ui.label(f"R$ {p_spec.price_brl:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")).classes("text-sm font-bold")
                                    ui.button(on_click=lambda k=p_key, s=p_spec: _open_price_edit_dialog(k, s), icon="edit").props("dense outline size=sm color=primary title='Editar preço'")

                with ui.tab_panel(t_amps):
                    from config.amp_db import list_amplifiers, get_amplifier, load_user_amplifiers, save_amplifier, AmplifierSpec
                    with ui.row().classes("w-full items-center justify-between q-mb-md"):
                        with ui.column().classes("gap-0"):
                            ui.label("Amplificadores Cadastrados").classes("text-xl font-bold")
                            ui.label("Presets de hardware (gerenciados na aba Amplificação/Eletrônica do perfil).").classes("text-sm text-gray-400")
                        ui.button("Novo Amplificador", on_click=lambda: _open_amp_dlg(),
                                  icon="add").props("color=primary unelevated")

                    def _open_amp_dlg(existing_name: str | None = None):
                        cur = get_amplifier(existing_name) if existing_name else None
                        a_spec = cur or AmplifierSpec(
                            name="", channels=2, power_w=100.0, target_voltage_v=30.0,
                            amp_class="D", efficiency=0.9, description="",
                        )
                        with ui.dialog() as d, ui.card().props("flat bordered").classes("p-6 w-[520px]"):
                            ui.label("Editar Amplificador" if existing_name else "Novo Amplificador").classes("text-lg font-bold text-primary")
                            ui.separator().classes("q-my-sm")
                            f_name = ui.input("Nome do modelo / preset", value=a_spec.name).props("outlined dense")
                            ui.label("Para criar um novo preset, digite o nome do modelo (ex: 'TPA3116 2.1').").classes("text-xs text-gray-400 q-mt-xs")
                            f_chan = ui.input("Canais amplificados", value=str(a_spec.channels)).props("outlined dense type=number")
                            f_pow = ui.input("Potência RMS/canal (W)", value=f"{a_spec.power_w:g}").props("outlined dense type=number")
                            f_vol = ui.input("Tensão alvo (V)", value=f"{a_spec.target_voltage_v:g}").props("outlined dense type=number")
                            f_cls = ui.select(["A", "AB", "D"], value=a_spec.amp_class, label="Classe de operação").props("outlined dense")
                            f_eff = ui.input("Eficiência (0–1)", value=f"{a_spec.efficiency:g}").props("outlined dense type=number")
                            f_desc = ui.input("Descrição", value=a_spec.description).props("outlined dense")
                            f_path = ui.input("Arquivo do preset (opcional)", value="").props("outlined dense").classes("hidden")

                            def _save_amp(existing=existing_name, dlg=d, name_=f_name, chan_=f_chan, pow_=f_pow,
                                          vol_=f_vol, cls_=f_cls, eff_=f_eff, desc_=f_desc):
                                try:
                                    ch = int(chan_.value or 0)
                                    pw = float(pow_.value or 0)
                                    vv = float(vol_.value or 0)
                                    ef = float(eff_.value or 0.9)
                                    if ch <= 0 or pw <= 0:
                                        raise ValueError
                                except ValueError:
                                    ui.notify("Canais e potência devem ser números positivos.", type="negative")
                                    return
                                nm = (name_.value or "").strip() if not existing else (existing or "").strip()
                                if not nm:
                                    ui.notify("Nome do amplificador é obrigatório.", type="negative")
                                    return
                                if 0 < ef > 1:
                                    ui.notify("Eficiência deve estar entre 0 e 1.", type="negative")
                                    return
                                spec = AmplifierSpec(name=nm, channels=ch, power_w=pw, target_voltage_v=vv,
                                                     amp_class=cls_.value or "D", efficiency=ef, description=desc_.value or "")
                                if save_amplifier(spec) is None:
                                    ui.notify(f"'{nm}' é um preset padrão e não pode ser substituído.", type="negative")
                                    return
                                ui.notify(f"Amplificador '{nm}' salvo!", type="positive")
                                dlg.close()
                                _navigate("/drivers")

                            with ui.row().classes("gap-2 justify-end w-full q-mt-md"):
                                ui.button("Cancelar", on_click=d.close).props("flat")
                                ui.button("Salvar", on_click=_save_amp, icon="save").props("color=positive")
                        d.open()

                    def _confirm_amp_delete(name: str):
                        from config.amp_db import is_builtin_amplifier, delete_amplifier
                        if is_builtin_amplifier(name):
                            ui.notify("Presets padrão não podem ser removidos.", type="warning")
                            return
                        with ui.dialog() as d, ui.card().props("flat bordered").classes("p-6"):
                            ui.label(f"Excluir amplificador '{name}'?").classes("text-base font-bold")
                            ui.label("O preset será removido da base de amplificadores.").classes("text-sm text-gray-400 q-mt-sm")
                            with ui.row().classes("gap-2 justify-end w-full q-mt-md"):
                                ui.button("Cancelar", on_click=d.close).props("flat")
                                ui.button("Excluir", on_click=lambda: (delete_amplifier(name), d.close(), _navigate("/drivers"))).props("color=negative")
                        d.open()

                    for name in list_amplifiers():
                        amp = get_amplifier(name)
                        if amp:
                            with ui.card().props("flat bordered").classes("w-full"):
                                with ui.row().classes("items-center justify-between w-full"):
                                    with ui.column().classes("gap-0"):
                                        ui.label(amp.name).classes("text-sm font-bold text-primary")
                                        ui.label(f"Canais: {amp.channels} | Potência: {amp.power_w} W/canal | Classe: {amp.amp_class} | Eficiência: {int(amp.efficiency*100)}%").classes("text-xs text-gray-400")
                                    with ui.row().classes("gap-1 items-center"):
                                        if amp.description:
                                            ui.label(amp.description).classes("text-xs text-gray-500 q-mr-md")
                                        ui.button(icon="edit", on_click=lambda n=name: _open_amp_dlg(n))\
                                            .props("dense outline size=sm title='Editar amplificador'")
                                        ui.button(icon="delete", on_click=lambda n=name: _confirm_amp_delete(n))\
                                            .props("dense outline size=sm color=negative title='Excluir amplificador'")


@ui.page("/driver_new")
def driver_new():
    _header("AuroraCAD — Novo Driver")
    with ui.row().classes("w-full items-stretch"):
        _sidebar()
        with ui.column().classes("flex-1 p-6 gap-4"):
            with ui.card().props("flat bordered").classes("w-full max-w-2xl"):
                ui.label("Novo Driver").classes("text-base font-bold")
                ui.label("Preencha os parâmetros Thiele-Small do driver.").classes("text-sm text-gray-400 q-mt-sm")
                ui.separator().classes("q-my-sm")

                data = {}

                def bind(field, label, default=""):
                    inp = ui.input(label, value=default).props("outlined").classes("w-full")
                    inp.on("blur", lambda e, f=field: data.__setitem__(f, e.value))
                    return inp

                def bind_float(field, label, default="0"):
                    inp = ui.input(label, value=str(default)).props("outlined").classes("w-full")
                    inp.on("blur", lambda e, f=field: data.__setitem__(f, float(e.value or 0)))
                    return inp

                def bind_int(field, label, default="0"):
                    inp = ui.input(label, value=str(default)).props("outlined").classes("w-full")
                    inp.on("blur", lambda e, f=field: data.__setitem__(f, int(e.value or 0)))
                    return inp

                with ui.row().classes("w-full gap-4"):
                    with ui.card().props("flat bordered").classes("flex-1"):
                        ui.label("Identificação").classes("text-base font-bold q-mb-sm")
                        bind("key", "Key (ex: DC160-8)")
                        bind("manufacturer", "Fabricante")
                        bind("model", "Modelo")
                        bind_float("diameter", "Diâmetro (polegadas, ex: 6.5)")
                    with ui.card().props("flat bordered").classes("flex-1"):
                        ui.label("Parâmetros TS").classes("text-base font-bold q-mb-sm")
                        bind_float("fs", "Fs (Hz)")
                        bind_float("qts", "Qts")
                        bind_float("qes", "Qes")
                        bind_float("qms", "Qms")
                        bind_float("vas", "Vas (L)")
                        bind_float("sd_cm2", "Sd (cm²)")
                with ui.row().classes("w-full gap-4"):
                    with ui.card().props("flat bordered").classes("flex-1"):
                        ui.label("Parâmetros Elétricos").classes("text-base font-bold q-mb-sm")
                        bind_float("xmax", "Xmax (mm)")
                        bind_float("re", "Re (ohms)")
                        bind_float("le", "Le (mH)")
                        bind_float("sensitivity", "Sensibilidade (dB)")
                        bind_int("power_rms", "Potência RMS (W)")
                        bind_float("impedance", "Impedância nominal (ohms)")
                    with ui.card().props("flat bordered").classes("flex-1"):
                        ui.label("Materiais / Notas").classes("text-base font-bold q-mb-sm")
                        bind("cone_material", "Material do cone")
                        bind("surround_material", "Material da suspensão")
                        bind("frame_material", "Material do quadro")
                        bind("notes", "Notas")
                    with ui.card().props("flat bordered").classes("flex-1"):
                        ui.label("Montagem / Usinagem").classes("text-base font-bold q-mb-sm")
                        bind_float("cutout_mm", "Furo passante Ø (mm)")
                        bind_float("faceplate_diameter_mm", "Diâmetro externo Ø (mm)")
                        bind_float("recess_depth_mm", "Profundidade do rebaixo (mm)")
                        bind_float("screw_pcd_mm", "PCD parafusos (mm)")
                        bind("screw_size", "Parafuso (ex: M3)")
                        bind_int("screw_count", "Qtde parafusos")
                        ui.checkbox("Requer rebaixo (recess) no MDF", value=True)\
                            .on("change", lambda e: data.__setitem__("recess_required", bool(e.value)))\
                            .props("dense")

                def save():
                    key = data.get("key", "").strip()
                    if not key:
                        ui.notify("Key é obrigatória", type="negative")
                        return
                    diam_val = data.get("diameter", 0)
                    try:
                        diam_str = f"{float(diam_val):.1f} in" if diam_val else ""
                    except (ValueError, TypeError):
                        diam_str = str(diam_val)
                    spec = DriverSpec(
                        key=key,
                        manufacturer=data.get("manufacturer", ""),
                        model=data.get("model", ""),
                        diameter=diam_str,
                        fs=float(data.get("fs", 0)),
                        qts=float(data.get("qts", 0)),
                        qes=float(data.get("qes", 0)),
                        qms=float(data.get("qms", 0)),
                        vas=float(data.get("vas", 0)),
                        sd_cm2=float(data.get("sd_cm2", 0)),
                        xmax=float(data.get("xmax", 0)),
                        re=float(data.get("re", 0)),
                        le=float(data.get("le", 0)),
                        sensitivity=float(data.get("sensitivity", 0)),
                        power_rms=int(data.get("power_rms", 0)),
                        impedance=float(data.get("impedance", 0)) or None,
                        cone_material=data.get("cone_material", ""),
                        surround_material=data.get("surround_material", ""),
                        frame_material=data.get("frame_material", ""),
                        notes=data.get("notes", ""),
                        cutout_mm=data.get("cutout_mm") or None,
                        faceplate_diameter_mm=data.get("faceplate_diameter_mm") or None,
                        recess_depth_mm=data.get("recess_depth_mm") or None,
                        recess_required=data.get("recess_required", True),
                        screw_pcd_mm=data.get("screw_pcd_mm") or None,
                        screw_size=data.get("screw_size") or None,
                        screw_count=data.get("screw_count") or None,
                    )
                    save_spec(spec)
                    ui.notify(f"Driver '{key}' salvo!", type="positive")
                    _navigate("/drivers")

                ui.button("Salvar", on_click=save, icon="save").props("color=positive").classes("w-full q-mt-md")


@ui.page("/driver_edit/{key}")
def driver_edit(key: str):
    specs = load_all_specs()
    spec = specs.get(key)
    if spec is None:
        ui.label("Driver não encontrado").classes("text-lg text-negative")
        ui.link("Voltar", "/drivers").classes("block q-mt-md")
        return

    _header(f"AuroraCAD — Editar {key}")
    with ui.row().classes("w-full items-stretch"):
        _sidebar()
        with ui.column().classes("flex-1 p-6 gap-4"):
            with ui.card().props("flat bordered").classes("w-full max-w-2xl"):
                ui.label(f"Editar {key}").classes("text-base font-bold")
                ui.separator().classes("q-my-sm")

                data = {}

                def bind(field, label, default=""):
                    inp = ui.input(label, value=str(default)).props("outlined").classes("w-full")
                    inp.on("blur", lambda e, f=field: data.__setitem__(f, e.value))
                    return inp

                def bind_float(field, label, default=0):
                    inp = ui.input(label, value=str(default)).props("outlined").classes("w-full")
                    inp.on("blur", lambda e, f=field: data.__setitem__(f, float(e.value or 0)))
                    return inp

                def bind_int(field, label, default=0):
                    inp = ui.input(label, value=str(default)).props("outlined").classes("w-full")
                    inp.on("blur", lambda e, f=field: data.__setitem__(f, int(e.value or 0)))
                    return inp

                with ui.row().classes("w-full gap-4"):
                    with ui.card().props("flat bordered").classes("flex-1"):
                        ui.label("Identificação").classes("text-base font-bold q-mb-sm")
                        bind("manufacturer", "Fabricante", spec.manufacturer)
                        bind("model", "Modelo", spec.model)
                        bind("diameter", "Diâmetro", spec.diameter)
                    with ui.card().props("flat bordered").classes("flex-1"):
                        ui.label("Parâmetros TS").classes("text-base font-bold q-mb-sm")
                        bind_float("fs", "Fs (Hz)", spec.fs)
                        bind_float("qts", "Qts", spec.qts)
                        bind_float("qes", "Qes", spec.qes)
                        bind_float("qms", "Qms", spec.qms)
                        bind_float("vas", "Vas (L)", spec.vas)
                        bind_float("sd_cm2", "Sd (cm²)", spec.sd_cm2)
                with ui.row().classes("w-full gap-4"):
                    with ui.card().props("flat bordered").classes("flex-1"):
                        ui.label("Elétricos").classes("text-base font-bold q-mb-sm")
                        bind_float("xmax", "Xmax (mm)", spec.xmax)
                        bind_float("re", "Re (ohms)", spec.re)
                        bind_float("le", "Le (mH)", spec.le)
                        bind_float("sensitivity", "Sensibilidade (dB)", spec.sensitivity)
                        bind_int("power_rms", "Potência RMS (W)", spec.power_rms)
                        bind_float("impedance", "Impedância (ohms)", spec.impedance or 0)
                    with ui.card().props("flat bordered").classes("flex-1"):
                        ui.label("Materiais / Notas").classes("text-base font-bold q-mb-sm")
                        bind("cone_material", "Material do cone", spec.cone_material)
                        bind("surround_material", "Suspensão", spec.surround_material)
                        bind("frame_material", "Quadro", spec.frame_material)
                        bind("notes", "Notas", spec.notes)
                    with ui.card().props("flat bordered").classes("flex-1"):
                        ui.label("Preço (referência)").classes("text-base font-bold q-mb-sm")
                        bind_float("price_brl", "Preço unitário (R$)", spec.price_brl or 0)
                    with ui.card().props("flat bordered").classes("flex-1"):
                        ui.label("Montagem / Usinagem").classes("text-base font-bold q-mb-sm")
                        bind_float("cutout_mm", "Furo passante Ø (mm)", spec.cutout_mm or 0)
                        bind_float("faceplate_diameter_mm", "Diâmetro externo Ø (mm)", spec.faceplate_diameter_mm or 0)
                        bind_float("recess_depth_mm", "Profundidade do rebaixo (mm)", spec.recess_depth_mm or 0)
                        bind_float("screw_pcd_mm", "PCD parafusos (mm)", spec.screw_pcd_mm or 0)
                        bind("screw_size", "Parafuso (ex: M3)", spec.screw_size or "")
                        bind_int("screw_count", "Qtde parafusos", spec.screw_count or 0)
                        ui.checkbox("Requer rebaixo (recess) no MDF", value=spec.recess_required)\
                            .on("change", lambda e: data.__setitem__("recess_required", bool(e.value)))\
                            .props("dense")

                def save():
                    diam = data.get("diameter", spec.diameter)
                    try:
                        f = float(diam)
                        diam = f"{f:.1f} in"
                    except (ValueError, TypeError):
                        pass
                    updated = DriverSpec(
                        key=key,
                        manufacturer=data.get("manufacturer", spec.manufacturer),
                        model=data.get("model", spec.model),
                        diameter=diam,
                        fs=float(data.get("fs", spec.fs)),
                        qts=float(data.get("qts", spec.qts)),
                        qes=float(data.get("qes", spec.qes)),
                        qms=float(data.get("qms", spec.qms)),
                        vas=float(data.get("vas", spec.vas)),
                        sd_cm2=float(data.get("sd_cm2", spec.sd_cm2)),
                        xmax=float(data.get("xmax", spec.xmax)),
                        re=float(data.get("re", spec.re)),
                        le=float(data.get("le", spec.le)),
                        sensitivity=float(data.get("sensitivity", spec.sensitivity)),
                        power_rms=int(data.get("power_rms", spec.power_rms)),
                        impedance=float(data.get("impedance", spec.impedance or 0)) or None,
                        cone_material=data.get("cone_material", spec.cone_material),
                        surround_material=data.get("surround_material", spec.surround_material),
                        frame_material=data.get("frame_material", spec.frame_material),
                        notes=data.get("notes", spec.notes),
                        price_brl=float(data.get("price_brl", spec.price_brl or 0)) or None,
                        cutout_mm=data.get("cutout_mm") or None,
                        faceplate_diameter_mm=data.get("faceplate_diameter_mm") or None,
                        recess_depth_mm=data.get("recess_depth_mm") or None,
                        recess_required=data.get("recess_required", spec.recess_required),
                        screw_pcd_mm=data.get("screw_pcd_mm") or None,
                        screw_size=data.get("screw_size") or None,
                        screw_count=data.get("screw_count") or None,
                    )
                    save_spec(updated)
                    ui.notify(f"Driver '{key}' atualizado!", type="positive")
                    _navigate("/drivers")

                ui.button("Salvar", on_click=save, icon="save").props("color=positive").classes("w-full q-mt-md")


@ui.page("/prices")
def prices_page():
    ui.navigate.to("/drivers")


# ── Elementos 3D (STEP/STL) ─────────────────────────────────────────────────────

_STEP_ELEMENTS_DIR = Path(__file__).parent / "models" / "step_elements"


@ui.page("/elements")
def elements_page():
    ui.navigate.to("/drivers")


_plus_seq = [0]


def _plus_upload(driver_key: str, category: str = "drivers"):
    """Upload icon (just the +, no border/rectangle). Native file picker via JS."""
    seq = _plus_seq[0]
    _plus_seq[0] += 1
    uid = f"fu_{seq}"
    ui.button(icon="add", on_click=lambda: ui.run_javascript(
        f"var i=document.createElement('input');i.type='file';"
        f"i.style='display:none';document.body.appendChild(i);"
        f"i.onchange=function(){{if(!this.files.length)return;"
        f"document.body.removeChild(i);"
        f"var fd=new FormData();fd.append('file',this.files[0]);"
        f"fd.append('driver_key','{driver_key}');"
        f"fd.append('category','{category}');"
        f"fetch('/api/upload_model',{{method:'POST',body:fd}})"
        f".then(function(r){{return r.json();}})"
        f".then(function(d){{if(d.status==='ok')window.location.href='/drivers';else alert('Erro: '+JSON.stringify(d));}})"
        f".catch(function(e){{alert('Falha: '+e.message);}});"
        f"}};i.click();"
    )).props("dense outline size=sm color=primary title='Upload STEP/STL'")


def _upload_element_model(e, driver_key: str):
    """Handle STEP/STL upload for a driver."""
    _STEP_ELEMENTS_DIR.mkdir(parents=True, exist_ok=True)
    ext = Path(e.name).suffix.lower()
    dest = _STEP_ELEMENTS_DIR / f"{driver_key}{ext}"
    try:
        with open(dest, "wb") as f:
            f.write(e.content.read())
        from acoustic.driver_db import load_spec, save_spec
        spec = load_spec(next(Path(__file__).parent.parent.glob(f"drivers/{driver_key}.json")))
        spec.step_model_path = f"{driver_key}{ext}"
        save_spec(spec)
        ui.notify(f"Modelo 3D salvo: {dest.name}", type="positive")
        _navigate("/drivers")
    except Exception as ex:
        ui.notify(f"Erro ao salvar modelo: {ex}", type="negative")


def _upload_terminal_model(e):
    """Handle STEP/STL upload for the terminal."""
    _STEP_ELEMENTS_DIR.mkdir(parents=True, exist_ok=True)
    ext = Path(e.name).suffix.lower()
    dest = _STEP_ELEMENTS_DIR / f"terminal{ext}"
    try:
        with open(dest, "wb") as f:
            f.write(e.content.read())
        ui.notify(f"Modelo do terminal salvo: {dest.name}", type="positive")
        _navigate("/drivers")
    except Exception as ex:
        ui.notify(f"Erro ao salvar modelo: {ex}", type="negative")


def _remove_element_model(driver_key: str):
    """Remove the associated 3D model for a driver."""
    from acoustic.driver_db import load_all_specs, save_spec
    specs = load_all_specs()
    spec = specs.get(driver_key)
    if spec is None or not spec.step_model_path:
        ui.notify("Nenhum modelo associado", type="warning")
        return
    model_path = _STEP_ELEMENTS_DIR / spec.step_model_path
    try:
        if model_path.exists():
            model_path.unlink()
        spec.step_model_path = None
        save_spec(spec)
        ui.notify("Modelo removido", type="positive")
        _navigate("/drivers")
    except Exception as ex:
        ui.notify(f"Erro ao remover: {ex}", type="negative")


def _adjust_element_model(driver_key: str, category: str = "drivers"):
    """Open dialog to adjust position/rotation with a live 3D preview."""
    if category == "bornes":
        from config.components.borne_db import get_borne, save_borne
        spec = get_borne(driver_key)
        save_fn = save_borne
        not_found_msg = "Borne não encontrado"
    else:
        from acoustic.driver_db import load_all_specs, save_spec
        specs = load_all_specs()
        spec = specs.get(driver_key)
        save_fn = save_spec
        not_found_msg = "Driver não encontrado"

    if spec is None:
        ui.notify(not_found_msg, type="warning")
        return

    has_stl = bool(spec.step_model_path) and (_STEP_ELEMENTS_DIR / spec.step_model_path).exists()
    preview_cid = f"prev_{driver_key.replace('-', '_').replace('.', '_')}"
    preview_timer = [None]

    p = get_profile()
    sat_key = getattr(p, "satellite_driver", "") or "BOMBER6-100-4"
    sub_key = getattr(p, "subwoofer_driver", "") or "BOMBER10-4"
    tw_key = getattr(p, "tweeter_driver", "") or "BOMBER-TW-60-4"
    is_borne = category == "bornes"
    if driver_key == sub_key:
        _cab_for_driver = "sub"
    elif driver_key in (sat_key, tw_key):
        _cab_for_driver = "sat"
    elif is_borne:
        # Borne do sistema — montado na traseira de TODAS as caixas. O contexto
        # default é o subwoofer (duas câmaras = dois bornes); o usuário pode
        # escolher outra caixa no seletor do diálogo.
        _cab_for_driver = "sub"
    else:
        _cab_for_driver = None
    # Holder mutável — o seletor "Caixa de contexto" (bornes) altera [0] em runtime
    _cab_holder = [_cab_for_driver]

    def _ctx_mode():
        val = ctx_radio.value
        return "none" if val == "comp" else val

    def _src_mode():
        return src_radio.value

    def _adj_fields(mode: str) -> tuple:
        """Field names for offset/rotation adjustments of a given source mode.

        The generic placeholder (build_generic_driver_3d/borne_3d) and the real
        STEP/STL have DIFFERENT coordinate origins, so they need independent
        adjustment values. "stl" -> step_model_*; "generic" -> generic_*.
        """
        prefix = "generic" if mode == "generic" else "step_model"
        return (f"{prefix}_offset_x", f"{prefix}_offset_y", f"{prefix}_offset_z",
                f"{prefix}_rotation_x", f"{prefix}_rotation_y", f"{prefix}_rotation_z")

    def _get_adj(mode: str, field: str) -> float:
        v = getattr(spec, field)
        if v is None and field == "step_model_offset_x":
            v = spec.step_model_offset_mm
        return v or 0

    def _read_vals():
        return (sx.value, sy.value, sz.value, rx.value, ry.value, rz.value, _src_mode(), _ctx_mode())

    def _preview_url(cache_bust: bool = False):
        ox_v, oy_v, oz_v, rx_v, ry_v, rz_v, src, ctx = _read_vals()
        if ctx == "mdf":
            return ""  # Apenas MDF — no element preview needed
        url = f"/api/preview_element/{driver_key}?category={category}"
        if ctx != "none" and _cab_holder[0] is not None:
            url += f"&cab={_cab_holder[0]}"
        url += f"&ox={ox_v}&oy={oy_v}&oz={oz_v}&rx={rx_v}&ry={ry_v}&rz={rz_v}&mode={src}"
        if cache_bust:
            url += f"&v={int(time.time() * 1000)}"
        return url

    def _box_url(cache_bust: bool = False):
        ctx = _ctx_mode()
        if ctx == "none" or _cab_for_driver is None:
            return ""
        url = f"/api/preview_box/{_cab_holder[0]}"
        if cache_bust:
            url += f"?v={int(time.time() * 1000)}"
        return url

    def _initial_preview():
        ctx = _ctx_mode()
        box = _box_url()
        elem = _preview_url()
        if ctx != "none" and box:
            ui.run_javascript(
                _stl_viewer_js(preview_cid, box, elem if ctx == "full" else "", False, preserve_frame=True))
        else:
            ui.run_javascript(_stl_viewer_js(preview_cid, elem, "", True))

    def _refresh_preview():
        ctx = _ctx_mode()
        if ctx == "full":
            ui.run_javascript(
                f"if (window.setElementsUrl_{preview_cid}) "
                f"window.setElementsUrl_{preview_cid}('{_preview_url(cache_bust=True)}');")
        elif ctx == "mdf":
            ui.run_javascript(
                f"if (window.setElementsUrl_{preview_cid}) "
                f"window.setElementsUrl_{preview_cid}('');")
        else:
            ui.run_javascript(
                f"if (window.setStlUrl_{preview_cid}) "
                f"window.setStlUrl_{preview_cid}('{_preview_url(cache_bust=True)}');")

    def _on_context_change():
        ctx = _ctx_mode()
        box = _box_url()
        elem = _preview_url()
        if ctx == "none":
            ui.run_javascript(
                f"if (window.setScene_{preview_cid}) "
                f"window.setScene_{preview_cid}('{elem}', '', 'gray');")
        elif ctx == "mdf":
            ui.run_javascript(
                f"if (window.setScene_{preview_cid}) "
                f"window.setScene_{preview_cid}('{box}', '', 'mdf');")
        else:
            ui.run_javascript(
                f"if (window.setScene_{preview_cid}) "
                f"window.setScene_{preview_cid}('{box}', '{elem}', 'mdf');")

    def _schedule_preview():
        if preview_timer[0] is not None:
            try: preview_timer[0].deactivate()
            except RuntimeError: pass
        preview_timer[0] = ui.timer(0.3, _refresh_preview, once=True, active=True)

    def _on_src_change():
        # Switched between placeholder ("generic") and real model ("stl") — reload
        # the sliders from that mode's own stored adjustments (different origins).
        mode = _src_mode()
        for s, fld in zip((sx, sy, sz, rx, ry, rz), _adj_fields(mode)):
            s.value = _get_adj(mode, fld)
        _schedule_preview()

    with ui.dialog() as d, ui.card().props("flat bordered").classes("p-0 w-[860px] max-w-[94vw]")\
            .style("max-height: 92vh; overflow-y: auto;") as dlg_card:
        with ui.column().classes("w-full gap-0"):
            with ui.row().classes("items-center justify-between w-full q-px-md q-pt-md q-pb-sm"):
                ui.label(f"Ajustar: {spec.manufacturer} {spec.model}").classes("text-base font-bold text-primary")
                ui.button(on_click=d.close, icon="close").props("flat dense round size=sm")

            with ui.column().classes("w-full q-px-md").style("box-sizing: border-box;"):
                with ui.element("div").classes("w-full").style(
                    "height:340px; position:relative; overflow:hidden; box-sizing:border-box;"
                    "border:2px solid #cbd5e1; border-radius:10px; background:#f8fafc;"
                    "box-shadow: inset 0 1px 3px rgba(0,0,0,0.06);"):
                    ui.html(f'<div id="{preview_cid}" style="width:100%;height:100%;position:relative"></div>')

            with ui.column().classes("w-full gap-3 q-pa-md"):
                with ui.row().classes("w-full items-center gap-4"):
                    ui.label("Fonte do modelo 3D").classes("text-xs font-bold text-gray-600")
                    src_opts = {"generic": "Imagem padrão", "stl": "Arquivo STL"}
                    if not has_stl:
                        src_opts = {"generic": "Imagem padrão"}
                    src_radio = ui.radio(src_opts, value="stl" if has_stl else "generic",
                                         on_change=_on_src_change).props("inline dense")
                    if not has_stl:
                        ui.label("Nenhum STEP/STL carregado — usando o placeholder paramétrico.")\
                            .classes("text-xs text-gray-400 italic")

                with ui.row().classes("w-full items-center gap-4"):
                    ui.label("Contexto").classes("text-xs font-bold text-gray-600")
                    ctx_opts = {"mdf": "Apenas MDF", "comp": "Componente", "full": "Caixa completa"}
                    ctx_radio = ui.radio(ctx_opts, value="full",
                                         on_change=_on_context_change).props("inline dense")
                    if _cab_for_driver is not None:
                        ui.label("Caixa MDF ao redor do driver (verificar posição no rebaixo).")\
                            .classes("text-xs text-gray-400 italic")
                    else:
                        ui.label("Driver não usado pelo perfil atual — sem contexto de caixa.")\
                            .classes("text-xs text-gray-400 italic")

                if is_borne:
                    with ui.row().classes("w-full items-center gap-4"):
                        ui.label("Caixa de contexto").classes("text-xs font-bold text-gray-600")
                        _cab_opts = {"sub": "Subwoofer", "sat": "Satélite", "cen": "Central", "atm": "Atmos"}
                        _cab_sel = ui.select(_cab_opts, value=_cab_holder[0]).props("dense")

                        def _apply_box_ctx():
                            _cab_holder[0] = _cab_sel.value
                            _on_context_change()

                        _cab_sel.on("update:model-value", lambda e: _apply_box_ctx())
                        ui.label("Borne do sistema — escolha a caixa para inspecionar a montagem.")\
                            .classes("text-xs text-gray-400 italic")

                with ui.row().classes("w-full gap-6 items-start"):
                    # Offset sliders (mode-aware: step_model_* for STL, generic_* for placeholder)
                    with ui.column().classes("flex-1 gap-4"):
                        ui.label("Offset (mm)").classes("text-xs font-bold text-gray-600")
                        for label, field, min_v, max_v, step in [
                            ("X", "offset_x", -100, 100, 1),
                            ("Y", "offset_y", -100, 100, 1),
                            ("Z", "offset_z", -100, 100, 1),
                        ]:
                            attr = _adj_fields(_src_mode())[{"offset_x": 0, "offset_y": 1, "offset_z": 2}[field]]
                            with ui.row().classes("items-center gap-2 w-full q-py-xs"):
                                ui.label(label).classes("text-xs text-gray-500 w-[12px]")
                                s = ui.slider(min=min_v, max=max_v, step=step, value=_get_adj(_src_mode(), attr))\
                                    .props('dense :label="false"').classes("flex-1").on("change", _schedule_preview)
                                ui.label().bind_text_from(s, 'value', lambda v: f"{v:.0f}").classes("text-xs font-mono w-[40px]")
                            if label == "X":
                                sx = s
                            elif label == "Y":
                                sy = s
                            else:
                                sz = s

                    # Rotation sliders (mode-aware)
                    with ui.column().classes("flex-1 gap-4"):
                        ui.label("Rotacao (graus)").classes("text-xs font-bold text-gray-600")
                        for label, field, min_v, max_v, step in [
                            ("X", "rotation_x", -180, 180, 5),
                            ("Y", "rotation_y", -180, 180, 5),
                            ("Z", "rotation_z", -180, 180, 5),
                        ]:
                            attr = _adj_fields(_src_mode())[{"rotation_x": 3, "rotation_y": 4, "rotation_z": 5}[field]]
                            with ui.row().classes("items-center gap-2 w-full q-py-xs"):
                                ui.label(label).classes("text-xs text-gray-500 w-[12px]")
                                s = ui.slider(min=min_v, max=max_v, step=step, value=_get_adj(_src_mode(), attr))\
                                    .props('dense :label="false"').classes("flex-1").on("change", _schedule_preview)
                                ui.label().bind_text_from(s, 'value', lambda v: f"{v:.0f}").classes("text-xs font-mono w-[40px]")
                            if label == "X":
                                rx = s
                            elif label == "Y":
                                ry = s
                            else:
                                rz = s

                def _save():
                    try:
                        fields = _adj_fields(_src_mode())
                        for fld, val in zip(fields, (sx.value, sy.value, sz.value, rx.value, ry.value, rz.value)):
                            setattr(spec, fld, val if val else None)
                        save_fn(spec)
                        ui.notify("Ajustes salvos! Regere os STLs.", type="positive")
                        d.close()
                    except Exception as ex:
                        ui.notify(f"Erro: {ex}", type="negative")

                with ui.row().classes("gap-2 justify-end w-full q-mt-sm"):
                    ui.button("Cancelar", on_click=d.close).props("flat")
                    ui.button("Salvar", on_click=_save, icon="save").props("color=positive")

        d.on('open', lambda: ui.timer(0.5, _initial_preview, once=True))
    d.open()
    # O evento 'open' NÃO dispara para aberturas programáticas (d.open() sopra o
    # valor ao cliente); sem a chamada direta o preview nunca era injetado e o
    # diálogo ficava em branco. waitStl aguarda o contêiner ficar visível.
    _initial_preview()


# ── Dialogs ───────────────────────────────────────────────────────────────────

def _confirm_delete(name: str):
    def do_delete():
        global current_profile_name, current_profile
        delete_profile(name)
        if current_profile_name == name:
            _load_profile("default")
        ui.notify("Perfil removido! Voltando para default.", type="positive")
        d.close()
        _navigate("/profiles")
    with ui.dialog() as d, ui.card().props("flat bordered"):
        ui.label(f"Excluir '{name}'?").classes("text-base")
        ui.label("Esta ação não pode ser desfeita.").classes("text-sm text-gray-400 q-my-sm")
        with ui.row().classes("gap-2"):
            ui.button("Cancelar", on_click=d.close).props("flat")
            ui.button("Excluir", on_click=do_delete, icon="delete").props("color=negative")
    d.open()


def _clone_profile(name: str):
    def do_clone(new_name: str):
        if not new_name:
            ui.notify("Informe um nome", type="negative")
            return
        if profile_exists(new_name):
            ui.notify(f"Perfil '{new_name}' já existe", type="warning")
            return
        duplicate_profile(name, new_name)
        ui.notify(f"Perfil clonado como '{new_name}'!", type="positive")
        d.close()
        _navigate("/profiles")
    with ui.dialog() as d, ui.card().props("flat bordered"):
        ui.label(f"Clonar '{name}'").classes("text-base")
        ui.label("Novo nome para a cópia:").classes("text-sm text-gray-400 q-mt-sm")
        inp = ui.input("Nome", value=f"{name} 2").props("outlined").classes("w-full q-mt-sm")
        with ui.row().classes("gap-2 q-mt-md"):
            ui.button("Cancelar", on_click=d.close).props("flat")
            ui.button("Clonar", on_click=lambda: do_clone(inp.value.strip()),
                      icon="content_copy").props("color=primary")
    d.open()


def _rename_profile(old_name: str):
    def do_rename(new_name: str):
        if not new_name:
            ui.notify("Informe um nome", type="negative")
            return
        if new_name == old_name:
            d.close()
            return
        if profile_exists(new_name):
            ui.notify(f"Perfil '{new_name}' já existe", type="warning")
            return
        global current_profile_name, current_profile
        rename_profile(old_name, new_name)
        if current_profile_name == old_name:
            _load_profile(new_name)
        ui.notify(f"Perfil renomeado para '{new_name}'!", type="positive")
        d.close()
        _navigate("/profiles")
    with ui.dialog() as d, ui.card().props("flat bordered"):
        ui.label(f"Renomear '{old_name}'").classes("text-base")
        ui.label("Novo nome:").classes("text-sm text-gray-400 q-mt-sm")
        inp = ui.input("Nome", value=old_name).props("outlined").classes("w-full q-mt-sm")
        with ui.row().classes("gap-2 q-mt-md"):
            ui.button("Cancelar", on_click=d.close).props("flat")
            ui.button("Renomear", on_click=lambda: do_rename(inp.value.strip()),
                      icon="drive_file_rename_outline").props("color=primary")
    d.open()


def _confirm_driver_delete(key: str):
    def do_delete():
        ok = delete_spec(key)
        if ok:
            ui.notify(f"Driver '{key}' removido!", type="positive")
        else:
            ui.notify(f"Erro ao remover '{key}'", type="negative")
        d.close()
        _navigate("/drivers")
    with ui.dialog() as d, ui.card().props("flat bordered"):
        ui.label(f"Excluir driver '{key}'?").classes("text-base")
        ui.label("Esta ação não pode ser desfeita.").classes("text-sm text-gray-400 q-my-sm")
        with ui.row().classes("gap-2"):
            ui.button("Cancelar", on_click=d.close).props("flat")
            ui.button("Excluir", on_click=do_delete, icon="delete").props("color=negative")
    d.open()


def _apply_preset(name: str):
    if profile_exists(name):
        ui.notify(f"Perfil '{name}' já existe. Delete primeiro.", type="warning")
        return
    create_preset(name)
    _load_profile(name)
    ui.notify(f"Preset '{name}' aplicado!", type="positive")
    _navigate("/profiles")


# ── Dossier PDF Export ────────────────────────────────────────────────────────

def _export_dossier_pdf(d):
    from report.dossier import dossier_to_pdf
    out = OUTPUT_DIR / "relatorio_consolidado.pdf"
    out.parent.mkdir(parents=True, exist_ok=True)
    dossier_to_pdf(d, out)
    ui.download(out)
    ui.notify("Dossiê Consolidado gerado com sucesso com todos os desenhos técnicos apensados!", type="positive")


def _export_consolidated_all_formats():
    from config.profile import load_profile, profile_path
    from exporters.document_engine import build_consolidated_document, export_document_all_formats
    profile_name = _get_active_profile_name()
    profile = load_profile(profile_path(profile_name))
    doc = build_consolidated_document(profile)
    base_out = OUTPUT_DIR / "dossier" / "Dossie_Engenharia_Aurora_2.1"
    base_out.parent.mkdir(parents=True, exist_ok=True)
    export_document_all_formats(doc, base_out, profile_name=profile_name)
    ui.download(base_out.with_suffix(".pdf"))
    ui.notify("Dossiê completo gerado (.pdf, .txt, .md, .docx)!", type="positive")


# ── Startup ───────────────────────────────────────────────────────────────────

async def _cleanup_stale_clients():
    """Periodically remove handlers/queues for clients inactive > 10 min."""
    while True:
        now = time.time()
        stale = [cid for cid, t in list(_client_activity.items()) if now - t > 600]
        for cid in stale:
            _panel_action_handlers.pop(cid, None)
            _text_action_handlers.pop(cid, None)
            _panel_action_queue.pop(cid, None)
            _text_action_queue.pop(cid, None)
            _client_activity.pop(cid, None)
        await asyncio.sleep(120)


def on_startup():
    global current_profile_name, current_profile
    init_default_profile()
    current_profile_name = "default"
    current_profile = load_profile(profile_path("default"))
    asyncio.ensure_future(_cleanup_stale_clients())


ui.add_head_html("""
<style>
:root {
  --sidebar-bg: #1a1a2e;
  --sidebar-text: #d1d5db;
  --sidebar-icon: #d1d5db;
  --sidebar-hover: rgba(255,255,255,0.06);
  --border-color: #333;
  --header-label: #fff;

  /* Design tokens — cores semânticas */
  --ok: #2e7d32;
  --ok-bg: #e8f5e9;
  --warn: #f9a825;
  --warn-bg: #fff8e1;
  --crit: #c62828;
  --crit-bg: #ffebee;
  --info: #1976d2;
  --muted: #6b7280;
  --card-radius: 8px;
  --font-ui: 'Roboto', system-ui, -apple-system, sans-serif;
}
body.body--light {
  --sidebar-bg: #f0f2f5;
  --sidebar-text: #374151;
  --sidebar-icon: #6b7280;
  --sidebar-hover: rgba(0,0,0,0.04);
  --border-color: #d1d5db;
  --header-label: #1a1a2e;

  --ok-bg: #e8f5e9;
  --warn-bg: #fff8e1;
  --crit-bg: #ffebee;
}

/* Diagrama de status (barras de diagnóstico) */
.diag-meter {
  height: 6px;
  border-radius: 3px;
  background: var(--border-color);
  overflow: hidden;
  opacity: 0.7;
}
.diag-meter > span {
  display: block;
  height: 100%;
  border-radius: 3px;
}
.sidebar-bg { background: var(--sidebar-bg) !important; }
.nav-label { color: var(--sidebar-text) !important; }
.nav-icon { color: var(--sidebar-icon) !important; }
.nav-item:hover { background: var(--sidebar-hover) !important; }
.header-label { color: var(--header-label) !important; }
.border-bottom { border-bottom: 1px solid var(--border-color); }

/* Iguala tamanho dos botões de toolbar com as tabs — escopo restrito à toolbar */
#configure-toolbar .toolbar-btn.q-btn { min-height: 48px !important; padding: 0 10px !important; }
#configure-toolbar .toolbar-btn.q-btn .q-btn__content span { font-size: 11px !important; }
#configure-toolbar .toolbar-btn.q-btn .q-btn__content .q-icon { font-size: 18px !important; }

/* Card dos botões — mesma altura dos status cards */
#configure-toolbar > .q-card:first-child { align-self: stretch; display: flex; align-items: center; padding: 12px 8px 0 8px !important; }
#viewer-toolbar > .q-card:first-child { align-self: stretch; display: flex; align-items: center; padding: 18px 8px 0 8px !important; }

/* Item ativo no sub-menu de Ajustar */
.ajustar-tab-active { background: rgba(0,0,0,0.08) !important; }
.ajustar-tab-active .nav-label { font-weight: 700 !important; color: var(--header-label) !important; }
.ajustar-tab-active .nav-icon { color: var(--header-label) !important; }
</style>
<script>
document.addEventListener('keydown', function(e) {
  if (e.ctrlKey && e.key === 'Enter') {
    e.preventDefault();
    var btn = document.querySelector('button[icon="play_arrow"]');
    if (btn) { btn.click(); if(window.$q) $q.notify({type:'positive', message:'Executando...', timeout:1000}); }
  }
  if (e.ctrlKey && e.key === '0') {
    e.preventDefault();
    if (typeof viewerReset === 'function') { viewerReset(); if(window.$q) $q.notify({type:'info', message:'Zoom redefinido', timeout:800}); }
    if (typeof confViewerReset === 'function') { confViewerReset(); if(window.$q) $q.notify({type:'info', message:'Zoom redefinido', timeout:800}); }
  }
  if (e.ctrlKey && e.key === 'f') {
    e.preventDefault();
    var inp = document.querySelector('input[placeholder="Buscar..."]');
    if (inp) { inp.focus(); inp.select(); if(window.$q) $q.notify({type:'info', message:'Busca ativada', timeout:800}); }
  }
  if (e.ctrlKey && e.key === 's') {
    e.preventDefault();
    var btn = document.querySelector('button[icon="save"]');
    if (btn) { btn.click(); if(window.$q) $q.notify({type:'positive', message:'Salvando...', timeout:1000}); }
  }
});
</script>
""", shared=True)

# ── Página de Análise Acústica (/acoustic) ────────────────────────────────────
# Substituto básico do REW: resposta em frequência, PEQ, sala, crossover.

_FREQ_CHART_JS = r"""
function drawFreqChart(canvasId, data) {
  var c = document.getElementById(canvasId);
  if (!c) return;
  var ctx = c.getContext('2d');
  var W = c.width = c.parentElement.clientWidth;
  var H = c.height = Math.max(320, c.parentElement.clientHeight);
  ctx.clearRect(0, 0, W, H);

  var pad = {l:55, r:20, t:30, b:40};
  var pw = W - pad.l - pad.r;
  var ph = H - pad.t - pad.b;

  var fMin = 20, fMax = 20000;
  var dbMin = -40, dbMax = 10;
  if (data.dbRange) { dbMin = data.dbRange[0]; dbMax = data.dbRange[1]; }

  function fx(f) { return pad.l + pw * (Math.log10(f/fMin) / Math.log10(fMax/fMin)); }
  function fy(db) { return pad.t + ph * (1 - (db - dbMin) / (dbMax - dbMin)); }

  var gridFreqs = [20,50,100,200,500,1000,2000,5000,10000,20000];
  ctx.strokeStyle = '#e5e7eb'; ctx.lineWidth = 0.5;
  gridFreqs.forEach(function(f) {
    if (f >= fMin && f <= fMax) {
      var x = fx(f);
      ctx.beginPath(); ctx.moveTo(x, pad.t); ctx.lineTo(x, pad.t+ph); ctx.stroke();
    }
  });
  var dbStep = 5;
  for (var di = 0; di <= Math.round((dbMax - dbMin) / dbStep); di++) {
    var d = Math.round(dbMin + di * dbStep);
    var y = fy(d);
    ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(pad.l+pw, y); ctx.stroke();
  }

  ctx.fillStyle = '#6b7280'; ctx.font = '11px monospace'; ctx.textAlign = 'center';
  gridFreqs.forEach(function(f) {
    if (f >= fMin && f <= fMax) ctx.fillText(f >= 1000 ? (f/1000)+'k' : f+'', fx(f), H - pad.b + 18);
  });
  ctx.textAlign = 'right';
  for (var di = 0; di <= Math.round((dbMax - dbMin) / dbStep); di++) {
    var d = Math.round(dbMin + di * dbStep);
    ctx.fillText(d+'', pad.l - 8, fy(d) + 4);
  }
  ctx.textAlign = 'center';
  ctx.fillText('Frequencia (Hz)', pad.l + pw/2, H - 5);
  ctx.save(); ctx.translate(12, pad.t + ph/2); ctx.rotate(-Math.PI/2);
  ctx.fillText('SPL (dB)', 0, 0); ctx.restore();

  function drawCurve(pts, color, width, dash) {
    ctx.strokeStyle = color; ctx.lineWidth = width || 2;
    if (dash) ctx.setLineDash(dash); else ctx.setLineDash([]);
    ctx.beginPath();
    var started = false;
    pts.forEach(function(p) {
      if (p[0] < fMin || p[0] > fMax) return;
      var x = fx(p[0]), y = fy(p[1]);
      if (!started) { ctx.moveTo(x, y); started = true; }
      else ctx.lineTo(x, y);
    });
    ctx.stroke(); ctx.setLineDash([]);
  }

  if (data.target) drawCurve(data.target, '#9ca3af', 1.5, [5,3]);
  if (data.response) drawCurve(data.response, '#2563eb', 2.5);
  if (data.corrected) drawCurve(data.corrected, '#16a34a', 2, [4,2]);
  if (data.measured) drawCurve(data.measured, '#f59e0b', 1.5);

  if (data.markers) {
    data.markers.forEach(function(m) {
      var x = fx(m.freq);
      ctx.strokeStyle = m.color || '#ef4444'; ctx.lineWidth = 1;
      ctx.setLineDash([3,3]);
      ctx.beginPath(); ctx.moveTo(x, pad.t); ctx.lineTo(x, pad.t+ph); ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = m.color || '#ef4444'; ctx.font = 'bold 11px monospace';
      ctx.textAlign = 'center';
      ctx.fillText(m.label, x, pad.t - 5);
    });
  }

  var ly = pad.t + 12;
  var legends = [];
  if (data.response) legends.push(['Resposta', '#2563eb']);
  if (data.target) legends.push(['Alvo', '#9ca3af']);
  if (data.corrected) legends.push(['Corrigida', '#16a34a']);
  if (data.measured) legends.push(['Medida', '#f59e0b']);
  ctx.font = '11px sans-serif'; ctx.textAlign = 'left';
  legends.forEach(function(l, i) {
    var lx = pad.l + 10 + i * 110;
    ctx.fillStyle = l[1];
    ctx.fillRect(lx, ly - 4, 14, 3);
    ctx.fillStyle = '#374151';
    ctx.fillText(l[0], lx + 18, ly);
  });
}
"""

_ROOM_MODES_JS = r"""
function drawRoomModes(canvasId, data) {
  var c = document.getElementById(canvasId);
  if (!c) return;
  var ctx = c.getContext('2d');
  var W = c.width = c.parentElement.clientWidth;
  var H = c.height = Math.max(260, c.parentElement.clientHeight);
  ctx.clearRect(0, 0, W, H);

  var pad = {l:50, r:20, t:20, b:40};
  var pw = W - pad.l - pad.r;
  var ph = H - pad.t - pad.b;
  var fMax = 300;

  function fx(f) { return pad.l + pw * (f / fMax); }

  ctx.strokeStyle = '#e5e7eb'; ctx.lineWidth = 0.5;
  for (var f = 0; f <= fMax; f += 50) {
    var x = fx(f);
    ctx.beginPath(); ctx.moveTo(x, pad.t); ctx.lineTo(x, pad.t+ph); ctx.stroke();
    ctx.fillStyle = '#6b7280'; ctx.font = '10px monospace'; ctx.textAlign = 'center';
    ctx.fillText(f+'', x, H - pad.b + 15);
  }
  ctx.fillText('Frequencia (Hz)', pad.l + pw/2, H - 5);

  var colors = {'width': '#3b82f6', 'length': '#ef4444', 'height': '#22c55e'};
  var labels = {'width': 'Largura', 'length': 'Comprimento', 'height': 'Altura'};
  var barH = 12;
  var yOff = pad.t + 10;

  ['width', 'length', 'height'].forEach(function(dim, di) {
    var modes = data[dim] || [];
    var by = yOff + di * (barH + 20);
    ctx.fillStyle = '#374151'; ctx.font = 'bold 11px sans-serif'; ctx.textAlign = 'left';
    ctx.fillText(labels[dim], pad.l, by - 2);
    modes.forEach(function(f) {
      if (f <= fMax) {
        var x = fx(f);
        ctx.fillStyle = colors[dim];
        ctx.globalAlpha = 0.7;
        ctx.fillRect(x - 2, by, 4, barH);
        ctx.globalAlpha = 1;
        ctx.fillStyle = '#374151'; ctx.font = '9px monospace'; ctx.textAlign = 'center';
        ctx.fillText(f.toFixed(0), x, by + barH + 10);
      }
    });
  });

  if (data.schroeder && data.schroeder <= fMax) {
    var sx = fx(data.schroeder);
    ctx.strokeStyle = '#a855f7'; ctx.lineWidth = 2; ctx.setLineDash([6,3]);
    ctx.beginPath(); ctx.moveTo(sx, pad.t); ctx.lineTo(sx, pad.t+ph); ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = '#a855f7'; ctx.font = 'bold 10px sans-serif'; ctx.textAlign = 'center';
    ctx.fillText('Schroeder ' + data.schroeder + ' Hz', sx, pad.t - 4);
  }
}
"""


@ui.page("/acoustic")
def acoustic_page():
    _header("AuroraCAD — Análise Acústica")
    with ui.row().classes("w-full items-stretch"):
        _sidebar()
        with ui.column().classes("flex-1 p-6 gap-4"):

            ui.label("Análise Acústica interativa").classes("text-xl font-bold")
            ui.label("Resposta em frequência, equalização PEQ, simulação de sala e rede crossover passiva — ferramentas de análise acústica para projeto de caixas").classes("text-sm text-gray-500")
            ui.separator()

            # Inject chart JS
            ui.add_body_html(f"<script>{_FREQ_CHART_JS}</script>")
            ui.add_body_html(f"<script>{_ROOM_MODES_JS}</script>")

            # ── Tabs ──────────────────────────────────────────────────────
            tabs = ui.tabs().classes("w-full")
            with tabs:
                t_resp = ui.tab("Resposta")
                t_peq = ui.tab("Equalização (PEQ)")
                t_sys = ui.tab("Sistema")
                t_measure = ui.tab("Medição")
                t_room = ui.tab("Sala")
                t_xo = ui.tab("Crossover")

            with ui.tab_panels(tabs, value=t_resp).classes("w-full"):

                # ── TAB 1: Resposta em Frequência ─────────────────────────
                with ui.tab_panel(t_resp):
                    ui.label("Simula a resposta em frequência de um driver em caixa selada. Selecione o driver, ajuste o volume interno e a curva alvo para visualizar Qtc, Fc e F3 no gráfico.").classes("text-xs text-gray-500 mb-2")
                    with ui.row().classes("w-full gap-4"):
                        # Controls
                        with ui.card().props("flat bordered").classes("w-[320px]"):
                            ui.label("Driver & Caixa").classes("text-sm font-bold")
                            ui.separator()
                            driver_select = ui.select(
                                [], label="Driver", value=None,
                                on_change=lambda e: _acoustic_update_response(chart_container, driver_select, volume_input, target_select, markers_container)
                            ).classes("w-full")
                            volume_input = ui.number(
                                label="Volume caixa (L)", value=13.0, min=1, max=200, step=0.5,
                                on_change=lambda e: _acoustic_update_response(chart_container, driver_select, volume_input, target_select, markers_container)
                            ).classes("w-full")
                            target_select = ui.select(
                                ["Nenhum", "Flat", "Harman", "House", "Home Theater"],
                                label="Curva alvo", value="Flat",
                                on_change=lambda e: _acoustic_update_response(chart_container, driver_select, volume_input, target_select, markers_container)
                            ).classes("w-full")
                            ui.separator()
                            markers_container = ui.column()
                            ui.button("Atualizar", icon="refresh",
                                      on_click=lambda: _acoustic_update_response(chart_container, driver_select, volume_input, target_select, markers_container)
                                      ).props("color=primary unelevated").classes("w-full")

                        # Chart
                        with ui.card().props("flat bordered").classes("flex-1"):
                            chart_container = ui.column().classes("w-full")
                            with chart_container:
                                ui.html(f'<div style="width:100%;height:380px"><canvas id="freq_chart" style="width:100%;height:100%"></canvas></div>')

                    # Init driver list
                    def _init_resp():
                        try:
                            from acoustic.driver_db import load_all_specs
                            specs = load_all_specs()
                            opts = {s.key: f"{s.manufacturer} {s.model} ({s.diameter})" for s in specs.values() if s.driver_type in ("woofer", "subwoofer")}
                            driver_select.options = opts
                            if opts:
                                first = list(opts.keys())[0]
                                driver_select.value = first
                        except Exception:
                            pass
                    _init_resp()

                # ── TAB 2: Equalização (PEQ) ─────────────────────────────
                with ui.tab_panel(t_peq):
                    ui.label("Gera filtros PEQ (parametric EQ) para equalizar a resposta do driver. O algoritmo detecta picos e regiões fora do alvo e propõe filtros PK/LS/HS com ganho, frequência e Q otimizados.").classes("text-xs text-gray-500 mb-2")
                    with ui.row().classes("w-full gap-4"):
                        with ui.card().props("flat bordered").classes("w-[360px]"):
                            ui.label("Equalização Paramétrica").classes("text-sm font-bold")
                            ui.separator()
                            peq_driver = ui.select([], label="Driver").classes("w-full")
                            peq_volume = ui.number(label="Volume (L)", value=13.0, min=1, max=200, step=0.5).classes("w-full")
                            peq_target = ui.select(
                                ["Flat", "Harman", "House", "Home Theater", "Bass Boost", "Bright"],
                                label="Curva alvo", value="Flat"
                            ).classes("w-full")
                            peq_max_filters = ui.slider(min=1, max=16, value=8, step=1).classes("w-full")
                            ui.label().bind_text_from(peq_max_filters, 'value', lambda v: f"Máx filtros: {v}")
                            peq_tolerance = ui.slider(min=0.1, max=2.0, value=0.5, step=0.1).classes("w-full")
                            ui.label().bind_text_from(peq_tolerance, 'value', lambda v: f"Tolerância: {v:.1f} dB")
                            ui.separator()
                            with ui.row().classes("w-full gap-2"):
                                ui.button("Gerar PEQ", icon="auto_fix_high",
                                          on_click=lambda: _acoustic_generate_peq(peq_chart, peq_table, peq_driver, peq_volume, peq_target, peq_max_filters, peq_tolerance)
                                          ).props("color=primary unelevated").classes("flex-1")
                                ui.button("Exportar", icon="download",
                                          on_click=lambda: _acoustic_export_peq(peq_table)
                                          ).props("outline").classes("flex-1")
                            ui.separator()
                            peq_filters_container = ui.column().classes("w-full max-h-[200px] overflow-auto")

                        with ui.card().props("flat bordered").classes("flex-1"):
                            peq_chart = ui.column().classes("w-full")
                            with peq_chart:
                                ui.html(f'<div style="width:100%;height:320px"><canvas id="peq_chart" style="width:100%;height:100%"></canvas></div>')
                            peq_table = ui.column().classes("w-full")

                    def _init_peq():
                        try:
                            from acoustic.driver_db import load_all_specs
                            specs = load_all_specs()
                            opts = {s.key: f"{s.manufacturer} {s.model}" for s in specs.values() if s.driver_type in ("woofer", "subwoofer")}
                            peq_driver.options = opts
                            if opts:
                                peq_driver.value = list(opts.keys())[0]
                        except Exception:
                            pass
                    _init_peq()

                # ── TAB 3: Sistema (resposta combinada + 31 bandas) ────────
                with ui.tab_panel(t_sys):
                    ui.label("Resposta combinada do sistema 2.1 (satélites + subwoofer) com equalização gráfica de 31 bandas. Ajuste o driver, volume e crossover para ver a resposta global e os ajustes do equalizador.").classes("text-xs text-gray-500 mb-2")
                    with ui.row().classes("w-full gap-4"):
                        # Controls
                        with ui.card().props("flat bordered").classes("w-[360px]"):
                            ui.label("Sistema 2.1").classes("text-sm font-bold")
                            ui.separator()
                            sys_sat = ui.select([], label="Satélite").classes("w-full")
                            sys_sat_vol = ui.number(label="Volume sat (L)", value=13.0, min=1, max=200, step=0.5).classes("w-full")
                            sys_sub = ui.select([], label="Subwoofer").classes("w-full")
                            sys_sub_vol = ui.number(label="Volume sub (L)", value=29.0, min=1, max=200, step=0.5).classes("w-full")
                            sys_xo = ui.number(label="Crossover (Hz)", value=80, min=40, max=300, step=10).classes("w-full")
                            sys_sub_offset = ui.number(label="Sensibilidade sub (dB)", value=0.0, min=-10, max=10, step=0.5).classes("w-full")
                            ui.separator()
                            sys_target = ui.select(
                                ["Flat (Plana)", "Harman", "Home Theater", "Brilhante", "Quente"],
                                label="Curva alvo", value="Flat (Plana)",
                            ).classes("w-full")
                            sys_num_bands = ui.select(
                                [15, 21, 25, 31],
                                label="Faixas do equalizador", value=31,
                            ).classes("w-full")
                            ui.separator()
                            ui.button("Calcular Sistema", icon="graphic_eq",
                                      on_click=lambda: _acoustic_calc_system(
                                          sys_chart, sys_eq_table, sys_sat, sys_sat_vol,
                                          sys_sub, sys_sub_vol, sys_xo, sys_sub_offset, sys_target, sys_num_bands,
                                      )
                                      ).props("color=primary unelevated").classes("w-full")

                        # Chart
                        with ui.card().props("flat bordered").classes("flex-1"):
                            sys_chart = ui.column().classes("w-full")
                            with sys_chart:
                                ui.html(f'<div style="width:100%;height:380px"><canvas id="sys_chart" style="width:100%;height:100%"></canvas></div>')

                    # EQ Table (configurable bands)
                    with ui.card().props("flat bordered").classes("w-full mt-4"):
                        ui.label("Equalização Gráfica — Faixas ISO 266").classes("text-sm font-bold")
                        ui.label("Ajustes para equalizador gráfico (ambos canais). Ganho positivo = realçar; negativo = atenuar.").classes("text-xs text-gray-500")
                        ui.separator()
                        sys_eq_table = ui.column().classes("w-full")

                    # Sinais de teste
                    with ui.card().props("flat bordered").classes("w-full mt-4"):
                        ui.label("Sinais de Teste para Medição com Microfone").classes("text-sm font-bold")
                        ui.label("Gere sinais de teste, reproduza pelo sistema e meça com microfone calibrado para obter a resposta real da sala.").classes("text-xs text-gray-500")
                        ui.separator()
                        with ui.row().classes("w-full gap-4"):
                            sys_sig_type = ui.select(
                                ["Pink Noise (Ruído Rosa)", "Sine Sweep (Varredura)"],
                                label="Tipo de sinal", value="Pink Noise (Ruído Rosa)",
                            ).classes("flex-1")
                            sys_sig_dur = ui.number(label="Duração (s)", value=10, min=1, max=60, step=1).classes("w-[120px]")
                            sys_sig_sr = ui.select([44100, 48000], label="Sample Rate", value=44100).classes("w-[120px]")
                        with ui.row().classes("w-full gap-2 mt-2"):
                            ui.button("Gerar e Exportar WAV", icon="download",
                                      on_click=lambda: _acoustic_export_test_signal(
                                          sys_sig_type, sys_sig_dur, sys_sig_sr,
                                      )
                                      ).props("color=primary unelevated").classes("flex-1")

                    # Importar medição
                    with ui.card().props("flat bordered").classes("w-full mt-4"):
                        ui.label("Importar Medição (CSV)").classes("text-sm font-bold")
                        ui.label("Importe dados medidos (Hz, dB) para calcular ajustes de equalização baseados na resposta real da sala.").classes("text-xs text-gray-500")
                        ui.separator()
                        sys_csv_input = ui.input(label="Caminho do CSV", placeholder="C:\\medicao\\resposta.csv").classes("w-full")
                        with ui.row().classes("w-full gap-2 mt-2"):
                            sys_csv_target = ui.select(
                                ["Flat (Plana)", "Harman", "Home Theater", "Brilhante", "Quente"],
                                label="Curva alvo para EQ", value="Flat (Plana)",
                            ).classes("flex-1")
                            sys_csv_num_bands = ui.select(
                                [15, 21, 25, 31],
                                label="Faixas", value=31,
                            ).classes("w-[120px]")
                            ui.button("Importar e Calcular EQ", icon="upload",
                                      on_click=lambda: _acoustic_import_and_eq(
                                          sys_csv_input, sys_csv_target, sys_eq_table, sys_csv_num_bands,
                                      )
                                      ).props("outline").classes("flex-1")

                    # Init system driver lists
                    def _init_sys():
                        try:
                            from acoustic.driver_db import load_all_specs
                            specs = load_all_specs()
                            sat_opts = {s.key: f"{s.manufacturer} {s.model} ({s.diameter})" for s in specs.values() if s.driver_type in ("woofer", "subwoofer")}
                            sub_opts = {s.key: f"{s.manufacturer} {s.model} ({s.diameter})" for s in specs.values() if s.driver_type in ("subwoofer", "woofer")}
                            sys_sat.options = sat_opts
                            sys_sub.options = sub_opts
                            if sat_opts:
                                sys_sat.value = list(sat_opts.keys())[0]
                            if sub_opts:
                                sys_sub.value = list(sub_opts.keys())[0]
                        except Exception:
                            pass
                    _init_sys()

                # ── TAB: Medição via Microfone ────────────────────────────
                with ui.tab_panel(t_measure):
                    ui.label("Mede a resposta em frequência real usando microfone. Reproduz um sinal de teste (rosa ou sweep), captura pelo microfone e calcula a curva SPL via FFT.").classes("text-xs text-gray-500 mb-2")
                    with ui.row().classes("w-full gap-4"):
                        # Controls
                        with ui.card().props("flat bordered").classes("w-[360px]"):
                            ui.label("Captura via Microfone").classes("text-sm font-bold")
                            ui.separator()

                            # Dispositivos
                            meas_input_dev = ui.select([], label="Microfone (entrada)").classes("w-full")
                            meas_output_dev = ui.select([], label="Caixa/Saída").classes("w-full")
                            ui.label("Bluetooth? Selecione 'Default Input/Output' ou use fio.").classes("text-[10px] text-orange-600 -mt-1 mb-1").tooltip("Dispositivos BT podem falhar com captura simultânea no Windows. Fios são mais estáveis.")

                            ui.separator()
                            # Sinal
                            meas_sig_type = ui.select(
                                ["Sine Sweep (Varredura)", "Pink Noise (Ruído Rosa)"],
                                label="Sinal de teste", value="Sine Sweep (Varredura)",
                            ).classes("w-full")
                            meas_duration = ui.number(label="Duração (s)", value=10, min=2, max=60, step=1).classes("w-full")
                            meas_sr = ui.select([44100, 48000], label="Sample Rate", value=44100).classes("w-full")
                            meas_averages = ui.number(label="Médias", value=3, min=1, max=10, step=1).classes("w-full")
                            meas_gain = ui.slider(min=0.05, max=0.8, value=0.3, step=0.05).classes("w-full")
                            with ui.row().classes("w-full items-center"):
                                ui.label("Volume de saída:").classes("text-xs flex-1")
                                ui.label().bind_text_from(meas_gain, "value", lambda v: f"{int(v*125)}%").classes("text-xs font-mono")

                            ui.separator()
                            # Botões
                            meas_status = ui.label("").classes("text-xs text-gray-500")
                            with ui.row().classes("w-full gap-2"):
                                meas_btn = ui.button("Medir", icon="mic",
                                                      on_click=lambda: _acoustic_measure(
                                                          meas_input_dev, meas_output_dev,
                                                          meas_sig_type, meas_duration, meas_sr, meas_averages,
                                                          meas_gain,
                                                          meas_chart, meas_info, meas_status, meas_export_btn,
                                                      )
                                                      ).props("color=primary unelevated").classes("flex-1")
                                meas_export_btn = ui.button("Exportar CSV", icon="download",
                                                             on_click=lambda: _acoustic_export_measurement()
                                                             ).props("outline").classes("flex-1")
                                meas_export_btn.disable()

                        # Chart
                        with ui.card().props("flat bordered").classes("flex-1"):
                            meas_chart = ui.column().classes("w-full")
                            with meas_chart:
                                ui.html(f'<div style="width:100%;height:380px"><canvas id="meas_chart" style="width:100%;height:100%"></canvas></div>')
                            meas_info = ui.column().classes("w-full")

                    # Init audio devices
                    def _init_measure():
                        try:
                            from acoustic.measurements import list_input_devices, list_output_devices
                            in_devs = list_input_devices()
                            out_devs = list_output_devices()
                            in_opts = {-1: "Default Input (padrão do sistema)"}
                            out_opts = {-1: "Default Output (padrão do sistema)"}
                            for d in in_devs:
                                in_opts[d.index] = f"{d.name} ({d.channels_in}ch)"
                            for d in out_devs:
                                out_opts[d.index] = f"{d.name} ({d.channels_out}ch)"
                            meas_input_dev.options = in_opts
                            meas_output_dev.options = out_opts
                            meas_input_dev.value = -1
                            meas_output_dev.value = -1
                        except Exception:
                            meas_status.text = "sounddevice não disponível — instale com: pip install sounddevice"
                    _init_measure()

                # ── TAB 4: Sala ──────────────────────────────────────────
                with ui.tab_panel(t_room):
                    ui.label("Calcula os modos axiais da sala (Largura/Comprimento/Altura), a curva de Schroeder e sugere posicionamento ótimo do subwoofer. RT60 é o tempo de decaimento sonoro (reverberação) — salas vivas ≈0.3s, salas secas ≈0.5s.").classes("text-xs text-gray-500 mb-2")
                    with ui.row().classes("w-full gap-4"):
                        with ui.card().props("flat bordered").classes("w-[320px]"):
                            ui.label("Simulação de Sala").classes("text-sm font-bold")
                            ui.separator()
                            room_w = ui.number(label="Largura (m)", value=4.0, min=1, max=20, step=0.1).classes("w-full")
                            room_l = ui.number(label="Comprimento (m)", value=5.0, min=1, max=20, step=0.1).classes("w-full")
                            room_h = ui.number(label="Altura (m)", value=2.8, min=1, max=10, step=0.1).classes("w-full")
                            room_t60 = ui.number(label="RT60 (s)", value=0.5, min=0.1, max=3.0, step=0.05).classes("w-full")
                            ui.separator()
                            ui.button("Calcular", icon="calculate",
                                      on_click=lambda: _acoustic_calc_room(room_chart, room_info, room_w, room_l, room_h, room_t60)
                                      ).props("color=primary unelevated").classes("w-full")

                        with ui.card().props("flat bordered").classes("flex-1"):
                            room_chart = ui.column().classes("w-full")
                            with room_chart:
                                ui.html(f'<div style="width:100%;height:300px"><canvas id="room_chart" style="width:100%;height:100%"></canvas></div>')
                            room_info = ui.column().classes("w-full")

                # ── TAB 4: Crossover ─────────────────────────────────────
                with ui.tab_panel(t_xo):
                    ui.label("Projeta uma rede passiva crossover (LP + HP) com componentes reais da série E24. Mostra o diagrama de Bode e os valores de indutores, capacitores e resistores necessários.").classes("text-xs text-gray-500 mb-2")
                    with ui.row().classes("w-full gap-4"):
                        with ui.card().props("flat bordered").classes("w-[320px]"):
                            ui.label("Rede Passiva").classes("text-sm font-bold")
                            ui.separator()
                            xo_fc = ui.number(label="Fc crossover (Hz)", value=2500, min=500, max=8000, step=100).classes("w-full")
                            xo_order = ui.select([1, 2, 3, 4], label="Ordem", value=2).classes("w-full")
                            xo_topo = ui.select(["Butterworth", "Linkwitz-Riley", "Bessel"], label="Topologia", value="Butterworth").classes("w-full")
                            xo_imp = ui.number(label="Impedância (Ω)", value=8, min=2, max=16, step=0.5).classes("w-full")
                            ui.separator()
                            ui.button("Calcular", icon="calculate",
                                      on_click=lambda: _acoustic_calc_crossover(xo_chart, xo_info, xo_fc, xo_order, xo_topo, xo_imp)
                                      ).props("color=primary unelevated").classes("w-full")

                        with ui.card().props("flat bordered").classes("flex-1"):
                            xo_chart = ui.column().classes("w-full")
                            with xo_chart:
                                ui.html(f'<div style="width:100%;height:320px"><canvas id="xo_chart" style="width:100%;height:100%"></canvas></div>')
                            xo_info = ui.column().classes("w-full")


# ── Acoustic page helpers ─────────────────────────────────────────────────────

def _acoustic_update_response(container, driver_sel, vol_input, target_sel, markers_cont):
    """Recalculate and redraw the frequency response chart."""
    try:
        from acoustic.driver_db import load_all_specs
        from acoustic.calculations import sealed_box, frequency_response
        from acoustic.eq import TARGET_CURVES, TargetCurve
    except ImportError:
        ui.notify("Modulo acustico nao disponivel", type="negative")
        return

    if not driver_sel.value:
        return

    specs = load_all_specs()
    spec = specs.get(driver_sel.value)
    if not spec:
        return

    from acoustic.driver_db import spec_to_driver_ts
    driver = spec_to_driver_ts(spec)

    vb = vol_input.value or 13.0
    result = sealed_box(driver, vb)

    # Build chart data
    resp_pts = result.curve
    db_min = min(p[1] for p in resp_pts) - 5
    db_max = max(p[1] for p in resp_pts) + 3
    db_min = max(db_min, -50)
    db_max = min(db_max, 15)

    chart_data = {
        "response": resp_pts,
        "dbRange": [round(db_min), round(db_max)],
        "markers": [
            {"freq": result.fc, "label": f"Fc={result.fc:.0f}Hz", "color": "#ef4444"},
            {"freq": result.f3, "label": f"F3={result.f3:.0f}Hz", "color": "#f97316"},
        ],
    }

    # Target curve
    tgt_name = target_sel.value
    if tgt_name and tgt_name != "Nenhum":
        tgt_map = {"Flat": "flat", "Harman": "harman", "House": "house", "Home Theater": "ht"}
        tgt_key = tgt_map.get(tgt_name, "flat")
        tgt_curve = TARGET_CURVES.get(tgt_key)
        if tgt_curve:
            tgt_pts = [(f, tgt_curve.gain_at(f)) for f in [resp_pts[i][0] for i in range(0, len(resp_pts), 3)]]
            chart_data["target"] = tgt_pts

    # Update markers
    with markers_cont:
        markers_cont.clear()
        with markers_cont:
            ui.label(f"Qtc = {result.qtc:.3f} — {result.alignment}").classes("text-xs text-gray-600")
            ui.label(f"Fc = {result.fc:.1f} Hz  |  F3 = {result.f3:.1f} Hz  |  Vb = {vb:.1f} L").classes("text-xs text-gray-600")
            ui.label(f"α = {result.alpha:.2f}  |  Valid = {'Sim' if result.is_valid else 'Não'}").classes("text-xs text-gray-600")

    # Draw
    import json as _json
    uid = "freq_chart"
    ui.run_javascript(f"drawFreqChart('{uid}', {_json.dumps(chart_data)})")


def _acoustic_generate_peq(chart_container, table_container, driver_sel, vol_input, target_sel, max_filters, tolerance):
    """Generate PEQ filters and display them."""
    try:
        from acoustic.driver_db import load_all_specs
        from acoustic.calculations import sealed_box
        from acoustic.eq import (
            TARGET_CURVES, FrequencyResponse, generate_peq_filters,
            apply_filters, compute_correction_error, format_filter_summary,
            export_rew_text, export_minidsp_csv, FilterType, PEQFilter,
        )
    except ImportError:
        ui.notify("Módulo PEQ não disponível", type="negative")
        return

    if not driver_sel.value:
        ui.notify("Selecione um driver", type="warning")
        return

    specs = load_all_specs()
    spec = specs.get(driver_sel.value)
    if not spec:
        return

    from acoustic.driver_db import spec_to_driver_ts
    driver = spec_to_driver_ts(spec)

    vb = vol_input.value or 13.0
    result = sealed_box(driver, vb)

    # Build measured response (the sealed box response)
    measured = FrequencyResponse(
        label="Medida (teórica)",
        data=result.curve,
    )

    # Target
    tgt_map = {"Flat": "flat", "Harman": "harman", "House": "house", "Home Theater": "ht", "Bass Boost": "bass_boost", "Bright": "bright"}
    tgt_key = tgt_map.get(target_sel.value, "flat")
    tgt_curve = TARGET_CURVES.get(tgt_key)
    if not tgt_curve:
        tgt_curve = TARGET_CURVES.get("flat")

    target = FrequencyResponse(
        label=tgt_curve.name,
        data=[(f, tgt_curve.gain_at(f)) for f in [result.curve[i][0] for i in range(0, len(result.curve), 3)]],
    )

    # Generate filters
    filters = generate_peq_filters(measured, target, max_filters=int(max_filters.value), tolerance_db=tolerance.value)

    # Apply filters
    corrected = apply_filters(measured, filters)
    error_before = compute_correction_error(measured, target, [])
    error_after = compute_correction_error(measured, target, filters)

    # Draw chart
    chart_data = {
        "measured": result.curve,
        "target": [(f, tgt_curve.gain_at(f)) for f in [result.curve[i][0] for i in range(0, len(result.curve), 3)]],
        "corrected": corrected.data,
        "dbRange": [-40, 10],
    }
    import json as _json
    ui.run_javascript(f"drawFreqChart('peq_chart', {_json.dumps(chart_data)})")

    # Filter table
    with table_container:
        table_container.clear()
        with table_container:
            ui.label(f"Erro: {error_before['rms_db']:.2f} dB -> {error_after['rms_db']:.2f} dB ({error_after.get('improvement_pct', 0):.0f}% melhoria)").classes("text-xs font-bold text-green-700")
            if filters:
                for idx, flt in enumerate(filters):
                    if flt.is_active:
                        ui.label(f"#{idx+1}  {flt.filter_type.value}  {flt.frequency_hz:.0f} Hz  {flt.gain_db:+.1f} dB  Q={flt.q:.2f}").classes("text-xs font-mono")
            else:
                ui.label("Nenhum filtro necessario").classes("text-xs text-gray-500")


def _acoustic_export_peq(table_container):
    """Export PEQ filters to file."""
    ui.notify("Exportação: use o CLI `aurora.py eq export`", type="info")


def _acoustic_calc_room(chart_container, info_container, w_input, l_input, h_input, t60_input):
    """Calculate room acoustics and display."""
    try:
        from acoustic.room import simulate_room
    except ImportError:
        ui.notify("Módulo de sala não disponível", type="negative")
        return

    w = w_input.value or 4.0
    l = l_input.value or 5.0
    h = h_input.value or 2.8
    t60 = t60_input.value or 0.5

    result = simulate_room(w, l, h, t60)

    chart_data = {
        "width": result.axial_modes_width,
        "length": result.axial_modes_length,
        "height": result.axial_modes_height,
        "schroeder": result.schroeder_hz,
    }
    import json as _json
    ui.run_javascript(f"drawRoomModes('room_chart', {_json.dumps(chart_data)})")

    with info_container:
        info_container.clear()
        with info_container:
            ui.label(f"Volume: {result.volume_m3:.1f} m³").classes("text-xs font-bold")
            ui.label(f"Frequência de Schroeder: {result.schroeder_hz:.1f} Hz").classes("text-xs text-gray-600")
            ui.separator().classes("q-my-xs")
            ui.label("Modos axiais:").classes("text-xs font-bold")
            ui.label(f"  Largura: {', '.join(str(m) for m in result.axial_modes_width)} Hz").classes("text-xs text-gray-600")
            ui.label(f"  Comprimento: {', '.join(str(m) for m in result.axial_modes_length)} Hz").classes("text-xs text-gray-600")
            ui.label(f"  Altura: {', '.join(str(m) for m in result.axial_modes_height)} Hz").classes("text-xs text-gray-600")
            ui.separator().classes("q-my-xs")
            ui.label("Posicionamento recomendado:").classes("text-xs font-bold")
            ui.label(f"  Caixa: {result.recommended_speaker_dist_m:.2f} m da parede frontal").classes("text-xs text-gray-600")
            ui.label(f"  Ouvinte: {result.recommended_listener_dist_m:.2f} m da parede traseira").classes("text-xs text-gray-600")


# ── Sistema 2.1 helpers ────────────────────────────────────────────────────

def _init_sys_drivers():
    """Populate satellite and subwoofer driver selects."""
    try:
        from acoustic.driver_db import load_all_specs
        specs = load_all_specs()
        sat_opts = {s.key: f"{s.manufacturer} {s.model} ({s.diameter})" for s in specs.values() if s.driver_type in ("woofer", "subwoofer")}
        sub_opts = {s.key: f"{s.manufacturer} {s.model} ({s.diameter})" for s in specs.values() if s.driver_type in ("subwoofer", "woofer")}
        return sat_opts, sub_opts
    except Exception:
        return {}, {}


def _acoustic_calc_system(chart_container, eq_table, sat_sel, sat_vol, sub_sel, sub_vol, xo_input, sub_offset, target_sel, num_bands_sel):
    """Calculate combined system response and graphic EQ."""
    try:
        from acoustic.driver_db import load_all_specs, spec_to_driver_ts
        from acoustic.calculations import sealed_box
        from acoustic.system import compute_system_response, compute_graphic_eq, get_target_curve, GRAPHIC_EQ_TARGETS
    except ImportError:
        ui.notify("Módulo de sistema não disponível", type="negative")
        return

    if not sat_sel.value or not sub_sel.value:
        ui.notify("Selecione drivers para satélite e subwoofer", type="warning")
        return

    specs = load_all_specs()
    sat_spec = specs.get(sat_sel.value)
    sub_spec = specs.get(sub_sel.value)
    if not sat_spec or not sub_spec:
        return

    sat_driver = spec_to_driver_ts(sat_spec)
    sub_driver = spec_to_driver_ts(sub_spec)

    sat_result = sealed_box(sat_driver, sat_vol.value or 13.0)
    sub_result = sealed_box(sub_driver, sub_vol.value or 29.0)

    xo_freq = xo_input.value or 80
    offset = sub_offset.value or 0.0
    num_bands = int(num_bands_sel.value or 31)

    sys_result = compute_system_response(
        satellite=sat_result,
        subwoofer=sub_result,
        crossover_hz=xo_freq,
        sub_sensitivity_offset=offset,
    )

    # Target curve
    tgt_key_map = {
        "Flat (Plana)": "flat",
        "Harman": "harman",
        "Home Theater": "home_theater",
        "Brilhante": "bright",
        "Quente": "warm",
    }
    tgt_key = tgt_key_map.get(target_sel.value, "flat")
    tgt_curve = get_target_curve(tgt_key, num_bands)
    tgt_label = GRAPHIC_EQ_TARGETS.get(tgt_key, "Flat")

    # Graphic EQ
    eq_result = compute_graphic_eq(sys_result, tgt_curve, tgt_label, num_bands)

    # Build chart data
    chart_data = {
        "response": sys_result.curve,
        "satellite": sys_result.sat_curve,
        "subwoofer": sys_result.sub_curve,
        "target": tgt_curve,
        "markers": [{"freq": xo_freq, "label": f"XO={xo_freq:.0f}Hz", "color": "#a855f7"}],
        "dbRange": [-50, 5],
    }
    import json as _json
    ui.run_javascript(f"drawFreqChart('sys_chart', {_json.dumps(chart_data)})")

    # EQ Table
    with eq_table:
        eq_table.clear()
        with eq_table:
            ui.label(f"{num_bands} faixas — Erro RMS: {eq_result.error_before_rms:.1f} dB → {eq_result.error_after_rms:.1f} dB").classes("text-xs font-bold text-green-700")
            ui.separator().classes("q-my-xs")
            # Header
            with ui.row().classes("w-full gap-1 text-xs font-bold text-gray-500"):
                ui.label("Faixa").classes("w-[60px]")
                ui.label("Freq").classes("w-[60px]")
                ui.label("Ganho (dB)").classes("w-[80px]")
                ui.label("Ajuste").classes("flex-1")
            # Bands
            for band in eq_result.bands:
                color = "text-green-600" if abs(band.gain_db) < 2 else ("text-orange-600" if abs(band.gain_db) < 4 else "text-red-600")
                bar_len = int(abs(band.gain_db) * 4)
                bar = "█" * bar_len if band.gain_db > 0 else "░" * bar_len
                sign = "+" if band.gain_db > 0 else ""
                with ui.row().classes("w-full gap-1 text-xs"):
                    ui.label(band.label).classes("w-[60px] font-mono")
                    ui.label(f"{band.frequency_hz:.0f}" if band.frequency_hz >= 1000 else f"{band.frequency_hz:.0f}").classes("w-[60px] text-gray-500")
                    ui.label(f"{sign}{band.gain_db:.1f}").classes(f"w-[80px] font-mono {color}")
                    ui.label(bar).classes(f"flex-1 {color}")


def _acoustic_export_test_signal(sig_type_sel, dur_input, sr_input):
    """Generate and export a test signal as WAV file."""
    try:
        from acoustic.measurements import (
            generate_pink_noise, generate_sine_sweep, export_wav,
        )
    except ImportError:
        ui.notify("Módulo de medições não disponível", type="negative")
        return

    import os
    output_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
    os.makedirs(output_dir, exist_ok=True)

    sr = sr_input.value or 44100
    dur = dur_input.value or 10

    sig_type = sig_type_sel.value or "Pink Noise"
    if "Pink" in sig_type or "Rosa" in sig_type:
        signal = generate_pink_noise(duration_s=dur, sample_rate=sr)
        fname = "pink_noise_test.wav"
    else:
        signal = generate_sine_sweep(duration_s=dur, sample_rate=sr)
        fname = "sine_sweep_test.wav"

    filepath = os.path.join(output_dir, fname)
    export_wav(signal, filepath)
    ui.notify(f"Sinal exportado: {filepath}", type="positive")


# ── Mutable state for measurement export ─────────────────────────────────────
_last_measurement_result = {"result": None}


def _acoustic_measure(input_dev_sel, output_dev_sel, sig_type_sel, duration_inp, sr_sel, averages_inp, gain_slider, chart_container, info_container, status_label, export_btn):
    """Captura áudio via microfone e calcula resposta em frequência.

    Executa a medição em thread separada para não bloquear o event loop
    do NiceGUI (que causaria 'Connection lost' no navegador).
    """
    try:
        from acoustic.measurements import measure_response, capture_to_measurement_points
    except ImportError:
        ui.notify("sounddevice não disponível. Instale com: pip install sounddevice", type="negative")
        return

    try:
        in_dev = input_dev_sel.value
        out_dev = output_dev_sel.value
        # -1 = Default Input/Output (padrão do sistema)
        in_dev_int = None if in_dev is None or int(in_dev) == -1 else int(in_dev)
        out_dev_int = None if out_dev is None or int(out_dev) == -1 else int(out_dev)
    except (ValueError, TypeError):
        in_dev_int = None
        out_dev_int = None

    sig_type = sig_type_sel.value or "Sine Sweep"
    dur = duration_inp.value or 10
    sr = sr_sel.value or 44100
    avgs = int(averages_inp.value or 3)
    gain = float(gain_slider.value) if gain_slider.value is not None else 0.5

    # --- Threading state ---
    state = {"result": None, "error": None, "done": False, "status": "Iniciando medição..."}

    def _progress(cur, total, msg):
        state["status"] = msg

    def _worker():
        try:
            result = measure_response(
                signal_type=sig_type,
                duration_s=dur,
                sample_rate=sr,
                input_device=in_dev_int,
                output_device=out_dev_int,
                num_averages=avgs,
                progress_callback=_progress,
                output_gain=gain,
            )
            state["result"] = result
        except Exception as e:
            state["error"] = e
        finally:
            state["done"] = True

    # UI before threading
    status_label.text = "Iniciando medição..."
    export_btn.disable()

    # Timer to poll status updates from the background thread
    def _poll_status():
        if not state["done"]:
            try:
                status_label.text = state["status"]
            except Exception:
                pass
        else:
            poll_timer.cancel()
            _process_measurement_result(state, chart_container, info_container, status_label, export_btn)

    poll_timer = ui.timer(0.3, _poll_status, active=True)

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()


def _process_measurement_result(state, chart_container, info_container, status_label, export_btn):
    """Processa o resultado da medição (roda no event loop do NiceGUI)."""
    if state["error"]:
        e = state["error"]
        ui.notify(f"Erro na medição: {e}", type="negative")
        status_label.text = f"Erro: {e}"
        return

    result = state["result"]
    if not result or not result.frequency_hz:
        ui.notify("Medição retornou dados vazios", type="warning")
        status_label.text = "Sem dados"
        return

    # Store for export
    _last_measurement_result["result"] = result
    export_btn.enable()

    # Diagnóstico: nível do sinal capturado
    raw = result.raw_capture or []
    if raw:
        import numpy as _np
        raw_arr = _np.array(raw, dtype=_np.float64)
        peak = float(_np.max(_np.abs(raw_arr)))
        rms = float(_np.sqrt(_np.mean(raw_arr ** 2)))
        diagnostic = f"Pico: {peak:.4f} | RMS: {rms:.4f}"
    else:
        peak = 0.0
        diagnostic = "Sem dados brutos"

    # Plot chart
    chart_data = {
        "response": list(zip(result.frequency_hz, result.spl_db)),
        "satellite": [],
        "subwoofer": [],
        "target": [],
        "markers": [],
        "dbRange": [min(result.spl_db) - 5, max(result.spl_db) + 5] if result.spl_db else [-50, 5],
    }
    import json as _json
    ui.run_javascript(f"drawFreqChart('meas_chart', {_json.dumps(chart_data)})")

    # Info + Diagnóstico
    with info_container:
        info_container.clear()
        with info_container:
            ui.label(f"{result.signal_type} — {result.duration_s}s — {result.sample_rate}Hz — {result.num_averages} médias").classes("text-xs font-bold")
            ui.label(f"Entrada: {result.input_device}").classes("text-xs text-gray-500")
            ui.label(f"Saída: {result.output_device}").classes("text-xs text-gray-500")
            ui.label(f"Sinal capturado: {diagnostic}").classes("text-xs font-mono")
            if peak >= 0.99:
                ui.label("⚠ CLIPPING — sinal estourou! Reduza o volume de saída.").classes("text-xs text-red-600 font-bold")
            elif peak < 0.001:
                ui.label("⚠ Pico muito baixo — microfone não capturou áudio! Verifique o dispositivo de entrada.").classes("text-xs text-red-600 font-bold")
            elif result.frequency_hz:
                f_min = result.frequency_hz[0]
                f_max = result.frequency_hz[-1]
                spl_max = max(result.spl_db)
                spl_min = min(result.spl_db)
                ui.label(f"Faixa: {f_min:.0f}–{f_max:.0f} Hz | SPL: {spl_min:.1f}–{spl_max:.1f} dB").classes("text-xs text-gray-600")

    status_label.text = f"Medição concluída! {diagnostic}"
    ui.notify("Medição concluída!", type="positive")


def _acoustic_export_measurement():
    """Exporta a última medição como CSV."""
    result = _last_measurement_result.get("result")
    if not result:
        ui.notify("Nenhuma medição para exportar", type="warning")
        return

    try:
        from acoustic.measurements import export_capture_csv
    except ImportError:
        ui.notify("Módulo não disponível", type="negative")
        return

    import os
    output_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
    os.makedirs(output_dir, exist_ok=True)

    filepath = os.path.join(output_dir, "medicao_microfone.csv")
    export_capture_csv(result, filepath)
    ui.notify(f"Medição exportada: {filepath}", type="positive")


def _acoustic_import_and_eq(csv_input, target_sel, eq_table, num_bands_sel):
    """Import CSV measurement and calculate graphic EQ adjustments."""
    try:
        from acoustic.measurements import import_measurement_csv
        from acoustic.system import compute_graphic_eq, SystemResponse, get_target_curve, GRAPHIC_EQ_TARGETS
    except ImportError:
        ui.notify("Módulo não disponível", type="negative")
        return

    csv_path = csv_input.value
    if not csv_path:
        ui.notify("Informe o caminho do CSV", type="warning")
        return

    try:
        points = import_measurement_csv(csv_path)
    except Exception as ex:
        ui.notify(f"Erro ao importar CSV: {ex}", type="negative")
        return

    if not points:
        ui.notify("Nenhum dado encontrado no CSV", type="warning")
        return

    num_bands = int(num_bands_sel.value or 31)

    # Convert to curve
    from acoustic.measurements import measurement_to_curve
    curve = measurement_to_curve(points)

    # Create a dummy SystemResponse with the measured curve
    sys_resp = SystemResponse(curve=curve)

    # Target
    tgt_key_map = {
        "Flat (Plana)": "flat",
        "Harman": "harman",
        "Home Theater": "home_theater",
        "Brilhante": "bright",
        "Quente": "warm",
    }
    tgt_key = tgt_key_map.get(target_sel.value, "flat")
    tgt_curve = get_target_curve(tgt_key, num_bands)
    tgt_label = GRAPHIC_EQ_TARGETS.get(tgt_key, "Flat")

    eq_result = compute_graphic_eq(sys_resp, tgt_curve, tgt_label, num_bands)

    # Update EQ table
    with eq_table:
        eq_table.clear()
        with eq_table:
            ui.label(f"Medição importada: {len(points)} pontos — {len(eq_result.bands)} faixas calculadas").classes("text-xs font-bold text-blue-700")
            ui.label(f"Erro RMS: {eq_result.error_before_rms:.1f} dB → {eq_result.error_after_rms:.1f} dB").classes("text-xs font-bold text-green-700")
            ui.separator().classes("q-my-xs")
            with ui.row().classes("w-full gap-1 text-xs font-bold text-gray-500"):
                ui.label("Faixa").classes("w-[60px]")
                ui.label("Freq").classes("w-[60px]")
                ui.label("Ganho (dB)").classes("w-[80px]")
                ui.label("Ajuste").classes("flex-1")
            for band in eq_result.bands:
                color = "text-green-600" if abs(band.gain_db) < 2 else ("text-orange-600" if abs(band.gain_db) < 4 else "text-red-600")
                bar_len = int(abs(band.gain_db) * 4)
                bar = "█" * bar_len if band.gain_db > 0 else "░" * bar_len
                sign = "+" if band.gain_db > 0 else ""
                with ui.row().classes("w-full gap-1 text-xs"):
                    ui.label(band.label).classes("w-[60px] font-mono")
                    ui.label(f"{band.frequency_hz:.0f}").classes("w-[60px] text-gray-500")
                    ui.label(f"{sign}{band.gain_db:.1f}").classes(f"w-[80px] font-mono {color}")
                    ui.label(bar).classes(f"flex-1 {color}")


def _acoustic_calc_crossover(chart_container, info_container, fc_input, order_input, topo_input, imp_input):
    """Calculate crossover network and display."""
    try:
        from acoustic.crossover import design_crossover, Topology
    except ImportError:
        ui.notify("Módulo de crossover não disponível", type="negative")
        return

    fc = fc_input.value or 2500
    order = order_input.value or 2
    imp = imp_input.value or 8

    topo_map = {"Butterworth": "butterworth", "Linkwitz-Riley": "linkwitz_riley", "Bessel": "bessel"}
    topo = topo_map.get(topo_input.value, "butterworth")

    try:
        design = design_crossover(fc, imp, order, topo)
    except Exception as ex:
        ui.notify(f"Erro no cálculo: {ex}", type="negative")
        return

    # Generate Bode plot data
    import math
    f_start, f_end = max(100, fc / 10), min(20000, fc * 10)
    pts_lp, pts_hp = [], []
    n = 100
    for i in range(n):
        f = f_start * (f_end / f_start) ** (i / (n - 1))
        # LP: Butterworth lowpass magnitude
        ratio = f / fc
        lp_db = -10 * math.log10(1 + ratio ** (2 * order)) if ratio > 0 else 0
        # HP: Butterworth highpass magnitude
        hp_db = -10 * math.log10(1 + (1 / ratio) ** (2 * order)) if ratio > 0 else -100
        pts_lp.append([round(f, 1), round(lp_db, 1)])
        pts_hp.append([round(f, 1), round(hp_db, 1)])

    chart_data = {
        "response": pts_lp,
        "corrected": pts_hp,
        "markers": [{"freq": fc, "label": f"Fc={fc:.0f}Hz", "color": "#a855f7"}],
        "dbRange": [-40, 5],
    }
    import json as _json
    ui.run_javascript(f"drawFreqChart('xo_chart', {_json.dumps(chart_data)})")

    with info_container:
        info_container.clear()
        with info_container:
            ui.label(f"Topologia: {topo_input.value} — {order}ª ordem ({6*order} dB/oitava)").classes("text-xs font-bold")
            ui.label(f"Impedância: {imp} Ω").classes("text-xs text-gray-600")
            ui.separator().classes("q-my-xs")
            ui.label("Componentes calculados:").classes("text-xs font-bold")
            if design.lp_inductor_mH > 0:
                part = design.snap_lp_inductor
                ui.label(f"  LP L1: {part.nominal:.2f} mH ({part.unit})").classes("text-xs text-gray-600")
            if design.lp_capacitor_uF > 0:
                part = design.snap_lp_cap
                ui.label(f"  LP C1: {part.nominal:.2f} uF ({part.unit})").classes("text-xs text-gray-600")
            if design.hp_capacitor_uF > 0:
                part = design.snap_hp_cap
                ui.label(f"  HP C2: {part.nominal:.2f} uF ({part.unit})").classes("text-xs text-gray-600")
            if design.hp_inductor_mH > 0:
                part = design.snap_hp_inductor
                ui.label(f"  HP L2: {part.nominal:.2f} mH ({part.unit})").classes("text-xs text-gray-600")
            if design.lpad_r1 > 0:
                ui.label(f"  L-Pad R1: {design.lpad_r1:.1f} Ω  R2: {design.lpad_r2:.1f} Ω").classes("text-xs text-gray-600")
            if design.baffle_freq_Hz > 0:
                ui.label(f"  Baffle step: {design.baffle_freq_Hz:.0f} Hz").classes("text-xs text-gray-600")


if __name__ in {"__main__", "__mp_main__"}:
    from multiprocessing import freeze_support
    freeze_support()

    is_frozen = getattr(sys, "frozen", False)

    # Se houver argumentos no executável empacotado, desvia para a CLI do aurora.py
    if is_frozen and len(sys.argv) > 1 and sys.argv[1] not in ["--gui", "-g"] and not sys.argv[1].startswith("--multiprocessing"):
        from aurora import main as aurora_main
        sys.argv[0] = "aurora.py"
        sys.exit(aurora_main())

    parser = argparse.ArgumentParser(description="AuroraCAD Web GUI")
    parser.add_argument("--profile", "-p", default="topo_512_test", help="Perfil inicial")
    args, _ = parser.parse_known_args()
    if args.profile:
        from config.profile import resolve_profile
        prof = resolve_profile(args.profile)
        if prof:
            current_profile = prof
            current_profile_name = args.profile
    app.on_startup(on_startup)

    # Se estiver rodando como .exe (frozen), executa em modo janela nativa desktop (native=True)
    nicegui_core.script_mode = False  # compatibilidade com NiceGUI 3.15+ (user_simulation)
    if is_frozen:
        ui.run(title="AuroraCAD", native=True, reload=False, port=8085, storage_secret="aurora_cad_secret")
    else:
        ui.run(title="AuroraCAD", dark=None, port=8085, show=True, storage_secret="aurora_cad_secret")


