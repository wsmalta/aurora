"""Smoke test da página /prices (edição de preços de projeto).

Valida o render da página e a presença dos itens padrão (MDF, ferragens,
acabamento). A persistência é coberta pelos testes de TestPriceDb em
test_exporters.py. Roda o gui.py como main file do NiceGUI (harness
user_simulation, sem navegador).
"""
import asyncio
import tempfile
from pathlib import Path

from nicegui import ui
from nicegui.storage import Storage
from nicegui.testing.user_simulation import user_simulation

from config.price_db import ensure_default_prices

Storage.path = Path(tempfile.mkdtemp(prefix='aurora-prices-test-'))

GUI = Path(__file__).resolve().parent.parent / 'gui.py'


def test_prices_page_render():
    async def run():
        async with user_simulation(main_file=str(GUI)) as user:
            ui.notify = lambda *a, **k: None
            ensure_default_prices()
            await user.open('/prices')
            await user.should_see('Preços de Projeto')
            await user.should_see('MDF Ultra Premium 18mm')
            await user.should_see('Ferragens & Acessórios')
            await user.should_see('Acabamento (Seladora & PU Acetinado)')
            await user.should_see('Restaurar padrões')
            # drena escritas de storage pendentes para o teardown não falhar no WinError 145
            await asyncio.sleep(0.4)

    asyncio.run(run())
