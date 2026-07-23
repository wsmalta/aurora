# AuroraCAD

Sistema paramétrico de projeto e documentação para o **Projeto Aurora 2.1** — caixas acústicas Hi-Fi 2.1 passivas (2 satélites + 1 subwoofer dual 10").

Gera desenhos técnicos (SVG, DXF, PDF), planta de corte MDF, análise acústica e memorial de fabricação.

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

## Uso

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
python -m pytest tests/ -v
```

## Estrutura

| Pasta | Conteúdo |
|-------|----------|
| `config/` | Especificações mestras (dimensões) |
| `models/` | Modelos de caixa (satélite, subwoofer) |
| `core/` | Cabinet base, painéis, CAD 3D |
| `drawings/` | Geradores de pranchas |
| `exporters/` | SVG, DXF, PDF, BOM, relatório |
| `acoustic/` | Cálculo de caixa selada |
| `cut_plan/` | Otimização de nesting MDF |
| `tests/` | Testes automatizados |

## Continuidade do desenvolvimento

Veja **[WORKFLOW.md](WORKFLOW.md)** para status detalhado, checklist e log de sessões.
