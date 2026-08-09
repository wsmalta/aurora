# Progresso — Projeto Aurora 2.1 / AuroraCAD

> **ATENÇÃO**: Este documento é a FONTE DA VERDADE sobre o status do projeto.
> Deve ser atualizado a CADA alteração significativa no código ou nas especificações.
> Consulte `SESSIONS/HISTORICO.md` para o registro detalhado de operações.
> Observações históricas detalhadas: `SESSIONS/PROGRESSO_OBSERVACOES_ARQUIVO.md`.

---

## Status Geral

| Item | Status | Última atualização |
|------|--------|-------------------|
| Infraestrutura opencode | ✅ Configurado | 2026-07-28 |
| Núcleo 3D (Fase 1) | 🔄 Em andamento | — |
| Motor de desenho (Fase 2) | 🔄 Em andamento | — |
| Pranchas (Fase 3) | 🔄 Em andamento | — |
| Acústica (Fase 4) | ✅ Concluído | — |
| Plano de corte (Fase 5) | ✅ Implementado | — |
| Testes (Fase 6) | ✅ Concluído | 281 testes passando |
| Versionamento (repo AuroraCAD/) | ✅ Commits evolutivos | 2026-08-05 |
| Pipeline topologia-aware | ✅ Implementado | 2026-07-30 |
| Canal Central completo | ✅ Implementado | 2026-07-30 |
| Atmos A-100 completo | ✅ Implementado | 2026-07-30 |
| 14 topologias suportadas | ✅ Concluído | 2026-07-30 |
| Topologia-aware validada (5.1.2, 7.1.4) | ✅ Verificado | 2026-07-30 |
| Topo pipeline bugs corrigidos | ✅ Fix | 2026-07-30 |
| Núcleo 3.0 — gates, constraints, intent | ✅ Implementado | 2026-08-05 |
| Neighborhood search (3.x) | ✅ Implementado | 2026-08-05 |
| Inversão plena driver/Qtc/volume/dims (3.x) | ✅ Implementado | 2026-08-05 |
| Golden de projeto (Nível 3, projeto 2.1) | ✅ Implementado | 2026-08-06 |
| Golden 2.1 em 4 camadas (L1–L4) | ✅ Implementado | 2026-08-06 |
| Furo do borne configurável (Ø por caixa) | ✅ Implementado | 2026-08-07 |
| Furo do tweeter configurável (Modo Avançado) | ✅ Implementado | 2026-08-07 |
| Tweeter do perfil aplicado a central/atmos + documentos | ✅ Implementado | 2026-08-07 |
| Corte C-C (frontal) nas secções + uma prancha por corte | ✅ Implementado | 2026-08-07 |
| Correção cor de driver (HexColor 3-digito `#fff` em PDF) + SVG responsivo + Mesclagem de PDFs no Dossiê Consolidado + Cores suaves nos desenhos (`#34495e`) | ✅ Implementado | 2026-08-07 |
| Fix de sobreposição de fontes nas secções (SAT-003) + `view_label_y` -30 + leader vertical das travessas + Golden L4 regenerado | ✅ Implementado | 2026-08-08 |
| 0 sobreposições de texto em TODOS os desenhos (ortho/secções/explodida/painel/travessa × SAT/SUB/CEN/ATM) — `offset=26` cotas + 'Frente' reposicionado + `y_note` travessa + overrides órfãos removidos | ✅ Implementado | 2026-08-08 |
| 0 sobreposições no TRAVAMENTO ESTRUTURAL do subwoofer (SUB-005) no layout NATURAL (PDF) — `y_note +34`, `cab_y +34`, gap 20→70, cotas do 2º gabinete à direita (offset espelhado), `label_y` só p/ 1 janela, view 700; analisador corrigido para `text-anchor` | ✅ Implementado | 2026-08-08 |
| Prévia inline (SVG pan/zoom, PNG, 3D STL) consolidada na sub-aba SAÍDA do Gerar + botões ZOOM/Atualizar + auto-load da 1ª prancha | ✅ Implementado | 2026-08-08 |
| Renderizador 3D STL restaurado no preview SAÍDA (three.js) + textura procedural de MDF (UV planares) + modos 3D/Imagem + seletor de material | ✅ Implementado | 2026-08-09 |
| Preview STL estável (imagem estática removida do layout) + furos dos bornes no modelo 3D (`core/cad.py` `_cut_terminal`) | ✅ Implementado | 2026-08-09 |
| Furo do borne atravessa o painel no 3D (fix `_make_cylinder_x` centraliza o cilindro; span `[cx−len/2, cx+len/2]`) | ✅ Implementado | 2026-08-09 |
| Preview SVG com scroll/pan reais (scroller `620px` + `#svg-viewer` em px reais via viewBox + Ctrl+scroll zoom + drag pan) | ✅ Implementado | 2026-08-09 |
| Cards de ação do `/generate` com altura equalizada (items-stretch + h-full flex-col + descrição flex-1) + commit do acúmulo 137–154 (`b59925d`) | ✅ Implementado | 2026-08-09 |

---

## Lista de Tarefas

### ✅ Pipeline Topologia-Aware

| Tarefa | Status | Obs |
|--------|--------|-----|
| 14 topologias (7.1, 7.1.2, 5.1.4, 6.1, 3.0, 6.0 adicionadas) | ✅ | 8 originais + 6 novas |
| Center drawing functions (ortho, sections, exploded, front_panel, cover, assembly, DXF) | ✅ | Criadas em drawings/ |
| CEN docs config + generate_center_docs() | ✅ | _CEN_DOC_CFG em aurora.py |
| generate_topology_docs() — docs por posição | ✅ | Agrupa por (cab_type, driver_key) |
| CLI commands: cen, topo, atm | ✅ | aurora.py cen / topo / atm |
| `all` integra center docs | ✅ | |
| `all` integra atmos docs | ✅ | `aurora.py all` gera ATM-001 a ATM-008 |
| atmos integrado no dossier | ✅ | `report/dossier.py` trata `AtmosCabinet` |
| atmos integrado no pipeline topo-aware | ✅ | TYPE_CFG em `generate_topology_docs()` inclui "atmos" |
| atmos CLI (atm) | ✅ | `aurora.py atm` gera docs do Atmos A-100 |
| atmos no relatório técnico | ✅ | `exporters/report.py` trata `AtmosCabinet` |

### ✅ Fase 1 — Núcleo 3D Paramétrico (parcial)

| Tarefa | Status | Obs |
|--------|--------|-----|
| core/cad.py — modelo 3D do satélite com cutouts, chanfros e brace | ✅ | Furos woofer/tweeter, chanfro 45°, brace 4 janelas |
| core/panel_export.py — validar painéis contra assembly 3D | ✅ | `validate_panels_against_3d()` |
| Refatorar models/satellite.py para validar 3D vs painéis | ✅ | `_validate_3d_consistency()` no __init__ |
| Refatorar models/subwoofer.py para usar core/cad.py | ❌ | Pendente |

### 🔄 Fase 2 — Layout Profissional (parcial)

| Tarefa | Status | Obs |
|--------|--------|-----|
| drawings/engine.py — DrawingSheet, Viewport, TitleBlock | ✅ | Já existe |
| drawings/layers.py — Padrão ISO 128 de layers | ✅ | Já existe |
| Carimbo PDF expandido (material, tolerância, revisão) | ✅ | 180×70mm, 4 linhas |
| Escala gráfica no PDF | ✅ | Barra 100mm no canto inferior esquerdo |
| Notas técnicas nas vistas (MDF, frente dupla) | ✅ | orthographic.py |
| Notas de nervura/nº janelas no brace_detail | ✅ | "25mm | 4 janelas ovais" |
| Classes CSS no SVG (contour/hidden/center/dim) | ✅ | `_svg_styles()` expandido |
| Refatorar orthographic.py para usar engine | ❌ | |
| Refatorar sections.py para usar engine | ❌ | |
| Refatorar exploded.py para usar engine | ❌ | |

### ✅ Fase 3 — Pranchas Faltantes (parcial)

| Prancha | Status | Obs |
|---------|--------|-----|
| SAT-001 (Capa) | ✅ | Já existe |
| SAT-004 (Painel frontal) | ✅ | Disponível para ajuste e fontes na GUI (`/configure`) |
| SAT-005 (Travamento) | ✅ | Disponível para ajuste e fontes na GUI (`/configure`) |
| SAT-008 (Plano de corte) | ✅ | Já existe |
| SAT-009 (Manual de montagem) | ✅ | Já existe |
| SUB-001 a SUB-007 | ✅ | Já existem |
| CEN-001 a CEN-008 | ✅ | Canal Central completo |
| MEM-001 a MEM-005 | ✅ | Já existem |

### ✅ Atmos / Height Speaker (A-100)

| Tarefa | Status | Obs |
|--------|--------|-----|
| `AtmosSpec` em config/master_spec.py | ✅ | Herda de SatelliteSpec, frente simples 18mm, sem travessa |
| `AtmosCabinet` em models/atmos.py | ✅ | Gabinete compacto 160×250×180 mm para teto/altura |

### ✅ Fase 4 — Validação Acústica & Validação Geométrica de Drivers

| Tarefa | Status | Obs |
|--------|--------|-----|
| acoustic/calculator.py — ThieleSmall, SealedBox | ✅ | Suporte a Home Theater (Qtc até 1.7) |
| Validar subwoofer | ✅ | |
| Validar satélite | ✅ | |
| Validação geométrica: dimensões externas/rebaixo dos drivers vs tamanho da caixa/câmara (`core/validation.py`) | ✅ | Impede geração de desenhos com drivers maiores que as caixas |
| Validação do Canal Central (`CenterSpec`) | ✅ | |

### ✅ Fase 5 — Plano de Corte (Nesting)

| Tarefa | Status | Obs |
|--------|--------|-----|
| cut_plan/optimizer.py | ✅ | Usando rectpack |
| SAT-008 / plano de corte | ✅ | |
| Report de aproveitamento | ✅ | |

### ✅ Parametrização de Travessas (Branch: `feat/subwoofer-braces`)

| Tarefa | Status | Obs |
|--------|--------|-----|
| Branch `feat/subwoofer-braces` criada | ✅ | |
| Workflow de travessas (`WORKFLOW_TRAVESSAS.md`) | ✅ | Abrangendo satélites, central, subwoofer e atmos |
| Configuração de tipos de brace (MasterSpecs + Profile builders) | ✅ | `brace_type` e `brace_quantity` adicionados em SatelliteSpec, SubwooferSpec, CenterSpec e AtmosSpec |
| Modelagem 3D Paramétrica para tipos de brace | ✅ | Suporte a `horizontal`, `vertical`, `window` e `none` em `core/cad.py` |
| Lista de peças e BOM adaptadas (`models/`) | ✅ | `build_panels()` ajustado para refletir dimensões e quantidades conforme `brace_type` |
| Desenhos técnicos e pranchas (`drawings/brace_detail.py`) | ✅ | Descrições e notas técnicas dinâmicas conforme `brace_type` |
| Interface Gráfica / GUI (`gui.py`) | ✅ | Seletores de Tipo (`brace_type`) e Quantidade (`brace_quantity`) adicionados ao diálogo avançado por caixa na tela de edição de perfil (`/profile_edit`) |
| Testes unitários de braces alternativos | ✅ | 208 testes passando |

---

## Últimas Sessões (resumo)

> Detalhe completo de cada sessão em `SESSIONS/HISTORICO.md`. Observações históricas (sessões 001–099) arquivadas em `SESSIONS/PROGRESSO_OBSERVACOES_ARQUIVO.md`.

| Sessão | Resumo |
|--------|--------|
| 154 | **Fix pan/scroll do preview SVG (SAÍDA) + furo do borne atravessa o painel no 3D**: (1) o SVG não tinha scroll vertical (área fixa colapsada) e o pan por transform não rolava nada — reescrito com scroller `#svg-scroller` (`overflow:auto`, `touch-action:none`) + `#svg-viewer` `inline-block min-w/h:100%`, SVG dimensionado em **px reais** pelo `viewBox` (`viewerAttach` → `baseW/baseH`), zoom Ctrl+scroll via `viewerApply` (0.05–20) e pan arrastando `scrollLeft/scrollTop`; `viewerFitWidth()` deixa o SVG inteiro visível no início; **scroll contido no card** (cadeia de alturas: card `calc(100vh−440px)` → wrapper `overflow:hidden` → scroller `height:100%`) para o browser não rolar; **fix do pan** — `preventDefault()` no `mousedown` + `draggable=false` no SVG + listener registrado em `viewerAttach` (o browser engolia os `mousemove` com arrasto nativo). (2) `_make_cylinder_x` extrudava de `[0,length]` e só deslocava `translate(center)` — cilindro cobria `[cx, cx+len]`, deixando o furo do borne cortando só a metade interna do painel (e o do driver idem); corrigido com `cx − len/2` no translate. Validação CadQuery: sonda no furo do borne do satélite = 0.0000 mm³ (atravessado); subwoofer residual 2727 mm³ = travessa T2 cruzando o plano do borne (esperado). STLs regenerados; PY/JS/`node --check` OK; **69 + smoke GUI passando**. |
| 152 | **Renderizador 3D interativo restaurado no preview STL da SAÍDA + textura procedural de MDF** (o usuário pediu para não substituir o three.js por imagem): ramo `.stl` de `_load_file` volta ao viewer 3D interativo, com `ui.segmented` **3D interativo/Imagem** (imagem PNG do servidor como opção, padrão `img` para ambientes sem WebGL) e seletor de material (**Preto acetinado** padrão / MDF textura / Azul / Cinza / Wireframe). **Textura:** STL não tem UV — `_stl_viewer_js` gera UV planares por projeção (`Box3`, repeat 3x) e aplica textura procedural de madeira MDF via canvas (`makeWoodTexture`); `applyMaterial` defensivo (try/catch → cor sólida em falha); `resizeStl_{cid}` re-ajusta ao voltar do modo imagem; fallback PNG mantido. **Bug do tela branca (causa raiz):** f-strings Python com `{w: w}`/`{verts:}` dentro de `console.log` eram placeholders de formatação (`NameError`) que quebravam o `.stl` no servidor → corrigidos para concatenação de string; material base escuro `0x1e293b` (nunca branco). `cid` com underscore (`stl_viewer_{n}`) — hífen quebrava o JS (`node --check`). 3D interativo confirmado funcionando pelo usuário (zoom/rotate/pan). **418/418 testes passando**. |
| 151 | **Prévia inline consolidada na sub-aba SAÍDA do Gerar** (aglutinação com a aba Visualizar; remoção da `/viewer` fica para o fim, após confirmação do usuário): novo painel "Prévia" no layout `Pastas | Arquivos | Prévia` — SVG com pan/zoom (Ctrl+scroll), PNG, 3D STL via three.js; demais formatos abrem em nova aba. JS (`VIEWER_PAN_JS` + three.js) adicionado ao `generate()`; auto-load da 1ª prancha ao entrar na pasta; toolbar com `ZOOM` (reset) e `Atualizar`; lista com ícone por tipo + badge "prévia". Bug real pego pelo smoke: `on_click=refresh_output_view` quebrava no render (`UnboundLocalError`) → `lambda`. Edição parcial da `/viewer` revertida (volta ao estado original, intacta). **418/418 testes passando**. |
| 150 | **0 sobreposições no TRAVAMENTO ESTRUTURAL do subwoofer (SUB-005) no layout NATURAL (PDF)** (sessões 148/149 só validavam posições override do `default.json`; o PDF renderiza o natural): restavam 4 colisões. Fixes em `generate_subwoofer_brace` (`drawings/brace_detail.py`): (1) `y_note = base_y + h + 20`→`+34` — nota "Window Brace" × cota '274' (mesma classe do fix do SAT); (2) `cab_y = y_div + 26`→`+34` — título 'Figura B' × cota '286'; (3) gap entre gabinetes `20`→`70` + cotas do 2º gabinete movidas para o **lado direito** com `offset` espelhado (`dim_v` só desenha à esquerda: `x_line = x - offset`; direita usa `offset` negativo `-24`/`-8`) — antes 'Travessa 1' colidia com '192'/'H int 384' do 2º gabinete; (4) `label_y=cab_y+8` **restringido a `len(ys)==1`** (empilhava T1/T2 no caso horizontal); (5) view do SUB `620`→`700`. **Analisador corrigido para `text-anchor`** (cotas de `dim_v` são `text-anchor="end"`; o modelo anterior gerava falso-positivo de 11px) + caixas por altura de glifo. Revalidação dos layouts naturais: SUB horizontal/vertical/window (2 e 4/câmara) e SAT → **0 overlaps**. Golden `drawings.json` inalterado (só textos moveram) — 7 testes do golden passam sem regeneração. **418/418 testes passando**. |
| 149 | **0 sobreposições de texto em TODOS os desenhos (ortho/secções/explodida/painel/travessa × SAT/SUB/CEN/ATM)**: restavam 5 colisões (4 orto + 1 travessa SAT) não cobertas pela sessão 148. Fixes: (1) orto SAT/CEN — cota de largura `dim_h` `offset=16`→`26` para liberar o label 'A' do corte A-A em `y2+8`; (2) orto ATM — nota 'Frente' da vista superior movida de `(p+2, p-4)` para `(p+s.front+8, p-4)` (à direita do plano de corte C-C, que no ATM fica a 18 mm da borda, colidindo); (3) travessa SAT — `y_note = base_y + h + 20`→`+34` (a nota "Travessa horizontal" encostava na cota '181'); removidos overrides que pregavam posições colidentes (`ortho_style.dimension_108.0_489.0_200`, `brace_style.info_100.5_218.0_Travessah`, `info_100.5_212.0_Travessah`). Golden L4 `drawings.json` regenerado (métricas de exploded estavam defasadas de sessões anteriores). Verificação: `overlap_full.py` → **TOTAL: 0** (era 5). **418/418 testes passando**. |
| 148 | **Fix de sobreposição de fontes no SAT-003 (cortes)**: auditoria com caixas de texto reais revelou que `text_overrides` do `default.json` (posições arrastadas na GUI) sobrescreviam os defaults do código e causavam 5 colisões no SAT-003 (título do corte × P01/P05, P08 Base × "Prof. util", P09 Fundo × "Montados", "Manta" × "Vista interna"). Fixes: `SectionStyle.view_label_y` `-14`→`-30` + margem superior do grid `+20` em `svg_from_section` (afasta o rótulo do corte do part_id de topo e do título); notas "Prof. util" (`+35`→`+50`) e "Vista interna" (`+14`→`+30`) reposicionadas; novo `_brace_callout` com leader vertical para as travessas do B-B (o texto longo era cortado além do viewBox); "Montados no painel frontal" movido para cima do tweeter; mesmos ajustes de "Prof. util" no subwoofer; `default.json` com `view_label_y:-30` e 4 overrides órfãos/colidentes removidos. Golden L4 (`drawings.json`, `dxf.json`) regenerado (o DXF estava defasado). Verificação: **0 sobreposições no SAT-003** (era 5). **418/418 testes passando**. |
| 147 | **Correção de cor do driver nos PDFs (ReportLab HexColor 3-digit `#fff` corrigido para branco puro)**: detectado que o ReportLab falhava ao processar strings de cor hexadecimal de 3 dígitos (`#fff`), interpretando-as incorretamente como tons escuros/azuis nos círculos de transdutores (drivers A-A/B-B do subwoofer, etc.). Adicionado `_safe_hex` robusto em `exporters/pdf.py` para converter corretamente `#fff` em `#ffffff` (branco puro). **Testes passando**. |
| 146 | **Corte C-C (frontal) nas secções + uma prancha por corte**: as secções (SAT-003/SUB-003/CEN-003) mostravam apenas A-A e B-B. Implementado o corte C-C — vista frontal seccionada com os marcadores das linhas de corte A-A/B-B — para satélite, subwoofer e canal central (`_generate_frontal_section` em `drawings/sections.py`, chave `"cc"` nos dicts); `svg_from_section` ganhou grade flexível de 2 colunas com 3+ cortes (célula no tamanho exato da vista, centralizada; viewbox combinado = 2·pad + larguras + espaçamentos; 1-2 cortes preservam o comportamento anterior); `aurora.py` gera a prancha combinada (`_cortes.svg/pdf`) + uma prancha por corte (`_corte_aa/bb/cc.svg|pdf`, título "CORTE A-A/B-B/C-C" via `generate_document_pdf`). Títulos "Cortes A-A e B-B" → "A-A, B-B e C-C" em document_engine/general/covers/dossier. Golden L4 `drawings.json` regenerado (secções SAT circle 5→8, rect 26→37, line 39→57, text 26→38; SUB circle 4→8, rect 32→46, line 108→126, text 40→52). **418/418 testes passando**. |
| 145 | **PDF A4 dos desenhos do 'ajustar' com enquadramento maximizado**: o export do `/configure` gravava PDF com página no tamanho natural do desenho (ex: orto do satélite ~615×1166 mm, maior que A4) — sem enquadramento. `render_svg` (`exporters/svg_raster.py`) ganhou `fit_page` + `margin_mm`: página A4 (ou qualquer formato), desenho escalado para **maximizar** (sem cap em 1.0, amplia desenhos pequenos), centralizado, e texto compensado (`font_comp=0.5/scale`, técnica do `wrap_for_prancha`) para permanecer legível. `_write_export` (`gui.py`) ganhou `fit_page`; os 5 exports PDF da aba ajustar (Vistas, Cortes, Explodida, Painel Frontal, Travamento) usam `fit_page=(297, 210)` — formato limpo "só o desenho" (escolha do usuário; opção de separar vistas considerada complexa). Novo `TestSvgRasterA4Fit` (3 testes). **418/418 testes passando**. |
| 144 | **Medidas dos furos dos drivers nas vistas ortográficas**: SAT-002/SUB-002/CEN-002 ganharam, na vista frontal, as chamadas de líder com os diâmetros de furo passante e rebaixo dos drivers (estilo do painel frontal): `Furo tweeter/woofer Ø..` + `Rebaixo Ø.. (.. mm)` no satélite; `Furo Ø..` + `Rebaixo Ø.. x .. mm` no subwoofer (posicionados acima da linha de corte B-B); e versões análogas no canal central (loop sobre `woofer_center_xs` + tweeter). Golden L4 regenerado (`drawings.json`, `dxf.json` — entidades orto/DFX atualizadas). Verificado também que a **vista traseira** já está presente no SVG atual (a ausência relatada vinha de `backup_output/` antigo). **415/415 testes passando**. |
| 143 | **Geometria do tweeter 100% derivada do perfil (auditoria de hard-codes)**: corrigidos os achados de que central/atmos não aplicavam o driver tweeter do banco e que os documentos (MEM-001/002, GEN-003) exibiam "Dayton Audio DC28F-8" fixo. `config/profile.py` ganhou o helper `_apply_tweeter_driver(data, profile)` (usado pelos 3 builders SAT/CEN/ATM — antes só o satélite consultava o DB; central/atmos ficavam com defaults 74/104/5). `exporters/document_engine.py` ganhou `_tweeter_driver_label(profile)` substituindo os 3 textos hard-coded (o woofer/sub já era dinâmico via `DRIVERS[profile.satellite_driver]`). Novos `TestTweeterDriverApplied` (4 testes: central/atmos seguem DB, tweeter desconhecido → defaults, override avançado prevalece) e `TestDocumentEngineTweeterLabel` (2 testes: default DC28F-8, CAT378 refletido e DC28F ausente). **415/415 testes passando**. |
| 142 | **Seletor do tweeter em 'Drivers por Posição' (`/profile_edit`)**: a seção só listava posições de gabinete — o tweeter ficava restrito a `tweeter_driver` no JSON. Agora `_render_profile_drivers` (`gui.py`) constrói `tweeter_opts` (filtro `driver_type == "tweeter"` do `load_all_specs()`) e adiciona o select **"Driver — Tweeter"** que grava `edited_data["tweeter_driver"]` (label→key), marca sujeira em "sistema" e re-renderiza a composição; reset também restaura `tweeter_driver`. Tabela de composição ganhou linha "Tweeter". Smoke test estendido (3+ opções, escolhe Morel CAT 378 → composição exibe `CAT378`). **409/409 testes passando**. |
| 141 | **Furo do tweeter configurável no Modo Avançado (`tweeter_cutout`)**: o tweeter NÃO é posição da topologia (só gabinetes) — o driver vem de `tweeter_driver` (default DC28F-8), fixo por perfil e sem campo na GUI "Drivers por Posição". Agora `advanced_engineering` de SAT/CEN/ATM ganhou `"tweeter_cutout": None` (default) e os builders (`build_satellite_spec`/`build_center_spec`/`build_atmos_spec` em `config/profile.py`) aplicam override quando definido e não vazio — **valor digitado prevalece sobre o banco de drivers** (74 mm). GUI: input "Diâmetro do Furo do Tweeter (mm)" no diálogo avançado (SAT/CEN/ATM). `default.json` atualizado. Novo `TestTweeterCutout` (5 testes). **409/409 testes passando**. |
| 140 | **Furo do borne redondo configurável por caixa (`terminal_hole_diameter`)**: campo `terminal_hole_diameter: float` (default 47.0 mm) adicionado a `SatelliteSpec`/`SubwooferSpec` (`config/master_spec.py`) e `CenterSpec` (`models/center.py`); pass-through no perfil (`config/profile.py` — defaults `advanced_engineering` + 4 builders) e em `config/profiles/default.json` (dicts de spec + advanced_engineering). Painel **Fundo** de SAT/CEN/ATM ganha `Cutout` do borne (`x=internal_width/2`, `y=internal_height-70`); SUB dual cria 2 cutouts (`x=internal_width/4` e `3*internal_width/4`), câmara única 1. GUI (`_open_advanced_dialog`): input "Diâmetro do Furo do Borne (mm)". Desenhos: `drawings/orthographic.py` ganha vista **Traseira** com círculo Ø configurável para SAT/CEN e usa o diâmetro real no rear do SUB (antes r=5 fixo); `drawings/general.py` nota "Furo borne Ø{:.0f}mm" no Fundo SAT/SUB. Golden regenerado (`bom.txt`, `drawings.json`). Novo `TestTerminalHole` (8 testes em `test_cabinet.py`). **404/404 testes passando**. |
| 139 | **Documentos de texto em A4 padrão sem carimbo A3 + Dossiê Consolidado Multi-Formato na GUI e CLI**: `aurora.py` atualizado para gerar documentos textuais e relatórios (GEN, MEM, BOM `-007`, Manual `-009`, Resposta `-010`, Relatório `-011`) usando o `document_engine` em padrão A4 de documento normal (com numeração de página e sem carimbo A3 de desenho técnico), preservando os desenhos técnicos (orto, cortes, explodida, painel frontal, travamento, capa) no formato A3 com carimbo (TitleBlock). Adicionado na aba **Gerar** da GUI (`gui.py`) e no comando CLI `dossier` a opção de gerar o **Dossiê Consolidado Completo** com saídas em múltiplos formatos (`.pdf` A4, `.txt`, `.md`, `.docx`, `.rtf`). |
| 138 | **Fix da origem da window brace + textos por cima dos gráficos**: (1) `structural/braces.py` passou a medir a fração da **face interna física** do painel (`inner_cx + inner_d/2`) e subtrair para dentro da cavidade (`bx = front_inner − inner_d×frac`) — antes media do centro da cavidade e somava para a frente, deixando a placa a 12,5% (cota `frente 26.8`) em vez de 37,5% (agora `frente 98.2`), encostando `center` no painel e jogando a 2ª placa simétrica para fora da caixa; `core/validation.py` com limites reais `[back_inner, front_inner]`; testes `test_brace_strategy.py` no referencial físico + 3 novos (397 total). (2) `exporters/svg.py` (`_partition_text` em prancha/ortho/section/exploded) e `exporters/pdf.py` (`_draw_view_on_canvas` em 2 passadas) desenham **textos sempre por último** — nenhum texto fica escondido sob retângulos/preenchimentos. Checado também: travessas do satélite default em 145/289 da base (1/3 e 2/3), 2D=3D consistentes. **397/397 testes passando**. |
| 137 | **Fontes dos desenhos em negrito**: renderização de texto em todos os desenhos técnicos passou para negrito. `exporters/svg.py` (`_render_element`: `font_weight` default `bold` + valores do carimbo), `exporters/pdf.py` (`_draw_view_on_canvas`: `FONT_MONO`→`FONT_MONO_BOLD`) e `cut_plan/optimizer.py` (cabeçalho, nomes/dimensões, legenda e carimbo do plano de corte). `font_weight`/`font_style` explícitos continuam respeitados; rasterização segue o SVG; DXF não carrega peso (limitação CAD). Verificado 22/22 textos com `font-weight="bold"` na orto; **394/394 testes passando**. |
| 136 | **Golden 2.1 em 4 camadas (Engineering Reference Project)**: avaliação da réplica da outra LLM → framework L1 Calculations / L2 Design / L3 Requirements / L4 Artifacts adotado. **Achado**: o candidato default 2.1 NÃO passa nos gates por goal (`acoustic 74<80`, `manufacturing 50<75`) por rodar em modo `frozen`, que não aplica gate 2. Decisão: o golden frozen valida só o contrato do seu modo (veredito APROVADO, blockers [], metas físicas com tolerância) e registra os gates com `passed=true/false` como documentação transparente das lacunas — sem reprovar o golden; gates obrigatórios só no modo `free`. Novos: `requirements.json` (L3: contract + physical_tolerances + gates/min_scores/scores/passed/failures) e `dxf.json` (L4: entidades DXF por tipo/camada via ezdxf); `test_project_golden.py` +2 testes (7 total); determinismo 2× hashes iguais. **394/394 testes passando**. |
| 135 | **Golden de projeto Nível 3 (projeto 2.1 completo)**: avaliação da proposta da outra LLM (distinção goldens de cálculo vs projeto) → taxonomia de 3 níveis adotada; implementado o nível 3 enxuto em **`reference_projects/project_2_1/`** com 4 snapshots estruturados do perfil default: `design.json` (candidato do loop: dims, volume, Qtc, Fc, F3, travessas, crossover, scores, verdict), `bom.txt` (lista de corte sat+sub, texto exato), `cutplan.json` (planta combinada SAT+SAT+SUB: peças, chapas, aproveitamento, posicionamento) e `drawings.json` (contagem de entidades SVG por prancha ortho/sections/exploded). **Deliberadamente NÃO congelados bytes de PDF/STEP** (frágeis/lentos); nomenclatura `reference_models/` não adotada (churn sem ganho — subpasta deixa a separação clara). `tests/test_project_golden.py` (5 testes) regenera e compara; determinismo verificado (2× hashes iguais); mutation check confirma que o golden detecta regressão. **392/392 testes passando**. |
| 134 | **Gestão de presets de amplificadores (topologia-consciente)**: quadro "Amplificação / Eletrônica" remodelado — topologia define os canais exigidos (`SystemTopology.amplified_channels`: 2.0→2, 2.1→3, 5.1→6, 7.1.4→12, derivado e não digitável), o amp define os oferecidos, e o Aurora valida (aviso laranja quando insuficiente). **`config/amp_db.py`** com `AmplifierSpec` + 4 presets builtins (XY-DP600H 2.1, TPA3255 2.0, AVR Denon X3800H, AVR Yamaha RX-V6A); presets de usuário persistidos em `config/amps/` (JSON, mesmo padrão do driver_db). GUI: seletor com `new_value_mode="add"` (preset ou modelo digitado), "Salvar como preset" (inclui/atualiza na base) e "Remover preset" (link com diálogo de confirmação; builtins protegidos). `ElectronicsConfig` ganhou `amp_class`/`amp_efficiency`; defaults e `default.json` alinhados ao XY-DP600H; fallbacks de potência 220→150. Smoke test estendido (salvar/remover com confirmação); ajuste do harness (notify neutralizado → teardown WinError 145). **387/387 testes passando**. |
| 133 | **Fração contínua da window brace (rigidez ∝ t³) + correção de contraste (tema claro)**: a posição `front` deixou de ser binária e virou função contínua da rigidez do painel frontal — `_front_strategy_fraction` mapeia a razão front/panel (R) por R³ para uma fração entre 25% (frente simples) e 37.5% (frente dupla), ex: frente 27 mm → ≈29.2%. **Correção de contraste:** a sessão 131 assumiu tema escuro e clareou labels (`gray-100`) e ícone (`white`) — mas o padrão do Aurora é tema claro (`ui.run(dark=None)`), ficando ilegível. Corrigido para `text-gray-700 dark:text-gray-100` (19 labels + popup) e ícone `text-gray-600 hover:text-blue-600 dark:...`. Novo teste de espessura intermediária. **366/366 testes passando**. |
| 132 | **Window brace do subwoofer: estratégia de posição + fix do bug de origem**: análise das cotas `frente 62.5`/`fundo 205.5` mostrou que a posição em 1/4 da profundidade é intencional (reforço do painel frontal atrás do driver), mas o posicionamento com 2 placas por câmara (`qty=4`) usava a **origem errada** (`inner_cx - inner_d/2`), colocando a 1ª placa **dentro do painel frontal** (cx=−56,7). Implementado: campos `brace_strategy` (`front`/`center`/`symmetric`/`custom`) + `brace_custom_fractions` em `SubwooferSpec`; `structural/braces.py` com origem correta e `front` **adaptativa** (frente dupla → 3/8≈37.5%, frente simples → 1/4; n≥2 → simétrica i/(n+1)); validação rejeita placa fora da cavidade; pass-through no profile; seletor + frações na GUI (diálogo avançado, subwoofer). 9 testes novos. **365/365 testes passando**. |
| 131 | **Ajuda contextual no `/profile_edit` + contraste**: ícone `info_outline` (`_info`) ao lado direito de cada label abre popup explicativo (`help_dlg`/`_show_help`, card 480px + "Fechar"); `bind`/`bind_room`/`bind_elec`/`bind_xo` ganharam parâmetro `help` (label estático + ícone + input com `placeholder`); dicas `_info` nas 5 abas (goal, room, amp, drivers/timbre matching, braces, lining, gates, driver_auto, neighborhood, constraints...). **Nota do crossover corrigida** ("Analisado (não projetado)" → "Projetado pelo motor acústico" — L1/C1/C2/L2 + BOM E24 no MEM-003). **Tabela de posições redesenhada** (título + card com header POSIÇÃO/TIPO/DRIVER/QTD + separators). Contraste: labels `text-gray-300`→`text-gray-100`, popup `text-gray-100`, ícone `text-gray-200`→`text-white text-lg`. Fix de sintaxe: vírgula solta no `_topo_select` pós-remoção de `placeholder` dos `ui.select`. Smoke test estendido (`_help_dialog` + cenário abrir/fechar popup; `_input_by_label` aceita `placeholder`). **356/356 testes passando**. |
| 130 | **Smoke tests das abas do `/profile_edit` + fix do handler de troca**: novo `tests/test_gui_profile_tabs.py` valida a Fase A (5 abas, dirty tracking com badge ●, popup Cancelar/Descartar na troca de aba) via harness `User` do NiceGUI — render, troca limpa sem popup, edição → badge, troca com sujeira → popup, Cancelar reverte aba mantendo o badge, Descartar restaura valores e migra. **Bug real do splice corrigido:** `_on_tab_change` estava definido mas nunca registrado no `profile_edit` (o `tab_panels.on("change", ...)` existente pertencia à página `/output`) — sem o registro o popup de sujeira era código morto; adicionado `tab_panels.on("change", _on_tab_change)` após criar o `ui.tab_panels`. Limitação do harness documentada (uma simulação por processo — `is_started` não resetado; `ElementFilter` sem filtro de visibilidade → assertivas em `dialog.value`). **356/356 testes passando**. |
| 129 | **Refactor do layout de `/profile_edit`** (crítica de LLM avaliada): reorganização visual sem alterar funcionalidades — grade `grid-cols-12` responsiva substitui a linha de 5 cards `flex-1`; Identidade/Projeto `xl:col-span-5` + coluna direita `xl:col-span-7` (cards Ambiente, Amplificação/Eletrônica e Crossovers empilhados, todos `q-pa-lg`); Tags movidas para dentro da Identidade com separador; **Drivers por Posição agora em largura total** (`col-span-12`) com selects `flex-1 min-w-[260px]`; dependência de ordem resolvida movendo `driver_opts`/`driver_opts_inv`/`_drivers_container`/`_render_profile_drivers` para **antes** do `_topo_select` (on_change de topologia chama `_render_profile_drivers`); card "Engenharia — Modo Avançado" com checkbox+botão em linha; Goal-Driven em grid interno (Modo do Loop `col-span-5`, Gates `col-span-7`, inputs de gate `sm:col-span-4`); espaçamento da página `gap-4`→`gap-6`. **Validação:** smoke test NiceGUI renderizou `/profile_edit/default` com todas as 9 seções visíveis; `topo_sel.set_value('5.1')` disparou o `on_change` real re-renderizando os drivers de 2→4 selects (Front L/R, Center, Surround L/R, Subwoofer), comprovando a fiação intacta pós-move. **353/353 testes passando**. |
| 128 | **Cotas de posição das window braces nos cortes do subwoofer**: em `drawings/sections.py`, adicionadas cotas horizontais `frente`/`fundo` (faces internas) da travessa nos cortes A-A e B-B (valores da spec padrão: `frente 62.5`, `fundo 205.5`); `b_rows` (cotas T1/T2 + divisão da manta) agora só é calculado para `brace_type=horizontal` — para window/vertical a manta volta à altura total e T1/T2 deixam de ser desenhadas (altura irrelevante para placas de altura total); 2 testes de regressão novos. **355/355 testes passando**. |
| 127 | **Fix Corte B-B do Subwoofer (window brace em 1 câmara)**: com `brace_type=window` e `brace_quantity=2` (1/câmara), o corte B-B desenhava a travessa só em uma câmara. Causa: em `_draw_subwoofer_braces_2d`, o "Y-slice check" (plano da câmara 1, feito para o A-A) era aplicado incondicionalmente, descartando a placa da 2ª câmara no B-B. Movido o check para o branch `"aa"`; B-B usa só o Z-slice (meia-altura), agora mostrando as 2 câmaras. Geometria compartilhada `structural/braces.py` intacta. Novo teste de regressão. **353/353 testes passando**. |
| 126 | **Fix do Popup de Parâmetros Avançados + build_exe.bat**: popup "Parâmetros Técnicos Avançados por Caixa" não fechava ao clicar em CONCLUIR (relatado na aba Subwoofer). Causa: `wd["brace_auto"]` criado como elemento único (`ui.checkbox(...).props("")`) em vez de tuplo `(widget, conv)` — `flush_cab` gerava `ValueError: not enough values to unpack` e abortava o `d.close()`. Corrigido para `(ui.checkbox(...).props(""), None)`; popup fecha nas 4 abas (reproduzido/verificado via harness `User` do NiceGUI). Criado `build_exe.bat` (100% ASCII + `pause` nos erros) e corrigido `build_exe.ps1` (BOM UTF-8 para PowerShell 5.1); ambos chamam `py -m PyInstaller` (comando `pyinstaller` não estava no PATH). **352/352 testes passando**. |
| 125 | **Botão do Manual e Empacotamento .exe**: Implementado o botão para acessar o manual técnico diretamente na barra de navegação lateral da GUI, sincronizando-o dinamicamente de MANUAL_AURORACAD.html para static/manual/. Estruturado o empacotamento desktop nativo (pywebview) via PyInstaller: criados os arquivos de configuração 'auroracad.spec' e 'build_exe.ps1' (PowerShell); adaptados os despachos de subprocessos e o ponto de entrada principal gui.py para suportarem execução CLI integrada e janela de desktop nativa de forma transparente quando rodando em modo congelado (sys.frozen). |
| 124 | **Manual alinhado à arquitetura de síntese** (crítica de LLM avaliada): seção 1 ganhou a filosofia "Aurora não desenha caixas — sintetiza projetos de engenharia"; seção 8 reestruturada em 8.0 Filosofia goal-driven (hifi ≈0.7 vs home_theater ≈0.9), 8.1 O ciclo do loop (diagrama), 8.2 Arquitetura (diagrama do pipeline + tabela de responsabilidades dos 8 solvers com Recebe/Produz/Não faz + camadas Synthesis/Evaluation/Optimization/Rendering/Reports), renumeração 8.1–8.3→8.3–8.5, 8.6 Como o Aurora toma decisões (prioridade das ações + exemplo rastreável da profundidade), 8.7 Como interpretar o relatório (Qtc alto não é erro se o goal privilegia impacto); seção 9 ganhou nota "nenhum score aprova sozinho" (gates decidem), 9.4 Determinístico vs estimado (ConfidenceLevel EXACT→GUESS + FieldConfidence + heurísticas: fibra, curva Qtc, travessas) e 9.5 Limitações (difração, polar, sala, não-linearidades, modos, vibração, prediction error); nova seção 16 Estado e Roadmap (maturidade por funcionalidade, com driver_auto/constraints já implementados e multiobjetivo/prediction error futuros); hero e sidebar atualizados. Documentação apenas; **352/352 testes intocados**. |
| 123 | **Manual realinhado à natureza paramétrica**: seção 12 reescrita como "Especificações Paramétricas" (specs fixas do Aurora 2.1 removidas — agora só referência a `ESPECIFICACOES_PROJETO_AURORA.md`; sidebar sem links mortos) + seções 7, 8, 9 e 14 detalhadas com dados verificados no código: banco de drivers (colunas Xmax/Re/W), 8.0 pipeline de solvers + Fast Evaluation, 8.2 com modo `locked` e tabela de variáveis, **8.3 Núcleo 3.0 expandido** (mínimos por goal da `design/gates.py`, Design Intent, driver_auto, neighborhood search, inversão Qtc→volume), 9.1–9.3 scores/pesos/física/crossover e áreas de teste. Documentação apenas; sem impacto em testes. |
| 122 | **Manual completo em HTML**: `MANUAL_AURORACAD.html` (raiz do projeto) — 15 seções, sidebar, tema escuro, cobrindo GUI (todas as rotas), 14 topologias, 6 presets, CLI completa, banco de 54 drivers, Goal-Driven Design Loop e especificações do Aurora 2.1. Sem impacto em testes. |
| 121 | **Inversão plena driver/Qtc/volume/dims (3.x)**: objetivo físico Qtc dirigindo o volume. `acoustic/calculations.volume_for_qtc` (inverte a caixa selada: `alpha=(Qtc/Qts)²−1`, `Vb=Vas/alpha`; `None` quando Qtc≤Qts); `TargetBuilder` com meta `qtc_target` (+ `_volume_from_qtc`, `_goal_qtc_target` pico do goal) e `feasible` com checagem física (alvo inalcançável não vira no-op); `_decide_actions` com bloco `qtc_constrained` (constraint `qtc` TARGET suprime `volume_target` — sem thrash) + bloco 1c (emite `qtc_target` fora da tolerância); construtor do engine usa o DesignIntent como fonte das constraints (fix de override); report com ação "objetivo Qtc". Loop converge para Qtc 1.25 em 2 iterações (Vb 12.53→16.6 L); **352/352 testes passando** (341+11). 3.x completo. **Git:** sessões 119–121 commitadas (2 commits no `feat/topology`: `dba1053` Núcleo 3.0 completo + `6e6ca88` GUI). **GUI:** card "Otimizar por Caixa" no `/generate` com botão por caixa da topologia ativa. |
| 120 | **Neighborhood search (3.x)**: `OptimizationEngine` avalia N vizinhos/iteração (`TargetBuilder.neighbors` — single, intensidade 2x, eixos de volume e **múltiplas mutações simultâneas** primária+secundária) e aceita o melhor; params no `DesignConfig` (`neighborhood_enabled`/`size`/`mutations_max`, default off preserva 3.2/3.3); `apply()` ganhou `scale`/`mutate_var`; `DesignLoopResult`/report expõem `neighborhood` + `neighbors_evaluated`; GUI com checkbox+inputs no `/profile_edit`; 17 testes novos; **341/341 testes passando**. |
| 119 | **Núcleo 3.0 (P1+P2)**: gates reais de convergência (`design/gates.py`) — verdict APROVADO + mínimos por goal; modelo de constraints FIXED/MIN/MAX/RANGE/TARGET (`design/constraints.py`); Design Intent como contrato GUI→loop (`design/intent.py`); loop respeita constraints, descarta violadores e responde `infeasible` + motivos em meta impossível (stress test); **complemento 1**: seleção automática de drivers (`driver_auto`) com escada determinística no loop; **complemento 2**: integração GUI no `/profile_edit` (modo, gates, driver_auto, editor de constraints por caixa); 43 testes novos; **324/324 testes passando**. |
| 118 | Otimização de memória/contexto: HISTORICO e planos longos saíram do auto-carregamento; PROGRESSO compactado (70 KB → 9 KB); observações arquivadas em `SESSIONS/PROGRESSO_OBSERVACOES_ARQUIVO.md`; backups em `archive/`. |
| 117 | Versionamento evolutivo: 2 commits no repo `AuroraCAD/` (branch `feat/topology`), `.gitignore` ganhou `logs/`. |
| 116 | Fase 3.2 Design Loop: OptimizationEngine com mutação física real (TargetBuilder + one-mutation aceita/reverte); 281/281 testes. |
| 115 | Fase 3.1 Design Loop: pipeline de síntese por-solver (`design/solvers/` package) + golden v3 + fix CLI `optimize` (UTF-8). |
| 113 | `default.json` realinhado ao master spec (AE subwoofer `brace_type=horizontal`); CLI reproduz golden (Vb 29.29). |
| 114 | Decisão: modelo de restrições FIXED/MIN/MAX/TARGET adiado para o 3.x (ordem de prioridade definida). |
| 112 | Fase B Design Loop: solvers v4, SynthesisEngine, OptimizationEngine, report, CLI `aurora.py optimize` + GUI. |
| 111 | Fase A Design Loop: `design/types.py`, `rules.py`, `freedom.py` + `DesignConfig` no perfil; 238/238 testes. |
| 110 | Revisão v2 do `PLANO_GOAL_DESIGN_LOOP.md` (8 pontos da crítica incorporados). |
| 109 | Planejamento do Goal-Driven Design Loop (sem código). |
| 108 | Travessas calculadas pela prescrição estrutural (`brace_auto`) + override manual; 219/219 testes. |
| 107 | Eliminação de hard-codes (PCD, espessuras, DXF, validacao Atmos); 211/211 testes. |
| 106 | Geometria única e compartilhada das travessas do subwoofer (`structural/braces.py`); 211/211 testes. |
| 105 | Cortes transversais do subwoofer alinhados ao CAD 3D (placas verticais + furo de ímã). |
| 104 | Window brace renderizado nos cortes B-B (moldura + janela central). |
| 103 | Motor de recomendação automática de drivers (`recommend_best_drivers`). |
| 102 | Structural Prescriber (`prescribe_bracing`) + volume líquido real (`net_*_volume_liters`). |
| 100/101 | Eliminação de hard-codes após auditoria (wizard, live stats, validação, GEN-001/003; manta, DXF, notas de desenho). |
| 098/099 | Cortes transversais + todas as saídas refletindo `brace_type`/`brace_quantity`. |
| 095–097 | Persistência bulletproof do Modo Avançado e do diálogo de parâmetros por caixa. |
| 081–086 | Cards de diagnóstico no Dashboard; popup de justificativa; fix log GUI; numeração do Dossiê; 2 travessas no 3D do satélite; volume do fabricante. |
| 073 | Crossover como sistema de primeira classe (`acoustic/crossover.py` + snapping E-series). |
| 067–072 | Motor Acústico completo (calculations/evaluation/report_builder) + integração no dossier; `reference_projects/`; `Electronics`; `CrossoverConfig`. |
