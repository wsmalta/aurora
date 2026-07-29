from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from config.profile import (
    ProjectProfile, resolve_profile, build_satellite_spec, build_subwoofer_spec,
)
from config.builders import resolve_topology, get_driver_label
from acoustic.calculator import sealed_box, DRIVERS
from exporters.bom import generate_bom, format_bom_text
from cut_plan.optimizer import optimize, report as cutplan_report, CutPlan
from models.satellite import SatelliteCabinet
from models.subwoofer import SubwooferCabinet


@dataclass
class DossierDriver:
    model: str
    position_name: str
    cab_type: str
    qty: int
    driver_label: str
    fs: float = 0
    qts: float = 0
    vas: float = 0
    vb: float = 0
    qtc: float = 0
    fc: float = 0
    f3: float = 0
    alignment: str = "N/A"
    type_: str = ""


@dataclass
class DossierCabinet:
    position_name: str
    cab_type: str
    qty: int
    driver_key: str
    dimensions: str = ""
    internal_volume: float = 0
    weight_kg: float = 0
    panel_count: int = 0
    mdf_area_m2: float = 0


@dataclass
class DossierPositionSummary:
    position_name: str
    cab_type: str
    qty: int
    driver_key: str
    driver_label: str
    volume_l: float = 0
    weight_kg: float = 0


@dataclass
class ConsolidatedDossier:
    project_name: str = "Aurora 2.1"
    project_subtitle: str = "Sistema Hi-Fi 2.1 Passivo"
    profile_name: str = ""
    goal: str = ""
    sound_signature: str = ""
    topology_name: str = "2.1"
    topology_label: str = "2.1 — Home Theater Básico"
    topology_desc: str = ""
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

    topo, resolved = resolve_topology(profile)
    drivers_db = DRIVERS

    cabinets = []
    driver_info = []
    all_cabs = []
    bom_parts = []

    for rp in resolved:
        cab = None
        spec = None
        if rp.cab_type == "satellite" and rp.spec_sat:
            spec = rp.spec_sat
            cab = SatelliteCabinet(spec=spec)
        elif rp.cab_type == "subwoofer" and rp.spec_sub:
            spec = rp.spec_sub
            cab = SubwooferCabinet(spec=spec)

        if cab:
            all_cabs.append(cab)
            bom_rows = generate_bom(cab)
            bom_parts.append((rp.position.name, bom_rows))
            cabinets.append(DossierCabinet(
                position_name=rp.position.name,
                cab_type=rp.cab_type,
                qty=rp.qty,
                driver_key=rp.driver_key,
                dimensions=f"{spec.width:.0f} × {spec.height:.0f} × {spec.depth:.0f} mm",
                internal_volume=spec.internal_volume_liters if hasattr(spec, 'internal_volume_liters') else 0,
                weight_kg=cab.estimate_weight_kg(),
                panel_count=len(cab.panels),
                mdf_area_m2=cab.total_mdf_area_m2,
            ))

        ts = drivers_db.get(rp.driver_key)
        if ts:
            vb = 0
            if spec:
                vb = getattr(spec, 'internal_volume_liters', 0) or getattr(spec, 'internal_volume_liters_per_chamber', 0)
            r = sealed_box(ts, vb) if vb > 0 else None
            driver_info.append(DossierDriver(
                model=rp.driver_key,
                position_name=rp.position.name,
                cab_type=rp.cab_type,
                qty=rp.qty,
                driver_label=get_driver_label(rp.driver_key),
                fs=ts.fs, qts=ts.qts, vas=ts.vas,
                vb=vb, qtc=r.qtc if r else 0,
                fc=r.fc if r else 0, f3=r.f3 if r else 0,
                alignment=r.alignment if r else "N/A",
                type_=f'{ts.sd_cm2:.0f} cm²',
            ))

    # BOM
    bom_lines = []
    for pos_name, rows in bom_parts:
        bom_lines.append(f"\n═══ {pos_name} ═══")
        for r in rows:
            w = r.get("width", 0)
            h = r.get("height", 0)
            t = r.get("thickness", 0)
            q = r.get("qty", 0)
            bom_lines.append(f"  {r.get('code',''):6s} {r.get('name',''):20s} {w:6.0f}×{h:6.0f}×{t:.0f}  qty:{q}")
    bom_text = "\n".join(bom_lines)

    cut_plan = optimize(all_cabs) if all_cabs else None

    notes = []
    for d in driver_info:
        if d.cab_type == "subwoofer" and d.vb > 0:
            if not (0.5 <= d.qtc <= 1.2):
                notes.append(f"{d.position_name}: Qtc={d.qtc:.2f} fora da faixa ideal (0.5–1.2)")

    return ConsolidatedDossier(
        profile_name=profile.name,
        goal=profile.goal,
        sound_signature=profile.sound_signature,
        topology_name=topo.name,
        topology_label=topo.label,
        topology_desc=topo.description,
        cabinets=cabinets,
        drivers=driver_info,
        bom_text=bom_text,
        bom_rows=[],
        cut_plan=cut_plan,
        cut_plan_text=cutplan_report(cut_plan) if cut_plan else "",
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
    c.drawCentredString(W / 2, H * 0.7 - 55, f"Topologia: {d.topology_label}")
    c.setFont("Helvetica", 8)
    c.setFillColor(HexColor("#999999"))
    c.drawCentredString(W / 2, 30 * mm, "Gerado por AuroraCAD em 2026")
    c.setFillColor(black)

    # ── Page 2: Topology + Cabinets ──
    y = _new_page()
    _page_header(f"Topologia: {d.topology_label}")
    y -= 18
    for label, val in [("Descrição", d.topology_desc)]:
        y = _draw_row(label, val, y)
    y -= 10
    for cab in d.cabinets:
        c.setFont("Helvetica-Bold", 11)
        c.drawString(mx + 5, y, f"{cab.position_name} ({cab.cab_type}) x{cab.qty}")
        y -= 18
        for label, val in [
            ("Driver", cab.driver_key),
            ("Dimensões", cab.dimensions),
            ("Volume", f"{cab.internal_volume:.1f} L"),
            ("Peso", f"{cab.weight_kg:.0f} kg"),
            ("Painéis", str(cab.panel_count)),
            ("Área MDF", f"{cab.mdf_area_m2:.2f} m²"),
        ]:
            y = _draw_row(label, val, y)
        y -= 12

    # ── Page 3: Acoustics ──
    y = _new_page()
    _page_header("Acústica por Posição")
    y -= 20
    for di in d.drivers:
        c.setFont("Helvetica-Bold", 10)
        c.drawString(mx + 5, y, f"{di.position_name}: {di.model} ({di.qty}x)")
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
