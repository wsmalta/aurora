"""Smoke test da aba de Preços na página de Componentes (rota /drivers).

Após a unificação de hubs (sessão 178), a antiga página /prices redireciona
para /drivers e os preços vivem na aba PREÇOS. Este teste valida o render da
aba, a presença dos itens granulares e o fluxo de Editar (popup com nome do
item + input do preço + Salvar/Cancelar). A persistência é coberta pelos
testes de TestPriceDb em test_exporters.py. Roda o gui.py como main file do
NiceGUI (harness user_simulation, sem navegador).
"""
import asyncio
import tempfile
from pathlib import Path

from nicegui import ElementFilter, ui
from nicegui.events import GenericEventArguments, handle_event
from nicegui.storage import Storage
from nicegui.testing.user_simulation import user_simulation

from config.price_db import ensure_default_prices

Storage.path = Path(tempfile.mkdtemp(prefix='aurora-prices-test-'))

GUI = Path(__file__).resolve().parent.parent / 'gui.py'


def _descendants(el):
    for slot in el.slots.values():
        for child in slot.children:
            yield child
            yield from _descendants(child)


def _button_by_label(user, label):
    with user._client:
        for b in ElementFilter(kind=ui.button):
            if getattr(b, 'props', {}).get('label') == label:
                return b
    raise AssertionError(f'button "{label}" not found')


def _price_card_edit_button(user, price_label):
    """Retorna o botão edit dentro do card de preço cujo label casa ``price_label``."""
    with user._client:
        for c in ElementFilter(kind=ui.card):
            labels = [d for d in _descendants(c) if isinstance(d, ui.label)]
            if not any(getattr(l, 'text', '') == price_label for l in labels):
                continue
            for d in _descendants(c):
                if isinstance(d, ui.button) and getattr(d, 'props', {}).get('icon') == 'edit':
                    return d
    raise AssertionError(f'edit button for price "{price_label}" not found')


def _fire_click(user, btn):
    with user._client:
        for listener in btn._event_listeners.values():
            if listener.type == 'click':
                handle_event(listener.handler,
                             GenericEventArguments(sender=btn, client=user.client, args={}))
                return
    raise AssertionError('button sem listener de click')


def _input_in_dialog(user):
    with user._client:
        for d in ElementFilter(kind=ui.dialog):
            inputs = [i for i in _descendants(d) if isinstance(i, ui.input)]
            if inputs:
                return d, inputs[0]
    raise AssertionError('dialog with input not found')


def test_prices_page_render():
    async def run():
        async with user_simulation(main_file=str(GUI)) as user:
            ui.notify = lambda *a, **k: None
            ensure_default_prices()
            await user.open('/drivers')
            await user.should_see('Preços e Insumos do Projeto')
            await user.should_see('MDF Ultra Premium 18mm')
            await user.should_see('Acabamento (Seladora & PU Acetinado)')
            await user.should_see('Borne bananeira duplo')
            await user.should_see('Parafuso M4 (tweeter)')
            await user.should_see('Bucha americana M6')
            await user.should_see('Manta poliéster 40 mm')
            await user.should_see('Fibra de poliéster siliconada')
            await user.should_see('PPTC 5A 72V')
            await user.should_see('PPTC 2.5A 72V')
            # Botão Restaurar padrões removido; fluxo de edição via popup
            await user.should_not_see('Restaurar padrões')
            # Abre o popup de edição do card "Acabamento (Seladora & PU Acetinado)"
            # (primeiro na ordem alfabética) — o botão edit é localizado DENTRO
            # do card de preço correspondente, não o primeiro edit do DOM.
            _fire_click(user, _price_card_edit_button(user, 'Acabamento (Seladora & PU Acetinado)'))
            await asyncio.sleep(0.3)
            dialog, inp = _input_in_dialog(user)
            assert dialog.value is True
            assert inp.value == '90,00'  # Acabamento R$ 90.00
            # Cancela sem salvar
            _fire_click(user, _button_by_label(user, 'Cancelar'))
            await asyncio.sleep(0.3)
            assert dialog.value is False
            # drena escritas de storage pendentes para o teardown não falhar no WinError 145
            await asyncio.sleep(0.4)

    asyncio.run(run())