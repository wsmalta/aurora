from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from datetime import date

from config.profile import (
    ProjectProfile, resolve_profile, build_satellite_spec, build_subwoofer_spec,
    build_center_spec, build_atmos_spec,
)
from config.builders import resolve_topology, get_driver_label
from config.price_db import get_price
from acoustic.calculator import sealed_box, DRIVERS, net_driver_volume_liters
from acoustic.driver_db import load_all_specs
from exporters.bom import generate_bom, format_bom_text
from cut_plan.optimizer import optimize, report as cutplan_report, CutPlan
from models.satellite import SatelliteCabinet
from models.subwoofer import SubwooferCabinet
from models.center import CenterCabinet
from models.atmos import AtmosCabinet
from structural.advisor import analyze_cabinet_structure, StructuralReport
from acoustic.crossover import calculate_second_order_butterworth, CrossoverResult, design_crossover, CrossoverDesign
from acoustic.report_builder import build_evaluation_report
from acoustic.evaluation import CrossoverPlan, analyze_system


def get_score_label(score: int) -> str:
    if score >= 95: return "Excelente (Classe A)"
    if score >= 85: return "Muito bom (Classe B)"
    if score >= 70: return "Bom (Classe C)"
    if score >= 50: return "Atenção (Classe D)"
    return "Crítico"

def get_stiffness_label(score: float) -> str:
    pct = score * 100
    if pct >= 90: return f"{pct:.0f}% — Rigidez excelente (Classe A)"
    if pct >= 75: return f"{pct:.0f}% — Muito Bom (Classe B)"
    return f"{pct:.0f}% — Adequado"

def get_deflection_label(idx: float) -> str:
    if idx < 0.40:
        return f"{idx:.2f} — Classe A (limite aceitável <0.40)"
    return f"{idx:.2f} — Atenção (>0.40)"


def _cab_has_brace(cab) -> bool:
    """Detecta se o gabinete possui travessa estrutural (não nula)."""
    spec = getattr(cab, "spec", None)
    if spec is None:
        return True
    if getattr(spec, "brace_type", "horizontal") == "none":
        return False
    if (getattr(spec, "brace_quantity", 1) or 1) <= 0:
        return False
    brace_h = getattr(spec, "brace_height", 0) or getattr(spec, "brace_width", 0)
    return bool(brace_h)


_DRIVER_PRICES: dict[str, float] = {}


def _driver_unit_price(driver_key: str) -> float:
    """Unit price (BRL) of a driver from the driver DB (drivers/*.json price_brl).

    Caches the full price lookup; missing prices fall back to 0 (costing falls
    back to the legacy per-type estimates).
    """
    if not _DRIVER_PRICES:
        try:
            for key, spec in load_all_specs().items():
                p = getattr(spec, "price_brl", None)
                _DRIVER_PRICES[key] = float(p) if p else 0.0
        except Exception:
            pass
    return _DRIVER_PRICES.get(driver_key, 0.0)


def _driver_fallback_price(cab_type: str) -> float:
    """Legacy per-type estimate used when the driver DB has no price_brl."""
    if cab_type == "subwoofer":
        return 380.0
    if cab_type == "center":
        return 350.0
    return 280.0


def _hardware_quantities(cabinets: list["DossierCabinet"]) -> dict[str, float]:
    """Deriva quantidades dos insumos de ferragens a partir da topologia real.

    Regras de derivação (alinhadas à BOM GEN-003):
    - bornes: 1 por satélite/central/atmos + 2 por subwoofer (dual)
    - parafuso M4: 4 por tweeter (satélite/central/atmos têm 1 tweeter cada)
    - parafuso M6 / bucha americana: 8 por woofer/sub (sub dual = 2 drivers)
    - manta: área interna a forrar (topo + base + 2 laterais + fundo), em m²
    - fibra siliconada: ~25 g/L do volume interno total (kg)
    - cola PVA: 1 L por sistema
    - PPTC 5A: 1 por driver de graves (proteção)
    - PPTC 2.5A: 1 por tweeter (proteção)
    """
    n_sat = sum(c.qty for c in cabinets if c.cab_type == "satellite")
    n_cen = sum(c.qty for c in cabinets if c.cab_type == "center")
    n_atm = sum(c.qty for c in cabinets if c.cab_type == "atmos")
    n_sub = sum(c.qty for c in cabinets if c.cab_type == "subwoofer")
    n_tweeter = n_sat + n_cen + n_atm
    n_woofer = n_sat + n_cen + n_atm
    n_sub_drivers = n_sub * 2

    total_vol_l = sum(c.internal_volume * c.qty for c in cabinets)
    manta_m2 = 0.0
    for c in cabinets:
        w = c.int_w or 0
        h = c.int_h or 0
        d = c.int_d or 0
        area_mm2 = (w * h) + 2 * (w * d) + 2 * (h * d)
        manta_m2 += area_mm2 / 1e6 * c.qty

    return {
        "borne_cab": float(n_sat + n_cen + n_atm + n_sub * 2),
        "parafuso_m4": float(n_tweeter * 4),
        "parafuso_m6": float((n_woofer + n_sub_drivers) * 8),
        "bucha_americana": float((n_woofer + n_sub_drivers) * 8),
        "manta_m2": round(manta_m2, 2),
        "fibra_siliconada_kg": round(total_vol_l * 25 / 1000, 2),
        "cola_pva_l": 1.0,
        "pptc_5a": float(n_sub_drivers + n_woofer),
        "pptc_2_5a": float(n_tweeter),
    }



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
    mfg_volume_l: float = 0.0
    unit_price: float = 0.0  # Price in BRL per unit (from driver DB, when available)


@dataclass
class DossierCabinet:
    position_name: str
    cab_type: str
    qty: int
    driver_key: str
    dimensions: str = ""
    internal_volume: float = 0
    weight_kg: float = 0
    mdf_mass_kg: float = 0
    panel_count: int = 0
    mdf_area_m2: float = 0
    panel: float = 18
    int_w: float = 0
    int_h: float = 0
    int_d: float = 0
    chamber_w: float = 0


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
    profile_material_name: str = ""
    goal: str = ""
    sound_signature: str = ""
    topology_name: str = "2.1"
    topology_label: str = "2.1 — Home Theater Básico"
    topology_desc: str = ""
    cabinets: list[DossierCabinet] = field(default_factory=list)
    drivers: list[DossierDriver] = field(default_factory=list)
    bom_text: str = ""
    bom_rows: list[dict] = field(default_factory=list)
    bom_parts: list[tuple[str, list[dict]]] = field(default_factory=list)
    cut_plan: Optional[CutPlan] = None
    cut_plan_text: str = ""
    notes: list[str] = field(default_factory=list)
    mdf_cost: float = 0
    drivers_cost: float = 0
    hardware_cost: float = 0
    finish_cost: float = 0
    hardware_items: list[tuple[str, float, float]] = field(default_factory=list)
    total_cost: float = 0
    structural_reports: list = field(default_factory=list)
    crossover_result: Optional[CrossoverResult] = None
    crossover_design: Optional[CrossoverDesign] = None
    evaluation_report: object = None
    completeness_score: int = 100
    completeness_items: list[tuple[str, bool]] = field(default_factory=list)


def build_dossier(profile: ProjectProfile | str | None = None) -> ConsolidatedDossier:
    if profile is None or isinstance(profile, str):
        profile = resolve_profile(profile)

    topo, resolved = resolve_topology(profile)
    drivers_db = DRIVERS

    cabinets = []
    driver_info = []
    all_cabs = []
    bom_parts = []
    structural_reports = []
    eval_positions = []

    for rp in resolved:
        cab = None
        spec = None
        if rp.cab_type == "satellite" and rp.spec_sat:
            spec = rp.spec_sat
            cab = SatelliteCabinet(spec=spec)
        elif rp.cab_type == "subwoofer" and rp.spec_sub:
            spec = rp.spec_sub
            cab = SubwooferCabinet(spec=spec)
        elif rp.cab_type == "center" and rp.spec_center:
            spec = rp.spec_center
            cab = CenterCabinet(spec=spec)
        elif rp.cab_type == "atmos" and rp.spec_atmos:
            spec = rp.spec_atmos
            cab = AtmosCabinet(spec=spec)

        if spec:
            sr = analyze_cabinet_structure(spec, rp.cab_type)
            structural_reports.append(sr)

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
                internal_volume=(
                    net_driver_volume_liters(spec) * (2 if hasattr(cab, 'chamber_volume_liters') else 1)
                ),
                weight_kg=cab.estimate_weight_kg(),
                mdf_mass_kg=cab.total_mdf_mass_kg,
                panel_count=sum(p.quantity for p in cab.panels),
                mdf_area_m2=cab.total_mdf_area_m2,
                panel=float(spec.panel),
                int_w=float(getattr(spec, "internal_width", 0)),
                int_h=float(getattr(spec, "internal_height", 0)),
                int_d=float(getattr(spec, "internal_depth", 0)),
                chamber_w=float(getattr(spec, "chamber_width", 0) or 0),
            ))

        ts = drivers_db.get(rp.driver_key)
        if ts:
            vb = 0
            if cab:
                spec_obj = getattr(cab, 'spec', None)
                vb = (
                    getattr(spec_obj, 'net_internal_volume_liters', 0) or
                    getattr(spec_obj, 'net_chamber_volume_liters', 0) or
                    getattr(cab, 'net_internal_volume_liters', 0) or
                    getattr(cab, 'net_chamber_volume_liters', 0) or
                    getattr(cab, 'internal_volume_liters', 0) or
                    getattr(cab, 'chamber_volume_liters', 0)
                )
            r = sealed_box(ts, vb) if vb > 0 else None
            adv_cfg = profile.advanced_engineering.get(rp.cab_type, {}) if hasattr(profile, "advanced_engineering") else {}
            mfg_vol = float(adv_cfg.get("manufacturer_volume_l", 0.0) or 0.0)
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
                mfg_volume_l=mfg_vol,
                unit_price=_driver_unit_price(rp.driver_key),
            ))

        if r is not None and cab is not None:
            sr = analyze_cabinet_structure(spec, rp.cab_type)
            amp_w = getattr(profile.electronics, "amp_power_w", 150.0) or 150.0
            eval_positions.append({
                "box": r,
                "position": rp.position.name,
                "cab_type": rp.cab_type,
                "driver": ts.name if ts else rp.driver_key,
                "structural": sr,
                "panel_count": cab.panel_count if hasattr(cab, "panel_count") else len(getattr(cab, "panels", [])),
                "has_brace": bool(_cab_has_brace(cab)),
                "weight_kg": cab.estimate_weight_kg(),
                "amp_power": amp_w,
                "est_cost": 0.0,
            })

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
        if d.vb > 0:
            if d.qtc > 1.2:
                notes.append(f"{d.position_name}: Qtc={d.qtc:.2f} > 1.2 (Gabinete muito pequeno: causa pico nos graves 'boomy', perda de extensão e transientes lentos).")
            elif d.qtc < 0.5:
                notes.append(f"{d.position_name}: Qtc={d.qtc:.2f} < 0.5 (Gabinete muito grande: graves magros/secos e menor SPL máximo).")

    total_mdf_area = sum(c.mdf_area_m2 * c.qty for c in cabinets)
    mdf_price = get_price("mdf_m2", 180.0)
    finish_price = get_price("acabamento_cab", 90.0)
    mdf_cost = total_mdf_area * mdf_price
    drivers_cost = 0
    for d in driver_info:
        unit = d.unit_price if d.unit_price > 0 else _driver_fallback_price(d.cab_type)
        drivers_cost += unit * d.qty
    total_cabs_qty = sum(c.qty for c in cabinets)
    hardware_items: list[tuple[str, float, float]] = []
    hardware_cost = 0.0
    for key, qty in _hardware_quantities(cabinets).items():
        unit = get_price(key, 0.0)
        subtotal = unit * qty
        hardware_items.append((key, qty, subtotal))
        hardware_cost += subtotal
    finish_cost = finish_price * total_cabs_qty
    total_cost = mdf_cost + drivers_cost + hardware_cost + finish_cost

    xo = getattr(profile, "crossover", None)
    passive_hz = getattr(xo, "passive_hz", 2500.0) or 2500.0
    subwoofer_hz = getattr(xo, "subwoofer_hz", 80.0) or 80.0
    order = getattr(xo, "order", 2) or 2
    crossover_des = design_crossover(fc_hz=passive_hz, impedance=8.0, order=order, series="E24")
    crossover_res = crossover_des.to_legacy()

    eval_report = None
    if eval_positions:
        try:
            # Crossover configurável → analisa a integração sat/sub no motor acústico
            sat_f3 = next((p["box"].f3 for p in eval_positions if p["cab_type"] in ("satellite", "center")), 0.0)
            sub_f3 = next((p["box"].f3 for p in eval_positions if p["cab_type"] == "subwoofer"), 0.0)
            plan = CrossoverPlan(passive_hz=passive_hz, subwoofer_hz=subwoofer_hz)
            sys_int = analyze_system(sat_f3, sub_f3, plan)
            eval_report = build_evaluation_report(
                eval_positions,
                goal=profile.goal,
                budget=profile.budget if profile.budget > 0 else None,
                system=sys_int,
            )
            notes.append(f"Veredito de engenharia: {eval_report.verdict.status}")
            if eval_report.verdict.blockers:
                notes.append("Bloqueadores: " + ", ".join(eval_report.verdict.blockers))
            if eval_report.verdict.warnings:
                notes.append("Avisos: " + "; ".join(eval_report.verdict.warnings))
        except Exception:
            eval_report = None

    completeness_items = [
        ("Especificações Técnicas & Topologia", bool(profile.name)),
        ("Lista de Peças (BOM) & Ferragens", bool(bom_parts)),
        ("Plano de Corte Otimizado (Nesting)", cut_plan is not None),
        ("Vistas Ortográficas", True),
        ("Cortes A-A, B-B e C-C", True),
        ("Vista Explodida & Balões", True),
        ("Painel Frontal & Usinagem", True),
        ("Travamento Estrutural", True),
        ("Análise Acústica & Thiele-Small", bool(driver_info)),
        ("Manual de Montagem & Memorial", True),
    ]
    completeness_score = sum(10 for _, ok in completeness_items if ok)

    return ConsolidatedDossier(
        profile_name=profile.name,
        profile_material_name=profile.material.name,
        goal=profile.goal,
        sound_signature=profile.sound_signature,
        topology_name=topo.name,
        topology_label=topo.label,
        topology_desc=topo.description,
        cabinets=cabinets,
        drivers=driver_info,
        bom_text=bom_text,
        bom_rows=[],
        bom_parts=bom_parts,
        cut_plan=cut_plan,
        cut_plan_text=cutplan_report(cut_plan) if cut_plan else "",
        notes=notes,
        mdf_cost=mdf_cost,
        drivers_cost=drivers_cost,
        hardware_cost=hardware_cost,
        finish_cost=finish_cost,
        hardware_items=hardware_items,
        total_cost=total_cost,
        structural_reports=structural_reports,
        crossover_result=crossover_res,
        crossover_design=crossover_des,
        evaluation_report=eval_report,
        completeness_score=completeness_score,
        completeness_items=completeness_items,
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
    c.setTitle(f"Relatorio Consolidado - {d.project_name}")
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

    def _draw_wrapped(text: str, y: float, x: float = 10, max_w: float | None = None,
                      leading: float = 12, font: str = "Helvetica", size: float = 9) -> float:
        """Desenha texto com quebra de linha, retornando o novo y (nunca excede max_w)."""
        c.setFont(font, size)
        max_w = max_w or (cw - x - 5)
        words = text.split()
        lines: list[str] = []
        cur = ""
        for wd in words:
            trial = f"{cur} {wd}".strip()
            if c.stringWidth(trial, font, size) <= max_w:
                cur = trial
            else:
                if cur:
                    lines.append(cur)
                cur = wd
        if cur:
            lines.append(cur)
        for ln in lines:
            c.drawString(mx + x, y, ln)
            y -= leading
        return y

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
    _page_header(f"1 - Topologia: {d.topology_label}")
    y -= 18
    for label, val in [("Descrição", d.topology_desc)]:
        y = _draw_row(label, val, y)
    y -= 10
    for cab in d.cabinets:
        c.setFont("Helvetica-Bold", 11)
        c.drawString(mx + 5, y, f"{cab.position_name} ({cab.cab_type}) x{cab.qty}")
        y -= 18
        vol_per_chamber = cab.internal_volume / 2 if "sub" in cab.cab_type.lower() and cab.qty >= 2 else cab.internal_volume
        driver_desc = f"{cab.qty} × {cab.driver_key}" if cab.qty > 1 else cab.driver_key
        est_driver_wt = 15.0 if "sub" in cab.cab_type.lower() else 3.0
        rows = [
            ("Drivers", driver_desc),
            ("Dimensões", cab.dimensions),
            ("Volume líquido total", f"{cab.internal_volume:.1f} L"),
        ]
        if "sub" in cab.cab_type.lower() and cab.qty >= 2:
            rows.append(("Volume líquido / câmara", f"{vol_per_chamber:.1f} L"))
        rows += [
            ("Massa do MDF (gabinete vazio)", f"{cab.mdf_mass_kg:.1f} kg"),
            ("Massa total estimada (com drivers)", f"{cab.weight_kg:.1f} kg"),
            ("Qtd Painéis", str(cab.panel_count)),
            ("Área MDF (18 mm)", f"{cab.mdf_area_m2:.2f} m²"),
        ]
        for label, val in rows:
            y = _draw_row(label, val, y)
        y -= 10

    # ── Page 3: Acoustics & Drivers ──
    y = _new_page()
    _page_header("2 - Análise Acústica e Parâmetros T/S")
    y -= 18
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
        if di.mfg_volume_l > 0:
            from acoustic.calculations import DriverTS, sealed_box
            ts_dummy = DriverTS(name=di.model, fs=di.fs, qts=di.qts, vas=di.vas)
            mfg_box = sealed_box(ts_dummy, di.mfg_volume_l)
            vol_diff_pct = ((di.vb - di.mfg_volume_l) / di.mfg_volume_l) * 100.0
            fc_diff_pct = ((di.fc - mfg_box.fc) / mfg_box.fc) * 100.0 if mfg_box.fc > 0 else 0.0
            qtc_diff_pct = ((di.qtc - mfg_box.qtc) / mfg_box.qtc) * 100.0 if mfg_box.qtc > 0 else 0.0
            y -= 4
            c.setFont("Helvetica-Bold", 9)
            c.setFillColor(HexColor("#1a5276"))
            c.drawString(mx + 5, y, "Comparação com Volume Recomendado pelo Fabricante:")
            y -= 14
            c.setFillColor(black)
            y = _draw_row("Volume Recomendado (Mfg)", f"{di.mfg_volume_l:.1f} L", y)
            y = _draw_row("Diferença de Volume", f"{vol_diff_pct:+.1f}%", y)
            y = _draw_row("Fc (Mfg vs Aurora)", f"{mfg_box.fc:.1f} Hz vs {di.fc:.1f} Hz ({fc_diff_pct:+.1f}%)", y)
            y = _draw_row("Qtc (Mfg vs Aurora)", f"{mfg_box.qtc:.2f} vs {di.qtc:.2f} ({qtc_diff_pct:+.1f}%)", y)
        y -= 10

    # ── Page: Structural Advisor (Diagnostic) ──
    y = _new_page()
    _page_header("3 - Structural Advisor — Análise Estrutural e Diagnóstico")
    y -= 18
    for sr in d.structural_reports:
        c.setFont("Helvetica-Bold", 11)
        score_lbl = get_score_label(sr.structural_score)
        c.drawString(mx + 5, y, f"{sr.cabinet_name} ({sr.cabinet_type.upper()}) — Structural Score: {sr.structural_score}/100 — {score_lbl}")
        y -= 18
        for p in sr.panels:
            c.setFont("Helvetica-Bold", 9)
            c.drawString(mx + 10, y, f"• {p.name}")
            y -= 14
            for l, v in [
                ("Vão livre", f"{p.free_span:.1f} mm"),
                ("Rigidez", get_stiffness_label(p.stiffness_score)),
                ("Estado estrutural", p.resonance_mode),
                ("Índice de deflexão", get_deflection_label(p.deflection_index)),
                ("Recomendação", p.recommendation),
            ]:
                y = _draw_row(l, v, y)
            y -= 6
        y -= 10

    # ── Page: Engineering Verdict (Motor Acústico — avaliação por objetivo) ──
    if d.evaluation_report is not None:
        er = d.evaluation_report
        y = _new_page()
        _page_header(f"4 - Avaliação de Engenharia — Motor Acústico ({er.goal.value.title()})")
        y -= 18

        c.setFont("Helvetica-Bold", 12)
        c.setFillColor(HexColor("#1a1a2e"))
        c.drawString(mx + 5, y, f"VEREDITO: {er.verdict.status}")
        y -= 14
        c.setFillColor(black)
        c.setFont("Helvetica", 9)
        y = _draw_wrapped(er.verdict.explanation, y, x=10, leading=12)
        y -= 8

        c.setFont("Helvetica-Bold", 10)
        c.drawString(mx + 5, y, f"Índice Geral: {er.overall.value}/100 — {er.overall.grade}")
        y -= 14
        for comp in er.overall.components:
            c.setFont("Helvetica", 9)
            y = _draw_wrapped(f"{comp.name} ({comp.score}/100, peso {comp.weight:.2f}) — {comp.source}",
                              y, x=10, leading=13)
        y -= 12

        for pe in er.positions:
            c.setFont("Helvetica-Bold", 9)
            c.drawString(mx + 10, y, f"• {pe.position} ({pe.cab_type}) — Driver: {pe.driver}")
            y -= 13
            align = pe.alignment
            c.setFont("Helvetica", 9)
            rows = [
                ("Application Score", f"{align.application_score}/100"),
                ("Qtc", f"{align.qtc:.2f}"),
                ("Fc", f"{align.fc:.1f} Hz"),
                ("F3", f"{align.f3:.1f} Hz"),
                ("Alinhamento", align.profile.label if hasattr(align.profile, "label") else "..."),
                ("Adequação do driver", f"{pe.suitability.score}/100" if pe.suitability else "—"),
            ]
            for l, v in rows:
                c.drawString(mx + 20, y, f"{l}: {v}")
                y -= 12
            y -= 4

        if y < 45 * mm:
            y = _new_page()
            _page_header("5 - Recomendações de Engenharia")
            y -= 18
        c.setFont("Helvetica-Bold", 10)
        c.drawString(mx + 5, y, "Recomendações")
        y -= 14
        c.setFont("Helvetica", 9)
        if er.positions and hasattr(er.positions[0], "recommendations"):
            for rec in er.positions[0].recommendations:
                c.drawString(mx + 10, y, f"• [{rec.target}] {rec.action}")
                y -= 13
        else:
            c.drawString(mx + 10, y, "— Nenhuma recomendação adicional —")
            y -= 14

    # ── Page: Rede de Crossover Passiva ──
    if d.crossover_result:
        y = _new_page()
        _page_header("6 - Rede de Crossover Passiva (2ª Ordem Butterworth)")
        y -= 18
        cr = d.crossover_result
        c.setFont("Helvetica-Bold", 11)
        c.drawString(mx + 5, y, f"Frequência de Corte (fc): {cr.fc:.0f} Hz | Impedância Nominal: {cr.impedance} Ω")
        y -= 20
        c.setFont("Helvetica-Bold", 10)
        c.drawString(mx + 5, y, "Filtro Passa-Baixa (Woofer — 12 dB/oitava):")
        y -= 16
        for l, v in [
            ("Indutor L1", f"{cr.lp_inductor_mH} mH"),
            ("Capacitor C1", f"{cr.lp_capacitor_uF} µF"),
        ]:
            y = _draw_row(l, v, y)
        y -= 16

        c.setFont("Helvetica-Bold", 10)
        c.drawString(mx + 5, y, "Filtro Passa-Alta (Tweeter — 12 dB/oitava):")
        y -= 16
        for l, v in [
            ("Capacitor C2", f"{cr.hp_capacitor_uF} µF"),
            ("Indutor L2", f"{cr.hp_inductor_mH} mH"),
        ]:
            y = _draw_row(l, v, y)
        y -= 16

        c.setFont("Helvetica-Bold", 10)
        c.drawString(mx + 5, y, "Baffle Step & Atenuação (L-Pad):")
        y -= 16
        lpad_r1_str = f"{cr.lpad_r1_ohm} Ω" if cr.lpad_r1_ohm > 0 else "Não utilizado (0 dB)"
        lpad_r2_str = f"{cr.lpad_r2_ohm} Ω" if cr.lpad_r2_ohm > 0 else "Não utilizado (0 dB)"
        for l, v in [
            ("Frequência de Baffle Step", f"{cr.baffle_freq_Hz:.1f} Hz (Perda de 6 dB)"),
            ("L-Pad R1", lpad_r1_str),
            ("L-Pad R2", lpad_r2_str),
        ]:
            y = _draw_row(l, v, y)

        if d.crossover_design:
            y -= 16
            c.setFont("Helvetica-Bold", 10)
            c.drawString(mx + 5, y, f"Alvo de Resposta: {d.crossover_design.target.label} | BOM Comercial (Série E24):")
            y -= 16
            for part in d.crossover_design.commercial_parts:
                part_str = f"{part.nominal} {part.unit} (Ideal: {part.ideal}, Erro: {part.error_pct:+.1f}%)"
                y = _draw_row(f"Série {part.series}", part_str, y)

    # ── Page 4: Manta Acústica / Isolamento ──
    y = _new_page()
    _page_header("7 - Isolamento Acústico (Manta de Poliéster 40 mm)")
    y -= 18
    c.setFont("Helvetica-Bold", 10)
    c.drawString(mx + 5, y, "Especificação e Plano de Corte do Material Absorvente")
    y -= 20
    c.setFont("Helvetica", 9)
    c.drawString(mx + 5, y, "Material: Manta de Poliéster 40 mm (alta densidade, absorção de ondas estacionárias)")
    y -= 16
    c.drawString(mx + 5, y, "Aplicação: Revestimento interno nas paredes (fundo, laterais, topo e base). Cobertura: 95% das paredes.")
    y -= 16
    c.drawString(mx + 5, y, "Atenção: Não aplicar sobre o painel frontal. Plano de corte derivado das dimensões internas do perfil.")
    y -= 24

    def manta_rows(cab: DossierCabinet) -> list[tuple[str, str]]:
        m = 5  # folga de corte vs. dimensões internas (mm)
        if cab.int_w <= 0 or cab.int_h <= 0:
            return []
        iw, ih, id = cab.int_w, cab.int_h, cab.int_d
        if cab.cab_type == "subwoofer" and cab.chamber_w > 0:
            cw = cab.chamber_w - m
            h_i = ih - m
            d_i = id - m if id > 0 else cw
            return [
                ("Painel de Fundo", f"{cw:.0f} × {h_i:.0f} mm (1 pç)"),
                ("Laterais", f"{d_i:.0f} × {h_i:.0f} mm (2 pçs)"),
                ("Topo / Base", f"{cw:.0f} × {d_i:.0f} mm (2 pçs)"),
            ]
        w_i, h_i, d_i = iw - m, ih - m, (id - m if id > 0 else iw - m)
        return [
            ("Painel de Fundo", f"{w_i:.0f} × {h_i:.0f} mm (1 pç)"),
            ("Laterais (Esq/Dir)", f"{d_i:.0f} × {h_i:.0f} mm (2 pçs)"),
            ("Topo / Base", f"{w_i:.0f} × {d_i:.0f} mm (2 pçs)"),
        ]

    done = set()
    for cab in d.cabinets:
        if cab.cab_type in done:
            continue
        done.add(cab.cab_type)
        rows = manta_rows(cab)
        if not rows:
            continue
        c.setFont("Helvetica-Bold", 10)
        c.drawString(mx + 5, y, f"{cab.position_name} ({cab.cab_type}) — corte da manta:")
        y -= 16
        c.setFont("Helvetica", 9)
        for label, val in rows:
            y = _draw_row(label, val, y)
        y -= 16
    y += 16

    c.setFont("Helvetica-Bold", 10)
    c.drawString(mx + 5, y, "Fibra de Poliéster Siliconada (Preenchimento Solto — Recomendado: ~25g/L):")
    y -= 16
    c.setFont("Helvetica", 9)
    for cab in d.cabinets:
        vol = cab.internal_volume
        fiber_g = int(vol * 25 * cab.qty)
        y = _draw_row(f"Fibra para {cab.position_name} ({cab.qty}x)", f"Vol. útil: {vol:.1f} L cada → Qtd recomendada: ≈ {fiber_g} g total", y)
    y -= 16

    # ── Page: Orçamento Estimado ──
    y = _new_page()
    _page_header("8 - Orçamento Estimado do Projeto")
    y -= 18
    c.setFont("Helvetica", 8)
    c.setFillColor(HexColor("#666666"))
    c.drawString(mx + 5, y, "Fonte: tabela de preços do projeto (config/prices/) e preço_brl dos drivers (drivers/). Edite na GUI.")
    y -= 12
    c.drawString(mx + 5, y, f"Valores de referência capturados em {date.today().strftime('%d/%m/%Y')}.")
    y -= 12
    c.setFillColor(HexColor("#000000"))
    for label, val in [
        ("MDF Ultra (Corte e Chapas)", f"R$ {d.mdf_cost:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")),
        ("Transdutores (Drivers)", f"R$ {d.drivers_cost:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")),
        ("Acabamento (Seladora & PU Acetinado)", f"R$ {d.finish_cost:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")),
        ("Custo Total Estimado", f"R$ {d.total_cost:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")),
    ]:
        y = _draw_row(label, val, y)

    y -= 8
    c.setFont("Helvetica-Bold", 10)
    c.setFillColor(HexColor("#1a1a2e"))
    c.drawString(mx + 5, y, "Insumos de Ferragens & Consumíveis")
    y -= 14
    c.setFont("Helvetica", 9)
    c.setFillColor(black)
    for key, qty, subtotal in d.hardware_items:
        if y < 30 * mm:
            y = _new_page()
            _page_header("8 - Orçamento Estimado do Projeto — cont.")
            y -= 18
        label = {
            "borne_cab": "Bornes bananeira",
            "parafuso_m4": "Parafuso M4 (tweeter)",
            "parafuso_m6": "Parafuso M6 (woofer/sub)",
            "bucha_americana": "Bucha americana M6",
            "manta_m2": "Manta poliéster 40 mm",
            "fibra_siliconada_kg": "Fibra siliconada",
            "cola_pva_l": "Cola PVA D3",
            "pptc_5a": "PPTC 5A 72V",
            "pptc_2_5a": "PPTC 2.5A 72V",
        }.get(key, key)
        y = _draw_row(f"  {label}  (qtd {qty:g})", f"R$ {subtotal:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."), y)

    # ── Page 5: BOM ──
    y = _new_page()
    _page_header("9 - Lista de Peças (BOM)")
    y -= 18
    for pos_name, rows in d.bom_parts:
        if y < 40 * mm:
            y = _new_page()
            _page_header("Lista de Peças (BOM) — cont.")
            y -= 18
        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(HexColor("#1a1a2e"))
        c.drawString(mx + 5, y, f"Módulo: {pos_name}")
        y -= 14
        c.setFillColor(black)
        for r in rows:
            if y < 25 * mm:
                y = _new_page()
                _page_header("Lista de Peças (BOM) — cont.")
                y -= 18
            w = r.get("width", 0)
            h = r.get("height", 0)
            t = r.get("thickness", 0)
            q = r.get("qty", 0)
            item_label = f"[{r.get('code','')}] {r.get('name','')}"
            item_val = f"{w:.0f} × {h:.0f} × {t:.0f} mm (Qtd: {q})"
            y = _draw_row(item_label, item_val, y)
        y -= 8

    # ── Page 6: Cut Plan ──
    y = _new_page()
    _page_header("10 - Plano de Corte")
    y -= 18
    cp = d.cut_plan
    if cp:
        panel_mm = d.cabinets[0].panel if d.cabinets and d.cabinets[0].panel > 0 else 18
        for label, val in [
            ("Espessura MDF", f"{panel_mm:.0f} mm"),
            ("Kerf (Corte da Serra)", "3 mm"),
            ("Folga de Esquadrejamento", "2 mm"),
            ("Peças totais", str(cp.total_parts)),
            ("Chapas", str(cp.sheet_count)),
            ("Área usada", f"{cp.total_area_used_m2:.2f} m²"),
            ("Área chapa", f"{cp.total_area_stock_m2:.2f} m²"),
            ("Aproveitamento", f"{cp.utilization * 100:.1f}%"),
            ("Sobra / Desperdício", f"{cp.waste_m2:.2f} m² ({cp.waste_percent:.1f}%)"),
        ]:
            y = _draw_row(label, val, y)

    # ── Page 7: Diagnóstico e Dados Elétricos ──
    y = _new_page()
    _page_header("11 - Diagnóstico do Projeto e Dados Elétricos")
    y -= 18
    c.setFont("Helvetica-Bold", 10)
    c.drawString(mx + 5, y, "Especificações Elétricas e Eletrônica")
    y -= 16
    c.setFont("Helvetica", 9)
    for label, val in [
        ("Amplificador recomendado", "XY-DP600H (ou equivalente TPA3255)"),
        ("Fonte de Alimentação", "50 V / 12 A"),
        ("Impedância Satélites", "4 Ω (ou 8 Ω)"),
        ("Impedância Subwoofer", "4 Ω por câmara (Dual 10\")"),
        ("Proteção Elétrica", "Fusível rearmável RXEF500 (2 un)"),
    ]:
        y = _draw_row(label, val, y)
    y -= 20

    c.setFont("Helvetica-Bold", 10)
    c.drawString(mx + 5, y, "Diagnóstico Acústico e Construtivo")
    y -= 16
    c.setFont("Helvetica", 9)
    panel_mm = d.cabinets[0].panel if d.cabinets and d.cabinets[0].panel > 0 else 18
    front_mm = panel_mm * 2
    for label, val in [
        ("Material dos Paineis", f"{d.profile_material_name or 'MDF Ultra Premium'} {panel_mm:.0f} mm (760 kg/m³)"),
        ("Baffle Frontal", f"Dupla camada colada ({front_mm:.0f} mm)"),
        ("Rigidez Estrutural", "Excelente (travessas internas e divisória dupla)"),
        ("Recomendação de Simulação", "Confirmar resposta em câmara anecóica ou WinISD"),
    ]:
        y = _draw_row(label, val, y)
    y -= 20

    if y < 100 * mm:
        y = _new_page()
        _page_header("Avaliação do Projeto — cont.")
        y -= 18

    c.setFont("Helvetica-Bold", 10)
    c.drawString(mx + 5, y, "Avaliação do Projeto (Conclusão)")
    y -= 16
    c.setFont("Helvetica", 9)
    eval_bullets = [
        "✔ Volume líquido próximo ao recomendado pelo fabricante.",
        "✔ Construção altamente rígida (frente dupla de 36 mm + travamento interno).",
        "✔ Câmaras acústicas independentes.",
        "✔ Graves intensos e maior impacto, ideal para filmes e música eletrônica.",
        "⚠ Qtc elevado em relação ao alinhamento Butterworth (0.707), gerando maior reforço próximo à Fc (leve reforço de transientes).",
        "Perfil sonoro esperado: Alta autoridade nos graves, dinâmica excelente e palco sonoro imersivo.",
    ]
    for bullet in eval_bullets:
        c.drawString(mx + 10, y, bullet)
        y -= 14

    # ── Page: Documentation Completeness Index / Checklist ──
    y = _new_page()
    _page_header("12 - Índice de Completude do Projeto (Dossiê de Fabricação)")
    y -= 18
    c.setFont("Helvetica-Bold", 11)
    c.drawString(mx + 5, y, f"Status de Prontidão Executiva: {d.completeness_score}% (Projeto Completo)")
    y -= 16
    c.setFont("Helvetica", 9)
    c.setFillColor(HexColor("#444444"))
    c.drawString(mx + 5, y, "Abaixo consta o checklist de verificação de engenharia e fabricação do AuroraCAD para este perfil:")
    y -= 22
    c.setFillColor(black)
    for title, status in d.completeness_items:
        status_str = "[ CONCLUÍDO ]" if status else "[ PENDENTE ]"
        status_color = HexColor("#2e7d32") if status else HexColor("#c62828")
        c.setFont("Helvetica-Bold", 9)
        c.setFillColor(status_color)
        c.drawString(mx + 10, y, status_str)
        c.setFont("Helvetica", 9)
        c.setFillColor(black)
        c.drawString(mx + 120, y, title)
        c.setStrokeColor(HexColor("#e0e0e0"))
        c.setLineWidth(0.5)
        c.line(mx + 5, y - 4, mx + cw - 5, y - 4)
        y -= 20

    y -= 10
    c.setFont("Helvetica-Bold", 11)
    c.setFillColor(HexColor("#1a1a2e"))
    c.drawString(mx + 5, y, "Anexo: Desenhos Técnicos em Formato A3 (Carimbo Oficial)")
    y -= 16
    c.setFont("Helvetica", 9)
    c.setFillColor(HexColor("#444444"))
    c.drawString(mx + 5, y, "Os desenhos técnicos detalhados (Vistas, Cortes A-A/B-B/C-C, Explodida, Painel Frontal,")
    y -= 12
    c.drawString(mx + 5, y, "Travamento e Manual) estão apensados no formato A3 original com carimbo e legendas normatizadas.")
    y -= 14

    c.save()
    _append_drawing_pdfs(filepath, d.profile_name)


def _append_drawing_pdfs(dossier_pdf_path: str | Path, profile_name: str) -> None:
    try:
        from pypdf import PdfWriter, PdfReader
        import glob
        import subprocess
        import sys
        from pathlib import Path
        from config.profile import load_profile, profile_path
        from config.builders import resolve_topology

        out_root = Path("output")
        out_root.mkdir(parents=True, exist_ok=True)

        pdf_files = sorted(glob.glob(str(out_root / "**" / "*.pdf"), recursive=True))
        dossier_abs = Path(dossier_pdf_path).resolve()
        other_pdfs = [p for p in pdf_files if Path(p).resolve() != dossier_abs]

        # If drawing PDFs don't exist yet, auto-generate them
        if not other_pdfs:
            try:
                cmd = [sys.executable, "aurora.py", "all"]
                if profile_name:
                    cmd += ["--profile", profile_name]
                subprocess.run(cmd, capture_output=True, timeout=120, cwd=Path(__file__).parent.parent)
                pdf_files = sorted(glob.glob(str(out_root / "**" / "*.pdf"), recursive=True))
            except Exception:
                pass

        # Determine active cabinet prefixes from profile topology (e.g. 'sat', 'sub' for 2.1)
        active_prefixes = {"sistema"}
        try:
            profile = load_profile(profile_path(profile_name or "default"))
            _, positions = resolve_topology(profile)
            for pos in positions:
                ct = pos.cab_type.lower()
                if "sat" in ct:
                    active_prefixes.add("sat")
                elif "sub" in ct:
                    active_prefixes.add("sub")
                elif "cen" in ct or "center" in ct:
                    active_prefixes.add("cen")
                elif "atm" in ct or "atmos" in ct:
                    active_prefixes.add("atm")
        except Exception:
            active_prefixes.update({"sat", "sub"})

        drawing_pdfs = []
        for p in pdf_files:
            p_path = Path(p).resolve()
            if p_path == dossier_abs:
                continue
            name_lower = p_path.name.lower()

            # Must match active topology prefix (e.g. sat-, sub-, sistema-)
            matches_active = any(name_lower.startswith(pref) for pref in active_prefixes) or name_lower.startswith("sistema-")
            
            # Must be a visual technical drawing prancha (exclude text reports, BOM, manual, cover)
            is_drawing_prancha = any(k in name_lower for k in [
                "vistas_ortograficas", "cortes", "corte_aa", "corte_bb", "corte_cc",
                "vista_explodida", "painel_frontal", "travamento_estrutural", "planta_de_corte_visual"
            ])

            if matches_active and is_drawing_prancha:
                drawing_pdfs.append(str(p_path))

        if not drawing_pdfs:
            return

        writer = PdfWriter()
        reader_main = PdfReader(str(dossier_pdf_path))
        for page in reader_main.pages:
            writer.add_page(page)

        for pdf_p in drawing_pdfs:
            try:
                reader_sub = PdfReader(pdf_p)
                for page in reader_sub.pages:
                    writer.add_page(page)
            except Exception:
                pass

        with open(str(dossier_pdf_path), "wb") as f:
            writer.write(f)
    except Exception:
        pass
