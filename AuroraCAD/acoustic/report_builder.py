"""Camada 3 — `report_builder.py`.

Monta o `EvaluationReport` único consumido por GUI/CLI/PDF/dossier, agregando
as camadas 1 (calculations) e 2 (evaluation) e a decisão de engenharia
(`EngineeringVerdict`) com scores parciais sempre visíveis.

Nenhuma formatação/UI aqui — apenas construção de estruturas de dados.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from acoustic.evaluation import (
    AlignmentEvaluator,
    ConfidenceLevel,
    DriverSuitability,
    EngineeringTradeoffs,
    ExpectedAudience,
    ListeningCharacter,
    ListeningGoal,
    PowerAnalysis,
    SoundSignature,
    engineering_tradeoffs,
    expected_audience,
    expected_sound_signature,
    headroom_analysis,
    listening_character,
    power_analysis,
)

# ── Disciplinas do painel de engenharia ─────────────────────────────────────

COMPONENTS = ["structural", "acoustic", "electrical", "manufacturing", "cost"]

# Pesos de escolha de produto (configuráveis, não lei física).
_WEIGHTS = {
    "structural": 0.25,
    "acoustic": 0.30,
    "electrical": 0.15,
    "manufacturing": 0.20,
    "cost": 0.10,
}

_CRITICAL_THRESHOLD = 45.0  # abaixo disso, sozinho inviabiliza
_TOLERANCE_THRESHOLD = 65.0  # abaixo disso -> APROVADO com avisos

_CRITICAL_COMPONENTS = ("structural", "acoustic", "electrical")


# ── Confiança por parâmetro (AJUSTE v3) ──────────────────────────────────────

@dataclass
class FieldConfidence:
    qtc: ConfidenceLevel = ConfidenceLevel.EXACT
    fc: ConfidenceLevel = ConfidenceLevel.EXACT
    volume: ConfidenceLevel = ConfidenceLevel.EXACT
    volume_with_fiber: ConfidenceLevel = ConfidenceLevel.HEURISTIC
    frequency_response: ConfidenceLevel = ConfidenceLevel.CALCULATED
    spl_max: ConfidenceLevel = ConfidenceLevel.ESTIMATED
    in_room: ConfidenceLevel = ConfidenceLevel.GUESS

    def stars(self, param: str) -> str:
        level = getattr(self, param, ConfidenceLevel.GUESS)
        return "\u2605" * level.value + "\u2606" * (5 - level.value)


# ── Painel de engenharia ──────────────────────────────────────────────────────

@dataclass
class EngineeringComponent:
    id: str          # key estável ("acoustic", ...)
    name: str        # display ("Acústica", ...)
    score: int  # 0..100
    weight: float
    source: str


@dataclass
class ManufacturingScore:
    simple_parts: int
    few_cuts: int
    no_angles: int
    low_machining: int
    weight_penalty: int = 0
    score: int = 0


@dataclass
class OverallEngineeringScore:
    components: list[EngineeringComponent]
    value: int
    grade: str

    def partial(self, name: str) -> int | None:
        for c in self.components:
            if c.name == name or c.id == name:
                return c.score
        return None


@dataclass
class EngineeringVerdict:
    status: str  # "APROVADO" | "REQUER REVISÃO"
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    explanation: str = ""

    @property
    def approved(self) -> bool:
        return self.status == "APROVADO"


# ── Posição avaliada ────────────────────────────────────────────────────────────

@dataclass
class PositionEvaluation:
    position: str
    cab_type: str
    driver: str
    goal: ListeningGoal
    alignment: object  # AlignmentResult
    suitability: object | None  # SuitabilityResult | None
    character: object  # ListeningCharacter
    signature: object  # SoundSignature
    audience: object  # ExpectedAudience
    tradeoffs: EngineeringTradeoffs
    power: PowerAnalysis
    recommendations: list
    confidence: FieldConfidence
    structural: object | None  # StructuralReport | None


@dataclass
class EvaluationReport:
    goal: ListeningGoal
    positions: list[PositionEvaluation]
    system: object | None  # SystemIntegration | None
    overall: OverallEngineeringScore
    verdict: EngineeringVerdict
    notes: list[str] = field(default_factory=list)


# ── Construção do painel de engenharia ──────────────────────────────────────────

def _manufacturing(panel_count: int, has_brace: bool, weight_kg: float) -> ManufacturingScore:
    simple_parts = 100 if 4 <= panel_count <= 9 else (70 if panel_count <= 12 else 50)
    few_cuts = 100 if panel_count <= 8 else (75 if panel_count <= 12 else 55)
    no_angles = 100
    low_machining = 80 if has_brace else 100
    wt = 0 if not weight_kg else max(0, int((weight_kg - 8) * 1.5))
    score = int(0.35 * simple_parts + 0.20 * few_cuts + 0.15 * no_angles
                + 0.20 * low_machining - wt)
    return ManufacturingScore(
        simple_parts=simple_parts, few_cuts=few_cuts, no_angles=no_angles,
        low_machining=low_machining, weight_penalty=wt,
        score=max(0, min(100, score)),
    )


def _grade(value: int) -> str:
    if value >= 85:
        return "Excelente"
    if value >= 70:
        return "Bom"
    if value >= 55:
        return "Regular"
    return "Ruim"


def electrical_score(headroom: object | None) -> int:
    if headroom is None:
        return 60
    if getattr(headroom, "safe", False):
        return 100
    if getattr(headroom, "status", "") == "Risco":
        return 40
    return 70


def _cost_score(budget: float | None, est_cost: float | None) -> int:
    if not budget or not est_cost:
        return 70
    ratio = est_cost / budget
    if ratio <= 1.0:
        return 85
    if ratio <= 1.25:
        return 65
    if ratio <= 1.5:
        return 40
    return 25


_EXPLANATORY_WARNINGS = {
    "manufacturing": "Fabricação: Complexidade mecânica elevada (score {score:.0f}/100, abaixo de 65 — exige maior atenção em cortes, esquadro e usinagem)",
    "structural": "Estrutural: Rigidez sob o limiar ideal (score {score:.0f}/100, abaixo de 65 — recomendável atenção ao reforço interno)",
    "acoustic": "Acústica: Alinhamento acústico fora do alvo ideal (score {score:.0f}/100, abaixo de 65)",
    "electrical": "Elétrica: Headroom ou adequação elétrica justa (score {score:.0f}/100, abaixo de 65)",
    "cost": "Custo: Orçamento acima do planejado (score {score:.0f}/100, abaixo de 65)",
}


def _decide_verdict(overall: OverallEngineeringScore) -> EngineeringVerdict:
    scores = {c.id: c.score for c in overall.components}
    blockers = [c for c in _CRITICAL_COMPONENTS if scores.get(c, 0) < _CRITICAL_THRESHOLD]
    if blockers:
        return EngineeringVerdict(
            status="REQUER REVISÃO",
            blockers=blockers,
            explanation=(
                f"Uma ou mais disciplinas críticas ficaram abaixo de {_CRITICAL_THRESHOLD:.0f}: "
                f"{', '.join(blockers)}. O conjunto é limitado pelo 'gargalo' mais baixo."
            ),
        )
    warnings = []
    for cid, score in scores.items():
        if score < _TOLERANCE_THRESHOLD:
            template = _EXPLANATORY_WARNINGS.get(cid, f"{ids_name_label(cid)} ({{score:.0f}} < 65)")
            warnings.append(template.format(score=score))
    if warnings:
        return EngineeringVerdict(
            status="APROVADO",
            warnings=warnings,
            explanation="APROVADO com avisos: " + "; ".join(warnings) + ".",
        )
    return EngineeringVerdict(
        status="APROVADO",
        explanation="Todas as disciplinas dentro da tolerância. Projeto APROVADO.",
    )


_COMPONENT_LABEL = {
    "structural": "Estrutural", "acoustic": "Acústica", "electrical": "Elétrica",
    "manufacturing": "Fabricação", "cost": "Custo",
}


def ids_name_label(cid: str) -> str:
    return _COMPONENT_LABEL.get(cid, cid)


def build_overall(
    *,
    acoustic_score: float,
    structural_score: float,
    electrical_score_v: float,
    manufacturing_score: float,
    cost_score: float,
) -> OverallEngineeringScore:
    components = [
        EngineeringComponent("acoustic", "Acústica", int(round(acoustic_score)), _WEIGHTS["acoustic"],
                             "AlignmentEvaluator + CCI"),
        EngineeringComponent("structural", "Estrutural", int(round(structural_score)), _WEIGHTS["structural"],
                             "StructuralAdvisor"),
        EngineeringComponent("electrical", "Elétrica", int(round(electrical_score_v)), _WEIGHTS["electrical"],
                             "PowerAnalysis + crossover"),
        EngineeringComponent("manufacturing", "Fabricação", int(round(manufacturing_score)), _WEIGHTS["manufacturing"],
                             "ManufacturingScore"),
        EngineeringComponent("cost", "Custo", int(round(cost_score)), _WEIGHTS["cost"],
                             "Valuation do dossier"),
    ]
    value = int(round(sum(c.score * c.weight for c in components)))
    return OverallEngineeringScore(components, value, _grade(value))


def build_evaluation_report(
    positions: list[dict],
    *,
    goal: ListeningGoal | str | None = None,
    system: object | None = None,
    budget: float | None = None,
    notes: list[str] | None = None,
) -> EvaluationReport:
    if goal is None or isinstance(goal, str):
        goal = ListeningGoal.from_profile(goal)

    position_evals: list[PositionEvaluation] = []
    acoustics: list[float] = []
    struct_scores: list[float] = []
    elec_scores: list[float] = []
    cost_scores: list[float] = []
    mfg_scores: list[float] = []

    for p in positions:
        box = p["box"]
        cab_type = p.get("cab_type", "satellite")

        align = AlignmentEvaluator(goal).evaluate(box, power_w=p.get("power_w"))
        suit = DriverSuitability().evaluate(box, goal) if box.driver else None

        amp = p.get("amp_power")
        power = power_analysis(box.driver.power_rms or 100, amp)
        hs = headroom_analysis(box.driver.power_rms or 100, amp)

        struct_report = p.get("structural")
        struct_score = float(struct_report.structural_score) if struct_report else 60.0
        elec = electrical_score(hs)
        cost = float(_cost_score(budget, p.get("est_cost")))
        mfd = _manufacturing(p.get("panel_count", 6),
                                 p.get("has_brace", True),
                                 p.get("weight_kg", 0.0))

        position_evals.append(PositionEvaluation(
            position=p.get("position", cab_type),
            cab_type=cab_type,
            driver=p["driver"],
            goal=goal,
            alignment=align,
            suitability=suit,
            character=listening_character(goal, box),
            signature=expected_sound_signature(goal, box),
            audience=expected_audience(goal, box),
            tradeoffs=engineering_tradeoffs(goal, box),
            power=power,
            recommendations=p.get("recommendations") or [],
            confidence=FieldConfidence(),
            structural=struct_report,
        ))

        acoustics.append(float(align.application_score))
        struct_scores.append(struct_score)
        elec_scores.append(float(elec))
        cost_scores.append(cost)
        mfg_scores.append(float(mfd.score))

    avg_acoustic = sum(acoustics) / len(acoustics) if acoustics else 0.0
    avg_structural = sum(struct_scores) / len(struct_scores) if struct_scores else 60.0
    avg_electrical = sum(elec_scores) / len(elec_scores) if elec_scores else 60.0
    avg_cost = sum(cost_scores) / len(cost_scores) if cost_scores else 70.0
    avg_mfg = sum(mfg_scores) / len(mfg_scores) if mfg_scores else 0.0

    overall = build_overall(
        acoustic_score=avg_acoustic,
        structural_score=avg_structural,
        electrical_score_v=avg_electrical,
        manufacturing_score=avg_mfg,
        cost_score=avg_cost,
    )
    verdict = _decide_verdict(overall)

    return EvaluationReport(
        goal=goal,
        positions=position_evals,
        system=system,
        overall=overall,
        verdict=verdict,
        notes=notes or [],
    )


# Alias público conveniente
build_report = build_evaluation_report