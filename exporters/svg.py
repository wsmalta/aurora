"""SVG exporter — generates professional SVG technical drawings."""

import os
import math
import re
from drawings.orthographic import OrthoView, DrawingElement as OrthoElement
from drawings.sections import SectionView, DrawingElement as SectionElement
from drawings.exploded import ExplodedView


def _arrow_defs() -> str:
    return (
        "<defs>\n"
        '  <marker id="arrow" viewBox="0 0 10 10" refX="10" refY="5"\n'
        '    markerWidth="6" markerHeight="6" orient="auto-start-reverse">\n'
        '    <path d="M 0 0 L 10 5 L 0 10 z" fill="#d00"/>\n'
        "  </marker>\n"
        '  <marker id="dot" viewBox="0 0 10 10" refX="5" refY="5"\n'
        '    markerWidth="4" markerHeight="4">\n'
        '    <circle cx="5" cy="5" r="4" fill="#d00"/>\n'
        "  </marker>\n"
        '  <pattern id="mdf-hatch" width="6" height="6" patternUnits="userSpaceOnUse">\n'
        '    <path d="M-1,1 l2,-2 M0,6 l6,-6 M5,7 l2,-2" stroke="#d4c8b0" stroke-width="0.3"/>\n'
        "  </pattern>\n"
        '  <pattern id="solid-hatch" width="4" height="4" patternUnits="userSpaceOnUse">\n'
        '    <line x1="0" y1="4" x2="4" y2="0" stroke="#ccc" stroke-width="0.2"/>\n'
        "  </pattern>\n"
        "</defs>\n"
    )


def _render_element(elem) -> str:
    t = elem.type if hasattr(elem, "type") else elem.get("type", "")
    p = elem.props if hasattr(elem, "props") else elem

    if t == "rect":
        rx = p.get("rx", 0)
        rx_a = f' rx="{rx}"' if rx else ""
        fill = p.get("fill", "none")
        fill_a = f' fill="{fill}"'
        return (
            f'  <rect x="{p["x"]}" y="{p["y"]}" width="{p["width"]}" height="{p["height"]}"{rx_a}{fill_a} '
            f'stroke="{p.get("stroke", "#000")}" '
            f'stroke-width="{p.get("stroke_width", 0.5)}"/>\n'
        )
    elif t == "circle":
        return (
            f'  <circle cx="{p["cx"]}" cy="{p["cy"]}" r="{p["r"]}" '
            f'fill="{p.get("fill", "none")}" stroke="{p.get("stroke", "#000")}" '
            f'stroke-width="{p.get("stroke_width", 0.5)}"'
            f'{' stroke-dasharray="' + p["stroke_dasharray"] + '"' if p.get("stroke_dasharray") else ""}/>\n'
        )
    elif t == "line":
        parts = [f'  <line x1="{p["x1"]}" y1="{p["y1"]}" x2="{p["x2"]}" y2="{p["y2"]}"']
        parts.append(f' stroke="{p.get("stroke", "#000")}"')
        parts.append(f' stroke-width="{p.get("stroke_width", 0.3)}"')
        if p.get("stroke_dasharray"):
            parts.append(f' stroke-dasharray="{p["stroke_dasharray"]}"')
        parts.append("/>\n")
        return "".join(parts)
    elif t == "text":
        props = {
            "x": p["x"],
            "y": p["y"],
            "font-family": p.get("font_family", "Courier New, monospace"),
            "font-size": p.get("font_size", 10),
            "fill": p.get("fill", "#000"),
        }
        if "text_anchor" in p:
            props["text-anchor"] = p["text_anchor"]
        if "font_weight" in p:
            props["font-weight"] = p["font_weight"]
        if "font_style" in p:
            props["font-style"] = p["font_style"]
        if "transform" in p:
            props["transform"] = p["transform"]
        attr = " ".join(f'{k.replace("_", "-")}="{v}"' for k, v in props.items())
        return f'  <text {attr}>{p["text"]}</text>\n'
    elif t == "hatch":
        return (
            f'  <rect x="{p["x"]}" y="{p["y"]}" width="{p["width"]}" height="{p["height"]}" '
            f'fill="url(#solid-hatch)" stroke="none"/>\n'
        )
    return ""


def _svg_header(w: float, h: float) -> str:
    return (
        f'<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{w}mm" height="{h}mm" viewBox="0 0 {w} {h}">\n'
    )


def _svg_border(w: float, h: float) -> str:
    m = 10
    return (
        f'  <rect x="{m}" y="{m}" width="{w - 2 * m}" height="{h - 2 * m}" '
        f'fill="none" stroke="#000" stroke-width="0.5"/>\n'
    )


def _svg_carimbo(w: float, h: float, code: str = "", scale: str = "1:1") -> str:
    tb_w = 130
    tb_h = 60
    x0 = w - tb_w - 10
    y0 = 10
    rows = [
        ("PROJETO:", "AURORA 2.1"),
        ("PRANCHA:", code),
        ("REVISAO:", "A"),
        ("ESCALA:", scale),
        ("FORMATO:", "A3"),
        ("UNIDADE:", "mm"),
    ]
    row_h = tb_h / len(rows)
    lines = [
        '<g id="title-block">',
        f'  <rect x="{x0}" y="{y0}" width="{tb_w}" height="{tb_h}" '
        f'fill="white" stroke="#000" stroke-width="0.6"/>',
    ]
    for i, (label, value) in enumerate(rows):
        ry = y0 + i * row_h
        if i > 0:
            lines.append(
                f'  <line x1="{x0}" y1="{ry:.1f}" x2="{x0 + tb_w}" y2="{ry:.1f}" '
                f'stroke="#000" stroke-width="0.2"/>'
            )
        lines.append(
            f'  <text x="{x0 + 3}" y="{ry + row_h * 0.65:.1f}" '
            f'font-family="Courier New" font-size="6" font-weight="bold">'
            f"{label}</text>"
        )
        lines.append(
            f'  <text x="{x0 + tb_w * 0.45}" y="{ry + row_h * 0.65:.1f}" '
            f'font-family="Courier New" font-size="6">{value}</text>'
        )
    lines.append("</g>")
    return "\n".join(lines) + "\n"


def _svg_footer() -> str:
    return "</svg>\n"


def prancha_svg(view, title: str = "", code: str = "", svg_scale: str = "1:1") -> str:
    """Generate a complete A3 prancha SVG with border, centered content, carimbo.
    Accepts any object with .width, .height, .elements attributes.
    """
    W, H = 420, 297
    mx = 14
    # Carimbo: 130x60 at bottom-right (x=W-140, y=10)
    # Title line at y=22
    # Content area: (mx, 32) to (W-mx, H-10-60-6) = 392 x 219
    ca_x, ca_y = mx, 32
    ca_w = W - 2 * mx
    ca_h = H - ca_y - 10 - 60 - 4

    vw, vh = view.width, view.height
    vscale = min(ca_w / vw, ca_h / vh, 1.0)
    ox = ca_x + (ca_w - vw * vscale) / 2
    oy = ca_y + (ca_h - vh * vscale) / 2

    lines = [_svg_header(W, H), _arrow_defs(), _svg_border(W, H)]
    if title:
        lines.append(
            f'  <text x="{W/2}" y="22" text-anchor="middle" '
            f'font-family="Courier New, monospace" font-size="12" '
            f'font-weight="bold">{title}</text>\n'
        )
    scale_attr = f" scale({vscale})" if vscale < 1 else ""
    lines.append(f'  <g transform="translate({ox:.1f}, {oy:.1f}){scale_attr}">\n')
    for elem in view.elements:
        lines.append("    " + _render_element(elem))
    lines.append("  </g>\n")
    lines.append(_svg_carimbo(W, H, code=code, scale=svg_scale))
    lines.append(_svg_footer())
    return "".join(lines)


def svg_from_ortho(
    views: dict[str, OrthoView],
    title: str = "",
    scale: float = 0.08,
    spacing: float = 40,
) -> str:
    max_w = max(v.width for v in views.values())
    max_h = max(v.height for v in views.values())
    n = len(views)
    cols = min(n, 2)
    rows_v = math.ceil(n / cols)

    pad = 20
    total_w = cols * (max_w + spacing) + pad
    total_h = rows_v * (max_h + spacing) + 40

    lines = [_svg_header(total_w, total_h), _arrow_defs()]
    y_title = 18
    if title:
        lines.append(
            f'  <text x="{total_w / 2}" y="{y_title}" text-anchor="middle" '
            f'font-family="Courier New, monospace" font-size="12" '
            f'font-weight="bold">{title}</text>\n'
        )

    y_offset = y_title + 18
    x_offset = pad
    col = 0
    for name, view in views.items():
        lines.append(f'  <g transform="translate({x_offset}, {y_offset})">\n')
        lines.append(
            f'    <text x="{view.width / 2}" y="-6" text-anchor="middle" '
            f'font-family="Courier New, monospace" font-size="9" '
            f'font-weight="bold">{view.name}</text>\n'
        )
        for elem in view.elements:
            lines.append("    " + _render_element(elem))
        lines.append("  </g>\n")
        col += 1
        if col >= cols:
            col = 0
            x_offset = pad
            y_offset += max_h + spacing
        else:
            x_offset += max_w + spacing

    lines.append(_svg_footer())
    return "".join(lines)


def svg_from_section(sections: dict[str, SectionView], title: str = "") -> str:
    max_w = max(v.width for v in sections.values())
    max_h = max(v.height for v in sections.values())
    n = len(sections)
    cols = min(n, 2)
    rows_v = math.ceil(n / cols)
    pad = 20
    spacing = 40
    total_w = cols * (max_w + spacing) + pad
    total_h = rows_v * (max_h + spacing) + 40

    lines = [_svg_header(total_w, total_h), _arrow_defs()]
    if title:
        lines.append(
            f'  <text x="{total_w / 2}" y="18" text-anchor="middle" '
            f'font-family="Courier New, monospace" font-size="12" '
            f'font-weight="bold">{title}</text>\n'
        )

    y_offset = 36
    x_offset = pad
    col = 0
    for name, view in sections.items():
        lines.append(f'  <g transform="translate({x_offset}, {y_offset})">\n')
        lines.append(
            f'    <text x="{view.width / 2}" y="-6" text-anchor="middle" '
            f'font-family="Courier New, monospace" font-size="9" '
            f'font-weight="bold">{view.name}</text>\n'
        )
        for elem in view.elements:
            lines.append("    " + _render_element(elem))
        lines.append("  </g>\n")
        col += 1
        if col >= cols:
            col = 0
            x_offset = pad
            y_offset += max_h + spacing
        else:
            x_offset += max_w + spacing

    lines.append(_svg_footer())
    return "".join(lines)


def svg_from_exploded(ev: ExplodedView, title: str = "") -> str:
    w = ev.width + 30
    h = ev.height + 40
    lines = [_svg_header(w, h), _arrow_defs()]
    if title:
        lines.append(
            f'  <text x="{w / 2}" y="16" text-anchor="middle" '
            f'font-family="Courier New, monospace" font-size="12" '
            f'font-weight="bold">{title}</text>\n'
        )
    lines.append(f'  <g transform="translate(15, 22)">\n')
    for elem in ev.elements:
        lines.append("    " + _render_element(elem))
    lines.append("  </g>\n")
    lines.append(_svg_footer())
    return "".join(lines)


def write_svg(filepath: str, content: str) -> None:
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(content)


def wrap_for_prancha(content: str, code: str = "", scale: str = "1:1") -> str:
    """Embed SVG content into an A3 prancha with border and carimbo."""
    W, H = 420, 297
    mx = 14
    ca_x, ca_y = mx, 32
    ca_w = W - 2 * mx
    ca_h = H - ca_y - 10 - 60 - 4

    orig_w = 600.0
    orig_h = 400.0
    m = re.search(r'viewBox="\s*\d+\s+\d+\s+([\d.]+)\s+([\d.]+)"', content)
    if m:
        orig_w = float(m.group(1))
        orig_h = float(m.group(2))
    else:
        m = re.search(r'width="([\d.]+)"', content)
        mh = re.search(r'height="([\d.]+)"', content)
        if m and mh:
            orig_w = float(m.group(1))
            orig_h = float(mh.group(1))

    vscale = min(ca_w / orig_w, ca_h / orig_h, 1.0)
    ox = ca_x + (ca_w - orig_w * vscale) / 2
    oy = ca_y + (ca_h - orig_h * vscale) / 2

    content = re.sub(r"<\?xml[^>]*>\s*", "", content)
    content = re.sub(r"<svg[^>]*>", "", content, count=1)
    content = re.sub(r"<defs>.*?</defs>", "", content, flags=re.DOTALL)
    content = content.replace("</svg>", "")
    content = content.strip()

    lines = [_svg_header(W, H), _arrow_defs(), _svg_border(W, H)]
    lines.append(
        f'  <g transform="translate({ox:.1f}, {oy:.1f}) scale({vscale:.4f})">\n'
    )
    lines.append(content)
    lines.append("  </g>\n")
    lines.append(_svg_carimbo(W, H, code=code, scale=scale))
    lines.append(_svg_footer())
    return "".join(lines)
