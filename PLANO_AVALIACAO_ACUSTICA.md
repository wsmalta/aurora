# PLANO — Motor de Avaliação Acústica e Engenharia (AuroraCAD)

> **Status:** PLANEJAMENTO — **REVISADO pela engenharia (2ª iteração)** — sem código alterado ainda
> **Origem:** revisão de engenharia (12 recomendações) + análise do estado atual do código + revisão de arquitetura (2ª).
> **Objetivo:** substituir a avaliação binária ("Qtc > 1,2 → Gabinete muito pequeno") e o `SealedBoxResult.is_valid` genérico por uma avaliação **por objetivo de projeto**, com scores, perfis de escuta, análise de sistema e "veredito de engenharia" agregador — consumida de forma idêntica por GUI, PDF e dossier.
>
> **Conclusão da 2ª revisão (v2):** arquitetura aprovada (3 camadas, `EvaluationResult` único, `ListeningGoal`). Ajustes incorporados como "AJUSTE pós-revisão".
>
> **Conclusão da 3ª revisão (v3):** refinamentos de produto incorporados — pesos **configuráveis** por arquivo (`goal_profiles.yaml`, escolhas de projeto ≠ lei física); mapeamento **completo** dos objetivos (studio, outdoor, custom); veredito de engenharia como **decisão** (não média) com scores parciais sempre visíveis; `ExpectedAudience`; bloco `Electronics` no perfil para headroom; marcados como "AJUSTE v3".
>
> **Conclusão da 4ª revisão (v4):** fundamentos reforçados — cada score do composto com **definição operacional determinística** (`ResponseScore` por erro RMS, `ExtensionScore` por F3/Fs, `TransientScore` por overshoot/settling/damping, `SPLScore = min(térmico, Xmax)`, Qtc degradado a indicador); **`reference_projects/`** imutáveis para calibração/regressão; pesos **auto-normalizáveis + `custom` real**; **dois crossovers explícitos** (passivo 2500 + ativo 80) analisados, não projetados; hierarquia **`SystemGoal → PositionGoal`** para escalar a topologias; **validação experimental** (REW/ARTA → Prediction Error). Marcados como "AJUSTE v4".

---

## 1. Diagnóstico do código atual (estado hoje)

| Arquivo | O que existe | Lacuna |
|---------|--------------|--------|
| `acoustic/calculator.py` | `DriverTS`, `SealedBoxResult` (Fc/Qtc/F3), `frequency_response()` | Avaliação é um `is_valid` binário (0,5–1,7) e um `system_summary()` com textos genéricos. Não considera objetivo |
| `acoustic/crossover.py` | `CrossoverResult`, Butterworth 2ª ordem, baffle step, L-Pad | Componentes calculados, mas **único** (fc=2500 fixo) e independente da análise do sistema |
| `acoustic/room.py` | `simulate_room()` | Não alimenta a avaliação do sistema |
| `report/dossier.py:198` | `if d.qtc > 1,2 → "Gabinete muito pequeno"` | Avaliação binária; `profile.goal` existe mas **não é usado** |
| `structural/advisor.py` | `StructuralReport` (0–100 già) | Já é um "advisor" com score — **modelo a seguir/reaproveitar** |
| `config/profile.py:55` | `goal`: hifi, home_theater, studio, party, outdoor, custom | Valores existem, mas não orientam a avaliação |

**Ponto forte existente:** `structural/advisor.py` já implementa o padrão de "score + recomendações" que vamos replicar para a camada acústica.

---

## 2. Arquitetura-alvo (3 camadas)

```
aurora/acoustic/
    calculations.py      # fórmulas puras (getSelection existentes: sealed_box, frequency_response)
    evaluation.py        # AlignmentEvaluator, ListeningGoal, ListeningEvaluator, DriverSuitability, SystemAnalysis
    report_builder.py    # build_all_results(profile) -> EvaluationReport (consumido por GUI/CLI/PDF/dossier)
```

**Princípio-chave:** GUI, CLI, PDF e dossier **consomem exatamente o mesmo objeto de resultados**
(`EvaluationResult`), eliminando divergências entre interfaces (hoje `dossier.py` calcula e formata de forma independente).

---

## 3. Camada 1 — `calculations.py` (fórmulas puras)

Mover/manter as fórmulas, agora generalizadas e sem formatação:

```python
@dataclass
class EnclosureResult:               # evolui SealedBoxResult
    driver: DriverTS
    vb_liters: float
    fc: float            # Freq. de ressonância do sistema
    qtc: float           # Q do sistema (selada)
    f3: float            # -3 dB
    alpha: float         # Vas/Vb  (novo — útil p/ fibra e análise)
    curve: list[tuple[float, float]]  # curva de resposta  (nova)

def sealed_box(driver, vb_liters) -> EnclosureResult: ...
def frequency_response(result, f_start, f_end, points) -> list[tuple[float,float]]: ...

# Novas utilidades (extras das fórmulas existentes/fibra/SPL)
def effective_volume_with_fiber(vb, g_per_l, fg_factor=0.15) -> float:
    """Aumento aparente de ~15% com fibra (recomendação 11)."""
def spl_max_at(driver, power_w, distance_m=1.0) -> float:
    """SPL máx estimado a partir de sensibilidade e potência."""
def f3_global_system(sub_f3, sat_f3, xover) -> float: ...
```

**Nota de compatibilidade:** mantida sobre `driver_db.py`/`DRIVERS` (que já mescla JSON). Não cria banco de drivers novo.

---

## 4. Camada 2 — `evaluation.py` (o núcleo)

### 4.1 `ListeningGoal` (recomendações 1, 2, 5, 6)

Objetivos de uso com **critérios** por tipo. Mapeia TODOS os `goal` já existentes no perfil.

> **AJUSTE v3:** completado o mapeamento. Distinção **Movies ≠ Home Theater** (HT cobre concerto/
> Blu-ray musical/ópera/filmes; Movies foca só filmes). ✔ `studio` — faltava no v2. ✔ `outdoor`.
> ✔ `custom` com fallback. `whome`/`USER_DEFINED` não mapeado vira `GENERAL`.

```python
class ListeningGoal(Enum):
    HIFI      = "hifi"
    STUDIO    = "studio"
    HOME_THEATER = "home_theater"
    MOVIES    = "movies"             # foco em filme (≠ HT)
    ELECTRONIC_MUSIC = "electronic_music"
    ROCK      = "rock"
    PARTY     = "party"              # = SPL
    OUTDOOR   = "outdoor"
    GENERAL   = "general"
    CUSTOM    = "custom"

    _MAP = {"hifi":"hifi","studio":"studio","home_theater":"home_theater",
            "movies":"movies","electronic_music":"electronic_music","rock":"rock",
            "party":"party","outdoor":"outdoor","custom":"custom"}

    @classmethod
    def from_profile(cls, goal: str) -> "ListeningGoal":
        return cls._MAP.get(goal or "", GENERAL)
```

> **AJUSTE v3 — desacoplamento critérios × pesos:**
> `GoalCriteria` = "o que medir" (físico, independe do objetivo);
> `weights` = "quanto importa" (filosofia de projeto, configurável).

```python
@dataclass
class GoalCriteria:
    response: float   # preenchido em runtime
    extension: float
    spl: float
    transient: float
    qtc_score: float

@dataclass
class GoalProfile:
    key: ListeningGoal
    label: str
    qtc_curve: list[tuple[float, float]]   # (qtc, score) — interpolado, sem saltos
    weights: dict[str, float]              # {response, extension, spl, transient, qtc}
    wants_fc_peak: float
    acceptable_qtc_min: float = 0.4
    acceptable_qtc_max: float = 2.0

    @classmethod
    def for_goal(cls, g: ListeningGoal) -> "GoalProfile": ...
    def _score_q(self, qtc: float) -> float:
        # interpolação linear da curva (evita "saltos" entre limites)
        ...
```

**Pesos vêm de arquivo de configuração — NÃO hardcoded:**

```yaml
# acoustic/goal_profiles.yaml
home_theater:
  frequency: 0.25
  extension: 0.30
  impact: 0.25
  transient: 0.10
  qtc: 0.10
studio:
  frequency: 0.45
  transient: 0.25
  qtc: 0.15
  extension: 0.10
  spl: 0.05
hifi:
  frequency: 0.40
  transient: 0.20
  extension: 0.15
  qtc: 0.15
  spl: 0.10
```

> **Filosofia:** o Aurora NUNCA afirma "35%/25% é a lei física". Os pesos são uma **filosofia de
> projeto configurável** (YAML), que o usuário pode ajustar por perfil. Deixamos explícito no
> relatório: "_Avaliação ponderada conforme objetivo {goal} (pesos configuráveis)._"

**Exemplo Hi-Fi:** `qt_curve` íngreme (1.0→97, 1.1→85, 1.2→70...), `weights.qtc` baixo, `wants_fc_peak=0.0`.
**Exemplo Home Theater** vs **Movies:** ambos aceitam Qtc alto, mas Movies reduz peso musical e foca impacto de filme.
**Exemplo Party/SPL:** permite Qtc alto com pouca penalização; `weights.spl` dominante.

### Hierarquia de objetivo `SystemGoal → PositionGoal → Evaluation` — AJUSTE v4 (resposta à P5)

Para escalar de 2.1 a 5.1/7.1.4/11.2.6 sem reescrever a avaliação, o objetivo vira hierárquico:

```python
@dataclass
class GoalAssignment:
    position: str            # ex. "front-left", "subwoofer", "atmos-fl", "center"
    goal: ListeningGoal

# Derivação automática (defaults por tipo de caixa), sobrescrevível pelo usuário:
#   Sistema = Home Theater ⇒
#     subwoofer → Impact/HT
#     satélite → Neutral/Hi-Fi
#     atmos   → Diffuse/General
#     centro  → Speech (voz)
SYSTEM_DEFAULT_GOALS = {
    "subwoofer": ListeningGoal.PARTY,   # impacto
    "satellite": ListeningGoal.HIFI,    # neutral
    "center":    ListeningGoal.GENERAL, # speech/clarity
    "atmos":     ListeningGoal.GENERAL, # diffuse
}
def derive_position_goals(system_goal: ListeningGoal, profile) -> list[GoalAssignment]: ...
```

O usuário pode sobrescrever por posição (ex.: subwoofer → Hi-Fi). O `position` aqui é o `cab_type`
já resolvido no `resolve_topology`, então a hierarquia entra sem reescrever o pipeline existente.

> **AJUSTE v4 — normalização e `custom` real (resposta à P3):**
> - Na leitura, se `sum(weights) != 1.0`, **normalizo automaticamente** e emito aviso
>   ("Weights normalized automatically") — nunca quebra.
> - `custom` deixa de cair em `GENERAL`: o perfil `custom` pode carregar seus **próprios pesos**
>   (bloco `custom: {weights: {...}}` no `goal_profiles.yaml`).

### 4.1b `CabinetCompatibilityIndex` (CCI) — recomendação revisada

Responde "**Esse driver gosta dessa caixa?**", 0–100, indo além do Qtc:

```python
@dataclass
class CCIResult:
    score: int            # 0..100
    cls (components): list[CCIComponent]
    verdict: str          # "Compatível", "Adequado", "Marginal", "Incompatível"

@dataclass
class CCIComponent:
    name: str        # Volume, Extensão (F3/Fs), Controle (Qtc), SPL tone, Xmax/limite
    stars: int       # 1..5
    weight: float

def cabinet_compatibility_index(box: EnclosureResult, goal: ListeningGoal) -> CCIResult: ...
```

### 4.2 `AlignmentResult` e `AlignmentEvaluator` (recomendações 1, 5)

```python
@dataclass
class AlignmentResult:
    qtc: float
    fc: float
    f3: float
    goal: ListeningGoal
    application_score: int          # 0..100 p/ o objetivo do DOC goal
    reasons: list[str]              # textos explicativos (consequências, aplicações)
    acceptable: bool                # não mais binário universal — depende do goal

class AlignmentEvaluator:
    def __init__(self, goal: ListeningGoal) -> None: ...
    def evaluate(
        self, box: EnclosureResult,
        spl_max_db: float, transient_q: float,
    ) -> AlignmentResult:
        # 1. Aplica score COMPOSTO (não apenas Qtc):
        #      application_score = 0.35*resposta_freq + 0.25*extensão + 0.20*SPL
        #                          + 0.10*transiente + 0.10*Qtc(curva)
        # 2. gera explicação contextual:
        #    "Qtc elevado (1.64): + impacto em 50 Hz, - linearidade, - resposta impulsiva"
        #    "Trade-off: otimizado p/ ✔ filmes, ✔ eletrônica, ✔ jogos
        #                em troca de pico em Fc, resposta menos plana, transiente mais lento"
        # 3. decide `acceptable` conforme profile (não global)
```

> **AJUSTE pós-revisão:** `application_score` deixa de ser `função(Qtc)` e passa a ser um **índice composto**
> (`Resposta 35% + Extensão 25% + SPL 20% + Transiente 10% + Qtc 10%`), usando a curva contínua em vez de limite duro.

Não gera mais a mensagem "Gabinete muito pequeno"; gera **"Gabinete compacto para este driver"** + consequências (recomendação 9).

### Definição operacional de cada componente do score — AJUSTE v4 (resposta à P1)

Sem fórmula cada componente viraria juízo. Aqui cada um é **determinístico e testável**:

**1. `ResponseScore` — erro RMS contra a resposta alvo (NÃO usa Qtc diretamente):**
1. Gera a curva teórica do selado a partir de `Fs, Fc, Qtc` (filtro passa-alta de 2ª ordem): `H(s) = s² / (s² + (ω_c/Q)·s + ω_c²)`.
2. Traça em banda útil (ex. Fc/2 → 1 kHz) num eixo log.
3. Compara com a resposta **alvo** (a resposta "ideal" para o objetivo — p.ex. plana dentro da banda, ou com pequeno bombeamento em Fc p/ HT).
4. `ResponseScore = 100 − k × erro_RMS` onde `erro_RMS = √( Σ (dB_medido − dB_alvo)² / N )`.

**2. `ExtensionScore` — baseado em F3/Fs (independe do diâmetro do driver):**
`ExtensionScore = 100` se `F3 ≤ 30 Hz` (alvo HT), decaindo continuamente; ou `100` se `F3/Fs` pequeno.
Como `F3 = f(Fc, Qc)` tem forma fechada, isso é determinístico. Menor `F3/Fs` = melhor extensão.

**3. `TransientScore` — das propriedades do sistema de 2ª ordem (não só Qtc):**
Como Qtc fixa o damping ζ = 1/(2·Qtc), calcula-se por fórmula fechada:
- **`overshoot`** = `exp(−π·ζ/√(1−ζ²))`;
- **`settling_time`** = `4/(ζ·ω₀)`;
- **`damping_ratio`** ζ.
E então `TransientScore = f(overshoot, settling_time)` (curva de penalização). Não é apenas "Qtc baixo bom".

**4. `SPLScore` — o gargalo vence:**
Existem 2 limites distintos →
- **ThermalSPL** — limitado pela potência térmica/amplificador no driver;
- **ExcursionSPL** — limitado por `Xmax` (deslocamento máximo).
`SPLScore = min(ThermalSPL, ExcursionSPL)`. É exatamente o que softwares profissionais fazem (o limite inferior decide).

**5. `QtcScore` — rebaixado de componente principal a indicador/penalização:**
Como Qtc já influencia resposta, transiente e extensão (aparece 3 vezes no score), ele vira apenas **penalização complementar** de faixa (curva leve) e indicador exibido, não um driver com peso grande.

**Nota (v4):** o peso `qtc` no `GoalProfile` deve ser pequeno (10% → menor ainda); `spl`, `response`, `extension`, `transient` são os 4 pilares.

### 4.3 `DriverSuitability` (recomendações 3, 4)

Índice composto por objetivo, em 5 categorias (estrelas de 1–5) e score 0–100:

```python
@dataclass
class SuitabilityCategory:
    name: str          # "Volume", "Extensão", "Controle", "Impacto", "Subgrave"
    stars: int         # 1..5
    weight: float

@dataclass
class SuitabilityResult:
    categories: list[SuitabilityCategory]
    score: int                         # 0..100
    goal: ListeningGoal
    label_summary: str                 # "Home Theater 98/100"

class DriverSuitability:
    def evaluate(self, box: EnclosureResult, goal: ListeningGoal) -> SuitabilityResult: ...
```

### 4.4 `ListeningCharacter` / `ExpectedListeningCharacter` (recomendação 6)

```python
@dataclass
class CharacterAxis:
    name: str          # Graves, Punch, Ataque, Linearidade, Subgrave, Precisão
    stars: int         # 1..5
    note: str

@dataclass
class ListeningCharacter:
    axes: list[CharacterAxis]
    def to_stars(self) -> str: ...   # format visual "★★★★★ / ★★★☆☆"
```

Derivado dos pesos do `goal` + valores de `EnclosureResult`. Mostra "Característica Sonora Esperada".

**AJUSTE pós-revisão — `ExpectedSoundSignature`:** além de eixos técnicos, exibir a "assinatura sonora" que o usuário entende de imediato:

```python
@dataclass
class SoundSignature:
    axes: list[CharacterAxis]      # Graves, Impacto, Precisão, Ataque, Subgrave, Linearidade
    headline: str                  # ex. "Graves encorpados + alto impacto, resposta levemente ressaltada"

def expected_sound_signature(goal: ListeningGoal, box: EnclosureResult) -> SoundSignature: ...
```

### 4.4b `ExpectedAudience` (adequação por tipo de uso) — AJUSTE v3

Complementa o `ListeningCharacter` com o que o usuário entende de imediato: **"para que serve esse
projeto?"** Estrelas de adequação (1–5) por gênero/uso, derivadas do perfil de escuta + pesos:

```python
@dataclass
class AudienceFit:
    use: str           # "Filmes", "Jogos", "Eletrônica", "Rock", "Jazz", "Monitoração", "Masterização"
    stars: int         # 1..5
    note: str

@dataclass
class ExpectedAudience:
    fits: list[AudienceFit]
    # Exemplo: Filmes ★★★★★, Jogos ★★★★★, Eletrônica ★★★★★, Rock ★★★★☆,
    #          Jazz ★★★☆☆, Monitoração ★★☆☆☆, Masterização ★☆☆☆☆
    primary_use: str   # "Filmes e Eletrônica são o público-alvo natural"
```

Derivado das curvas de Qtc/wants_fc_peak + SoundSignature. Ajuda o usuário a ver de um pulo
"quem vai gostar disso" (home theater alto impacto ≠ monitor de mixagem).

### 4.4c `EngineeringTradeoffs` (recomendação revisada — substitui aviso isolado)

```python
@dataclass
class EngineeringTradeoffs:
    optimized_for: list[str]     # ["impacto", "SPL", "filmes"]
    traded_away: list[str]        # ["pequeno pico ≈Fc", "resposta menos plana", "transiente mais lento"]

def engineering_tradeoffs(goal, box) -> EngineeringTradeoffs: ...
```

### 4.4d `HeadroomAnalysis` (recomendação revisada — estende PowerAnalysis)

```python
@dataclass
class HeadroomAnalysis:
    driver_power_w: float
    amp_power_w: float
    headroom_w: float         # +180 W / -170 W
    status: str               # "Driver protegido" / "Atento" / "Risco alto"
    recommendation: str       # ex. subir ganho / reduzir ganho / PTC RXEF500
```

- Driver 400 W + Amp 220 W → headroom +180 W → **protegido**.
- Driver 80 W + Amp 250 W → headroom −170 W → **risco alto → reduzir ganho**.

### 4.5 `PowerAnalysis` (recomendações 7, 8)

Usa fontes/amplificador configurados (no futuro, de `output`/spec) para cruzar potência:

```python
@dataclass
class PowerAnalysis:
    driver_power_w: float       # potência nominal do driver
    amp_power_w: float          # o que o amplificador entrega (RMS)
    margin_w: float
    status: str                 # Seguro / Atento / Risco
    protection_reco: list[str]  # ex: PTC RXEF500 SIM, lâmpada não, fusível não, limitar ganho sim
```

**AJUSTE v3 — fonte de dados: novo bloco `Electronics` no perfil.**
Sem isso o Power/Headroom não tem número real de amp/fonte. Adicionamos ao `config/profile.py`
(schema compatível — com migração/defaults, sem quebrar perfis existentes):

```yaml
# example_profile.yml
electronics:
  amplifier:                # ex. "AVR receiver 7.2 ch"
  power_supply:             # se integrado, opcional
  target_voltage_v: 28.0    # tensão de pico que o amp entrega
  gain_limit_db: 0.0        # limite de ganho recomendado
  channels: 5               # nº de canais (p.ex. 5.1.2)
```
Isso habilita: `PowerAnalysis`, `HeadroomAnalysis`, e futuramente consumo/corrente/dissipação/temperatura.
Dados ausentes → `Confidence` baixa e `PowerAnalysis.status = "Atento (sem dados de amp)"` — nunca inventa.

**AJUSTE pós-revisão — `PracticalRecommendations` (obrigatório):** resumo acionável no relatório:

```python
@dataclass
class PracticalRecommendations:
    items: list[tuple[str, str]]    # ("✓", "adicionar fibra"), ("✓", "limitar ganho"), ...
# derivado automaticamente: fibra, ganho, PTC, crossover 80 Hz, frente dupla,
# travessas, não alterar volume — em vez de "Gabinete pequeno"
```

### 4.6 `SystemAnalysis` (recomendação 4)

Avalia o conjunto 2.1 (sat + sub + crossover + SPL máx + F3 global + integração/sobreposição).

> **AJUSTE v4 — DOIS crossovers explícitos (resposta à P4).**
> Não existe um único `crossover_frequency`: há o **passivo** (woofer↔tweeter, 2500 Hz) e o
> **ativo** (satélite↔subwoofer, 80 Hz). O Aurora **analisa** o crossover escolhido pelo usuário —
> **não o projeta** (nessa versão).

```python
@dataclass
class CrossoverPlan:
    passive_hz: float = 2500.0     # woofer ↔ tweeter (rede interna)
    subwoofer_hz: float = 80.0     # satélite ↔ subwoofer (ativo, processador/avr)
    # config em profile (advanced_engineering), NÃO hardcoded.

@dataclass
class SystemIntegration:
    sat_f3: float                 # satélites atingem (ex. 66 Hz)
    sub_f3: float                 # sub inicia
    revealed: float                # crossover mesclado (do CrossoverPlan)
    overlap_ok: bool               # "Sistema equilibrado?" SIM/NÃO
    max_spl_system_db: float       # somado lá dos módulos
    notes: list[str]

def analyze_system(resolved_positions, plan: CrossoverPlan, ...) -> SystemIntegration: ...
```

### 4.7 `StructuralAdvisor` (recomendação 10) — reaproveitado

Já existe em `structural/advisor.py`. A meta é **acoplá-lo** ao novo `report_builder` (não reescrever), e derivar dos painéis as "Compensações adotadas" (frente dupla 36 mm, travessas, dupla câmara, manta).

---

## 6. Camada 3 — `report_builder.py` + `AuroraEngineeringVerdict`

### `EvaluationResult` (o objeto único consumido por GUI/CLI/PDF/dossier)

```python
@dataclass
class EvaluationResult:
    goal: ListeningGoal
    per_position: list[PositionEvaluation]      # um por gabinete/driver
    system: SystemIntegration
    power: PowerAnalysis
    structural: list[StructuralReport]
    confidence: ConfidenceResult     # novo — ver abaixo
    overall: OverallEngineeringScore # novo — ver §EngineeringAdvisor
    verdict: EngineeringVerdict
```

**AJUSTE v3 — `Confidence` por PARÂMETRO (não apenas no relatório, mas em cada cálculo):**
cada métrica carrega sua própria origem (exato vs. estimado). Exibe estrelas no relatório.

```python
class ConfidenceLevel(Enum):
    EXACT     = 5   # fórmula fechada
    CALCULATED = 4  # modelo simples, bem condicionado
    ESTIMATED  = 3  # heurística razoável
    HEURISTIC  = 2  # aproximação de literatura
    GUESS      = 1  # suposição de engenharia

_PER_PARAM = [
    ("Qtc",             5, "fórmula exata — caixa selada"),
    ("Fc",              5, "fórmula exata"),
    ("Volume",          5, "geometria paramétrica"),
    ("Volume equivalente c/ fibra", 2, "literatura técnica — aproximação"),
    ("Resposta em freq.", 4, "modelo de caixa, sem medição"),
    ("SPL máximo",       3, "sensibilidade do driver + amplificador estimado"),
    ("Influência da manta", 2, "literatura"),
    ("Resposta em sala", 1, "não modelado — suposição"),
]

# No EvaluationResult, cada PositionEvaluation expõe: field_confidence: dict[str, ConfidenceLevel]
```

### `AuroraEngineeringVerdict` (recomendação 12, o agregador)

> **AJUSTE v3 — o VEREDITO é uma DECISÃO, não uma média.** A média pode mascarar uma disciplina
> crítica baixa (ex.: Elétrica 20 num conjunto 100/100/20 → "73 parece bom, mas é inviável"). Então:

```python
@dataclass
class EngineeringVerdict:
    status: str             # "APROVADO" | "REQUER REVISÃO" (decisão, não valor numérico)
    blockers: list[str]     # disciplinas que sozinhas inviabilizam (ex.: ["electrical"])
    warnings: list[str]     # disciplinas abaixo de tolerância mas não críticas
    explanation: str        # texto curto por objetivo

    # "blind spot" lógico: se qualquer componente tem score < limiar_critico,
    #   status = "REQUER REVISÃO" mesmo que o agregado pareça alto.
```

### `EngineeringAdvisor` + `OverallEngineeringScore` (recomendação revisada)

> **AJUSTE v3 — painel de disciplinas, SEM média escondida:** os **scores parciais ficam SEMPRE
> visíveis lado a lado** (Dashboard de engenharia). O índice geral é só indicador de 1ª ordem, e
> **é o *veredito*** (decisão) quem decide. As ponderações declaradas abaixo são nada mais
> que pesos de escolha de produto — configuráveis, nunca apresentadas como lei física.

```python
COMPONENTS = ["structural", "acoustic", "electrical", "manufacturing", "cost"]

@dataclass
class EngineeringComponentScore:
    name: str            # "Structural Advisor" / "Acústico" / "Elétrico" ...
    score: int           # 0..100
    weight: float        # peso apenas para o índice geral (não esconde o parcial)
    source: str          # modulo/advisor que o produziu

@dataclass
class OverallEngineeringScore:
    components: list[EngineeringComponentScore]
    value: int           # somatório ponderado 0..100 (indicador de 1ª ordem)
    grade: str           # ex. "Excelente", "Bom", "Regular"
    # NUNCA substitui o veredito: a decisão é do EngineeringVerdict.
```

**Árvore de decisão do veredito (não uma média):**

```text
SE algum component crítico (structural/acoustic/electrical) < limiar_crítico (ex. < 45)
   → REQUER REVISÃO  (a disciplina mais baixa é o "gargalo" — limita o conjunto)
SENÃO SE algum < limiar_tolerância (ex. < 65) → APROVADO com avisos
SENÃO                              → APROVADO
```

- `structural` → `StructuralAdvisor` (reaproveitado)
- `acoustic` → `AlignmentEvaluator` + `CCI` (novo)
- `electrical` → `PowerAnalysis` + crossover (novo)
- `manufacturing` → `ManufacturabilityScore` (novo, ver §4.8)
- `cost` → valuation do dossier (já existe)

### Camada `Evidence` (rastreabilidade de cada recomendação) — AJUSTE v3

Cada recomendação informa **de onde veio**. Isso aproxima o Aurora de um sistema especialista
e torna "o porquê" de cada decisão transparente.

```python
@dataclass
class Evidence:
    origin: str          # ex. "Boas práticas", "Rigidez estrutural", "Proteção elétrica", "Iconograma T/S"
    rationale: str       # 1 frase: por que essa recomendação existe
    confidence: ConfidenceLevel

@dataclass
class PracticalRecommendation:
    action: str          # ex. "Adicionar fibra de poliéster 40mm"
    target: str          # ex. "subwoofer"
    evidence: Evidence
```

**Exemplos de `EvaluationResult.recommendations[...].evidence`:**
| Recomendação | Evidence.origin | Rationale |
|--------------|-----------------|-----------|
| Adicionar fibra | Boas práticas | Não é lei física; aproximação de literatura |
| Frente dupla 36mm | Rigidez estrutural | Reduz vibração de painel |
| PTC RXEF500 (fuse resetável) | Proteção elétrica | Limita corrente no tweeter |
| Volume equivalente | Literatur técnica | Efeito de fibra (aproximação, confiança baixa) |

### 4.8 `ManufacturabilityScore` (recomendação revisada)

Avalia a facilidade de construção:

```python
@dataclass
class ManufacturabilityScore:
    simple_parts: int       # 100 p/ peças simples
    few_cuts: int           # 100 p/ poucos cortes
    no_angles: int          # 100 p/ sem ângulos
    low_machining: int      # usinagem (rebaixos/chanfros)
    weight_penalty: int     # peso do gabinete
    score: int              # 0..100
```

---

## 7. "Compensações" e efeito de fibra (recomendações 10, 12)

### Seção "Compensações adotadas" (derivada dos specs)

| Compensação | Efeito declarado |
|-------------|------------------|
| Frente dupla 36 mm | reduz vibração |
| Travessas | aumentam rigidez |
| Dupla câmara (sub) | isola falantes |
| Manta acústica 40 mm | reduz ondas estacionárias |
| Fibra | aumento de volume aparente (ver tabela) |

### Fibra automática (recomendação 11) — **dependente da densidade** (recomendação revisada)

> **AJUSTE pós-revisão:** o ganho não é fixo em 15%; varia conforme a densidade aplicada.
> Isso permite ao Aurora **recomendar a quantidade de fibra**.

| Densidade | Ganho de volume aparente |
|-----------|:------------------------:|
| Leve | ≈5% |
| Média | ≈10% |
| Alta | ≈15% |
| Muito alta | ≈20% |

```python
def effective_volume_with_fiber(vb, density_level: str = "media") -> tuple[float, float]:
    # ganho = {"leve":0.05, "media":0.10, "alta":0.15, "muito_alta":0.20}[level]
    # retorna (volume_aparente, qtc_esperado)
```

Sem (densidade "média", 10%):
```
Fibra aplicada     30 g/L  (densidade média)
Volume físico      30,1 L
Volume aparente    33,1 L
Qtc original       1,64
Qtc esperado       1,54
```

---

## 9. Integração com o fluxo existente (sem quebrar)

| Arquivo atual | Ação |
|---------------|------|
| `acoustic/calculator.py` | Refatorado p/ é base de `calculations.py`; mantém `sealed_box` p/ compat |
| `acoustic/crossover.py`, `room.py`, `response.py` | Mantidos; `crossover` alimenta `SystemAnalysis` |
| `structural/advisor.py` | Reutilizado (não reescrito) como provider de score estrutural |
| `report/dossier.py` | Passa a consumir `EvaluationResult` (substitui o `if d.qtc>1.2`) e emitir as seções novas |
| `gui.py` (`/dossier`) | Consome os mesmos campos do `EvaluationResult` |
| `config/profile.py` | Campo `goal` já existe e é o seletor do `ListeningGoal` |
| `config/profile.py` | Novo bloco `Electronics` (amp/tensão/ganho) para `PowerAnalysis`/`Headroom` — sem mudança de schema dos campos atuais |

---

## 10. Plano de testes

- `tests/test_evaluation.py` — novo:
  - Qtc alto em `home_theater` é **aceitável**; em `hifi` é **penalizado** (compondo score, não ban/limite).
  - `application_score` **composto** (resposta+extensão+SPL+transiente+Qtc) muda corretamente ao variar qualquer termo — não só Qtc.
  - `qtc_curve` interpolada: mudança gradual (1.2→90, 1.3→85, 1.4→78), **sem saltos**.
  - `CabinetCompatibilityIndex` (CCI) entre 0–100 e faixas de veredito.
  - `ListeningCharacter`/`SoundSignature` estrelas dentro de 1–5.
  - `PowerAnalysis`/`Headroom`: driver 400W + amp 220W → +180W → "protegido"; 80W + 250W → "risco".
  - `SystemAnalysis` 2.1 com sobreposição adequada → `overlap_ok=True`.
  - Fibra dependente de densidade: leve 5%, média 10%, alta 15%, muito alta 20% (Qtc diminui conforme densidade).
  - `EngineeringAdvisor`/`OverallEngineeringScore` (0–100) e `ManufacturabilityScore`.
  - Veredito `application_stars` respeita o objetivo.
  - Confiança: rótulos presentes por categoria.
- `pytest` roda na suite existente (141 testes) sem regressão.

### Referência de calibração (golden projects) — AJUSTE v4 (resposta à P2)

Diretório imutável `reference_projects/` com gabinetes-ouro (golden); **qualquer alteração no Aurora deve
produzir exatamente o mesmo resultado neles** (regressão forte, sem arbitrado):

```
reference_projects/
  sealed_bw_0707.json     # Butterworth clássico → ex. score Hi-Fi alto, HT médio
  sealed_qtc09.json
  sealed_qtc12.json
  ported_flat.json        # (futuro)
  ported_spl.json         # (futuro)
```

Cada projeto fixa: spec, driver, goal e os **valores esperados** de `response/extension/spl/
transient/qtc` e o `application_score` final. É a "calibração" que torna o score não-arbitrário.

### Validação experimental (predição × medição) — AJUSTE v4 (nova P6)

O Aurora pode **importar medições REW/ARTA** e comparar com a resposta prevista, calculando o
**Prediction Error** (erro RMS entre curva prevista e medida). Fase futura (após motor de avaliação),
mas arquitetura já deve reservar a entrada:

```python
def prediction_error(predicted: Curve, measured_mic: Curve) -> PredictionError: ...
#   error_db = RMS(predicted_db − measured_db) na banda útil
#   exibe: "Prediction Error: ±0.4 dB (banda 100 Hz–20 kHz)" com Confidence.
```

> Eleva o Aurora de estimador a **ferramenta calibrada** — previsto vs. medido vira feedback de melhoria do modelo.

---

## 11. Ordem de execução sugerida (quando for implementar)

1. **Criar `acoustic/calculations.py`** (mover fórmulas; adicionar fibra p/ densidade e SPL).
2. **Criar `acoustic/evaluation.py`** (`ListeningGoal` completo com `from_profile` + hierarquia `SystemGoal→PositionGoal`, `GoalProfile` com pesos do `goal_profiles.yaml`, `CCI`, `AlignmentEvaluator` composto com scans operacionais, `Suitability`, `ListeningCharacter`/`SoundSignature`/`ExpectedAudience`, `PowerAnalysis`/`Headroom`, `SystemAnalysis` com 2 crossovers, `ManufacturabilityScore`).
3. **Criar `acoustic/report_builder.py`** (`EvaluationResult`, `EngineeringVerdict` com decisão+blockers, `EngineeringAdvisor`/`OverallEngineeringScore` com parciais, `Confidence` por parâmetro, `Evidence`).
4. **Criar `acoustic/goal_profiles.yaml`** + loader de pesos (auto-normaliza com aviso se `sum != 1`; suporta `custom: {weights}` real; fallback p/ defaults).
5. **Criar `reference_projects/`** (sealed_bw_0707, sealed_qtc09, sealed_qtc12) como calibração imutável.
6. **Atualizar `report/dossier.py`** para consumir o `EvaluationResult` (substituir avaliação binária) e emitir as seções novas (scores, trade-offs, recomendações, power/headroom, CCI, confiança, overall, audience, evidence).
7. **Adicionar renderização às novas classes** no dossier (page de Acoustics & Drivers).
8. **Atualizar `gui.py` `/dossier`** com as novas seções (scorings, character, audience, trade-offs, power, verdict, overall).
9. **Migrar `profile.goal`** para `ListeningGoal` (mapeamento completo e hierarquia por posição).
10. **Adicionar bloco `Electronics`** em `config/profile.py` (schema compatível, defaults) + `CrossoverPlan` (passivo/ativo configuráveis).
11. **Testes novos** (incl. regressão dos `reference_projects`) + `pytest` full; `python aurora.py all` valida.
12. **Docs**: `PROGRESSO.md` e `SESSIONS/HISTORICO.md`.

> **Fase futura (P6):** importação REW/ARTA e `prediction_error()` para validação experimental medida × prevista.

---

## 12. Resumo dos ajustes pós-revisão (2ª iteração)

| Ajuste | O que era | O que virou |
|--------|-----------|-------------|
| Score principal | `Score = f(Qtc)` | `Score` composto: 35% resposta + 25% extensão + 20% SPL + 10% transiente + 10% Qtc |
| Limites de Qtc | Faixas com "salto" (0.7–0.9 ideal, >1.1 penaliza) | **Curvas contínuas** interpoladas (`qtc_curve`) — sem saltos |
| Compatibilidade driver×caixa | mostrado como Qtc/Fc/F3 | **`CabinetCompatibilityIndex` (CCI)** 0–100 + veredito (Compatível/Adequado/Marginal/Incompatível) |
| Signature | `ListeningCharacter` | + **`ExpectedSoundSignature`** (leitura imediata) |
| Explicação | "Qtc alto" | **`EngineeringTradeoffs`** (otimizado para X, em troca de Y) |
| Potência | `PowerAnalysis` (margem) | + **`HeadroomAnalysis`** (protegido/atento/risco) |
| Recomendações | aviso isolado | **`PracticalRecommendations`** acionável |
| Objetivo final | — | **`EngineeringAdvisor`** (structural+acoustic+electrical+manufacturing+cost) → **`OverallEngineeringScore`** |
| Manufacturabilidade | — | **`ManufacturabilityScore`** (peças, cortes, ângulos, usinagem, peso) |
| Fibra | ganho fixo 15% | **dependente da densidade** (leve/5%, média/10%, alta/15%, muito alta/20%) |
| Confiabilidade dos dados | tratado como medido | **camada de `Confidence`** (Alta/Média/Estimado) |

### Ajustes da 3ª revisão (v3)

| Ajuste | O que era | O que virou |
|--------|-----------|-------------|
| Pesos do score | hardcoded no código | **`goal_profiles.yaml`** (configurável — escolha de projeto, não lei física) |
| Objetivos | `ListeningGoal` parcial (faltava studio/outdoor/custom) | **mapeamento completo** + distinção **Movies ≠ Home Theater** (`ListeningGoal.from_profile`) |
| Veredito agregado | `OverallEngineeringScore` = média ponderada | **`EngineeringVerdict` = DECISÃO** (APROVADO/REQUER REVISÃO com `blockers`/`warnings`); parciais sempre visíveis |
| Confiança | 1 por relatório | **`Confidence` por parâmetro** (Qtc ★★★★★ … Resposta em sala ★☆☆☆☆) via `ConfidenceLevel` |
| Rastreabilidade das recomendações | apenas texto | **camada `Evidence`** (origin + rationale + confidence por recomendação) |
| Adequação por uso | `ListeningCharacter` técnico | + **`ExpectedAudience`** (Filmes ★★★★★ / Jogos ★★★★★ / Eletrônica ★★★★★ / Rock ★★★★☆ / Jazz ★★★☆☆ / Monitoração ★★☆☆☆ / Masterização ★☆☆☆☆) |
| Dados de amp/power | perfil não tinha | novo bloco **`Electronics`** (amplifier, target_voltage, gain, channels) — schema compatível p/ headroom |

### Ajustes da 4ª revisão (v4)

| Ajuste | O que era | O que virou |
|--------|-----------|-------------|
| `ResponseScore` | "resposta 35%" sem métrica | **erro RMS** da curva teórica vs. resposta alvo: `100 − k·√(Σ(dB_prev−dB_alvo)²/N)` |
| `ExtensionScore` | genérico | **F3/Fs** (independe do diâmetro); 100 se F3≤30 Hz, decaimento contínuo |
| `TransientScore` | "não só Qtc" | **overshoot, settling_time, ζ** do sistema de 2ª ordem (fórmula fechada) |
| `SPLScore` | único | **`min(ThermalSPL, ExcursionSPL)`** — o gargalo vence (Xmax vs potência) |
| `QtcScore` | componente principal | **rebaixado a penalização/indicador** (Qtc já influencia os 4 acima) |
| Calibração | sem referência | **`reference_projects/`** imutáveis (sealed_bw_0707, sealed_qtc09, sealed_qtc12...) p/ regressão forte |
| Pesos inválidos | podiam quebrar | **auto-normaliza** se `sum != 1` + aviso; `custom` com pesos próprios (não mais cai em GENERAL) |
| Crossovers | 1 frequência | **dois explícitos**: passivo 2500 (woofer↔tweeter) e ativo 80 (sat↔sub); Aurora **analisa**, não projeta |
| Objetivo | um único p/ todo o sistema | hierarquia **`SystemGoal → PositionGoal`** (sub→impacto, sat→neutral, atmos→diffuse, centro→voz), sobrescrevível |
| Validação | só cálculo | (futuro) importação **REW/ARTA** → `prediction_error()` previsto vs medido |

---

## 13. Risco / escopo

- Nenhuma alteração de geometria/spec (a normal frozen segue intacta — como na revisão estrutural).
- Mudança principal é **relacional/formatação**, não dimensional.
- A versão de agregação muda a saída do relatório; testar regressão de percent totals existentes.
- Drivers, materiais e BOM não são modificados.
- **Novo:** `reference_projects/` imutáveis como âncora de não-regressão; qualquer mudança que altere um golden project é intencional e precisa atualizar o snapshot.

---

> Documento de planejamento — **v2 (pós-revisão de arquitetura)/v3/v4 (refinamentos)**. Nenhuma alteração de código executada; registrada como sessões 065/065b/066.