# MANUAL DE PROJETO DE CAIXAS ACÚSTICAS COM AURORA 2.1 / AURORACAD
## Guia Prático: Da Escolha dos Drivers ao Projeto Executivo Completo

---

## 1. Filosofia de Projeto: Do Driver para a Caixa

No desenvolvimento de sistemas Hi-Fi passivos de alta performance com o **AuroraCAD**, a premissa fundamental é **o alto-falante (driver) dita as regras**. 

Tentar adaptar drivers a uma caixa de tamanho arbitrário resulta em compromissos acústicos inaceitáveis. O fluxo de projeto correto — e adotado por este aplicativo — parte da seguinte ordem lógica:
1. **Seleção criteriosa dos transdutores** (Tweeters, Woofers, Subwoofers) com base em suas características eletroacústicas (Parâmetros Thiele-Small).
2. **Definição da topologia do sistema** (2.0, 2.1, 5.1, etc.).
3. **Cálculo do volume ideal de câmara** para otimizar o fator de qualidade do sistema ($Q_{tc}$) e a extensão de graves ($F_3$).
4. **Dimensionamento mecânico e estrutural** do gabinete (espessura de painéis, travessas internas, reforços).
5. **Geração automatizada da documentação técnica** (vistas ortográficas, cortes, usinagem do painel frontal, BOM e plano de corte otimizado).

---

## 2. Passo a Passo para Criação e Definição do Projeto

### Passo 1 — Escolha dos Drivers e Coleta de Parâmetros
Antes de tocar em qualquer linha de código ou desenho:
* Defina o objetivo do sistema (ex: Sistema Hi-Fi 2.1 composto por 2 satélites S-165 e 1 subwoofer dual 10").
* Selecione os modelos dos alto-falantes no banco de dados (`acoustic/driver_db.py`) ou insira seus parâmetros Thiele-Small ($T/S$):
  * **$F_s$** (Frequência de ressonância)
  * **$V_{as}$** (Volume equivalente)
  * **$Q_{ts}$** (Fator de qualidade total)
  * **$X_{max}$** (Excursão linear)
  * **$R_e$** (Resistência da bobina)
  * **Potência RMS e Impedância**

### Passo 2 — Definição do Tipo de Caixa e Volume Líquido ($V_b$)
Para caixas seladas (adotadas nos gabinetes do Aurora):
* Com base no $V_{as}$ e $Q_{ts}$ do woofer/subwoofer, determine o volume interno da câmara ($V_b$) que resulte em um $Q_{tc}$ alvo (geralmente entre $0.70$ e $0.80$ para um compromisso ideal entre resposta transiente e extensão de graves).
* O aplicativo realiza os cálculos acústicos automaticamente em `acoustic/calculator.py`, exibindo a frequência de corte ($F_3$) e a curva de resposta estimada.

### Passo 3 — Dimensionamento Estrutural e Materiais
Com o volume interno definido, projetamos a geometria externa considerando as espessuras dos painéis:
* **Material padrão:** MDF Ultra Premium (densidade de $760\text{ kg/m}^3$, espessura de $18\text{ mm}$).
* **Paredes duplas:** Painéis frontais e divisórias críticas utilizam chapas coladas de $2 \times 18\text{ mm} = 36\text{ mm}$ para eliminar vibrações e ressonâncias parasitas do baffle dianteiro.
* **Travamento interno (Braces):** Inclusão de travessas estruturais com janelas ovais ou retangulares posicionadas em $1/3$ e $2/3$ da altura interna para rigidez máxima sem estrangular o volume útil.

### Passo 4 — Usinagem do Painel Frontal (Baffle)
A usinagem detalhada da frente é o ponto crítico da montagem mecânica:
* **Furos passantes** para a fixação do corpo do transdutor.
* **Rebaixos (recess)** com profundidade exata (ex: $5\text{ mm}$ a $7\text{ mm}$) para embutir o chassi do alto-falante, garantindo faceamento perfeito.
* **Chanfros traseiros (45°):** Essenciais para aliviar a compressão de ar traseira no dorso do cone do woofer/tweeter.
* **Furação para parafusos:** Padrão PCD (Pitch Circle Diameter) com porcas-garra M4/M5.

### Passo 5 — Documentação Executiva e Otimização de Corte
Através do **AuroraCAD**, o projeto é transformado em documentação técnica pronta para fabricação:
* **Pranchas A3 Horizontal:** Vistas ortográficas, cortes longitudinais e transversais (A-A e B-B), vista explodida com numeração de peças (BOM).
* **Lista de Peças (BOM):** Relatório consolidado de painéis de MDF, ferragens e transdutores.
* **Plano de Corte (Nesting):** Otimização do aproveitamento de chapa de MDF ($2750 \times 1850\text{ mm}$) utilizando o algoritmo `rectpack`, com suporte a arraste interativo, rotação (Ctrl+Click) e snap magnético.

### Passo 6 — Montagem, Acabamento e Testes
1. **Pré-montagem a seco** de base, laterais, topo e fundo para conferência de esquadro.
2. **Colagem estrutural** com PVA D3 Premium e grampos de aperto.
3. **Instalacao das travessas** estruturais internas.
4. **Colagem e usinagem da frente dupla**.
5. **Lixamento progressivo** ($120 \rightarrow 180 \rightarrow 220 \rightarrow 320$) e aplicação de fundo selador PU.
6. **Pintura final** em PU Preto Acetinado.
7. **Instalação elétrica:** Cabeamento em cobre livre de oxigênio (OFC), bornes e rede de crossover.
8. **Fixação final** dos drivers com torque em cruz e teste de estanqueidade e varredura de frequência ($50\text{ Hz} - 20\text{ kHz}$).

---
*Manual gerado para o ecossistema AuroraCAD 2.1.*
