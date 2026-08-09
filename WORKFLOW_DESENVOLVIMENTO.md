# Workflow de Desenvolvimento — AuroraCAD

## Fase 1 — Concluído
- [x] Planta de corte otimizada (rectpack) + DXF
- [x] Exportação SVG, PNG e PDF visual
- [x] Visualizador com zoom + pan + scroll
- [x] Parâmetros ajustáveis (fontes, cores, espaçamento, papel, opacidade, traço)
- [x] Persistência por perfil
- [x] Exportação da configuração em SVG/PNG/PDF
- [x] 4 esquemas de cor + inputs individuais

## Fase 2 — Configuração geral dos desenhos

### 2.1 DrawingConfig universal
- [ ] Criar `DrawingConfig` geral com parâmetros compartilhados por todos os tipos de desenho (fonte padrão, escala, margens, cores de layer)
- [ ] Estender `CutPlanStyle` para usar o config geral como base
- [ ] Criar `OrthoStyle`, `SectionStyle`, `ExplodedStyle`, `ManualStyle` em `drawings/config.py`
- [ ] Refatorar geradores para aceitar seus respectivos `*Style`
- [ ] Adicionar persistência no perfil (`profile.cutplan_style`, `profile.ortho_style`, etc.)

### 2.2 Configurador universal na GUI
- [ ] Página `/configure` com abas: "Corte" | "Vistas" | "Cortes" | "Explodida" | "Manual"
- [ ] Cada aba carrega o `*Style` correspondente
- [ ] Preview da vista ortográfica com parâmetros ajustáveis

## Fase 3 — Interatividade avançada

### 3.1 Preview com zoom/pan no configurador
- [ ] Replicar o sistema de zoom/pan (JS) do `/viewer` para o `/configure`
- [ ] Sincronizar slider de zoom com o estado do JS

### 3.2 Reposicionar painéis (drag & drop)
- [ ] JS: detectar drag em retângulo do SVG, atualizar posição
- [ ] Backend: receber nova posição, validar overlap
- [ ] Re-renderizar SVG com painel reposicionado
- [ ] Opção "Auto-otimizar" vs "Manual"

### 3.3 Color picker visual
- [ ] Substituir inputs hex por seletor de cor com paleta
- [ ] Preview da cor em tempo real

## Fase 4 — Experiência do usuário

### 4.1 Modo claro/escuro
- [ ] Botão de toggle na sidebar
- [ ] Definir variáveis CSS para ambos os temas
- [ ] Persistir preferência

### 4.2 Busca/filtro no visualizador
- [ ] Input de busca por nome de arquivo
- [ ] Filtro por extensão (.svg, .png, .pdf, .dxf)
- [ ] Ordenação (nome, data, tamanho)

### 4.3 Atalhos de teclado
- [ ] `/viewer`: Ctrl+0 (reset), Ctrl+scroll (zoom), setas (pan)
- [ ] `/configure`: Ctrl+Enter (atualizar), Ctrl+S (salvar perfil)
- [ ] Global: ? (mostrar atalhos)

### 4.4 Exportação em lote
- [ ] Botão "Exportar todos" no configurador (SVG + PNG + PDF)
- [ ] Opção de nome/pasta personalizada

## Fase 5 — Polimento

### 5.1 Performance
- [ ] Debounce no preview do configurador (evitar regenerar a cada tecla)
- [ ] Cache de planos de corte (evitar re-otimizar ao mudar só cor)

### 5.2 Testes
- [ ] Testes para `_render_cutplan_svg` com diferentes estilos
- [ ] Testes de integração GUI (NiceGUI)
- [ ] Testes de regressão para todos os formatos de exportação

### 5.3 Documentação
- [ ] README com screenshots da GUI
- [ ] Guia de uso do configurador
- [ ] Documentação dos parâmetros de estilo

---

**Próximo passo:** 2.1 — Criar `DrawingConfig` universal e refatorar `_render_cutplan_svg`.
