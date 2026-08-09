"""Smoke tests do /profile_edit em abas (Fase A do redesenho).

Valida: render das 5 abas, dirty tracking com badge (●), popup na troca de aba
com Cancelar/Descartar e restauração via Descartar. Roda o gui.py como main
file do NiceGUI (harness User, sem navegador).

Nota: um único teste por processo — o app NiceGUI só registra on_startup uma
vez (is_started não é resetado pelo harness entre simulações).
"""
import asyncio
import os
import tempfile
from pathlib import Path

from nicegui import ElementFilter, ui
from nicegui.events import GenericEventArguments, ValueChangeEventArguments, handle_event
from nicegui.storage import Storage
from nicegui.testing.user_simulation import user_simulation

from config.profile import load_profile, profile_path

Storage.path = Path(tempfile.mkdtemp(prefix='aurora-gui-test-'))

GUI = Path(__file__).resolve().parent.parent / 'gui.py'
TAB_NAMES = ['constraints', 'engenharia', 'otimizacao', 'projeto', 'sistema']

# Presets de amplificador de usuário vão para diretório temporário isolado.
AMP_DIR = Path(tempfile.mkdtemp(prefix='aurora-amp-test-'))
os.environ['AURORA_AMP_DIR'] = str(AMP_DIR)


def _panels(user):
    with user._client:
        return next(e for e in ElementFilter(kind=ui.tab_panels))


def _tabs(user):
    with user._client:
        return next(e for e in ElementFilter(kind=ui.tabs))


def _descendants(el):
    for slot in el.slots.values():
        for child in slot.children:
            yield child
            yield from _descendants(child)


def _dialog(user):
    with user._client:
        for d in ElementFilter(kind=ui.dialog):
            if any(getattr(c, 'props', {}).get('label') == 'Cancelar' for c in _descendants(d)):
                return d
    raise AssertionError('switch dialog not found')


def _help_dialog(user):
    with user._client:
        for d in ElementFilter(kind=ui.dialog):
            if any(getattr(c, 'props', {}).get('label') == 'Fechar' for c in _descendants(d)):
                return d
    raise AssertionError('help dialog not found')


def _tab(user, name):
    with user._client:
        return next(t for t in ElementFilter(kind=ui.tab) if t.props.get('name') == name)


def _input_by_label(user, label):
    with user._client:
        for i in ElementFilter(kind=ui.input):
            if i.props.get('label') == label or i.props.get('placeholder') == label:
                return i
    raise AssertionError(f'input "{label}" not found')


def _label_startswith(user, prefix):
    with user._client:
        for l in ElementFilter(kind=ui.label):
            if getattr(l, 'text', '') and l.text.startswith(prefix):
                return l
    raise AssertionError(f'label "{prefix}" not found')


def _switch_tab(user, name):
    tabs = _tabs(user)
    panels = _panels(user)
    with user._client:
        tabs.value = name
        for listener in panels._event_listeners.values():
            if listener.type == 'change':
                handle_event(listener.handler,
                             ValueChangeEventArguments(sender=panels, client=user.client, value=name))
                return
    raise AssertionError('tab_panels sem listener de change')


def _fire_blur(user, element):
    with user._client:
        for listener in element._event_listeners.values():
            if listener.type == 'blur':
                handle_event(listener.handler,
                             GenericEventArguments(sender=element, client=user.client, args={}))


def _click_button(user, label):
    user.find(kind=ui.button, content=label).click()


def _fire_click(user, btn):
    with user._client:
        for listener in btn._event_listeners.values():
            if listener.type == 'click':
                handle_event(listener.handler,
                             GenericEventArguments(sender=btn, client=user.client, args={}))
                return
    raise AssertionError('button sem listener de click')


def _button_by_content(user, content):
    with user._client:
        return next(b for b in ElementFilter(kind=ui.button)
                    if content in (getattr(b, 'text', '') or ''))


def test_profile_edit_tabs():
    async def run():
        async with user_simulation(main_file=str(GUI)) as user:
            # ui.notify grava no storage do usuário e deixa um backup '.tmp' pendente,
            # fazendo o teardown (Storage.clear -> WinError 145) falhar. Toasts são
            # cosméticos — neutralizados durante a simulação.
            ui.notify = lambda *a, **k: None
            await user.open('/profile_edit/default')
            orig = load_profile(profile_path('default')).description
            dialog = _dialog(user)
            tabs_el = _tabs(user)

            # ── render: 5 abas com labels ────────────────────────────────
            with user._client:
                names = sorted(t.props['name'] for t in ElementFilter(kind=ui.tab))
            assert names == TAB_NAMES
            assert _tab(user, 'projeto').props.get('label') == 'Projeto'
            assert _tab(user, 'sistema').props.get('label') == 'Sistema'

            # ── troca de aba SEM sujeira: direto, sem popup ──────────────
            _switch_tab(user, 'sistema')
            assert not dialog.value
            assert tabs_el.value == 'sistema'

            # ── sujeira na aba Projeto -> badge ● ─────────────────────────
            _switch_tab(user, 'projeto')
            inp = _input_by_label(user, 'Descrição')
            with user._client:
                inp.value = 'Descrição editada no smoke'
            _fire_blur(user, inp)
            assert _tab(user, 'projeto').props.get('label') == 'Projeto ●'

            # ── sair com sujeira -> popup abre (troca fica pendente) ─────
            _switch_tab(user, 'sistema')
            assert dialog.value, 'popup deveria abrir com sujeira'

            # ── Cancelar: permanece em Projeto, valor volta, badge fica ──
            _click_button(user, 'Cancelar')
            assert not dialog.value
            assert tabs_el.value == 'projeto'
            assert _tab(user, 'projeto').props.get('label') == 'Projeto ●'

            # ── 2ª tentativa + Descartar: restaura e migra para Sistema ──
            _switch_tab(user, 'sistema')
            assert dialog.value
            _click_button(user, 'Descartar')
            assert not dialog.value
            assert _input_by_label(user, 'Descrição').value == str(orig)
            assert _tab(user, 'projeto').props.get('label') == 'Projeto'
            assert tabs_el.value == 'sistema'

            # ── ajuda contextual: clicar no 'i' abre e Fechar fecha ────────
            _switch_tab(user, 'projeto')
            with user._client:
                icon = next(i for i in ElementFilter(kind=ui.icon)
                            if i.props.get('name') == 'info_outline')
                for listener in icon._event_listeners.values():
                    if listener.type == 'click':
                        handle_event(listener.handler,
                                     GenericEventArguments(sender=icon, client=user.client, args={}))
            hd = _help_dialog(user)
            assert hd.value, 'popup de ajuda deveria abrir ao clicar no ícone'
            _click_button(user, 'Fechar')
            assert not hd.value

            # ── tweeter em 'Drivers por Posição': seletor grava tweeter_driver ──
            _switch_tab(user, 'sistema')
            with user._client:
                tw_sel = next(s for s in ElementFilter(kind=ui.select)
                              if s.props.get('label') == 'Driver — Tweeter')
            assert len(tw_sel.options) >= 3, 'deveria haver ao menos 3 tweeters no banco'
            tw_label = next(opt for opt in tw_sel.options if 'CAT' in opt)
            with user._client:
                tw_sel.value = tw_label
                for listener in tw_sel._event_listeners.values():
                    if listener.type == 'change':
                        handle_event(listener.handler,
                                     ValueChangeEventArguments(sender=tw_sel, client=user.client, value=tw_label))
                        break
            with user._client:
                assert any(getattr(l, 'text', '') == 'CAT378'
                           for l in ElementFilter(kind=ui.label)), \
                    'composição do sistema deveria refletir o tweeter escolhido'
            # ── amplificação: preset de amp + canais derivados da topologia ──
            with user._client:
                amp_sel = next(s for s in ElementFilter(kind=ui.select)
                               if s.value == 'XY-DP600H Bluetooth 2.1')
                topo_sel = next(t for t in ElementFilter(kind=ui.select) if t.value == '2.1')
            note = _label_startswith(user, 'Canais necessários:')
            assert 'Canais necessários: 3 (2.1) · Amp oferece: 3' in note.text
            assert 'exige' not in note.text

            # 2.1 + 3 canais → OK; trocar topologia para 5.1 → exige 6 → aviso
            with user._client:
                topo_sel.value = '5.1'
                for listener in topo_sel._event_listeners.values():
                    if listener.type == 'change':
                        handle_event(listener.handler,
                                     ValueChangeEventArguments(sender=topo_sel, client=user.client, value='5.1'))
                        break
            note = _label_startswith(user, 'Canais necessários:')
            assert 'Canais necessários: 6 (5.1) · Amp oferece: 3' in note.text
            assert 'exige 6' in note.text

            # preset AVR (9 canais) preenche potência/tensão e elimina o aviso
            with user._client:
                amp_sel.value = 'AVR Denon X3800H'
                for listener in amp_sel._event_listeners.values():
                    if listener.type == 'change':
                        handle_event(listener.handler,
                                     ValueChangeEventArguments(sender=amp_sel, client=user.client, value='AVR Denon X3800H'))
                        break
            assert _input_by_label(user, 'Potência RMS/canal (W)').value == '105.0'
            assert _input_by_label(user, 'Tensão alvo (V)').value == '28.0'
            note = _label_startswith(user, 'Canais necessários:')
            assert 'Amp oferece: 9' in note.text
            assert 'exige 6' not in note.text

            # ── gestão de presets: salvar custom e remover com confirmação ──
            with user._client:
                amp_sel.set_options([*amp_sel.options, 'Meu Mono 300W'], value='Meu Mono 300W')
                for listener in amp_sel._event_listeners.values():
                    if listener.type == 'change':
                        handle_event(listener.handler,
                                     ValueChangeEventArguments(sender=amp_sel, client=user.client, value='Meu Mono 300W'))
                        break
            _fire_click(user, _button_by_content(user, 'Salvar como preset'))
            with user._client:
                amp_sel = next(s for s in ElementFilter(kind=ui.select) if s.value == 'Meu Mono 300W')
            assert 'Meu Mono 300W' in amp_sel.options
            assert any('Meu Mono 300W' in p.read_text(encoding='utf-8') for p in AMP_DIR.glob('*.json'))

            _fire_click(user, _button_by_content(user, 'Remover preset'))
            _fire_click(user, _button_by_content(user, 'Sim, remover'))
            with user._client:
                amp_sel = next(s for s in ElementFilter(kind=ui.select) if s.value == 'XY-DP600H Bluetooth 2.1')
            assert 'Meu Mono 300W' not in amp_sel.options
            assert not list(AMP_DIR.glob('*.json'))

            # drena escritas de storage pendentes para o teardown não falhar no WinError 145
            await asyncio.sleep(0.4)

    asyncio.run(run())
