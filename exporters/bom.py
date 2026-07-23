"""Bill of Materials exporter."""

from core.cabinet import Cabinet


def generate_bom(cabinet: Cabinet) -> list[dict]:
    rows = []
    for i, p in enumerate(cabinet.panels, 1):
        rows.append(
            {
                "code": f"P{i:02d}",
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
    lines.append("=" * 80)
    lines.append(f"{'Código':<8} {'Peça':<25} {'Qtde':<6} {'Dimensões (mm)':<25} {'Obs':<30}")
    lines.append("-" * 80)
    for r in rows:
        dims = f"{r['width']:.0f} x {r['height']:.0f} x {r['thickness']:.0f}"
        lines.append(f"{r['code']:<8} {r['name']:<25} {r['qty']:<6} {dims:<25} {r['notes']:<30}")
    lines.append("-" * 80)
    lines.append(f"Área total de MDF: {cabinet.total_mdf_area_m2:.2f} m²")
    lines.append(f"Massa estimada do MDF: {cabinet.total_mdf_mass_kg:.1f} kg")
    lines.append(f"Massa total estimada: {cabinet.estimate_weight_kg():.1f} kg")
    return "\n".join(lines)
