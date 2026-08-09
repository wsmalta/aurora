# Projeto Aurora 2.1 / AuroraCAD

## Identidade
Sistema Hi-Fi 2.1 Passivo (2 satélites + 1 subwoofer dual 10" + 1 canal central).
O código gera documentação técnica profissional (SVG, PDF, DXF, STEP, STL) para fabricação de caixas acústicas.

## Stack
- Python 3.11+
- NiceGUI (web GUI, localhost:8080)
- ezdxf (exportação DXF)
- CadQuery (modelos STEP/STL)
- rectpack (otimização de corte)
- matplotlib (PDFs, gráficos acústicos)

## Estrutura do Código (`AuroraCAD/`)
```
aurora.py              — CLI principal (comandos: all, sat, sub, gen, mem, info, config)
gui.py                 — Interface web NiceGUI (1917 linhas)
config/
  master_spec.py       — Especificações técnicas (Pydantic)
  profile.py           — Sistema de perfis (ProjectProfile, salvar/carregar JSON)
  profiles/            — Perfis salvos em JSON
models/
  satellite.py         — Modelo do satélite S-165
  subwoofer.py         — Modelo do subwoofer dual 10"
  center.py            — Modelo do canal central
drawings/
  config.py            — Estilos de desenho (CutPlanStyle, OrthoStyle, etc.)
  orthographic.py      — Vistas ortográficas
  sections.py          — Cortes A-A, B-B e C-C
  exploded.py          — Vista explodida
  front_panel.py       — Painel frontal (usinagem)
  brace_detail.py      — Travessa estrutural
  assembly_manual.py   — Manual de montagem
  title_block.py       — Carimbo
  layers.py            — Camadas NBR/ISO
  engine.py            — Motor DXF (DrawingSheet, Viewport)
exporters/
  svg.py               — Exportação SVG
  pdf.py               — Exportação PDF
  dxf.py               — Exportação DXF
  bom.py               — Lista de peças (BOM)
cut_plan/
  optimizer.py         — Otimização de corte (rectpack)
acoustic/
  calculator.py        — Cálculos acústicos (Thiele-Small, Qtc, Fc, F3)
  driver_db.py         — Banco de dados de drivers
core/
  cad.py               — Modelo 3D CadQuery
  material.py          — Materiais (MDF)
  validation.py        — Validações automáticas
```

## Documentação — Carregamento e Referência

### Auto-carregadas (sempre no contexto da sessão)
- `AGENTS.md` — este arquivo (regras, stack, estrutura)
- `ESPECIFICACOES_PROJETO_AURORA.md` — especificação técnica completa
- `PROGRESSO.md` — status atual (compacto: Status Geral + fases + resumo de sessões)

### Sob demanda (leia APENAS quando necessário)
- `SESSIONS/HISTORICO.md` — registro completo e cronológico de todas as operações (~240 KB)
- `SESSIONS/PROGRESSO_OBSERVACOES_ARQUIVO.md` — observações detalhadas antigas do PROGRESSO (sessões 001–099)
- `WORKFLOW_IMPLEMENTACAO.md` — plano de fases do projeto (objetivos/fases 0–7)
- `RELATORIO_IMPLEMENTACAO.md` — relatório de implementação (diagnóstico + fases 1–3)
- `PLANO_GOAL_DESIGN_LOOP.md` — plano do Goal-Driven Design Loop
- `PLANO_AVALIACAO_ACUSTICA.md` — plano do Motor Acústico
- `archive/` — backups não-versionados (originais de PROGRESSO.md e HISTORICO.md)

## Regras Obrigatórias — Siga SEMPRE

### 1. Antes de qualquer implementação
- Leia `PROGRESSO.md` para saber o status atual
- Leia `SESSIONS/HISTORICO.md` (ou o resumo em PROGRESSO) para saber o que foi feito na última sessão
- Crie tarefas no `todowrite` com os passos necessários

### 2. Depois de cada alteração no código
- ATUALIZE `PROGRESSO.md` — marque o que foi feito, adicione observações
- ATUALIZE `SESSIONS/HISTORICO.md` — registre a operação com data, hora, descrição e arquivos alterados
- Se a alteração mudar especificações (dimensões, drivers, materiais, comportamento), ATUALIZE `ESPECIFICACOES_PROJETO_AURORA.md`

### 3. No início de cada sessão
- Leia `PROGRESSO.md` para contexto
- Leia `SESSIONS/HISTORICO.md` para continuar de onde parou
- Use `todowrite` para planejar os passos da sessão

### 4. No fim de cada sessão
- Finalize o `todowrite` (complete/cancele tarefas pendentes)
- Atualize `SESSIONS/HISTORICO.md` com resumo da sessão
- Atualize `PROGRESSO.md` se necessário

## Convenções de Código
- Dataclasses para dados de configuração, Pydantic para specs técnicas
- Coordenadas em mm, tudo paramétrico via `ProjectProfile`
- Perfis salvos como JSON em `config/profiles/`
- Estilos de desenho em `drawings/config.py`
- Comentários só quando a lógica não for óbvia
- Prefira funções puras sem efeitos colaterais
- Use type hints em todas as funções
