"""Estratégia de posicionamento da window brace do subwoofer no eixo de profundidade.

Regressão: a fração é medida da FACE INTERNA FÍSICA do painel frontal
(``inner_cx + inner_d/2``), não do centro da cavidade (``inner_cx``). Com a
origem errada, frente dupla colocava a placa a 12,5% da profundidade em vez de
37,5%, a estratégia "center" a encostava no painel e, com 2 placas por câmara,
a segunda placa saía para fora da caixa. Toda placa deve ficar dentro da
cavidade interna real ``[back_inner, front_inner]``.
"""
from config.master_spec import SubwooferSpec
from core.validation import validate_spec
from structural.braces import subwoofer_braces

MAGNET = 134.0


def s_panel_single() -> float:
    """Frente simples (1×18): front == panel."""
    return 18.0


def _make(**kw) -> SubwooferSpec:
    s = SubwooferSpec()
    s.brace_type = "window"
    for k, v in kw.items():
        setattr(s, k, v)
    return s


def _cavity(s):
    inner_cx = (s.panel - s.front) / 2
    front_inner = inner_cx + s.internal_depth / 2
    back_inner = inner_cx - s.internal_depth / 2
    return front_inner, back_inner, s.internal_depth


def _fractions(s) -> list[float]:
    """Frações (0-1 medidas da face interna do painel frontal) das placas da primeira câmara."""
    plates = subwoofer_braces(s, magnet_diameter=MAGNET)
    front_inner, _, inner_d = _cavity(s)
    chamber = s.driver_centers_x[0] - s.width / 2
    return sorted(
        (front_inner - p.cx) / inner_d
        for p in plates
        if abs(p.cy - chamber) < 1.0
    )


def _assert_all_inside(s):
    front_inner, back_inner, _ = _cavity(s)
    for p in subwoofer_braces(s, magnet_diameter=MAGNET):
        assert p.cx + p.dx / 2 <= front_inner + 1e-6, f"placa em cx={p.cx:.1f} antes da frente"
        assert p.cx - p.dx / 2 >= back_inner - 1e-6, f"placa em cx={p.cx:.1f} depois do fundo"


def test_default_front_double_panel_moves_back_to_3_8():
    """Frente dupla (subwoofer 2×18): a estratégia 'front' desloca a placa para 3/8 (~37.5%)
    da profundidade — a frente já é rígida, então o reforço distribui-se melhor pela caixa."""
    s = _make(brace_quantity=2)
    assert s.front == 2 * s.panel
    fracs = _fractions(s)
    assert len(fracs) == 1
    assert abs(fracs[0] - 0.375) < 1e-6


def test_front_single_panel_keeps_quarter():
    """Frente simples (front == panel): 'front' mantém o clássico 1/4 atrás do driver."""
    s = _make(brace_quantity=2, front=s_panel_single())
    assert abs(_fractions(s)[0] - 0.25) < 1e-6


def test_front_intermediate_thickness_continuous():
    """Fração 'front' é contínua na rigidez da frente (∝ t³): frente 27 mm (1.5×18)
    cai entre 25% e 37.5% (~29.2%), não num salto binário."""
    s = _make(brace_quantity=2, front=27.0)
    frac = _fractions(s)[0]
    assert 0.25 < frac < 0.375
    assert abs(frac - 0.2924) < 1e-3


def test_center_single_plate_at_half():
    s = _make(brace_quantity=2, brace_strategy="center")
    assert abs(_fractions(s)[0] - 0.5) < 1e-6


def test_symmetric_single_plate_centered():
    s = _make(brace_quantity=2, brace_strategy="symmetric")
    assert abs(_fractions(s)[0] - 0.5) < 1e-6


def test_two_plates_per_chamber_symmetric_inside_cavity():
    """Regressão do bug de origem: 2 placas por câmara em 1/3 e 2/3, dentro da cavidade."""
    s = _make(brace_quantity=4)  # default 'front' com n>=2 cai em simétrica
    fracs = _fractions(s)
    assert len(fracs) == 2
    assert abs(fracs[0] - 1 / 3) < 1e-6 and abs(fracs[1] - 2 / 3) < 1e-6
    _assert_all_inside(s)


def test_symmetric_two_plates_explicit():
    s = _make(brace_quantity=4, brace_strategy="symmetric")
    fracs = _fractions(s)
    assert abs(fracs[0] - 1 / 3) < 1e-6 and abs(fracs[1] - 2 / 3) < 1e-6
    _assert_all_inside(s)


def test_custom_fractions():
    s = _make(brace_quantity=4, brace_strategy="custom", brace_custom_fractions=[0.25, 0.75])
    fracs = _fractions(s)
    assert abs(fracs[0] - 0.25) < 1e-6 and abs(fracs[1] - 0.75) < 1e-6
    _assert_all_inside(s)


def test_custom_out_of_range_rejected_by_validation():
    s = _make(brace_quantity=2, brace_strategy="custom", brace_custom_fractions=[0.0])
    errs = validate_spec(s)
    assert any("cavidade" in e.message for e in errs), [str(e) for e in errs]


def test_valid_configs_pass_validation():
    for kw in ({"brace_quantity": 2}, {"brace_quantity": 2, "brace_strategy": "center"},
               {"brace_quantity": 4}, {"brace_quantity": 4, "brace_strategy": "symmetric"},
               {"brace_quantity": 4, "brace_strategy": "custom", "brace_custom_fractions": [0.2, 0.8]}):
        s = _make(**kw)
        errs = validate_spec(s)
        assert not any("cavidade" in e.message for e in errs), [str(e) for e in errs]


def test_double_front_physically_at_37_5_percent():
    """Frente dupla: a placa fica a 37,5% da profundidade MEDIDA da face interna
    real do painel — distância frente = 0,375*inner_d - dx/2 ≈ 98,2 mm (não 26,8)."""
    s = _make(brace_quantity=2)  # front == 2*panel == 36
    plates = subwoofer_braces(s, magnet_diameter=MAGNET)
    front_inner, back_inner, inner_d = _cavity(s)
    p = plates[0]
    front_gap = front_inner - (p.cx + p.dx / 2)
    assert abs(front_gap - (0.375 * inner_d - p.dx / 2)) < 1e-6
    assert front_gap > 90.0, front_gap  # longe do painel, não os antigos 26,8
    _assert_all_inside(s)


def test_center_strategy_centers_plate_in_physical_cavity():
    """'center' coloca o centro da placa no meio da cavidade física real."""
    s = _make(brace_quantity=2, brace_strategy="center")
    front_inner, back_inner, inner_d = _cavity(s)
    p = subwoofer_braces(s, magnet_diameter=MAGNET)[0]
    assert abs(p.cx - (front_inner - inner_d / 2)) < 1e-6
    _assert_all_inside(s)


def test_two_plates_symmetric_inside_physical_cavity():
    """2 placas por câmara em 1/3 e 2/3 permanecem dentro da cavidade física real —
    o caso que a antiga origem (centro da cavidade) não conseguia satisfazer."""
    s = _make(brace_quantity=4, brace_strategy="symmetric")
    front_inner, back_inner, inner_d = _cavity(s)
    for p in subwoofer_braces(s, magnet_diameter=MAGNET):
        assert p.cx + p.dx / 2 <= front_inner + 1e-6, f"placa em cx={p.cx:.1f} antes da frente"
        assert p.cx - p.dx / 2 >= back_inner - 1e-6, f"placa em cx={p.cx:.1f} depois do fundo"
