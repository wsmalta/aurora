"""AuroraCAD — Web GUI powered by NiceGUI."""

import sys
import subprocess
import webbrowser
import asyncio
from pathlib import Path
from typing import Optional

from nicegui import ui, app, Client
from starlette.requests import Request

sys.path.insert(0, str(Path(__file__).parent))

from config.profile import (
    ProjectProfile, load_profile, save_profile, resolve_profile,
    list_profiles, profile_path, profile_exists, create_profile,
    delete_profile, duplicate_profile, rename_profile, PRESETS, create_preset,
    init_default_profile, PROFILE_DIR,
)
from acoustic.driver_db import load_all_specs, save_spec, delete_spec, load_spec, DriverSpec, DRIVERS_DIR
from cut_plan.optimizer import _render_cutplan_svg
from config.profile import build_satellite_spec, build_subwoofer_spec
from report.dossier import build_dossier

OUTPUT_DIR = Path(__file__).parent / "output"

current_profile_name: Optional[str] = None
current_profile: Optional[ProjectProfile] = None
log_lines: list[str] = []

# Registry de handlers para ações de painel (drag/rotate) por client_id
_panel_action_handlers: dict[str, callable] = {}

# Fila de ações pendentes por client_id para processamento no loop NiceGUI
_panel_action_queue: dict[str, list[str]] = {}

# Fila de ações de texto por client_id
_text_action_handlers: dict[str, callable] = {}
_text_action_queue: dict[str, list[str]] = {}


@app.post("/api/text-action")
async def _text_action_endpoint(request: Request):
    """Recebe ações de texto (resize/move) do JS — coloca na fila."""
    import json
    try:
        body = await request.body()
        data = json.loads(body)
        client_id = data.get("clientId", "")
        if client_id and client_id in _text_action_handlers:
            if client_id not in _text_action_queue:
                _text_action_queue[client_id] = []
            _text_action_queue[client_id].append(json.dumps(data))
        return {"ok": True}
    except Exception as e:
        print(f"[text-action] erro: {e}")
        return {"ok": False, "error": str(e)}


@app.post("/api/panel-action")
async def _panel_action_endpoint(request: Request):
    """Recebe ações de drag/rotate do JS — coloca na fila para processar no loop NiceGUI."""
    import json
    try:
        body = await request.body()
        data = json.loads(body)
        client_id = data.get("clientId", "")
        if client_id and client_id in _panel_action_handlers:
            if client_id not in _panel_action_queue:
                _panel_action_queue[client_id] = []
            _panel_action_queue[client_id].append(json.dumps(data))
        else:
            print(f"[panel-action] nenhum handler para client_id={client_id!r}")
        return {"ok": True}
    except Exception as e:
        print(f"[panel-action] erro: {e}")
        return {"ok": False, "error": str(e)}


def get_profile() -> ProjectProfile:
    global current_profile
    if current_profile is None:
        from config.profile import init_default_profile, load_profile, profile_path
        init_default_profile()
        current_profile = load_profile(profile_path("default"))
    return current_profile
log_widget: Optional[ui.log] = None


def _navigate(href: str):
    ui.run_javascript(f"window.location.href='{href}'")


def _select_profile(name: str):
    from config.profile import profile_exists
    if not profile_exists(name):
        return
    _load_profile(name)
    _navigate("/profiles")


def log(msg: str):
    log_lines.append(msg)
    if len(log_lines) > 500:
        log_lines[:] = log_lines[-500:]
    if log_widget is not None:
        try:
            log_widget.push(msg)
        except RuntimeError:
            pass  # client disconnected


def _refresh_profile_list():
    return sorted(p.stem for p in PROFILE_DIR.glob("*.json"))


def _driver_options():
    specs = load_all_specs()
    opts = {}
    for key in sorted(specs):
        s = specs[key]
        parts = [s.manufacturer, s.model]
        if s.diameter:
            parts.append(s.diameter)
        if s.power_rms:
            parts.append(f"{s.power_rms}W")
        if s.impedance:
            parts.append(f"{s.impedance:.0f}\u03a9")
        opts[" ".join(parts)] = key
    return opts


def _driver_keys():
    return sorted(load_all_specs().keys())


def _load_profile(name: str):
    global current_profile_name, current_profile
    current_profile_name = name
    current_profile = load_profile(profile_path(name))


def _change_profile(name: str):
    global current_profile_name
    current_profile_name = name


def run_command(cmd: str, profile_name: str = None):
    import threading
    log(f"$ py aurora.py {cmd}" + (f" --profile {profile_name}" if profile_name else ""))
    python = sys.executable
    args = [python, "aurora.py", cmd]
    if profile_name:
        args += ["--profile", profile_name]

    def _run():
        try:
            result = subprocess.run(args, capture_output=True, text=True, timeout=600,
                                    cwd=Path(__file__).parent)
            if result.stdout:
                log(result.stdout)
            if result.stderr:
                log(result.stderr)
            log("[OK] Concluído" if result.returncode == 0 else f"[ERRO] Código {result.returncode}")
        except subprocess.TimeoutExpired:
            log("[ERRO] Comando excedeu o tempo limite (600s)")
        except Exception as e:
            log(f"[ERRO] {e}")

    threading.Thread(target=_run, daemon=True).start()


def open_output_folder(subdir: str = ""):
    target = OUTPUT_DIR / subdir if subdir else OUTPUT_DIR
    if target.exists():
        webbrowser.open(str(target.resolve()))


@ui.page("/")
def home():
    _header("AuroraCAD — Dashboard")
    with ui.row().classes("w-full items-stretch"):
        _sidebar()
        with ui.column().classes("flex-1 p-6 gap-4"):

            # Perfil Ativo
            with ui.card().props("flat bordered").classes("w-full"):
                with ui.row().classes("items-center gap-2 q-mb-md"):
                    ui.icon("badge", size="24px").classes("text-primary")
                    ui.label("Perfil Ativo").classes("text-lg font-bold")
                if current_profile:
                    p = current_profile
                    info_cards = [
                        ("Objetivo", p.goal, "track_changes"),
                        ("Assinatura", p.sound_signature, "graphic_eq"),
                        ("Satélite", p.satellite_driver, "speaker"),
                        ("Subwoofer", p.subwoofer_driver, "surround_sound"),
                        ("Tweeter", p.tweeter_driver, "tune"),
                        ("Sala", f"{p.room.width:.1f}×{p.room.length:.1f}×{p.room.height:.1f} m", "meeting_room"),
                        ("Acabamento", p.finish or "—", "palette"),
                    ]
                    with ui.row().classes("w-full gap-3 flex-wrap"):
                        for label, value, icon_name in info_cards:
                            with ui.card().props("flat bordered").classes("q-pa-sm").style("width:180px; flex-shrink:0"):
                                with ui.row().classes("items-center gap-1 q-mb-xs"):
                                    ui.icon(icon_name, size="16px").classes("text-gray-400")
                                    ui.label(label).classes("text-xs text-gray-500")
                                ui.label(value).classes("text-sm font-bold")
                else:
                    ui.label("Nenhum perfil carregado.").classes("text-gray-400")

            # Ações rápidas
            with ui.card().props("flat bordered").classes("w-full"):
                ui.label("Ações Rápidas").classes("text-sm font-bold uppercase text-gray-500 q-mb-sm")
                with ui.row().classes("w-full gap-3 flex-wrap"):
                    for cmd, label, icon, color, description in [
                        ("all", "Gerar Tudo", "play_arrow", "primary", "Executa todos os geradores em sequência: satélites, subwoofer, GEN, MEM, sistema combinado e modelos 3D."),
                        ("info", "Info Técnica", "info", "secondary", "Exibe resumo técnico no log: dimensões, volumes, pesos e curvas de resposta."),
                        (None, "Abrir Saída", "folder_open", "grey", "Abre a pasta de saída no explorador de arquivos."),
                    ]:
                        with ui.card().props("flat bordered").classes("q-pa-md").style("width:260px; flex-shrink:0"):
                            with ui.row().classes("items-center gap-2 q-mb-xs"):
                                ui.icon(icon, size="20px").classes(f"text-{color}")
                                ui.label(label).classes("text-sm font-bold")
                            ui.label(description).classes("text-xs text-gray-400 q-mb-sm")\
                                .style("min-height:6.5rem; line-height:1.4")
                            if cmd:
                                ui.button("Executar", on_click=lambda c=cmd: run_command(c, current_profile_name or "default"),
                                          icon="play_arrow").props(f"color={color} unelevated size=sm").classes("w-full")
                            else:
                                ui.button("Abrir", on_click=open_output_folder,
                                          icon="folder_open").props("outline size=sm").classes("w-full")

            _log_section()


@ui.page("/generate")
def generate():
    _header("AuroraCAD — Gerar Documentos")

    # Definição detalhada de cada comando
    sections = [
        ("Principal", [
            ("all",      "Tudo",     "play_arrow", "primary",   "Executa todos os geradores em sequência: satélites, subwoofer, GEN, MEM, sistema combinado e modelos 3D."),
            ("info",     "Info",     "info",       "secondary", "Exibe resumo técnico no log: dimensões, volumes, pesos e curvas de resposta. Não gera arquivos."),
            ("validate", "Validar",  "check_circle","teal",     "Verifica se as especificações estão dentro dos limites de fabricação e acústica."),
        ]),
        ("Satélite / Subwoofer", [
            ("sat", "Satélites",  "speaker",      "primary", "Gera todos os documentos do satélite S-165: vistas ortográficas, cortes, explodida, painel frontal, planta de corte, BOM, relatório e curva de resposta."),
            ("sub", "Subwoofer",  "surround_sound","primary", "Gera todos os documentos do subwoofer dual 10\": mesmos tipos de documento do satélite adaptados para o gabinete do subwoofer."),
        ]),
        ("Documentação", [
            ("gen", "Geral (GEN)",    "description", "primary", "Gera os documentos gerais do projeto: GEN-001 Matriz de Dimensões, GEN-002 Especificação de Fabricação, GEN-003 BOM geral, GEN-004 Índice de Revisões."),
            ("mem", "Memorial (MEM)", "menu_book",   "primary", "Gera o Volume III — Memorial: MEM-001 Especificações, MEM-002 Materiais, MEM-003 Cabeamento, MEM-004 Posicionamento, MEM-005 Checklist."),
        ]),
        ("Sistema / Modelos 3D", [
            ("sistema", "Sistema 2.1", "view_in_ar",   "primary", "Planta de corte combinada (2 satélites + subwoofer + canal central numa única chapa), modelos STEP 3D e relatórios técnicos unificados do sistema completo."),
            ("step",    "STEP 3D",     "view_in_ar",   "indigo",  "Exporta os modelos 3D dos gabinetes em formato STEP (CAD). Compatível com Fusion 360, SolidWorks, FreeCAD."),
            ("stl",     "STL 3D",      "print",        "purple",  "Exporta os modelos 3D em formato STL para impressão 3D ou visualização."),
        ]),
    ]

    with ui.row().classes("w-full items-stretch"):
        _sidebar()
        with ui.column().classes("flex-1 p-6 gap-4"):

            # Comandos individuais
            for section_title, commands in sections:
                with ui.card().props("flat bordered").classes("w-full"):
                    ui.label(section_title).classes("text-sm font-bold uppercase text-gray-500 q-mb-sm")
                    with ui.row().classes("w-full gap-3 flex-wrap"):
                        for cmd, label, icon, color, description in commands:
                            with ui.card().props("flat bordered").classes("q-pa-md").style("width:260px; flex-shrink:0"):
                                with ui.row().classes("items-center gap-2 q-mb-xs"):
                                    ui.icon(icon, size="20px").classes(f"text-{color}")
                                    ui.label(label).classes("text-sm font-bold")
                                ui.label(description).classes("text-xs text-gray-400 q-mb-sm")\
                                    .style("min-height:6.5rem; line-height:1.4")
                                ui.button("Executar", on_click=lambda c=cmd: run_command(c, current_profile_name or "default"),
                                          icon="play_arrow").props(f"color={color} unelevated size=sm").classes("w-full")

            _log_section()


@ui.page("/profiles")
def profiles():
    _header("AuroraCAD — Gerenciar Perfis")
    with ui.row().classes("w-full items-stretch"):
        _sidebar()
        with ui.row().classes("flex-1 p-6 gap-6"):
            with ui.card().props("flat bordered").classes("w-[280px]"):
                ui.label("Perfis").classes("text-base font-bold q-mb-sm")
                with ui.column().classes("w-full gap-0 overflow-y-auto").style("max-height: calc(100vh - 280px)"):
                    for name in _refresh_profile_list():
                        is_active = name == current_profile_name
                        with ui.row().classes("items-center justify-between w-full q-py-xs cursor-pointer").on("click", lambda n=name: _select_profile(n)):
                            with ui.row().classes("items-center gap-2"):
                                ui.icon("radio_button_checked" if is_active else "radio_button_unchecked",
                                        size="18px").classes("text-primary" if is_active else "text-gray-500")
                                ui.label(name).classes("text-sm" + (" text-bold text-primary" if is_active else ""))
                ui.separator().classes("q-my-sm")
                with ui.row().classes("w-full gap-2 items-stretch"):
                    ui.button("Novo", on_click=lambda: _navigate("/profile_new"),
                              icon="add").props("color=primary unelevated").classes("flex-1")
                    ui.button("Presets", on_click=lambda: _navigate("/presets"),
                              icon="auto_awesome").props("color=info unelevated").classes("flex-1")
            with ui.card().props("flat bordered").classes("flex-1"):
                ui.label("Detalhes").classes("text-base font-bold q-mb-sm")
                if current_profile:
                    p = current_profile
                    topo_label = next((v for k, v in topology_choices() if k == p.topology), p.topology)
                    for label, value in [
                        ("Nome", p.name), ("Descrição", p.description or "—"),
                        ("Cliente", p.client or "—"), ("Objetivo", p.goal),
                        ("Assinatura", p.sound_signature), ("Topologia", topo_label),
                        ("Acabamento", p.finish or "—"),
                        ("Driver Sat", p.satellite_driver), ("Driver Sub", p.subwoofer_driver),
                        ("Tweeter", p.tweeter_driver),
                        ("Sala", f"{p.room.width}×{p.room.length}×{p.room.height} m"),
                        ("Orçamento", f"R$ {p.budget:.0f}" if p.budget else "—"),
                        ("Tags", ", ".join(p.tags) if p.tags else "—"),
                        ("Versão", str(p.version)), ("Criado", p.created or "—"), ("Modificado", p.modified or "—"),
                    ]:
                        with ui.row().classes("w-full"):
                            ui.label(f"{label}:").classes("text-sm w-[140px] text-gray-400")
                            ui.label(str(value)).classes("text-sm")
                    with ui.row().classes("gap-2 q-mt-md"):
                        ui.button("Editar", on_click=lambda: _navigate(f"/profile_edit/{current_profile_name}"),
                                  icon="edit").props("outline color=primary")
                        if current_profile_name != "default":
                            ui.button("Renomear", on_click=lambda n=current_profile_name: _rename_profile(n),
                                      icon="drive_file_rename_outline").props("outline color=info")
                        ui.button("Clonar", on_click=lambda: _clone_profile(current_profile_name),
                                  icon="content_copy").props("outline color=primary")
                        if current_profile_name != "default":
                            ui.button("Excluir", on_click=lambda: _confirm_delete(current_profile_name),
                                      icon="delete").props("outline color=negative")
                else:
                    ui.label("Selecione um perfil.").classes("text-gray-400")


@ui.page("/presets")
def presets_page():
    _header("AuroraCAD — Presets")
    with ui.row().classes("w-full items-stretch"):
        _sidebar()
        with ui.column().classes("flex-1 p-6 gap-4"):
            with ui.row().classes("w-full gap-4 items-stretch"):
                for name, info in PRESETS.items():
                    with ui.card().props("flat bordered").classes("flex-1 min-w-[250px] max-w-[350px] flex flex-col"):
                        ui.label(name).classes("text-base font-bold")
                        ui.label(info.get("description", "")).classes("text-sm text-gray-300 q-mt-sm").style("min-height: 2.8rem")
                        ui.separator().classes("q-my-sm")
                        for k, v in [("Goal", info.get("goal")), ("Assinatura", info.get("sound_signature")),
                                     ("Acabamento", info.get("finish"))]:
                            ui.label(f"{k}: {v}").classes("text-xs")
                        tags = info.get("tags", [])
                        if tags:
                            ui.label(f"Tags: {', '.join(tags)}").classes("text-xs")
                        ui.space()
                        ui.button("Criar Perfil", on_click=lambda n=name: _apply_preset(n),
                                  icon="add").props("color=primary").classes("w-full")
            _log_section()


@ui.page("/dossier")
def dossier_page():
    from report.dossier import dossier_to_pdf
    _header("AuroraCAD — Relatório Consolidado")
    with ui.row().classes("w-full items-stretch"):
        _sidebar()
        def _card(title, rows, extra=None):
            with ui.card().props("flat bordered").classes("flex-1"):
                ui.label(title).classes("text-base font-bold")
                ui.separator().classes("q-my-xs")
                for k, v in rows:
                    with ui.row().classes("w-full justify-between"):
                        ui.label(k).classes("text-xs text-gray-400")
                        ui.label(str(v)).classes("text-xs font-medium")
                if extra:
                    extra()

        def _driver_card(d_i):
            rows = [("Qtd", str(d_i.qty)), ("Fs", f"{d_i.fs:.1f} Hz")]
            if d_i.qts:
                rows += [("Qts", f"{d_i.qts:.3f}"), ("Vas", f"{d_i.vas:.1f} L")]
            if d_i.vb > 0:
                rows += [
                    ("Vb", f"{d_i.vb:.1f} L"), ("Qtc", f"{d_i.qtc:.2f}"),
                    ("Fc", f"{d_i.fc:.1f} Hz"), ("F3", f"{d_i.f3:.1f} Hz"),
                    ("Alinhamento", d_i.alignment),
                ]
            def _badge():
                if d_i.cab_type == "subwoofer" and d_i.vb > 0:
                    ok = 0.5 <= d_i.qtc <= 1.2
                    cls = "text-green-400" if ok else "text-yellow-400"
                    txt = "✓ Qtc ideal" if ok else f"⚠ Qtc={d_i.qtc:.2f}"
                    ui.label(txt).classes(f"{cls} text-xs q-mt-xs")
            _card(f"{d_i.position_name}: {d_i.model[:20]}", rows, _badge)

        def _cab_card(cab):
            _card(f"{cab.position_name} x{cab.qty}", [
                ("Tipo", cab.cab_type),
                ("Dimensões", cab.dimensions),
                ("Volume", f"{cab.internal_volume:.1f} L"),
                ("Peso", f"{cab.weight_kg:.0f} kg"),
                ("Painéis", str(cab.panel_count)),
                ("Área MDF", f"{cab.mdf_area_m2:.2f} m²"),
            ])

        d = build_dossier(current_profile_name)

        with ui.column().classes("flex-1 p-6").style("max-width: 860px"):
            with ui.row().classes("w-full items-center justify-between q-mb-md"):
                ui.label(f"Relatório Consolidado — {d.topology_label}").classes("text-xl font-bold")
                ui.button("Exportar PDF", icon="picture_as_pdf",
                          on_click=lambda: _export_dossier_pdf(d)).props("color=primary unelevated")

            ui.separator().classes("q-mb-md")

            # Row 1: Sistema + first cabinet
            items = [("Sistema", [
                ("Projeto", d.project_name),
                ("Perfil", d.profile_name),
                ("Topologia", d.topology_name),
                ("Goal", d.goal),
                ("Assinatura", d.sound_signature),
            ])]
            if d.cabinets:
                cab = d.cabinets[0]
                items.append((f"{cab.position_name} x{cab.qty}", [
                    ("Tipo", cab.cab_type),
                    ("Dimensões", cab.dimensions),
                    ("Volume", f"{cab.internal_volume:.1f} L"),
                    ("Peso", f"{cab.weight_kg:.0f} kg"),
                    ("Painéis", str(cab.panel_count)),
                ]))
            with ui.row().classes("w-full gap-3"):
                for title, rows in items:
                    _card(title, rows)

            # Remaining cabinets + drivers in pairs
            cabs = d.cabinets[1:] if len(d.cabinets) > 1 else []
            drivers = list(d.drivers)
            remaining = []
            i, j = 0, 0
            while i < len(cabs) or j < len(drivers):
                pair = []
                if i < len(cabs):
                    cab = cabs[i]; i += 1
                    pair.append(("cab", cab))
                if j < len(drivers):
                    dr = drivers[j]; j += 1
                    pair.append(("drv", dr))
                if len(pair) == 1 and (i < len(cabs) or j < len(drivers)):
                    if i < len(cabs):
                        pair.append(("cab", cabs[i])); i += 1
                    elif j < len(drivers):
                        pair.append(("drv", drivers[j])); j += 1
                if pair:
                    with ui.row().classes("w-full gap-3"):
                        for typ, obj in pair:
                            if typ == "cab":
                                r = [("Tipo", obj.cab_type), ("Dimensões", obj.dimensions),
                                     ("Volume", f"{obj.internal_volume:.1f} L"),
                                     ("Peso", f"{obj.weight_kg:.0f} kg")]
                                _card(f"{obj.position_name} x{obj.qty}", r)
                            else:
                                r = [("Qtd", str(obj.qty)), ("Fs", f"{obj.fs:.1f} Hz")]
                                if obj.qts:
                                    r += [("Qts", f"{obj.qts:.3f}"), ("Vas", f"{obj.vas:.1f} L")]
                                if obj.vb > 0:
                                    r += [("Vb", f"{obj.vb:.1f} L"), ("Qtc", f"{obj.qtc:.2f}"),
                                          ("Fc", f"{obj.fc:.1f} Hz"), ("F3", f"{obj.f3:.1f} Hz"),
                                          ("Alinhamento", obj.alignment)]
                                def badge(obj=obj):
                                    if obj.cab_type == "subwoofer" and obj.vb > 0:
                                        ok = 0.5 <= obj.qtc <= 1.2
                                        t = "✓ Qtc ideal" if ok else f"⚠ Qtc={obj.qtc:.2f}"
                                        ui.label(t).classes(f"{'text-green-400' if ok else 'text-yellow-400'} text-xs q-mt-xs")
                                _card(f"{obj.position_name}: {obj.model[:20]}", r, badge)

            # Notes + Cut Plan
            with ui.row().classes("w-full gap-3"):
                if d.notes:
                    with ui.card().props("flat bordered").classes("flex-1"):
                        ui.label("Observações").classes("text-base font-bold")
                        ui.separator().classes("q-my-xs")
                        for n in d.notes:
                            ui.label(f"⚠ {n}").classes("text-xs text-yellow-400")

                _card("Plano de Corte", [
                    ("Peças totais", str(d.cut_plan.total_parts)),
                    ("Chapas", str(d.cut_plan.sheet_count)),
                    ("Área usada", f"{d.cut_plan.total_area_used_m2:.2f} m²"),
                    ("Área chapa", f"{d.cut_plan.total_area_stock_m2:.2f} m²"),
                    ("Aproveitamento", f"{d.cut_plan.utilization * 100:.1f}%"),
                    ("Sobra", f"{d.cut_plan.waste_m2:.2f} m² ({d.cut_plan.waste_percent:.1f}%)"),
                ])

            # BOM — full width
            with ui.card().props("flat bordered").classes("w-full"):
                ui.label("Lista de Peças (BOM)").classes("text-base font-bold")
                ui.separator().classes("q-my-xs")
                ui.label(d.bom_text).classes("text-xs font-mono whitespace-pre")


@ui.page("/profile_new")
def profile_new():
    _header("AuroraCAD — Novo Perfil")
    with ui.row().classes("w-full items-stretch"):
        _sidebar()
        with ui.column().classes("flex-1 items-center p-6"):
            with ui.card().props("flat bordered").classes("w-full max-w-md"):
                ui.label("Novo Perfil").classes("text-base font-bold")
                ui.label("Crie um novo perfil do zero ou baseado em um existente.").classes("text-sm text-gray-400 q-mt-sm")
                ui.separator().classes("q-my-sm")
                name_input = ui.input("Nome do Perfil").props("outlined").classes("w-full")
                base_select = ui.select([None] + _refresh_profile_list(), value=None,
                                        label="Baseado em (opcional)").props("outlined clearable").classes("w-full")

                def create():
                    n = name_input.value.strip()
                    if not n:
                        ui.notify("Informe um nome", type="negative")
                        return
                    if profile_exists(n):
                        ui.notify(f"Perfil '{n}' já existe", type="warning")
                        return
                    create_profile(n, based_on=base_select.value)
                    _load_profile(n)
                    ui.notify(f"Perfil '{n}' criado!", type="positive")
                    _navigate("/profiles")

                ui.button("Criar", on_click=create, icon="add").props("color=primary").classes("w-full q-mt-md")


@ui.page("/profile_edit/{name}")
def profile_edit(name: str):
    if not profile_exists(name):
        ui.label("Perfil não encontrado").classes("text-lg text-negative")
        ui.link("Voltar", "/profiles").classes("block q-mt-md")
        return

    p = load_profile(profile_path(name))
    edited_data = {}

    def save():
        profile = load_profile(profile_path(name))
        for k, v in edited_data.items():
            if hasattr(profile, k):
                setattr(profile, k, v)
        save_profile(profile, profile_path(name))
        _load_profile(name)
        ui.notify("Perfil salvo!", type="positive")
        _navigate("/profiles")

    _header("AuroraCAD — Editar")
    with ui.row().classes("w-full items-stretch"):
        _sidebar()
        with ui.column().classes("flex-1 p-6 gap-4"):
            with ui.card().props("flat bordered dark").classes("w-full q-pa-md"):
                with ui.row().classes("items-center justify-between w-full"):
                    ui.label(f"Perfil: {name}").classes("text-xl font-bold text-white")
                    ui.button("Salvar", on_click=save, icon="save").props("color=positive")

            def bind(field, label):
                inp = ui.input(label, value=str(getattr(p, field, ""))).props("outlined").classes("w-full")
                inp.on("blur", lambda e, f=field: edited_data.__setitem__(f, e.value))
                return inp

            def bind_room(field, label):
                inp = ui.input(label, value=str(getattr(p.room, field, ""))).props("outlined").classes("w-full")
                def on_room(e, f=field):
                    edited_data.setdefault("room", {})[f] = float(e.value)
                inp.on("blur", on_room)
                return inp

            with ui.row().classes("w-full gap-6"):
                with ui.card().props("flat bordered").classes("flex-1"):
                    ui.label("Identidade").classes("text-base font-bold q-mb-sm")
                    bind("description", "Descrição")
                    bind("client", "Cliente")
                    bind("goal", "Objetivo")
                    bind("sound_signature", "Assinatura")
                    topo_opts = {k: v for k, v in topology_choices()}
                    ui.select(topo_opts, value=p.topology, label="Topologia",
                              on_change=lambda e: (
                                  edited_data.__setitem__("topology", e.value) or
                                  edited_data.__setitem__("drivers", {pos.name: pos.default_driver for pos in get_topology(e.value).positions})
                              )).props("outlined").classes("w-full")
                    bind("finish", "Acabamento")
                    budget_inp = ui.input("Orçamento (R$)", value=str(p.budget) if p.budget else "0").props("outlined").classes("w-full")
                    budget_inp.on("blur", lambda e: edited_data.__setitem__("budget", float(e.value or 0)))
                with ui.card().props("flat bordered").classes("flex-1"):
                    ui.label("Drivers e Sala").classes("text-base font-bold q-mb-sm")
                    driver_opts = _driver_options()
                    cur_sat = next((k for k, v in driver_opts.items() if v == p.satellite_driver), None)
                    cur_sub = next((k for k, v in driver_opts.items() if v == p.subwoofer_driver), None)
                    cur_tw = next((k for k, v in driver_opts.items() if v == p.tweeter_driver), None)
                    ui.select(list(driver_opts.keys()), value=cur_sat,
                              on_change=lambda e: edited_data.__setitem__("satellite_driver", driver_opts.get(e.value, e.value)),
                              label="Driver Satélite").props("outlined").classes("w-full")
                    ui.select(list(driver_opts.keys()), value=cur_sub,
                              on_change=lambda e: edited_data.__setitem__("subwoofer_driver", driver_opts.get(e.value, e.value)),
                              label="Driver Subwoofer").props("outlined").classes("w-full")
                    ui.select(list(driver_opts.keys()), value=cur_tw,
                              on_change=lambda e: edited_data.__setitem__("tweeter_driver", driver_opts.get(e.value, e.value)),
                              label="Tweeter").props("outlined").classes("w-full")
                    bind_room("width", "Largura (m)")
                    bind_room("length", "Comprimento (m)")
                    bind_room("height", "Altura (m)")
            with ui.card().props("flat bordered").classes("w-full"):
                ui.label("Tags").classes("text-base font-bold q-mb-sm")
                tags_str = ", ".join(p.tags) if p.tags else ""
                tags_inp = ui.input("Tags (separadas por vírgula)", value=tags_str).props("outlined").classes("w-full")
                tags_inp.on("blur", lambda e: edited_data.__setitem__("tags", [t.strip() for t in e.value.split(",") if t.strip()]))




@ui.page("/output")
def output_page():
    _header("AuroraCAD — Saída")
    with ui.row().classes("w-full items-stretch"):
        _sidebar()
        with ui.row().classes("flex-1 p-6 gap-6"):
            with ui.card().props("flat bordered").classes("w-[240px]"):
                ui.label("Pastas").classes("text-base font-bold q-mb-sm")
                subdirs = [d for d in OUTPUT_DIR.iterdir() if d.is_dir()] if OUTPUT_DIR.exists() else []
                if not subdirs:
                    ui.label("Nenhuma pasta.").classes("text-sm text-gray-400")
                for sd in subdirs:
                    with ui.row().classes("items-center justify-between w-full q-py-xs"):
                        ui.label(sd.name).classes("text-sm")
                        ui.button("", on_click=lambda s=sd.name: open_output_folder(s),
                                  icon="open_in_new").props("flat dense round size=sm")
            with ui.card().props("flat bordered").classes("flex-1"):
                ui.label("Arquivos").classes("text-base font-bold q-mb-sm")
                all_files = sorted(OUTPUT_DIR.rglob("*")) if OUTPUT_DIR.exists() else []
                if not all_files:
                    ui.label("Nenhum arquivo gerado.").classes("text-sm text-gray-400")
                else:
                    for f in all_files:
                        if f.is_dir():
                            continue
                        rel = f.relative_to(OUTPUT_DIR)
                        size = f.stat().st_size
                        size_str = f"{size/1024:.1f} KB" if size > 1024 else f"{size} B"
                        with ui.row().classes("items-center justify-between w-full q-py-xs"):
                            ui.label(str(rel)).classes("text-xs text-gray-300")
                            ui.label(size_str).classes("text-xs text-gray-500")


# ── Configure ────────────────────────────────────────────────────────────────

CONFIGURE_PREVIEW_JS = r"""
let configureViewer = null;
let dragState = null;
let _manualMode = false;

function initConfigureViewer() {
  console.log('[Corte] initConfigureViewer');
  configureViewer = { scale: 1, panX: 0, panY: 0, dragging: false, startX: 0, startY: 0 };
  document.addEventListener('mouseup', function() { if (configureViewer) configureViewer.dragging = false; });
}

function _findPanel(el) {
  let depth = 0;
  while (el && el !== document && el !== null && depth < 20) {
    if (el.getAttribute && el.getAttribute('data-sheet') !== null) {
      console.log('[Corte] _findPanel found panel at depth', depth, el.tagName, 'data-sheet=', el.getAttribute('data-sheet'));
      return el;
    }
    el = el.parentNode;
    depth++;
  }
  console.log('[Corte] _findPanel: no panel found (depth=' + depth + ')');
  return null;
}

function confViewerUpdate() {
  const el = document.getElementById('svg-conf-preview');
  if (el) {
    el.style.transform = 'translate(' + configureViewer.panX + 'px,' + configureViewer.panY + 'px) scale(' + configureViewer.scale + ')';
    el.style.transformOrigin = '0 0';
  }
}

function _confViewerSyncSlider(val) {
  var el = document.querySelector('.conf-zoom-slider');
  if (!el) return;
  var inp = el.querySelector('input');
  if (!inp) return;
  var setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
  setter.call(inp, String(val));
  inp.dispatchEvent(new Event('input', { bubbles: true }));
}

function confViewerReset() {
  if (!configureViewer) initConfigureViewer();
  configureViewer.scale = 1; configureViewer.panX = 0; configureViewer.panY = 0;
  confViewerUpdate();
  _confViewerSyncSlider(1);
}

function confViewerZoom(val) {
  if (!configureViewer) initConfigureViewer();
  configureViewer.scale = parseFloat(val);
  confViewerUpdate();
  _confViewerSyncSlider(parseFloat(val));
}

// ── Style injection for drag feedback ──────────────────────────────
(function injectDragStyles() {
  var style = document.createElement('style');
  style.textContent =
    '#svg-conf-preview[data-manual-mode="true"] g.drg-panel { cursor: move; }' +
    '#svg-conf-preview[data-manual-mode="true"] g.drg-panel:hover rect { stroke-width: 2 !important; stroke: #000 !important; }' +
    '#svg-conf-preview g.drg-panel.drg-active rect { stroke-width: 2.5 !important; stroke: #ff4444 !important; }' +
    '#svg-conf-preview g.drg-panel.drg-drag rect { stroke-width: 3 !important; stroke: #00aaff !important; }' +
    '.manual-active { border-bottom: 2px solid currentColor !important; }';
  document.head.appendChild(style);
  console.log('[Corte] drag styles injected');
})();

// ── Event listeners (delegated) — ÚNICO mousedown unificado ───────
document.addEventListener('mousedown', function(ev) {
  var preview = document.getElementById('svg-conf-preview');
  if (!preview || !preview.contains(ev.target)) return;

  // MODO TEXTO tem prioridade máxima
  if (isTextMode()) {
    // Ctrl+drag → pan (passa para o handler de pan abaixo)
    if (ev.ctrlKey) {
      if (!configureViewer) initConfigureViewer();
      configureViewer.dragging = true;
      configureViewer.startX = ev.clientX - configureViewer.panX;
      configureViewer.startY = ev.clientY - configureViewer.panY;
      preview.style.cursor = 'grabbing';
      return;
    }
    ev.preventDefault();
    ev.stopPropagation();
    var textEl = _findText(ev.target);
    if (textEl) {
      _selectText(textEl);
      var tid = textEl.getAttribute('data-text-id') || textEl._virtual_tid;
      var canDrag = textEl.getAttribute('data-text-id') !== null;
      if (canDrag) {
        var curX = parseFloat(textEl.getAttribute('x') || 0);
        var curY = parseFloat(textEl.getAttribute('y') || 0);
        _textDragState = {
          el: textEl,
          startMouseX: ev.clientX,
          startMouseY: ev.clientY,
          startX: curX,
          startY: curY,
          tid: textEl.getAttribute('data-text-id'),
          prop: textEl.getAttribute('data-text-prop'),
        };
      }
    } else {
      _deselectText();
    }
    return;
  }

  var panel = _findPanel(ev.target);

  // MODO MANUAL + Alt → rotacionar painel
  if (panel && ev.altKey && isManualMode()) {
    ev.preventDefault();
    ev.stopPropagation();
    console.log('[Corte] Panel rotate 90°, sheet=' + panel.getAttribute('data-sheet') + ' idx=' + panel.getAttribute('data-idx'));
    _sendPanelAction({
      action: 'rotate',
      sheet: parseInt(panel.getAttribute('data-sheet')),
      idx: parseInt(panel.getAttribute('data-idx')),
    });
    return;
  }

  // MODO MANUAL → drag de painel (sem modificadores)
  if (isManualMode() && panel && !ev.ctrlKey) {
    ev.preventDefault();
    ev.stopPropagation();
    console.log('[Corte] Panel drag START, sheet=' + panel.getAttribute('data-sheet') + ' idx=' + panel.getAttribute('data-idx'));
    panelDragStart(ev, panel);
    return;
  }

  // MODO NORMAL ou Ctrl+click → pan do viewer
  if (!configureViewer) initConfigureViewer();
  configureViewer.dragging = true;
  configureViewer.startX = ev.clientX - configureViewer.panX;
  configureViewer.startY = ev.clientY - configureViewer.panY;
  preview.style.cursor = 'grabbing';
});
document.addEventListener('mousemove', function(ev) {
  if (dragState) { panelDragMove(ev); return; }
  if (!configureViewer || !configureViewer.dragging) return;
  var preview = document.getElementById('svg-conf-preview');
  if (!preview) return;
  configureViewer.panX = ev.clientX - configureViewer.startX;
  configureViewer.panY = ev.clientY - configureViewer.startY;
  confViewerUpdate();
});
document.addEventListener('mouseup', function(ev) {
  if (dragState) { panelDragEnd(ev); return; }
  if (configureViewer) {
    configureViewer.dragging = false;
    var preview = document.getElementById('svg-conf-preview');
    if (preview) preview.style.cursor = 'grab';
  }
});
document.addEventListener('mouseleave', function(ev) {
  if (!dragState) return;
  var preview = document.getElementById('svg-conf-preview');
  if (preview && preview.contains(ev.target)) return;
  console.log('[Corte] mouseleave — cancelling drag');
  panelDragEnd(ev);
});
document.addEventListener('wheel', function(ev) {
  var preview = document.getElementById('svg-conf-preview');
  if (!preview || !preview.contains(ev.target)) return;
  if (!ev.ctrlKey) return;
  ev.preventDefault();
  if (!configureViewer) initConfigureViewer();
  const factor = ev.deltaY > 0 ? 0.9 : 1.1;
  const newScale = Math.max(0.1, Math.min(10, configureViewer.scale * factor));
  confViewerZoom(newScale);
}, { passive: false });

initConfigureViewer();

function isManualMode() { return _manualMode; }

function _getClientId() {
  if (window.__nicegui_client_id) return window.__nicegui_client_id;
  // NiceGUI 2.x injeta o client id como variável JS global via _nicegui
  if (window._nicegui && window._nicegui.client_id) return window._nicegui.client_id;
  // fallback: tenta extrair do cookie
  var m = document.cookie.match(/(?:^|;\s*)client_id=([^;]+)/);
  if (m) return decodeURIComponent(m[1]);
  return '';
}

function _sendPanelAction(data) {
  data.t = Date.now();
  data.clientId = _getClientId();
  // salva estado do viewer antes de re-render
  window._savedViewer = configureViewer ? {
    scale: configureViewer.scale,
    panX: configureViewer.panX,
    panY: configureViewer.panY
  } : null;
  console.log('[Corte] sendPanelAction', JSON.stringify(data));
  fetch('/api/panel-action', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data)
  }).catch(function(e) { console.error('[Corte] sendPanelAction fetch error', e); });
}

// ── Panel Drag & Drop ──────────────────────────────────────────────
function panelDragStart(ev, panel) {
  if (!configureViewer) initConfigureViewer();
  const ox = parseFloat(panel.getAttribute('data-ox') || 0);
  const oy = parseFloat(panel.getAttribute('data-oy') || 0);
  const scale = parseFloat(panel.getAttribute('data-scale') || 1);
  const width = parseFloat(panel.getAttribute('data-width') || 0);
  const height = parseFloat(panel.getAttribute('data-height') || 0);
  const sheetWidth = parseFloat(panel.getAttribute('data-sheet-width') || 0);
  const sheetHeight = parseFloat(panel.getAttribute('data-sheet-height') || 0);
  const transform = panel.getAttribute('transform');
  const tMatch = transform ? transform.match(/translate\(([^,]+),\s*([^)]+)\)/) : null;
  const currentTx = tMatch ? parseFloat(tMatch[1]) : 0;
  const currentTy = tMatch ? parseFloat(tMatch[2]) : 0;
  console.log('[Corte] DragStart attrs: ox='+ox+' oy='+oy+' scale='+scale+' w='+width+' h='+height+' tx='+currentTx+' ty='+currentTy+' sheetW='+sheetWidth+' sheetH='+sheetHeight);
  console.log('[Corte] DragStart calc: mmX='+((currentTx-ox)/scale)+' mmY='+((currentTy-oy)/scale));
  dragState = {
    sheet: parseInt(panel.getAttribute('data-sheet')),
    idx: parseInt(panel.getAttribute('data-idx')),
    element: panel,
    startX: ev.clientX,
    startY: ev.clientY,
    initialTx: currentTx,
    initialTy: currentTy,
    scale: scale,
    ox: ox,
    oy: oy,
    width: width,
    height: height,
    sheetWidth: sheetWidth,
    sheetHeight: sheetHeight,
  };
  panel.classList.add('drg-drag');
}

function panelDragMove(ev) {
  if (!dragState) return;
  ev.preventDefault();
  const svgEl = document.querySelector('#svg-conf-preview svg');
  if (!svgEl) return;
  const vb = svgEl.getAttribute('viewBox').split(' ').map(Number);
  const vbW = vb[2];
  const bcr = svgEl.getBoundingClientRect();
  const pxPerVbUnit = bcr.width / vbW;

  const dx = (ev.clientX - dragState.startX) / pxPerVbUnit;
  const dy = (ev.clientY - dragState.startY) / pxPerVbUnit;

  let newTx = dragState.initialTx + dx;
  let newTy = dragState.initialTy + dy;

  let mmX = (newTx - dragState.ox) / dragState.scale;
  let mmY = (newTy - dragState.oy) / dragState.scale;

  const w = dragState.width;
  const h = dragState.height;
  const sheetW = dragState.sheetWidth;
  const sheetH = dragState.sheetHeight;

  const SNAP_THRESHOLD = 4.0; // mm

  let targetsX = [0, sheetW, sheetW - w];
  let targetsY = [0, sheetH, sheetH - h];

  const allPanels = svgEl.querySelectorAll('g.drg-panel');
  allPanels.forEach(p => {
    if (p === dragState.element) return;
    if (parseInt(p.getAttribute('data-sheet')) !== dragState.sheet) return;
    const px = parseFloat(p.getAttribute('data-x') || 0);
    const py = parseFloat(p.getAttribute('data-y') || 0);
    const pw = parseFloat(p.getAttribute('data-width') || 0);
    const ph = parseFloat(p.getAttribute('data-height') || 0);

    // snap com KERF: espaço uniforme de corte entre peças
    const KERF = 3.0;
    targetsX.push(px, px + pw + KERF, px - w - KERF, px + pw / 2);
    targetsY.push(py, py + ph + KERF, py - h - KERF, py + ph / 2);
  });

  let bestDistX = SNAP_THRESHOLD + 1;
  let bestMmX = mmX;
  targetsX.forEach(tx => {
    const d1 = Math.abs(mmX - tx);
    if (d1 < bestDistX) { bestDistX = d1; bestMmX = tx; }
    const d2 = Math.abs((mmX + w) - tx);
    if (d2 < bestDistX) { bestDistX = d2; bestMmX = tx - w; }
    const d3 = Math.abs((mmX + w / 2) - tx);
    if (d3 < bestDistX) { bestDistX = d3; bestMmX = tx - w / 2; }
  });
  if (bestDistX <= SNAP_THRESHOLD) mmX = bestMmX;

  let bestDistY = SNAP_THRESHOLD + 1;
  let bestMmY = mmY;
  targetsY.forEach(ty => {
    const d1 = Math.abs(mmY - ty);
    if (d1 < bestDistY) { bestDistY = d1; bestMmY = ty; }
    const d2 = Math.abs((mmY + h) - ty);
    if (d2 < bestDistY) { bestDistY = d2; bestMmY = ty - h; }
    const d3 = Math.abs((mmY + h / 2) - ty);
    if (d3 < bestDistY) { bestDistY = d3; bestMmY = ty - h / 2; }
  });
  if (bestDistY <= SNAP_THRESHOLD) mmY = bestMmY;

  newTx = mmX * dragState.scale + dragState.ox;
  newTy = mmY * dragState.scale + dragState.oy;

  dragState.element.setAttribute('transform', 'translate(' + newTx + ', ' + newTy + ')');

  dragState.currentTx = newTx;
  dragState.currentTy = newTy;
}

function panelDragEnd(ev) {
  if (!dragState) return;
  dragState.element.classList.remove('drg-drag');
  dragState.element.classList.add('drg-active');
  setTimeout(function() { if (dragState && dragState.element) dragState.element.classList.remove('drg-active'); }, 1500);
  var tx = dragState.currentTx !== undefined ? dragState.currentTx : dragState.initialTx;
  var ty = dragState.currentTy !== undefined ? dragState.currentTy : dragState.initialTy;
  var mmX = (tx - dragState.ox) / dragState.scale;
  var mmY = (ty - dragState.oy) / dragState.scale;
  _sendPanelAction({
    action: 'drop',
    sheet: dragState.sheet,
    idx: dragState.idx,
    x: mmX,
    y: mmY
  });
  dragState = null;
}

// ── Text Mode ─────────────────────────────────────────────────────
let _textMode = false;
let _selectedText = null;
let _textDragState = null;

function isTextMode() { return _textMode; }

function _setTextMode(val) {
  _textMode = val;
  // update cursor on preview
  var preview = document.getElementById('svg-conf-preview');
  if (preview) preview.style.cursor = val ? 'crosshair' : 'grab';
}

function _selectText(el) {
  // deselect previous
  if (_selectedText && _selectedText !== el) {
    _selectedText.removeAttribute('data-text-selected');
    _selectedText.style.textDecoration = '';
  }
  _selectedText = el;
  if (el) {
    el.setAttribute('data-text-selected', '1');
    // para <text> normal sublinha; para <g> do carimbo a cor vem do CSS
    if (el.tagName && el.tagName.toLowerCase() === 'text') {
      el.style.textDecoration = 'underline';
    }
    var tid = el.getAttribute('data-text-id') || el._virtual_tid || '?';
    var prop = el.getAttribute('data-text-prop') || el._virtual_prop || '?';
    var fs = parseFloat(el.getAttribute('font-size') || el.style.fontSize || 3.5);
    console.log('[Texto] selecionado: id=' + tid + ' prop=' + prop + ' font-size=' + fs);
  }
}

function _deselectText() {
  if (_selectedText) {
    _selectedText.removeAttribute('data-text-selected');
    _selectedText.style.textDecoration = '';
    _selectedText = null;
  }
}

function _sendTextAction(data) {
  data.t = Date.now();
  data.clientId = _getClientId();
  console.log('[Texto] action', JSON.stringify(data));
  fetch('/api/text-action', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data)
  }).catch(function(e) { console.error('[Texto] fetch error', e); });
}

function _findText(el) {
  let depth = 0;
  while (el && depth < 15) {
    // texto com data-text-id direto
    if (el.tagName && el.tagName.toLowerCase() === 'text' &&
        el.getAttribute && el.getAttribute('data-text-id')) {
      return el;
    }
    // grupo do carimbo (drg-stamp) — qualquer texto filho representa stamp
    if (el.getAttribute && el.getAttribute('data-text-id') === 'stamp') {
      // retorna o el como proxy — pode ser o <g> ou um <text> filho
      // usamos o <g> mesmo, guardando virtual attrs
      el._virtual_tid = 'stamp';
      el._virtual_prop = 'font_size_stamp';
      return el;
    }
    // texto dentro de um painel (rótulo) — representa font_size_label
    if (el.tagName && el.tagName.toLowerCase() === 'text') {
      let parent = el.parentNode;
      while (parent && parent !== document) {
        if (parent.classList && parent.classList.contains('drg-panel')) {
          el._virtual_tid = 'label';
          el._virtual_prop = 'font_size_label';
          return el;
        }
        parent = parent.parentNode;
      }
    }
    el = el.parentNode;
    depth++;
  }
  return null;
}


document.addEventListener('mousemove', function(ev) {
  if (!_textDragState) return;
  ev.preventDefault();
  var svgEl = document.querySelector('#svg-conf-preview svg');
  if (!svgEl) return;
  var vb = svgEl.getAttribute('viewBox').split(' ').map(Number);
  var bcr = svgEl.getBoundingClientRect();
  var pxPerUnit = bcr.width / vb[2];
  var dx = (ev.clientX - _textDragState.startMouseX) / pxPerUnit;
  var dy = (ev.clientY - _textDragState.startMouseY) / pxPerUnit;
  // move element visually
  _textDragState.el.setAttribute('x', _textDragState.startX + dx);
  _textDragState.el.setAttribute('y', _textDragState.startY + dy);
  _textDragState.currentDx = dx;
  _textDragState.currentDy = dy;
});

document.addEventListener('mouseup', function(ev) {
  if (!_textDragState) return;
  var dx = _textDragState.currentDx || 0;
  var dy = _textDragState.currentDy || 0;
  if (Math.abs(dx) > 1 || Math.abs(dy) > 1) {
    _sendTextAction({
      action: 'move',
      tid: _textDragState.tid,
      prop: _textDragState.prop,
      dx: dx,
      dy: dy,
    });
  }
  _textDragState.el.style.cursor = '';
  _textDragState = null;
});

// Scroll over selected text — resize font
document.addEventListener('wheel', function(ev) {
  if (!isTextMode() || !_selectedText) return;
  var preview = document.getElementById('svg-conf-preview');
  if (!preview || !preview.contains(ev.target)) return;
  // only if ctrl is NOT held (ctrl+scroll = zoom, already handled)
  if (ev.ctrlKey) return;
  ev.preventDefault();
  ev.stopPropagation();
  var fs = parseFloat(_selectedText.getAttribute('font-size') ||
    (_selectedText.querySelector && _selectedText.querySelector('text') ?
      _selectedText.querySelector('text').getAttribute('font-size') : null) || 3.5);
  var delta = ev.deltaY > 0 ? -0.25 : 0.25;
  var newFs = Math.max(1.5, Math.round((fs + delta) * 4) / 4);  // 0.25 step, min 1.5
  _selectedText.setAttribute('font-size', newFs);
  _sendTextAction({
    action: 'resize',
    tid: _selectedText.getAttribute('data-text-id') || _selectedText._virtual_tid,
    prop: _selectedText.getAttribute('data-text-prop') || _selectedText._virtual_prop,
    font_size: newFs,
  });
}, { capture: true, passive: false });

// Inject text mode styles
(function injectTextStyles() {
  var s = document.createElement('style');
  s.textContent =
    '#svg-conf-preview[data-text-mode="true"] text[data-text-id] { cursor: move !important; pointer-events: all !important; }' +
    '#svg-conf-preview[data-text-mode="true"] text[data-text-id]:hover { opacity: 0.6; }' +
    '#svg-conf-preview[data-text-mode="true"] g.drg-panel text { cursor: ns-resize !important; pointer-events: all !important; }' +
    '#svg-conf-preview[data-text-mode="true"] g.drg-panel text:hover { opacity: 0.6; }' +
    '#svg-conf-preview[data-text-mode="true"] g.drg-stamp { cursor: ns-resize !important; pointer-events: all !important; }' +
    '#svg-conf-preview[data-text-mode="true"] g.drg-stamp:hover text { opacity: 0.6; }' +
    '#svg-conf-preview text[data-text-selected="1"] { text-decoration: underline; fill: #1565c0 !important; }' +
    '#svg-conf-preview g[data-text-selected="1"] text { fill: #1565c0 !important; }' +
    '.text-mode-active { border-bottom: 2px solid currentColor !important; }';
  document.head.appendChild(s);
})();
"""


def _preview_svg_with_zoom(svg_content: str, manual_mode: bool = False, text_mode: bool = False) -> str:
    mode_attr = ' data-manual-mode="true"' if manual_mode else ''
    text_attr = ' data-text-mode="true"' if text_mode else ''
    return (
        f'<div id="svg-conf-preview" class="conf-svg-preview"'
        f'  style="transform-origin:0 0;cursor:grab;user-select:none;display:inline-block"{mode_attr}{text_attr}>'
        f'{svg_content}</div>'
    )

def _tab_corte(plan_ref, style, p_ref, action_reg, on_cabinet_change=None, refresh_preview=None, preview_updaters=None):
    from drawings.config import CutPlanStyle, COLOR_SCHEMES, PAGE_DIMENSIONS
    cabinet_opts = {"Satélite S-165": "sat", "Subwoofer Dual 10": "sub", "Sistema 2.1": "sistema"}
    color_pickers = []
    color_select_ref = [None]
    preview = [None]

    def _sync_colors():
        for pi, inp in enumerate(color_pickers):
            if pi < len(style.colors):
                style.colors[pi] = inp.value

    manual_mode = [False]
    text_mode = [False]

    def _update_preview():
        _sync_colors()
        ui.run_javascript("""
            window._savedViewer = configureViewer ? {scale: configureViewer.scale, panX: configureViewer.panX, panY: configureViewer.panY} : null;
            var el = document.getElementById('svg-conf-preview');
            if (el) el.style.visibility = 'hidden';
        """)
        svg = _render_cutplan_svg(plan_ref[0], "PREVIEW — PLANTA DE CORTE", style, interactive=manual_mode[0])
        if preview[0] is not None:
            preview[0].clear()
            with preview[0]:
                ui.html(_preview_svg_with_zoom(svg, manual_mode=manual_mode[0], text_mode=text_mode[0]))
            ui.run_javascript("""
                if (window._savedViewer) {
                    setTimeout(function() {
                        if (configureViewer) {
                            configureViewer.scale = window._savedViewer.scale;
                            configureViewer.panX  = window._savedViewer.panX;
                            configureViewer.panY  = window._savedViewer.panY;
                            confViewerUpdate();
                        }
                        window._savedViewer = null;
                        var el = document.getElementById('svg-conf-preview');
                        if (el) el.style.visibility = 'visible';
                    }, 50);
                } else {
                    var el = document.getElementById('svg-conf-preview');
                    if (el) el.style.visibility = 'visible';
                }
            """)
    if refresh_preview is not None:
        refresh_preview[0] = _update_preview
    if preview_updaters is not None:
        preview_updaters.append(_update_preview)

    def _check_overlap(plan, sheet_idx, moved_idx) -> bool:
        sheet = plan.sheets[sheet_idx]
        mp = sheet.panels[moved_idx]
        gap = 0.5
        for i, other in enumerate(sheet.panels):
            if i == moved_idx:
                continue
            if (mp.x < other.x + other.width + gap and
                mp.x + mp.width + gap > other.x and
                mp.y < other.y + other.height + gap and
                mp.y + mp.height + gap > other.y):
                return True
        return False

    def _on_panel_drop(data: str):
        if not data:
            return
        try:
            import json
            msg = json.loads(data)
            plan = plan_ref[0]
            sheet = plan.sheets[msg["sheet"]]
            panel = sheet.panels[msg["idx"]]
            sheet = plan.sheets[msg["sheet"]]
            panel = sheet.panels[msg["idx"]]
            if msg.get("action") == "rotate":
                cx = panel.x + panel.width / 2
                cy = panel.y + panel.height / 2
                panel.width, panel.height = panel.height, panel.width
                panel.x = cx - panel.width / 2
                panel.y = cy - panel.height / 2
                panel.rotated = not panel.rotated
                if _check_overlap(plan, msg["sheet"], msg["idx"]):
                    panel.width, panel.height = panel.height, panel.width
                    panel.x = cx - panel.width / 2
                    panel.y = cy - panel.height / 2
                    panel.rotated = not panel.rotated
                    ui.notify("Sobreposição ao rotacionar!", type="warning")
                else:
                    ui.notify("Painel rotacionado 90°", type="positive")
                _update_preview()
                return

            if msg.get("action") != "drop":
                return
            new_x = float(msg.get("x", panel.x))
            new_y = float(msg.get("y", panel.y))
            old_x, old_y = panel.x, panel.y
            panel.x, panel.y = new_x, new_y
            if _check_overlap(plan, msg["sheet"], msg["idx"]):
                panel.x, panel.y = old_x, old_y
                ui.notify("Sobreposição detectada! Posição revertida.", type="warning")
            _update_preview()
        except Exception:
            pass

    def _on_color_scheme(scheme: str):
        style.set_color_scheme(scheme)
        for pi, inp in enumerate(color_pickers):
            if pi < len(style.colors):
                inp.value = style.colors[pi]
        _update_preview()

    def _reset_defaults():
        defaults = CutPlanStyle()
        for k in CutPlanStyle.__dataclass_fields__:
            setattr(style, k, getattr(defaults, k))
        color_select_ref[0].value = style.color_scheme
        for pi, inp in enumerate(color_pickers):
            if pi < len(defaults.colors):
                inp.value = defaults.colors[pi]
        _update_preview()

    def _save_to_profile():
        _sync_colors()
        p = p_ref[0]
        p.cutplan_style = CutPlanStyle(**asdict(style))
        name = current_profile_name or "default"
        save_profile(p, profile_path(name))
        ui.notify("Estilo salvo no perfil!", type="positive")

    def _load_from_profile():
        p = p_ref[0]
        for k in CutPlanStyle.__dataclass_fields__:
            setattr(style, k, getattr(p.cutplan_style, k))
        color_select_ref[0].value = style.color_scheme
        for pi, inp in enumerate(color_pickers):
            if pi < len(p.cutplan_style.colors):
                inp.value = p.cutplan_style.colors[pi]
        _update_preview()
        ui.notify("Estilo carregado do perfil!", type="info")

    def _export_svg():
        _sync_colors()
        out = OUTPUT_DIR / "exportado" / "planta_de_corte_configurada.svg"
        out.parent.mkdir(parents=True, exist_ok=True)
        svg = _render_cutplan_svg(plan_ref[0], "EXPORTADO — PLANTA DE CORTE", style)
        out.write_text(svg, encoding="utf-8")
        ui.notify("SVG exportado", type="positive")

    def _export_png():
        _sync_colors()
        out = OUTPUT_DIR / "exportado" / "planta_de_corte_configurada.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        plan_to_png(plan_ref[0], str(out), "EXPORTADO — PLANTA DE CORTE")
        ui.notify("PNG exportado", type="positive")

    def _export_pdf():
        _sync_colors()
        out = OUTPUT_DIR / "exportado" / "planta_de_corte_configurada.pdf"
        out.parent.mkdir(parents=True, exist_ok=True)
        plan_to_pdf_visual(plan_ref[0], str(out), "EXPORTADO — PLANTA DE CORTE")
        ui.notify("PDF exportado", type="positive")

    _cfg_dialog = [None]
    # Referências aos inputs de fonte para sincronização bidirecional
    _font_inputs: dict[str, object] = {}

    def _sync_font_inputs():
        """Atualiza os inputs do CONFIG com os valores atuais do estilo."""
        mapping = {
            "font_size_title": "font_size_title",
            "font_size_label": "font_size_label",
            "font_size_header": "font_size_header",
            "font_size_stamp": "font_size_stamp",
        }
        for key, prop in mapping.items():
            inp = _font_inputs.get(key)
            if inp is not None:
                try:
                    inp.value = str(getattr(style, prop))
                except Exception:
                    pass

    def _open_config():
        nonlocal color_pickers, color_select_ref
        color_pickers = []
        color_select_ref = [None]
        d = ui.dialog()
        _cfg_dialog[0] = d
        with d, ui.card().props("flat bordered").classes("min-w-[400px] max-h-[80vh] overflow-y-auto"):
            with ui.column().classes("w-full gap-4"):
                with ui.expansion("Interativo", icon="touch_app", value=True, group="config").classes("w-full"):
                    ui.label("Ative com o botão MANUAL na barra superior.").classes("text-xs text-gray-400")

                    def _auto_optimize():
                        from cut_plan.optimizer import CutPlan, CutSheet, PlacedRect
                        plan = plan_ref[0]
                        sheet_dims = [(s.sheet_width, s.sheet_height) for s in plan.sheets]
                        all_panels = [p for s in plan.sheets for p in s.panels]
                        rects = [PlacedRect(p.width, p.height, p.label, p.part_name) for p in all_panels]
                        plan = CutPlan.optimize(rects, sheet_dims, plan.cabinet_name)
                        plan_ref[0] = plan
                        _update_preview()
                        ui.notify("Re-otimizado!", type="positive")

                    ui.button("Auto-otimizar", on_click=_auto_optimize,
                              icon="auto_fix_high").props("color=secondary").classes("w-full q-mt-sm")
                    ui.label("Arraste os painéis para reposicionar manualmente.").classes("text-xs text-gray-400")

                with ui.expansion("Fontes", icon="font_download", group="config").classes("w-full"):
                    inp_title = ui.input("Título", value=str(style.font_size_title)).props("outlined dense type=number step=0.25") \
                        .on("blur", lambda e: (setattr(style, "font_size_title", float(e.value)), _update_preview()))
                    _font_inputs["font_size_title"] = inp_title

                    inp_label = ui.input("Rótulo", value=str(style.font_size_label)).props("outlined dense type=number step=0.25") \
                        .on("blur", lambda e: (setattr(style, "font_size_label", float(e.value)), _update_preview()))
                    _font_inputs["font_size_label"] = inp_label

                    inp_header = ui.input("Cabeçalho", value=str(style.font_size_header)).props("outlined dense type=number step=0.25") \
                        .on("blur", lambda e: (setattr(style, "font_size_header", float(e.value)), _update_preview()))
                    _font_inputs["font_size_header"] = inp_header

                    inp_stamp = ui.input("Legenda", value=str(style.font_size_stamp)).props("outlined dense type=number step=0.25") \
                        .on("blur", lambda e: (setattr(style, "font_size_stamp", float(e.value)), _update_preview()))
                    _font_inputs["font_size_stamp"] = inp_stamp

                with ui.expansion("Layout", icon="grid_view", group="config").classes("w-full"):
                    ui.input("Espaçamento", value=str(style.sheet_spacing)).props("outlined dense type=number step=1") \
                        .on("blur", lambda e: (setattr(style, "sheet_spacing", float(e.value)), _update_preview()))
                    ui.input("Margem", value=str(style.margin)).props("outlined dense type=number step=1") \
                        .on("blur", lambda e: (setattr(style, "margin", float(e.value)), _update_preview()))
                    ui.input("Opacidade", value=str(style.fill_opacity)).props("outlined dense type=number step=0.05 min=0 max=1") \
                        .on("blur", lambda e: (setattr(style, "fill_opacity", float(e.value)), _update_preview()))
                    ui.input("Traço", value=str(style.stroke_width)).props("outlined dense type=number step=0.1 min=0.1") \
                        .on("blur", lambda e: (setattr(style, "stroke_width", float(e.value)), _update_preview()))
                    ui.checkbox("Mostrar rótulos", value=style.show_labels) \
                        .on("change", lambda e: (setattr(style, "show_labels", e.value), _update_preview()))

                with ui.expansion("Cores", icon="palette", group="config").classes("w-full"):
                    color_select_ref[0] = ui.select(list(COLOR_SCHEMES.keys()), value=style.color_scheme,
                                                    on_change=lambda e: _on_color_scheme(e.value),
                                                    label="Esquema").props("outlined").classes("w-full")
                    with ui.column().classes("gap-1 q-mt-sm"):
                        for pi in range(min(10, len(style.colors))):
                            with ui.row().classes("items-center gap-2 w-full"):
                                ui.label(f"C{pi+1}").classes("text-xs w-[20px] text-gray-400")
                                inp = ui.color_picker(value=style.colors[pi]) \
                                    .on("change", lambda e, idx=pi: (
                                        style.colors.__setitem__(idx, e.value) if idx < len(style.colors) else None,
                                        _update_preview()
                                    )).props("flat dense").classes("flex-1")
                                color_pickers.append(inp)

                with ui.expansion("Resetar", icon="restart_alt", group="config").classes("w-full"):
                    ui.label("Restaura todas as configurações para os valores padrão.").classes("text-xs text-gray-400 q-mb-sm")
                    ui.button("Restaurar Padrão", on_click=_reset_defaults,
                              icon="restart_alt").props("color=negative").classes("w-full")

        d.open()
    action_reg["config"] = _open_config
    action_reg["preview"] = _update_preview
    action_reg["perfil"] = _save_to_profile
    action_reg["reset"] = _reset_defaults
    action_reg["svg"] = _export_svg
    action_reg["png"] = _export_png
    action_reg["pdf"] = _export_pdf
    action_reg["load"] = _load_from_profile

    def _toggle_mode():
        manual_mode[0] = not manual_mode[0]
        if manual_mode[0]:
            text_mode[0] = False
            ui.run_javascript("_setTextMode(false); var tb = document.querySelector('.text-mode-btn'); if(tb) tb.classList.remove('text-mode-active');")
        val = "true" if manual_mode[0] else "false"
        ui.run_javascript(f"_manualMode = {val}; document.querySelector('.manual-btn').classList.toggle('manual-active');")
        _update_preview()
    action_reg["manual"] = _toggle_mode

    def _on_text_action(data: str):
        if not data:
            return
        try:
            import json
            msg = json.loads(data)
            tid = msg.get("tid", "")
            action = msg.get("action", "")
            prop = msg.get("prop", "")
            overrides = style.text_overrides
            if tid not in overrides:
                overrides[tid] = {}
            if action == "resize" and prop:
                new_fs = float(msg.get("font_size", getattr(style, prop, 7)))
                overrides[tid]["font_size"] = new_fs
                if hasattr(style, prop):
                    setattr(style, prop, new_fs)
                _sync_font_inputs()
                ui.notify(f"Fonte '{tid}': {new_fs:.2f}pt", type="positive", timeout=1500)
                _update_preview()
            elif action == "move":
                dx = float(msg.get("dx", 0))
                dy = float(msg.get("dy", 0))
                overrides[tid]["dx"] = overrides[tid].get("dx", 0) + dx
                overrides[tid]["dy"] = overrides[tid].get("dy", 0) + dy
                ui.notify(f"Texto '{tid}' movido", type="positive", timeout=1500)
                _update_preview()
        except Exception as e:
            print(f"[text-action] handler erro: {e}")

    def _toggle_text_mode():
        text_mode[0] = not text_mode[0]
        if text_mode[0]:
            manual_mode[0] = False
            ui.run_javascript("_manualMode = false; var mb = document.querySelector('.manual-btn'); if(mb) mb.classList.remove('manual-active');")
        val = "true" if text_mode[0] else "false"
        ui.run_javascript(f"_setTextMode({val}); var tb = document.querySelector('.text-mode-btn'); if(tb) tb.classList.toggle('text-mode-active');")
        _update_preview()
    action_reg["texto"] = _toggle_text_mode

    with ui.column().classes("w-full flex-1 gap-0"):
        # Registra handler para este client via endpoint HTTP
        client_id = ui.context.client.id
        _panel_action_handlers[client_id] = _on_panel_drop
        _text_action_handlers[client_id] = _on_text_action
        # Injeta o client_id no JS para que fetch possa identificar a sessão
        ui.add_body_html(f'<script>window.__nicegui_client_id = "{client_id}";</script>')

        # Timer que processa as filas no loop correto do NiceGUI
        def _process_queue():
            for item in _panel_action_queue.pop(client_id, []):
                _on_panel_drop(item)
            for item in _text_action_queue.pop(client_id, []):
                _on_text_action(item)

        ui.timer(0.1, _process_queue)

        sz = PAGE_DIMENSIONS.get(style.page_size, (420, 297))
        with ui.row().classes("w-full items-center justify-between"):
            ui.label(f"Preview Corte • {sz[0]}×{sz[1]} mm").classes("text-xs text-gray-400")
            ui.label("Ctrl+scroll=zoom").classes("text-xs text-gray-400 italic")
        with ui.card().props("flat bordered no-padding").classes("w-full flex-1 overflow-auto").style("min-height: 500px"):
            preview[0] = ui.column()

    _update_preview()


def _tab_vistas(style, p_ref, action_reg, cab_type_ref, preview_updaters=None):
    from drawings.config import OrthoStyle, FONT_CHOICES, PAGE_DIMENSIONS
    from exporters.svg import svg_from_ortho, write_svg
    from drawings.orthographic import generate_satellite_orthographic, generate_subwoofer_orthographic
    preview = [None]
    text_mode = [False]

    def _gen_ortho():
        p = get_profile()
        if cab_type_ref[0] == "sub":
            sub_specs = build_subwoofer_spec(p)
            return generate_subwoofer_orthographic(sub_specs)
        else:
            specs = build_satellite_spec(p)
            return generate_satellite_orthographic(specs, p.satellite_driver)

    def _update_preview():
        views = _gen_ortho()
        svg = svg_from_ortho(views, "PREVIEW — VISTAS ORTOGRÁFICAS", style=style)
        if preview[0] is not None:
            ui.run_javascript("window._savedViewer = configureViewer ? {scale: configureViewer.scale, panX: configureViewer.panX, panY: configureViewer.panY} : null; var el = document.getElementById('svg-conf-preview'); if(el) el.style.visibility='hidden';")
            preview[0].clear()
            with preview[0]:
                ui.html(_preview_svg_with_zoom(svg, text_mode=text_mode[0]))
            ui.run_javascript("""
                if (window._savedViewer) {
                    setTimeout(function() {
                        if (configureViewer) { configureViewer.scale = window._savedViewer.scale; configureViewer.panX = window._savedViewer.panX; configureViewer.panY = window._savedViewer.panY; confViewerUpdate(); }
                        window._savedViewer = null;
                        var el = document.getElementById('svg-conf-preview'); if(el) el.style.visibility='visible';
                    }, 50);
                } else { var el = document.getElementById('svg-conf-preview'); if(el) el.style.visibility='visible'; }
            """)

    def _on_text_action_vistas(data: str):
        if not data:
            return
        try:
            import json
            msg = json.loads(data)
            tid = msg.get("tid", "")
            action = msg.get("action", "")
            overrides = style.text_overrides
            if tid not in overrides:
                overrides[tid] = {}
            if action == "resize":
                new_fs = float(msg.get("font_size", 7))
                overrides[tid]["font_size"] = new_fs
                ui.notify(f"Fonte '{tid}': {new_fs:.2f}pt", type="positive", timeout=1500)
                _update_preview()
            elif action == "move":
                overrides[tid]["dx"] = overrides[tid].get("dx", 0) + float(msg.get("dx", 0))
                overrides[tid]["dy"] = overrides[tid].get("dy", 0) + float(msg.get("dy", 0))
                ui.notify(f"Texto '{tid}' movido", type="positive", timeout=1500)
                _update_preview()
        except Exception as e:
            print(f"[text-vistas] erro: {e}")

    def _toggle_text_mode_vistas():
        text_mode[0] = not text_mode[0]
        val = "true" if text_mode[0] else "false"
        ui.run_javascript(f"_setTextMode({val}); var tb = document.querySelector('.text-mode-btn'); if(tb) tb.classList.toggle('text-mode-active');")
        _update_preview()
    action_reg["texto"] = _toggle_text_mode_vistas

    def _save():
        p = p_ref[0]
        p.ortho_style = OrthoStyle(**asdict(style))
        name = current_profile_name or "default"
        save_profile(p, profile_path(name))
        ui.notify("Estilo salvo no perfil!", type="positive")

    def _export_svg():
        views = _gen_ortho()
        out = OUTPUT_DIR / "exportado" / "vistas_ortograficas_configurada.svg"
        out.parent.mkdir(parents=True, exist_ok=True)
        svg = svg_from_ortho(views, "EXPORTADO — VISTAS ORTOGRÁFICAS", style=style)
        out.write_text(svg, encoding="utf-8")
        ui.notify("SVG exportado", type="positive")

    _cfg_dialog = [None]

    def _open_config():
        d = ui.dialog()
        _cfg_dialog[0] = d
        with d, ui.card().props("flat bordered").classes("min-w-[400px] max-h-[80vh] overflow-y-auto"):
            with ui.column().classes("w-full gap-4"):
                with ui.expansion("Margem e Espaçamento", icon="space_bar", group="config").classes("w-full"):
                    ui.input("Margem", value=str(style.margin)).props("outlined dense type=number step=1") \
                        .on("blur", lambda e: setattr(style, "margin", float(e.value)) or _update_preview())
                    ui.input("Espaçamento", value=str(style.spacing)).props("outlined dense type=number step=1") \
                        .on("blur", lambda e: setattr(style, "spacing", float(e.value)) or _update_preview())
                with ui.expansion("Aparência", icon="palette", group="config").classes("w-full"):
                    ui.select(FONT_CHOICES, value=style.font_family,
                              on_change=lambda e: setattr(style, "font_family", e.value) or _update_preview(),
                              label="Fonte").props("outlined").classes("w-full")
                    ui.color_picker(value=style.dimension_color) \
                        .on("change", lambda e: setattr(style, "dimension_color", e.value) or _update_preview()) \
                        .props("flat dense").classes("w-full")
                    ui.checkbox("Mostrar cotas", value=style.show_dimensions) \
                        .on("change", lambda e: setattr(style, "show_dimensions", e.value) or _update_preview())
                    ui.checkbox("Mostrar eixos", value=style.show_centerlines) \
                        .on("change", lambda e: setattr(style, "show_centerlines", e.value) or _update_preview())
                    ui.checkbox("Mostrar notas", value=style.show_notes) \
                        .on("change", lambda e: setattr(style, "show_notes", e.value) or _update_preview())
                with ui.expansion("Texto (data-text-id)", icon="text_fields", group="config").classes("w-full"):
                    ov = style.text_overrides
                    def _fs_input(tid, label, default_fs):
                        cur = ov.get(tid, {}).get("font_size", default_fs)
                        def _on_change(e, _tid=tid, _default=default_fs):
                            if _tid not in ov:
                                ov[_tid] = {}
                            ov[_tid]["font_size"] = float(e.value)
                            _update_preview()
                        ui.input(label, value=str(cur)).props("outlined dense type=number step=0.5 min=2 max=48") \
                            .on("blur", _on_change)
                    _fs_input("title", "Título (pt)", 6)
                    _fs_input("view_label_front", "View Label (pt)", 9)
        d.open()

    def _reset_defaults():
        defaults = OrthoStyle()
        for k in OrthoStyle.__dataclass_fields__:
            setattr(style, k, getattr(defaults, k))
        _update_preview()

    action_reg["config"] = _open_config
    action_reg["preview"] = _update_preview
    action_reg["perfil"] = _save
    action_reg["reset"] = _reset_defaults
    action_reg["svg"] = _export_svg
    if preview_updaters is not None:
        preview_updaters.append(_update_preview)

    # registra handler de texto
    client_id = ui.context.client.id
    _text_action_handlers[client_id] = _on_text_action_vistas

    def _process_queue_vistas():
        for item in _text_action_queue.pop(client_id, []):
            _on_text_action_vistas(item)
    ui.timer(0.1, _process_queue_vistas)

    with ui.column().classes("w-full flex-1 gap-3"):
        with ui.card().props("flat bordered no-padding").classes("w-full flex-1 overflow-auto").style("min-height: 500px"):
            preview[0] = ui.column()

    _update_preview()


def _tab_cortes(style, p_ref, action_reg, cab_type_ref, preview_updaters=None):
    from drawings.config import SectionStyle, FONT_CHOICES, PAGE_DIMENSIONS
    from exporters.svg import svg_from_section
    from drawings.sections import generate_satellite_sections, generate_subwoofer_sections
    preview = [None]
    text_mode = [False]

    def _gen_sections():
        p = get_profile()
        if cab_type_ref[0] == "sub":
            sub_specs = build_subwoofer_spec(p)
            return generate_subwoofer_sections(sub_specs, p.subwoofer_driver)
        else:
            specs = build_satellite_spec(p)
            return generate_satellite_sections(specs, p.satellite_driver)

    def _update_preview():
        sections = _gen_sections()
        svg = svg_from_section(sections, "PREVIEW — CORTES", style=style)
        if preview[0] is not None:
            preview[0].clear()
            with preview[0]:
                ui.html(_preview_svg_with_zoom(svg, text_mode=text_mode[0]))

    def _save():
        p = p_ref[0]
        p.section_style = SectionStyle(**asdict(style))
        name = current_profile_name or "default"
        save_profile(p, profile_path(name))
        ui.notify("Estilo salvo no perfil!", type="positive")

    def _export_svg():
        sections = _gen_sections()
        out = OUTPUT_DIR / "exportado" / "cortes_configurados.svg"
        out.parent.mkdir(parents=True, exist_ok=True)
        svg = svg_from_section(sections, "EXPORTADO — CORTES", style=style)
        out.write_text(svg, encoding="utf-8")
        ui.notify("SVG exportado", type="positive")

    _cfg_dialog = [None]

    def _open_config():
        d = ui.dialog()
        _cfg_dialog[0] = d
        with d, ui.card().props("flat bordered").classes("min-w-[400px] max-h-[80vh] overflow-y-auto"):
            with ui.column().classes("w-full gap-4"):
                with ui.expansion("Margem e Espaçamento", icon="space_bar", group="config").classes("w-full"):
                    ui.label("Margem e Espaçamento").classes("text-base font-bold q-mb-sm")
                    ui.input("Margem", value=str(style.margin)).props("outlined dense type=number step=1") \
                        .on("blur", lambda e: setattr(style, "margin", float(e.value)) or _update_preview())
                    ui.input("Espaçamento", value=str(style.spacing)).props("outlined dense type=number step=1") \
                        .on("blur", lambda e: setattr(style, "spacing", float(e.value)) or _update_preview())
                    ui.input("Colunas", value=str(style.columns)).props("outlined dense type=number step=1 min=1 max=4") \
                        .on("blur", lambda e: setattr(style, "columns", int(e.value)) or _update_preview())
                    ui.input("Largura min.", value=str(style.min_width)).props("outlined dense type=number step=5") \
                        .on("blur", lambda e: setattr(style, "min_width", float(e.value)) or _update_preview())

                with ui.expansion("Aparência", icon="palette", group="config").classes("w-full"):
                    ui.label("Aparência").classes("text-base font-bold q-mb-sm")
                    ui.select(FONT_CHOICES, value=style.font_family,
                              on_change=lambda e: setattr(style, "font_family", e.value) or _update_preview(),
                              label="Fonte").props("outlined").classes("w-full")
                    ui.color_picker(value=style.dimension_color) \
                        .on("change", lambda e: setattr(style, "dimension_color", e.value) or _update_preview()) \
                        .props("flat dense").classes("w-full")
                with ui.expansion("Texto (data-text-id)", icon="text_fields", group="config").classes("w-full"):
                    ov = style.text_overrides
                    def _fs_input(tid, label, default_fs):
                        cur = ov.get(tid, {}).get("font_size", default_fs)
                        def _on_change(e, _tid=tid, _default=default_fs):
                            if _tid not in ov:
                                ov[_tid] = {}
                            ov[_tid]["font_size"] = float(e.value)
                            _update_preview()
                        ui.input(label, value=str(cur)).props("outlined dense type=number step=0.5 min=2 max=48") \
                            .on("blur", _on_change)
                    _fs_input("title", "Título (pt)", 6)
                    _fs_input("section_label_A-A", "Label Corte A-A (pt)", 9)
                    _fs_input("section_label_B-B", "Label Corte B-B (pt)", 9)

        d.open()
    def _reset_defaults():
        defaults = SectionStyle()
        for k in SectionStyle.__dataclass_fields__:
            setattr(style, k, getattr(defaults, k))
        _update_preview()

    action_reg["config"] = _open_config
    action_reg["preview"] = _update_preview
    action_reg["perfil"] = _save
    action_reg["reset"] = _reset_defaults
    action_reg["svg"] = _export_svg
    if preview_updaters is not None:
        preview_updaters.append(_update_preview)

    def _on_text_action_cortes(data: str):
        if not data:
            return
        try:
            import json
            msg = json.loads(data)
            tid = msg.get("tid", "")
            action = msg.get("action", "")
            overrides = style.text_overrides
            if tid not in overrides:
                overrides[tid] = {}
            if action == "resize":
                new_fs = float(msg.get("font_size", 7))
                overrides[tid]["font_size"] = new_fs
                _update_preview()
            elif action == "move":
                overrides[tid]["dx"] = overrides[tid].get("dx", 0) + float(msg.get("dx", 0))
                overrides[tid]["dy"] = overrides[tid].get("dy", 0) + float(msg.get("dy", 0))
                _update_preview()
        except Exception as e:
            print(f"[text-cortes] erro: {e}")

    def _toggle_text_mode_cortes():
        text_mode[0] = not text_mode[0]
        val = "true" if text_mode[0] else "false"
        ui.run_javascript(f"_setTextMode({val}); var tb = document.querySelector('.text-mode-btn'); if(tb) tb.classList.toggle('text-mode-active');")
        _update_preview()
    action_reg["texto"] = _toggle_text_mode_cortes

    client_id = ui.context.client.id
    _text_action_handlers[client_id] = _on_text_action_cortes

    def _process_queue_cortes():
        for item in _text_action_queue.pop(client_id, []):
            _on_text_action_cortes(item)
    ui.timer(0.1, _process_queue_cortes)

    with ui.column().classes("w-full flex-1 gap-3"):
        ui.label("Preview Cortes").classes("text-xs text-gray-400")
        with ui.card().props("flat bordered").classes("w-full flex-1 overflow-auto").style("min-height: 500px"):
            preview[0] = ui.column()

    _update_preview()


def _tab_explodida(style, p_ref, action_reg, cab_type_ref, preview_updaters=None):
    from drawings.config import ExplodedStyle, FONT_CHOICES, PAGE_DIMENSIONS
    from exporters.svg import svg_from_exploded
    from drawings.exploded import generate_satellite_exploded, generate_subwoofer_exploded
    preview = [None]
    text_mode = [False]

    def _gen_exploded():
        p = get_profile()
        if cab_type_ref[0] == "sub":
            sub_specs = build_subwoofer_spec(p)
            return generate_subwoofer_exploded(sub_specs)
        else:
            specs = build_satellite_spec(p)
            return generate_satellite_exploded(specs)

    def _update_preview():
        ev = _gen_exploded()
        svg = svg_from_exploded(ev, "PREVIEW — VISTA EXPLODIDA", style=style)
        if preview[0] is not None:
            preview[0].clear()
            with preview[0]:
                ui.html(_preview_svg_with_zoom(svg, text_mode=text_mode[0]))

    def _save():
        p = p_ref[0]
        p.exploded_style = ExplodedStyle(**asdict(style))
        name = current_profile_name or "default"
        save_profile(p, profile_path(name))
        ui.notify("Estilo salvo no perfil!", type="positive")

    def _export_svg():
        ev = _gen_exploded()
        out = OUTPUT_DIR / "exportado" / "vista_explodida_configurada.svg"
        out.parent.mkdir(parents=True, exist_ok=True)
        svg = svg_from_exploded(ev, "EXPORTADO — VISTA EXPLODIDA", style=style)
        out.write_text(svg, encoding="utf-8")
        ui.notify("SVG exportado", type="positive")

    _cfg_dialog = [None]

    def _open_config():
        d = ui.dialog()
        _cfg_dialog[0] = d
        with d, ui.card().props("flat bordered").classes("min-w-[400px] max-h-[80vh] overflow-y-auto"):
            with ui.column().classes("w-full gap-4"):
                with ui.expansion("Margem e Balões", icon="space_bar", group="config").classes("w-full"):
                    ui.label("Margem e Balões").classes("text-base font-bold q-mb-sm")
                    ui.input("Margem", value=str(style.margin)).props("outlined dense type=number step=1") \
                        .on("blur", lambda e: setattr(style, "margin", float(e.value)) or _update_preview())
                    ui.input("Raio balão", value=str(style.balloon_radius)).props("outlined dense type=number step=0.5") \
                        .on("blur", lambda e: setattr(style, "balloon_radius", float(e.value)) or _update_preview())

                with ui.expansion("Aparência", icon="palette", group="config").classes("w-full"):
                    ui.label("Aparência").classes("text-base font-bold q-mb-sm")
                    ui.select(FONT_CHOICES, value=style.font_family,
                              on_change=lambda e: setattr(style, "font_family", e.value) or _update_preview(),
                              label="Fonte").props("outlined").classes("w-full")
                    ui.color_picker(value=style.balloon_fill) \
                        .on("change", lambda e: setattr(style, "balloon_fill", e.value) or _update_preview()) \
                        .props("flat dense").classes("w-full")
                with ui.expansion("Texto (data-text-id)", icon="text_fields", group="config").classes("w-full"):
                    ov = style.text_overrides
                    def _fs_input(tid, label, default_fs):
                        cur = ov.get(tid, {}).get("font_size", default_fs)
                        def _on_change(e, _tid=tid, _default=default_fs):
                            if _tid not in ov:
                                ov[_tid] = {}
                            ov[_tid]["font_size"] = float(e.value)
                            _update_preview()
                        ui.input(label, value=str(cur)).props("outlined dense type=number step=0.5 min=2 max=48") \
                            .on("blur", _on_change)
                    _fs_input("title", "Título (pt)", 6)

        d.open()
    def _reset_defaults():
        defaults = ExplodedStyle()
        for k in ExplodedStyle.__dataclass_fields__:
            setattr(style, k, getattr(defaults, k))
        _update_preview()

    action_reg["config"] = _open_config
    action_reg["preview"] = _update_preview
    action_reg["perfil"] = _save
    action_reg["reset"] = _reset_defaults
    action_reg["svg"] = _export_svg
    if preview_updaters is not None:
        preview_updaters.append(_update_preview)

    def _on_text_action_explodida(data: str):
        if not data:
            return
        try:
            import json
            msg = json.loads(data)
            tid = msg.get("tid", "")
            action = msg.get("action", "")
            overrides = style.text_overrides
            if tid not in overrides:
                overrides[tid] = {}
            if action == "resize":
                new_fs = float(msg.get("font_size", 7))
                overrides[tid]["font_size"] = new_fs
                _update_preview()
            elif action == "move":
                overrides[tid]["dx"] = overrides[tid].get("dx", 0) + float(msg.get("dx", 0))
                overrides[tid]["dy"] = overrides[tid].get("dy", 0) + float(msg.get("dy", 0))
                _update_preview()
        except Exception as e:
            print(f"[text-explodida] erro: {e}")

    def _toggle_text_mode_explodida():
        text_mode[0] = not text_mode[0]
        val = "true" if text_mode[0] else "false"
        ui.run_javascript(f"_setTextMode({val}); var tb = document.querySelector('.text-mode-btn'); if(tb) tb.classList.toggle('text-mode-active');")
        _update_preview()
    action_reg["texto"] = _toggle_text_mode_explodida

    client_id = ui.context.client.id
    _text_action_handlers[client_id] = _on_text_action_explodida

    def _process_queue_explodida():
        for item in _text_action_queue.pop(client_id, []):
            _on_text_action_explodida(item)
    ui.timer(0.1, _process_queue_explodida)

    with ui.column().classes("w-full flex-1 gap-3"):
        ui.label("Preview Vista Explodida").classes("text-xs text-gray-400")
        with ui.card().props("flat bordered no-padding").classes("w-full flex-1 overflow-auto").style("min-height: 500px"):
            preview[0] = ui.column()

    _update_preview()


@ui.page("/configure")
def configure_page():
    from nicegui import app
    ui.dark_mode().bind_value(app.storage.user, 'dark_mode')
    ui.add_head_html(f"<script>{CONFIGURE_PREVIEW_JS}</script>", shared=False)
    ui.add_head_html("""<style>
      .status-select .q-field__control { min-height: 0 !important; height: 24px !important; padding: 0 4px !important; }
      .status-select .q-field__native { min-height: 0 !important; padding: 0 !important; }
      .status-select .q-field__marginal { height: 24px !important; min-height: 24px !important; }
      .status-card { min-height: 58px !important; display: flex; align-items: center; padding-top: 16px !important; }
      .status-card.status-card-data { padding-top: 20px !important; }
      .status-card .q-card__section { display: flex; align-items: center; justify-content: center; }
    </style>""", shared=False)
    _header("AuroraCAD — Ajustar Desenho")
    from dataclasses import asdict
    from drawings.config import (
        CutPlanStyle, OrthoStyle, SectionStyle, ExplodedStyle,
        COLOR_SCHEMES, PAGE_DIMENSIONS,
    )
    from cut_plan.optimizer import optimize, plan_to_png, plan_to_pdf_visual
    from models.satellite import SatelliteCabinet
    from models.subwoofer import SubwooferCabinet
    from config.profile import save_profile, profile_path
    from config.system_topology import list_topologies, get_topology, topology_choices
    from config.builders import resolve_topology
    import os

    p = get_profile()
    cutplan_style = CutPlanStyle(**asdict(p.cutplan_style))
    ortho_style = OrthoStyle(**asdict(p.ortho_style))
    section_style = SectionStyle(**asdict(p.section_style))
    exploded_style = ExplodedStyle(**asdict(p.exploded_style))

    plan = None
    plan_ref = [None]
    p_ref = [p]
    cabinet_label = ["Satélite S-165"]
    cab_type_ref = ["sat"]
    cab_labels = {"sat": "Satélite S-165", "sub": "Subwoofer Dual 10", "sistema": "Sistema Inteiro"}
    cab_select_ref = [None]
    _status_labels = {}
    _preview_updaters = []

    def _update_status_bar():
        p = plan_ref[0]
        cab = cabinet_label[0]
        fmt = cutplan_style.page_size
        if p and p.sheets:
            n = p.sheet_count
            u = f"{p.utilization:.1%}"
        else:
            n = 0
            u = "—"
        for k, v in _status_labels.items():
            if k == "cab":
                v.set_text(cab)
            elif k == "fmt":
                v.set_text(fmt)
            elif k == "sheets":
                v.set_text(str(n))
            elif k == "util":
                v.set_text(u)

    def _gen_plan(cab_type: str):
        nonlocal plan
        p = get_profile()
        p_ref[0] = p
        cabinet_label[0] = cab_labels.get(cab_type, cab_type)
        if cab_type == "sat":
            specs = build_satellite_spec(p)
            cab = SatelliteCabinet(spec=specs, name=p.satellite_name, code=p.satellite_code)
            plan = optimize(cab)
        elif cab_type == "sub":
            specs = build_subwoofer_spec(p)
            cab = SubwooferCabinet(spec=specs, name=p.subwoofer_name, code=p.subwoofer_code)
            plan = optimize(cab)
        else:
            from models.center import CenterCabinet
            from config.profile import build_center_spec
            sat1 = SatelliteCabinet(spec=build_satellite_spec(p), name=p.satellite_name, code=p.satellite_code)
            sat2 = SatelliteCabinet(spec=build_satellite_spec(p), name=p.satellite_name, code=p.satellite_code)
            sub = SubwooferCabinet(spec=build_subwoofer_spec(p), name=p.subwoofer_name, code=p.subwoofer_code)
            cen = CenterCabinet(spec=build_center_spec(p), name=p.center_name, code=p.center_code)
            plan = optimize([sat1, sat2, sub, cen])
        plan_ref[0] = plan
        _update_status_bar()

    _gen_plan("sat")

    actions = {"Corte": {}, "Vistas": {}, "Cortes": {}, "Explodida": {}}
    current_tab = ["Corte"]

    def _call(name):
        fn = actions.get(current_tab[0], {}).get(name)
        if fn:
            fn()

    with ui.row().classes("w-full items-stretch flex-nowrap").style("min-height: calc(100vh - 50px)"):
        # Sidebar com navegação + sub-menu de Ajustar
        with ui.column().classes("w-[200px] p-3 gap-1 items-stretch sidebar-bg").style("min-height: calc(100vh - 50px)"):
            ui.label("Navegação").classes("text-xs font-bold uppercase tracking-wider text-gray-500 mb-2 q-px-sm")
            for href, icon, label in [
                ("/", "dashboard", "Dashboard"),
                ("/generate", "play_circle", "Gerar"),
                ("/viewer", "visibility", "Visualizar"),
                ("/profiles", "manage_accounts", "Perfis"),
                ("/presets", "auto_awesome", "Presets"),
                ("/drivers", "speaker", "Drivers"),
                ("/output", "folder", "Saída"),
            ]:
                def nav(h=href):
                    ui.run_javascript(f"window.location.href='{h}'")
                with ui.row().classes("items-center gap-3 q-px-md q-py-sm cursor-pointer rounded nav-item").on("click", nav):
                    ui.icon(icon, size="20px").classes("nav-icon")
                    ui.label(label).classes("text-sm nav-label")

            ui.separator().classes("q-my-xs")
            ui.label("Ajustar").classes("text-xs font-bold uppercase tracking-wider text-gray-500 q-px-sm q-mt-xs q-mb-xs")

            # Sub-menu das abas — integrado no sidebar
            tab_items = [
                ("Corte",     "content_cut",  "Planta de corte"),
                ("Vistas",    "visibility",   "Vistas ortográficas"),
                ("Cortes",    "call_split",   "Cortes transversais"),
                ("Explodida", "open_in_full", "Vista explodida"),
            ]
            active_tab_ref = [current_tab[0]]
            manual_btn_ref = [None]
            texto_btn_ref  = [None]

            def _switch_tab(tab_name):
                current_tab[0] = tab_name
                active_tab_ref[0] = tab_name
                tabs_with_manual = {"Corte"}
                tabs_with_texto  = {"Corte", "Vistas", "Cortes", "Explodida"}
                if manual_btn_ref[0]:
                    manual_btn_ref[0].set_visibility(tab_name in tabs_with_manual)
                if texto_btn_ref[0]:
                    texto_btn_ref[0].set_visibility(tab_name in tabs_with_texto)
                # filtrar opções do select Tipo conforme aba
                if cab_select_ref[0] is not None:
                    all_opts = list(cab_labels.values())
                    if tab_name == "Corte":
                        cab_select_ref[0].options = all_opts
                    else:
                        cab_select_ref[0].options = all_opts[:2]  # só Satélite + Subwoofer
                    if cab_select_ref[0].value not in cab_select_ref[0].options:
                        cab_select_ref[0].value = all_opts[0]
                    cab_select_ref[0].update()
                ui.run_javascript("""
                    _manualMode = false;
                    _setTextMode(false);
                    var mb = document.querySelector('.manual-btn'); if(mb) mb.classList.remove('manual-active');
                    var tb = document.querySelector('.text-mode-btn'); if(tb) tb.classList.remove('text-mode-active');
                """)
                ui.run_javascript(f"""
                    document.querySelectorAll('.ajustar-tab-item').forEach(function(el) {{
                        el.classList.remove('ajustar-tab-active');
                    }});
                    var el = document.getElementById('ajustar-tab-{{}}'.replace('{{}}', '{tab_name}'));
                    if (el) el.classList.add('ajustar-tab-active');
                """)
                tab_panels.set_value(tab_name)

            for tab_name, tab_icon, tab_label in tab_items:
                is_active = tab_name == current_tab[0]
                with ui.row().classes(
                    "items-center gap-3 q-px-md q-py-xs cursor-pointer rounded nav-item ajustar-tab-item" +
                    (" ajustar-tab-active" if is_active else "")
                ).props(f'id="ajustar-tab-{tab_name}"').on("click", lambda t=tab_name: _switch_tab(t)):
                    ui.icon(tab_icon, size="18px").classes("nav-icon")
                    ui.label(tab_label).classes("text-xs nav-label")

        with ui.column().classes("flex-1 p-4 gap-3 overflow-hidden min-w-0"):
            # Toolbar compacta só com botões de ação + status
            with ui.row().classes("w-full items-end gap-2 flex-nowrap").props('id="configure-toolbar"'):
                with ui.card().props("flat bordered dense").classes("q-pa-xs q-pb-none"):
                    with ui.row().classes("items-center gap-0 no-wrap"):
                        manual_btn_ref[0] = ui.button("MANUAL", icon="pan_tool",
                                  on_click=lambda: _call("manual")).props('flat color=black stack title="Modo manual — arrastar painéis"')\
                            .classes("manual-btn toolbar-btn")
                        texto_btn_ref[0] = ui.button("TEXTO", icon="text_fields",
                                  on_click=lambda: _call("texto")).props('flat color=black stack title="Modo texto — resize/mover textos"')\
                            .classes("text-mode-btn toolbar-btn")
                        ui.button("CONFIG", icon="tune",
                                  on_click=lambda: _call("config")).props('flat color=black stack title="Configurações de estilo"')\
                            .classes("toolbar-btn")
                        ui.button("PREVIEW", icon="refresh",
                                  on_click=lambda: _call("preview")).props('flat color=black stack title="Atualizar preview"')\
                            .classes("toolbar-btn")
                        ui.button("SALVAR", icon="save",
                                  on_click=lambda: _call("perfil")).props('flat color=black stack title="Salvar no perfil"')\
                            .classes("toolbar-btn")
                        ui.button("ZOOM", icon="fit_screen",
                                  on_click=lambda: ui.run_javascript("confViewerReset()"))\
                            .props('flat color=black stack title="Resetar zoom"').classes("toolbar-btn")
                _status_labels.clear()
                refresh_preview = [None]
                with ui.row().classes("items-end gap-2 flex-1 min-w-0"):
                    with ui.card().props("flat bordered dense").classes("status-card q-pa-xs q-px-sm"):
                        with ui.column().classes("gap-0 no-wrap items-start"):
                            with ui.row().classes("items-center gap-1 no-wrap"):
                                ui.icon("dashboard", size="12px").classes("text-gray-400")
                                ui.label("Tipo").classes("text-xs text-gray-400")
                            def _switch_cab(e):
                                cab = {v: k for k, v in cab_labels.items()}[e.value]
                                cab_type_ref[0] = cab
                                cabinet_label[0] = e.value
                                _gen_plan(cab)
                                _update_status_bar()
                                for fn in _preview_updaters:
                                    fn()
                            _cab_select = ui.select(list(cab_labels.values()), value=cabinet_label[0],
                                       on_change=_switch_cab,
                                       ).props("borderless dense").classes("status-select text-xs font-bold")
                            cab_select_ref[0] = _cab_select
                    with ui.card().props("flat bordered dense").classes("status-card q-pa-xs q-px-sm"):
                        with ui.column().classes("gap-0 no-wrap items-start"):
                            with ui.row().classes("items-center gap-1 no-wrap"):
                                ui.icon("lan", size="12px").classes("text-gray-400")
                                ui.label("Topologia").classes("text-xs text-gray-400")
                            def _switch_topology(e):
                                p = get_profile()
                                p.topology = e.value
                                topo = get_topology(e.value)
                                p.drivers = {pos.name: pos.default_driver for pos in topo.positions}
                                save_profile(p, profile_path(p.name) if p.name else profile_path("default"))
                                ui.notify(f"Topologia alterada para {e.value}", type="positive")
                                cab = cab_type_ref[0]
                                for fn in _preview_updaters:
                                    fn()
                            topo_opts = {k: v for k, v in topology_choices()}
                            ui.select(topo_opts, value=p.topology,
                                       on_change=_switch_topology,
                                       ).props("borderless dense").classes("status-select text-xs font-bold")
                    with ui.card().props("flat bordered dense").classes("status-card q-pa-xs q-px-sm"):
                        with ui.column().classes("gap-0 no-wrap items-start"):
                            with ui.row().classes("items-center gap-1 no-wrap"):
                                ui.icon("description", size="12px").classes("text-gray-400")
                                ui.label("Formato").classes("text-xs text-gray-400")
                            ui.select(["A3", "A4"], value=cutplan_style.page_size,
                                       on_change=lambda e: (
                                           setattr(cutplan_style, "page_size", e.value),
                                           _update_status_bar(),
                                           refresh_preview[0]() if refresh_preview[0] else None
                                       ),
                                       ).props("borderless dense").classes("status-select text-xs font-bold")
                    with ui.card().props("flat bordered dense").classes("status-card status-card-data q-pa-xs q-px-sm"):
                        with ui.column().classes("gap-0 no-wrap items-start"):
                            with ui.row().classes("items-center gap-1 no-wrap"):
                                ui.icon("content_copy", size="12px").classes("text-gray-400")
                                ui.label("Nr Chapas").classes("text-xs text-gray-400")
                            _status_labels["sheets"] = ui.label("0").classes("text-xs font-bold text-black q-pl-xs")
                    with ui.card().props("flat bordered dense").classes("status-card status-card-data q-pa-xs q-px-sm"):
                        with ui.column().classes("gap-0 no-wrap items-start"):
                            with ui.row().classes("items-center gap-1 no-wrap"):
                                ui.icon("trending_up", size="12px").classes("text-gray-400")
                                ui.label("Aproveit.").classes("text-xs text-gray-400")
                            _status_labels["util"] = ui.label("—").classes("text-xs font-bold text-black q-pl-xs")
                _update_status_bar()

            with ui.tab_panels(value="Corte").classes("w-full flex-1") as tab_panels:
                with ui.tab_panel("Corte"):
                    _tab_corte(plan_ref, cutplan_style, p_ref, actions["Corte"], on_cabinet_change=_gen_plan, refresh_preview=refresh_preview, preview_updaters=_preview_updaters)
                with ui.tab_panel("Vistas"):
                    _tab_vistas(ortho_style, p_ref, actions["Vistas"], cab_type_ref, preview_updaters=_preview_updaters)
                with ui.tab_panel("Cortes"):
                    _tab_cortes(section_style, p_ref, actions["Cortes"], cab_type_ref, preview_updaters=_preview_updaters)
                with ui.tab_panel("Explodida"):
                    _tab_explodida(exploded_style, p_ref, actions["Explodida"], cab_type_ref, preview_updaters=_preview_updaters)


# ── Viewer ───────────────────────────────────────────────────────────────────

VIEWER_PAN_JS = """
let viewerState = { scale: 1, panX: 0, panY: 0, dragging: false, startX: 0, startY: 0 };
function viewerZoom(val) {
  viewerState.scale = val;
  viewerUpdate();
}
function viewerUpdate() {
  const el = document.getElementById('svg-viewer');
  if (el) {
    el.style.transform = 'translate(' + viewerState.panX + 'px,' + viewerState.panY + 'px) scale(' + viewerState.scale + ')';
    el.style.transformOrigin = '0 0';
  }
}
function viewerPanStart(clientX, clientY) {
  viewerState.dragging = true;
  viewerState.startX = clientX - viewerState.panX;
  viewerState.startY = clientY - viewerState.panY;
}
function viewerPanMove(clientX, clientY) {
  if (!viewerState.dragging) return;
  viewerState.panX = clientX - viewerState.startX;
  viewerState.panY = clientY - viewerState.startY;
  viewerUpdate();
}
function viewerPanEnd() { viewerState.dragging = false; }
function viewerReset() {
  viewerState.scale = 1; viewerState.panX = 0; viewerState.panY = 0;
  viewerUpdate();
}
// Ctrl+scroll = zoom | scroll simples = rolar página
document.addEventListener('wheel', function(ev) {
  var el = document.getElementById('svg-viewer');
  if (!el || !el.contains(ev.target)) return;
  if (!ev.ctrlKey) return;  // sem Ctrl: scroll normal da página
  ev.preventDefault();
  var factor = ev.deltaY > 0 ? 0.9 : 1.1;
  viewerState.scale = Math.max(0.05, Math.min(10, viewerState.scale * factor));
  viewerUpdate();
}, { passive: false });
document.addEventListener('mouseup', function() { viewerState.dragging = false; });
"""


@ui.page("/viewer")
def viewer_page():
    _header("AuroraCAD — Visualizar")
    ui.add_head_html(f"<script>{VIEWER_PAN_JS}</script>", shared=False)

    subdirs = sorted([d for d in OUTPUT_DIR.iterdir() if d.is_dir()]) if OUTPUT_DIR.exists() else []
    subdir_names = [d.name for d in subdirs]

    preview_card = [None]
    current_files: list[Path] = []
    file_select_ref = [None]

    def _load_file(filepath: Path):
        if not filepath:
            return
        preview_card[0].clear()
        with preview_card[0]:
            if filepath.suffix == ".svg":
                try:
                    import re as _re
                    content = filepath.read_text(encoding="utf-8")
                    svg_clean = _re.sub(r'^<\?xml[^>]*>\s*', '', content)
                    ui.html(
                        f'<div id="svg-viewer" class="viewer-svg"'
                        f' style="transform-origin:0 0;cursor:grab;user-select:none"'
                        f' onmousedown="viewerPanStart(event.clientX,event.clientY);this.style.cursor=\'grabbing\'"'
                        f' onmousemove="viewerPanMove(event.clientX,event.clientY)"'
                        f' onmouseup="viewerPanEnd();this.style.cursor=\'grab\'"'
                        f' onmouseleave="viewerPanEnd();this.style.cursor=\'grab\'">'
                        f'{svg_clean}</div>'
                    )
                except Exception as e:
                    ui.label(f"Erro: {e}").classes("text-negative")
            elif filepath.suffix == ".png":
                ui.image(str(filepath.resolve())).style("max-width:100%")

    def _enter_folder(folder_name: str):
        folder = OUTPUT_DIR / folder_name
        if not folder.exists():
            return
        files = sorted(f for f in folder.iterdir() if f.suffix in (".svg", ".png"))
        current_files.clear()
        current_files.extend(files)
        names = [f.name for f in files]
        sel = file_select_ref[0]
        if sel is not None:
            sel.options = names
            sel.value = names[0] if names else None
            sel.update()
        if files:
            _load_file(files[0])

    with ui.row().classes("w-full items-stretch flex-nowrap").style("min-height: calc(100vh - 50px)"):
        _sidebar()
        with ui.column().classes("flex-1 p-4 gap-3 overflow-hidden min-w-0"):
            # Toolbar — mesmo padrão do Ajustar
            with ui.row().classes("w-full items-end gap-2 flex-nowrap").props('id="viewer-toolbar"'):
                with ui.card().props("flat bordered dense").classes("q-pa-xs"):
                    with ui.row().classes("items-center gap-0 no-wrap"):
                        ui.button("ZOOM", icon="fit_screen",
                                  on_click=lambda: ui.run_javascript("viewerReset()"))\
                            .props('flat color=black stack title="Resetar zoom"').classes("toolbar-btn")
                with ui.card().props("flat bordered dense").classes("status-card q-pa-xs q-px-sm"):
                    with ui.column().classes("gap-0 no-wrap items-start"):
                        with ui.row().classes("items-center gap-1 no-wrap"):
                            ui.icon("folder", size="12px").classes("text-gray-400")
                            ui.label("Pasta").classes("text-xs text-gray-400")
                        ui.select(
                            subdir_names,
                            value=subdir_names[0] if subdir_names else None,
                            on_change=lambda e: _enter_folder(e.value) if e.value else None,
                        ).props("borderless dense").classes("status-select text-xs font-bold")
                with ui.card().props("flat bordered dense").classes("status-card q-pa-xs q-px-sm"):
                    with ui.column().classes("gap-0 no-wrap items-start"):
                        with ui.row().classes("items-center gap-1 no-wrap"):
                            ui.icon("image", size="12px").classes("text-gray-400")
                            ui.label("Arquivo").classes("text-xs text-gray-400")
                        file_sel = ui.select(
                            [],
                            value=None,
                            on_change=lambda e: _load_file(
                                next((f for f in current_files if f.name == e.value), None)
                            ) if e.value else None,
                        ).props("borderless dense").classes("status-select text-xs font-bold")
                        file_select_ref[0] = file_sel

            with ui.row().classes("w-full items-center justify-end"):
                ui.label("Ctrl+scroll = zoom").classes("text-xs text-gray-400 italic")

            preview_card[0] = ui.card().props("flat bordered")\
                .classes("w-full flex-1 overflow-hidden").style("min-height: 500px")
            with preview_card[0]:
                if not subdir_names:
                    with ui.column().classes("items-center justify-center w-full h-full gap-3").style("min-height:300px"):
                        ui.icon("folder_off", size="48px").classes("text-gray-400")
                        ui.label("Nenhum documento gerado ainda.").classes("text-gray-400 text-base")
                        ui.label("Vá em Gerar → Executar para criar os documentos.").classes("text-gray-400 text-sm")
                        ui.button("Ir para Gerar", icon="play_circle",
                                  on_click=lambda: ui.run_javascript("window.location.href='/generate'"))\
                            .props("outline color=primary")
                else:
                    ui.label("Selecione uma pasta.").classes("text-gray-400")

    if subdir_names:
        ui.timer(0.1, lambda: _enter_folder(subdir_names[0]), once=True)


def _progress_indicator():
    spinner = ui.spinner(size="sm").props("color=primary").classes("q-mr-xs")
    spinner.set_visibility(False)
    return spinner

def _header(title: str):
    profile_names = _refresh_profile_list()
    pname = current_profile_name or "default"
    with ui.header(elevated=True).classes("items-center justify-between q-px-md"):
        with ui.row().classes("items-center gap-2"):
            ui.icon("graphic_eq", size="28px").classes("text-primary")
            ui.label(title).classes("text-base font-bold")
        ui.space()
        with ui.row().classes("items-center gap-2"):
            ui.icon("badge", size="18px").classes("text-gray-400")
            ui.select(profile_names, value=pname, label="Perfil",
                      on_change=lambda e: _change_profile(e.value))\
                .props("outlined dense options-dense").classes("w-[180px] header-profile-select")


def _sidebar(dark_toggle=None):
    from nicegui import app
    with ui.column().classes("w-[200px] p-3 gap-1 items-stretch sidebar-bg").style("min-height: calc(100vh - 50px)"):
        ui.label("Navegação").classes("text-xs font-bold uppercase tracking-wider text-gray-500 mb-2 q-px-sm")
        for href, icon, label in [
            ("/", "dashboard", "Dashboard"),
            ("/generate", "play_circle", "Gerar"),
            ("/viewer", "visibility", "Visualizar"),
            ("/configure", "tune", "Ajustar"),
            ("/profiles", "manage_accounts", "Perfis"),
            ("/presets", "auto_awesome", "Presets"),
            ("/dossier", "description", "Relatório"),
            ("/drivers", "speaker", "Drivers"),
            ("/output", "folder", "Saída"),
        ]:
            def nav(h=href):
                log(f"[NAV] {h}")
                ui.run_javascript(f"window.location.href='{h}'")
            with ui.row().classes("items-center gap-3 q-px-md q-py-sm cursor-pointer rounded nav-item").on("click", nav):
                ui.icon(icon, size="20px").classes("nav-icon")
                ui.label(label).classes("text-sm nav-label")
        ui.separator().classes("q-my-md")
        ui.label("Tema").classes("text-xs font-bold uppercase tracking-wider text-gray-500 mb-1 q-px-sm")
        ui.dark_mode().bind_value(app.storage.user, 'dark_mode')
        with ui.row().classes("items-center gap-2 q-px-sm"):
            ui.icon("light_mode", size="16px").classes("text-gray-400")
            ui.switch(value=False).bind_value(app.storage.user, 'dark_mode').props("size=sm")
            ui.icon("dark_mode", size="16px").classes("text-gray-400")


def _log_section():
    global log_widget
    log_widget = ui.log().classes("w-full h-[250px]").props("dark")
    for line in log_lines:
        log_widget.push(line)


# ── Driver Management ──────────────────────────────────────────────────────────

@ui.page("/drivers")
def drivers_page():
    _header("AuroraCAD — Gerenciar Drivers")
    with ui.row().classes("w-full items-stretch"):
        _sidebar()
        with ui.column().classes("flex-1 p-6 gap-4"):
            with ui.row().classes("w-full items-center justify-between"):
                ui.label("Base de Drivers").classes("text-xl font-bold")
                ui.button("Novo Driver", on_click=lambda: _navigate("/driver_new"),
                          icon="add").props("color=primary unelevated")
            specs = load_all_specs()
            for key in sorted(specs):
                spec = specs[key]
                with ui.card().props("flat bordered").classes("w-full"):
                    with ui.row().classes("items-center justify-between w-full"):
                        with ui.column().classes("gap-0"):
                            ui.label(f"{spec.manufacturer} {spec.model}").classes("text-sm font-bold text-primary")
                            parts = [key]
                            if spec.diameter:
                                parts.append(spec.diameter)
                            if spec.power_rms:
                                parts.append(f"{spec.power_rms}W RMS")
                            if spec.impedance:
                                parts.append(f"{spec.impedance:.0f}\u03a9")
                            ui.label(" | ".join(parts)).classes("text-xs text-gray-400")
                        with ui.row().classes("gap-1"):
                            ui.label(f"Fs={spec.fs:.1f}Hz  Qts={spec.qts:.2f}  Vas={spec.vas:.1f}L  Sd={spec.sd_cm2:.1f}cm\u00b2").classes("text-xs text-gray-400 q-mr-md")
                            ui.button("Editar", on_click=lambda k=key: _navigate(f"/driver_edit/{k}"),
                                      icon="edit").props("flat dense round size=sm")
                            ui.button("", on_click=lambda k=key: _confirm_driver_delete(k),
                                      icon="delete").props("flat dense round size=sm color=negative")
            _log_section()


@ui.page("/driver_new")
def driver_new():
    _header("AuroraCAD — Novo Driver")
    with ui.row().classes("w-full items-stretch"):
        _sidebar()
        with ui.column().classes("flex-1 p-6 gap-4"):
            with ui.card().props("flat bordered").classes("w-full max-w-2xl"):
                ui.label("Novo Driver").classes("text-base font-bold")
                ui.label("Preencha os parâmetros Thiele-Small do driver.").classes("text-sm text-gray-400 q-mt-sm")
                ui.separator().classes("q-my-sm")

                data = {}

                def bind(field, label, default=""):
                    inp = ui.input(label, value=default).props("outlined").classes("w-full")
                    inp.on("blur", lambda e, f=field: data.__setitem__(f, e.value))
                    return inp

                def bind_float(field, label, default="0"):
                    inp = ui.input(label, value=str(default)).props("outlined").classes("w-full")
                    inp.on("blur", lambda e, f=field: data.__setitem__(f, float(e.value or 0)))
                    return inp

                def bind_int(field, label, default="0"):
                    inp = ui.input(label, value=str(default)).props("outlined").classes("w-full")
                    inp.on("blur", lambda e, f=field: data.__setitem__(f, int(e.value or 0)))
                    return inp

                with ui.row().classes("w-full gap-4"):
                    with ui.card().props("flat bordered").classes("flex-1"):
                        ui.label("Identificação").classes("text-base font-bold q-mb-sm")
                        bind("key", "Key (ex: DC160-8)")
                        bind("manufacturer", "Fabricante")
                        bind("model", "Modelo")
                        bind_float("diameter", "Diâmetro (polegadas, ex: 6.5)")
                    with ui.card().props("flat bordered").classes("flex-1"):
                        ui.label("Parâmetros TS").classes("text-base font-bold q-mb-sm")
                        bind_float("fs", "Fs (Hz)")
                        bind_float("qts", "Qts")
                        bind_float("qes", "Qes")
                        bind_float("qms", "Qms")
                        bind_float("vas", "Vas (L)")
                        bind_float("sd_cm2", "Sd (cm²)")
                with ui.row().classes("w-full gap-4"):
                    with ui.card().props("flat bordered").classes("flex-1"):
                        ui.label("Parâmetros Elétricos").classes("text-base font-bold q-mb-sm")
                        bind_float("xmax", "Xmax (mm)")
                        bind_float("re", "Re (ohms)")
                        bind_float("le", "Le (mH)")
                        bind_float("sensitivity", "Sensibilidade (dB)")
                        bind_int("power_rms", "Potência RMS (W)")
                        bind_float("impedance", "Impedância nominal (ohms)")
                    with ui.card().props("flat bordered").classes("flex-1"):
                        ui.label("Materiais / Notas").classes("text-base font-bold q-mb-sm")
                        bind("cone_material", "Material do cone")
                        bind("surround_material", "Material da suspensão")
                        bind("frame_material", "Material do quadro")
                        bind("notes", "Notas")

                def save():
                    key = data.get("key", "").strip()
                    if not key:
                        ui.notify("Key é obrigatória", type="negative")
                        return
                    diam_val = data.get("diameter", 0)
                    try:
                        diam_str = f"{float(diam_val):.1f} in" if diam_val else ""
                    except (ValueError, TypeError):
                        diam_str = str(diam_val)
                    spec = DriverSpec(
                        key=key,
                        manufacturer=data.get("manufacturer", ""),
                        model=data.get("model", ""),
                        diameter=diam_str,
                        fs=float(data.get("fs", 0)),
                        qts=float(data.get("qts", 0)),
                        qes=float(data.get("qes", 0)),
                        qms=float(data.get("qms", 0)),
                        vas=float(data.get("vas", 0)),
                        sd_cm2=float(data.get("sd_cm2", 0)),
                        xmax=float(data.get("xmax", 0)),
                        re=float(data.get("re", 0)),
                        le=float(data.get("le", 0)),
                        sensitivity=float(data.get("sensitivity", 0)),
                        power_rms=int(data.get("power_rms", 0)),
                        impedance=float(data.get("impedance", 0)) or None,
                        cone_material=data.get("cone_material", ""),
                        surround_material=data.get("surround_material", ""),
                        frame_material=data.get("frame_material", ""),
                        notes=data.get("notes", ""),
                    )
                    save_spec(spec)
                    ui.notify(f"Driver '{key}' salvo!", type="positive")
                    _navigate("/drivers")

                ui.button("Salvar", on_click=save, icon="save").props("color=positive").classes("w-full q-mt-md")


@ui.page("/driver_edit/{key}")
def driver_edit(key: str):
    specs = load_all_specs()
    spec = specs.get(key)
    if spec is None:
        ui.label("Driver não encontrado").classes("text-lg text-negative")
        ui.link("Voltar", "/drivers").classes("block q-mt-md")
        return

    _header(f"AuroraCAD — Editar {key}")
    with ui.row().classes("w-full items-stretch"):
        _sidebar()
        with ui.column().classes("flex-1 p-6 gap-4"):
            with ui.card().props("flat bordered").classes("w-full max-w-2xl"):
                ui.label(f"Editar {key}").classes("text-base font-bold")
                ui.separator().classes("q-my-sm")

                data = {}

                def bind(field, label, default=""):
                    inp = ui.input(label, value=str(default)).props("outlined").classes("w-full")
                    inp.on("blur", lambda e, f=field: data.__setitem__(f, e.value))
                    return inp

                def bind_float(field, label, default=0):
                    inp = ui.input(label, value=str(default)).props("outlined").classes("w-full")
                    inp.on("blur", lambda e, f=field: data.__setitem__(f, float(e.value or 0)))
                    return inp

                def bind_int(field, label, default=0):
                    inp = ui.input(label, value=str(default)).props("outlined").classes("w-full")
                    inp.on("blur", lambda e, f=field: data.__setitem__(f, int(e.value or 0)))
                    return inp

                with ui.row().classes("w-full gap-4"):
                    with ui.card().props("flat bordered").classes("flex-1"):
                        ui.label("Identificação").classes("text-base font-bold q-mb-sm")
                        bind("manufacturer", "Fabricante", spec.manufacturer)
                        bind("model", "Modelo", spec.model)
                        bind("diameter", "Diâmetro", spec.diameter)
                    with ui.card().props("flat bordered").classes("flex-1"):
                        ui.label("Parâmetros TS").classes("text-base font-bold q-mb-sm")
                        bind_float("fs", "Fs (Hz)", spec.fs)
                        bind_float("qts", "Qts", spec.qts)
                        bind_float("qes", "Qes", spec.qes)
                        bind_float("qms", "Qms", spec.qms)
                        bind_float("vas", "Vas (L)", spec.vas)
                        bind_float("sd_cm2", "Sd (cm²)", spec.sd_cm2)
                with ui.row().classes("w-full gap-4"):
                    with ui.card().props("flat bordered").classes("flex-1"):
                        ui.label("Elétricos").classes("text-base font-bold q-mb-sm")
                        bind_float("xmax", "Xmax (mm)", spec.xmax)
                        bind_float("re", "Re (ohms)", spec.re)
                        bind_float("le", "Le (mH)", spec.le)
                        bind_float("sensitivity", "Sensibilidade (dB)", spec.sensitivity)
                        bind_int("power_rms", "Potência RMS (W)", spec.power_rms)
                        bind_float("impedance", "Impedância (ohms)", spec.impedance or 0)
                    with ui.card().props("flat bordered").classes("flex-1"):
                        ui.label("Materiais / Notas").classes("text-base font-bold q-mb-sm")
                        bind("cone_material", "Material do cone", spec.cone_material)
                        bind("surround_material", "Suspensão", spec.surround_material)
                        bind("frame_material", "Quadro", spec.frame_material)
                        bind("notes", "Notas", spec.notes)

                def save():
                    diam = data.get("diameter", spec.diameter)
                    try:
                        f = float(diam)
                        diam = f"{f:.1f} in"
                    except (ValueError, TypeError):
                        pass
                    updated = DriverSpec(
                        key=key,
                        manufacturer=data.get("manufacturer", spec.manufacturer),
                        model=data.get("model", spec.model),
                        diameter=diam,
                        fs=float(data.get("fs", spec.fs)),
                        qts=float(data.get("qts", spec.qts)),
                        qes=float(data.get("qes", spec.qes)),
                        qms=float(data.get("qms", spec.qms)),
                        vas=float(data.get("vas", spec.vas)),
                        sd_cm2=float(data.get("sd_cm2", spec.sd_cm2)),
                        xmax=float(data.get("xmax", spec.xmax)),
                        re=float(data.get("re", spec.re)),
                        le=float(data.get("le", spec.le)),
                        sensitivity=float(data.get("sensitivity", spec.sensitivity)),
                        power_rms=int(data.get("power_rms", spec.power_rms)),
                        impedance=float(data.get("impedance", spec.impedance or 0)) or None,
                        cone_material=data.get("cone_material", spec.cone_material),
                        surround_material=data.get("surround_material", spec.surround_material),
                        frame_material=data.get("frame_material", spec.frame_material),
                        notes=data.get("notes", spec.notes),
                    )
                    save_spec(updated)
                    ui.notify(f"Driver '{key}' atualizado!", type="positive")
                    _navigate("/drivers")

                ui.button("Salvar", on_click=save, icon="save").props("color=positive").classes("w-full q-mt-md")


# ── Dialogs ───────────────────────────────────────────────────────────────────

def _confirm_delete(name: str):
    def do_delete():
        global current_profile_name, current_profile
        delete_profile(name)
        if current_profile_name == name:
            _load_profile("default")
        ui.notify("Perfil removido! Voltando para default.", type="positive")
        d.close()
        _navigate("/profiles")
    with ui.dialog() as d, ui.card().props("flat bordered"):
        ui.label(f"Excluir '{name}'?").classes("text-base")
        ui.label("Esta ação não pode ser desfeita.").classes("text-sm text-gray-400 q-my-sm")
        with ui.row().classes("gap-2"):
            ui.button("Cancelar", on_click=d.close).props("flat")
            ui.button("Excluir", on_click=do_delete, icon="delete").props("color=negative")
    d.open()


def _clone_profile(name: str):
    def do_clone(new_name: str):
        if not new_name:
            ui.notify("Informe um nome", type="negative")
            return
        if profile_exists(new_name):
            ui.notify(f"Perfil '{new_name}' já existe", type="warning")
            return
        duplicate_profile(name, new_name)
        ui.notify(f"Perfil clonado como '{new_name}'!", type="positive")
        d.close()
        _navigate("/profiles")
    with ui.dialog() as d, ui.card().props("flat bordered"):
        ui.label(f"Clonar '{name}'").classes("text-base")
        ui.label("Novo nome para a cópia:").classes("text-sm text-gray-400 q-mt-sm")
        inp = ui.input("Nome", value=f"{name} 2").props("outlined").classes("w-full q-mt-sm")
        with ui.row().classes("gap-2 q-mt-md"):
            ui.button("Cancelar", on_click=d.close).props("flat")
            ui.button("Clonar", on_click=lambda: do_clone(inp.value.strip()),
                      icon="content_copy").props("color=primary")
    d.open()


def _rename_profile(old_name: str):
    def do_rename(new_name: str):
        if not new_name:
            ui.notify("Informe um nome", type="negative")
            return
        if new_name == old_name:
            d.close()
            return
        if profile_exists(new_name):
            ui.notify(f"Perfil '{new_name}' já existe", type="warning")
            return
        global current_profile_name, current_profile
        rename_profile(old_name, new_name)
        if current_profile_name == old_name:
            _load_profile(new_name)
        ui.notify(f"Perfil renomeado para '{new_name}'!", type="positive")
        d.close()
        _navigate("/profiles")
    with ui.dialog() as d, ui.card().props("flat bordered"):
        ui.label(f"Renomear '{old_name}'").classes("text-base")
        ui.label("Novo nome:").classes("text-sm text-gray-400 q-mt-sm")
        inp = ui.input("Nome", value=old_name).props("outlined").classes("w-full q-mt-sm")
        with ui.row().classes("gap-2 q-mt-md"):
            ui.button("Cancelar", on_click=d.close).props("flat")
            ui.button("Renomear", on_click=lambda: do_rename(inp.value.strip()),
                      icon="drive_file_rename_outline").props("color=primary")
    d.open()


def _confirm_driver_delete(key: str):
    def do_delete():
        ok = delete_spec(key)
        if ok:
            ui.notify(f"Driver '{key}' removido!", type="positive")
        else:
            ui.notify(f"Erro ao remover '{key}'", type="negative")
        d.close()
        _navigate("/drivers")
    with ui.dialog() as d, ui.card().props("flat bordered"):
        ui.label(f"Excluir driver '{key}'?").classes("text-base")
        ui.label("Esta ação não pode ser desfeita.").classes("text-sm text-gray-400 q-my-sm")
        with ui.row().classes("gap-2"):
            ui.button("Cancelar", on_click=d.close).props("flat")
            ui.button("Excluir", on_click=do_delete, icon="delete").props("color=negative")
    d.open()


def _apply_preset(name: str):
    if profile_exists(name):
        ui.notify(f"Perfil '{name}' já existe. Delete primeiro.", type="warning")
        return
    create_preset(name)
    _load_profile(name)
    ui.notify(f"Preset '{name}' aplicado!", type="positive")
    _navigate("/profiles")


# ── Dossier PDF Export ────────────────────────────────────────────────────────

def _export_dossier_pdf(d):
    from report.dossier import dossier_to_pdf
    out = OUTPUT_DIR / "relatorio_consolidado.pdf"
    out.parent.mkdir(parents=True, exist_ok=True)
    dossier_to_pdf(d, out)
    ui.download(out)
    ui.notify("PDF do relatório baixado", type="positive")


# ── Startup ───────────────────────────────────────────────────────────────────

def on_startup():
    global current_profile_name, current_profile
    init_default_profile()
    current_profile_name = "default"
    current_profile = load_profile(profile_path("default"))


ui.add_head_html("""
<style>
:root {
  --sidebar-bg: #1a1a2e;
  --sidebar-text: #d1d5db;
  --sidebar-icon: #d1d5db;
  --sidebar-hover: rgba(255,255,255,0.06);
  --border-color: #333;
  --header-label: #fff;
}
body.body--light {
  --sidebar-bg: #f0f2f5;
  --sidebar-text: #374151;
  --sidebar-icon: #6b7280;
  --sidebar-hover: rgba(0,0,0,0.04);
  --border-color: #d1d5db;
  --header-label: #1a1a2e;
}
.sidebar-bg { background: var(--sidebar-bg) !important; }
.nav-label { color: var(--sidebar-text) !important; }
.nav-icon { color: var(--sidebar-icon) !important; }
.nav-item:hover { background: var(--sidebar-hover) !important; }
.header-label { color: var(--header-label) !important; }
.border-bottom { border-bottom: 1px solid var(--border-color); }

/* Iguala tamanho dos botões de toolbar com as tabs — escopo restrito à toolbar */
#configure-toolbar .toolbar-btn.q-btn { min-height: 48px !important; padding: 0 10px !important; }
#configure-toolbar .toolbar-btn.q-btn .q-btn__content span { font-size: 11px !important; }
#configure-toolbar .toolbar-btn.q-btn .q-btn__content .q-icon { font-size: 18px !important; }

/* Card dos botões — mesma altura dos status cards */
#configure-toolbar > .q-card:first-child { align-self: stretch; display: flex; align-items: center; padding: 12px 8px 0 8px !important; }
#viewer-toolbar > .q-card:first-child { align-self: stretch; display: flex; align-items: center; padding: 18px 8px 0 8px !important; }

/* Item ativo no sub-menu de Ajustar */
.ajustar-tab-active { background: rgba(0,0,0,0.08) !important; }
.ajustar-tab-active .nav-label { font-weight: 700 !important; color: var(--header-label) !important; }
.ajustar-tab-active .nav-icon { color: var(--header-label) !important; }
</style>
<script>
document.addEventListener('keydown', function(e) {
  if (e.ctrlKey && e.key === 'Enter') {
    e.preventDefault();
    var btn = document.querySelector('button[icon="play_arrow"]');
    if (btn) { btn.click(); if(window.$q) $q.notify({type:'positive', message:'Executando...', timeout:1000}); }
  }
  if (e.ctrlKey && e.key === '0') {
    e.preventDefault();
    if (typeof viewerReset === 'function') { viewerReset(); if(window.$q) $q.notify({type:'info', message:'Zoom redefinido', timeout:800}); }
    if (typeof confViewerReset === 'function') { confViewerReset(); if(window.$q) $q.notify({type:'info', message:'Zoom redefinido', timeout:800}); }
  }
  if (e.ctrlKey && e.key === 'f') {
    e.preventDefault();
    var inp = document.querySelector('input[placeholder="Buscar..."]');
    if (inp) { inp.focus(); inp.select(); if(window.$q) $q.notify({type:'info', message:'Busca ativada', timeout:800}); }
  }
  if (e.ctrlKey && e.key === 's') {
    e.preventDefault();
    var btn = document.querySelector('button[icon="save"]');
    if (btn) { btn.click(); if(window.$q) $q.notify({type:'positive', message:'Salvando...', timeout:1000}); }
  }
});
</script>
""", shared=True)

if __name__ in {"__main__", "__mp_main__"}:
    app.on_startup(on_startup)
    ui.run(title="AuroraCAD", dark=None, port=8085, show=True, storage_secret="aurora_cad_secret")


