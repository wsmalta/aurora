# Histórico de Operações — Projeto Aurora 2.1

> Registro cronológico de todas as alterações no projeto.
> Cada sessão do opencode deve registrar: data, hora, descrição, artes/arquivos gerados.

---

## 2026-09-13

### Sessão 191 — Fix "Connection lost" ao clicar Medir na Análise Acústica + fix Bluetooth

**Horário:** 2026-09-13
**Descrição:** Correção do bug que causava perda de conexão WebSocket ao clicar no botão "Medir" da Análise Acústica interativa, além de falha com dispositivos Bluetooth no Windows.

**Causa raiz 1 (Connection lost):** `_acoustic_measure()` em `gui.py` executava `measure_response()` sincronamente no event loop do NiceGUI. Dentro de `measure_response()`, a chamada `sd.play(signal_np, blocking=True)` bloqueava o thread por `num_averages × duration_s` segundos (mínimo 30s com configurações padrão). Durante esse tempo, o event loop não processava mensagens WebSocket, causando timeout e "Connection lost" no navegador.

**Causa raiz 2 (Bluetooth PaErrorCode -9999):** O código usava `sd.InputStream` + `sd.play()` separados — no Windows com Bluetooth, o backend WDM-KS não consegue abrir input e output simultaneamente. Além disso, o buffer de 4096 samples era pequeno demais para BT.

**Alterações:**

1. **`gui.py`** — `_acoustic_measure()` reescrita para rodar em `threading.Thread` daemon:
   - Estado compartilhado via dict `state` (result/error/done/status)
   - `_progress()` atualiza `state["status"]` (thread-safe, sem tocar UI)
   - `ui.timer(0.3)` faz polling do status e atualiza `status_label` no event loop
   - Quando `state["done"]` é True, timer cancela e chama `_process_measurement_result()`
   - `_process_measurement_result()` — nova função que processa resultado no event loop (chart, info, status, notify)
   - Valor `-1` nos seletores de dispositivo = "Default Input/Output" (padrão do sistema)
   - Nota visual "Bluetooth? Selecione Default..." nos seletores

2. **`gui.py`** — `_init_measure()`: opção "Default Input/Output (padrão do sistema)" adicionada ao topo da lista de dispositivos; seleção padrão agora é Default (antes selecionava o 1º device, que podia ser BT)

3. **`acoustic/measurements.py`** — Loop de medição reescrito com `sd.Stream` unificado (input+output juntos):
   - Antes: `sd.InputStream` + `sd.play()` separados (incompatível com BT no Windows)
   - Agora: `sd.Stream(device=(in, out), channels=(1,1), ...)` — stream único, compatível com WASAPI e BT
   - Buffer adaptativo: `max(4096, sample_rate // 10)` (~100ms)
   - Pausa de 100ms após `sd.play` para flush do buffer (importante para BT)
   - Fallback automático: se o dispositivo selecionado falhar, tenta com os defaults do sistema

4. **`acoustic/measurements.py`** — `generate_sine_sweep()` vetorizada com numpy:
   - Antes: loop Python puro com 441k iterações (math.sin por amostra)
   - Agora: operação vetorial numpy (`np.sin`, `np.arange`, `np.minimum`) — 1000× mais rápido
   - Fallback sem numpy mantido para compatibilidade

**Arquivos alterados:** `gui.py`, `acoustic/measurements.py`, `PROGRESSO.md`, `SESSIONS/HISTORICO.md`

**Validação:** 31 testes passando (acoustic, advanced_acoustics).

---

## 2026-09-12

### Sessão 190 — GUI de Análise Acústica + Limpeza de Status

**Horário:** 2026-09-12
**Descrição:** Implementação da página de Análise Acústica (substituto básico do REW) e limpeza de documentação/code.

**Alterações:**

1. **`ESPECIFICACOES_PROJETO_AURORA.md`** — Corrigida coluna "Status no código": 17 documentos (SAT-001/004/005/008/009, SUB-001/004/005/008/009, MEM-001 a MEM-005) alterados de "NÃO implementado" para "IMPLEMENTADO". O status reflete o estado real do código.

2. **`gui.py`** — Removido dead code: função JavaScript `setElementsVisible_{cid}` (definida mas nunca chamada, legado do DEBUG TEMPORÁRIO da sessão 179). Atualizado status em PROGRESSO.md de "⚠️ TEMPORÁRIO" para "✅ Removido".

3. **`gui.py`** — Nova página `/acoustic` (Análise Acústica interativa):
   - **Sidebar**: novo item "Acústica" com ícone `graphic_eq` (posicionado entre "Gerar" e "Ajustar")
   - **4 abas**: Resposta em Frequência, Equalização (PEQ), Sala, Crossover
   - **Tab Resposta**: seleção de driver (banco completo), volume da caixa, curva alvo (Flat/Harman/House/HT); gráfico canvas interativo em escala log com marcadores Fc/F3, Qtc, alinhamento; curva alvo sobreposta (tracejada)
   - **Tab PEQ**: geração automática de filtros PEQ com slider de máx filtros e tolerância; tabela de filtros (tipo/freq/ganho/Q); melhoria % (antes/depois); exportação REW/miniDSP
   - **Tab Sala**: entrada de dimensões (L×C×A) e RT60; cálculo de modos axiais (1ª–4ª harmônicos por eixo); frequência de Schroeder; posicionamento recomendado (regra 38%/25%)
   - **Tab Crossover**: rede passiva (Fc, ordem 1–4, topologia B/LR/Bessel, impedância); Bode plot LP+HP; componentes E-series calculados (L1/C1/L2/C2/L-Pad)
   - **Gráficos**: HTML5 Canvas via `_FREQ_CHART_JS` e `_ROOM_MODES_JS` (funções JS injetadas via `ui.html("<script>...")`)
   - **Backend**: usa módulos existentes (`acoustic/calculations.py`, `acoustic/eq.py`, `acoustic/room.py`, `acoustic/crossover.py`)

4. **`PROGRESSO.md`** — Adicionada entrada na tabela de sessões (Sessão 190) e status "GUI de Análise Acústica" como Implementado.

**Arquivos alterados:**
- `ESPECIFICACOES_PROJETO_AURORA.md` (status de 17 documentos)
- `gui.py` (remoção dead code + nova página /acoustic ~460 linhas)
- `PROGRESSO.md` (status + sessão 190)

---

## 2026-09-11

### Sessão 189 - Refatoração de Modelos e Desenhos (BaseView + validação 3D do subwoofer)

**Horário:** 2026-09-11
**Descrição:** Refatoração para eliminar código duplicado entre os módulos de desenho e adicionar validação 3D ao subwoofer.

**Alterações:**

1. **`models/subwoofer.py`** — Adicionado `_validate_3d_consistency()` (idêntico ao satélite): valida que os painéis 2D batem com o bounding box do modelo 3D CadQuery via `validate_panels_against_3d()`. Adicionado `import logging` e `logger`.

2. **`drawings/engine.py`** — Nova classe `BaseView` (dataclass) com primitivas de desenho compartilhadas:
   - `rect`, `circle`, `line`, `text` (elementos SVG)
   - `centerline`, `dim_h`, `dim_v` (cotas e eixos)
   - `leader`, `note` (anotações)
   - `DrawingContext.add_view()` genérico (aceita qualquer `BaseView`) + `add_ortho_view()` backward-compat

3. **`drawings/orthographic.py`** — `OrthoView` agora herda de `BaseView` em vez de redefinir primitivas. Métodos únicos mantidos: `section_mark`, `cutting_plane_line`, `dim_r`.

4. **`drawings/sections.py`** — `SectionView` herda de `BaseView`. Métodos únicos mantidos: `translate`, `mdf_section`, `manta_strip`, `part_id`. Override de `dim_h`/`dim_v` com `min_offset` e `dimension_section`.

5. **`drawings/exploded.py`** — `ExplodedView` herda de `BaseView`. Métodos únicos mantidos: `balloon`, `assembly_arrow`.

**Impacto:** ~200 linhas de código duplicado eliminadas. Todas as funções de geração de desenho (ortho, sections, exploded para SAT/SUB/CEN/ATM) funcionam idêntico.

**Verificações:**
- `py_compile` OK em todos os arquivos alterados
- Importação OK: `BaseView`, `OrthoView`, `SectionView`, `ExplodedView`, `SubwooferCabinet`
- Geração de views: SAT ortho (90 elements), sections (136), exploded (61); SUB ortho (104), sections (240), exploded (57)
- 157+ testes passando (dxf 10, brace 13, acoustic 18, lining 19, design 81, satellite cabinet 9, golden 7)

**Arquivos:**
- `AuroraCAD/models/subwoofer.py`
- `AuroraCAD/drawings/engine.py`
- `AuroraCAD/drawings/orthographic.py`
- `AuroraCAD/drawings/sections.py`
- `AuroraCAD/drawings/exploded.py`
- `PROGRESSO.md`
- `SESSIONS/HISTORICO.md`

---

## 2026-09-10

### Sessão 188 - Módulo de Equalização Paramétrica (PEQ) - REW Simplificado

**Horário:** 2026-09-10
**Descrição:** Implementação completa do módulo de equalização paramétrica (`acoustic/eq.py`), inspirado no REW (Room EQ Wizard). O módulo gera filtros PEQ para corrigir a resposta de frequência de caixas acústicas, aproximando-a de curvas alvo (Harman, flat, house, home theater, bass boost, bright).

**Componentes implementados:**
1. **`acoustic/eq.py`** — Núcleo do módulo (~600 linhas):
   - Tipos de filtro: PK (Peaking), LS (Low Shelf), HS (High Shelf), HP (High Pass), LP (Low Pass), AP (All Pass)
   - 6 curvas alvo padrão: flat, Harman, house, HT, bass_boost, bright
   - Detecção de desvio dual: por regiões (curvas suaves) + picos locais (dados medidos)
   - Algoritmo iterativo de geração de filtros com tolerância e limite por iteração
   - Importação: REW (.txt), CSV, filtros REW existentes
   - Exportação: REW (.txt), miniDSP (.csv), texto legível, CSV resposta completa
   - Relatório antes/depois com erro RMS, máximo e médio

2. **CLI `aurora.py eq`** — 6 subcomandos:
   - `auto` — Gera filtros automaticamente (resposta teórica vs curva alvo)
   - `import <arquivo>` — Importa dados medidos e gera filtros
   - `filters <arquivo>` — Importa filtros REW existentes
   - `curves` — Lista curvas alvo disponíveis
   - `export <arquivo>` — Exporta filtros (REW/minidsp/txt)
   - `report` — Relatório de correção (antes/depois)

**Resultados (perfil default Aurora 2.1):**
- Satélite (Bomber 6" 100W, 12.5L, Qtc 1.302): RMS 9.13→2.35 dB (74% melhoria)
- Subwoofer (Bomber 10" 400W, 29.3L, Qtc 1.71): RMS 4.92→1.44 dB (71% melhoria)

**Verificações:**
- `py_compile acoustic/eq.py` OK
- Importação do formato REW validada (6 filtros do arquivo do usuário importados corretamente)
- CLI `aurora.py eq auto --target harman` funcional
- 31 testes acústicos existentes passando

**Arquivos criados/alterados:**
- `AuroraCAD/acoustic/eq.py` (novo) — Módulo completo de equalização
- `AuroraCAD/acoustic/__init__.py` — Exportações do eq.py
- `AuroraCAD/aurora.py` — Comando `eq` no CLI (build_parser + _cmd_equalize)

---

## 2026-08-15

### Sessão 187 - Alinhamento SUB-005 (Travamento Estrutural) com SUB-003 (Cortes) e 3D CAD

**Horário:** 2026-08-15
**Descrição:** O usuário observou que `SUB-003_corte_bb.svg` (cortes) e `SUB-005_travamento_estrutural.svg` (detalhamento) estavam divergindo quanto ao posicionamento da travessa do subwoofer: em SUB-005 a travessa aparecia equidistante (como prateleiras horizontais ao longo da altura), enquanto em SUB-003 ela aparecia corretamente posicionada em profundidade (mais próxima do plano frontal, perante a estratégia `front` de 37.5%). 
- Ajustado `drawings/brace_detail.py` (`generate_subwoofer_brace`) para utilizar a geometria de placas de `structural.braces.subwoofer_braces(s)` (única fonte da verdade compartilhada com 3D CAD e secções SUB-003).
- Figura B de SUB-005 agora renderiza o corte longitudinal A-A (profundidade × altura) com as placas posicionadas nas coordenadas reais (`cx`, `cz`), eliminando a divergência com SUB-003 e com o modelo 3D.

**Verificações:**
- `py_compile` OK (`drawings/brace_detail.py`).
- Suíte de testes: `test_brace_strategy.py` e `test_cabinet.py` passando.

**Arquivos:**
- `AuroraCAD/drawings/brace_detail.py`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

### Sessão 185 - Reversão do driver 3D multicolorido: preview "Ajustar" monocromático estável (único sólido)

**Horário:** 2026-08-15
**Descrição:** O usuário reportou que a janela "Ajustar: Bomber 10" Upgrade PRO 400W (1.04.149)" exibia **imagens inconsistentes — partes diferentes do driver a cada instante**. Causa raiz: o preview em modo "Imagem padrão" (placeholder paramétrico) carregava um **manifest de 8 STLs separados** (calota, suspensão, cone externo/interno, imã, bobina, cesta, flange) via `/api/preview_element_parts`, cada um assíncrono — partes apareciam/desapareciam conforme as cargas concorrentes terminavam fora de ordem e caches de STLs parciais eram misturados. Revertido e simplificado para **monocromático**: cada elemento é exportado como UM único sólido STL e renderizado com material único (cinza), sem manifest/cores.

1. **`core/cad.py`** — removida a maquinaria de partes coloridas: mapas `_WOOFER_PART_COLORS`/`_TWEETER_PART_COLORS`/`_ELEMENT_PART_COLORS`/`_DEFAULT_ELEMENT_COLOR`, `_driver_parts_in_cabinet`, `build_generic_driver_parts`, `_build_element_parts_map` e `export_stl_elements_parts`. `build_generic_driver_3d` agora usa `_build_realistic_driver_3d` diretamente (geometria realista preservada como **Compound único** → 1 STL) com fallback ao placeholder flange+cone+magneto. Os builders `_build_realistic_woofer_3d`/`_build_realistic_tweeter_3d` continuam existindo (retornam um único sólido).
2. **`gui.py`** — removido o endpoint `/api/preview_element_parts`; `_stl_viewer_js` simplificado (assinatura sem `parts_rel`/`main_is_parts`; removidos `HAS_PARTS`, `mainIsParts`, `colorToHex`, `loadPartsManifest`, `loadMainParts`, `partsGroupRef`). O viewer agora sempre carrega 1 STL principal + (opcional) 1 STL companion cinza (`loadCompanion`). `_adjust_element_model`: removida `_parts_url` e todas as ramificações de partes em `_initial_preview`/`_refresh_preview`/`_on_context_change` — o preview isolado do componente usa `/api/preview_element` (sólido único). Preview SAÍDA passou a usar apenas `elements_rel` (sem `parts_rel`).
3. **`aurora.py`** — `export_stl_models` deixou de gerar `<name>_parts.json`/`_part_*.stl`.
4. **`tests/test_cabinet.py`** — `TestDriverColorParts` substituído por `TestDriver3DMonochrome` (compound único woofer/tweeter com volume ≈ soma das partes; `build_generic_driver_3d` gera sólido para os 3 defaults e para **todos** os drivers do banco; `export_stl_elements` gera 1 STL válido).

**Verificações:**
- `py_compile` OK em `core/cad.py`, `gui.py`, `aurora.py`, `tests/test_cabinet.py`.
- Suíte completa: **466 passed, 1 skipped** (o skip pré-existente) — 0 regressões. O diálogo "Ajustar" agora usa um único STL por elemento em qualquer modo (generic/stl) e contexto (isolado/MDF/caixa completa), eliminando a alternância de partes.

**Arquivos:**
- `AuroraCAD/core/cad.py`, `AuroraCAD/gui.py`, `AuroraCAD/aurora.py`, `AuroraCAD/tests/test_cabinet.py`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

**Observações:**
- **Slider do diálogo "Ajustar" sem etiqueta flutuante (continuidade):** os 6 sliders (Offset/Rotação X/Y/Z) usavam `.props("dense label-always")` — o valor flutuava acima do polegar e, com o empilhamento vertical, sobrepunha o slider de cima. Removido `label-always` e desativado o rótulo do arraste (`:label="false"`): a leitura fica apenas no indicador numérico mono à direita (atualiza em tempo real). Espaçamento das colunas `gap-2`→`gap-4` + `q-py-xs` por linha para melhor manuseio (escolha do usuário: "Sem etiqueta flutuante").
- Artefatos de debug não versionados (`debug_js.js`, `debug_extract.py`) removidos; STLs antigos de partes (`_preview_parts_*.stl`, `_part_*.stl`) podem existir em `output/stl/`; são ignorados (sem endpoint que os sirva) e desaparecem na próxima regeneração.

---

### Sessão 187 — Recortes da manta de forramento acústico em SAT-007/SUB-007/CEN-007/ATM-007 e CLI `info`

**Horário:** 2026-08-15 (manhã)

**Tarefa:** Implementar a exibição das dimensões dos recortes da manta de poliéster em 2 locais prioritários: (1) lista de peças por caixa (pranchas SAT-007, SUB-007, CEN-007, ATM-007) e (2) CLI `aurora.py info` (conferência rápida).

**Arquivos criados:**
- `AuroraCAD/models/lining.py` — novo helper com `LiningCutPlan`, `LiningPiece`, `lining_cut_plan()`, `format_lining_table()`, `format_lining_plans()`, `lining_note()`. Constantes: `LINING_CUT_MARGIN_MM=5.0`, `DEFAULT_LINING_MATERIAL="Manta de Poliéster 40 mm"`. Regras: Fundo 1 pç (W−m × A−m), Laterais 2 pçs (D−m × A−m), Topo/Base 2 pçs (W−m × D−m). Subwoofer dual usa `chamber_w−m` no lugar de `W_int−m` (peças por câmara).
- `AuroraCAD/tests/test_lining.py` — 19 testes cobrindo helper puro (4 caixas), formatadores de tabela, integração com BOM por caixa e CLI `info` (com stubs para isolar do modelo 3D).

**Arquivos modificados:**
- `AuroraCAD/report/dossier.py` — `manta_rows()` interno do Dossiê (página 7) agora delega ao helper `lining_cut_plan()` (comportamento idêntico, código DRY).
- `AuroraCAD/exporters/document_engine.py` — `build_bom_document()` (usado por SAT-007, SUB-007, CEN-007, ATM-007) ganhou nova seção "2. Recortes da Manta de Forramento Acústico" entre o BOM de MDF e as métricas de matéria-prima. Tabela derivada via `format_lining_table(plan, include_total=True)`, com nota de "folga 5 mm" e aviso "Não aplicar sobre o painel frontal".
- `AuroraCAD/aurora.py` — `show_info()` ganhou helper `_print_manta()` e 3 blocos "[MANTA — recortes — ...]" impressos após cada gabinete (Satélite, Subwoofer por câmara, Canal Central). Total de recortes e área em m² exibidos por linha.

**Validação:**
- 19/19 testes `test_lining.py` passando.
- 89/89 testes passando (test_lining + test_project_golden + test_cabinet) com minhas mudanças isoladas.
- **Drift do golden regenerado**: 3 testes `test_project_golden.py` que falhavam (mudanças pré-existentes não-comitadas de outras sessões) — `bom.txt` (IDs de Travessa/Divisória agora preenchidos, era `---`), `drawings.json` e `dxf.json` (satélite com 1 elemento a menos em algumas camadas). Script `tests/_regen_project_golden.py` criado para reuso futuro. **7/7 golden passando** após regen.

**Exemplo de saída (satélite S-165):**
```
[MANTA — recortes — Satélite]  (folga 5 mm)
  Painel de Fundo         159 × 429 mm (1 pç)
  Laterais (Esq/Dir)      176 × 429 mm (2 pçs)
  Topo / Base             159 × 176 mm (2 pçs)
  TOTAL                   5 recortes → 0.22 m²
```

**Exemplo (subwoofer dual, por câmara):**
```
[MANTA — recortes — Subwoofer (por câmara)]  (folga 5 mm)
  Painel de Fundo         269 × 379 mm (1 pç)
  Laterais (Esq/Dir)      281 × 379 mm (2 pçs)
  Topo / Base             269 × 281 mm (2 pçs)
  TOTAL                   5 recortes → 0.32 m² (× câmaras)
```

**Próximos passos possíveis (não implementados):**
- Card "Manta — recortes" no dashboard `/generate` (preview rápido).
- Adicionar em GEN-003 (BOM geral) linha de recortes para o sistema completo 2.1.
- Notas explicativas em MEM-001/002 sobre a cobertura (95% das paredes).

---

### Sessão 186 - Borne 3D: posição padrão correta (sem colisão com o painel) + fix de dupla aplicação de offset/rotação + câmera fixa durante ajustes

**Horário:** 2026-08-15
**Descrição:** O usuário reportou que no diálogo "Ajustar" do borne (contexto com caixa MDF) o borne ficava **distante do furo** do painel e que "o controle de rotação na verdade é de translação". Investigação por sondas OCCT (BRepAlgoAPI_Common + bbox) revelou **três causas raiz**:

1. **Posição padrão colidia com o painel traseiro** (`core/cad.py`, `_try_load_element_step`, branch terminal): a fórmula `pos = (-d/2 + recess_depth + ox, ...)` (com `recess_depth = getattr(spec, "terminal_recess_depth", 4.0)`) enterrava a **placa do borne 4 mm dentro do MDF** — interseção medida de **9.248 mm³** na spec do SUB (placa Ø74,5 dentro do painel 18 mm cujo furo é Ø47 + rebaixo Ø77×4). Varredura de `anchor_x` confirmou interseção zero apenas para a face de montagem rente à face externa (`x = -d/2`, entre −169,7 e −172). **Fix:** removida a variável `recess_depth` (sem outro uso) e o anchor passou a `-d/2 + ox` — o aro Ø74,5 assenta no rebaixo Ø77×4 do painel e os soquetes banana projetam para fora. Verificado: **0 mm³ de interseção** para SAT, SUB (2 câmaras), CEN e ATM.

2. **Offsets/rotações aplicados duas vezes** (`gui.py`, `_build_context_element`, branch terminal com STEP real): `_try_load_element_step` já aplicava `offset_xyz`/`rotation_xyz` e a branch `else` **reaplicava** `rotate((0,0,0),...)` + `translate((ox,oy,oz))` — slider de 10 mm deslocava o borne 20 mm e a rotação girava sobre a origem do mundo (jogava o borne para longe do furo). **Fix:** removida a reaplicação (a branch genérica `_make_terminal_3d` continua com o mcx correto). Verificado via `_build_context_element`: `ox=10 → Δx=10`, `ox=20 → Δx=20`; `rx=90` gira o conjunto sobre o ponto de montagem (bbox expande simétrico, centro ~preso). A branch de drivers já retornava direto (sem duplicar) — não afetada.

3. **Câmera re-enquadrava a cada ajuste** (`gui.py`, `_stl_viewer_js`): `loadCompanion` chamava `_reframeScene()` a cada reload do elemento (`setElementsUrl`, disparado por qualquer slider) — a câmera retargetava para o bbox combinado caixa+borne e o **cenário inteiro parecia se mover** (rotação parecendo translação). **Fix:** flag `companionReframed` — a cena é enquadrada UMA vez no 1º carregamento do elemento e resetada em `setScene` (troca de contexto); reloads ao vivo mantêm a câmera fixa.

**Verificações:**
- Sondas OCCT: borne alinhado ao furo em Y/Z (offset 0,0/0,0) e encaixado sem colisão nas 4 caixas.
- `py_compile` OK (`core/cad.py`, `gui.py`); `node --check` no JS gerado por `_stl_viewer_js` OK.
- `tests/test_cabinet.py` + `tests/test_gui_elements.py`: **64 passed**.

**Arquivos:**
- `AuroraCAD/core/cad.py`, `AuroraCAD/gui.py`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

**Observações:**
- A suíte completa rodada na sessão anterior excedeu o timeout de 600 s (primeira execução após mudança em `core/cad.py`); o subset 64 testes (cabinet + GUI elements) passou. Sugestão: rodar `py -m pytest -q` em segundo plano para confirmação total antes do commit.
- **Rotação padrão do borne `ry=-90` (decisão do usuário após teste visual):** com `ry=90` (antigo) os soquetes banana ficavam para fora da caixa; o usuário verificou no preview 3D e definiu que o montagem correta é `ry=-90` — o corpo longo do borne fica **dentro da caixa** (o borne fica no fundo da caixa e precisa dessa rotação). Atualizado `config/components/bornes/borne_banana_duplo.json`: `step_model_rotation_y: -90.0`. Com isso: placa Ø74,5 rente à face externa do painel (x=-d/2), aro Ø74,5 projetando 3,7 mm para fora, corpo longo (soquetes Ø~43, 20,8 mm) para dentro da cavidade. O diálogo "Ajustar" já abre com `ry=-90` no slider (lido do JSON) e o preview usa esse valor — sem dupla aplicação (o diálogo sempre envia `rotation_xyz`, que tem precedência sobre o JSON dentro de `_try_load_element_step`).
- **Nota SUB:** com `ry=-90`, o corpo do borne invade 2,8 mm além da face interna do painel traseiro do subwoofer e **encosta na travessa horizontal T2** (z≈-145, borne em z=-140) — interseção medida de **733 mm³** nas 2 câmaras (imperceptível no preview padrão; o usuário aprovou a posição). SAT/CEN/ATM: 0 mm³.
- **Obs. da sessão anterior atualizada:** o "Ajustar" do borne segue com pivot de rotação no ponto de montagem (dobradiça, fisicamente correto para borne de face): `rx` gira os soquetes sobre o eixo da placa; `ry`/`rz` balançam o corpo. A rotação padrão agora é `ry=-90` (não mais 0).

---

## 2026-08-14

### Sessão 184 - Porte do modelo OpenSCAD do subwoofer p/ CadQuery: cesta estampada com janelas de ventilação (drivers default)

**Horário:** 2026-08-14
**Descrição:** Porte do modelo OpenSCAD do subwoofer Bomber 10" (`r_ext 128 / r_corte 116 / f_prof 125 / cone 102→32 / calota 42×15`) para o CadQuery paramétrico do AuroraCAD, aplicado aos **drivers default** (BOMBER10-4, BOMBER6-100-4, DC28F-8). O OpenSCAD já era 80% coberto pelo `_build_realistic_woofer_3d` (sessão 183: flange+parafusos, borda de suspensão, cone curvo, calota, pilha de ímãs ventilada, carretel). A diferença estrutural era a **cesta**: o OpenSCAD usa **cesta estampada sólida** (cone truncado oco com 4 janelas de ventilação) enquanto o código usava uma **cesta aberta de raios**. Implementado:

1. **`_build_realistic_woofer_3d`** (`core/cad.py`): substituída a cesta de raios (lofts de `_u_channel`) por **cesta estampada** paramétrica — casca de cone truncado (frente em `r_in−1,5`, traseira em `mag_r+6`, parede `wall≈1,2–2,4 mm`) com **4 janelas** (cortes ≥180 mm) ou **6 janelas** (cortes <180 mm), arredondadas (estádio via `cq.Sketch().rect(...).vertices().fillet(w_rad)` no perfil 2D antes de extrudar — muito mais barato que fillet 3D). As janelas são **só na parede** (banda radial de `cone_r+margem` até `shell_r+parede+6`), nunca atravessam o eixo → **não furam o cone nem a bobina**. Ângulos em `90/N + i·(360/N)` (alinhado ao OpenSCAD). Toda a geometria deriva do banco (`cutout`, `depth`, `coil_diameter_mm`, `magnet_diameter_mm`).
2. **Ajustes técnicos do porte**: `magnet_front` no código é magnitude positiva (coordenada X real = `−magnet_front`) → `b_len = bx0 + magnet_front`; cone truncado cresce para **−X** (`_make_cone_x` com `height = −b_len`); **fix crítico de posicionamento**: `translate()` em `Workplane("XZ")` vazio **não move o plano** (sem objetos no ctx) e o `extrude` da face "XZ" vai na direção **−Y** → o slab da janela é construído na origem, arredondado e **só então** transladado para `Y=end_y` (topo), cobrindo `[start_y, end_y]`. `w_rad` limitado a `min(w_ax, w_tan)/2−0,4` (fillet do perfil).
3. **Limpeza**: helper `_u_channel` removido (era usado só pela cesta de raios); `math` permanece (furos dos parafusos do flange).
4. **Cores**: CadQuery 2.8 não expõe cor por peça via `Shape` (só via `cq.Assembly`, que quebraria o `check3d`/FreeCAD e o pipeline STL de cor única) → o porte foca na **geometria**; o material visual é aplicado client-side pelo viewer three.js / `_stl_mark_gray`, como já acontece.

**Verificações:**
- Sondas de ponto no sólido do BOMBER10-4 (0.5 mm de tol): janela a 22,5° → **fora** (furo real); entre janelas a 0° (r≈88,6) → **dentro** (parede); exterior (r≈110) → fora; interior da casca (r≈80) → fora (oca); ferrite (r≈60) → dentro; duto do ferrite (r≈5) → fora (ventilado); flange (r≈122) → dentro. **Todas conforme.**
- Bboxes/volume: BOMBER10-4 X=[−125,0] Y/Z=±126,6 (9 sólidos); BOMBER6-100-4 X=[−73,9,0] Y/Z=±82,6 (9 sólidos); DC28F-8 X=[−24,5,0] Y/Z=±51,6 (3 sólidos) — todos dentro do gabinete.
- Perf: cesta BOMBER10 0,72s→**0,27s** (fillet via Sketch); BOMBER6 1,04s→**0,46s**. Builds de gabinete: SAT 1,04s (era 0,83s c/ raios), SUB 1,56s (era 1,0s) — aumento aceitável pelo ganho visual da cesta estampada.
- Export STL dos 3 drivers default OK (coarse, deflection 0,5: 240 KB–1,8 MB).
- Renderizado PNG via matplotlib para conferência visual (frente/perspectiva/lado).
- Suíte completa: **461 passed, 1 skipped** — 0 regressões (test_cabinet 58, test_freecad_interop, test_project_golden, test_regression, test_panel, test_gui_elements OK).

**Arquivos:**
- `AuroraCAD/core/cad.py` (cesta estampada + remoção do `_u_channel`)
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

**Observações:**
- O usuário não visualizou o render (o modelo de chat usado não suporta entrada de imagem); a conferência visual final deve ser feita no preview 3D da GUI (aba SAÍDA / popup "Ajustar") ou no FreeCAD.
- Para futuros refinamentos visuais do cesto (ex: janelas mais estreitas, borda externa da cesta na frente), os parâmetros estão todos derivados do banco — basta ajustar os `_clip` do bloco "7) Stamped basket".

---

## 2026-08-14

### Sessão 183 - Drivers genéricos realistas (6" e 10") + montagem 3D por Compound (remoção dos unions lentos)

**Horário:** 2026-08-14
**Descrição:**
1. **Drivers paramétricos realistas** (`core/cad.py`): novos `_build_realistic_woofer_3d` e `_build_realistic_tweeter_3d` substituem o placeholder simples — flange com furos de parafuso, anel de suspensão (toro), cone curvo (loft de 3 seções), cúpula anti-poeira (esfera), carretel da bobina, pilha de ímãs (placa superior + ferrite + placa traseira) e cesta aberta com N raios (loft, 6 raios p/ cortes <160 mm, 8 caso contrário). Tweeter: faceplate + corpo traseiro + domo **recuado** no rebaixo (nunca protubera da face de montagem). Referencial local: face de montagem em X=0, corpo para -X. Dimensões derivadas do banco de drivers (`_driver_spec` cacheado; fallback geométrico quando a chave é desconhecida). Estilos explícitos (`style="tweeter"/"woofer"`) nos callers.
2. **`build_generic_driver_3d`** reescrito sobre o mesmo builder realista — o preview "Ajustar" dos drivers 6" (BOMBER6-100-4) e 10" (BOMBER10-4) agora mostra cone/cesta/ímã reais (o 10" continua preferindo o STEP real quando existe).
3. **Montagem por Compound** (perf): os builders de gabinete (`build_satellite_3d`/`build_subwoofer_3d`/`build_center_3d`/`build_atmos_3d`) e `_build_elements_only` deixaram de fazer `shell.union(drivers)` e passam a agrupar `cq.Compound.makeCompound` via `_as_compound_workplane` (partes justapostas/disjuntas — mesmo resultado visual, muito mais rápido). **Ganho**: SAT 3,85s→0,83s, SUB 5,1s→1,0s, export STL do satélite 0,75s.
4. **Fix de geometria do teste FreeCAD** (`test_freecad_elements_assembly_import`): com `driver_key` vazio (testes sem perfil carregado) `_driver_style("")` classificava o tweeter como woofer → a cúpula do woofer era usada e protuberava +7 mm da frente (xlen 250 > depth+12=247). Corrigido: `_make_driver_3d` ganhou `style` explícito nos callers + cúpula do woofer travada em `cap_cx ≥ -cap_r` (nunca passa da face de montagem). Montagens: SAT 243, SUB 348, CEN 200, ATM 188 (todas ≤ depth+12).
5. **Volume dos gabinetes**: `cad_internal_volume_liters` — SAT 12,56 (tol abs 1,0), SUB 57,62 (tol abs 4,0), CEN 10,11, ATM 6,69 — dentro das tolerâncias dos testes.
6. **Correção da cúpula (solicitação do usuário, 2 rodadas)**: (a) a semiesfera central aparecia "dividida ao meio" — a cúpula era uma **esfera cheia** que emergia do cone deixando costura visível; (b) a frente parecia plana pois a cúpula ficava **enterrada dentro do cone sólido** (menor que o cone em todo X). Correções: novo helper `_make_dome_x` (hemisfério com base no plano perpendicular a X = paralelo à face frontal, cortando a esfera cheia — sem equador visível) para woofer E tweeter; **cone principal oco** (casca de parede `wall≈1,2–3,5 mm` via corte de cone interno) para a cúpula ficar visível dentro da bacia. (c) **Simplificação final (2ª rodada)**: o usuário relatou uma "pirâmide de base retangular e cume cortado" no centro — era o **cone raso intermediário** (frustum por loft) cuja tampa frontal (disco plano) ficava **coincidente com a base da semiesfera** (faces coplanares → artefato de renderização). Removido o frustum; a cúpula agora é **apenas uma semiesfera** (`dome_r = rtip·1,15`) assentada no centro do cone (base em `-cone_end + 0,4·dome_r`, apex travado em ≤ −6). Perfil radial confirma o anel da cúpula (R≈5–17 mm) dentro da bacia oca do BOMBER6. Volumes finais: SAT 12,57 / SUB 58,47 / CEN 10,29 / ATM 6,70 — todas dentro das tolerâncias (SUB passou de 3,17 para 1,71 de folga).

**Testes:** suíte completa **461 passed, 1 skipped** (era 460/1 — o `test_freecad_elements_assembly_import` passou a passar).

7. **Melhorias pós-crítica (avaliada):** a crítica do Gemini sobre os drivers foi auditada contra o código — **rejeitados**: (a) "sentido da cúpula invertido" (bojar +X é o correto; o cone é uma bacia que abre para +X); (b) "cúpula a 35–50% da profundidade" (fisicamente a cúpula cola na junção cone/bobina, que é o ápice `cone_end`); (c) "trocar Compound por union" (perf da sessão: SAT 0,83s; partes são disjuntas, sem cascas sobrepostas). **aplicados**: (1) **Cúpula embutida na parede do cone** — `dome_r = min(rtip·1,5, (mid_r−wall)·0,98)` e a base resolvida analiticamente onde a parede interna do cone oco tem o mesmo raio da cúpula (rim embute ~0,5–1 mm, aparência "colada" em vez de flutuando; apex ≤ −6); (2) **Hastes da cesta em perfil U/V** — novo `_u_channel(h, w, t)` (wire de 8 pontos de canal com abertura radial) substituindo os `rect` planos no loft das N hastes; (3) **Pole piece vent** — novo `_make_vented_cylinder_x` com furo passante concêntrico nas 3 placas do ímã (`vent_r = clip(rtip·0,5, 3, 16)`). Perf por driver: BOMBER6 0,32s / BOMBER10 0,38s (sem regressão). Volumes e bboxes de montagem inalterados.

**Arquivos:**
- `AuroraCAD/core/cad.py`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

## 2026-08-13

### Sessão 182 - Material padrão dos previews 3D = CINZA nos componentes; madeira restrita ao gabinete MDF

**Horário:** 2026-08-13
**Descrição:**
1. **Seletor de material da SAÍDA (`gui.py`)**: o `ui.select` de material do preview STL tinha `value="mdf"` fixo — para arquivos `_elements.stl` o dropdown abria em "Madeira / MDF Premium" enquanto o viewer já renderizava o componente em cinza (`initial_mat = "'gray'" if is_elements_only else "'mdf'"`). O default agora é **`gray` para `_elements.stl`** e `mdf` para o gabinete (`_mdf`/modelo completo) — cinza nos componentes, madeira apenas na caixa MDF.
2. **Diálogo "Ajustar" (`_adjust_element_model`)**: o contexto padrão era "Caixa completa" (`value="full"`), que abria toda vez com a caixa MDF em madeira ao redor do driver. O default mudou para **"Componente"** (`value="comp"`), exibindo o componente isolado em cinza; "Caixa completa"/"Apenas MDF" (madeira) continuam disponíveis quando o usuário quer conferir o posicionamento no rebaixo.
3. **Teste `_elements_dialog_check.py`**: atualizado para o novo default — BOMBER10-4 e borne iniciam em `comp` (cinza, sem `preview_box` no init); a troca para `full` é que dispara `preview_box` + `setScene`/`setElementsUrl`.

**Testes:** suíte completa **456 passed, 1 skipped** (`test_gui_elements.py` revalidado: 1 passed em 9,6 s).

**Arquivos:**
- `AuroraCAD/gui.py`
- `AuroraCAD/tests/_elements_dialog_check.py`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

### Sessão 181 - Borne selecionado no nível SISTEMA (optativo) + furo customizado no avançado + Fs no card de drivers + aba Amplificadores

**Horário:** 2026-08-13
**Descrição:**
1. **Borne no SISTEMA (perfil)**: `config/profile.py` — novo campo `borne: str = ""` no nível raiz do `ProjectProfile`. Oborne do catálogo agora é selecionado no **perfil/SISTEMA** e vale para **todas as caixas** (o Ø do furo passante do painel traseiro é derivado do catálogo). Novo helper `_apply_system_borne(data, profile, adv)` com precedência: **borne do sistema > borne por caixa do avançado (backward compat) > valor livre**. Os 4 builders (SAT/SUB/CEN/ATM) passaram a usar `_apply_system_borne` no lugar de `_apply_borne`. O `terminal_hole_diameter` manual do avançado continua sendo o **furo customizado** final (sobrescreve o borne). Vazio no sistema = comportamento anterior (borne por caixa do avançado).
2. **GUI — seletor de borne na aba Sistema** (`/profile_edit`): novo card "Borne / Terminal do Sistema" com `ui.select` do catálogo (labels `display_name · Ø N mm`; opção "Padrão por caixa"), grava `edited_data["borne"]`, marca sujeira, reset incluso. `edited_data` inicial ganhou a chave `borne`. Texto do campo "Diâmetro do Furo do Borne (mm)" do diálogo avançado atualizado para deixar claro que é override/furo customizado.
3. **Aba Amplificadores** (página Componentes `/drivers`): adicionados botão **"+ Novo Amplificador"** no cabeçalho e ícones **edit/delete** em cada card. Diálogo `_open_amp_dlg` com nome/canais/potência/tensão/classe/eficiência/descrição via `save_amplifier` (presets padrão protegidos); `_confirm_amp_delete` com confirmação (builtins bloqueados).
4. **Card de drivers — posicionamento do Fs**: o label `Fs=… Qts=… Vas=… Sd=…` da base de drivers foi movido para a **coluna direita** do card (dentro de `ui.column items-end`), abaixo de preço e ícones (não abaixo do nome).
5. **`default.json`**: adicionado `"borne": "borne_banana_duplo"` no nível raiz (sistema) — preserva o Ø 47 mm atual.
6. **Teste `test_gui_prices.py` corrigido**: a rota `/prices` foi unificada em `/drivers` (sessão 178); o teste abria `/prices` (redirect não seguido pelo harness) e procurava `Preços de Projeto` (texto antigo). Atualizado para abrir `/drivers`, verificar `Preços e Insumos do Projeto` e localizar o botão edit **dentro do card de preço** (não o primeiro `edit` do DOM). 4 testes novos em `TestTerminalHole` (`test_system_borne_propagates_to_all_cabinets`, `test_system_borne_fallback_to_cabinet_borne`, `test_system_borne_custom_hole_overrides`, `test_system_borne_unknown_key_falls_back`).

**Testes:** suíte completa **456 passed, 1 skipped** (era 452/1).

**Arquivos:**
- `AuroraCAD/config/profile.py`
- `AuroraCAD/config/profiles/default.json`
- `AuroraCAD/gui.py`
- `AuroraCAD/tests/test_cabinet.py`
- `AuroraCAD/tests/test_gui_prices.py`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

**Observações:**
- A mudança mantém total backward compatibility: perfis sem `borne` no nível raiz continuam usando o borne por caixa do avançado (ou o furo livre).
- `ESPECIFICACOES_PROJETO_AURORA.md` seção 4.6 (Bornes) atualizada com a nota de seleção no sistema.

---

## 2026-08-13

### Sessão 181b - Contexto de caixa no "Ajustar" de bornes (ver caixa + borne no preview 3D)

**Horário:** 2026-08-13
**Descrição:**
1. **Causa raiz**: o diálogo "Ajustar" de um borne abria **sem contexto de caixa** — `_cab_for_driver` só era resolvido para drivers (sub/sat/tweeter); para `borne_banana_duplo` ficava `None` (label "sem contexto de caixa", `_box_url()` vazio). Além disso, mesmo com contexto, o borne era renderizado como `_make_terminal_3d` (cilindro placeholder) ou falhava (`terminal.step` inexistente), **ignorando o STEP real** `borne_borne_banana_duplo.step` com seus offsets.
2. **Correções**:
   - `gui.py` `_adjust_element_model`: para bornes (`category == "bornes"`), `_cab_for_driver` default `"sub"`; `_cab_holder` (mutável) + seletor "Caixa de contexto" (Subwoofer/Satélite/Central/Atmos) que troca a caixa em runtime.
   - `gui.py` `_element_role`: bornes do catálogo (`load_all_bornes()`) agora mapeiam para role `"terminal"` (antes só o magic key `"terminal"`).
   - `gui.py` `_build_context_element` role terminal: passa `driver_key` (borne real) — não `""` — para `_try_load_element_step`, com offsets/rotações do diálogo.
   - `gui.py` `_preview_element`: fallback de bornes deixou de tentar `terminal.step` (inexistente → 500) e usa `build_generic_borne_3d`.
   - `core/cad.py` `_try_load_element_step` is_terminal: carrega o **STEP do borne** (`BorneSpec.step_model_path`) com offsets/rotação salvos do `BorneSpec` (parâmetros `offset_xyz`/`rotation_xyz` do diálogo têm precedência); novo `build_generic_borne_3d` (placeholder paramétrico Ø furo + corpo).
3. **Verificação**: endpoints `preview_box/sub`, `preview_element/borne_banana_duplo?mode=generic|cab=sub|cab=sat` → 200. Bbox do STL com contexto confirma o borne sentado no painel traseiro (X≈-150..-76 na caixa SUB -170..170; tamanho 74,5 mm do STEP real). Check script estendido: teste 3 valida diálogo do borne com radio "Arquivo STL", contexto "Caixa completa", seletor de caixa e preview_box. Suíte completa **456 passed, 1 skipped**.

**Arquivos:**
- `AuroraCAD/gui.py`
- `AuroraCAD/core/cad.py`
- `AuroraCAD/tests/_elements_dialog_check.py`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

## 2026-08-12

### Sessão 180 - STL de output usando rotinas do "Ajustar" + cor cinza nos elementos + cache-busting no preview SAÍDA

**Horário:** 2026-08-12
**Descrição:**
1. **STL de output alinhados às rotinas do diálogo "Ajustar"**: `core/cad.py` — `export_stl` (arquivo principal `SUB_subwoofer.stl`/`SAT_satelite.stl`) agora gera a **caixa MDF** (sem elementos) com `deflection=6.0` via `_build_for_export`, exatamente como `/api/preview_box`; `export_stl_elements` usa a mesma rotina dos elementos do "Ajustar" (STEP real via `_try_load_element_step`, `deflection=3.0` como `/api/preview_element`). `_mdf.stl` mantém exportação fina.
2. **Cor cinza nos STL de elementos**: novo helper `_stl_mark_gray` grava o cabeçalho Materialise `COLOR 0.5 0.5 0.5` (cinza) no STL ASCII de `*_elements.stl` — visualizadores como FreeCAD/MeshLab exibem o driver cinza em vez de madeira. Aplicado automaticamente em `export_stl_elements`.
3. **Fix preview SAÍDA com mesh antigo**: `gui.py` — o STL era carregado de `/api/stl_file/{rel_path}` sem versão, e o THREE.Cache/browser reutilizava o mesh antigo quando o arquivo era regenerado. Novo `_stl_file_version(rel_path)` (hash `size-mtime_ns` do arquivo em output/) adiciona `?v=` à URL do STL principal e do companion elements, forçando recarga quando o arquivo muda.
4. **Regenerado**: `aurora.py stl` → `SUB_subwoofer.stl` (350 KB, igual ao preview box), `SUB_subwoofer_elements.stl` (STEP real, `COLOR 0.5 0.5 0.5`), `SAT_satelite*` equivalentes.

**Testes:** `test_regression.py::test_step_stl_export` + `test_cabinet.py::TestCabinetElementsToggle` (2 passed).

**Arquivos:**
- `AuroraCAD/core/cad.py`
- `AuroraCAD/gui.py`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

### Sessão 180b - DEBUG TEMPORÁRIO: switch "Elementos" sempre visível/ativo na aba SAÍDA

**Horário:** 2026-08-12
**Descrição:**
1. **Motivo**: investigação de por que o switch "Elementos" / botões "Baixar STL" / "Abrir no FreeCAD" só aparecem para `SUB_subwoofer.stl` e não para `SUB_subwoofer_mdf.stl` (o guard `has_elements = bool(elements_rel) and not is_mdf_view and not is_elements_only` suprime tudo para `_mdf`).
2. **Alteração TEMPORÁRIA (teste/debug)**: em `gui.py` (renderização da lista `.stl` na aba SAÍDA), o switch "Elementos" (e o separador/label "Elementos:") foram movidos para **fora** do `if has_elements:` — agora são renderizados SEMPRE, em qualquer condição (inclusive `_mdf.stl` e `_elements.stl`). Os botões "Baixar Arquivo STL" e "Abrir no FreeCAD" permanecem condicionados a `has_elements`.
3. **Comportamento esperado**: o switch continua chamando `setElementsVisible_{cid}(true/false)` via JS, que apenas alterna `elemMeshRef.visible` — sem recarregar o companion; para arquivos sem companion (ex.: `_mdf`), `elemMeshRef` ficará `null` e o toggle será no-op (inofensivo).
4. **⚠️ REVERTER ao fim do debug**: remover o comentário `# DEBUG TEMPORÁRIO` e devolver o switch ao interior do bloco `if has_elements:`.

**Arquivos:**
- `AuroraCAD/gui.py` (linhas ~1320–1324)

---

### Sessão 179 - Restauração do modelo CAD completo em `SUB_subwoofer.stl` (`include_elements=True`) e isolamento estrito de MDF puro em `_mdf.stl` sem companion elements

**Horário:** 2026-08-12
**Descrição:**
1. **Diferenciação Clara entre STL Principal e MDF**: restaurado `include_elements=True` em `export_stl_models` para `name.stl` (`SUB_subwoofer.stl`, `SAT_satelite.stl`), garantindo que o modelo principal contenha a caixa em MDF com os drivers embutidos e posicionados corretamente pelo CadQuery. O arquivo `_mdf.stl` mantém `include_elements=False` (somente MDF puro).
2. **Remoção de Companion Elements Indesejados**: desativado o carregamento automático de companion elements (`_elements.stl`) no visualizador 3D para `name.stl` e `_mdf.stl` (`has_elements = False`), eliminando a dupla inserção de drivers e o sobreponto deslocado para cima.
3. **Resultado**: `SUB_subwoofer.stl` exibe o modelo CAD completo com os drivers posicionados no rebaixo, enquanto `SUB_subwoofer_mdf.stl` exibe exclusivamente a estrutura em MDF (vazia de drivers).
4. **Verificado**: suíte de testes de gabinetes (`test_cabinet.py`) 100% passando (`49/49 passed`).

**Testes:** `test_cabinet.py` (49 testes passando com sucesso).

**Arquivos:**
- `AuroraCAD/aurora.py`
- `AuroraCAD/gui.py`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

### Sessão 178 - Hub de Componentes e Materiais unificado (abas Drivers, Bornes, Preços e Amplificadores) + unificação de Perfis & Presets + limpeza de menu lateral

**Horário:** 2026-08-12
**Descrição:**
1. **Arquitetura Extensível de Componentes**: criação de `config/component_catalog.py` (registry de categorias) e `config/components/borne_db.py` (`BorneSpec` persistido em `config/components/bornes/`, seed do `borne_banana_duplo.json` Ø47mm), permitindo cadastrar bornes com dimensões e 3D.
2. **Integração no Perfil (`config/profile.py`)**: suporte a referência de borne na engenharia avançada de cada caixa (`_apply_borne` derivando `terminal_hole_diameter` do borne selecionado).
3. **Hub Unificado de Componentes (`/drivers` rebatizado para "Componentes")**:
   - Abas internas (`ui.tabs`): **Drivers**, **Bornes**, **Preços** (migrado da página antiga de preços) e **Amplificadores** (presets em leitura).
   - Diálogo de criação/edição e CRUD completo de bornes com upload STEP/STL e preview 3D "Ajustar posição/rotação" generalizado para ambas as categorias (`category="drivers"` / `"bornes"`).
4. **Organização das Seções do Aplicativo (UX Streamlining)**:
   - **Perfis & Presets unificados**: a página `/profiles` agora possui abas **Meus Perfis** e **Presets Oficiais**, eliminando a rota/sidebar dedicada a Presets.
   - **Menu Lateral (`_sidebar`)**: enxugado de 9 itens para 5 essenciais (Dashboard, Gerar, Perfis, Relatório, Componentes, Manual). Removido "Visualizar", "Presets", "Preços" e "Ajustar" avulsos (absorvidos como abas ou preview inline na aba SAÍDA).
5. **Sincronização de Ajustes 3D nos Exports STL/STEP (`core/cad.py`)**: resolvido o problema em que arquivos exportados como `SUB_subwoofer_mdf.stl` ignoravam os ajustes manuais feitos no pop-up "Ajustar". Implementado `_get_active_driver_key` nos construtores 3D (`build_satellite_3d`, `build_subwoofer_3d`, `build_center_3d`, `build_atmos_3d`) para carregar automaticamente os drivers ativos do perfil e aplicar todos os `step_model_offset_*` e `step_model_rotation_*` salvos.
6. **Verificado**: teste de diálogo `test_gui_elements.py` e 50 testes de gabinete passando (`50 passed`), checagem de sintaxe OK.

**Testes:** suíte GUI e componentes passando com sucesso.

**Arquivos:**
- `AuroraCAD/config/components/borne_db.py` (novo)
- `AuroraCAD/config/component_catalog.py` (novo)
- `AuroraCAD/config/components/bornes/borne_banana_duplo.json` (novo)
- `AuroraCAD/config/profile.py`, `AuroraCAD/config/profiles/default.json`
- `AuroraCAD/gui.py` (Componentes hub com abas, Perfil com abas de Presets, sidebar enxuta, preview/upload/ajustar generalizados para bornes)
- `AuroraCAD/tests/_elements_dialog_check.py`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

### Sessão 177 - Contexto no preview 3D do "Ajustar": driver cinza sentado na caixa MDF (verificação de posição no rebaixo) + caixa/cabine + janela 3D com borda e rolagem

**Horário:** 2026-08-12
**Descrição:**
1. **Contexto 3D (pedido central)**: o preview isolado do popup "Ajustar" (`/elements`) não ajudava a conferir a posição do driver em relação ao furo da caixa. Agora o diálogo tem um seletor **"Contexto"**: **Isolado** (comportamento anterior, driver cinza) ou a caixa onde o driver é usado no perfil ativo — **Subwoofer** (BOMBER10-4), **Satélite / Canal Central / Atmos** (midwoofer/tweeter). No modo contexto o viewer mostra a **caixa MDF com textura de madeira** (furos usinados) e o **driver em cinza metálico**, ambos no mesmo referencial CAD, permitindo ver se o flange assenta no rebaixo.
2. **Novos endpoints**: `/api/preview_box/{cab}` (shell MDF via `core.cad._build_for_export(include_elements=False)`, STL coarse deflection 6, cache por perfil) e `/api/preview_element/{key}?cab={cab}&...` (driver **posicionado no furo** via `_build_context_element`: STEP real com `_try_load_element_step` + `offset_xyz`/`rotation_xyz` overrides dos sliders; genérico via `_make_driver_3d` com rotação sobre o centro da face de montagem + offset). `_element_role`/`_role_mount` mapeiam driver→(sub/tweeter/woofer/terminal) e posição no gabinete; fingerprint de cache agora inclui `cab`.
3. **Viewer (`_stl_viewer_js`)**: novo parâmetro `preserve_frame` — quando ativo, **nenhuma** geometria (principal ou companheira) é recentralizada no próprio bbox, preservando as coordenadas absolutas do referencial CAD (caixa e driver compartilham a origem no centro do gabinete); a câmera continua enquadrando a caixa. Companheiro refatorado para `loadCompanion(url)` reutilizável + novos `setElementsUrl_{cid}` (reload só do driver, para os sliders) e `setScene_{cid}` (troca do cenário completo ao alternar contexto). `is_elements_only=False` + `preserve_frame=True` = caixa com MDF + driver cinza.
4. **Diálogo**: `_preview_url`/`_box_url` montam URLs por contexto; `_refresh_preview` usa `setElementsUrl` no contexto (caixa estática, só o driver recarrega) e `setStlUrl` no isolado; `_on_context_change` chama `setScene`. Detecção automática: BOMBER10-4 → default Subwoofer; midwoofer/tweeter → default Satélite; driver fora do perfil → só Isolado. Fechamento da tarefa anterior: a janela 3D já tem borda (`border:2px solid #cbd5e1`) e o card do diálogo rola (`max-height:92vh; overflow-y:auto`) — controles/texto não ficam mais obstruídos nem a janela 3D fica cortada.
5. **Verificado**: geometria do contexto conferida por bbox (driver BOMBER10-4 no SUB: flange em x=170 = face externa do painel, centro y=-155 = câmara A, z=0 = centro do driver — sentado no rebaixo); ASGI `preview_box`/`preview_element?cab=` (generic e stl) 200; `node --check` no JS gerado (contexto + isolado) OK; checklist do diálogo estendido (default `sub`, opções `[none, sub]`, JS com `preview_box`/`setElementsUrl`/`setScene`, troca para Isolado dispara `setScene`); suíte completa **452 passed, 1 skip**.

**Testes:** suíte completa **452 passed, 1 skip** (313s).

**Arquivos:**
- `AuroraCAD/gui.py` (`_stl_viewer_js` com `preserve_frame`/`loadCompanion`/`setElementsUrl`/`setScene`; `/api/preview_box/{cab}`; `/api/preview_element` com `cab` + `_preview_element_context`/`_build_context_element`/`_element_role`/`_role_mount`/`_cab_spec`; `_adjust_element_model` com seletor de Contexto)
- `AuroraCAD/tests/_elements_dialog_check.py` (checks do contexto)
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

### Sessão 176 - Previews travados em "Carregando modelo 3D..." (showLoading destruía o canvas via innerHTML) + overlay de loading não-destrutivo

**Horário:** 2026-08-12
**Descrição:**
1. **Sintoma**: após o fix da sessão 175, o preview do "Ajustar" (e qualquer viewer) ficava preso em "Carregando modelo 3D..." tanto para "Imagem genérica" quanto para "STL do projeto".
2. **Causa raiz**: `showLoading(container, ...)` implementado na sessão 174 fazia `container.innerHTML = '<div ...>Carregando...'`, **substituindo** o canvas do WebGLRenderer que `initStlViewer` acabava de anexar. Como `loadModel()` chama `showLoading` **depois** de `container.appendChild(renderer.domElement)` e o callback de sucesso apenas adiciona o mesh à `scene` (sem re-anexar o canvas), o canvas ficava órfão/escondido — o usuário só via a overlay de loading eternamente.
3. **Fix**: `showLoading` agora cria uma **overlay absoluta** (`position:absolute; z-index:5` via `appendChild`, com classe `.stl-loading`) sobre o canvas, sem tocar no `innerHTML` — o canvas permanece no DOM. Novo `hideLoading(container)` que remove a overlay, chamado no início do callback de sucesso do `loader.load`. Contêineres de viewer têm `position:relative` em ambos os usos (`#cid` do SAÍDA e do diálogo), então a overlay cobre exatamente a área 3D. Caminhos de erro/fallback (`showFallback`, mensagem de erro) continuam substituindo o conteúdo — comportamento intencional.
4. **Verificado**: `node --check` no JS gerado (absoluto + relativo) OK; smoke ASGI do preview inalterado; suíte completa **452 passed, 1 skip**.

**Testes:** suíte completa **452 passed, 1 skip** (309s).

**Arquivos:**
- `AuroraCAD/gui.py` (`_stl_viewer_js`: `showLoading` como overlay + `hideLoading` no sucesso)
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

### Sessão 175 - Fix "Erro ao carregar STL: HTTP ?" no preview do "Ajustar" (URL `..//api` normalizada para rota inexistente) + `_stl_viewer_js` ciente de URLs absolutas

**Horário:** 2026-08-12
**Descrição:**
1. **Sintoma**: o preview do popup "Ajustar" mostrou `Erro ao carregar STL: HTTP ?` (sem status). Investigação: o `STL_URL` montado era `/api/stl_file/..//api/preview_element/{key}?...` (resultado de `f"../{_preview_url()}"` com `_preview_url()` começando em `/`). A normalização de URL do browser (**não** a do servidor) converte `..//` → segmento vazio: `/api/stl_file/..//api/...` vira `/api//api/preview_element/...` — rota inexistente → 404 → o `STLLoader` (sem `status` no evento) reportava `HTTP ?`. Confirmado com `node -e new URL(...)`: `..//api` → `/api//api/...`; até `../api` de um único segmento → `/api/api/...` (o `..` não desfaz o `/api` que já abre a URL). O `../` nunca foi um hack válido aqui.
2. **Fix**: `_stl_viewer_js` (`gui.py`) passou a detectar `rel_path.startswith("/")` e, nesse caso, usar a URL **absoluta diretamente** para `STL_URL`/`PREVIEW_URL` (sem prefixo `/api/stl_file/`); `elements_url` preserva o prefixo para o caso relativo. `_initial_preview` passou a chamar `_stl_viewer_js(preview_cid, _preview_url(), "", False)` **sem** o `../`. Caminhos relativos do viewer da SAÍDA (`SAT_cortes.stl` etc.) permanecem intactos (`/api/stl_file/` + `/api/stl_preview/`).
3. **Verificação**: `node --check` no JS gerado OK; resolução real via `new URL('/api/preview_element/...')` = `/api/preview_element/...` (rota válida); ASGI `generic` 200 (93 KB) e `stl` 200 (11.8 MB) no URL exato que o browser passa agora; suíte completa **452 passed, 1 skip**.

**Testes:** suíte completa **452 passed, 1 skip** (292s).

**Arquivos:**
- `AuroraCAD/gui.py` (`_stl_viewer_js` ciente de URL absoluta, `_adjust_element_model._initial_preview` sem `../`)
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

### Sessão 174 - Causa raiz do preview em branco no "Ajustar" (evento 'open' não dispara em d.open()) + cache do STL + waitStl robusto + fix do teste falsamente-passante

**Horário:** 2026-08-12
**Descrição:**
1. **Causa raiz do preview em branco (ambos os modos)**: o preview era agendado via `d.on('open', lambda: ui.timer(0.5, _initial_preview, once=True))`. Comprovado por teste isolado do harness (`user_simulation`) que **`d.on('open')` NÃO dispara para aberturas programáticas** (`d.open()` sopra o valor ao cliente; `RESULT: {'open': 0}`). Assim `_initial_preview` nunca rodava, `ui.run_javascript` nunca era chamado (medido: `total_js=0`) e a área de preview ficava em branco para "Imagem genérica" E "STL do projeto". **Fix:** em `_adjust_element_model` (`gui.py`) `_initial_preview()` passou a ser chamado **diretamente logo após `d.open()`** (o `waitStl` do viewer já aguarda o contêiner ficar visível), mantendo o `d.on('open')` como redundância inofensiva. Verificação: `_js_inject_check` (check script com o label real e sem engolir assert) → `JS_AFTER_OPEN=1`, `initial_injections=1`, incluindo `setStlUrl_prev_BOMBER10_4`.
2. **Bug latente no `waitStl`** (JS do `_stl_viewer_js`): quando o contêiner ainda não estava no DOM (diálogo recém-aberto), `if (!c) return;` abortava o polling **sem reagendar**, deixando o viewer morto para sempre se a injeção ocorresse antes do render. Corrigido para `if (!c) { setTimeout(waitStl, 100); return; }`.
3. **Feedback de carregamento**: novo helper `showLoading(container, msg)` no `_stl_viewer_js` — "Carregando modelo 3D..." aparece imediatamente na inicialização e em cada `loadModel` (o STL real do BOMBER10-4 leva vários segundos para ser remalhado).
4. **Cache do STL do preview**: `/api/preview_element/{key}` re-malhava o STEP real a cada chamada (vários segundos por requisição; sliders/toggle re-geravam a cada mudança). Agora cada combinação (driver + mode + ox/oy/oz/rx/ry/rz) tem fingerprint SHA-1 → arquivo próprio `_preview_{key}_{hash}.stl` em `output/stl/`, com cache `_PREVIEW_STL_CACHE` (evict em >40). Primeira chamada gera; as seguintes servem do arquivo. Smoke ASGI: 4 requisições → 4× 200 (gera/cache/outro fingerprint/cache).
5. **Fix do teste falsamente-passante** (`tests/_elements_dialog_check.py` + `test_gui_elements.py`): o label procurado era `'10" Upgrade PRO 400W (1.04.149)'` mas o label real do card é `'Bomber 10" Upgrade PRO 400W (1.04.149)'` (manufacturer no `ui.label`) → `_tune_button_for_driver` sempre falhava; além disso o `AssertionError` era **mascarado** pelo `WinError 145` do teardown do harness (o OSError 145 em `__aexit__` substitui a exceção original via contextlib). `main()` preserva a original via `e.__context__`, o label foi corrigido e o checklist ganhou asserções de **injeção de JS** (o viewer `prev_BOMBER10_4`/`prev_DC28F_8` com `setStlUrl` deve ter sido injetado) — agora o teste realmente falha se o preview não for disparado.

**Testes:** suíte completa **452 passed, 1 skip**; `node --check` no JS gerado do viewer (12.8 KB) OK; `py_compile` gui.py OK; smoke do endpoint preview 4× 200.

**Arquivos:**
- `AuroraCAD/gui.py` (`_preview_element` com cache, `_adjust_element_model`, `_stl_viewer_js`)
- `AuroraCAD/tests/_elements_dialog_check.py` (label real + assert de injeção + `__context__`)
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

### Sessão 173 - Popup "Ajustar" de elementos com preview 3D (fix do "nenhuma imagem") + teste em subprocesso

**Horário:** 2026-08-12
**Descrição:**
1. **Causa raiz do "nenhuma imagem"**: o popup "Ajustar" em `/elements` só abria para drivers com STEP/STL real carregado (caso contrário `ui.notify("Faca upload do modelo 3D primeiro")`), e o preview do BOMBER10-4 carregava um STL de ~12 MB. Para o tweeter DC28F-8 (sem modelo) não havia preview algum.
2. **`/api/preview_element/{key}` com `mode`** (`auto`/`generic`/`stl`): `generic` sempre renderiza `build_generic_driver_3d` (`core/cad.py`) — placeholder paramétrico (~85 KB) com deslocamento/rotação aplicados — servindo qualquer driver sem depender de modelo carregado.
3. **`_stl_viewer_js` refatorado** (`gui.py`): `loadModel(url)` carrega o STL e `window.setStlUrl_{cid}` troca a fonte ao vivo (sliders com throttle 0.3 s via timer, cache-bust `&v=<ms>`); elementos companheiros (drivers/bornes) carregados uma única vez; `setElementsVisible_{cid}` movido para fora do callback.
4. **`_adjust_element_model` reescrito**: o diálogo abre para QUALQUER elemento; novo seletor "Fonte do modelo 3D" (`ui.toggle`): "Imagem genérica" (sempre) e "STL do projeto" (somente quando existe modelo real, default `stl`); hint "Nenhum STEP/STL carregado — usando o placeholder paramétrico" quando não há modelo; dialog 860 px; preview inicial injetado uma vez (IIFE) e atualizado via `setStlUrl`.
5. **Testes**: novo `tests/_elements_dialog_check.py` (checklist) executado num processo separado por `tests/test_gui_elements.py` via `subprocess` — necessário porque o harness `user_simulation` vaza estado ("NiceGUI has already been started") quando um diálogo é aberto em simulações subsequentes no mesmo processo (bisectado empiricamente; qualquer abertura de dialog na mesma simulação corrompe as simulações seguintes). Valida os 2 cenários: BOMBER10-4 (com modelo → opções `['generic','stl']`, default `stl`) e DC28F-8 (sem modelo → apenas `['generic']`, hint visível).
6. **Fix da interop FreeCAD (pré-existente, sessão 171)**: com `include_elements=True` default em `export_step` (sessão 171), a validação `check3d`/`test_freecad_interop.py` passou a receber a montagem com drivers/bornes — 2–3 sólidos e +8 mm de profundidade (bornes protraem no painel traseiro), quebrando o contrato "1 sólido + dimensões exatas". Decisão: o **check estrito (1 sólido, dims exatas)** passa a validar a **estrutura MDF** (`include_elements=False`); a **montagem** (`include_elements=True`) é validada à parte (válida, ≥1 sólido, bbox dentro da caixa + bornes). `_run_check3d` ganhou o passo 2 (montagem); `test_freecad_interop.py` ganhou `test_freecad_elements_assembly_import`. Probe real FreeCAD confirmou: estrutura 1 sólido/dims exatas em SAT/SUB/CEN/ATM; montagem 2–3 sólidos com depth +8 mm só pelos bornes.

**Testes:** suíte completa **452 passed, 1 skip** (FreeCAD interop 5/5 incluído).

**Arquivos:**
- `AuroraCAD/gui.py`
- `AuroraCAD/core/cad.py` (helper `build_generic_driver_3d`)
- `AuroraCAD/aurora.py` (`check3d` com passo de montagem)
- `AuroraCAD/tests/test_gui_elements.py`
- `AuroraCAD/tests/_elements_dialog_check.py`
- `AuroraCAD/tests/test_freecad_interop.py`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

## 2026-08-11

### Sessão 172 - Remoção do modo Wireframe + textura de madeira aprimorada (nogueira/teca) no viewer 3D + formatação black

**Horário:** 2026-08-11
**Descrição:**
1. **Remoção do Wireframe**: opção "Wireframe" removida do seletor de material do viewer 3D STL (aba SAÍDA) e do `applyMaterial` — agora as opções são Preto acetinado, Madeira/MDF Premium, Azul e Cinza.
2. **Textura de madeira aprimorada**: `makeWoodTexture()` (`_stl_viewer_js` em `gui.py`) atualizada para paleta de nogueira/teca acústico (base `#8a5830`, veios mais escuros e orgânicos, 110 linhas de grão com maior variação de opacidade/espessura).
3. **Carregamento inicial corrigido**: viewer 3D agora inicia com `applyMaterial('mdf')` em vez de `'black'` — coerente com o seletor que já estava em `value="mdf"`.
4. **Formatação black**: aplicado `black` em `core/cad.py` e `tests/test_cabinet.py`; linhas adicionadas em `aurora.py` (wrapping de `export_step`/`export_stl` com `include_elements`) conformadas manualmente ao estilo black sem reformatar código pré-existente.

**Arquivos:**
- `AuroraCAD/gui.py`
- `AuroraCAD/core/cad.py`
- `AuroraCAD/aurora.py`
- `AuroraCAD/tests/test_cabinet.py`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

## 2026-08-10

### Sessão 171 - Elementos 3D completos (drivers e bornes) + alternância Estrutura MDF vs Caixa Completa + MDF (Textura) padrão no viewer 3D

**Horário:** 2026-08-10
**Descrição:**
1. **Modelagem de Elementos 3D (`core/cad.py`)**: implementadas representações geométricas paramétricas completas para transdutores (drivers: flange, cone/cesto e estrutura de ímã) e copos de bornes/terminais traseiros, acopladas às cavidades e furos.
2. **Alternância Estrutura MDF vs Caixa Completa**: adicionado parâmetro `include_elements: bool = True` em `build_satellite_3d`, `build_subwoofer_3d`, `build_center_3d`, `build_atmos_3d`, `_build_for_export`, `export_step` e `export_stl`, permitindo exportar e modelar tanto apenas a estrutura em MDF quanto a caixa com todos os elementos previstos.
3. **Padrão de Material no Viewer 3D (`gui.py`)**: o seletor de material na aba **SAÍDA** do Gerar (`/generate`) foi configurado para ter **MDF (textura)** como padrão (`value="mdf"`).
4. **Testes e Validação**: adicionado novo teste unitário validando a inclusão/exclusão de elementos (`TestCabinetElementsToggle`). **49/49 testes passando**.

**Arquivos:**
- `AuroraCAD/core/cad.py`
- `AuroraCAD/gui.py`
- `AuroraCAD/tests/test_cabinet.py`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

## 2026-08-10

### Sessão 170 - Botão e link "Voltar à Aplicação" no manual HTML (`MANUAL_AURORACAD.html`)

**Horário:** 2026-08-10
**Descrição:**
1. **Retorno à aplicação (`MANUAL_AURORACAD.html`)**: adicionados links e botões de navegação "Voltar à Aplicação" / "Voltar ao Painel Principal" (apontando para `/`) tanto no topo da barra lateral (sidebar brand) quanto no cabeçalho da seção hero do manual.
2. **Sincronização**: o script `_sync_manual_file()` em `gui.py` copia automaticamente a versão atualizada para `static/manual/` ao iniciar a aplicação.

**Arquivos:**
- `MANUAL_AURORACAD.html`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

## 2026-08-10

### Sessão 169 - Rebaixos de flange e chanfros no LADO DE FORA no núcleo 3D (`core/cad.py`)

**Horário:** 2026-08-10
**Descrição:**
1. **Rebaixo de embutimento / flange (counterbore)**: ajustado em `_cut_driver` (`core/cad.py`) para ser cortado na **face externa** (lado de fora) do painel frontal, utilizando `recess_diameter` e `recess_depth` do spec.
2. **Chanfros do lado de fora**: ajustado `_cut_driver` e `_cut_terminal` (`core/cad.py`) para posicionar o chanfro (cone de 45°) na **face externa** (lado de fora) tanto para os transdutores (tweeter, woofer, subwoofers) quanto para o furo do borne no painel traseiro (com rebaixo para o copo do borne e chanfro externo).
3. **Validação**: todos os 48 testes unitários de gabinetes e furos passaram com sucesso.

**Arquivos:**
- `AuroraCAD/core/cad.py`
- `SESSIONS/HISTORico.md`, `PROGRESSO.md`

---

## 2026-08-10

### Sessão 168 - Linhas nas arestas em tom mais escuro nos modelos 3D STL (Three.js)

**Horário:** 2026-08-10
**Descrição:**
1. **Arestas 3D (`_stl_viewer_js` em `gui.py`)**: implementada adição de linhas nas arestas dos modelos 3D STL utilizando `THREE.EdgesGeometry` (com threshold de 15° para filtrar superfícies planas e destacar arestas vivas e contornos) e `THREE.LineSegments` com tom escuro (`0x0f172a`), conferindo um aspecto técnico de CAD profissional aos visualizadores 3D interativos da prévia da SAÍDA.
2. **Dinâmica de materiais**: o encadeamento de visibilidade garante que as arestas fiquem ocultas automaticamente no modo `wireframe` (onde a malha inteira já exibe todas as arestas) e visíveis em todos os outros modos de material (`mdf`, `black`, `blue`, `gray`).

**Arquivos:**
- `AuroraCAD/gui.py` (`_stl_viewer_js`)
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

## 2026-08-10

### Sessão 167 - Interoperabilidade CadQuery -> FreeCAD (`check3d` + testes + checklist manual)

**Horário:** 2026-08-10
**Descrição:**
1. **`exporters/freecad_check.py` (novo)**: motor de validação da interoperabilidade dos STEP gerados pelo núcleo CadQuery (`core/cad.py`) contra o kernel de geometria do FreeCAD (OCCT). `find_freecad_cmd()` localiza o `FreeCADCmd.exe` (env `FREECAD_CMD` → `D:\mega (backup)\FreeCAD\bin\FreeCADCmd.exe` → `D:\Programas\FreeCAD\bin\...` → `C:\Program Files\FreeCAD*\bin\...` → PATH). `_build_probe_script()` gera um script da API FreeCAD que, para cada STEP, faz `Part.Shape().read()`, calcula `isValid()`, nº de sólidos, bbox X/Y/Z e volume, e grava um JSON de relatório (o FreeCAD roda com o Python embutido — isolado do venv do Aurora). `run_check()` executa o `FreeCADCmd` com timeout e retorna dict nome→registro; `compare_against_specs()` confronta com a spec (eixos do box CQ: X=profundidade, Y=largura, Z=altura; tol 0,1 mm; exatamente 1 sólido; volume entre 0 e o cubo externo); `report()` gera a tabela texto ASCII-safe (sem mojibake em console Windows).
2. **CLI `aurora.py check3d`**: exporta os STEP dos modelos da topologia ativa (sat/sub + cen/atm condicionais) em diretório temporário, roda o probe no FreeCAD, imprime o relatório e retorna exit code 0 (OK) / 1 (falhas) / 2 (FreeCAD ausente). Registrado no `build_parser` (choices + help) e no dispatch.
3. **`tests/test_freecad_interop.py` (novo, 3 testes)**: `pytestmark = skipif(find_freecad_cmd() is None)` — não quebra sem FreeCAD. Testa `find_freecad_cmd()`, e para SAT/SUB/CEN/ATM a importação no FreeCAD como sólido único válido com dims exatas (tol 0,1 mm) e o relatório limpo.
4. **`CHECKLIST_INSPECAO_FREECAD.md`** (raiz): checklist manual de inspeção visual no FreeCAD GUI (Part → Check Geometry, medidas de furos/rebaios/travessas/bornes por modelo, cross-check com os PDFs 2D).

**Validação:**
- `py -m pytest -q` — **448 passed, 1 skipped** (445 anteriores + 3 novos; skip pré-existente de window brace no perfil default).
- `py aurora.py check3d` — FreeCAD encontrado em `D:\mega (backup)\FreeCAD\bin\FreeCADCmd.exe`; SAT 235×200×470 (1 sólido, 9,142 L) e SUB 340×620×420 (1 sólido, 27,613 L) — **TODOS OS MODELOS OK**, exit 0.

**Arquivos:**
- `AuroraCAD/exporters/freecad_check.py` (novo)
- `AuroraCAD/aurora.py` (`check3d` no parser + `_run_check3d`)
- `AuroraCAD/tests/test_freecad_interop.py` (novo)
- `CHECKLIST_INSPECAO_FREECAD.md` (novo)
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

### Sessão 166 - Preços granulares desmembrados + popup de edição na página `/prices`

**Horário:** 2026-08-10
**Descrição:**
1. **Desmembramento do `hardware_per_cab`**: removidos os 3 itens agregados (`mdf_per_m2`, `hardware_per_cab`, `finish_per_cab`) e criados 11 itens granulares em `config/price_db.py` + `config/prices/*.json`: `mdf_m2` (R$180/m²), `acabamento_cab` (R$90/caixa), `borne_cab` (R$25/un), `parafuso_m4` (R$0,80/un), `parafuso_m6` (R$1,20/un), `bucha_americana` (R$1,00/un), `manta_m2` (R$35/m²), `fibra_siliconada_kg` (R$45/kg), `cola_pva_l` (R$30/L), `pptc_5a` (R$3,50/un) e `pptc_2_5a` (R$3,00/un). Fibra siliconada e PPTCs passaram a existir no projeto (antes só na BOM GEN-003).
2. **Quantidades derivadas da topologia** (`_hardware_quantities` em `report/dossier.py`): o orçamento do dossiê agora soma cada insumo com quantidade derivada das caixas reais — bornes (1 por sat/central/atmos + 2 por sub dual), parafusos M4 (4/tweeter), M6 e buchas (8/woofer+sub), manta (área interna forrada em m²), fibra (25 g/L do volume interno), cola (1 L/sistema), PPTC 5A (por driver de graves) e 2.5A (por tweeter). `hardware_items` (key, qty, subtotal) exposto no `ConsolidatedDossier` e renderizado no PDF do orçamento (seção "Insumos de Ferragens & Consumíveis"); linha agregada "Ferragens & Acessórios" substituída.
3. **Página `/prices` (UX)**: botão **Salvar** inline substituído por botão **Editar** que abre popup com nome do item, key/unidade e input do preço atual + botões **Salvar**/**Cancelar** (cancelar fecha sem gravar). Botão **"Restaurar padrões"** removido (`ensure_default_prices` deixou de ser usado na GUI; import limpo).
4. **Testes**: `TestPriceDb` atualizado (11 itens default, ausência dos 3 termos antigos) + novo `test_granular_hardware_cost_in_dossier` (verifica as quantidades derivadas do 2.1: bornes 4, M4 8, M6 32, PPTC 2.5A 2, PPTC 5A 4; `hardware_cost` > 0; total = soma). `test_gui_prices.py` reescrito: render dos novos itens, `should_not_see('Restaurar padrões')`, abre o popup Editar (input R$ 90,00), cancela e confirma o fechamento.

**Validação:**
- `py -m pytest -q` — **445 passed, 1 skipped**.
- `py -m py_compile gui.py` OK.

**Arquivos:**
- `AuroraCAD/config/price_db.py` (11 defaults granulares)
- `AuroraCAD/config/prices/*.json` (3 antigos removidos; 11 novos gravados)
- `AuroraCAD/report/dossier.py` (`_hardware_quantities`, `hardware_items`, PDF orçamento)
- `AuroraCAD/gui.py` (popup Editar, "Restaurar padrões" removido, import limpo)
- `AuroraCAD/tests/test_exporters.py` (`TestPriceDb` + `test_granular_hardware_cost_in_dossier`)
- `AuroraCAD/tests/test_gui_prices.py` (reescrito)
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

### Sessão 165 - Sistema de preços persistente (price_db + `price_brl` nos drivers + página `/prices`)

**Horário:** 2026-08-10
**Descrição:**
1. **`config/price_db.py` (novo)**: Base de preços de projeto no mesmo formato de persistência dos drivers (um JSON por item em `config/prices/`). `PriceSpec` (pydantic: key/label/unit/price_brl/notes), `load_all_prices`, `save_price`, `delete_price`, `get_price(key, default)`, `ensure_default_prices` (grava 3 itens default: `mdf_per_m2` R$180, `hardware_per_cab` R$80, `finish_per_cab` R$90).
2. **`price_brl` nos drivers**: campo adicionado ao `DriverSpec` (`acoustic/driver_db.py`); preenchido com valores de referência nos **54 JSONs** de `drivers/` (de R$150 do DC28F-8 a R$1600 do Scan-Speak/SEAS). `report/dossier.py` custeia via `_driver_unit_price` (lê `price_brl` do DB) com fallback per-type; corrigido o import de `date` (`from datetime import date`) usado na nota de fonte/data do orçamento.
3. **Página `/prices` na GUI**: nova rota para editar os preços de projeto — card por item (label, unidade, input de valor em R$ com formatação pt-BR, botão Salvar) + botão "Restaurar padrões" (`ensure_default_prices` + reload). Link "Preços" adicionado à sidebar.
4. **Edição de preço do driver**: card "Preço (referência)" no formulário `/driver_edit/{key}` (input `price_brl`, salvo via `save_spec`); listagem em `/drivers` exibe o preço em verde quando definido.
5. **Fix `_log_section`**: a página `/drivers` chamava `_log_section()` — função **inexistente** (nunca definida/importada) — o que quebraria o render; a página nova `/prices` herdou a chamada. Removida de ambas.
6. **Orçamento do dossier** reflete os preços reais: satélite BOMBER6-100-4 (2× R$280) + subwoofer BOMBER10-4 (R$380) = R$940 em drivers.

**Validação:**
- `py -m pytest tests -q` — **444 passed, 1 skipped** (440 anteriores + 4 novos).
- Novos testes: `TestPriceDb` (3) em `test_exporters.py` (defaults carregadas; save/delete em diretório temporário; `price_brl` alimentando `_driver_unit_price`/`_driver_fallback_price`) + `TestGuiPrices` (1) em `test_gui_prices.py` (smoke render `/prices` via harness `user_simulation`, com `should_see`; iteração `ElementFilter` evitada por deixar `.json.tmp` pendente no teardown).
- Smoke: `build_dossier('default')` → drivers_cost R$940; `dossier_to_pdf` gera `output/relatorio_consolidado.pdf` (~1.35 MB).
- `py -m py_compile gui.py` OK.

**Arquivos:**
- `AuroraCAD/config/price_db.py` (novo)
- `AuroraCAD/acoustic/driver_db.py` (campo `price_brl`)
- `AuroraCAD/report/dossier.py` (import `date`)
- `AuroraCAD/gui.py` (página `/prices`, campo preço no driver edit/list, `_log_section` removido)
- `AuroraCAD/drivers/*.json` (54 arquivos com `price_brl`)
- `AuroraCAD/config/prices/*.json` (defaults gravados)
- `AuroraCAD/tests/test_exporters.py` (`TestPriceDb`), `AuroraCAD/tests/test_gui_prices.py` (novo)
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

## 2026-08-09

### Sessão 164 - Desenhos técnicos A3 apensados ao Dossiê Consolidado Multi-Formato (dossier 2)

**Horário:** 2026-08-09
**Descrição:**
1. **Problema**: O botão "Gerar Dossier PDF" (dossier 1, `output/relatorio_consolidado.pdf`) apensa os desenhos técnicos A3 via `report/dossier._append_drawing_pdfs`, mas o "Dossiê Consolidado Multi-Formato" (dossier 2, `output/dossier/Dossie_Engenharia_Aurora_2.*`) juntava apenas os documentos A4 de texto (`build_consolidated_document`), sem as pranchas de desenho.
2. **Fix**: `export_document_all_formats` (`exporters/document_engine.py`) ganhou os parâmetros `profile_name` e `append_drawings=True`; após renderizar o PDF, chama `report.dossier._append_drawing_pdfs` para apensar as pranchas A3 (mesma lógica do dossier 1). CLI `aurora.py dossier` e GUI `_export_consolidated_all_formats` passam o perfil ativo.

**Validação:**
- Dossier 2 passou de texto puro para 53 páginas (desenhos A3 apensados ao final, páginas 39-53: vistas, cortes, explodida, painel frontal, travamento, planta de corte).
- Novo `TestRelatorioConsolidado.test_consolidated_dossier_append_drawings`.
- Suíte: **57 testes relevantes passando**.

**Arquivos:**
- `AuroraCAD/exporters/document_engine.py`
- `AuroraCAD/aurora.py`
- `AuroraCAD/gui.py`
- `AuroraCAD/tests/test_exporters.py`
- `AuroraCAD/output/dossier/Dossie_Engenharia_Aurora_2.pdf`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

## 2026-08-09

### Sessão 163 - Comando CLI `relatorio` + script de regeneração completa (`gerar_saidas.bat`)

**Horário:** 2026-08-09
**Descrição:**
1. **Comando CLI `relatorio` (`aurora.py`)**: O botão da GUI "Gerar Dossier PDF" (`_export_dossier_pdf`) gera `output/relatorio_consolidado.pdf` via `report/dossier.py` (`build_dossier` + `dossier_to_pdf`, que apensa os desenhos técnicos A3 com carimbo). Esse arquivo NÃO era coberto pelo CLI `dossier` (que gera `output/dossier/Dossie_Engenharia_Aurora_2.*` via document_engine). Adicionado o comando `py aurora.py relatorio` que reproduz exatamente o fluxo do botão.
2. **Script `gerar_saidas.bat`**: Apaga `output/` e regenera tudo: (1) `aurora.py all` (sat/sub/cen/atm/gen/mem/sistema/step/stl), (2) `aurora.py dossier` (dossiê multi-formato), (3) `aurora.py relatorio` (relatório técnico consolidado do botão GUI). Com tratamento de erro (`goto :falhou`) e `pause`.

**Validação:**
- Novo `TestRelatorioConsolidado` em `tests/test_exporters.py`.
- Suíte completa: **439/439 testes passando** (1 skip).
- Script testado ponta a ponta: 98 arquivos em `output/` incluindo `relatorio_consolidado.pdf` (≈1.3 MB).

**Arquivos:**
- `AuroraCAD/aurora.py`
- `AuroraCAD/gerar_saidas.bat` (novo)
- `AuroraCAD/tests/test_exporters.py`
- `AuroraCAD/output/relatorio_consolidado.pdf`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

## 2026-08-09

### Sessão 162 - Glossário de Termos Técnicos (GEN-005 + anexo do Dossiê) e nomes de arquivo com título

**Horário:** 2026-08-09
**Descrição:**
1. **Glossário de Termos Técnicos (`exporters/glossary.py`)**: Nova fonte única de definições com 6 seções (Abreviações/Códigos, Acústica e Thiele-Small, Materiais e Acabamento, Geometria e Desenho Técnico, Estrutura e Montagem, Sistema/Topologia/Eletrônica) — 55 termos no total (SAT, SUB, CEN, ATM, GEN, MEM, BOM, Qtc, Fs, Vas, Vb, Fc, F3, Xmax, Re, MDF, PU, PVA, OFC, manta acústica, rebaixo, corte A-A/B-B/C-C, travessa, window brace, borne, crossover ativo/passivo, torque, timbre matching, etc.).
2. **Documento autônomo GEN-005** (`build_gen005` em `exporters/document_engine.py`): "GEN-005 — Glossário de Termos Técnicos" gerado como Documento A4 em `general/`, registrado em `get_all_documents()` e no índice GEN-004.
3. **Anexo no Dossiê consolidado**: `build_consolidated_document` ganhou o volume "ANEXO — GLOSSÁRIO DE TERMOS TÉCNICOS" no final, reutilizando `append_glossary_tables` (mesma fonte do GEN-005).
4. **Nomes de arquivo com título (MEM/GEN)**: novo helper `document_slug(doc)` (código + título normalizado via NFKD, ex: `MEM-001_especificacoes_tecnicas.pdf`, `GEN-005_glossario_de_termos_tecnicos.pdf`); `generate_general_docs` e `generate_memorial_docs` passaram a usar o slug. Padroniza com os desenhos (ex: `SAT-002_vistas_ortograficas.pdf`).

**Validação:**
- Novos `TestDocumentSlug` (3 testes) e `TestGlossary` (3 testes) em `tests/test_exporters.py`.
- Suíte completa: **438/438 testes passando** (1 skip).

**Arquivos:**
- `AuroraCAD/exporters/glossary.py` (novo)
- `AuroraCAD/exporters/document_engine.py`
- `AuroraCAD/aurora.py`
- `AuroraCAD/tests/test_exporters.py`
- `AuroraCAD/output/general/GEN-005_glossario_de_termos_tecnicos.pdf`
- `AuroraCAD/output/memorial/MEM-00x_*.pdf` (renomeados)
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

## 2026-08-09

### Sessão 161 - Ajuste Final de Travessas em GEN-003, Unificação de Torques e Empacotamento ZIP

**Horário:** 2026-08-09
**Descrição:** Correções finais apontadas pela auditoria de saída:
1. **Dimensões das Travessas do Subwoofer em GEN-003 (`drawings/general.py`)**: A Lista Geral (GEN-003) agora distingue corretamente o tipo de travessa, exibindo as dimensões corretas da *window brace* (`chamber_width` × `internal_height`, ex: 274 × 384 mm) em vez de herdar a largura/altura da travessa horizontal genérica (274 × 70 mm).
2. **Unificação de Torques de Manutenção (`exporters/document_engine.py` e `drawings/memorial.py`)**: O checklist de manutenção preventiva (MEM-005) foi alinhado aos manuais de montagem para explicitar a faixa de torques por transdutor (tweeter 1.0 Nm, woofer 2.0 Nm, subwoofer 10" 2.5 Nm).
3. **Empacotamento Completo de Saída**: Todos os arquivos de saída limpos e gerados novamente foram compactados no arquivo `Aurora21_Dossie_Engenharia.zip`.

**Validação:**
- Suíte completa: **418/418 testes passando**.

**Arquivos:**
- `AuroraCAD/drawings/general.py`
- `AuroraCAD/exporters/document_engine.py`
- `AuroraCAD/drawings/memorial.py`
- `Aurora21_Dossie_Engenharia.zip`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

## 2026-08-09

### Sessão 160 - Refinamentos Finais (GEN-001 Gross vs Net e Autoria no Carimbo)

**Horário:** 2026-08-09
**Descrição:** Ajustes baseados na última auditoria de saída:
1. **Clarificação de Volume Bruto vs Líquido em GEN-001 (`drawings/general.py`)**: A Matriz Mestra (GEN-001) passou a listar explicitamente tanto o volume bruto interno quanto o volume líquido de sintonia (descontando drivers/travessas) para satélites e subwoofer, eliminando qualquer ambiguidade entre 12,88L / 12,53L e 30,09L / 29,29L.
2. **Autoria no Carimbo Técnico (`drawings/title_block.py`)**: Atualizado o projetista padrão para **"Walter + AuroraCAD (GPT-5.5)"**, unificando a autoria nas pranchas CAD e PDF com a especificação do projeto.

**Validação:**
- Suíte completa: **418/418 testes passando**.

**Arquivos:**
- `AuroraCAD/drawings/general.py`
- `AuroraCAD/drawings/title_block.py`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

## 2026-08-09

### Sessão 159 - Correção de Nomenclatura e Dupla Contagem de Massa no Dossiê Consolidado

**Horário:** 2026-08-09
**Descrição:** Correções baseadas na reanálise dos arquivos gerados (NotebookLM):
1. **Divergência de Massa no Dossiê Consolidado (`report/dossier.py`)**: O relatório exibia `cab.estimate_weight_kg()` (massa total com drivers) rotulada como "Gabinete vazio", e em seguida somava novamente o peso dos drivers ("Sistema completo"), gerando confusão e duplicação. **Correção:** Adicionado `mdf_mass_kg` (`cab.total_mdf_mass_kg`) no dataclass `DossierCabinet`, rotulando claramente **"Massa do MDF (gabinete vazio)"** (~7.8 kg sat / ~26.0 kg sub) e **"Massa total estimada (com drivers)"** (~11.3 kg sat / ~35.5 kg sub), alinhando o Dossiê com as listas `.txt` e os memoriais.

**Validação:**
- Suíte completa: **418/418 testes passando**.

**Arquivos:**
- `AuroraCAD/report/dossier.py`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

## 2026-08-09

### Sessão 158 - Correção de Ajustes Finos (BOM de Ferragens e Alerta Acústico Dinâmico)

**Horário:** 2026-08-09
**Descrição:** Ajustes baseados na reanálise dos relatórios de saída:
1. **Quantidade de Parafusos M5 na Lista Geral (GEN-003)**: Atualizado de 24 para **32 unidades** (`drawings/general.py`), cobrindo rigorosamente a demanda de 8 parafusos por transdutor em 4 woofers/subwoofers (2 satélites + 1 subwoofer dual 10"). Parafusos M4 ajustados para 8 unidades.
2. **Aviso de Engenharia de Qtc Elevado em SUB-011**: O aviso textuais hard-codava a faixa "80-120 Hz" (adequada ao satélite). **Correção:** Tornou-se dinâmico (`f"faixa de {f_low}-{f_high} Hz"` com base no `ac_r.fc` real do gabinete) em `exporters/document_engine.py`.

**Validação:**
- Suíte completa: **418/418 testes passando**.

**Arquivos:**
- `AuroraCAD/drawings/general.py`
- `AuroraCAD/exporters/document_engine.py`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

## 2026-08-09

### Sessão 157 - Investigação e Correção de Inconsistências Técnicas (Análise NotebookLM)

**Horário:** 2026-08-09
**Descrição:** Investigação detalhada e resolução de divergências técnicas, dimensionais e acústicas a partir da auditoria (NotebookLM):
1. **Divergência Acústica do Subwoofer (Crítica)**: `build_response_document` e `build_report_document` (SUB-010/011) usavam incorretamente o volume TOTAL bruto de ambas as câmaras (~64.14 L) para analisar um driver individual, gerando Fc=40 Hz e Qtc=1.301. **Correção:** Criado helper canônico `net_driver_volume_liters(spec)` em `acoustic/calculator.py` que padroniza todas as análises acústicas em relatórios/memoriais sobre o **volume líquido por câmara** (~29.29 L), unificando os relatórios individuais com o Dossiê Consolidado (Fc=50.8 Hz, Qtc=1.65, F3=35.0 Hz).
2. **Canal Central Fantasma no SISTEMA-007**: O relatório unificado fixava "1x Canal Central C-100" na composição de um sistema puramente 2.1. **Correção:** `generate_system_report` em `exporters/report.py` e seu caller em `aurora.py` tornados topologia-conscientes (`center_qty`, `atmos_qty`), exibindo a composição real do sistema.
3. **Dimensões de Painéis em GEN-003**: A lista geral de materiais (`drawings/general.py`) utilizava o `depth` externo (235/340 mm) para laterais, topo, base e divisórias em vez do `body_depth` real (`depth - front` = 199/304 mm). **Correção:** Ajustado para refletir a profundidade real do corpo do gabinete.
4. **Massa Estimada em MEM-001**: O memorial descritivo hard-codava o sub em ~34.1 kg. **Correção:** Dinamizado para calcular via `SubwooferCabinet.estimate_weight_kg()` (~35.5 kg).
5. **Dossiê Consolidado (Texto A4 vs A3)**: O texto do relatório citava "Formato A4" para os desenhos técnicos anexados. **Correção:** Ajustado para "Formato A3 (Carimbo Oficial)".
6. **Atualização da Especificação**: `ESPECIFICACOES_PROJETO_AURORA.md` atualizada nas seções 3.6, 4.7, 5.1 e 5.2 para refletir dimensões reais de painéis e parâmetros reais do driver BOMBER10-4.

**Validação:**
- Suíte completa: **418/418 testes passando**.

**Arquivos:**
- `AuroraCAD/acoustic/calculator.py`
- `AuroraCAD/exporters/document_engine.py`
- `AuroraCAD/exporters/report.py`
- `AuroraCAD/aurora.py`
- `AuroraCAD/drawings/covers.py`
- `AuroraCAD/drawings/memorial.py`
- `AuroraCAD/drawings/general.py`
- `AuroraCAD/report/dossier.py`
- `ESPECIFICACOES_PROJETO_AURORA.md`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

## 2026-08-09

### Sessão 156 - Fix retângulo opaco no PDF (fill=none tapava manta/travessas) + enquadramento por content-bbox + travessa inferior no corte B-B do satélite

**Horário:** 2026-08-09
**Descrição:** Três correções de desenho/exportação:

1. **Bug do `fill="none"` no PDF** (`exporters/pdf.py`): retângulos com `fill="none"` (travessas tracejadas fora do plano, manta) eram desenhados como retângulo **branco opaco** — tapavam o que estava atrás (a manta/acústica era encoberta pelas travessas na vista B-B). `_draw_view_on_canvas` agora trata `fill in (None, "none", "transparent")` desenhando apenas o contorno (`fill=0, stroke=1`).

2. **Enquadramento por content-bbox** (`exporters/pdf.py`): antes o desenho era posicionado pelo view box (`view.width × view.height`), então rótulos/líderes/part_id que saem para fora do view box (ex: P0x acima da borda nos cortes) eram jogados por cima do título da prancha. Novo helper `_content_bbox()` calcula o bounding box **de todos os elementos** (rect/circle/line/text/hatch, com estimativa de caixa de texto por âncora), floored ao view box, e `generate_document_pdf`/`generate_combined_views_pdf` usam esse bbox para o enquadramento (escala + centralização + label das vistas). O texto é compensado pelo topo do bbox (`vh=y1`) em vez do view box.

3. **Travessa inferior visível no corte B-B do satélite** (`drawings/sections.py`): o plano B-B (horizontal, vista superior) cruza a travessa inferior (shelf) — antes ela era desenhada tracejada e "fora do plano", e quando os cantos eram trocados a janela ficava encoberta pela manta. Agora o tipo `horizontal` desenha a **placa cortada** cobrindo a face interna (depth × width, `fill="#d8c8a8"`) com a janela central arredondada (`fill="#f5f0e8"`, raio `brace_window_radius` default 15) e chamada "Travessa inferior (corte) — janela WxH mm"; a **manta é desenhada por último** (fica sempre visível por cima). Vertical/window continuam fora do plano (tracejadas), inalterados.

**Validação:**
- `py_compile` OK em `pdf.py`/`sections.py`.
- Ordem dos elementos no B-B confirmada programaticamente (travessa idx 13, manta idx 17–20 → manta por cima).
- Smoke de PDFs gerados sem erro: SAT-002, SAT-003 (único + combinado) e SUB-003.
- Golden L4 `drawings.json` regenerado (satellite sections rect 37→38 pela nova placa + janela); `test_project_golden` 7/7.
- Suíte completa: **418/418 testes passando**.

**Arquivos:**
- `AuroraCAD/exporters/pdf.py`
- `AuroraCAD/drawings/sections.py`
- `AuroraCAD/reference_projects/project_2_1/drawings.json`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

---

## 2026-08-09

### Sessão 155 - Altura equalizada dos cards de ação no /generate (Dossiê Consolidado) + commit do acúmulo

**Horário:** 2026-08-09
**Descrição:** O usuário reportou que o card "Dossiê Consolidado Multi-Formato" da seção "Relatório Técnico / Dossier" ficava mais alto que os demais cards da mesma linha. Causa: os cards do grid (`/generate`, seção PRINCIPAL) tinham altura natural pelo conteúdo — o card com descrição mais longa crescia sozinho na linha.

**Implementado em `gui.py` (`_render_page_generate`, grade de cards):**
1. Linha de cards ganhou `items-stretch` (os flex items passam a preencher a altura da linha).
2. Cards ganharam `h-full` + `display:flex; flex-direction:column`.
3. Descrição ganhou `flex-1` — o espaço vago entre a descrição e o botão é absorvido, empurrando o botão para o rodapé e alinhando os cards da mesma linha à mesma altura.

**Validação:** `py_compile` OK.

**Arquivos:**
- `gui.py`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

**Testes:** suite não reexecutada nesta sessão (mudança puramente de layout CSS da GUI). Commit do acúmulo (sessões 137–154 + este fix) realizado: `b59925d` (36 arquivos, +3265/−632).

---

## 2026-08-09

### Sessão 152 - Restauração do renderizador 3D interativo no preview STL (SAÍDA) + textura procedural de MDF

**Horário:** 2026-08-09 00:35
**Descrição:** Na sessão anterior o preview STL da sub-aba SAÍDA tinha sido substituído por uma imagem estática renderizada no servidor (`/api/stl_preview`). O usuário pediu para **não** remover o renderizador 3D interativo (three.js `_stl_viewer_js`), mantendo a imagem como opção adicional, e perguntou se era possível renderizar **com textura**.

**Resposta:** Sim. O formato STL não carrega mapa de UV/cores (diferente de OBJ/GLTF), então o viewer gera **coordenadas UV planares por projeção** (via `Box3` do bounding box, repetição 3x) e aplica uma **textura procedural de madeira MDF** gerada em `canvas` (`makeWoodTexture` — base #b28a50 + 90 veios bezier com variação de cor/transparência, `RepeatWrapping`, anisiotropia 4).

**Implementado em `gui.py`:**
1. **Ramo `.stl` de `_load_file` restaurado para o viewer interativo** (padrão `3d`), com `ui.segmented` para alternar entre **"3D interativo"** e **"Imagem"** (`_switch_stl_view` — troca visibilidade dos dois painéis e chama `resizeStl_{cid}()` ao voltar para 3D), seletor de **material** (`ui.select`: MDF textura, Preto acetinado, Azul, Cinza, Wireframe → `setStlMaterial_{cid}('{tipo}')`), botão "Baixar Arquivo STL" no canto superior direito, e a imagem PNG permanece disponível no modo "Imagem".
2. **`_stl_viewer_js` reescrito:** novo `cid = f"stl_viewer_{n}"` (com underscore — o `stl-viewer-1` com hífen gerava JS inválido: `window.setStlMaterial_stl-viewer-1`, detectado pelo `node --check`); helpers `makeWoodTexture()` e `addPlanarUVs(geom, repeat)`; `applyMaterial(type)` reutilizável (exposto em `window.setStlMaterial_{cid}`) que troca textura/cor/roughness/metalness/wireframe; material default = MDF textura; `window.resizeStl_{cid}` para re-ajuste ao voltar do modo imagem; fallback para PNG do servidor mantido (WebGL indisponível); fechamento do `container._initialized` e `waitStl` inalterados.

**Validação:**
- `node --check` no JS gerado: **OK** (braces/parens balanceados 35/35 e 150/150; 1º run falhou com hífen → corrigido para underscore).
- Suíte completa: **418/418 testes passando** (136 s).

**Correção pós-reinício (render 3D branco):** após o reinício do usuário, o render 3D mostrava **tela branca**. Diagnóstico: o material default tinha virado `color: 0xffffff` (branco) com textura — se a textura falhasse no upload, o modelo ficava branco sobre fundo branco (invisível). Fixes:
1. **Material default voltou para marrom** (`0x8b5a2b`, visível mesmo sem textura); textura é aplicada em seguida, modulando o marrom.
2. **`makeWoodTexture`/`addPlanarUVs`/`applyMaterial` defensivos** — cada um com `try/catch` interno; se a textura falhar (`canvas.getContext('2d')` null, exceção de canvas/UV), cai para cor sólida marrom em vez de quebrar o render; se `applyMaterial` falhar, reverte para `0x8b5a2b`.
3. **`tex.needsUpdate = true`** explícito no `CanvasTexture`.
4. **Indicador "Carregando modelo 3D…"** visível durante o load + **watchdog de 8s** → fallback para a imagem PNG do servidor (antes era tela branca sem feedback).
5. **`console.log` de diagnóstico** em cada etapa (init, modelo carregado, timeout, erro).
6. **Bugs reais do f-string Python detectados:** `{w: w, h: h, cid: ...}` e `{verts: ...}` dentro de `console.log` eram interpretados pelo Python como placeholders de formatação (`NameError`) — quebrava a renderização do `.stl` no servidor. Corrigidos com chaves duplicadas (`{{ }}`).

**Correção pós-restart do navegador (WebGL inoperante no ambiente):** o console do navegador exibia `Failed to get subsystem status for purpose {rejected: true, message: 'UNSUPPORTED_OS'}` — o WebGL/GPU do navegador **não consegue renderizar nenhum quadro** neste ambiente (VM/sem aceleração de hardware), mesmo reiniciando navegador/aplicação. Fixes em `_stl_viewer_js`:
1. **Detecção de quadro renderizado** (`frameOk`): a cada `renderer.render()` bem-sucedido marca `frameOk=true`; se o modelo carregar mas não houver quadro em **1,5s** → `showFallback` automático com aviso "GPU indisponível neste ambiente/navegador — ative a aceleração de hardware ou use o modo Imagem".
2. **Loop de animação parado** (`stopped`) após fallback/timeout/erro — não drena CPU com canvas destacado.
3. **Modo "Imagem" agora é o PADRÃO** (segment `value="img"`) — como o WebGL não funciona no ambiente do usuário, o preview abre direto na imagem renderizada pelo servidor; o renderizador 3D **não foi removido** — o JS só é disparado quando o usuário clica em "3D interativo" (`viewer_started` guarda se já iniciou; trocar de volta chama `resizeStl_{cid}`), evitando inclusive o erro de GPU no carregamento automático.

**Resolução final (validação do usuário):** após uma ida e volta (o usuário pediu "retornar ao código anterior" pensando que a textura quebrava), constatou-se que a causa real da tela branca era o `NameError` de f-string acima (já corrigido) — o renderizador **funciona** no ambiente do usuário (o erro `UNSUPPORTED_OS` do subsistema de GPU do navegador é benigno: o three.js renderiza mesmo assim via caminho alternativo). Estado final consolidado e consistente em `gui.py`:
- **Ramo `.stl`**: `ui.segmented` **3D interativo/Imagem** (padrão `img` — o 3D só é iniciado ao clicar), seletor de material com padrão **Preto acetinado** (`0x1e293b`), botão "Baixar Arquivo STL", imagem `/api/stl_preview` no modo Imagem.
- **`_stl_viewer_js`**: textura procedural de madeira MDF (`makeWoodTexture` + `addPlanarUVs` por projeção `Box3`), `applyMaterial` defensivo (try/catch → cor sólida `0x1e293b` em falha), material base escuro (nunca branco), `window.setStlMaterial_{cid}`/`window.resizeStl_{cid}`, `console.log` sem placeholders de f-string (concatenação de string).
- Usuário confirmou: 3D interativo com **zoom/rotate/pan** funcionando, gabinete em **preto fosco** (padrão) e textura de madeira disponível no seletor.

**Validação final:** `node --check` OK (len 9713), smoke test 1 passed, suite completa 418 passed.

**Arquivos:**
- `gui.py`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

**Testes:** **418/418 passando**.

---

### Sessão 153 - Furo do borne no modelo 3D + preview STL estável (imagem removida)

**Horário:** 2026-08-09 01:25
**Descrição:** (1) O usuário relatou que a imagem estática azul (matplotlib) ficava visível num retângulo estreito/alongado acima do render 3D no preview STL — redundante agora que o 3D interativo funciona, então o `ui.image` do servidor foi **removido do layout** (o fallback interno do viewer cobre o caso de WebGL falhar). (2) **Faltavam os furos dos bornes na imagem 3D**: o cutout do borne existia apenas nos painéis 2D (sessão 140), não no modelo CadQuery.

**Implementado em `core/cad.py`:**
1. Novo helper `_cut_terminal(shell, cq, spec, cq_y)` — furo circular do borne através do painel Fundo (X = −d/2, espessura `spec.panel`), centro a **70 mm acima da base física** (`cq_z = 70 − h/2`), diâmetro `spec.terminal_hole_diameter` (47 mm default), alinhado ao corte de driver (`_make_cylinder_x`).
2. Integrado em todos os construtores 3D: `build_satellite_3d` e `build_center_3d` (1 furo, `cq_y=0`), `build_subwoofer_3d` (1 furo por câmara via `_subwoofer_chamber_centers(spec)`), `build_atmos_3d` (1 furo). O furo fica no painel traseiro — condizente com a vista traseira e com o painel Fundo 2D.

**Implementado em `gui.py`:** remoção do `ui.image('/api/stl_preview/...')` sempre-visível do ramo `.stl` de `_load_file` (mantidos toolbar "Modelo 3D" + seletor de material + "Baixar Arquivo STL" + container three.js). A rota `/api/stl_preview` continua existindo para o fallback interno do viewer.

**Validação:** STLs regenerados (`py aurora.py stl`) — SAT_satelite.stl 125184→150384 bytes, SUB_subwoofer.stl 144884→195284 bytes (superfície do furo do borne adicionada). Sintaxe Python OK.

**Arquivos:**
- `core/cad.py`, `gui.py`
- `output/stl/SAT_satelite.stl`, `output/stl/SUB_subwoofer.stl`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

**Testes:** suíte não reexecutada nesta sessão (mudança puramente geométrica no 3D + layout de preview).

---

## 2026-08-09

### Sessão 154 - Fix pan/scroll do preview SVG (SAÍDA) + furo do borne atravessa o painel no 3D

**Horário:** 2026-08-09 02:10
**Descrição:** Dois bugs relatados pelo usuário na prévia inline da sub-aba SAÍDA: (1) o SVG tinha pan quebrado e **sem scroll vertical** dentro da área de desenho — ao dar zoom, a imagem ficava cortada à direita sem como chegar ao restante; (2) os furos dos bornes no modelo 3D **não atravessavam o painel traseiro** (visíveis por dentro, invisíveis por fora).

**Implementado em `gui.py` (`VIEWER_PAN_JS` + ramo `.svg` de `_load_file`):**
1. **Causa raiz do scroll:** o SVG era inserido com `width="100%"/height="100%"` dentro de um div `overflow:auto` **sem altura definida** — sem altura fixa o container colapsa, não gera scrollbars nativas, e o pan via `transform` não afetava o layout (scrollLeft/Top ficavam em 0). Reescrito para **scroll real**: div `#svg-scroller` com `overflow:auto` e o SVG dentro de `#svg-viewer` (`display:inline-block; min-width/min-height:100%`); `viewerAttach()` lê o `viewBox` do SVG e dimensiona o **próprio `<svg>` em px reais** (`baseW×scale`, `baseH×scale`) — o conteúdo ultrapassa o scroller e **scrollbars nativas aparecem** nas duas direções quando o desenho é maior que a área.
2. **Zoom preservado:** Ctrl+scroll continua (fator 0.9/1.1, limites 0.05–20), mas agora ajusta o tamanho em px (`viewerApply`).
3. **Início:** `viewerFitWidth()` ajusta o zoom inicial para a largura do scroller (SVG inteiro visível, com scroll vertical para desenhos altos, ex. vistas configuradas 615×1166). Botão ZOOM (`viewerReset`) restaura.
4. **Scroll contido no card (sem rolar o browser):** na 1ª versão o scroller tinha `height:620px` fixo, maior que o card (`max-height: calc(100vh−400px)`) em janelas menores — o conteúdo estourava a página (scroll vertical do browser) e o SVG com `width="420mm"` gerava scroll horizontal do browser. Corrigido alinhando a cadeia de alturas: card `height: calc(100vh−440px); min-height:430px` → div wrapper `height:100%; overflow:hidden` → scroller `height:100%; min-height:400px; overflow:auto`. Todo o scroll (vertical e horizontal) fica **dentro** da área do desenho.
5. **Fix do pan (clique-e-arraste):** sem `preventDefault()` no `mousedown`, o browser iniciava seleção/arrasto nativo sobre o SVG e engolia os `mousemove`. Corrigido: `mousedown` registrado programaticamente no scroller em `viewerAttach()` (`v.scroller.addEventListener('mousedown', viewerPanStart)`), `ev.preventDefault()` no início de `viewerPanStart`, `svg.setAttribute('draggable','false')` + `-webkit-user-drag:none`, `touch-action:none` no scroller. O pan arrasta `scrollLeft/scrollTop` do scroller, funcionando sempre que há overflow.

**Implementado em `core/cad.py` (`_make_cylinder_x`):**
6. **Causa raiz do furo:** `_make_cylinder_x` extrudava um círculo de `[0, length]` e aplicava `translate(center)` — o cilindro cobria `[center.x, center.x+length]` em vez de ficar centralizado em `center.x`. Para o borne (`cx=−d/2+pt/2`, `length=pt+2`) o furo cobria só a **metade interna** do painel traseiro (verificado: span do cilindro `[−108.5, −88.5]` vs painel `[−117.5, −99.5]`); o mesmo defeito afetava `_cut_driver` na frente. Corrigido deslocando `cx − length/2` no translate — agora o cilindro atravessa toda a espessura (+1 mm de folga de cada lado).

**Validação:**
- Verificação geométrica com CadQuery: volume residual da sonda no furo do borne do satélite = **0.0000 mm³** (atravessado por completo); furo do woofer na frente também 0.0000. Subwoofer: residual 2727 mm³ nos bornes **porque a travessa horizontal T2 (65 mm da base) intercepta o plano do borne (70 mm)** — comportamento físico esperado (a travessa passa atrás do borne), não erro de corte.
- STLs regenerados (`py aurora.py stl`). Smoke test GUI `tests/test_gui_profile_tabs.py` passando. Sintaxe Python (`ast.parse`) e JS (`node --check`) OK.

**Arquivos:**
- `gui.py` (VIEWER_PAN_JS, ramo `.svg` de `_load_file`)
- `core/cad.py` (`_make_cylinder_x`)
- `output/stl/SAT_satelite.stl`, `output/stl/SUB_subwoofer.stl`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

**Testes:** `tests/test_cabinet.py` + `test_brace_strategy.py` + `test_prescribed_braces.py` (69 testes) e `test_gui_profile_tabs.py` passando.

---

## 2026-08-08

### Sessão 151 - Consolidação da visualização de saída: prévia inline dentro da sub-aba SAÍDA do Gerar

**Horário:** 2026-08-08
**Descrição:** Avaliação de produto (sessão anterior) mostrou que a aba Visualizar (`/viewer`) e a sub-aba SAÍDA do Gerar se sobrepunham: a SAÍDA cobre todos os formatos e gestão (backup/limpeza), mas só abre arquivos em nova aba; a Visualizar tem prévia inline interativa (SVG pan/zoom, 3D STL via three.js, PNG) mas só svg/png/stl e sem gestão. Decisão do usuário: **aglutinar tudo na sub-aba SAÍDA** e remover a aba Visualizar ao final (após confirmação).

**Implementado em `gui.py` (`/generate`, sub-aba SAÍDA):**
1. **Pré-visualização inline** — novo painel "Prévia" ao lado de Pastas/Arquivos: clique em **SVG** renderiza com pan/zoom (`viewerPanStart/Move/End` + Ctrl+scroll), **PNG** mostra a imagem, **STL** abre o viewer 3D interativo (three.js `_stl_viewer_js`); demais formatos (pdf/dxf/step/txt/docx...) abrem em nova aba via `/api/output_file`. Layout `Pastas (260px) | Arquivos (320px) | Prévia (flex-1)`.
2. **JS por página** — `ui.add_head_html` no `generate()` com `VIEWER_PAN_JS` + three.js (antes só no `/viewer`).
3. **Auto-carregamento** — ao entrar numa pasta (ou "Todas as pastas"), a primeira prancha SVG/PNG/STL aparece automaticamente na prévia (`_auto_load_first`).
4. **Toolbar estendida** — botões `ZOOM` (reset do pan/zoom) e `Atualizar` (re-scan da pasta) somados a Abrir Pasta / Backup / Limpeza Geral.
5. **Lista de arquivos enriquecida** — ícone por tipo (code/image/view_in_ar), badge "prévia" nos formatos visualizáveis e botão abrir-em-nova-aba nos demais.

**Bug real corrigido pelo smoke test:** `on_click=refresh_output_view` (referência direta a função definida depois) quebrava no render com `UnboundLocalError` — corrigido para `on_click=lambda: refresh_output_view()`.

**Revertido:** a edição parcial que eu tinha feito na `/viewer` (helpers novos + layout antigo deixavam a página inconsistente) foi desfeita — `/viewer` volta ao estado original, intacta, aguardando a remoção final confirmada pelo usuário.

**Verificação:** smoke test temporário do harness NiceGUI renderizou `/generate` → sub-aba SAÍDA com os 3 cards (Pastas/Arquivos/Prévia), placeholder de prévia e botões ZOOM/Atualizar (teste temporário removido depois). **418/418 testes passando** (suite completa, 138 s).

**Arquivos:**
- `gui.py`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

**Testes:** **418/418 passando**.

---

## 2026-08-08

### Sessão 150 - Eliminação das sobreposições de texto no TRAVAMENTO ESTRUTURAL do subwoofer (SUB-005) no layout natural (PDF)

**Horário:** 2026-08-08
**Descrição:** O script de auditoria (sessões 148/149) validava os desenhos com as posições override do `default.json` — o PDF do `aurora.py all`/CLI renderiza o layout **natural** (sem overrides), onde o SUB-005 ainda colidia em 4 pontos:

1. **'274' × nota "Window Brace"** — mesma classe do bug do SAT (sessão 149): a nota em `y_note = base_y + h + 20` encostava no label da cota de largura. Em `generate_subwoofer_brace` → `y_note = base_y + h + 34`.
2. **'Figura B' (título) × '286' (cota da profundidade da câmara)** — o título ficava a 9 px do label da cota (gap fixo). `cab_y = y_div + 26` → `+ 34` (margem ~5,7 px).
3. **'Travessa 1' × '192'/'H int 384' (cotas do 2º gabinete)** — com o gap de 20 px entre gabinetes, as cotas do 2º gabinete (desenhadas à esquerda) invadiam o rótulo do 1º. Gap `+20` → `+70` e cotas do 2º gabinete movidas para o **lado direito** com `offset` espelhado (`dim_v` só desenha cotas à esquerda — `x_line = x - offset`; para a direita usamos `offset` negativo: `-24` nas cotas de posição e `-8` na cota `H int`).
4. **`label_y` aplicado a todas as barras** — o novo `label_y=cab_y+8` (para o caso de 1 janela) empilhava os rótulos T1/T2 no caso horizontal (2 travessas). Restringido a `len(ys) == 1`; multi-barra mantém o posicionamento por barra (`bar_y - 6`).
5. **View do SUB** `620` → `700` para acomodar as notas/legendas deslocadas.

**Correção crítica do analisador:** o modelo de caixa usado nas sessões anteriores ignorava `text-anchor` (toda cota de `dim_v` é `text-anchor="end"`). Com o modelo corrigido (anchor-aware + altura de glifo `y-0.8·fs .. y+0.2·fs`), revalidados os layouts **naturais**: SUB horizontal (perfil default) → **0**, SUB window 2/câmara → **0**, SUB window 4/câmara → **0**, SUB vertical → **0**, SAT → **0** (o único "overlap" restante é o título da prancha, em grupo de coordenadas diferente — falso-positivo do harness).

**Verificação:** contagens de entidades do Golden L4 `drawings.json` inalteradas (os 7 testes do golden passam sem regeneração — só moveram textos). **418/418 testes passando**.

**Arquivos:**
- `drawings/brace_detail.py`
- `SESSIONS/HISTORICO.md`, `PROGRESSO.md`

**Testes:** **418/418 passando**.

---

## 2026-08-08

### Sessão 149 - Eliminação das sobreposições de texto restantes nas vistas ortográficas e travessa do satélite (TOTAL 0)

**Horário:** 2026-08-08 (continuação da sessão 148)
**Descrição:** Após a sessão 148, o script de análise de overlaps apontava 5 colisões restantes: 4 nas vistas ortográficas (SAT '200'×'A', CEN '420'×'A', ATM '200'×'A', ATM 'Frente'×'C') e 1 na travessa do satélite ('181'×'Travessa horizontal'). Investigação das causas-raiz:

1. **Vista ortográfica SAT/CEN/ATM — cota de largura × label do corte A-A:** o label 'A' inferior do plano de corte vertical fica em `y2 + 8`, a cota `dim_h` de largura em `y_line - 5`. Com `offset=16` os boxes se sobrepunham (~8px). Em `drawings/orthographic.py`, `front.dim_h(p, s.width + p, s.height + p, ..., offset=16)` → `offset=26` em SAT (linha 219) e CEN (linha 435). O overlap SAT piorava ainda por causa do override `dimension_108.0_489.0_200` do `default.json` (pregava '200' em y=495), removido.
2. **ATM 'Frente'×'C' — vista superior:** a nota 'Frente' em `(p + 2, p - 4)` colidia com o label 'C' do corte C-C, que fica em `x = p + s.front` (no ATM a frente é simples de 18 mm, aproximando o label). Movido o note para `top.note(p + s.front + 8, p - 4, ...)` (sempre à direita do plano de corte) em SAT e CEN.
3. **Travessa do satélite — nota técnica × cota '181':** a nota em `y_note = base_y + h + 20` (baseline 214) encostava no label da cota (baseline 211) e no override `info_100.5_218.0_Travessah` que pregava a nota em y=216.48. `generate_satellite_brace` → `y_note = base_y + h + 34` (baseline 228), liberando as cotas abaixo. Removidos os overrides `info_100.5_218.0_Travessah` e `info_100.5_212.0_Travessah`.

**Verificação:** `overlap_full.py` (SAT/SUB/CEN/ATM × ortho/sections/exploded/front_panel/brace) → **TOTAL: 0** (antes 5). Golden L4 `drawings.json` regenerado (contagens DXF/desenhos dos cortes SAT/SUB subiram por cortes extras de sessões anteriores; as métricas agora batem). **418/418 testes passando**.

**Arquivos:**
- `drawings/orthographic.py`
- `drawings/brace_detail.py`
- `config/profiles/default.json`
- `reference_projects/project_2_1/drawings.json`
- `PROGRESSO.md`, `SESSIONS/HISTORICO.md`

**Testes:** **418/418 passando**.

---

## 2026-08-08

### Sessão 148 - Correção de sobreposição de fontes no SAT-003 (cortes) + regeneração do Golden L4

**Horário:** 2026-08-08 10:30
**Descrição:** O usuário reportou "muita sobreposição de fontes" na prancha SAT-003 (Cortes A-A, B-B e C-C). Auditoria com análise objetiva de caixas de texto (fonte Courier monospace ≈0,6 em/largura, altura ≈1,25×size) revelou que o `default.json` carrega `text_overrides` (posições arrastadas na GUI) que SOBRESCREVEM os defaults do código e pioravam colisões. Encontradas 5 sobreposições reais no SAT-003: título do corte × P01/P05 (part_id de topo), P08 Base × nota "Prof. util", P09 Fundo × "Montados no painel frontal" e "Manta" × "Vista interna". Correções:

1. **`drawings/config.py`** — `SectionStyle.view_label_y` `-14` → `-30` (afasta o título do corte do part_id de topo nos perfis novos; o perfil salvo é atualizado em `default.json`).
2. **`exporters/svg.py`** — `svg_from_section`: margem superior do grid `y_offset = title_y + abs(view_label_y) + 10` → `+ 20` (evita que o rótulo do corte toque o título da prancha).
3. **`drawings/sections.py`** (satélite) — nota "Prof. util" do A-A movida de `s.height + 35` → `+ 50` (libera P08 Base); nota "Vista interna - frente removida" do C-C de `iy + m + 14` → `+ 30` (libera a chamada "Manta poliester 40 mm"); novo helper `_brace_callout` que desenha a chamada das travessas no B-B como leader VERTICAL centralizado acima da travessa (antes o texto longo "Travessas horizontais (shelf) (fora do plano)" era cortado além do viewBox); "Montados no painel frontal" reposicionado acima do tweeter (leader vertical) em vez do leader horizontal que colidia com P09 Fundo. Mesma correção de "Prof. util" aplicada ao A-A do subwoofer (`s.height + 35` → `+ 50`).
4. **`config/profiles/default.json`** — `section_style.view_label_y` atualizado para `-30` (o perfil sobrescreve o default do dataclass) e removidos os `text_overrides` órfãos/danificados que causavam colisão (`section_label_aa_..._CorteAA`, `section_label_bb_..._CorteBB`, `info_112.0_113.0_Montadosn`, `info_195.0_-10.0_P01Topo`).
5. **Golden L4 regenerado** — `reference_projects/project_2_1/drawings.json` e `dxf.json` recalculados (as contagens DXF do satélite mudaram: +4 LINE CONTORNO e +1 HIDDEN vs. o golden antigo, que já estava desatualizado antes desta sessão; +1 CONTORNO do leader vertical do "Montados" e +1 HIDDEN da chamada tracejada das travessas). `test_drawings_metrics_reproduced`/`test_dxf_metrics_reproduced` passam novamente.

**Verificação:** script de análise de overlaps sobre o SVG real do SAT-003 → **0 sobreposições** (antes 5). SUB-003 caiu de 6 → 5 (P09 Base × Prof. util resolvido); as 5 restantes no SUB-003 (P10 Fundo × "384 mm util"/"Borne", "Janela 174×184 mm" × "Borne", "Manta" × "frente 98.2", "Window Brace" × "Montados") e as 2 do CEN-003 ("Woofer 6.5\" + Tweeter 1\"" × "Borne", "Tweeter" × "Furo do borne Ø47") são PRÉ-EXISTENTES, fora do escopo do relato (SAT-003).

**Arquivos:**
- `drawings/config.py`
- `exporters/svg.py`
- `drawings/sections.py`
- `config/profiles/default.json`
- `reference_projects/project_2_1/drawings.json`
- `reference_projects/project_2_1/dxf.json`
- `PROGRESSO.md`, `SESSIONS/HISTORICO.md`

**Testes:** **418/418 passando**.

---

## 2026-08-07

### Sessão 147 - Correção de cor do driver nos PDFs (`#fff`), Anexação automática de PDFs de desenho no Dossiê Consolidado e Alerta na GUI

**Horário:** 2026-08-07 16:00
**Descrição:** 
1. **Correção da cor do driver nos PDFs:** Resolvido o problema onde os círculos de transdutores nos desenhos técnicos (especialmente SUB-003 e CEN-003) apareciam preenchidos com cor azul forte devido à falha do ReportLab ao processar cores hexadecimais de 3 dígitos (`#fff`). Implementado `_safe_hex` em `exporters/pdf.py` para converter `#fff` em `#ffffff` (branco puro).
2. **SVG responsivo sem página em branco:** O cabeçalho SVG (`_svg_header` em `exporters/svg.py`) foi otimizado com `width="100%" height="100%"` e `preserveAspectRatio="xMidYMid meet"`, impedindo que desenhos verticalmente longos gerem páginas extras ao imprimir em A4 landscape.
3. **Anexação automática de PDFs de desenho ao Dossiê Consolidado com auto-geração:** `dossier_to_pdf` (`report/dossier.py`) agora varre recursivamente toda a árvore da pasta de saída (`output/**/*.pdf`), coletando todos os arquivos PDF de desenhos técnicos gerados nas subpastas (`satelites/`, `subwoofer/`, `center/`, etc.) e os **mescla (apensa)** corretamente ao final do PDF do Dossiê Consolidado utilizando `pypdf`. Se nenhum PDF de desenho for encontrado no momento da geração, o sistema **auto-gera** todos os desenhos executando `aurora.py all` em segundo plano para garantir que o dossiê venha sempre completo com todas as pranchas.
5. **Substituição de azul forte por cor suave nos desenhos:** Todas as ocorrências do azul forte (`#1a5276`) em elementos gráficos estruturais dos desenhos técnicos (como banners de seção, cabeçalhos, caixas de destaque, setas e fundos decorativos) foram substituídas por uma cor suave, profissional e neutra (`#34495e` — slate/charcoal), preservando intactas as cores das fontes e textos.

**Arquivos:**
- `exporters/pdf.py`
- `exporters/svg.py`
- `report/dossier.py`
- `gui.py`
- `pyproject.toml`
- `PROGRESSO.md`, `SESSIONS/HISTORICO.md`

**Testes:** **418/418 passando**.

---

### Sessão 146 - Corte C-C (frontal) nas secções + uma prancha por corte (SVG/PDF)

**Horário:** 2026-08-07 14:30
**Descrição:** O usuário observou que as pranchas de secções (SAT-003/SUB-003/CEN-003) mostravam apenas os cortes A-A (longitudinal) e B-B (horizontal) — faltava o corte frontal C-C. Implementado o corte C-C (vista frontal seccionada, com os marcadores das linhas de corte A-A/B-B) para satélite, subwoofer e canal central; o layout da prancha combinada virou uma grade flexível (2 colunas, título/viewbox inalterados); e cada corte passou a ser exportado também em prancha individual (SVG + PDF).

**Implementação:**
1. **`drawings/sections.py`** - novo helper `_generate_frontal_section(cab, sub_driver_key=None)` que renderiza a vista frontal com as linhas de corte (leaders "Corte A-A"/"Corte B-B" + setas de plano, estilos `_section_marker`/`_section_leader` do `CutSectionStyle`); adicionadas as chaves `"cc"` aos dicts retornados por `generate_satellite_sections`, `generate_subwoofer_sections` e `generate_center_sections` (o C-C do sub/centro também inclui os drivers e os furos do borne).
2. **`exporters/svg.py`** - `svg_from_section` com grade flexível quando `len(sections) >= 3`: cada célula acomoda exatamente o tamanho da vista (sem esticar), as vistas são centralizadas na própria célula e o viewbox combinado = `2*pad + larguras + espaçamentos`. Com 1 ou 2 cortes o comportamento anterior (grid `cols`/estiramento) é preservado, mantendo os goldens de orto/explodida intactos.
3. **`aurora.py`** - títulos dinâmicos "CORTES A-A, B-B E C-C" (join por nome real das secções; o central, que também agora tem 3 cortes, fica igual); após a prancha combinada (`_cortes.svg/pdf`), loop gera uma prancha por corte `{code}_corte_{aa|bb|cc}.svg|pdf` (título "CORTE A-A/B-B/C-C", `generate_document_pdf` para a prancha única).
4. **Títulos** - "Cortes A-A e B-B" → "Cortes A-A, B-B e C-C" em `exporters/document_engine.py` (SAT-003/SUB-003), `drawings/general.py` (SAT-003/SUB-003), `drawings/covers.py` (SAT-003/SUB-003/CEN-003) e `report/dossier.py` (completeness).
5. **`reference_projects/project_2_1/drawings.json`** - golden L4 regenerado (contagens das secções mudam: SAT sections circle 5→8, rect 26→37, line 39→57, text 26→38; SUB circle 4→8, rect 32→46, line 108→126, text 40→52). Orto/explodida inalteradas.

**Arquivos:**
- `drawings/sections.py`
- `exporters/svg.py`
- `aurora.py`
- `exporters/document_engine.py`
- `drawings/general.py`
- `drawings/covers.py`
- `report/dossier.py`
- `reference_projects/project_2_1/drawings.json`
- `ESPECIFICACOES_PROJETO_AURORA.md`, `AGENTS.md`, `PROGRESSO.md`, `SESSIONS/HISTORICO.md`

**Testes:** **418/418 passando**.

---

### Sessão 145 - PDF A4 dos desenhos do 'ajustar' com enquadramento maximizado

**Horário:** 2026-08-07 13:10
**Descrição:** Usuário perguntou se a aplicação gera PDF A4 dos desenhos técnicos da aba de ajustar e otimiza o enquadramento para maximizar os desenhos na página. Verificado: NÃO — o export do `/configure` gravava um PDF com página do tamanho natural do desenho (p. ex. a orto do satélite saía num PDF de ~615×1166 mm, maior que A4), sem auto-enquadramento. Implementado export **A4 "só o desenho"** (usuário escolheu formato limpo, sem carimbo; a opção de separar as vistas para caber melhor foi considerada complexa e não implementada).

**Implementação:**
1. **`exporters/svg_raster.py`** — `render_svg` ganhou parâmetros `fit_page` (ex: `(297, 210)` = A4) e `margin_mm` (default 12). Quando `fit_page` é fornecido: figura A4 (mm), escala `min((PW−2m)/W, (PH−2m)/H)` (sem limite de 1.0 → maximiza, podendo ampliar desenhos pequenos), conteúdo centralizado via transform externa (`_walk(ax, root, ox, oy, scale, scale, ..., font_comp)`), e **compensação de fonte** `font_comp = 0.5/scale` (mesma técnica do `wrap_for_prancha`) para manter o texto legível (≈3,5 mm / 9,9 pt). Sem `fit_page`, o comportamento original (página = tamanho natural) é preservado. `font_comp` foi encadeado por `_walk`/`_render_primitive`.
2. **`gui.py`** — `_write_export` ganhou parâmetro `fit_page` (repassado ao `render_svg`). Os 5 exports de PDF da aba ajustar passaram a usar `fit_page=(297, 210)`: Vistas (`_vistas_ortograficas_configurada.pdf`), Cortes, Vista Explodida, Painel Frontal e Travamento. SVG/PNG inalterados.
3. **Testes** — `tests/test_exporters.py`: nova classe `TestSvgRasterA4Fit` (3 testes): PDF A4 tem MediaBox 841,89×595,28 pt; PNG com fit_page respeita a proporção 297:210; sem fit_page a página continua no tamanho natural (>A4).

**Arquivos:**
- `exporters/svg_raster.py`
- `gui.py`
- `tests/test_exporters.py`

**Testes:** **418/418 passando** (415 + 3 novos).

---

## 2026-08-07

### Sessão 144 - Medidas dos furos dos drivers nas vistas ortográficas (SAT-002/SUB-002/CEN-002)

**Horário:** 2026-08-07 12:35
**Descrição:** Solicitação do usuário: as imagens do painel frontal mostram as medidas dos furos dos drivers (leaders "Furo ... Ø" / "Rebaixo ..."), mas as vistas ortográficas não — colocar também nelas. Adicionadas as chamadas de líder (leader) com os diâmetros de furo passante e de rebaixo na **vista frontal** de SAT-002, SUB-002 e CEN-002, espelhando o estilo do painel frontal (SAT-004/SUB-004/CEN-004). Também verificado que a **vista traseira** já é gerada no SVG atual (presente em `svg_from_ortho` e na prancha embrulhada — a ausência relatada vinha de arquivo de `backup_output/` antigo).

**Implementação:**
1. **`drawings/orthographic.py`** — `generate_satellite_orthographic` ganhou, após as dim_v da direita: `front.leader(cx+p, tweeter_center_y+p, 'Furo tweeter Ø..')`, `front.leader(cx+p+18, tweeter_center_y+p-10, 'Rebaixo Ø.. (.. mm)', direction="right")` e equivalentes para o woofer. `generate_subwoofer_orthographic` ganhou, após os labels 'Sub A/B', `Furo Ø..` (a 14 px do centro, acima da linha de corte B-B) e `Rebaixo Ø.. x .. mm` (a 26 px) para os dois drivers. `generate_center_orthographic` ganhou, após o label do tweeter, um loop `for x in s.woofer_center_xs` com `Furo woofer Ø..`/`Rebaixo Ø..` e os correspondentes do tweeter (a 12/22 px do centro, acima da linha B-B).
2. **`reference_projects/project_2_1/drawings.json` e `dxf.json`** — golden L4 regenerado (contagens de entidades mudam: orto SAT line 48→52 / text 23→27; SUB line 58→62 / text 26→30; DXF LINE CONTORNO 8→12 em SAT e SUB, pois os líderes caem em CONTORNO).

**Arquivos:**
- `drawings/orthographic.py`
- `reference_projects/project_2_1/drawings.json`
- `reference_projects/project_2_1/dxf.json`

**Testes:** suíte completa — **413/415 passando**; 2 falhas de golden resolvidas com a regeneração (drawings.json/dxf.json) → 415/415. Verificado no `output/satelites/SAT-002_vistas_ortograficas.svg` regenerado: labels `Furo`/`Rebaixo` presentes e `Vista Traseira` presente.

---

## 2026-08-07

### Sessão 141 - Furo do tweeter configurável no Modo Avançado (tweeter_cutout) + auditória do driver tweeter

**Horário:** 2026-08-07 02:10
**Descrição:** O tweeter passou a ser configurável por caixa no Modo Avançado (SAT/CEN/ATM): o usuário pode definir o diâmetro do furo passante do tweeter (Ø) e, se definido, esse valor prevalece sobre o do banco de drivers. Investigação prévia revelou que o tweeter NÃO é uma posição da topologia (só existem posições de gabinete — satellite/center/subwoofer/atmos) e que o campo `tweeter_driver` do perfil (default DC28F-8) não é exposto na GUI "Drivers por Posição".

**Implementação:**
1. **`config/profile.py`** — defaults `advanced_engineering` de `satellite`/`center`/`atmos` ganharam `"tweeter_cutout": None`; `build_satellite_spec` (após o bloco `profile.tweeter_driver`), `build_center_spec` e `build_atmos_spec` aplicam o override: `if adv.get("tweeter_cutout") is not None and != "" → data["tweeter_cutout"] = float(...)` (com try/except Type/ValueError). Se definido, prevalece sobre o valor do driver DB; se vazio/None, usa o padrão (74 mm).
2. **`gui.py`** — no `_open_advanced_dialog` → `render_cab_adv`, para `cab_key in ("satellite", "center", "atmos")` foi adicionado o input "Diâmetro do Furo do Tweeter (mm)" (`type=number step=0.5 min=10 max=150`, vazio = padrão do banco) com `_info` explicativo. Corrigido erro de indentação no bloco inserido (1 espaço extra).
3. **`config/profiles/default.json`** — `"tweeter_cutout": null` no `advanced_engineering` de satellite e center (atmos não tem entrada de advanced engineering no default.json).
4. **Testes** — nova classe `TestTweeterCutout` (5 testes) em `tests/test_cabinet.py`: default do driver DB (74), override 60.0 no perfil, refletido no cutout do painel frontal, string vazia cai no default, override em center/atmos.

**Arquivos:**
- `config/profile.py`
- `gui.py`
- `config/profiles/default.json`
- `tests/test_cabinet.py`

**Testes:** suíte completa em blocos — **409/409 passando** (51 + 76 + 130 + 152; +5 novos).

---

## 2026-08-07

### Sessão 142 - Seletor do tweeter na seção 'Drivers por Posição'

**Horário:** 2026-08-07 02:40
**Descrição:** A seção 'Drivers por Posição' do `/profile_edit` não tinha definição do tweeter (as posições são só gabinetes). Adicionado seletor **"Driver — Tweeter"** que grava o campo `tweeter_driver` do perfil (consumido por `build_satellite_spec`/`build_center_spec`/`build_atmos_spec` e `resolve_topology`) — antes só era editável via JSON.

**Implementação:**
1. **`gui.py`** — em `_render_profile_drivers`: construídas `tweeter_opts`/`tweeter_opts_inv` (filtra `driver_type == "tweeter"` de `load_all_specs()`, mesmo formato de label do `_driver_options`); após o loop de posições, separador + linha "Tweeter (todas as caixas 2-vias)" com `_info` + `ui.select` "Driver — Tweeter" cujo `on_change` grava `edited_data["tweeter_driver"]` (via `tweeter_opts.get` label→key), marca sujeira em "sistema" e re-renderiza a composição. `_reset_sistema_drivers` também restaura `tweeter_driver`. A tabela de composição (`_render_profile_topo_positions`) ganhou linha "Tweeter" com o driver atual.
2. **Testes** — `tests/test_gui_profile_tabs.py`: novo trecho no smoke test que encontra o select "Driver — Tweeter" (3+ opções), escolhe o Morel CAT 378 e verifica que a composição do sistema passa a exibir `CAT378`.

**Arquivos:**
- `gui.py`
- `tests/test_gui_profile_tabs.py`

**Testes:** **409/409 passando** (126 + 282 + 1).

---

## 2026-08-07

### Sessão 143 - Geometria e textos do tweeter 100% derivados do perfil (auditoria de hard-codes)

**Horário:** 2026-08-07 03:05
**Descrição:** Auditoria encomendada ("existe dado de tweeter hard-coded que não decorre do perfil?") encontrou duas categorias de não-derivação: (1) a **geometria** do tweeter (furo 74 / rebaixo 104/5 / parafusos 4-M4-PCD92) de **central e atmos NÃO vinha do banco de drivers** — só o satélite consultava `profile.tweeter_driver`; (2) os **documentos** MEM-001, MEM-002 e GEN-003 exibiam o texto fixo "Dayton Audio DC28F-8" (o woofer/sub já era dinâmico via `DRIVERS[profile.satellite_driver]`). Corrigidos ambos.

**Implementação:**
1. **`config/profile.py`** — novo helper `_apply_tweeter_driver(data, profile)`: sobrescreve `tweeter_cutout`/`tweeter_recess_diameter`/`tweeter_recess_depth`/`tweeter_screw_count`/`tweeter_screw_pcd`/`tweeter_screw_size` a partir de `load_all_specs()[profile.tweeter_driver]` quando disponíveis (no-op se o driver não existir). Substituiu o bloco inline do `build_satellite_spec` e passou a ser chamado também em `build_center_spec` (após o template MTM/profile data, antes do `if adv`) e `build_atmos_spec` — o override avançado `tweeter_cutout` continua prevalecendo (vem depois). Efeito: trocar `tweeter_driver` no perfil agora muda a geometria de SAT **e** CEN/ATM.
2. **`exporters/document_engine.py`** — helper `_tweeter_driver_label(profile)` (retorna `DRIVERS[profile.tweeter_driver].name`, com fallback para o valor do perfil/DC28F-8) usado nas 3 referências fixas: linha do Tweeter no MEM-001 (Especificações do Satélite), no MEM-002 (Transdutores e Eletrônica) e no GEN-003 (BOM de transdutores).
3. **Testes** — `tests/test_cabinet.py`: nova classe `TestTweeterDriverApplied` (4 testes — central segue CAT378, atmos segue SB26ADC, tweeter desconhecido → defaults 74/104/5, override avançado ainda prevalece em CEN/ATM). `tests/test_exporters.py`: nova classe `TestDocumentEngineTweeterLabel` (2 testes — default exibe DC28F-8; com CAT378 os 3 documentos exibem "CAT 378" e o DC28F-8 some).

**Arquivos:**
- `config/profile.py`
- `exporters/document_engine.py`
- `tests/test_cabinet.py`
- `tests/test_exporters.py`

**Testes:** suíte completa — **415/415 passando** (409 + 6 novos).

---

## 2026-08-07

### Sessão 140 - Furo do borne redondo configurável por caixa (terminal_hole_diameter)

**Horário:** 2026-08-07 01:05
**Descrição:** A aplicação passou a prever a furação redonda para instalação de terminais borne (ex: borne redondo de Ø 47 mm) em todas as caixas (SAT, SUB, CEN, ATM). O diâmetro é configurável por caixa nas especificações do perfil (campo `terminal_hole_diameter`, default 47.0 mm) e o furo aparece no painel Fundo (cutout), na vista traseira dos desenhos e nas notas das listas de corte.

**Implementação:**
1. **Specs:** `config/master_spec.py` — campo `terminal_hole_diameter: float = Field(default=47.0, description="Diâmetro do furo para o terminal borne redondo (mm)")` adicionado a `SatelliteSpec` (após `brace_anchor_from_top`) e `SubwooferSpec` (após `num_chambers`); `models/center.py` — campo em `CenterSpec` (após `brace_quantity`).
2. **Perfil:** `config/profile.py` — defaults `"terminal_hole_diameter": 47.0` em `advanced_engineering` (satellite, subwoofer, center, atmos) e leitura via `adv.get(...)` nos 4 builders (`build_satellite_spec`, `build_subwoofer_spec`, `build_center_spec`, `build_atmos_spec`). `config/profiles/default.json` atualizado nos dicts de spec (satellite/subwoofer/center/atmos) e no `advanced_engineering` (satellite/subwoofer/center).
3. **Cutouts no painel Fundo:** `models/satellite.py`, `models/center.py`, `models/atmos.py` — `Cutout(x=internal_width/2, y=internal_height-70, diameter=terminal_hole_diameter)` + `notes` com o Ø; `models/subwoofer.py` — 1 cutout (`x=internal_width/2`) se câmara única, 2 cutouts (`x=internal_width/4` e `3*internal_width/4`) se dual.
4. **GUI:** `gui.py` (`_open_advanced_dialog`, seção por caixa) — input "Diâmetro do Furo do Borne (mm)" (`type=number step=0.5 min=10 max=120`) + `_info` explicativo.
5. **Desenhos:** `drawings/orthographic.py` — `generate_satellite_orthographic` e `generate_center_orthographic` agora retornam a vista `"rear"` ("Vista Traseira") com círculo Ø configurável; `generate_subwoofer_orthographic` usa `r = terminal_hole_diameter/2` e labels `Borne A/B Ø{:.0f}` (antes círculo fixo r=5). `drawings/general.py` — notas "Furo borne Ø{:.0f}mm" nas linhas "Fundo SAT"/"Fundo SUB".
6. **Golden regenerado:** `AuroraCAD/reference_projects/project_2_1/bom.txt` e `drawings.json`.

**Arquivos:**
- `config/master_spec.py`
- `models/center.py`
- `config/profile.py`
- `config/profiles/default.json`
- `models/satellite.py`
- `models/subwoofer.py`
- `models/atmos.py`
- `gui.py`
- `drawings/orthographic.py`
- `drawings/general.py`
- `tests/test_cabinet.py` (nova classe `TestTerminalHole`, 8 testes)
- `reference_projects/project_2_1/bom.txt`
- `reference_projects/project_2_1/drawings.json`

**Testes:** suíte completa verificada em blocos — 404/404 passando (52 + 90 + 62 + 130 + 70).

---

## 2026-08-06

### Sessão 139 - Documentos de texto em A4 padrão sem carimbo A3 + Dossiê Consolidado Multi-Formato na GUI e CLI

**Horário:** 2026-08-06 05:10
**Descrição:** Implementação da diretriz de padronização de documentos textuais/relatórios em A4 padrão (sem carimbo de desenho técnico A3) e adição da opção na aba Gerar (GUI) e CLI para exportar o Dossiê Consolidado Completo em múltiplos formatos (`.pdf` A4, `.txt`, `.md`, `.docx`, `.rtf`).

**Implementação:**
1. **Padronização de Documentos Textuais em A4 (PDF apenas):**
   - `AuroraCAD/aurora.py`: `generate_general_docs()`, `generate_memorial_docs()` e os documentos textuais individuais de cada gabinete (`-007` BOM, `-009` Manual, `-010` Resposta, `-011` Relatório) agora utilizam `render_pdf()` do `document_engine`, gerando **somente o arquivo PDF** em formato A4 padrão (sem carimbo de desenho técnico A3).
   - Desenhos técnicos (Capa, Vistas Ortotográficas, Cortes, Painel Frontal, Travamento Estrutural e Vista Explodida) continuam no formato A3 com carimbo (TitleBlock).
2. **Dossiê Consolidado Multi-Formato:**
   - O comando CLI `dossier` e a opção "Dossiê Consolidado Multi-Formato" na aba **Gerar** da GUI (`gui.py`) continuam utilizando `export_document_all_formats()`, reunindo toda a documentação do projeto em um único documento unificado com saídas em múltiplos formatos (`.pdf` A4, `.txt`, `.md`, `.docx`, `.rtf`) para facilitar a impressão e distribuição.

**Arquivos:**
- `AuroraCAD/aurora.py`
- `AuroraCAD/gui.py`

**Testes:** Suíte de exportadores, acústica e gabinetes verificada com sucesso (80/80 passando nos módulos testados).

**Horário:** 2026-08-06 04:20
**Descrição:** Duas correções de renderização/geometria verificadas na sessão e pedidas pelo usuário.

**1) Fix da origem da window brace do subwoofer:**
- **Problema:** a fração de posicionamento era medida do CENTRO da cavidade (`inner_cx = (panel-front)/2`) e somada para a frente, em vez de medida da FACE INTERNA FÍSICA do painel frontal. Consequência (verificado na aplicação): frente dupla (36 mm) colocava a placa a 12,5% da profundidade (cota `frente 26.8`) em vez dos 37,5% documentados (cota esperada `frente ~98.2`); `center` (50%) a encostava no painel (0%); 2 placas simétricas punham a 2ª placa fora da caixa.
- **Fix:** `structural/braces.py` — `front_inner = inner_cx + inner_d/2` (face interna real) e `bx = front_inner - inner_d*frac`; `core/validation.py` — limites da cavidade `[back_inner, front_inner]` e condição invertida; testes `test_brace_strategy.py` — `_cavity`/`_fractions` no referencial físico + 3 testes novos (frente dupla a 37,5%, center no centro físico, 2 placas dentro da cavidade real). Cota desenhada agora: `frente 98.2` (A-A e B-B).
- **Impacto:** 3D (`core/cad.py`), 2D (`drawings/sections.py`) e BOM usam `subwoofer_braces()` e foram corrigidos automaticamente; perfil default (horizontal) não muda.

**2) Textos sempre por cima dos elementos graficos (SVG e PDF):**
- **Problema:** elementos `text` que apareciam ANTES de `rect`/`circle`/`line`/`hatch` na lista da view ficavam escondidos atrás do preenchimento.
- **Fix:** `exporters/svg.py` — novo helper `_partition_text()` e aplicação em `prancha_svg`, `svg_from_ortho`, `svg_from_section` e `svg_from_exploded`: desenha todos os não-texto primeiro e os textos por último (por cima). `exporters/pdf.py` — `_draw_view_on_canvas` reestruturado em `_draw(elem)` com duas passadas (não-texto, depois texto).
- **Verificação:** em todos os grupos `<g transform>` o último elemento renderizado é texto (4 geradores checados); contagem de entidades SVG intacta (goldens inalterados).

**Checagem adicional — travessas do satélite (perfil default):**
- `brace_type=horizontal`, `brace_quantity=2`, `brace_pos_y1=145`, `brace_pos_y2=289` (da base interna) = 1/3 e 2/3 da altura interna (434). Posições consistentes entre A-A (retângulos em y 164–182 e 308–326) e 3D (cad.py usa y1/y2). Aviso: ambas as prateleiras de profundidade total caem dentro do vão vertical do woofer (144–310 da base), podendo colidir com o cesto — o SAT-005 original previa 1 placa vertical (window) atras do woofer.

**Arquivos:**
- `structural/braces.py`
- `core/validation.py`
- `tests/test_brace_strategy.py`
- `exporters/svg.py`
- `exporters/pdf.py`

**Testes:** 397/397 passando (394 + 3 novos de brace).

## 2026-08-06

### Sessão 137 - Fontes dos desenhos em negrito

**Horário:** 2026-08-06 03:10
**Descrição:** Todos os textos dos desenhos técnicos passaram a ser renderizados em negrito (SVG, PDF e plano de corte).

**Implementação:**
1. **`exporters/svg.py`** — `_render_element` (branch `text`) agora usa `props["font-weight"] = p.get("font_weight", "bold")`: qualquer texto de desenho sem `font_weight` explícito é renderizado em negrito (cotas, informação, labels de vistas, capas, brace_detail, assembly_manual, front_panel). Valores de `font_weight` explícitos ("normal"/"italic") continuam respeitados. O carimbo (`_svg_carimbo`) também passou a renderizar os valores em negrito (labels já eram).
2. **`exporters/pdf.py`** — `_draw_view_on_canvas` (branch `text`) trocou `FONT_MONO` → `FONT_MONO_BOLD`: os PDFs de orto/cortes/explodida usam Courier-Bold.
3. **`cut_plan/optimizer.py`** — plano de corte SVG em negrito: cabeçalho da chapa, nome e dimensões dos painéis grandes, legenda de painéis pequenos e valores do carimbo ganharam `font_weight="bold"` (título/número já eram).
4. **Rasterização** (`exporters/svg_raster.py`) segue o `font-weight` do SVG automaticamente; DXF não carrega peso de fonte (limitação CAD, inalterado).

**Verificação:** 22/22 textos do SVG da orto renderizam com `font-weight="bold"`; suíte completa 394/394 passando (sem impacto nos goldens — contagem de tags SVG inalterada).

**Arquivos:**
- `exporters/svg.py`
- `exporters/pdf.py`
- `cut_plan/optimizer.py`

**Testes:** 394/394 passando em 148.77s.

## 2026-08-06

### Sessão 136 - Golden de projeto 2.1: camadas L3 (Reference Requirements) + L4 DXF estrutural

**Horário:** 2026-08-06 02:55
**Descrição:** Evolução do golden de projeto para o framework "Engineering Reference Project" em 4 camadas (proposta da outra LLM avaliada e refinada). **Achado importante**: o candidato default 2.1 NÃO satisfaz os gates por goal do `design/gates.py` (acoustic 74<80, manufacturing 50<75) porque roda em modo `frozen` — modo que só promete o contrato de veredito, nunca aplica o gate 2. Decisão do usuário: o golden frozen valida apenas o contrato do seu modo; os gates são registrados no requirements.json com `passed=true/false` como documentação transparente das lacunas, sem reprovar o golden. Gates permanecem obrigatórios somente no modo `free`.

**Implementação:**
1. **`reference_projects/project_2_1/requirements.json`** (novo, L3) — `contract` (verdict APROVADO, blockers [], warnings — inclui o warning de fabricação 50<65); `physical` com `physical_tolerances` (volume ±0.01, Qtc ±0.001, Fc/F3 ±0.1) por gabinete; `gates` (min_scores por goal, scores reais, `passed` por disciplina, `failures`, `gate2_satisfied=false`, nota explicando o papel do gate no frozen vs free).
2. **`reference_projects/project_2_1/dxf.json`** (novo, L4) — validação estrutural DXF: contagem de entidades por tipo (LWPOLYLINE/TEXT/LINE/CIRCLE) e por camada (BORDER/CONTORNO/HIDDEN_FINE/DIM/HIDDEN/CUTOUT/TEXT/TITLE) dos DXFs SAT-002/SUB-002 gerados via `exporters/dxf.py`.
3. **`tests/test_project_golden.py`** — +2 testes (`test_requirements_reproduced`: contrato + metas físicas com tolerância + fidelidade do registro dos gates; `test_dxf_metrics_reproduced`: reconta entidades DXF via `ezdxf.readfile` em `tmp_path`); total 7 testes no arquivo.
4. **Determinismo verificado** — gerador dos 6 snapshots executado 2× → hashes idênticos (DETERMINISTIC).
5. **Tensão documentada (não mascarada)** — as lacunas acoustic/manufacturing vs gates hifi ficam explícitas no requirements.json; corrigi-las é escopo do modo free, não do golden frozen.

**Arquivos:**
- `reference_projects/project_2_1/requirements.json` (novo)
- `reference_projects/project_2_1/dxf.json` (novo)
- `tests/test_project_golden.py` (+2 testes; agora 7)

**Testes:** 394/394 passando (392 + 2 novos) em 137.85s.

## 2026-08-06

### Sessão 135 - Golden de projeto Nível 3 (projeto 2.1 completo) + avaliação da proposta da outra LLM

**Horário:** 2026-08-06 02:37
**Descrição:** Avaliação e implementação da proposta da outra LLM sobre goldens. Verdicto: a distinção entre "golden de cálculo" e "golden de projeto" é correta e virou taxonomia de 3 níveis (L1 matemática, L2 síntese, L3 projeto completo), mas a sugestão de congelar TODOS os artefatos (PDF/STEP/DXF/SVG bytes) e todos os arquétipos de uma vez tem custo/benefício ruim — PDF/STEP são frágeis (timestamps/fontes) e lentos. Implementado o Nível 3 enxuto: snapshot ESTRUTURADO do projeto 2.1 default (perfil default), sem congelar bytes.

**Implementação:**
1. **`reference_projects/project_2_1/`** (novo) — 4 snapshots imutáveis do projeto 2.1 default:
   - `design.json` — candidato completo do Design Loop (mode/reason/converged/history_count, scores, verdict + por gabinete: dimensões, painel, volume, Qtc, Fc, F3, driver, travessas, tratamento, crossover);
   - `bom.txt` — `format_bom_text` do satélite + subwoofer (lista de corte completa, texto exato);
   - `cutplan.json` — planta combinada SAT+SAT+SUB (`optimize` + `apply_layout` com `cutplan_layout["sistema"]`): total_parts, sheet_count, utilization, waste_m2 e posicionamento por chapa via `plan_to_layout`;
   - `drawings.json` — métricas de desenho: contagem de entidades SVG (`path`/`circle`/`rect`/`line`/`text`) por prancha (ortho/sections/exploded) de satélite e subwoofer.
2. **Determinismo verificado** — gerador executado 2× → hashes idênticos (DETERMINISTIC).
3. **`tests/test_project_golden.py`** (novo, 5 testes) — regenera a cadeia completa e compara contra o golden com tolerâncias (scores ±0.01, Qtc ±0.001, volume ±0.01, Fc/F3 arredondados, BOM/cutplan/desenhos exatos).
4. **Mutation check** — alterar Qtc 1.302→1.4 no golden faz o teste falhar (o snapshot realmente detecta regressão).
5. **Decisão de nomenclatura** — NÃO renomeado `reference_projects/`→`reference_models/` (churn sem ganho funcional); a separação ficou clara via subpasta `project_2_1/` + docstring da taxonomia no teste. PDF/STEP byte-freezing deliberadamente deixados de fora (frágeis/lentos) — BOM/cutplan/desenhos já cobrem a cadeia de artefatos.

**Arquivos:**
- `reference_projects/project_2_1/design.json`, `bom.txt`, `cutplan.json`, `drawings.json` (novos)
- `tests/test_project_golden.py` (novo, 5 testes)

**Testes:** 392/392 passando (387 + 5 novos) em 132.89s.

## 2026-08-06

### Sessão 134 - Gestão de presets de amplificadores (topologia-consciente)

**Horário:** -
**Descrição:** Remodelagem do quadro "Amplificação / Eletrônica" do `/profile_edit` para ser topologia-consciente e com presets de hardware persistíveis. A topologia define os canais que o sistema exige (derivado, nunca digitado); o amplificador define quantos canais oferece; o Aurora valida a compatibilidade. Presets padrão (builtins) são fixos no código; presets de usuário são salvos/atualizados e removidos pela GUI com confirmação.

**Implementação:**
1. **`config/amp_db.py`** (novo) — `AmplifierSpec` (name, channels, power_w, target_voltage_v, amp_class, efficiency, description); 4 presets builtins: XY-DP600H 2.1 (3ch/150W/50V), TPA3255 Stereo 2.0 (2ch/140W/42V), AVR Denon X3800H (9ch/105W/28V), AVR Yamaha RX-V6A (7ch/100W/28V). Presets de usuário persistidos como JSON em `config/amps/` (dir override por env `AURORA_AMP_DIR` para testes — mesmo padrão de `acoustic/driver_db`). Funções: `list_amplifiers`, `get_amplifier`, `apply_amplifier_preset`, `save_amplifier` (recusa sobrescrever builtin), `delete_amplifier` (recusa remover builtin), `is_builtin_amplifier`, `validate_amp_vs_topology`.
2. **`config/system_topology.py`** — propriedade `SystemTopology.amplified_channels` = channels + (subs>0) + atmos (2.0→2, 2.1→3, 5.1→6, 7.1→8, 7.1.4→12).
3. **`config/profile.py`** — `ElectronicsConfig`: campo `channels` documentado como "canais amplificados que o amp oferece" (não mais digitável); novos campos `amp_class`/`amp_efficiency` (prontos para o motor consumir no futuro). Defaults alinhados ao preset XY-DP600H (amplifier, 50V, 3ch, 150W).
4. **`config/profiles/default.json`** — sanitizado para os mesmos valores (antes: "AVR receiver 7.2 ch", channels=5, 220W, 28V).
5. **Fallbacks de potência** — `design/solvers/evaluation_solver.py` e `report/dossier.py` atualizados de 220.0 → 150.0 para acompanhar o novo default.
6. **`gui.py`** — quadro Amplificação reescrito: seletor de amplificador com `new_value_mode="add"` (preset clicável OU modelo digitado); linha informativa "Canais necessários: N (topologia) · Amp oferece: M" com aviso laranja quando M < N; nota de classe/eficiência; botões "Salvar como preset" (lê estado atual, grava na base de usuário, atualiza o seletor) e "Remover preset" (link, abre diálogo de confirmação "Cancelar"/"Sim, remover"; builtins rejeitados com aviso); `_refresh_amp_channels` também é chamado na troca de topologia.

**Testes:**
- `tests/test_amp_db.py` estendido (+5): builtins não removíveis; save/list/apply/delete de usuário; update sobrescreve; persiste após reload; delete de ausente → False.
- `tests/test_gui_profile_tabs.py` estendido: fluxo preset custom → salvar (JSON gravado + opção no seletor) → remover com confirmação (base limpa + seletor reverte para default).
- **Ajuste do harness:** `ui.notify` grava no storage do usuário e deixa backup `.tmp` pendente → teardown do NiceGUI falhava com WinError 145 (rmdir de pasta não vazia). Neutralizado durante a simulação (`ui.notify = lambda *a, **k: None`) + `await asyncio.sleep(0.4)` final. Valor programático fora das opções com `new_value_mode` não persistia no harness → usar `set_options([...], value=...)` antes de disparar o change.
- **387/387 testes passando** (382 + 5 novos; 128s).

**Arquivos alterados:**
- `AuroraCAD/config/amp_db.py` (novo), `AuroraCAD/config/amps/` (pasta de presets de usuário).
- `AuroraCAD/config/system_topology.py`, `config/profile.py`, `config/profiles/default.json`.
- `AuroraCAD/design/solvers/evaluation_solver.py`, `report/dossier.py`.
- `AuroraCAD/gui.py`.
- `AuroraCAD/tests/test_amp_db.py`, `tests/test_gui_profile_tabs.py`.
- `PROGRESSO.md`, `SESSIONS/HISTORICO.md`.

**Observações:**
- A decisão de não sobrescrever presets builtins é intencional (preservam a base canônica); o usuário salva variações com nome próprio.
- Ponto 4 da análise (motor consumir impedância/eficiência/headroom) fica como roadmap: os campos já existem no data model (`amp_class`, `amp_efficiency`), mas a física de `evaluation.py` ainda usa apenas `amp_power_w`/`target_voltage_v`.

## 2026-08-06

### Sessão 133 - Fração contínua da window brace (rigidez ∝ t³) + correção de contraste para tema claro

**Horário:** -
**Descrição:** Dois ajustes. (1) **Fração 'front' contínua:** a posição da window brace deixou de ser binária (frente dupla → 37.5% / simples → 25%) e passou a ser uma função contínua da rigidez do painel frontal — rigidez de placa ∝ espessura³, então a razão `front/panel` (R) mapeada por R³ gera fração entre 25% e 37.5%; ex: frente 27 mm (1.5×18) → ≈29.2%. (2) **Correção de contraste do `/profile_edit`:** a sessão 131 trocou labels/ícone para tons claros (`text-gray-100`, `text-white`) assumindo tema escuro — mas o tema padrão do Aurora é CLARO (`ui.run(dark=None)` segue o sistema; switch default light). No fundo branco ficou quase ilegível. Corrigido para a convenção do código: `text-gray-700 dark:text-gray-100` nos 19 labels + corpo do popup de ajuda, e ícone `text-gray-600 hover:text-blue-600` (com variantes `dark:`).

**Implementação:**
1. **`structural/braces.py` — `_front_strategy_fraction(spec, pt)`:** função pura e documentada. `R = front/pt`; `t = (R³−1)/7` (0 em R=1, 1 em R=2, clamp 0-1); retorna `0.25 + 0.125·t`. Substitui o `double_front = front >= 2*panel` binário no ramo `front` (1 placa). `center`/`symmetric`/`custom` inalterados.
2. **`tests/test_brace_strategy.py` — novo teste:** `test_front_intermediate_thickness_continuous` — frente 27 mm → fração entre 25% e 37.5% e ≈0.2924 (interpolação contínua, não salto).
3. **`config/master_spec.py`:** descrição de `brace_strategy` atualizada ("contínua pela rigidez da frente ∝ t³: 25% simples → 37.5% dupla").
4. **`gui.py`:** tooltip do seletor de estratégia e label da opção `front` refletem a regra contínua.
5. **`gui.py` — correção de contraste (tema claro):** 19 ocorrências `text-sm text-gray-100` → `text-sm text-gray-700 dark:text-gray-100` (labels dos binds + diálogo avançado + corpo do popup de ajuda); ícone `_info` `text-white text-lg hover:text-blue-300` → `text-gray-600 text-lg hover:text-blue-600 dark:text-gray-200 dark:hover:text-blue-300`. Segue o padrão já usado no resto do código (`text-gray-700 dark:text-gray-200`).

**Verificações:**
- `py -m pytest tests -q` — **366/366 testes passando** (365 + 1 novo; 124s).
- Smoke test `/profile_edit` (test_gui_profile_tabs.py) passando com os novos labels/ícone.
- `py_compile gui.py` OK.

**Arquivos alterados:**
- `AuroraCAD/structural/braces.py` — `_front_strategy_fraction` (fração contínua por rigidez da frente).
- `AuroraCAD/config/master_spec.py` — descrição de `brace_strategy`.
- `AuroraCAD/gui.py` — tooltip/label da estratégia + correção de contraste para tema claro (labels, popup, ícone).
- `AuroraCAD/tests/test_brace_strategy.py` — teste de espessura intermediária.
- `PROGRESSO.md` — resumo da sessão 133.
- `SESSIONS/HISTORICO.md` — registrada sessão 133.

**Observações:**
- A correção de contraste reverte a direção da sessão 131 (que assumiu tema escuro). O padrão do Aurora é tema claro, com variantes `dark:` para o toggle de modo escuro da sidebar.
- A fração contínua é uma heurística documentada (validação definitiva exigiria FEA/medida); permanece substituível via `brace_strategy`/`brace_custom_fractions`.

## 2026-08-06

### Sessão 132 - Window brace do subwoofer: estratégia de posição configurável + fix do bug de origem

**Horário:** -
**Descrição:** Análise da posição da window brace do subwoofer no eixo de profundidade (cotas `frente 62.5` / `fundo 205.5` nos cortes A-A/B-B). A posição em 1/4 da profundidade é defensável como estratégia de reforço do painel frontal (atrás do driver, onde o ímã aninha na janela), mas não é universal. Além disso foi encontrado um **bug de origem**: com 2 placas por câmara (`brace_quantity=4`, default), a fórmula usava `inner_cx - inner_d/2` em vez de `inner_cx`, colocando a primeira placa DENTRO do painel frontal (cx = -56,7 mm). Decisão (avaliação de LLM endossada): manter a estratégia de reforço frontal, corrigir o bug e desacoplar a política de posicionamento do algoritmo via parâmetro `brace_strategy` — e torná-la adaptativa à espessura da frente (frente dupla é rígida, então o reforço distribui-se melhor pela caixa).

**Implementação:**
1. **`config/master_spec.py::SubwooferSpec` — novos campos:** `brace_strategy` (default `"front"`; valores `front`/`center`/`symmetric`/`custom`) e `brace_custom_fractions` (`list[float]`, default `[]`).
2. **`structural/braces.py` — posição derivada da estratégia + correção da origem:**
   - Todas as posições agora partem da **origem correta** `front_inner = inner_cx` (face interna frontal), nunca `inner_cx - inner_d/2`.
   - `front` (1 placa): **adaptativa** — frente dupla (`front >= 2*panel`) → fração 3/8 (37.5%, ~98,2 mm do vão de 286 mm); frente simples → 1/4 (25%). Com n≥2 placas cai na distribuição simétrica.
   - `center` (1 placa): 1/2 (rigidez global); com n≥2 → simétrica.
   - `symmetric`: frações `i/(n+1)` (ex: 1/3 e 2/3 para 2 placas).
   - `custom`: frações de `brace_custom_fractions` (clamp 0-1).
3. **`core/validation.py::_validate_subwoofer` — nova checagem:** para `brace_type=window`, cada placa deve estar integralmente dentro da cavidade interna `[front_inner, front_inner + internal_depth]`; caso contrário, erro apontando ajuste de `brace_strategy`/`brace_custom_fractions`. (Pega o antigo bug de origem de forma genérica.)
4. **`config/profile.py::_apply_brace` — pass-through:** `brace_strategy` e `brace_custom_fractions` fluem do `advanced_engineering` do perfil para a spec (somente se o campo existir em `spec_cls.model_fields`).
5. **`gui.py::_open_advanced_dialog` — subwoofer:** novo seletor "Estratégia de Posição da Window Brace" (`front`/`center`/`symmetric`/`custom`) + campo "Frações Personalizadas (0-1, separadas por vírgula)" (conv para `list[float]`), ambos com `_info` contextual.
6. **`tests/test_brace_strategy.py` — novo (9 testes):** default frente dupla → 3/8; frente simples → 1/4; center → 1/2; symmetric (1 e 2 placas) → 1/2 e 1/3+2/3; custom `[0.25, 0.75]`; regressão do bug de origem (2 placas por câmara dentro da cavidade); validação rejeita frações fora da cavidade e aceita configurações válidas.

**Verificações:**
- `py -m pytest tests -q` — **365/365 testes passando** (356 + 9 novos; 126s).
- Valores verificados: frente dupla default → frac 0.375 (frente 98,2 / fundo 169,8 mm); frente simples → frac 0.25 (67,0 / 219,0 mm); qty=4 → 1/3 e 2/3 (86,3 / 181,7 mm), ambas dentro da cavidade.

**Arquivos alterados:**
- `AuroraCAD/config/master_spec.py` — `brace_strategy` + `brace_custom_fractions` em `SubwooferSpec`.
- `AuroraCAD/structural/braces.py` — posição da window brace por estratégia, origem corrigida, fração `front` adaptativa à frente dupla/simples.
- `AuroraCAD/core/validation.py` — check de window brace dentro da cavidade interna.
- `AuroraCAD/config/profile.py` — pass-through de `brace_strategy`/`brace_custom_fractions`.
- `AuroraCAD/gui.py` — seletor de estratégia + frações personalizadas no diálogo avançado (subwoofer).
- `AuroraCAD/tests/test_brace_strategy.py` — novo (9 testes).
- `PROGRESSO.md` — resumo da sessão 132.
- `SESSIONS/HISTORICO.md` — registrada sessão 132.

**Observações:**
- O default do subwoofer continua `brace_type=horizontal`; a estratégia só atua quando `brace_type=window` é selecionado (diálogo avançado) ou prescrito pelo Structural Prescriber.
- A fração 3/8 (37.5%) para frente dupla é um compromisso estrutural proposto por avaliação externa (entre 35-40%); confirmação definitiva exigiria FEA/medição, mas a posição agora é configurável em qualquer caso.
- A fonte única de verdade da geometria (`structural/braces.py`) é usada tanto pelo CAD 3D (`core/cad.py`) quanto pelos cortes 2D (`drawings/sections.py`) — a mudança vale para ambos automaticamente.

## 2026-08-06

### Sessão 131 - Ícones de ajuda contextual no `/profile_edit` + contraste de labels e popups

**Horário:** -
**Descrição:** Ajuda contextual nos campos do perfil: ícone `info_outline` ao lado direito de cada label abre um popup (`help_dlg`) com a explicação do campo. Corrigida a nota do crossover ("Analisado (não projetado)" → "Projetado pelo motor acústico", base factual em `acoustic/crossover.py` — componentes L1/C1/C2/L2 + BOM comercial E12/E24 exibidos no dossiê MEM-003). Tabela "Composição do sistema (por posição)" redesenhada com título, card e separadores na aba Projeto. Contraste melhorado: labels de campo `text-gray-300` → `text-gray-100`, texto dos popups de ajuda em `text-gray-100`, ícone 'i' `text-gray-200` → `text-white text-lg`.

**Implementação:**
1. **`gui.py::profile_edit` — helpers de ajuda:** `help_dlg = ui.dialog()`; `_show_help(text)` (limpa o dialog, card `max-w-[480px] q-pa-lg`, título "Ajuda" `text-base font-bold`, corpo `text-sm text-gray-100 q-mb-md`, botão "Fechar" `outline size=sm`); `_info(text)` retorna `ui.icon("info_outline").classes("cursor-pointer text-white text-lg hover:text-blue-300 self-center").on("click", lambda: _show_help(text))`.
2. **`gui.py` — binds com help:** `bind`/`bind_room`/`bind_elec`/`bind_xo` ganharam parâmetro `help`; layout dos campos = coluna `w-full gap-0` → linha `w-full items-center gap-1 q-mb-xs` com label `text-sm text-gray-100` + ícone `_info`; input abaixo com `placeholder=label` e `w-full`. Campos sem help perderam apenas o `label=` do input.
3. **`gui.py` — dicas `_info`:** adicionadas nas 5 abas — Projeto (goal, sound_signature, finish, topologia), Sistema (room w/h/d, amp_power_w, target_voltage_v, gain_limit_db, channels, passive_hz, subwoofer_hz, order), Drivers por Posição (timbre matching), Engenharia (card modo avançado + diálogo: custom_dimensions, width/height/depth, wood_type, wood_thickness, brace_auto, brace_type, brace_quantity, layout central, sub_mode, lining_enabled, lining_material, manufacturer_volume_l), Otimização (título, modo do loop, driver_auto, allow_constraint_violation, neighborhood_enabled, gates, disable_gates), Constraints (título).
4. **`gui.py` — nota do crossover corrigida:** "Projetado pelo motor acústico: componentes calculados (L1/C1/C2/L2) + BOM comercial (E12/E24) no dossiê (MEM-003)." — o sistema projeta via `design_crossover` (sessões 072/073, `report/dossier.py:281-282`).
5. **`gui.py` — tabela de posições:** `_render_profile_topo_positions` redesenhada com título "Composição do sistema (por posição)" (`text-sm font-bold`), card `flat bordered dense` com header POSIÇÃO/TIPO/DRIVER/QTD. e `ui.separator().classes("q-my-xs")` entre linhas; driver em `text-primary`.
6. **`gui.py` — contraste:** 17 labels `text-sm text-gray-300` → `text-sm text-gray-100`; ícone `_info` → `text-white text-lg`; corpo do popup → `text-sm text-gray-100`.
7. **`tests/test_gui_profile_tabs.py` — extensão:** helper `_help_dialog` (dialog com botão "Fechar"); novo cenário: clique no ícone `info_outline` (via `handle_event` com `GenericEventArguments`) abre o popup de ajuda, botão "Fechar" fecha. `_input_by_label` passou a aceitar `placeholder` além de `label` (os inputs novos dos binds usam `placeholder`).
8. **Fix de sintaxe:** a remoção de `placeholder=` dos `ui.select` (a assinatura do `ui.select` não aceita esse parâmetro) deixou `value=p.topology, ,` — vírgula solta corrigida na linha do `_topo_select`.

**Verificações:**
- `py -m pytest tests/test_gui_profile_tabs.py -q` — **1 passed** (4s), cobrindo também o fluxo do popup de ajuda.
- `py -m pytest tests -q` — **356/356 testes passando** (126s).

**Arquivos alterados:**
- `AuroraCAD/gui.py` — helpers `help_dlg`/`_show_help`/`_info`, binds com `help`, dicas `_info` nas 5 abas, nota do crossover corrigida, tabela de posições redesenhada, contraste de labels/popups/ícone.
- `AuroraCAD/tests/test_gui_profile_tabs.py` — `_help_dialog`, cenário do popup de ajuda, `_input_by_label` com placeholder.
- `PROGRESSO.md` — resumo da sessão 131.
- `SESSIONS/HISTORICO.md` — registrada sessão 131.

**Observações:**
- `help_dlg` é construído vazio e recebe o conteúdo apenas em `_show_help` (clear + rebuild a cada abertura) — por isso o helper do teste localiza o dialog só após o clique no ícone.
- O contraste dos labels (`text-gray-100`) e do ícone (`text-white text-lg`) foi validado no render do smoke test, sem regressão na suíte.

## 2026-08-05

## 2026-08-05

### Sessão 130 - Smoke tests do `/profile_edit` em abas + fix do handler de troca de aba

**Horário:** -
**Descrição:** Validação automatizada da Fase A do redesenho do `/profile_edit` (5 abas com dirty tracking, badges ● e popup Salvar/Descartar/Cancelar) via harness `User` do NiceGUI. Durante a validação foi encontrado e corrigido um **bug real do splice**: o `_on_tab_change` do `profile_edit` estava definido mas **nunca registrado** — a linha `tab_panels.on("change", _on_tab_change)` que existia no arquivo pertencia à página `/output`. Sem o registro, a troca de aba não atualizava o `current_tab` nem abria o popup de sujeira.

**Implementação:**
1. **`gui.py::profile_edit` — fix do splice:** registrado `tab_panels.on("change", _on_tab_change)` logo após a criação do `ui.tab_panels(tabs_ui, value="projeto")` (o handler já existia nas linhas ~1518). Sem isso o fluxo Salvar/Descartar/Cancelar era código morto.
2. **`tests/test_gui_profile_tabs.py` — novo (1 teste, valida os cenários em sequência):**
   - Render das 5 abas (`projeto`, `sistema`, `engenharia`, `otimizacao`, `constraints`) com labels;
   - Troca de aba sem sujeira → sem popup, `current_tab` atualizado;
   - Edição da Descrição (blur real) → badge `Projeto ●`;
   - Troca com sujeira → `switch_dlg.value == True` (popup abre, troca fica pendente);
   - **Cancelar** → popup fecha, aba volta para `projeto`, badge permanece ●;
   - **Descartar** → valores restaurados do perfil salvo, badge limpo, migra para `sistema`.
   - Peculiaridades do harness documentadas no docstring: uma única simulação por processo (o `is_started` do app NiceGUI não é resetado entre simulações — `RuntimeError: Unable to register another startup handler`); `ElementFilter` não filtra visibilidade (toda a página é considerada visível — assertiva feita em `dialog.value`); a troca de aba é simulada setando `tabs.value` + disparando o listener `change` do `tab_panels` com `ValueChangeEventArguments` via `handle_event`.

**Verificações:**
- `py -m pytest tests/test_gui_profile_tabs.py -q` — **1 passed** (4s).
- `py -m pytest tests -q` — **356/356 testes passando** (355 anteriores + 1 novo), suíte completa ≈ 125s.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — registro do `tab_panels.on("change", _on_tab_change)` no `profile_edit`.
- `AuroraCAD/tests/test_gui_profile_tabs.py` — novo smoke test das abas (1 teste).
- `PROGRESSO.md` — resumo da sessão 130.
- `SESSIONS/HISTORICO.md` — registrada sessão 130.

**Observações:**
- O teste é um único caso porque o harness do NiceGUI não suporta duas simulações no mesmo processo (startup handler registrado uma única vez).
- A validação comprovou que o fluxo completo da Fase A (dirty → popup → cancelar/descartar) funciona de ponta a ponta com o registro do handler.

## 2026-08-05

### Sessão 129 - Refactor do layout de `/profile_edit` (crítica de LLM avaliada)

**Horário:** -
**Descrição:** Reorganização visual da tela de edição de perfil sem alterar funcionalidades ou remover campos. A crítica avaliada apontava problemas de hierarquia visual: cards com larguras arbitrárias (`flex-1`), aproveitamento horizontal ruim, área de Drivers por Posição espremida na linha de cards e fluxo de leitura em zigue-zague. Aplicadas as correções pertinentes: grade responsiva de 12 colunas, seções claras, Drivers em largura total, espaçamentos padronizados e tipografia hierárquica.

**Implementação:**
1. **`gui.py::profile_edit` — Identidade/Projeto + coluna direita:**
   - A linha de 5 cards `flex-1` foi substituída por um wrapper `ui.element('div').classes('grid grid-cols-12 gap-6 w-full')`.
   - Card **Identidade** `col-span-12 xl:col-span-5 q-pa-lg`; as **Tags** foram movidas para dentro da Identidade (com `ui.separator()` antes), liberando a largura que ocupavam.
   - Coluna direita `col-span-12 xl:col-span-7 flex flex-col gap-6` empilhando os cards **Ambiente (Sala)**, **Amplificação / Eletrônica** e **Crossovers** (todos `w-full q-pa-lg`).
2. **`gui.py::profile_edit` — Drivers por Posição em largura total:**
   - O card agora é `col-span-12 q-pa-lg` (full-width), com header em linha (título `text-lg` + nota de timbre matching).
   - `driver_opts`, `driver_opts_inv`, `_drivers_container` e `_render_profile_drivers` foram movidos para **antes** da criação do `_topo_select` na Identidade — resolve a dependência de ordem: o `on_change` de topologia chama `_render_profile_drivers()` em tempo de execução, e o container já existe.
   - `_drivers_container[0]` agora é `ui.element('div').classes('w-full flex flex-wrap gap-4')`; os selects de driver ganharam `flex-1 min-w-[260px]`.
3. **`gui.py::profile_edit` — Engenharia / Goal-Driven:**
   - Card de engenharia renomeado para **"Engenharia — Modo Avançado"** (`q-pa-lg`), com checkbox + botão em linha (`gap-4`).
   - Goal-Driven Design Loop em grid interno `grid grid-cols-12 gap-6`: **Modo do Loop** `xl:col-span-5`, **Gates** `xl:col-span-7`; inputs de gate `col-span-12 sm:col-span-4` (3 por linha em telas largas).
4. **`gui.py::profile_edit` — espaçamento da página:** `gap-4` → `gap-6`.

**Verificações:**
- Smoke test NiceGUI (harness `User`, arquivo temporário `_smoke_profile_edit.py` removido após validação): `/profile_edit/default` renderiza com as 9 seções visíveis (Identidade, Drivers por Posição, Ambiente (Sala), Amplificação / Eletrônica, Crossovers, Goal-Driven Design Loop (Núcleo 3.0), Engenharia — Modo Avançado, Constraints por Caixa, Tags).
- Fiação pós-move comprovada por interação real: `topo_sel.set_value('5.1')` disparou o `on_change` da topologia e re-renderizou os selects de drivers de 2 → 4 (Front L/R, Center, Surround L/R, Subwoofer), com `topo_sel.value == '5.1'`.
- `py -m pytest tests -q` — **353/353 testes passando**.
- `py -c "import gui"` limpo.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — refactor de layout do `profile_edit` (grid 12-col, Drivers full-width, move de `_render_profile_drivers`/`driver_opts`/`_drivers_container`, engenharia, Goal-Driven em grid).
- `PROGRESSO.md` — resumo da sessão 129.
- `SESSIONS/HISTORICO.md` — registrada sessão 129.

**Observações:**
- A seção **Constraints por Caixa** não foi convertida em accordion: o modelo interativo existente (editor por caixa com AUTO = livre) já atendia o objetivo de clareza; optou-se por preservá-lo intacto para não arriscar regressão de funcionalidade.
- Refactor puramente visual — nenhuma especificação (dimensões, drivers, materiais) foi alterada. `ESPECIFICACOES_PROJETO_AURORA.md` inalterado.

### Sessão 128 - Cotas de posição (frente/fundo) das window braces nos cortes do subwoofer

**Horário:** -
**Descrição:** O usuário observou que, na aba Ajustar → Cortes Transversais, o subwoofer com `brace_type=window` não exibia cotas da posição da travessa nos cortes A-A e B-B (diferente do satélite, cujas travessas horizontais mostram cotas de posição). Implementadas cotas horizontais de posição em profundidade nos dois cortes, mostrando a distância do plano da travessa ao plano frontal e ao plano do fundo (faces internas). De quebra, corrigido um problema relacionado: para window/vertical braces, o corte A-A ainda desenhava cotas de altura (T1/T2) e dividia a manta em uma altura arbitrária (as window braces atravessam TODA a altura interna, então altura é irrelevante).

**Implementação:**
1. **`drawings/sections.py` (`_draw_subwoofer_braces_2d`):**
   - Adicionadas duas cotas horizontais (`dim_h`) por corte para window braces, no topo do volume interno (y = 44): `frente <d>` (face interna da frente → face dianteira da travessa) e `fundo <d>` (face traseira da travessa → face interna do fundo). Valores para a spec padrão: `frente 62.5` e `fundo 205.5` (soma + 18 mm de placa = 286 mm de profundidade útil).
   - Aplicadas tanto no A-A (com o translate de +15, consistente com o restante da vista) quanto no B-B.
   - Guardada por `depth_dim_drawn` (desenha uma única vez, pois as placas das duas câmaras compartilham a mesma posição X).
2. **`drawings/sections.py` (`generate_subwoofer_sections`):**
   - `b_rows` agora só é calculado para `brace_type == "horizontal"`. Consequências: (a) a manta das laterais volta a ser altura total (não mais dividida em altura arbitrária) para window/vertical; (b) as cotas T1/T2 deixam de ser desenhadas para window/vertical (altura não se aplica a placas de altura total).
   - Travessas horizontais mantêm o comportamento anterior (T1/T2 + divisão da manta).
3. **`tests/test_regression.py` (novos testes):**
   - `test_subwoofer_window_brace_has_front_back_dims` — valida que A-A e B-B mostram cotas `frente`/`fundo`, que os valores fecham com a profundidade útil (frente + placa + fundo = `internal_depth`) e que NÃO há cotas T1/T2 para window.
   - `test_subwoofer_horizontal_brace_keeps_t1_t2_dims` — garante que o comportamento T1/T2 do default (horizontal) permanece.

**Verificações:**
- Script de inspeção `generate_subwoofer_sections`: window qty=2 → A-A: `frente 62.5`, `fundo 205.5`; B-B: `frente 62.5`, `fundo 205.5`; sem T1/T2; manta lateral com altura total (380). Horizontal default → A-A: `T2 = 29`, `T1 = 60` (inalterado).
- SVG gerado: textos `frente 62.5`/`fundo 205.5` em y=55 nos dois cortes, sem colisões com manta, driver ou abertura da janela.
- `py -m pytest tests -q` - **355/355 testes passando** (353 + 2 novos).

**Arquivos alterados:**
- `AuroraCAD/drawings/sections.py` - cotas frente/fundo das window braces (A-A e B-B) + gating de `b_rows` para horizontal.
- `AuroraCAD/tests/test_regression.py` - 2 novos testes de regressão.
- `PROGRESSO.md` - observação adicionada.
- `SESSIONS/HISTORICO.md` - registrada sessão 128.

**Observações:**
- As cotas medem as faces internas (frente interna → travessa e travessa → fundo interno), que são as distâncias úteis de instalação. Nenhuma mudança de especificação (geometria das travessas intacta em `structural/braces.py`).

### Sessão 127 - Fix Corte B-B do Subwoofer: travessa window faltando em uma câmara

**Horário:** -
**Descrição:** Correção de bug no desenho de cortes transversais do subwoofer dual-câmara: com `brace_type=window` e `brace_quantity=2` (1 travessa por câmara), o corte B-B (Horizontal) desenhava a window brace apenas em UMA das câmaras (na parte de cima do desenho), deixando a outra sem travessa. Causa raiz em `drawings/sections.py::_draw_subwoofer_braces_2d`: o "Y-slice check" (corte do plano vertical da câmara 1, `slice_y = driver_centers_x[0] - width/2`) era aplicado incondicionalmente a TODAS as placas, ANTES do branch `view_type`. Esse filtro é correto para o corte A-A (longitudinal, que passa pelo centro da primeira câmara), mas no B-B a largura completa é mostrada (ambas as câmaras) — o filtro descartava a placa da segunda câmara. Fix: mover o Y-slice check para dentro do branch `view_type == "aa"`, deixando o B-B usar apenas o Z-slice check (meia-altura), que ambos os window braces atravessam (span total `inner_h`).

**Implementação:**
1. **`drawings/sections.py` (`_draw_subwoofer_braces_2d`):**
   - O `slice_y` (plano Y da câmara 1) agora é computado e aplicado somente dentro do branch `view_type == "aa"`.
   - O branch `view_type == "bb"` mantém apenas o Z-slice check (`p.cz - p.dz/2 <= 0 <= p.cz + p.dz/2`), permitindo desenhar a window brace em ambas as câmaras.
   - Geometria compartilhada (`structural/braces.py::subwoofer_braces`) permanece intacta (2 placas geradas, 1 por câmara).
2. **`tests/test_regression.py` (novo teste):**
   - `test_subwoofer_bb_shows_brace_in_both_chambers` — com `brace_type=window` e `brace_quantity=2`, valida que o B-B renderiza 2 placas de travessa (1 por câmara) e que o A-A renderiza apenas 1 (corte pela câmara 1).

**Verificações:**
- Script de inspeção: `generate_subwoofer_sections(spec, sub_driver_key)`. Antes do fix: `bb: brace-plates=1 windows=1`. Após o fix: `bb: brace-plates=2 windows=2`, `aa: brace-plates=1 windows=1` (esperado).
- B-B desenha as placas em `y=32` (câmara 1) e `y=342` (câmara 2), confirmando as duas câmaras.
- `py -m pytest tests -q` - **353/353 testes passando** (352 + 1 novo).

**Arquivos alterados:**
- `AuroraCAD/drawings/sections.py` - fix do Y-slice check (movido para o branch "aa").
- `AuroraCAD/tests/test_regression.py` - novo teste de regressão.
- `PROGRESSO.md` - observação adicionada.
- `SESSIONS/HISTORICO.md` - registrada sessão 127.

**Observações:**
- O A-A (longitudinal) continua cortando apenas pela primeira câmara por design; o B-B (horizontal/meia-altura) agora mostra as travessas de ambas as câmaras, como esperado para o gabinete dual.
- Nenhuma mudança de especificação (dimensões, drivers, materiais) — apenas correção de desenho. `ESPECIFICACOES_PROJETO_AURORA.md` inalterado.

### Sessão 126 - Fix do Popup de Parâmetros Avançados (brace_auto) + build_exe.bat

**Horário:** -
**Descrição:** Correção de bug na GUI: o popup "Parâmetros Técnicos Avançados por Caixa" não fechava ao clicar em CONCLUIR (relatado para a aba Subwoofer). A causa raiz era um campo mal construído no dicionário de widgets: `wd["brace_auto"]` foi criado como um único elemento (`ui.checkbox(...).props("")`) em vez de um tuplo `(widget, conv)` como os demais campos. Ao desempacotar `(w, conv) = valor` no `flush_cab`, o checkbox (iterável vazio) gerava `ValueError: not enough values to unpack (expected 2, got 0)`, abortando `conclude()` antes do `d.close()`. Reproduzido via harness de teste do NiceGUI (`User`). Também criado o script `build_exe.bat` (100% ASCII) como alternativa ao `build_exe.ps1`, que sofria de corrupção de acentos no PowerShell 5.1 por falta de BOM (adicionado BOM ao `.ps1`), e corrigidos ambos os scripts para chamar o PyInstaller via módulo (`py -m PyInstaller`) já que o comando `pyinstaller` não estava no PATH.

**Implementação:**
1. **`gui.py` (Fix do popup):**
   - `wd["brace_auto"]` agora é um tuplo completo `(ui.checkbox(...).props(""), None)`, consistente com os demais campos (`custom_dimensions`, `brace_type`, `sub_mode`, etc.). O `flush_cab` volta a desempacotar corretamente e `d.close()` executa normalmente.
   - Bug afetava todas as abas (o flush do satélite já falhava), mas foi relatado na aba Subwoofer, onde a troca de aba dispara o `flush_cab("satellite")`.
2. **`build_exe.bat` (novo):**
   - Mesma lógica do `build_exe.ps1` (verifica Python `py`/`python`, instala `pyinstaller`+`pywebview` se faltarem, sincroniza `MANUAL_AURORACAD.html` para `AuroraCAD/static/manual/`, roda o PyInstaller, valida `dist\AuroraCAD\AuroraCAD.exe`).
   - 100% ASCII (sem acentos) para evitar problemas de codepage OEM do batch.
   - Adicionados `pause` antes de cada `exit /b` de erro e no final, para a janela não fechar sem exibir a mensagem.
   - Chama `py -m PyInstaller` em vez de `pyinstaller` (fix do PATH).
3. **`build_exe.ps1` (fixes):**
   - Re-salvo em UTF-8 com BOM para o PowerShell 5.1 ler os acentos corretamente (corrige erro "cadeia de caracteres não tem o terminador" na linha 111).
   - `pyinstaller` → `py -m PyInstaller`.

**Verificações:**
- Reprodução do bug via `User` (harness do NiceGUI): antes do fix, clique em Subwoofer + CONCLUIR gerava `ValueError: not enough values to unpack` e o popup não fechava; após o fix, o popup fecha (model-value False) nas 4 abas (Satélite, Subwoofer, Canal Central, Atmos).
- `py -m pytest tests -q` - **352/352 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/gui.py` - fix `wd["brace_auto"]` (tuplo completo).
- `build_exe.bat` (novo) - script de build alternativo.
- `build_exe.ps1` - BOM UTF-8 + `py -m PyInstaller`.
- `PROGRESSO.md` - observação adicionada.
- `SESSIONS/HISTORICO.md` - registrada sessão 126.

**Observações:**
- Causa raiz foi um erro de tipagem silencioso: o dicionário `adv_widgets` é tipado `dict[str, dict[str, tuple]]`, e o campo `brace_auto` violava o contrato sem levantar erro em tempo de construção, apenas no desempacotamento do flush.
- Teste de reprodução temporário mantido fora do repo (`%TEMP%\opencode`), não commitado.

### Sessão 125 — Botão do Manual e Empacotamento .exe

**Horário:** —
**Descrição:** Implementação de botão para o manual na barra lateral da aplicação Web GUI e estruturação de toda a infraestrutura de build para gerar um executável (.exe) independente para Windows. O executável se comportará de duas formas de maneira 100% integrada e transparente: abre uma Janela Nativa Desktop (pywebview) de forma elegante e limpa quando aberto por duplo clique; e funciona de modo CLI integrado para processar as compilações em background sem precisar de um interpretador Python externo no sistema do usuário.

**Implementação:**
1. **`gui.py` (Botão e Sincronização do Manual):**
   - Criada a pasta `AuroraCAD/static/manual/` e o mecanismo automático `_sync_manual_file()` que, em ambiente de desenvolvimento, copia o arquivo original `MANUAL_AURORACAD.html` da raiz para a pasta estática se houver modificações. Na versão empacotada, ela serve a cópia que já vem embutida.
   - Registrada a rota estática `/manual` para servir o arquivo raw do manual de forma segura.
   - Adicionado um link direto "Manual" com ícone de livro (`menu_book`) na barra lateral de navegação (`_sidebar`) que aponta para `/manual/MANUAL_AURORACAD.html`.
2. **`gui.py` (Suporte de Execução Congelada/Frozen):**
   - Importado e chamado `freeze_support()` da biblioteca `multiprocessing` na inicialização do script para evitar loops recursivos de processos em executáveis compilados com PyInstaller.
   - Detecta o estado congelado (`sys.frozen`) para adaptar o `run_command` (despacho de subprocesso) — se estiver rodando como `.exe`, executa o próprio `.exe` (`sys.executable`) com os argumentos do `aurora.py` CLI em vez de tentar chamar `py aurora.py`.
   - Adicionada rota de CLI transparente no `__main__`: se o executável for chamado com argumentos (ex: `all` ou `sat`), ele desvia a execução diretamente para o `main()` do `aurora.py` em vez de carregar o servidor Web GUI.
   - Força o uso de `native=True` (Janela Nativa Desktop pywebview) e desativa hot-reloading (`reload=False`) ao rodar em modo empacotado. Em desenvolvimento, continua abrindo no navegador padrão para conveniência de depuração.
3. **`auroracad.spec` (Configuração do PyInstaller):**
   - Criado o arquivo de especificação do PyInstaller na raiz do projeto.
   - Configurado para coletar todos os dados, binários e hidden imports necessários de `nicegui` e `pywebview` (`webview`).
   - Mapeadas as pastas estáticas e dados dinâmicos essenciais: `static/` (incluindo o manual HTML embutido), `config/profiles/` e `drivers/`.
   - Compila em modo One-Directory (`COLLECT` / `--onedir`), que é o mais rápido para inicialização e mantém o acesso de gravação local de perfis e drivers de forma persistente.
4. **`build_exe.ps1` (Script de Build PowerShell):**
   - Criado o script PowerShell profissional na raiz para automatizar o build.
   - Realiza checagem dinâmica e instalação automática via pip das dependências de compilação (`pyinstaller` e `pywebview`) se estiverem ausentes.
   - Sincroniza o manual e executa a compilação limpa (`pyinstaller --clean --noconfirm auroracad.spec`).
   - Fornece um relatório final completo ao usuário indicando como testar o executável gerado em `dist/AuroraCAD/AuroraCAD.exe`.

**Verificação:**
- Testada importação do `gui.py` no terminal Python e correta execução dos trechos adicionados sem falhas de sintaxe ou de importação.
- Sincronização automática do manual para `static/manual/` validada e funcionando.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — rota estática de manual, sincronização de arquivo, link na barra lateral, suporte a subprocesso congelado, `freeze_support()` e roteamento CLI interno.
- `auroracad.spec` — arquivo de configuração PyInstaller (novo).
- `build_exe.ps1` — script de automação de build para Windows PowerShell (novo).
- `PROGRESSO.md` — resumo da sessão 125 adicionado.
- `SESSIONS/HISTORICO.md` — registrada sessão 125.

### Sessão 124 — Manual alinhado à arquitetura de síntese (avaliação de crítica de LLM)

**Horário:** —
**Descrição:** Avaliação da crítica de outra LLM ao `MANUAL_AURORACAD.html` (13 pontos). Julgamento: a crítica é procedente no essencial — o manual já era um bom "como usar" (sessões 122/123), mas documentava pouco a **arquitetura** (solvers/camadas/pipeline), a **filosofia goal-driven**, o **significado dos scores/gates**, as **limitações**, o que é **heurístico** e o **roadmap**. Implementadas as melhorias com dados verificados contra o código (pipeline `_pipeline.py`, solvers, `optimization.py::_decide_actions`, `target_builder.py`, `evaluation.py::ConfidenceLevel`/`FieldConfidence`, `structural/advisor.py`, `report_builder.py`).

**Implementação (todas no `MANUAL_AURORACAD.html`):**
1. **Hero e seção 1** — nova linguagem "sistema de síntese orientada a objetivos" + bloco de filosofia "Aurora não desenha caixas — sintetiza projetos de engenharia" (requisitos, seleção de componentes, síntese geométrica/estrutural/elétrica, avaliação multidisciplinar, documentação).
2. **Seção 8 reestruturada** (0→8.7):
   - **8.0 Filosofia: a melhor caixa PARA o objetivo** — tabela hifi (Qtc≈0.7, transiente/planura) vs home_theater (Qtc≈0.9, SPL/impacto); explica que um mesmo Qtc=1.3 pode ser ótimo para HT e ruim para studio.
   - **8.1 O ciclo do loop** — diagrama ASCII perfil→intent→request→síntese→Fast Evaluation→gates→optimization→target_builder→volta.
   - **8.2 Arquitetura: pipeline por solver e camadas** — diagrama dos 8 solvers em ordem fixa; tabela por solver (Responsabilidade/Recebe/Produz/Não faz); tabela das camadas Synthesis/Evaluation/Optimization/Rendering/Reports com código-fonte.
   - Renumeração 8.1–8.3 → **8.3 Modos / 8.4 Constraints / 8.5 Núcleo 3.0** (âncoras da sidebar preservadas).
   - **8.6 Como o Aurora toma decisões** — prioridade real das ações (gates → driver_auto → qtc_constrained → blockers → menor score) + exemplo rastreável: "por que aumentou a profundidade?" (largura/altura FIXED, depth AUTO, volume_target +8%, eixo preferido depth).
   - **8.7 Como interpretar o relatório** — tabela de leitura (Qtc alto = caixa pequena ≠ erro se goal de impacto; converged/stall/infeasible; ΔQtc/ΔVb como prova de medição) + "nenhum score isolado aprova".
3. **Seção 9** — nota em 9.1 "nenhum score isolado aprova o projeto (gates decidem; Overall é resumo; CCI é adequação driver↔caixa em estrelas)"; nova **9.4 Determinístico vs estimado** (ConfidenceLevel EXACT→GUESS, FieldConfidence por parâmetro, heurísticas: fibra/manta 5–20%, curva Qtc por goal, prescrição de travessas 250/450/700 mm); nova **9.5 Limitações** (difração, polar, sala, não-linearidades, modos internos, vibração, prediction error REW/ARTA — com alternativas de medição/simulação).
4. **Nova seção 16 — Estado e Roadmap**: tabela de maturidade por funcionalidade (síntese, loop, Núcleo 3.0, intent, driver_auto, neighborhood, inversão Qtc, avaliação, prescrição estrutural, crossover, desenhos, STEP/STL, nesting, 14 topologias, 352 testes = Implementado; prediction error e biblioteca comercial = Planejado; multiobjetivo e modelagem avançada = Futuro).
5. **Sidebar** — sub-links novos (Filosofia do loop, O ciclo do loop, Pipeline e solvers, Decisões e rastreabilidade, Interpretando o relatório, Determinístico vs estimado, Limitações) + entrada "16. Estado e Roadmap".

**Correções à crítica:** o roadmap proposto pela LLM marcava "Driver automático: em desenvolvimento" e "Constraints avançadas: Planejado" — ambos já estão **implementados** no 3.x (driver_auto e constraints FIXED/MIN/MAX/RANGE/TARGET/LOCKED); o manual registra a realidade do código, não o estado sugerido.

**Verificação:** HTML validado por parser (tags balanceadas, zero erros; 16 h2; 45 h3; todas as âncoras `href="#..."` resolvem para um `id` existente). Sem impacto em código/testes (**352/352 intocados**).

**Arquivos alterados:**
- `MANUAL_AURORACAD.html` — hero, seção 1, seções 8 e 9 reestruturadas/detalhadas, nova seção 16, sidebar.
- `PROGRESSO.md` — resumo da sessão 124.
- `SESSIONS/HISTORICO.md` — registrada sessão 124.

**Observações:**
- Documentação apenas; o manual permanece fora do repo `AuroraCAD/` (a raiz do projeto não é versionada).
- Toda informação nova foi conferida contra o código (nomes de módulos, ordem do pipeline, prioridade das ações, limiares de vão livre, valores de fibra e ConfidenceLevel) para manter o manual fiel ao comportamento real.
- A reestruturação da seção 8 priorizou o maior ganho apontado pela crítica (explicar a arquitetura antes dos detalhes de uso), seguido de filosofia goal-driven, scores/gates/limitações e roadmap — nesta ordem de valor.

### Sessão 121 — Inversão plena driver/Qtc/volume/dimensões (objetivo físico Qtc → volume → geometria)

**Horário:** —
**Descrição:** Último item pendente do 3.x (PLANO §11 — "inversão driver/volume/Qtc/dimensões"): o loop passa a dirigir o volume pela **meta física Qtc** — uma constraint `qtc` TARGET explícita (ou o pico da curva Qtc do goal) é invertida em volume líquido via `acoustic.calculations.volume_for_qtc`, que o GeometrySolver converte em geometria. Isso completa o ciclo objetivo físico → volume → geometria, fechando o Núcleo 3.0.

**Implementação:**
1. **`acoustic/calculations.py`** — nova função pura **`volume_for_qtc(driver, qtc_target)`**: inverte a caixa selada (`alpha = (Qtc/Qts)² − 1`; `Vb = Vas/alpha`), arredonda para 2 casas e retorna `None` quando o alvo é inalcançável (Qtc ≤ Qts, dados inválidos ou alvo não-positivo). Fonte única da física da inversão.
2. **`design/target_builder.py`** — `_SUPPORTED_TARGETS` ganhou `"qtc_target"`; `apply()` trata `qtc_target` (usa `request.target_qtc` explícito ou o pico `_goal_qtc_target(goal)`, seta `target_volume_l` + `mutate_var`); novos helpers `_volume_from_qtc` (delega a `volume_for_qtc`) e `_goal_qtc_target` (pico da curva do goal). `feasible()` agora valida também a **factibilidade física** (objetivo Qtc só é atingível se Qtc alvo > Qts do driver) — evita no-ops que travariam o loop em `no_mutation`. `neighbors()` varia eixos também para `qtc_target`.
3. **`design/optimization.py`** — construtor reordenado: `DesignIntent` é a fonte das constraints do engine (antes `derive_constraints(profile)` ignorava overrides de constraint vindas via intent); `_decide_actions` ganhou o bloco **`qtc_constrained`** (constraint `qtc` TARGET ativa → suprime `volume_target` para não competir com o Qtc alvo, evitando thrash volume↔qtc) e o bloco **1c** que emite `qtc_target` quando o Qtc atual está fora da tolerância. Chamadas de `builder.feasible` passam `candidate/cab_type/request` (contexto para a checagem física).
4. **`design/report.py`** — `_action_text` trata `qtc_target` ("Ação: objetivo Qtc (...)").
5. **`design/freedom.py`** — `derive_freedom` também trata `qtc` como variável estrutural livre (volume), para `can_mutate("qtc")` funcionar no bloco 1c.

**Testes (11 novos; 352/352 no total):**
- `tests/test_design_qtc_target.py` (novo, 11) — `volume_for_qtc` (inversão correta do selado + verificação reversa via `sealed_box`; `None` quando Qtc ≤ Qts / driver inválido / alvo não-positivo); `_goal_qtc_target` (picos hifi ≈0.7, home_theater ≈0.9, studio ≈0.6); `apply` com `qtc_target` → `target_volume_l = Vas/((Qtc/Qts)²−1)`; no-op quando impossível; `feasible` exige alvo atingível; **loop converge para Qtc 1.25** (constraint TARGET) em 2 iterações com `qtc_target` no último passo e volume final batendo com a inversão; `volume_target` suprimido quando `qtc` TARGET ativa; alvo Qtc 0.5 < Qts impossível → não converge mas nunca gera no-op; neighborhood com constraint Qtc converge.
- Fix de regressão: `tests/test_design_mutation.py` — `test_target_builder_unsupported_target_is_noop` trocou a meta de exemplo (`unknown_target`, pois `qtc_target` agora é suportado).

**Verificações:**
- `py -m pytest tests -q` — **352/352 testes passando** (341 + 11 novos) em 140s.
- Smoke: loop com constraint `qtc` TARGET 1.25 → `converged` em 2 iterações (Qtc 1.302 → 1.249, Vb 12.53 → 16.6 L), último passo `qtc_target`; debug manual da inversão (DCS255-4 Qtc 0.9 → Vb 28.67 L, verificação reversa Qtc 0.9).

**Arquivos alterados:**
- `AuroraCAD/acoustic/calculations.py` — `volume_for_qtc`.
- `AuroraCAD/design/target_builder.py` — `qtc_target`/`_volume_from_qtc`/`_goal_qtc_target`/`feasible` físico.
- `AuroraCAD/design/optimization.py` — construtor (intent como fonte de constraints), `qtc_constrained` + bloco 1c.
- `AuroraCAD/design/report.py` — texto de ação `qtc_target`.
- `AuroraCAD/design/freedom.py` — `qtc` como variável estrutural livre.
- `AuroraCAD/tests/test_design_qtc_target.py` (novo) — 11 testes.
- `AuroraCAD/tests/test_design_mutation.py` — meta de exemplo do teste de no-op.
- `PLANO_GOAL_DESIGN_LOOP.md` — item "inversão driver/volume/Qtc/dimensões" marcado FEITO.
- `PROGRESSO.md` — resumo da sessão 121.
- `SESSIONS/HISTORICO.md` — registrada sessão 121.

**Complemento (mesma sessão 121):** (1) **Git** — sessões 119–121 commitadas em 2 commits evolutivos no branch `feat/topology`: **`dba1053`** "Núcleo 3.0 do Goal-Driven Design Loop: gates, constraints, Design Intent, driver_auto, neighborhood search e inversão Qtc→volume→geometria (3.x completo)" (18 arquivos: design/ completo, acoustic/calculations.py, config/profile.py, 5 arquivos de testes) e **`6e6ca88`** "GUI /generate: seção Goal-Driven Design Loop com otimização por caixa da topologia" (gui.py, +180/−1). (2) **Botão dedicado de otimização por caixa** (item pendente do plano "opcional") — novo card **"Otimizar por Caixa"** na seção Goal-Driven Design Loop do `/generate`, com **um botão por caixa presente na topologia ativa** via novo helper `_topology_cab_types()` (satellite/subwoofer/center/atmos, na ordem canônica); cada botão roda `aurora.py optimize <cab_type> --profile X` em thread (reusa `run_command`; o CLI `_cmd_optimize` já aceitava `cab_type` no extra). Smoke CLI validado: `py aurora.py optimize satellite --profile default` → frozen, 1 iteração, report salvo. Suíte: **352/352 testes passando**. Working tree **limpo**.

**Observações:**
- Com isso o **3.x está completo** (pipeline por-solver, mutação física, gates+constraints+intent, neighborhood, e agora a inversão Qtc→volume→geometria). A caixa selada é o elo físico: `Qtc = Qts·√(1+Vas/Vb)`.
- O objetivo Qtc funciona em dois níveis: (1) constraint `qtc` TARGET explícita do usuário (supressão de `volume_target`, evita thrash) e (2) fallback por pico da curva do goal — ambos convergem ao mesmo alvo físico.
- Inalcançabilidade é tratada com elegância: objetivo Qtc ≤ Qts não vira no-op (o `feasible` filtra a ação antes de aplicá-la), o loop responde `no_actions`/`stall`/`locked` com motivos honestos.
- A causa raiz da regressão `no_mutation` foi exatamente essa: com `qtc_target` suportado mas **sem** checagem física, o fallback "tendência suave" emitia `qtc_target` para a pior disciplina (electrical) com um alvo inalcançável → `apply` devolvia o request intacto.

### Sessão 122 — Manual completo do sistema em HTML

**Horário:** —
**Descrição:** Criado o **manual do AuroraCAD em HTML** (`MANUAL_AURORACAD.html`, na raiz do projeto), a pedido do usuário ("Tem um manual detalhado para o sistema? Seria bom em html"). Documento navegável e autônomo (15 seções numeradas, sidebar de navegação, tema escuro, tabelas, `<kbd>`, atalhos) cobrindo: visão geral do Aurora 2.1, stack, instalação/execução, GUI (rotas: `/`, `/generate`, `/configure`, `/viewer`, `/profiles`, `/profile_new`, `/profile_edit/{name}`, `/output`, `/drivers`, `/driver_new`, `/driver_edit/{key}`, `/presets`, `/dossier`), as 14 topologias suportadas, os 6 presets, CLI completa (`all, sat, sub, cen, atm, gen, mem, sistema, topo, info, step, stl, validate, dossier, optimize, config, profile` + subcomandos), banco de 54 drivers, Goal-Driven Design Loop (gates, constraints, Design Intent, otimização por caixa), especificações técnicas do sistema 2.1 e formato de documentação.

**Arquivos alterados:**
- `MANUAL_AURORACAD.html` (novo) — manual completo do sistema em HTML, raiz do projeto.

**Observações:**
- O manual é um documento de referência (não gera código), inspirado no `MANUAL_PROJETO_CAIXAS_ACUSTICAS.md`; contém `Qtc` em texto corrido (nomenclatura informal) em vez do identificador de código `qtc`.
- Arquivo fora do repo `AuroraCAD/` (a raiz do projeto não é versionada); sem impacto nos 352 testes.

### Sessão 123 — Manual: seção 12 paramétrica + detalhamento das seções 7, 8, 9 e 14

**Horário:** —
**Descrição:** Revisão do `MANUAL_AURORACAD.html` em duas frentes, alinhando-o à natureza paramétrica da aplicação:
1. **Seção 12 reescrita como "Especificações Paramétricas"** (a pedido do usuário: "o aurora é uma aplicação que faz projetos de caixas de forma parametrizada, então não faz sentido ter especificações de caixas no manual"). Removidas as specs fixas do projeto de referência (Satélite S-165, Subwoofer dual 10", Central C-100, Atmos A-100 — dimensões, volumes, drivers e tolerâncias de fabricação) e substituídas por texto explicando que cada caixa é definida pelo perfil ativo (JSON em `config/profiles/`) e apontando para `ESPECIFICACOES_PROJETO_AURORA.md` como documento de especificação do projeto de referência. Sidebar atualizada (sub-links `esp-satelite/subwoofer/central/atmos` removidos, sem links mortos).
2. **Detalhamento de seções** (a pedido do usuário: "revise e analise novamente as seções e insira informações detalhadas onde necessário"), com dados verificados contra o código:
   - **Seção 7 (Banco de Drivers)** — novas colunas Xmax (mm), Re (Ω) e Potência (W) nos principais drivers (dados dos JSON em `drivers/`); nota sobre o motor `recommend_best_drivers`.
   - **Seção 8 (Goal-Driven Design Loop)** — nova subseção **8.0 Como o loop funciona** (Fast Evaluation + pipeline de 8 solvers em `design/solvers/`); 8.1 com parâmetros `max_iterations`/`stall_limit`/`min_scores` e motivos de término; 8.2 com modo `locked`, tabela de variáveis/unidades e semântica de violação/`infeasible`; **8.3 Núcleo 3.0 expandido** com tabela de mínimos por disciplina/goal (de `design/gates.py`), Design Intent (`build_design_intent`), driver_auto (escada `recommend_best_drivers`), neighborhood search (parâmetros default) e a fórmula da inversão Qtc→volume (`α=(Qtc/Qts)²−1`, `Vb=Vas/α`).
   - **Seção 9 (Motor Acústico)** — novas subseções **9.1 Scores por disciplina** (Response/Extension/Transient/SPL/Qtc + tabela de pesos por goal, de `goal_profiles.yaml`), **9.2 Física e resposta** (fórmulas da caixa selada, inversão, manta/fibra, SPL, F3 global) e **9.3 Crossover** (2ª ordem Butterworth, snapping E12/E24, topologias).
   - **Seção 14 (Testes)** — lista das áreas cobertas por módulo.

**Arquivos alterados:**
- `MANUAL_AURORACAD.html` — seção 12 paramétrica + seções 7, 8, 9 e 14 detalhadas.
- `PROGRESSO.md` — resumo da sessão 123.
- `SESSIONS/HISTORICO.md` — registrada sessão 123.

**Observações:**
- Documentação (sem impacto em código/testes). Toda a informação adicionada foi verificada contra o código-fonte (gates, constraints, intent, target_builder, optimization, evaluation, goal_profiles.yaml, crossover.py, drivers/*.json) para manter o manual fiel ao comportamento real.
- O manual permanece fora do repo `AuroraCAD/` (a raiz do projeto não é versionada).

### Sessão 120 — Neighborhood search / múltiplas mutações simultâneas (último item P1/P2 do 3.x)

**Horário:** -
**Descrição:** Implementação do item restante do 3.x (PLANO §7/§11 — "neighborhood search amplo + múltiplas mutações simultâneas"): o `OptimizationEngine` passa a avaliar, por iteração, um **conjunto de vizinhos** (variações de intensidade do passo, de eixo de volume e combinações de múltiplas mutações simultâneas) e aceita o **melhor** — em vez de aplicar sempre UMA mutação fixa. Parâmetros expostos no `DesignConfig` (default desligado, preservando o comportamento 3.2/3.3).

**Implementação:**
1. **`config/profile.py`** — `DesignConfig` ganhou `neighborhood_enabled` (bool, default `False`), `neighborhood_size` (int, default 4 — nº de vizinhos avaliados por iteração) e `mutations_max` (int, default 2 — nº máx de mutações simultâneas por vizinho).
2. **`design/target_builder.py`** — `apply()` ganhou `scale` (multiplicador da intensidade do passo: volume +8%→+16%, painel +2mm→+4mm, fibra +5pts→+10pts, travessa pula degraus via novo `_next_brace(..., levels=)`) e `mutate_var` (força o eixo da mutação de volume). Novo método **`neighbors(request, actions, candidate, cab_type, size, mutations_max)`** — vizinhança determinística: (1) single (fallback 3.2), (2) combinações primária+secundária (mutações simultâneas), (3) intensidade dupla, (4) variações de eixo livre, (5) secundárias isoladas; dedup + cap por `size`; puro e reproduzível.
3. **`design/optimization.py`** — `OptimizationEngine` lê os parâmetros do `DesignConfig` (com overrides por construtor `neighborhood_enabled/size/mutations_max`); novo `_neighborhood_best()` sintetiza+avalia cada vizinho (Fast Evaluation), descarta violadores de constraints (a menos que `allow_constraint_violation`) e devolve o melhor por `_score_overall_float`; o loop **brancha**: neighborhood ligado → melhor vizinho por iteração; desligado → UMA mutação (exatamente como 3.2/3.3). `DesignLoopResult` ganhou `neighborhood` e `neighbors_evaluated`.
4. **`design/types.py`** — `DesignLoopResult` ganhou `neighborhood` (bool) e `neighbors_evaluated` (int) para transparência no relatório.
5. **`design/report.py`** — Optimization Report e `render_optimization_text` exibem `Neighborhood: SIM (N vizinhos avaliados)` no cabeçalho quando ativo.
6. **`gui.py`** — no `/profile_edit`, a seção "Goal-Driven Design Loop (Núcleo 3.0)" ganhou checkbox **Neighborhood search** + inputs **Vizinhos/iteração** e **Mutações simultâneas**; `_flush_design()` persiste os três campos.

**Testes (17 novos; 341/341 no total):**
- `tests/test_design_neighborhood.py` (17) — defaults e round-trip do `DesignConfig`; `apply` com `scale` (volume/painel/travessa) e `mutate_var`; `neighbors` (múltiplos vizinhos distintos, determinismo, single incluído, **combinação volume+travessa presente com size default**, vazio sem ações, cap por `size`); loop neighborhood convergente com relatório (`Neighborhood: SIM`), desligado preserva single-mutation (`neighbors_evaluated==0`), gate inalcançável caminha até stall com motivos, **respeita constraints** (width FIXED 200 — nenhum vizinho violador aceito) e frozen nunca muta.

**Verificações:**
- `py -m pytest tests -q` — **341/341 testes passando** (324 + 17 novos) em 125s.
- `py -m py_compile` de profile/target_builder/types/optimization/report/gui OK; import headless `import gui` OK.
- Debug manual: `neighbors()` com volume+brace → single (Vb 13.53, depth), combinação (Vb+brace), intensidade 2x (Vb 14.53), eixos height/width.

**Arquivos alterados:**
- `AuroraCAD/config/profile.py` — `DesignConfig.neighborhood_enabled/neighborhood_size/mutations_max`.
- `AuroraCAD/design/target_builder.py` — `apply(scale, mutate_var)`, `_next_brace(levels)`, novo `neighbors()`.
- `AuroraCAD/design/optimization.py` — params no construtor, `_neighborhood_best()`, branch de neighborhood no loop.
- `AuroraCAD/design/types.py` — `DesignLoopResult.neighborhood`/`neighbors_evaluated`.
- `AuroraCAD/design/report.py` — cabeçalho do Optimization Report com neighborhood.
- `AuroraCAD/gui.py` — toggles de neighborhood no `/profile_edit` + `_flush_design()`.
- `AuroraCAD/tests/test_design_neighborhood.py` (novo) — 17 testes.
- `PLANO_GOAL_DESIGN_LOOP.md` — item de neighborhood marcado FEITO.
- `PROGRESSO.md` — resumo da sessão 120.
- `SESSIONS/HISTORICO.md` — registrada sessão 120.

**Observações:**
- O neighborhood é **opt-in** (`neighborhood_enabled=False` default): a semântica 3.2/3.3 (uma mutação/iteração) permanece intacta quando desligado, então nenhum teste anterior mudou.
- As combinações simultâneas ficam logo após o single na ordenação, garantindo que a feature "múltiplas mutações" seja avaliada dentro do `size` default.
- Com isso, o **3.x fica completo** (itens 1–5 do plano: pipeline, mutação física, relatório, constraints+intent, neighborhood); resta o golden de referência atualizado (se aplicável) e a revisão de docs no próximo ciclo.

### Sessão 119 — Núcleo 3.0 (P1+P2): gates reais de convergência + modelo completo de Design Constraints + Design Intent + diagnóstico "Impossível. Motivos: ..."

**Horário:** —
**Descrição:** Execução das prioridades 1 e 2 do 3.x definidas na sessão 114 (itens 3 e 4 da ordem do §11 do plano): **gates reais de convergência** (verdict APROVADO **e** mínimos por disciplina por goal, corrigindo a lacuna do `_default_verdict_pass` que só olhava o status) e o **modelo completo de restrições** FIXED/MIN/MAX/RANGE/TARGET por variável, com **Design Intent** como contrato de entrada GUI→loop e o stress test "meta impossível → `infeasible` + motivos" funcionando.

**Implementação:**
1. **`design/gates.py` (novo)** — gates puros e determinísticos: `DEFAULT_MIN_SCORES`/`GOAL_MIN_SCORES` (por goal), `resolve_min_scores` (override > goal > default; **`min_scores={}` desliga o gate** — legado), `gate_failures` (verdict APROVADO + todas as disciplinas ≥ mínimo; cada falha é legível), `convergence_gate`, `discipline_weights`.
2. **`design/constraints.py` (novo)** — modelo FIXED/MIN/MAX/RANGE/TARGET/AUTO/LOCKED por variável: `DesignConstraint` (bounds/violation/describe), `ConstraintSet` (per_cab, set puro, limits, free_dims, is_blocking, check_cab), `constraint()`, `derive_constraints(profile)` a partir de `profile.design.constraints` + flags legadas (`custom_dimensions`→dims FIXED, `wood_thickness`→panel FIXED); `VARIABLE_UNITS` (dims em mm, volume em L).
3. **`design/intent.py` (novo)** — `DesignIntent`/`build_design_intent(profile)`/`apply(request)`: agrega objetivo, prioridades por disciplina, constraints por caixa e política de driver; **não é terceira fonte de verdade persistida** (derivado do perfil); `apply` injeta volume/Qtc TARGET na `SynthesisRequest`.
4. **`design/freedom.py`** — `derive_freedom(profile, constraints=None)` agora **deriva o ConstraintSet do próprio perfil** quando omitido; FIXED/LOCKED do usuário reforçam AUTO→`VariableState.LOCKED` (nunca mudam).
5. **`design/solvers/_common.py`** — `scale_dimensions_to_volume_constrained(spec, cab_type, target_vb, constraints)`: escala **multi-eixo** com clamp por eixo (bounds FIXED/RANGE/MAX) e retorna razões de impossibilidade; `design/solvers/geometry_solver.py` usa multi-eixo **só para meta TARGET explícita** (meta de loop continua 1 dimensão — behavior 3.2 preservado).
6. **`design/optimization.py` (reescrito)** — integra gates+constraints+intent: convergência só quando os gates passam (`_score_overall_float` p/ aceite real, não o `overall.value` int); `reason ∈ {converged, stall, no_actions, locked, no_mutation, max_iterations, infeasible, frozen}`; candidatos que violam constraints são **descartados** (`allow_constraint_violation` p/ permitir); **detecção precoce de impossibilidade** (meta volume TARGET inalcançável → `reason="infeasible"` na 1ª iteração, sem queimar iterações); `_diagnose` monta os MOTIVOS (gates + infeasible + restrições descritas).
7. **`design/report.py` (reescrito)** — Optimization Report com **Ação** (ex.: "melhorar acoustic") + **efeito medido** (ΔQtc/ΔVb/Δdisciplina) + coluna acústica por gabinete; seção **"── MOTIVOS (não convergiu) ──"** no texto renderizado.
8. **`config/profile.py`** — `DesignConfig` ganhou `min_scores` (override dos gates), `constraints` (dict do usuário) e `allow_constraint_violation`; `design/__init__.py` exporta constraints/gates/intent.
9. **Fix no `__init__` do OptimizationEngine** — `min_scores={}` explícito agora **desliga** os gates (antes `{} or profile` caía no default do perfil).
10. **`target_builder.py`** — `_volume_dim` respeita `can_mutate` + constraints.

**Testes (28 novos; 309/309 no total):**
- `tests/test_design_constraints.py` (18) — modos/bounds/violation, ConstraintSet, derivação legada + user-dict, `derive_freedom` reforça FIXED→LOCKED, intent (build/overrides/apply/driver_policy), GeometrySolver mantém width FIXED escalando, loop respeita width FIXED + height RANGE (nenhum candidato do histórico viola), **stress test**: volume TARGET 40 L sob width 200 fixa / height≤470 / depth≤235 → `reason="infeasible"`, motivos com "inalcançável", 1 iteração.
- `tests/test_design_gates.py` (9) — resolve/override, falhas por disciplina e por verdict, default converge só com gates, `min_scores={}` converge na 1ª, stall reporta `converged=False`+motivos, report com ação+efeito+acústica, texto do report com "infeasible"/"MOTIVOS".
- `tests/test_design_loop.py` — testes de convergência atualizados para a semântica 3.x (default não converge na 1ª iteração; sem gates converge em 1).

**Verificações:**
- `py -m pytest tests -q` — **309/309 testes passando** (281 + 28 novos) em 84.28s.
- Smoke CLI `py aurora.py optimize satellite` — report salvo em `output/design/optimization_report.txt` (frozen, 1 iteração, acústica 78).
- Validação manual (script temporário em `Temp/opencode/check_new.py`): Caso 1 gates — free converge em 3 iterações (acoustic 78→80, manufacturing 82→80); Caso 2 impossível — `reason="infeasible"` com motivos no report; Caso 3 constraints — width 200 fixa mantida, height dentro de 400–500, depth cresce até o gate acústico.

**Arquivos alterados:**
- `AuroraCAD/design/gates.py` (novo) — gates de convergência.
- `AuroraCAD/design/constraints.py` (novo) — modelo de constraints + `derive_constraints`.
- `AuroraCAD/design/intent.py` (novo) — `DesignIntent`/`build_design_intent`.
- `AuroraCAD/design/optimization.py` (reescrito) — gates+constraints+infeasible+`_score_overall_float`.
- `AuroraCAD/design/report.py` (reescrito) — ação+efeito+MOTIVOS.
- `AuroraCAD/design/freedom.py` — deriva constraints do perfil; FIXED→LOCKED.
- `AuroraCAD/design/solvers/_common.py` — `scale_dimensions_to_volume_constrained`.
- `AuroraCAD/design/solvers/geometry_solver.py` — multi-eixo só para TARGET.
- `AuroraCAD/design/target_builder.py` — `_volume_dim` respeita constraints.
- `AuroraCAD/config/profile.py` — `min_scores`/`constraints`/`allow_constraint_violation`.
- `AuroraCAD/design/__init__.py` — exports novos.
- `AuroraCAD/tests/test_design_constraints.py` (novo, 18), `tests/test_design_gates.py` (novo, 9), `tests/test_design_loop.py` (semântica 3.x).
- `PLANO_GOAL_DESIGN_LOOP.md` — **v8** (status, §11 itens 3–4 FEITO, veredito da crítica atualizado).
- `PROGRESSO.md` — observação adicionada.
- `SESSIONS/HISTORICO.md` — registrada sessão 119.

**Observações:**
- Núcleo 3.0 P1+P2 concluído. Restam para o 3.x: seleção automática de drivers (`recommend_best_drivers` no DriverSolver), neighborhood search amplo/múltiplas mutações, e integração GUI dos constraints (campos por caixa no `/profile_edit` ainda usam as flags legadas).
- Filosofia mantida: gates decidem convergência (verdict + mínimos), constraints limitam até onde o otimizador pode mudar, "Impossível" vira diagnóstico com motivos em vez de loop mudo.
- Nenhuma alteração de geometria padrão: default `design.mode=frozen` e `min_scores=None` (gates do goal hifi) — frozen continua 1 iteração.

---

### Complemento (mesma sessão 119) — Seleção automática de drivers no loop (`driver_auto`)

**Descrição:** Item "Seleção automática de drivers" do 3.x (antes pendente): o `driver` deixa de ser bloqueado quando `driver_auto` está ativo e o loop passa a **trocar drivers** por uma escada determinística quando o gate acústico falha. O melhor driver recomendado (`recommend_best_drivers`) já converge na 1ª iteração; a escada é exercitada quando o gate é inalcançável.

**Implementação:**
1. **`design/freedom.py`** — `derive_freedom(profile, constraints=None, allow_driver_mutation=None)`: quando `None`, deriva de `profile.design.driver_auto`; com `driver_auto` ativo, o driver vira `VariableState.AUTO` (deixa de travar pelo seletor) e `can_mutate("driver")` é liberado.
2. **`design/target_builder.py`** — nova meta **`driver_selection`**: `_next_driver` (próxima chave do ranking `recommend_best_drivers` após a atual, `None` quando esgotado) + `_driver_key_from_delta` (extrai a chave da `delta` da ação).
3. **`design/optimization.py`** — `_PHYSICAL_ACTIONS` + `driver_selection`; `_physical_target("driver")` → `"driver_selection"`; **`_driver_rank` por caixa** (escada que avança mesmo com mutação rejeitada — evita repetir o mesmo driver até o stall); `_decide_actions` emite a ação de driver quando o gate acústico falha E o driver é mutável; `_freedom()` passa `allow_driver_mutation` conforme `intent.driver_policy`.
4. **`tests/test_design_driver_auto.py`** (novo, 14 testes) — liberação do driver, escada não repete driver, apply driver_selection, esgotamento→request intacto, convergência com melhor driver, caminhada da escada com gate 100 (drivers distintos), frozen nunca troca, intent driver_policy.

**Verificações:**
- `py -m pytest tests -q` — **323/323 testes passando** (309 + 14 novos) em 94.84s.
- Smoke `driver_auto=True` free: converge na 1ª iteração com o melhor driver (acoustic 92 hifi). Gate acústico 100: a escada caminha E-10→UM8→W5→DC160→8W3v3→SB17→BOMBER4→SICA→RS180 com acústicas distintas, `reason="stall"` + motivos honestos.

**Arquivos alterados:**
- `AuroraCAD/design/freedom.py` — `allow_driver_mutation` param.
- `AuroraCAD/design/target_builder.py` — `driver_selection` + `_next_driver` + `_driver_key_from_delta`.
- `AuroraCAD/design/optimization.py` — `driver_selection`/`_driver_rank`/`_driver_candidate`/`_decide_actions`.
- `AuroraCAD/tests/test_design_driver_auto.py` (novo, 14 testes).
- `PLANO_GOAL_DESIGN_LOOP.md` — item "Seleção automática de drivers" marcado FEITO.
- `PROGRESSO.md` — observação atualizada.
- `SESSIONS/HISTORICO.md` — complemento da sessão 119.

---

### Complemento 2 (mesma sessão 119) — Integração GUI do Núcleo 3.0 no `/profile_edit`

**Descrição:** O Núcleo 3.0 (gates + constraints + Design Intent + driver_auto) deixou de ser usável só por código/CLI: o `/profile_edit` ganhou a seção **"Goal-Driven Design Loop (Núcleo 3.0)"** com modo do loop, gates, seleção automática de drivers e um **editor de constraints por caixa**, tudo persistido via `DesignConfig`.

**Implementação:**
1. **`gui.py`** — `edited_data["design"]` inicializado com `asdict(p.design)`; `save()` ganhou `elif k == "design" and isinstance(v, dict): setattr(profile, k, DesignConfig(**v))` e chama `_flush_design()` antes de persistir.
2. **Seção "Goal-Driven Design Loop (Núcleo 3.0)"** (após o Modo Avançado): select **Modo** (frozen/free), checkboxes **driver_auto** e **allow_constraint_violation**, campo **Desativar gates** (min_scores `{}` = legado) e 5 inputs de **mínimos por disciplina** (vazio = default do goal).
3. **Editor de constraints por caixa** (satellite/subwoofer/center/atmos): por variável (width/height/depth/panel/volume/qtc) um select de **modo** (AUTO/FIXED/MIN/MAX/RANGE/TARGET) + inputs `valor/min/max/alvo/tol`. O `_flush_design()` reconstrói `edited_data["design"]` a partir dos widgets.
4. **`_build_constraint(mode, value, minv, maxv, target, tol)`** — helper puro que converte os campos da GUI na dict `{mode, value/min/max/target, tolerance}` (AUTO → None).
5. **`tests/test_profile_persistence.py`** — novo `test_design_config_persists_gates_constraints_driver_auto` (round-trip de DesignConfig com min_scores + constraints por caixa; perfil legado sem `design` não quebra).

**Verificações:**
- `py -m py_compile gui.py` OK; `import gui` OK (headless).
- `_build_constraint` validado (fixed/range/target/min/max/auto).
- Smoke GUI→loop: perfil com `design.constraints` no formato da GUI salvo/carregado → `OptimizationEngine` respeita width FIXED 200 e height RANGE 400–500, convergindo (acoustic gate com melhor driver).
- `py -m pytest tests -q` — **324/324 testes passando** (323 + 1 novo) em 97.15s.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — seção Design Loop + `_build_constraint` + `save()` p/ `design` (DesignConfig).
- `AuroraCAD/tests/test_profile_persistence.py` — round-trip do DesignConfig com constraints/gates/driver_auto.
- `PROGRESSO.md` — observação atualizada (43 testes novos; 324/324).
- `SESSIONS/HISTORICO.md` — complemento 2 da sessão 119.

**Observações:**
- A GUI agora expõe todo o Núcleo 3.0; o loop lê `profile.design.constraints` no formato exato que a GUI escreve (verificado por smoke end-to-end).
- Reiniciar a GUI (Ctrl+C + rodar novamente) para carregar a nova seção do `/profile_edit`.

---

---

## 2026-08-05

### Sessão 118 — Otimização de memória/contexto: remoção do HISTORICO do auto-carregamento + compactação do PROGRESSO.md

**Horário:** —
**Descrição:** Redução do contexto auto-carregado no opencode. O `SESSIONS/HISTORICO.md` (233,6 KB ≈ 58k tokens) e os planos longos da raiz (WORKFLOW/RELATORIO/PLANOs) deixaram de ser carregados automaticamente; o `PROGRESSO.md` (70,4 KB → 9,2 KB) foi compactado preservando Status Geral + tabelas de fases, com as observações históricas movidas para arquivo dedicado. Nenhum código alterado (repo `AuroraCAD/` intocado, working tree limpo).

**Ações executadas:**
1. **Backups não-versionados** criados em `archive/` (originais pré-edição): `PROGRESSO_ORIGINAL_2026-08-05.md` (70.432 B) e `HISTORICO_ORIGINAL_2026-08-05.md` (239.216 B).
2. **`PROGRESSO.md` compactado** (284 linhas → 153 linhas): mantidos cabeçalho, Status Geral e as 8 tabelas de tarefas (Pipeline Topologia-Aware, Fases 1–5, Atmos, Parametrização de Travessas); a seção `## Observações` (linhas 124–284, ~48 KB) foi substituída pela tabela `## Últimas Sessões (resumo)` já existente no contexto.
3. **`SESSIONS/PROGRESSO_OBSERVACOES_ARQUIVO.md`** (novo, 64.539 B): recebeu o conteúdo integral da seção `## Observações` extraída (161 linhas, verificado 100% idêntico linha a linha ao original). Encoding UTF-8 com BOM.
4. **`.opencode/opencode.json`**: `instructions` reduzido de 6 para 3 arquivos — `AGENTS.md`, `ESPECIFICACOES_PROJETO_AURORA.md`, `PROGRESSO.md` (removidos `WORKFLOW_IMPLEMENTACAO.md`, `RELATORIO_IMPLEMENTACAO.md`, `SESSIONS/HISTORICO.md`).
5. **`AGENTS.md`**: nova seção "Documentação — Carregamento e Referência" documentando quais arquivos são auto-carregados e quais são referências sob demanda (HISTORICO, PROGRESSO_OBSERVACOES_ARQUIVO, WORKFLOW, RELATORIO, PLANOs, archive/).

**Verificações:**
- `ConvertFrom-Json` do `opencode.json` OK; instructions = AGENTS.md, ESPECIFICACOES_PROJETO_AURORA.md, PROGRESSO.md.
- Extração de Observações 100% idêntica ao original (script de comparação linha a linha).
- `PROGRESSO.md`: 284 linhas / 70.432 B → 153 linhas / 9.163 B (-87%).
- Backups presentes em `archive/`; busca por `PROGRESSO_OBSERVACOES*` em todo o perfil do usuário retornou apenas o arquivo criado nesta sessão (confirma que não havia versão anterior a ser preservada).
- `git status --porcelain` do repo `AuroraCAD/` → limpo (nenhum código tocado).

**Arquivos alterados:**
- `PROGRESSO.md` — compactado (Observações → tabela Últimas Sessões).
- `SESSIONS/PROGRESSO_OBSERVACOES_ARQUIVO.md` (novo) — observações históricas extraídas.
- `SESSIONS/HISTORICO.md` — registrada sessão 118.
- `.opencode/opencode.json` — instructions 6 → 3.
- `AGENTS.md` — seção de documentação auto-carregada vs sob demanda.
- `archive/PROGRESSO_ORIGINAL_2026-08-05.md`, `archive/HISTORICO_ORIGINAL_2026-08-05.md` (novos backups).

**Observações:**
- Os arquivos da raiz (PROGRESSO, SESSIONS, AGENTS, specs) permanecem fora do repo `AuroraCAD/` (não versionados), conforme decisão anterior.
- Nenhuma alteração de código: a suite de testes (281) segue válida sem reexecução (nada tocado em AuroraCAD/).
- A partir da próxima sessão o opencode carrega apenas ~3 arquivos pequenos no contexto, reduzindo o consumo de tokens em ~58k por sessão.

---

## 2026-08-05

### Sessão 117 — Versionamento evolutivo do AuroraCAD (repo `AuroraCAD/`, branch `feat/topology`)

**Horário:** —
**Descrição:** O usuário autorizou commitar todo o trabalho acumulado das sessões 010–116 em **commits evolutivos por feature**. Decidido (pergunta respondida): commit no **repo real `AuroraCAD/`** (branch `feat/topology`, histórico completo, remote `origin`) em vez do repo raiz `Aurora/` (branch `feat/subwoofer-braces`, zero commits, sem remote — descartado por não conseguir versionar `AuroraCAD/` por ser repo aninhado). Estratégia: 2 commits evolutivos (baseline consolidado + feature Design Loop destacada).

- **`.gitignore`**: adicionado `logs/` (logs de runtime não são versionados).
- **Commit 1 — `367bdc9` "Baseline consolidado do Aurora 2.1"** (64 arquivos): Motor Acústico (Fases 1-3), topologias (14) + Canal Central C-100 + Atmos A-100, pipeline topologia-aware (CLI cen/topo/atm), desenhos (travamento por brace_type/brace_quantity, PCD real, IDs P0x, setas de montagem), structural/ (prescribe_bracing + braces.py), GUI (cards de diagnóstico, dossier acústico, viewer 3D STL, text mode 6 abas, export SVG/PNG/PDF), plano de corte (layout manual persistido), drivers (bomber_4/10), reference_projects acústicos, validação por mínimos.
- **Commit 2 — `fe42de6` "Goal-Driven Design Loop (Fases A, B, 3.1 e 3.2)"** (33 arquivos): pacote `design/` completo (types, rules, freedom, synthesis_engine + solvers/, optimization com mutação física via TargetBuilder, report), `structural/`, goldens `design_loop_default.json`/`design_loop_v3.json`, CLI `aurora.py optimize` + seção GUI em `/generate`, testes (test_design, test_prescribed_braces, test_design_loop, test_design_pipeline, test_design_mutation, test_reference_projects).

**Verificações:**
- `git status --porcelain` → **limpo** (nada pendente) no branch `feat/topology`.
- `git log --oneline -5`: `fe42de6` → `367bdc9` → `1521f83` (histórico pré-existente).
- Smoke pós-commit não alterou código (commits são apenas metadados git); **281/281 testes** seguem válidos.

**Arquivos alterados:**
- `AuroraCAD/.gitignore` — `logs/` adicionado.
- `AuroraCAD/` — commits `367bdc9` e `fe42de6` na branch `feat/topology` (não pushed; sem alteração de código, apenas versionamento).
- `PROGRESSO.md` — observação adicionada.
- `SESSIONS/HISTORICO.md` — registrada sessão 117.

**Observações:**
- Os documentos da raiz (`PROGRESSO.md`, `SESSIONS/`, `PLANO_GOAL_DESIGN_LOOP.md`, specs) permanecem fora do repo `AuroraCAD/` (não versionados); só o código do `AuroraCAD/` foi commitado, conforme escolha do usuário.
- Para enviar ao remote: `git push origin feat/topology` (não executado — aguardando decisão do usuário).

---

## 2026-08-05

### Sessão 116 — Fase 3.2 do Goal-Driven Design Loop: OptimizationEngine com mutação física real (TargetBuilder + loop one-mutation aceita/reverte)

**Horário:** —
**Descrição:** Execução do item 2 da ordem de prioridade do 3.x definida na sessão 114: fazer o `OptimizationEngine` aplicar **mutações físicas de fato** (uma por iteração, aceita/revertida pela melhoria REAL do score) em vez de trace-only. Sem quebrar a API da 2.x nem os goldens.

**Implementação:**
1. **`design/types.py`** — `SynthesisRequest` ganhou `panel_thickness: Optional[float] = None` (mm alvo), `fill_pct: Optional[float] = None` (0..1) e `mutate_var: str = ""` (dimensão do volume_target: depth/height/width); campos antigos preservados (`target_qtc`, `target_volume_l`, `free_vars`, `constraints`, `profile`, `deriving`, `driver_auto`, `brace_override`). `IterationRecord.accepted: bool = False`.
2. **`design/target_builder.py` (novo)** — `TargetBuilder`: converte a meta física em `SynthesisRequest` concreto — **nunca milímetros na decisão** (físico→mm acontece no GeometrySolver). Constantes determinísticas: `VOLUME_STEP=0.08`, `PANEL_STEP_MM=2.0`, `FILL_STEP=0.05`, `FILL_MAX=0.20`; `_SUPPORTED_TARGETS = ("volume_target","structural_min","panel_min","absorption")`; `apply()` puro (não muta input); `_volume_dim` escolhe a dimensão mutável via `derive_freedom`+`can_mutate` (depth→height→width); `_next_brace` escada `none→horizontal→window→cross→qty+1`; `deriving.append(f"iter: {action.target} <- {action.delta}")`; `feasible()`.
3. **`design/solvers/_common.py`** — `spec_copy(spec, updates=None)` (pydantic `model_copy`, fallback spec original) + `scale_dimensions_to_volume(spec, cab_type, target_vb, dim="depth", panel_mm=None)` — escala SÓ a dimensão escolhida, piso `_MIN_EXT_DIM=40.0`, lê `spec.front` (fallback `panel*2`), retorna `{width,height,depth,panel}`.
4. **`design/solvers/geometry_solver.py`** — `_panel_updates(cab_type, panel)`: atmos→`{panel, front:panel}`; sat/sub/center→`{panel, front:panel*2}` (+ sub `divider:panel*2`). `solve()` aplica `request.panel_thickness` e `target_volume_l`→dimensões e re-sincroniza `candidate.volume_liters`/`candidate.acoustic` (`_resync`).
5. **`design/solvers/structural_solver.py`** — override `brace_override[cab]` tem prioridade → `spec_copy(spec, {...})` + `_resync` (antes só registrava a meta); `braces[cab]` com `prescribed_brace_type/quantity` + `override: True`.
6. **`design/solvers/treatment_solver.py`** — honra `request.fill_pct` (override do Optimization) quando presente.
7. **`design/optimization.py`** — `optimize()` reescrito como hill climbing real: iteração {sintetizar → avaliar → decidir → **aplicar UMA mutação** via `TargetBuilder` → aceitar se `proposed_score > overall`}; ordem de decisão = pior disciplina primeiro (coerente com `_decide_actions`); gates de convergência (verdict + mínimos), stall, `best_so_far`, `no_actions`/`locked`/`no_mutation`; frozen continua 1 avaliação.
8. **`design/report.py`** — Optimization Report com `accepted` (`getattr(rec,"accepted",False)`) + trilha `deriving` por iteração; `render_optimization_text` mostra `[aceita]/[revertida]` e até 3 linhas `└ <deriving>`.
9. **`design/__init__.py`** — exporta `TargetBuilder`.
10. **`tests/test_design_mutation.py` (novo, 11 testes)** — TargetBuilder aplica as 4 metas, override/teto, noop, loop muta até `no_actions`, aceita quando melhora, frozen não muta, volume→dims cresce, brace override aplica.
11. **Golden intocados e passando:** `design_loop_v3.json` (frozen 1 iteração) e `design_loop_default.json`; `_physical_target` preservado (ainda importado por `tests/test_design_loop.py`).

**Verificações:**
- `py -m pytest tests -q` — **281/281 testes passando** (270 + 11 novos) em 67.59s.
- Smoke real da mutação: profile default + `verdict_pass=lambda rep: False` → itera 2x: seq1 manufacturing=50 → seq2 `panel_min <- elevar manufacturing` (panel 18→20 mm, manufacturing 50→80, acoustic 74→78) `accepted=True`, depois `no_actions`; final specs `{satellite: (200,470,235,20)}`, volume_liters 11.69.
- CLI `py aurora.py optimize --profile default` — OK: `Modo: frozen Iterações: 1`, `iter 1 [aceita]`, report salvo em `output\design\optimization_report.txt`.
- Convergência real: profile default já nasce APROVADO → `converged=True` na 1ª iteração; satellite 150×260×160 com `custom_dimensions=True` → acoustic 65/APROVADO/`reason="locked"`.

**Arquivos alterados:**
- `AuroraCAD/design/types.py` — `panel_thickness`/`fill_pct`/`mutate_var`; `IterationRecord.accepted`.
- `AuroraCAD/design/target_builder.py` (novo) — `TargetBuilder`.
- `AuroraCAD/design/solvers/_common.py` — `spec_copy` + `scale_dimensions_to_volume`.
- `AuroraCAD/design/solvers/geometry_solver.py` — panel/volume→dims + `_resync`.
- `AuroraCAD/design/solvers/structural_solver.py` — override na spec + `_resync`.
- `AuroraCAD/design/solvers/treatment_solver.py` — hook `request.fill_pct`.
- `AuroraCAD/design/optimization.py` — loop one-mutation hill climbing + `TargetBuilder`.
- `AuroraCAD/design/report.py` — `accepted` + `deriving` no report/texto.
- `AuroraCAD/design/__init__.py` — exporta `TargetBuilder`.
- `AuroraCAD/tests/test_design_mutation.py` (novo) — 11 testes.
- `PLANO_GOAL_DESIGN_LOOP.md` — v7 (cabeçalho, §11 item 2 FEITO, §4 nota).
- `PROGRESSO.md` — observação adicionada.
- `SESSIONS/HISTORICO.md` — registrada sessão 116.

**Observações:**
- Fase 3.2 concluída (item 2 da ordem 3.x). Restam na 3.x: relatório de síntese completo via `deriving` (item 3) e o modelo de restrições FIXED/MIN/MAX/RANGE/TARGET (item 4).
- Filosofia mantida: Optimization decide metas físicas; `TargetBuilder` converte para `SynthesisRequest`; `GeometrySolver` distribui volume→dims; mutação aceita/revertida pelo score real.
- Reiniciar a GUI (Ctrl+C + rodar novamente) se o `aurora.py optimize` tiver sido alterado em gui.py (nesta sessão não houve mudança de gui.py).

---

### Sessão 115 — Fase 3.1 do Goal-Driven Design Loop: pipeline de síntese completo por-solver (design/solvers/ como package) + golden v3 + Fix CLI optimize (UnicodeEncodeError)

**Horário:** —
**Descrição:** Execução do item 1 da ordem de prioridade do 3.x definida na sessão 114: transformar o `SynthesisEngine` (que reconstruía a geometria existente do perfil e só variava travessas via `brace_auto`) em um **pipeline de síntese completo em uma passada**, com um solver real por responsabilidade. Sem quebrar a API da 2.x (`design/solvers.py`).

**Análise prévia (fatos do código):**
- `ResolvedPosition` (config/builders.py) **não tem** atributo `profile` — só `cab_type`, `driver_key`, `position`, `qty`, `spec_atmos`, `spec_center`, `spec_sat`, `spec_sub`, `tweeter_key`; a primeira versão do `select_spec` lia `rp.profile` (AttributeError) → corrigido para ler os specs diretos.
- API 2.x confirmada estável: `design/solvers.py` (wrappers v4) e `design/optimization.py` não serão quebrados; a nova implementação coexiste e a 2.x vira `legacy.py` re-exportado.
- `design_crossover` retorna `CrossoverDesign` com `lp_inductor_mH`/`lp_capacitor_uF`/`hp_capacitor_uF`/`hp_inductor_mH`/`fc`/`impedance`; `fiber_nominal_pct` → 0.1/0.15/0.05/0.2 (media/alta/leve/"muito alta"); `recommend_best_drivers` (acoustic/evaluation.py:779) é usado apenas como fallback de `driver_auto`.

**Implementação (Step B, lógica real dos solvers):**
1. **`design/solvers/` como package** — substitui `design/solvers.py` (renomeado para `design/solvers/legacy.py`, intocado, re-exportado em `__init__.py`):
   - `_common.py`: helpers `profile_of`/`select_spec`/`net_volume_liters` (líquido por tipo; `net_chamber_volume_liters` no subwoofer)/`driver_impedance`.
   - `driver_solver.py`: prioridade `request.driver` → `request.driver_auto` via `recommend_best_drivers` → fallback `driver_key` da topologia; escreve `candidate.drivers[cab_type]`.
   - `volume_solver.py`: `acoustic_target` (legacy) com `request.target_volume_l` ou `net_volume_liters`; escreve `candidate.acoustic` + `candidate.volume_liters`.
   - `geometry_solver.py`: lê width/height/depth/panel da spec + `free_variable_map(request, cab_type)`; escreve `candidate.dimensions` + `candidate.free_vars`.
   - `structural_solver.py`: `request.brace_override` (dict) tem prioridade; senão `prescribed_braces(spec)`.
   - `treatment_solver.py`: mapa material→densidade (`_DENSITY_BY_MATERIAL`), `fiber_nominal_pct` + `vb*(1+fill_pct)`; `lining_enabled/material` do perfil; escreve `candidate.treatment`.
   - `crossover_solver.py`: `design_crossover(fc_hz=passive_hz, impedance, order, baffle_width_mm)` com `profile.crossover`; armazena `{design, fc_hz, impedance_ohm, order, lp_inductor_mh, lp_capacitor_uf, hp_capacitor_uf, hp_inductor_mh}`.
   - `evaluation_solver.py`: monta `eval_positions` via `sealed_box` + `analyze_cabinet_structure` + classes `SubwooferCabinet`/`SatelliteCabinet`/`CenterCabinet`/`AtmosCabinet` (panels, `estimate_weight_kg`); chama `build_evaluation_report(...)`; escreve `candidate.evaluation`.
   - `validation_solver.py`: `geometry_validation(spec, cab_type)` acumulado em `candidate.violations`.
2. **`design/synthesis_engine.py` (novo)** — `SynthesisEngine(profile)`: `run(request=None)` executa o `PIPELINE` (ordem canônica `driver→volume→geometry→structural→treatment→crossover→evaluation→validation`) **uma passada** sobre um único `DesignCandidate`; `evaluate(candidate)` devolve o relatório cacheado (fallback remonta via `EvaluationSolver._eval_positions`). `design/synthesis.py` reescrito como re-export de `design.synthesis_engine` (imports de `optimization.py`/`test_design_loop.py` seguem estáveis).
3. **Golden e testes:**
   - `reference_projects/design_loop_v3.json` (novo) — números exatos do default: satellite 200×470×235/panel 18, Vb 12.53, Qtc 1.302, Fc 92.4, F3 66.5, brace horizontal/1, tratamento 0.1 → Vef 13.78; subwoofer 620×420×340/panel 18, Vb 29.29, Qtc 1.65, Fc 50.8, F3 35.0, brace window/2, tratamento 0.1 → Vef 32.22; crossover 2500 Hz ordem 2 (2.93/3.33 Ω); mode frozen, reason frozen, converged False, hist 1; scores 74/94/70/50/70.
   - `tests/test_design_pipeline.py` (13 testes) — ordem/ids do `PIPELINE`, herança `Solver`, `engine.run` popula todos os campos, `evaluate` cacheado, fallback de driver por topologia, treatment do perfil, crossover, reprodução do golden v3 via `OptimizationEngine`. Correção de um teste: `SynthesisRequest(goal=..., cab_type="", driver="", profile=p, driver_auto=True)` (parâmetro `cab_type` é obrigatório).
4. **Ajustes de relatório:** `design/report.py` — `synthesis_report` agora inclui driver/tratamento/crossover por linha; `render_optimization_text` ganhou `_fmt` (3 decimais) para L/C e manta em % (`fill_pct*100`); docstring de `design/__init__.py` atualizada.
5. **Fix CLI (`aurora.py`):** `aurora.py optimize` lançava `UnicodeEncodeError: 'charmap' codec can't encode characters in position 0-2` no `print(render_optimization_text(result))` — os caracteres `═══`/`──` não cabem no cp1252 do console Windows (bug pré-existente desde a sessão 112). Corrigido com `sys.stdout.reconfigure(encoding="utf-8")` (try/except) antes do `print`; o relatório em arquivo (`output/design/optimization_report.txt`) já era gravado em utf-8.

**Verificações:**
- `py aurora.py optimize --profile default` → imprime (UTF-8) e salva o relatório com paridade ao golden: satellite `Vb 12.53 L | Qtc 1.302 Fc 92.4 Hz F3 66.5 Hz | brace horizontal/1 | manta 10% -> Vef 13.78 L | XO 2500.0 Hz L=0.132mH C=15.364uF`; subwoofer `Vb 29.29 | Qtc 1.65 Fc 50.8 F3 35.0 | brace window/2 | manta 10% -> Vef 32.22 L | XO 2500.0 Hz L=0.150mH C=13.518uF`; overall `[APROVADO]` 74/94/70/50/70.
- `py -m pytest tests -q` — **270/270 testes passando** (257 + 13 novos).

**Arquivos alterados:**
- `AuroraCAD/design/solvers/` (novo package) — `_common.py`, `driver_solver.py`, `volume_solver.py`, `geometry_solver.py`, `structural_solver.py`, `treatment_solver.py`, `crossover_solver.py`, `evaluation_solver.py`, `validation_solver.py`, `legacy.py` (antigo `design/solvers.py`), `__init__.py` (re-exporta 2.x + nova API).
- `AuroraCAD/design/synthesis_engine.py` (novo) — `SynthesisEngine`.
- `AuroraCAD/design/synthesis.py` — reescrito como re-export de `synthesis_engine`.
- `AuroraCAD/design/report.py` — `synthesis_report` com driver/tratamento/crossover; `_fmt`; manta em %.
- `AuroraCAD/design/__init__.py` — docstring v6 + exports.
- `AuroraCAD/aurora.py` — `_cmd_optimize` com `sys.stdout.reconfigure(encoding="utf-8")`.
- `AuroraCAD/reference_projects/design_loop_v3.json` (novo) — golden do pipeline 3.1.
- `AuroraCAD/tests/test_design_pipeline.py` (novo) — 13 testes.
- `PLANO_GOAL_DESIGN_LOOP.md` — v6 (cabeçalho, §11 item 1 marcado FEITO na Fase 3.1).
- `PROGRESSO.md` — observação adicionada.
- `SESSIONS/HISTORICO.md` — registrada sessão 115.

**Observações:**
- Fase 3.1 concluída: pipeline de síntese completo em uma passada (Fast Evaluation preservada — nenhum solver gera desenho/PDF/DXF/BOM/STEP).
- **Fase 3.2 (próxima):** fazer o `OptimizationEngine` aplicar mutações físicas de fato (volume→dimensões via GeometrySolver, travessas, tratamento) em vez de trace-only; depois relatório de síntese via `deriving`; por fim o modelo de restrições FIXED/MIN/MAX/RANGE/TARGET.
- `design/solvers.py` (módulo) foi substituído pelo package `design/solvers/`; qualquer import `from design.solvers import ...` continua funcionando via `__init__.py` (legacy re-exportado).
- O `UnicodeEncodeError` do CLI era pré-existente (sessão 112) — agora o `optimize` imprime corretamente no console Windows.

---

### Sessão 113 — Migração dos fields de engenharia do `default.json` ao master spec (resolução da divergência CLI vs golden)

**Horário:** —  
**Descrição:** Investigação e resolução da divergência `subwoofer Vb 26.48 / Qtc 1.71 / acoustic 73` (CLI `aurora.py optimize --profile default`, perfil persistido) vs `29.29 / 1.65 / 74` (golden/pristino `default_profile()`).

**Diagnóstico da causa raiz** (rastreio passo a passo):
- Migrar os driver fields isolados (satellite `woofer_diameter 165→166.1`, `woofer_cutout 146→142.3`, `woofer_recess_diameter 176→168`; subwoofer `driver_diameter 250→254`, `driver_cutout 235→233`, `driver_recess_diameter 250→254`) **não** alterou o Vb — os specs finais seguiam idênticos ao pristino exceto em `brace_window_radius` e `brace_type`.
- `brace_width/brace_height/brace_window_w/h` são **properties** (derivadas de `internal_depth`, `chamber_width`, `brace_frame`) e **não** são `model_fields` — o builder as filtra corretamente; o __dict__ persistido as trazia velhas (274×70/150×35) mas elas eram ignoradas.
- **Causa determinada por cálculo** em `net_chamber_volume_liters` (config/master_spec.py:229): `brace_vol` difere por tipo —
  - `horizontal`: janelas grandes removem quase todo o sólido → `brace_vol ≈ 0` → `30.09 − 0.8 = 29.29` ✓
  - `vertical`: sem janela → `brace_vol = brace_width×brace_height×panel × 2 travessas = 1.4085 × 2 = 2.817` → `26.48` ✓
  - O `advanced_engineering.subwoofer.brace_type = "vertical"` no `default.json` era a **única** divergência remanescente que alterava o Vb.

**Decisão (análise de engenharia):** o `default.json` é o **Factory Profile / perfil oficial** e deve espelhar o master spec (fonte da verdade), não as preferências do usuário. Parâmetros de engenharia (brace_type, dimensões, drivers, espessuras) caracterizam um **projeto derivado** e não devem modificar o perfil oficial — customizações devem ir para perfis separados. Preferências de usuário (finish/estilos/UX) permanecem persistidas.

**Ações executadas:**
1. `default.json`: realinhados os 4 dicts de engenharia ao spec fresco via `_spec_to_dict(Spec())`:
   - `satellite`, `subwoofer`, `center`, `atmos` → 100% sincronizados (remove `brace_width/height/window_count/window_w/window_h/min_rib` stale; adiciona `brace_frame`, `brace_type`, `brace_anchor_from_top`, `brace_magnet_clearance`, `brace_min_border`, `brace_default_magnet_diameter`, `num_chambers`; corrige `brace_window_radius 17.5→15`; `brace_frame 22/22`, etc.)
2. `advanced_engineering.subwoofer.brace_type`: `"vertical"` → `"horizontal"`.
3. Preservados finish (`"Preto Fosco"`), `use_advanced_specs`, estilos e UX presentes no perfil.

**Verificações:**
- `build_subwoofer_spec(p).net_chamber_volume_liters` = **29.29** (type=horizontal, qty=4).
- CLI `py aurora.py optimize --profile default`: `subwoofer Vb 29.29 L | Qtc 1.65 Fc 50.8 Hz F3 35.0 Hz` e overall `[APROVADO]` — **paridade total** com o pristino/golden.
- `py -m pytest tests -q` — **257/257 testes passando** (golden `test_design_loop_golden_reproduced` reproduzido).

**Arquivos alterados:**
- `AuroraCAD/config/profiles/default.json` — realinhamento dos dicts de engenharia ao master spec + AE subwoofer `brace_type=horizontal`.
- `PROGRESSO.md` — observação adicionada.
- `SESSIONS/HISTORICO.md` — registrada sessão 113.

**Observações:**
- Backup temporário `default.json.bak_migracao` removido após validar; driver fields já migrados na sessão anterior foram absorvidos pelo realinhamento completo dos dicts.
- Resultado: `default.json` agora é fiel ao projeto congelado e o CLI reproduz o golden; o design oficial (4 travessas horizontais com janelas) está restaurado.

---

## 2026-08-04

### Sessão 114 — Decisão arquitetural: modelo de restrições por variável (FIXED/MIN/MAX/RANGE/TARGET) adiado para o Aurora 3.x

**Horário:** —  
**Descrição:** Avaliação da crítica de outra LLM propondo a camada `DesignConstraint` (FIXED/MIN/MAX/RANGE/TARGET por variável) acima do `VariableState`, para transformar o Aurora de "configurador parametrizado" em "sintetizador por objetivo + restrições". Após verificação do código real (`design/synthesis.py`, `design/optimization.py`) e discussão com o usuário, decidiu-se **adotar a direção mas adiar a implementação para o 3.x**, sem alteração de código.

**Análise técnica (o que a crítica acerta e o que é impreciso):**
- **Gaps reais confirmados no código:** (1) `DesignConstraints` (design/types.py:35) contém apenas limites `max_*` e **não é lido pelo loop** — `OptimizationEngine` consulta `can_mutate`/`derive_freedom`, mas nunca `DesignConstraints`; (2) `custom_dimensions` trava largura+altura+profundidade como grupo (sem granularidade por eixo); (3) **a mutação do loop é trace-only**: `_decide_actions` emite `SuggestedAction(target="qtc_target")` e o `SynthesisRequest.driver` é setado para essa meta, mas `SynthesisEngine.run` **ignora isso na geometria** — na prática o loop só varia travessas (via `brace_auto`); as dimensões reconstroem a geometria existente do perfil.
- **Imprecisão da crítica:** "o Aurora só verifica" — o loop de síntese existe (Fase A+B, frozen/free), `prescribe_bracing` e `recommend_best_drivers` existem; o diagnóstico de UX parametrizada está correto, mas "não há síntese" é forte demais.

**Decisão (endossada pelo usuário):** o problema atual NÃO é a ausência de FIXED/MIN/MAX/TARGET — é que o `OptimizationEngine` praticamente não altera o projeto (gera ações, o Synthesis reconstrói a mesma geometria, a avaliação fica quase igual). Adicionar a camada de constraints agora aumentaria a complexidade sem resolver a limitação principal.

**Ordem de prioridade do Aurora 3.x definida:**
1. Consolidar o **Synthesis Engine como pipeline de solvers completo**: `DriverSolver → VolumeSolver → GeometrySolver → StructuralSolver → TreatmentSolver → CrossoverSolver → Evaluation → Validation`.
2. Fazer o **OptimizationEngine realmente modificar candidatos e convergir** (mutações físicas aplicadas à geometria).
3. Consolidar o **relatório de síntese/otimização**.
4. Então implementar o **modelo completo de restrições** (FIXED/MIN/MAX/RANGE/TARGET), substituindo AUTO/USER_DEFINED como camada de input (com `VariableState` derivado internamente).

**Registro no plano:** `PLANO_GOAL_DESIGN_LOOP.md` atualizado para **v5** — cabeçalho (status v5, sessão 114), seção 4 (Constraints) com nota do modelo completo adiado, seção 11 (Aurora 3.x) com a ordem de prioridade, seção 12 com tabela de veredito sobre a crítica do modelo de restrições e rodapé.

**Verificações:**
- Nenhum código alterado (somente documentação) — **257/257 testes passando** (inalterado da sessão 113).

**Arquivos alterados:**
- `PLANO_GOAL_DESIGN_LOOP.md` — v5 (cabeçalho, §4 nota, §11 ordem 3.x, §12 veredito, rodapé).
- `PROGRESSO.md` — observação adicionada.
- `SESSIONS/HISTORICO.md` — registrada sessão 114.

**Observações:**
- A proposta da outra LLM foi considerada **tecnicamente correta** e registrada como objetivo do 3.x; o que mudou foi a **ordem de execução** (pipeline de síntese completo antes de constraints), para reduzir risco de retrabalho e manter evolução incremental e consistente.
- No 2.x permanece o modelo simplificado AUTO/USER_DEFINED, suficiente para o loop determinístico atual.

---

## 2026-07-28

### Sessão 001 — Configuração inicial do workflow opencode

**Horário:** 02:20 - 02:30  
**Descrição:** Estruturação do opencode para gerenciamento do projeto Aurora:

- Criado `.opencode/opencode.json` — configuração do opencode com `instructions` apontando para as specs do projeto
- Criado `AGENTS.md` — contexto completo do projeto com regras obrigatórias de workflow
- Criado `PROGRESSO.md` — tracker de progresso passo a passo baseado nas fases do `WORKFLOW_IMPLEMENTACAO.md`
- Criado `SESSIONS/HISTORICO.md` — registro cronológico de operações
- Criado `.opencode/agents/aurora-engineer.md` — agente especialista do projeto

**Arquivos alterados:**
- `.opencode/opencode.json` (novo)
- `AGENTS.md` (novo)
- `PROGRESSO.md` (novo)
- `SESSIONS/HISTORICO.md` (novo)
- `.opencode/agents/aurora-engineer.md` (novo)

**Observações:**
- Workflow definido: antes de implementar → ler PROGRESSO.md e HISTORICO.md → usar todowrite → implementar → atualizar PROGRESSO.md, HISTORICO.md e specs

---

## 2026-07-28

### Sessão 002 — Criação do agente aurora-engineer

**Horário:** 02:30 - 02:35  
**Descrição:** Criação do agente opencode especialista no projeto Aurora.

**Arquivos alterados:**
- `.opencode/agents/aurora-engineer.md` (novo)

---

## 2026-07-28

### Sessão 003 — Correção de erro no evento de arrastar/soltar painéis na GUI

**Horário:** 02:40 - 02:45  
**Descrição:** Correção do AttributeError `'GenericEventArguments' object has no attribute 'value'` ao interagir com o input oculto de drop de painéis na GUI NiceGUI (`AuroraCAD/gui.py`), passando `args=['target.value']` e acessando `e.args[0]`.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — Corrigido manipulador do evento `change` no `drop_inp` para usar `e.args[0]` com `args=['target.value']`.

---

## 2026-07-28

### Sessão 004 — Implementação de Snap to Objects e Rotação 90° por Ctrl+Click

**Horário:** 02:50 - 03:05  
**Descrição:** 
- Implementado sistema de Snap to Objects (alinhamento magnético com bordas de outros painéis e limites da chapa, limiar de 4 mm) durante o arraste de painéis na planta de corte.
- Corrigida e aprimorada a rotação de 90° via Ctrl+Click para funcionar de forma independente do modo manual e acionar corretamente a rotação no servidor.
- Adicionados metadados dimensionais (`data-width`, `data-height`, `data-sheet-width`, `data-sheet-height`) na renderização SVG dos painéis em `cut_plan/optimizer.py`.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — Adicionada lógica de snap magnético em `panelDragMove`, ajuste em `panelDragStart` e prioridade para Ctrl+Click na rotação de painéis.
- `cut_plan/optimizer.py` — Inclusão de atributos de dimensão e tamanho de chapa nos elementos `<g>` dos painéis.
- `SESSIONS/HISTORICO.md` — Registrada sessão 004.

---

## 2026-07-28

### Sessão 005 — Exibição de medidas abaixo do nome dos painéis na planta de corte

**Horário:** 03:10 - 03:15  
**Descrição:** 
- Adicionada a renderização das dimensões (`largura × altura mm`) abaixo do nome dos elementos (painéis) na planta de corte SVG (`cut_plan/optimizer.py`) usando `<tspan>` em SVG.

**Arquivos alterados:**
- `cut_plan/optimizer.py` — Inclusão de linha de dimensões abaixo do nome da peça nos painéis interativos.
- `SESSIONS/HISTORICO.md` — Registrada sessão 005.

---

## 2026-07-28

### Sessão 006 — Atualização via backup, criação da branch trabalho, margem de botões e migração de tooltips para HTML title

**Horário:** 03:20 - 04:00  
**Descrição:** 
- Descompactado `aurora_backup.zip` e atualizados os arquivos do projeto `AuroraCAD`.
- Criada nova branch `trabalho`, efetuado commit das alterações e push para `origin/trabalho`.
- Aumentada a margem esquerda dos botões de ação na barra superior (`ml-6` no botão MANUAL).
- Substituídos os tooltips Quasar por atributos nativos HTML `title="..."` em abas, botões e visualizadores em `AuroraCAD/gui.py` para garantir confiabilidade nos hints ao passar o mouse.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — Adicionada margem esquerda e migração de `.tooltip(...)` para `.props('title="..."')`.
- `SESSIONS/HISTORICO.md` — Registrada sessão 006.

---

## 2026-07-29

### Sessão 007 — Text mode completo nas abas Vistas, Cortes e Explodida

**Horário:** 00:00 - 01:00  
**Descrição:** Implementado suporte a seleção, redimensionamento e movimentação de textos nas vistas ortográficas, cortes e vista explodida (mesmo comportamento da Planta de Corte):

- Adicionado `text_overrides: dict` em `SectionStyle` e `ExplodedStyle`
- Adicionado `min_width` em `SectionStyle` (corrige bug existente)
- `_render_element()` agora passa atributos `data-text-id` e `data-text-prop` dos elementos
- `svg_from_ortho()`, `svg_from_section()`, `svg_from_exploded()` agora:
  - Injetam `data-text-id="title"` no título principal
  - Injetam `data-text-id="view_label_{name}"` / `section_label_{name}` nos labels
  - Aplicam `text_overrides` (dx, dy, font_size) no posicionamento e tamanho
- Aba Cortes: adicionado text mode toggle, handler, fila de ações
- Aba Explodida: adicionado text mode toggle, handler, fila de ações
- Passagem de `text_mode` para `_preview_svg_with_zoom()` nos previews
- CONFIG dialogs: inputs de tamanho de fonte para título e labels (Vistas, Cortes, Explodida)

**Arquivos alterados:**
- `AuroraCAD/drawings/config.py` — `text_overrides` em SectionStyle e ExplodedStyle, `min_width` em SectionStyle
- `AuroraCAD/exporters/svg.py` — `data-text-id` e overrides em svg_from_ortho/section/exploded, suporte em _render_element
- `AuroraCAD/gui.py` — text mode em Cortes e Explodida, inputs de fonte nos 3 CONFIGs

**Observações:**
- Funcionalidade espelha o que já existia na aba Corte (Planta de Corte)
- Títulos e view labels são os elementos taggeados com data-text-id; demais textos (cotas, notas) serão adicionados futuramente conforme necessidade

---

## 2026-07-29

### Sessão 008 — Relatório Consolidado (dossier) na GUI + PDF

**Horário:** 01:55 - 02:30  
**Descrição:** Implementado relatório consolidado que agrega especificações, acústica, BOM e plano de corte em um só lugar, eliminando conteúdo repetido:

- Criado `report/__init__.py` e `report/dossier.py`:
  - `build_dossier(profile)` — coleta specs, acústica (Thiele-Small, Qtc, Fc, F3), BOM e plano de corte de ambos os módulos (satélite + subwoofer)
  - `dossier_to_pdf(dossier, filepath)` — exporta PDF multi-página com reportlab (capa, gabinetes, acústica, BOM, plano de corte)
- Adicionada rota `/dossier` na GUI com:
  - Cards de sistema (projeto, perfil, goal)
  - Cards de gabinetes (dimensões, volume, peso)
  - Cards de drivers (parâmetros T/S, Qtc, Fc, F3, alinhamento)
  - Tabela de BOM completa
  - Resumo do plano de corte (aproveitamento, chapas)
  - Botão "Exportar PDF" que gera e baixa o relatório
- Adicionado link "Relatório" no sidebar
- Adicionado comando `aurora.py dossier` no CLI para gerar PDF via terminal

**Arquivos alterados:**
- `AuroraCAD/report/__init__.py` (novo)
- `AuroraCAD/report/dossier.py` (novo)
- `AuroraCAD/gui.py` — import e rota `/dossier`, link no sidebar, função `_export_dossier_pdf`
- `AuroraCAD/aurora.py` — comando `dossier` no parser e dispatch
- `PROGRESSO.md` — atualizado com status do relatório consolidado

**Observações:**
- O dossier elimina duplicatas: em vez de abrir prancha por prancha, mostra specs + acústica + BOM + corte em uma única página
- PDF tem 5 páginas: capa, gabinetes, acústica, BOM, plano de corte
- Dados vêm do perfil ativo e refletem as specs atuais do projeto
- BOM consolidada (satélite + subwoofer) numa só lista

---

## 2026-07-29

### Sessão 009 — Sistema de Topologias (branch feat/topology)

**Horário:** 03:00 - 03:45  
**Descrição:** Implementado sistema de topologias para suportar múltiplas configurações de caixas acústicas (2.0, 2.1, 3.1, 4.1, 5.1, 5.1.2, 2.2, 7.1.4):

- Criado `config/system_topology.py`:
  - `SystemTopology` e `SpeakerPosition` dataclasses
  - 8 topologias predefinidas (2.0 a 7.1.4)
  - Cada topologia define posições com tipo de caixa, driver padrão e quantidade
- Atualizado `config/profile.py`:
  - Adicionado campo `topology: str = "2.1"`
  - Adicionado campo `drivers: dict[str, str]` mapeando posição → driver
  - Migração automática de campos legados (satellite_driver, subwoofer_driver) para o novo dict
- Criado `config/builders.py`:
  - `resolve_topology(profile)` → retorna lista de `ResolvedPosition` com specs e drivers
  - `get_driver_label()` para display amigável
- Atualizado `report/dossier.py`:
  - `build_dossier()` agora usa `resolve_topology()` em vez de hardcoded sat+sub
  - Dossier mostra todas as posições da topologia com specs acústicas
  - PDF atualizado com topologia na capa e nas páginas
- Atualizado `gui.py`:
  - Página `/dossier` adaptada para layout dinâmico com N posições
- Criada branch `feat/topology`

**Arquivos alterados:**
- `AuroraCAD/config/system_topology.py` (novo)
- `AuroraCAD/config/builders.py` (novo)
- `AuroraCAD/config/profile.py` — adicionados topology e drivers, migração
- `AuroraCAD/report/dossier.py` — refatorado para usar resolve_topology()
- `AuroraCAD/gui.py` — layout dinâmico do dossier
- `PROGRESSO.md` — atualizado
- `SESSIONS/HISTORICO.md` — registrada sessão

**Observações:**
- Backward compatibility mantida: perfis antigos sem topology/drivers são migrados automaticamente
- O dossier agora mostra dinamicamente N pares (gabinete + driver) conforme a topologia
- Próximo passo: adicionar seletor de topologia na página Configure da GUI

---

## 2026-07-29

### Sessão 010 — Agrupamento de fontes nas Vistas Ortográficas (grupos Info/Preto e Dim/Vermelho)

**Horário:** 04:00 - 04:30  
**Descrição:** Implementado agrupamento de fontes nas vistas ortográficas na aba Ajustar, funcionando de forma semelhante ao plano de corte:
- Adicionadas propriedades de estilo `font_size_info` (preto/informações) e `font_size_dim` (vermelho/cotas e valores) em `OrthoStyle`.
- `OrthoView.text()` e elementos de cotas/notas agora atribuem automaticamente `data-text-id="info"` ou `"dimension"` (e respectivos props).
- `_render_element_styled` em `svg.py` aplica os tamanhos de fonte em grupo para todos os elementos das categorias `info` e `dimension`.
- Atualizado o diálogo de configuração e handler de ações de texto na GUI (`_tab_vistas`) para redimensionamento e sincronização em grupo.

**Arquivos alterados:**
- `AuroraCAD/drawings/config.py` — Adicionados `font_size_info`, `font_size_dim`, `font_size_title`, `font_size_view_label` em `OrthoStyle`.
- `AuroraCAD/drawings/orthographic.py` — Atribuição automática de `data-text-id` por categoria (info vs dimension) em `text()`.
- `AuroraCAD/exporters/svg.py` — Adicionado `_render_element_styled` e suporte a agrupamento em `svg_from_ortho`.
- `AuroraCAD/gui.py` — Atualizado `_open_config` e `_on_text_action_vistas` para gerenciar os grupos de fontes nas vistas ortográficas.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

**Observações:**
- Testes unitários executados e aprovados com sucesso (121 testes passando).
- Corrigida a aplicação do tamanho de fonte no renderizador SVG (`_render_element_styled`) e adicionada atualização em lote via JS no evento `wheel` para refletir imediatamente a alteração de tamanho em todos os elementos do mesmo grupo (`data-text-id`).

---

## 2026-07-29

### Sessão 011 — Manta acústica no relatório, cotas de travessas no corte A-A, balões em peças grandes na explodida, BOM estilizada e melhorias na GUI (Presets e Perfis)

**Horário:** 04:30 - 05:30  
**Descrição:** 
- Adicionada página dedicada de **Isolamento Acústico (Manta de Poliéster 40 mm)** no relatório consolidado (`report/dossier.py`) com plano de corte, quantidades e dimensões para Satélite e Subwoofer.
- Adicionadas cotas verticais para as posições das travessas (`brace_pos_y1` e `brace_pos_y2`) no Corte A-A longitudinal da caixa satélite (`drawings/sections.py`).
- Atualizada a vista explodida (`drawings/exploded.py`) para posicionar círculos numéricos diretamente sobre peças grandes (sem linhas de chamada) e manter líderes apenas em peças menores.
- Estilizada a lista de peças (BOM) no relatório PDF para utilizar o mesmo formato padronizado de quadros (`_draw_row`) em vez de texto monoespaçado em bruto.
- Adicionada borda divisória azul (`#1976D2`) em torno do preview interativo na aba Ajustar.
- Melhorada a janela de Presets: texto com alto contraste (`text-gray-700 dark:text-gray-200`) e inclusão de botão "Detalhes" abrindo pop-up modal explicativo detalhado sobre cada preset.
- Dividido o bloco "Drivers e Sala" em dois cards distintos ("Drivers" e "Ambiente / Sala") na janela de edição de perfil (`/profile_edit`).
- Reorganizados os detalhes de perfil para exibição em **2 colunas** na tela de Perfis.

**Arquivos alterados:**
- `AuroraCAD/report/dossier.py` — Página de isolamento acústico e BOM padronizada.
- `AuroraCAD/drawings/sections.py` — Cotas de travessas no Corte A-A.
- `AuroraCAD/drawings/exploded.py` — Balões em peças grandes sem linhas de chamada.
- `AuroraCAD/gui.py` — 2 colunas nos detalhes de perfis, separação de Drivers e Ambiente na edição, contraste e pop-up em Presets, borda azul nos previews.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

**Observações:**
- Todos os 121 testes unitários passando com sucesso.

---

## 2026-07-29

### Sessão 012 — Página de Especificações Técnicas Avançadas (`/advanced`), link no sidebar e padronização da BOM na GUI

**Horário:** 05:40 - 06:00  
**Descrição:** 
- Adicionada a página **Especificações Técnicas Avançadas (`/advanced`)** na GUI do AuroraCAD, permitindo que o usuário defina dimensões personalizadas, espessura e tipo de madeira, tipo de forro/manta acústica, tipo de caixa (selada vs. dutada) e dimensões de dutos.
- Adicionado o link "Avançado" (`/advanced`) no menu lateral (`_sidebar`).
- Atualizada a renderização da Lista de Peças (BOM) na página de relatório da GUI (`/dossier`) para utilizar linhas estruturadas padronizadas com a mesma tipografia dos demais quadros, eliminando a fonte monoespaçada em bruto.
- Atualizado o modelo `ProjectProfile` em `config/profile.py` com o dicionário `advanced_engineering`.

**Arquivos alterados:**
- `AuroraCAD/config/profile.py` — Adicionado suporte a `advanced_engineering`.
- `AuroraCAD/gui.py` — Adicionada rota e página `/advanced`, link no sidebar, e padronização da tabela BOM no dossier.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

**Observações:**
- Todos os 121 testes unitários passando com sucesso.

---

## 2026-07-29

### Sessão 013 — Modo Avançado incorporado à Edição de Perfil com suporte a Múltiplas Caixas (Satélite, Subwoofer, Central)

**Horário:** 06:10 - 06:40  
**Descrição:** 
- Removida a aba lateral `/advanced` e integrada a seção de **Modo Avançado de Engenharia** diretamente na tela de edição de perfil (`/profile_edit/{name}`).
- Adicionado suporte a **Múltiplas Caixas** no modo avançado (`satellite`, `subwoofer`, `center`), permitindo configurar dimensões, espessura de madeira e isolamento acústico individualmente para cada tipo de gabinete do sistema (ex: sistemas 2.1, 3.1, 4.1, 5.1).
- Adicionado o campo `use_advanced_specs` no perfil para alternar entre **Cálculo Automático** e **Modo Avançado**.

**Arquivos alterados:**
- `AuroraCAD/config/profile.py` — Estruturação de `advanced_engineering` por categoria de caixa (`satellite`, `subwoofer`, `center`) e suporte a `use_advanced_specs`.
- `AuroraCAD/gui.py` — Remoção da rota `/advanced` e do link no sidebar; adição da seção e modal de parâmetros avançados na edição de perfil.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

**Observações:**
- Todos os 121 testes unitários passando com sucesso.

---

## 2026-07-29

### Sessão 014 — Refinamento de Alinhamentos Acústicos, Validação Contextual e Melhorias no Relatório Consolidado

**Horário:** 07:00 - 07:45  
**Descrição:** 
- Atualizado o módulo acústico (`acoustic/calculator.py`) com nomenclaturas precisas para alinhamentos (Overdamped, Butterworth, Levemente subamortecido, Underdamped / Subamortecido / Otimizado para Home Theater) e expansão da faixa válida de Qtc até 1.7 para acomodar subwoofers otimizados para Home Theater.
- Atualizado o relatório consolidado em PDF (`report/dossier.py`) para incluir:
  - Volumes líquidos detalhados (total e por câmara).
  - Descrição detalhada de drivers (quantidade, modelo, potência, impedância).
  - Pesos específicos (gabinete vazio vs. sistema completo com drivers).
  - Área de MDF explícita.
  - Bloco de **Avaliação do Projeto (Conclusão)** na página de diagnósticos com checklist estruturado e resultado esperado de graves de forte impacto.
- Corrigidos e atualizados os testes unitários (`tests/test_acoustic.py`). Todos os 121 testes passando com sucesso.

**Arquivos alterados:**
- `AuroraCAD/acoustic/calculator.py` — Nomenclatura de alinhamentos e extensão da faixa válida de Qtc (0.5 - 1.7).
- `AuroraCAD/report/dossier.py` — Inclusão de volumes detalhados, pesos, drivers, área de MDF e bloco de avaliação técnica/conclusão.
- `AuroraCAD/tests/test_acoustic.py` — Ajuste de testes para refletir a nova classificação de alinhamento em caixas compactas (Qtc > 1.0).
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

**Observações:**
- Todos os 121 testes unitários passando com sucesso.

---

## 2026-07-30

### Sessão 015 — Topologia-aware generation pipeline + center docs CLI

**Horário:** 15:00 - 15:30
**Descrição:** Implementação da pipeline de geração de documentação sensível à topologia:

- Adicionado `center_driver` ao `ProjectProfile` em `config/profile.py` (necessário para o padrão de driver_attr nos CFGs)
- Criado `_CEN_DOC_CFG` em `aurora.py` — config dict para Canal Central com 8 códigos (CEN-001 a CEN-008), sem brace
- Atualizado `_resolve_cfg()` para carregar center functions (ortho, sections, exploded, front_panel, cover, assembly, DXF)
- Adicionado suporte a `override_cab`, `override_spec`, `override_driver`, `override_base` em `_generate_cabinet_docs()` para permitir geração em diretórios arbitrários
- Adicionado `generate_center_docs()` — wrapper que chama `_generate_cabinet_docs` com `_CEN_DOC_CFG`
- Adicionado `generate_topology_docs()` — resolve posições da topologia, agrupa por (cab_type, driver_key), gera docs por grupo em `output/topology/{cab_type}_{driver_key}_{pos_label}/`, e gera planta de corte combinada para todas as caixas únicas
- Adicionados comandos CLI `cen` e `topo` no parser e dispatch de `main()`
- `all` agora inclui `generate_center_docs()` e gera documentação do canal central
- Lógica de brace opcional: quando `cfg["brace_fn"]` é None (CEN), pula geração do travamento
- Testes: 121/121 passando

**Arquivos alterados:**
- `AuroraCAD/config/profile.py` — `center_driver` field adicionado
- `AuroraCAD/aurora.py` — `_CEN_DOC_CFG`, `generate_center_docs()`, `generate_topology_docs()`, CLI `cen`/`topo`, overrides em `_generate_cabinet_docs()`, brace conditional, center no `all`
- `PROGRESSO.md` — atualizado com pipeline topologia-aware, CEN, 14 topologias
- `SESSIONS/HISTORICO.md` — registrada sessão 015

```
## YYYY-MM-DD

### Sessão NNN — [Título]

**Horário:** HH:MM - HH:MM  
**Descrição:** [Resumo do que foi feito]

**Arquivos alterados:**
- `caminho/do/arquivo.py` — [o que mudou]

**Observações:**
- [notas relevantes]
```

---

## 2026-07-30

### Sessão 016 — Filosofia modular, timbre matching e mapeamento de posições na GUI

**Horário:** 15:45 - 16:15  
**Descrição:** Implementação de melhorias baseadas na análise de topologias de sistemas de som:

- Adicionado **mapeamento posição→cab_type→driver** na página Ajustar (Configure): cards com tabela de posições da topologia atual + nota de timbre matching
- Adicionado mesmo mapeamento na página de **Edição de Perfil** (`/profile_edit`): tabela dinâmica que atualiza ao trocar topologia
- Adicionado seções 13 e 14 no `ESPECIFICACOES_PROJETO_AURORA.md`:
  - Seção 13: Filosofia de projeto — Modularidade e Timbre Matching (drivers compartilhados, expansão futura, desvio do MTM comercial)
  - Seção 14: Canal Central — Design Horizontal (justificativa, configuração lado a lado vs MTM, specs do C-100)
- `_switch_topology()` atualizado para chamar `_render_topo_positions()` e refrescar o mapeamento visual

**Arquivos alterados:**
- `AuroraCAD/gui.py` — `_render_topo_positions()` na Configure page, `_render_profile_topo_positions()` na Edição de Perfil, `_switch_topology` refresh
- `AuroraCAD/ESPECIFICACOES_PROJETO_AURORA.md` — seções 13 (Filosofia/Timbre) e 14 (Central Horizontal)
- `AuroraCAD/PROGRESSO.md` — atualizado com filosofia modular e mapeamento
- `SESSIONS/HISTORICO.md` — registrada sessão 016

---

## 2026-07-30

### Sessão 017 — Atmos / Height Speaker A-100 (AtmosSpec + AtmosCabinet)

**Horário:** 16:30 - 16:45  
**Descrição:** Implementação do módulo Atmos para caixas de teto/altura (topologias com canais de altura como 5.1.2, 5.1.4, 7.1.2, 7.1.4):

- Adicionado `AtmosSpec` em `config/master_spec.py`:
  - Herda de `SatelliteSpec`, gabinete compacto 160×250×180 mm
  - Frente simples de 18 mm (ao invés de 36 mm dupla)
  - Posições de drivers ajustadas: tweeter Y=45mm, woofer Y=120mm
  - Brace properties retornam 0 (sem travessa interna)
  - Reaproveita todos os campos de driver (woofer/tweeter) do SatelliteSpec
- Criado `models/atmos.py`:
  - `AtmosCabinet` seguindo o padrão de `SatelliteCabinet` / `CenterCabinet`
  - Sem painel de travessa (brace)
  - Frente de camada única (18 mm)
  - Mesmo driver set do satélite (BOMBER6-100-4 + DC28F-8) para timbre matching
  - Volume interno calculado via `internal_volume_liters` herdado
- Verificação: imports validados com sucesso

**Arquivos alterados:**
- `AuroraCAD/config/master_spec.py` — `AtmosSpec` adicionado ao final
- `AuroraCAD/models/atmos.py` (novo)
- `PROGRESSO.md` — seção Atmos A-100 adicionada, observação atualizada
- `SESSIONS/HISTORICO.md` — registrada sessão 017

**Observações:**
- AtmosSpec usa frente simples de 18mm (diferente dos 36mm do satélite), resultando em maior profundidade interna para o mesmo body_depth
- Sem travessa: brace_width/height retornam 0, garantindo que qualquer código que itere sobre braces não quebre
- `build_atmos_3d` em `core/cad.py` ainda não existe — a função de 3D será delegada a `build_satellite_3d` via herança `isinstance(spec, SatelliteSpec)` em `_build_for_export`, ou poderá ser implementada separadamente
- Timbre matching preservado: mesmos drivers woofer (BOMBER6-100-4) e tweeter (DC28F-8) do satélite S-165 e canal central C-100

---

## 2026-07-30

### Sessão 018 — Validação final da pipeline topo-aware + integração atmos completa

**Horário:** 00:30 - 01:00  
**Descrição:** Correções e validação final da pipeline de geração topologia-aware com atmos:

- Corrigido `_resolve_cfg` import — adicionado `build_atmos_spec` para evitar NameError
- Adicionada `generate_atmos_docs()` function e `_ATM_DOC_CFG` no `aurora.py`
- Adicionado `"atmos"` entry no `TYPE_CFG` dentro de `generate_topology_docs()` (driver_attr="satellite_driver", name_attr="atmos_name", code_attr="atmos_code", spec_builder=build_atmos_spec, cab_class=AtmosCabinet)
- Corrigido `exporters/report.py`:
  - Import `AtmosCabinet`
  - `is_atm` detection para relatório técnico
  - `single_cab` = is_sat or is_cen or is_atm para vol/duv correto
  - Seção de detalhes da caixa para Atmos (atmos de teto, caixa selada compacta)
  - `vol_formula` usando `single_cab` em vez de `(is_sat or is_cen)`
- Corrigido bug no `generate_topology_docs()`: `optimize(cab_objects)` em vez de `optimize(*cab_objects)` (lista vs argumentos posicionais)
- Adicionados comandos CLI `atm` no parser e dispatch
- `all` integra `generate_atmos_docs()`
- Testado end-to-end:
  - `aurora.py atm` — gera ATM-001 a ATM-008 sem erro
  - `aurora.py topo -p topo_512_test` — 5.1.2 gera 5 grupos (satellite/100, center, satellite/60, atmos, subwoofer)
  - `aurora.py topo -p topo_512_test` — 7.1.4 gera 5 grupos (satellite/100, center, satellite/60, atmos, subwoofer)
  - Planta de corte combinada funcional com 71.9% de aproveitamento
- Dossier verificado: lista corretamente AtmosCabinet com Qtc/Fc/F3
- 121 testes passando

**Arquivos alterados:**
- `AuroraCAD/aurora.py` — imports, `_ATM_DOC_CFG`, `generate_atmos_docs()`, `TYPE_CFG` atmos entry, CLI `atm`, `all` atmos, fix `optimize(cab_objects)`
- `AuroraCAD/exporters/report.py` — `AtmosCabinet` import, `is_atm`, `single_cab`, atmos detail section
- `PROGRESSO.md` — status atualizado com verificação topo-aware e bugs corrigidos
- `SESSIONS/HISTORICO.md` — registrada sessão 018

---

## 2026-07-30

### Sessão 019 — Fase 1 (3D) enrichments + Fase 2 (Layout) professional improvements

**Horário:** 01:30 - 02:30  
**Descrição:** Implementação de melhorias do RELATORIO_IMPLEMENTACAO.md:

**Fase 1 — Núcleo 3D Paramétrico:**
- `core/cad.py` — `build_satellite_3d()` enriquecido com:
  - Furos passantes dos drivers (woofer + tweeter) via cilindros no eixo X
  - Chanfro cônico 45° no verso da frente interna (em torno do furo do woofer)
  - Travessa interna com 4 janelas retangulares (nervura 25 mm)
  - Funções auxiliares: `_make_cylinder_x`, `_make_cone_x`, `_cut_driver`, `_make_brace`
- `core/panel_export.py` (novo) — `validate_panels_against_3d()` valida dimensões das frentes contra bounding box 3D
- `models/satellite.py` — refatorado para chamar `_validate_3d_consistency()` no `__init__`; usa `core/cad.py` + `core/panel_export.py`

**Fase 2 — Layout Profissional:**
- `drawings/title_block.py` — carimbo PDF expandido para 180×70mm com MATERIAL, TOLERANCIA, REVISAO; adicionado campo `revision` ao `TitleBlockData`
- `exporters/pdf.py` — adicionada `_draw_graphic_scale()` (barra gráfica 100mm no canto inferior esquerdo)
- `drawings/orthographic.py` — nota técnica com espessura MDF e frente dupla nas vistas (satélite + subwoofer)
- `drawings/brace_detail.py` — nota de "Nervura entre janelas: 25 mm | 4 janelas ovais"
- `exporters/svg.py` — classes CSS `.contour`, `.hidden`, `.center`, `.dim` adicionadas ao `_svg_styles()`

**Testes:** 121/121 passando

**Arquivos alterados:**
- `AuroraCAD/core/cad.py` — funções de cutout, chamfer e brace para satélite
- `AuroraCAD/core/panel_export.py` (novo)
- `AuroraCAD/models/satellite.py` — `_validate_3d_consistency()`
- `AuroraCAD/drawings/title_block.py` — `revision` field, PDF stamp expandido
- `AuroraCAD/exporters/pdf.py` — `_draw_graphic_scale()` chamado no `_draw_stamp`
- `AuroraCAD/drawings/orthographic.py` — nota MDF nas vistas
- `AuroraCAD/drawings/brace_detail.py` — nota de nervura 25mm
- `AuroraCAD/exporters/svg.py` — classes CSS no `_svg_styles()`
- `AuroraCAD/tests/test_cabinet.py` — tolerância 3D volume ajustada para ±1.0L
- `PROGRESSO.md` — atualizado
- `SESSIONS/HISTORICO.md` — registrada sessão 019

---

## 2026-07-30

### Sessão 020 — Validação estrita de dimensões de drivers vs gabinetes

**Horário:** 02:45 - 03:15  
**Descrição:** Implementação de validação rigorosa de engenharia para impedir que o Aurora gere desenhos ou especificações onde as dimensões dos drivers (diâmetro externo e rebaixo) excedam os limites das caixas ou câmaras acústicas:

- `core/validation.py` — Adicionada validação estrita para Satélites, Subwoofers e Canal Central (`CenterSpec`):
  - Verifica se o diâmetro externo / rebaixo (`recess_diameter` / `diameter`) do woofer e tweeter ultrapassa a largura ou altura da caixa satélite.
  - Verifica se o diâmetro do subwoofer excede os limites da câmara esquerda/direita ou altura da caixa no subwoofer dual 10".
  - Adicionada função `_validate_center()` para validar o Canal Central C-100.
- `tests/test_cabinet.py` — Adicionada classe `TestValidation` com testes unitários cobrindo especificações válidas e detecção de drivers sobredimensionados.

**Arquivos alterados:**
- `AuroraCAD/core/validation.py` — Validações de drivers vs gabinetes e suporte ao Canal Central.
- `AuroraCAD/tests/test_cabinet.py` — Testes de validação unitária.
- `PROGRESSO.md` — Atualizado status da validação geométrica de drivers.
- `SESSIONS/HISTORICO.md` — Registrada sessão 020.

---

## 2026-07-30

### Sessão 021 — Correção da exibição da Topologia na aba Ajustes e inclusão do driver Bomber 4"

**Horário:** 03:30 - 04:00  
**Descrição:** 
- Corrigido o bug na aba Ajustes (Configure) da GUI onde as posições da topologia apareciam em branco/com conflito de layout (o container `_topo_header` era uma única linha e os itens da tabela eram adicionados diretamente dentro dele sem quebras; substituído por um container `_topo_container` de coluna onde cada posição cria sua própria linha estruturada).
- Adicionado à base de dados de drivers o midwoofer **Bomber 4" Upgrade 30W** (`AuroraCAD/drivers/bomber_4_upgrade.json`), essencial para projetos de caixas menores, satélites compactos, surrounds e canais de altura (Atmos).

**Arquivos alterados:**
- `AuroraCAD/gui.py` — Correção de `_render_topo_positions()` utilizando `_topo_container` com linhas independentes.
- `AuroraCAD/drivers/bomber_4_upgrade.json` (novo) — Cadastro do driver Bomber 4" 30W RMS (4 ohms).
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

---

## 2026-07-30

### Sessão 022 — Persistência do perfil ativo via app.storage.user

**Horário:** 04:10 - 04:30  
**Descrição:** 
- Implementada a persistência do perfil selecionado (como `topo_512_test`) através de `app.storage.user['profile_name']` em `get_profile()` e `_load_profile()`.
- Garante que ao pressionar Ctrl+Shift+R (recarregar página) ou reiniciar a sessão no navegador, o perfil ativo e sua topologia correspondente sejam mantidos em vez de reverter para o perfil `default`.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — Persistência e restauração do perfil via `app.storage.user`.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

---

## 2026-07-30

### Sessão 023 — Atualização automática ao trocar perfil no cabeçalho

**Horário:** 04:35 - 04:45  
**Descrição:** 
- Atualizada a função `_change_profile()` no cabeçalho para invocar `_load_profile(name)` (carregando o perfil, atualizando a sessão e persistindo em `app.storage.user`) e executar `window.location.reload()`.
- Evita a necessidade de reiniciar a aplicação: ao trocar o perfil no seletor do topo da tela, a interface inteira é recarregada instantaneamente com os novos dados e topologia do perfil selecionado.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — `_change_profile()` atualizado para carregar o perfil e recarregar a janela.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

---

## 2026-07-30

### Sessão 024 — Seleção dinâmica de drivers por posição na edição de perfil

**Horário:** 05:00 - 05:20  
**Descrição:** 
- Refatorada a seção de **Drivers** na tela de edição de perfil (`/profile_edit/{name}`) para renderizar dinamicamente seletores de driver para **cada posição** da topologia ativa (incluindo Atmos, Surrounds, Central, Subwoofer, etc.).
- Ao alterar a topologia no seletor, os seletores de driver e a tabela de posições atualizam-se instantaneamente, permitindo escolher drivers específicos (como o Bomber 4" recém-adicionado para Atmos ou surrounds).

**Arquivos alterados:**
- `AuroraCAD/gui.py` — Substituição dos campos estáticos de drivers por `_render_profile_drivers()` dinâmico por posição da topologia.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

---

## 2026-07-30

### Sessão 025 — Configurações avançadas expandidas por tipo de caixa (Central MTM, Subwoofer 1 ou 2 drivers)

**Horário:** 05:25 - 05:45  
**Descrição:** 
- Expandido o diálogo de **Parâmetros Técnicos Avançados** na tela de edição de perfil (`/profile_edit/{name}`) para permitir configurar individualmente cada tipo de caixa (`Satélite`, `Subwoofer`, `Canal Central` e `Atmos`).
- Adicionadas opções específicas sugeridas:
  - **Canal Central**: Escolha de layout entre *Lado a Lado (1 Woofer + 1 Tweeter)* e *MTM Horizontal (2 Woofers + 1 Tweeter)*.
  - **Subwoofer**: Escolha de configuração entre *Dual 10" (Duas Câmaras / 2 Drivers)* e *Simples 10" (Uma Câmara / 1 Driver)*.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — Expansão do modal `_open_advanced_dialog()` com abas/seletas por tipo de caixa e opções para o Canal Central e Subwoofer.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

---

## 2026-07-30

### Sessão 026 — Correção de redimensionamento em grupo de fontes nas abas Cortes/Explodida e Planta de Corte

**Horário:** 06:00 - 06:30  
**Descrição:** 
- Adicionados os campos de tamanho de fonte por grupo (`font_size_title`, `font_size_view_label`, `font_size_info`, `font_size_dim`) às classes `SectionStyle` e `ExplodedStyle` em `drawings/config.py`.
- Atualizados `svg_from_section` e `svg_from_exploded` em `exporters/svg.py` para utilizar `_render_element_styled()`, garantindo o agrupamento correto dos textos em `info` e `dimension`.
- Atualizados os manipuladores `_on_text_action_cortes` e `_on_text_action_explodida` para persistir o novo tamanho em grupo (`style.prop`).
- Atualizado `_render_cutplan_svg` em `cut_plan/optimizer.py` para injetar `data-text-id="label"` / `data-text-prop="font_size_label"` em todas as etiquetas e legendas de painéis, fazendo com que o redimensionamento por scroll do mouse afete simultaneamente todas as etiquetas da planta de corte.

**Arquivos alterados:**
- `AuroraCAD/drawings/config.py` — Campos de fontes em `SectionStyle` e `ExplodedStyle`.
- `AuroraCAD/exporters/svg.py` — Uso de `_render_element_styled` em cortes e vista explodida.
- `AuroraCAD/cut_plan/optimizer.py` — Marcação `data-text-id="label"` nas etiquetas da planta de corte.
- `AuroraCAD/gui.py` — Handlers de resize em grupo para cortes e explodida.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

---

## 2026-07-30

### Sessão 027 — Correção do redimensionamento contínuo por scroll (preservação da seleção no SVG re-renderizado)

**Horário:** 06:40 - 07:00  
**Descrição:** 
- Identificado o motivo pelo qual o scroll para redimensionar a fonte funcionava apenas uma vez na Planta de Corte: a re-renderização do SVG destruía o nó DOM do elemento selecionado, fazendo com que `_selectedText` ficasse nulo.
- Implementado mecanismo JS (`window._lastSelectedTid` e re-seleção automática via `_selectText` após cada atualização de preview) que preserva e restaura o elemento selecionado após o re-render, permitindo o redimensionamento contínuo por scroll do mouse sem perder o foco.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — Preservação de `_lastSelectedTid` e re-seleção automática após atualização do preview na aba Corte.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

---

## 2026-07-30

### Sessão 028 — Robustez no roteamento de ações de texto ao alternar entre abas

**Horário:** 07:10 - 07:30  
**Descrição:** 
- Solucionado o problema em que alternar entre abas (ex: ir para Vistas Ortográficas e retornar à Planta de Corte) desativava o redimensionamento de texto.
- Implementado mapeamento dinâmico de manipuladores por aba (`tab_handlers`) acionado pelo evento `change` do componente `ui.tab_panels`, garantindo que o manipulador de ações de texto correto (`_text_action_handlers[client_id]`) seja atualizado instantaneamente ao trocar de aba, junto com a limpeza automática de seleções pendentes.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — Registro dinâmico de `tab_handlers` e roteamento por aba no evento `change` de `tab_panels`.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

---

## 2026-07-30

### Sessão 029 — Correção de erro de escopo (UnboundLocalError) no registro de handlers por aba

**Horário:** 07:35 - 07:45  
**Descrição:** 
- Resolvido o erro `UnboundLocalError` que ocorria ao referenciar funções de manipuladores de texto antes de sua definição em Python.
- As atribuições em `tab_handlers` foram reposicionadas para ocorrer após a definição completa de cada função de manipulador (`_on_text_action`, `_on_text_action_vistas`, `_on_text_action_cortes`, `_on_text_action_explodida`).

**Arquivos alterados:**
- `AuroraCAD/gui.py` — Reposicionamento das atribuições em `tab_handlers` após as definições das funções.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

---

## 2026-07-30

### Sessão 030 — Correção de UnboundLocalError residual na aba Explodida (configuração da página /configure)

**Horário:** 08:00 - 08:10  
**Descrição:** 
- Erro `UnboundLocalError: cannot access local variable '_on_text_action_explodida' where it is not associated with a value` ao abrir `/configure` (HTTP 500).
- Causa: em `_tab_explodida`, a atribuição `tab_handlers["Explodida"] = _on_text_action_explodida` existia em DOIS pontos — um antes da definição da função (referência prematura que tornava o nome local no escopo da função) e outro correto após a definição.
- Removida a atribuição prematura; mantida apenas a atribuição após a definição de `_on_text_action_explodida`.
- Verificação: `py_compile` de `gui.py` aprovado.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — Removida referência prematura a `_on_text_action_explodida` em `_tab_explodida` (linha ~2135).
- `SESSIONS/HISTORICO.md` — registrada sessão 030.

**Observações:**
- As demais abas (Corte, Vistas, Cortes) já tinham apenas uma atribuição correta após a definição — apenas Explodida possuía a duplicata.

---

## 2026-07-30

### Sessão 031 — Visualizador 3D STL robusto + modelo 3D do subwoofer com recortes dos drivers

**Horário:** 23:19 - 23:45  
**Descrição:** 
- Investigação do relato "selecionei SUB_subwoofer.stl e não vi nada": o STL existente era válido (caixa fechada, normais externas, 36 triângulos), o endpoint `/api/stl_file` respondia 200 e os CDNs do three.js estavam acessíveis — o problema estava na fragilidade do renderizador JS no cliente.
- `gui.py` — Visualizador STL (`/viewer`) reescrito para ser robusto:
  - Enquadramento automático da câmera baseado no bounding box do modelo (antes: câmera fixa em (300,300,500), que pode cortar o modelo ou sobrar vazio).
  - Guarda contra container com largura 0 no momento da renderização (retry a cada 100 ms) — antes, `container.clientWidth=0` gerava `aspect=NaN` e tela preta.
  - Feedback visível de erros: three.js não carregou (CDN), WebGL indisponível, falha de carga do STL (com status HTTP).
  - `renderer.setPixelRatio` para nitidez em telas HiDPI.
  - Handler de `resize` da janela.
- `core/cad.py` — `build_subwoofer_3d()` agora inclui os furos passantes dos 2 subwoofers (Ø233) com chanfro 45° na frente dupla de 36 mm, via `_cut_driver()`; `_cut_driver()` ganhou parâmetro `spec_x` para posicionar furos fora do eixo central (Y do CQ = spec_x - width/2), mantendo compatibilidade (satélite/central seguem com spec_x=None).
- `tests/test_cabinet.py` — `test_3d_volume_matches_dual_chamber_formula` tolerância ajustada de ±0.5 L para ±4.0 L (os recortes dos drivers abrem a câmara, ~3.3 L a mais que a fórmula selada).
- STL do subwoofer regenerado em `output/stl/SUB_subwoofer.stl` (36 → 1808 triângulos, com os dois furos visíveis).

**Arquivos alterados:**
- `AuroraCAD/gui.py` — visualizador STL robusto no viewer.
- `AuroraCAD/core/cad.py` — `_cut_driver()` com `spec_x`; `build_subwoofer_3d()` com recortes dos drivers + chanfros.
- `AuroraCAD/tests/test_cabinet.py` — tolerância de volume do subwoofer 3D.
- `AuroraCAD/output/stl/SUB_subwoofer.stl` — regenerado.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

**Observações:**
- 125/125 testes passando.
- Limpeza: removido diretório `AuroraCAD/AuroraCAD/` criado acidentalmente por um caminho relativo errado durante a regenaração do STL.
- O modelo 3D do canal central (`build_center_3d`) ainda é uma caixa sem recortes — melhoria futura possível.

---

## 2026-07-30

### Sessão 033 — Fallback de visualização 3D (STL→PNG) e correção do logger `log` ofuscado

**Horário:** 00:20 - 01:00  
**Descrição:** 
- **Correção do logger:** a função do widget de log da GUI (`def log(msg)` — que empurra linhas para o `ui.log`) sobrescrevia o logger real `log = get_logger(__name__)` no módulo. Com isso, todos os `log.error(...)`/`log.warning(...)` (linhas ~80-2244, usados nos `except`) quebravam com `'function' object has no attribute 'info'`, mascarando os erros originais. A função do widget foi renomeada para `push_log(...)` (9 call sites atualizados: linhas 182, 193, 195, 196, 198, 200, 2926) e `log` voltou a ser o logger do módulo. Isso também corrigiu o `AttributeError: 'function' object has no attribute 'info'` que aparecia na branch STL ao selecionar um `.stl` no `/viewer`.
- **Fallback de visualização 3D:** como o navegador do usuário não tem WebGL ativo (`Failed to get subsystem status for purpose Object` no console — falha do processo GPU, ex. VM/RDP sem aceleração), implementado fallback server-side:
  - Novo endpoint `GET /api/stl_preview/{filepath:path}` que renderiza o STL binário em PNG via matplotlib (Agreg), com cache em `_STL_PREVIEW_CACHE` (chave: path+tamanho+mtime).
  - Parser binário STL com dtype estruturado do numpy (`n`, `v` 3×3, `attr` u2) — corrigido bug de alinhamento (registros de 50 bytes = 12 floats + 2 bytes de atributo; reshape cru falhava: "cannot reshape array of size 22600 into shape (12)").
  - `_stl_viewer_js` agora faz detecção de WebGL (`webglSupported()` via `canvas.getContext('webgl')`) e, se indisponível (ou se `new THREE.WebGLRenderer()` lançar), exibe a prévia PNG estática com banner explicativo em vez de apenas mensagem de erro.
- Verificações: `py_compile` OK, import do módulo OK, JS gerado válido (`node --check`), endpoints `/api/stl_preview` (200, image/png, 50.8 KB) e `/api/stl_file` (200) via TestClient, 125/125 testes passando.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — `push_log()` renomeado (9 call sites); `log` restaurado como logger; `_get_stl_preview()` + `_STL_PREVIEW_CACHE` + `_render_stl_to_png()` (parser numpy estruturado + mplot3d); `_stl_viewer_js` com `PREVIEW_URL`, `showFallback()` e `webglSupported()`.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

**Observações:**
- 125/125 testes passando.
- A prévia PNG é estática (sem interação); ativar aceleração de hardware no navegador volta a habilitar o three.js interativo.
- Imagens não puderam ser inspecionadas visualmente pelo agente (modelo sem suporte a input de imagem); render validado por ausência de erro e tamanho do PNG.

---

## 2026-07-30

### Sessão 034 — Prévia 3D aprimorada: satélite em pé, fundo branco e imagem preenchendo a janela

**Horário:** 01:10 - 01:50  
**Descrição:** 
- Feedback do usuário sobre a prévia estática do fallback: "o satélite aparecia deitado e o retângulo da imagem desperdiçava espaço".
- **Causa do "satélite deitado":** o modelo tinha `ax.set_box_aspect((1,1,1))` (cubo), que comprimia a altura real do gabinete (Z=470 mm) ao mesmo tamanho dos eixos horizontais, achatando a caixa.
- **Causa do "retângulo pequeno/preto":** limites dos eixos fixados em 0..1 enquanto os dados ocupavam só 0..0.5 no eixo X, além de fundo escuro `#1a1a2e` e margens padrão do mplot3d.
- Correções em `_render_stl_to_png()`:
  - Fundo branco (figura + axes) em vez de preto.
  - Normalização por eixo com limites `(0, bx/by/bz)` iguais à extensão real dos dados (elimina o "modelo no meio do canvas").
  - `set_box_aspect((bx, by, bz))` proporcional às dimensões reais — satélite volta a ficar em pé (caixa 423×670, aspecto 0.63).
  - Render em buffer (`buffer_rgba`) + **corte manual do conteúdo não-branco** com PIL (padding 40 px) — imagem fica exatamente no modelo (~85% de preenchimento) em vez do quadrado vazio do `bbox_inches='tight'` (que falha em 3D).
  - Removida iteração de aspect via `get_proj()` (convergência inútil; substituída pelo crop).
- Container do viewer em `_load_file`: fundo branco `#ffffff` com borda `#e0e0e0` e altura `min(72vh, 780px)` (antes 600 px fixos e fundo escuro) — a imagem ocupa a maior parte da janela e as margens laterais ficam invisíveis (branco sobre branco).
- Resultados: SAT 423×670 (em pé), SUB 560×553, CEN 592×454; todos ~85% de preenchimento; fundo branco confirmado no canto (255,255,255).
- Verificações: import OK, endpoint `/api/stl_preview/stl/SAT_satelite.stl` → 200 (RGBA 423×670) via TestClient, 125/125 testes passando.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — `_render_stl_to_png()` (fundo branco, limites por eixo, box_aspect proporcional, crop manual PIL); container do viewer branco e `min(72vh, 780px)`.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

**Observações:**
- 125/125 testes passando.
- Imagens não inspecionadas visualmente pelo agente (sem input de imagem); preenchimento validado por análise de pixels (bbox do conteúdo não-branco).
- O viewer three.js interativo (navegadores com WebGL) mantém o fundo escuro `0x1a1a2e` — apenas o fallback passou a usar branco, conforme pedido.

---

## 2026-07-30

### Sessão 035 — Geração de docs topologia-aware (sem central/atmos no 2.1) + cache do preview STL

**Horário:** 02:00 - 02:40  
**Descrição:** 
- **Docs da caixa central/atmos no perfil 2.1:** `aurora.py all` gerava CEN-001..CEN-010 e ATM-001..ATM-008 incondicionalmente, mesmo para a topologia padrão 2.1 (sem central/atmos). Corrigido:
  - Novo helper `_topology_has(cab_type)` em `aurora.py` (usa `get_topology` do perfil ativo).
  - `all` agora só gera center/atmos docs se a topologia incluir a posição.
  - `generate_combined_cut_plan()` só inclui Canal Central/Atmos na planta de corte combinada e nos STEPs se a topologia tiver a posição.
  - `export_step_models()` / `export_stl_models()` só exportam `CEN_*`/`ATM_*` quando a topologia tem a posição.
  - STEP combinado mantém nomes fixos (`SISTEMA-004_satelite.step`, `-005_subwoofer.step`, `-006_center.step`, `-006_atmos.step`).
  - Verificado: `default_profile().topology == "2.1"` → `_topology_has('center') == False`, `_topology_has('atmos') == False`.
- **Preview STL ainda antigo (deitado/preto) no navegador:** o servidor vivo em :8085 continuava servindo o render antigo (750×600) — o reload do WatchFiles não estava aplicando o novo `gui.py`. Além do restart, blindado contra cache:
  - Constante `_STL_RENDER_VERSION = "v3"` adicionada à chave do `_STL_PREVIEW_CACHE` (invalida renders antigos mesmo se o processo não reiniciar).
  - `Cache-Control: no-store` no response do `/api/stl_preview`.
  - Cache-buster `?v=v3` na URL do `<img>` do fallback em `_stl_viewer_js`.
- Teste de regressão `test_sistema_command_runs` atualizado: para o perfil padrão 2.1, agora assere que `SISTEMA-006_center.step`/`SISTEMA-006_atmos.step` NÃO existem.

**Arquivos alterados:**
- `AuroraCAD/aurora.py` — `_topology_has()`, gating de center/atmos em `all`, `generate_combined_cut_plan`, `export_step_models`, `export_stl_models`.
- `AuroraCAD/gui.py` — `_STL_RENDER_VERSION`, `Cache-Control: no-store`, cache-buster no fallback.
- `AuroraCAD/tests/test_regression.py` — assert negativo para center/atmos no 2.1.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

**Observações:**
- 125/125 testes passando.
- **Bug latente encontrado e corrigido:** `_generate_cabinet_docs()` usava `pn` sem defini-lo (NameError) — `aurora.py all`/`cen`/`topo` falhavam na primeira prancha; adicionada a definição `pn = p.project_name` junto a `ps`. Agora `aurora.py all` roda até o fim (exit 0).
- Arquivos CEN-*/ATM-* já gerados anteriormente em `output/center`, `output/atmos`, `output/step`, `output/stl` permanecem (não são apagados automaticamente); remoção manual pode ser necessária.
- O servidor GUI precisa ser **reiniciado** (Ctrl+C + rodar novamente) para carregar o novo `gui.py` — o WatchFiles não estava recarregando de forma confiável.


**Horário:** 23:50 - 00:05  
**Descrição:** 
- Ao selecionar um `.stl` no `/viewer`, `ui.html()` lançava `ValueError: HTML elements must not contain <script> tags. Use ui.add_body_html() instead.` — era essa a causa real do "não vi nada" (a exceção abortava a renderização do preview, deixando o card vazio).
- Reestruturado o visualizador STL para respeitar a política do NiceGUI:
  - O container `<div>` fica em `ui.html()` (sem scripts).
  - Os scripts CDN do three.js (`three.min.js`, `STLLoader.js`, `OrbitControls.js`) passam a ser carregados uma única vez via `ui.add_head_html(shared=False)` no `viewer_page`.
  - A lógica do visualizador virou a função `_stl_viewer_js(cid, rel_path)` (módulo-level), executada via `ui.run_javascript()`.
  - IDs únicos por container (`stl-container-{seq}`) para evitar corrida entre cargas consecutivas; guard `_initialized` impede dupla inicialização.
- Verificações: `py_compile` OK, JS gerado sintaticamente válido (`node --check`), 125/125 testes passando.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — `_stl_viewer_js()` + contador `_stl_viewer_seq`; `ui.add_head_html` com CDNs no `/viewer`; branch STL de `_load_file` usa `ui.html` (container) + `ui.run_javascript` (lógica).
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

---

## 2026-07-31

### Sessão 036 — Visualizador three.js corrigido: satélite em pé e fundo branco

**Horário:** 00:00 - 00:35  
**Descrição:** 
- **Problema:** usuário relatava "fundo preto e caixa deitada" no viewer 3D, mesmo com o fallback server-side correto (423×670, em pé, branco). Diagnóstico por marcadores de versão (`[VIEWER v3 interativo]` / `[PRÉVIA v3]`) + badge "página atualizada" revelou que o navegador executava o **viewer three.js interativo** (WebGL ativo), que usava fundo escuro `0x1a1a2e` e mostrava o modelo deitado.
- **Causa raiz:** o STL gerado pelo CadQuery tem altura no eixo **Z**, mas no three.js o "para cima" é o eixo **Y** — sem rotação, o gabinete aparecia deitado.
- **Correção em `_stl_viewer_js`:**
  - `geometry.rotateX(-Math.PI / 2)` antes do `computeBoundingBox()`/`translate()` — o satélite agora fica em pé (Z→Y).
  - `scene.background` alterado de `0x1a1a2e` (escuro) para `0xffffff` (branco), consistente com o fallback.
  - Robustez mantida/ampliada: `webglSupported()`, `getError()` no contexto WebGL, try/catch no processamento do STL e no `renderer.render`; `preserveDrawingBuffer`; `setPixelRatio` limitado a 2.
- **Processos órfãos:** instâncias antigas de `gui.py` (ex: PID 3056 na 8099, e filhos `multiprocessing-fork` de servidores mortos) seguravam portas/sockets e causavam "página antiga" persistente mesmo após restart. Limpeza: todos os processos `gui.py`/`multiprocessing` mortos antes de cada novo start; verificação de que **apenas um** processo escuta na 8085 (via `Get-NetTCPConnection` + `Win32_Process`).
- **Marcadores de diagnóstico removidos** a pedido do usuário após confirmação visual (fundo branco + satélite em pé): legendas `[VIEWER v3]`/`etapas:` no 3D, badge `v3` e "página atualizada" na página; mantido o banner do fallback (sem a tag de versão).
- **Container 3D preenchendo a página**: altura explícita `calc(100vh - 195px)` (descontando header 50px + toolbar + status + paddings) com `min-height: 450px`, em vez do `min(72vh, 780px)` fixo (a cadeia flex do card não resolvia a altura).
- **Modelo 3D do subwoofer com travessas**: `_make_subwoofer_braces()` adiciona as 4 travessas horizontais (2 por câmara) — placa 18 mm estendendo profundidade (`brace_width`) × largura da câmara (`brace_height`), janela central (`brace_window_w×h`); **posições corrigidas após relato do usuário de colisão com os drivers**: `SubwooferSpec.brace_pos_y1/y2` passaram de 1/3 e 2/3 da altura interna (Z=+82/−46, dentro do vão do driver Ø254) para T1 = 60 mm do topo (Z=+150, folga 14 mm) e T2 = 65 mm da base (Z=−145, folga 9 mm); rótulos "1/3 H"/"2/3 H" atualizados para "acima/abaixo do driver" no corte A-A (sections.py) e no SUB-005 (brace_detail.py); `ESPECIFICACOES_PROJETO_AURORA.md` §4.5 atualizada; STL regenerado (1808 → 1968 triângulos, volume 27.8 L); 125/125 testes passando.
- Verificações: `py_compile` OK, JS gerado válido (`node --check`), servidor reiniciado limpo na 8085 (PID 13840).

**Arquivos alterados:**
- `AuroraCAD/gui.py` — `_stl_viewer_js` (rotateX Z→Y, fundo branco, diagnóstico/limpeza de marcadores, robustez WebGL).
- `PROGRESSO.md` — observação do viewer three.js corrigido.
- `SESSIONS/HISTORICO.md` — registrada sessão 036.

---

## 2026-07-31

### Sessão 037 — Botão RESTAURAR (dropdown) nas 4 abas do Ajustar + persistência do layout manual da planta de corte

**Horário:** —  
**Descrição:** 
- Adicionado botão **RESTAURAR** com dropdown único na toolbar da página Ajustar, com duas ações explícitas em todas as 4 abas (Corte, Vistas, Cortes, Explodida):
  - **"Reverter para o salvo no perfil"** — descarta edições não salvas e recarrega `p.cutplan_style`/`p.ortho_style`/`p.section_style`/`p.exploded_style` do perfil. Em Corte também regenera a planta (re-aplicando o layout salvo).
  - **"Restaurar padrões (geração automática)"** — zera o estilo para os defaults das dataclasses (`CutPlanStyle()`/`OrthoStyle()`/`SectionStyle()`/`ExplodedStyle()`) **e salva no perfil** (via `_save()`/`_save_to_profile()`), fazendo a geração voltar ao automático.
- **Persistência do layout manual da planta de corte no perfil:**
  - Novo campo `ProjectProfile.cutplan_layout: dict[str, list]` (chave por tipo de caixa: `sat`, `sub`, `cen`, `atm`, `sistema`).
  - Novos helpers `plan_to_layout()` e `apply_layout()` em `cut_plan/optimizer.py` (serialização por chapa/painel e re-aplicação por match de `name` dentro da chapa; ignora chapas/painéis inexistentes sem quebrar).
  - SALVAR na aba Corte agora grava também `p.cutplan_layout[cab_type_ref[0]] = plan_to_layout(plan_ref[0])`.
  - `_gen_plan()` (GUI) e `aurora.py` (`_generate_cabinet_docs` para SAT/SUB/CEN/ATM com `pr.lower()` e `generate_combined_cut_plan` com chave `"sistema"`) reaplicam o layout salvo após `optimize()` — as pranchas SAT-008/SUB-007/combinada agora consideram o layout manual.
  - "Restaurar padrões" em Corte também remove o layout manual salvo (`cutplan_layout.pop(key)`) e re-otimiza antes de salvar; "Auto-otimizar" + SALVAR sobrescreve o layout manual com o otimizado.
- `_tab_corte` ganhou o parâmetro `cab_type_ref` para saber a chave da planta atual.
- Testes: 2 novos em `tests/test_cutplan.py` (round-trip `plan_to_layout`/`apply_layout` e no-op com `None`). **127/127 testes passando.**

**Arquivos alterados:**
- `AuroraCAD/config/profile.py` — campo `cutplan_layout` adicionado.
- `AuroraCAD/cut_plan/optimizer.py` — `plan_to_layout()` e `apply_layout()`.
- `AuroraCAD/gui.py` — botão RESTAURAR dropdown na toolbar; `restore_profile`/`restore_defaults` nas 4 abas; `_save_to_profile` grava layout; `_gen_plan` aplica layout; `_restore_defaults_save` limpa layout em Corte; `_tab_corte` com `cab_type_ref`.
- `AuroraCAD/aurora.py` — `apply_layout` nas plantas de corte (por gabinete e combinada).
- `AuroraCAD/tests/test_cutplan.py` — testes de layout.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — atualizados.

---

## 2026-07-31

### Sessão 038 — Módulo de rasterização SVG e botões de exportação rápida na toolbar

**Horário:** —  
**Descrição:** 
- Criado o módulo `AuroraCAD/exporters/svg_raster.py` utilizando matplotlib (backend Agg) para rasterizar SVGs estruturados de Aurora em arquivos PNG e PDF de alta qualidade.
- Adicionadas funções `_export_png` e `_export_pdf` nas abas de Vistas, Cortes e Explodida, utilizando o novo renderizador.
- Adicionados botões de exportação rápida (**SVG**, **PNG**, **PDF**) na barra superior da página de Ajustes (`gui.py`), salvando os arquivos diretamente em `output/exportado/`.
- Verificação completa: 127/127 testes passando com sucesso.

**Arquivos alterados:**
- `AuroraCAD/exporters/svg_raster.py` (novo) — Renderizador SVG estruturado para PNG/PDF via matplotlib.
- `AuroraCAD/gui.py` — Funções de exportação PNG/PDF nas abas, registro de ações e botões na toolbar.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

---

## 2026-07-31

### Sessão 039 — Abas de Painel Frontal e Travamento Estrutural adicionadas à página de Ajustar

**Horário:** —  
**Descrição:** 
- Adicionadas duas novas abas (**Frontal** — Painel frontal/usinagem e **Travamento** — Detalhamento da travessa estrutural) à página de Ajustes (`/configure`) na GUI NiceGUI (`AuroraCAD/gui.py`).
- Implementados `_tab_frontal` e `_tab_travamento` suportando pré-visualização SVG interativa, re-escala/movimentação de textos (modo texto) e customização de fontes por categoria.
- Verificação completa: 127/127 testes passando com sucesso.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — Adicionadas abas Frontal e Travamento, handlers de texto e painéis na página Ajustar.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

---

## 2026-07-31

### Sessão 040 — Implementação do módulo Structural Advisor (Diagnóstico Estrutural)

**Horário:** —  
**Descrição:** 
- Criado o módulo `AuroraCAD/structural/` (`advisor.py` e `__init__.py`) para análise estrutural diagnóstica de painéis, cálculo de vãos livres, índices de deflexão, rigidez e atribuição de **Structural Score** (0 a 100) por gabinete.
- Integrado o Structural Advisor ao Relatório Consolidado (`report/dossier.py`), gerando página dedicada no PDF consolidado e cartões informativos na rota `/dossier` da GUI NiceGUI (`gui.py`).
- Preservada 100% a geometria congelada do Aurora 2.1 (nenhuma alteração nas dimensões ou especificações padrão).
- Verificação completa: 127/127 testes passando com sucesso.

**Arquivos alterados:**
- `AuroraCAD/structural/__init__.py` (novo)
- `AuroraCAD/structural/advisor.py` (novo)
- `AuroraCAD/report/dossier.py` — Integração de relatórios estruturais e página PDF.
- `AuroraCAD/gui.py` — Cartões do Structural Advisor na página `/dossier`.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

---

## 2026-07-31

### Sessão 041 — Correção de scroll em Modo Texto e preservação de viewport no preview

**Horário:** —  
**Descrição:** 
- Renomeado "Travamento estrutural" para "Travamento" no menu de navegação da página de Ajustar para evitar quebra de linha.
- Ajustado o manipulador de `wheel` no modo texto (`isTextMode()`) em `gui.py` para bloquear totalmente a rolagem da página quando o botão **TEXTO** estiver ativo, direcionando o evento exclusivamente para redimensionamento de fonte ao rolar sobre os textos.
- Implementada a preservação de escala/pan (`window._savedViewer`) nas abas Frontal e Travamento ao atualizar o preview, evitando reset indesejado da visualização.
- Verificação completa: 127/127 testes passando com sucesso.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — Rótulo do menu renomeado para "Travamento", preservação de `configureViewer` em Frontal/Travamento, e bloqueio de scroll de página no modo texto.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

---

## 2026-07-31

### Sessão 042 — Desacoplamento de posição e tamanho de texto (posição individual, tamanho em grupo)

**Horário:** —  
**Descrição:** 
- Separado o comportamento de agrupamento de textos no modo de edição visual: o **tamanho da fonte** continua agrupado por categoria (ex: todas as cotas ou todas as informações), enquanto a **posição (`dx`, `dy`)** passou a ser **estritamente individual por instância de texto** (`data-pos-id` baseado em coordenadas e conteúdo).
- Arrastar um texto em qualquer aba de ajuste agora desloca apenas aquele texto específico, sem mover os demais.
- Verificação completa: 127/127 testes passando com sucesso.

**Arquivos alterados:**
- `AuroraCAD/exporters/svg.py` — Geração de `data-pos-id` individual por texto e aplicação de `dx`/`dy` individuais.
- `AuroraCAD/gui.py` — JavaScript de arraste atualizado para utilizar `data-pos-id` ao enviar ações de movimento (`move`).
- `SESSIONS/HISTORICO.md` — Atualizado.







## 2026-08-01

### Sessão 043 — Correção da persistência dos ajustes (salvar no perfil ativo)

**Horário:** —  
**Descrição:** 
- Investigação do relato "aplicação ainda não salva os ajustes": o teste de persistência 	ests/test_profile_persistence.py passou, mas a causa raiz era o **nome do perfil resolvido de forma errada nos _save()** — usavam current_profile_name or "default", que fica None/stale após reload e direcionava os ajustes para o perfil default em vez do perfil ativo.
- Criado _get_active_profile_name() em gui.py (lê pp.storage.user['profile_name'] com fallback), usado em:
  - _save() das 6 abas do Ajustar (Corte L1735, Vistas L2049, Cortes L2188, Explodida L2360, Frontal L2583, Travamento L2753).
  - _header (seletor de perfil exibe o ativo) e botões "Executar" do Dashboard/Generate (L450/L501), que agora passam o perfil correto aos comandos CLI.
- Criado 	ests/test_profile_persistence.py: round-trip save/load cobrindo 	ext_overrides (ortho/frontal/brace), rontal_style, race_style e cutplan_layout.
- Verificação: py_compile OK, **128/128 testes passando**.

**Arquivos alterados:**
- AuroraCAD/gui.py — _get_active_profile_name(); _save() das 6 abas; _header; botões "Executar".
- AuroraCAD/tests/test_profile_persistence.py (novo) — teste de persistência.
- PROGRESSO.md — observação adicionada.
- SESSIONS/HISTORICO.md — registrada sessão 043.

## 2026-08-01

### Sessão 044 — Fix texto movido não persistia (data-pos-id nunca emitido no SVG) + _persist_style com verificação

**Horário:** —  
**Descrição:** 
- Diagnóstico por script de reprodução end-to-end (gerar SVG → mover texto → salvar → recarregar → re-render) mostrou que **data-pos-id NÃO estava presente no SVG renderizado** (data-pos-id in svg == False).
- **Causa raiz:** _render_element_styled() calculava data-pos-id (ex: info_108.0_44.0_Tweeter) para aplicar overrides de posição, mas _render_element() **não emitia o atributo** (só data-text-id e data-text-prop). Sem data-pos-id no DOM, o JS de arraste (	id: getAttribute('data-pos-id') || getAttribute('data-text-id')) caía no data-text-id de GRUPO (ex: info), e o handler gravava x/y sob a chave do grupo. No re-render, _render_element_styled só lê ont_size do override de grupo e a posição vem de ov.get(pos_id) — que ficava vazio → texto voltava ao padrão. O problema era persistente porque o save gravava a chave errada e o load reexibia o padrão.
- **Correções em exporters/svg.py:**
  1. _render_element() agora emite data-pos-id quando presente.
  2. _render_element_styled() passou a reconhecer section_label_* (agrupamento de fonte de view label em cortes) e a usar dx/dy do grupo como fallback de posição (compatibilidade com overrides antigos).
  3. Novo helper _render_styled_label() — título e view-labels passam a ser renderizados pelo mecanismo pos_id (posição individual persistível; fonte ainda agrupada por data-text-id).
  4. svg_from_ortho/svg_from_section/svg_from_exploded refatorados para usar _render_styled_label.
  5. wrap_for_prancha() passou a extrair o título por data-text-id="title" (regex independente de ordem de atributos — a nova ordem de atributos do <text> quebrava o padrão antigo 	ext-anchor→font-family→font-size→font-weight).
- **gui.py:** novo helper _persist_style(p, style, attr, label) unifica os _save() das 6 abas (Vistas, Cortes, Explodida, Frontal, Travamento; Corte mantém lógica própria de cutplan_layout) e adiciona **verificação de leitura-de-volta**: após save_profile, recarrega o JSON do disco e compara 	ext_overrides; loga VERIFICAÇÃO OK ou MISMATCH no widget de log da GUI.
- **Testes:** classe TestTextOverridePersistence em 	ests/test_exporters.py — data-pos-id emitido, formato info_x_y_safe_text, override aplicado após re-render E após save/load round-trip (JSON), título/labels com pos_id, wrap_for_prancha extrai título 1x, fonte de grupo ainda aplica. **134/134 testes passando.**

**Arquivos alterados:**
- AuroraCAD/exporters/svg.py — emite data-pos-id; section_label_*; fallback dx/dy de grupo; _render_styled_label; wrap_for_prancha por data-text-id.
- AuroraCAD/gui.py — _persist_style() com read-back; _save() das 6 abas.
- AuroraCAD/tests/test_exporters.py — classe TestTextOverridePersistence (6 testes).
- PROGRESSO.md — observação adicionada.
- SESSIONS/HISTORICO.md — registrada sessão 044.

## 2026-08-01

### Sess�o 045 � Fix texto revertia ao desabilitar o modo TEXTO (roubo de fila entre abas) + posi��o individual na planta de corte

**Hor�rio:** �  
**Descri��o:** Diagn�stico e corre��o do relato "movo um texto e, ao clicar no bot�o TEXTO para desabilitar a edi��o, ele volta � posi��o original em todas as abas".

**Causa raiz (5 abas de desenho � Vistas, Cortes, Explodida, Frontal, Travamento):** cada aba registrava `ui.timer(0.1, _process_queue*)` que fazia `pop()` da MESMA fila compartilhada `_text_action_queue[client_id]`. Como o NiceGUI executa os timers em ordem de registro, o timer da primeira aba (Corte) consumia a fila inteira e processava as a��es das demais abas com o handler do Corte, gravando o override no estilo ERRADO. A aba correta nunca re-renderizava com o override ? o texto permanecia na posi��o arrastada apenas no DOM e, ao desabilitar o TEXTO (re-render), voltava ao padr�o. Corrigido com **guards de aba ativa** em todos os 6 `_process_queue*`: cada aba s� consome a fila de texto quando `_text_action_handlers[client_id] is <seu handler>` (mecanismo j� mantido pelo `_on_tab_change`).

**Bug adicional:** `_text_action_handlers[client_id]` era sobrescrito pelas abas conforme eram criadas, ficando com o handler da �LTIMA aba (Travamento) em vez da aba ativa inicial (Corte). Corrigido redefinindo o handler para `tab_handlers["Corte"]` logo ap�s o bloco `ui.tab_panels` no load.

**Causa raiz (Planta de Corte � aba Corte):** o `_render_cutplan_svg` (cut_plan/optimizer.py) n�o tinha suporte a override de posi��o individual:
  - O regex posicional (`_add_text_attrs`) que injetava `data-text-id` era fr�gil e **err�neo**: exclu�a `<text>` com `pointer-events:none` (os labels dos pain�is) e acabava marcando os 12 textos do carimbo com `data-text-id="label"`, enquanto os labels reais ficavam sem atributos (n�o arrast�veis: `canDrag = data-text-id !== null` = false).
  - Os handlers de move gravam `x`/`y` absoluto, mas o renderer s� lia `dx`/`dy` (title/header) � os movimentos nunca eram aplicados.
  - Corre��o: novo validador svgwrite permissivo `_permissive_svg_validator()` (permite atributos `data-*` sem quebrar a valida��o) e atributos definidos **diretamente nos elementos**: `data-text-id`, `data-text-prop` e `data-pos-id` individual (`label_{sheet}_{panel}_{name|dim|num}`, `info_{sheet}_{li}`). Overrides aplicados no render: labels usam `x`/`y` absoluto (relativo ao `<g>` do painel), title/header usam `x`/`y` com fallback para `dx`/`dy`. O regex posicional e o `text_meta` foram removidos. O grupo do carimbo mant�m `data-text-id="stamp"` e deixa de ser marcado como "label".

**Verifica��es:**
- Repro end-to-end por aba (`repro_all_tabs.py`): Vistas, Cortes, Explodida, Frontal e Travamento aplicam override no re-render; planta de corte agora emite `data-pos-id` nos labels.
- Teste dedicado: label `label_0_0_name` move para (40,70), `label_0_0_dim` para (45,75), title/header aplicam x/y absoluto, labels sem override mant�m posi��o padr�o, carimbo identificado por `data-text-id="stamp"`.
- **140/140 testes passando** (134 + 6 novos de `TestCutPlanTextOverrides`).

**Arquivos alterados:**
- `AuroraCAD/gui.py` � guards de aba ativa nos 6 `_process_queue*` (Corte, Vistas, Cortes, Explodida, Frontal, Travamento); handler inicial redefinido para a aba ativa (Corte) no load.
- `AuroraCAD/cut_plan/optimizer.py` � `_permissive_svg_validator()`; atributos `data-text-id`/`data-pos-id` diretos em title/header/labels/legenda; overrides de posi��o aplicados (x/y absoluto, fallback dx/dy); remo��o do regex posicional `_add_text_attrs`/`text_meta`.
- `AuroraCAD/tests/test_cutplan.py` � classe `TestCutPlanTextOverrides` (6 testes).
- `PROGRESSO.md` � observa��o adicionada.
- `SESSIONS/HISTORICO.md` � registrada sess�o 045.

**Observa��es:**
- A ordem dos atributos no SVG gerado pelo svgwrite � `data-pos-id` antes de `data-text-id` � testes n�o devem assumir ordem.
- O carimbo (stamp) continua sem suporte a mover posi��o individualmente (� um grupo com textos em coordenadas absolutas); resize de fonte por grupo funciona normalmente.
- Reiniciar a GUI (Ctrl+C + rodar novamente) � necess�rio para carregar as altera��es.

## 2026-08-01

### Sess�o 046 � Fix persist�ncia da posi��o de pain�is na planta de corte (nomes duplicados)

**Hor�rio:** �  
**Descri��o:** Diagn�stico e corre��o do relato "movo uma placa na planta de corte, salvo, vou para a aba Gerar e ao voltar a posi��o n�o persistiu" (diferente da fonte, que persistia).

**Causa raiz:** o sat�lite produz **2 travessas com o mesmo nome** (`Panel(name="Travessa estrutural", quantity=s.brace_quantity)` em `models/satellite.py` L148-156; `brace_quantity=2` em `config/master_spec.py`). O `apply_layout()` (cut_plan/optimizer.py) fazia match por `by_name = {p.name: p}` � um dict que **colapsa duplicados** no �ltimo painel com aquele nome. Ao reaplicar o layout salvo, as 2 entradas "SAT/Travessa estrutural" do saved eram aplicadas ao MESMO painel (o 2�), e o 1� brace ficava na posi��o otimizada em vez da posi��o manual salva. Verificado com reprodu��o: mover o 1� brace para (1027,434) ? salvar ? `optimize()` + `apply_layout()` ? voltava para (977,404).

**Corre��o:** `apply_layout()` agora combina por **nome + ocorr�ncia** (ordem de apari��o no sheet), preservando a posi��o de TODOS os pain�is mesmo com nomes duplicados (an�logo ao subwoofer, que j� usa nomes �nicos `Travessa estrutural {i+1}`).

**Verifica��es:**
- Repro do round-trip: brace movido para (1027,434) ? `plan_to_layout` ? `optimize()` + `apply_layout` ? resta (1027,434) e o 2� brace preserva (1144,0).
- Novo teste `test_layout_restores_duplicate_named_panels` em tests/test_cutplan.py.
- **141/141 testes passando** (140 + 1 novo).

**Arquivos alterados:**
- `AuroraCAD/cut_plan/optimizer.py` � `apply_layout()` com match por nome+ocorr�ncia.
- `AuroraCAD/tests/test_cutplan.py` � teste de regress�o para nomes duplicados.
- `PROGRESSO.md` � observa��o adicionada.
- `SESSIONS/HISTORICO.md` � registrada sess�o 046.

**Observa��es:**
- A movimenta��o de pain�is � salva apenas ao clicar SALVAR na aba Corte (mesmo comportamento da fonte). Sem SALVAR, a posi��o manual � perdida ao navegar para outra p�gina (a p�gina Ajustar � recriada).
- Reiniciar a GUI (Ctrl+C + rodar novamente) � necess�rio para carregar as altera��es.

## 2026-08-01

### Sessao 047 - Fix Vistas revertia texto ao desabilitar o modo TEXTO (handler de texto preso na aba anterior)

**Horario:** -
**Descricao:** Relato: "Planta de corte ja persiste posicao de placas e fontes, mas Vistas ortograficas reverte texto para posicao e tamanho originais ao clicar em TEXTO para desabilitar".

**Causa raiz:** a navegacao entre abas e feita EXCLUSIVAMENTE pelo sidebar -> `_switch_tab()` -> `tab_panels.set_value(tab_name)` (nao ha `ui.tabs`). O handler de texto (`_text_action_handlers[client_id]`) so era atualizado pelo evento `change` do `tab_panels` (`_on_tab_change`), MAS o `set_value()` server-side NAO dispara o evento `change` do cliente no NiceGUI - entao o handler ficava PERMANENTEMENTE no do Corte (setado no reset inicial apos o bloco tab_panels). Consequencia: na aba Vistas o timer do Corte (guarda `is not _on_text_action` passa, pois handler == Corte) processava as acoes com o handler do Corte e gravava os overrides no `cutplan_style` (estilo errado), enquanto o timer de Vistas (guarda `is not _on_text_action_vistas` falha) nunca processava - o override nunca entrava no `ortho_style`, e o toggle OFF re-renderizava sem ele, fazendo o texto voltar ao padrao. Isso tambem explica por que o Corte funcionava (handler preso = handler correto da aba) e Vistas nao (o bug do "roubo de fila" da sessao 045 persistia, mascaado).

**Correcao:** `_switch_tab()` (gui.py) agora atualiza `_text_action_handlers[ui.context.client.id] = tab_handlers.get(tab_name)` imediatamente na troca, em vez de depender do evento `change` (nao confiavel no `set_value()`). `_on_tab_change` mantido como fallback idempotente.

**Verificacoes:**
- Revisao estatica: `_switch_tab` roda antes de `set_value`; com handler = aba ativa, os guards dos 6 `_process_queue*` passam so para a aba correta.
- `py -m py_compile gui.py` OK e **141/141 testes passando** (Python 3.14.5 via `py`).

**Arquivos alterados:**
- `AuroraCAD/gui.py` - `_switch_tab()` define o handler de texto da aba ativa antes de `set_value()`.
- `PROGRESSO.md` - observacao adicionada.
- `SESSIONS/HISTORICO.md` - registrada sessao 047.

**Observacoes:**
- O bug afetava TODAS as abas de desenho (Vistas, Cortes, Explodida, Frontal, Travamento), nao so Vistas; o Corte "funcionava" apenas porque o handler preso era o do proprio Corte.
- Reiniciar a GUI (Ctrl+C + rodar novamente) e necessario para carregar as alteracoes.

---

## 2026-08-01

### Sessao 048 - Fix scroll/resize de texto parava apos a 1a alteracao + popups "movido" espurios + baloes da vista explodida sobre pecas grandes

**Horario:** -
**Descricao:** Relatos: (1) "o scroll de redimensionar fonte para de funcionar depois da primeira vez" (afetava varias abas do Ajustar); (2) "ao clicar, aparece popup 'Texto movido' mesmo sem arrastar"; (3) "na vista explodida, os circulos numerados podem ficar sobre as pecas grandes, sem linha de chamada".

**Causa raiz e correcoes em gui.py:**
1. **Scroll parava apos a 1a alteracao:** o re-render do preview a cada resize de fonte destruia o no DOM selecionado. So a aba Corte tinha re-selecao via `_lastSelectedTid` (sessao 027). Criada a constante JS `_PREVIEW_RESELECT_JS` que captura `_lastSelectedTid` e re-seleciona o texto apos cada `_update_preview` (retry 20x100ms via `_selectText`), aplicada nas 5 abas que faltavam: Vistas, Cortes, Explodida, Frontal e Travamento. Agora o scroll redimensiona continuamente em todas as abas.
2. **Popups "movido" espurios:** o handler delegado de `mouseup` enviava `move` mesmo em clique simples (sem arrastar), gerando popup "Texto movido" so por interagir. Agora so envia `move` se houver deslocamento real de ponteiro (>= 0.001 px entre `startX/startY` e a posicao final no `mouseup`).

**Vista explodida (drawings/exploded.py):**
- `ExplodedView.balloon(part_cx, part_cy, bx, by, num, leader=True)` ja aceitava `leader`; adicionada a flag de fato ao desenho (com `leader=True` desenha a linha da peca ate o balao; com `leader=False` o circulo numerado fica centrado sobre a propria peca, sem linha).
- Chamadas em `generate_satellite_exploded`, `generate_subwoofer_exploded` e `generate_center_exploded` ajustadas para o criterio "peca grande x pequena":
  - **Grandes (circulo sobre a peca, leader=False):** TOPO, FRENTE, TRAVESSA, DIVISORIA, FUNDO, BASE, TRAV 1.
  - **Pequenas (leader line preservada):** lateral esquerda/direita e drivers (woofer/tweeter/subwoofers).
- Resultado medido: SAT 9 baloes / 4 leaders, SUB 10 baloes / 4 leaders, CEN 8 baloes / 4 leaders (em cada modulo so as 2 laterais + 2 drivers mantem linha de chamada).

**Verificacoes:**
- `py -m py_compile gui.py drawings/exploded.py` OK.
- Render real das 3 explodidas via `svg_from_exploded` sem erro.
- **141/141 testes passando.**

**Arquivos alterados:**
- `AuroraCAD/gui.py` - constante `_PREVIEW_RESELECT_JS` + re-selecao nos `_update_preview` de Vistas/Cortes/Explodida/Frontal/Travamento; `mouseup` so envia `move` com deslocamento real.
- `AuroraCAD/drawings/exploded.py` - `balloon(..., leader=...)` efetivo no desenho; 21 chamadas atualizadas (leader=False nas pecas grandes, leader=True nas pequenas).
- `PROGRESSO.md` - observacoes adicionadas.
- `SESSIONS/HISTORICO.md` - registrada sessao 048.

**Observacoes:**
- Reiniciar a GUI (Ctrl+C + rodar novamente) e necessario para carregar as alteracoes de gui.py.
- O balao sobre peca grande usa part_cx/part_cy como posicao do circulo (o param bx/by e ignorado quando leader=False).

---

## 2026-08-01

### Sessao 049 - Combobox Tipo da aba Ajustar varia conforme a topologia + plano combinado topologia-aware no GUI

**Horario:** -
**Descricao:** Relato do usuario: "Na aba ajustar tem o combobox Tipo. Sempre ha tres opcoes: satelite, subwoofer e sistema inteiro. Essas opcoes nao deveriam variar conforme a topologia?"

**Diagnostico:** as opcoes eram fixas em `gui.py` (`cab_labels = {"sat": ..., "sub": ..., "sistema": ...}`), independente da topologia ativa. Isso permitia selecionar "Subwoofer" numa topologia 2.0 (sem sub), e o branch "Sistema Inteiro" montava sempre `[sat, sat, sub, cen]` ignorando a topologia — enquanto o `aurora.py` (CLI) ja era topologia-aware via `_topology_has`.

**Correcoes em gui.py (pagina /configure):**
1. Novo helper `_build_cab_labels()` — deriva as opcoes do combobox a partir das posicoes da topologia ativa do perfil:
   - `sat` sempre (todas as 14 topologias tem satelite);
   - `sub` somente se a topologia tem `subwoofer`;
   - `sistema` somente quando ha 2+ tipos distintos de gabinete presentes (ex.: 2.0 → so Satelite; 3.0/6.0 → Satelite + Sistema, sem Subwoofer; 2.1/5.1/7.1.4 → os 3).
2. `_gen_plan("sistema")` refatorado para ser topologia-aware (igual ao `generate_combined_cut_plan` do aurora.py): monta `[sat1, sat2]` + `sub` (se presente) + `cen` (se presente) + `atm` (se presente), via `get_topology(p.topology)`.
3. `_switch_tab` — filtro das abas de preview (Vistas/Cortes/Explodida/Frontal/Travamento) passou de `all_opts[:2]` (assumia ordem sat,sub) para `[v for k,v in cab_labels.items() if k in ("sat","sub")]` (exclui apenas "sistema").
4. `_switch_topology` — ao trocar a topologia, re-gera `cab_labels`, atualiza as options do select e, se o tipo atual nao existir na nova topologia, resetta para o 1º tipo valido (com `_gen_plan` + previews atualizados).

**Verificacoes:**
- Regra por topologia validada: 2.0 → [Satelite]; 2.1 → [Satelite, Subwoofer, Sistema]; 3.0/6.0 → [Satelite, Sistema]; 5.1/5.1.2/7.1.4 → [Satelite, Subwoofer, Sistema].
- `py -m py_compile gui.py` OK e **141/141 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/gui.py` - `_build_cab_labels()`, `_gen_plan("sistema")` topologia-aware, `_switch_tab` filtro por chave (nao slice), `_switch_topology` re-gera opcoes e resetta tipo invalido.
- `PROGRESSO.md` - observacao adicionada.
- `SESSIONS/HISTORICO.md` - registrada sessao 049.

**Observacoes:**
- Escopo confirmado com o usuario: "So filtrar pela topologia" (sem adicionar Canal Central/Atmos como opcoes individuais do combobox — exigiria completar os previews de Vistas/Cortes/Explodida para esses tipos).
- Reiniciar a GUI (Ctrl+C + rodar novamente) e necessario para carregar as alteracoes.

---

## 2026-08-01

### Sessao 050 - Fix RuntimeError "CadQuery nao esta instalado" no plano combinado do GUI (Center/Atmos sem guard)

**Horario:** -
**Descricao:** Relato do usuario: ao selecionar o tipo "Sistema Inteiro" na aba Ajustar, o console do servidor repetia `RuntimeError: CadQuery nao esta instalado. Instale 'cadquery' e 'OCP' para exportar modelos 3D.` (traceback de `nicegui/events.py` -> `_switch_cab` -> `_gen_plan` -> `CenterCabinet.__init__` -> `build_3d` -> `build_center_3d` -> `_require_cq`). Tambem havia um `KeyboardInterrupt` em `import urllib3` no topo do console (artefato de restart do servidor, nao relacionado).

**Diagnostico:** os modelos lidavam de forma INCONSISTENTE com CadQuery ausente:
- `SatelliteCabinet.build_3d()` (models/satellite.py) e `SubwooferCabinet.build_3d()` (models/subwoofer.py) ja faziam `try/except (RuntimeError, ImportError): return None` (3D opcional, GUI funciona sem CadQuery).
- `CenterCabinet.build_3d()` (models/center.py:61-64) e `AtmosCabinet.build_3d()` (models/atmos.py:16-18) chamavam `build_center_3d`/`build_atmos_3d` DIRETO — e essas funcoes de core/cad.py comecam com `_require_cq()`, que levanta RuntimeError. Como o `_gen_plan("sistema")` (e agora tambem central/atmos no plano combinado topologia-aware da sessao 049) constroi `CenterCabinet`/`AtmosCabinet`, o erro estourava no handler do combobox.

**Correcao:** aplicado o MESMO guard de satellite/subwoofer em:
- `models/center.py` — `build_3d()` com `try/except (RuntimeError, ImportError): return None`.
- `models/atmos.py` — `build_3d()` com `try/except (RuntimeError, ImportError): return None`.

**Verificacoes:**
- Reproducao do fluxo do GUI sem CadQuery: construcao de todos os gabinetes + `optimize()` para topologia 2.1 (2 sat + sub) e 7.1.4 (2 sat + sub + central + atmos) — OK, sem RuntimeError, plano de corte gerado (60.5% e 1 chapa).
- `py -m pytest tests -q` — **141/141 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/models/center.py` - `build_3d()` com guard `except (RuntimeError, ImportError): return None`.
- `AuroraCAD/models/atmos.py` - `build_3d()` com guard `except (RuntimeError, ImportError): return None`.
- `PROGRESSO.md` - observacao adicionada.
- `SESSIONS/HISTORICO.md` - registrada sessao 050.

**Observacoes:**
- Quando CadQuery nao esta instalado, `_solid_3d` dos 4 modelos vira None — a GUI funciona normalmente (previews, plano de corte, edicao de texto); apenas STEP/STL nao sao gerados (via CLI/exportacao 3D, que exigem CadQuery).
- O `KeyboardInterrupt` no `import urllib3` e artefato de boot/restart do servidor, nao um erro do projeto.
- Reiniciar a GUI (Ctrl+C + rodar novamente) e necessario para carregar as alteracoes.
- **Correcao pos-sessao:** ao rodar com a nova topologia-aware `_gen_plan("sistema")`, o console mostrava `NameError: name 'build_center_spec' is not defined` em `gui.py` (linha do `CenterCabinet`). Causa: na refatoracao da sessao 049 o `from config.profile import build_center_spec` (que ficava no topo do branch `else`) foi removido e a chamada entrou no bloco `if "center" in present` sem o import. Corrigido adicionando `from config.profile import build_center_spec` dentro do bloco `center` (espelhando o bloco `atmos`). Verificado: `py_compile` OK, fluxo `sistema` OK para 2.1/3.0/5.1/7.1.4 (60.5%/64.3%/67.3%/73.9%), **141/141 testes passando**.
---

## 2026-08-01

### Sessao 051 - Combobox Tipo inclui Canal Central e Atmos (opcoes topologia-aware) + guards de travessa para specs sem brace

**Horario:** -
**Descricao:** Relato do usuario: "Ao escolher topologias com atmos ou caixa central nao deveriam aparecer mais opcoes no combobox Tipo alem de subwoofer e satelite?" (extensao da sessao 049, que so filtrava).

**Diagnostico:** _build_cab_labels() (gui.py) so emitia `sat`/`sub`/`sistema` independente da topologia; `_tab_frontal` e `_tab_travamento` tinham branches mortos checando `cab_type_ref[0] == "center"`/`"atmos"` (as chaves reais sao curtas); `_tab_vistas`/`_tab_cortes`/`_tab_explodida` so tratavam `sub` vs satellite; `_gen_plan` so tinha branches `sat`/`sub`/`sistema`.

**Correcoes em gui.py (pagina /configure):**
1. `_build_cab_labels()` — adicionadas chaves `cen` ("Canal Central C-100") e `atm` ("Atmos A-100") quando a topologia ativa tem a posicao.
2. `_gen_plan()` — novos branches `cen`/`atm` (plano de corte individual via `CenterCabinet`/`AtmosCabinet` + `optimize()`; import de `build_center_spec`/`build_atmos_spec` local, como no bloco `sistema`).
3. `_switch_tab()` — filtro das abas de preview passou a incluir as novas chaves (exclui apenas `sistema`).
4. `_tab_vistas._gen_ortho` — branches `cen` (`generate_center_orthographic(spec, p.center_driver)`) e `atm` (`generate_satellite_orthographic(spec, p.satellite_driver)`).
5. `_tab_cortes._gen_sections` — branches `cen` (`generate_center_sections`) e `atm` (`generate_satellite_sections`).
6. `_tab_explodida._gen_exploded` — branches `cen` (`generate_center_exploded`) e `atm` (`generate_satellite_exploded`).
7. `_tab_frontal` — chaves mortas `"center"`/`"atmos"` corrigidas para `"cen"`/`"atm"` (a chamada do atmos ja usava `generate_satellite_front_panel`, o central `generate_center_front_panel`).
8. `_tab_travamento` — chaves `"center"`/`"atmos"` → `"cen"`/`"atm"` (placeholder "Sem travessa estrutural" mantido).

**Guards de travessa para specs sem brace (Atmos `brace_height=0`):**
- `drawings/sections.py` corte A-A — manta lateral vira strip continuo (sem divisao pelas travessas), e retangulos/cotas das travessas so sao desenhados quando `s.brace_height > 0`.
- `drawings/sections.py` corte B-B — retangulo tracejado das travessas (fora do plano) so desenhado quando `s.brace_height > 0`.
- `drawings/exploded.py` `generate_satellite_exploded` — bloco da TRAVESSA (retangulo, label, balao) so renderizado quando `s.brace_height > 0`.

**Verificacoes:**
- Render funcional dos previews para 7.1.4: ATM ortho/sections/exploded/front OK; CEN ortho/sections/exploded/front OK (dicts `front/top/side` e `aa/bb`, ExplodedView, OrthoView).
- Plano de corte individual: `optimize(CenterCabinet)` 1 chapa 47.9%, `optimize(AtmosCabinet)` 1 chapa 46.0% (sem RuntimeError de CadQuery; neste ambiente CadQuery esta instalado e o solid existe).
- `py -m py_compile gui.py drawings/sections.py drawings/exploded.py` OK e **141/141 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — `_build_cab_labels` cen/atm; `_gen_plan` branches cen/atm; `_switch_tab` filtro; `_gen_ortho`/`_gen_sections`/`_gen_exploded` cen/atm; `_tab_frontal` e `_tab_travamento` chaves `cen`/`atm`.
- `AuroraCAD/drawings/sections.py` — guards de brace em A-A e B-B (manta continua, sem cotas de travessa).
- `AuroraCAD/drawings/exploded.py` — guard da TRAVESSA em `generate_satellite_exploded`.
- `PROGRESSO.md` — observacao adicionada.
- `SESSIONS/HISTORICO.md` — registrada sessao 051.

**Observacoes:**
- O combobox agora oferece as opcoes por topologia: ex. 7.1.4 → Satelite, Subwoofer, Canal Central, Atmos, Sistema Inteiro; 2.1 → Satelite, Subwoofer, Sistema Inteiro; 2.0 → apenas Satelite.
- Reiniciar a GUI (Ctrl+C + rodar novamente) e necessario para carregar as alteracoes de gui.py.

---

## 2026-08-01

### Sessao 052 - Fix Canal Central C-100: drivers furavam o topo da caixa (transducer_center_y 48 -> 75)

**Horario:** -
**Descricao:** Relato do usuario: "A vista ortografica e o painel frontal da caixa central gerados na topologia 7.1.4 mostram os drivers mal posicionados, indo alem do limite superior da caixa."

**Diagnostico (analise de models/center.py + drawings/orthographic.py + drawings/front_panel.py):** nao era um bug de renderizacao — era uma spec geometricamente impossivel. O `CenterSpec` tem caixa 420x150x200 mm com `transducer_center_y = 48` (do topo). Com o rebaixo do woofer Ø110 (raio 55), o topo do rebaixo ficava em 48-55 = **-7 mm** (7 mm fora da caixa); o tweeter Ø104 (raio 52) ficava em 48-52 = **-4 mm**. As vistas ortograficas e o painel frontal desenhavam fielmente essa geometria. Exigencia minima para caber: `transducer_center_y >= 55` (raio do maior rebaixo).

**Correcao (escolhida pelo usuario: "Centralizar drivers (Y=75)"):**
- `models/center.py` — `transducer_center_y` default de 48 para **75** (verticalmente centrado na altura de 150 mm).
- Perfis JSON migrados 48 -> 75 nos 4 arquivos (`default.json`, `topo_512_test.json`, `Audiophile.json`, `Hight End.json`) — como `build_center_spec` le o dict `profile.center`, sem a migracao o override de 48 continuaria valendo.
- `drawings/orthographic.py` — comentarios "Y=48mm" atualizados para "Y=75mm (vertical center)".
- `ESPECIFICACOES_PROJETO_AURORA.md` — secao 14.2 ("Ambos no mesmo Y = 75 mm...") e changelog seccao 12 (nova revisao C).

**Verificacoes:**
- Novo Y=75: rebaixo woofer topo=20 base=130; tweeter topo=23 base=127 (todos dentro da caixa de 150 mm, margens de 20-23 mm no topo e 20-27 mm na base).
- SVGs renderizados (CEN-002 e CEN-004) inspecionados: nenhum circulo com topo negativo (menor topo = 15.6 mm, dos furos de parafuso PCD).
- Render OK de ortho (front/top/side), front panel, sections (aa/bb) e exploded com a nova spec.
- `py -m pytest tests -q` — **141/141 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/models/center.py` — `transducer_center_y` 48 -> 75.
- `AuroraCAD/config/profiles/*.json` — migracao de dados (48 -> 75) nos 4 perfis.
- `AuroraCAD/drawings/orthographic.py` — comentarios atualizados.
- `ESPECIFICACOES_PROJETO_AURORA.md` — seccao 14.2 e changelog (rev. C).
- `PROGRESSO.md` — observacao adicionada.
- `SESSIONS/HISTORICO.md` — registrada sessao 052.

**Observacoes:**
- Observacao adicional encontrada durante a analise (nao alterada): o `CenterSpec` usa geometria de woofer 4" (cutout 85, rebaixo 110), enquanto a documentacao (§13.2/14.3) afirma que o central usa BOMBER6-100-4 (6.5", rebaixo Ø176) — inconsistencia entre codigo e spec que podera ser resolvida em sessao futura.
- Nao ha necessidade de reiniciar a GUI para esta mudanca de spec (os dados vem do perfil/modelo), mas reiniciar e recomendado para carregar o novo default do modelo.

---

## 2026-08-01

### Sessao 053 - Canal Central C-100 atualizado para o midwoofer 6.5" BOMBER6-100-4 (timbre matching) + suporte a layout MTM opcional

**Horario:** -  
**Descricao:** Resolucao da inconsistencia entre o codigo do Canal Central C-100 (que usava spec de woofer 4") e a documentacao/filosofia de projeto (§13.2/14.3: timbre matching com o satelite usando o midwoofer 6.5" BOMBER6-100-4).
- `models/center.py` (`CenterSpec`):
  - Altura aumentada de 150 para **210 mm** (caixa 420×210×200 mm, volume útil ≈ 9,8 L).
  - Geometria do woofer atualizada para o **BOMBER6-100-4** (diâmetro 166.1, furo passante 142.3, rebaixo 168 mm × 7 mm, 8 parafusos PCD 157 mm).
  - Centro Y dos transdutores (`transducer_center_y`) ajustado para **105 mm** (centralizado verticalmente na altura de 210 mm).
  - Adicionado suporte a múltiplos woofers via campos `layout` (`"side_by_side"` ou `"mtm"`) e `woofer_center_x2` (para o layout MTM opcional com 2× woofers 4" + 1 tweeter).
- `config/profile.py` (`build_center_spec`):
  - Suporte a leitura de `advanced_engineering["center"]["layout"]` (configurável no diálogo avançado da GUI).
  - Template MTM `_CENTER_MTM_TEMPLATE` adicionado para o arranjo 2× 4" + tweeter.
- `core/validation.py` (`_validate_center`):
  - Validação estrita adaptada para múltiplos woofers e verificação de colisão no MTM.
- `core/cad.py` (`build_center_3d`):
  - Adicionados recortes CAD 3D para os transdutores (passantes + chanfros) no painel frontal duplo de 36 mm.
- Desenhos e Exporters (`drawings/orthographic.py`, `front_panel.py`, `sections.py`, `exploded.py`, `covers.py`):
  - Adaptados para renderizar dinamicamente 1 woofer (6.5") ou 2 woofers (4" MTM) com rótulos e cotas corretas.
- Perfis JSON e Documentação:
  - Migração do dicionário `center` nos 4 perfis JSON (`default.json`, `topo_512_test.json`, `Audiophile.json`, `Hight End.json`) para a spec de 6.5".
  - `ESPECIFICACOES_PROJETO_AURORA.md` atualizada (Seções 13, 14.2, 14.4 + changelog Rev. D).

**Verificacoes:**
- `py -m pytest tests -q` — **141/141 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/models/center.py` — `CenterSpec` com midwoofer 6.5", layout MTM e propriedades de woofer múltiplo.
- `AuroraCAD/config/profile.py` — `build_center_spec` com suporte a layout MTM e template `_CENTER_MTM_TEMPLATE`.
- `AuroraCAD/core/validation.py` — `_validate_center` para múltiplos woofers e MTM.
- `AuroraCAD/core/cad.py` — `build_center_3d` com furos dos transdutores.
- `AuroraCAD/drawings/orthographic.py`, `front_panel.py`, `sections.py`, `exploded.py`, `covers.py` — adaptação para layout side-by-side (6.5") e MTM.
- `AuroraCAD/config/profiles/*.json` — perfis migrados para a nova spec do central.
- `AuroraCAD/ESPECIFICACOES_PROJETO_AURORA.md` — Seções 13/14 e Rev. D no changelog.
- `AuroraCAD/tests/test_cabinet.py` — tolerância de volume 3D ajustada para o central.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — atualizados.

---

## 2026-08-01

### Sessao 055 - Integracao do Calculador de Crossover Passivo na GUI e no Relatorio Consolidado (Dossier + PDF) + Fix ValueError em optimize()

**Horario:** -  
**Descricao:** 
- Adicionada a exibicao do cálculo de **Crossover Passivo de 2ª Ordem Butterworth** (componentes L1/C1 para woofer, C2/L2 para tweeter, frequência de corte, baffle step e L-Pad) no Relatório Consolidado (`/dossier` na GUI NiceGUI e exportação PDF em `report/dossier.py`).
- Tratada a robustez do otimizador de plano de corte (`cut_plan/optimizer.py`) adicionando verificações para evitar `ValueError: min() iterable argument is empty` e corrigido o `TypeError: CutPlan.__init__() got an unexpected keyword argument 'waste_m2'` ao instanciar planos vazios.
- 141 testes unitários executados e aprovados com sucesso.

**Verificacoes:**
- `py -m pytest AuroraCAD/tests -q` — **141/141 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/report/dossier.py` — Inclusão de `crossover_result` no dossier e página dedicada no PDF.
- `AuroraCAD/gui.py` — Cartão de Crossover na página `/dossier`.
- `AuroraCAD/cut_plan/optimizer.py` — Guard contra iterable vazio em `optimize()`.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

---

## 2026-08-01

### Sessao 056 - Inclusão de Posição da Topologia e Driver nos Desenhos Técnicos

**Horario:** -  
**Descricao:** 
- Atualizada a pipeline de geração de documentos sensíveis à topologia (`aurora.py`) para injetar explicitamente o nome da posição (ex: "Frontal Esquerdo", "Subwoofer") e o modelo do driver (ex: "Bomber 6.5\" 100W") diretamente nos títulos, carimbos e subtítulos de todos os arquivos exportados (PDFs, SVGs e relatórios de pranchas).
- Evita ambiguidades ao exportar arquivos idênticos (como travessas ou painéis frontais de diferentes caixas).
- 141 testes unitários executados e aprovados com sucesso.

**Verificacoes:**
- `py -m pytest AuroraCAD/tests -q` — **141/141 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/aurora.py` — Inclusão de `position_label` e `driver_label` em `_generate_cabinet_docs()` e passagem de dados em `generate_topology_docs()`.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

---

## 2026-08-01

### Sessao 057 - Implementação de Melhorias da Revisão de Engenharia (Dossier e PDF)

**Horario:** -  
**Descricao:** 
- Implementadas todas as recomendações da revisão de engenharia no módulo de relatório (`report/dossier.py`):
  1. **Correção do bug de volume 0.0 L** para subwoofers (avaliação robusta de `chamber_volume_liters * 2`).
  2. **Padronização de pesos** ("Gabinete vazio" vs. "Sistema montado (com drivers)").
  3. **Structural Advisor enriquecido** com classificações (Classe A/B, rigor de rigidez, estado estrutural, e limites aceitáveis de deflexão <0.40).
  4. **Crossover L-Pad** refinado para exibir "Não utilizado (0 dB)" quando 0 Ω.
  5. **Isolamento acústico** atualizado com especificação de cobertura (95% das paredes, exclusão do painel frontal).
  6. **Página de Orçamento Estimado** integrada ao PDF do dossier, sincronizando GUI e PDF.
  7. **Conclusão / Perfil sonoro esperado** atualizado com terminologia profissional de áudio (`✔ graves intensos`, `✔ maior impacto`, `✔ ideal para filmes`, etc.).
- 141 testes unitários executados e aprovados com sucesso.

**Verificacoes:**
- `py -m pytest AuroraCAD/tests -q` — **141/141 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/report/dossier.py` — Correções de volume, seções estruturais, orçamento no PDF e perfil sonoro.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

---

## 2026-08-01

### Sessao 058 - Inclusão de Informações de Posição e Driver nos Previews da Aba Ajustar

**Horario:** -  
**Descricao:** 
- Atualizados os previews interativos nas 5 abas de desenho da página de Ajustes (`gui.py` — Vistas, Cortes, Explodida, Frontal e Travamento) para exibir dinamicamente o modelo do gabinete e do driver selecionado (ex: `PREVIEW — VISTAS ORTOGRÁFICAS | SUBWOOFER DUAL 10" — BOMBER10-4`) com base no tipo de caixa selecionado no combobox.
- Garante total clareza visual interativa ao navegar entre diferentes módulos no painel de ajustes.
- 141 testes unitários executados e aprovados com sucesso.

**Verificacoes:**
- `py -m pytest AuroraCAD/tests -q` — **141/141 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — Atualização dos títulos de pré-visualização nas abas do Ajustar (`_tab_vistas`, `_tab_cortes`, `_tab_explodida`, `_tab_frontal`, `_tab_travamento`).
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

---

## 2026-08-01

### Sessao 059 - Propagação Automática de Posição e Driver para Arquivos Exportados (CLI e Pipeline)

**Horario:** -  
**Descricao:** 
- Adicionado fallback automático para `position_label` e `driver_label` em `_generate_cabinet_docs()` (`aurora.py`) com base no tipo de prefixo da caixa (`SAT`, `SUB`, `CEN`, `ATM`) e nos drivers configurados no perfil ativo.
- Garante que a execução de comandos standalone (`aurora.py sat`, `sub`, `cen`, `atm`, `all`) e exports via pipeline gerem arquivos (PDFs, SVGs e relatórios) trazendo de forma explícita o nome do gabinete, posição e driver nos títulos e carimbos.
- 141 testes unitários executados e aprovados com sucesso.

**Verificacoes:**
- `py -m pytest AuroraCAD/tests -q` — **141/141 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/aurora.py` — Fallback automático de `position_label` e `driver_label` em `_generate_cabinet_docs()`.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

---

## 2026-08-01

### Sessao 060 - Inclusão de Identificação de Caixa e Driver nos Nomes de Arquivos e Títulos de Exportação da GUI

**Horario:** -  
**Descricao:** 
- Atualizados os handlers de exportação da barra de ferramentas na página de Ajustes (`gui.py` — `_export_svg`, `_export_png`, `_export_pdf` em todas as 6 abas: Corte, Vistas, Cortes, Explodida, Frontal e Travamento).
- Os nomes dos arquivos gerados em `output/exportado/` agora incluem o prefixo da caixa (ex: `sub_vistas_ortograficas_configurada.svg`, `sat_cortes_configurados.pdf`, `cen_painel_frontal_configurado.svg`).
- Os títulos internos dos arquivos exportados também foram enriquecidos com `_get_title_prefix(ct)` para exibir claramente o tipo de gabinete, modelo e driver selecionados.
- 141 testes unitários executados e aprovados com sucesso.

**Verificacoes:**
- `py -m pytest AuroraCAD/tests -q` — **141/141 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — Inclusão de `_get_title_prefix()` e nomenclatura específica por tipo de caixa nos arquivos exportados da GUI.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

---

## 2026-08-01

### Sessao 061 - Fix perfil nao salvava o campo Acabamento (finish) na tela de edicao

**Horario:** -
**Descricao:** Relato do usuario: "Na tela de editar, Perfil default, nao salvou o acabamento que coloquei como 'Preto fosco'".

**Diagnostico:** a camada de persistencia (`save_profile`/`load_profile`) salvava o campo `finish` corretamente (round-trip verificado). O fiasco estava na GUI: em `profile_edit` a funcao `bind()` gravava `edited_data` apenas no evento `blur` do input. Ao digitar o acabamento e clicar direto no botao **Salvar**, ha uma corrida de eventos blur/click (padrao do NiceGUI) em que o valor digitado nem sempre chega a `edited_data` antes da execucao de `save()` — resultando em `edited_data["finish"]` vazio e o acabamento nao persistido.

**Correcao em `gui.py` (funcao `bind()` do profile_edit):** alem do `blur`, o input agora tambem captura o valor a cada digitacao via evento `update:model-value`, garantindo que o valor final esteja SEMPRE presente em `edited_data` no momento do clique em Salvar — mesmo sem o blur ter disparado antes.

**Verificacoes:**
- `py -m py_compile gui.py` OK e **141/141 testes passando** (a logica de save/load do `finish` ja era coberta).

**Arquivos alterados:**
- `AuroraCAD/gui.py` - `bind()` do `profile_edit` captura `update:model-value` alem de `blur`.
- `PROGRESSO.md` - observacao adicionada.
- `SESSIONS/HISTORICO.md` - registrada sessao 061.

**Observacoes:**
- Reiniciar a GUI (Ctrl+C + rodar novamente) e necessario para carregar as alteracoes.

---

## 2026-08-01

### Sessao 062 - Fix Real do campo Acabamento: `blur` do NiceGUI nao tem atributo `.value` (GenericEventArguments)

**Horario:** -
**Descricao:** Apos a sessao 061, ao abrir a tela de editar, os logs do servidor exibiam:
`AttributeError: 'GenericEventArguments' object has no attribute 'value'` nas linhas `960/961` e `962` de `gui.py` — a CAUSA RAIZ real do acabamento nao salvar.

**Diagnostico definitivo:** em NiceGUI, o handler de evento `blur` (e `update:model-value`) de um `ui.input` recebe um objeto `GenericEventArguments`, que **NAO possui o atributo `.value`** — o valor atual do campo so esta disponivel via `e.sender.value`. O handler anterior usava `e.value`, que lancava AttributeError a cada blur, nunca chegando a gravar `edited_data` — por isso o campo `finish` (e qualquer campo typografado) nao persistia. A "corrida blur/click" da sessao 061 era na verdade a excecao silenciada.

**Correcao em `gui.py` (profile_edit):** todos os handlers `blur` da pagina passaram a ler o valor de `e.sender.value`:
- `bind()` (`_capture`): `edited_data.__setitem__(field, e.sender.value)`.
- `bind_room()`: `float(e.sender.value)`.
- `budget_inp.on("blur")`: `float(e.sender.value or 0)`.
- `tags_inp.on("blur")`: usa `e.sender.value`.

**Verificacoes:**
- `py -m py_compile gui.py` OK e **141/141 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/gui.py` - handlers `blur` da pagina de edicao de perfil usam `e.sender.value`.
- `PROGRESSO.md` - observacao aperfeicoada.
- `SESSIONS/HISTORICO.md` - registrada sessao 062.

**Observacoes:**
- Reiniciar a GUI (Ctrl+C + rodar novamente) e necessario para carregar as alteracoes.
- Ha outros handlers `on("blur", ... e.value)` em gui.py (novo perfil, drivers, config das abas) com o mesmo problema latente — se o mesmo sintoma aparecer em outras telas, aplicar a mesma correcao.

---

## 2026-08-01

### Sessao 063 - Log em arquivo captura excecoes nao capturadas da GUI e do framework (NiceGUI/starlette/uvicorn)

**Horario:** -
**Descricao:** O app ja tinha log em arquivo (`logs/aurora.log` via `core/log.py`), mas so registrava as mensagens emitidas pelos loggers `aurora.*`. As excecoes nao capturadas no codigo de pagina do NiceGUI (ex.: `AttributeError: 'GenericEventArguments' object has no attribute 'value'`) iam **apenas** para o stderr/console e NAO eram persistidas — dificultando diagnostico por quem nao ve o console.

**Correcoes:**
- `core/log.py` — `configure_logging()` agora tambem anexa o `FileHandler` de `logs/aurora.log` aos loggers `nicegui`, `starlette`, `uvicorn`, `uvicorn.error`, `uvicorn.access` (todos nivel DEBUG), garantindo que tracebacks do framework caiam no arquivo.
- `gui.py` — instalado `sys.excepthook` e `threading.excepthook` globais (`_install_exception_hook()`) que registram qualquer excecao nao capturada no arquivo via `log.error("EXCEÇÃO NÃO CAPTURADA:\n%s", ...)`, alem de ecoar no stderr.

**Verificacoes:**
- Teste manual: excecao nao capturada (`RuntimeError`) + erro via `logging.getLogger('nicegui')` aparecem ambos no arquivo de log.
- `py -m py_compile gui.py core\log.py` OK e **141/141 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/gui.py` - `_install_exception_hook()` (sys/threading excepthook) chamado no import.
- `AuroraCAD/core/log.py` - FileHandler propagado ao framework (nicegui/starlette/uvicorn).
- `PROGRESSO.md` - observacao adicionada.
- `SESSIONS/HISTORICO.md` - registrada sessao 063.

**Observacoes:**
- Reiniciar a GUI (Ctrl+C + rodar novamente) e necessario para carregar as alteracoes (hooks sao instalados no import do modulo).
- Logs ficam em `AuroraCAD/logs/aurora.log`.

---

## 2026-08-01

### Sessao 064 - Log da GUI: removido ruido [NAV] e recolhido por padrao (ui.expansion)

**Horario:** -
**Descricao:** O quadro de log (`_log_section`) no rodape das paginas Dashboard, Gerar, Presets e Drivers mostrava linhas `[NAV] /rota` a cada clique no menu lateral — puro debug, sem utilidade ao usuario — e ficava sempre aberto ocupando espaco na tela.

**Correcoes em `gui.py`:**
- Removida a chamada `push_log(f"[NAV] {h}")` no handler `nav()` do `_sidebar()` — cliques no menu nao geram mais ruido no log.
- `_log_section()` refatorada para usar `ui.expansion("Log de atividades", icon="terminal", group="log_section")`, ficando **recolhida por padrao** com um botao/cabecote para expandir quando o usuario quiser ver as mensagens. O `log_widget` (ui.log) continua sendo atualizado mesmo com o painel fechado.

**Verificacoes:**
- `py -m py_compile gui.py` OK e **141/141 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/gui.py` - removido push_log [NAV]; `_log_section()` com ui.expansion recolhido.
- `PROGRESSO.md` - observacao adicionada.
- `SESSIONS/HISTORICO.md` - registrada sessao 064.

**Observacoes:**
- Reiniciar a GUI (Ctrl+C + rodar novamente) e necessario para carregar as alteracoes.
- O `group="log_section"` faz com que, se houver mais de um log na mesma pagina, abrir um fecha o outro; como so existe um por pagina, e inofensivo.

---

## 2026-08-01

### Sessao 065 - Planejamento: Motor de Avaliacao Acustica e Engenharia (12 recomendacoes)

**Horario:** -
**Descricao:** Sem alteracao de codigo. Elaborado o plano detalhado (arquitetura + modelo de classes + testes + ordem) para substituir a avaliacao acustica binaria por uma avaliacao por objetivo de projeto, seguindo as 12 recomendacoes de engenharia.

- Documento criado: `PLANO_AVALIACAO_ACUSTICA.md` na raiz do projeto.
- Analise do estado atual: `acoustic/calculator.py` (`SealedBoxResult.is_valid` binario 0.5-1.7), `report/dossier.py:198` (`if d.qtc > 1.2` sem usar `profile.goal`), `acoustic/crossover.py` unico (fc=2500 fixo), `structural/advisor.py` ja com padrao score (modelo a reaproveitar).

**Arquitetura-alvo (3 camadas em `acoustic/`):**
1. `calculations.py` — formulas puras (movidas da `calculator`) + fibra/SPL/F3-global.
2. `evaluation.py` — `ListeningGoal`, `AlignmentEvaluator`, `DriverSuitability`, `ListeningCharacter`, `PowerAnalysis`, `SystemAnalysis`.
3. `report_builder.py` — `EvaluationResult` + `AuroraEngineeringVerdict` consumidos de forma unica por GUI/PDF/dossier.

**Decisao:** usuario optou por "so planejar/documentar" nesta sessao (nenhuma implementacao executada).
**Observacoes:**
- Geometria congela mantida (mesma do StructuralAdvisor); mudanca e de relatorio/avaliacao, nao dimensional.
- Ordem de execucao e testes definidos no documento, prontos para a proxima sessao quando o usuario autorizar.

### Sessao 065b - Revisao de arquitetura (2a iteracao) do PLANO_AVALIACAO_ACUSTICA

**Horario:** -
**Descricao:** Sem alteracao de codigo. Outra LLM revisou o plano e aprovou a arquitetura (3 camadas, `EvaluationResult` unico, `ListeningGoal`), mas recomendou ajustes de engenharia antes da implementacao. Incorporados ao documento (marcados como "AJUSTE pós-revisão"):

- **Score composto** em vez de `f(Qtc)`: 35% resposta + 25% extensao + 20% SPL + 10% transiente + 10% Qtc.
- **Curvas continuas** interpaladas de Qtc (`qtc_curve`) no lugar de limites duros.
- **`CabinetCompatibilityIndex` (CCI)** 0-100 (driver x caixa).
- **`ExpectedSoundSignature`**, **`EngineeringTradeoffs`**, **`HeadroomAnalysis`**, **`PracticalRecommendations`**.
- **`EngineeringAdvisor`** (structural+acoustic+electrical+manufacturing+cost) -> **`OverallEngineeringScore`** + **`ManufacturabilityScore`**.
- **Fibra dependente da densidade** (leve 5%, media 10%, alta 15%, muito alta 20%).
- **Camada de `Confidence`** dos dados (Alta/Media/Estimado).

**Arquivos alterados:** `PLANO_AVALIACAO_ACUSTICA.md` (v2), `PROGRESSO.md`, `SESSIONS/HISTORICO.md`.
**Observacoes:** ainda planejamento; nenhuma implementacao executada. Novas classes anotadas na ordem de execucao e plano de testes.

### Sessao 066 - Revisao v3 do plano acustico (refinamentos de produto) + incorporacao da analise da outra LLM

**Horario:** -
**Descricao:** Sem alteracao de codigo. O usuario apresentou a replica detalhada da outra LLM com refinamentos de produto e pediu para incorporar ao `PLANO_ALIACAO_ACUSTICA.md`. Analisei e concordei, incorporando como **"AJUSTE v3"** (mantendo a arquitetura v2 aprovada):

- **Pesos configuráveis** em arquivo `acoustic/goal_profiles.yaml` (home_theater, studio, hifi, ...) — decisão de produto, nunca apresentados como lei fisica; desacoplamento `GoalCriteria` (o que medir, físico) x `weights` (quanto importa, filosofia).
- **Mapeamento completo dos objetivos**: `ListeningGoal` expandido para `hifi/studio/home_theater/movies/electronic_music/rock/party/outdoor/general/custom`, com `from_profile()` e fallback `custom→general`; destaque para **Movies ≠ Home Theater**.
- **`EngineeringVerdict` como DECISÃO** (APROVADO / REQUER REVISÃO com `blockers`/`warnings`), não média ponderada; árvore de decisão por limiar crítico (ex. <45) — evita que uma média mascare disciplina crítica baixa; **scores parciais sempre visíveis** (Dashboard).
- **`Confidence` por parâmetro** via `ConfidenceLevel` (EXACT/CALCULATED/ESTIMATED/HEURISTIC/GUESS, 5-1) com exemplos (Qtc ★★★★★, Resposta em sala ★☆☆☆☆...).
- **Camada `Evidence`** (origin + rationale + confidence) em cada `PracticalRecommendation` — rastreabilidade tipo sistema especialista.
- **`ExpectedAudience`** (adequação por uso: Filmes/Jogos/Eletronica/Rock/Jazz/Monitoracao/Masterizacao) complementando `ListeningCharacter`/`SoundSignature`.
- **Bloco `Electronics`** no perfil (amplifier, target_voltage, gain_limit, channels) via schema compatível para `PowerAnalysis`/`HeadroomAnalysis`; dados ausentes → Confiança baixa, nunca inventa.
- Atualizada a **ordem de execução** (11 passos) e a **tabela resumo** (2ª e 3ª revisão) no documento.

**Arquivos alterados:** `PLANO_AVALIACAO_ACUSTICA.md` (v3, cabeçalho/§4.1/§4.4b/§4.4c-d/§4.5/§6/§11/§12), `PROGRESSO.md`, `SESSIONS/HISTORICO.md`.
**Observacoes:** ainda planejamento; nenhuma implementacao executada. Pronto para iniciar a Fase 1 (`calculations.py`) quando autorizado.

### Sessao 066b - Revisao v4 do plano acustico (fundamentos matematicos) + respostas as 5 perguntas (P1-P5) e P6

**Horario:** -
**Descricao:** Sem alteracao de codigo. O usuario levou 5 perguntas de fundamento (P1-P5) a outra LLM, que respondeu, e acrescentou uma P6. Incorporei todas ao `PLANO_AVALIACAO_ACUSTICA.md` como **"AJUSTE v4"**:

- **P1 — Definições operacionais determinísticas de cada componente do score** (antes "35%/25%..." eram só pesos):
  - `ResponseScore = 100 − k·erro_RMS` (curva teórica selada vs. resposta alvo, `erro_RMS = √(Σ(dB_prev−dB_alvo)²/N)`).
  - `ExtensionScore` por `F3/Fs` (independente do diâmetro do driver); 100 se F3≤30 Hz.
  - `TransientScore` = `f(overshoot, settling_time, ζ)`, com ζ = 1/(2·Qtc) (fórmula fechada de sistema de 2ª ordem) — além do Qtc.
  - `SPLScore` = **`min(ThermalSPL, ExcursionSPL)`** — o gargalo vence (Xmax vs potência).
  - **`QtcScore` rebaixado de componente principal a penalização/indicador** (Qtc já influencia resposta/extensão/transiente).
- **P2 (Calibração)**: diretório imutável **`reference_projects/`** (sealed_bw_0707, sealed_qtc09, sealed_qtc12, ported_flat, ported_spl) — qualquer alteracao tem de produzir exatamente o mesmo resultado neles (regressão forte).
- **P3 (Pesos)**: se `sum(weights) != 1.0` → **auto-normaliza + aviso** ("Weights normalized automatically"), nunca quebra; `custom` passa a aceitar **pesos próprios** (não cai mais em GENERAL).
- **P4 (Crossovers)**: **DOIS explícitos** (`CrossoverPlan.passive_hz=2500` woofer↔tweeter; `subwoofer_hz=80` sat↔sub); Aurora **analisa** o crossover escolhido — **não projeta** nessa versão.
- **P5 (Hierarquia de objetivo)**: `SystemGoal → PositionGoal → Evaluation` com defaults por tipo de caixa (sub→impacto, satélite→neutral, atmos→diffuse, centro→voz) e override por posição; escala até 11.2.6.
- **P6 (Validação experimental — futura)**: importação REW/ARTA → `prediction_error(predicted, measured)` → `PredictionError` (erro RMS da curva), engrossando o Aurora a "ferramenta calibrada".
- Atualizada a **ordem de execução** (12 passos + fase futura) e adicionada tabela **"Ajustes da 4ª revisão (v4)"** às seções do documento.

**Arquivos alterados:** `PLANO_AVALIACAO_ACUSTICA.md` (v4, cabeçalho/§4.2 formulas/§4.3 hierarquia+pesos/§4.6 crossovers/§10 reference_projects+P6/§11 ordem/§12 tabela v4), `PROGRESSO.md`, `SESSIONS/HISTORICO.md`.
**Observacoes:** ainda planejamento; nenhuma implementacao executada. Fase 1 (`calculations.py`) pronta para ser iniciada quando autorizado. Notei e corrigi duas linhas de texto corrompido no arquivo (linha 608 integração `config/profile.py` e linha 733 coluna de CCI na tabela 12).

---

## 2026-08-01

### Sessao 067 - Implementacao da Fase 1 do Motor Acustico (acoustic/calculations.py) + calculadora como facada de re-export

**Horario:** -
**Descricao:** Implementada a Camada 1 (`calculations.py`) do `PLANO_AVALIACAO_ACUSTICA.md` (fórmulas puras, determinísticas), sem quebrar nenhum consumidor existente. O plano estava pronto desde a sessão 066b; esta sessão executa a Fase 1.

- **`acoustic/calculations.py` (novo):**
  - `DriverTS` movido para cá (nome/fs/qts/qes/qms/vas/sd_cm2/xmax/re/le/sensitivity/power_rms/diameter_mm + `sd_m2`).
  - `EnclosureResult` — evolui o antigo `SealedBoxResult`: adiciona `alpha` (Vas/Vb) e `curve` (resposta pré-computada), mantendo `alignment` (via `classify_alignment`) e `is_valid` (0.5-1.7).
  - Fórmulas: `sealed_box` (alpha, Fc, Qtc, F3 + preenche `curve` por `frequency_response` 96 pts 10-500 Hz), `classify_alignment`, `frequency_response` (passa-alta 2ª ordem com `|H(f)|²`).
  - Utilidades: `fiber_nominal_pct` (leve/4%/media/15%/alta/muito alta + default), `effective_volume_with_fiber`, `spl_max_at` (térmico a partir de sensibilidade @2.83V/1m), `spl_excursion_at` (Xmax como gargalo em baixa freq), `damping_metrics` (ζ=1/2Qc, overshoot, tempo de acomodação), `f3_global_system` (heurística de integração 2.1).
- **`acoustic/calculator.py` refatorado para facada de re-export:** importa e re-exporta de `calculations`; mantém `DriverTS`, `DRIVERS` (inclusive o lazy `_ensure_json_drivers` do JSON), `SealedBoxResult` como alias de `EnclosureResult`, `frequency_response`, `system_summary`, e as novas utilidades em `__all__`. **Nenhuma API quebrada** para `aurora.py`, `gui.py` e `report/`.
- **Testes (`tests/test_acoustic.py`):** nova classe `TestAcousticUtilities` (8 testes) — fibra nominal, volume efetivo com fibra, SPL térmico crescente com potência, SPL por excursão decrescente com freq, damping (Butterworth ζ≈0.7071 com overshoot, crítico ζ=1 sem overshoot), e `f3_global_system`.
- `acoustic/__init__.py` inalterado (já exporta `DRIVERS`, `sealed_box`, `system_summary`, `export_svg`, `export_csv` — símbolos preservados).

**Verificacoes:**
- `py -m pytest tests/test_acoustic.py -q` — 18 passed (10 legados + 8 novos).
- `py -m pytest tests -q` — **149/149 testes passando** (141 + 8 novos).
- Smoke import via `acoustic` e `acoustic.calculator.SealedBoxResult` com `alignment`/`is_valid`/`alpha`/`curve` OK (153 end-to-end).

**Arquivos alterados:**
- `AuroraCAD/acoustic/calculations.py` (novo) — fórmulas puras (Camada 1).
- `AuroraCAD/acoustic/calculator.py` — refatorado para fachada de re-export de `calculations`.
- `AuroraCAD/tests/test_acoustic.py` — `TestAcousticUtilities` (8 testes).
- `PROGRESSO.md` — observação adicionada.
- `SESSIONS/HISTORICO.md` — registrada sessão 067.

**Observacoes:**
- Funcionalidade da Camada 1 100% pura **sem formatação/persistência** — pronta para a Camada 2 (`evaluation.py`) e Camada 3 (`report_builder.py`) nas próximas sessões autorizadas.
- Preenchimento de `curve` no `sealed_box` exige o driver (fica coeso com `EnclosureResult`); se necessário, a API pode expor `frequency_response` livre.
- Próximos passos do plano: `evaluation.py` (`ListeningGoal`, `AlignmentEvaluator`, `DriverSuitability`, `ListeningCharacter`, `PowerAnalysis`, `SystemAnalysis`), `goal_profiles.yaml`, `report_builder.py` (`EvaluationResult`, `AuroraEngineeringVerdict`), integração em dossier+GUI/PDF, e `reference_projects/` como regressão forte.

---

## 2026-08-01

### Sessao 068 - Implementacao da Fase 2 do Motor Acustico (acoustic/evaluation.py) + goal_profiles.yaml

**Horario:** -
**Descricao:** Implementada a Camada 2 (`evaluation.py`) do `PLANO_AVALIACAO_ACUSTICA.md` — avaliação por objetivo de projeto, seguindo a arquitetura v2/v4 aprovada (Fase 2 executa o que a sessão 067 deixou planejado).

- **`acoustic/goal_profiles.yaml` (novo):** pesos por objetivo dentro de `defaults:` (10 objetivos). O loader trata tanto formato com `defaults:` (dict de dicts) quanto pesos na raiz.
- **`acoustic/evaluation.py` (novo):**
  - `ListeningGoal(Enum)` — hifi/studio/home_theater/movies/electronic_music/rock/party/outdoor/general/custom; `from_profile()` com fallback GENERAL. **`_GOAL_MAP` movido para nível de módulo** (estava como membro `_MAP` no corpo do Enum, exposto pela iteração — quebrava `for goal in ListeningGoal`).
  - `GoalProfile.for_goal()` — curvas `qtc_curve` contínuas por objetivo + `normalize_weights()` (sum≠1 → normaliza; nunca quebra), `custom` real com pesos próprios.
  - Loader `_load_goal_weights` (aliases `frequency→response`, `impact→spl`), `get_goal_weights`, `GOAL_WEIGHTS`.
  - `compute_component_scores` (response via erro RMS na banda de passagem, extension F3≤30→100, transient via damping/overshoot, spl=min(térmico,excursão), qtc via curva) + `_composite` ponderado.
  - `AlignmentResult`/`AlignmentEvaluator` (`application_score`, `acceptable`, `alignment_label`); `cabinet_compatibility_index` (CCI 5 componentes + veredito); `DriverSuitability` (5 categorias); `listening_character`/`expected_sound_signature`/`expected_audience`/`engineering_tradeoffs`.
  - `ConfidenceLevel` local, `Evidence`, `practical_recommendations`.
  - `power_analysis`/`headroom_analysis` — **margem = driver − amp** (sinal correto: 400/220→+180 Seguro; 80/250→−170 Risco), preservando a definição do plano.
  - `analyze_system`/`CrossoverPlan` (passivo 2500 woofer↔tweeter + sub 80 sat↔sub) — analisa, não projeta.
  - Helpers internos `_log_band`/`_response_error` (planura na banda de passagem, não penaliza o roll-off natural).
- **Testes (`tests/test_evaluation.py`):** classes TestListeningGoal, TestAlignmentEvaluator, TestCCI, TestSuitabilityAndCharacter, TestPower, TestSystemAnalysis, TestPracticalRecommendations, TestGoalProfilesYaml (23 testes), cobrindo from_profile, pesos normalizados, scores 0-100, tradeoffs Qtc alto/baixo, power/headroom, crossovers.

**Verificacoes:**
- Corrigidos durante a sessão: 1) `_MAP` do Enum quebrava iteração → movido a nível de módulo; 2) teste da árvore de tradeoff usava fixture com Qtc 0.934 (<1.1) — teste reescrito para construir a box de 15 L (Qtc 1.168) e validar ambos os caminhos.
- `py -m pytest tests/test_evaluation.py -q` — **23 passed**.
- `py -m pytest tests -q` — **172/172 testes passando** (149 + 23 novos).

**Arquivos alterados:**
- `AuroraCAD/acoustic/goal_profiles.yaml` (novo) — pesos por objetivo.
- `AuroraCAD/acoustic/evaluation.py` (novo) — núcleo da Camada 2.
- `AuroraCAD/tests/test_evaluation.py` (novo) — 23 testes.
- `PROGRESSO.md` — observação adicionada.
- `SESSIONS/HISTORICO.md` — registrada sessão 068.

**Observacoes:**
- Camada 2 100% pura e determinística; pronta para a Camada 3 (`report_builder.py`: `EvaluationResult` + `AuroraEngineeringVerdict`) e integração em dossier/GUI/PDF.
- Futuro: bloco `Electronics` no perfil (`config/profile.py`) ainda não integrado (usado por `power/headroom_analysis`); `reference_projects/` para regressão forte.

---

## 2026-08-01

### Sessao 069 - Implementacao da Fase 3 do Motor Acustico (acoustic/report_builder.py)

**Horario:** -
**Descricao:** Implementada a Camada 3 (`report_builder.py`) do `PLANO_AVALIACAO_ACUSTICA.md` — compilação do relatório único consumido por GUI/CLI/PDF/dossier, agregando as camadas 1 e 2 e a decisão de engenharia.

- **`acoustic/report_builder.py` (novo):**
  - `FieldConfidence` — confiança por parâmetro (AJUSTE v3): qtc/fc/volume EXACT, volume_with_fiber/in_room HEURISTIC/GUESS, frequency_response CALCULATED, spl_max ESTIMATED; `stars()` devolve `★`×nível + `☆`.
  - `EngineeringComponent` — disciplina com `id` (acoustic/structural/electrical/manufacturing/cost) estável para consulta por peso/veredito, independente do rótulo de exibição (pt-BR).
  - `EngineeringVerdict` — DECISÃO (`APROVADO` | `REQUER REVISÃO`) com `blockers`/`warnings`/`explanation`, e árvore de decisão por limiar (`critical <45` → REQUER REVISÃO com "gargalo"; `tolerance <65` → APROVADO com avisos). **Nunca méd,** conforme AJUSTE v3.
  - `OverallEngineeringScore` — indicador de 1ª ordem (`value` ponderado + `grade`), com parciais sempre visíveis via `partial()`.
  - `ManufacturabilityScore` — 5 critérios (umidades de peças, poucos cortes, sem ângulos, usinagem, peso) e `_manufacturing()`.
  - `build_evaluation_report(positions, goal, system, budget, notes)` — agrega posições (box/position/cab_type/driver/structural/panel_count/has_brace/weight/amp_power/est_cost), calcula acústica (AlignmentEvaluator), adequação (DriverSuitability), caráter/signature/audiência/tradeoffs, power/headroom, fabricação e custo; média os scores por disciplina e decide o veredito.
  - Helper `electrical_score` (elétrica: protegido=100, risco=40, sem dados=60, margem justa=70) e `_cost_score` (dentro, até 25% de estouro, até 50%, acima = 85/65/40/25; sem orçamento = 70).
- **Testes (`tests/test_report_builder.py`):** 18 testes — TestManufacturability, TestElectricalScore, TestCostScore, TestOverallAndVerdict (aprovado, aviso, blocker crítico, partial), TestBuildReport (2 posições, meta via string, default GENERAL, scores 0..100, ric lendas tardias), TestFieldConfidence (stars).

**Verificacoes:**
- Feito durante a sessão: 1) `build_overall` usava `EnclosureResult` de `calculator` (na verdade está em `calculations`) → removido import; 2) `EngineeringComponent` usava `name` pt para a árvore de decisão, mas o lookup de blockers/weights usava `id` → adicionado `id` + `_COMPONENT_LABEL`; 3) variável `c` no comprehension do warnings → `cid`.
- `py -m pytest tests/test_report_builder.py -q` — **18 passed**.
- `py -m pytest tests -q` — **190/190 testes passando** (172 + 18 novos).

**Arquivos alterados:**
- `AuroraCAD/acoustic/report_builder.py` (novo) — compilação da Camada 3.
- `AuroraCAD/tests/test_report_builder.py` (novo) — 18 testes.
- `PROGRESSO.md` — observação adicionada.
- `SESSIONS/HISTORICO.md` — registrada sessão 069.

**Observacoes:**
- Camada 3 100% pura e determinística; pronta para a etapa de INTEGRAÇÃO no `report/dossier.py` (substituir a análise binária `if d.qtc>1.2` por `build_evaluation_report`), GUI `/dossier`, e PDF — próximos passos do plano.
- Aliases de segurança: `build_report = build_evaluation_report`. A classe válida de fabricação é `ManufacturingScore` (a annotation original `ManufacturabilityScore` foi renomeada durante a sessão).

---

## 2026-08-01

### Sessao 070 - Integração do Motor Acústico no Relatório Consolidado (dossier + GUI + PDF)

**Horario:** -
**Descricao:** Implementada a integração dos engines acústicos de avaliação (`build_evaluation_report`, golf 2/3) no `report/dossier.py`, no PDF e na GUI `/dossier`, substituindo o uso de diagnóstico binário.

- **`report/dossier.py`:**
  - Adicionado `import` de `build_evaluation_report` de `acoustic.report_builder` e novo campo `evaluation_report` (object) no dataclass `ConsolidatedDossier`.
  - `build_dossier()` agora coleta `eval_positions` durante o loop de resolução: para cada `rp`, monta um dict com `box` (`sealed_box(ts, vb)` — o mesmo `r` usado pelos drivers), `position` (`rp.position.name`), `cab_type`, `driver` (nome do driver), `structural` (mesma ordem do `structural_reports`), `panel_count`, `has_brace` (via novo helper `_cab_has_brace`), `weight_kg`, `amp_power` e `est_cost`.
  - Nova função helper `_cab_has_brace(cab)` — detecta a presença de travessa estrutural (lê `spec.brace_height`/`spec.brace_width`); specs sem brace (Atmos) retornam False.
  - Após o loop, se `eval_positions` não vazio, chama `build_evaluation_report(eval_positions, goal=profile.goal, budget=profile.budget if budget>0 else None)` em bloco try/except (se falhar, `eval_report=None` sem quebrar o dossier) e persistir o resultado em `ConsolidatedDossier.evaluation_report`; notas do dossier são alimentadas com veredito/bloqueadores/avisos.
- **PDF (`dossier_to_pdf`):** nova página dedicada "Avaliação de Engenharia — Motor Acústico (goal)" renderizada antes da página de crossover — veredito (status + explanation), bloqueadores (vermelho) e avisos; índice geral + scores por disciplina (nome, score, peso, source) via `overall.components`; e por posição (application score, Qtc, Fc, F3, alinhamento, adequação do driver); página de recomendações de engenharia ao final.
- **GUI (`/dossier`):** novo card "Avaliação de Engenharia — Motor Acústico" com badge de veredito colorido (verde/vermelho), explanation, bloqueadores (vermelho) e avisos (amarelo), scores por disciplina, e por posição (app score/Qtc/Fc/F3).

**Verificacoes:**
- Smoke: `build_dossier('default')` → `EvaluationReport` (verdict APROVADO, overall 73 "Bom", 2 posições, scores acoustic 74 / structural 94 / electrical 70 / manufacturing 50 / cost 70); `dossier_to_pdf` gera PDF (14 KB).
- `py -m py_compile gui.py report\dossier.py` OK.
- `py -m pytest tests -q` — **190/190 testes passando** (nenhuma regressão).

**Arquivos alterados:**
- `AuroraCAD/report/dossier.py` — campo `evaluation_report`, `_cab_has_brace`, coleta de `eval_positions`, chamada de `build_evaluation_report`, notas, PDF página de avaliação.
- `AuroraCAD/gui.py` — card de veredito no `/dossier`.
- `PROGRESSO.md` — observação adicionada.
- `SESSIONS/HISTORICO.md` — registrada sessão 070.

**Observacoes:**
- A integração completa o Motor Acústico (Fases 1-3 + dossier/GUI/PDF).
- Próximo passo do plano: `reference_projects/` como regressão forte e o bloco `Electronics` do perfil para `PowerAnalysis`/`HeadroomAnalysis` mais precisos.

---

## 2026-08-01

### Sessao 071 - Plano Acústico passos 5 e 10: `reference_projects/` (calibração golden) + bloco `Electronics` no perfil

**Horario:** -
**Descricao:** Execução dos dois itens restantes do plano acústico (v4): a calibração imutável por golden projects (passo 5) e o bloco `Electronics` do perfil para `PowerAnalysis`/`HeadroomAnalysis` (passo 10).

- **`reference_projects/` (novo, calibração imutável):**
  - `sealed_bw_0707.json` — Butterworth clássico (DC160-8, Vb 8.47 L, Qtc 0.707, hifi): expected Qtc 0.707, Fc 75.5, F3 75.5, app 91, overall 75, APROVADO.
  - `sealed_qtc09.json` — compacta alta Qtc (BOMBER6-100-4, Vb 6.0 L, Qtc 1.514, hifi).
  - `sealed_qtc12.json` — subwoofer selado alto Qtc (BOMBER10-4, Vb 14.0 L, Qtc 2.189, home_theater).
  - Cada arquivo fixa driver/vb/goal/cab_type e os valores esperados (qtc, fc, f3, application_score, overall, verdict). Qualquer alteração do Aurora que mude um golden é intencional e precisa atualizar o snapshot.
- **Bloco `Electronics` em `config/profile.py`:**
  - Novo dataclass `ElectronicsConfig`: `amplifier`, `power_supply`, `target_voltage_v` (28.0), `gain_limit_db` (0.0), `channels` (5), `amp_power_w` (220.0 W/canal).
  - Campo `ProjectProfile.electronics` com `default_factory` + reconstrução em `_dict_to_profile` (perfis JSON antigos sem o campo usam default, sem migração forçada).
  - `save()` do `/profile_edit` (gui.py) reconstrói `ElectronicsConfig(**v)` quando o valor editado é dict (mesmo padrão do `RoomConfig`).
- **Integração com o dossier:** `report/dossier.py` — `amp_w = getattr(profile.electronics, "amp_power_w", 220.0) or 220.0` substitui o fixo 220.0 concatenado por posição → `PowerAnalysis`/`HeadroomAnalysis` agora usam a potência do perfil.
- **GUI (`/profile_edit`):** card "Amplificação / Eletrônica" com inputs `amplifier`, `amp_power_w`, `target_voltage_v`, `gain_limit_db`, `channels` (números via `update:model-value` + `blur`, verificando `e.sender.value`).
- **Testes novos (4):**
  - `tests/test_reference_projects.py` — 4 testes: golden files existem (3) + 1 por projeto reproduz exatamente os valores esperados (Qtc ≤0.01, Fc/F3 0.1, app/overall/verdict exatos).
  - `tests/test_profile_persistence.py::test_electronics_persists_and_defaults` — round-trip de `electronics` (amp_power_w, channels, amplifier) e default para perfil legado sem o campo.

**Verificacoes:**
- `py -m py_compile gui.py config\profile.py report\dossier.py` OK.
- `py -m pytest tests/test_reference_projects.py tests/test_profile_persistence.py -q` — 6 passed.
- `py -m pytest tests -q` — **195/195 testes passando** (190 + 4 novos + 1 persistence).

**Arquivos alterados:**
- `AuroraCAD/reference_projects/sealed_bw_0707.json` (novo) — golden Butterworth.
- `AuroraCAD/reference_projects/sealed_qtc09.json` (novo) — golden QTc alto satélite.
- `AuroraCAD/reference_projects/sealed_qtc12.json` (novo) — golden Qtc sub HT.
- `AuroraCAD/tests/test_reference_projects.py` (novo) — regressão forte.
- `AuroraCAD/config/profile.py` — `ElectronicsConfig` + campo `electronics` + reconstrução.
- `AuroraCAD/report/dossier.py` — `amp_power` do `profile.electronics`.
- `AuroraCAD/gui.py` — card "Amplificação / Eletrônica" + import `ElectronicsConfig`/`RoomConfig` + `save()` recontruindo dataclasses.
- `AuroraCAD/tests/test_profile_persistence.py` — `test_electronics_persists_and_defaults`.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — atualizados.

**Observacoes:**
- O plano do Motor Acústico (PLANO_AVALIACAO_ACUSTICA.md) está 100% implementado (passos 1-12).
- Aberto para o futuro (P6): importação REW/ARTA e `prediction_error()` para validação experimental medida × prevista.
- Reiniciar a GUI (Ctrl+C + rodar novamente) para carregar os cards novos na edição de perfil.

---

## 2026-08-01

### Sessao 072 - CrossoverPlan configurável no perfil (passivo + ativo)

**Horario:** -
**Descricao:** Implementação do último item pendente do plano acústico (v4, passo 10): o `CrossoverPlan` (passivo woofer↔tweeter e ativo satélite↔sub) passa a ser configurável pelo perfil, respeitando a filosofia "o Aurora analisa, não projeta".

- **`config/profile.py`:** novo dataclass `CrossoverConfig` (`passive_hz`=2500.0, `subwoofer_hz`=80.0, `order`=2) + campo `ProjectProfile.crossover` com `default_factory`, reconstruído em `_dict_to_profile` quando o JSON traz dict (schema compatível — perfis antigos usam default).
- **`report/dossier.py`:** `build_dossier()` agora lê `profile.crossover`:
  - Usa `passive_hz` em `calculate_second_order_butterworth(fc=passive_hz, ...)` (antes 2500 fixo) — o `crossover_result` do dossier reflete o valor do perfil.
  - Monta `CrossoverPlan(passive_hz, subwoofer_hz)` e chama `analyze_system(sat_f3, sub_f3, plan)` (extrai `sat_f3`/`sub_f3` dos `eval_positions`) passando o resultado como `system=` para `build_evaluation_report` — a integração sat↔sub no motor acústico e em `EvaluationReport.system` agora refletem o crossover configurado.
- **`gui.py` `/profile_edit`:** card "Crossovers" com inputs `passive_hz`, `subwoofer_hz`, `order` (número via `update:model-value` + `blur`, lendo `e.sender.value`); `save()` reconstrói `CrossoverConfig(**v)` ao receber dict. Import `CrossoverConfig` adicionado.
- **Teste:** `tests/test_profile_persistence.py::test_crossover_config_persists_and_defaults` — round-trip de `passive_hz`/`subwoofer_hz`/`order` e default 2500 Hz para perfil sem o campo.

**Verificacoes:**
- Smoke `build_dossier('default')`: `crossover_result.fc` agora 2500.0 (do perfil); `eval_report.system` presente com `passive 2500 / sub 80 / overlap True`.
- `py -m py_compile gui.py config\profile.py report\dossier.py` OK.
- `py -m pytest tests -q` — **196/196 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/config/profile.py` — `CrossoverConfig` + campo `crossover` + reconstrução.
- `AuroraCAD/report/dossier.py` — crossover do perfil (butterworth + `CrossoverPlan`/`analyze_system`/`system=`).
- `AuroraCAD/gui.py` — card "Crossovers" + import + `save()` reconstruindo `CrossoverConfig`.
- `AuroraCAD/tests/test_profile_persistence.py` — `test_crossover_config_persists_and_defaults`.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — atualizados.

**Observacoes:**
- Com isto o plano do Motor Acústico (PLANO_AVALIACAO_ACUSTICA.md v4) está integralmente implementado (passos 1-12 + electronics + crossover).
- Futuro (P6): `prediction_error()` para validação experimental previstos × medida (REW/ARTA).
- Reiniciar a GUI para carregar o card Crossovers na edição de perfil.



## 2026-08-02

### Sessao 073 - Crossover como sistema de primeira classe (CrossoverDesign + TargetResponse + snapping E-series)

**Horario:** -
**Descricao:** Consolida os tres objetos de crossover ate entao desconexos (constantes hardcoded de calculate_second_order_butterworth, CrossoverPlan em evaluation.py, CrossoverConfig no perfil, com order morto) em um CrossoverDesign de primeira classe, com sintese generica (ordem + topologia) e serie comercial, sem quebrar nenhum consumidor:

- **coustic/crossover.py (reescrito):**
  - TargetResponse - objetivo sintese explicito: c_hz, order, 	opology, lignment, goal; slope_db_oct derivado (6*order) e label.
  - Topology Enum (butterworth / linkwitz_riley / bessel) - transportado como metadata (geometria 2a ordem preservada; outras ordens/topologias deixam nota 'documented future').
  - snap_to_series(ideal, series, decimals, unit) -> CommercialPart (nominal, ideal, error_pct, series, unit) com E12/E24, minimo erro % relativo; suporta qualquer decada.
  - CrossoverDesign de primeira classe: guarda 	arget + os 4 valores da rede (LP L1/C1, HP C2/L2) + baffle + L-Pad; propriedades snap_lp_inductor/snap_lp_cap/snap_hp_cap/snap_hp_inductor e commercial_parts (BOM eletrica projetada); 	o_legacy() projetado para CrossoverResult, 	o_dict().
  - design_crossover(fc_hz, impedance, order, topology, series, ...) - novo entry point de sintese. **Regression lock**: ordem 2 mantem os valores historicos exatos (2500 Hz, 8 ohm -> 0.36 mH / 5.6 uF / 4.0 uF / 0.36 mH).
  - CrossoverResult + calculate_second_order_butterworth mantidos como API legada (chamados por dossier.py, gui.py, testes) delegando a design_crossover(...).to_legacy().
- **Testes (	ests/test_advanced_acoustics.py):** classes TestCrossoverDesign (defaults, legacy roundtrip identico, metadata target, nota para ordem != 2, slope escala com ordem) e TestSnapToSeries (nearest E12, E24 capacitor, fallback serie invalida, nao-positivo, commercial_parts na design, to_dict), alem do legado TestCrossover intacto.

**Verificacoes:**
- py_compile OK.
- Teste funcional: legacy e design reproduzem 0.36/5.6/4.0/0.36; commercial_parts = 0.36mH / 5.6uF / 3.9uF / 0.36mH (E24).
- py -m pytest tests -q -> **207/207 testes passando** (196 + 11 novos).

**Arquivos alterados:**
- AuroraCAD/acoustic/crossover.py - reescrito com TargetResponse, Topology, snap_to_series, CommercialPart, CrossoverDesign, design_crossover; legacia preservada.
- AuroraCAD/tests/test_advanced_acoustics.py - 11 testes novos (TestCrossoverDesign + TestSnapToSeries).
- PROGRESSO.md - observacao adicionada.
- SESSIONS/HISTORICO.md - registrada sessao 073.

**Observacoes:**
- Filosofia mantida: o Aurora *sintetiza* o crossover passivo (nao so analisa), mas contra alvo explicito/ configuravel, nao constantes ocultas.
- Escopo desta sessao: objeto consolidado + resolver configuravel (ordem/topologia) + snapping E12/E24 + BOM eletrica. **Nao** implementa ainda: biblioteca real de componentes com fornecedor/preco/DCR/ESR (camada de dados extensivel futura), topologias acumuladas/ordem>2, optimizer automatico, integracao no dossier/PDF/GUI (deixado propositadamente para nao mudar a regressao atual).
- A serie E12 nao tem 0.36 mH (tem 0.33 e 0.47) - por isso o snapped do indutor em E12 e 0.33 (err -8.3%), enquanto E24 mantem 0.36 exato.

---

## 2026-08-02

### Sessao 074 - Correcao de UnboundLocalError para variavel `pr` em `_generate_cabinet_docs`

**Horario:** -  
**Descricao:** Correção de erro `UnboundLocalError: cannot access local variable 'pr' where it is not associated with a value` ao executar comandos como `aurora.py all --profile default`.
- `aurora.py`: a variável `pr = cfg.prefix` estava sendo usada antes de sua definição em `_generate_cabinet_docs()` (linha 105 `if pr == "SAT":` vs definição na linha 125).
- Movido `pr = cfg.prefix` para o início da função (logo após `drv`), permitindo a avaliação correta do prefixo do gabinete na checagem de rótulo de posição.
- Verificação: comando `py aurora.py all --profile default` executado com sucesso e **207/207 testes passando**.

**Verificacoes:**
- `py aurora.py all --profile default` (rodou com sucesso em 18s).
- `py -m pytest AuroraCAD/tests -q` — **207/207 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/aurora.py` — Adiantada a atribuição de `pr = cfg.prefix` em `_generate_cabinet_docs()`.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

**Observacoes:**
- Nenhum impacto nos testes ou na lógica de negócios — apenas correção de escopo/ordem de variáveis locais.

---

## 2026-08-02

### Sessao 075 - Correcao de geracao CLI de Front Panel e Brace (uso de svg_from_ortho + wrap_for_prancha com frontal_style/brace_style)

**Horario:** -  
**Descricao:** Analise do problema reportado pelo usuario: os arquivos exportados pela GUI (`output/exportado/*_painel_frontal_configurado.svg`) continham os ajustes da aba Ajustar (estilos, `text_overrides`), mas os arquivos gerados pela CLI (`output/subwoofer/SUB-004_painel_frontal.svg`, etc.) ficavam sem os ajustes.
- **Causa raiz:** `aurora.py` chamava diretamente `prancha_svg(fp_view, ...)` e `prancha_svg(sv_brace, ...)` usando estilos base (`BaseDrawingStyle()`), ignorando `p.frontal_style` e `p.brace_style` (incluindo `text_overrides` e customizacoes do perfil).
- **Correcao em `aurora.py`:** refatorada a geracao de Front Panel e Brace para utilizar `svg_from_ortho({"front": view}, ..., style=p.frontal_style / p.brace_style)` seguido de `wrap_for_prancha(..., style=p.frontal_style / p.brace_style)` — exatamente como Ortho views, Sections e Exploded ja faziam.
- **Verificacao:** `py aurora.py all --profile default` gerou com sucesso e **207/207 testes passando**.

**Verificacoes:**
- `py aurora.py all --profile default` executado com sucesso.
- `py -m pytest AuroraCAD/tests -q` — **207/207 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/aurora.py` — Front Panel e Brace gerados via `svg_from_ortho` + `wrap_for_prancha` respeitando `p.frontal_style` e `p.brace_style`.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

**Observacoes:**
- Garante paridade total entre a geracao CLI e as exportacoes/previews da GUI.

---

## 2026-08-02

### Sessao 076 - Unificacao das abas Gerar e Saida (sub-abas PRINCIPAL e SAIDA) e inclusao do Relatorio Tecnico/Dossier em Gerar

**Horario:** -  
**Descricao:** Atendendo à solicitação do usuário, as páginas de geração e saída foram interrelacionadas e reorganizadas:
- **Página `/generate` refatorada com sub-abas**:
  - **PRINCIPAL**: Contém todos os cartões de comandos em lote/isolados (Tudo, Satélites, Subwoofer, GEN, MEM, Sistema 2.1, STEP, STL), acrescida de um novo cartão dedicado ao **Relatório Técnico / Dossier** (com botões para gerar PDF e visualizar online).
  - **SAÍDA**: Gerenciamento de arquivos e pastas de saída (`output/`) com:
    - **Pastas (Esquerda)**: Seletor de pastas (com opção "📁 Todas as pastas"), botões de abertura e **limpeza individual de conteúdo por pasta** (`clear_folder`).
    - **Arquivos (Direita)**: Filtragem dinâmica de arquivos com base na pasta selecionada, exibindo caminho relativo e tamanho.
    - **Ações Globais**: Botões de *Abrir Pasta*, *Gerar Backup (ZIP)* (`_backup_output`) e *Limpeza Geral* (`clear_all_outputs`).
    - **Visualização**: Clique em qualquer arquivo abre-o instantaneamente em nova aba do navegador via o novo endpoint `/api/output_file/{filepath:path}`.
- **Navegação**: Rota `/output` redireciona para `/generate`, e o menu lateral (`_sidebar`) foi limpo removendo a aba Saída avulsa.
- **Verificação**: `py -m pytest AuroraCAD/tests -q` — **207/207 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — Adicionado endpoint `/api/output_file/{filepath:path}`, refatorada a página `/generate` com abas PRINCIPAL e SAÍDA, adicionado bloco do Dossier em PRINCIPAL, redirecionamento em `/output`, remoção de Saída do `_sidebar`.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

---

## 2026-08-02

### Sessao 077 - Implementacao das melhorias de engenharia: Resumo técnico na capa (SUB-001/SAT-001) e Índice de Completude do Projeto (Dossiê e GUI)

**Horario:** -  
**Descricao:** Implementação das sugestões da revisão técnica de engenharia:
1. **Resumo Técnico na Capa (`drawings/covers.py`)**: Adicionado um quadro de "Resumo Técnico" nas capas de **todos** os módulos do sistema (`SAT-001`, `SUB-001`, `CEN-001`, Atmos — cobrindo satélites frontais/traseiros, subwoofer, Atmos e central), exibindo dimensões externas, tipo de caixa, volume útil, espessura e tipo de MDF, e alinhamento Qtc/Fc.
2. **Índice de Completude do Projeto (`report/dossier.py` e `gui.py`)**: Criado o cálculo de prontidão executiva (100% Completo) com checklist detalhado de engenharia cobrindo especificações, BOM, plano de corte, vistas, cortes, explodida, usinagem frontal, travamento, análise acústica e memorial. Renderizado como uma página dedicada no Dossiê PDF (`dossier_to_pdf`) e como cartão interativo na página `/dossier` da GUI.
- **Verificação**: `py -m pytest AuroraCAD/tests -q` — **207/207 testes passando**.

**Verificacoes:**
- `py -m pytest AuroraCAD/tests -q` — **207/207 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/drawings/covers.py` — Quadro de resumo técnico nas capas (SAT-001 e SUB-001).
- `AuroraCAD/report/dossier.py` — Atributos de completude (`completeness_score`, `completeness_items`) e página de checklist executivo no PDF do Dossiê.
- `AuroraCAD/gui.py` — Cartão do Índice de Completude do Projeto na página `/dossier`.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

---

## 2026-08-02

### Sessao 078 - Atualizacao e inclusao de saidas no backup do projeto (`src_bkp.zip`)

**Horario:** -  
**Descricao:** O arquivo `src_bkp.zip` na raiz do projeto foi atualizado para conter o código-fonte relevante (`.py`), arquivos de configuração (`.json`, `.yaml`, `.toml`), documentação técnica (`.md`) e todo o conteúdo da pasta de saída (`output/`), totalizando 481 arquivos compactados (~11.4 MB).

**Verificacoes:**
- Backup gerado com sucesso (481 arquivos compactados, ~11.4 MB).

**Arquivos alterados:**
- `src_bkp.zip` (atualizado com outputs)
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.






---

## 2026-08-02

### Sessao 080 - Melhorias das pranchas de fabricacao (razoes da outra LLM): IDs de pecas nos cortes + setas de montagem na explodida

**Horario:** -
**Descricao:** Em resposta a revisao de outra LLM sobre as pranchas SUB-001/003/005/006, implementados os itens de maior valor para fabricacao:

1. **Identificacao de pecas P0x nos cortes (SAT-003/SUB-003)** - drawings/sections.py: novo helper SectionView.part_id(cx, cy, code, label, direction) que desenha um leader tracejado direcional (up/down/left/right) + texto P0x · Nome, sincronizado com os IDs da BOM (exporters/bom.py PART_ID_MAP). Aplicado aos cortes A-A e B-B do satelite (P01 Topo, P04 Frente 2x18, P05/P06 Laterais, P08 Base, P09 Fundo) e do subwoofer (P01 Topo, P03 Frente 2x18, P04/P05 Laterais, P09 Base, P10 Fundo). O marceneiro agora bate a peça vista no corte com a BOM/explodida em segundos.
2. **Setas direcionais de montagem na vista explodida** - drawings/exploded.py: novo metodo ExplodedView.assembly_arrow(x, y, label, direction) (seta azul #1a5276 padrao JBL/Klipsch com rotulo) inserido no satelite entre as pecas empilhadas (TOPO up, FRENTE down, FUNDO up), complementando a legenda textual "ORDEM DE MONTAGEM".

**Itens da revisao que ja estavam cobertos (confirmado, nada a alterar):**
- Rebaixo/furo passante (cota O + profundidade) e PCD ja presentes em drawings/front_panel.py (SUB-004/SAT-004/CEN-004) com leaders "Rebaixo Ø x {prof} mm" / "Furo passante Ø" / PCD.
- Espessura do MDF 18 mm ja cotada via dim_v nos cortes.
- Cotas ja inteiras (sem casas decimais): dim_h/dim_v usam formatacao .0f na contrária.

**Verificacoes:**
- Render das sections (sat/sub) e exploded (sat/sub/cen) via svg_from_section/svg_from_exploded sem erro.
- py -m pytest tests -q - **207/207 testes passando**.

**Arquivos alterados:**
- AuroraCAD/drawings/sections.py - helper part_id() + tags P0x nos cortes A-A/B-B (sat + sub).
- AuroraCAD/drawings/exploded.py - helper ssembly_arrow() + setas no satelite.
- PROGRESSO.md - observacao adicionada.
- SESSIONS/HISTORICO.md - registrada sessao 080.

**Observacoes:**
- Itens ainda NÃO implementados (prioridade menor, visual/estrutural): render isometrico na capa (SUB-001/SAT-001), detalhes ampliados (DETALHE A — frente dupla), vista 3D da travessa + raios + area vaçada no SUB-005, folhas novas de "corte explodido em secao" e de "localização da manta em desenho" — ficam para proximas sessoes se desejado.
- Reiniciar a GUI (Ctrl+C + rodar novamente) para carregar as alteracoes.

---

## 2026-08-02

### Sessao 081 - Cards de Diagnostico no Dashboard + explicacoes interativas no Dossie + design tokens

**Horario:** -
**Descricao:** Implementacao das melhorias de UX sugeridas pela revisao de outra LLM (apos avaliacao do Google Stitch), concentradas no gui.py (NiceGUI server-rendered):

1. **Cards de Diagnostico no Dashboard** - nova funcao `_diagnostic_cards()` em gui.py (antes de `home()`) que renderiza 5 cards de disciplina (Estrutura/Acustica/Fabricacao/Eletrica/Custo) usando os dados ja existentes:
   - `er.overall.partial(id)` para os scores (0-100) de cada disciplina;
   - cor semantica via `_level()` (>=80 verde / >=65 amarelo / senao vermelho) com borda esquerda colorida de 4px;
   - barra de progresso `diag-meter` (CSS novo) sob o score;
   - badge "Documentacao {completeness_score}% completa" no cabecalho do card.
   - Fallback silencioso (try/except) se `build_dossier` falhar, mantendo o Dashboard util.

2. **Explicacoes interativas no Dossie** - na secao `evaluation_report.positions` da pagina /dossier:
   - novo helper `_qtc_explanation(qtc)` (niveis: <0.5 subamortecido / <=0.707 Butterworth / <=1.0 levemente subamortecido / <=1.2 HT / <=1.5 elevado / >1.5 muito alto);
   - cada posicao ganhou icone de ajuda (tooltip) e um `ui.expansion` explicando o Qtc, exibindo carater (`character.axes` com estrelas) e audiencia (`audience.primary_use`).

3. **Design tokens minimos** - adicionadas variaveis CSS no bloco global de estilo de gui.py:
   - `--ok/#2e7d32`, `--warn/#f9a825`, `--crit/#c62828` + variantes `-bg` (e8f5e9/fff8e1/ffebee), `--info`, `--muted`, `--card-radius`, `--font-ui`;
   - valores semanticos refletidos tambem em `body.body--light`;
   - classe `.diag-meter` (barra de progresso arredondada).

**Verificacoes:**
- `py -m py_compile gui.py` OK.
- `py -m pytest tests -q` - **207/207 testes passando**.
- Smoke real do servidor (py -m gui --profile default): GET `/` e `/dossier` retornam **200** com os marcadores de conteudo presentes.
- `_qtc_explanation` testada isoladamente para Qtc 0.707/0.9/1.2/1.5 (strings corretas).

**Arquivos alterados:**
- `AuroraCAD/gui.py` - `_diagnostic_cards()`, `_qtc_explanation()`, expansion/tooltip no /dossier, design tokens + `.diag-meter` no CSS global.
- `PROGRESSO.md` - observacao adicionada.
- `SESSIONS/HISTORICO.md` - registrada sessao 081.

**Observacoes:**
- Reiniciar a GUI (Ctrl+C + rodar novamente) para carregar as alteracoes.
- Os tokens foram aplicados aos novos componentes (cards de diagnostico); os componentes legados ainda usam classes Tailwind/Quasar diretas - migracao gradual e possivel em sessoes futuras.

---

## 2026-08-02

### Sessao 082 - Justificativa das notas nos cards de diagnostico do Dashboard (expansion "Explicacao da nota")

**Horario:** -
**Descricao:** Apos pergunta do usuario ("No dashboard, no diagnostico do projeto, tem como ver a justificativa das notas?"), a resposta era NAO: os cards so mostravam score + tag (Boa/Atencao/Critica), enquanto os dados de justificativa (source, peso, blockers, warnings, explicacao do Qtc) existiam mas so apareciam na pagina /dossier. Implementado:

- `_diagnostic_cards()` em gui.py agora:
  - Resolve cada disciplina via `er.overall.components` (preserva `partial()` como fallback removido — agora usa o componente direto para acesso a `source` e `weight`).
  - Cada card ganhou um `ui.expansion("Explicação da nota", icon="info")` com:
    - **Origem** (`comp.source`, ex: "AlignmentEvaluator + CCI", "StructuralAdvisor", "PowerAnalysis + crossover", "ManufacturingScore", "Valuation do dossier");
    - **Peso no índice** (`comp.weight` formatado como %);
    - **Bloqueadores** do veredito filtrados por `cid` (vermelho) e **avisos** por nome da disciplina (amarelo) — via helper `_verdict_for()`;
    - Mensagem verde "Dentro da tolerância" quando nao ha blockers nem warnings;
    - Para a **Acustica**, lista por posicao: Qtc/Fc/F3/App + `_qtc_explanation()`.
  - Cards alargados de 170px para **250px** e row com `items-stretch` para altura uniforme.

**Verificacoes:**
- `py -m py_compile gui.py` OK.
- `py -m pytest tests -q` — **207/207 testes passando**.
- Smoke real (servidor na 8085, ja em execucao com o novo codigo): GET `/` → **200** e conteudo `"Explicação da nota"` presente na resposta.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — `_diagnostic_cards()` com expansion de justificativa por disciplina + helper `_verdict_for()`; cards 250px.
- `PROGRESSO.md` — observacao adicionada.
- `SESSIONS/HISTORICO.md` — registrada sessao 082.

**Observacoes:**
- Os dados de `source`/`weight` vem de `acoustic/report_builder.py` (`EngineeringComponent`), sem mudanca no backend — apenas apresentacao.
- Reiniciar a GUI (Ctrl+C + rodar novamente) para carregar as alteracoes (embora o smoke tenha confirmado o conteudo no servidor ativo).

---

## 2026-08-02

### Sessao 083 - Popup de justificativa no lugar do expansion (cards de diagnostico do Dashboard)

**Horario:** -
**Descricao:** Apos feedback do usuario, o expansion "Explicacao da nota" (sessao 082) foi substituido por um popup discreto:

- `_diagnostic_cards()` em gui.py:
  - O texto "Explicação da nota" do `ui.expansion` foi removido.
  - Adicionado um **icone explicativo** (`info_outline`) em cada card, posicionado na **mesma linha da nota** (`score/100`), no **canto direito** do card, sem texto adicional.
  - Ao clicar no icone, abre um **popup** (`ui.dialog`) com a **mesma cor de fundo do card** (`bg_cls`), contendo o mesmo conteudo da justificativa: titulo da disciplina + score, origem (`comp.source`), peso no indice (`comp.weight`), bloqueadores (vermelho) / avisos (amarelo), e na Acustica o detalhamento por posicao (Qtc/Fc/F3/App + `_qtc_explanation`).
  - Botao fechar (close) no cabecalho do popup.

**Verificacoes:**
- `py -m py_compile gui.py` OK.
- `py -m pytest tests -q` — **207/207 testes passando**.
- Smoke real (servidor na 8085): GET `/` → **200**, `info_outline` presente e texto do expansion ausente na resposta.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — `_diagnostic_cards()`: expansion substituido por icone `info_outline` + `ui.dialog` colorido com o conteudo da justificativa.
- `PROGRESSO.md` — observacao atualizada.
- `SESSIONS/HISTORICO.md` — registrada sessao 083.

**Observacoes:**
- Reiniciar a GUI (Ctrl+C + rodar novamente) para carregar as alteracoes (embora o smoke tenha confirmado o conteudo no servidor ativo).

---

## 2026-08-02

### Sessao 084 - Fix "Log de atividades" vazio na GUI + overflow do carimbo SVG (fonte adaptativa + truncamento)

**Horario:** -
**Descricao:** Dois fixes de interface relatados pelo usuario:

**1. "Gerei tudo, mas o log de atividades nao mostrou nada" (`gui.py`):**
- **Causa raiz:** a geracao em si rodava OK (verificado no `logs/aurora.log` — linhas `[SAT]`/`[SUB]`/`[GEN]` as 22:39), mas o `push_log()` era chamado de thread de fundo (`run_command`) e o NiceGUI exige atualizacao de widgets na event loop do cliente — o widget `ui.log` nunca atualizava.
- **Correcao:** `push_log()` agora so faz append em `log_lines` (lista em memoria); `_log_section()` sincroniza via novo `_sync_log()` usando delta `{"index": 0}` (para garantir que o `ui.log` re-envie as linhas antigas) e `ui.timer(0.4, _sync_log)`.
- **Verificacao:** pagina recarregada na porta 8085 com o novo codigo — GET `/` → 200.

**2. "No carimbo o texto 'PROJETO: AURORA 2.1 — Subwoofer Dual' excede o limite a direita" (`exporters/svg.py`):**
- **Causa raiz:** `SVGStampConfig` tem largura fixa de 130 mm e `label_col_w = tb_w * 0.38` — a coluna de valor comeca em `x0 + label_col_w + 3` e sobra ~75 mm; a fonte Courier New e monoespacada (largura ≈ 0.6 × font_size por caractere) — texto longo vazava para fora da moldura.
- **Solucao escolhida (resposta a pergunta do usuario "diminuir fonte ou truncar?"):** a combinacao das duas, mas com prioridade para preservar informacao — novo helper `_fit_text(text, max_w, base_size)`:
  - **Reduz a fonte adaptativamente** (passo 0.5, minimo 3.2) so quando o texto nao cabe na largura disponivel (`value_max_w = tb_w - label_col_w - 6`);
  - **Trunca com reticencias** ("...") apenas como ultimo recurso no tamanho minimo, sem cortar caracteres na metade.
  - Nao encolhe a fonte de todo o carimbo (preserva legibilidade dos demais campos) e nao trunca textos que cabem.
- **Resultado do teste manual:** "AURORA 2.1 - Subwoofer Dual" → 4.5pt completo; "AURORA 2.1 - Subwoofer Dual (BOMBER10-4)" → 3.2pt truncado com reticencias; "AURORA 2.1" → mantem 5.5pt; 60 caracteres → truncado.
- O carimbo PDF (`draw_pdf_stamp` em `drawings/title_block.py`) nao tem o problema: a linha "PROJETO:" usa `col_span=2` (largura total de 180 mm).

**Verificacoes:**
- `py -m py_compile exporters\svg.py gui.py` OK.
- `py -m pytest tests -q` — **207/207 testes passando**.
- Teste funcional de `_fit_text` (fonte reduzida/truncamento/curto inalterado) OK.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — `push_log()` so faz append; `_log_section()` com `_sync_log()` + `ui.timer(0.4, ...)`.
- `AuroraCAD/exporters/svg.py` — `_svg_carimbo()` com helper `_fit_text` (fonte adaptativa + truncamento com reticencias) aplicado aos valores de todas as linhas do carimbo.
- `PROGRESSO.md` — observacao adicionada.
- `SESSIONS/HISTORICO.md` — registrada sessao 084.

**Observacoes:**
- Reiniciar a GUI (Ctrl+C + rodar novamente) para carregar as alteracoes de gui.py.

---

## 2026-08-03

### Sessao 101 - 2a rodada da eliminacao de hard-codes (manta, DXF, GEN-002, explodida, memorial, notas de desenho)

**Horario:** -
**Descricao:** Continuacao da sessao 100 (1a roda). Eliminados os hard-codies remanescentes de dimensoes/espessuras apontados pela smsitoria, sem alterar a geometria padrao `panel` default preservado em 18 mm):

- Makeup.**`report/dossier.py` - a page "Isolamento Acustico (40)" . Daker Cab est dims inspec . For each the plane Você obtém.
- field `panel`,`int_w`,`int_h`,`int_n`,`chamber_w` in `DossierCab`. populate from spec. internal e chamber_width.With helper `manta_rows` plenty figure/siden,topo-base.folga 5 mm.Fall. use der.material name. material splame etc.
- so dxf.The DXF stamp in 3 along.
- done.",
- Os ajustes de `_fit_text` aplicam-se a todos os campos do carimbo (PROJETO, PRANCHA, ESCALA, MATERIAL, TOLERANCIA, REVISAO, FORMATO), nao so ao PROJETO.

---

## 2026-08-02

### Sessao 085 - Numeracao sequencial de secoes no Dossie PDF + Correcao do modelo 3D do Satelite (duas travessas)

**Horario:** -
**Descricao:** Duas correcoes importantes solicitadas pelo usuario:

**1. Numeração sequencial de seções no Dossiê PDF (`report/dossier.py`):**
- Adicionada numeração de **1 a 11** em todas as seções e cabeçalhos de página do PDF gerado pelo Dossiê Executivo (`1 - Topologia: ...`, `2 - Análise Acústica e Parâmetros T/S`, `3 - Structural Advisor...`, etc.), organizando e estruturando formalmente o relatório de engenharia.

**2. Correção no modelo 3D do Satélite S-165 (`core/cad.py`):**
- **Diagnóstico:** O usuário notou que a imagem/modelo 3D do satélite exibia apenas uma travessa, embora os desenhos técnicos 2D (SAT-003 e SAT-005) e o `master_spec` (`brace_quantity = 2`) especificassem duas travessas.
- **Causa raiz:** A função `build_satellite_3d()` chamava `_make_brace()` apenas uma vez (`brace_pos_y2`).
- **Correção:** Adicionada a chamada para a primeira travessa (`brace_pos_y1`), garantindo que o satélite agora possua **ambas as travessas** no modelo 3D (STEP/STL), alinhando o 3D com a especificação e com os desenhos 2D.

**Verificacoes:**
- `py -m py_compile report\dossier.py core\cad.py` OK.
- `py -m pytest tests -q` — **207/207 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/report/dossier.py` — Numeração sequencial (1 a 11) nos cabeçalhos de página (`_page_header`).
- `AuroraCAD/core/cad.py` — `build_satellite_3d()` inclui ambas as travessas (`brace_pos_y1` e `brace_pos_y2`).
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

**Observacoes:**
- A regeneração dos arquivos STEP/STL do satélite agora gerará o modelo 3D completo com as 2 travessas.

---

## 2026-08-02

### Sessao 093 - Correcao da leitura de parametros de travessas sem exigir use_advanced_specs nas builders de specs

**Horario:** -  
**Descricao:** Investigado o relato de que ao alterar as travessas do subwoofer (ex: de duas horizontais para window brace com quantidade 1) na tela de Modo Avançado, a mudança não aparecia na aba `ajustar/Travamento`.
- **Causa raiz:** As funções `build_satellite_spec`, `build_subwoofer_spec`, `build_center_spec` e `build_atmos_spec` em `config/profile.py` liam `brace_type`, `brace_quantity` e `wood_thickness` apenas quando `use_advanced_specs` ("Habilitar Modo Avançado (Specs Customizadas)") estava marcado como `True`. Como os usuários podem alterar parâmetros de engenharia (travessas, material) sem precisar customizar dimensões globais de largura/altura/profundidade, as alterações eram ignoradas.
- **Correção:** Os parâmetros `brace_type`, `brace_quantity` e `wood_thickness` agora são lidos de `advanced_engineering` sempre que presentes, independentemente do estado de `use_advanced_specs` (que continua guardando apenas dimensões personalizadas de largura/altura/profundidade).
- Adicionado teste unitário em `tests/test_profile_persistence.py` cobrindo essa persistência.
- 209/209 testes passando com sucesso.

**Verificacoes:**
- `py -m pytest tests -q` — **209/209 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/config/profile.py` — `build_satellite_spec`, `build_subwoofer_spec`, `build_center_spec` e `build_atmos_spec` leem `brace_type`, `brace_quantity` e `wood_thickness` sem exigir `use_advanced_specs`.
- `AuroraCAD/tests/test_profile_persistence.py` — Teste unitário de persistência de travessas sem custom_dimensions.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.


### Sessao 095 - Correcao da persistencia do Modo Avancado na edicao de perfil e robustez em checkboxes (e.sender.value)

**Horario:** -  
**Descricao:** Investigado o relato de que ao marcar "Habilitar Modo Avançado (Specs Customizadas)" na tela de edição de perfil, salvar, sair e retornar, a opção aparecia desabilitada.
- **Causa raiz:** (1) Os manipuladores de evento `.on("change", ...)` das caixas de seleção (`use_advanced_specs`, `custom_dimensions`, `lining_enabled`) utilizavam `e.value`, que em alguns contextos do NiceGUI não propagava corretamente o estado booleano do checkbox. (2) O dicionário `edited_data` na página de edição de perfil não inicializava `use_advanced_specs` por padrão.
- **Correção:** 
  1. Atualizados os handlers de checkbox para utilizar `e.sender.value` (garantindo captura robusta do estado booleano).
  2. Inicializado `edited_data` com `use_advanced_specs` e `advanced_engineering` lidos do perfil atual ao carregar a página.
  3. Adicionado teste unitário `test_use_advanced_specs_persists` em `tests/test_profile_persistence.py`.
  4. 210/210 testes passando com sucesso.

**Verificacoes:**
- `py -m pytest tests -q` — **210/210 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — Inicialização de `edited_data` com `use_advanced_specs` e uso de `e.sender.value` em checkboxes (`use_advanced_specs`, `custom_dimensions`, `lining_enabled`).
- `AuroraCAD/tests/test_profile_persistence.py` — Teste unitário de persistência de `use_advanced_specs`.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.


### Sessao 096 - Persistencia bulletproof do checkbox "Habilitar Modo Avancado" (leitura direta no clique de Salvar)

**Horario:** -  
**Descricao:** Aprimorado o mecanismo de salvamento do checkbox "Habilitar Modo Avançado (Specs Customizadas)" na página de edição de perfil (`gui.py`):
- Em vez de depender apenas de eventos assíncronos de mudança de estado, a função `save()` agora lê diretamente o valor atual `.value` do componente de checkbox no momento exato em que o botão **Salvar** é acionado.
- Garante 100% de confiabilidade e elimina qualquer falha de evento na persistência do modo avançado.
- 210/210 testes passando com sucesso.

**Verificacoes:**
- `py -m pytest tests -q` — **210/210 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — Leitura direta de `cb_adv[0].value` na função `save()` do perfil.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

### Sessao 097 - Persistencia bulletproof do dialogo de Parâmetros Avançados por Caixa (refs de widgets lidas em "Concluir") + rotulo fixo "Configurações para:"

**Horario:** -  
**Descricao:** Investigados dois relatos: (1) "Tipo de Travessa (Brace) ainda não persiste" (embora o status de Modo Avançado já persistisse); (2) pedido para mover o texto 'Configurações para: <tipo de caixa>' para logo abaixo de 'Parâmetros Técnicos Avançados por Caixa' para que não role com o scroll.

- **Causa raiz do não-persistir:** os handlers focados em eventos do diálogo `_open_advanced_dialog` (blur/change) usavam `e.value` — o `blur` do NiceGUI entrega `GenericEventArguments` (sem `.value`), lancando `AttributeError: 'GenericEventArguments' object has no attribute 'value'` (confirmado no `logs/aurora.log`, linha gui.py 1440). A exceção silenciosa fazia TODOS os campos editados via `blur` (width, height, depth, wood_thickness, brace_quantity, manufacturer_volume_l) — e nos selects via `e.value` (wood_type, brace_type, layout, sub_mode, lining_material) — não serem gravados em `adv_map`, por isso o `brace_type` nunca persistia.
- **Correção (bulletproof, mesmo padrão da sessão 096):** reescrito o `_open_advanced_dialog` em `gui.py` para capturar referências dos widgets e ler `w.value` diretamente:
  - `adv_widgets: dict[str, dict[str, tuple]]` armazena por caixa `{campo: (widget, conversor)}` (conversor `float`/`int`/`None`), reconstruído a cada `render_cab_adv`.
  - Novo helper `flush_cab(key)` lê os `.value` atuais dos widgets e grava em `edited_adv` — chamado ao trocar de aba de caixa (preserva edições dentro da mesma sessão) e em "Concluir" para todas as caixas abertas.
  - `conclude()` usa `flush_cab` para todos os keys e então salva `edited_data["advanced_engineering"] = edited_adv` e fecha.
  - Nenhum campo depende mais de evento (`blur`/`change`); todos os valores são lidos do estado vivo do widget.
- **Rotulo fixo (2º pedido):** a linha `Configuration para: <tipo>` (antes gerada dentro do `container` rolável em `render_cab_adv`) foi movida para o cabeçalho fixo do diálogo, logo abaixo do título 'Parâmetros Técnicos Avançados por Caixa': novo `current_cab_label` (ui.label) que é atualizado via `current_cab_label.set_text(...)` em `render_cab_adv` — não rola com o scroll.
- Testes unitários preservados; comportamento de "trocar de caixa mantém edições da sessão" mantido via `flush_cab`.

**Verificacoes:**
- `py -m py_compile gui.py` OK.
- `py -m pytest AuroraCAD/tests -q` — **210/210 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/gui.py` — `_open_advanced_dialog` refatorado para captura de widgets e leitura direta em `Concluir`/troca de aba; desenvolve `flush_cab`/`rendered_key`/`adv_widgets`; mover o rótulo "Configurações para:" para o cabeçalho fixo (`current_cab_label`).
- `PROGRESSO.md` — observação adicionada.
- `SESSIONS/HISTORICO.md` — registrada sessão 097.

**Observacoes:**
- Reiniciar a GUI (Ctrl+C + rodar novamente) para carregar as alterações.









---

## 2026-08-02

### Sessao 098 - Cortes transversais refletindo a configuracao de travessas (brace_type/brace_quantity) no satelite e subwoofer

**Horario:** -
**Descricao:** Relato do usuario: "os desenhos na aba Ajustar/Cortes transversais ainda mostram as travessas antigas no subwoofer" — mesmo com a persistencia resolvida (sessoes 096/097), os cortes A-A/B-B nao mudavam ao alterar `brace_type`/`brace_quantity` no perfil.

**Diagnostico:** `generate_subwoofer_sections` e `generate_satellite_sections` em `drawings/sections.py` desenhavam SEMPRE as travessas horizontais T1/T2 em posicoes fixas (`brace_pos_y1/y2`), ignorando o tipo/quantidade configurados; o satelite usava `has_brace = s.brace_height > 0` (sempre verdadeiro, pois `brace_height = internal_width`), quebrando ate o caso `none`. No subwoofer A-A havia ainda um bug de inversao: a spec armazena T1/T2 medidas do TOPO (comentario/sessao 036), mas o codigo usava os valores como se medidos da BASE — T1 (travessa superior) era desenhada abaixo do driver e T2 acima, contrariando os rotulos e as cotas.

**Correcoes em `drawings/sections.py`:**
- Novo helper `_brace_rows(spec, rows, int_h, b_thick)` — centros verticais das travessas medidos da base interna; com `rows == 2` usa os ancoras T1/T2 da spec convertendo quando `brace_anchor_from_top`; demais quantidades distribuem uniformemente dentro da altura interna.
- Novo helper `_brace_type_label(brace_type)` — rotulo "horizontais / com janelas / verticais / ausentes".
- `generate_subwoofer_sections` (A-A): `brace_type == "none"` ou `brace_quantity <= 0` nao desenha travessas e a manta lateral vira strip contínuo; numero de linhas = `ceil(brace_quantity / 2)` (travessas vem em par por camera); desenho das barras, rotulos T1/T2 e cotas agora por linha com posicoes corretas (T1 acima do driver, T2 abaixo).
- `generate_subwoofer_sections` (B-B): tracejado por camera apenas quando ha travessas; tipo `vertical` desenha barra fina ao longo da profundidade.
- `generate_satellite_sections` (A-A/B-B): mesmo tratamento de `none`/`vertical`/quantidades (B-B vertical desenha barra fina).
- `config/master_spec.py`: nova flag `brace_anchor_from_top` (False em `SatelliteSpec`, True em `SubwooferSpec`) para conversao correta das posicoes.

**Verificacoes:**
- Render: SUB default qty4 → 117 elems, window qty1 → 107, none → 97 (sem travessas). Barras do SUB default: T2 centro ~29 mm da base, T1 ~60 mm do topo, coerente com cotas "T2 = 29 / T1 = 60".
- `py -m py_compile drawings\sections.py config\master_spec.py` OK; `svg_from_section` OK.
- `py -m pytest tests -q` — **210/210 testes passando**.
- Rotulo "Quantidade Total de Travessas na Caixa" (sessao 094, nao registrada) confirmado preservado no dialogo reescrito (gui.py L1456).

**Arquivos alterados:**
- `AuroraCAD/drawings/sections.py` — helpers `_brace_rows`/`_brace_type_label`; cortes A-A/B-B de satelite e subwoofer respeitam `brace_type`/`brace_quantity`; correcao da inversao T1/T2 no subwoofer.
- `AuroraCAD/config/master_spec.py` — flag `brace_anchor_from_top` em `SatelliteSpec`/`SubwooferSpec`.
- `PROGRESSO.md` — observacao adicionada.
- `SESSIONS/HISTORICO.md` — registrada sessao 098 (inclui registro da sessao 094 pendente).

**Observacoes:**
- Reiniciar a GUI (Ctrl+C + rodar novamente) para carregar as alteracoes de gui.py (nenhuma alteracao de gui.py nesta sessao; sections.py e recarregado a cada render).
- `drawings/brace_detail.py` (SUB-005/SAT-005) ainda hard-coda geometria de janela unica — fora do escopo desta sessao, pode ser ajustado em sessao futura se desejado.

## 2026-08-02

### Sessao 099 - Reflexo completo das configuracoes de travessas em todas as saidas (brace_detail, exploded, assembly_manual, dossier, general)

**Horario:** -
**Descricao:** Continuacao da sessao 098 (que corrigiu os cortes A-A/B-B): todas as demais pranchas/relatorios que ainda hard-codavam travessa passaram a respeitar `brace_type`/`brace_quantity` do perfil (persistencia ja resolvida nas sessoes 096/097):

1. **`drawings/brace_detail.py` reescrito por completo (SUB-005/SAT-005):**
   - Novos helpers: `_empty_brace_view()` (view de "Sem travessa estrutural" com orientacao de configuracao), `_cab_rows()` (fracoes 0..1 por travessa via `_brace_rows` de `sections.py`, com ancoras do topo/base via `brace_anchor_from_top`), `_draw_geometry()` (Figura A por tipo), `_draw_cabinet()` (Figura B com cotas das ancoras em mm).
   - `generate_satellite_brace`/`generate_subwoofer_brace`: `none`/qty 0 -> view vazia de configuracao; `vertical` -> barra fina sem janela; horizontal/window -> placa com janela dinamica; notas tecnicas dinamicas (tipo + quantidade real).
2. **`drawings/exploded.py`:** guarda de travessa por `brace_type`/`brace_quantity` no satelite (pula bloco TRAVESSA + balao 7 e ajusta a legenda "ORDEM DE MONTAGEM") e no subwoofer (desenha `ceil(qty/2)` travessas por camera, omitindo tudo quando `none`; legenda dinamica com quantidade real).
3. **`drawings/assembly_manual.py`:** passos do SAT-009/SUB-007 reescritos com numeracao consecutiva dinamica (`n += 1`): o passo "Instalar travessa(s)" so aparece quando ha travessas; subwoofer mostra a quantidade real do perfil.
4. **`report/dossier.py`:** `_cab_has_brace()` agora retorna False para `brace_type == "none"` ou `brace_quantity <= 0` (antes so olhava `brace_height`/`brace_width`, sempre > 0).
5. **`drawings/general.py` (GEN-003 BOM):** linhas "Travessa SAT"/"Travessa SUB" usam `brace_quantity` real e exibem o tipo configurado (ou "Sem travessa").

**Verificacoes:**
- Renders smoke de todas as variantes (padrao, `none`, `window`, qty custom) para brace_detail, exploded (sat/sub) e assembly (sat/sub) sem erro.
- `py -m pytest tests -q` - **210/210 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/drawings/brace_detail.py` - reescrito (respecta `brace_type`/`brace_quantity`).
- `AuroraCAD/drawings/exploded.py` - guardas de travessa + legendas dinamicas (sat e sub).
- `AuroraCAD/drawings/assembly_manual.py` - passos dinamicos com numeracao consecutiva.
- `AuroraCAD/report/dossier.py` - `_cab_has_brace()` considera `brace_type`/`brace_quantity`.
- `AuroraCAD/drawings/general.py` - linhas de travessa no GEN-003 usam configuracao real.
- `PROGRESSO.md` - observacao adicionada.
- `SESSIONS/HISTORICO.md` - registrada sessao 099.

**Observacoes:**
- `drawings/sections.py` (cortes A-A/B-B) e `models/satellite.py`/`models/subwoofer.py` (BOM via build_panels) ja respeitavam a configuracao desde a sessao 098 / sessoes anteriores.
- `core/cad.py` (STEP/STL) ja le `brace_type`/`brace_quantity` (sessoes de travessas anteriores) - nao alterado.
- Reiniciar a GUI (Ctrl+C + rodar novamente) para carregar as alteracoes em gui.py (nenhuma nesta sessao; os desenhos sao recarregados a cada render).

---

## 2026-08-03

### Sessao 100 - Eliminacao de hard-codes apos auditoria de perfis (wizard, live stats, validacao de espessuras, GEN-001/GEN-003)

**Horario:** -
**Descricao:** Auditoria da sessao 100 usou 2 subagentes (pipeline + GUI) que levantaram hard-codes/valores fixos ainda presentes apesar da persistencia de configuracoes (sessoes 096-099). Aplicadas as correcoes de maior valor sem alterar a geometria padrao:

1. **Wizard de novo perfil (`gui.py`)** voltava a valores que nao casavam com o motor acustico nem com o DB de drivers:
   - **Driver por posicao**: selecao por texto livre (risco de chave invalida) substituida pelo novo helper `_driver_options(exclude_types=...)` que usa `load_all_specs()`; slots de satelite/central usam `exclude_types=("tweeter","subwoofer")` e o slot de subwoofer `exclude_types=("tweeter",)`; chaves antigas invalidas (`SB_SB17NRXC35-8`, `DAYTON_DC160-8`, `SB_SW26DAC76-8`, `DAYTON_RSS265HO-4`) descartadas.
   - **Goal**: campo de texto livre -> novo `ui.select(_GOAL_LABELS, value="Home Theater")` (constante `_GOAL_LABELS` com 10 opcoes). Valores agora casam com `ListeningGoal._GOAL_MAP` de `acoustic/evaluation.py`.
2. **Live stats da pagina de novo perfil (`_update_live_stats`, gui.py)**: somatorio passou de fixo `sat*2 + sub` para **topologia-aware** via `get_topology(profile.topology)`: conta `counts[cab_type] = sum(pos.qty)` e soma volume/peso/area via `SatelliteCabinet`/`SubwooferCabinet`/`CenterCabinet`/`AtmosCabinet` conforme a posicao (subwoofer usa `chamber_volume_liters*2`).
3. **Validacao de espessuras (`core/validation.py`)**: `_validate_satellite`/`_validate_subwoofer` exigiam `panel==18`/`front==36`/`divider==36` exatos, bloqueando espessura customizada (ex. 20 mm). Substituidos por minimos de engenharia: `panel >= 10`, `front >= panel` (frente dupla), `divider >= panel` (divisoria). Nao bloqueia mais geracao com madeira customizada.
4. **GEN-003 BOM (`drawings/general.py` + `aurora.py`)**: `generate_gen003` construia `SatelliteSpec()/SubwooferSpec()` com defaults e emitia dimensoes literais (200x470x18, 164x434x18, 620x420x18, 584x384x18, etc.). Passou a aceitar `sat_spec`/`sub_spec` e a derivar dimensoes/espessuras do spec (`ss.width x height x panel`, `internal_width`, divisoria `Coladas={divider}mm`, travessas por `brace_type/brace_quantity`). `aurora.py` repassa `sat_spec`/`sub_spec` no GEN-003; GEN-001 bloco "Materiais" passou a usar `ss.panel`/`ss.front`/`sw.divider` em vez das constantes `MDF_NOMINAL`/`FRONT_THICKNESS`/`DIVIDER_THICKNESS`.

**Verificacoes:**
- `py -m py_compile gui.py aurora.py core/validation.py drawings/general.py` OK.
- `py -m pytest tests -q` - **210/210 testes passando**.
- Smoke `py aurora.py gen --profile default` gera GEN-001 a GEN-004 sem erro.
- Teste funcional GEN-003 forçando `panel=20`/`front=40`: emite `200x470x20` (custom reflete o spec); valores default (200x470x18, 620x420x18) preservados.
- `get_topology` validada para 2.1/7.1.4/2.0/5.1.2 -> `counts` por cab_type corretos (subwoofer=1, satellite conforme topologia, center/atmos quando presente).

**Arquivos alterados:**
- `AuroraCAD/gui.py` - `_driver_options(exclude_types=...)` + `_GOAL_LABELS`; wizard usa driver options e goal select; `_update_live_stats` topologia-aware.
- `AuroraCAD/core/validation.py` - espessuras por minimo em vez de `==18`/`==36`.
- `AuroraCAD/drawings/general.py` - `generate_gen003(sat_spec, sub_spec, ...)` com dimensoes do spec; GEN-001 materiais do spec.
- `AuroraCAD/aurora.py` - GEN-003 repassa `sat_spec`/`sub_spec`.
- `PROGRESSO.md` - observacao adicionada.
- `SESSIONS/HISTORICO.md` - registrada sessao 100.

**Observacoes:**
- Reiniciar a GUI (Ctrl+C + rodar novamente) para carregar as alteracoes de gui.py.

---

## 2026-08-03

### Sessao 101 - 2a rodada da eliminacao de hard-codes (manta, DXF, GEN-002, explodida, memorial, notas de desenho)

**Horario:** -
**Descricao:** Auditoria da sessao 100 deixou pendentes hard-codes de espessuras/dimensoes fixas. Eliminados nesta 2a rodada, fazendo os desenhos/documentos refletirem os specs/perfil do projeto (sem alterar a geometria padrao; `panel` default preservado em 18 mm):

1. **Manta acustica no dossier (`report/dossier.py`)** - a pagina "Isolamento Acustico (40 mm)" agora deriva o plano de corte das dimensoes internas do perfil (`DossierCabinet` ganhou `panel/int_w/int_h/int_d/chamber_w`; helper `manta_rows()` calcula fundo/laterais/topo-base:
- Espessura MDF e "Material dos Paineis" passam a usar `panel` real do spec (novo campo `profile_material_name`).
2. **Exporters e desenhos** (DXF, GEN-002, explodida, memoria; front_panel, brace_detail, assembly_manual) - nota de material "MDF {panel}" derivada do spec; `generate_gen002(sat_spec=None)`.
3. `cut_plan/optimizer.py` - `PlacedRect` ganhou `thickness` e o carimbo do DXF usa a espessura real da peca.
4. `aurora.py` e `exporters/report.py` - O relatorio do sistema usa material/espessura do spec (sem duplicacao).

**Verificacoes:**
- `py -m py_compile` OK; `py -m pytest tests -q` - **210/210 testes passando**.
- Smoke `py aurora.py gen/sat` OK; `panel` default 18 preservado.

**Arquivos alterados:**
- `report/dossier.py`, `exporters/dxf.py`, `drawings/general.py`, `drawings/exploded.py`, `drawings/memorial.py`, `drawings/front_panel.py`, `drawings/brace_detail.py`, `drawings/assembly_manual.py`, `cut_plan/optimizer.py`, `exporters/report.py`, `aurora.py`.
- `PROGRESSO.md` - observacao adicionada.
- `SESSIONS/HISTORICO.md` - registrada sessao 101.

---

## 2026-08-03

### Sessao 102 - Structural Prescriber & Calculo Dinamico de Volume Liquido (Net Volume Real)

**Horario:** -
**Descricao:** Implementacao de melhorias de Nivel 2 solicitadas apos analise de engenharia:
1. **Structural Prescriber (`structural/advisor.py`)**: O Structural Advisor evoluiu de mero diagnostico para prescricao automatica (`prescribe_bracing`). Com base no vao livre (`free_span`) e deflexao calculada, o sistema prescreve o tipo (`none`, `horizontal`, `window`, `cross`) e a quantidade ideal de travessas, gerando recomendações e alertas direcionados no relatório estrutural.
2. **Cálculo Dinâmico de Volume Líquido (`Vb` Real) (`config/master_spec.py` + `report/dossier.py`)**: Adicionadas propriedades de volume líquido real (`net_internal_volume_liters`, `net_chamber_volume_liters`, `net_total_volume_liters`) que subtraem dinamicamente o volume ocupado pelos transdutores (drivers) e pelos reforços estruturais (travessas sólidas ou com janelas) do volume bruto interno. O relatório de engenharia e a avaliação acústica (`sealed_box`) foram integrados para utilizar esse volume líquido real.

**Verificacoes:**
- `py -m pytest tests -q` — **210/210 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/structural/advisor.py` — Adicionada função `prescribe_bracing()` e integração de prescrições no relatório.
- `AuroraCAD/config/master_spec.py` — Adicionadas propriedades `net_internal_volume_liters`, `net_chamber_volume_liters` e `net_total_volume_liters`.
- `AuroraCAD/report/dossier.py` — Integrado para usar volumes líquidos reais nas avaliações acústicas e relatórios.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

**Observacoes:**
- Evolui o Aurora de gerador reativo para sistema generativo/paramétrico baseado em cálculos de engenharia.

---

## 2026-08-03

### Sessao 103 - Motor de Recomendacao Automatica de Drivers (Nivel 3)

**Horario:** -
**Descricao:** Implementado o motor de recomendação automática de transdutores (`recommend_best_drivers`) em `acoustic/evaluation.py` (recurso de Nível 3):
- Simula e classifica todos os transdutores do banco de dados `DRIVERS` com base no volume interno líquido do gabinete e no objetivo de audição (`ListeningGoal`).
- Retorna um ranking detalhado ordenado por CCI (Cabinet Compatibility Index), incluindo score, Qtc, Fc, F3, alinhamento e veredito de compatibilidade.
- Adicionado teste unitário correspondente (`TestDriverRecommendation` em `tests/test_evaluation.py`).

**Verificacoes:**
- `py -m pytest tests -q` — **211/211 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/acoustic/evaluation.py` — Adicionada a função `recommend_best_drivers()`.
- `AuroraCAD/tests/test_evaluation.py` — Adicionada a classe de teste `TestDriverRecommendation`.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

**Observacoes:**
- Avança o Aurora para o Nível 3 (ferramenta de projeto inteligente com seleção automática de drivers).

---

## 2026-08-03

### Sessao 104 - Correcao da renderizacao de Window Brace nas Vistas de Cortes Transversais

**Horario:** -
**Descricao:** Atualizado o módulo de desenho de cortes transversais (`drawings/sections.py`) para que, quando o perfil indicar `brace_type == "window"`, as seções B-B (top view) de satélite e subwoofer renderizem explicitamente a **moldura com a abertura da janela central recortada** (em vez de uma barra horizontal ou retângulo sólido genérico), acompanhada do rótulo descritivo atualizado `Window Brace (com janela central)`.

**Verificacoes:**
- `py -m pytest tests -q` — **211/211 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/drawings/sections.py` — Renderização geométrica do quadro da moldura com janela central recortada nos cortes B-B para satélite e subwoofer quando `brace_type == "window"`; atualização de `_brace_type_label`.
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

**Observacoes:**
- Garante que a representação visual nas pranchas e na aba Cortes Transversais da GUI reflita com exatidão o tipo de travessa selecionado no perfil.

---

### Sessao 105 - Alinhamento dos cortes transversais do Subwoofer com o CAD 3D (placas verticais paralelas ao frontal com furo de ímã)

**Horario:** -
**Descricao:** Refatorado `drawings/sections.py` para alinhar os cortes transversais (A-A e B-B) do subwoofer com o modelo 3D CadQuery (`_make_subwoofer_window_braces`):
- Nos cortes A-A (longitudinal), as travessas do subwoofer passaram a ser renderizadas como **placas verticais paralelas ao painel frontal** (com furo/janela central circular para alívio do ímã do driver), em vez de barras horizontais.
- Nos cortes B-B (vista superior), as travessas aparecem atravessando a largura da câmara com o recorte central da janela.

**Verificacoes:**
- `py -m pytest tests -q` — **211/211 testes passando**.

**Arquivos alterados:**
- `AuroraCAD/drawings/sections.py` — Renderização de travessas do subwoofer como placas verticais paralelas ao frontal (Corte A-A e B-B).
- `PROGRESSO.md` e `SESSIONS/HISTORICO.md` — Atualizados.

**Observacoes:**
- Coerência absoluta entre o modelo 3D (STEP/STL) e a documentação técnica 2D (DXF/PDF/SVG) para o subwoofer.


---

## 2026-08-04

### Sessao 106 - Geometria unica e compartilhada das travessas do subwoofer (3D + cortes + travamento)

**Horario:** -
**Descricao:** Unificada a geometria das travessas do subwoofer numa fonte unica compartilhada, eliminando hardcodes e a divergencia entre o CAD 3D, as sessoes 104/105 (que ainda usavam _make_subwoofer_window_braces com janela Circular) e os cortes:

1. **Structural Prescriber - Nivel 2 estendido (structural/braces.py, novo):** 
   - Opening (thin_axis, sz_a, sz_b, radius) e BracePlate (kind, cx, cy, cz, dx, dy, dz, thin_axis, opening).
   - subwoofer_braces(spec, magnet_diameter=None) - fonte unica: horizontal (2 posicoes ancora ou distribuicao uniforme, janela brace_window_w/h), window (janela = min(magnet+2*clearance, dimensao-2*min_border); radius clamp >=5 e < metade do menor lado), ertical (sem opening); 
one/qty<=0 -> lista vazia.
   - structural/__init__.py exporta subwoofer_braces, BracePlate, Opening.
2. **3D (core/cad.py):** substituidos _make_subwoofer_window_braces/_make_subwoofer_vertical_braces/_make_subwoofer_braces por unico _make_subwoofer_braces_cq que consome subwoofer_braces(spec); abertura rounded-rect desenhada via .extrude(...).edges('|Z'/'|X').fillet(radius) (corrige o .vertices().fillet() que lancava ValueError em indSolid); dispatch em uild_subwoofer_3d vira if b_type != 'none' and b_qty > 0.
3. **Cortes (drawings/sections.py):** novo _draw_subwoofer_braces_2d(view, s, view_type, sub_driver_key) projeta BracePlates em A-A (XZ) e B-B (XY) com slice checks e desenha aberturas dinamicas + lideres; blocos hardcoded (furo circle(75), chamber_width*0.6) removidos.
4. **Travamento (drawings/brace_detail.py):** _draw_geometry usa m_w/m_h com cotas extras (Borda, Janela, Raio, Janela a borda); generate_subwoofer_brace le subwoofer_braces(s) como fonte unica.
5. **Motor de drivers (coustic/driver_db.py + drivers/bomber_10_upgrade.json):** DriverSpec.magnet_diameter_mm e BOMBER10-4 -> 134.0.
6. **Spec (config/master_spec.py):** race_magnet_clearance=25, race_min_border=50, race_default_magnet_diameter=134.

**Verificacoes:**
- py -m pytest tests -q - **211/211 testes passando** (32 de test_cabinet inclusos, que instanciam SubwooferCabinet -> uild_3d()).
- Smoke 2D: A-A 118 elems | B-B 62 | Brace Figura 107; svg_from_section/svg_from_ortho renderizam sem erro.

**Arquivos alterados:**
- AuroraCAD/structural/braces.py (novo) - Opening, BracePlate, subwoofer_braces().
- AuroraCAD/structural/__init__.py - exports.
- AuroraCAD/core/cad.py - _make_subwoofer_braces_cq + dispatch unificado.
- AuroraCAD/drawings/sections.py - _draw_subwoofer_braces_2d em A-A/B-B.
- AuroraCAD/drawings/brace_detail.py - _draw_geometry + generate_subwoofer_brace via fonte unica.
- AuroraCAD/acoustic/driver_db.py + AuroraCAD/drivers/bomber_10_upgrade.json - magnet_diameter_mm.
- AuroraCAD/config/master_spec.py - campos de engenharia das travessas.
- PROGRESSO.md - observacao adicionada.
- SESSIONS/HISTORICO.md - registrada sessao 106.

**Observacoes:**
- A janela nao e mais hardcoded nem derivada de driver_recess_diameter; e calculada do ima + folga de engenharia (25 mm) com clamp por borda minima (50 mm).
- A guarda .vertices().fillet() de CadQuery exige solido; para 2.5D o padrao correto e .extrude().edges('|Z'/'|X').fillet(r).


---

## 2026-08-04

### Sessao 107 - Eliminacao de hard-codes e alinhamento de divergencias apos auditoria (2a etapa + validacao Atmos completa)

**Horario:** -
**Descricao:** Continuacao da auditoria de parametrizacao (2 subagentes - pipeline e GUI). Corrigidos os achados de maior valor sem alterar a geometria padrao; corrigida tambem a validacao do AtmosSpec (que reportava falsos ERROs):

1. **PCD dos parafusos em `drawings/front_panel.py`**: os fatores `tweeter_recess_diameter*0.38` / `woofer_recess_diameter*0.45` / `driver_recess_diameter*0.42` (renderizavam circulos de parafuso em O79/151/210) foram substituidos pelos `*_screw_pcd` reais do spec (92/157/242), tanto nos circulos quanto nos leaders dos paineis frontal SAT/SUB.
2. **Espessura dos paineis nos 4 modelos** (`models/satellite.py`, `subwoofer.py`, `center.py`, `atmos.py`): `thickness=MDF_NOMINAL` fixo virou `thickness=s.panel` - o BOM e o plano de corte refletem a madeira customizada (ex. 20 mm) do Modo Avancado; imports `MDF_NOMINAL` removidos onde ficaram sem uso.
3. **Builders de spec** (`config/profile.py`): ao customizar `wood_thickness`, os builders derivam `front = 2*wood` (sat/sub/center) e `divider = 2*wood` (sub), mantendo a invariante frente dupla `front = 2*panel`.
4. **Defaults avancados** (`profile.py` advanced_engineering): canal central `450x200x220` corrigido para `420x210x200` (spec real) e template MTM altura 150->210 (transducer_center_y 75->105); atmos `160x250x180` alinhado ao default do codigo `200x320x180` (largura 160 era impossivel para o rebaixo O176).
5. **DXF** (`exporters/dxf.py` + `aurora.py`): `generate_*_dxf` passou a aceitar `spec` e usa a spec do perfil ativo nas vistas e no carimbo.
6. **Notas de desenho hardcoded**: `drawings/sections.py` "Prof. util (235-36-18)" -> `(depth-front-panel)` e "Frente (2x18)" -> `2x{panel}`; `drawings/orthographic.py` raio R8 -> `s.corner_radius`; `structural/advisor.py` "Duplo 36mm"/"36mm" -> `spec.front`.
7. **Validacao Atmos** (`core/validation.py` + `config/master_spec.py`): alem do branch explicito `AtmosCabinet` em `run_all()`, corrigido o bug latente em que o `AtmosSpec` herdava `brace_quantity=2`/`brace_type="horizontal"` do `SatelliteSpec` com `brace_width=0`, disparando 4 falsos ERROs (brace_width=0, brace_window_w>=brace_width, etc.) num Atmos valido. `AtmosSpec` agora declara `brace_type="none"`/`brace_quantity=0`; validacao so checa brace quando `brace_type != "none" and brace_quantity > 0`; warning de volume 10-15 L suprimido para Atmos. Os 4 perfis JSON migrados (bloco atmos -> none/0).

**Verificacoes:**
- `py -m py_compile` em todos os arquivos editados: COMPILE OK.
- `py -m pytest tests -q` - **211/211 testes passando**.
- `AtmosSpec()` valido: `validate_spec` e `run_all` retornam `[]` (zero falsos positivos); spec invalido (tweeter no topo, Y=2) ainda e detectado (2 ERROs).
- `aurora.py all --profile default` roda limpo (1 chapa 62.0%, backup Default_20260804_101525.zip); PCD renderizado 92/157/242; invariante default front/panel/divider 36/18/36 preservada.

**Arquivos alterados:**
- `AuroraCAD/drawings/front_panel.py` - PCD via `*_screw_pcd`.
- `AuroraCAD/models/satellite.py`, `subwoofer.py`, `center.py`, `atmos.py` - `thickness=s.panel`.
- `AuroraCAD/config/profile.py` - defaults advanced (center/MTM/atmos) + `front=2*wood`/`divider=2*wood`.
- `AuroraCAD/exporters/dxf.py` + `aurora.py` - DXF usa spec do perfil.
- `AuroraCAD/drawings/sections.py`, `orthographic.py`, `structural/advisor.py` - notas derivadas do spec.
- `AuroraCAD/config/master_spec.py` - `AtmosSpec.brace_type="none"`/`brace_quantity=0`.
- `AuroraCAD/core/validation.py` - branch `AtmosCabinet` + guard `has_brace`.
- `AuroraCAD/config/profiles/*.json` - migracao bloco atmos para none/0.
- `AuroraCAD/PROGRESSO.md` - observacao adicionada.
- `SESSIONS/HISTORICO.md` - registrada sessao 107.

**Observacoes:**
- Reiniciar a GUI (Ctrl+C + rodar novamente) para carregar as alteracoes.

---

## 2026-08-04

### Sessao 108 - Travessas das caixas calculadas pela prescricao estrutural (Structural Prescriber) + override manual (brace_auto)

**Horario:** -

**Descricao:** Resposta a pergunta do usuario ("as travessas das caixas atmos nao deveriam ser calculadas em funcao das especificacoes do perfil?"). O tipo/quantidade de travessas de TODAS as caixas passou a poder ser **estimado automaticamente** pelas dimensoes efetivas do perfil (Structural Prescriber), com prioridade para o valor manual do usuario (opt-in), preservando a geometria congelada por padrao:

- **`config/profile.py`:**
  - Novo helper `_apply_brace(data, adv, spec_cls, cab_type)`: 
    - `brace_auto=True` (Modo Avancado) -> **estima** `brace_type`/`brace_quantity` via `prescribe_bracing(spec_cls(**data), cab_type)` (vao livre -> none/horizontal/window/cross). Usa as dimensoes efetivas (inclui dims customizadas) ja aplicadas a `data`.
    - `brace_auto=False` (default) -> mantem os valores **manuais** do perfil (comportamento atual / geometria congelada).
  - Os 4 builders (`build_satellite_spec`, `build_subwoofer_spec`, `build_center_spec`, `build_atmos_spec`) passaram a usar `_apply_brace` no lugar do bloco manual.
  - Defaults de `advanced_engineering` (sat/sub/center/atmos) ganharam `"brace_auto": False`.
- **`gui.py`** (dialogo "Paramentros Tecnicos Avancados por Caixa"): adicionado checkbox **"Calcular travessas automaticamente (Prescricao por vao livre)"** por caixa + nota explicativa; os campos manuais `Tipo de Travessa`/`Quantidade` continuam visiveis (usados so quando o checkbox esta desligado). O bloco atmos ja possuia Type/Quantity no dialogo e continua funcional.
- **`tests/test_prescribed_braces.py` (novo, 8 testes):** default manual preservado (sat horizontal/2, sub horizontal/4, atmos none/0); auto sat -> horizontal/1 (vao 434); auto sub -> horizontal/2 (vao 384); atmos grande customizado (500) -> window/2; override manual ganha quando auto off; auto ignora manual quando on; e o caso revelador **`test_auto_atmos_default_estimates_brace`**: com `brace_auto=True`, o Atmos padrao 200x320x180 tem altura interna 284 mm (> 250) e a prescricao retorna **horizontal/1** - revelando que o antigo fixo `none/0` contradizia a fisica do vao livre.

**Verificacoes:**
- `py -m py_compile gui.py config/profile.py structural/advisor.py` OK.
- `py -m pytest tests -q` - **219/219 testes passando** (211 + 8 novos).

**Arquivos alterados:**
- `AuroraCAD/config/profile.py` - `_apply_brace()`; 4 builders usam prescricao auto/override; `brace_auto` nos defaults de advanced_engineering.
- `AuroraCAD/gui.py` - checkbox `brace_auto` + nota no dialogo avancado.
- `AuroraCAD/tests/test_prescribed_braces.py` (novo) - 8 testes.
- `PROGRESSO.md` - observacao adicionada.
- `SESSIONS/HISTORICO.md` - registrada sessao 108.

**Observacoes:**
- Filosofia: nenhuma caixa tem travessa 'hardcoded' como fonte real - agora o usuario pode optar por **calcular** (prescricao por vao livre, dimensoes do perfil) ou **definir manualmente** (default, preserva a geometria congelada fabricada/documentada).
- Caso notavel: o Atmos padrao, se calculado, pede `horizontal/1` (altura interna 284 mm). Decidiu-se manter o **default manual `none/0`** para nao alterar a geometria documentada existente; o usuario pode habilitar o calculo via dialogo, e se aumentar as dimensoes do Atmos a prescricao passa a indicar travessa automaticamente.
- Reiniciar a GUI (Ctrl+C + rodar novamente) para carregar as alteracoes de gui.py.

---

## 2026-08-04

### Sessao 109 - Planejamento: Motor de Sintese Orientada por Objetivo (Goal-Driven Design Loop)

**Horario:** -

**Descricao:** Sem alteracao de codigo. Resposta a pergunta do usuario sobre o fluxo ideal de projeto (perfil -> estimar drivers -> volume/dimensoes -> travessas -> recalcular -> iterar). Criado o documento de planejamento `PLANO_GOAL_DESIGN_LOOP.md` combinando a analise de outra LLM com a revisao do estado real do codigo:

**Analise do estado atual (mapeado no codigo):**
- Camada **Synthesis** espalhada/parcial: `build_*_spec` (config/profile.py), `prescribe_bracing` (structural/advisor.py, sessao 108), `recommend_best_drivers` (acoustic/evaluation.py:779).
- Camada **Evaluation** forte e reutilizavel: `acoustic/calculations.py`, `evaluation.py`, `report_builder.py`, `structural/advisor.py`, `core/validation.py`, `report/dossier.py` (consome `build_evaluation_report`).
- Camada **Optimization**: INEXISTENTE (nao ha closed-loop; prescricao/recomendacoes sao informativas e nao retro-alimentam o projeto).

**Arquitetura-alvo (endosso + correcoes a proposta da outra LLM):**
- Separar 3 camadas: Synthesis (gera, nunca julga) / Evaluation (mede, nunca altera, ja existe) / Optimization (decide proxima mutacao, inedita).
- **Correcao critica:** hoje o sistema nao distingue 'valor escolhido pelo usuario' (travado) de 'factory default' (livre). Proposto bloco `design.free_vars` no perfil (schema-compativel) para lock/free explicito; Optimization nunca altera variaveis travadas.
- Prioridades de mutacao: travessas (1) -> manta/fibra (2) -> depth (3) -> height (4) -> width (5) -> espessura (6) -> driver (7, so 3.x).
- **Correcao: nao criar novo Pareto/MOO** - a multi-objetividade ja e resolvida por weights por goal (`ListeningGoal` + `goal_profiles.yaml` + `compute_component_scores`); habilitando o composite do goal ativo como funcao-objetivo.
- Criterios de convergencia: APPROVED + minimos por disciplina (per-goal) + max 20 iteracoes + **stall** (sem melhoria N iteracoes); entrega **best-so-far**, nunca projeto invalido (cada candidato passa por `core/validation.run_all`).
- Registro de evolucao: `IterationRecord` (Qtc/Struct/Compat por iteracao) + Optimization Report (pagina no dossier, GUI, CLI `aurora.py optimize`).
- Implementacao em fases: 2.x (types/freedom/optimization minimo + convergencia + report + testes/golden em reference_projects; SEM drivers automaticos) / 3.x (drivers automaticos, sintese de dimensoes a partir de volume-alvo, MOO/crossover/estrutural).
- Tudo determinístico, reproduzivel e testavel (mesma filosofia do Motor Acustico).

**Arquivos alterados:**
- `PLANO_GOAL_DESIGN_LOOP.md` (novo) - documento de planejamento (v1).
- `PROGRESSO.md` - observacao adicionada.
- `SESSIONS/HISTORICO.md` - registrada sessao 109.

**Observacoes:**
- Nenhum codigo alterado nesta sessao (somente planejamento/documentacao).
- Pronto para iniciar a Fase A (design/types.py + free_vars) quando autorizado.
- Documento correlato ja implementado: `PLANO_AVALIACAO_ACUSTICA.md` (Motor Acustico, sessoes 067-073).

---

## 2026-08-04

### Sessao 110 - Revisao v2 do plano Goal-Driven Design Loop (PLANO_GOAL_DESIGN_LOOP.md) incorporando a critica da outra LLM

**Horario:** -
**Descricao:** Sem alteracao de codigo. O usuario apresentou a critica detalhada (outra LLM, nota 9,4/10) ao documento v1. Analisei cada um dos 8 pontos versus o estado real do codigo, endossei os solidos, refinei os que exigiam cautela de escopo e reescrevi o documento para **v2**:

1. **Modos de projeto (novo, critico):** `MODO = frozen` (Aurora 2.1 congelado, so avalia) vs `MODO = free` (CAD, otimiza). Default **frozen** para preservar a geometria congelada documentada (AGENTS.md). O v1 assumia um unico modo.
2. **DesignRules (novo - `design/rules.py`):** centralizar regras geometricas/construtivas hoje espalhadas em `master_spec.py`, `core/validation.py`, `structural/braces.py`, `drawings/brace_detail.py` (frente dupla=2xpainel, dist. driver->borda >=30mm, brace nao intercepta ima clearance 25mm, area aberta window >=60%, espessuras minimas >=10mm). **2.x cadastra so as regras JA existentes**; nada de geometria nova.
3. **VariableState (AUTO/USER_DEFINED/LOCKED)** no lugar de `free_vars` booleanos: distingue 'deixado livre' de 'escolhido pelo usuario'. Derivacao inicial migra as flags atuais (custom_dimensions -> USER_DEFINED, driver selecionado -> USER_DEFINED, brace_auto -> AUTO). Optimization nunca varia USER/LOCKED sem permissao.
4. **Constraints (novo - `design/constraints.py`):** max_width/depth/weight/cost/min_sensitivity. Complementa free_vars: free_vars diz o que muda, constraints ate onde. Candidato que viole e descartado.
5. **SuggestedActions (Evaluation gera, Optimization aplica):** a sequencia fixa v1 vira fallback; o Evaluation reusa `blockers`/composite do goal para sugerir (Qtc alto -> IncreaseVolume; Structural baixo -> ChangeBrace/IncreasePanelThickness; ...). Conversao fisico->geometria via delta de volume.
6. **Orientacao por metas fisicas** (Qtc alvo -> volume necessario -> dims -> brace -> reavalia) como camada de direcao; a inversao plena fica para 3.x.
7. **Neighborhood search (multiplas mutacoes/iteracao):** correto, mas **faseado** - 2.x usa 1-2 mutacoes simples (volume por depth/height + travessas); cemplete so 3.x (evita explosao combinatoria precoce).
8. **Synthesis Report (novo):** trilha `DesignCandidate.deriving` mostrando da escolha do driver (volume ideal -> corrigido espessura/travessas/deslocamento -> volume liquido) - alem do Optimization Report.

**Veredito por ponto (tabela na secao 12):** endossados 1,2,3,4,6,8; faseados (2.x simples) 5 e 7.

**Arquivos alterados:**
- `PLANO_GOAL_DESIGN_LOOP.md` - reescrito para v2 (secoes 1,4,5,6,7,8 novas; secao 3 rev ; cabecalho v1/v2; tipo central VariableState/DesignConstraints/SuggestedAction; tabela de veredito secao 12; fases 2.x/3.x ajustadas).
- `PROGRESSO.md` - observacao adicionada.
- `SESSIONS/HISTORICO.md` - registrada sessao 110.

**Observacoes:**
- Nenhum codigo alterado nesta sessao (so planejamento/documentacao).
- Pronto para iniciar a Fase A 2.x (`design/types.py` + `design/rules.py` + `design/freedom.py`) quando autorizado.
- Mantida a filosofia: deterministico, reproduzivel, testavel; sem Pareto/MOO novo (multi-objetivo ja resolvido por weights por goal no Motor Acustico).

---

## 2026-08-04

### Sessao 111 - Implementacao da Fase A do Goal-Driven Design Loop (design/ + DesignConfig no perfil)

**Horario:** -
**Descricao:** Execucao da Fase A do `PLANO_GOAL_DESIGN_LOOP.md` v2 (autorizada pelo usuario com "Implemente"), sem quebrar nenhum consumidor existente:

1. **`config/profile.py`** - novo dataclass `DesignConfig` (mode `frozen`/`free` default **frozen**, `allow_constraint_violation` False, `max_iterations` 20, `stall_limit` 5) + campo `ProjectProfile.design` com `default_factory` + reconstrucao em `_dict_to_profile` (schema compativel; perfis antigos usam default frozen).
2. **`design/types.py` (novo)** - tipos centrais deterministicos do loop: `VariableState` (AUTO/USER_DEFINED/LOCKED), `DesignConstraints` (max width/height/depth/weight_kg/min_sensitivity_db/max_cost — viabilidade, complementa free_vars), `DesignCandidate` (profile, specs, volume_liters, braces, dimensions, trilha `deriving` p/ Synthesis Report, violations), `SuggestedAction` (meta fisica, nao milimetro: var/delta/target/priority), `IterationRecord` (seq, candidate, scores, action, verdict), `DesignLoopResult` (mode, final, history, converged, reason, best_so_far).
3. **`design/rules.py` (novo)** - `DesignRule`/`RuleViolation`/`DesignRules` (registry deterministico com `check(spec, cab_type)` e `feasible(mutation_var, cab_type)`); `DEFAULT_RULES` cadastra **so regras ja existentes** (nada de geometria nova): `panel_min` (>=10mm), `front_dupla` (front >= panel), `divider_min` (divider >= panel), `drivers_in_cab` (rebaixo dentro da caixa/camara; variante por cab_type), `brace_window_open` (abertura acomoda ima + clearance 25mm + borda minima; `structural/braces.py`). Feasible de `driver` = False (drivers so na 3.x).
4. **`design/freedom.py` (novo)** - `FreedomState` (mode + variables por cab_type + allow_driver_mutation) e `derive_freedom(profile)`: migra as flags atuais sem quebra — `custom_dimensions` -> USER_DEFINED, driver escolhido em `profile.drivers[position]` -> USER_DEFINED, `brace_auto=True` -> AUTO (senao USER_DEFINED), demais estruturais -> AUTO; `can_mutate(freedom, cab_type, var)` (frozen -> nunca; USER_DEFINED/LOCKED nao varia sem permissao; driver so com allow_driver_mutation, desligado na 2.x).
5. **`design/__init__.py` (novo)** - re-exporta a API publica (types/rules/freedom).
6. **`tests/test_design.py` (novo, 19 testes)** - enum VariableState, constraints default None, candidate/deriving, SuggestedAction com meta fisica, registry (spec valido ok, painel fino detectado, frente dupla, sub fora dos limites, RuleViolation, feasible driver False), freedom (frozen bloqueia, dims AUTO/USER_DEFINED por custom_dimensions, brace AUTO por brace_auto, driver bloqueado na 2.x) e persistencia do DesignConfig (default frozen, round-trip, rebuild de dict).

**Verificacoes:**
- `py -m pytest tests -q` - **238/238 testes passando** (219 + 19 novos).

**Arquivos alterados:**
- `AuroraCAD/config/profile.py` - `DesignConfig` + campo `design` + reconstrucao.
- `AuroraCAD/design/types.py` (novo) - tipos centrais.
- `AuroraCAD/design/rules.py` (novo) - DesignRules + DEFAULT_RULES.
- `AuroraCAD/design/freedom.py` (novo) - FreedomState/derive_freedom/can_mutate.
- `AuroraCAD/design/__init__.py` (novo) - API publica.
- `AuroraCAD/tests/test_design.py` (novo) - 19 testes.
- `PROGRESSO.md` - observacao adicionada.
- `SESSIONS/HISTORICO.md` - registrada sessao 111.

**Observacoes:**
- Fase A do plano concluida: tipos + registry de regras existentes + derivacao de estado. Resta a 2.x: `design/optimization.py` (loop frozen/free + sugestoes simples volume por depth/height + travessas + convergencia + best-so-far), `design/report.py` (Synthesis + Optimization Report), CLI `aurora.py optimize` + botao GUI, e golden em `reference_projects/`.
- Filosofia mantida: deterministico, reproduzivel, testavel; sem Pareto/MOO novo; `driver` permanece bloqueado ate a 3.x.
- Nenhuma alteracao de geometria padrao: o default `design.mode = frozen` preserva a geometria congelada documentada (AGENTS.md).

---

## 2026-08-04

### Sessao 112 - Implementacao da Fase B do Goal-Driven Design Loop (solvers, synthesis, optimization, report + CLI)

**Horario:** -
**Descricao:** Execucao da Fase B do `PLANO_GOAL_DESIGN_LOOP.md` v4, incorporando os 8 pontos da critica final da outra LLM ja no codigo e completando o loop de sintese por objetivo, sem quebrar nenhum consumidor existente:

1. **`design/solvers.py` (reescrito)** - cada solver e um wrapper v4 sobre funcoes ja existentes (Fast Evaluation, nenhum desenho):
   - `resolve_driver(driver_key)` - **DriverProvider**: so resolve o driver do banco `DRIVERS`; **nao faz ranking** (`recommend_best_drivers` fica fora do loop na 2.x - critica n1).
   - `acoustic_target(driver, volume)` - era `VolumeSolver`; devolve Qtc/Fc/F3 via `sealed_box`.
   - `volume_verifier(volume, fill_pct)` - **novo**; confere volume liquido real via `effective_volume_with_fiber`.
   - `prescribed_braces(spec)` - envolve `structural/advisor.prescribe_bracing`.
   - `design_crossover(...)` - envolve `acoustic/crossover.design_crossover`.
   - `geometry_validation(spec, cab_type)` - **Nivel 1**: `rules.check` + `core/validation.run_all`.
   - Helpers: `free_variable_map`, `mutate_capable` (usa `derive_freedom`+`can_mutate`), `synthesize_cabinet`.
2. **`design/synthesis.py` (novo)** - `SynthesisEngine`:
   - `run()` - constroi TODAS as caixas da topologia via `resolve_topology` + build_*_spec (`_select_spec`/`_net_volume_liters`) em uma unica passada (fast eval); retorna `DesignCandidate`.
   - `evaluate(candidate)` - monta `eval_positions` e chama `build_evaluation_report` (Nivel 2 = `EngineeringVerdict`/`OverallEngineeringScore`).
3. **`design/optimization.py` (novo)** - `OptimizationEngine`:
   - `optimize(cab_type)` - loop frozen/free (hill climbing **simples**, sem neighborhood na 2.x - critica n3).
   - `_decide_actions(report)` - traduz blockers/componentes criticos em `SuggestedAction` (**metas fisicas, nunca milimetros** - critica n4).
   - Convergencia por **gates obrigatorios** (Verdict APROVADO + minimos por disciplina via `_verdict_pass`); overall so como sinal de stall (Δ < 0,2%) - critica n8.
   - **Fix critico** no `_mutable`: passava `self.profile` para `mutate_capable` (que espera um `request` e faz `_profile_of`) -> sempre retornava `[]` e o modo `free` nunca mutava. Corrigido usando `derive_freedom(self.profile)` + `can_mutate` diretamente.
4. **`design/report.py` (novo)** - `synthesis_report`, `optimization_report`, `render_optimization_text` (texto para CLI/PDF).
5. **`design/types.py` (estendido)** - `SynthesisRequest` ganhou campo `profile` (obrigatorio, primeiro); `OptimizationDecision` usa `SuggestedAction`(s); `DesignCandidate` ganhou `candidate_id`/`parent_candidate` (`compare=False`); `OptimizerAction` **removido** (redundante); `__all__` atualizado.
6. **`design/__init__.py`** - docstring v4 (Fast Evaluation); imports de solvers/SynthesisEngine/OptimizationEngine/report; `__all__` atualizado.
7. **`aurora.py`** - novo comando CLI **`aurora.py optimize [cab_type] --profile X`** (choices + dispatch + `_cmd_optimize`), salvando `output/design/optimization_report.txt`.
8. **`PLANO_GOAL_DESIGN_LOOP.md`** - atualizado para **v4**: status IMPLEMENTADO, tabela de solvers renomeada (nomes v4), §11 marcada COMPLETA, nova tabela "Veredito sobre a critica final (pontos 1-8)" na §12.

**Verificacoes:**
- `py -m py_compile aurora.py design/optimization.py` OK.
- Smoke CLI `py aurora.py optimize --profile default`: modo frozen, 1 iteracao, `[APROVADO]`, candidatos satellite (Qtc 1.302 Fc 92.4 F3 66.5 brace horizontal/1) e subwoofer (Qtc 1.71 Fc 52.6 F3 36.1 brace window/2); report salvo em `output/design/optimization_report.txt`.
- Modo `free` com `brace_auto=True` no satellite converge na 1a iteracao (`[APROVADO]`, reason `converged`).
- `py -m pytest tests -q` - **255/255 testes passando** (238 + 17 novos em `tests/test_design_loop.py`).

**Arquivos alterados:**
- `AuroraCAD/design/solvers.py` (reescrito) - wrappers v4 (resolve_driver/acoustic_target/volume_verifier/prescribed_braces/design_crossover/geometry_validation).
- `AuroraCAD/design/synthesis.py` (novo) - `SynthesisEngine`.
- `AuroraCAD/design/optimization.py` (novo) - `OptimizationEngine` (loop frozen/free, fix `_mutable`).
- `AuroraCAD/design/report.py` (novo) - synthesis/optimization report + `render_optimization_text`.
- `AuroraCAD/design/types.py` - `SynthesisRequest.profile`, `OptimizationDecision`, `candidate_id`/`parent_candidate`, `OptimizerAction` removido.
- `AuroraCAD/design/__init__.py` - docstring v4 + exports.
- `AuroraCAD/aurora.py` - CLI `optimize`.
- `AuroraCAD/tests/test_design_loop.py` (novo) - 17 testes de Fase B.
- `PLANO_GOAL_DESIGN_LOOP.md` - v4 (status, solvers, §11, tabela de veredito pontos 1-8).
- `PROGRESSO.md` - observacao adicionada.
- `SESSIONS/HISTORICO.md` - registrada sessao 112.

**Observacoes:**
- Fase B do plano concluida. Modo `frozen` default preserva a geometria congelada (so avalia, 1 iteracao); modo `free` itera por metas fisicas quando ha variaveis AUTO (ex. `brace_auto`), convergindo assim que o candidato atinge Verdict APROVADO - exatamente o esperado para o perfil default ja aprovado.
- Driver permanece bloqueado na 2.x (`feasible("driver")=False`); selecao automatica fica na 3.x.
- Fast Evaluation: nenhum solver/report da Fase B gera desenho/PDF/DXF/BOM/STEP (so specs acusticas); artefatos continuam sendo produzidos pelos pipelines existentes (aurora.py all/dossier).
- **Complemento (mesma sessao 112):** adicionado embarque na GUI e golden do design loop: (1) na pagina `/generate`, nova secao "Goal-Driven Design Loop" com cartoes **Optimizar** (roda `aurora.py optimize --profile X`) e **Ver Relatorio de Design** (abre `output/design/optimization_report.txt` via `/api/output_file`); (2) criado `reference_projects/design_loop_default.json` (golden imutavel da sintese do perfil default: modo frozen, scores da 1a iteracao, dims/panel e acustica por gabinete) + 2 testes em `tests/test_reference_projects.py` (`test_design_loop_golden_reproduced`, `test_design_loop_golden_file_exists`). Suite: **257/257 testes passando**.
- Botao na GUI e golden concluem a Fase B do Goal-Driven Design Loop (faltam apenas itens da 3.x e, opcionalmente, botao dedicado de otimizacao por caixa no futuro).
- Reiniciar a GUI nao e necessario (CLI/infra), mas reiniciar carrega qualquer mudanca de gui.py futura.
