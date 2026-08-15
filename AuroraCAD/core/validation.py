"""Validation module — automated checks for design integrity."""

import math
from config.master_spec import SatelliteSpec, SubwooferSpec, AtmosSpec
from models.center import CenterSpec
from core.cabinet import Cabinet


class ValidationError:
    def __init__(self, message: str, severity: str = "ERROR"):
        self.message = message
        self.severity = severity

    def __str__(self):
        return f"[{self.severity}] {self.message}"


def validate_spec(spec) -> list[ValidationError]:
    errors = []
    if isinstance(spec, SatelliteSpec):
        _validate_satellite(spec, errors)
    elif isinstance(spec, SubwooferSpec):
        _validate_subwoofer(spec, errors)
    elif isinstance(spec, CenterSpec):
        _validate_center(spec, errors)
    return errors


def _check(cond: bool, msg: str, errors: list, sev: str = "ERROR"):
    if not cond:
        errors.append(ValidationError(msg, sev))


def _validate_center(s: CenterSpec, errors: list):
    _check(s.width > 0, f"width={s.width} deve ser > 0", errors)
    _check(s.height > 0, f"height={s.height} deve ser > 0", errors)
    _check(s.depth > 0, f"depth={s.depth} deve ser > 0", errors)

    for wx in s.woofer_center_xs:
        _check(
            wx - s.woofer_recess_diameter / 2 >= 0 and
            wx + s.woofer_recess_diameter / 2 <= s.width,
            f"Central Woofer X={wx} (diâmetro {s.woofer_recess_diameter} mm) excede a largura da caixa ({s.width} mm)",
            errors,
        )
    _check(
        s.tweeter_center_x - s.tweeter_recess_diameter / 2 >= 0 and
        s.tweeter_center_x + s.tweeter_recess_diameter / 2 <= s.width,
        f"Central Tweeter (diâmetro {s.tweeter_recess_diameter} mm) excede a largura da caixa ({s.width} mm)",
        errors,
    )
    _check(
        s.transducer_center_y - max(s.woofer_recess_diameter, s.tweeter_recess_diameter) / 2 >= 0 and
        s.transducer_center_y + max(s.woofer_recess_diameter, s.tweeter_recess_diameter) / 2 <= s.height,
        f"Transdutores excedem a altura da caixa central ({s.height} mm)",
        errors,
    )
    if s.layout == "mtm" and s.woofer_center_x2 > 0:
        tw_left = s.tweeter_center_x - s.tweeter_recess_diameter / 2
        wf1_right = s.woofer_center_x + s.woofer_recess_diameter / 2
        wf2_left = s.woofer_center_x2 - s.woofer_recess_diameter / 2
        _check(
            wf1_right <= tw_left,
            f"MTM: rebaixo do woofer esquerdo (borda {wf1_right:.0f}) colide com o tweeter (borda {tw_left:.0f})",
            errors,
        )
        _check(
            s.woofer_center_x2 > s.woofer_center_x,
            f"MTM: woofer_center_x2 ({s.woofer_center_x2}) deve ser > woofer_center_x ({s.woofer_center_x})",
            errors,
        )
    _check(
        s.woofer_cutout < s.woofer_recess_diameter,
        f"Woofer cutout ({s.woofer_cutout}) < recess ({s.woofer_recess_diameter})",
        errors,
    )
    if s.tweeter_recess_depth > 0:
        _check(
            s.tweeter_cutout < s.tweeter_recess_diameter,
            f"Tweeter cutout ({s.tweeter_cutout}) < recess ({s.tweeter_recess_diameter})",
            errors,
        )


def _validate_satellite(s: SatelliteSpec, errors: list):
    _check(s.width > 0, f"width={s.width} deve ser > 0", errors)
    _check(s.height > 0, f"height={s.height} deve ser > 0", errors)
    _check(s.depth > 0, f"depth={s.depth} deve ser > 0", errors)
    _check(s.panel >= 10, f"panel={s.panel} deve ser >= 10 mm", errors)
    _check(s.front >= s.panel, f"front={s.front} deve ser >= panel ({s.panel}) (frente dupla)", errors)

    margin = 10
    _check(
        s.tweeter_center_y - s.tweeter_cutout / 2 >= margin,
        f"Tweeter muito proximo do topo ({s.tweeter_center_y - s.tweeter_cutout / 2:.0f} < {margin})",
        errors,
    )
    _check(
        s.woofer_center_y + s.woofer_cutout / 2 <= s.height - margin,
        f"Woofer muito proximo da base ({s.woofer_center_y + s.woofer_cutout / 2:.0f} > {s.height - margin})",
        errors,
    )
    _check(
        s.tweeter_center_y < s.woofer_center_y,
        f"Tweeter Y ({s.tweeter_center_y}) deve ser acima do woofer Y ({s.woofer_center_y})",
        errors,
    )
    if s.tweeter_recess_depth > 0:
        _check(
            s.tweeter_cutout < s.tweeter_recess_diameter,
            f"Tweeter cutout ({s.tweeter_cutout}) < recess ({s.tweeter_recess_diameter})",
            errors,
        )
    _check(
        s.woofer_cutout < s.woofer_recess_diameter,
        f"Woofer cutout ({s.woofer_cutout}) < recess ({s.woofer_recess_diameter})",
        errors,
    )
    if s.tweeter_recess_depth > 0:
        _check(
            s.tweeter_screw_pcd > s.tweeter_cutout and s.tweeter_screw_pcd < s.tweeter_recess_diameter,
            f"Tweeter PCD ({s.tweeter_screw_pcd}) must be between cutout ({s.tweeter_cutout}) and recess ({s.tweeter_recess_diameter})",
            errors,
        )
    _check(
        s.woofer_screw_pcd > s.woofer_cutout and s.woofer_screw_pcd < s.woofer_recess_diameter,
        f"Woofer PCD ({s.woofer_screw_pcd}) must be between cutout ({s.woofer_cutout}) and recess ({s.woofer_recess_diameter})",
        errors,
    )

    # Driver physical bounds vs cabinet dimensions
    _check(
        s.woofer_center_x - s.woofer_recess_diameter / 2 >= 0 and
        s.woofer_center_x + s.woofer_recess_diameter / 2 <= s.width,
        f"Woofer rebaixo ({s.woofer_recess_diameter} mm) excede a largura da caixa ({s.width} mm)",
        errors,
    )
    _check(
        s.woofer_center_y - s.woofer_recess_diameter / 2 >= 0 and
        s.woofer_center_y + s.woofer_recess_diameter / 2 <= s.height,
        f"Woofer rebaixo ({s.woofer_recess_diameter} mm) excede a altura da caixa ({s.height} mm)",
        errors,
    )
    _check(
        s.tweeter_center_x - s.tweeter_recess_diameter / 2 >= 0 and
        s.tweeter_center_x + s.tweeter_recess_diameter / 2 <= s.width,
        f"Tweeter rebaixo ({s.tweeter_recess_diameter} mm) excede a largura da caixa ({s.width} mm)",
        errors,
    )
    _check(
        s.tweeter_center_y - s.tweeter_recess_diameter / 2 >= 0 and
        s.tweeter_center_y + s.tweeter_recess_diameter / 2 <= s.height,
        f"Tweeter rebaixo ({s.tweeter_recess_diameter} mm) excede a altura da caixa ({s.height} mm)",
        errors,
    )

    has_brace = s.brace_type != "none" and s.brace_quantity > 0
    if has_brace:
        _check(s.brace_width > 0, f"brace_width={s.brace_width} deve ser > 0", errors)
        _check(s.brace_height > 0, f"brace_height={s.brace_height} deve ser > 0", errors)
        _check(
            s.brace_width <= s.internal_depth,
            f"brace_width ({s.brace_width:.0f}) > internal_depth ({s.internal_depth:.0f})",
            errors,
        )
        _check(
            s.brace_height <= s.internal_width,
            f"brace_height ({s.brace_height:.0f}) > internal_width ({s.internal_width:.0f})",
            errors,
        )
        _check(
            s.brace_window_w < s.brace_width,
            f"brace_window_w ({s.brace_window_w}) >= brace_width ({s.brace_width})",
            errors,
        )
        _check(
            s.brace_window_h < s.brace_height,
            f"brace_window_h ({s.brace_window_h}) >= brace_height ({s.brace_height})",
            errors,
        )
        _check(
            0 < s.brace_pos_y1 < s.internal_height,
            f"brace_pos_y1={s.brace_pos_y1} fora de (0, {s.internal_height})",
            errors,
        )
        _check(
            0 < s.brace_pos_y2 < s.internal_height,
            f"brace_pos_y2={s.brace_pos_y2} fora de (0, {s.internal_height})",
            errors,
        )
        _check(
            s.brace_pos_y1 < s.brace_pos_y2,
            f"brace_pos_y1 ({s.brace_pos_y1}) >= brace_pos_y2 ({s.brace_pos_y2})",
            errors,
        )

    vol = s.internal_volume_liters
    if not isinstance(s, AtmosSpec):
        _check(10 < vol < 15, f"Volume interno ({vol:.2f} L) fora da faixa esperada 10-15 L", errors, "WARN")


def _validate_subwoofer(s: SubwooferSpec, errors: list):
    _check(s.width > 0, f"width={s.width} deve ser > 0", errors)
    _check(s.height > 0, f"height={s.height} deve ser > 0", errors)
    _check(s.depth > 0, f"depth={s.depth} deve ser > 0", errors)
    _check(s.panel >= 10, f"panel={s.panel} deve ser >= 10 mm", errors)
    _check(s.front >= s.panel, f"front={s.front} deve ser >= panel ({s.panel}) (frente dupla)", errors)
    if s.has_divider:
        _check(s.divider >= s.panel, f"divider={s.divider} deve ser >= panel ({s.panel}) (divisória dupla)", errors)

    _check(
        s.driver_center_y - s.driver_cutout / 2 >= 10,
        f"Driver muito proximo do topo ({s.driver_center_y - s.driver_cutout / 2:.0f})",
        errors,
    )
    _check(
        s.driver_center_y + s.driver_cutout / 2 <= s.height - 10,
        f"Driver muito proximo da base ({s.driver_center_y + s.driver_cutout / 2:.0f})",
        errors,
    )

    for x in s.driver_centers_x:
        _check(
            x - s.driver_cutout / 2 >= 10,
            f"Driver borda (x={x:.0f}): {x - s.driver_cutout / 2:.0f} < 10",
            errors,
        )
        _check(
            x + s.driver_cutout / 2 <= s.width - 10,
            f"Driver borda (x={x:.0f}): {x + s.driver_cutout / 2:.0f} > {s.width - 10}",
            errors,
        )

    _check(
        s.driver_cutout < s.driver_recess_diameter,
        f"Driver cutout ({s.driver_cutout}) < recess ({s.driver_recess_diameter})",
        errors,
    )
    _check(
        s.driver_screw_pcd > s.driver_cutout and s.driver_screw_pcd < s.driver_recess_diameter,
        f"Driver PCD ({s.driver_screw_pcd}) must be between cutout ({s.driver_cutout}) and recess ({s.driver_recess_diameter})",
        errors,
    )

    # Driver physical bounds vs chamber/cabinet dimensions
    for x in s.driver_centers_x:
        left_lim = 0.0 if not s.has_divider else s.divider / 2
        right_lim = s.width if not s.has_divider else s.width - s.divider / 2
        _check(
            x - s.driver_recess_diameter / 2 >= left_lim - 0.01 and
            x + s.driver_recess_diameter / 2 <= right_lim + 0.01,
            f"Subwoofer em x={x:.0f} (diâmetro/rebaixo {s.driver_recess_diameter} mm) excede os limites do gabinete/câmara",
            errors,
        )
    _check(
        s.driver_center_y - s.driver_recess_diameter / 2 >= 0 and
        s.driver_center_y + s.driver_recess_diameter / 2 <= s.height,
        f"Subwoofer (diâmetro/rebaixo {s.driver_recess_diameter} mm) excede a altura da caixa ({s.height} mm)",
        errors,
    )

    _check(s.brace_width > 0, f"brace_width={s.brace_width} deve ser > 0", errors)
    _check(s.brace_height > 0, f"brace_height={s.brace_height} deve ser > 0", errors)
    _check(
        s.brace_width <= s.internal_depth,
        f"brace_width ({s.brace_width:.0f}) > internal_depth ({s.internal_depth:.0f})",
        errors,
    )
    _check(
        s.brace_height <= s.chamber_width,
        f"brace_height ({s.brace_height:.0f}) > chamber_width ({s.chamber_width:.0f})",
        errors,
    )
    _check(
        s.brace_window_w < s.brace_width,
        f"brace_window_w ({s.brace_window_w}) >= brace_width ({s.brace_width})",
        errors,
    )
    _check(
        s.brace_window_h < s.brace_height,
        f"brace_window_h ({s.brace_window_h}) >= brace_height ({s.brace_height})",
        errors,
    )
    _check(
        0 < s.brace_pos_y1 < s.internal_height,
        f"brace_pos_y1={s.brace_pos_y1:.0f} fora de (0, {s.internal_height:.0f})",
        errors,
    )
    _check(
        0 < s.brace_pos_y2 < s.internal_height,
        f"brace_pos_y2={s.brace_pos_y2:.0f} fora de (0, {s.internal_height:.0f})",
        errors,
    )
    _check(
        s.brace_pos_y1 < s.brace_pos_y2,
        f"brace_pos_y1 ({s.brace_pos_y1:.0f}) >= brace_pos_y2 ({s.brace_pos_y2:.0f})",
        errors,
    )

    cw = s.chamber_width
    if s.has_divider:
        _check(
            abs(cw * 2 + s.divider - s.internal_width) < 1,
            f"Camaras: {cw:.0f}*2 + {s.divider} = {cw*2+s.divider:.0f} != internal_width {s.internal_width:.0f}",
            errors,
        )

    # Window braces must lie fully inside the internal cavity (front-to-back).
    # Catches the old origin bug where a second plate landed inside the front panel.
    if s.brace_type == "window" and s.brace_quantity > 0:
        from structural.braces import subwoofer_braces

        plates = subwoofer_braces(s)
        front_inner = (s.panel - s.front) / 2 + s.internal_depth / 2
        back_inner = (s.panel - s.front) / 2 - s.internal_depth / 2
        for p in plates:
            _check(
                p.cx + p.dx / 2 <= front_inner + 1e-6 and p.cx - p.dx / 2 >= back_inner - 1e-6,
                f"Window brace em cx={p.cx:.1f} fora da cavidade interna [{back_inner:.1f}, {front_inner:.1f}] mm — "
                "ajuste brace_strategy/brace_custom_fractions",
                errors,
            )

    vol = s.internal_volume_liters_per_chamber
    _check(25 < vol < 35, f"Volume por camara ({vol:.2f} L) fora da faixa 25-35 L", errors, "WARN")


def validate_cabinet(cab: Cabinet) -> list[ValidationError]:
    errors = []
    for p in cab.panels:
        _check(p.width > 0, f"Painel {p.name}: width={p.width} deve ser > 0", errors)
        _check(p.height > 0, f"Painel {p.name}: height={p.height} deve ser > 0", errors)
        _check(p.thickness > 0, f"Painel {p.name}: thickness={p.thickness} deve ser > 0", errors)
        _check(
            p.width >= p.thickness * 2,
            f"Painel {p.name}: width ({p.width}) < 2*thickness ({p.thickness*2})",
            errors,
            "WARN",
        )
        _check(
            p.height >= p.thickness * 2,
            f"Painel {p.name}: height ({p.height}) < 2*thickness ({p.thickness*2})",
            errors,
            "WARN",
        )
    return errors


def run_all(spec) -> list[ValidationError]:
    errors = validate_spec(spec)
    try:
        from core.cabinet import Cabinet
        if isinstance(spec, AtmosSpec):
            from models.atmos import AtmosCabinet
            cab = AtmosCabinet(spec=spec)
        elif isinstance(spec, SatelliteSpec):
            from models.satellite import SatelliteCabinet
            cab = SatelliteCabinet()
        elif isinstance(spec, SubwooferSpec):
            from models.subwoofer import SubwooferCabinet
            cab = SubwooferCabinet()
        errors.extend(validate_cabinet(cab))
    except Exception as e:
        errors.append(ValidationError(f"Erro ao validar cabinet: {e}", "WARN"))
    return errors


def report(errors: list[ValidationError]) -> str:
    if not errors:
        return "VALIDACAO: Todas as verificacoes passaram. Nenhum erro encontrado."
    lines = ["VALIDACAO:", "=" * 60]
    errs = [e for e in errors if e.severity == "ERROR"]
    warns = [e for e in errors if e.severity == "WARN"]
    for e in errs:
        lines.append(str(e))
    for e in warns:
        lines.append(str(e))
    lines.append("-" * 60)
    lines.append(f"Total: {len(errors)} | Erros: {len(errs)} | Avisos: {len(warns)}")
    return "\n".join(lines)
