"""Cover pranchas — SAT-001 (Capa) and SUB-001 (Especificação Geral)."""

from datetime import date
from drawings.orthographic import OrthoView
from config.master_spec import SatelliteSpec, SubwooferSpec
from acoustic.calculator import DRIVERS, sealed_box


def _content_index(
    view: OrthoView, x: float, y: float, items: list[tuple[str, str]], title: str
) -> float:
    """Draw an index section flowing downward from y. Returns new y after all items."""
    view.text(
        x,
        y + 7,
        title,
        font_size=8,
        font_weight="bold",
        fill="#1a5276",
        font_family="Courier New",
    )
    y += 12
    for code, name in items:
        view.text(
            x + 4,
            y + 6,
            f"{code}  {name}",
            font_size=7,
            fill="#333",
            font_family="Courier New",
        )
        y += 7.5
    return y + 6


def generate_satellite_cover() -> OrthoView:
    ss = SatelliteSpec()
    ds = DRIVERS["DC160-8"]
    rs = sealed_box(ds, ss.internal_volume_liters)

    view = OrthoView("SAT-001 — CAPA", 400, 277)
    w = 400

    # ── Blue banner at TOP (y=0..67) ──────────────────────────────────────
    view.rect(0, 0, w, 67, fill="#1a5276", stroke="none")
    view.text(
        w / 2,
        20,
        "PROJETO AURORA 2.1",
        font_size=22,
        font_weight="bold",
        fill="white",
        text_anchor="middle",
        font_family="Courier New",
    )
    view.text(
        w / 2,
        34,
        "SISTEMA HI-FI 2.1 PASSIVO",
        font_size=13,
        fill="white",
        text_anchor="middle",
        font_family="Courier New",
    )
    view.line(60, 40, w - 60, 40, stroke="white", stroke_width=0.5)
    view.text(
        w / 2,
        50,
        "DOCUMENTACAO EXECUTIVA",
        font_size=11,
        fill="white",
        text_anchor="middle",
        font_family="Courier New",
    )
    view.text(
        w / 2,
        60,
        "VOLUME I — SATELITES",
        font_size=14,
        font_weight="bold",
        fill="white",
        text_anchor="middle",
        font_family="Courier New",
    )

    view.line(14, 70, w - 14, 70, stroke="#1a5276", stroke_width=0.8)

    # ── Sub-heading just below banner ──────────────────────────────────────
    view.text(
        w / 2,
        82,
        "SATELITE S-165",
        font_size=13,
        fill="#1a5276",
        text_anchor="middle",
        font_family="Courier New",
    )

    # ── Project data block (flows downward from y=92) ──────────────────────
    y = 92
    view.text(
        20,
        y + 7,
        "DADOS DO PROJETO",
        font_size=9,
        font_weight="bold",
        fill="#1a5276",
        font_family="Courier New",
    )
    y += 14
    for label, val in [
        ("Projeto:", "AURORA 2.1"),
        ("Autor:", "Walter"),
        ("Assistencia:", "OpenAI GPT-5.5"),
        ("Revisao:", "A"),
        ("Data:", date.today().strftime("%d/%m/%Y")),
        ("Status:", "GEOMETRIA CONGELADA"),
    ]:
        view.text(
            20,
            y + 6,
            label,
            font_size=7.5,
            font_weight="bold",
            fill="#222",
            font_family="Courier New",
        )
        view.text(90, y + 6, val, font_size=7.5, fill="#444", font_family="Courier New")
        y += 9

    y += 4
    y = _content_index(
        view,
        20,
        y,
        [
            ("SAT-001", "Capa"),
            ("SAT-002", "Vistas ortograficas"),
            ("SAT-003", "Cortes A-A e B-B"),
            ("SAT-004", "Painel frontal (usinagem)"),
            ("SAT-005", "Travamento estrutural"),
            ("SAT-006", "Vista explodida"),
            ("SAT-007", "Lista de pecas"),
            ("SAT-008", "Plano de corte"),
            ("SAT-009", "Manual de montagem"),
            ("SAT-010", "Resposta em frequencia"),
            ("SAT-011", "Relatorio tecnico"),
        ],
        "CONTEUDO",
    )

    return view


def generate_subwoofer_cover() -> OrthoView:
    sw = SubwooferSpec()
    dw = DRIVERS["DCS255-4"]
    rw = sealed_box(dw, sw.internal_volume_liters_per_chamber)

    view = OrthoView("SUB-001 — ESPECIFICACAO GERAL", 400, 277)
    w = 400

    # ── Blue banner at TOP (y=0..67) ──────────────────────────────────────
    view.rect(0, 0, w, 67, fill="#1a5276", stroke="none")
    view.text(
        w / 2,
        20,
        "PROJETO AURORA 2.1",
        font_size=22,
        font_weight="bold",
        fill="white",
        text_anchor="middle",
        font_family="Courier New",
    )
    view.text(
        w / 2,
        34,
        "SISTEMA HI-FI 2.1 PASSIVO",
        font_size=13,
        fill="white",
        text_anchor="middle",
        font_family="Courier New",
    )
    view.line(60, 40, w - 60, 40, stroke="white", stroke_width=0.5)
    view.text(
        w / 2,
        50,
        "DOCUMENTACAO EXECUTIVA",
        font_size=11,
        fill="white",
        text_anchor="middle",
        font_family="Courier New",
    )
    view.text(
        w / 2,
        60,
        "VOLUME II — SUBWOOFER",
        font_size=14,
        font_weight="bold",
        fill="white",
        text_anchor="middle",
        font_family="Courier New",
    )

    view.line(14, 70, w - 14, 70, stroke="#1a5276", stroke_width=0.8)

    # ── Sub-heading just below banner ──────────────────────────────────────
    view.text(
        w / 2,
        82,
        'SUBWOOFER DUAL 10"',
        font_size=13,
        fill="#1a5276",
        text_anchor="middle",
        font_family="Courier New",
    )

    # ── Project data block (flows downward from y=92) ──────────────────────
    y = 92
    view.text(
        20,
        y + 7,
        "DADOS DO PROJETO",
        font_size=9,
        font_weight="bold",
        fill="#1a5276",
        font_family="Courier New",
    )
    y += 14
    for label, val in [
        ("Projeto:", "AURORA 2.1"),
        ("Autor:", "Walter"),
        ("Assistencia:", "OpenAI GPT-5.5"),
        ("Revisao:", "A"),
        ("Data:", date.today().strftime("%d/%m/%Y")),
        ("Status:", "GEOMETRIA CONGELADA"),
    ]:
        view.text(
            20,
            y + 6,
            label,
            font_size=7.5,
            font_weight="bold",
            fill="#222",
            font_family="Courier New",
        )
        view.text(90, y + 6, val, font_size=7.5, fill="#444", font_family="Courier New")
        y += 9

    y += 4
    y = _content_index(
        view,
        20,
        y,
        [
            ("SUB-001", "Especificacao geral"),
            ("SUB-002", "Vistas ortograficas"),
            ("SUB-003", "Cortes A-A e B-B"),
            ("SUB-004", "Painel frontal (usinagem)"),
            ("SUB-005", "Travamento estrutural"),
            ("SUB-006", "Vista explodida"),
            ("SUB-007", "Lista de pecas"),
            ("SUB-008", "Plano de corte"),
            ("SUB-009", "Manual de montagem"),
            ("SUB-010", "Resposta em frequencia"),
            ("SUB-011", "Relatorio tecnico"),
        ],
        "CONTEUDO",
    )

    return view
