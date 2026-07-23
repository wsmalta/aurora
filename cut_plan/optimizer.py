"""Cut plan optimizer — nests cabinet panels onto standard MDF sheets.

Uses rectpack with MaxRects BSSF algorithm. Produces:
  - Optimised nesting layout
  - Material utilisation report
  - DXF cutting plan (one file per sheet)
"""

from dataclasses import dataclass, field
import rectpack

from core.panel import Panel
from core.cabinet import Cabinet
from config.master_spec import MDF_NOMINAL

STOCK_SHEETS: list[tuple[float, float]] = [
    (2750, 1830),
    (2200, 1600),
    (1850, 1250),
    (1600, 600),
    (1200, 600),
]

KERF = 3


@dataclass
class CutPanel:
    name: str
    width: float
    height: float
    quantity: int = 1
    rid: int = 0

    @property
    def area_m2(self) -> float:
        return self.width * self.height / 1_000_000


@dataclass
class PlacedRect:
    name: str
    x: float
    y: float
    width: float
    height: float
    rotated: bool = False

    @property
    def area_m2(self) -> float:
        return self.width * self.height / 1_000_000


@dataclass
class CutSheet:
    sheet_index: int
    sheet_width: float
    sheet_height: float
    panels: list[PlacedRect] = field(default_factory=list)

    @property
    def used_area_m2(self) -> float:
        return sum(p.area_m2 for p in self.panels)

    @property
    def total_area_m2(self) -> float:
        return self.sheet_width * self.sheet_height / 1_000_000

    @property
    def utilization(self) -> float:
        return self.used_area_m2 / self.total_area_m2 if self.total_area_m2 > 0 else 0.0

    @property
    def part_count(self) -> int:
        return len(self.panels)


@dataclass
class CutPlan:
    cabinet_name: str
    sheets: list[CutSheet] = field(default_factory=list)
    stock_width: float = 2750
    stock_height: float = 1830
    total_parts: int = 0
    total_area_used_m2: float = 0.0
    total_area_stock_m2: float = 0.0

    @property
    def sheet_count(self) -> int:
        return len(self.sheets)

    @property
    def utilization(self) -> float:
        if self.total_area_stock_m2 == 0:
            return 0.0
        return self.total_area_used_m2 / self.total_area_stock_m2

    @property
    def waste_m2(self) -> float:
        return self.total_area_stock_m2 - self.total_area_used_m2

    @property
    def waste_percent(self) -> float:
        return (1.0 - self.utilization) * 100.0


def _build_cut_panels(cabinets: list[Cabinet]) -> list[CutPanel]:
    panels: list[CutPanel] = []
    code_counts = {}
    for cab in cabinets:
        code_counts[cab.code] = code_counts.get(cab.code, 0) + 1

    code_indices = {}
    for cab in cabinets:
        if code_counts[cab.code] > 1:
            idx = code_indices.get(cab.code, 0) + 1
            code_indices[cab.code] = idx
            prefix = f"{cab.code}{idx}"
        else:
            prefix = cab.code

        for p in cab.panels:
            w, h = p.width, p.height
            if w < h:
                w, h = h, w
            for _ in range(p.quantity):
                panels.append(
                    CutPanel(
                        name=f"{prefix}/{p.name}",
                        width=w + KERF,
                        height=h + KERF,
                    )
                )
    return panels


def _try_sheet(panels: list[CutPanel], sw: float, sh: float) -> CutPlan | None:
    packer = rectpack.newPacker(rotation=True)
    packer.add_bin(int(sw), int(sh))
    for i, p in enumerate(panels):
        packer.add_rect(int(p.width), int(p.height), rid=i)
    packer.pack()

    packer2 = rectpack.newPacker(rotation=True)
    packer2.add_bin(int(sh), int(sw))
    for i, p in enumerate(panels):
        packer2.add_rect(int(p.width), int(p.height), rid=i)
    packer2.pack()

    chosen = packer if len(list(packer)) <= len(list(packer2)) else packer2

    bins = list(chosen)
    if not bins:
        return None

    total_unplaced = sum(1 for b in bins for _ in b)

    if total_unplaced < len(panels):
        return None

    plan = CutPlan(
        cabinet_name=" + ".join(set(p.name.split("/")[0] for p in panels)),
        stock_width=sw,
        stock_height=sh,
        total_parts=len(panels),
        total_area_used_m2=sum((p.width - KERF) * (p.height - KERF) / 1_000_000 for p in panels),
        total_area_stock_m2=len(bins) * sw * sh / 1_000_000,
    )

    for sheet_idx, abin in enumerate(bins):
        sheet = CutSheet(
            sheet_index=sheet_idx,
            sheet_width=abin.width,
            sheet_height=abin.height,
        )
        for rect in abin:
            orig = panels[rect.rid]
            placed = PlacedRect(
                name=orig.name,
                x=rect.x,
                y=rect.y,
                width=rect.width - KERF,
                height=rect.height - KERF,
                rotated=(rect.width != orig.width) or (rect.height != orig.height),
            )
            sheet.panels.append(placed)
        plan.sheets.append(sheet)

    return plan


def optimize(
    cabinets: Cabinet | list[Cabinet], sheet_width: float = 0, sheet_height: float = 0
) -> CutPlan:
    """Nest panels onto MDF sheets. Auto-selects best sheet size if not given."""
    if not isinstance(cabinets, list):
        cabinets = [cabinets]

    panels = _build_cut_panels(cabinets)
    total_net = sum((p.width - KERF) * (p.height - KERF) for p in panels)

    if sheet_width and sheet_height:
        candidates = [(sheet_width, sheet_height)]
    else:
        candidates = sorted(STOCK_SHEETS, key=lambda s: s[0] * s[1])

    plans: list[CutPlan] = []
    for sw, sh in candidates:
        if sw * sh < total_net:
            continue
        p = _try_sheet(panels, sw, sh)
        if p is not None:
            plans.append(p)

    if not plans:
        w = max(p.width for p in panels) + 20
        h = sum(p.height for p in panels) + len(panels) * KERF + 20
        if h > 3000:
            h = 1830
            w = max(w, 2750)
        fallback = _try_sheet(panels, w, h)
        if fallback:
            plans.append(fallback)

    if not plans:
        fallback = _try_sheet(panels, 2750, 1830)
        if fallback:
            plans.append(fallback)

    best = min(plans, key=lambda p: p.total_area_stock_m2)
    return best


def plan_to_dxf(plan: CutPlan, filepath: str, title: str = "") -> None:
    """Export a CutPlan to DXF."""
    from drawings.engine import DrawingContext

    with DrawingContext() as ctx:
        ctx.title_block.title = title or f"PLANTA DE CORTE — {plan.cabinet_name}"
        ctx.title_block.drawing_number = "CORTE-001"
        ctx.title_block.scale = "1:10"
        ctx.title_block.material = "MDF 18 mm"

        y_offset = 60
        margin = 20

        for sheet in plan.sheets:
            sw, sh = sheet.sheet_width, sheet.sheet_height
            scale = min((380 - margin) / sw, (180 - margin) / sh, 1.0)
            display_w = sw * scale
            display_h = sh * scale
            ox = 20
            oy = y_offset

            ctx.rect(ox, oy, display_w, display_h, lay="THICK")
            ctx.text(
                f"Chapa {sheet.sheet_index + 1}: {sw:.0f}x{sh:.0f} mm"
                f"  |  {sheet.part_count} pecas  |  {sheet.utilization:.1%}",
                ox + display_w / 2,
                oy + display_h + 4,
                height=2.5,
                lay="TEXT",
            )

            for p in sheet.panels:
                px = ox + p.x * scale
                py = oy + p.y * scale
                pw = p.width * scale
                ph = p.height * scale

                ctx.rect(px, py, pw, ph, lay="CONTORNO")

                label = p.name
                for abbr, full in [
                    ("Frente", "Frt"),
                    ("Lateral", "Lat"),
                    ("Travessa", "Trav"),
                    ("Divisoria", "Div"),
                    ("Fundo", "Fnd"),
                    ("Topo", "Top"),
                    ("Base", "Bs"),
                    ("estrutural", "Estr"),
                    ("externa", "Ext"),
                    ("interna", "Int"),
                ]:
                    label = label.replace(full, abbr)
                label = label[:15]
                if pw > 15 and ph > 5:
                    ctx.text(label, px + pw / 2, py + ph / 2, height=1.8, lay="TEXT")

            y_offset += display_h + 20

        ctx.save_dxf(filepath)


def report(plan: CutPlan) -> str:
    lines = [
        f"  PLANTA DE CORTE — {plan.cabinet_name}",
        f"  {'=' * 50}",
        f"  Painéis totais:  {plan.total_parts}",
        f"  Chapas ({plan.stock_width:.0f}x{plan.stock_height:.0f} mm): {plan.sheet_count}",
        f"  Área útil:       {plan.total_area_used_m2:.2f} m²",
        f"  Área total:      {plan.total_area_stock_m2:.2f} m²",
        f"  Aproveitamento:  {plan.utilization:.1%}",
        f"  Perda:           {plan.waste_m2:.2f} m² ({plan.waste_percent:.1f}%)",
    ]
    for sheet in plan.sheets:
        lines.extend(
            [
                f"",
                f"  Chapa {sheet.sheet_index + 1}: {sheet.sheet_width:.0f}x{sheet.sheet_height:.0f} mm"
                f"  — {sheet.part_count} peças  —  {sheet.utilization:.1%}",
            ]
        )
        for p in sheet.panels:
            rot = " (R)" if p.rotated else ""
            lines.append(
                f"    {p.name:28s} {p.width:6.0f}x{p.height:<6.0f} mm  @ ({p.x:.0f},{p.y:.0f}){rot}"
            )
    lines.append("")
    return "\n".join(lines)
