"""Project profile — user-facing configuration for AuroraCAD projects.

A profile captures all user preferences and technical specs in a single JSON file.
If no profile is provided, hardcoded defaults are used (backward compatible).
"""

from __future__ import annotations
import json
import os
import subprocess
from dataclasses import dataclass, field, asdict
from datetime import date
from pathlib import Path
from typing import Optional

from core.log import get_logger

log = get_logger(__name__)

from config.master_spec import SatelliteSpec, SubwooferSpec, AtmosSpec, MDF_NOMINAL
from models.center import CenterSpec, FRONT_THICKNESS
from acoustic.calculator import DRIVERS
from acoustic.driver_db import load_all_specs
from core.material import MDF_ULTRA
from drawings.config import CutPlanStyle, DrawingConfig, OrthoStyle, SectionStyle, ExplodedStyle, TechnicalStyle
from config.system_topology import SystemTopology, SpeakerPosition, get_topology, list_topologies


@dataclass
class MaterialConfig:
    name: str = MDF_ULTRA.name
    density_kgm3: float = MDF_ULTRA.density_kgm3
    thickness_mm: float = MDF_ULTRA.thickness_mm


@dataclass
class OutputConfig:
    directory: str = "output"


@dataclass
class RoomConfig:
    width: float = 5.0       # meters
    length: float = 4.0
    height: float = 2.7


@dataclass
class ElectronicsConfig:
    """Dados de amplificação/alimentação do sistema (AJUSTE v3 do plano acústico).

    Alimenta PowerAnalysis / HeadroomAnalysis. Dados ausentes → Confidence baixa,
    o Aurora nunca inventa números (power_analysis retorna "Atento (sem dados de amp)").

    ``channels`` são os **canais amplificados que o amplificador oferece**
    (propriedade do hardware; preenchidos pelo preset em `config/amp_db.py`).
    Os canais **exigidos** pela topologia são derivados em tempo real
    (`SystemTopology.amplified_channels`), nunca digitados.
    """
    amplifier: str = "XY-DP600H Bluetooth 2.1"
    power_supply: str = "50 V / 12 A"
    target_voltage_v: float = 50.0     # tensão de pico RMS que o amp entrega
    gain_limit_db: float = 0.0         # limite de ganho recomendado
    channels: int = 3                  # canais amplificados que o amp oferece (ex: 2.1 → 3)
    amp_power_w: float = 150.0         # potência RMS por canal que o amp entrega
    amp_class: str = "D"               # classe de operação (A/AB/D)
    amp_efficiency: float = 0.9        # eficiência típica do amplificador (0-1)


@dataclass
class CrossoverConfig:
    """Crossovers do sistema (passivo woofer↔tweeter + ativo sat↔sub).

    O Aurora ANALISA o crossover escolhido (não o projeta). Mantém dois
    crossovers explícitos em sincronia com o `CrossoverPlan` do motor acústico.
    """
    passive_hz: float = 2500.0   # woofer ↔ tweeter (filtro passivo interno)
    subwoofer_hz: float = 80.0   # satélite ↔ subwoofer (filtro ativo)
    order: int = 2               # ordem do filtro passivo (Butterworth)


@dataclass
class DesignConfig:
    """Modo e afinação do Goal-Driven Design Loop (PLANO_GOAL_DESIGN_LOOP v2).

    - ``mode``: ``"frozen"`` (Aurora 2.1 — só avalia, não altera nada; preserva a
      geometria congelada documentada em AGENTS.md) ou ``"free"`` (CAD — o Optimization
      Engine itera sobre variáveis livres até convergência). Default **frozen**.
    - Os límites de viabilidade (max width/height/depth/weight/cost/sensitivity) não
      vivem aqui: ficam em ``design/types.py → DesignConstraints``, que é o objeto
      funcional usado pelo Optimization Engine (constraints 2.x do plano).
    - ``max_iterations`` / ``stall_limit`` são apenas afinações numéricas simples.
    """
    mode: str = "frozen"              # frozen | free
    allow_constraint_violation: bool = False   # default off (candidato violador descartado)
    max_iterations: int = 20
    stall_limit: int = 5
    min_scores: dict | None = None    # override dos mínimos por disciplina (gates 3.x)
    constraints: dict = field(default_factory=dict)  # {cab_type: {var: {mode, value/min/max/target, tolerance}}}
    driver_auto: bool = False         # 3.x: resolução automática de driver
    neighborhood_enabled: bool = False  # 3.x: neighborhood search (múltiplas mutações simultâneas)
    neighborhood_size: int = 4        # 3.x: nº de vizinhos avaliados por iteração
    mutations_max: int = 2            # 3.x: nº máx de mutações simultâneas por vizinho


@dataclass
class ProjectProfile:
    # Identity
    name: str = "Default"
    description: str = ""
    project_name: str = "Aurora 2.1"
    project_subtitle: str = "Sistema Hi-Fi 2.1 Passivo"
    goal: str = "hifi"                     # hifi, home_theater, studio, party, outdoor, custom
    sound_signature: str = "neutral"       # neutral, warm, bright, bass_heavy, clinical
    budget: float = 0                      # 0 = not specified

    # Client
    client: str = ""
    designer: str = "Aurora Audio"
    notes: str = ""
    tags: list[str] = field(default_factory=list)

    # Room
    room: RoomConfig = field(default_factory=RoomConfig)

    # Electronics / Amplification (Aurora Acoustics engine Power/Headroom)
    electronics: ElectronicsConfig = field(default_factory=ElectronicsConfig)

    # Crossovers (analisados, não projetados pelo Aurora)
    crossover: CrossoverConfig = field(default_factory=CrossoverConfig)

    # Goal-Driven Design Loop (frozen/free, afinações)
    design: DesignConfig = field(default_factory=DesignConfig)

    # Topology
    topology: str = "2.1"
    drivers: dict[str, str] = field(default_factory=lambda: {
        "Front L/R": "BOMBER6-100-4",
        "Subwoofer": "BOMBER10-4",
    })

    # Drivers (legacy — kept for backward compat, migrated to drivers dict)
    satellite_driver: str = "BOMBER6-100-4"
    subwoofer_driver: str = "BOMBER10-4"
    center_driver: str = "BOMBER6-100-4"
    tweeter_driver: str = "BOMBER-TW-60-4"
    preferred_drivers: list[str] = field(default_factory=lambda: ["BOMBER6-100-4", "BOMBER10-4", "BOMBER6-60-4"])

    # Borne/terminal do painel traseiro, selecionado no nível do SISTEMA (optativo).
    # Vazio = usa o borne por caixa do Modo Avançado (backward compat) ou o furo
    # livre (`terminal_hole_diameter`). Preenchido = o Ø do borne vale para todas
    # as caixas; um `terminal_hole_diameter` manual no avançado sobrescreve.
    borne: str = ""

    # Cabinets
    satellite_name: str = "Satélite S-165"
    subwoofer_name: str = 'Subwoofer Dual 10"'
    center_name: str = "Canal Central C-100"
    atmos_name: str = "Atmos A-100"
    satellite_code: str = "SAT"
    subwoofer_code: str = "SUB"
    center_code: str = "CEN"
    atmos_code: str = "ATM"
    satellite: dict = field(default_factory=lambda: _spec_to_dict(SatelliteSpec()))
    subwoofer: dict = field(default_factory=lambda: _spec_to_dict(SubwooferSpec()))
    center: dict = field(default_factory=lambda: _spec_to_dict(CenterSpec()))
    atmos: dict = field(default_factory=lambda: _spec_to_dict(AtmosSpec()))

    # Material
    material: MaterialConfig = field(default_factory=MaterialConfig)
    finish: str = ""

    # Advanced Engineering Specifications Mode
    use_advanced_specs: bool = False
    advanced_engineering: dict = field(default_factory=lambda: {
        "satellite": {
            "custom_dimensions": False, "width": 200, "height": 470, "depth": 235,
            "wood_thickness": 18, "wood_type": "MDF Ultra Premium", "density": 760,
            "lining_material": "Manta de Poliéster 40 mm", "lining_enabled": True, "enclosure_type": "Selada (Closed)",
            "manufacturer_volume_l": 0.0, "brace_type": "horizontal", "brace_quantity": 2,
            "brace_auto": False, "terminal_hole_diameter": 47.0, "borne": "borne_banana_duplo", "tweeter_cutout": None
        },
        "subwoofer": {
            "custom_dimensions": False, "width": 620, "height": 420, "depth": 340,
            "wood_thickness": 18, "wood_type": "MDF Ultra Premium", "density": 760,
            "lining_material": "Manta de Poliéster 40 mm", "lining_enabled": True, "enclosure_type": "Selada (Closed)",
            "manufacturer_volume_l": 0.0, "brace_type": "horizontal", "brace_quantity": 4,
            "brace_auto": False, "terminal_hole_diameter": 47.0, "borne": "borne_banana_duplo"
        },
        "center": {
            "custom_dimensions": False, "width": 420, "height": 210, "depth": 200,
            "wood_thickness": 18, "wood_type": "MDF Ultra Premium", "density": 760,
            "lining_material": "Manta de Poliéster 40 mm", "lining_enabled": True, "enclosure_type": "Selada (Closed)",
            "manufacturer_volume_l": 0.0, "brace_type": "none", "brace_quantity": 0,
            "brace_auto": False, "terminal_hole_diameter": 47.0, "borne": "borne_banana_duplo", "tweeter_cutout": None
        },
        "atmos": {
            "custom_dimensions": False, "width": 200, "height": 320, "depth": 180,
            "wood_thickness": 18, "wood_type": "MDF Ultra Premium", "density": 760,
            "lining_material": "Manta de Poliéster 40 mm", "lining_enabled": True, "enclosure_type": "Selada (Closed)",
            "manufacturer_volume_l": 0.0, "brace_type": "none", "brace_quantity": 0,
            "brace_auto": False, "terminal_hole_diameter": 47.0, "borne": "borne_banana_duplo", "tweeter_cutout": None
        }
    })

    # Drawing style
    cutplan_style: CutPlanStyle = field(default_factory=CutPlanStyle)
    ortho_style: OrthoStyle = field(default_factory=OrthoStyle)
    section_style: SectionStyle = field(default_factory=SectionStyle)
    exploded_style: ExplodedStyle = field(default_factory=ExplodedStyle)
    frontal_style: OrthoStyle = field(default_factory=OrthoStyle)
    brace_style: OrthoStyle = field(default_factory=OrthoStyle)
    technical_style: TechnicalStyle = field(default_factory=TechnicalStyle)

    # Manual cut-plan layout (per cabinet type: "sat", "sub", "cen", "atm", "sistema")
    cutplan_layout: dict[str, list] = field(default_factory=dict)

    # Output
    output: OutputConfig = field(default_factory=OutputConfig)

    # Metadata
    created: str = ""
    modified: str = ""
    version: int = 1


def _spec_to_dict(spec) -> dict:
    """Convert a Pydantic spec to a plain dict, excluding computed properties."""
    return {k: v for k, v in spec.model_dump().items() if not k.startswith("_")}


def _now() -> str:
    return date.today().isoformat()


# ── Serialization ────────────────────────────────────────────────────────────


def _profile_to_dict(profile: ProjectProfile) -> dict:
    d = asdict(profile)
    d["_schema"] = 2
    return d


def _dict_to_profile(data: dict) -> ProjectProfile:
    """Build a ProjectProfile from a dict, tolerating missing/new/extra keys."""
    known = set(ProjectProfile.__dataclass_fields__)

    # Sub-dataclasses: reconstruct from dict if present
    if isinstance(data.get("material"), dict):
        data["material"] = MaterialConfig(**data["material"])
    if isinstance(data.get("output"), dict):
        data["output"] = OutputConfig(**data["output"])
    if isinstance(data.get("room"), dict):
        data["room"] = RoomConfig(**data["room"])
    if isinstance(data.get("electronics"), dict):
        data["electronics"] = ElectronicsConfig(**data["electronics"])
    if isinstance(data.get("crossover"), dict):
        data["crossover"] = CrossoverConfig(**data["crossover"])
    if isinstance(data.get("design"), dict):
        data["design"] = DesignConfig(**data["design"])
    if isinstance(data.get("cutplan_style"), dict):
        data["cutplan_style"] = CutPlanStyle(**data["cutplan_style"])
    if isinstance(data.get("ortho_style"), dict):
        data["ortho_style"] = OrthoStyle(**data["ortho_style"])
    if isinstance(data.get("section_style"), dict):
        data["section_style"] = SectionStyle(**data["section_style"])
    if isinstance(data.get("exploded_style"), dict):
        data["exploded_style"] = ExplodedStyle(**data["exploded_style"])
    if isinstance(data.get("frontal_style"), dict):
        data["frontal_style"] = OrthoStyle(**data["frontal_style"])
    if isinstance(data.get("brace_style"), dict):
        data["brace_style"] = OrthoStyle(**data["brace_style"])
    if isinstance(data.get("technical_style"), dict):
        data["technical_style"] = TechnicalStyle(**data["technical_style"])

    # Migrate legacy topology → if no topology field, default to 2.1
    if "topology" not in data:
        data["topology"] = "2.1"

    # Migrate legacy drivers → populate drivers dict if empty
    if not data.get("drivers"):
        legacy = data.get("satellite_driver", "BOMBER6-100-4")
        legacy_sub = data.get("subwoofer_driver", "BOMBER10-4")
        topology_name = data.get("topology", "2.1")
        topo = get_topology(topology_name)
        drivers = {}
        for pos in topo.positions:
            if pos.cab_type == "subwoofer":
                drivers[pos.name] = legacy_sub
            else:
                drivers[pos.name] = legacy
        data["drivers"] = drivers

    filtered = {}
    for k, v in data.items():
        if k.startswith("_"):
            continue
        if k in known:
            filtered[k] = v

    return ProjectProfile(**filtered)


def default_profile() -> ProjectProfile:
    p = ProjectProfile()
    now = _now()
    p.created = now
    p.modified = now
    return p


def load_profile(path: Path | str) -> ProjectProfile:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return _dict_to_profile(data)


def save_profile(profile: ProjectProfile, path: Path | str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    profile.modified = _now()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(_profile_to_dict(profile), f, indent=2, ensure_ascii=False)


def _apply_brace(data: dict, adv: dict, spec_cls, cab_type: str) -> None:
    """Resolve o tipo/quantidade de travessas de uma caixa.

    - ``brace_auto=True`` (Modo Avançado) → **estima** automaticamente pela prescrição
      estrutural (Structural Prescriber): com base no vão livre das dimensões efetivas
      do perfil, decide ``none / horizontal / window / cross`` e a quantidade.
    - caso contrário → usa os valores **manuais** configurados no perfil (default).
    """
    if not adv:
        return
    if adv.get("brace_auto"):
        from structural.advisor import prescribe_bracing
        presc = prescribe_bracing(spec_cls(**data), cab_type)
        data["brace_type"] = presc["prescribed_brace_type"]
        data["brace_quantity"] = presc["prescribed_brace_quantity"]
    else:
        if adv.get("brace_type"):
            data["brace_type"] = str(adv["brace_type"])
        if adv.get("brace_quantity") is not None:
            data["brace_quantity"] = int(adv["brace_quantity"])
    if "brace_strategy" in spec_cls.model_fields and adv.get("brace_strategy"):
        data["brace_strategy"] = str(adv["brace_strategy"])
    if "brace_custom_fractions" in spec_cls.model_fields and adv.get("brace_custom_fractions") is not None:
        fracs = adv["brace_custom_fractions"]
        data["brace_custom_fractions"] = (
            [float(f) for f in fracs] if isinstance(fracs, list) else fracs
        )


def _apply_tweeter_driver(data: dict, profile: ProjectProfile) -> None:
    """Sobrescreve a geometria do tweeter (furo/rebaixo/parafusos) com os dados do
    banco de drivers correspondente a ``profile.tweeter_driver``, quando disponíveis.
    Aplica-se a qualquer caixa 2-vias (satélite, central e atmos)."""
    key = getattr(profile, "tweeter_driver", "") or ""
    if not key:
        return
    tw = load_all_specs().get(key)
    if tw is None:
        return
    if tw.cutout_mm is not None:
        data["tweeter_cutout"] = tw.cutout_mm
    if tw.faceplate_diameter_mm is not None:
        data["tweeter_recess_diameter"] = tw.faceplate_diameter_mm
    if tw.recess_required is False:
        data["tweeter_recess_depth"] = 0.0
    elif tw.recess_depth_mm is not None:
        data["tweeter_recess_depth"] = tw.recess_depth_mm
    if tw.screw_count is not None:
        data["tweeter_screw_count"] = tw.screw_count
    if tw.screw_pcd_mm is not None:
        data["tweeter_screw_pcd"] = tw.screw_pcd_mm
    if tw.screw_size is not None:
        data["tweeter_screw_size"] = tw.screw_size
    # Press-fit: furo exato no painel externo, sem rebaixo e sem parafusos.
    data["tweeter_mount_style"] = tw.mount_style
    if tw.mount_style == "press_fit":
        data["tweeter_recess_depth"] = 0.0
        data["tweeter_screw_count"] = 0
        data["tweeter_screw_pcd"] = 0.0
        data["tweeter_screw_size"] = ""


def _apply_borne(data: dict, adv: dict) -> None:
    """Aplica o borne referenciado no modo avançado (``adv["borne"]``) ao spec.

    O borne do catálogo define o diâmetro do furo passante do painel traseiro
    (``terminal_hole_diameter``). Se o usuário não selecionou borne, mantém o
    valor livre atual (backward compatible)."""
    key = str(adv.get("borne") or "").strip()
    if not key:
        return
    from config.components.borne_db import get_borne
    borne = get_borne(key)
    if borne is None:
        return
    data["terminal_hole_diameter"] = borne.hole_diameter_mm


def _apply_system_borne(data: dict, profile: "ProjectProfile", adv: dict) -> None:
    """Aplica o borne selecionado no nível SISTEMA (``profile.borne``).

    Prioridade: borne do sistema > borne por caixa do avançado (backward
    compat) > valor livre. O ``terminal_hole_diameter`` manual aplicado depois
    pelos builders continua sobrescrevendo (furo customizado)."""
    key = str(getattr(profile, "borne", "") or "").strip()
    if not key:
        _apply_borne(data, adv)
        return
    from config.components.borne_db import get_borne
    borne = get_borne(key)
    if borne is None:
        _apply_borne(data, adv)
        return
    data["terminal_hole_diameter"] = borne.hole_diameter_mm


def _default_screw_count(diameter_mm: float) -> int:
    """Retorna o número padrão de parafusos com base no diâmetro do driver.
    4"≤110mm→4, 6"≤170mm→6, 8"≤220mm→8, 10"≤265mm→8, 12"≤320mm→8, >320mm→12.
    Pode ser sobrescrito pelo banco de drivers (``screw_count`` no JSON)."""
    if diameter_mm <= 110:   return 4
    if diameter_mm <= 170:   return 6
    if diameter_mm <= 265:   return 8
    if diameter_mm <= 320:   return 8
    return 12


def _apply_woofer_driver(data: dict, profile: ProjectProfile, prefix: str = "") -> None:
    """Sobrescreve geometria do woofer/subwoofer (furo, rebaixo, parafusos) com dados
    do banco de drivers. O prefixo determina os campos: 'woofer_' para satélite/central,
    'driver_' para subwoofer."""
    key = getattr(profile, f"{prefix}_driver", "") or ""
    if not key:
        return
    specs = load_all_specs()
    if key not in specs:
        return
    drv = specs[key]

    cutout_key = f"{prefix}_cutout"
    recess_dia_key = f"{prefix}_recess_diameter"
    recess_dep_key = f"{prefix}_recess_depth"
    screw_count_key = f"{prefix}_screw_count"
    screw_pcd_key = f"{prefix}_screw_pcd"
    screw_size_key = f"{prefix}_screw_size"
    diameter_key = f"{prefix}_diameter"

    if drv.cutout_mm is not None:
        data[cutout_key] = drv.cutout_mm
    if drv.faceplate_diameter_mm is not None:
        data[recess_dia_key] = drv.faceplate_diameter_mm
    if drv.recess_required is False:
        data[recess_dep_key] = 0.0
    elif drv.recess_depth_mm is not None:
        data[recess_dep_key] = drv.recess_depth_mm
    if drv.screw_count is not None:
        data[screw_count_key] = drv.screw_count
    elif diameter_key in data:
        data[screw_count_key] = _default_screw_count(data[diameter_key])
    if drv.screw_pcd_mm is not None:
        data[screw_pcd_key] = drv.screw_pcd_mm
    if drv.screw_size is not None:
        data[screw_size_key] = drv.screw_size


def build_satellite_spec(profile: ProjectProfile) -> SatelliteSpec:
    data = {k: v for k, v in profile.satellite.items() if k in SatelliteSpec.model_fields}
    adv = profile.advanced_engineering.get("satellite", {})
    if adv:
        if getattr(profile, 'use_advanced_specs', False) and adv.get("custom_dimensions"):
            if adv.get("width"): data["width"] = float(adv["width"])
            if adv.get("height"): data["height"] = float(adv["height"])
            if adv.get("depth"): data["depth"] = float(adv["depth"])
        if adv.get("wood_thickness"):
            data["panel"] = float(adv["wood_thickness"])
            data["front"] = float(adv["wood_thickness"]) * 2
        _apply_system_borne(data, profile, adv)
        if adv.get("terminal_hole_diameter") is not None:
            data["terminal_hole_diameter"] = float(adv["terminal_hole_diameter"])
        _apply_brace(data, adv, SatelliteSpec, "satellite")
    _apply_tweeter_driver(data, profile)
    _apply_woofer_driver(data, profile, "woofer")
    if adv and adv.get("tweeter_cutout") is not None and adv.get("tweeter_cutout") != "":
        try:
            data["tweeter_cutout"] = float(adv["tweeter_cutout"])
        except (TypeError, ValueError):
            pass
    return SatelliteSpec(**data)


def build_subwoofer_spec(profile: ProjectProfile) -> SubwooferSpec:
    data = {k: v for k, v in profile.subwoofer.items() if k in SubwooferSpec.model_fields}
    adv = profile.advanced_engineering.get("subwoofer", {})
    if adv:
        if getattr(profile, 'use_advanced_specs', False) and adv.get("custom_dimensions"):
            if adv.get("width"): data["width"] = float(adv["width"])
            if adv.get("height"): data["height"] = float(adv["height"])
            if adv.get("depth"): data["depth"] = float(adv["depth"])
        if adv.get("wood_thickness"):
            data["panel"] = float(adv["wood_thickness"])
            data["front"] = float(adv["wood_thickness"]) * 2
            data["divider"] = float(adv["wood_thickness"]) * 2
        _apply_system_borne(data, profile, adv)
        if adv.get("terminal_hole_diameter") is not None:
            data["terminal_hole_diameter"] = float(adv["terminal_hole_diameter"])
        _apply_brace(data, adv, SubwooferSpec, "subwoofer")
        if adv.get("sub_mode"):
            mode = str(adv["sub_mode"])
            data["num_chambers"] = 1 if "simples" in mode.lower() or "1 driver" in mode.lower() else 2
        elif adv.get("num_chambers") is not None:
            data["num_chambers"] = int(adv["num_chambers"])
    _apply_woofer_driver(data, profile, "driver")
    return SubwooferSpec(**data)


# Template MTM para o Canal Central: 2 woofers 4" (BOMBER4-30-4) + tweeter,
# caixa horizontal 420x210x200. Woofers em X=90/330, tweeter central X=210.
_CENTER_MTM_TEMPLATE: dict = {
    "layout": "mtm",
    "width": 420, "height": 210, "depth": 200,
    "panel": MDF_NOMINAL, "front": FRONT_THICKNESS,
    "woofer_diameter": 100, "woofer_cutout": 92,
    "woofer_recess_diameter": 106, "woofer_recess_depth": 5,
    "woofer_screw_count": 4, "woofer_screw_pcd": 115,
    "woofer_center_x": 90, "woofer_center_x2": 330,
    "tweeter_diameter": 25, "tweeter_cutout": 74,
    "tweeter_recess_diameter": 104, "tweeter_recess_depth": 5,
    "tweeter_screw_count": 4, "tweeter_screw_pcd": 92,
    "tweeter_center_x": 210,
    "transducer_center_y": 105, "corner_radius": 8,
}


def build_center_spec(profile: ProjectProfile) -> CenterSpec:
    """Build the CenterSpec honoring the selected center layout.

    ``side_by_side`` (default) usa o midwoofer 6.5" BOMBER6-100-4 (timbre
    matching com o satélite); ``mtm`` usa 2 woofers 4" + tweeter.
    A escolha vem de ``advanced_engineering["center"]["layout"]`` (seleção do
    diálogo avançado na GUI) e vale mesmo sem dimensões personalizadas.
    """
    adv: dict = profile.advanced_engineering.get("center", {}) or {}
    raw = str(adv.get("layout", "") or "")
    layout = "mtm" if "mtm" in raw.lower() else "side_by_side"

    if layout == "mtm":
        data = dict(_CENTER_MTM_TEMPLATE)
    else:
        data = {k: v for k, v in profile.center.items() if k in CenterSpec.model_fields}
        data.pop("layout", None)

    _apply_tweeter_driver(data, profile)

    if adv:
        if getattr(profile, "use_advanced_specs", False) and adv.get("custom_dimensions"):
            if adv.get("width"): data["width"] = float(adv["width"])
            if adv.get("height"): data["height"] = float(adv["height"])
            if adv.get("depth"): data["depth"] = float(adv["depth"])
        if adv.get("wood_thickness"):
            data["panel"] = float(adv["wood_thickness"])
            data["front"] = float(adv["wood_thickness"]) * 2
        _apply_system_borne(data, profile, adv)
        if adv.get("terminal_hole_diameter") is not None:
            data["terminal_hole_diameter"] = float(adv["terminal_hole_diameter"])
        if adv.get("tweeter_cutout") is not None and adv.get("tweeter_cutout") != "":
            try:
                data["tweeter_cutout"] = float(adv["tweeter_cutout"])
            except (TypeError, ValueError):
                pass
        _apply_brace(data, adv, CenterSpec, "center")

    data["layout"] = layout
    _apply_woofer_driver(data, profile, "woofer")
    return CenterSpec(**data)


def build_atmos_spec(profile: ProjectProfile) -> AtmosSpec:
    data = {k: v for k, v in profile.atmos.items() if k in AtmosSpec.model_fields}
    adv = profile.advanced_engineering.get("atmos", {})
    _apply_tweeter_driver(data, profile)
    if adv:
        if getattr(profile, 'use_advanced_specs', False) and adv.get("custom_dimensions"):
            if adv.get("width"): data["width"] = float(adv["width"])
            if adv.get("height"): data["height"] = float(adv["height"])
            if adv.get("depth"): data["depth"] = float(adv["depth"])
        if adv.get("wood_thickness"):
            data["panel"] = float(adv["wood_thickness"])
            data["front"] = float(adv["wood_thickness"])
        _apply_system_borne(data, profile, adv)
        if adv.get("terminal_hole_diameter") is not None:
            data["terminal_hole_diameter"] = float(adv["terminal_hole_diameter"])
        if adv.get("tweeter_cutout") is not None and adv.get("tweeter_cutout") != "":
            try:
                data["tweeter_cutout"] = float(adv["tweeter_cutout"])
            except (TypeError, ValueError):
                pass
        _apply_brace(data, adv, AtmosSpec, "atmos")
    _apply_woofer_driver(data, profile, "woofer")
    return AtmosSpec(**data)


# ── CLI helpers ──────────────────────────────────────────────────────────────

PROFILE_DIR = Path(__file__).parent / "profiles"
DEFAULT_PROFILE = PROFILE_DIR / "default.json"


def _ensure_dir() -> None:
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)


def init_default_profile(force: bool = False) -> Path:
    _ensure_dir()
    if not DEFAULT_PROFILE.exists() or force:
        save_profile(default_profile(), DEFAULT_PROFILE)
        print(f"  Perfil default salvo em: {DEFAULT_PROFILE}")
    return DEFAULT_PROFILE


def list_profiles() -> list[Path]:
    _ensure_dir()
    return sorted(PROFILE_DIR.glob("*.json"))


def resolve_profile(name_or_path: Optional[str]) -> ProjectProfile:
    if name_or_path is None:
        init_default_profile()
        return load_profile(DEFAULT_PROFILE)
    p = Path(name_or_path)
    if p.suffix == ".json" and p.exists():
        return load_profile(p)
    candidate = PROFILE_DIR / f"{name_or_path}.json"
    if candidate.exists():
        return load_profile(candidate)
    print(f"  Perfil '{name_or_path}' não encontrado. Usando defaults.")
    return default_profile()


# ── Profile management ──────────────────────────────────────────────────────


def profile_path(name: str) -> Path:
    return PROFILE_DIR / f"{name}.json"


def profile_exists(name: str) -> bool:
    return profile_path(name).exists()


def create_profile(name: str, based_on: Optional[str] = None) -> ProjectProfile:
    """Create a new profile, optionally based on an existing one."""
    _ensure_dir()
    if profile_exists(name):
        print(f"  Erro: Perfil '{name}' já existe.")
        return None
    if based_on:
        src = resolve_profile(based_on)
        if src is None:
            return None
        data = asdict(src)
        data["name"] = name
        data["created"] = _now()
        data["modified"] = _now()
        data["version"] = 1
        profile = _dict_to_profile(data)
    else:
        profile = default_profile()
        profile.name = name
    save_profile(profile, profile_path(name))
    print(f"  Perfil '{name}' criado.")
    return profile


def delete_profile(name: str) -> bool:
    p = profile_path(name)
    if not p.exists():
        print(f"  Erro: Perfil '{name}' não encontrado.")
        return False
    p.unlink()
    print(f"  Perfil '{name}' removido.")
    return True


def duplicate_profile(name: str, new_name: str) -> Optional[ProjectProfile]:
    return create_profile(new_name, based_on=name)


def rename_profile(old_name: str, new_name: str) -> Optional[ProjectProfile]:
    src = profile_path(old_name)
    dst = profile_path(new_name)
    if not src.exists():
        return None
    if dst.exists():
        return None
    profile = load_profile(src)
    profile.name = new_name
    save_profile(profile, dst)
    src.unlink()
    return profile


def show_profile(name: str) -> None:
    p = profile_path(name)
    if not p.exists():
        print(f"  Erro: Perfil '{name}' não encontrado.")
        return
    profile = load_profile(p)
    print(f"  Nome:        {profile.name}")
    print(f"  Projeto:     {profile.project_name}")
    print(f"  Descrição:   {profile.description or '—'}")
    print(f"  Cliente:     {profile.client or '—'}")
    print(f"  Projetista:  {profile.designer}")
    print(f"  Satélite:    {profile.satellite_name} ({profile.satellite_code})")
    print(f"  Subwoofer:   {profile.subwoofer_name} ({profile.subwoofer_code})")
    print(f"  Centro:      {profile.center_name} ({profile.center_code})")
    print(f"  Objetivo:    {profile.goal}")
    print(f"  Assinatura:  {profile.sound_signature}")
    print(f"  Orçamento:   R$ {profile.budget:.0f}" if profile.budget else "  Orçamento:   —")
    print(f"  Sala:        {profile.room.width:.1f}×{profile.room.length:.1f}×{profile.room.height:.1f} m")
    print(f"  Acabamento:  {profile.finish or '—'}")
    print(f"  Driver Sat:  {profile.satellite_driver}")
    print(f"  Driver Sub:  {profile.subwoofer_driver}")
    print(f"  Tweeter:     {profile.tweeter_driver}")
    print(f"  Tags:        {', '.join(profile.tags) if profile.tags else '—'}")
    print(f"  Versão:      {profile.version}")
    print(f"  Criado:      {profile.created}")
    print(f"  Modificado:  {profile.modified}")
    if profile.notes:
        print(f"  Observações: {profile.notes}")


def export_profile(name: str, out_path: str) -> None:
    p = profile_path(name)
    if not p.exists():
        print(f"  Erro: Perfil '{name}' não encontrado.")
        return
    dst = Path(out_path)
    dst.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(p.read_text(encoding="utf-8"))
    dst.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  Perfil '{name}' exportado para: {dst}")


def import_profile(path: str) -> Optional[ProjectProfile]:
    src = Path(path)
    if not src.exists():
        print(f"  Erro: Arquivo '{path}' não encontrado.")
        return None
    profile = load_profile(src)
    dst = profile_path(profile.name)
    if dst.exists():
        print(f"  Aviso: Perfil '{profile.name}' já existe — sobrescrevendo.")
    save_profile(profile, dst)
    print(f"  Perfil '{profile.name}' importado de: {src}")
    return profile


def edit_profile(name: str) -> None:
    """Open the profile JSON in the system's default text editor."""
    p = profile_path(name)
    if not p.exists():
        print(f"  Erro: Perfil '{name}' não encontrado.")
        return
    editor = os.environ.get("EDITOR")
    if editor:
        subprocess.run([editor, str(p)])
    elif os.name == "nt":
        os.startfile(p)
    else:
        subprocess.run(["nano", str(p)])
    print(f"  Perfil '{name}' atualizado (se salvo).")


# ── Presets ──────────────────────────────────────────────────────────────────


PRESETS: dict[str, dict] = {
    "Audiophile": {
        "description": "Sistema de referência para audição crítica",
        "goal": "hifi",
        "sound_signature": "neutral",
        "finish": "Nogueira escovada",
        "tags": ["alta fidelidade", "referência", "crítico"],
    },
    "Home Theater": {
        "description": "Sistema envolvente para filmes e séries",
        "goal": "home_theater",
        "sound_signature": "warm",
        "finish": "Preto fosco",
        "tags": ["cinema", "5.1", "surround"],
    },
    "Bookshelf": {
        "description": "Caixas compactas para estante ou mesa",
        "goal": "hifi",
        "sound_signature": "bright",
        "finish": "Verniz natural",
        "tags": ["compacto", "estante", "nearfield"],
        "satellite_driver": "BOMBER6-100-4",
    },
    "Studio": {
        "description": "Monitor de referência para produção musical",
        "goal": "studio",
        "sound_signature": "clinical",
        "finish": "Preto acetinado",
        "tags": ["monitor", "produção", "nearfield"],
    },
    "Party": {
        "description": "Caixas de alto SPL para festas e eventos",
        "goal": "party",
        "sound_signature": "bass_heavy",
        "budget": 2000,
        "finish": "Pintura texturizada",
        "tags": ["SPL", "festa", "evento"],
    },
    "Outdoor": {
        "description": "Caixas resistentes para áreas externas",
        "goal": "outdoor",
        "sound_signature": "bass_heavy",
        "finish": "Poliuretano marinho",
        "tags": ["externo", "resistente", "jardim"],
    },
}


def create_preset(name: str) -> None:
    """Create a profile from a preset template."""
    if name not in PRESETS:
        print(f"  Preset desconhecido: {name}")
        print(f"  Disponíveis: {', '.join(PRESETS)}")
        return
    _ensure_dir()
    dst = profile_path(name)
    if dst.exists():
        print(f"  Perfil '{name}' já existe. Use 'profile delete {name}' primeiro.")
        return
    profile = default_profile()
    overrides = PRESETS[name]
    for k, v in overrides.items():
        if hasattr(profile, k):
            setattr(profile, k, v)
    profile.name = name
    profile.created = _now()
    profile.modified = _now()
    save_profile(profile, dst)
    print(f"  Preset '{name}' criado.")
