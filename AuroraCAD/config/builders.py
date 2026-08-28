from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from config.profile import ProjectProfile, build_satellite_spec, build_subwoofer_spec, build_center_spec, build_atmos_spec
from config.system_topology import SystemTopology, SpeakerPosition, get_topology
from config.master_spec import SatelliteSpec, SubwooferSpec, AtmosSpec
from models.center import CenterSpec
from acoustic.driver_db import load_all_specs
from acoustic.calculator import DRIVERS


@dataclass
class ResolvedPosition:
    position: SpeakerPosition
    driver_key: str
    cab_type: str
    qty: int
    spec_sat: Optional[SatelliteSpec] = None
    spec_sub: Optional[SubwooferSpec] = None
    spec_center: Optional[CenterSpec] = None
    spec_atmos: Optional[AtmosSpec] = None
    tweeter_key: str = "BOMBER-TW-60-4"


def resolve_topology(profile: ProjectProfile) -> tuple[SystemTopology, list[ResolvedPosition]]:
    topo = get_topology(profile.topology)
    specs = load_all_specs()
    drivers_db = DRIVERS

    resolved = []
    for pos in topo.positions:
        driver_key = profile.drivers.get(pos.name, pos.default_driver)

        spec_sat = None
        spec_sub = None
        spec_center = None
        spec_atmos = None

        if pos.cab_type == "satellite":
            spec_sat = build_satellite_spec(profile)
            if driver_key in drivers_db:
                ds = drivers_db[driver_key]
                spec_sat.woofer_cutout = ds.sd_cm2  # approximate
        elif pos.cab_type == "subwoofer":
            spec_sub = build_subwoofer_spec(profile)
        elif pos.cab_type == "center":
            spec_center = build_center_spec(profile)
        elif pos.cab_type == "atmos":
            spec_atmos = build_atmos_spec(profile)

        resolved.append(ResolvedPosition(
            position=pos,
            driver_key=driver_key,
            cab_type=pos.cab_type,
            qty=pos.qty,
            spec_sat=spec_sat,
            spec_sub=spec_sub,
            spec_center=spec_center,
            spec_atmos=spec_atmos,
            tweeter_key=profile.tweeter_driver,
        ))

    return topo, resolved


@dataclass
class CabinetGenConfig:
    """Typed configuration for cabinet documentation generation.

    Static fields are set at definition time; resolved fields are filled
    by :func:`_resolve_cfg` after lazy imports.
    """
    prefix: str
    codes: dict[str, str]
    scales: dict[str, str]
    volume_attr: str
    cover_title: str
    cover_subtitle: str
    output_dir_name: str
    driver_attr: str
    name_attr: str
    code_attr: str
    has_brace: bool = True

    cab_class: Optional[type] = None
    spec_builder: Optional[Callable[..., Any]] = None
    ortho_fn: Optional[Callable[..., Any]] = None
    section_fn: Optional[Callable[..., Any]] = None
    exploded_fn: Optional[Callable[..., Any]] = None
    front_panel_fn: Optional[Callable[..., Any]] = None
    brace_fn: Optional[Callable[..., Any]] = None
    assembly_fn: Optional[Callable[..., Any]] = None
    cover_fn: Optional[Callable[..., Any]] = None
    dxf_fn: Optional[Callable[..., Any]] = None


def get_driver_label(driver_key: str) -> str:
    drivers_db = DRIVERS
    if driver_key in drivers_db:
        return f"{driver_key} ({drivers_db[driver_key].fs} Hz, {drivers_db[driver_key].qts} Qts)"
    specs = load_all_specs()
    if driver_key in specs:
        s = specs[driver_key]
        return f"{s.manufacturer} {s.model}"
    return driver_key
