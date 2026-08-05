"""Testes: prescrição automática de travessas (Structural Prescriber) pelos builders.

Abrange o mecanismo ``brace_auto`` (opt-in) introduzido para calcular o tipo/quantidade
de travessas a partir das dimensões efetivas do perfil, mantendo o override manual
(``brace_auto=False``) como comportamento padrão (geometria congelada preservada).
"""
import pytest

from config.profile import (
    default_profile,
    build_satellite_spec,
    build_subwoofer_spec,
    build_center_spec,
    build_atmos_spec,
)


def test_default_manual_preserved_satellite():
    """Sem brace_auto, os valores manuais do perfil (frozen geometry) são mantidos."""
    p = default_profile()
    spec = build_satellite_spec(p)
    assert spec.brace_type == "horizontal"
    assert spec.brace_quantity == 2


def test_default_manual_preserved_subwoofer_and_atmos():
    p = default_profile()
    sub = build_subwoofer_spec(p)
    assert sub.brace_type == "horizontal"
    assert sub.brace_quantity == 4

    atm = build_atmos_spec(p)
    assert atm.brace_type == "none"
    assert atm.brace_quantity == 0


def test_auto_satellite_estimates_from_spec():
    """brace_auto=True estima tipo/quantidade pela prescrição (vão livre)."""
    p = default_profile()
    p.advanced_engineering["satellite"]["brace_auto"] = True
    spec = build_satellite_spec(p)
    # 200x470x235, panel 18 -> vão interno máx 434 mm -> horizontal, 1 un.
    assert spec.brace_type == "horizontal"
    assert spec.brace_quantity == 1


def test_auto_subwoofer_estimates_from_spec():
    p = default_profile()
    p.advanced_engineering["subwoofer"]["brace_auto"] = True
    spec = build_subwoofer_spec(p)
    # câmara 274 / int_h 384 -> vão 384 mm -> horizontal, 2 un. (subwoofer)
    assert spec.brace_type == "horizontal"
    assert spec.brace_quantity == 2


def test_auto_atmos_default_estimates_brace():
    """Atmos padrão (200x320x180), prescrito: altura interna 284 mm > 250 -> horizontal 1.

    Revela a incoerência do antigo fixo ``none/0``: pela física (vão livre→travessa),
    o Atmos padrão já deveria receber uma travessa horizontal.
    """
    p = default_profile()
    p.advanced_engineering["atmos"]["brace_auto"] = True
    spec = build_atmos_spec(p)
    assert spec.brace_type == "horizontal"
    assert spec.brace_quantity == 1


def test_auto_atmos_large_custom_gets_brace():
    """Atmos com dimensões customizadas grandes passa a receber travessa sob prescrição."""
    p = default_profile()
    p.use_advanced_specs = True
    adv = p.advanced_engineering["atmos"]
    adv["brace_auto"] = True
    adv["custom_dimensions"] = True
    adv["width"] = 500
    adv["height"] = 500
    adv["depth"] = 500
    spec = build_atmos_spec(p)
    # vão interno ~464 mm -> window, 2 un. (não-sub)
    assert spec.brace_type == "window"
    assert spec.brace_quantity == 2


def test_manual_override_wins_when_auto_off():
    """Com brace_auto=False, o valor manual sobrescreve o default."""
    p = default_profile()
    p.use_advanced_specs = False
    p.advanced_engineering["atmos"]["brace_type"] = "window"
    p.advanced_engineering["atmos"]["brace_quantity"] = 1
    spec = build_atmos_spec(p)
    assert spec.brace_type == "window"
    assert spec.brace_quantity == 1


def test_auto_ignores_manual_when_enabled():
    """Com brace_auto=True, valores manuais são ignorados em favor da prescrição."""
    p = default_profile()
    adv = p.advanced_engineering["satellite"]
    adv["brace_auto"] = True
    adv["brace_type"] = "window"
    adv["brace_quantity"] = 8
    spec = build_satellite_spec(p)
    assert spec.brace_type == "horizontal"
    assert spec.brace_quantity == 1