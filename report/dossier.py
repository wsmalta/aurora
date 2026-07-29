from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from config.profile import (
    ProjectProfile, resolve_profile, build_satellite_spec, build_subwoofer_spec,
)
from acoustic.calculator import sealed_box, DRIVERS
from exporters.bom import generate_bom, format_bom_text
from cut_plan.optimizer import optimize, report as cutplan_report, CutPlan
from models.satellite import SatelliteCabinet
from models.subwoofer import SubwooferCabinet


@dataclass
class DossierDriver:
    model: str
    role: str
    type: str
    qty: int
    fs: float
    qts: float
    vas: float
    vb: float
    qtc: float
    fc: float
    f3: float
    alignment: str


@dataclass
class DossierCabinet:
    name: str
    code: str
    dimensions: str
    internal_volume: float
    weight_kg: float
    panel_count: int
    mdf_area_m2: float


@dataclass
class ConsolidatedDossier:
    project_name: str = "Aurora 2.1"
    project_subtitle: str = "Sistema Hi-Fi 2.1 Passivo"
    profile_name: str = ""
    goal: str = ""
    sound_signature: str = ""
    cabinets: list[DossierCabinet] = field(default_factory=list)
    drivers: list[DossierDriver] = field(default_factory=list)
    bom_text: str = ""
    bom_rows: list[dict] = field(default_factory=list)
    cut_plan: Optional[CutPlan] = None
    cut_plan_text: str = ""
    notes: list[str] = field(default_factory=list)


def build_dossier(profile: ProjectProfile | str | None = None) -> ConsolidatedDossier:
    if profile is None or isinstance(profile, str):
        profile = resolve_profile(profile)

    sat_spec = build_satellite_spec(profile)
    sub_spec = build_subwoofer_spec(profile)

    sat_cab = SatelliteCabinet(spec=sat_spec)
    sub_cab = SubwooferCabinet(spec=sub_spec)

    sat_bom = generate_bom(sat_cab)
    sub_bom = generate_bom(sub_cab)
    all_bom = sat_bom + sub_bom

    bom_lines = []
    bom_lines.append("\n═══ SATÉLITE ═══")
    bom_lines.append(format_bom_text(sat_cab))
    bom_lines.append("\n═══ SUBWOOFER ═══")
    bom_lines.append(format_bom_text(sub_cab))
    bom_text = "\n".join(bom_lines)

    drivers_db = DRIVERS

    driver_info = []
    sub_driver_key = profile.subwoofer_driver
    sat_driver_key = profile.satellite_driver
    tweeter_key = profile.tweeter_driver

    sub_ts = drivers_db.get(sub_driver_key)
    if sub_ts:
        vb = sub_spec.internal_volume_liters_per_chamber
        r = sealed_box(sub_ts, vb)
        driver_info.append(DossierDriver(
            model=sub_driver_key, role="Subwoofer",
            type="10\"",
            qty=2,
            fs=sub_ts.fs, qts=sub_ts.qts, vas=sub_ts.vas,
            vb=vb, qtc=r.qtc, fc=r.fc, f3=r.f3,
            alignment=r.alignment,
        ))

    sat_ts = drivers_db.get(sat_driver_key)
    if sat_ts:
        vb = sat_spec.internal_volume_liters
        r = sealed_box(sat_ts, vb)
        driver_info.append(DossierDriver(
            model=sat_driver_key, role="Woofer",
            type="6.5\"",
            qty=2,
            fs=sat_ts.fs, qts=sat_ts.qts, vas=sat_ts.vas,
            vb=vb, qtc=r.qtc, fc=r.fc, f3=r.f3,
            alignment=r.alignment,
        ))

    tweeter_ts = drivers_db.get(tweeter_key)
    if tweeter_ts:
        driver_info.append(DossierDriver(
            model=tweeter_key, role="Tweeter",
            type="1\"",
            qty=2,
            fs=tweeter_ts.fs, qts=tweeter_ts.qts, vas=tweeter_ts.vas,
            vb=0, qtc=0, fc=0, f3=0,
            alignment="N/A",
        ))

    cut_plan = optimize([sat_cab, sub_cab])

    cabinets = [
        DossierCabinet(
            name="Satélite S-165", code="SAT",
            dimensions=f"{sat_spec.width:.0f} × {sat_spec.height:.0f} × {sat_spec.depth:.0f} mm",
            internal_volume=sat_spec.internal_volume_liters,
            weight_kg=sat_cab.estimate_weight_kg(),
            panel_count=len(sat_cab.panels),
            mdf_area_m2=sat_cab.total_mdf_area_m2,
        ),
        DossierCabinet(
            name='Subwoofer Dual 10"', code="SUB",
            dimensions=f"{sub_spec.width:.0f} × {sub_spec.height:.0f} × {sub_spec.depth:.0f} mm",
            internal_volume=sub_spec.internal_volume_liters_per_chamber * 2,
            weight_kg=sub_cab.estimate_weight_kg(),
            panel_count=len(sub_cab.panels),
            mdf_area_m2=sub_cab.total_mdf_area_m2,
        ),
    ]

    notes = []

    for d in driver_info:
        if d.role == "Subwoofer" and 0.5 <= d.qtc <= 1.2:
            pass
        elif d.role == "Subwoofer":
            notes.append(f"Subwoofer Qtc={d.qtc:.2f} fora da faixa ideal (0.5–1.2)")

    return ConsolidatedDossier(
        profile_name=profile.name,
        goal=profile.goal,
        sound_signature=profile.sound_signature,
        cabinets=cabinets,
        drivers=driver_info,
        bom_text=bom_text,
        bom_rows=all_bom,
        cut_plan=cut_plan,
        cut_plan_text=cutplan_report(cut_plan),
        notes=notes,
    )


def dossier_to_pdf(d: ConsolidatedDossier, filepath: str | Path) -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib.colors import HexColor, black, white
    from reportlab.pdfgen import canvas

    W, H = A4
    mx = 20 * mm
    cw = W - 2 * mx
    y0 = H - 25 * mm

    c = canvas.Canvas(str(filepath), pagesize=A4)
    c.setTitle(f"Relatório Consolidado — {d.project_name}")
    c.setAuthor("AuroraCAD")
    c.setSubject(f"Relatório do perfil: {d.profile_name}")

    def _page_header(title: str):
        c.setFont("Helvetica-Bold", 14)
        c.setFillColor(HexColor("#1a1a2e"))
        c.drawString(mx, y0, title)
        c.setStrokeColor(HexColor("#1a1a2e"))
        c.setLineWidth(0.5)
        c.line(mx, y0 - 4, mx + cw, y0 - 4)
        c.setFillColor(black)

    def _draw_row(label: str, value: str, y: float):
        c.setFont("Helvetica", 9)
        c.setFillColor(HexColor("#666666"))
        c.drawString(mx + 5, y, label)
        c.setFillColor(black)
        c.drawRightString(mx + cw - 5, y, value)
        return y - 14

    def _new_page():
        c.showPage()
        c.setFont("Helvetica", 9)
        return H - 25 * mm

    # ── Page 1: Cover ──
    c.setFillColor(HexColor("#1a1a2e"))
    c.setFont("Helvetica-Bold", 28)
    c.drawCentredString(W / 2, H * 0.7, d.project_name)
    c.setFont("Helvetica", 14)
    c.setFillColor(HexColor("#555555"))
    c.drawCentredString(W / 2, H * 0.7 - 20, d.project_subtitle)
    c.setFont("Helvetica", 10)
    c.drawCentredString(W / 2, H * 0.7 - 40, f"Perfil: {d.profile_name}")
    c.drawCentredString(W / 2, H * 0.7 - 55, f"Goal: {d.goal}  |  Assinatura: {d.sound_signature}")
    c.setFont("Helvetica", 8)
    c.setFillColor(HexColor("#999999"))
    c.drawCentredString(W / 2, 30 * mm, "Gerado por AuroraCAD em 2026")
    c.setFillColor(black)

    # ── Page 2: Cabinets ──
    y = _new_page()
    _page_header("Gabinete")
    y -= 20
    for cab in d.cabinets:
        c.setFont("Helvetica-Bold", 11)
        c.drawString(mx + 5, y, f"{cab.name} ({cab.code})")
        y -= 18
        for label, val in [
            ("Dimensões", cab.dimensions),
            ("Volume interno", f"{cab.internal_volume:.1f} L"),
            ("Peso estimado", f"{cab.weight_kg:.0f} kg"),
            ("Painéis", str(cab.panel_count)),
            ("Área MDF", f"{cab.mdf_area_m2:.2f} m²"),
        ]:
            y = _draw_row(label, val, y)
        y -= 12

    # ── Page 3: Acoustics ──
    y = _new_page()
    _page_header("Acústica")
    y -= 20
    for di in d.drivers:
        c.setFont("Helvetica-Bold", 10)
        c.drawString(mx + 5, y, f"{di.role}: {di.model} ({di.qty}x)")
        y -= 16
        rows = [("Fs", f"{di.fs:.1f} Hz"), ("Qts", f"{di.qts:.3f}"), ("Vas", f"{di.vas:.1f} L")]
        if di.vb > 0:
            rows += [
                ("Vb", f"{di.vb:.1f} L"),
                ("Qtc", f"{di.qtc:.2f}"),
                ("Fc", f"{di.fc:.1f} Hz"),
                ("F3 (-3dB)", f"{di.f3:.1f} Hz"),
                ("Alinhamento", di.alignment),
            ]
        for label, val in rows:
            y = _draw_row(label, val, y)
        y -= 10

    # ── Page 4: BOM ──
    y = _new_page()
    _page_header("Lista de Peças (BOM)")
    y -= 18
    c.setFont("Courier", 6)
    for line in d.bom_text.split("\n"):
        if y < 30 * mm:
            y = _new_page()
            _page_header("Lista de Peças (BOM) — cont.")
            y -= 18
            c.setFont("Courier", 6)
        c.drawString(mx + 5, y, line[:110])
        y -= 9

    # ── Page 5: Cut Plan ──
    y = _new_page()
    _page_header("Plano de Corte")
    y -= 18
    cp = d.cut_plan
    for label, val in [
        ("Peças totais", str(cp.total_parts)),
        ("Chapas", str(cp.sheet_count)),
        ("Área usada", f"{cp.total_area_used_m2:.2f} m²"),
        ("Área chapa", f"{cp.total_area_stock_m2:.2f} m²"),
        ("Aproveitamento", f"{cp.utilization * 100:.1f}%"),
        ("Sobra", f"{cp.waste_m2:.2f} m² ({cp.waste_percent:.1f}%)"),
    ]:
        y = _draw_row(label, val, y)

    c.save()
