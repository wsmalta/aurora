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


def scale_dimensions_to_volume_constrained(
    spec,
    cab_type: str,
    target_vb: float,
    dims: tuple[str, ...] = ("depth", "height", "width"),
    bounds: dict | None = None,
    panel_mm: float | None = None,
) -> tuple[dict, list]:
    """Escala as dimensões livres (multi-eixo) respeitando limites (Fase 3.2/3.x).

    ``dims``: eixos livres, na ordem de preferência (depth > height > width).
    ``bounds``: ``{dim: (lo, hi)}`` em mm (None = sem limite) — proveniente das
    constraints por eixo do usuário.

    Aplica o fator de volume aos eixos livres e **clampa cada um em seus limites**;
    itera (até 5x) até convergir. Se o volume alvo não for atingível dentro dos
    limites, retorna a geometria máxima possível + uma lista de razões
    (diagnóstico de impossibilidade — stress test).

    Retorna ``({width, height, depth, panel}, reasons)`` em mm.
    """
    bounds = bounds or {}
    panel = panel_mm if panel_mm else float(getattr(spec, "panel", 0.0) or 0.0)
    front = float(getattr(spec, "front", panel * 2) or panel * 2)
    internal = _internal_dims(spec, panel_mm)
    current = net_volume_liters(spec, cab_type)
    if not target_vb or not current or current <= 0:
        return _external_dims(spec, internal, panel_mm), []

    reasons: list[str] = []
    ratio = float(target_vb) / float(current)
    ext = _external_dims(spec, internal, panel_mm)
    at_limit = True
    for _ in range(5):
        for d in dims:
            add = (front + panel) if d == "depth" else (2 * panel)
            internal[d] = max(_MIN_EXT_DIM - add, internal[d] * ratio)
        # Clamp nos limites por eixo (convertidos para internos).
        at_limit = True
        for d in dims:
            lo, hi = bounds.get(d, (None, None))
            add = (front + panel) if d == "depth" else (2 * panel)
            if hi is not None and internal[d] + add > hi:
                internal[d] = hi - add
            if lo is not None and internal[d] + add < lo:
                internal[d] = lo - add
        new_ext = _external_dims(spec, internal, panel_mm)
        probe = spec_copy(spec, {**new_ext, "panel": panel} if panel_mm else new_ext)
        new_vol = net_volume_liters(probe, cab_type)
        ext = {k: round(v, 1) for k, v in new_ext.items()}
        if new_vol <= 0 or abs(new_vol - target_vb) / target_vb < 0.005 or at_limit:
            break
        ratio = float(target_vb) / float(new_vol)

    achieved = net_volume_liters(
        spec_copy(spec, {**ext, "panel": panel} if panel_mm else ext), cab_type)
    if achieved < target_vb - 0.05:
        reasons.append(
            f"volume alvo {target_vb:.1f} L inalcançável com as restrições "
            f"(máximo possível ≈ {achieved:.1f} L)"
        )
    return ext, reasons
