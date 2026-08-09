# RELATÓRIO DE IMPLEMENTAÇÃO — PROJETO AURORA 2.1

## Identidade do Projeto

Projeto para gerar documentação técnica de caixas acústicas (satélite + subwoofer + central). O código atual (Python + ezdxf + SVG) já produz PDFs, SVGs, DXFs, STEPs e STLs. O objetivo é elevar a qualidade dos desenhos para nível profissional de fabricação.

---

## Diagnóstico

### O que já funciona bem

- Geração de documentos em múltiplos formatos (SVG, PDF, DXF, STEP, STL)
- Separação clara entre modelos (`models/`), desenhos (`drawings/`) e exportadores (`exporters/`)
- Especificação centralizada (`config/master_spec.py`)
- Sistema de camadas NBR (`drawings/layers.py`)
- Planta de corte com otimização
- Vistas ortográficas, cortes, explodidas

### O que precisa melhorar

1. **Cotas insuficientes** — Desenhos têm poucas dimensões explícitas
2. **Layout amador** — Carimbo simples, sem escala gráfica, sem tolerâncias
3. **Sem identificação de peças** — BOM sem IDs, explodida sem numeração
4. **Manual de montagem básico** — Faltam passos ilustrados detalhados
5. **Sem validação** — Erros passam despercebidos até a fabricação

---

## Estratégia

**3 fases**, cada uma com entregas concretas. Nada de refactoring arquitetural — só melhorias que o usuário final vê.

---

## FASE 1 — Cotagem Completa e Layout Profissional

### 1.1 Expandir o carimbo (title block)

**Arquivo**: `drawings/title_block.py`

Expandir o `draw_title_block` e o `_svg_carimbo` para incluir:

```
┌──────────────────────────────────────────────────┐
│ PROJETO AURORA 2.1               REV: A          │
├────────────────────────────────┬─────────────────┤
│ SUB-002 — VISTAS ORTOGRAFICAS  │ ESCALA: 1:3     │
├────────────────────────────────┼─────────────────┤
│ MDF 18 mm                      │ FOLHA: 1/1      │
├────────────────────────────────┼─────────────────┤
│ TOLERÂNCIA: ±0.5 mm           │ FORMATO: A3     │
└────────────────────────────────┴─────────────────┘
```

**Onde**: tanto no SVG (`_svg_carimbo` em `exporters/svg.py`) quanto no DXF (`draw_title_block` em `drawings/title_block.py`).

### 1.2 Adicionar escala gráfica

**Arquivo**: `exporters/svg.py` e `exporters/pdf.py`

Adicionar no canto inferior esquerdo de cada prancha:

```
0     100    200    300 mm
├──────┼──────┼──────┤
```

### 1.3 Adicionar tolerância geral

Incluir texto "TOLERÂNCIA GERAL: ±0.5 mm" em todas as pranchas de fabricação (SUB-002, SUB-004, SUB-005 e equivalentes SAT).

### 1.4 Cotas no painel frontal — SUB-004 / SAT-004

**Arquivo**: `drawings/front_panel.py`

Já existem leaders e cotas, mas falta garantir que **todas** as informações abaixo estejam presentes:

**Subwoofer (SUB-004):**
- [x] Largura externa (620 mm)
- [x] Altura externa (420 mm)
- [x] Distância CC entre drivers (310 mm)
- [x] Posição X do centro de cada driver (155 mm da borda)
- [x] Posição Y do centro (210 mm do topo, 210 mm da base)
- [x] Diâmetro do furo passante (Ø235)
- [x] Diâmetro e profundidade do rebaixo (Ø250 × 7 mm)
- [x] PCD (210 mm, 8× M5)
- [ ] Número total de parafusos na frente (8× M5)
- [ ] Nota: "Usinar após colagem das 2 camadas de 18 mm"
- [ ] Nota: "Chanfro 45° em todos os furos passantes"

**Satélite (SAT-004):**
- [x] Largura, altura
- [x] CC woofer-tweeter
- [x] Posição Y de cada driver
- [ ] Diâmetro do woofer (Ø146) e tweeter (Ø74)
- [ ] Rebaixo com profundidade
- [ ] PCD dos parafusos

### 1.5 Cotas nas travessas — SUB-005 / SAT-005

**Arquivo**: `drawings/brace_detail.py`

- [x] Dimensões externas (274×70 mm)
- [x] Dimensões das janelas
- [x] Raio dos cantos
- [ ] Posição exata das janelas (distância do centro ou das bordas)
- [ ] Largura das nervuras entre janelas
- [ ] Marcação "2 janelas por travessa, 4 travessas no total"

### 1.6 Cotas nas vistas ortográficas — SUB-002 / SAT-002

**Arquivo**: `drawings/orthographic.py`

**Subwoofer:**
- [x] Largura, altura, profundidade
- [x] Altura do centro (Y = 210 mm)
- [x] CC drivers
- [ ] Raio dos cantos (R8)
- [ ] Espessura do MDF (18 mm) em nota

**Satélite:**
- [x] Largura, altura, profundidade
- [ ] Posição Y do tweeter (85 mm)
- [ ] Posição Y do woofer (225 mm)
- [ ] CC woofer-tweeter (140 mm)
- [ ] Raio dos cantos

### 1.7 Melhorar contraste visual

**Arquivo**: `exporters/svg.py`

Diferenciar espessuras de linha no SVG para simular camadas:
- Contorno principal: 0.7 px
- Linhas de centro: 0.25 px, tracejado
- Cotas: 0.3 px, vermelho
- Linhas ocultas (rebaixo): 0.3 px, tracejado, cinza

---

## FASE 2 — Identificação de Peças e Fabricação

### 2.1 Numerar peças com IDs

Adicionar IDs consistentes (P1, P2, ...) a todas as peças. Estes IDs aparecem em:

**BOM** (`exporters/bom.py`):
```
ID   Peça               Material   Esp   Larg  Alt   Qtd
P1   Topo               MDF Ultra  18    620   420   1
P2   Fundo              MDF Ultra  18    620   420   1
P3   Lateral esq.       MDF Ultra  18    340   420   1
P4   Lateral dir.       MDF Ultra  18    340   420   1
P5   Frente (externa)   MDF Ultra  18    620   420   1
P6   Frente (interna)   MDF Ultra  18    620   420   1
P7   Travessa sup. 1    MDF Ultra  18    274    70   1
P8   Travessa sup. 2    MDF Ultra  18    274    70   1
P9   Travessa inf. 1    MDF Ultra  18    274    70   1
P10  Travessa inf. 2    MDF Ultra  18    274    70   1
P11  Divisória central  MDF Ultra  36    304   340   1
```

**Planta de corte** (`cut_plan/`):
Cada retângulo na planta exibe: `P1 — 620×420` e o ID.

**Vista explodida** (`drawings/exploded.py`):
Balões numerados (P1, P2...) apontando para cada peça.

### 2.2 BOM profissional

Expandir `exporters/bom.py` para gerar:

**Tabela principal:**
```
┌──────┬────────────────┬──────────┬─────┬───────┬───────┬─────┐
│ ID   │ Peça           │ Material │ Esp │ Larg  │ Alt   │ Qtd │
├──────┼────────────────┼──────────┼─────┼───────┼───────┼─────┤
│ P1   │ Topo           │ MDF      │ 18  │ 620   │ 420   │ 1   │
│ P2   │ Fundo          │ MDF      │ 18  │ 620   │ 420   │ 1   │
...
├──────┼────────────────┼──────────┼─────┼───────┼───────┼─────┤
│      │ TOTAL          │          │     │       │       │ 11  │
└──────┴────────────────┴──────────┴─────┴───────┴───────┴─────┘
```

**Tabela de ferragens:**
```
┌───────────────────────┬──────┐
│ Item                 │ Qtd  │
├───────────────────────┼──────┤
│ Parafuso M5 × 30 mm  │ 8    │
│ Parafuso M4 × 25 mm  │ 4    │
│ Borne de dois pares  │ 2    │
└───────────────────────┴──────┘
```

**Tabela de componentes acústicos:**
```
┌──────────────┬────────┬────────┬───────┬──────┐
│ Modelo       │ Tipo   │ Qtd    │ Ø     │ Imp  │
├──────────────┼────────┼────────┼───────┼──────┤
│ DCS255-4     │ Sub    │ 2      │ 10"   │ 4 Ω  │
│ DC160-8      │ Woofer │ 2      │ 6.5"  │ 8 Ω  │
│ Tweeter 1"   │ Tweeter│ 2      │ 1"    │ 8 Ω  │
└──────────────┴────────┴────────┴───────┴──────┘
```

### 2.3 Planta de corte melhorada

**Arquivo**: `cut_plan/optimizer.py` e `exporters/pdf.py`

Cada peça na planta deve mostrar:
- ID (P1, P2, ...)
- Dimensões (620×420)
- Destaque visual para a peça ativa

Cabeçalho:
```
APROVEITAMENTO: 87.7%
CHAPAS: 1 (2800×2070 mm)
SOBRA: 150×40 mm
```

### 2.4 Manual de montagem expandido

**Arquivo**: `drawings/assembly_manual.py`

Estruturar o manual em passos numerados:

**Passo 1 — Montagem do corpo**
- Colar lateral esquerda + lateral direita + fundo + divisória
- "Cola PVA nas bordas. Grampos a cada 150 mm. Aguardar 24h."

**Passo 2 — Travessas**  
- Colar travessas superior e inferior nas posições marcadas
- "Distância: 95 mm do topo (1/3 da altura interna)"
- "Parafusos 4×40 mm + cola"

**Passo 3 — Frente dupla**
- Colar as 2 camadas de 18 mm
- "Usinar após 24h de cura"

**Passo 4 — Usinagem da frente**
- Furos passantes, rebaixos, furos de parafusos
- "Tolerância: ±0.3 mm. Ver cotas no SUB-004."

**Passo 5 — Acabamento e elétrica**
- Lixar cantos, aplicar PU Preto Acetinado
- Instalar bornes, soldar cabos

**Passo 6 — Montagem final**
- Instalar manta acústica
- Parafusar drivers
- Fechar com a frente

Cada passo ocupa 1 página com desenho ilustrativo + texto de instrução.

---

## FASE 3 — Validação Automática

### 3.1 Módulo de validação

**Novo arquivo**: `core/validation.py`

```python
def validate_all(cabinet) -> ValidationReport:
    ...
```

### 3.2 Verificações

**Volume:**
- Compara volume calculado vs. volume esperado
- Erro se diferença > 10%, aviso se > 5%

**Colisões:**
- Brace x ímã do woofer
- Woofer x parede traseira (profundidade do ímã)
- Duto x parede interna
- Parafusos x borda do painel (distância mínima 8 mm)

**Espessuras:**
- Todas as paredes ≥ 12 mm
- Todas as nervuras ≥ 15 mm

**Distâncias:**
- Centro do driver até borda lateral ≥ 30 mm
- Centro do driver até brace ≥ 20 mm

### 3.3 Relatório de saída

```
═══ VALIDAÇÃO — SUBWOOFER DUAL 10 ═══
✓ Volume: 30.09 L (≈ 30.0 L, +0.3%)
✓ Colisões: nenhuma
✓ Espessuras: OK
✓ Distâncias: OK
═ STATUS: APROVADO ══
```

### 3.4 Integração

Adicionar `--validate` ao CLI:

```
python aurora.py sub --validate
```

Executar validação automaticamente como parte de `aurora.py all`.

---

## Resumo de Arquivos

### Modificar
| Arquivo | O que fazer |
|---------|------------|
| `drawings/title_block.py` | Expandir carimbo com mais campos |
| `drawings/orthographic.py` | Adicionar cotas faltantes |
| `drawings/front_panel.py` | Garantir todas as cotas de fabricação |
| `drawings/brace_detail.py` | Adicionar posição das janelas |
| `drawings/exploded.py` | Adicionar balões numerados |
| `drawings/assembly_manual.py` | Expandir com passos ilustrados |
| `exporters/svg.py` | Escala gráfica, melhorar carimbo SVG |
| `exporters/bom.py` | BOM com IDs, ferragens, drivers |
| `exporters/pdf.py` | Carimbo expandido, escala gráfica |
| `cut_plan/optimizer.py` | Mostrar IDs e dimensões na planta |
| `aurora.py` | Flag --validate |

### Criar
| Arquivo | O que faz |
|---------|-----------|
| `core/validation.py` | Validações automáticas |

### Não mexer
| Arquivo | Motivo |
|---------|--------|
| `config/master_spec.py` | Fonte de dados, está correta |
| `models/satellite.py`, `subwoofer.py`, `center.py` | Modelos 3D, intactos |
| `core/cad.py` | STEP/STL, funcionando |
| `acoustic/` | Cálculos acústicos |
| `drawings/engine.py` | DXF context, funcional |
| `drawings/layers.py` | Camadas NBR, corretas |

---

## Ordem de Execução

```
FASE 1 (Cotas + Layout)
  ├── 1.1 Carimbo expandido (title_block.py, svg.py)
  ├── 1.2 Escala gráfica (svg.py, pdf.py)
  ├── 1.3 Tolerância geral (todas as pranchas)
  ├── 1.4 Cotas front_panel.py
  ├── 1.5 Cotas brace_detail.py
  ├── 1.6 Cotas orthographic.py
  └── 1.7 Contraste visual (svg.py)

FASE 2 (Identificação + Fabricação)
  ├── 2.1 IDs nas peças (bom.py, exploded.py, cut_plan)
  ├── 2.2 BOM tabelas (bom.py)
  ├── 2.3 Planta de corte (optimizer.py)
  └── 2.4 Manual montagem (assembly_manual.py)

FASE 3 (Validação)
  ├── 3.1 core/validation.py
  ├── 3.2 Verificações
  └── 3.3 Flag --validate
```

**Testar com `python aurora.py all` ao final de cada arquivo modificado.**
