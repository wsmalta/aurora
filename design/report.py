"""Synthesis + Optimization Report do Goal-Driven Design Loop (Fase B).

Revisão v4 do plano (§2.3/§9): relatório determinístico que consolida a trilha de
síntese (``DesignCandidate.deriving``) e o histórico do loop (``DesignLoopResult``)
em texto/estrutura de dados consumíveis por CLI/GUI/PDF.

Não gera desenhos; é um relatório de engenharia (não artefato de fabricação).
"""

from __future__ import annotations

from typing import Any

from design.types import DesignLoopResult


def synthesis_report(candidate: Any) -> dict:
    """Synthesis Report — a trilha ``deriving`` + o resumo físico do candidato."""
    dims = getattr(candidate, "dimensions", {}) or {}
    acoustic = getattr(candidate, "acoustic", {}) or {}
    braces = getattr(candidate, "braces", {}) or {}
    drivers = getattr(candidate, "drivers", {}) or {}
    treatment = getattr(candidate, "treatment", {}) or {}
    crossover = getattr(candidate, "crossover", {}) or {}

    lines = list(getattr(candidate, "deriving", []) or [])
    summary = {"candidate_id": getattr(candidate, "candidate_id", 0),
               "profile": getattr(getattr(candidate, "profile", None), "name", "")}
    for ct, spec in (getattr(candidate, "specs", {}) or {}).items():
        d = dims.get(ct, {})
        a = acoustic.get(ct, {})
        b = braces.get(ct, {})
        drv = drivers.get(ct)
        t = treatment.get(ct, {})
        xo = crossover.get(ct, {})
        drv_name = getattr(drv, "name", "?")
        t_info = ""
        if t:
            fill_pct = t.get('fill_pct', 0.0) or 0.0
            t_info = f" | manta {fill_pct * 100:.0f}% -> Vef {t.get('volume_effective_liters','?')} L"
        xo_info = ""
        if xo:
            xo_info = (
                f" | XO {xo.get('fc_hz','?')} Hz "
                f"L={_fmt(xo.get('lp_inductor_mh'))}mH "
                f"C={_fmt(xo.get('lp_capacitor_uf'))}uF"
            )
        lines.append(
            f"  {ct}: {d.get('width','?')}x{d.get('height','?')}x{d.get('depth','?')} mm "
            f"panel {d.get('panel','?')} | {drv_name} | Vb {a.get('volume_liters','?')} L | "
            f"Qtc {a.get('qtc','?')} Fc {a.get('fc','?')} Hz F3 {a.get('f3','?')} Hz | "
            f"brace {b.get('prescribed_brace_type','none')}/{b.get('prescribed_brace_quantity',0)}"
            f"{t_info}{xo_info}"
        )
    violations = getattr(candidate, "violations", []) or []
    if violations:
        lines.append(f"  VIOLAÇÕES ({len(violations)}): " +
                     "; ".join(_violation_text(v) for v in violations[:6]))
    return {"summary": summary, "lines": lines}


def optimization_report(result: DesignLoopResult) -> dict:
    """Optimization Report — histórico do loop (scores por disciplina + veredito).

    Fase 3.2: cada iteração registra ``accepted`` (a mutação física foi aceita?) e
    a trilha ``deriving`` do candidato proposto (ação → efeito aplicado).
    """
    rows = []
    for rec in getattr(result, "history", []):
        cand = getattr(rec, "candidate", None)
        rows.append({
            "seq": getattr(rec, "seq", 0),
            "scores": getattr(rec, "scores", {}),
            "verdict": getattr(rec, "verdict", ""),
            "accepted": bool(getattr(rec, "accepted", False)),
            "deriving": list(getattr(cand, "deriving", []) or []),
        })
    final = getattr(result, "final", None)
    best = getattr(result, "best_so_far", None)
    return {
        "mode": getattr(result, "mode", "frozen"),
        "converged": getattr(result, "converged", False),
        "reason": getattr(result, "reason", ""),
        "iterations": len(rows),
        "history": rows,
        "final": synthesis_report(final) if final is not None else None,
        "best_so_far": synthesis_report(best) if best is not None else None,
    }


def render_optimization_text(result: DesignLoopResult) -> str:
    """Versão texto do Optimization Report (CLI/PDF simples)."""
    rep = optimization_report(result)
    lines = [
        f"═══ GOAL-DRIVEN DESIGN LOOP — Optimization Report ═══",
        f"Modo: {rep['mode']}   Iterações: {rep['iterations']}   "
        f"Convergiu: {'sim' if rep['converged'] else 'não'} ({rep['reason']})",
    ]
    for row in rep["history"]:
        scores = "  ".join(f"{k}={v:.0f}" for k, v in (row["scores"] or {}).items())
        acc = "aceita" if row["accepted"] else "revertida"
        lines.append(f"  iter {row['seq']:>2} [{acc}]: {scores}  [{row['verdict']}]")
        for tr in (row["deriving"] or [])[:3]:
            lines.append(f"         └ {tr}")
    fin = rep["final"]
    if fin:
        lines.append("── CANDIDATO FINAL ──")
        lines.extend(fin["lines"])
    return "\n".join(lines)


def _fmt(value: Any) -> str:
    try:
        return f"{float(value):.3f}"
    except Exception:
        return "?"


def _violation_text(v: Any) -> str:
    msg = getattr(v, "message", None) or getattr(v, "msg", None)
    if msg:
        return str(msg)
    return str(v)


__all__ = ["synthesis_report", "optimization_report", "render_optimization_text"]