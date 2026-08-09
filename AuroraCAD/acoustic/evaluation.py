"""Camada 2 — núcleo de avaliação acústica/engenharia (AuroraCAD).

Substitui a avaliação binária de Qtc por uma avaliação **por objetivo de projeto**,
composta por scores determinísticos (conforme `PLANO_AVALIACAO_ACUSTICA.md` v4):

  ResponseScore   = 100 − k·erro_RMS  (curva teórica vs. resposta alvo)
  ExtensionScore  = f(F3)  (100 se F3 ≤ 30 Hz, decaimento contínuo)
  TransientScore  = f(overshoot, settling_time, ζ) — sistema de 2ª ordem
  SPLScore        = min(ThermalSPL, ExcursionSPL)   — o gargalo vence
  QtcScore        = penalização leve (curva contínua) — indicador, não driver

Pesos vêm de `goal_profiles.yaml` (configurável, normalizado para 1.0).
Nenhuma formatação/UI aqui — apenas dados e fórmulas. A camada 3 (`report_builder`)
construirá o `EvaluationResult` consumido por GUI/PDF/dossier.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from enum import Enum
from math import log10, sqrt

from acoustic.calculations import (
    EnclosureResult,
    sealed_box,
    frequency_response,
    spl_max_at,
    spl_excursion_at,
    damping_metrics,
    f3_global_system,
)


# ── Loader de pesos (auto-normalização, custom real) ──────────────────────

def _goal_yaml_path() -> str:
    return os.path.join(os.path.dirname(__file__), "goal_profiles.yaml")


DEFAULT_WEIGHTS: dict[str, dict[str, float]] = {
    "hifi": dict(response=0.40, extension=0.15, spl=0.10, transient=0.20, qtc=0.15),
    "home_theater": dict(response=0.25, extension=0.30, spl=0.25, transient=0.10, qtc=0.10),
    "movies": dict(response=0.25, extension=0.30, spl=0.30, transient=0.10, qtc=0.05),
    "studio": dict(response=0.45, extension=0.10, spl=0.05, transient=0.25, qtc=0.15),
    "party": dict(response=0.20, extension=0.20, spl=0.40, transient=0.10, qtc=0.10),
    "outdoor": dict(response=0.20, extension=0.20, spl=0.40, transient=0.10, qtc=0.10),
    "electronic_music": dict(response=0.25, extension=0.30, spl=0.25, transient=0.10, qtc=0.10),
    "rock": dict(response=0.25, extension=0.20, spl=0.30, transient=0.15, qtc=0.10),
    "general": dict(response=0.35, extension=0.25, spl=0.20, transient=0.10, qtc=0.10),
    "custom": dict(response=0.40, extension=0.20, spl=0.20, transient=0.10, qtc=0.10),
}

# Sinonimos yaml → nome canônico
_ALIASES = {"frequency": "response", "impact": "spl"}


def _load_goal_weights(path: str | None = None) -> dict[str, dict[str, float]]:
    """Carrega pesos do YAML, normalizando para soma 1.0 e mapeando aliases."""
    data = {k: dict(v) for k, v in DEFAULT_WEIGHTS.items()}
    try:
        import yaml

        with open(path or _goal_yaml_path(), encoding="utf-8") as f:
            raw = yaml.safe_load(f) or {}
    except Exception:
        raw = {}

    for goal, weights in raw.items():
        if not isinstance(weights, dict):
            continue
        # Suporta agrupador `defaults: {hifi: {...}}` (dict de dicts) ou pesos
        # diretos na raiz ({hifi: {...}}).
        raw_goals = weights if (weights and all(
            isinstance(v, dict) for v in weights.values())) else {goal: weights}
        for g2, w2 in raw_goals.items():
            if not isinstance(w2, dict):
                continue
            norm: dict[str, float] = {}
            for k, v in w2.items():
                key = _ALIASES.get(k, k)
                norm[key] = float(v)
            total = sum(norm.values())
            if total and total != 1.0:
                for k in norm:
                    norm[k] /= total
            if norm:
                data[g2] = norm
    return data


GOAL_WEIGHTS: dict[str, dict[str, float]] = _load_goal_weights()


def get_goal_weights(goal: str) -> dict[str, float]:
    return dict(GOAL_WEIGHTS.get(goal) or DEFAULT_WEIGHTS.get(goal, {}))


# ── Objetivos de escuta (mapeamento completo) ─────────────────────────────

class ListeningGoal(Enum):
    HIFI = "hifi"
    STUDIO = "studio"
    HOME_THEATER = "home_theater"
    MOVIES = "movies"
    ELECTRONIC_MUSIC = "electronic_music"
    ROCK = "rock"
    PARTY = "party"
    OUTDOOR = "outdoor"
    GENERAL = "general"
    CUSTOM = "custom"

    def __str__(self):
        return self.value

    @classmethod
    def from_profile(cls, goal: str | None) -> "ListeningGoal":
        key = (goal or "").replace(" ", "_").lower()
        return _GOAL_MAP.get(key, cls.GENERAL)


_GOAL_MAP = {
    "hifi": ListeningGoal.HIFI, "studio": ListeningGoal.STUDIO,
    "home_theater": ListeningGoal.HOME_THEATER, "movies": ListeningGoal.MOVIES,
    "electronic_music": ListeningGoal.ELECTRONIC_MUSIC, "rock": ListeningGoal.ROCK,
    "party": ListeningGoal.PARTY, "outdoor": ListeningGoal.OUTDOOR,
    "custom": ListeningGoal.CUSTOM, "general": ListeningGoal.GENERAL,
}


# ── Perfil de objetivo (curva Qtc contínua + pesos) ──────────────────────

_DEFAULT_CURVES = {
    ListeningGoal.HIFI: [(0.4, 60), (0.5, 85), (0.7, 100), (0.9, 90), (1.1, 72), (1.3, 55), (1.6, 35), (2.0, 20)],
    ListeningGoal.STUDIO: [(0.4, 65), (0.5, 90), (0.6, 100), (0.8, 95), (1.0, 80), (1.2, 60), (1.5, 40), (2.0, 22)],
    ListeningGoal.HOME_THEATER: [(0.5, 80), (0.7, 92), (0.9, 98), (1.1, 92), (1.4, 82), (1.7, 72), (2.1, 58), (2.5, 45)],
    ListeningGoal.MOVIES: [(0.5, 82), (0.7, 90), (0.9, 95), (1.1, 90), (1.6, 76), (2.0, 62), (2.5, 48)],
    ListeningGoal.PARTY: [(0.5, 88), (0.8, 95), (1.1, 92), (1.5, 84), (2.0, 72), (2.5, 58)],
    ListeningGoal.OUTDOOR: [(0.5, 88), (0.9, 96), (1.3, 82), (1.8, 66)],
    ListeningGoal.ELECTRONIC_MUSIC: [(0.5, 86), (0.8, 94), (1.1, 88), (1.5, 78), (2.0, 62)],
    ListeningGoal.ROCK: [(0.5, 88), (0.8, 96), (1.2, 86), (1.8, 66), (2.2, 52)],
    ListeningGoal.GENERAL: [(0.4, 65), (0.6, 92), (0.85, 98), (1.1, 84), (1.5, 62), (2.0, 38)],
    ListeningGoal.CUSTOM: [(0.4, 65), (0.6, 92), (0.85, 98), (1.1, 84), (1.5, 62), (2.0, 38)],
}


@dataclass
class GoalProfile:
    key: ListeningGoal
    label: str
    qtc_curve: list[tuple[float, float]]
    weights: dict[str, float]
    wants_fc_peak: float = 0.0
    acceptable_qtc_min: float = 0.4
    acceptable_qtc_max: float = 2.5

    @classmethod
    def for_goal(cls, g: ListeningGoal,
                 weights: dict | None = None,
                 custom_curve: list[tuple[float, float]] | None = None) -> "GoalProfile":
        curve = list(custom_curve) if custom_curve else list(_DEFAULT_CURVES.get(g, _DEFAULT_CURVES[ListeningGoal.GENERAL]))
        w = dict(weights) if weights else get_goal_weights(g.value)
        profile = cls(
            key=g,
            label=g.value.replace("_", " ").title(),
            qtc_curve=curve,
            weights=w,
        )
        profile.normalize_weights()
        return profile

    def normalize_weights(self) -> None:
        total = sum(self.weights.values())
        if total <= 0:
            self.weights = {k: 0.0 for k in ("response", "extension", "spl", "transient", "qtc")}
            return
        if abs(total - 1.0) > 1e-6:
            for k in self.weights:
                self.weights[k] /= total

    def score_qtc(self, qtc: float) -> float:
        """Interpolação linear contínua da curva qtc→score (sem saltos)."""
        x = float(qtc)
        curve = sorted(self.qtc_curve, key=lambda p: p[0])
        if x <= curve[0][0]:
            return curve[0][1]
        if x >= curve[-1][0]:
            return curve[-1][1]
        for i in range(len(curve) - 1):
            a, sa = curve[i]
            b, sb = curve[i + 1]
            if a <= x <= b:
                return sa + (sb - sa) * (x - a) / (b - a)
        return curve[-1][1]


# ── Component scores determinísticos (v4) ─────────────────────────────────

@dataclass
class ComponentScores:
    response: float
    extension: float
    transient: float
    spl: float
    qtc: float
    response_rms_db: float
    extension_hz: float
    overshoot: float
    settling_time_ms: float
    thermal_spl: float
    excursion_spl: float


def _log_band(f_start: float, f_end: float, points: int) -> list[float]:
    """Faixa de frequências log-espaçadas."""
    return [f_start * (f_end / f_start) ** (i / (max(points - 1, 1)))
            for i in range(points)]


def _response_error(box: EnclosureResult) -> float:
    """Desvio RMS da curva teórica em torno do valor médio **na banda de passagem**.

    Apenas medidas ABOVE Fc (≈ Fc..10·Fc), onde a resposta deveria ser plana.
    Substrai a média → não penaliza o roll-off natural de baixa frequência, mas
    penaliza o "umbo"/pico em Fc (Qtc elevado) e ondulações. Determinístico.
    """
    fc = box.fc
    qtc = box.qtc
    f_end = max(10 * fc, 1000.0)
    band = _log_band(fc, f_end, 60)
    dbs = []
    for f in band:
        f2 = f * f
        fc2 = fc * fc
        num = f2 * f2
        den = (f2 - fc2) ** 2 + (f2 * fc2) / (qtc * qtc)
        h2 = num / den if den > 0 else 0.0
        dbs.append(10 * log10(h2) if h2 > 0 else -100.0)
    mean = sum(dbs) / len(dbs)
    errors = [db - mean for db in dbs]
    return sqrt(sum(e * e for e in errors) / len(errors))


def compute_component_scores(
    box: EnclosureResult,
    goal_profile: GoalProfile,
    power_w: float,
) -> ComponentScores:
    """Cálculo determinístico dos 5 componentes operacionais (v4)."""
    # 1. Response — planura na banda de passagem (define acima, %)
    rms = _response_error(box)
    k = 25.0
    response = max(0.0, min(100.0, 100.0 - rms * k))

    # 2. Extension — 100 se F3 <= 30, decaimento log contínuo
    f3 = box.f3
    if f3 <= 30:
        extension = 100.0
    else:
        extension = max(0.0, min(100.0, 100.0 - 22.0 * log10(f3 / 30.0)))

    # 3. Transient — sistema de 2ª ordem via damping_metrics
    dm = damping_metrics(box.qtc, box.fc)
    transient = max(0.0, min(100.0, 100.0 - 60.0 * dm.overshoot - 25.0 * (dm.settling_time_ms / 200.0)))

    # 4. SPL — o gargalo vence
    thermal = spl_max_at(box.driver, power_w, 1.0)
    exc = spl_excursion_at(box.driver, 60.0, 1.0)
    limiting = min(thermal, exc)
    sp_target = 95.0 if goal_profile.key in (
        ListeningGoal.PARTY, ListeningGoal.OUTDOOR,
        ListeningGoal.MOVIES, ListeningGoal.HOME_THEATER) else 88.0
    if limiting >= sp_target:
        spl = 100.0
    elif limiting <= 78.0:
        spl = 10.0
    else:
        spl = 10.0 + 90.0 * (limiting - 78.0) / (sp_target - 78.0)

    # 5. Qtc — curva contínua (penalização leve)
    qtc_score = goal_profile.score_qtc(box.qtc)

    return ComponentScores(
        response=round(response, 1),
        extension=round(extension, 1),
        transient=round(transient, 1),
        spl=round(spl, 1),
        qtc=round(qtc_score, 1),
        response_rms_db=round(rms, 2),
        extension_hz=round(f3, 1),
        overshoot=round(dm.overshoot, 4),
        settling_time_ms=round(dm.settling_time_ms, 2),
        thermal_spl=round(thermal, 1),
        excursion_spl=round(exc, 1),
    )


def _composite(scores: ComponentScores, weights: dict[str, float]) -> float:
    total = sum(weights.values())
    if total <= 0:
        return 0.0
    return (scores.response * weights.get("response", 0.2)
            + scores.extension * weights.get("extension", 0.2)
            + scores.spl * weights.get("spl", 0.2)
            + scores.transient * weights.get("transient", 0.15)
            + scores.qtc * weights.get("qtc", 0.10)) / total


# ── CCI — o driver gosta dessa caixa? ─────────────────────────────────────

@dataclass
class CCIComponent:
    name: str
    stars: int  # 1..5
    weight: float

    @property
    def score(self) -> float:
        return self.stars * 20.0


@dataclass
class CCIResult:
    score: int
    components: list[CCIComponent]
    verdict: str


def cabinet_compatibility_index(box: EnclosureResult, goal: ListeningGoal) -> CCIResult:
    alpha = box.alpha
    if alpha <= 1.2:
        vol_stars = 5
    elif alpha <= 2.2:
        vol_stars = 4
    elif alpha <= 3.5:
        vol_stars = 3
    elif alpha <= 5.0:
        vol_stars = 2
    else:
        vol_stars = 1

    f3 = box.f3
    if f3 <= 35:
        ext_stars = 5
    elif f3 <= 50:
        ext_stars = 4
    elif f3 <= 70:
        ext_stars = 3
    elif f3 <= 90:
        ext_stars = 2
    else:
        ext_stars = 1

    q = box.qtc
    if 0.5 <= q <= 0.9:
        ctrl = 5
    elif 0.4 <= q <= 1.1:
        ctrl = 4
    elif 0.3 <= q <= 1.4:
        ctrl = 3
    elif 0.2 <= q <= 1.8:
        ctrl = 2
    else:
        ctrl = 1

    impact = _impact_stars(box, goal)

    exc40 = spl_excursion_at(box.driver, 40.0, 1.0)
    if exc40 >= 85:
        x_stars = 5
    elif exc40 >= 75:
        x_stars = 4
    elif exc40 >= 65:
        x_stars = 2
    else:
        x_stars = 1

    comps = [
        CCIComponent("Volume", vol_stars, 0.25),
        CCIComponent("Extensão (F3/Fs)", ext_stars, 0.20),
        CCIComponent("Controle (Qtc)", ctrl, 0.20),
        CCIComponent("Impacto", impact, 0.20),
        CCIComponent("Xmax/limite", x_stars, 0.15),
    ]
    total_w = sum(c.weight for c in comps)
    score = round(sum(c.score * c.weight for c in comps) / total_w)
    if score >= 85:
        verdict = "Compatível"
    elif score >= 70:
        verdict = "Adequado"
    elif score >= 50:
        verdict = "Marginal"
    else:
        verdict = "Incompatível"
    return CCIResult(score=score, components=comps, verdict=verdict)


def _impact_stars(box: EnclosureResult, goal: ListeningGoal) -> int:
    high_impact_goal = goal in (ListeningGoal.PARTY, ListeningGoal.OUTDOOR,
                                ListeningGoal.MOVIES, ListeningGoal.HOME_THEATER)
    q = box.qtc
    if high_impact_goal:
        if q >= 1.1:
            return 5
        if q >= 0.9:
            return 4
        if q >= 0.7:
            return 3
        return 2
    else:
        if q <= 0.8:
            return 4
        if q <= 1.0:
            return 3
        return 2


# ── AlignmentEvaluator (composto) ─────────────────────────────────────────

@dataclass
class AlignmentResult:
    qtc: float
    fc: float
    f3: float
    goal: ListeningGoal
    profile: GoalProfile
    scores: ComponentScores
    application_score: int
    cci: CCIResult
    reasons: list[str] = field(default_factory=list)
    acceptable: bool = True

    @property
    def label_summary(self) -> str:
        return f"{self.profile.label} {self.application_score}/100"


class AlignmentEvaluator:
    def __init__(self, goal: ListeningGoal | str):
        self.goal = goal if isinstance(goal, ListeningGoal) else ListeningGoal.from_profile(goal)
        self.profile = GoalProfile.for_goal(self.goal)

    def evaluate(self, box: EnclosureResult,
                 power_w: float | None = None) -> AlignmentResult:
        if power_w is None:
            power_w = box.driver.power_rms or 100
        scores = compute_component_scores(box, self.profile, power_w)
        raw = _composite(scores, self.profile.weights)
        application_score = max(0, min(100, round(raw)))
        cci = cabinet_compatibility_index(box, self.goal)
        acceptable = application_score >= 55

        reasons = []
        if box.qtc >= 1.3:
            reasons.append(f"Qtc elevado ({box.qtc:.2f}): mais impacto, resposta menos plana, transiente mais lento.")
        elif box.qtc <= 0.6:
            reasons.append(f"Qtc baixo ({box.qtc:.2f}): resposta plana e rápida, menos eficiente em baixas.")
        else:
            reasons.append(f"Qtc equilibrado ({box.qtc:.2f}): boa relação resposta × impacto.")

        return AlignmentResult(
            qtc=box.qtc, fc=box.fc, f3=box.f3, goal=self.goal,
            profile=self.profile, scores=scores, application_score=application_score,
            cci=cci, reasons=reasons, acceptable=acceptable,
        )


# ── DriverSuitability (estrelas) ──────────────────────────────────────────

@dataclass
class SuitabilityCategory:
    name: str
    stars: int
    weight: float


@dataclass
class SuitabilityResult:
    categories: list[SuitabilityCategory]
    score: int
    goal: ListeningGoal
    label_summary: str


def _stars_from_score(score: float) -> int:
    if score >= 90:
        return 5
    if score >= 70:
        return 4
    if score >= 50:
        return 2
    return 1


class DriverSuitability:
    def evaluate(self, box: EnclosureResult, goal: ListeningGoal) -> SuitabilityResult:
        cci = cabinet_compatibility_index(box, goal)
        cats = [
            SuitabilityCategory("Volume", _stars_from_score(cci.components[0].score), 0.20),
            SuitabilityCategory("Extensão", _stars_from_score(cci.components[1].score), 0.20),
            SuitabilityCategory("Controle", _stars_from_score(cci.components[2].score), 0.20),
            SuitabilityCategory("Impacto", _stars_from_score(cci.components[3].score), 0.20),
            SuitabilityCategory("Subgrave/Xmax", _stars_from_score(cci.components[4].score), 0.20),
        ]
        total = sum(c.weight for c in cats)
        score = round(sum(c.stars * 20 * c.weight for c in cats) / total)
        return SuitabilityResult(
            categories=cats, score=score, goal=goal,
            label_summary=f"{goal} {score}/100",
        )


# ── ListeningCharacter / SoundSignature ───────────────────────────────────

@dataclass
class CharacterAxis:
    name: str
    stars: int
    note: str = ""


@dataclass
class ListeningCharacter:
    axes: list[CharacterAxis]

    def to_stars(self) -> str:
        return " / ".join(f"{a.name}: {'★' * a.stars}{'☆' * (5 - a.stars)}" for a in self.axes)


@dataclass
class SoundSignature:
    axes: list[CharacterAxis]
    headline: str


def listening_character(goal: ListeningGoal, box: EnclosureResult) -> ListeningCharacter:
    q = box.qtc
    if q >= 1.2:
        stars = dict(bass=5, punch=5, attack=2, linearity=2, sub=4, precision=2)
    elif q >= 0.9:
        stars = dict(bass=4, punch=4, attack=3, linearity=3, sub=3, precision=3)
    elif q <= 0.6:
        stars = dict(bass=2, punch=2, attack=5, linearity=5, sub=2, precision=5)
    else:
        stars = dict(bass=3, punch=3, attack=4, linearity=4, sub=3, precision=4)
    return ListeningCharacter([
        CharacterAxis("Graves", stars["bass"]),
        CharacterAxis("Punch", stars["punch"]),
        CharacterAxis("Ataque", stars["attack"]),
        CharacterAxis("Linearidade", stars["linearity"]),
        CharacterAxis("Subgrave", stars["sub"]),
        CharacterAxis("Precisão", stars["precision"]),
    ])


def expected_sound_signature(goal: ListeningGoal, box: EnclosureResult) -> SoundSignature:
    lc = listening_character(goal, box)
    if box.qtc >= 1.2:
        headline = "Graves encorpados + alto impacto, resposta levemente ressaltada"
    elif box.qtc >= 0.9:
        headline = "Graves presentes com bom impacto e resposta equilibrada"
    elif box.qtc <= 0.6:
        headline = "Resposta plana e precisa, rápido, ideal para monitoração"
    else:
        headline = "Equilíbrio entre extensão e precisão no conjunto"
    return SoundSignature(axes=lc.axes, headline=headline)


# ── ExpectedAudience (adequação por uso) ──────────────────────────────────

@dataclass
class AudienceFit:
    use: str
    stars: int
    note: str = ""


@dataclass
class ExpectedAudience:
    fits: list[AudienceFit]
    primary_use: str


def expected_audience(goal: ListeningGoal, box: EnclosureResult) -> ExpectedAudience:
    impact = box.qtc >= 1.0
    if impact:
        fits = [
            AudienceFit("Filmes", 5, "impacto"),
            AudienceFit("Jogos", 5, "impacto"),
            AudienceFit("Eletrônica", 5, "impacto"),
            AudienceFit("Rock", 4, "impacto"),
            AudienceFit("Jazz", 3, "punch"),
            AudienceFit("Monitoração", 2, "linearidade"),
            AudienceFit("Masterização", 1, "neutralidade"),
        ]
        primary = "Filmes e Eletrônica são o público-alvo natural"
    else:
        fits = [
            AudienceFit("Monitoração", 5, "linearidade"),
            AudienceFit("Masterização", 4, "neutralidade"),
            AudienceFit("Jazz", 4, "clareza"),
            AudienceFit("Rock", 3, "impacto"),
            AudienceFit("Filmes", 3, "impacto"),
            AudienceFit("Eletrônica", 3, "impacto"),
            AudienceFit("Jogos", 3, "impacto"),
        ]
        primary = "Monitoração/Masterização são o público-alvo natural"
    return ExpectedAudience(fits=fits, primary_use=primary)


# ── EngineeringTradeoffs ──────────────────────────────────────────────────

@dataclass
class EngineeringTradeoffs:
    optimized_for: list[str]
    traded_away: list[str]


def engineering_tradeoffs(goal: ListeningGoal, box: EnclosureResult) -> EngineeringTradeoffs:
    if box.qtc >= 1.1:
        optimized = ["impacto", "SPL"]
        if goal in (ListeningGoal.MOVIES, ListeningGoal.HOME_THEATER):
            optimized.append("filmes")
        return EngineeringTradeoffs(
            optimized_for=optimized,
            traded_away=["pico ≈Fc", "resposta menos plana", "transiente mais lento"],
        )
    return EngineeringTradeoffs(
        optimized_for=["planura", "transiente rápido", "precisão"],
        traded_away=["um pouco menos de impacto em baixas"],
    )


# ── Power / Headroom ──────────────────────────────────────────────────────

@dataclass
class PowerAnalysis:
    driver_power_w: float
    amp_power_w: float | None
    margin_w: float
    status: str
    protection_reco: list[str] = field(default_factory=list)

    @property
    def headroom_w(self) -> float | None:
        if self.amp_power_w is None:
            return None
        return round(self.driver_power_w - self.amp_power_w, 1)


def power_analysis(driver_power_w: float, amp_power_w: float | None) -> PowerAnalysis:
    if amp_power_w is None:
        return PowerAnalysis(driver_power_w, None, 0.0,
                             "Atento (sem dados de amp)",
                             ["Obtenha a potência RMS do amplificador"])
    # margem = driver − amp: positivo = amp não excede o driver (protegido)
    margin = driver_power_w - amp_power_w
    if margin >= 0:
        return PowerAnalysis(driver_power_w, amp_power_w, round(margin, 1), "Seguro", [])
    return PowerAnalysis(driver_power_w, amp_power_w, round(margin, 1), "Risco",
                         ["Reduzir ganho", "Evitar clipping", "Revisar limitação de potência"])


@dataclass
class HeadroomAnalysis:
    driver_power_w: float
    amp_power_w: float
    headroom_w: float
    status: str
    recommendation: str


def headroom_analysis(driver_power_w: float, amp_power_w: float | None) -> HeadroomAnalysis | None:
    if amp_power_w is None:
        return None
    headroom = driver_power_w - amp_power_w
    if headroom >= 30:
        status, reco = "Driver protegido", "Margem adequada de potência"
    elif headroom >= -10:
        status, reco = "Atento", "Evitar potência máxima contínua"
    else:
        status, reco = "Risco alto", "Reduzir ganho / limitar potência"
    return HeadroomAnalysis(driver_power_w, amp_power_w, round(headroom, 1), status, reco)


# ── SystemAnalysis (dois crossovers explícitos) ───────────────────────────

@dataclass
class CrossoverPlan:
    passive_hz: float = 2500.0
    subwoofer_hz: float = 80.0


@dataclass
class SystemIntegration:
    sat_f3: float
    sub_f3: float
    revealed_hz: float
    overlap_ok: bool
    max_spl_system_db: float = 0.0
    notes: list[str] = field(default_factory=list)
    crossover: CrossoverPlan = field(default_factory=CrossoverPlan)


def analyze_system(sat_f3: float, sub_f3: float,
                   plan: CrossoverPlan | None = None,
                   max_spl: float = 0.0) -> SystemIntegration:
    plan = plan or CrossoverPlan()
    revealed = plan.subwoofer_hz
    overlap_ok = sub_f3 <= revealed and (sat_f3 == 0 or revealed <= sat_f3 * 1.9)
    notes = []
    if overlap_ok:
        notes.append(f"Sub sustenta até {revealed:.0f} Hz; satélite cobre a partir de {sat_f3:.0f} Hz (boa sobreposição).")
    else:
        notes.append("Sobreposição inadequada — rever crossover ou volumes.")
    notes.append(f"Crossover passivo woofer↔tweeter: {plan.passive_hz:.0f} Hz (analisado, não projetado).")
    return SystemIntegration(sat_f3=sat_f3, sub_f3=sub_f3, revealed_hz=revealed,
                             overlap_ok=overlap_ok, notes=notes, crossover=plan,
                             max_spl_system_db=max_spl)


# ── PracticalRecommendations (com Evidence) ───────────────────────────────

class ConfidenceLevel(Enum):
    """Fonte/confiança de cada dado emitido pelo motor."""

    EXACT = 5        # fórmula fechada
    CALCULATED = 4   # modelo simples condicionado
    ESTIMATED = 3    # heurística razoável
    HEURISTIC = 2    # aproximação de literatura
    GUESS = 1        # suposição de engenharia

    @property
    def stars(self) -> str:
        return "★" * self.value + "☆" * (5 - self.value)


@dataclass
class Evidence:
    origin: str
    rationale: str
    confidence: ConfidenceLevel


@dataclass
class PracticalRecommendation:
    action: str
    target: str
    evidence: Evidence


def practical_recommendations(box: EnclosureResult, has_brace: bool = True,
                              double_front: bool = True) -> list[PracticalRecommendation]:
    recs = [
        PracticalRecommendation(
            "Adicionar fibra de poliéster 40 mm", "interno",
            Evidence("Boas práticas", "Aproximação de literatura, não lei física",
                     ConfidenceLevel.HEURISTIC)),
    ]
    if double_front:
        recs.append(PracticalRecommendation(
            "Frente dupla 36 mm", "capacidade de rigidez",
            Evidence("Rigidez estrutural", "Reduz vibração de painel", ConfidenceLevel.EXACT)))
    if not double_front:
        recs.append(PracticalRecommendation(
            "Considerar frente dupla", "capacidade de rigidez",
            Evidence("Rigidez estrutural", "Melhora rigidez da frente", ConfidenceLevel.ESTIMATED)))
    if not has_brace:
        recs.append(PracticalRecommendation(
            "Considerar travessa", "corpo",
            Evidence("Rigidez estrutural", "Reduz ressonância de painéis longos", ConfidenceLevel.EXACT)))
    else:
        recs.append(PracticalRecommendation(
            "Preservar travessas", "corpo",
            Evidence("Rigidez estrutural", "Aumenta rigidez e controla ressonância", ConfidenceLevel.EXACT)))
    return recs


def recommend_best_drivers(volume_liters: float, goal: ListeningGoal = ListeningGoal.GENERAL, is_subwoofer: bool = False) -> list[dict]:
    """Recomenda e classifica os melhores drivers do banco de dados (DRIVERS)
    para um dado volume de gabinete e objetivo de audição (Nível 3).
    """
    from acoustic.calculator import DRIVERS
    results = []
    for key, driver in DRIVERS.items():
        is_driver_sub = driver.fs < 35 or driver.power_rms >= 300
        if is_subwoofer and not is_driver_sub and "10" not in driver.name.lower():
            continue
        if not is_subwoofer and is_driver_sub and driver.fs < 30:
            continue

        try:
            box = sealed_box(driver, volume_liters)
            cci = cabinet_compatibility_index(box, goal)
            results.append({
                "driver_key": key,
                "driver_name": driver.name,
                "score": cci.score,
                "qtc": box.qtc,
                "fc_hz": box.fc,
                "f3_hz": box.f3,
                "alignment": box.alignment,
                "verdict": cci.verdict,
            })
        except Exception:
            continue

    results.sort(key=lambda x: x["score"], reverse=True)
    return results