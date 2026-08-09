"""Render Aurora's generated SVG drawings to PNG/PDF via matplotlib.

The SVGs produced by `exporters/svg.py` use a small, well-formed dialect
(rect/line/circle/text inside translated groups, with hatch patterns in
<defs>). This module re-draws them with matplotlib so a configured view can be
exported as a raster image or PDF without a cairo/svglib dependency.
"""

import re
import xml.etree.ElementTree as ET

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Rectangle

MM2PT = 72.0 / 25.4


def _local(tag: str) -> str:
    return tag.split("}")[-1]


def _num(s, default: float = 0.0) -> float:
    try:
        return float(s)
    except (TypeError, ValueError):
        return default


def _color(val):
    if not val or val.strip() == "none":
        return None
    val = val.strip()
    if val.startswith("url(#"):
        return ("pattern", val[len("url(#"):-1])
    return val


def _parse_dashes(val) -> list[float] | None:
    if not val:
        return None
    nums = []
    for tok in val.split(","):
        tok = tok.strip()
        if not tok:
            continue
        try:
            nums.append(float(tok))
        except ValueError:
            return None  # named linetype -> draw solid
    return nums if nums else None


def _split_transform(transform: str | None) -> tuple[float, float, float, float]:
    """Return (tx, ty, sx, sy) for the simple transforms used in the views."""
    if not transform:
        return 0.0, 0.0, 1.0, 1.0
    tx = ty = 0.0
    sx = sy = 1.0
    for name, args in re.findall(r"(translate|scale|matrix)\(([^)]*)\)", transform):
        nums = [float(v) for v in args.replace(",", " ").split() if v.strip()]
        if name == "translate" and len(nums) >= 2:
            tx, ty = nums[0], nums[1]
        elif name == "scale" and nums:
            sx = nums[0]
            sy = nums[1] if len(nums) >= 2 else nums[0]
    return tx, ty, sx, sy


class _Pattern:
    """Lightweight holder for a hatch <pattern> in <defs>."""

    def __init__(self, elem) -> None:
        self.width = _num(elem.get("width"), 6.0)
        self.height = _num(elem.get("height"), 6.0)
        self.strokes: list[tuple[float, float, float, float]] = []
        stroke = (elem.get("stroke") or "").strip() or "#888"
        sw = _num(elem.get("stroke-width"), 0.3)
        for path in elem.iter():
            if _local(path.tag) != "path":
                continue
            for x1, y1, x2, y2 in _extract_lines(path.get("d", "")):
                self.strokes.append((x1, y1, x2, y2))
        self.stroke = stroke
        self.stroke_width = sw

    @property
    def has_lines(self) -> bool:
        return bool(self.strokes)


def _extract_lines(d: str) -> list[tuple[float, float, float, float]]:
    """Parse M/L/l path commands into straight line segments (enough for hatches)."""
    segs: list[tuple[float, float, float, float]] = []
    tokens = re.findall(r"[MlLZz]|[-+]?[\d.]+", d)
    cur = [0.0, 0.0]
    prev = [0.0, 0.0]
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok == "M" and i + 2 < len(tokens):
            prev = [float(tokens[i + 1]), float(tokens[i + 2])]
            i += 3
        elif tok == "m" and i + 2 < len(tokens):
            prev = [prev[0] + float(tokens[i + 1]), prev[1] + float(tokens[i + 2])]
            i += 3
        elif tok in ("L", "l") and i + 2 < len(tokens):
            nx = float(tokens[i + 1])
            ny = float(tokens[i + 2])
            x2 = prev[0] + nx if tok == "l" else nx
            y2 = prev[1] + ny if tok == "l" else ny
            segs.append((prev[0], prev[1], x2, y2))
            prev = [x2, y2]
            i += 3
        elif tok in ("Z", "z"):
            segs.append((prev[0], prev[1], cur[0], cur[1]))
            prev = list(cur)
            i += 1
        else:
            i += 1
    return segs


def _draw_hatch(ax, x: float, y: float, w: float, h: float, pattern: _Pattern) -> None:
    if not pattern.has_lines:
        return
    spacing = pattern.width
    color = pattern.stroke
    lw = pattern.stroke_width * MM2PT
    clip = Rectangle((x, y), w, h, facecolor="none", edgecolor="none")
    ax.add_patch(clip)
    n = int((w + h) / max(spacing, 1.0)) + 2
    for i in range(-n, n + 1):
        for sx, sy, ex, ey in pattern.strokes:
            ox = sx + spacing * i
            ax.plot([ox + x, ex + x], [sy + y, ey + y],
                    color=color, lw=lw, clip_path=clip)


def _render_primitive(ax, elem, tx: float, ty: float, sx: float, sy: float,
                      patterns: dict[str, _Pattern], font_comp: float = 1.0) -> None:
    tag = _local(elem.tag)
    if tag == "rect":
        x = _num(elem.get("x")) * sx + tx
        y = _num(elem.get("y")) * sy + ty
        w = _num(elem.get("width")) * sx
        h = _num(elem.get("height")) * sy
        fill = _color(elem.get("fill"))
        stroke = _color(elem.get("stroke"))
        lw = _num(elem.get("stroke-width"), 0.5) * MM2PT
        fc = None
        if isinstance(fill, tuple) and fill[0] == "pattern":
            pat = patterns.get(fill[1])
            ax.add_patch(Rectangle((x, y), w, h, facecolor="white", edgecolor="none"))
            if pat is not None:
                _draw_hatch(ax, x, y, w, h, pat)
        else:
            fc = fill
        ax.add_patch(Rectangle((x, y), w, h, facecolor=fc, edgecolor=stroke, lw=lw,
                               fill=(fc is not None)))
    elif tag == "line":
        x1 = _num(elem.get("x1")) * sx + tx
        y1 = _num(elem.get("y1")) * sy + ty
        x2 = _num(elem.get("x2")) * sx + tx
        y2 = _num(elem.get("y2")) * sy + ty
        color = elem.get("stroke") or "#000"
        lw = _num(elem.get("stroke-width"), 0.3) * MM2PT
        dashes = _parse_dashes(elem.get("stroke-dasharray"))
        kwargs = {"color": color, "lw": lw, "solid_capstyle": "round"}
        if dashes:
            kwargs["dashes"] = dashes
        ax.plot([x1, x2], [y1, y2], **kwargs)
    elif tag == "circle":
        cx = _num(elem.get("cx")) * sx + tx
        cy = _num(elem.get("cy")) * sy + ty
        r = _num(elem.get("r")) * sx
        fill = _color(elem.get("fill"))
        stroke = _color(elem.get("stroke"))
        lw = _num(elem.get("stroke-width"), 0.5) * MM2PT
        ax.add_patch(Circle((cx, cy), r, facecolor=fill if not isinstance(fill, tuple) else None,
                            edgecolor=stroke, lw=lw))
    elif tag == "text":
        x = _num(elem.get("x")) * sx + tx
        y = _num(elem.get("y")) * sy + ty
        text = "".join(elem.itertext())
        fs = _num(elem.get("font-size"), 6.0) * sx * MM2PT * font_comp
        family = (elem.get("font-family") or "").lower()
        weight = (elem.get("font-weight") or "").lower()
        anchor = elem.get("text-anchor") or "start"
        ha = {"start": "left", "middle": "center", "end": "right"}.get(anchor, "left")
        ax.text(x, y, text, fontsize=fs, color=elem.get("fill") or "#000",
                fontfamily="monospace" if "courier" in family else None,
                fontweight="bold" if "bold" in weight else "normal",
                ha=ha, va="top")


def _walk(ax, elem, tx: float, ty: float, sx: float, sy: float,
          patterns: dict[str, _Pattern], font_comp: float = 1.0) -> None:
    dt, dy, dsx, dsy = _split_transform(elem.get("transform"))
    ctx, cty = tx + dt * sx, ty + dy * sy
    csx, csy = sx * dsx, sy * dsy
    for child in elem:
        tag = _local(child.tag)
        if tag == "defs":
            continue
        if tag == "g":
            _walk(ax, child, ctx, cty, csx, csy, patterns, font_comp)
        elif tag in ("rect", "line", "circle", "text"):
            _render_primitive(ax, child, ctx, cty, csx, csy, patterns, font_comp)


def render_svg(svg: str, filepath: str, fmt: str = "png", dpi: int = 144,
               fit_page: tuple[float, float] | None = None,
               margin_mm: float = 12.0) -> None:
    """Render an Aurora SVG string to PNG or PDF.

    By default the page matches the drawing's native size (SVG units = mm).
    When ``fit_page`` is given (e.g. ``(297, 210)`` for A4), the drawing is
    scaled up/down to fill the page as much as possible and centered; the text
    scales proportionally with the geometry (unified proportions).
    """
    if "<svg" not in svg:
        raise ValueError("Conteúdo não parece um SVG")
    root = ET.fromstring(svg)
    vb = root.get("viewBox")
    if vb and len(vb.split()) == 4:
        W = _num(vb.split()[2], 800.0)
        H = _num(vb.split()[3], 600.0)
    else:
        W = _num(re.sub(r"[^\d.]", "", root.get("width") or "800"), 800.0)
        H = _num(re.sub(r"[^\d.]", "", root.get("height") or "600"), 600.0)

    if fit_page:
        PW, PH = fit_page
        scale = min((PW - 2 * margin_mm) / max(W, 1.0),
                    (PH - 2 * margin_mm) / max(H, 1.0))
        scale = max(scale, 1e-6)
        ox = (PW - W * scale) / 2.0
        oy = (PH - H * scale) / 2.0
        fig_w, fig_h = PW / 25.4, PH / 25.4
        xlim, ylim = (0.0, PW), (PH, 0.0)
        font_comp = 1.0
    else:
        ox, oy, scale = 0.0, 0.0, 1.0
        fig_w, fig_h = W / 25.4, H / 25.4
        xlim, ylim = (0.0, W), (H, 0.0)
        font_comp = 1.0

    fig, ax = plt.subplots(figsize=(fig_w, fig_h), dpi=dpi)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    ax.set_aspect("equal")
    ax.set_axis_off()

    patterns: dict[str, _Pattern] = {}
    for elem in root.iter():
        if _local(elem.tag) == "pattern" and elem.get("id"):
            patterns[elem.get("id")] = _Pattern(elem)

    _walk(ax, root, ox, oy, scale, scale, patterns, font_comp)
    fig.savefig(filepath, format=fmt, facecolor="white")
    plt.close(fig)
