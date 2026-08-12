"""Smoke test do popup "Ajustar" em /elements (preview 3D de elementos).

Roda o checklist `tests/_elements_dialog_check.py` num processo separado:
o harness user_simulation vaza estado quando um dialog é aberto, então
múltiplas simulações de gui.py no mesmo processo quebram os testes seguintes
("NiceGUI has already been started"). Num subprocesso a simulação é única e
o resultado é verificado pelo exit code + marcador de sucesso.
"""
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / '_elements_dialog_check.py'


def test_adjust_dialog_model_source_options():
    proc = subprocess.run(
        [sys.executable, str(SCRIPT)],
        capture_output=True, text=True, encoding='utf-8', errors='replace',
        timeout=180,
    )
    assert proc.returncode == 0, (
        f'script de verificação falhou (exit {proc.returncode})\n'
        + proc.stdout[-3000:]
        + proc.stderr[-3000:]
    )
    assert 'ELEMENTS_DIALOG_CHECK_OK' in proc.stdout