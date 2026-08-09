from __future__ import annotations

import os
import math
import re
from typing import Optional, TYPE_CHECKING
from exporters.output_config import DEFAULT_CONFIG
from drawings.config import OrthoStyle, SectionStyle, ExplodedStyle, BaseDrawingStyle

if TYPE_CHECKING:
    from drawings.orthographic import OrthoView, DrawingElement as OrthoElement
    from drawings.sections import SectionView, DrawingElement as SectionElement
    from drawings.exploded import ExplodedView


def _svg_styles() -> str:
    return (
        "<style>\n"
        "  g { stroke-linecap: round; stroke-linejoin: round; }\n"
        "  text { stroke: none; }\n"
        "  .contour { stroke: #000; stroke-width: 0.7; fill: none; }\n"
        "  .hidden { stroke: #999; stroke-width: 0.3; stroke-dasharray: 4 2; fill: none; }\n"
        "  .center { stroke: #666; stroke-width: 0.25; stroke-dasharray: 8 4; fill: none; }\n"
        "  .dim { stroke: #d00; stroke-width: 0.3; fill: none; }\n"
        "  .dim-text { fill: #d00; font-size: 8px; }\n"
        "  .hatch { fill: url(#solid-hatch); stroke: none; }\n"
        "</style>\n"
    )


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


def _estimate_text_width(text: str, font_size: float, font_family: str = "Courier New") -> float:
    mono_ratio = 0.6
    if "Courier" in font_family or "monospace" in font_family:
        return len(text) * font_size * 0.6
    prop_ratio = 0.55
    return len(text) * font_size * prop_ratio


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
            f'stroke-width="{p.get("stroke_width", 0.8)}"/>\n'
        )
    elif t == "circle":
        dash = p.get("stroke_dasharray", "")
        dash_a = f' stroke-dasharray="{dash}"' if dash else ""
        return (
            f'  <circle cx="{p["cx"]}" cy="{p["cy"]}" r="{p["r"]}" '
            f'fill="{p.get("fill", "none")}" stroke="{p.get("stroke", "#000")}" '
            f'stroke-width="{p.get("stroke_width", 0.8)}"{dash_a}/>\n'
        )
    elif t == "line":
        parts = [f'  <line x1="{p["x1"]}" y1="{p["y1"]}" x2="{p["x2"]}" y2="{p["y2"]}"']
        parts.append(f' stroke="{p.get("stroke", "#000")}"')
        parts.append(f' stroke-width="{p.get("stroke_width", 0.4)}"')
        dash = p.get("stroke_dasharray", "")
        if dash:
            parts.append(f' stroke-dasharray="{dash}"')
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
        props["font-weight"] = p.get("font_weight", "bold")
        if "font_style" in p:
            props["font-style"] = p["font_style"]
        if "transform" in p:
            props["transform"] = p["transform"]
        max_width = p.get("max_width")
        if max_width is not None:
            est_w = _estimate_text_width(
                p["text"], float(props["font-size"]), props["font-family"]
            )
            if est_w > max_width:
                props["textLength"] = f"{max_width:.0f}"
                props["lengthAdjust"] = "spacing"
        data_attrs = ""
        if "data_text_id" in p:
            data_attrs += f' data-text-id="{p["data_text_id"]}"'
        if "data_text_prop" in p:
            data_attrs += f' data-text-prop="{p["data_text_prop"]}"'
        if "data_pos_id" in p:
            data_attrs += f' data-pos-id="{p["data_pos_id"]}"'
        attr = " ".join(f'{k.replace("_", "-")}="{v}"' for k, v in props.items()) + data_attrs
        text = p["text"].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        return f'  <text {attr}>{text}</text>\n'
    elif t == "hatch":
        return (
            f'  <rect x="{p["x"]}" y="{p["y"]}" width="{p["width"]}" height="{p["height"]}" '
            f'fill="url(#solid-hatch)" stroke="none"/>\n'
        )
    return ""


def _render_element_styled(elem, style, ov: dict) -> str:
    t = elem.type if hasattr(elem, "type") else elem.get("type", "")
    p = dict(elem.props if hasattr(elem, "props") else elem)

    if t == "text":
        tid = p.get("data_text_id", "info")
        fill = p.get("fill", "#000")
        if tid == "dimension" or fill == "#d00":
            tid = "dimension"
            group_fs = getattr(style, 'font_size_dim', 9)
            prop = "font_size_dim"
        elif tid == "view_label":
            group_fs = getattr(style, 'font_size_view_label', 9)
            prop = "font_size_view_label"
        elif tid == "title":
            group_fs = getattr(style, 'font_size_title', 6)
            prop = "font_size_title"
        elif tid.startswith("section_label_"):
            group_fs = getattr(style, 'font_size_view_label', 9)
            prop = "font_size_view_label"
        else:
            tid = "info"
            group_fs = getattr(style, 'font_size_info', 7)
            prop = "font_size_info"

        x_val = float(p.get("x", 0))
        y_val = float(p.get("y", 0))
        text_content = str(p.get("text", "") or p.get("content", ""))
        safe_text = "".join(c for c in text_content[:10] if c.isalnum())
        pos_id = f"{tid}_{x_val:.1f}_{y_val:.1f}_{safe_text}"

        group_ov = ov.get(tid, {})
        fs = group_ov.get("font_size", group_fs)
        p["font_size"] = fs
        p["data_text_id"] = tid
        p["data_text_prop"] = prop
        p["data_pos_id"] = pos_id

        pos_ov = ov.get(pos_id, {})
        if "x" in pos_ov:
            p["x"] = pos_ov["x"]
        if "y" in pos_ov:
            p["y"] = pos_ov["y"]
        elif "dx" in pos_ov or "dy" in pos_ov:
            p["x"] = x_val + pos_ov.get("dx", 0)
            p["y"] = y_val + pos_ov.get("dy", 0)
        elif "dx" in group_ov or "dy" in group_ov:
            p["x"] = x_val + group_ov.get("dx", 0)
            p["y"] = y_val + group_ov.get("dy", 0)

        elem_copy = type(elem)("text", p) if hasattr(elem, "type") else p
        return _render_element(elem_copy)
    else:
        return _render_element(elem)


def _partition_text(elements):
    """Split elements into (non-text, text) so text can be rendered on top."""
    non_text, texts = [], []
    for elem in elements:
        t = elem.type if hasattr(elem, "type") else elem.get("type", "")
        (texts if t == "text" else non_text).append(elem)
    return non_text, texts


def _render_styled_view(lines: list, elements, style, ov: dict, indent: str = "    ") -> None:
    """Append a view's elements to ``lines`` honoring ``style``/``ov``.

    Non-text geometry is emitted first and text on top, so no label is ever
    hidden under fills/hatches. Shared by every view renderer (ortho/sections/
    exploded) so the styling pipeline lives in exactly one place.
    """
    non_text, texts = _partition_text(elements)
    for elem in non_text:
        lines.append(indent + _render_element_styled(elem, style, ov))
    for elem in texts:
        lines.append(indent + _render_element_styled(elem, style, ov))


def _render_styled_label(
    tid: str,
    base_x: float,
    base_y: float,
    text: str,
    style,
    ov: dict,
    anchor: str = "middle",
    bold: bool = True,
) -> str:
    """Render a titled text (title/view label) with full pos_id + grouped override support."""
    p = {
        "type": "text",
        "x": base_x,
        "y": base_y,
        "text": text,
        "font_family": getattr(style, "font_family", "Courier New, monospace"),
        "font_size": 6,
        "fill": "#000",
        "font_weight": "bold" if bold else "normal",
        "text_anchor": anchor,
        "data_text_id": tid,
        "data_text_prop": "font_size_title" if tid == "title" else "font_size_view_label",
    }
    return _render_element_styled(p, style, ov)


def _svg_header(w: float, h: float) -> str:
    return (
        f'<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="100%" height="100%" viewBox="0 0 {w} {h}" preserveAspectRatio="xMidYMid meet">\n'
    )


def _svg_border(w: float, h: float) -> str:
    m = 10
    return (
        f'  <rect x="{m}" y="{m}" width="{w - 2 * m}" height="{h - 2 * m}" '
        f'fill="none" stroke="#000" stroke-width="1.0"/>\n'
    )


_SVG_FONTS = DEFAULT_CONFIG.svg_fonts


def _svg_carimbo(
    w: float,
    h: float,
    code: str = "",
    scale: str = "1:1",
    material: str = "MDF 18 mm",
    tolerance: str = "+-0.5 mm",
    project_name: str = "AURORA 2.1",
) -> str:
    tb_w = _SVG_FONTS.stamp.width
    tb_h = _SVG_FONTS.stamp.height
    x0 = w - tb_w - 10
    y0 = h - tb_h - 10

    def _fit_text(text: str, max_w: float, base_size: float, min_size: float = 3.2) -> tuple[str, float]:
        """Diminui a fonte (e trunca com reticências se preciso) para caber em max_w.

        Fonte do carimbo é monoespaçada (Courier New): largura ≈ 0.6 × font_size por caractere.
        """
        size = base_size
        while size > min_size and len(text) * 0.6 * size > max_w:
            size -= 0.5
        size = max(size, min_size)
        if len(text) * 0.6 * size <= max_w:
            return text, size
        # Trunca com reticências no tamanho mínimo
        ell = "..."
        cut = len(text)
        while cut > 0 and (len(text[:cut] + ell) * 0.6 * min_size) > max_w:
            cut -= 1
        return text[:cut] + ell, min_size

    rows = [
        ("PROJETO:", project_name),
        ("PRANCHA:", code),
        ("ESCALA:", scale),
        ("MATERIAL:", material),
        ("TOLERANCIA:", tolerance),
        ("REVISAO:", "A"),
        ("FORMATO:", "A3"),
    ]
    row_h = tb_h / len(rows)
    label_col_w = tb_w * 0.38
    value_max_w = tb_w - label_col_w - 6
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
            f'font-family="Courier New" font-size="{_SVG_FONTS.stamp.label_font_size}" font-weight="bold">'
            f"{label}</text>"
        )
        value, vfs = _fit_text(value, value_max_w, _SVG_FONTS.stamp.value_font_size)
        lines.append(
            f'  <text x="{x0 + label_col_w + 3}" y="{ry + row_h * 0.65:.1f}" '
            f'font-family="Courier New" font-size="{vfs}" font-weight="bold" '
            f'>{value}</text>'
        )
    gx, gy = 14, h - 22
    scale_mm = 100
    gl = scale_mm
    lines.append(f'  <g id="graphic-scale" transform="translate({gx}, {gy})">')
    lines.append(f'    <line x1="0" y1="0" x2="{gl}" y2="0" stroke="#000" stroke-width="0.5"/>')
    for si in range(0, int(gl) + 1, 20):
        tick = 3 if si % 20 == 0 else 2
        lines.append(f'    <line x1="{si}" y1="0" x2="{si}" y2="{tick}" stroke="#000" stroke-width="0.3"/>')
        if si % 40 == 0:
            lines.append(f'    <text x="{si}" y="{tick + 8}" font-family="Courier New" font-size="{_SVG_FONTS.stamp.scale_bar_font_size}" text-anchor="middle">{si}</text>')
    lines.append(f'    <text x="{gl + 4}" y="3" font-family="Courier New" font-size="{_SVG_FONTS.stamp.scale_bar_font_size}">mm</text>')
    lines.append("  </g>")
    lines.append("</g>")
    return "\n".join(lines) + "\n"


def _svg_footer() -> str:
    return "</svg>\n"


def prancha_svg(
    view,
    title: str = "",
    code: str = "",
    svg_scale: str = "1:1",
    material: str = "MDF 18 mm",
    tolerance: str = "±0.5 mm",
    project_name: str = "AURORA 2.1",
    style: Optional[BaseDrawingStyle] = None,
) -> str:
    s = style or BaseDrawingStyle()
    W, H = s.output_width, s.output_height
    mx = s.margin
    ca_x, ca_y = mx, 32
    ca_w = W - 2 * mx
    ca_h = H - ca_y - 10 - 60 - 4

    vw, vh = view.width, view.height
    vscale = min(ca_w / vw, ca_h / vh, 1.0)
    ox = ca_x + (ca_w - vw * vscale) / 2
    oy = ca_y + (ca_h - vh * vscale) / 2

    inner_lines = []
    scale_attr = f' scale({vscale})' if vscale < 1 else ''
    inner_lines.append(f'  <g transform="translate({ox:.1f}, {oy:.1f}){scale_attr}">\n')
    non_text, texts = _partition_text(view.elements)
    for elem in non_text:
        inner_lines.append("    " + _render_element(elem))
    for elem in texts:
        inner_lines.append("    " + _render_element(elem))
    inner_lines.append("  </g>\n")
    inner_content = "".join(inner_lines)

    lines = [_svg_header(W, H), _svg_styles(), _arrow_defs(), _svg_border(W, H)]
    if title:
        title_max_w = W - 4 * mx
        lines.append(
            f'  <text x="{W/2}" y="22" text-anchor="middle" '
            f'font-family="{s.font_family}" font-size="{_SVG_FONTS.title.font_size}" '
            f'font-weight="bold" '
            f'textLength="{title_max_w:.0f}" lengthAdjust="spacing">{title}</text>\n'
        )
    lines.append(inner_content)
    lines.append(_svg_carimbo(W, H, code=code, scale=svg_scale, material=material, tolerance=tolerance, project_name=project_name))
    lines.append(_svg_footer())
    return "".join(lines)


def svg_from_ortho(
    views: dict[str, OrthoView],
    title: str = "",
    scale: float = 0.08,
    spacing: float = 40,
    style: Optional[OrthoStyle] = None,
) -> str:
    s = style or OrthoStyle()
    pad = s.pad
    gap = spacing if not style else s.spacing
    y_title = s.title_y

    front = views.get("front")
    top = views.get("top")
    side = views.get("side")
    rear = views.get("rear")

    if front is None:
        fw = max(v.width for v in views.values())
        fh = max(v.height for v in views.values())
    else:
        fw, fh = front.width, front.height

    sw = side.width if side else 0
    sh = side.height if side else 0
    th = top.height if top else 0
    rw = rear.width if rear else 0
    rh = rear.height if rear else 0

    layout: list[tuple[str, float, float]] = []
    front_x = pad
    front_y = y_title + abs(s.view_label_y) + 20

    for name in views:
        if name == "front":
            layout.append((name, front_x, front_y))
        elif name == "top":
            layout.append((name, front_x, front_y + fh + gap))
        elif name == "side":
            layout.append((name, front_x + fw + gap, front_y))
        elif name == "rear":
            lx = front_x + fw + gap
            ly = front_y
            if side:
                lx = front_x + fw + gap
                ly = front_y + max(fh, sh) + gap if fh > 0 else front_y + gap
            layout.append((name, lx, ly))
        else:
            layout.append((name, front_x, front_y))

    total_w = pad + fw + gap + max(sw, rw) + pad
    total_h = 36 + max(fh, sh) + gap + max(th, rh) + pad

    ov = getattr(s, 'text_overrides', {})
    lines = [_svg_header(total_w, total_h), _svg_styles(), _arrow_defs()]
    if title:
        lines.append(_render_styled_label("title", total_w / 2, y_title, title, s, ov))

    for name, ox, oy in layout:
        view = views[name]
        lines.append(f'  <g transform="translate({ox:.1f}, {oy:.1f})">\n')
        lines.append("    " + _render_styled_label("view_label", view.width / 2, s.view_label_y, view.name, s, ov))
        _render_styled_view(lines, view.elements, s, ov)
        lines.append("  </g>\n")

    lines.append(_svg_footer())
    return "".join(lines)


def svg_from_section(
    sections: dict[str, SectionView],
    title: str = "",
    style: Optional[SectionStyle] = None,
) -> str:
    s = style or SectionStyle()
    names = list(sections.keys())
    n = len(names)
    if n == 0:
        return _svg_header(s.pad * 2, 80) + _svg_footer()

    cols = min(n, s.columns)
    rows_v = math.ceil(n / cols)
    pad = s.pad
    spacing = s.spacing

    # Grid flexível: cada coluna assume a largura máxima das vistas que ocupa e
    # cada linha a altura máxima — assim o corte C-C (frontal, largo) não
    # infla as células dos cortes A-A/B-B. Cada vista é centralizada na célula.
    widths: dict = {}
    heights: dict = {}
    for idx, name in enumerate(names):
        v = sections[name]
        r, c = divmod(idx, cols)
        widths[(r, c)] = v.width
        heights[(r, c)] = v.height
    col_w = [
        max(widths[(r, c)] for r in range(rows_v) if (r, c) in widths) for c in range(cols)
    ]
    row_h = [
        max(heights[(r, c)] for c in range(cols) if (r, c) in heights) for r in range(rows_v)
    ]
    total_w = pad + sum(col_w) + spacing * (cols - 1) + pad
    total_h = 40 + sum(row_h) + spacing * (rows_v - 1) + pad

    ov = getattr(s, 'text_overrides', {})
    lines = [_svg_header(total_w, total_h), _svg_styles(), _arrow_defs()]
    if title:
        lines.append(_render_styled_label("title", total_w / 2, s.title_y, title, s, ov))

    y_offset = s.title_y + abs(s.view_label_y) + 20
    for r in range(rows_v):
        x_offset = pad
        for c in range(cols):
            idx = r * cols + c
            if idx >= n:
                break
            name = names[idx]
            view = sections[name]
            cell_w = col_w[c]
            cell_h = row_h[r]
            ox = x_offset + (cell_w - view.width) / 2
            oy = y_offset + (cell_h - view.height) / 2
            lines.append(f'  <g transform="translate({ox:.1f}, {oy:.1f})">\n')
            lines.append("    " + _render_styled_label(f"section_label_{name}", view.width / 2, s.view_label_y, view.name, s, ov))
            _render_styled_view(lines, view.elements, s, ov)
            lines.append("  </g>\n")
            x_offset += cell_w + spacing
        y_offset += row_h[r] + spacing

    lines.append(_svg_footer())
    return "".join(lines)


def svg_from_exploded(
    ev: ExplodedView,
    title: str = "",
    style: Optional[ExplodedStyle] = None,
) -> str:
    s = style or ExplodedStyle()
    ov = getattr(s, 'text_overrides', {})
    off = s.pad
    w = ev.width + off * 2
    h = ev.height + off * 2 + 10
    lines = [_svg_header(w, h), _svg_styles(), _arrow_defs()]
    if title:
        lines.append(_render_styled_label("title", w / 2, s.title_y, title, s, ov))
    lines.append(f'  <g transform="translate({off}, {off + 6})">\n')
    _render_styled_view(lines, ev.elements, s, ov)
    lines.append("  </g>\n")
    lines.append(_svg_footer())
    return "".join(lines)


def write_svg(filepath: str, content: str) -> None:
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(content)


def wrap_for_prancha(
    content: str,
    code: str = "",
    scale: str = "1:1",
    material: str = "MDF 18 mm",
    tolerance: str = "±0.5 mm",
    project_name: str = "AURORA 2.1",
    style: Optional[BaseDrawingStyle] = None,
) -> str:
    s = style or BaseDrawingStyle()
    W, H = s.output_width, s.output_height
    mx = s.margin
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
    content = re.sub(r"<style>.*?</style>\s*", "", content, flags=re.DOTALL)
    content = content.replace("</svg>", "")
    content = content.strip()

    title_text = ""
    title_pat = re.compile(
        r'<text\b(?=[^>]*\bdata-text-id="title")[^>]*>(.*?)</text>', re.DOTALL
    )
    m = title_pat.search(content)
    if m:
        title_text = m.group(1)
        content = content[:m.start()] + content[m.end():]
        content = content.strip()

    lines = [_svg_header(W, H), _svg_styles(), _arrow_defs(), _svg_border(W, H)]
    if title_text:
        title_max_w = W - 4 * mx
        lines.append(
            f'  <text x="{W/2}" y="22" text-anchor="middle" '
            f'font-family="{s.font_family}" font-size="{_SVG_FONTS.title.font_size}" '
            f'font-weight="bold" '
            f'textLength="{title_max_w:.0f}" lengthAdjust="spacing">{title_text}</text>\n'
        )
    lines.append(f'  <g transform="translate({ox:.1f}, {oy:.1f}) scale({vscale:.4f})">\n')
    lines.append(content)
    lines.append("  </g>\n")
    lines.append(_svg_carimbo(W, H, code=code, scale=scale, material=material, tolerance=tolerance, project_name=project_name))
    lines.append(_svg_footer())
    return "".join(lines)
