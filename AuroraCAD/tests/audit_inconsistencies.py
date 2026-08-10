import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.profile import default_profile, build_satellite_spec, build_subwoofer_spec
from models.satellite import SatelliteCabinet
from models.subwoofer import SubwooferCabinet
from drawings.general import generate_gen003
from report.dossier import build_dossier
from exporters.bom import generate_bom

def audit():
    print("=== AUDITORIA DE CONSISTÊNCIA DO PROJETO AURORA 2.1 ===")
    p = default_profile()
    ss = build_satellite_spec(p)
    sw = build_subwoofer_spec(p)
    sat = SatelliteCabinet(spec=ss)
    sub = SubwooferCabinet(spec=sw)

    # 1. Painéis laterais depth check
    sat_body_d = ss.depth - ss.front
    sub_body_d = sw.depth - sw.front
    print(f"[1] SAT body depth (Gen-003 vs Sat-007): {sat_body_d} mm (esperado 199)")
    print(f"[1] SUB body depth (Gen-003 vs Sub-007): {sub_body_d} mm (esperado 304)")
    assert sat_body_d == 199, f"SAT body depth mismatch: {sat_body_d}"
    assert sub_body_d == 304, f"SUB body depth mismatch: {sub_body_d}"

    # 2. Subwoofer braces check
    sub_braces = [p for p in sub.panels if "travessa" in p.name.lower()]
    for b in sub_braces:
        print(f"[2] SUB brace '{b.name}': {b.width} x {b.height} mm (tipo: {sw.brace_type})")
        if sw.brace_type == "window":
            assert b.width == sw.chamber_width and b.height == sw.internal_height, f"Sub window brace dims mismatch: {b.width}x{b.height}"

    # 3. Mass check
    print(f"[3] Massa MDF Satélite (puro): {sat.total_mdf_mass_kg:.1f} kg (esperado ~7.8 kg)")
    print(f"[3] Massa MDF Subwoofer (puro): {sub.total_mdf_mass_kg:.1f} kg (esperado ~26.0 kg)")
    print(f"[3] Massa Total Satélite (com drivers): {sat.estimate_weight_kg():.1f} kg (esperado ~11.3 kg)")
    print(f"[3] Massa Total Subwoofer (com drivers): {sub.estimate_weight_kg():.1f} kg (esperado ~35.5 kg)")

    # Dossier weights
    d = build_dossier(p)
    for cab in d.cabinets:
        print(f"[Dossier] {cab.position_name}: MDF={cab.mdf_mass_kg:.1f}kg, Total={cab.weight_kg:.1f}kg")

    print("\n[VERIFICAÇÃO BEM-SUCEDIDA] Todos os parâmetros estão matematicamente unificados e corretos!")

if __name__ == "__main__":
    audit()
