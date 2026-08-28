"""Bill of Materials exporter."""

from core.cabinet import Cabinet

PART_ID_MAP: dict[str, dict[str, int]] = {
    "SAT": {
        "Travessa estrutural": 7,
        "Topo": 1,
        "Base": 8,
        "Fundo": 9,
        "Frente externa": 4,
        "Frente interna": 4,
        "Lateral esquerda": 5,
        "Lateral direita": 6,
    },
    "SUB": {
        "Topo": 1,
        "Base": 9,
        "Fundo": 10,
        "Frente externa": 3,
        "Frente interna": 3,
        "Lateral esquerda": 4,
        "Lateral direita": 5,
        "Divisoria": 6,
        "Divisória": 6,
        "Travessa estrutural": 2,
    },
}


def _balloon_id(cabinet: Cabinet, panel_name: str) -> int | None:
    code = cabinet.code
    mapping = PART_ID_MAP.get(code, {})
    if panel_name in mapping:
        return mapping[panel_name]
    for k, bid in mapping.items():
        if panel_name.startswith(k) or panel_name.lower().startswith(k.lower()):
            return bid
    return None


def generate_bom(cabinet: Cabinet) -> list[dict]:
    rows = []
    prefix = cabinet.code
    for i, p in enumerate(cabinet.panels, 1):
        bid = _balloon_id(cabinet, p.name)
        rows.append(
            {
                "code": f"{prefix}-P{i:02d}",
                "balloon_id": bid,
                "name": p.name,
                "qty": p.quantity,
                "width": p.width,
                "height": p.height,
                "thickness": p.thickness,
                "material": cabinet.material.name,
                "notes": p.notes,
            }
        )
    return rows


def format_bom_text(cabinet: Cabinet) -> str:
    rows = generate_bom(cabinet)
    lines = [f"Lista de Peças - {cabinet.name} ({cabinet.code})"]
    lines.append("=" * 85)
    header = f"{'ID':<4} {'Código':<8} {'Peça':<22} {'Qtde':<6} {'Dimensões (mm)':<25} {'Obs':<30}"
    lines.append(header)
    lines.append("-" * 85)
    for r in rows:
        dims = f"{r['width']:.0f} x {r['height']:.0f} x {r['thickness']:.0f}"
        bid = f"({r['balloon_id']})" if r['balloon_id'] else "---"
        lines.append(f"{bid:<4} {r['code']:<8} {r['name']:<22} {r['qty']:<6} {dims:<25} {r['notes']:<30}")
    lines.append("-" * 85)
    lines.append(f"Area total de MDF: {cabinet.total_mdf_area_m2:.2f} m²")
    lines.append(f"Massa estimada do MDF: {cabinet.total_mdf_mass_kg:.1f} kg")
    lines.append(f"Massa total estimada: {cabinet.estimate_weight_kg():.1f} kg")
    return "\n".join(lines)
