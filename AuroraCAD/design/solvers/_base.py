"""Base do pipeline 3.1 — contrato ``Solver`` (Fase 3.1, PLANO v6).

Cada solver do pipeline:

- recebe o ``DesignCandidate`` completo, aplica sua transformação **determinística**
  e devolve o mesmo candidato (mutado); nenhum solver retorna um objeto novo a
  menos que o tipo seja imutável.
- nunca gera artefatos (desenhos/PDF/DXF/BOM/STEP/STL) — Fast Evaluation.
- tem ``id`` curto e estável para relatórios/rastreio (ex.: ``"volume"``).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class Solver(ABC):
    """Contrato de um estágio do pipeline de síntese."""

    id: str = "solver"

    @abstractmethod
    def solve(self, candidate: Any) -> Any:
        """Aplica a transformação do estágio ao candidato e o devolve.

        Implementação concreta deve mutar e retornar o mesmo candidato.
        """
        raise NotImplementedError


__all__ = ["Solver"]
