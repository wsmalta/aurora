"""GeometrySolver — geometria (dimensões) dos gabinetes (Fase 3.1/3.2, PLANO v6).

Na 3.1 o request já nasce com os alvos físicos e a síntese é "em uma passada".
Na **3.2** o solver também converte as metas físicas do Optimization em geometria
concreta, mas apenas nas variáveis AUTO (``derive_freedom``/``can_mutate``):

- ``request.panel_thickness``  → espessura de parede alvo (preservando a invariante
  de frente: ``front = 2*panel`` p/ sat/sub/center; ``front = panel`` p/ atmos).
- ``request.target_volume_l``  → escala UMA dimensão (``mutate_var``, default depth)
  para atingir o volume líquido alvo via ``scale_dimensions_to_volume``.

Após mutar, o solver substitui a spec em ``candidate.specs`` (pydantic copy) e
**ressincroniza** ``volume_liters``/``acoustic`` com o volume líquido real da nova
geometria — os solvers seguintes (structural/treatment/evaluation/validation)
operam sobre a geometria mutada. Determinístico; nenhum desenho é gerado.
"""
from __future__ import annotations

from design.solvers._base import Solver
from design.solvers._common import (
    net_volume_liters,
    scale_dimensions_to_volume,
    scale_dimensions_to_volume_constrained,
    spec_copy,
)
from design.types import DesignCandidate


def _panel_updates(cab_type: str, panel: float) -> dict:
    """Atualizações de spec ao mudar a espessura do painel (invariantes do projeto)."""
    panel = float(panel)
    if cab_type == "atmos":
        return {"panel": panel, "front": panel}            # frente simples
    updates: dict = {"panel": panel, "front": panel * 2}   # frente dupla
    if cab_type == "subwoofer":
        updates["divider"] = panel * 2                     # divisória dupla
    return updates


class GeometrySolver(Solver):
    id: str = "geometry"

    def solve(self, candidate: DesignCandidate) -> DesignCandidate:
        request = candidate.request
        for cab_type, spec in candidate.specs.items():
            panel = None
            if request is not None:
                panel = getattr(request, "panel_thickness", None) or None
            dims = {
                "width": getattr(spec, "width", None),
                "height": getattr(spec, "height", None),
                "depth": getattr(spec, "depth", None),
                "panel": panel or getattr(spec, "panel", None),
            }

            # 1) Espessura de parede alvo (painel + invariante de frente).
            updates: dict = {}
            if panel:
                updates.update(_panel_updates(cab_type, panel))
                dims["panel"] = float(panel)

            # 2) Volume líquido alvo → escala as dimensões livres (3.x respeita
            #    constraints por eixo: FIXED não escala, MAX/RANGE clampa).
            mutate_var = ""
            target_vb = None
            if request is not None:
                mutate_var = getattr(request, "mutate_var", "") or ""
                target_vb = getattr(request, "target_volume_l", None)
            if target_vb:
                constraints = getattr(request, "constraints", None)
                if constraints is not None:
                    # Meta de volume EXPLÍCITA do usuário (TARGET) → escala multi-eixo
                    # para honrar o alvo o máximo possível. Meta de loop (mutate_var)
                    # → escala UMA dimensão (depth preferida), como na 3.2.
                    vol_meta = constraints.get(cab_type, "volume") if constraints else None
                    free_all = constraints.free_dims(cab_type) or ["depth"]
                    if vol_meta is not None:
                        free = [d for d in free_all]
                    else:
                        free = [mutate_var] if mutate_var in free_all else free_all[:1]
                    bounds = {d: constraints.limits(cab_type, d) for d in free}
                    scaled, reasons = scale_dimensions_to_volume_constrained(
                        spec, cab_type, float(target_vb),
                        dims=tuple(free), bounds=bounds, panel_mm=panel,
                    )
                    if reasons:
                        candidate.infeasible.extend(reasons)
                        candidate.deriving.extend(reasons)
                else:
                    scaled = scale_dimensions_to_volume(
                        spec, cab_type, float(target_vb),
                        dim=mutate_var or "depth", panel_mm=panel,
                    )
                for key in ("width", "height", "depth"):
                    updates[key] = scaled[key]
                    dims[key] = scaled[key]

            # Aplica a mutação na spec do candidato (fonte para os demais solvers).
            if updates:
                candidate.specs[cab_type] = spec_copy(spec, updates)

            candidate.dimensions[cab_type] = dims
            candidate.free_vars[cab_type] = self._free_vars(request, cab_type)

            # Ressincroniza volume líquido + acústica com a geometria efetiva.
            if updates:
                self._resync(candidate, cab_type)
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

    def _free_vars(self, request, cab_type: str) -> dict[str, str]:
        from design.solvers.legacy import free_variable_map

        return free_variable_map(request, cab_type)


__all__ = ["GeometrySolver"]
