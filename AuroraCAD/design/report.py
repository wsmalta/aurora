"""Synthesis + Optimization Report do Goal-Driven Design Loop (Fase B + 3.x).

Revisão v4 do plano (§2.3/§9): relatório determinístico que consolida a trilha de
síntese (``DesignCandidate.deriving``) e o histórico do loop (``DesignLoopResult``)
em texto/estrutura de dados consumíveis por CLI/GUI/PDF.

3.x: cada iteração registra ``accepted`` + a ``action`` aplicada + o **efeito medido**
(ΔQtc/ΔVb/Δdisciplina vs iteração anterior) e os **motivos** de não-convergência
(gates + constraints + impossibilidade) — transparência total do loop.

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


def _row_acoustic(candidate: Any) -> dict[str, dict]:
    """Resumo acústico por caixa (Vb/Qtc/Fc/F3) para uma linha de histórico."""
    acoustic = getattr(candidate, "acoustic", {}) or {}
    out: dict[str, dict] = {}
    for ct, a in acoustic.items():
        out[ct] = {
            "volume_liters": a.get("volume_liters"),
            "qtc": a.get("qtc"),
            "fc": a.get("fc"),
            "f3": a.get("f3"),
        }
    return out


def _action_text(action: Any) -> str:
    if action is None:
        return ""
    target = getattr(action, "target", "")
    var = getattr(action, "var", "")
    delta = getattr(action, "delta", "")
    if target == "volume_target":
        return f"Ação: aumentar volume ({delta or var or 'volume'})"
    if target == "qtc_target":
        return f"Ação: objetivo Qtc ({delta or 'Qtc alvo'})"
    if target == "structural_min":
        return f"Ação: reforço estrutural ({delta or 'travessa'})"
    if target == "panel_min":
        return f"Ação: espessura de parede ({delta or 'painel'})"
    if target == "absorption":
        return f"Ação: fibra acústica ({delta or 'manta'})"
    return f"Ação: {delta or var or target}"


def optimization_report(result: DesignLoopResult) -> dict:
    """Optimization Report — histórico do loop (scores + ação + efeito + veredito).

    3.x: cada iteração registra ``accepted``, a ``action`` aplicada, o efeito medido
    (ΔQtc/ΔVb/Δdisciplinas vs iteração anterior) e a trilha ``deriving``.
    """
    rows = []
    prev_acoustic: dict[str, dict] = {}
    prev_scores: dict[str, float] = {}
    for rec in getattr(result, "history", []):
        cand = getattr(rec, "candidate", None)
        cur_acoustic = _row_acoustic(cand) if cand is not None else {}
        cur_scores = dict(getattr(rec, "scores", {}) or {})
        effect: dict[str, Any] = {}
        for ct, a in cur_acoustic.items():
            p = prev_acoustic.get(ct)
            if p is not None and a.get("qtc") is not None and p.get("qtc") is not None:
                effect[f"{ct}.ΔQtc"] = round(float(a["qtc"]) - float(p["qtc"]), 3)
            if p is not None and a.get("volume_liters") is not None and p.get("volume_liters") is not None:
                effect[f"{ct}.ΔVb"] = round(float(a["volume_liters"]) - float(p["volume_liters"]), 2)
        for cid, s in cur_scores.items():
            p = prev_scores.get(cid)
            if p is not None:
                effect[f"Δ{cid}"] = int(round(s - p))
        rows.append({
            "seq": getattr(rec, "seq", 0),
            "scores": cur_scores,
            "verdict": getattr(rec, "verdict", ""),
            "accepted": bool(getattr(rec, "accepted", False)),
            "action": _action_text(getattr(rec, "action", None)),
            "effect": effect,
            "acoustic": cur_acoustic,
            "deriving": list(getattr(cand, "deriving", []) or []) if cand is not None else [],
        })
        prev_acoustic = cur_acoustic
        prev_scores = cur_scores
    final = getattr(result, "final", None)
    best = getattr(result, "best_so_far", None)
    return {
        "mode": getattr(result, "mode", "frozen"),
        "converged": getattr(result, "converged", False),
        "reason": getattr(result, "reason", ""),
        "reasons": list(getattr(result, "reasons", []) or []),
        "neighborhood": bool(getattr(result, "neighborhood", False)),
        "neighbors_evaluated": int(getattr(result, "neighbors_evaluated", 0) or 0),
        "iterations": len(rows),
        "history": rows,
        "final": synthesis_report(final) if final is not None else None,
        "best_so_far": synthesis_report(best) if best is not None else None,
    }


def render_optimization_text(result: DesignLoopResult) -> str:
    """Versão texto do Optimization Report (CLI/PDF simples)."""
    rep = optimization_report(result)
    nb = ""
    if rep["neighborhood"]:
        nb = f"  Neighborhood: SIM ({rep['neighbors_evaluated']} vizinhos avaliados)"
    lines = [
        f"═══ GOAL-DRIVEN DESIGN LOOP — Optimization Report ═══",
        f"Modo: {rep['mode']}{nb}   Iterações: {rep['iterations']}   "
        f"Convergiu: {'sim' if rep['converged'] else 'não'} ({rep['reason']})",
    ]
    for row in rep["history"]:
        scores = "  ".join(f"{k}={v:.0f}" for k, v in (row["scores"] or {}).items())
        acc = "aceita" if row["accepted"] else "revertida"
        lines.append(f"  iter {row['seq']:>2} [{acc}]: {scores}  [{row['verdict']}]")
        for ct, a in (row["acoustic"] or {}).items():
            lines.append(f"         {ct}: Vb {a.get('volume_liters','?')} L | "
                         f"Qtc {a.get('qtc','?')} | Fc {a.get('fc','?')} Hz | F3 {a.get('f3','?')} Hz")
        if row["action"]:
            lines.append(f"         {row['action']}")
        eff = row["effect"]
        if eff:
            eff_txt = "  ".join(f"{k} {v:+.2g}" for k, v in eff.items())
            lines.append(f"         efeito: {eff_txt}")
    reasons = rep["reasons"]
    if reasons:
        lines.append("── MOTIVOS (não convergiu) ──")
        lines.extend(f"  - {r}" for r in reasons)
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
