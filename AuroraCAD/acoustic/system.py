"""Resposta combinada do sistema completo (satélites + subwoofer).

Combina as respostas individuais de cada módulo com um crossover passivo
(Linkwitz-Riley 2ª ordem, 24 dB/oct) para gerar a curva de resposta
global do sistema 2.1.

Inclui cálculo de equalização gráfica com número configurável de bandas
(15, 21, 25 ou 31 faixas) para equalizadores gráficos variados.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from acoustic.calculations import (
    DriverTS, EnclosureResult, sealed_box, frequency_response,
)


# ── Bandas ISO 266 — frequências padrão por número de faixas ────────────────

# 31 bandas (1/3 de oitava) — padrão completo
_31_BANDS_HZ: list[float] = [
    20, 25, 31.5, 40, 50, 63, 80, 100, 125, 160,
    200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600,
    2000, 2500, 3150, 4000, 5000, 6300, 8000, 10000, 12500, 16000,
    20000,
]

# 25 bandas (1/3 de oitava, subset)
_25_BANDS_HZ: list[float] = [
    25, 40, 63, 100, 160, 200, 250, 400, 500, 630,
    800, 1000, 1250, 1600, 2000, 2500, 3150, 4000, 5000, 6300,
    8000, 10000, 12500, 16000, 20000,
]

# 21 bandas (1/3 de oitava, subset)
_21_BANDS_HZ: list[float] = [
    25, 40, 63, 100, 160, 250, 400, 630, 1000, 1600,
    2000, 2500, 3150, 4000, 5000, 6300, 8000, 10000, 12500, 16000, 20000,
]

# 15 bandas (1/2 de oitava)
_15_BANDS_HZ: list[float] = [
    25, 40, 63, 100, 160, 250, 400, 630, 1000, 1600,
    2500, 4000, 6300, 10000, 16000,
]

# Mapeamento: número de bandas → lista de frequências
BAND_PRESETS: dict[int, list[float]] = {
    15: _15_BANDS_HZ,
    21: _21_BANDS_HZ,
    25: _25_BANDS_HZ,
    31: _31_BANDS_HZ,
}

# Larguras de banda típicas (Hz) por número de faixas (útil para visualização)
BANDWIDTH_HZ: dict[int, float] = {
    15: 0.5,   # 1/2 oitava
    21: 0.33,
    25: 0.33,
    31: 0.33,  # 1/3 oitava
}


def get_band_frequencies(num_bands: int) -> list[float]:
    """Retorna as frequências centrais das faixas do equalizador.

    Suporta 15, 21, 25 e 31 bandas. Para valores não suportados,
    usa o preset mais próximo.

    Args:
        num_bands: Número desejado de faixas.

    Returns:
        Lista de frequências centrais (Hz) ordenada.
    """
    if num_bands in BAND_PRESETS:
        return list(BAND_PRESETS[num_bands])

    # Encontrar o preset mais próximo
    available = sorted(BAND_PRESETS.keys())
    closest = min(available, key=lambda x: abs(x - num_bands))
    return list(BAND_PRESETS[closest])


def get_band_label(freq: float) -> str:
    """Gera label legível para uma frequência.

    Exemplos: 1000 → '1k', 1250 → '1.25k', 200 → '200'.
    """
    if freq >= 1000:
        khz = freq / 1000
        if khz == int(khz):
            return f"{int(khz)}k"
        return f"{khz:.1f}k"
    return f"{freq:.0f}"


# ── Filtro Linkwitz-Riley ──────────────────────────────────────────────────

def linkwitz_riley_lp(f: float, fc: float, order: int = 2) -> float:
    """Ganho do filtro passa-baixa Linkwitz-Riley de ordem `order` (dB).

    LR2 (2ª ordem, 24 dB/oct no sistema completo):
        |H_lp(f)|² = 1 / (1 + (f/fc)^(2·order))
    """
    ratio = f / fc if fc > 0 else 0
    h2 = 1.0 / (1.0 + ratio ** (2 * order))
    return 10 * math.log10(h2) if h2 > 0 else -200.0


def linkwitz_riley_hp(f: float, fc: float, order: int = 2) -> float:
    """Ganho do filtro passa-alta Linkwitz-Riley de ordem `order` (dB).

    LR2 (2ª ordem, 24 dB/oct no sistema completo):
        |H_hp(f)|² = 1 / (1 + (fc/f)^(2·order))
    """
    if f <= 0:
        return -200.0
    ratio = fc / f if fc > 0 else 0
    h2 = 1.0 / (1.0 + ratio ** (2 * order))
    return 10 * math.log10(h2) if h2 > 0 else -200.0


# ── Resposta do sistema ────────────────────────────────────────────────────

@dataclass
class SystemResponse:
    """Resposta combinada de um sistema 2.1 (satélites + subwoofer).

    Cada módulo (satélite, subwoofer) é modelado como uma caixa selada.
    O crossoverLR define a divisão: satélites recebem passa-alta, sub
    recebe passa-baixa.
    """

    satellite: EnclosureResult | None = None
    subwoofer: EnclosureResult | None = None
    crossover_hz: float = 80.0
    crossover_order: int = 2  # LR2 = 24 dB/oct

    # Resultado
    curve: list[tuple[float, float]] = field(default_factory=list)
    sat_curve: list[tuple[float, float]] = field(default_factory=list)
    sub_curve: list[tuple[float, float]] = field(default_factory=list)

    # Sensibilidade relativa (dB de offset entre sat e sub)
    sub_sensitivity_offset: float = 0.0  # sub típico 3-6 dB mais eficiente


def compute_system_response(
    satellite: EnclosureResult | None = None,
    subwoofer: EnclosureResult | None = None,
    crossover_hz: float = 80.0,
    crossover_order: int = 2,
    sub_sensitivity_offset: float = 0.0,
    f_start: float = 20.0,
    f_end: float = 20000.0,
    points: int = 300,
) -> SystemResponse:
    """Calcula a resposta combinada do sistema.

    A resposta em dB de cada módulo é somada linearmente (domínio da potência):
        H_sys² = H_sat² + H_sub²

    O crossover LR2 é aplicado como filtro multiplicativo:
        sat_receive = HP(f, fc)
        sub_receive = LP(f, fc)
    """
    result = SystemResponse(
        satellite=satellite,
        subwoofer=subwoofer,
        crossover_hz=crossover_hz,
        crossover_order=crossover_order,
        sub_sensitivity_offset=sub_sensitivity_offset,
    )

    # Gerar respostas individuais se não fornecidas
    if satellite is not None and not satellite.curve:
        satellite.curve = frequency_response(satellite, f_start=20, f_end=20000, points=300)
    if subwoofer is not None and not subwoofer.curve:
        subwoofer.curve = frequency_response(subwoofer, f_start=20, f_end=20000, points=300)

    def _interp(curve: list[tuple[float, float]], freq: float) -> float:
        """Interpola logarítmica do valor dB em uma curva."""
        if not curve:
            return -200.0
        if freq <= curve[0][0]:
            return curve[0][1]
        if freq >= curve[-1][0]:
            return curve[-1][1]
        for i in range(len(curve) - 1):
            f1, db1 = curve[i]
            f2, db2 = curve[i + 1]
            if f1 <= freq <= f2:
                t = (math.log(freq) - math.log(f1)) / (math.log(f2) - math.log(f1))
                return db1 + t * (db2 - db1)
        return -200.0

    combined: list[tuple[float, float]] = []
    sat_out: list[tuple[float, float]] = []
    sub_out: list[tuple[float, float]] = []

    for i in range(points):
        f = f_start * (f_end / f_start) ** (i / (points - 1))

        # Ganho do crossover
        hp_db = linkwitz_riley_hp(f, crossover_hz, crossover_order)
        lp_db = linkwitz_riley_lp(f, crossover_hz, crossover_order)

        # Resposta de cada módulo (dB)
        sat_db = _interp(satellite.curve, f) if satellite else -200.0
        sub_db = _interp(subwoofer.curve, f) if subwoofer else -200.0

        # Aplicar crossover e sensibilidade
        sat_eff = sat_db + hp_db
        sub_eff = sub_db + lp_db + sub_sensitivity_offset

        # Converter para potência e somar
        sat_w = 10 ** (sat_eff / 10)
        sub_w = 10 ** (sub_eff / 10)
        total_w = sat_w + sub_w
        total_db = 10 * math.log10(total_w) if total_w > 0 else -200.0

        combined.append((round(f, 1), round(total_db, 2)))
        sat_out.append((round(f, 1), round(sat_eff, 2)))
        sub_out.append((round(f, 1), round(sub_eff, 2)))

    result.curve = combined
    result.sat_curve = sat_out
    result.sub_curve = sub_out
    return result


# ── Equalização gráfica (nº configurável de bandas) ─────────────────────────

@dataclass
class GraphicEQBand:
    """Uma faixa do equalizador gráfico."""
    frequency_hz: float
    label: str
    gain_db: float = 0.0  # Ajuste recomendado (dB)


@dataclass
class GraphicEQResult:
    """Resultado do cálculo de equalização gráfico."""
    bands: list[GraphicEQBand] = field(default_factory=list)
    num_bands: int = 31
    target_label: str = ""
    system_curve: list[tuple[float, float]] = field(default_factory=list)
    target_curve: list[tuple[float, float]] = field(default_factory=list)
    error_before_rms: float = 0.0
    error_after_rms: float = 0.0


def compute_graphic_eq(
    system_response: SystemResponse,
    target_curve: list[tuple[float, float]] | None = None,
    target_label: str = "Flat",
    num_bands: int = 31,
) -> GraphicEQResult:
    """Calcula ajustes de equalização gráfica para o número de bandas especificado.

    Para cada faixa, compara a resposta do sistema com a curva alvo.
    A diferença é o ganho necessário naquela faixa.

    Args:
        system_response: Resposta combinada do sistema.
        target_curve: Curva alvo em (freq, dB). Se None, usa flat (0 dB).
        target_label: Nome da curva alvo.
        num_bands: Número de bandas do equalizador (15, 21, 25 ou 31).

    Returns:
        GraphicEQResult com os ajustes de ganho.
    """
    bands_hz = get_band_frequencies(num_bands)
    result = GraphicEQResult(target_label=target_label, num_bands=num_bands)

    def _interp_curve(curve: list[tuple[float, float]], freq: float) -> float:
        if not curve:
            return 0.0
        if freq <= curve[0][0]:
            return curve[0][1]
        if freq >= curve[-1][0]:
            return curve[-1][1]
        for i in range(len(curve) - 1):
            f1, db1 = curve[i]
            f2, db2 = curve[i + 1]
            if f1 <= freq <= f2:
                t = (math.log(freq) - math.log(f1)) / (math.log(f2) - math.log(f1)) if f2 != f1 else 0
                return db1 + t * (db2 - db1)
        return 0.0

    # Normalizar a curva do sistema para 0 dB em 1 kHz
    ref_db = _interp_curve(system_response.curve, 1000.0)
    normalized = [(f, db - ref_db) for f, db in system_response.curve]

    # Gerar curva alvo flat se não fornecida
    if target_curve is None:
        target_curve = [(bands_hz[0], 0.0), (bands_hz[-1], 0.0)]

    error_sq_before = 0.0
    error_sq_after = 0.0

    for freq in bands_hz:
        sys_db = _interp_curve(normalized, freq)
        tgt_db = _interp_curve(target_curve, freq)

        gain_needed = tgt_db - sys_db
        # Arredondar para 0.5 dB (passo típico de equalizador gráfico)
        gain_rounded = round(gain_needed * 2) / 2

        band = GraphicEQBand(
            frequency_hz=freq,
            label=get_band_label(freq),
            gain_db=gain_rounded,
        )
        result.bands.append(band)

        # Erro quadrático (antes e depois do EQ)
        error_sq_before += (sys_db - tgt_db) ** 2
        error_sq_after += (sys_db + gain_rounded - tgt_db) ** 2

    n = len(bands_hz)
    result.error_before_rms = math.sqrt(error_sq_before / n) if n else 0
    result.error_after_rms = math.sqrt(error_sq_after / n) if n else 0
    result.system_curve = normalized
    result.target_curve = target_curve

    return result


# ── Curvas alvo para o equalizador gráfico ──────────────────────────────────
# As curvas são calculadas dinamicamente para qualquer conjunto de frequências.

def _target_flat(bands_hz: list[float]) -> list[tuple[float, float]]:
    """Resposta plana (0 dB em todas as faixas)."""
    return [(f, 0.0) for f in bands_hz]


def _target_harman(bands_hz: list[float]) -> list[tuple[float, float]]:
    """Curva Harman target para sistema 2.1 (aproximação).

    A curva Harman é o padrão ouro para resposta de sala: leve
    rolloff de baixas (~+4 dB em 40 Hz), plano em médias, rolloff suave
    de altas (-2 dB em 10 kHz, -4 dB em 20 kHz).
    """
    pts = []
    for f in bands_hz:
        if f < 60:
            db = 4.0 * (1 - f / 60)
        elif f < 1000:
            db = 0.0
        elif f < 4000:
            db = -2.0 * (math.log10(f / 1000) / math.log10(4))
        else:
            db = -2.0 - 2.0 * (math.log10(f / 4000) / math.log10(5))
        pts.append((f, round(db, 1)))
    return pts


def _target_home_theater(bands_hz: list[float]) -> list[tuple[float, float]]:
    """Curva Home Theater (bass boost suave, plana em médias, altas rolloff)."""
    pts = []
    for f in bands_hz:
        if f < 40:
            db = 3.0
        elif f < 100:
            db = 3.0 * (1 - (f - 40) / 60) if f < 100 else 0.0
        elif f < 2000:
            db = 0.0
        elif f < 10000:
            db = -3.0 * (math.log10(f / 2000) / math.log10(5))
        else:
            db = -3.0
        pts.append((f, round(db, 1)))
    return pts


def _target_bright(bands_hz: list[float]) -> list[tuple[float, float]]:
    """Curva brilhante (+2 dB em altas, -1 dB em baixas)."""
    pts = []
    for f in bands_hz:
        if f < 100:
            db = -1.0
        elif f < 2000:
            db = 0.0
        elif f < 8000:
            db = 2.0 * (math.log10(f / 2000) / math.log10(4))
        else:
            db = 2.0
        pts.append((f, round(db, 1)))
    return pts


def _target_warm(bands_hz: list[float]) -> list[tuple[float, float]]:
    """Curva quente (+3 dB em baixas, -1 dB em altas)."""
    pts = []
    for f in bands_hz:
        if f < 200:
            db = 3.0 * (1 - f / 200)
        elif f < 1000:
            db = 0.0
        elif f > 4000:
            db = -1.0
        else:
            db = -1.0 * (math.log10(f / 1000) / math.log10(4))
        pts.append((f, round(db, 1)))
    return pts


def get_target_curve(target_key: str, num_bands: int = 31) -> list[tuple[float, float]]:
    """Retorna a curva alvo especificada para o número de bandas.

    Args:
        target_key: Chave da curva ('flat', 'harman', 'home_theater', 'bright', 'warm').
        num_bands: Número de bandas do equalizador.

    Returns:
        Lista de (freq, dB) para o número de bandas especificado.
    """
    bands_hz = get_band_frequencies(num_bands)
    generators = {
        "flat": _target_flat,
        "harman": _target_harman,
        "home_theater": _target_home_theater,
        "bright": _target_bright,
        "warm": _target_warm,
    }
    gen = generators.get(target_key, _target_flat)
    return gen(bands_hz)


GRAPHIC_EQ_TARGETS: dict[str, str] = {
    "flat": "Flat (Plana)",
    "harman": "Harman (Padrão ouro)",
    "home_theater": "Home Theater (Bass boost)",
    "bright": "Brilhante (Altas realçadas)",
    "warm": "Quente (Baixas realçadas)",
}
