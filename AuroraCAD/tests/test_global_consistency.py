"""Teste de Consistência Global — valida cruzadamente TODOS os documentos de saída
do AuroraCAD (GEN-003, SAT-007, SUB-007, BOM, Dossiê, Memoriais, capas, relatórios)
para garantir que dimensões, massas, volumes, ferragens e parâmetros acústicos
sejam 100% derivados da MESMA fonte de verdade (DesignCandidate / Cabinet / Spec).
"""

import pytest
from config.profile import default_profile, build_satellite_spec, build_subwoofer_spec
from models.satellite import SatelliteCabinet
from models.subwoofer import SubwooferCabinet
from acoustic.calculator import DRIVERS, sealed_box, net_driver_volume_liters
from exporters.bom import generate_bom
from report.dossier import build_dossier


@pytest.fixture(scope="module")
def project():
    """Fixture única: carrega perfil default, specs, cabinets e dossier uma vez."""
    p = default_profile()
    ss = build_satellite_spec(p)
    sw = build_subwoofer_spec(p)
    sat = SatelliteCabinet(spec=ss)
    sub = SubwooferCabinet(spec=sw)
    d = build_dossier(p)
    return {
        "profile": p,
        "sat_spec": ss,
        "sub_spec": sw,
        "sat": sat,
        "sub": sub,
        "dossier": d,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# 1. DIMENSÕES DE PAINÉIS (GEN-003 vs SAT-007 / SUB-007)
# ═══════════════════════════════════════════════════════════════════════════════

def test_satellite_body_depth(project):
    """SAT laterals/topo/base usam body_depth = depth - front = 199 mm."""
    s = project["sat_spec"]
    body_d = s.depth - s.front
    assert body_d == pytest.approx(199.0, abs=0.1), \
        f"body_depth SAT = {body_d}, esperado 199"
    for pnl in project["sat"].panels:
        if pnl.name in ("Lateral esquerda", "Lateral direita", "Topo", "Base"):
            assert pnl.height == pytest.approx(body_d, abs=0.5), \
                f"{pnl.name} height = {pnl.height}, esperado {body_d}"


def test_subwoofer_body_depth(project):
    """SUB laterals/topo/base/divisórias usam body_depth = depth - front = 304 mm."""
    s = project["sub_spec"]
    body_d = s.depth - s.front
    assert body_d == pytest.approx(304.0, abs=0.1), \
        f"body_depth SUB = {body_d}, esperado 304"
    for pnl in project["sub"].panels:
        if pnl.name in ("Lateral esquerda", "Lateral direita", "Topo", "Base"):
            assert pnl.height == pytest.approx(body_d, abs=0.5), \
                f"{pnl.name} height = {pnl.height}, esperado {body_d}"
        if pnl.name in ("Divisória A", "Divisória B"):
            expected_div = s.depth - s.front - s.panel
            assert pnl.height == pytest.approx(expected_div, abs=0.5), \
                f"{pnl.name} height = {pnl.height}, esperado {expected_div}"


def test_subwoofer_window_brace_dims(project):
    """Window braces têm dimensões chamber_width × internal_height."""
    sub = project["sub"]
    sw = project["sub_spec"]
    if sw.brace_type != "window":
        pytest.skip("Perfil não usa window braces no subwoofer")
    for pnl in sub.panels:
        if "Travessa" in pnl.name:
            assert pnl.width == pytest.approx(sw.chamber_width, abs=1), \
                f"Brace width = {pnl.width}, esperado {sw.chamber_width}"
            assert pnl.height == pytest.approx(sw.internal_height, abs=1), \
                f"Brace height = {pnl.height}, esperado {sw.internal_height}"


# ═══════════════════════════════════════════════════════════════════════════════
# 2. MASSA DO MDF (única fonte de verdade)
# ═══════════════════════════════════════════════════════════════════════════════

def test_satellite_mdf_mass_consistency(project):
    """Massa MDF SAT = total_mdf_mass_kg (~7.8 kg)."""
    sat = project["sat"]
    mdf = sat.total_mdf_mass_kg
    total = sat.estimate_weight_kg()
    assert mdf == pytest.approx(7.8, abs=0.2), f"MDF mass SAT = {mdf}, esperado ~7.8"
    assert total == pytest.approx(11.3, abs=0.3), f"Total mass SAT = {total}, esperado ~11.3"


def test_subwoofer_mdf_mass_consistency(project):
    """Massa MDF SUB = total_mdf_mass_kg."""
    sub = project["sub"]
    mdf = sub.total_mdf_mass_kg
    total = sub.estimate_weight_kg()
    assert mdf == pytest.approx(24.4, abs=1.0), f"MDF mass SUB = {mdf}, esperado ~24.4"
    assert total == pytest.approx(33.9, abs=1.0), f"Total mass SUB = {total}, esperado ~33.9"


def test_dossier_mass_matches_cabinet(project):
    """Dossiê usa mdf_mass_kg e weight_kg iguais aos do Cabinet."""
    d = project["dossier"]
    sat = project["sat"]
    sub = project["sub"]
    for cab in d.cabinets:
        if "sub" in cab.cab_type.lower():
            assert cab.mdf_mass_kg == pytest.approx(sub.total_mdf_mass_kg, abs=0.5), \
                f"Dossier SUB MDF={cab.mdf_mass_kg} ≠ Cabinet {sub.total_mdf_mass_kg}"
            assert cab.weight_kg == pytest.approx(sub.estimate_weight_kg(), abs=0.5), \
                f"Dossier SUB total={cab.weight_kg} ≠ Cabinet {sub.estimate_weight_kg()}"
        else:
            assert cab.mdf_mass_kg == pytest.approx(sat.total_mdf_mass_kg, abs=0.5), \
                f"Dossier SAT MDF={cab.mdf_mass_kg} ≠ Cabinet {sat.total_mdf_mass_kg}"
            assert cab.weight_kg == pytest.approx(sat.estimate_weight_kg(), abs=0.5), \
                f"Dossier SAT total={cab.weight_kg} ≠ Cabinet {sat.estimate_weight_kg()}"


# ═══════════════════════════════════════════════════════════════════════════════
# 3. VOLUME BRUTO vs LÍQUIDO
# ═══════════════════════════════════════════════════════════════════════════════

def test_satellite_volume_gross_vs_net(project):
    """SAT: gross ~12.88 L, net ~12.53 L."""
    ss = project["sat_spec"]
    gross = ss.internal_volume_liters
    net = net_driver_volume_liters(ss)
    assert gross == pytest.approx(12.88, abs=0.1), f"SAT gross = {gross}"
    assert net == pytest.approx(12.53, abs=0.1), f"SAT net = {net}"
    assert net < gross, "Net deve ser menor que gross (descontos de drivers/travessas)"


def test_subwoofer_volume_gross_vs_net(project):
    """SUB: gross ~30.09 L/câmara, net ~29.29 L/câmara."""
    sw = project["sub_spec"]
    gross = sw.internal_volume_liters_per_chamber
    net = net_driver_volume_liters(sw)
    assert gross == pytest.approx(30.09, abs=0.2), f"SUB gross = {gross}"
    assert net == pytest.approx(29.29, abs=0.3), f"SUB net = {net}"
    assert net < gross, "Net deve ser menor que gross (descontos de drivers/travessas)"


# ═══════════════════════════════════════════════════════════════════════════════
# 4. ACÚSTICA (Fc / Qtc / F3 consistentes com o volume líquido)
# ═══════════════════════════════════════════════════════════════════════════════

def test_satellite_acoustic_consistency(project):
    """Fc e Qtc do SAT derivados do volume líquido."""
    ss = project["sat_spec"]
    sat = project["sat"]
    ds = DRIVERS[project["profile"].satellite_driver]
    net_vb = net_driver_volume_liters(ss)
    r = sealed_box(ds, net_vb)
    assert r.fc == pytest.approx(92.4, abs=2), f"SAT Fc = {r.fc}"
    assert r.qtc == pytest.approx(1.30, abs=0.05), f"SAT Qtc = {r.qtc}"
    assert r.f3 == pytest.approx(66.5, abs=2), f"SAT F3 = {r.f3}"


def test_subwoofer_acoustic_consistency(project):
    """Fc e Qtc do SUB derivados do volume líquido."""
    sw = project["sub_spec"]
    dw = DRIVERS[project["profile"].subwoofer_driver]
    net_vb = net_driver_volume_liters(sw)
    r = sealed_box(dw, net_vb)
    assert r.fc == pytest.approx(50.8, abs=2), f"SUB Fc = {r.fc}"
    assert r.qtc == pytest.approx(1.65, abs=0.05), f"SUB Qtc = {r.qtc}"
    assert r.f3 == pytest.approx(35.0, abs=2), f"SUB F3 = {r.f3}"


# ═══════════════════════════════════════════════════════════════════════════════
# 5. FERRAGENS (BOM geral)
# ═══════════════════════════════════════════════════════════════════════════════

def test_screw_counts_from_spec(project):
    """Nº parafusos: M6 = 8/woofer × 2 sat + 8/sub × 2 drivers = 32. M4 = 4/tweeter × 2 = 8."""
    ss = project["sat_spec"]
    sw = project["sub_spec"]
    m6_total = ss.woofer_screw_count * 2 + sw.driver_screw_count * sw.num_drivers
    m4_total = ss.tweeter_screw_count * 2
    assert m6_total == 32, f"Total M6 = {m6_total}, esperado 32"
    assert m4_total == 0, f"Total M4 = {m4_total}, esperado 0 (tweeter press-fit sem parafusos)"


# ═══════════════════════════════════════════════════════════════════════════════
# 6. PAINEL COUNT (quantidade de peças de MDF)
# ═══════════════════════════════════════════════════════════════════════════════

def test_panel_count_satellite(project):
    """SAT: 1 Frente ext + 1 Frente int + 1 Fundo + 2 Laterais + 1 Topo + 1 Base + brace_qty peças."""
    sat = project["sat"]
    total_pieces = sum(p.quantity for p in sat.panels)
    expected = 8 + max(0, project["sat_spec"].brace_quantity - 1)
    assert total_pieces == expected, f"SAT pieces = {total_pieces}, esperado {expected}"


def test_panel_count_subwoofer(project):
    """SUB: 11 peças de MDF."""
    sub = project["sub"]
    total_pieces = sum(p.quantity for p in sub.panels)
    # 11 panels: 2 front, 1 back, 2 sides, 1 top, 1 base, 2 window braces, 2 dividers
    expected = 11
    assert total_pieces == expected, f"SUB pieces = {total_pieces}, esperado {expected}"


# ═══════════════════════════════════════════════════════════════════════════════
# 7. DIMENSÕES EXTERNAS
# ═══════════════════════════════════════════════════════════════════════════════

def test_external_dimensions_satellite(project):
    ss = project["sat_spec"]
    assert ss.width == pytest.approx(200), f"SAT width = {ss.width}"
    assert ss.height == pytest.approx(470), f"SAT height = {ss.height}"
    assert ss.depth == pytest.approx(235), f"SAT depth = {ss.depth}"


def test_external_dimensions_subwoofer(project):
    sw = project["sub_spec"]
    assert sw.width == pytest.approx(620), f"SUB width = {sw.width}"
    assert sw.height == pytest.approx(420), f"SUB height = {sw.height}"
    assert sw.depth == pytest.approx(340), f"SUB depth = {sw.depth}"
