"""Cover pranchas — SAT-001 (Capa) and SUB-001 (Especificação Geral)."""

from datetime import date
from drawings.orthographic import OrthoView
from config.master_spec import SatelliteSpec, SubwooferSpec
from acoustic.calculator import DRIVERS, sealed_box, net_driver_volume_liters
from exporters.output_config import _SVG_FONTS as FONTS


def _content_index(
    view: OrthoView, x: float, y: float, items: list[tuple[str, str]], title: str,
    title_size: float = None, item_size: float = None,
) -> float:
    ts = title_size or FONTS.section_heading
    isz = item_size or FONTS.annotation
    view.text(
        x,
        y + 7,
        title,
        font_size=ts,
        font_weight="bold",
        fill="#34495e",
        font_family="Courier New",
    )
    y += 14
    for code, name in items:
        view.text(
            x + 4,
            y + 6,
            f"{code}  {name}",
            font_size=isz,
            fill="#333",
            font_family="Courier New",
        )
        y += 9
    return y + 6


def generate_satellite_cover(spec=None, sat_driver_key="BOMBER6-100-4", project_name="PROJETO AURORA 2.1", project_subtitle="SISTEMA HI-FI 2.1 PASSIVO") -> OrthoView:
    ss = spec if spec is not None else SatelliteSpec()
    ds = DRIVERS[sat_driver_key]
    rs = sealed_box(ds, net_driver_volume_liters(ss))

    view = OrthoView("SAT-001 — CAPA", 400, 277)
    w = 400

    # ── Blue banner at TOP (y=0..67) ──────────────────────────────────────
    view.rect(0, 0, w, 67, fill="#34495e", stroke="none")
    view.text(
        w / 2,
        20,
        project_name,
        font_size=FONTS.cover_title,
        font_weight="bold",
        fill="white",
        text_anchor="middle",
        font_family="Courier New",
    )
    view.text(
        w / 2,
        34,
        project_subtitle,
        font_size=FONTS.cover_subtitle,
        fill="white",
        text_anchor="middle",
        font_family="Courier New",
    )
    view.line(60, 40, w - 60, 40, stroke="white", stroke_width=0.5)
    view.text(
        w / 2,
        50,
        "DOCUMENTACAO EXECUTIVA",
        font_size=FONTS.cover_body,
        fill="white",
        text_anchor="middle",
        font_family="Courier New",
    )
    view.text(
        w / 2,
        60,
        "VOLUME I — SATELITES",
        font_size=FONTS.cover_volume,
        font_weight="bold",
        fill="white",
        text_anchor="middle",
        font_family="Courier New",
    )

    view.line(14, 70, w - 14, 70, stroke="#34495e", stroke_width=0.8)

    # ── Sub-heading just below banner ──────────────────────────────────────
    view.text(
        w / 2,
        82,
        f'SATELITE 6" ({ds.name})',
        font_size=FONTS.cover_subtitle,
        fill="#34495e",
        text_anchor="middle",
        font_family="Courier New",
    )

    # ── Project data block (flows downward from y=92) ──────────────────────
    y = 92
    view.text(
        20,
        y + 7,
        "DADOS DO PROJETO",
        font_size=FONTS.section_heading,
        font_weight="bold",
        fill="#34495e",
        font_family="Courier New",
    )
    y += 14
    for label, val in [
        ("Projeto:", project_name),
        ("Autor:", "AuroraCAD"),
        ("Revisao:", "A"),
        ("Data:", date.today().strftime("%d/%m/%Y")),
        ("Status:", "GEOMETRIA CONGELADA"),
    ]:
        view.text(
            20,
            y + 6,
            label,
            font_size=FONTS.field_label,
            font_weight="bold",
            fill="#222",
            font_family="Courier New",
        )
        view.text(90, y + 6, val, font_size=FONTS.field_label, fill="#444", font_family="Courier New")
        y += 9

    y += 4
    y = _content_index(
        view,
        20,
        y,
        [
            ("SAT-001", "Capa"),
            ("SAT-002", "Vistas ortograficas"),
            ("SAT-003", "Cortes A-A, B-B e C-C"),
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

    # ── Technical Specs Summary Box (Right Side) ───────────────────────────
    bx, by, bw, bh = 215, 92, 172, 130
    view.rect(bx, by, bw, bh, fill="#f8f9fa", stroke="#34495e", stroke_width=0.8)
    view.text(bx + 8, by + 12, "RESUMO TÉCNICO", font_size=10, font_weight="bold", fill="#34495e", font_family="Courier New")
    view.line(bx, by + 18, bx + bw, by + 18, stroke="#34495e", stroke_width=0.5)
    specs_summary = [
        ("Dimensões:", f"{ss.width:.0f}×{ss.height:.0f}×{ss.depth:.0f} mm"),
        ("Tipo:", "Caixa Selada"),
        ("Driver:", f"{ds.name} (6.5\")"),
        ("Volume:", f"Bruto: {ss.internal_volume_liters:.1f} / Líq.: {net_driver_volume_liters(ss):.1f} L"),
        ("Material:", f"MDF Ultra {ss.panel:.0f} mm"),
        ("Frente:", f"Dupla {ss.front:.0f} mm"),
        ("Qtc / Fc:", f"{rs.qtc:.2f} / {rs.fc:.0f} Hz"),
    ]
    sy = by + 24
    for slabel, sval in specs_summary:
        view.text(bx + 8, sy + 6, slabel, font_size=8, font_weight="bold", fill="#333", font_family="Courier New")
        view.text(bx + 80, sy + 6, sval, font_size=8, fill="#555", font_family="Courier New")
        sy += 14

    return view


def generate_subwoofer_cover(spec=None, sub_driver_key="BOMBER10-4", project_name="PROJETO AURORA 2.1", project_subtitle="SISTEMA HI-FI 2.1 PASSIVO") -> OrthoView:
    sw = spec if spec is not None else SubwooferSpec()
    dw = DRIVERS[sub_driver_key]
    rw = sealed_box(dw, net_driver_volume_liters(sw))

    view = OrthoView("SUB-001 — ESPECIFICACAO GERAL", 400, 290)
    w = 400

    # ── Blue banner at TOP ──────────────────────────────────────────────────
    view.rect(0, 12, w, 67, fill="none", stroke="#34495e", stroke_width=1.0)
    view.text(w / 2, 32, project_name, font_size=FONTS.cover_title, font_weight="bold", fill="#34495e", text_anchor="middle", font_family="Courier New")
    view.text(w / 2, 46, project_subtitle, font_size=FONTS.cover_subtitle, fill="#34495e", text_anchor="middle", font_family="Courier New")
    view.line(60, 52, w - 60, 52, stroke="#34495e", stroke_width=0.5)
    view.text(w / 2, 62, "DOCUMENTACAO EXECUTIVA", font_size=FONTS.cover_body, fill="#34495e", text_anchor="middle", font_family="Courier New")
    view.text(w / 2, 72, "VOLUME II — SUBWOOFER", font_size=FONTS.cover_volume, font_weight="bold", fill="#34495e", text_anchor="middle", font_family="Courier New")

    view.line(14, 84, w - 14, 84, stroke="#34495e", stroke_width=0.8)

    # ── Sub-heading just below banner ──────────────────────────────────────
    view.text(w / 2, 96, 'SUBWOOFER DUAL 10"', font_size=FONTS.cover_subtitle, fill="#34495e", text_anchor="middle", font_family="Courier New")

    # ── Project data block (flows downward from y=108) ──────────────────────
    y = 108
    view.text(20, y + 7, "DADOS DO PROJETO", font_size=12, font_weight="bold", fill="#34495e", font_family="Courier New")
    y += 16
    for label, val in [
        ("Projeto:", project_name),
        ("Autor:", "AuroraCAD"),
        ("Revisao:", "A"),
        ("Data:", date.today().strftime("%d/%m/%Y")),
        ("Status:", "GEOMETRIA CONGELADA"),
    ]:
        view.text(
            20,
            y + 6,
            label,
            font_size=9,
            font_weight="bold",
            fill="#222",
            font_family="Courier New",
        )
        view.text(90, y + 6, val, font_size=9, fill="#444", font_family="Courier New")
        y += 11

    y += 4
    y = _content_index(
        view,
        20,
        y,
        [
            ("SUB-001", "Especificacao geral"),
            ("SUB-002", "Vistas ortograficas"),
            ("SUB-003", "Cortes A-A, B-B e C-C"),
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
        title_size=12,
        item_size=8.5,
    )

    # ── Technical Specs Summary Box (Right Side) ───────────────────────────
    bx, by, bw, bh = 215, 108, 172, 130
    view.rect(bx, by, bw, bh, fill="#f8f9fa", stroke="#34495e", stroke_width=0.8)
    view.text(bx + 8, by + 12, "RESUMO TÉCNICO", font_size=10, font_weight="bold", fill="#34495e", font_family="Courier New")
    view.line(bx, by + 18, bx + bw, by + 18, stroke="#34495e", stroke_width=0.5)
    specs_summary = [
        ("Dimensões:", f"{sw.width:.0f}×{sw.height:.0f}×{sw.depth:.0f} mm"),
        ("Tipo:", "Dual Câmara Selada"),
        ("Driver:", f"{dw.name} (10\")"),
        ("Vol./Câmara:", f"Bruto: {sw.internal_volume_liters_per_chamber:.1f} / Líq.: {net_driver_volume_liters(sw):.1f} L"),
        ("Material:", f"MDF Ultra {sw.panel:.0f} mm"),
        ("Frente:", f"Dupla {sw.front:.0f} mm"),
        ("Qtc / Fc:", f"{rw.qtc:.2f} / {rw.fc:.0f} Hz"),
    ]
    sy = by + 24
    for slabel, sval in specs_summary:
        view.text(bx + 8, sy + 6, slabel, font_size=8, font_weight="bold", fill="#333", font_family="Courier New")
        view.text(bx + 80, sy + 6, sval, font_size=8, fill="#555", font_family="Courier New")
        sy += 14

    return view


def generate_center_cover(spec=None, center_driver_key="BOMBER6-100-4", project_name="PROJETO AURORA 2.1", project_subtitle="SISTEMA HI-FI 2.1 PASSIVO") -> OrthoView:
    from models.center import CenterSpec
    s = spec if spec is not None else CenterSpec()
    view = OrthoView("CEN-001 — ESPECIFICACAO GERAL", 400, 277)
    w = 400

    view.rect(0, 0, w, 67, fill="#34495e", stroke="none")
    view.text(w / 2, 20, project_name, font_size=FONTS.cover_title, font_weight="bold", fill="white", text_anchor="middle", font_family="Courier New")
    view.text(w / 2, 34, project_subtitle, font_size=FONTS.cover_subtitle, fill="white", text_anchor="middle", font_family="Courier New")
    view.line(60, 40, w - 60, 40, stroke="white", stroke_width=0.5)
    view.text(w / 2, 50, "DOCUMENTACAO EXECUTIVA", font_size=FONTS.cover_body, fill="white", text_anchor="middle", font_family="Courier New")
    view.text(w / 2, 60, "CANAL CENTRAL", font_size=FONTS.cover_volume, font_weight="bold", fill="white", text_anchor="middle", font_family="Courier New")
    view.line(14, 70, w - 14, 70, stroke="#34495e", stroke_width=0.8)
    cover_title = 'CENTRAL MTM 2x 4"' if s.layout == "mtm" else 'CENTRAL 6.5"'
    view.text(w / 2, 82, cover_title, font_size=FONTS.cover_subtitle, fill="#34495e", text_anchor="middle", font_family="Courier New")

    from datetime import date
    y = 92
    view.text(20, y + 7, "DADOS DO PROJETO", font_size=FONTS.section_heading, font_weight="bold", fill="#34495e", font_family="Courier New")
    y += 14
    for label, val in [
        ("Projeto:", project_name),         ("Autor:", "AuroraCAD"),
        ("Revisao:", "A"), ("Data:", date.today().strftime("%d/%m/%Y")), ("Status:", "GEOMETRIA CONGELADA"),
    ]:
        view.text(20, y + 6, label, font_size=FONTS.field_label, font_weight="bold", fill="#222", font_family="Courier New")
        view.text(90, y + 6, val, font_size=FONTS.field_label, fill="#444", font_family="Courier New")
        y += 9
    y += 4
    y = _content_index(view, 20, y, [
        ("CEN-001", "Especificacao geral"),
        ("CEN-002", "Vistas ortograficas"),
        ("CEN-003", "Cortes A-A, B-B e C-C"),
        ("CEN-004", "Painel frontal (usinagem)"),
        ("CEN-005", "Vista explodida"),
        ("CEN-006", "Lista de pecas"),
        ("CEN-007", "Resposta em frequencia"),
        ("CEN-008", "Relatorio tecnico"),
    ], "CONTEUDO")

    # ── Technical Specs Summary Box (Right Side) ───────────────────────────
    bx, by, bw, bh = 215, 92, 172, 130
    view.rect(bx, by, bw, bh, fill="#f8f9fa", stroke="#34495e", stroke_width=0.8)
    view.text(bx + 8, by + 12, "RESUMO TÉCNICO", font_size=10, font_weight="bold", fill="#34495e", font_family="Courier New")
    view.line(bx, by + 18, bx + bw, by + 18, stroke="#34495e", stroke_width=0.5)
    specs_summary = [
        ("Dimensões:", f"{s.width:.0f}×{s.height:.0f}×{s.depth:.0f} mm"),
        ("Tipo:", "Caixa Selada Horizontal"),
        ("Volume:", f"Bruto: {s.internal_volume_liters:.1f} / Líq.: {net_driver_volume_liters(s):.1f} L"),
        ("Material:", f"MDF Ultra {s.panel:.0f} mm"),
        ("Layout:", "MTM 2x4\"" if s.layout == "mtm" else "Lado a Lado 6.5\""),
    ]
    sy = by + 24
    for slabel, sval in specs_summary:
        view.text(bx + 8, sy + 6, slabel, font_size=8, font_weight="bold", fill="#333", font_family="Courier New")
        view.text(bx + 75, sy + 6, sval, font_size=8, fill="#555", font_family="Courier New")
        sy += 14

    return view
