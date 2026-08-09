# PLANO — Motor de Síntese Orientada por Objetivo (Goal-Driven Design Loop)

> **Status:** IMPLEMENTADO (Fase A + B + 3.1 + 3.2 + 3.3 + neighborhood 3.x + inversão plena) —
> **v10 fecha o 3.x completo:** a **inversão plena driver/Qtc/volume/dimensões** (item
> pendente da 3.x) — o objetivo físico Qtc (constraint `qtc` TARGET explícita ou pico da
> curva do goal) é invertido em volume líquido (`acoustic/calculations.volume_for_qtc`:
> `alpha=(Qtc/Qts)²−1`, `Vb=Vas/alpha`, `None` quando Qtc≤Qts) e convertido em geometria
> pelo GeometrySolver; `TargetBuilder` com meta `qtc_target` + `feasible` físico
> (inalcançável não vira no-op); `_decide_actions` com `qtc_constrained` (suprime
> `volume_target`) + bloco 1c; engine usa o DesignIntent como fonte das constraints.
> Loop converge para Qtc 1.25 em 2 iterações; 11 testes novos (**352/352 passando**).
> Fase A
> (types/rules/freedom) na sessão 111; Fase B (solvers/synthesis/optimization/report/CLI
> `aurora.py optimize`) na sessão 112; **Fase 3.1 (pipeline por-solver)** na sessão 115;
> **Fase 3.2 (mutação física real, uma por iteração, aceita/revertida pelo score)** na
> sessão 116; **Fase 3.3 (gates reais + modelo de restrições + Design Intent)** na sessão 119.
> **v9 (implementado, sessão 120):** **neighborhood search** — o `OptimizationEngine`
> passa a avaliar N vizinhos por iteração (`TargetBuilder.neighbors`: single fallback,
> variações de intensidade do passo `scale`, eixos de volume alternativos e **múltiplas
> mutações simultâneas** primária+secundária) e aceita o melhor por score real; params
> no `DesignConfig` (`neighborhood_enabled`/`neighborhood_size`/`mutations_max`,
> default off preserva 3.2/3.3); `apply()` ganhou `scale`/`mutate_var`;
> `DesignLoopResult`/report expõem `neighborhood` + `neighbors_evaluated`; GUI no
> `/profile_edit`. 17 testes novos (**341/341 passando**).
> **v8 (implementado, sessão 119):** **Fase 3.3** — itens 3 e 4 da ordem do 3.x (sessão 114):
> (1) **`design/gates.py`** (novo) — gates reais de convergência: `gate_failures` exige
> *verdict APROVADO* **e** mínimos por disciplina (`GOAL_MIN_SCORES` por goal, sobrescrevível
> via `profile.design.min_scores`; `min_scores={}` desliga o gate — modo legado); corrige a
> lacuna do `_default_verdict_pass` que só olhava o status; (2) **`design/constraints.py`**
> (novo) — modelo FIXED/MIN/MAX/RANGE/TARGET/AUTO/LOCKED por variável (dims em mm, volume em L),
> `derive_constraints(profile)` a partir de `profile.design.constraints` + flags legadas
> (`custom_dimensions`/`wood_thickness`); (3) **`design/intent.py`** (novo) — `DesignIntent`
> como **contrato de entrada GUI→loop** (objetivo, prioridades por disciplina, constraints,
> política de driver), derivado por `build_design_intent(profile)` — não é terceira fonte de
> verdade persistida; (4) **`OptimizationEngine`** — FIXED/LOCKED bloqueiam a mutação
> (`derive_freedom` reforça AUTO→LOCKED), candidatos que violem constraints são descartados
> (`allow_constraint_violation`), e meta de volume impossível sob constraints responde
> **`reason="infeasible"` + motivos** (stress test "Impossível. Motivos: ..." sem queimar
> iterações); (5) **`GeometrySolver`** — `scale_dimensions_to_volume_constrained` (multi-eixo
> com clamp por eixo) só para meta TARGET explícita; (6) Optimization Report ganhou a seção
> **"MOTIVOS (não convergiu)"**; (7) 28 testes novos (`test_design_constraints.py` +
> `test_design_gates.py` + novos em `test_design_loop.py`); **(8) complemento —
> seleção automática de drivers** (`driver_auto`): escada determinística no loop
> (`TargetBuilder._next_driver` + `_driver_rank`), ação `driver_selection` quando o
> gate acústico falha; 14 testes em `test_design_driver_auto.py`; **(9) complemento 2 —
> GUI**: seção "Goal-Driven Design Loop (Núcleo 3.0)" no `/profile_edit` (modo, gates,
> driver_auto, editor de constraints por caixa). Suíte: **324/324 testes passando**.
> **v7 (implementado, sessão 116):** **Fase 3.2** — item 2 da ordem do 3.x (sessão 114):
> (1) `SynthesisRequest` ganhou `panel_thickness`/`fill_pct`/`mutate_var` e
> `IterationRecord.accepted`; (2) novo **`design/target_builder.py`** (`TargetBuilder`) —
> converte a meta física (volume +8%, reforço estrutural, espessura +2 mm, fibra +5 pts)
> em `SynthesisRequest` concreto (nunca milímetros na decisão); (3) `_common.py` com
> `spec_copy` + `scale_dimensions_to_volume` (físico→mm, só a dimensão mutável); (4)
> `GeometrySolver` agora aplica `panel_thickness` e `target_volume_l`→dimensões e
> re-sincroniza `volume_liters`/`acoustic`; (5) `StructuralSolver` aplica o override
> `brace_override` na spec e re-sincroniza; (6) `TreatmentSolver` honra `request.fill_pct`;
> (7) **`OptimizationEngine.optimize()` reescrito como hill climbing real** — iteração
> {sintetizar → avaliar → decidir → **aplicar UMA mutação** via `TargetBuilder` →
> aceitar/reverter se o score melhorou}, com gates de convergência (verdict + mínimos),
> stall e `best_so_far`; (8) Optimization Report mostra `accepted` + trilha `deriving`
> (ação → efeito) por iteração; (9) 11 testes novos em `tests/test_design_mutation.py`.
> **v5 (decisão, sessão 114):** avaliação da proposta de camada `DesignConstraint`
> (FIXED/MIN/MAX/RANGE/TARGET por variável). **Decisão: adiar para o 3.x.** O refinamento
> foi considerado tecnicamente correto, porém sua implementação agora **não resolveria a
> limitação principal** (o `SynthesisEngine` ainda reconstrói a geometria existente e o
> Optimization não varia dimensões de fato — ver §4 nota e §11 3.x). No 2.x permanece o
> modelo simplificado AUTO/USER_DEFINED, suficiente para o loop determinístico atual.
> **v1:** esqueleto de 3 camadas (Synthesis/Evaluation/Optimization).
> **v2:** incorpora a revisão de outra LLM (8 pontos) — modos de projeto, **DesignRules**,
> **VariableState**, **SuggestedActions**, **Constraints**, **neighborhood search**,
> **Synthesis Report** e **orientação por metas físicas**.
> **v3:** incorpora duas rodadas adicionais de crítica — (i) decompõe a Synthesis em
> **solvers especializados** coordenados por um **SynthesisEngine** (uma responsabilidade
> por camada: Optimization decide *o que melhorar*; Synthesis decide *como construir*;
> Validation decide *se é válido*; Evaluation decide *quão bom ficou*); (ii) separa as
> **duas validações** (geométrica do pipeline × por-objetivo do loop); (iii) introduz o
> objeto **`SynthesisRequest`** (entrada do SynthesisEngine) distinto de
> `DesignCandidate`/`EvaluationResult`/`OptimizationDecision`; (iv) Optimization passa a
> **atuar sobre objetivos físicos** (Qtc/volume/F3) via `SynthesisRequest`, nunca sobre
> milímetros — a distribuição volume→dimensões é responsabilidade exclusiva do
> **GeometrySolver**.
> **v4 (implementado):** incorpora a crítica final (pontos 1–8) **já refletida no código**:
> (1) `DriverProvider` **resolve apenas** o driver — ranking/`recommend_best_drivers` fica
> fora do loop (2.x); (2) `VolumeSolver`→**`acoustic_target`** + novo **`volume_verifier`**
> (via `effective_volume_with_fiber`); (3) hill climbing **simples** na 2.x (sintetizar→
> avaliar→decidir), neighborhood search só na 3.x; (4) `SuggestedAction` declara **meta
> física, nunca milímetro** ("volume +8%", não "depth +15mm"); (5) `DesignCandidate` com
> **`candidate_id`/`parent_candidate`** e `compare=False`; (6) **Fast Evaluation** — nenhum
> solver/report gera desenho/PDF/DXF/BOM/STEP (só specs acústicas); (7) **dois níveis de
> validação** (`geometry_validation` + `EngineeringVerdict`); (8) convergência por **gates
> obrigatórios** (Verdict APROVADO + mínimos por disciplina), overall só como sinal de
> stall (Δ <0,2%).
> **v6 (implementado, sessão 115):** **Fase 3.1** — pipeline de síntese completo em uma
> passada como package `design/solvers/`: `DriverSolver → VolumeSolver →
> GeometrySolver → StructuralSolver → TreatmentSolver → CrossoverSolver →
> EvaluationSolver → ValidationSolver`. Um único `DesignCandidate` trafega pela lista
> `PIPELINE`; `SynthesisEngine.run()` executa o pipeline uma vez (a iteração por metas
> físicas fica no OptimizationEngine, Fase 3.2). A API da 2.x (`design/solvers.py` →
> `design/solvers/legacy.py`) permanece intocada e re-exportada. **Fast Evaluation**
> mantida (nenhum solver importa desenhos). Novo golden `reference_projects/design_loop_v3.json`.
> **Documento correlato:** `PLANO_AVALIACAO_ACUSTICA.md` (avaliação — implementado).

---

## 0. Objetivo

Transformar o Aurora de

```
Perfil → Projeto(estático) → Avaliação → Relatório
```

em um sistema de **síntese iterativa por objetivo**:

```
Perfil → Síntese → Avaliação → Satisfaz? ──SIM──→ Finaliza
                               │
                               NÃO → Otimização → Nova geometria → Avaliação → ...
```

Determinístico, reproduzível e testável (mesma filosofia do Motor Acústico,
sessões 067–073).

---

## 1. Modos de projeto (novo — crítico)

O plano v1 assumia um único modo. Há **dois produtos** com regras diferentes:

| Modo | Comportamento | Uso |
|------|---------------|-----|
| **Aurora (congelado)** | **Não altera nada** — avalia e diagnostica um projeto fixo (ex.: Aurora 2.1) | `MODO = "frozen"` |
| **CAD (livre)** | **Otimiza** variáveis livres até convergência | `MODO = "free"` |

- Em **frozen**, o Optimization Engine é desligado; só síntese(válida)+avaliação+verify.
- Em **free**, o loop itera (limitado por `design.free_vars` + `design.constraints`).
- O modo vem do perfil (`profile.design.mode`), default **frozen** (preserva a geometria
  congelada documentada — coerente com AGENTS.md).

---

## 2. Arquitetura em camadas

### 2.1 Camadas

**A) SynthesisEngine** — coordena a **cadeia de solvers** (ver §2.2). Entrada:
`SynthesisRequest` (objetivos físicos + variáveis livres). Saída: `DesignCandidate`.
**Nunca julga.** O projeto deixa de ser uma coleção de funções e passa a ser uma
**cadeia de engenharia**:

```
ProjectProfile → FreedomModel → OptimizationEngine
        │                              │ produz objetivos físicos
        ▼                              ▼
SynthesisRequest ──────────────────────┘
        │
        ▼
SynthesisEngine
   DriverSolver → VolumeSolver → GeometrySolver → StructuralSolver
   → TreatmentSolver → CrossoverSolver
        │
        ▼
DesignCandidate → ValidationSolver(geométrica) → EvaluationEngine
        → EngineeringVerdict → OptimizationEngine (loop)
```

Cada camada tem **uma** responsabilidade (princípio da responsabilidade única):
- **Optimization** decide *o que melhorar* (objetivos físicos) — conhece as variáveis
  livres/restrições (`VariableState`/`DesignConstraints`/`FreedomModel`), **nunca** as
  dimensões, espessuras, folgas ou geometria CAD.
- **Synthesis** decide *como construir* (encadeia os solvers).
- **Validation** decide *se o projeto é válido* (geométrica).
- **Evaluation** decide *quão bom ficou* (por objetivo).

**B) Evaluation Engine** — mede (existe; reutilizada). Qtc/Fc/F3/SPL/excursão,
Structural/Manufacturing/Cost/Compatibility, veredito. **Nunca altera.** Gera
**suggestions** (ver §6).

**C) Optimization Engine** — decide a próxima **meta física** e a entrega ao
SynthesisEngine como um novo `SynthesisRequest`, respeitando **DesignRules**,
**free_vars**, **constraints** e **suggestions**. **Nunca recalcula parcialmente**:
a cada iteração o loop re-invoca o SynthesisEngine inteiro (como software CAD/CAE).

**Novo — D) DesignRules** — regras geométricas/construtivas **centralizadas** (§5).

**Novo — E) DesignReport(s)** — Synthesis Report (§8) + Optimization Report (§9) + Dossier.

### 2.2 Solvers (`design/solvers.py`)

Cada solver encapsula **uma** função já existente do código (wrapper fino), preparando
a arquitetura para crescer na 3.x:

| Solver (v4) | Função que encapsula | Papel |
|-------------|----------------------|-------|
| `resolve_driver` | `acoustic.calculator.DRIVERS` (lookup) | **DriverProvider** — resolve o driver escolhido; **nunca faz ranking** (recommend fica fora do loop na 2.x) |
| `acoustic_target` | `acoustic/calculations.sealed_box` | Volume alvo → Qtc/Fc/F3 a partir do driver + objetivo |
| `volume_verifier` | `acoustic/calculations.effective_volume_with_fiber` | Confere volume líquido real (subtrai driver/travessas/fibra) |
| `prescribed_braces` | `structural/advisor.prescribe_bracing` | Tipo/quantidade de travessas |
| `design_crossover` | `acoustic/crossover.design_crossover` | Crossover passivo (Butterworth/LR, L-Pad, série E12) |
| `geometry_validation` | `design/rules.DEFAULT_RULES.check` + `core/validation.run_all` | **Nível 1** — validação **geométrica** do pipeline |
| (EvaluationEngine) | `acoustic/report_builder.build_evaluation_report` | **Nível 2** — `EngineeringVerdict` (projeto é bom?) |

### 2.3 Tipos centrais (`design/`)

```python
# design/types.py
class VariableState(Enum):
    AUTO = "auto"            # otimizador pode variar
    USER_DEFINED = "user"    # usuário escolheu (bloqueado por default)
    LOCKED = "locked"        # imutável (nunca muda)

@dataclass
class DesignConstraints:
    max_width: float | None      # 620
    max_height: float | None     # 450
    max_depth: float | None      # 340
    max_weight_kg: float | None  # 35
    min_sensitivity_db: float | None  # 88
    max_cost: float | None       # 2500.0
    max_iterations: int = 20
    stall_limit: int = 5

@dataclass
class DesignCandidate:
    profile: ProjectProfile
    specs: dict[str, object]   # {pos -> spec}
    volume_liters: dict[str, float]
    braces: dict[str, dict]    # {pos -> {type, qty}}
    deriving: list[str]        # 1ª linha da síntese (p/ Synthesis Report)

@dataclass
class SuggestedAction:     # emitido pelo Evaluation, aplicado pelo Optimization
    var: str               # depth/height/width/panel/brace/manta/driver/absortion
    delta: str             # +10mm | volume +8% | window->cross | driver->BOMBER6...
    target: str            # goal físico alvo (qtc_target, structural_min, ...)
    priority: int          # ordem sugerida

@dataclass
class SynthesisRequest:    # entrada do SynthesisEngine (novo — separa "o que" de "como")
    goal: ListeningGoal            # objetivo acústico
    cab_type: str                  # satellite/subwoofer/center/atmos
    driver: str                    # driver fixo (2.x) ou a resolver
    target_qtc: float | None = None
    target_volume_l: float | None = None   # se None, deriva do driver+objetivo
    free_vars: dict[str, VariableState] = field(default_factory=dict)  # o que pode mudar
    constraints: DesignConstraints | None = None
    deriving: list[str] = field(default_factory=list)  # trilha de síntese p/ relatório

@dataclass
class OptimizationDecision:  # saída do Optimization p/ a próxima iteração (novo)
    request: SynthesisRequest     # a próxima meta a sintetizar
    actions: list[SuggestedAction] = field(default_factory=list)
    reason: str = ""              # converged | next_goal | maximize

@dataclass
class IterationRecord:
    seq: int
    candidate: DesignCandidate
    scores: dict[str, float]
    action: SuggestedAction | None
    verdict: str

@dataclass
class DesignLoopResult:
    mode: str                      # frozen | free
    final: DesignCandidate
    history: list[IterationRecord]
    converged: bool
    reason: str                    # converged | max_iterations | stuck | frozen
    best_so_far: DesignCandidate
```

---

## 3. Estado das variáveis (`design/freedom.py`)

**Revisão ao v2 (após crítica):** substituir `free_vars` booleanos por **`VariableState`**
(AUTO / USER_DEFINED / LOCKED).

- **AUTO** — livre para o otimizador.
- **USER_DEFINED** — usuário marcou no modo avançado (ex.: `custom_dimensions` ou
  escolheu driver no seletor). Tratado **bloqueado** por default; o usuário pode
  libertar explicitamente para AUTO.
- **LOCKED** — imutável (freeze global do perfil).

**Derivação inicial (migração das flags atuais, sem quebra):**
- dimensão marcada em `advanced_engineering.custom_dimensions` → `USER_DEFINED`;
- driver escolhido em `profile.drivers[position]` → `USER_DEFINED`;
- travessas: `brace_auto=True` → `AUTO`; senão `USER_DEFINED`;
- demais → `AUTO` (peças estruturais) — porém sem mutações de driver na 2.x.

> O Optimization Engine **nunca** varia `USER_DEFINED`/`LOCKED` sem permissão explícita.

---

## 4. Constraints (novo — `design/constraints.py`)

Otimizar **dentro de limites de viabilidade**, não apenas "variáveis livres". Free_vars
diz **o que** pode mudar; constraints dizem **até onde** pode mudar. São complementares.

Um candidato que viole constraint é **descartado** (não entra no histórico), a menos que
seja o único resultante e flag `allow_constraint_violation` esteja ativo (default off).

**Nota v5 (sessão 114):** o modelo completo de restrições por variável foi analisado e
considerado tecnicamente correto, mas **adiado para o 3.x**:

```
width:                                width:                                 volume:
  mode = AUTO                           mode = FIXED                          mode = TARGET
                                        value = 220                           target = 32 L
                                                                              tolerance = 0.5 L

width:
  mode = RANGE
  min = 180
  max = 240
```

O Aurora 2.x utiliza um modelo simplificado baseado em `AUTO/USER_DEFINED` (ver §3), e
`DesignConstraints` (types.py) contém apenas limites `max_*` **sem acoplamento ao loop**
— o `OptimizationEngine` consulta `can_mutate`/`derive_freedom`, mas nunca lê
`DesignConstraints`. Esse modelo é suficiente para o loop determinístico atual, e a
implementação do modelo completo (FIXED/MIN/MAX/RANGE/TARGET) fica **condicionada à
existência de um Synthesis Engine completo** (ver §11 Aurora 3.x).

---

## 5. DesignRules (novo — `design/rules.py`)

Concentrar as regras geométricas/construtivas hoje espalhadas em `master_spec.py`,
`core/validation.py`, `structural/braces.py`:

| Regra | Onde vive hoje |
|-------|----------------|
| Frente dupla = 2×painel | `config/profile.py` builders / `master_spec` |
| Mín. distância driver→borda (≥30 mm) | `core/validation.py` |
| Brace não intercepta ímã (clearance 25 mm) | `structural/braces.py` |
| Área aberta mínima da window brace (≥60%) | `drawings/brace_detail.py` / `structural/braces.py` |
| Espessuras mínimas (≥10 mm painel) | `core/validation.py` |
| Centro do driver dentro da caixa | `core/validation.py` |

Estrutura:

```python
# design/rules.py — registry determinístico
Rules = Registry with:
  def check(candidate) -> list[RuleViolation]   # usado por Validation
  def feasible(step) -> bool                    # usado por Optimization
```

- Cadastra as regras **já existentes** primeiro (nada de geometria nova).
- A Optimization Engine consulta `Rules.feasible(step)` antes de aplicar.

---

## 6. Evaluation gera ações (SuggestedActions) — revisão do loop rígido

O v1 usava uma sequência fixa (travessa→manta→depth→…). A crítica está certa: quem decide
**o que falta** é o próprio Evaluation.

**Reuso:** o Evaluation já produz `blockers`/`warnings`, scores por disciplina e o
composite do goal. A partir deles, geram-se **sugestões** e o próximo `SynthesisRequest`:

```
Qtc alto (> alvo)      → IncreaseVolume   → request com target_volume maior
Structural baixo       → ChangeBrace / IncreasePanelThickness → request com free_vars ajustadas
Manufacturing baixo    → ReduceUniqueParts / IncreaseOpenArea
Qtc baixo (overdamped) → DecreaseVolume
SPL insuficiente       → IncreaseVolume / ChangeDriver (3.x)
```

**Conversão físico→geometria (§7):** a sugestão declara a **meta física** (ex.: "volume
+8%"), não o milímetro. O Optimization resolve a meta nas variáveis livres disponíveis.

**Papéis:** Evaluation *sugere*; Optimization *aplica+testa*. A sequência fixa vira
apenas **fallback/ordenação inicial** quando avaliação não sugere nada específico.

**Loop como CAD/CAE:** a cada iteração o Optimization converte as sugestões num novo
`SynthesisRequest` (meta física, ex.: "Quero aumentar Vb para 15,8 L") e **re-invoca o
SynthesisEngine inteiro** — nunca recalcula parcialmente. Quem traduz "volume +2,9 L" em
dimensões é o **GeometrySolver**, conforme as variáveis livres carregadas no request.

---

## 7. Orientação por metas físicas + busca local (neighborhood)

**Revisão (crítica ponto 5 e 7):** o motor deve pensar em **acústica** (Qtc alvo,
volume necessário, rigidez mínima), não em centímetros, e pode combinar múltiplas
mutações para convergir mais rápido.

**Camada física (direciona):**
```
Objetivo (Qtc alvo) → Volume necessário → delta volume → escolhe dims livres
  → nova geometria → nova travessa (prescribe) → novo Structural → re-avalia
```

**Camada operacional (executa):**
- **Neighborhood search** determinístico: gera um **conjunto de candidatos vizinhos**
  (ex.: `depth+10`, `depth+20`, `height+10`, `depth+height`, `brace+depth`, …),
  aplica `Rules.feasible` + `constraints`, avalia cada um, **fica com o melhor**.
- **Faseamento:** na **2.x** começa com **1–2 mutações simples** (volume por depth/height +
  travessas) — o neighborhood completo fica na **3.x** (evita explosão combinatória precoce).

---

## 8. Synthesis Report (novo)

Além de Evaluation e Optimization, mostrar **como se chegou ao gabinete**:

```
Driver escolhido (BOMBER6-100-4)
  └─ Volume ideal (by goal)         → 13.0 L
  └─ Corrigido espessura            → 12.6 L
  └─ Corrigido travessas            → 12.2 L
  └─ Corrigido deslocamento falante → 12.1 L  (volume líquido)
```

Reune a trilha `DesignCandidate.deriving` e dá a mesma clareza que um projetista tem.

---

## 9. Optimization Report

```
OPTIMIZATION SUMMARY  (goal: Home Theater | modo: free)
  Iterations: 6         Converged: SIM (APPROVED)
  I1 Qtc 1.64 Struct 95 Comp 56
  I2 +volume → Qtc 1.43 Comp 71
  I3 brace window→cross → Qtc 0.91 Comp 94
  Final: depth +18 | brace cross | driver Mantido | Overall 94
```

Disponível no dossier PDF, na GUI `/dossier` e via CLI (`aurora.py optimize`).

---

## 10. Critérios de convergência

**Gates obrigatórios (decisão, não média — consistente com o Engine Acústico 069/070):**

```
1) Verdict == APPROVED (sem blockers)
2) Mínimos por disciplina (thresholds por goal): CCI>=85 | Structural>=85 | Manufacturing>=80 | app>=80
3) max_iterations (default 20)
4) stall (sem melhoria por N=5 iterações)
```

**Sinal auxiliar (adotado da crítica, mas NUNCA como juiz):** o **Overall satisfaction**
serve apenas para detectar *resfriamento* — se `Δ overall < 0.2%` por 3 iterações,
considera-se stall mesmo com o overall alto. Isso **não desliga** os gates acima: um
overall de 94 com `Elétrica=20` continua sendo rejeitado, pois o `EngineeringVerdict`
é uma **decisão por disciplina** (blockers), não uma média.

Ao parar por stall/exaustão → entrega **best-so-far**, nunca candidato inválido
(cada candidato passa por `Rules.check` + `core/validation` antes de aceito).

---

## 11. Implementação em fases (ajustada)

### Aurora 2.x (escopo mínimo, seguro) — **COMPLETO (sessões 111–112)**
1. `design/types.py` — tipos + `VariableState` + `DesignConstraints` (**FEITO, sessão 111**);
   Fase B acrescenta `SynthesisRequest`/`OptimizationDecision`/`candidate_id`/`parent_candidate`.
2. `design/rules.py` — registry inicial **com as regras já existentes** (**FEITO, sessão 111**).
3. `design/freedom.py` — derivação de estados a partir das flags atuais (**FEITO, sessão 111**).
4. `design/solvers.py` — **wrappers v4**: `resolve_driver`, `acoustic_target`,
   `volume_verifier`, `prescribed_braces`, `design_crossover`, `geometry_validation` (**FEITO, sessão 112**).
5. `design/synthesis.py` — **`SynthesisEngine`** (run → `DesignCandidate`; evaluate →
   `EngineeringVerdict`) encadeando os solvers (**FEITO, sessão 112**).
6. `design/optimization.py` — loop **frozen/free** (hill climbing **simples** na 2.x),
   atua sobre **objetivos físicos**; convergência por gates + stall; best-so-far (**FEITO, sessão 112**).
7. `design/report.py` — Synthesis + Optimization Report (texto para CLI/PDF) (**FEITO, sessão 112**).
8. Testes determinísticos (**FEITO, sessão 112** — 17 novos em `tests/test_design_loop.py`).
9. CLI `aurora.py optimize --profile X` (**FEITO, sessão 112**) — botão na GUI fica para sessão futura.
**Sem drivers automáticos, sem neighborhood completo, sem inversão de metas avançada.**

### Aurora 3.x (futuro)

**Ordem de prioridade (definida na sessão 114)** — o modelo de restrições refinado só
faz sentido depois que o pipeline de síntese estiver completo; essa ordem reduz o risco
de retrabalho e mantém a arquitetura evoluindo de forma incremental:

1. ~~**Consolidar o Synthesis Engine como pipeline de solvers completo**~~:
   `DriverSolver → VolumeSolver → GeometrySolver → StructuralSolver → TreatmentSolver
   → CrossoverSolver → Evaluation → Validation`. **FEITO na sessão 115 (Fase 3.1)** —
   implementado como package `design/solvers/` (oito módulos `*_solver.py` + `_common.py`)
   orquestrados por `SynthesisEngine.run()` (uma passada sobre a lista `PIPELINE`, um único
   `DesignCandidate` trafegando de solver a solver). `SynthesisEngine.evaluate()` monta os
   `eval_positions` (sealed_box + `analyze_cabinet_structure` + classes de gabinete) e chama
   `build_evaluation_report`. A API da 2.x (`design/solvers.py`) virou `design/solvers/legacy.py`
   e permanece intocada/re-exportada. Golden `reference_projects/design_loop_v3.json` + 13
   testes em `tests/test_design_pipeline.py` (**270/270 passando**).
2. ~~**Fazer o OptimizationEngine realmente modificar candidatos e convergir**~~ (mutações
   físicas aplicadas: volume→dimensões via GeometrySolver, travessas, tratamento) —
   **FEITO na sessão 116 (Fase 3.2)**. O loop deixou de ser **trace-only**: cada iteração
   sintetiza → avalia → decide a meta física → **aplica UMA mutação** via `TargetBuilder`
   (físico→`SynthesisRequest`, nunca milímetros na decisão) → o `GeometrySolver` converte
   volume→dimensões e re-sincroniza `volume_liters`/`acoustic`; o `StructuralSolver` aplica
   o override `brace_override` na spec; o `TreatmentSolver` honra `request.fill_pct`. A
   mutação é **aceita/revertida pela melhoria REAL do score**, com gates de convergência
   (verdict + mínimos), stall e `best_so_far`. Optimization Report com `accepted` + trilha
   `deriving` (ação → efeito). 11 testes novos em `tests/test_design_mutation.py`
   (**281/281 passando**).
3. ~~**Consolidar o relatório de síntese/otimização**~~ — **FEITO na sessão 119 (Fase 3.3)**:
   Optimization Report com **ação física + efeito medido** (ΔQtc/ΔVb/Δdisciplina) por
   iteração e seção **"MOTIVOS (não convergiu)"** (`design.report.optimization_report` /
   `render_optimization_text`); `reason ∈ {converged, stall, no_actions, locked,
   no_mutation, max_iterations, infeasible, frozen}`.
4. ~~**Então implementar o modelo completo de restrições**~~ `DesignConstraint`
   (FIXED/MIN/MAX/RANGE/TARGET), substituindo o modelo AUTO/USER_DEFINED do 2.x como
   camada de input do usuário (com `VariableState` derivado internamente) —
    **FEITO na sessão 119 (Fase 3.3)**: `design/constraints.py` + `design/intent.py`.
    O `VariableState` continua derivado internamente (`derive_freedom` reforça
    FIXED/LOCKED→LOCKED); o `OptimizationEngine` respeita os limites, descarta
    candidatos violadores e diagnostica impossibilidade (`reason="infeasible"`).
    **GUI integrada na mesma sessão (complemento 2):** seção "Goal-Driven Design Loop
    (Núcleo 3.0)" no `/profile_edit` — modo, gates por disciplina, driver_auto e
    editor de constraints por caixa (persistidos via `DesignConfig`).

Itens já planejados no 3.x:
- **Seleção automática de drivers** — **FEITO (sessão 119, complemento)**: `driver_auto`
  habilitado no loop — `derive_freedom` libera o `driver` (AUTO) quando
  `profile.design.driver_auto`/`intent.driver_policy="auto"`; `TargetBuilder` ganhou a
  meta `driver_selection` com **escada determinística** (ranking `recommend_best_drivers`,
  próxima chave após a atual; avança mesmo com mutação rejeitada); `OptimizationEngine`
   emite a ação de driver quando o gate acústico falha E o driver é mutável; frozen nunca
   troca. 14 testes novos em `tests/test_design_driver_auto.py` (**323/323 passando**).
- **GUI do Núcleo 3.0** — **FEITO (sessão 119, complemento 2)**: seção no `/profile_edit`
  com modo do loop, gates, driver_auto e editor de constraints por caixa; suíte
  **324/324 testes passando**.
- Síntese de dimensões a partir de volume-alvo (**FEITO na Fase 3.2** — `scale_dimensions_to_volume`); inversão plena driver/volume/Qtc/dims — **FEITO (sessão 121)**:
  `acoustic/calculations.volume_for_qtc` inverte a caixa selada (`alpha=(Qtc/Qts)²−1`, `Vb=Vas/alpha`, `None` quando Qtc≤Qts); `TargetBuilder` com meta `qtc_target` (+ `_volume_from_qtc`, `_goal_qtc_target` pico do goal) e `feasible` físico (inalcançável não vira no-op); `_decide_actions` com `qtc_constrained` (suprime `volume_target`) + bloco 1c; engine usa o DesignIntent como fonte das constraints. Loop converge para Qtc 1.25 em 2 iterações. 11 testes em `tests/test_design_qtc_target.py` (**352/352 passando**).
- **Neighborhood search** amplo + múltiplas mutações simultâneas — **FEITO (sessão 120)**:
  `TargetBuilder.neighbors()` gera a vizinhança determinística (single fallback,
  combinações primária+secundária, intensidade 2x, eixos de volume, secundárias
  isoladas) e o `OptimizationEngine` avalia N vizinhos/iteração (default 4) e aceita
  o melhor por score real; `DesignConfig.neighborhood_enabled/size/mutations_max`
  (default off preserva 3.2/3.3); `apply()` com `scale`/`mutate_var`; report expõe
  `neighborhood` + `neighbors_evaluated`; GUI no `/profile_edit`. 17 testes em
  `tests/test_design_neighborhood.py` (**341/341 passando**).
- Objectives físicos completos (Qtc alvo → volume → geometria) — **FEITO (sessão 121)**.
- Modelo de restrições por variável (FIXED/MIN/MAX/RANGE/TARGET) — **FEITO na sessão 119
  (Fase 3.3, `design/constraints.py`)**; **integração plena de todos os targets no
  neighborhood — FEITO (sessão 120)**: `neighbors()` combina volume/qtc/painel/travessa/
  driver como primárias e secundárias (múltiplas mutações simultâneas), varia intensidade
  (`scale`) e eixos — todos os targets suportados pelo `TargetBuilder` participam.

---

## 12. Veredito sobre a revisão (onde endosso, onde ajustei)

| Ponto da crítica | Veredito | Ajuste |
|------------------|:--------:|--------|
| Evaluation gera SuggestedActions | ✅ | Reuso os `blockers`/composite já existentes; sequência fixa vira fallback |
| `VariableState` (AUTO/USER/LOCKED) no lugar de free_vars | ✅ | Substitui; derivação migra as flags atuais sem quebra |
| Constraints (max width/depth/weight/cust/sens) | ✅ | Complementa free_vars; candidato violando é descartado |
| Synthesis Report | ✅ | Trilha `DesignCandidate.deriving` |
| Múltiplas mutações / neighborhood search | ⚠️ parcial | Correto, mas **faseado**: 2.x usa 1–2 mutações; neighborhood completo só 3.x |
| Modo Frozen vs CAD | ✅ | Introduz `profile.design.mode` default frozen (preserva geometria congelada) |
| Otimizar metas físicas, não milímetros | ✅ | Adotado como camada de direção (objetivo→delta volume→dims); **inversão plena Qtc→volume→dims FEITO na sessão 121** |
| Camada DesignRules | ✅ | Registry inicial com **regras já existentes**; nada de geometria nova na 2.x |
| Decompor Synthesis em solvers + SynthesisEngine | ✅ | `design/solvers.py` (wrappers) + `design/synthesis.py`; uma responsabilidade por camada |
| Optimization sobre objetivos físicos, não milímetros | ✅ | Gera `SynthesisRequest`; GeometrySolver distribui volume→dims usando as variáveis livres |
| `SynthesisRequest` separado de `DesignCandidate` | ✅ | Entrada do engine; Optimization produz objetivo, não geometria |
| Duas validações (geométrica do pipeline × por-objetivo do loop) | ✅ | Validação geométrica é gate do pipeline; veredito/goal gate do loop |
| Convergência por Overall satisfaction | ⚠️ parcial | Adotado **apenas como sinal auxiliar de stall**; gates por disciplina permanecem obrigatórios |

### Veredito sobre a crítica final (pontos 1–8, incorporada na v4)

| Ponto da crítica | Veredito | Implementado |
|------------------|:--------:|--------------|
| (1) Optimization não conhece geometria — só `VariableState`/`Constraints`/`FreedomModel` | ✅ | `OptimizationEngine` só vê `SuggestedAction` (metas físicas) + `derive_freedom`/`can_mutate`; geometria só dentro do `SynthesisEngine` |
| (2) Nomenclatura: `VolumeSolver`→`AcousticTargetSolver` (+ novo `VolumeVerifier`) | ✅ | `acoustic_target` + `volume_verifier` (via `effective_volume_with_fiber`) |
| (3) Hill climbing simples na 2.x (sintetizar→avaliar→decidir) | ✅ | Loop `free` sem neighborhood search |
| (4) `SuggestedAction` declara meta física, nunca milímetro | ✅ | "volume +8%", não "depth +15mm"; `OptimizationDecision.actions: SuggestedAction[]` |
| (5) `DesignCandidate` com `candidate_id`/`parent_candidate` (`compare=False`) | ✅ | Ponto 5 da Fase A estendido na Fase B |
| (6) Fast Evaluation — nenhum solver/report gera desenho/PDF/DXF/BOM/STEP | ✅ | `design/` só specs acústicas; artefatos só pós-convergência |
| (7) Dois níveis de validação (`geometry_validation` + `EngineeringVerdict`) | ✅ | Nível 1 = `rules.check`+`run_all`; Nível 2 = `build_evaluation_report` |
| (8) Convergência por gates obrigatórios; overall só como stall (Δ <0,2%) | ✅ | Gates APROVADO + mínimos por disciplina; stall por melhoria insignificante |

### Veredito sobre a crítica do modelo de restrições (FIXED/MIN/MAX/TARGET — sessão 114)

| Ponto da crítica | Veredito | Decisão |
|------------------|:--------:|---------|
| Aurora deve evoluir de "configurador parametrizado" para "sintetizador por objetivo+restrições" | ✅ | Direção endossada; **implementada no 3.3** (sessão 119) |
| Camada `DesignConstraint` FIXED/MIN/MAX/RANGE/TARGET por variável (substituindo AUTO/USER_DEFINED como input) | ✅ tecnicamente correto | **Implementada no 3.3** (sessão 119): `design/constraints.py` + `design/intent.py` |
| `custom_dimensions` trava width+height+depth como grupo (granularidade grossa) | ✅ gap real | **Resolvido no 3.3**: modelo per-eixo FIXED/RANGE por variável; flag legada continua suportada |
| Optimization deve perguntar "qual variável tem liberdade?" e "qual mutação melhora o objetivo sem violar constraints?" | ⚠️ parcial | 1ª pergunta já existe (`can_mutate`); a 2ª é real desde a **Fase 3.2** (mutações afetam geometria) e com descarte de violadores + diagnóstico `infeasible` no **3.3** |
| "O Aurora só verifica" (não sintetiza) | ⚠️ impreciso | O loop de síntese existe (Fase A+B) e a mutação de geometria é real desde a Fase 3.2 |

---

### Referências de implementação (fatos confirmados no código)
- Avaliação reutilizável: `report/dossier.py` → `build_evaluation_report` (linha 19/292).
- Recomendação de driver: `acoustic/evaluation.py: responsible`.
  `recommend_best_drivers` (acoustic/evaluation.py:779).
- Prescrição de travessas: `structural/advisor.py: prescribe_bracing` (sessão 108).
- Regras atuais espalhadas: `core/validation.py`, `structural/braces.py`,
  `config/profile.py` (builders), `drawings/brace_detail.py`.

---

*Documento de planejamento v5 e registro de implementação — Fases A (sessão 111) e B (sessão 112);
decisão v5 sobre o modelo de restrições na sessão 114; Fases 3.1 (115), 3.2 (116) e 3.3 (119).*