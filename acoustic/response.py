"""Frequency response export — CSV and SVG curve generation."""

import os, math
from acoustic.calculator import sealed_box, frequency_response, DriverTS


def export_csv(
    driver: DriverTS,
    vb_liters: float,
    filepath: str,
    f_start: float = 10,
    f_end: float = 500,
    points: int = 300,
) -> None:
    """Export frequency response as CSV (Hz, dB)."""
    r = sealed_box(driver, vb_liters)
    curve = frequency_response(r, f_start, f_end, points)
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write("Freq_Hz,SPL_dB\n")
        for freq, db in curve:
            f.write(f"{freq},{db}\n")


def export_svg(
    driver: DriverTS,
    vb_liters: float,
    filepath: str,
    f_start: float = 10,
    f_end: float = 500,
    points: int = 300,
    width: int = 600,
    height: int = 300,
) -> None:
    """Export frequency response as SVG chart."""
    r = sealed_box(driver, vb_liters)
    curve = frequency_response(r, f_start, f_end, points)

    margin = {"t": 20, "r": 20, "b": 40, "l": 50}
    pw = width - margin["l"] - margin["r"]
    ph = height - margin["t"] - margin["b"]

    db_min = min(db for _, db in curve)
    db_max = max(db for _, db in curve)
    db_range = max(db_max - db_min, 20)

    def x_pos(f):
        return margin["l"] + pw * math.log(f / f_start) / math.log(f_end / f_start)

    def y_pos(db):
        return margin["t"] + ph * (1 - (db - db_min) / db_range)

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}"'
        f' width="{width}" height="{height}">',
        f'<rect width="{width}" height="{height}" fill="white"/>',
        f'<text x="{width/2}" y="14" text-anchor="middle" font-size="12"'
        f' font-family="sans-serif" font-weight="bold">'
        f"{driver.name} — Resposta em caixa selada ({vb_liters:.1f} L)</text>",
    ]

    for db_label in range(int(db_min / 10) * 10, int(db_max / 10) * 10 + 10, 10):
        y = y_pos(db_label)
        if margin["t"] <= y <= height - margin["b"]:
            lines.append(
                f'<line x1="{margin["l"]}" y1="{y}" x2="{width - margin["r"]}" y2="{y}"'
                f' stroke="#ddd" stroke-width="0.5"/>'
            )
            lines.append(
                f'<text x="{margin["l"] - 4}" y="{y + 3}" text-anchor="end" font-size="9"'
                f' fill="#666">{db_label}</text>'
            )

    dec = [20, 50, 100, 200]
    for f_label in dec:
        if f_start <= f_label <= f_end:
            x = x_pos(f_label)
            lines.append(
                f'<line x1="{x}" y1="{margin["t"]}" x2="{x}"'
                f' y2="{height - margin["b"]}" stroke="#ddd" stroke-width="0.5"/>'
            )
            lines.append(
                f'<text x="{x}" y="{height - 4}" text-anchor="middle" font-size="9"'
                f' fill="#666">{f_label}</text>'
            )

    path = []
    for i, (f, db) in enumerate(curve):
        x, y = x_pos(f), y_pos(db)
        path.append(f"{'M' if i == 0 else 'L'}{x:.1f},{y:.1f}")
    lines.append(f'<path d="{" ".join(path)}" fill="none" stroke="#d00" stroke-width="1.5"/>')

    # -3 dB reference line
    f3_y = y_pos(r.f3)
    lines.append(
        f'<line x1="{margin["l"]}" y1="{f3_y}" x2="{width - margin["r"]}" y2="{f3_y}"'
        f' stroke="#090" stroke-width="0.5" stroke-dasharray="4,3"/>'
    )
    x_f3 = x_pos(r.f3)
    lines.append(
        f'<text x="{x_f3}" y="{f3_y - 3}" text-anchor="middle" font-size="8" fill="#090">'
        f"F3={r.f3:.0f} Hz</text>"
    )

    lines.append(
        f'<text x="{margin["l"]}" y="{height - margin["b"] + 16}" font-size="8" fill="#666">'
        f"Fc={r.fc:.0f} Hz  Qtc={r.qtc:.2f}  F3={r.f3:.0f} Hz</text>"
    )
    lines.append("</svg>")

    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
