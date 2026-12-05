"""Lining & acoustic filling planning — manta de forramento e fibra siliconada.

Função central reutilizada por:
- ``report/dossier.py`` (página 7 do Dossiê Consolidado)
- ``exporters/document_engine.py`` (SAT-007/SUB-007/CEN-007/ATM-007)
- ``aurora.py info`` (CLI — blocos de conferência rápida)

Regras (folga de corte ``m=5 mm`` vs. dimensões internas, padrão do projeto):
- Fundo:        1 pç  → (L_int − m) × (A_int − m)
- Laterais:     2 pçs → (P_int − m) × (A_int − m)
- Topo / Base:  2 pçs → (L_int − m) × (P_int − m)
- Subwoofer dual: cálculo é por **câmara** (L = chamber_w − m).

A manta **NÃO** forra o painel frontal — a observação fica junto de cada tabela.

A **fibra siliconada** é preenchimento solto (~25 g/L de volume útil),
distribuída uniformemente dentro do gabinete. No subwoofer dual, a quantidade
é informada **por câmara**.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

# Folga de corte vs. dimensões internas (mm) — padrão do projeto.
LINING_CUT_MARGIN_MM: float = 5.0

# Material exibido nos documentos quando o spec não define um custom.
DEFAULT_LINING_MATERIAL: str = "Manta de Poliéster 40 mm"

# Painéis que recebem manta (frontal fica de fora).
LINED_FACES: tuple[str, ...] = (
    "Painel de Fundo",
    "Laterais (Esq/Dir)",
    "Topo / Base",
)

# ── Fibra siliconada (preenchimento solto) ──────────────────────────
# Densidade nominal recomendada: 25 g por litro de volume útil.
FIBER_DENSITY_G_PER_L: float = 25.0


def calculate_fiberglass_grams(volume_liters: float) -> int:
    """Massa recomendada de fibra siliconada em gramas.

    Regra simples: ``volume_L × 25 g/L``.  Arredonda para baixo.
    """
    return int(volume_liters * FIBER_DENSITY_G_PER_L)


def fiberglass_note(per_chamber: bool = False) -> str:
    """Nota padrão exibida junto das quantidades de fibra siliconada."""
    base = f"Densidade recomendada: {FIBER_DENSITY_G_PER_L:.0f} g/L de volume útil."
    if per_chamber:
        return base + " No subwoofer dual, a quantidade é por câmara."
    return base


@dataclass(frozen=True)
class LiningPiece:
    """Recorte individual da manta."""

    face: str          # "Painel de Fundo" | "Laterais (Esq/Dir)" | "Topo / Base"
    width_mm: float    # largura do recorte
    height_mm: float   # altura do recorte
    qty: int           # quantidade de peças (1 pç, 2 pçs, etc.)

    @property
    def label(self) -> str:
        return f"{self.width_mm:.0f} × {self.height_mm:.0f} mm"

    @property
    def label_with_qty(self) -> str:
        return f"{self.label} ({self.qty} pç{'s' if self.qty > 1 else ''})"

    @property
    def area_m2(self) -> float:
        return (self.width_mm * self.height_mm * self.qty) / 1_000_000


@dataclass(frozen=True)
class LiningCutPlan:
    """Plano de corte da manta para um gabinete específico."""

    cab_type: str            # "satellite" | "subwoofer" | "center" | "atmos"
    position_name: str       # "Satélite" | "Subwoofer" | etc.
    material: str            # "Manta de Poliéster 40 mm" (ou custom)
    pieces: tuple[LiningPiece, ...]
    margin_mm: float = LINING_CUT_MARGIN_MM
    per_chamber: bool = False  # True para subwoofer dual — peça por câmara

    @property
    def total_area_m2(self) -> float:
        return round(sum(p.area_m2 for p in self.pieces), 3)

    @property
    def total_pieces(self) -> int:
        return sum(p.qty for p in self.pieces)

    def rows(self) -> list[tuple[str, str]]:
        """Linhas prontas para tabela: (face, 'WxH mm (N pçs)')."""
        return [(p.face, p.label_with_qty) for p in self.pieces]


def _clamp_dim(v: float) -> float:
    """Dimensão inválida (<=0) vira 0 — evita valores negativos no cálculo."""
    return max(float(v), 0.0)


def lining_cut_plan(
    cab_type: str,
    int_w: float,
    int_h: float,
    int_d: float,
    position_name: str = "",
    material: str = DEFAULT_LINING_MATERIAL,
    chamber_w: float | None = None,
    per_chamber: bool = False,
    margin_mm: float = LINING_CUT_MARGIN_MM,
) -> LiningCutPlan:
    """Calcula os recortes da manta para um gabinete.

    Para o subwoofer, ``chamber_w`` é a largura por câmara e ``per_chamber=True``
    indica que a lista de peças é por câmara (multiplicar pela quantidade
    de câmaras ao totalizar).
    """
    m = float(margin_mm)
    iw = _clamp_dim(int_w) - m
    ih = _clamp_dim(int_h) - m
    id_ = _clamp_dim(int_d) - m

    if cab_type == "subwoofer" and chamber_w is not None and chamber_w > 0:
        # Subwoofer: usa largura da câmara (não do gabinete todo) nas peças
        # que ficam no plano de cada câmara (Fundo e Topo/Base).
        w_use = _clamp_dim(chamber_w) - m
    else:
        w_use = iw

    pieces: list[LiningPiece] = []

    # Painel de Fundo (1 pç) — width × height
    if w_use > 0 and ih > 0:
        pieces.append(LiningPiece(
            face="Painel de Fundo",
            width_mm=w_use,
            height_mm=ih,
            qty=1,
        ))

    # Laterais (Esq/Dir) (2 pçs) — depth × height
    if id_ > 0 and ih > 0:
        pieces.append(LiningPiece(
            face="Laterais (Esq/Dir)",
            width_mm=id_,
            height_mm=ih,
            qty=2,
        ))

    # Topo / Base (2 pçs) — width × depth
    if w_use > 0 and id_ > 0:
        pieces.append(LiningPiece(
            face="Topo / Base",
            width_mm=w_use,
            height_mm=id_,
            qty=2,
        ))

    return LiningCutPlan(
        cab_type=cab_type,
        position_name=position_name or cab_type.title(),
        material=material,
        pieces=tuple(pieces),
        margin_mm=m,
        per_chamber=bool(per_chamber),
    )


def lining_note(cab_type: str = "") -> str:
    """Nota padrão exibida junto da tabela de recortes."""
    base = (
        f"Folga de corte: {LINING_CUT_MARGIN_MM:.0f} mm vs. dimensões internas. "
        "Não aplicar sobre o painel frontal."
    )
    if cab_type == "subwoofer":
        return base + " Para o subwoofer dual, as peças são por câmara (multiplicar pelo nº de câmaras)."
    return base


def format_lining_table(
    plan: LiningCutPlan,
    *,
    include_total: bool = True,
) -> tuple[list[str], list[list[str]]]:
    """Monta (headers, rows) para tabela em ``Document.table()``.

    Adiciona linha de total (área em m² e total de peças) quando
    ``include_total=True``.
    """
    headers = ["Painel", f"Dimensões de corte (folga {plan.margin_mm:.0f} mm)"]
    rows: list[list[str]] = [[face, label] for face, label in plan.rows()]

    if include_total and plan.pieces:
        total_qty = plan.total_pieces
        if plan.per_chamber:
            total_qty *= 2  # câmaras do subwoofer dual
        rows.append([
            "Total (1 unidade)",
            f"{plan.total_pieces} recortes → {plan.total_area_m2:.2f} m² "
            f"({plan.material})",
        ])

    return headers, rows


def format_lining_plans(
    plans: Iterable[LiningCutPlan],
    *,
    include_total: bool = True,
) -> tuple[list[str], list[list[str]]]:
    """Variante para múltiplos gabinetes (linha por gabinete × painel)."""
    headers = ["Gabinete", "Painel", "Dimensões de corte (folga 5 mm)"]
    rows: list[list[str]] = []
    for plan in plans:
        for face, label in plan.rows():
            rows.append([plan.position_name, face, label])
    if include_total:
        total_area = sum(p.total_area_m2 for p in plans)
        total_pieces = sum(p.total_pieces for p in plans)
        rows.append([
            "TOTAL",
            f"{total_pieces} recortes",
            f"≈ {total_area:.2f} m² de {plans[0].material if plans else DEFAULT_LINING_MATERIAL}",
        ])
    return headers, rows
