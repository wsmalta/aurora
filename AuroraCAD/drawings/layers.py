"""DXF layer definitions following NBR 10068 / NBR 8403 standards.

NBR 8403 line weights (for A3, full-scale):
  0.18 mm — hatching, center lines
  0.25 mm — dimensions, hidden lines
  0.35 mm — hidden lines (thick)
  0.50 mm — section planes
  0.70 mm — visible outlines
  1.00 mm — very thick (cutting planes, borders)
"""

from dataclasses import dataclass


@dataclass
class LayerDef:
    name: str
    color: int  # ACI color index
    linetype: str  # e.g. 'CONTINUOUS', 'DASHED', 'CENTER', 'PHANTOM'
    lineweight_mm: float
    plot: bool = True
    description: str = ""


# Standard linetypes (AutoCAD names)
LT_CONTINUOUS = "CONTINUOUS"
LT_DASHED = "DASHED"
LT_CENTER = "CENTER"
LT_PHANTOM = "PHANTOM"
LT_DASHDOT = "DASHDOT"
LT_BORDER = "BORDER"

# ACI color constants
RED = 1
YELLOW = 2
GREEN = 3
CYAN = 4
BLUE = 5
MAGENTA = 6
WHITE = 7
GRAY = 8
BROWN = 34


# ── Layer registry ──────────────────────────────────────────────────────────
LAYERS: dict[str, LayerDef] = {
    "0": LayerDef("0", WHITE, LT_CONTINUOUS, 0.25, plot=False, description="Default"),
    "CONTORNO": LayerDef("CONTORNO", WHITE, LT_CONTINUOUS, 0.70, description="Visible outlines"),
    "CONTORNO_FINO": LayerDef(
        "CONTORNO_FINO", WHITE, LT_CONTINUOUS, 0.25, description="Fine outlines"
    ),
    "HIDDEN": LayerDef("HIDDEN", YELLOW, LT_DASHED, 0.35, description="Hidden / edges not visible"),
    "CENTER": LayerDef("CENTER", RED, LT_CENTER, 0.18, description="Center lines"),
    "DIM": LayerDef(
        "DIM", GREEN, LT_CONTINUOUS, 0.25, description="Dimensions and extension lines"
    ),
    "HATCH": LayerDef("HATCH", CYAN, LT_CONTINUOUS, 0.18, description="Section hatching"),
    "TEXT": LayerDef("TEXT", WHITE, LT_CONTINUOUS, 0.25, description="Text, notes, labels"),
    "TITLE": LayerDef("TITLE", WHITE, LT_CONTINUOUS, 0.50, description="Title block text"),
    "CORTE": LayerDef("CORTE", MAGENTA, LT_PHANTOM, 0.50, description="Cutting plane lines"),
    "BORDER": LayerDef("BORDER", WHITE, LT_CONTINUOUS, 0.70, description="Sheet border"),
    "THICK": LayerDef("THICK", WHITE, LT_CONTINUOUS, 1.00, description="Very thick outlines"),
    "CUTOUT": LayerDef("CUTOUT", BLUE, LT_CONTINUOUS, 0.50, description="Cutouts for drivers"),
    "LEADER": LayerDef("LEADER", GREEN, LT_CONTINUOUS, 0.18, description="Leader lines"),
    "SYMBOL": LayerDef("SYMBOL", BROWN, LT_CONTINUOUS, 0.35, description="Symbols and marks"),
    "HIDDEN_FINE": LayerDef(
        "HIDDEN_FINE", YELLOW, LT_DASHED, 0.18, description="Fine hidden lines"
    ),
}


def setup_layers(doc) -> None:
    """Apply layer definitions to an ezdxf Drawing object."""
    for name, ldef in LAYERS.items():
        if name in doc.layers:
            l = doc.layers.get(name)
        else:
            l = doc.layers.add(name=ldef.name)
        l.color = ldef.color
        l.linetype = ldef.linetype
        l.lineweight = int(ldef.lineweight_mm * 100)  # mm → centmm for ezdxf
        l.plot = ldef.plot
        if hasattr(l, "description"):
            l.description = ldef.description


def layer(name: str) -> LayerDef:
    return LAYERS[name]
