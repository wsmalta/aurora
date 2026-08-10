"""Price database — item prices (MDF, hardware, finish, etc.) stored as JSON files.

Persists one JSON file per price item, mirroring the driver database layout
(acoustic/driver_db.py). Prices are used for costing estimates in the
consolidated dossier (report/dossier.py).
"""

from __future__ import annotations
import json
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field

from core.log import get_logger

log = get_logger(__name__)


class PriceSpec(BaseModel):
    """A single project cost item (unit price in BRL). JSON-serializable."""

    key: str = ""                       # Canonical key (e.g. "mdf_per_m2")
    label: str = ""                     # Human-readable label
    unit: str = ""                      # Unit description (e.g. "m²", "por caixa", "por unidade")
    price_brl: float = 0.0              # Unit price in BRL
    notes: str = ""

    def item_key(self) -> str:
        """Return canonical key. Uses explicit 'key' field if set."""
        if self.key:
            return self.key
        return self.label.lower().strip().replace(" ", "_")


PRICES_DIR = Path(__file__).parent / "prices"


def load_price(path: Path) -> PriceSpec:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return PriceSpec(**data)


def load_all_prices() -> dict[str, PriceSpec]:
    """Load all price JSON files from the prices/ directory."""
    if not PRICES_DIR.exists():
        return {}
    prices: dict[str, PriceSpec] = {}
    for p in sorted(PRICES_DIR.glob("*.json")):
        try:
            item = load_price(p)
            prices[item.item_key()] = item
        except Exception as e:
            log.warning("Erro ao carregar %s: %s", p.name, e)
    return prices


def save_price(item: PriceSpec, path: Optional[Path] = None) -> Path:
    PRICES_DIR.mkdir(parents=True, exist_ok=True)
    if path is None:
        key = item.item_key()
        fname = "".join(c if c.isalnum() or c in "-_." else "_" for c in key) + ".json"
        path = PRICES_DIR / fname
    with open(path, "w", encoding="utf-8") as f:
        json.dump(item.model_dump(mode="json"), f, indent=2, ensure_ascii=False)
    return path


def delete_price(key: str) -> bool:
    items = load_all_prices()
    item = items.get(key)
    if item is None:
        return False
    fname = "".join(c if c.isalnum() or c in "-_." else "_" for c in key) + ".json"
    target = PRICES_DIR / fname
    if target.exists():
        target.unlink()
        return True
    return False


DEFAULT_PRICES: list[PriceSpec] = [
    PriceSpec(key="mdf_per_m2", label="MDF Ultra Premium 18mm", unit="m²", price_brl=180.0,
              notes="Custo do MDF 760 kg/m³ (corte e chapa), por metro quadrado."),
    PriceSpec(key="hardware_per_cab", label="Ferragens & Acessórios", unit="por caixa", price_brl=80.0,
              notes="Bornes, parafusos/porcas-garra, manta acústica, cola PVA."),
    PriceSpec(key="finish_per_cab", label="Acabamento (Seladora & PU Acetinado)", unit="por caixa", price_brl=90.0,
              notes="Seladora, primer PU e pintura PU preto acetinado."),
]


def ensure_default_prices() -> None:
    """Write default price files if the prices/ directory is empty or missing."""
    if PRICES_DIR.exists() and any(PRICES_DIR.glob("*.json")):
        return
    for item in DEFAULT_PRICES:
        save_price(item)


def get_price(key: str, default: float = 0.0) -> float:
    """Lookup a unit price by key; returns default if missing/zero."""
    items = load_all_prices()
    item = items.get(key)
    if item is None:
        return default
    return item.price_brl if item.price_brl > 0 else default
