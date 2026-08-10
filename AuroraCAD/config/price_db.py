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

    key: str = ""                       # Canonical key (e.g. "mdf_m2")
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
    PriceSpec(key="mdf_m2", label="MDF Ultra Premium 18mm", unit="m²", price_brl=180.0,
              notes="Custo do MDF 760 kg/m³ (corte e chapa), por metro quadrado."),
    PriceSpec(key="acabamento_cab", label="Acabamento (Seladora & PU Acetinado)", unit="por caixa", price_brl=90.0,
              notes="Seladora, primer PU e pintura PU preto acetinado."),
    PriceSpec(key="borne_cab", label="Borne bananeira duplo", unit="por unidade", price_brl=25.0,
              notes="Borne bananeira (prata/ouro) montado no painel traseiro."),
    PriceSpec(key="parafuso_m4", label="Parafuso M4 (tweeter)", unit="por unidade", price_brl=0.8,
              notes="Parafuso aço zincado 12 mm + porca-garra M4 (tweeter)."),
    PriceSpec(key="parafuso_m6", label="Parafuso M6 (woofer/sub)", unit="por unidade", price_brl=1.2,
              notes="Parafuso aço zincado 20 mm (woofer/subwoofer)."),
    PriceSpec(key="bucha_americana", label="Bucha americana M6", unit="por unidade", price_brl=1.0,
              notes="Bucha americana M6 para alto-falantes."),
    PriceSpec(key="manta_m2", label="Manta poliéster 40 mm", unit="m²", price_brl=35.0,
              notes="Manta acústica de poliéster 40 mm (absorção interna)."),
    PriceSpec(key="fibra_siliconada_kg", label="Fibra de poliéster siliconada", unit="kg", price_brl=45.0,
              notes="Fibra siliconada de preenchimento solto (recomendado ~25 g/L)."),
    PriceSpec(key="cola_pva_l", label="Cola PVA D3 Premium", unit="litro", price_brl=30.0,
              notes="Cola branca PVA D3 para madeira, aplicação contínua."),
    PriceSpec(key="pptc_5a", label="PPTC 5A 72V", unit="por unidade", price_brl=3.5,
              notes="Polifusível rearmável 5A 72V (proteção do woofer/sub)."),
    PriceSpec(key="pptc_2_5a", label="PPTC 2.5A 72V", unit="por unidade", price_brl=3.0,
              notes="Polifusível rearmável 2.5A 72V (proteção do tweeter)."),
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
