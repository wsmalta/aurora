# AuroraCAD

Sistema paramétrico de projeto e documentação para o **Projeto Aurora 2.1** — caixas acústicas Hi-Fi 2.1 passivas (2 satélites + 1 subwoofer dual 10").

Gera desenhos técnicos (SVG, DXF, PDF), planta de corte MDF interativa, análise acústica e memorial de fabricação.

## Requisitos

- Python 3.12+
- Windows / Linux / macOS

## Instalação

```powershell
cd AuroraCAD
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install pytest black   # desenvolvimento (opcional)
```

## Uso — Interface Web (recomendado)

```powershell
python gui.py
# Abre http://localhost:8080
```

### Páginas principais

| Rota | Funcionalidade |
|------|----------------|
| `/` | Dashboard com perfil ativo, gerar tudo |
| `/generate` | Gerar documentos (individual ou lote) |
| `/configure` | Ajustar estilos de desenho com preview ao vivo |
| `/viewer` | Visualizar SVGs/PNGs com zoom e pan |
| `/profiles` | Gerenciar perfis de projeto |
| `/drivers` | Gerenciar banco de drivers |
| `/presets` | Aplicar presets predefinidos |

### Atalhos de teclado

| Atalho | Ação |
|--------|------|
| Ctrl+Enter | Executar gerador |
| Ctrl+0 | Resetar zoom |
| Ctrl+F | Focar busca |
| Ctrl+S | Salvar |

## Uso — CLI

```powershell
python aurora.py all       # Gera toda a documentação
python aurora.py sat       # Satélites
python aurora.py sub       # Subwoofer
python aurora.py gen       # Documentos gerais (GEN-001…004)
python aurora.py mem       # Memorial (MEM-001…005)
python aurora.py sistema   # Planta de corte combinada
python aurora.py info      # Resumo técnico no terminal
```

Saída em `output/` (satélites, subwoofer, general, memorial, combinado).

## Testes

```powershell
python -m pytest tests/ -v    # 121 testes
```

## Estrutura

| Pasta | Conteúdo |
|-------|----------|
| `config/` | Especificações mestras (dimensões) |
| `models/` | Modelos de caixa (satélite, subwoofer, canal central) |
| `core/` | Cabinet base, painéis, CAD 3D |
| `drawings/` | Geradores de pranchas SAT, SUB, GEN, MEM, SISTEMA |
| `exporters/` | SVG, DXF, PDF, BOM, relatório técnico |
| `acoustic/` | Cálculo de caixa selada, resposta em frequência |
| `cut_plan/` | Otimização de nesting MDF com drag & drop interativo |
| `gui.py` | Interface web NiceGUI (todas as funcionalidades acima) |
| `tests/` | 121 testes automatizados |

## Continuidade do desenvolvimento

Veja **[WORKFLOW.md](WORKFLOW.md)** para status detalhado e log de sessões.
