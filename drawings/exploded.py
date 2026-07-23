"""Exploded view generators — professional assembly diagrams."""

from dataclasses import dataclass, field
from drawings.orthographic import DrawingElement


@dataclass
class ExplodedView:
    name: str
    width: float
    height: float
    elements: list[DrawingElement] = field(default_factory=list)

    def rect(self, x, y, w, h, **kw):
        self.elements.append(
            DrawingElement("rect", {"x": x, "y": y, "width": w, "height": h, **kw})
        )

    def text(self, x, y, text, **kw):
        self.elements.append(DrawingElement("text", {"x": x, "y": y, "text": text, **kw}))

    def line(self, x1, y1, x2, y2, **kw):
        self.elements.append(DrawingElement("line", {"x1": x1, "y1": y1, "x2": x2, "y2": y2, **kw}))

    def circle(self, cx, cy, r, **kw):
        self.elements.append(DrawingElement("circle", {"cx": cx, "cy": cy, "r": r, **kw}))


def generate_satellite_exploded() -> ExplodedView:
    from config.master_spec import SatelliteSpec

    s = SatelliteSpec()

    ev = ExplodedView("Vista Explodida — Satélite", 480, 900)
    cx = 240

    # Topo
    y = 20
    ev.rect(
        cx - s.internal_width / 2,
        y,
        s.internal_width,
        18,
        fill="#e8dcc8",
        stroke="#000",
        stroke_width=0.5,
    )
    ev.text(cx, y + 25, "TOPO", font_size=8, text_anchor="middle", font_weight="bold")

    # Woofer
    y = 60
    ev.circle(cx, y + 25, 40, fill="#fff", stroke="#000", stroke_width=0.5)
    ev.circle(cx, y + 25, 15, fill="none", stroke="#000", stroke_width=0.3)
    ev.text(cx, y + 70, 'WOOFER 6.5"', font_size=8, text_anchor="middle")

    # Tweeter
    y = 145
    ev.circle(cx, y + 12, 18, fill="#fff", stroke="#000", stroke_width=0.5)
    ev.circle(cx, y + 12, 8, fill="none", stroke="#000", stroke_width=0.3)
    ev.text(cx, y + 38, 'TWEETER 1"', font_size=8, text_anchor="middle")

    # Frente dupla
    y = 200
    ev.rect(cx - s.width / 2, y, s.width, 36, fill="#d8c8a8", stroke="#000", stroke_width=0.5)
    ev.text(cx, y + 48, "FRENTE DUPLA (36 mm)", font_size=7, text_anchor="middle")

    # Laterais
    ly = 260
    ev.rect(30, ly, 80, s.height, fill="#e0d0b0", stroke="#000", stroke_width=0.5)
    ev.text(70, ly + s.height / 2, "LAT E", font_size=7, text_anchor="middle")
    ev.rect(cx * 2 - 110, ly, 80, s.height, fill="#e0d0b0", stroke="#000", stroke_width=0.5)
    ev.text(cx * 2 - 70, ly + s.height / 2, "LAT D", font_size=7, text_anchor="middle")

    # Travessa
    ev.rect(
        140, ly + 40, s.brace_width, s.brace_height, fill="#c8b898", stroke="#000", stroke_width=0.5
    )
    ev.text(222, ly + 40 + s.brace_height / 2, "TRAVESSA", font_size=7, text_anchor="middle")

    # Base
    y_base = ly + s.height + 10
    ev.rect(
        cx - s.internal_width / 2,
        y_base,
        s.internal_width,
        18,
        fill="#e8dcc8",
        stroke="#000",
        stroke_width=0.5,
    )
    ev.text(cx, y_base + 28, "BASE", font_size=8, text_anchor="middle", font_weight="bold")

    # Fundo
    ev.rect(
        cx - s.internal_width / 2,
        y_base + 35,
        s.internal_width,
        18,
        fill="#ddd0b8",
        stroke="#000",
        stroke_width=0.5,
    )
    ev.text(cx, y_base + 63, "FUNDO", font_size=8, text_anchor="middle", font_weight="bold")

    # Setas de montagem
    ev.line(
        cx, y_base + 53, cx, y_base + 18, stroke="#999", stroke_width=0.3, stroke_dasharray="4,2"
    )
    ev.line(cx, y + 36, cx, y - 2, stroke="#999", stroke_width=0.3, stroke_dasharray="4,2")

    # Legenda (abaixo da base, com header no topo)
    legend_y = y_base + 100
    ev.text(10, legend_y, "ORDEM DE MONTAGEM:", font_size=7, font_weight="bold")
    for i, step in enumerate(
        [
            "1. Base + laterais + divisoria",
            "2. Topo",
            "3. Fundo",
            "4. Travessa pela abertura frontal",
            "5. Frente dupla (pre-usinada)",
            "6. Acabamento",
            "7. Borne + crossover + manta",
            "8. Woofer + tweeter",
        ]
    ):
        ev.text(10, legend_y + 12 + i * 9, step, font_size=7, fill="#555")

    return ev


def generate_subwoofer_exploded() -> ExplodedView:
    from config.master_spec import SubwooferSpec

    s = SubwooferSpec()

    ev = ExplodedView("Vista Explodida — Subwoofer", 700, 880)
    cx = 350

    # Topo
    y = 20
    ev.rect(
        cx - s.internal_width / 2,
        y,
        s.internal_width,
        18,
        fill="#e8dcc8",
        stroke="#000",
        stroke_width=0.5,
    )
    ev.text(cx, y + 28, "TOPO", font_size=8, text_anchor="middle", font_weight="bold")

    # Travessas
    y_br = 60
    ev.rect(
        cx - s.chamber_width - 50,
        y_br,
        s.brace_actual_width,
        s.brace_height,
        fill="#c8b898",
        stroke="#000",
        stroke_width=0.5,
    )
    ev.text(
        cx - s.chamber_width / 2,
        y_br + s.brace_height + 10,
        "TRAVESSAS",
        font_size=7,
        text_anchor="middle",
    )
    ev.rect(
        cx + 50 - s.brace_actual_width,
        y_br,
        s.brace_actual_width,
        s.brace_height,
        fill="#c8b898",
        stroke="#000",
        stroke_width=0.5,
    )
    ev.rect(
        cx - s.chamber_width - 50,
        y_br + 80,
        s.brace_actual_width,
        s.brace_height,
        fill="#c8b898",
        stroke="#000",
        stroke_width=0.5,
    )
    ev.rect(
        cx + 50 - s.brace_actual_width,
        y_br + 80,
        s.brace_actual_width,
        s.brace_height,
        fill="#c8b898",
        stroke="#000",
        stroke_width=0.5,
    )
    ev.text(
        cx - s.chamber_width / 2,
        y_br + s.brace_height + 80 + 10,
        "(4 pecas)",
        font_size=7,
        text_anchor="middle",
    )

    # Frente dupla
    y_fr = 230
    ev.rect(cx - s.width / 2, y_fr, s.width, 36, fill="#d8c8a8", stroke="#000", stroke_width=0.5)
    ev.circle(cx - s.chamber_width / 2, y_fr + 18, 30, fill="#fff", stroke="#000", stroke_width=0.4)
    ev.circle(cx + s.chamber_width / 2, y_fr + 18, 30, fill="#fff", stroke="#000", stroke_width=0.4)
    ev.text(cx, y_fr + 48, "FRENTE DUPLA (36 mm)", font_size=7, text_anchor="middle")

    # Laterais
    y_lat = 290
    ev.rect(20, y_lat, 80, s.height, fill="#e0d0b0", stroke="#000", stroke_width=0.5)
    ev.text(60, y_lat + s.height / 2 - 60, "LATERAL", font_size=7, text_anchor="middle")
    ev.text(60, y_lat + s.height / 2 - 50, "ESQUERDA", font_size=7, text_anchor="middle")
    ev.rect(600, y_lat, 80, s.height, fill="#e0d0b0", stroke="#000", stroke_width=0.5)
    ev.text(640, y_lat + s.height / 2 - 60, "LATERAL", font_size=7, text_anchor="middle")
    ev.text(640, y_lat + s.height / 2 - 50, "DIREITA", font_size=7, text_anchor="middle")

    # Divisória
    dv_x = cx - 18
    ev.rect(dv_x, y_lat, 36, s.height, fill="#c0b090", stroke="#000", stroke_width=0.5)
    ev.text(cx, y_lat + s.height / 2, "DIVISORIA", font_size=7, text_anchor="middle")
    ev.text(cx, y_lat + s.height / 2 + 10, "36 mm", font_size=7, text_anchor="middle")

    # Subwoofers
    ev.circle(
        cx - s.chamber_width / 2,
        y_lat + s.driver_center_y,
        50,
        fill="#fff",
        stroke="#000",
        stroke_width=0.5,
    )
    ev.text(
        cx - s.chamber_width / 2,
        y_lat + s.driver_center_y,
        "SUB A",
        font_size=8,
        text_anchor="middle",
    )
    ev.circle(
        cx + s.chamber_width / 2,
        y_lat + s.driver_center_y,
        50,
        fill="#fff",
        stroke="#000",
        stroke_width=0.5,
    )
    ev.text(
        cx + s.chamber_width / 2,
        y_lat + s.driver_center_y,
        "SUB B",
        font_size=8,
        text_anchor="middle",
    )

    # Base
    y_base = y_lat + s.height + 10
    ev.rect(
        cx - s.internal_width / 2,
        y_base,
        s.internal_width,
        18,
        fill="#e8dcc8",
        stroke="#000",
        stroke_width=0.5,
    )
    ev.text(cx, y_base + 28, "BASE", font_size=8, text_anchor="middle", font_weight="bold")

    # Fundo
    ev.rect(
        cx - s.internal_width / 2,
        y_base + 35,
        s.internal_width,
        18,
        fill="#ddd0b8",
        stroke="#000",
        stroke_width=0.5,
    )
    ev.text(cx, y_base + 63, "FUNDO", font_size=8, text_anchor="middle", font_weight="bold")

    # Legenda (abaixo da base, com header no topo)
    legend_y = y_base + 100
    ev.text(20, legend_y, "ORDEM DE MONTAGEM:", font_size=7, font_weight="bold")
    for i, step in enumerate(
        [
            "1. Base + laterais + divisoria",
            "2. Topo",
            "3. Fundo",
            "4. Travessas (4x) pela abertura frontal",
            "5. Frente dupla (pre-usinada)",
            "6. Acabamento (lixar, selar, pintar)",
            "7. Bornes + cabos + manta",
            "8. Subwoofers (Sub A e Sub B)",
        ]
    ):
        ev.text(20, legend_y + 12 + i * 9, step, font_size=7, fill="#555")

    return ev
