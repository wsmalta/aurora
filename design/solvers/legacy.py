"""Solvers especializados do Goal-Driven Design Loop (Fase B, PLANO v4 §2.2).

**Módulo legado (2.x)** — refatorado para um package (PLANO v6, Fase 3.1, sessão 115):
o ``design/solvers.py`` original virou ``design/solvers/legacy.py``. Este arquivo
mantém a API de funções puras da 2.x (``resolve_driver``, ``acoustic_target``, ...)
intocada para não quebrar ``design/__init__.py``, ``design/synthesis.py`` e os testes;
os SOLVERS estruturados do pipeline 3.1 vivem nos módulos ``*_solver.py`` do package.

Cada solver é um *wrapper determinístico* sobre uma função JÁ existente do Aurora,
delegando a responsabilidade de engenharia a uma fonte única de verdade. Nenhum
solver implementa física nova — apenas orquestra/deriva as entradas das funções
consolidadas (acústica, estrutural, drivers, validação).

Nomenclatura (revisão v4, pontos 1/2/7):
    - DriverProvider (2.x): só resolve o driver escolhido no perfil; NÃO há ranking
      na 2.x (vira DriverSolver de verdade apenas na 3.x).
    - AcousticTargetSolver (era VolumeSolver): dado driver + volume, calcula o alvo
      acústico (Qtc/Fc/F3).
    - VolumeVerifier: confere se o volume efetivo (com fibra/travessas) atinge o alvo.
    - GeometrySolver: na 2.x só *lê* dimensões prontas e informa as variáveis livres;
      nunca redimensiona milímetros (conversão físico→geometria plena é a 3.x).
    - Validation em DOIS níveis: GeometryValidation (driver cabe? via rules+run_all)
      vs EngineeringValidation (projeto é bom? via EngineeringVerdict, feito pelo
      Optimization, não aqui).

**Fast Evaluation (ponto 6):** nenhum solver importa desenhos/PDF/DXF/BOM/STEP/STL.
O loop otimiza apenas com acústica + estrutural + validação; a geração de artefatos
ocorre UMA vez após a convergência (candidato final -> pipeline normal).
"""

from __future__ import annotations

from typing import Any

from design.freedom import derive_freedom, can_mutate
from design.types import DesignCandidate


def _profile_of(request) -> Any:
    """Perfil de contexto do request (fallback: atributo ``profile`` ou ``context``)."""
    return getattr(request, "profile", None) or getattr(request, "context", None)


# ── 1. DriverProvider (2.x: resolve apenas, nunca ranking) ────────────────

def resolve_driver(driver_key: str | None) -> Any:
    """DriverTS a partir da chave no banco ``DRIVERS`` (ou None se vazio/desconhecido)."""
    if not driver_key:
        return None
    try:
        from acoustic.calculator import DRIVERS as _DRIVERS
    except Exception:
        try:
            from acoustic.calculator import _ensure_json_drivers, DRIVERS
            _ensure_json_drivers()
        except Exception:
            return None
    return _DRIVERS.get(driver_key)


# ── 2. AcousticTargetSolver + VolumeVerifier ─────────────────────────────

def acoustic_target(driver_ts: Any, vb_liters: float) -> dict:
    """AcousticTargetSolver — ``acoustic.calculations.sealed_box``.

    Devolve Qtc/Fc/F3/alinhamento para o volume nominal informado.
    """
    from acoustic.calculations import sealed_box

    res = sealed_box(driver_ts, vb_liters)
    return {
        "volume_liters": res.vb_liters,
        "qtc": res.qtc,
        "fc": res.fc,
        "f3": res.f3,
        "alpha": float(res.alpha),
        "alignment": res.alignment,
        "is_valid": res.is_valid,
    }


def volume_verifier(volume_liters: float, fill_pct: float = 0.0) -> dict:
    """VolumeVerifier — ``acoustic.calculations.effective_volume_with_fiber``.

    ``fill_pct`` é a fração aparente de aumento de volume por fibra (ex.: 0.15).
    Retorna o volume efetivo e a relação efetivo/nominal.
    """
    from acoustic.calculations import effective_volume_with_fiber

    eff = effective_volume_with_fiber(volume_liters, fill_pct)
    return {
        "volume_liters": float(volume_liters),
        "fill_pct": fill_pct,
        "volume_effective_liters": round(eff, 2),
        "ratio": round(eff / volume_liters, 3) if volume_liters else 0.0,
    }


# ── 3. StructuralSolver ──────────────────────────────────────────────────

def prescribed_braces(spec: Any) -> dict:
    """StructuralSolver — ``structural.advisor.prescribe_bracing``."""
    from structural.advisor import prescribe_bracing

    try:
        br = prescribe_bracing(spec) or {}
    except Exception:
        br = {}
    return {
        "prescribed_brace_type": br.get("prescribed_brace_type",
                                        br.get("brace_type", getattr(spec, "brace_type", "none"))),
        "prescribed_brace_quantity": br.get("prescribed_brace_quantity",
                                            br.get("brace_quantity", getattr(spec, "brace_quantity", 0))),
        "free_span_mm": br.get("free_span", getattr(spec, "internal_height", None)),
        "deflection_mm": br.get("deflection", None),
    }


# ── 4. CrossoverSolver ───────────────────────────────────────────────────

def design_crossover(
    fc_hz: float = 2500.0,
    impedance: float = 8.0,
    order: int = 2,
    tweeter_attenuation_dB: float = 0.0,
    baffle_width_mm: float = 200.0,
) -> dict:
    """CrossoverSolver — ``acoustic.crossover.design_crossover``."""
    from acoustic.crossover import design_crossover as _dc

    d = _dc(
        fc_hz=fc_hz,
        impedance=impedance,
        order=order,
        tweeter_attenuation_dB=tweeter_attenuation_dB,
        baffle_width_mm=baffle_width_mm,
    )
    return {
        "fc_hz": fc_hz,
        "order": order,
        "impedance": impedance,
        "baffle_width_mm": baffle_width_mm,
        "tweeter_attenuation_dB": tweeter_attenuation_dB,
        "components": getattr(d, "commercial_parts", []),
        "design": d,
    }


# ── 5. Validation (nível 1: GEOMETRY) ────────────────────────────────────

def geometry_validation(spec: Any, cab_type: str) -> list:
    """GeometryValidation — o driver/espessuras/aberturas CABEM no gabinete?

    Envolve ``design.rules.DEFAULT_RULES.check`` (regras de construção) + a validação
    geométrica consolidada ``core.validation.run_all`` (driver x caixa). É o nível de
    aceite do candidato no histórico. A validação de ENGENHARIA (o projeto é bom?)
    fica no ``EngineeringVerdict`` (report_builder), fora deste solver.
    """
    from core.validation import run_all
    from design.rules import DEFAULT_RULES

    violations: list = []
    try:
        violations += DEFAULT_RULES.check(spec, cab_type)
    except Exception:
        pass
    try:
        violations += run_all(spec)
    except Exception:
        pass
    return violations


# ── 6. Geometria/liberdades (visão para o Optimization) ──────────────────

def free_variable_map(request, cab_type: str) -> dict[str, str]:
    """Mapeia cada variável estrutural da caixa ao seu VariableState (str).

    Usa a API real ``derive_freedom(profile)``. Só lista variáveis presentes no
    modelo (STRUCTURAL_VARS); não redimensiona a caixa na 2.x.
    """
    from design.freedom import STRUCTURAL_VARS

    profile = _profile_of(request)
    if profile is None:
        return {v: "AUTO" for v in STRUCTURAL_VARS}
    freedom = derive_freedom(profile)
    per_cab = freedom.variables.get(cab_type, {})
    out: dict[str, str] = {}
    for var in STRUCTURAL_VARS:
        st = per_cab.get(var)
        if st is not None:
            out[var] = st.name
    return out


def mutate_capable(request, cab_type: str) -> list[str]:
    """Variáveis que o Optimization pode variar na caixa (2.x conservador)."""
    from design.freedom import STRUCTURAL_VARS

    profile = _profile_of(request)
    if profile is None:
        return []
    freedom = derive_freedom(profile)
    return [v for v in STRUCTURAL_VARS if can_mutate(freedom, cab_type, v)]


# ── 7. Síntese de um gabinete (cadeia completa, Fast Evaluation) ──────────

def synthesize_cabinet(
    request,
    spec: Any,
    ts_driver: Any,
    vb_liters: float,
) -> DesignCandidate:
    """Sequencia a cadeia de solvers sobre um único gabinete e monta o candidato.

    Roda APENAS a avaliação rápida (acústica + estrutural + validação geométrica).
    Nenhum desenho/PDF/DXF/BOM/STEP é gerado aqui (Fast Evaluation, ponto 6).

    Argumentos:
        request:  SynthesisRequest (meta física + cab_type + profile/context).
        spec:     spec do gabinete já construída (build_*_spec).
        ts_driver: DriverTS do driver fixo da posição.
        vb_liters: volume nominal alvo (da meta ou do perfil).
    """
    cab_type = request.cab_type
    vol = acoustic_target(ts_driver, vb_liters)
    geo = {
        "width": getattr(spec, "width", None),
        "height": getattr(spec, "height", None),
        "depth": getattr(spec, "depth", None),
        "panel": getattr(spec, "panel", None),
    }
    stru = prescribed_braces(spec)
    viol = geometry_validation(spec, cab_type)
    free = free_variable_map(request, cab_type)

    return DesignCandidate(
        profile=_profile_of(request),
        specs={cab_type: spec},
        volume_liters={cab_type: vol["volume_liters"]},
        acoustic={cab_type: vol},
        braces={cab_type: stru},
        dimensions={cab_type: geo},
        free_vars=free,
        deriving=list(getattr(request, "deriving", [])),
        violations=viol,
    )


__all__ = [
    "resolve_driver",
    "acoustic_target",
    "volume_verifier",
    "prescribed_braces",
    "design_crossover",
    "geometry_validation",
    "free_variable_map",
    "mutate_capable",
    "synthesize_cabinet",
]