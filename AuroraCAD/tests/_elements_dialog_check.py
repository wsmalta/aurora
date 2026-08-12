"""Check script do popup "Ajustar" em /elements (preview 3D de elementos).

Executado num PROCESSO proprio (via tests/test_gui_elements.py), porque o
harness user_simulation vaza estado ("NiceGUI has already been started")
quando um dialog e aberto — chaining de varias simulacoes no mesmo processo
fica inutilizavel. Este script roda o gui.py uma unica vez e sai com codigo 0
em sucesso, 1 em qualquer falha.
"""
import asyncio
import sys
import tempfile
from pathlib import Path

from nicegui import ElementFilter, ui
from nicegui.events import GenericEventArguments, handle_event
from nicegui.storage import Storage
from nicegui.testing.user_simulation import user_simulation

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
Storage.path = Path(tempfile.mkdtemp(prefix='aurora-elements-check-'))

GUI = Path(__file__).resolve().parent.parent / 'gui.py'


def _descendants(el):
    for slot in el.slots.values():
        for child in slot.children:
            yield child
            yield from _descendants(child)


def _tune_button_for_driver(user, driver_label):
    with user._client:
        for c in ElementFilter(kind=ui.card):
            labels = [d for d in _descendants(c) if isinstance(d, ui.label)]
            if not any(getattr(l, 'text', '') == driver_label for l in labels):
                continue
            for d in _descendants(c):
                if isinstance(d, ui.button) and getattr(d, 'props', {}).get('icon') == 'tune':
                    return d
    raise AssertionError(f'tune button for driver "{driver_label}" not found')


def _segmented_toggle(user, title):
    with user._client:
        for d in ElementFilter(kind=ui.dialog):
            if not d.value:
                continue
            els = list(_descendants(d))
            for i, e in enumerate(els):
                if isinstance(e, ui.label) and getattr(e, 'text', '') == title:
                    for nxt in els[i + 1:]:
                        if isinstance(nxt, ui.toggle):
                            return nxt
    raise AssertionError(f'toggle after "{title}" not found')


def _fire_click(user, btn):
    with user._client:
        for listener in btn._event_listeners.values():
            if listener.type == 'click':
                handle_event(listener.handler,
                             GenericEventArguments(sender=btn, client=user.client, args={}))
                return
    raise AssertionError('button sem listener de click')


def _dialog_open(user):
    with user._client:
        for d in ElementFilter(kind=ui.dialog):
            if d.value:
                return d
    return None


async def _run_checks():
    async with user_simulation(main_file=str(GUI)) as user:
        ui.notify = lambda *a, **k: None
        ui.run_javascript = lambda *a, **k: None  # sem browser; evita escritas de storage
        await user.open('/elements')
        await user.should_see('Modelos 3D de Drivers e Componentes')

        # 1) BOMBER10-4 tem STEP real em models/step_elements/
        _fire_click(user, _tune_button_for_driver(user, '10" Upgrade PRO 400W (1.04.149)'))
        await asyncio.sleep(0.4)
        dlg = _dialog_open(user)
        assert dlg is not None, 'dialog não abriu para elemento com modelo'
        toggle = _segmented_toggle(user, 'Fonte do modelo 3D')
        assert toggle.value == 'stl', 'com modelo real deve iniciar em "STL do projeto"'
        assert list(toggle.options) == ['generic', 'stl'], \
            'com modelo real deve oferecer "Imagem genérica" e "STL do projeto"'
        await user.should_see('Salvar')
        dlg.close()
        await asyncio.sleep(0.3)

        # 2) DC28F-8 (tweeter) não tem modelo STEP/STL carregado
        _fire_click(user, _tune_button_for_driver(user, 'DC28F-8'))
        await asyncio.sleep(0.4)
        dlg2 = _dialog_open(user)
        assert dlg2 is not None, 'dialog não abriu para elemento sem modelo'
        assert dlg2 is not dlg, 'o segundo clique deve abrir um novo dialog'
        toggle2 = _segmented_toggle(user, 'Fonte do modelo 3D')
        assert toggle2.value == 'generic', 'sem modelo deve iniciar em "Imagem genérica"'
        assert list(toggle2.options) == ['generic'], \
            'não deve oferecer "STL do projeto" sem modelo'
        await user.should_see('placeholder paramétrico')
        await user.should_see('Salvar')

        # drena escritas de storage pendentes para o teardown não falhar no WinError 145
        await asyncio.sleep(1.0)


def main():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        try:
            loop.run_until_complete(_run_checks())
        except OSError as e:
            # Quirk conhecido do harness: buffer de storage deixa um
            # storage-*.json.tmp em voo durante o reset (WinError 145). As
            # asserções já rodaram dentro do contexto — segue como sucesso.
            if getattr(e, 'winerror', None) != 145:
                raise
    finally:
        loop.close()
    print('ELEMENTS_DIALOG_CHECK_OK')


if __name__ == '__main__':
    main()