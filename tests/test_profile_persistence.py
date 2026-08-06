import pytest
from pathlib import Path
from config.profile import ProjectProfile, save_profile, load_profile, default_profile


def test_profile_persistence(tmp_path):
    p = default_profile()
    p.name = "test_persist"
    p.ortho_style.text_overrides["view_label"] = {"x": 123.4, "y": 56.7}
    p.frontal_style.text_overrides["title"] = {"font_size": 8.5}
    p.brace_style.text_overrides["info"] = {"dx": 10.0}
    p.cutplan_layout["sat"] = [{"sheet": 0, "name": "P01", "x": 10, "y": 20, "rotated": False}]

    filepath = tmp_path / "test_persist.json"
    save_profile(p, filepath)

    assert filepath.exists()

    loaded = load_profile(filepath)
    assert loaded.ortho_style.text_overrides.get("view_label", {}).get("x") == 123.4
    assert loaded.frontal_style.text_overrides.get("title", {}).get("font_size") == 8.5
    assert loaded.brace_style.text_overrides.get("info", {}).get("dx") == 10.0
    assert "sat" in loaded.cutplan_layout
    assert loaded.cutplan_layout["sat"][0]["name"] == "P01"


def test_electronics_persists_and_defaults(tmp_path):
    p = default_profile()
    assert isinstance(p.electronics.amp_power_w, float)
    p.electronics.amp_power_w = 350.0
    p.electronics.channels = 7
    p.electronics.amplifier = "Monobloco 350W"

    filepath = tmp_path / "elec.json"
    save_profile(p, filepath)
    loaded = load_profile(filepath)
    assert loaded.electronics.amp_power_w == 350.0
    assert loaded.electronics.channels == 7
    assert loaded.electronics.amplifier == "Monobloco 350W"

    # default (sem campo no JSON) não quebra
    raw = tmp_path / "legacy.json"
    raw.write_text('{"name": "Legacy"}', encoding="utf-8")
    old = load_profile(raw)
    assert old.electronics.amp_power_w == 150.0


def test_crossover_config_persists_and_defaults(tmp_path):
    p = default_profile()
    assert isinstance(p.crossover.passive_hz, float)
    p.crossover.passive_hz = 3000.0
    p.crossover.subwoofer_hz = 100.0
    p.crossover.order = 1

    filepath = tmp_path / "xo.json"
    save_profile(p, filepath)
    loaded = load_profile(filepath)
    assert loaded.crossover.passive_hz == 3000.0
    assert loaded.crossover.subwoofer_hz == 100.0
    assert loaded.crossover.order == 1

    # default em perfil legado sem o campo
    raw = tmp_path / "legacy_xo.json"
    raw.write_text('{"name": "Legacy"}', encoding="utf-8")
    assert load_profile(raw).crossover.passive_hz == 2500.0


def test_advanced_engineering_brace_settings_apply_without_custom_dims():
    from config.profile import build_subwoofer_spec
    p = default_profile()
    p.use_advanced_specs = False
    p.advanced_engineering["subwoofer"]["brace_type"] = "window"
    p.advanced_engineering["subwoofer"]["brace_quantity"] = 1

    spec = build_subwoofer_spec(p)
    assert spec.brace_type == "window"
    assert spec.brace_quantity == 1


def test_use_advanced_specs_persists(tmp_path):
    p = default_profile()
    p.use_advanced_specs = True
    filepath = tmp_path / "adv.json"
    save_profile(p, filepath)
    loaded = load_profile(filepath)
    assert loaded.use_advanced_specs is True


def test_design_config_persists_gates_constraints_driver_auto(tmp_path):
    from config.profile import DesignConfig
    p = default_profile()
    p.design = DesignConfig(
        mode="free",
        driver_auto=True,
        min_scores={"acoustic": 85.0},
        constraints={
            "satellite": {
                "width": {"mode": "fixed", "value": 200.0},
                "height": {"mode": "range", "min": 400.0, "max": 500.0},
                "volume": {"mode": "target", "target": 13.0, "tolerance": 0.5},
            },
            "subwoofer": {"depth": {"mode": "max", "max": 340.0}},
        },
    )

    filepath = tmp_path / "design.json"
    save_profile(p, filepath)
    loaded = load_profile(filepath)

    assert isinstance(loaded.design, DesignConfig)
    assert loaded.design.mode == "free"
    assert loaded.design.driver_auto is True
    assert loaded.design.min_scores == {"acoustic": 85.0}
    assert loaded.design.constraints["satellite"]["width"] == {"mode": "fixed", "value": 200.0}
    assert loaded.design.constraints["satellite"]["height"]["min"] == 400.0
    assert loaded.design.constraints["satellite"]["volume"]["target"] == 13.0
    assert loaded.design.constraints["subwoofer"]["depth"]["max"] == 340.0

    # default legado (sem campo design) não quebra
    raw = tmp_path / "legacy_design.json"
    raw.write_text('{"name": "Legacy"}', encoding="utf-8")
    old = load_profile(raw)
    assert old.design.mode == "frozen"
    assert old.design.driver_auto is False


