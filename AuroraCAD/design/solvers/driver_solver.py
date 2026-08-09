"""DriverSolver — resolve o DriverTS de cada posição do candidato (Fase 3.1, PLANO v6).

Prioridade de resolução (determinística):
  1. ``request.driver`` — chave explícita válida no banco (override manual).
  2. ``request.driver_auto`` — ``recommend_best_drivers(volume_alvo, goal, is_subwoofer)``.
  3. Fallback — driver_key da topologia (``ResolvedPosition.driver_key``).

Escreve em ``candidate.drivers[cab_type] = DriverTS``.
"""
from __future__ import annotations

from design.solvers._base import Solver
from design.solvers._common import net_volume_liters, profile_of
from design.types import DesignCandidate


class DriverSolver(Solver):
    id: str = "driver"

    def solve(self, candidate: DesignCandidate) -> DesignCandidate:
        request = candidate.request
        profile = profile_of(candidate)
        for cab_type, spec in candidate.specs.items():
            driver = self._resolve_driver(request, profile, cab_type, spec)
            if driver is not None:
                candidate.drivers[cab_type] = driver
        return candidate

    def _resolve_driver(self, request, profile, cab_type: str, spec):
        from design.solvers.legacy import resolve_driver

        key = self._resolve_key(request, profile, cab_type, spec)
        if not key:
            return None
        try:
            return resolve_driver(key)
        except Exception:
            return None

    def _resolve_key(self, request, profile, cab_type: str, spec) -> str | None:
        # 1. Override manual explicito (chave valida no banco).
        if request is not None:
            explicit = getattr(request, "driver", None) or ""
            if explicit:
                from design.solvers.legacy import resolve_driver

                try:
                    if resolve_driver(explicit) is not None:
                        return explicit
                except Exception:
                    pass
            # 2. Selecao automatica por objetivo.
            if getattr(request, "driver_auto", False):
                auto = self._auto_key(request, profile, cab_type, spec)
                if auto:
                    return auto
        # 3. Fallback da topologia.
        return self._topology_key(profile, cab_type)

    def _auto_key(self, request, profile, cab_type: str, spec) -> str | None:
        from acoustic.evaluation import ListeningGoal, recommend_best_drivers

        vb = getattr(request, "target_volume_l", None) or net_volume_liters(spec, cab_type)
        goal = getattr(request, "goal", None) or getattr(profile, "goal", None) or "general"
        if not isinstance(goal, ListeningGoal):
            goal = ListeningGoal.from_profile(str(goal))
        recs = recommend_best_drivers(vb, goal, is_subwoofer=(cab_type == "subwoofer"))
        if recs:
            return recs[0]["driver_key"]
        return None

    def _topology_key(self, profile, cab_type: str) -> str | None:
        from config.builders import resolve_topology

        try:
            _, resolved = resolve_topology(profile)
        except Exception:
            return None
        for rp in resolved:
            if getattr(rp, "cab_type", None) == cab_type:
                return getattr(rp, "driver_key", None)
        return None


__all__ = ["DriverSolver"]
