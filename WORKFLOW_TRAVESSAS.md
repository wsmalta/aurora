# Workflow — Parametrização de Travessas (Aurora 2.1)

## Objetivo
Permitir a configuração avançada do tipo, orientação e quantidade de travessas (braces) em **todos os módulos** do sistema (Satélites, Subwoofer, Canal Central e Atmos), suportando:
1. **Horizontal** (padrão atual: paralelas ao topo/base)
2. **Vertical** (paralelas às laterais)
3. **Window Brace** (paralelas ao plano frontal, com janelas de alívio)
4. **Sem travessa** (para módulos compactos como Atmos ou gabinetes menores)

---

## Fases de Implementação

### Fase 1 — Configuração e Pydantic Specs (`config/master_spec.py` e `config/profile.py`)
- [ ] Adicionar campos de travessa em `SatelliteSpec`, `SubwooferSpec`, `CenterSpec` e `AtmosSpec`:
  - `brace_type`: `str` ("horizontal", "vertical", "window", "none")
  - `brace_quantity`: `int` (quantidade)
- [ ] Atualizar builders no `profile.py` para ler o modo avançado de travessa por gabinete.

### Fase 2 — Modelagem 3D Paramétrica (`core/cad.py`)
- [ ] Implementar motores geométricos em CadQuery para horizontal, vertical e window brace em Satélites, Central e Subwoofer.
- [ ] Refatorar funções `build_*_3d()` para selecionar o método correto com base em `spec.brace_type`.

### Fase 3 — Lista de Peças e BOM (`models/`)
- [ ] Atualizar `build_panels()` em satélite, subwoofer e central para calcular dimensões e quantidades conforme o tipo de travessa escolhido.

### Fase 4 — Desenhos Técnicos e Pranchas (`drawings/brace_detail.py`, `sections.py`)
- [ ] Atualizar os detalhamentos estruturais (`SAT-005`, `SUB-005`, `CEN-005`, etc.) e cortes para refletir a geometria configurada.

### Fase 5 — Interface Gráfica / GUI (`gui.py`)
- [ ] Expandir os Parâmetros Técnicos Avançados na tela de edição de perfil (`/profile_edit`) para permitir configurar tipo e quantidade de travessas individualmente para cada tipo de caixa.

### Fase 6 — Testes e Validação (`tests/`)
- [ ] Criar testes unitários para validar a geração 3D e BOM de travessas customizadas em todos os módulos.
