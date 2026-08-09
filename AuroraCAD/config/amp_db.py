"""Banco de amplificadores (presets) — hardware real, topologia-consciente.

Presets **padrão** (builtins) ficam no código e não podem ser removidos.
Presets de **usuário** são persistidos como JSON em ``config/amps/`` e podem
ser salvos/atualizados e removidos pela GUI (mesmo padrão de `acoustic/driver_db`).

Cada preset define os **canais amplificados que o hardware oferece**, a potência
RMS/canal, a tensão alvo, a classe de operação e a eficiência típica.

A topologia define quantos canais o **sistema exige**
(``SystemTopology.amplified_channels`` = frontais + subwoofer + atmos).
``validate_amp_vs_topology`` cruza os dois e devolve avisos quando o hardware
não cobre a topologia.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

from core.log import get_logger

log = get_logger(__name__)


@dataclass(frozen=True)
class AmplifierSpec:
    name: str
    channels: int           # canais amplificados oferecidos pelo hardware
    power_w: float          # potência RMS por canal (W)
    target_voltage_v: float  # tensão alvo de pico entregue (V)
    amp_class: str = "D"    # classe de operação (A/AB/D)
    efficiency: float = 0.9  # eficiência típica (0-1)
    description: str = ""


_BUILTIN_AMPLIFIERS: dict[str, AmplifierSpec] = {
    spec.name: spec
    for spec in [
        AmplifierSpec(
            name="XY-DP600H Bluetooth 2.1",
            channels=3, power_w=150.0, target_voltage_v=50.0,
            amp_class="D", efficiency=0.9,
            description="Amplificador 2.1 de mesa — 2 satélites + subwoofer.",
        ),
        AmplifierSpec(
            name="TPA3255 Stereo 2.0",
            channels=2, power_w=140.0, target_voltage_v=42.0,
            amp_class="D", efficiency=0.9,
            description="Placa estéreo classe D de alto desempenho.",
        ),
        AmplifierSpec(
            name="AVR Denon X3800H",
            channels=9, power_w=105.0, target_voltage_v=28.0,
            amp_class="AB", efficiency=0.75,
            description="Receiver 9.2 canais — home theater imersivo.",
        ),
        AmplifierSpec(
            name="AVR Yamaha RX-V6A",
            channels=7, power_w=100.0, target_voltage_v=28.0,
            amp_class="AB", efficiency=0.70,
            description="Receiver 7.2 canais — 5.1/7.1 com Atmos.",
        ),
    ]
}

# Compat: AMPLIFIERS continua expondo os presets padrão (não remove/sobrescreve).
AMPLIFIERS: dict[str, AmplifierSpec] = _BUILTIN_AMPLIFIERS


def _user_dir() -> Path:
    """Diretório dos presets de usuário (env override para testes)."""
    override = os.environ.get("AURORA_AMP_DIR")
    return Path(override) if override else Path(__file__).parent / "amps"


def load_user_amplifiers() -> dict[str, AmplifierSpec]:
    """Carrega presets de usuário dos JSON em ``config/amps/``."""
    d = _user_dir()
    if not d.exists():
        return {}
    out: dict[str, AmplifierSpec] = {}
    for p in sorted(d.glob("*.json")):
        try:
            spec = AmplifierSpec(**json.loads(p.read_text(encoding="utf-8")))
            out[spec.name] = spec
        except Exception as e:
            log.warning("Erro ao carregar preset de amp %s: %s", p.name, e)
    return out


def is_builtin_amplifier(name: str) -> bool:
    return name in _BUILTIN_AMPLIFIERS


def list_amplifiers() -> list[str]:
    """Nomes de todos os presets: padrão (ordem de definição) + usuário."""
    names = list(_BUILTIN_AMPLIFIERS)
    for name in load_user_amplifiers():
        if name not in _BUILTIN_AMPLIFIERS:
            names.append(name)
    return names


def get_amplifier(name: str) -> AmplifierSpec | None:
    if name in _BUILTIN_AMPLIFIERS:
        return _BUILTIN_AMPLIFIERS[name]
    return load_user_amplifiers().get(name)


def apply_amplifier_preset(field_values: dict, name: str) -> dict:
    """Preenche um dict de ``ElectronicsConfig`` com os valores do preset.

    Grava ``amplifier`` e, quando o preset existe, também ``channels``,
    ``amp_power_w``, ``target_voltage_v``, ``amp_class`` e ``amp_efficiency``.
    Retorna o mesmo dict (mutado). Se o preset não existir, apenas o nome.
    """
    field_values["amplifier"] = name
    spec = get_amplifier(name)
    if spec:
        field_values["channels"] = spec.channels
        field_values["amp_power_w"] = spec.power_w
        field_values["target_voltage_v"] = spec.target_voltage_v
        field_values["amp_class"] = spec.amp_class
        field_values["amp_efficiency"] = spec.efficiency
    return field_values


def save_amplifier(spec: AmplifierSpec, path: Optional[Path] = None) -> Optional[Path]:
    """Persiste um preset de usuário (adiciona ou atualiza).

    Presets padrão não podem ser sobrescritos → retorna ``None``.
    """
    if is_builtin_amplifier(spec.name):
        return None
    if path is None:
        d = _user_dir()
        d.mkdir(parents=True, exist_ok=True)
        fname = "".join(c if c.isalnum() or c in "-_." else "_" for c in spec.name) + ".json"
        path = d / fname
    path.write_text(json.dumps(asdict(spec), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def delete_amplifier(name: str) -> bool:
    """Remove um preset de usuário. Presets padrão não são removíveis."""
    if is_builtin_amplifier(name):
        return False
    d = _user_dir()
    if not d.exists():
        return False
    fname = "".join(c if c.isalnum() or c in "-_." else "_" for c in name) + ".json"
    target = d / fname
    if not target.exists():
        for p in d.glob("*.json"):
            try:
                if AmplifierSpec(**json.loads(p.read_text(encoding="utf-8"))).name == name:
                    target = p
                    break
            except Exception:
                pass
    if target.exists():
        target.unlink()
        return True
    return False


def validate_amp_vs_topology(amp_channels: int | None, topology) -> list[str]:
    """Avisos de compatibilidade amplificador ↔ topologia.

    Retorna lista de mensagens (vazia quando compatível). ``topology`` pode ser
    um ``SystemTopology`` ou o nome de uma topologia ("2.1", "5.1"...).
    """
    req = getattr(topology, "amplified_channels", None)
    if req is None:
        from config.system_topology import get_topology
        req = get_topology(topology).amplified_channels
    if amp_channels is None or amp_channels <= 0:
        return ["Sem dados de amplificador — confiança de potência/headroom baixa."]
    if amp_channels < req:
        return [
            f"O amplificador oferece {amp_channels} canais, mas a topologia "
            f"{getattr(topology, 'label_short', str(topology))} exige "
            f"{req} canais amplificados."
        ]
    return []
