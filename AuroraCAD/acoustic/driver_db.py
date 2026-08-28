"""Driver database — loads driver specs from JSON files in drivers/."""

from __future__ import annotations
import json
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field
from core.log import get_logger

log = get_logger(__name__)


class DriverSpec(BaseModel):
    """Thiele-Small parameters for a loudspeaker driver, JSON-serializable."""

    manufacturer: str = ""
    model: str = ""
    diameter: str = ""  # e.g. "6 in", "10 in", "1 in"
    key: str = ""       # Canonical key (e.g. "DC160-8"). Auto-generated if empty.
    driver_type: str = "woofer"  # woofer, subwoofer, tweeter, fullrange

    fs: float       # Free-air resonance (Hz)
    qts: float      # Total Q
    qes: float      # Electrical Q
    qms: float      # Mechanical Q
    vas: float      # Equivalent compliance volume (L)
    sd_cm2: float   # Effective cone area (cm²)
    xmax: float     # Linear excursion (mm, one-way)
    re: float       # DC resistance (ohms)
    le: float       # Voice coil inductance (mH)
    sensitivity: float  # dB @ 2.83V/1m
    power_rms: int  # Rated power (W RMS)

    bl: Optional[float] = None      # Force factor (T·m)
    mms: Optional[float] = None     # Moving mass (g)
    cms: Optional[float] = None     # Suspension compliance (mm/N)
    impedance: Optional[float] = None  # Nominal impedance (ohms)
    coil_diameter_mm: Optional[float] = None
    magnet_diameter_mm: Optional[float] = None  # Motor magnet diameter (for brace window sizing)
    cone_material: str = ""
    surround_material: str = ""
    frame_material: str = ""
    weight_kg: Optional[float] = None
    notes: str = ""

    # Mounting dimensions (used by tweeters, optional for woofers/subwoofers)
    faceplate_diameter_mm: Optional[float] = None  # Recess/outer diameter
    cutout_mm: Optional[float] = None               # Hole cutout diameter
    recess_depth_mm: Optional[float] = None         # Recess depth
    recess_required: bool = True                    # False = mounts without counterbore recess (flush/surface mount)
    screw_count: Optional[int] = None
    screw_pcd_mm: Optional[float] = None
    screw_size: Optional[str] = None
    depth_mm: Optional[float] = None                # Mounting depth behind baffle
    mount_style: str = "recessed"                   # "recessed" (counterbore + screws) or "press_fit" (exact hole, no recess/screws)

    price_brl: Optional[float] = None               # Unit price in BRL (informational / costing)

    # 3D model
    step_model_path: Optional[str] = None           # Path to STEP/STL file in models/step_elements/
    step_model_offset_mm: Optional[float] = None    # Legacy: X offset (mm), positive = inward
    step_model_offset_x: Optional[float] = None     # X offset (mm), positive = inward from front face
    step_model_offset_y: Optional[float] = None     # Y offset (mm), positive = to the right
    step_model_offset_z: Optional[float] = None     # Z offset (mm), positive = upward
    step_model_rotation_x: Optional[float] = None   # Rotation around X axis (degrees)
    step_model_rotation_y: Optional[float] = None   # Rotation around Y axis (degrees)
    step_model_rotation_z: Optional[float] = None   # Rotation around Z axis (degrees)

    # Adjustments for the GENERIC parametric placeholder (independent of the real
    # STEP/STL, which has its own coordinate origin). Same units/conventions as the
    # step_model_* fields above, but applied to build_generic_driver_3d instead.
    generic_offset_x: Optional[float] = None
    generic_offset_y: Optional[float] = None
    generic_offset_z: Optional[float] = None
    generic_rotation_x: Optional[float] = None
    generic_rotation_y: Optional[float] = None
    generic_rotation_z: Optional[float] = None

    def driver_key(self) -> str:
        """Return canonical key. Uses explicit 'key' field if set."""
        if self.key:
            return self.key
        mfr = self.manufacturer.upper().replace(" ", "_")
        mdl = self.model.upper().replace(" ", "_").replace('"', "in")
        return f"{mfr}_{mdl}" if mdl else mfr

    def display_name(self) -> str:
        return f"{self.manufacturer} {self.model}".strip()


DRIVERS_DIR = Path(__file__).parent.parent / "drivers"


def load_spec(path: Path) -> DriverSpec:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return DriverSpec(**data)


def load_all_specs() -> dict[str, DriverSpec]:
    """Load all driver JSON files from drivers/ directory."""
    d = DRIVERS_DIR
    if not d.exists():
        return {}
    specs: dict[str, DriverSpec] = {}
    for p in sorted(d.glob("*.json")):
        try:
            spec = load_spec(p)
            specs[spec.driver_key()] = spec
        except Exception as e:
            log.warning("Erro ao carregar %s: %s", p.name, e)
    return specs


def spec_to_driver_ts(spec: DriverSpec):
    """Convert a DriverSpec to a DriverTS dataclass instance."""
    from acoustic.calculator import DriverTS

    name = spec.display_name()
    # Parse diameter_mm from the diameter string if not set
    diam = spec.diameter.lower().replace("in", "").strip()
    try:
        inches = float(diam.split()[0] if " " in diam else diam)
        diameter_mm = inches * 25.4
    except (ValueError, IndexError):
        diameter_mm = 0.0

    return DriverTS(
        name=name,
        fs=spec.fs,
        qts=spec.qts,
        qes=spec.qes,
        qms=spec.qms,
        vas=spec.vas,
        sd_cm2=spec.sd_cm2,
        xmax=spec.xmax,
        re=spec.re,
        le=spec.le,
        sensitivity=spec.sensitivity,
        power_rms=spec.power_rms,
        diameter_mm=diameter_mm,
    )


def save_spec(spec: DriverSpec, path: Optional[Path] = None) -> Path:
    if path is None:
        key = spec.driver_key()
        fname = "".join(c if c.isalnum() or c in "-_." else "_" for c in key) + ".json"
        path = DRIVERS_DIR / fname
    with open(path, "w", encoding="utf-8") as f:
        json.dump(spec.model_dump(mode="json"), f, indent=2, ensure_ascii=False)
    return path


def delete_spec(key: str) -> bool:
    specs = load_all_specs()
    spec = specs.get(key)
    if spec is None:
        return False
    fname = "".join(c if c.isalnum() or c in "-_." else "_" for c in key) + ".json"
    target = DRIVERS_DIR / fname
    if not target.exists():
        target = _find_file_for_key(key)
    if target and target.exists():
        target.unlink()
        return True
    return False


def _find_file_for_key(key: str) -> Optional[Path]:
    for p in sorted(DRIVERS_DIR.glob("*.json")):
        try:
            spec = load_spec(p)
            if spec.driver_key() == key:
                return p
        except Exception:
            pass
    return None


def build_drivers_dict() -> dict[str, DriverTS]:
    """Build the DRIVERS dict from JSON files in drivers/."""
    from acoustic.calculator import DriverTS

    result: dict[str, DriverTS] = {}
    specs = load_all_specs()
    for key, spec in specs.items():
        result[key] = spec_to_driver_ts(spec)
    return result
