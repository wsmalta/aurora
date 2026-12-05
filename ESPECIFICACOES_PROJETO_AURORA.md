# PROJETO AURORA 2.1
## Especificação Técnica Completa do Sistema Hi-Fi Passivo 2.1

---

## 1. Visão Geral

| Item | Valor |
|------|-------|
| Nome do Projeto | AURORA 2.1 |
| Tipo | Sistema Hi-Fi 2.1 Passivo |
| Configuração | 2 satélites + 1 subwoofer dual-câmara |
| Amplificação | Externa |
| Tipo de caixa | Selada (todos os módulos) |
| Acabamento | PU Preto Acetinado |
| Material | MDF Ultra Premium 18 mm (760 kg/m³) |
| Cola | PVA D3 Premium |
| Formato de documentação | A3 Horizontal (420 × 297 mm) |

---

## 2. Estrutura de Documentação

### Volume I — Satélites

| Código | Nome | Status no código |
|--------|------|:-----------------:|
| SAT-001 | Capa | IMPLEMENTADO |
| SAT-002 | Vistas ortográficas | IMPLEMENTADO |
| SAT-003 | Cortes A-A, B-B e C-C | IMPLEMENTADO |
| SAT-004 | Painel frontal (usinagem) | IMPLEMENTADO |
| SAT-005 | Travamento estrutural | IMPLEMENTADO |
| SAT-006 | Vista explodida | IMPLEMENTADO |
| SAT-007 | Lista de peças (BOM) | IMPLEMENTADO |
| SAT-008 | Plano de corte otimizado | IMPLEMENTADO |
| SAT-009 | Manual de montagem | IMPLEMENTADO |

### Volume II — Subwoofer

| Código | Nome | Status no código |
|--------|------|:-----------------:|
| SUB-001 | Especificação geral | IMPLEMENTADO |
| SUB-002 | Vistas ortográficas | IMPLEMENTADO |
| SUB-003 | Cortes A-A, B-B e C-C | IMPLEMENTADO |
| SUB-004 | Painel frontal (usinagem) | IMPLEMENTADO |
| SUB-005 | Travamento estrutural | IMPLEMENTADO |
| SUB-006 | Vista explodida | IMPLEMENTADO |
| SUB-007 | Lista de peças (BOM) | IMPLEMENTADO |

### Volume III — Memorial

| Código | Nome | Status no código |
|--------|------|:-----------------:|
| MEM-001 | Especificações técnicas | IMPLEMENTADO |
| MEM-002 | Materiais e fornecedores | IMPLEMENTADO |
| MEM-003 | Cabeamento e esquema elétrico | IMPLEMENTADO |
| MEM-004 | Posicionamento no ambiente | IMPLEMENTADO |
| MEM-005 | Checklist final e manutenção | IMPLEMENTADO |

---

## 3. Satélite S-165 (Caixa Selada)

### 3.1 Dimensões Externas

| Dimensão | Valor (mm) |
|----------|:----------:|
| Largura | 200 |
| Altura | 470 |
| Profundidade | 235 |

### 3.2 Painéis — Espessuras

| Painel | Espessura (mm) | Detalhe |
|--------|:---------------:|---------|
| Frente externa | 18 | MDF Ultra |
| Frente interna | 18 | MDF Ultra |
| Frente total (colada) | 36 | Duas chapas de 18 mm coladas |
| Fundo | 18 | Entre laterais |
| Laterais | 18 | Altura total 470 mm |
| Topo | 18 | Entre laterais |
| Base | 18 | Entre laterais |
| Travessa | 18 | Quatro janelas ovais |

### 3.3 Dimensões Internas

| Dimensão | Cálculo | Valor (mm) |
|----------|---------|:----------:|
| Largura interna | 200 - 2 × 18 | 164 |
| Altura interna | 470 - 2 × 18 | 434 |
| Profundidade interna | 235 - 36 - 18 | 181 |
| Volume útil aproximado | | ≈13 L |

### 3.4 Painel Frontal — Usinagem

#### Tweeter (1")
| Parâmetro | Valor |
|-----------|-------|
| Centro X | 100 mm (meio da largura) |
| Centro Y | 85 mm (borda superior) |
| Furo passante | Ø 74 mm |
| Rebaixo diâmetro | Ø 104 mm |
| Rebaixo profundidade | 5 mm |
| Parafusos | 4 × M4 (90°) |
| Chanfro traseiro | 45° |

#### Woofer (6.5")
| Parâmetro | Valor |
|-----------|-------|
| Centro X | 100 mm (meio da largura) |
| Centro Y | 225 mm (borda superior) |
| Furo passante | Ø 146 mm |
| Rebaixo diâmetro | Ø 176 mm |
| Rebaixo profundidade | 7 mm |
| Parafusos | 8 × M5 (45°) |
| Chanfro traseiro | 45°, ≈18 mm de largura |

#### Raios e distâncias

| Parâmetro | Valor |
|-----------|-------|
| Raio dos cantos | 8 mm (todos os cantos) |
| Distância woofer→lateral | ≈12 mm |
| Distância woofer→fundo caixa | ≈20 mm |
| Distância tweeter→topo | ≈43 mm |
| Centro a centro woofer↔tweeter | 140 mm |
| Eixo de simetria | Centralizado horizontalmente |

### 3.5 Travessa Estrutural (SAT-005)

| Parâmetro | Valor |
|-----------|-------|
| Largura | 164 mm (200 - 2×18) |
| Altura | 160 mm |
| Espessura | 18 mm |
| Janelas | 4 janelas ovais |
| Largura mínima nervura | 25 mm |
| Área livre | ≈68 % |
| Raios internos janelas | 10 mm |
| Posição vertical | 2/3 altura interna, atrás do woofer |
| Colagem | Topo a topo (sem encaixes) |
| Volume deslocado | ≈0,47 L |

### 3.6 Lista de Corte (SAT-007)

| Código | Peça | Qtde | Dimensões (mm) | Obs |
|--------|------|:----:|:---------------:|-----|
| P01 | Frente externa | 1 | 200 × 470 × 18 | Rebaixos transdutores |
| P02 | Frente interna | 1 | 200 × 470 × 18 | Furos passantes + chanfros |
| P03 | Fundo | 1 | 164 × 434 × 18 | Furo do borne |
| P04 | Lateral esquerda | 1 | 470 × 199 × 18 | Painel estrutural |
| P05 | Lateral direita | 1 | 470 × 199 × 18 | Painel estrutural |
| P06 | Topo | 1 | 164 × 199 × 18 | Entre laterais |
| P07 | Base | 1 | 164 × 199 × 18 | Entre laterais |
| P08 | Travessa estrutural | 2 | 164 × 160 × 18 | 4 janelas ovais |

### 3.7 Estimativas

| Parâmetro | Valor |
|-----------|-------|
| Área total MDF | 0,52 m² por caixa (par: 1,04 m²) |
| Volume MDF | ≈17 L |
| Peso MDF | ≈13 kg |
| Peso transdutores | ≈3 kg |
| Peso total estimado | ≈16 kg (com crossover) |

---

## 4. Subwoofer Dual 10" (Caixa Selada)

### 4.1 Dimensões Externas

| Dimensão | Valor (mm) |
|----------|:----------:|
| Largura | 620 |
| Altura | 420 |
| Profundidade | 340 |

### 4.2 Painéis — Espessuras

| Painel | Espessura (mm) | Detalhe |
|--------|:---------------:|---------|
| Frente externa | 18 | MDF Ultra |
| Frente interna | 18 | MDF Ultra |
| Frente total | 36 | Duas chapas coladas |
| Fundo | 18 | |
| Laterais | 18 | |
| Topo | 18 | |
| Base | 18 | |
| Divisória A | 18 | Metade da divisória dupla |
| Divisória B | 18 | Metade da divisória dupla |
| Travessas (4 peças) | 18 | 2 por câmara |

### 4.3 Dimensões Internas

| Dimensão | Cálculo | Valor (mm) |
|----------|---------|:----------:|
| Largura interna total | 620 - 2×18 | 584 |
| Largura por câmara | (584 - 36)/2 | 274 |
| Altura interna | 420 - 2×18 | 384 |
| Profundidade interna | 340 - 36 - 18 | 286 |
| Volume bruto por câmara | 274 × 384 × 286 | ≈30 L |
| Volume líquido por câmara | Após descontos (falante, travessas, borne, manta) | ≈26 L |

### 4.4 Painel Frontal — Usinagem

#### Subwoofer A e B (10")
| Parâmetro | Valor |
|-----------|-------|
| Centro A (esquerdo) | X = 155 mm, Y = 210 mm |
| Centro B (direito) | X = 465 mm, Y = 210 mm |
| Furo passante | Ø 235 mm |
| Rebaixo diâmetro | Ø 250 mm |
| Rebaixo profundidade | 7 mm |
| Parafusos | 8 × M5 |
| Distância centro a centro | 310 mm |
| Centro → lateral | 155 mm |
| Centro → borda | 210 mm |
| Chanfro traseiro | 45° |

### 4.5 Travamento Estrutural (SUB-005)

> **Tipo padrão: Window Brace** — o subwoofer dual 10" usa window braces (placa com furo circular para o ímã do driver). Cada placa ocupa toda a seção transversal da câmara (`chamber_width × internal_height`). Posicionamento no eixo de profundidade definido por `brace_strategy`.

| Parâmetro | Valor |
|-----------|-------|
| Tipo padrão | Window brace (`brace_type=window`) |
| Número de travessas | 2 (1 por câmara) |
| Largura da travessa | 274 mm (largura da câmara) |
| Altura da travessa | 384 mm (altura interna) |
| Espessura | 18 mm |
| Furo central | Para ímã do driver (Ø derivado do driver + folga) |
| Posição em profundidade | Estratégia `front` (default): ~25-37,5% da profundidade interna |

> **Window brace (alternativa configurável):** quando `brace_type=window`, a placa atravessa toda a altura/câmara com janela para o ímã do driver. A posição no eixo de profundidade é definida por `brace_strategy` (campo em `SubwooferSpec`, ajustável no diálogo avançado da GUI):
>
> | Estratégia | Fração da profundidade interna | Uso |
> |-----------|:---:|-----|
> | `front` (default) | 25% (frente simples) → 37,5% (frente dupla), contínua pela rigidez da frente (∝ t³) | Reforço do painel frontal atrás do driver; desloca-se para trás conforme a frente fica mais rígida |
> | `center` | 50% | Maximiza a rigidez global, reduzindo o maior vão |
> | `symmetric` | i/(n+1) — ex: 1/3 e 2/3 p/ 2 placas | Distribuição uniforme (recomendado com 2+ placas) |
> | `custom` | `brace_custom_fractions` | Frações explícitas (ex: `[0.25, 0.75]`) |
>
> Para 2+ placas por câmara, a posição é sempre distribuída em frações simétricas; a validação rejeita qualquer placa fora da cavidade interna.

### 4.6 Bornes

> **Seleção no nível SISTEMA**: o borne é configurado uma vez no perfil (aba Sistema da GUI, campo "Borne / Terminal do Sistema") e vale para **todas as caixas** do projeto — satélites, subwoofer, central e atmos. O diâmetro do furo passante no painel traseiro é derivado do catálogo de bornes selecionado. O Modo Avançado por caixa (`terminal_hole_diameter`) continua disponível como **furo customizado (override)** final. Sem borne no sistema, vale o borne por caixa do avançado (backward compat) ou o valor livre.

| Parâmetro | Valor |
|-----------|-------|
| Quantidade | 2 (um por câmara) |
| Posição Y | 70 mm acima da base |
| Posição X | Centralizado em cada câmara |
| Localização | Painel traseiro |
| Borne padrão do sistema | Banana duplo (Ø 47 mm) |

### 4.7 Lista de Peças (SUB-007)

| Código | Peça | Qtde | Dimensões (mm) |
|--------|------|:----:|:---------------:|
| P01 | Frente externa | 1 | 620 × 420 × 18 |
| P02 | Frente interna | 1 | 620 × 420 × 18 |
| P03 | Fundo | 1 | 584 × 384 × 18 |
| P04 | Lateral esquerda | 1 | 420 × 304 × 18 |
| P05 | Lateral direita | 1 | 420 × 304 × 18 |
| P06 | Topo | 1 | 584 × 304 × 18 |
| P07 | Base | 1 | 584 × 304 × 18 |
| P08–P09 | Travessas window (1–2) | 2 | 274 × 384 × 18 |
| P10 | Divisória A | 1 | 384 × 304 × 18 |
| P11 | Divisória B | 1 | 384 × 304 × 18 |

---

## 5. Acústica

### 5.1 Parâmetros Thiele-Small (Subwoofer 10", Bomber Upgrade PRO)

| Parâmetro | Valor |
|-----------|:-----:|
| Fs | 28 Hz |
| Vas | 67 L |
| Qts | 0,91 |
| Xmax | 9,5 mm |
| Re | 3,33 Ω |
| Potência | 400 W RMS |

### 5.2 Comportamento esperado

| Parâmetro | Alvo |
|-----------|:----:|
| Qtc | ≈1,65 |
| Tipo | Fechada (Home Theater / Impacto) |
| Frequência de ressonância (Fc) | 50,8 Hz |
| Frequência de corte (F3) | 35,0 Hz |
| Volume líquido/câmara | 29,29 L |

---

## 6. Cabeamento

| Trecho | Cabo | Comprimento |
|--------|------|:-----------:|
| Woofer ↔ crossover | OFC 2,5 mm² | Mínimo possível |
| Tweeter ↔ crossover | OFC 1,5 mm² | Mínimo possível |
| Borne ↔ crossover | OFC 2,5 mm² | Mínimo possível |
| Subwoofer A ↔ borne | OFC 2,5 mm² | Mínimo |
| Subwoofer B ↔ borne | OFC 2,5 mm² | Mínimo |

---

## 7. Sequência de Montagem (Satélite)

1. Base + laterais + fundo (pré-montagem sem cola; conferir esquadro)
2. Colagem estrutural (base, laterais, topo, fundo)
3. Instalar travessa pela abertura frontal
4. Colar frente dupla (previamente colada e usinada)
5. Lixamento (120 → 180 → 220 → 320)
6. Seladora (2 demãos, lixar 320 entre demãos)
7. Pintura PU Preta Acetinada (48 h de cura)
8. Instalar borne, crossover, manta, cabeamento
9. Instalar tweeter (torque uniforme, apertar em cruz)
10. Instalar woofer (torque uniforme, apertar em cruz)

### Controles de qualidade

- Diferença dimensional entre satélites: < 0,5 mm
- Diferença de massa: < 100 g
- Teste de estanqueidade (retorno lento e controlado)
- Teste de polaridade
- Varredura 50 Hz–20 kHz

---

## 8. Tolerâncias de Fabricação

| Operação | Tolerância |
|----------|:----------:|
| Corte linear | ±0,3 mm |
| Esquadro | ±0,5 mm |
| Rebaixo (profundidade) | ±0,2 mm |
| Diâmetro de usinagem | ±0,2 mm |
| Distância entre centros | ±0,2 mm |
| Posição da travessa (vertical) | ±1 mm |
| Largura da travessa | ±0,3 mm |

---

## 9. Materiais

| Material | Especificação |
|----------|---------------|
| MDF Ultra Premium | 18 mm, 760 kg/m³ |
| MDF frontal | 2 × 18 mm coladas = 36 mm |
| MDF divisória SUB | 2 × 18 mm coladas = 36 mm |
| Cola | PVA D3 Premium, aplicação contínua |
| Manta acústica | Poliéster 40 mm |
| Parafusos woofer | Porcas-garra M5 |
| Parafusos tweeter | Porcas-garra M4 |
| Acabamento | PU Preto Acetinado |
| Primer | Primer PU |

---

## 10. Aproveitamento de Chapa

- Chapa padrão: 2750 × 1830 mm (≈5,03 m²)
- Área necessária (sistema completo 2.1): ≈2,93 m² (bruta, sem kerf)
- Aproveitamento: ≈58% (varia conforme otimizador de nesting)
- Uma chapa é suficiente para um sistema completo + sobras

---

## 11. Glossário de Abreviações

| Abreviação | Significado |
|------------|-------------|
| SAT | Satélite |
| SUB | Subwoofer |
| MEM | Memorial |
| BOM | Bill of Materials (lista de peças) |
| MDF | Medium Density Fiberboard |
| PU | Poliuretano |
| PVA | Acetato de polivinila |
| OFC | Oxygen-Free Copper (cobre livre de oxigênio) |
| RMS | Root Mean Square |
| T/S | Thiele-Small (parâmetros do alto-falante) |
| Qtc | Fator de qualidade do sistema fechado |
| Vas | Volume equivalente do alto-falante |
| Fs | Frequência de ressonância do alto-falante |
| Xmax | Excursão linear máxima do cone |

---

## 12. Changelog / Revisões

| Revisão | Data | Autor | Descrição |
|---------|:----:|-------|-----------|
| A | 2026 | Walter + GPT-5.5 | Revisão inicial — geometria congelada |
| - | 2026 | AuroraCAD | Versão computacional da documentação |
| B | 2026 | AuroraCAD | Seções de filosofia modular e timbre matching |
| D | 2026 | AuroraCAD | C-100: atualizado para o midwoofer 6.5" BOMBER6-100-4 (timbre matching perfeito com satélites), altura 210 mm, Y=105 mm, volume ≈9.8 L; adicionado suporte opcional a layout MTM (2× 4") via Modo Avançado |

---

## 13. Filosofia de Projeto — Modularidade e Timbre Matching

### 13.1 Conceito

O projeto Aurora adota a filosofia de **timbre matching** como princípio fundamental de design: todas as caixas do sistema (exceto o subwoofer) compartilham **exatamente os mesmos drivers**, garantindo resposta de frequência, sensibilidade e dispersão uniformes entre todos os canais.

### 13.2 Drivers compartilhados

| Componente | Satélite S-165 | Canal Central C-100 | Surround (futuro) | Atmos (futuro) |
|------------|:--------------:|:-------------------:|:------------------:|:--------------:|
| Midwoofer | BOMBER6-100-4 | BOMBER6-100-4 | BOMBER6-100-4 | BOMBER6-100-4 |
| Tweeter | DC28F-8 | DC28F-8 | DC28F-8 | DC28F-8 |
| Subwoofer | — | — | — | — |

### 13.3 Por que timbre matching é importante

Em sistemas multicanal, sons transitam continuamente entre caixas (ex: um carro passando da esquerda para a direita, diálogos movendo-se entre central e frontais). Se as caixas tiverem timbres diferentes, o cérebro percebe uma **descontinuidade sonora** — a voz parece "fanhosa" na central e "encorpada" na frontal.

O timbre matching elimina esse problema: todos os canais soam idênticos, criando uma **cena sonora contínua e coesa**.

### 13.4 Estratégia de expansão (futuro)

Para expandir o sistema 2.1 para 5.1, 7.1 ou 7.1.4 Atmos:

1. **Surrounds** — usar o mesmo gabinete do satélite S-165 (ou variante reduzida, mantendo os mesmos drivers)
2. **Atmos** — gabinete reduzido (ex: S-100, ≈160×250×180 mm) com os mesmos BOMBER6-100-4 + DC28F-8
3. **Subwoofer** — permanece como projeto independente com driver dedicado BOMBER10-4

Essa abordagem segue a filosofia de fabricantes de alto nível (KEF Reference, JBL Synthesis, Genelec, Revel, Perlisten), que usam linhas completas com drivers idênticos em todos os canais.

### 13.5 Desvio do padrão comercial

Diferente de sistemas comerciais que usam caixas centrais horizontais com arranjo MTM (Midwoofer-Tweeter-Midwoofer) — que sofrem de **lobing vertical** e interferência fora do eixo — o Aurora utiliza um design lado a lado no canal central (woofer à esquerda, tweeter à direita), preservando a dispersão e evitando os artefatos típicos de centrais horizontais convencionais.

---

## 14. Canal Central — Design Horizontal

### 14.1 Justificativa

O canal central é tradicionalmente horizontal por razões **físicas e não acústicas**: precisa caber abaixo ou acima de uma TV/tela sem obstruir a imagem. O Aurora segue essa convenção, mas com uma abordagem que minimiza as limitações acústicas típicas.

### 14.2 Configuração (woofer + tweeter lado a lado)

Diferente da maioria das centrais comerciais que usam o arranjo **MTM** (Midwoofer-Tweeter-Midwoofer) — que cria interferência destrutiva ("lobing") na dispersão horizontal fora do eixo — o Aurora C-100 posiciona:

- **Woofer** no centro X = 140 mm (lado esquerdo da frente)
- **Tweeter** no centro X = 280 mm (lado direito da frente)
- Ambos no mesmo Y = 105 mm (verticalmente centrados na altura de 210 mm)

Isso elimina o lobing horizontal característico de arranjos MTM simétricos. Pessoas sentadas nas laterais do sofá ouvem os diálogos com a mesma clareza de quem está no centro.

### 14.3 Compartilhamento de drivers

O canal central usa **exatamente os mesmos drivers** do satélite S-165:

| Driver | Modelo | Satélite | Central |
|--------|--------|:--------:|:-------:|
| Midwoofer 6.5" | BOMBER6-100-4 | ✅ | ✅ |
| Tweeter 1" | DC28F-8 | ✅ | ✅ |

Isso garante timbre idêntico entre central e frontais — o ideal acústico para diálogos naturais e contínuos.

### 14.4 Especificações do gabinete C-100

| Parâmetro | Valor |
|-----------|:-----:|
| Largura | 420 mm |
| Altura | 210 mm |
| Profundidade | 200 mm |
| Volume interno | ≈9,8 L |
| Peso estimado | 7,5 kg |
| Drivers | 1× BOMBER6-100-4 + 1× DC28F-8 (ou MTM 2× 4" opcional) |
| Tipo | Selada |
| Travessa | Não possui (gabinete compacto) |

---

*Documento gerado automaticamente a partir do código-fonte e das especificações do projeto.*
