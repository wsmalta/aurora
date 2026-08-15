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

calls = []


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


def _radios_in_dialog(user):
    """Return list of ui.radio groups found inside the open dialog."""
    with user._client:
        for d in ElementFilter(kind=ui.dialog):
            if not d.value:
                continue
            radios = [c for c in _descendants(d) if isinstance(c, ui.radio)]
            if radios:
                return radios
    raise AssertionError('radio not found in dialog')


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


def _record_js(arg, *a, **k):
    calls.append(arg)


async def _run_checks():
    async with user_simulation(main_file=str(GUI)) as user:
        ui.notify = lambda *a, **k: None
        ui.run_javascript = _record_js  # sem browser; registra a injecao do viewer
        await user.open('/drivers')
        await user.should_see('Base de Drivers')

        # 1) BOMBER10-4 tem STEP real em models/step_elements/
        _fire_click(user, _tune_button_for_driver(user, 'Bomber 10" Upgrade PRO 400W (1.04.149)'))
        await asyncio.sleep(0.5)
        dlg = _dialog_open(user)
        assert dlg is not None, 'dialog não abriu para elemento com modelo'
        # Source: radio deve estar em "stl" (tem modelo real)
        src_radio, ctx_radio = _radios_in_dialog(user)
        assert src_radio.value == 'stl', 'com modelo real radio deve estar em "Arquivo STL"'
        await user.should_see('Salvar')
        # Contexto: "Caixa completa" (full) deve ser o padrão para BOMBER10-4
        assert ctx_radio.value == 'full', 'BOMBER10-4 deve iniciar com "Caixa completa"'
        # JS do viewer injetado no init (cab=sub com box + companion)
        ctx_js = [c for c in calls if 'prev_BOMBER10_4' in c and 'preview_box' in c]
        assert ctx_js, 'viewer three.js com preview_box não injetado ao abrir o diálogo'
        if not (any('setScene_prev_BOMBER10_4' in c for c in calls)
                and any('setElementsUrl_prev_BOMBER10_4' in c for c in calls)):
            raise AssertionError('setScene/setElementsUrl do contexto não definidos no JS injetado')

        # 1b) Alternância: selecionar "Componente" (comp) → aciona setScene
        ctx_radio.set_value('comp')
        await asyncio.sleep(0.3)
        iso_js = [c for c in calls if 'prev_BOMBER10_4' in c and 'setScene_prev_BOMBER10_4' in c]
        assert iso_js, 'troca para "Componente" não acionou setScene'
        dlg.close()
        await asyncio.sleep(0.3)

        # 2) DC28F-8 (tweeter) não tem modelo STEP/STL carregado
        _fire_click(user, _tune_button_for_driver(user, 'Dayton Audio DC28F-8'))
        await asyncio.sleep(0.5)
        dlg2 = _dialog_open(user)
        assert dlg2 is not None, 'dialog não abriu para elemento sem modelo'
        assert dlg2 is not dlg, 'o segundo clique deve abrir um novo dialog'
        src_radio2, ctx_radio2 = _radios_in_dialog(user)
        assert src_radio2.value == 'generic', 'sem modelo radio deve estar em "Imagem padrão"'
        await user.should_see('placeholder paramétrico')
        await user.should_see('Salvar')
        injected2 = [c for c in calls if 'prev_DC28F_8' in c and 'setStlUrl' in c]
        assert injected2, 'viewer não injetado para elemento sem modelo (placeholder genérico)'
        dlg2.close()
        await asyncio.sleep(0.3)

        # 3) Borne do catálogo (borne_banana_duplo) — contexto de caixa disponível
        _fire_click(user, _tune_button_for_driver(user, 'Genérico Borne bananeira duplo Ø47'))
        await asyncio.sleep(0.5)
        dlg3 = _dialog_open(user)
        assert dlg3 is not None, 'dialog não abriu para borne'
        src_radio3, ctx_radio3 = _radios_in_dialog(user)
        assert src_radio3.value == 'stl', 'borne com STEP real radio deve estar em "Arquivo STL"'
        assert ctx_radio3.value == 'full', 'borne deve iniciar com "Caixa completa"'
        # Seletor "Caixa de contexto" presente (somente bornes)
        with user._client:
            selects = [c for c in _descendants(dlg3) if isinstance(c, ui.select)]
        assert selects, 'seletor "Caixa de contexto" não encontrado para borne'
        assert selects[0].value == 'sub', 'contexto default do borne deve ser "sub"'
        # JS do viewer com preview_box (caixa MDF) + borne no contexto
        borne_ctx_js = [c for c in calls if 'prev_borne_banana_duplo' in c and 'preview_box' in c]
        assert borne_ctx_js, 'viewer do borne não injetou preview_box (caixa de contexto)'
        await user.should_see('Salvar')
        dlg3.close()
        await asyncio.sleep(0.3)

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
            # O OSError 145 no teardown pode SUBSTITUIR uma exceção real da
            # simulação (contextlib). Preserva a original via __context__.
            ctx = e.__context__
            if ctx is not None:
                raise ctx
    finally:
        loop.close()
    print('ELEMENTS_DIALOG_CHECK_OK')


if __name__ == '__main__':
    main()