# Workflow de Implementação — Projeto Aurora 2.1

## Como usar este workflow

Cada fase contém tarefas executáveis por agentes de IA. Tarefas com `[AGENTE]` podem ser delegadas paralelamente. Tarefas com `[MANUAL]` exigem decisão ou verificação humana.

---

## Fase 0 — Preparação do Ambiente

```mermaid
flowchart LR
    A[Clonar repo] --> B[Criar venv]
    B --> C[Instalar dependências]
    C --> D[Rodar aurora.py info]
    D --> E{Output OK?}
    E -->|Sim| F[Iniciar Fase 1]
    E -->|Não| G[Debug]
```

### Tarefas

- [ ] `[MANUAL]` Revisar `ESPECIFICACOES_PROJETO_AURORA.md` e confirmar que todas as dimensões estão corretas
- [ ] `[AGENTE]` Rodar `python aurora.py all` e inspecionar cada arquivo gerado em `output/`
- [ ] `[MANUAL]` Decidir: manter Python puro OU usar CadQuery como dependência obrigatória

---

## Fase 1 — Núcleo 3D Paramétrico (a base de tudo)

**Objetivo:** Todo painel, todo furo, todo chanfro vem de um modelo CadQuery. Nada é calculado manualmente.

### Estrutura final desejada:

```
core/
  cad.py                # Modelo 3D paramétrico (CadQuery)
  cabinet.py            # Classe abstrata (já existe)
  panel_export.py       # Extrai dimensões de cada painel do assembly 3D
  material.py           # OK, manter
  spec.py               # Pydantic specs expandidas
```

### Tarefas

1. `[AGENTE]` **Criar `core/cad.py`** — Modelo 3D do gabinete satélite
   - Caixa externa: `box(depth, width, height)`
   - Subtrair interior (respeitando espessuras)
   - Subtrair furos dos transdutores (cilindros)
   - Adicionar chanfros traseiros
   - Adicionar travessa com janelas ovais
   - **Validação:** volume interno calculado pelo CadQuery deve ser ≈12.88 L (±0.1 L)

2. `[AGENTE]` **Criar `core/panel_export.py`**
   - Extrair de cada face do assembly: dimensões, furos, rebaixos
   - Retornar lista de `Panel` (formato compatível com o `bom.py` existente)
   - **Validação:** BOM gerada a partir do modelo 3D deve ser igual ou mais precisa que a atual

3. `[AGENTE]` **Refatorar `models/satellite.py` e `models/subwoofer.py`**
   - `build_panels()` agora chama `core/cad.py` + `core/panel_export.py`
   - Remover `Panel(... width=..., height=..., thickness=...)` hardcoded
   - **Validação:** `python aurora.py info` produz mesmos números

### Critério de aceite da Fase 1

```python
# Teste de consistência
cab = SatelliteCabinet()
assembly = cab.build_3d()
assert abs(cab.internal_volume_liters - 12.88) < 0.2
bom = generate_bom(cab)
assert all(p.quantity > 0 for p in bom)
# A soma dos painéis deve envolver a caixa completamente
assert abs(sum(p.area_m2 * p.quantity for p in bom) - 0.58) < 0.05
```

---

## Fase 2 — Motor de Desenho Técnico Profissional

**Objetivo:** Substituir `OrthoView`/`SectionView`/`ExplodedView` manuais por um sistema baseado em `ezdxf` com layers ISO, depois renderizar para SVG/PDF.

### Estrutura:

```
drawings/
  engine.py             # DrawingSheet, Viewport, TitleBlock
  layers.py             # Padrão ISO 128 de layers
  orthographic.py       # Refatorar para usar engine
  sections.py           # Refatorar para usar engine
  exploded.py           # Refatorar para usar engine
  dimensioning.py       # Expandir
```

### Tarefas

1. `[AGENTE]` **Criar `drawings/engine.py`**
   ```python
   class DrawingSheet:
       size: str = "A3"         # 420x297 mm
       orientation: str = "landscape"
       layers: LayerManager     # ISO 128
       title_block: TitleBlock  # Carimbo
       viewports: list[Viewport]
       
       def add_view(self, view, scale=0.2, position=(0,0)):
           ...
       
       def to_dxf(self, path: str):
           ...
       
       def to_svg(self, path: str):
           # Renderizar via ezdxf.addons.drawing
           ...
       
       def to_pdf(self, path: str):
           # Renderizar via ezdxf.addons.drawing + matplotlib
           ...
   ```

2. `[AGENTE]` **Criar `drawings/layers.py`**
   ```python
   LAYERS = {
       "0-CONTORNO": {"color": 7, "linetype": "Continuous", "lw": 0.50},
       "1-COTA":     {"color": 3, "linetype": "Continuous", "lw": 0.18},
       "2-HACHURA":  {"color": 5, "linetype": "Continuous", "lw": 0.13},
       "3-EIXO":     {"color": 1, "linetype": "CENTER2",    "lw": 0.18},
       "4-OCULTA":   {"color": 6, "linetype": "DASHED2",    "lw": 0.25},
       "5-CARIMBO":  {"color": 7, "linetype": "Continuous", "lw": 0.35},
       "6-TEXTO":    {"color": 7, "linetype": "Continuous", "lw": 0.00},
   }
   ```

3. `[AGENTE]` **Refatorar `drawings/orthographic.py`**
   - Em vez de construir `OrthoView` com `DrawingElement`, construir no `DrawingSheet`
   - As vistas frontal/topo/lateral viram `Viewport` no sheet
   - Adicionar linhas de cota automáticas

4. `[AGENTE]` **Refatorar `drawings/sections.py`**
   - Usar hachura DXF real (entidade `HATCH` do ezdxf) em vez de pattern SVG
   - Cortes A-A e B-B como viewports no sheet

5. `[AGENTE]` **Adicionar `TitleBlock` ao `engine.py`**
   ```python
   class TitleBlock:
       fields = {
           "projeto": "AURORA 2.1",
           "prancha": "",       # Ex: "SAT-002"
           "revisao": "A",
           "escala": "",        # Ex: "1:5"
           "data": "2026",
           "formato": "A3",
           "unidade": "mm",
           "desenho": "Walter",
           "revisado": "IA GPT",
       }
       position = (A3_W - 130*mm, MARGIN, 130*mm, 55*mm)  # canto inferior direito
   ```

### Critério de aceite da Fase 2

```python
sheet = DrawingSheet("A3")
sheet.add_title_block("SAT-002", "1:5")
front_view = generate_satellite_front_view(cab)
sheet.add_viewport(front_view, scale=0.2, position=(10, 50))
sheet.to_dxf("output/satelites/SAT-002.dxf")
sheet.to_svg("output/satelites/SAT-002.svg")
sheet.to_pdf("output/satelites/SAT-002.pdf")
# Inspecionar visualmente os 3 formatos
```

---

## Fase 3 — Pranchas Faltantes

**Objetivo:** Implementar todas as 19 pranchas do projeto.

### Organização por agentes paralelos:

| Agente | Pranchas | Estimativa |
|--------|----------|:----------:|
| Agente A | SAT-001 (Capa), SUB-001 (Capa sub) | 1h |
| Agente B | SAT-004 (Painel frontal), SUB-004 (Painel frontal sub) | 2h |
| Agente C | SAT-005 (Travamento), SUB-005 (Travamento sub) | 2h |
| Agente D | SAT-008 (Plano de corte), SUB-006 (Plano de corte sub - renomear) | 3h |
| Agente E | SAT-009 (Manual de montagem) | 2h |
| Agente F | MEM-001 a MEM-005 (Memorial completo) | 2h |

### Template para cada prancha:

```python
# Cada prancha segue este padrão:
class Prancha:
    code: str           # "SAT-004"
    title: str          # "PAINEL FRONTAL"
    scale: str          # "1:2"
    
    def generate(self, sheet: DrawingSheet) -> DrawingSheet:
        # 1. Configurar carimbo
        sheet.set_title_block(self.code, self.scale)
        # 2. Adicionar vista(s)
        # 3. Adicionar cotas
        # 4. Adicionar notas técnicas
        # 5. Adicionar tabelas (se houver)
        return sheet
```

### Observações importantes:

- **SAT-004** é a prancha mais importante — detalha usinagem da frente: rebaixos, furos, chanfros, raios. Precisa de escala 1:2 ou 1:1
- **SAT-008** requer algoritmo de nesting (pode usar biblioteca `rectpack` ou `nest2d`)
- **MEM-001** deve incluir a ficha T/S com Qtc calculado, Fc, curva de resposta estimada

---

## Fase 4 — Validação Acústica

**Objetivo:** Substituir "≈26 litros por câmara" por números calculados e validados.

### Tarefas

1. `[AGENTE]` **Criar `acoustic/calculator.py`**
   ```python
   @dataclass
   class ThieleSmall:
       fs: float       # Hz
       vas: float      # litros
       qts: float
       xmax: float     # mm
       sd: float       # cm² (área do cone)
       re: float       # Ω
       pe: float       # W RMS
   
   class SealedBox:
       def __init__(self, ts: ThieleSmall, vb: float):
           self.alpha = ts.vas / vb
           self.qtc = ts.qts * math.sqrt(1 + self.alpha)
           self.fc = ts.fs * math.sqrt(1 + self.alpha)
           self.f3 = self.fc * math.sqrt(1 / self.qtc**2 - 2 + 
                      math.sqrt((1/self.qtc**2 - 2)**2 + 4)) / 2
           self.spl_curve = self._calc_spl_curve()
       
       def validate(self) -> Report:
           """Relatório de validação com warnings."""
       
       def plot_frequency_response(self, path: str):
           """Gera PNG da curva de resposta."""
   ```

2. `[AGENTE]` **Validar subwoofer**
   - Com Vas=86L, Qts=0.45, Vb=26L → Qtc ≈ 0.75, Fc ≈ 45 Hz, F3 ≈ 40 Hz
   - Verificar se a extensão de graves é adequada para home theater
   - Gerar relatório para MEM-001

3. `[AGENTE]` **Validar satélite**
   - Com Vas≈12L (típico 6.5"), Qts≈0.55, Vb≈13L → Qtc ≈ 0.80
   - Verificar integração com subwoofer em 80 Hz
   - Gerar relatório

---

## Fase 5 — Plano de Corte (Nesting)

**Objetivo:** Gerar o diagrama de corte otimizado (SAT-008) que maximize o aproveitamento da chapa.

### Algoritmo:

```python
def optimize_cut_plan(panels: list[Panel], sheet_size: tuple) -> CutPlan:
    """
    1. Ordenar peças por área (decrescente)
    2. Posicionar usando guilhotina ou máxima área restante
    3. Para cada peça, testar rotação (0° ou 90°)
    4. Desenhar o plano de corte em DXF + SVG
    5. Calcular % de aproveitamento
    """
```

### Tarefas

1. `[AGENTE]` **Implementar `cut_plan/optimizer.py`**
   - Usar `rectpack` (lib leve) ou implementar algoritmo "maxrects"
   - Suportar rotação de peças
   - Gerar saída em DXF com layers: `CORTE-PECA`, `CORTE-SOBRA`, `TEXTO`

2. `[AGENTE]` **Gerar SAT-008 e SUB-plano de corte**
   - Para uma chapa 2750×1850, posicionar todas as peças dos satélites
   - Idem para o subwoofer (em chapa separada ou combinada)

3. `[AGENTE]` **Criar report de aproveitamento**
   - Tabela com: peça, área, posição X, posição Y, rotação
   - % de aproveitamento total
   - Sobras aproveitáveis

---

## Fase 6 — Testes, CI e Qualidade

**Objetivo:** Garantir que o projeto não regrida.

### Tarefas

1. `[AGENTE]` **Criar `tests/`**

```
tests/
  test_spec_consistency.py   # Dimensões dos painéis encaixam?
  test_acoustic.py           # Qtc/Fc dentro do esperado?
  test_bom.py                # BOM tem todas as peças?
  test_cut_plan.py           # Plano de corte cobre todas as peças?
  test_regression.py         # Outputs mudaram? (snapshot testing)
```

2. `[AGENTE]` **Configurar GitHub Actions (`.github/workflows/test.yml`)**
   ```yaml
   on: [push, pull_request]
   jobs:
     test:
       runs-on: ubuntu-latest
       steps:
         - uses: actions/checkout@v4
         - uses: actions/setup-python@v5
         - run: pip install -r requirements.txt
         - run: pytest tests/ -v
         - run: python aurora.py all
         # Snapshot: comparar SVGs gerados com baseline
   ```

3. `[AGENTE]` **Criar `tests/test_regression.py`**
   ```python
   # Snapshot testing: comparar hashes dos SVGs gerados
   def test_svg_outputs_match():
       from aurora import generate_satellite_docs
       generate_satellite_docs()
       for svg_path in OUTPUT.glob("**/*.svg"):
           with open(svg_path) as f:
               content = f.read()
           snapshot = get_snapshot(svg_path)
           if snapshot:
               assert content == snapshot
           else:
               save_snapshot(svg_path, content)
   ```

---

## Fase 7 — Pipeline de Agentes OpenCode

**Objetivo:** Configurar opencode agents especialistas que mantêm o projeto.

### `AGENTS.md`

```yaml
# .opencode/agents.yaml
agents:
  - name: engenheiro-acustico
    role: Valida parâmetros T/S e gera relatórios acústicos
    tools: [python, web-fetch]
    prompt: |
      Você é um engenheiro acústico especializado em caixas seladas.
      Valide os parâmetros Thiele-Small e calcule Qtc, Fc, F3.
      Se algo estiver fora da faixa ideal (Qtc 0.6-0.9), sugira correções.
  
  - name: projetista-mecanico
    role: Verifica consistência dimensional do gabinete
    tools: [python, glob, grep, read]
    prompt: |
      Você é um projetista mecânico. Verifique se todas as peças 
      do BOM se encaixam corretamente. Calcule sobreposições, 
      folgas e interferências.
  
  - name: documentador-tecnico
    role: Gera e revisa a documentação técnica
    tools: [python, write, edit, read]
    prompt: |
      Você é um documentador técnico. Gere pranchas no padrão 
      A3 com carimbo, layers ISO, e cotas normalizadas.
```

### Comandos do dia a dia:

```bash
# Gerar tudo
opencode "execute todo o pipeline aurora.yaml"

# Validar apenas uma prancha
opencode "gere a prancha SAT-004 (painel frontal) em PDF"

# Verificar consistência
opencode "engenheiro-acustico, valide o subwoofer com Vb=26L"

# Revisar e corrigir
opencode "projetista-mecanico, verifique se o fundo do satélite está correto"

# Atualizar plano de corte
opencode "otimize o plano de corte para 1 sistema completo 2.1"
```

---

## Mapa de Dependências Entre Fases

```mermaid
graph TD
    F0[Fase 0: Setup] --> F1[Fase 1: Núcleo 3D]
    F1 --> F2[Fase 2: Motor de Desenho]
    F2 --> F3A[F3: Pranchas Agente A]
    F2 --> F3B[F3: Pranchas Agente B]
    F2 --> F3C[F3: Pranchas Agente C]
    F2 --> F3D[F3: Pranchas Agente D]
    F2 --> F3E[F3: Pranchas Agente E]
    F2 --> F3F[F3: Pranchas Agente F]
    F1 --> F4[Fase 4: Acústica]
    F1 --> F5[Fase 5: Plano de Corte]
    F3A --> F6[Fase 6: Testes]
    F3B --> F6
    F3C --> F6
    F3D --> F6
    F3E --> F6
    F3F --> F6
    F4 --> F6
    F5 --> F6
    F6 --> F7[Fase 7: Agentes OpenCode]
```

---

## Estimativa de Esforço

| Fase | Descrição | Agentes paralelos | Tempo homem | Tempo real |
|:----:|-----------|:-----------------:|:-----------:|:----------:|
| 0 | Setup | 0 | 30 min | 30 min |
| 1 | Núcleo 3D | 3 | 8h | 3h |
| 2 | Motor de desenho | 5 | 12h | 4h |
| 3 | Pranchas faltantes | 6 | 12h | 2h |
| 4 | Acústica | 2 | 6h | 3h |
| 5 | Plano de corte | 2 | 4h | 2h |
| 6 | Testes e CI | 3 | 6h | 2h |
| 7 | Agentes OpenCode | 1 | 2h | 2h |
| **Total** | | | **~50h** | **~18h** |

Com 6 agentes trabalhando em paralelo, o projeto pode ser implementado em aproximadamente **18 horas de trabalho**, distribuídas em cerca de **3 dias**.

---

## Como Executar o Workflow

```bash
# 1. Criar estrutura de diretórios
mkdir -p acoustic cut_plan tests .opencode

# 2. Executar Fase 1
opencode "implemente core/cad.py com o modelo 3D do satélite em CadQuery"

# 3. Após Fase 1 OK, executar Fase 2
opencode "implemente drawings/engine.py com DrawingSheet e TitleBlock"

# 4. Fase 3 em paralelo (6 agentes)
opencode "gere SAT-001 (capa) e SUB-001 (capa sub)"
opencode "gere SAT-004 (painel frontal satélite)"
opencode "gere SAT-005 (travamento estrutural satélite)"
opencode "gere SAT-008 (plano de corte)"
opencode "gere SAT-009 (manual de montagem)"
opencode "gere MEM-001 a MEM-005"

# 5. Fase 4
opencode "crie acoustic/calculator.py e valide os dois módulos"

# 6. Fase 5
opencode "implemente cut_plan/optimizer.py e gere planos de corte"

# 7. Fase 6
opencode "crie testes unitários e configure GitHub Actions"

# 8. Fase 7
opencode "configure .opencode/agents.yaml com agentes especialistas"
```

> **Nota:** Substitua `opencode` pelos comandos apropriados da sua ferramenta de IA.
