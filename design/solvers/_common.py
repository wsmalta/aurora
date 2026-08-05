"""Helpers compartilhados do pipeline de sintese (Fase 3.1).

Funcoes puras e deterministicas: resolucao de spec por posicao, volume liquido
neto (driver + brace), e derivacao de liberdade (AUTO/USER_DEFINED).
Nenhum desenho/PDF/DXF/BOM/STEP/STL e gerado aqui (Fast Evaluation).
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from acoustic.driver_db import DriverSpec
    from config.profile import ProjectProfile


def profile_of(candidate) -> "ProjectProfile | None":
    """Resolve o perfil de um candidato (campo profile ou via request)."""
    profile = getattr(candidate, "profile", None)
    if profile is not None:
        return profile
    request = getattr(candidate, "request", None)
    if request is not None:
        return getattr(request, "profile", None)
    return None


def select_spec(rp, cab_type):
    """Spec ja resolvida da posicao (a topologia resolve cada cab_type uma vez)."""
    attr = {
        "satellite": "spec_sat",
        "subwoofer": "spec_sub",
        "center": "spec_center",
        "atmos": "spec_atmos",
    }.get(cab_type)
    if attr is None:
        return None
    return getattr(rp, attr, None)


def net_volume_liters(spec, cab_type: str) -> float:
    """Volume interno liquido (L) descontando drivers e reforcos estruturais."""
    if cab_type == "subwoofer":
        try:
            return float(spec.net_chamber_volume_liters)
        except Exception:
            return float(spec.chamber_volume_liters)
    try:
        return float(spec.net_internal_volume_liters)
    except Exception:
        return float(spec.internal_volume_liters)


def driver_impedance(driver: "DriverSpec | None", default: float = 8.0) -> float:
    """Impedancia nominal do driver (Re ou fallback determinista)."""
    if driver is None:
        return default
    re = getattr(driver, "re", None) or getattr(driver, "re_ohms", None)
    if re is None:
        re = getattr(driver, "impedance", None)
    try:
        re = float(re)
    except Exception:
        re = default
    return re if re and re > 0 else default


# ── Fase 3.2: conversão físico→geometria (usada pelo Optimization) ──────────

def spec_copy(spec, updates: dict | None = None):
    """Copia a spec aplicando overrides (pydantic model_copy; fallback = original)."""
    if spec is None:
        return spec
    updates = updates or {}
    try:
        return spec.model_copy(update=updates)
    except Exception:
        return spec


def _internal_dims(spec, panel_mm: float | None) -> dict[str, float]:
    """Dimensoes internas (mm) com espessura de painel possivelmente override."""
    panel = panel_mm if panel_mm else float(getattr(spec, "panel", 0.0) or 0.0)
    front = float(getattr(spec, "front", panel * 2) or panel * 2)
    return {
        "width": float(getattr(spec, "width", 0.0) or 0.0) - 2 * panel,
        "height": float(getattr(spec, "height", 0.0) or 0.0) - 2 * panel,
        "depth": float(getattr(spec, "depth", 0.0) or 0.0) - front - panel,
    }


def _external_dims(spec, internal: dict[str, float], panel_mm: float | None) -> dict[str, float]:
    """Dimensoes externas (mm) a partir das internas + espessuras."""
    panel = panel_mm if panel_mm else float(getattr(spec, "panel", 0.0) or 0.0)
    front = float(getattr(spec, "front", panel * 2) or panel * 2)
    return {
        "width": internal["width"] + 2 * panel,
        "height": internal["height"] + 2 * panel,
        "depth": internal["depth"] + front + panel,
    }


_MIN_EXT_DIM = 40.0   # piso determinístico para evitar geometria degenerada


def scale_dimensions_to_volume(
    spec,
    cab_type: str,
    target_vb: float,
    dim: str = "depth",
    panel_mm: float | None = None,
) -> dict[str, float]:
    """Escala UMA dimensão externa para atingir um volume líquido alvo (Fase 3.2).

    Racionamento: o volume interno (líquido) escala ~linearmente com a dimensão
    interna escolhida (depth preferida; width/height também suportadas). Preserva
    as demais dimensões e a espessura de parede. Determinístico e puro.

    Retorna ``{width, height, depth, panel}`` em mm.
    """
    ext = {
        "width": getattr(spec, "width", None),
        "height": getattr(spec, "height", None),
        "depth": getattr(spec, "depth", None),
        "panel": panel_mm or getattr(spec, "panel", None),
    }
    current = net_volume_liters(spec, cab_type)
    if not target_vb or not current or current <= 0:
        return ext
    ratio = float(target_vb) / float(current)
    internal = _internal_dims(spec, panel_mm)
    if dim == "width":
        internal["width"] = max(_MIN_EXT_DIM - 2 * (panel_mm or getattr(spec, "panel", 0.0) or 0.0), internal["width"] * ratio)
    elif dim == "height":
        internal["height"] = max(_MIN_EXT_DIM - 2 * (panel_mm or getattr(spec, "panel", 0.0) or 0.0), internal["height"] * ratio)
    else:
        front = panel_mm * 2 if panel_mm else float(getattr(spec, "front", getattr(spec, "panel", 0.0) * 2) or 0.0)
        internal["depth"] = max(_MIN_EXT_DIM - front - (panel_mm or getattr(spec, "panel", 0.0) or 0.0), internal["depth"] * ratio)
    new_ext = _external_dims(spec, internal, panel_mm)
    for key in ("width", "height", "depth"):
        ext[key] = round(new_ext[key], 1)
    return ext
