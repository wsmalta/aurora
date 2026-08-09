# AuroraCAD — Workflow de Desenvolvimento

> Documento vivo para continuidade entre sessões.  
> Atualize este arquivo ao concluir ou iniciar cada item.

**Projeto:** Aurora 2.1 — Sistema Hi-Fi 2.1 passivo  
**Versão:** 0.5.0  
**Última atualização:** 2026-07-27  
**Testes:** `pytest tests/ -v` → **121 passing**

---

## Status geral

| Indicador | Valor |
|-----------|-------|
| Testes | `pytest tests/ -v` — 121 passed |
| Pipeline completo | `python aurora.py all` |
| Interface web | `python gui.py` → http://localhost:8080 |
| Progresso estimado | ~100% — maduro com GUI completa |

---

## Funcionalidades implementadas nesta versão

### Fase 2 — Sistema de Configuração de Desenhos
- 5 dataclasses de estilo: `CutPlanStyle`, `OrthoStyle`, `SectionStyle`, `ExplodedStyle`, `TechnicalStyle`
- Perfis (`ProjectProfile`) salvam todos os estilos
- SVG exporters (`svg_from_ortho`, `svg_from_section`, `svg_from_exploded`, `prancha_svg`) aceitam `style` opcional
- Página `/configure` com 5 abas (Corte, Vistas, Cortes, Explodida, Técnico) com previews ao vivo + zoom/pan
- Color pickers visuais no lugar de inputs hex

### Fase 3 — Planta de Corte Interativa
- Painéis arrastáveis na aba Corte (modo Manual)
- Validação de overlap — reposicionamento é revertido se detectada colisão
- Botão "Auto-otimizar" para re-otimizar o nesting após edição manual
- Renderização SVG com atributos `data-*` para interatividade JS (zoom/pan + drag convivem)

### Fase 4 — UX
- Modo claro/escuro com toggle na sidebar + persistência via `app.storage.user`
- Busca/filtro no visualizador (por nome, ordenação nome/ext/tipo)
- Atalhos de teclado: Ctrl+Enter (executar), Ctrl+0 (reset zoom), Ctrl+F (busca), Ctrl+S (salvar)
- Exportação em lote com seletor de perfil na página Gerar
- Notificações toast para atalhos
- Fallback visual em caso de erro no preview
- Spinner de progresso na exportação

---

## Estrutura de saída (`output/`)

```
output/
├── satelites/     SAT-001…011 (incl. relatório técnico)
├── subwoofer/     SUB-001…011 (incl. relatório técnico)
├── general/       GEN-001…004 (GEN-004 índice completo)
├── memorial/      MEM-001…005
├── combinado/     SISTEMA-001…006 (incl. STEP)
├── step/          Modelos 3D STEP
└── stl/           Modelos 3D STL
```

---

## Comandos

```powershell
cd AuroraCAD
.\venv\Scripts\Activate.ps1

# CLI
python aurora.py all      # tudo
python aurora.py sat      # satélites
python aurora.py sub      # subwoofer
python aurora.py gen      # GEN-001…004
python aurora.py mem      # MEM-001…005
python aurora.py sistema  # planta combinada + STEP
python aurora.py info     # resumo técnico
python aurora.py step     # exporta modelos 3D STEP
python aurora.py stl      # exporta modelos 3D STL

# GUI
python gui.py             # http://localhost:8080

# Testes
python -m pytest tests/ -v
```
