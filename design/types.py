"""Goal-Driven Design Loop — tipos centrais (Fase A do PLANO_GOAL_DESIGN_LOOP v2).

Contém as estruturas de dados determinísticas compartilhadas pelas camadas
Synthesis / Evaluation / Optimization do motor de síntese orientada por objetivo::

    Perfil → Síntese → Avaliação → Satisfaz? ──SIM──→ Finaliza
                                   │
                                   NÃO → Otimização → Nova geometria → Avaliação → ...

Esses tipos nunca dependem de formatação/persistência — são o "coração" do loop.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
class VariableState(Enum):
    """Estado de uma variável de projeto em relação ao otimizador.

    Substitui o antigo bloco booleano ``free_vars`` (revisão v2 do plano):

    - ``AUTO``          → livre para o Optimization Engine variar.
    - ``USER_DEFINED``  → o usuário escolheu no modo avançado (ex.: ``custom_dimensions``
      ou driver no seletor). Tratado **bloqueado** por default.
    - ``LOCKED``        → imutável (freeze global do perfil); nunca muda.

    O Optimization Engine nunca varia ``USER_DEFINED``/``LOCKED`` sem permissão explícita.
    """
    AUTO = "auto"
    USER_DEFINED = "user"
    LOCKED = "locked"


@dataclass
class DesignConstraints:
    """Limites de viabilidade do projeto (complementam os free_vars).

    ``free_vars`` diz *o que* pode mudar; ``constraints`` dizem *até onde* pode mudar.
    Um candidato que viole uma constraint é **descartado** a menos que
    ``allow_constraint_violation`` esteja ativo (default off, ver ``DesignConfig``).
    """
    max_width: Optional[float] = None           # ex.: 620
    max_height: Optional[float] = None          # ex.: 450
    max_depth: Optional[float] = None           # ex.: 340
    max_weight_kg: Optional[float] = None       # ex.: 35 por gabinete
    min_sensitivity_db: Optional[float] = None  # ex.: 88
    max_cost: Optional[float] = None            # ex.: 2500.0


@dataclass
class DesignCandidate:
    """Um projeto concreto produzido pela Synthesis e avaliado pela Evaluation.

    Cada candidato carrega a trilha de síntese em ``deriving`` (para o Synthesis
    Report) e só é aceito no histórico após passar por ``DesignRules.check`` +
    ``core.validation`` (na prática, nunca há candidato inválido no histórico).

    ``candidate_id``/``parent_candidate`` formam a árvore de otimização (revisão v4,
    ponto 5): facilitam debug, histórico e a reconstrução da árvore de busca.
    """
    profile: object                                 # ProjectProfile
    candidate_id: int = 0
    parent_candidate: Optional["DesignCandidate"] = field(default=None, repr=False, compare=False)
    request: object = field(default=None, repr=False, compare=False)   # SynthesisRequest que gerou
    specs: dict[str, object] = field(default_factory=dict, compare=False)   # pos -> spec
    volume_liters: dict[str, float] = field(default_factory=dict)
    braces: dict[str, dict] = field(default_factory=dict)    # pos -> {type, qty}
    dimensions: dict[str, dict] = field(default_factory=dict)  # pos -> {width,height,depth,panel}
    acoustic: dict[str, dict] = field(default_factory=dict, compare=False)   # pos -> sealed()
    drivers: dict[str, object] = field(default_factory=dict, compare=False)  # pos -> DriverTS (3.1)
    treatment: dict[str, dict] = field(default_factory=dict, compare=False)  # pos -> {manta, fibra, Vef} (3.1)
    crossover: dict[str, dict] = field(default_factory=dict, compare=False)  # pos -> CrossoverDesign (3.1)
    evaluation: object = field(default=None, repr=False, compare=False)      # EvaluationReport (3.1)
    free_vars: dict[str, str] = field(default_factory=dict, compare=False)   # cab -> state
    deriving: list[str] = field(default_factory=list)  # 1ª linha do Synthesis Report
    violations: list = field(default_factory=list, compare=False)     # RuleViolation/spec, se houver
    infeasible: list[str] = field(default_factory=list, compare=False)  # 3.x: restrições impossíveis


@dataclass
class SuggestedAction:
    """Emitido pelo Evaluation, aplicado pelo Optimization (revisão v2, §6).

    Declara a **meta física** (ex.: "volume +8%"), não o milímetro. O Optimization
    resolve a meta nas variáveis livres disponíveis (conversão físico→geometria).
    """
    var: str                 # depth/height/width/panel/brace/manta/driver/absorption
    delta: str               # "+10mm" | "volume +8%" | "window->cross" | "driver->..."
    target: str              # goal físico alvo (qtc_target, structural_min, ...)
    priority: int = 0        # ordem sugerida (menor = mais prioritário)


@dataclass
class SynthesisRequest:
    """Entrada do SynthesisEngine (revisão v3, §2.2/§2.3).

    Separa o *"o que"* (objetivo físico) do *"como"* (construção): carrega o driver, o
    volume/objetivo alvo e as variáveis livres; NÃO carrega geometria. A trilha
    ``deriving`` registra a cadeia de decisões de cada solver p/ o Synthesis Report.
    """
    goal: object                     # ListeningGoal
    cab_type: str                    # satellite/subwoofer/center/atmos
    driver: str                      # driver fixo (2.x) ou a resolver
    target_qtc: Optional[float] = None
    target_volume_l: Optional[float] = None     # derivado do driver+objetivo se None
    free_vars: dict = field(default_factory=dict)      # cab_type -> {var: VariableState}
    constraints: Optional[object] = None              # DesignConstraints
    profile: object = field(default=None, repr=False, compare=False)  # ProjectProfile (contexto)
    deriving: list = field(default_factory=list)      # trilha de síntese
    driver_auto: bool = False            # 3.1: resolver driver via recommend_best_drivers
    brace_override: Optional[dict] = None  # 3.1: {brace_type, brace_quantity} por cab_type
    panel_thickness: Optional[float] = None  # 3.2: espessura alvo do painel (mm), se definido
    fill_pct: Optional[float] = None       # 3.2: fração de fibra/manta alvo (0..1), se definido
    mutate_var: str = ""                   # 3.2: dimensão escolhida p/ volume_target (depth/height/width)


@dataclass
class OptimizationDecision:
    """Saída do Optimization p/ a próxima iteração (revisão v3, §2.2).

    Carrega o próximo ``SynthesisRequest`` (a meta a sintetizar) e as ações
    (``SuggestedAction``) que o originaram, permitindo rastrear *por que* a iteração
    seguinte aconteceu.
    """
    request: SynthesisRequest
    actions: list = field(default_factory=list)       # SuggestedAction[]
    reason: str = ""                 # converged | next_goal | maximize


@dataclass
class IterationRecord:
    """Uma iteração do loop: candidato + sua avaliação + a ação aplicada em seguida."""
    seq: int
    candidate: DesignCandidate
    scores: dict[str, float] = field(default_factory=dict)   # disciplina -> score 0..100
    action: Optional[SuggestedAction] = None
    verdict: str = ""
    accepted: bool = False            # 3.2: a mutação proposta foi aceita (melhorou o score)?


@dataclass
class DesignLoopResult:
    """Resultado determinístico de um loop (frozen ou free)."""
    mode: str = "frozen"                # frozen | free
    final: DesignCandidate = None
    history: list[IterationRecord] = field(default_factory=list)
    converged: bool = False
    reason: str = ""                     # converged | max_iterations | stall | frozen
    best_so_far: DesignCandidate = None
    reasons: list[str] = field(default_factory=list)   # 3.x: motivos (não convergiu / impossível)
    neighborhood: bool = False           # 3.x: neighborhood search ativo (múltiplas mutações)?
    neighbors_evaluated: int = 0         # 3.x: total de vizinhos avaliados no loop


__all__ = [
    "VariableState",
    "DesignConstraints",
    "DesignCandidate",
    "SuggestedAction",
    "SynthesisRequest",
    "OptimizationDecision",
    "IterationRecord",
    "DesignLoopResult",
]