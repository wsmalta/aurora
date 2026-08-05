from dataclasses import dataclass, field
from typing import Optional, Literal

PageSize = Literal["A3", "A4"]

PAGE_DIMENSIONS: dict[PageSize, tuple[float, float]] = {
    "A3": (420, 297),
    "A4": (297, 210),
}

COLOR_SCHEMES: dict[str, list[str]] = {
    "Default": [
        "#e74c3c", "#3498db", "#2ecc71", "#f39c12", "#9b59b6",
        "#1abc9c", "#e67e22", "#2c3e50", "#c0392b", "#16a085",
    ],
    "Pastel": [
        "#f9a8a8", "#a8c8f9", "#a8f9c8", "#f9e6a8", "#d4a8f9",
        "#a8f9e6", "#f9c8a8", "#b0b0c0", "#f9a8c8", "#a8f9a8",
    ],
    "Monocromático": [
        "#444444", "#555555", "#666666", "#777777", "#888888",
        "#999999", "#aaaaaa", "#bbbbbb", "#cccccc", "#dddddd",
    ],
    "Alto Contraste": [
        "#ff0000", "#0044ff", "#00cc00", "#ff8800", "#cc00ff",
        "#00cccc", "#ff00aa", "#000000", "#cc3300", "#006644",
    ],
}

FONT_CHOICES = [
    "Courier New, monospace",
    "Arial, sans-serif",
    "Verdana, sans-serif",
    "Helvetica, sans-serif",
    "Georgia, serif",
    "Times New Roman, serif",
]


@dataclass
class CutPlanStyle:
    font_size_title: float = 7
    font_size_label: float = 2.5
    font_size_header: float = 3.5
    font_size_stamp: float = 3.5
    sheet_spacing: float = 16
    margin: float = 14
    colors: list = field(default_factory=lambda: list(COLOR_SCHEMES["Default"]))
    show_labels: bool = True
    page_size: PageSize = "A3"
    fill_opacity: float = 0.15
    stroke_width: float = 0.4
    color_scheme: str = "Default"
    # overrides de posição por text-id: {"title": {"dx": 0, "dy": 0}, ...}
    text_overrides: dict = field(default_factory=dict)

    @property
    def output_width(self) -> float:
        return PAGE_DIMENSIONS[self.page_size][0]

    @property
    def output_height(self) -> float:
        return PAGE_DIMENSIONS[self.page_size][1]

    def set_color_scheme(self, name: str) -> None:
        if name in COLOR_SCHEMES:
            self.colors = list(COLOR_SCHEMES[name])
            self.color_scheme = name


@dataclass
class BaseDrawingStyle:
    page_size: PageSize = "A3"
    margin: float = 14
    font_family: str = "Courier New, monospace"
    show_dimensions: bool = True
    show_centerlines: bool = True
    show_notes: bool = True
    dimension_color: str = "#d00"
    stroke_main: float = 1.0
    stroke_detail: float = 0.5
    stroke_dim: float = 0.3
    view_bg: str = "#fafafa"
    title_color: str = "#1a5276"

    @property
    def output_width(self) -> float:
        return PAGE_DIMENSIONS[self.page_size][0]

    @property
    def output_height(self) -> float:
        return PAGE_DIMENSIONS[self.page_size][1]


@dataclass
class OrthoStyle(BaseDrawingStyle):
    spacing: float = 40
    scale: float = 0.08
    pad: float = 20
    title_y: float = 18
    view_label_y: float = -14
    font_size_title: float = 6.0
    font_size_view_label: float = 9.0
    font_size_info: float = 7.0
    font_size_dim: float = 9.0
    text_overrides: dict = field(default_factory=dict)


@dataclass
class SectionStyle(BaseDrawingStyle):
    spacing: float = 40
    pad: float = 20
    columns: int = 2
    min_width: float = 100
    title_y: float = 18
    view_label_y: float = -14
    font_size_title: float = 6.0
    font_size_view_label: float = 9.0
    font_size_info: float = 7.0
    font_size_dim: float = 9.0
    text_overrides: dict = field(default_factory=dict)


@dataclass
class ExplodedStyle(BaseDrawingStyle):
    pad: float = 15
    balloon_radius: float = 7
    balloon_fill: str = "#f5e6a3"
    title_y: float = 16
    font_size_title: float = 6.0
    font_size_view_label: float = 9.0
    font_size_info: float = 7.0
    font_size_dim: float = 9.0
    text_overrides: dict = field(default_factory=dict)


@dataclass
class TechnicalStyle(BaseDrawingStyle):
    section_bg: str = "#1a5276"
    section_text: str = "white"
    table_header_bg: str = "#1a5276"
    body_text: str = "#333"
    hr_color: str = "#999"
    cover_banner: str = "#1a5276"


@dataclass
class DrawingConfig:
    cut_plan: CutPlanStyle = field(default_factory=CutPlanStyle)
    ortho: OrthoStyle = field(default_factory=OrthoStyle)
    section: SectionStyle = field(default_factory=SectionStyle)
    exploded: ExplodedStyle = field(default_factory=ExplodedStyle)
    technical: TechnicalStyle = field(default_factory=TechnicalStyle)
