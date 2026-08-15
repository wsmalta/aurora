"""Catálogo extensível de componentes do Aurora.

Agrupa todos os tipos de componente que o sistema documenta: drivers (auto-
falantes), bornes, amplificadores, crossovers e pés. Cada categoria declara
metadados (rótulo, ícone, suporte a modelo 3D) e as funções de CRUD, de forma
que a GUI e o perfil possam referenciar qualquer categoria uniformemente.

Para adicionar uma nova categoria (ex: crossover ou pé):
1. Crie um módulo ``config/components/<categoria>_db.py`` com um Spec Pydantic e
   as funções ``load_all_*`` / ``save_*`` / ``delete_*`` (padrão driver_db/borne_db).
2. Registre uma entrada em ``CATEGORIES`` abaixo.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional


@dataclass(frozen=True)
class ComponentCategory:
    key: str                       # "drivers", "bornes", "amplifiers", "crossovers", "feet"
    label: str                     # Rótulo da aba/UI
    icon: str                      # Ícone Material para a GUI
    description: str = ""
    supports_3d: bool = False      # Tem modelo STEP/STL carregável
    supports_crud: bool = True     # Pode criar/editar/excluir na GUI
    load_all: Optional[Callable] = None     # () -> dict[key, spec]
    get: Optional[Callable] = None          # (key) -> spec | None
    save: Optional[Callable] = None         # (spec[, path]) -> Path
    delete: Optional[Callable] = None       # (key) -> bool
    spec_cls: Optional[type] = field(default=None, repr=False)  # Classe do spec
    step_prefix: str = ""          # Prefixo dos arquivos STEP/STL (ex: "borne_")


def _lazy_load_all(module_name, func_name):
    import importlib
    m = importlib.import_module(module_name)
    return getattr(m, func_name)


# ── Categorias registradas ──────────────────────────────────────────────────

def _drivers_category() -> ComponentCategory:
    return ComponentCategory(
        key="drivers",
        label="Drivers",
        icon="speaker",
        description="Alto-falantes (woofers, subwoofers, tweeters) com parâmetros Thiele-Small e modelo 3D.",
        supports_3d=True,
        supports_crud=True,
        load_all=_lazy_load_all("acoustic.driver_db", "load_all_specs"),
        get=None,
        save=_lazy_load_all("acoustic.driver_db", "save_spec"),
        delete=_lazy_load_all("acoustic.driver_db", "delete_spec"),
        step_prefix="",
    )


def _bornes_category() -> ComponentCategory:
    return ComponentCategory(
        key="bornes",
        label="Bornes",
        icon="cable",
        description="Terminais de painel traseiro (furo passante, dimensões de montagem e modelo 3D).",
        supports_3d=True,
        supports_crud=True,
        load_all=_lazy_load_all("config.components.borne_db", "load_all_bornes"),
        get=_lazy_load_all("config.components.borne_db", "get_borne"),
        save=_lazy_load_all("config.components.borne_db", "save_borne"),
        delete=_lazy_load_all("config.components.borne_db", "delete_borne"),
        spec_cls=None,
        step_prefix="borne_",
    )


def _amplifiers_category() -> ComponentCategory:
    return ComponentCategory(
        key="amplifiers",
        label="Amplificadores",
        icon="power",
        description="Presets de amplificadores (canais, potência, classe). Edite na aba Amplificação/Eletrônica do perfil.",
        supports_3d=False,
        supports_crud=False,   # read-only na GUI (gestão real no /profile_edit)
        load_all=_lazy_load_all("config.amp_db", "load_user_amplifiers"),
        get=_lazy_load_all("config.amp_db", "get_amplifier"),
        save=None,
        delete=None,
        step_prefix="",
    )


def _crossovers_category() -> ComponentCategory:
    """Placeholder — crossover comercial como componente (não implementado)."""
    return ComponentCategory(
        key="crossovers",
        label="Crossovers",
        icon="call_split",
        description="Filtros passivos prontos (comercial) para escolha no perfil vs. projeto custom do Aurora.",
        supports_3d=False,
        supports_crud=False,
        load_all=None,
        get=None,
        save=None,
        delete=None,
        step_prefix="",
    )


def _feet_category() -> ComponentCategory:
    """Placeholder — pés/isoladores como componente (não implementado)."""
    return ComponentCategory(
        key="feet",
        label="Pés",
        icon="vertical_align_bottom",
        description="Pés e isoladores da caixa (dimensões e modelo 3D).",
        supports_3d=True,
        supports_crud=False,
        load_all=None,
        get=None,
        save=None,
        delete=None,
        step_prefix="feet_",
    )


def build_categories() -> dict[str, ComponentCategory]:
    return {
        "drivers": _drivers_category(),
        "bornes": _bornes_category(),
        "amplifiers": _amplifiers_category(),
        "crossovers": _crossovers_category(),
        "feet": _feet_category(),
    }


CATEGORIES: dict[str, ComponentCategory] = build_categories()


def get_category(key: str) -> ComponentCategory:
    return CATEGORIES.get(key)


def category_keys_with_ui() -> list[str]:
    """Categorias que têm ao menos um recurso de UI (CRUD ou 3D ou cadastro)."""
    return [k for k, cat in CATEGORIES.items() if cat.load_all is not None or cat.description]


def load_all(category: str) -> dict:
    cat = CATEGORIES.get(category)
    if cat is None or cat.load_all is None:
        return {}
    return cat.load_all()


def get(category: str, key: str):
    """Retorna um spec da categoria por key.

    Usa a função ``get`` dedicada quando disponível (bornes); caso contrário
    faz o lookup sobre ``load_all`` (drivers).
    """
    cat = CATEGORIES.get(category)
    if cat is None:
        return None
    if cat.get is not None:
        return cat.get(key)
    if cat.load_all is not None:
        return cat.load_all().get(key)
    return None


def save(category: str, spec):
    cat = CATEGORIES.get(category)
    if cat is None or cat.save is None:
        raise ValueError(f"Categoria '{category}' não aceita cadastro")
    return cat.save(spec)


def delete(category: str, key: str) -> bool:
    cat = CATEGORIES.get(category)
    if cat is None or cat.delete is None:
        return False
    return cat.delete(key)