# AuroraCAD — Workflow de Desenvolvimento

> Documento vivo para continuidade entre sessões.  
> Atualize este arquivo ao concluir ou iniciar cada item.

**Projeto:** Aurora 2.1 — Sistema Hi-Fi 2.1 passivo  
**Versão:** 0.4.0  
**Última atualização:** 2026-07-23  
**Git:** commit `00650ee` — 48 arquivos, 64 testes

---

## Status geral

| Indicador | Valor |
|-----------|-------|
| Testes | `pytest tests/ -v` |
| Pipeline completo | `python aurora.py all` |
| Progresso estimado | ~99% → maduro |

---

## Checklist — Infraestrutura

| # | Item | Status | Notas |
|---|------|--------|-------|
| I1 | `.gitignore` (venv, output, cache, .bak) | ✅ concluído | |
| I2 | `README.md` com instalação e comandos CLI | ✅ concluído | |
| I3 | `WORKFLOW.md` (este arquivo) | ✅ concluído | |
| I4 | Remover arquivos `.bak.*` do repositório | ✅ concluído | 12 backups removidos |
| I5 | Alinhar `requirements.txt` e `pyproject.toml` | ✅ concluído | Dev deps em `[project.optional-dependencies]` |
| I6 | Formatação Black (21 arquivos) | ✅ concluído | Config em `pyproject.toml` |
| I7 | CI (GitHub Actions) | ✅ concluído | `.github/workflows/ci.yml` |

---

## Checklist — Correções técnicas

| # | Item | Status | Notas |
|---|------|--------|-------|
| C1 | Encoding `2×` em `core/cad.py` | ✅ concluído | Mojibake corrigido (`2x`) |
| C2 | Nomenclatura SAT-001 / SUB-001 (conflito capa vs relatório) | ✅ concluído | Relatório → SAT-011 / SUB-011 |
| C3 | `show_info()` não engolir exceções silenciosamente | ✅ concluído | `aurora.py` limpo; `engine.py::save_svg` agora faz log |
| C4 | Nome driver DCS255-4 consistente | ✅ concluído | `acoustic/calculator.py` OK |
| C5 | Modelo 3D subwoofer com divisória central | ✅ concluído | Volume 3D ≈ fórmula |
| C6 | Unificar definição de painéis (eliminar duplicação) | ✅ concluído | Código morto removido de `core/cad.py` |
| C7 | Furos de parafuso no modelo `Panel` (PCD real) | ✅ concluído | `screw_holes_on_pcd()` em `core/panel.py` |
| C8 | Teste `test_frequency_response_monotonic` vazio | ✅ concluído | Já tinha lógica implementada |

---

## Checklist — Funcionalidades faltantes

| # | Item | Status | Notas |
|---|------|--------|-------|
| F1 | Comando CLI `python aurora.py sistema` | ✅ concluído | Planta combinada + STEP |
| F2 | GEN-004 incluir SAT-011, SUB-011, SISTEMA-001 | 🔄 em progresso | Índice de documentos |
| F3 | Capas SAT/SUB listarem SAT-011 / SUB-011 | ✅ concluído | `drawings/covers.py` |
| F4 | Exportação PDF para GEN-001…004 | ✅ concluído | `generate_document_pdf()` |
| F5 | Exportação PDF para MEM-001…005 | ✅ concluído | `generate_document_pdf()` |
| F6 | Exportação PDF para SAT-003…010 (exceto 002, 007) | ✅ concluído | PDFs para SAT-001,003,004,005,006,009 (+SUB) |
| F7 | Exportação STEP/STL (CadQuery) | ✅ concluído | Comandos `step` e `stl` no CLI |
| F8 | Relatório técnico unificado do sistema 2.1 | ✅ concluído | `generate_system_report()` (5 págs A4) |
| F9 | Modelo canal central (`models/center.py`) | ✅ concluído | `CenterCabinet` + `CenterSpec` |
| F10 | Testes de regressão GEN/MEM | ✅ concluído | 6 novos testes (PCD, center, PDF, STEP/STL) |

---

## Comandos úteis

```powershell
cd AuroraCAD
.\venv\Scripts\Activate.ps1

# Testes
python -m pytest tests/ -v

# Gerar documentação
python aurora.py all      # tudo
python aurora.py sat      # satélites
python aurora.py sub      # subwoofer
python aurora.py gen      # GEN-001…004
python aurora.py mem      # MEM-001…005
python aurora.py sistema  # planta combinada + STEP
python aurora.py info     # resumo técnico
python aurora.py step     # exporta modelos 3D STEP
python aurora.py stl      # exporta modelos 3D STL
```

---

## Estrutura de saída (`output/`)

```
output/
├── satelites/     SAT-001…010, SAT-011 (relatório)
├── subwoofer/     SUB-001…010, SUB-011 (relatório)
├── general/       GEN-001…004
├── memorial/      MEM-001…005
├── combinado/     SISTEMA-001…006 (inclui STEP)
├── step/          Modelos 3D STEP
└── stl/           Modelos 3D STL
```

---

## Log de sessões

### Sessão 2026-07-23 (manhã) — Análise + início das correções

**Contexto:** Projeto implementado parcialmente via Antigravity; análise identificou lacunas.

**Feito nesta sessão:**
- [x] WORKFLOW.md criado
- [x] .gitignore + README
- [x] C1–C5, F1–F3 (correções prioritárias)
- [x] Testes reexecutados após mudanças

**Bloqueios / decisões:**
- Relatório técnico renomeado para **SAT-011** / **SUB-011** (SAT-001/SUB-001 reservados à capa).

### Sessão 2026-07-23 (tarde) — Continuação da implementação

**Contexto:** Sessão anterior marcou itens como "em progresso"; análise real mostrou vários já concluídos.

**Feito nesta sessão:**
- [x] WORKFLOW.md atualizado com status real (vários itens já estavam prontos)
- [x] I4 — 12 backups `.bak.*` removidos
- [x] C6 — painéis duplicados removidos de `core/cad.py` (dead code eliminado)
- [x] C7 — `screw_holes_on_pcd()` implementado em `core/panel.py`; specs atualizados com PCD
- [x] C3 — `engine.py::save_svg()` agora faz log em vez de `pass` silencioso
- [x] F7 — `export_step()` e `export_stl()` em `core/cad.py`; comandos `step`/`stl` no CLI
- [x] F9 — `models/center.py` implementado (`CenterSpec` + `CenterCabinet`, 7 painéis)
- [x] Canal central integrado no `sistema`, `info`, e pipeline `all`
- [x] 58/58 testes passando | Pipeline `all` verificado

**Feito nesta sessão:**
- [x] F4/F5 — PDF export para GEN-001…004 e MEM-001…005 via `generate_document_pdf()`
- [x] F6 — PDF export para SAT-001, 003, 004, 005, 006, 009 (e SUB equivalentes)
- [x] F8 — `generate_system_report()` relatório unificado 5 páginas A4
- [x] F10 — 6 novos testes de regressão (center, PCD, PDF gen/mem, STEP/STL, sat PDF)
- [x] I5 — Dev deps (pytest, black) em `pyproject.toml`
- [x] I6 — Config Black em `pyproject.toml`
- [x] I7 — CI workflow `.github/workflows/ci.yml`
- [x] PDF para SAT-008/SUB-008 (planta de corte) via `generate_cutplan_pdf()`
- [x] PDF para SAT-010/SUB-010 (resposta em frequência) via `generate_response_pdf()`
- [x] `git init` + commit inicial (00650ee)
- [x] Pipeline `python aurora.py all` verificado sem erros

**Feito nesta sessão:**
- [x] `black .` — 28 arquivos reformatados
- [x] C8 — `test_frequency_response_monotonic` com asserção forte
- [x] C3 — `cabinet.py` agora faz `logging.warning` em vez de `return None` silencioso
- [x] CLI migrado de `sys.argv` para `argparse` (com `--help`)
- [x] `models/__init__.py` exporta classes principais
- [x] Todos os `__init__.py` populados com `__all__` (core, config, models, exporters, drawings, acoustic, cut_plan)
- [x] `test_info_command_runs` corrigido — usa `monkeypatch` em vez de gravar no `output/` real
- [x] 64/64 testes | Pipeline `all` OK | 38 PDFs gerados | 5 commits git

**Feito nesta sessão:**
- [x] Push — 7 commits no `master` (GitHub: https://github.com/wsmalta/aurora)
- [x] Modelo 3D do Canal Central (`build_center_3d` em `core/cad.py`)
- [x] `CenterCabinet.build_3d()` agora retorna sólido CadQuery
- [x] `_build_for_export` trata `CenterSpec` corretamente
- [x] CI corrigido: branches `main` + `master`
- [x] `test_step_stl_export` testa CenterSpec STEP/STL
- [x] `test_sistema_command_runs` verifica center STEP
- [x] `test_cad_3d_model` verifica `CenterCabinet._solid_3d is not None`
- [x] 64/64 testes | `sistema` sem avisos | 3 STEPs gerados

**Próxima sessão (sugerido):**
1. Verificar CI no GitHub Actions
2. Release v0.4.0 (`git tag v0.4.0 && git push --tags`)
3. Criar GitHub Release com changelog

---

## Referência rápida — análise original

Detalhes completos da análise inicial estão no histórico do chat (2026-07-23).  
Resumo: núcleo funcional (56 testes OK, pipeline `all` OK); pendências em PDFs, modelo 3D sub, higiene do repo e consistência de nomenclatura.
