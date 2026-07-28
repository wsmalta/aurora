"""Centralized output configuration for PDF and SVG generation.

Font sizes for PDF and SVG are configured independently.
- PDF font settings: see pdf_styles.py (FontSpec definitions)
- SVG font settings: defined below (SVG_FONTS)
- Page size: select between A3 (default) and A4
"""

from dataclasses import dataclass, field
from typing import Literal


PageSize = Literal["A3", "A4"]


@dataclass
class SVGStampConfig:
    label_font_size: float = 5.5
    value_font_size: float = 5.5
    width: float = 130
    height: float = 60
    scale_bar_font_size: float = 5


@dataclass
class SVGTitleConfig:
    font_size: float = 6
    view_label_size: float = 9


@dataclass
class SVGFontConfig:
    # ── Títulos ──────────────────────────────────────────────────────────
    title: SVGTitleConfig = field(default_factory=SVGTitleConfig)
    section_mark: float = 12            # "A", "B" nos cortes
    manual_title: float = 10            # "MANUAL DE MONTAGEM..."
    figure_title: float = 10            # "Figura A — ..." (brace detail)
    figure_subtitle: float = 8          # "Figura B — ..." / notas figura
    gen_title: float = 11               # GEN-xxx headers
    memorial_title: float = 12          # MEM-xxx headers

    # ── Cover ────────────────────────────────────────────────────────────
    cover_title: float = 22
    cover_subtitle: float = 13
    cover_body: float = 11
    cover_volume: float = 14
    cover_subheading: float = 13

    # ── Stamp ────────────────────────────────────────────────────────────
    stamp: SVGStampConfig = field(default_factory=SVGStampConfig)

    # ── Anotações técnicas ────────────────────────────────────────────────
    view_label: float = 9               # "Vista Frontal", "Corte A-A"
    annotation: float = 7               # "Furo passante Ø235", nomes drivers
    leader: float = 7                   # texto de linha de chamada

    # ── Cotas ────────────────────────────────────────────────────────────
    dimension: float = 9                # cotas principais (ortho, front panel)
    dimension_section: float = 8        # cotas em cortes (sections.py)

    # ── Notas e legendas ─────────────────────────────────────────────────
    note: float = 7                     # notas gerais
    note_small: float = 6               # notas pequenas ("8x M5", etc)
    note_bullet: float = 6.5            # bullet items em listas
    note_tiny: float = 5.5              # "LAT", "ESQ", "DIR", "ALT 420mm"

    # ── Manuais de montagem ──────────────────────────────────────────────
    step_title: float = 7               # "1. Pré-montagem..."
    step_detail: float = 6              # descrição do passo
    qc_title: float = 7                 # "CONTROLE DE QUALIDADE"
    qc_item: float = 6                  # itens de qualidade
    qc_item_small: float = 5.5          # itens compactos

    # ── Vista explodida ──────────────────────────────────────────────────
    balloon: float = 8                  # números dos balões
    part_label: float = 8               # "TOPO", "FRENTE DUPLA", "FUNDO"
    driver_label: float = 6             # 'W 6"', 'SUB A 10"'
    legend: float = 9                   # "ORDEM DE MONTAGEM:" e itens

    # ── Cortes ───────────────────────────────────────────────────────────
    section_note: float = 7             # notas em cortes

    # ── Brace/travamento ─────────────────────────────────────────────────
    brace_note: float = 8               # notas da travessa
    brace_label: float = 6              # "T1 (~1/3 H)" etc
    brace_caption: float = 7            # texto itálico final

    # ── Tabelas ──────────────────────────────────────────────────────────
    table_header: float = 8.5

    table_cell: float = 8
    # ── Campos de relatório ──────────────────────────────────────────────
    field_label: float = 7.5
    field_value: float = 7.5
    section_heading: float = 11

    # ── Diagramas elétricos ──────────────────────────────────────────────
    diagram_label: float = 6            # "BORNE", "CROSSOVER"
    diagram_sublabel: float = 5         # "2 vias ~2.5 kHz", cabos

    # ── Acoustic response ────────────────────────────────────────────────
    chart_title: float = 14
    axis_label: float = 10
    legend_text: float = 9
    f3_label: float = 9

    # ── Font family ──────────────────────────────────────────────────────
    family: str = "Courier New, monospace"


@dataclass
class OutputConfig:
    page_size: PageSize = "A3"
    svg_fonts: SVGFontConfig = field(default_factory=SVGFontConfig)

    @property
    def is_a3(self) -> bool:
        return self.page_size == "A3"

    @property
    def is_a4(self) -> bool:
        return self.page_size == "A4"


DEFAULT_CONFIG = OutputConfig()
_SVG_FONTS = DEFAULT_CONFIG.svg_fonts
