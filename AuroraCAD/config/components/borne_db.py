"""Cadastro de bornes (terminais) — componentes de primeira classe.

Um borne é um componente físico montado no painel traseiro: define o diâmetro do
furo passante (usado em vez do ``terminal_hole_diameter`` livre), dimensões de
montagem e um modelo 3D opcional (STEP/STL em ``models/step_elements/``).

Persistência: um JSON por borne em ``config/components/bornes/`` — mesmo padrão de
``acoustic/driver_db.py`` e ``config/price_db.py``.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field

from core.log import get_logger

log = get_logger(__name__)


class BorneSpec(BaseModel):
    """Um borne/terminal de painel traseiro. JSON-serializable."""

    key: str = ""                 # Chave canônica (ex: "borne_banana_duplo")
    manufacturer: str = ""        # Fabricante (ex: "Novak", "Sonic", "genérico")
    model: str = ""               # Modelo / descrição curta
    mount: str = "circular"       # circular | retangular (placa de bornes)
    terminals: int = 2            # Número de pares/terminais
    hole_diameter_mm: float = Field(default=47.0, description="Ø do furo passante no painel (mm)")
    cutout_rect_w_mm: Optional[float] = None   # Para mount=retangular: largura do recorte
    cutout_rect_h_mm: Optional[float] = None   # Para mount=retangular: altura do recorte
    depth_mm: float = Field(default=35.0, description="Profundidade atrás do painel (mm)")
    screw_count: Optional[int] = None
    screw_size: Optional[str] = None           # ex: "M4"
    price_brl: Optional[float] = None          # Preço unitário (referência/orçamento)
    notes: str = ""

    # Modelo 3D (mesmo contrato dos drivers)
    step_model_path: Optional[str] = None      # Arquivo STEP/STL em models/step_elements/
    step_model_offset_mm: Optional[float] = None   # Legacy: offset X (mm)
    step_model_offset_x: Optional[float] = None
    step_model_offset_y: Optional[float] = None
    step_model_offset_z: Optional[float] = None
    step_model_rotation_x: Optional[float] = None
    step_model_rotation_y: Optional[float] = None
    step_model_rotation_z: Optional[float] = None

    # Adjustments for the GENERIC parametric placeholder (independent of the real
    # STEP/STL, which has its own coordinate origin). Same units/conventions as
    # the step_model_* fields above, applied to build_generic_borne_3d instead.
    generic_offset_x: Optional[float] = None
    generic_offset_y: Optional[float] = None
    generic_offset_z: Optional[float] = None
    generic_rotation_x: Optional[float] = None
    generic_rotation_y: Optional[float] = None
    generic_rotation_z: Optional[float] = None

    def borne_key(self) -> str:
        return self.key or self.model.strip() or "borne"

    def display_name(self) -> str:
        return f"{self.manufacturer} {self.model}".strip()


BORNES_DIR = Path(__file__).parent / "bornes"


def load_borne(path: Path) -> BorneSpec:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return BorneSpec(**data)


def load_all_bornes() -> dict[str, BorneSpec]:
    """Carrega todos os bornes de config/components/bornes/."""
    if not BORNES_DIR.exists():
        return {}
    bornes: dict[str, BorneSpec] = {}
    for p in sorted(BORNES_DIR.glob("*.json")):
        try:
            spec = load_borne(p)
            bornes[spec.borne_key()] = spec
        except Exception as e:
            log.warning("Erro ao carregar borne %s: %s", p.name, e)
    return bornes


def get_borne(key: str) -> Optional[BorneSpec]:
    return load_all_bornes().get(key)


def save_borne(spec: BorneSpec, path: Optional[Path] = None) -> Path:
    BORNES_DIR.mkdir(parents=True, exist_ok=True)
    if path is None:
        key = spec.borne_key()
        fname = "".join(c if c.isalnum() or c in "-_." else "_" for c in key) + ".json"
        path = BORNES_DIR / fname
    with open(path, "w", encoding="utf-8") as f:
        json.dump(spec.model_dump(mode="json"), f, indent=2, ensure_ascii=False)
    return path


def delete_borne(key: str) -> bool:
    bornes = load_all_bornes()
    spec = bornes.get(key)
    if spec is None:
        return False
    fname = "".join(c if c.isalnum() or c in "-_." else "_" for c in key) + ".json"
    target = BORNES_DIR / fname
    if not target.exists():
        for p in BORNES_DIR.glob("*.json"):
            try:
                if load_borne(p).borne_key() == key:
                    target = p
                    break
            except Exception:
                pass
    if target.exists():
        target.unlink()
        return True
    return False