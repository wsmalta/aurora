"""VolumeSolver — alvo acústico de volume/Qtc/Fc/F3 por gabinete (Fase 3.1, PLANO v6).

Dado o DriverTS (``candidate.drivers``) e o volume alvo:
  - ``request.target_volume_l`` se definido; senão o volume líquido real da spec.

Escreve em ``candidate.acoustic[cab_type]`` e ``candidate.volume_liters[cab_type]``.
"""
from __future__ import annotations

from design.solvers._base import Solver
from design.solvers._common import net_volume_liters
from design.solvers.legacy import acoustic_target
from design.types import DesignCandidate


class VolumeSolver(Solver):
    id: str = "volume"

    def solve(self, candidate: DesignCandidate) -> DesignCandidate:
        request = candidate.request
        for cab_type, spec in candidate.specs.items():
            driver = candidate.drivers.get(cab_type)
            if driver is None:
                continue
            vb = None
            if request is not None:
                vb = getattr(request, "target_volume_l", None)
            if not vb:
                vb = net_volume_liters(spec, cab_type)
            vol = acoustic_target(driver, vb)
            candidate.acoustic[cab_type] = vol
            candidate.volume_liters[cab_type] = vol.get("volume_liters")
        return candidate


__all__ = ["VolumeSolver"]
