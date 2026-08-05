"""SynthesisEngine — camada de SÍNTESE do Goal-Driven Design Loop (Fase B / 3.1).

A implementação moveu-se para ``design.synthesis_engine`` (Fase 3.1 do plano v6:
pipeline de solvers em uma passada). Este módulo permanece como ponto de import
estável — ``from design.synthesis import SynthesisEngine`` continua válido.
"""

from __future__ import annotations

from design.synthesis_engine import SynthesisEngine

__all__ = ["SynthesisEngine"]
