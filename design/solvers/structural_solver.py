"""StructuralSolver — travessas prescritas por gabinete (Fase 3.1/3.2, PLANO v6).

Envolve ``structural.advisor.prescribe_bracing`` (Structural Prescriber). Um
override manual ``request.brace_override`` tem prioridade sobre a prescrição.

Na **3.2** o override é também **aplicado à spec** do candidato (pydantic copy com
``brace_type``/``brace_quantity``), e o volume líquido + acústica são recomputados —
a travessa muda o volume ocupado dentro da caixa. Determinístico; nenhum desenho.
"""
from __future__ import annotations

from design.solvers._base import Solver
from design.solvers._common import net_volume_liters, spec_copy
from design.solvers.legacy import prescribed_braces
from design.types import DesignCandidate


class StructuralSolver(Solver):
    id: str = "structural"

    def solve(self, candidate: DesignCandidate) -> DesignCandidate:
        request = candidate.request
        override = None
        if request is not None:
            override = getattr(request, "brace_override", None) or None
        for cab_type, spec in candidate.specs.items():
            ov = None
            if isinstance(override, dict):
                ov = override.get(cab_type)
            if ov:
                b_type = ov.get("brace_type", "none")
                b_qty = int(ov.get("brace_quantity", 0) or 0)
                # Aplica a travessa à spec (volume ocupado muda dentro da caixa).
                candidate.specs[cab_type] = spec_copy(
                    spec, {"brace_type": b_type, "brace_quantity": b_qty}
                )
                candidate.braces[cab_type] = {
                    "prescribed_brace_type": b_type,
                    "prescribed_brace_quantity": b_qty,
                    "override": True,
                }
                self._resync(candidate, cab_type)
            else:
                candidate.braces[cab_type] = prescribed_braces(spec)
        return candidate

    def _resync(self, candidate: DesignCandidate, cab_type: str) -> None:
        spec = candidate.specs.get(cab_type)
        if spec is None:
            return
        vb = net_volume_liters(spec, cab_type)
        candidate.volume_liters[cab_type] = vb
        driver = candidate.drivers.get(cab_type)
        if driver is None:
            return
        from design.solvers.legacy import acoustic_target

        candidate.acoustic[cab_type] = acoustic_target(driver, vb)


__all__ = ["StructuralSolver"]
