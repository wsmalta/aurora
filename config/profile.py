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

from config.master_spec import SatelliteSpec, SubwooferSpec
from models.center import CenterSpec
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

    # Topology
    topology: str = "2.1"
    drivers: dict[str, str] = field(default_factory=lambda: {
        "Front L/R": "BOMBER6-100-4",
        "Subwoofer": "BOMBER10-4",
    })

    # Drivers (legacy — kept for backward compat, migrated to drivers dict)
    satellite_driver: str = "BOMBER6-100-4"
    subwoofer_driver: str = "BOMBER10-4"
    tweeter_driver: str = "DC28F-8"
    preferred_drivers: list[str] = field(default_factory=lambda: ["BOMBER6-100-4", "BOMBER10-4", "BOMBER6-60-4"])

    # Cabinets
    satellite_name: str = "Satélite S-165"
    subwoofer_name: str = 'Subwoofer Dual 10"'
    center_name: str = "Canal Central C-100"
    satellite_code: str = "SAT"
    subwoofer_code: str = "SUB"
    center_code: str = "CEN"
    satellite: dict = field(default_factory=lambda: _spec_to_dict(SatelliteSpec()))
    subwoofer: dict = field(default_factory=lambda: _spec_to_dict(SubwooferSpec()))
    center: dict = field(default_factory=lambda: _spec_to_dict(CenterSpec()))

    # Material
    material: MaterialConfig = field(default_factory=MaterialConfig)
    finish: str = ""

    # Drawing style
    cutplan_style: CutPlanStyle = field(default_factory=CutPlanStyle)
    ortho_style: OrthoStyle = field(default_factory=OrthoStyle)
    section_style: SectionStyle = field(default_factory=SectionStyle)
    exploded_style: ExplodedStyle = field(default_factory=ExplodedStyle)
    technical_style: TechnicalStyle = field(default_factory=TechnicalStyle)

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
    if isinstance(data.get("cutplan_style"), dict):
        data["cutplan_style"] = CutPlanStyle(**data["cutplan_style"])
    if isinstance(data.get("ortho_style"), dict):
        data["ortho_style"] = OrthoStyle(**data["ortho_style"])
    if isinstance(data.get("section_style"), dict):
        data["section_style"] = SectionStyle(**data["section_style"])
    if isinstance(data.get("exploded_style"), dict):
        data["exploded_style"] = ExplodedStyle(**data["exploded_style"])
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


def build_satellite_spec(profile: ProjectProfile) -> SatelliteSpec:
    data = {k: v for k, v in profile.satellite.items() if k in SatelliteSpec.model_fields}
    if profile.tweeter_driver:
        specs = load_all_specs()
        tw = specs.get(profile.tweeter_driver)
        if tw and tw.cutout_mm is not None:
            data["tweeter_cutout"] = tw.cutout_mm
        if tw and tw.faceplate_diameter_mm is not None:
            data["tweeter_recess_diameter"] = tw.faceplate_diameter_mm
        if tw and tw.recess_depth_mm is not None:
            data["tweeter_recess_depth"] = tw.recess_depth_mm
        if tw and tw.screw_count is not None:
            data["tweeter_screw_count"] = tw.screw_count
        if tw and tw.screw_pcd_mm is not None:
            data["tweeter_screw_pcd"] = tw.screw_pcd_mm
        if tw and tw.screw_size is not None:
            data["tweeter_screw_size"] = tw.screw_size
    return SatelliteSpec(**data)


def build_subwoofer_spec(profile: ProjectProfile) -> SubwooferSpec:
    return SubwooferSpec(**{
        k: v for k, v in profile.subwoofer.items()
        if k in SubwooferSpec.model_fields
    })


def build_center_spec(profile: ProjectProfile) -> CenterSpec:
    return CenterSpec(**{
        k: v for k, v in profile.center.items()
        if k in CenterSpec.model_fields
    })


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
