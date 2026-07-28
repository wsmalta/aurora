"""Minimal test for NiceGUI buttons."""
from nicegui import ui, app
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from config.profile import init_default_profile

app.on_startup(lambda: init_default_profile())

@ui.page("/")
def home():
    with ui.header().classes("items-center justify-between"):
        ui.label("AuroraCAD Test").classes("text-lg font-bold")
    with ui.column().classes("p-6 gap-4"):
        ui.label("Página inicial").classes("text-xl")
        ui.button("Gerar Tudo", on_click=lambda: print("CLICK: all"), icon="play_arrow").props("color=primary")
        ui.button("Info", on_click=lambda: print("CLICK: info"), icon="info").props("color=secondary")
        ui.button("Abrir Pasta", on_click=lambda: print("CLICK: open"), icon="folder_open").props("outline")

ui.run(title="AuroraCAD Test", port=8083, show=True, dark=True)
