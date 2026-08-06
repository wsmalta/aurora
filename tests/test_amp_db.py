"""Testes do banco de amplificadores (presets) e validação amp ↔ topologia."""
import json

import pytest

from config.amp_db import (
    AmplifierSpec,
    AMPLIFIERS,
    list_amplifiers,
    get_amplifier,
    apply_amplifier_preset,
    validate_amp_vs_topology,
    save_amplifier,
    delete_amplifier,
    is_builtin_amplifier,
)
from config.system_topology import get_topology


def test_presets_are_coherent():
    assert list_amplifiers()
    for name in list_amplifiers():
        spec = get_amplifier(name)
        assert spec is not None
        assert spec.channels >= 1
        assert spec.power_w > 0
        assert spec.target_voltage_v > 0
        assert 0 < spec.efficiency <= 1


def test_builtins_are_not_removable():
    assert is_builtin_amplifier("XY-DP600H Bluetooth 2.1")
    assert not delete_amplifier("XY-DP600H Bluetooth 2.1")
    assert not save_amplifier(AMPLIFIERS["XY-DP600H Bluetooth 2.1"])


def test_get_amplifier_known_and_unknown():
    assert get_amplifier("TPA3255 Stereo 2.0").channels == 2
    assert get_amplifier("Não existe") is None


def test_apply_preset_fills_fields():
    out = apply_amplifier_preset({}, "XY-DP600H Bluetooth 2.1")
    assert out["amplifier"] == "XY-DP600H Bluetooth 2.1"
    assert out["channels"] == 3
    assert out["amp_power_w"] == 150.0
    assert out["target_voltage_v"] == 50.0
    assert out["amp_class"] == "D"
    assert out["amp_efficiency"] == 0.9


def test_apply_unknown_preset_only_sets_name():
    out = apply_amplifier_preset({"channels": 7}, "Custom XYZ")
    assert out["amplifier"] == "Custom XYZ"
    assert out["channels"] == 7


@pytest.mark.parametrize("topo,expected", [
    ("2.0", 2),
    ("2.1", 3),
    ("3.1", 4),
    ("5.1", 6),
    ("7.1", 8),
    ("5.1.2", 8),
    ("7.1.4", 12),
])
def test_topology_amplified_channels(topo, expected):
    assert get_topology(topo).amplified_channels == expected


def test_validate_amp_matches_topology():
    assert validate_amp_vs_topology(3, get_topology("2.1")) == []


def test_validate_amp_insufficient_warns():
    warns = validate_amp_vs_topology(3, get_topology("5.1"))
    assert len(warns) == 1
    assert "oferece 3 canais" in warns[0]
    assert "exige 6" in warns[0]


def test_validate_amp_missing_data_warns():
    assert validate_amp_vs_topology(None, get_topology("2.1"))
    assert validate_amp_vs_topology(0, get_topology("2.1"))


def test_validate_amp_accepts_topology_name_string():
    warns = validate_amp_vs_topology(3, "5.1")
    assert len(warns) == 1 and "exige 6" in warns[0]
    assert validate_amp_vs_topology(12, "7.1.4") == []


def test_default_profile_aligned_to_21_preset():
    from config.profile import default_profile
    el = default_profile().electronics
    assert el.amplifier == "XY-DP600H Bluetooth 2.1"
    assert el.channels == 3
    assert el.amp_power_w == 150.0
    assert el.target_voltage_v == 50.0


@pytest.fixture(autouse=True)
def _iso_amp_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("AURORA_AMP_DIR", str(tmp_path / "amps"))
    yield


def test_user_preset_save_list_apply_delete(tmp_path):
    spec = AmplifierSpec(
        name="Mono 300W",
        channels=1, power_w=300.0, target_voltage_v=60.0,
        amp_class="D", efficiency=0.9,
    )
    path = save_amplifier(spec)
    assert path is not None and path.exists()
    assert "Mono 300W" in list_amplifiers()
    assert get_amplifier("Mono 300W").power_w == 300.0
    assert apply_amplifier_preset({}, "Mono 300W")["channels"] == 1
    assert delete_amplifier("Mono 300W") is True
    assert "Mono 300W" not in list_amplifiers()


def test_user_preset_update_overwrites(tmp_path):
    save_amplifier(AmplifierSpec(name="Custom", channels=2, power_w=100.0, target_voltage_v=30.0))
    save_amplifier(AmplifierSpec(name="Custom", channels=4, power_w=200.0, target_voltage_v=40.0))
    assert get_amplifier("Custom").channels == 4
    assert get_amplifier("Custom").power_w == 200.0


def test_user_preset_persists_after_reload(tmp_path):
    save_amplifier(AmplifierSpec(name="Meu Amp", channels=5, power_w=180.0, target_voltage_v=45.0))
    files = list((tmp_path / "amps").glob("*.json"))
    assert len(files) == 1
    data = json.loads(files[0].read_text(encoding="utf-8"))
    assert data["name"] == "Meu Amp"
    assert data["channels"] == 5


def test_delete_missing_returns_false(tmp_path):
    assert delete_amplifier("Não Existe") is False
