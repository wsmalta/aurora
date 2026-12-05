"""Módulo de equalização paramétrica (PEQ) — AuroraCAD.

Gera filtros PEQ (Peaking/Parametric EQ) para corrigir a resposta de frequência
de um sistema de caixa acústica, aproximando-a de uma curva alvo.

Inspirado no REW (Room EQ Wizard), mas integrado ao pipeline de design do Aurora:
  - Importa dados medidos (CSV/REW)
  - Compara com resposta teórica ou alvo
  - Detecta picos/depressões e gera filtros PK
  - Exporta no formato REW (.txt), miniDSP (.csv) ou texto genérico

Filtros suportados:
  PK  — Peaking (Bell)     : ganho, frequência, Q
  LS  — Low Shelf          : ganho, frequência, Q
  HS  — High Shelf         : ganho, frequência, Q
  AP  — All Pass           : frequência, Q (fase apenas)
  LP  — Low Pass           : frequência, Q (suavização)
  HP  — High Pass          : frequência, Q (suavização)
"""

from __future__ import annotations

import csv
import math
import os
from dataclasses import dataclass, field
from enum import Enum
from typing import TextIO


# ── Tipos de filtro ─────────────────────────────────────────────────────────

class FilterType(Enum):
    PK = "PK"       # Peaking (bell)
    LS = "LS"       # Low Shelf
    HS = "HS"       # High Shelf
    AP = "AP"       # All Pass
    LP = "LP"       # Low Pass
    HP = "HP"       # High Pass
    NONE = "None"   # Inativo

    @classmethod
    def from_rew(cls, s: str) -> "FilterType":
        s = s.strip().upper()
        for ft in cls:
            if ft.value.upper() == s:
                return ft
        return cls.NONE


# ── Filtro Paramétrico ──────────────────────────────────────────────────────

@dataclass
class PEQFilter:
    """Um único filtro paramétrico (peaking por padrão)."""
    filter_type: FilterType = FilterType.PK
    frequency_hz: float = 1000.0
    gain_db: float = 0.0
    q: float = 1.0
    enabled: bool = True

    @property
    def is_active(self) -> bool:
        return self.enabled and self.filter_type != FilterType.NONE and abs(self.gain_db) > 0.01

    def magnitude_at(self, f: float) -> float:
        """Magnitude do filtro (dB) na frequência f.

        Peaking EQ (2ª ordem):
          |H(f)|² = (f²·Q² + (f·fc·gain_lin)²) / (f²·Q² + (fc²·gain_lin)²)
          Onde gain_lin = 10^(gain/40) para normalização.

        Simplificação via fórmula padrão de peaking EQ:
          A = 10^(gain/40)
          |H(f)|² = 1 + (A²-1) / (1 + Q²·(f/fc - fc/f)²)
        """
        if not self.is_active:
            return 0.0

        fc = self.frequency_hz
        if fc <= 0 or f <= 0:
            return 0.0

        if self.filter_type == FilterType.PK:
            a = 10.0 ** (self.gain_db / 40.0)
            ratio = f / fc - fc / f
            denom = 1.0 + self.q ** 2 * ratio ** 2
            h2 = 1.0 + (a ** 2 - 1.0) / denom if denom > 0 else 1.0
            return 10.0 * math.log10(max(h2, 1e-20))

        elif self.filter_type == FilterType.LS:
            a = 10.0 ** (self.gain_db / 40.0)
            ratio = f / fc
            denom = 1.0 + (a ** 0.5 / self.q) ** 2 * (1.0 / ratio - ratio) ** 2 if ratio > 0 else 1.0
            h2 = a ** 2 * (1.0 + (1.0 / (a ** 2) - 1.0) / denom) if denom > 0 else a ** 2
            return 10.0 * math.log10(max(h2, 1e-20))

        elif self.filter_type == FilterType.HS:
            a = 10.0 ** (self.gain_db / 40.0)
            ratio = f / fc
            denom = 1.0 + (a ** 0.5 / self.q) ** 2 * (ratio - 1.0 / ratio) ** 2 if ratio > 0 else 1.0
            h2 = a ** 2 * (1.0 + (1.0 / (a ** 2) - 1.0) / denom) if denom > 0 else a ** 2
            return 10.0 * math.log10(max(h2, 1e-20))

        elif self.filter_type == FilterType.HP:
            f_ratio = fc / f if f > 0 else 100.0
            denom = 1.0 + (f_ratio / self.q) ** 2
            h2 = f_ratio ** 2 / denom if denom > 0 else 0.0
            return 10.0 * math.log10(max(h2, 1e-20))

        elif self.filter_type == FilterType.LP:
            f_ratio = f / fc if fc > 0 else 0.01
            denom = 1.0 + (f_ratio / self.q) ** 2
            h2 = 1.0 / denom if denom > 0 else 0.0
            return 10.0 * math.log10(max(h2, 1e-20))

        return 0.0


# ── Curvas alvo ──────────────────────────────────────────────────────────────

@dataclass
class TargetCurve:
    """Curva alvo de resposta de frequência."""
    name: str
    description: str
    # Pontos (frequência_hz, ganho_db) — resposta alvo normalizada
    points: list[tuple[float, float]]

    def gain_at(self, freq_hz: float) -> float:
        """Interpola o ganho alvo na frequência dada (log-interpolação)."""
        pts = sorted(self.points, key=lambda p: p[0])
        if freq_hz <= pts[0][0]:
            return pts[0][1]
        if freq_hz >= pts[-1][0]:
            return pts[-1][1]
        for i in range(len(pts) - 1):
            f0, g0 = pts[i]
            f1, g1 = pts[i + 1]
            if f0 <= freq_hz <= f1:
                if f1 <= 0 or f0 <= 0:
                    return g0
                t = math.log(freq_hz / f0) / math.log(f1 / f0)
                return g0 + (g1 - g0) * t
        return pts[-1][1]


# Curvas alvo padrão (normalizadas a 0 dB em 1 kHz)
TARGET_CURVES: dict[str, TargetCurve] = {}


def _register_default_curves() -> None:
    """Registra as curvas alvo padrão."""
    TARGET_CURVES["flat"] = TargetCurve(
        name="Flat (Plana)",
        description="Resposta plana — ideal para monitoração e masterização",
        points=[
            (20, 0.0), (50, 0.0), (100, 0.0), (200, 0.0),
            (500, 0.0), (1000, 0.0), (2000, 0.0), (5000, 0.0),
            (10000, 0.0), (20000, 0.0),
        ],
    )
    TARGET_CURVES["harman"] = TargetCurve(
        name="Harman Target",
        description="Curva Harman — referência para audição em sala ( gradual rise em baixas)",
        points=[
            (20, 6.0), (30, 5.0), (50, 4.0), (80, 3.0),
            (100, 2.5), (150, 2.0), (200, 1.5), (300, 1.0),
            (500, 0.5), (1000, 0.0), (2000, -0.5), (3000, -1.0),
            (5000, -2.0), (8000, -3.0), (10000, -3.5), (15000, -5.0),
            (20000, -7.0),
        ],
    )
    TARGET_CURVES["house"] = TargetCurve(
        name="House Curve",
        description="Curva com roll-off suave — ouvintes preference em sala",
        points=[
            (20, 4.0), (30, 3.5), (50, 3.0), (80, 2.5),
            (100, 2.0), (200, 1.5), (500, 0.5), (1000, 0.0),
            (2000, -0.5), (5000, -1.5), (10000, -3.0), (20000, -6.0),
        ],
    )
    TARGET_CURVES["ht"] = TargetCurve(
        name="Home Theater",
        description="Curva para home theater — graves ênfase, agudos levemente rolloff",
        points=[
            (20, 8.0), (30, 7.0), (50, 5.0), (80, 3.5),
            (100, 3.0), (150, 2.0), (200, 1.5), (300, 1.0),
            (500, 0.5), (1000, 0.0), (2000, -0.5), (3000, -0.5),
            (5000, -1.0), (8000, -2.0), (10000, -3.0), (15000, -5.0),
            (20000, -8.0),
        ],
    )
    TARGET_CURVES["bass_boost"] = TargetCurve(
        name="Bass Boost",
        description="Graves reforçados — eletrônica, party",
        points=[
            (20, 10.0), (30, 8.0), (50, 6.0), (80, 4.0),
            (100, 3.0), (150, 2.0), (200, 1.0), (300, 0.5),
            (500, 0.0), (1000, 0.0), (2000, 0.0), (5000, 0.0),
            (10000, 0.0), (20000, 0.0),
        ],
    )
    TARGET_CURVES["bright"] = TargetCurve(
        name="Bright",
        description="Agudos reforçados — detail, jazz",
        points=[
            (20, 0.0), (50, 0.0), (100, 0.0), (200, 0.0),
            (500, 0.0), (1000, 0.0), (2000, 1.0), (3000, 2.0),
            (5000, 3.0), (8000, 3.5), (10000, 3.0), (15000, 2.0),
            (20000, 0.0),
        ],
    )


_register_default_curves()


# ── Resposta de frequência ──────────────────────────────────────────────────

@dataclass
class FrequencyResponse:
    """Resposta de frequência (dados medidos ou calculados)."""
    label: str
    data: list[tuple[float, float]] = field(default_factory=list)  # (Hz, dB)
    sample_count: int = 0

    def __post_init__(self) -> None:
        self.sample_count = len(self.data)

    @property
    def freq_min(self) -> float:
        return self.data[0][0] if self.data else 20.0

    @property
    def freq_max(self) -> float:
        return self.data[-1][0] if self.data else 20000.0

    @property
    def db_range(self) -> tuple[float, float]:
        if not self.data:
            return (0.0, 0.0)
        dbs = [d for _, d in self.data]
        return (min(dbs), max(dbs))

    def db_at(self, freq_hz: float) -> float:
        """Interpola o dB na frequência (log-interpolação linear)."""
        if not self.data:
            return 0.0
        pts = self.data
        if freq_hz <= pts[0][0]:
            return pts[0][1]
        if freq_hz >= pts[-1][0]:
            return pts[-1][1]
        for i in range(len(pts) - 1):
            f0, d0 = pts[i]
            f1, d1 = pts[i + 1]
            if f0 <= freq_hz <= f1:
                if f1 <= 0 or f0 <= 0:
                    return d0
                t = math.log(freq_hz / f0) / math.log(f1 / f0)
                return d0 + (d1 - d0) * t
        return pts[-1][1]


# ── Importação de dados ──────────────────────────────────────────────────────

def import_rew_text(filepath: str) -> FrequencyResponse:
    """Importa dados medidos no formato REW (.txt).

    Formato esperado:
      Filter Settings file
      ...
      Filter  1: ON  PK  Fc  50.90 Hz  Gain -19.60 dB  Q  2.389
      ...

    Ou formato de medição REW (colunas: Frequency, dB):
      Frequency (Hz),SPL (dB)
      20.0,75.3
      21.0,76.1
      ...
    """
    data: list[tuple[float, float]] = []
    label = os.path.splitext(os.path.basename(filepath))[0]

    with open(filepath, "r", encoding="utf-8", errors="replace") as f:
        lines = f.readlines()

    # Detecta formato: filtro ou medição
    is_filter_format = False
    for line in lines[:20]:
        if "Filter" in line and "Fc" in line:
            is_filter_format = True
            break

    if is_filter_format:
        # Formato de filtros REW — não é dado medido, é configuração de EQ
        # Retorna vazio (o importador de filtros separado cuida disso)
        return FrequencyResponse(label=label, data=[])

    # Formato de medição: tenta CSV padrão
    for line in lines:
        line = line.strip()
        if not line or line.startswith(("#", "Freq", "f ", "Frequency")):
            continue
        parts = line.replace(",", " ").split()
        if len(parts) >= 2:
            try:
                freq = float(parts[0])
                db = float(parts[1])
                if freq > 0:
                    data.append((freq, db))
            except (ValueError, IndexError):
                continue

    data.sort(key=lambda p: p[0])
    return FrequencyResponse(label=label, data=data)


def import_csv(filepath: str) -> FrequencyResponse:
    """Importa CSV genérico (coluna 1: freq Hz, coluna 2: dB)."""
    data: list[tuple[float, float]] = []
    label = os.path.splitext(os.path.basename(filepath))[0]

    with open(filepath, "r", encoding="utf-8", errors="replace") as f:
        reader = csv.reader(f)
        for row in reader:
            if len(row) < 2:
                continue
            try:
                freq = float(row[0].strip())
                db = float(row[1].strip())
                if freq > 0:
                    data.append((freq, db))
            except (ValueError, IndexError):
                continue

    data.sort(key=lambda p: p[0])
    return FrequencyResponse(label=label, data=data)


def import_rew_filters(filepath: str) -> list[PEQFilter]:
    """Importa filtros PEQ de um arquivo REW (.txt).

    Procura por linhas no formato:
      Filter  N: ON  PK  Fc  XXX.X Hz  Gain  XX.XX dB  Q  X.XXX
    """
    filters: list[PEQFilter] = []

    with open(filepath, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line.startswith("Filter"):
                continue

            # Parse: "Filter  1: ON  PK       Fc   50.90 Hz  Gain -19.60 dB  Q  2.389"
            parts = line.split()
            if len(parts) < 6:
                continue

            # Encontra tipo do filtro
            ft = FilterType.NONE
            for p in parts:
                if p.upper() in ("PK", "LS", "HS", "AP", "LP", "HP"):
                    ft = FilterType(p.upper())
                    break

            if ft == FilterType.NONE or "None" in line:
                continue

            # Extrai Fc, Gain, Q
            freq = gain = q = None
            for i, p in enumerate(parts):
                if p == "Fc" and i + 1 < len(parts):
                    try:
                        freq = float(parts[i + 1])
                    except ValueError:
                        pass
                elif p == "Gain" and i + 1 < len(parts):
                    try:
                        gain = float(parts[i + 1])
                    except ValueError:
                        pass
                elif p == "Q" and i + 1 < len(parts):
                    try:
                        q = float(parts[i + 1])
                    except ValueError:
                        pass

            if freq is not None and gain is not None and q is not None:
                filters.append(PEQFilter(
                    filter_type=ft,
                    frequency_hz=freq,
                    gain_db=gain,
                    q=q,
                    enabled=True,
                ))

    return filters


# ── Detecção de picos e depressões ──────────────────────────────────────────

@dataclass
class PeakInfo:
    """Informação sobre um pico ou depressão na resposta."""
    freq_hz: float
    deviation_db: float  # positivo = pico, negativo = depressão
    width_hz: float      # largura estimada a -3 dB do pico
    prominence_db: float


def _smooth_data(
    data: list[tuple[float, float]],
    window: int = 3,
) -> list[tuple[float, float]]:
    """Suavização por média móvel (log-espaçada)."""
    if len(data) <= window:
        return list(data)
    result = []
    half = window // 2
    for i in range(len(data)):
        lo = max(0, i - half)
        hi = min(len(data), i + half + 1)
        avg_db = sum(d for _, d in data[lo:hi]) / (hi - lo)
        result.append((data[i][0], round(avg_db, 2)))
    return result


def _compute_deviations(
    response: FrequencyResponse,
    target: TargetCurve,
) -> list[tuple[float, float]]:
    """Computa desvio (Hz, dB) = resposta - alvo em pontos log-espaçados."""
    if not response.data:
        return []
    deviations: list[tuple[float, float]] = []
    for freq, db in response.data:
        target_db = target.gain_at(freq)
        deviations.append((freq, db - target_db))
    return deviations


def _find_deviation_regions(
    deviations: list[tuple[float, float]],
    threshold_db: float = 1.0,
) -> list[list[tuple[float, float]]]:
    """Encontra regiões contíguas onde |desvio| > threshold.

    Retorna lista de regiões, cada uma sendo uma lista de (freq, dev).
    """
    regions: list[list[tuple[float, float]]] = []
    current_region: list[tuple[float, float]] = []

    for freq, dev in deviations:
        if abs(dev) >= threshold_db:
            current_region.append((freq, dev))
        else:
            if current_region:
                regions.append(current_region)
                current_region = []
    if current_region:
        regions.append(current_region)

    return regions


def _region_to_peak(region: list[tuple[float, float]]) -> PeakInfo:
    """Converte uma região de desvio em um PeakInfo."""
    # Encontra o ponto de maior desvio absoluto
    worst = max(region, key=lambda p: abs(p[1]))
    freq, dev = worst

    # Largura da região
    width = region[-1][0] - region[0][0] if len(region) > 1 else 100.0

    # Prominência: desvio absoluto do pico
    prominence = abs(dev)

    return PeakInfo(
        freq_hz=round(freq, 1),
        deviation_db=round(dev, 2),
        width_hz=round(width, 1),
        prominence_db=round(prominence, 2),
    )


def detect_peaks(
    response: FrequencyResponse,
    target: TargetCurve,
    min_prominence_db: float = 1.0,
    smooth_window: int = 5,
) -> list[PeakInfo]:
    """Detecta regiões de desvio na resposta em relação à curva alvo.

    Algoritmo dual:
      1. Detecção por regiões (para curvas suaves/respostas teóricas)
      2. Detecção por picos locais (para dados medidos com resonâncias)

    Retorna lista de PeakInfo ordenada por prominência (maior primeiro).
    """
    if not response.data:
        return []

    # Suaviza a resposta
    smoothed = _smooth_data(response.data, smooth_window)

    # Calcula desvios
    deviations = _compute_deviations(
        FrequencyResponse(label="smoothed", data=smoothed),
        target,
    )

    peaks: list[PeakInfo] = []

    # 1. Detecção por regiões (curvas suaves)
    regions = _find_deviation_regions(deviations, min_prominence_db)
    for region in regions:
        peak = _region_to_peak(region)
        if peak.prominence_db >= min_prominence_db:
            peaks.append(peak)

    # 2. Detecção por picos locais (dados medidos)
    for i in range(1, len(deviations) - 1):
        f_prev, d_prev = deviations[i - 1]
        f_curr, d_curr = deviations[i]
        f_next, d_next = deviations[i + 1]

        # Pico local (máximo)
        if d_curr > d_prev and d_curr > d_next and d_curr > min_prominence_db:
            half_level = d_curr - 3.0
            width_lo, width_hi = f_prev, f_next
            for j in range(i - 1, -1, -1):
                if deviations[j][1] < half_level:
                    width_lo = deviations[j][0]
                    break
            for j in range(i + 1, len(deviations)):
                if deviations[j][1] < half_level:
                    width_hi = deviations[j][0]
                    break
            width = max(width_hi - width_lo, 10.0)
            prominence = d_curr - min(d_prev, d_next)

            # Evita duplicatas com regiões já detectadas
            freq_str = f"{f_curr:.0f}"
            if not any(abs(p.freq_hz - f_curr) < 10 for p in peaks):
                peaks.append(PeakInfo(
                    freq_hz=f_curr,
                    deviation_db=round(d_curr, 2),
                    width_hz=round(width, 1),
                    prominence_db=round(prominence, 2),
                ))

        # Depressão local (mínimo)
        elif d_curr < d_prev and d_curr < d_next and d_curr < -min_prominence_db:
            half_level = d_curr + 3.0
            width_lo, width_hi = f_prev, f_next
            for j in range(i - 1, -1, -1):
                if deviations[j][1] > half_level:
                    width_lo = deviations[j][0]
                    break
            for j in range(i + 1, len(deviations)):
                if deviations[j][1] > half_level:
                    width_hi = deviations[j][0]
                    break
            width = max(width_hi - width_lo, 10.0)
            prominence = max(d_prev, d_next) - d_curr

            if not any(abs(p.freq_hz - f_curr) < 10 for p in peaks):
                peaks.append(PeakInfo(
                    freq_hz=f_curr,
                    deviation_db=round(d_curr, 2),
                    width_hz=round(width, 1),
                    prominence_db=round(prominence, 2),
                ))

    peaks.sort(key=lambda p: p.prominence_db, reverse=True)
    return peaks


# ── Geração de filtros PEQ ──────────────────────────────────────────────────

def _estimate_q_from_width(width_hz: float, center_hz: float) -> float:
    """Estima Q a partir da largura de banda (BW = fc/Q)."""
    if width_hz <= 0 or center_hz <= 0:
        return 1.0
    return round(center_hz / width_hz, 2)


def _freq_to_musical(f: float) -> float:
    """Converte Hz para escala musical (0-120, C4=60)."""
    if f <= 0:
        return 0.0
    return 12.0 * math.log2(f / 440.0) + 69.0


def _snap_to_preferred_freq(freq: float) -> float:
    """Aproxima a frequência para valores preferidos (1/3 oitava)."""
    preferred = [
        20, 25, 31.5, 40, 50, 63, 80, 100, 125, 160,
        200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600,
        2000, 2500, 3150, 4000, 5000, 6300, 8000, 10000, 12500, 16000,
    ]
    return min(preferred, key=lambda p: abs(math.log(p / freq)))


def generate_peq_filters(
    measured: FrequencyResponse,
    target: TargetCurve,
    max_filters: int = 10,
    min_prominence_db: float = 1.0,
    max_gain_db: float = 20.0,
    snap_freq: bool = True,
    smooth_window: int = 5,
    tolerance_db: float = 0.5,
) -> list[PEQFilter]:
    """Gera filtros PEQ para corrigir a resposta medida em relação ao alvo.

    Algoritmo iterativo:
      1. Detecta regiões/picos de desvio
      2. Calcula ganho necessário para corrigir
      3. Estima Q a partir da largura da região
      4. Adiciona o filtro e recalcula a resposta resultante
      5. Repete até atingir o limite ou convergir

    Retorna lista de filtros (máximo `max_filters`).
    """
    if not measured.data:
        return []

    filters: list[PEQFilter] = []

    for iteration in range(max_filters):
        # Constrói resposta atual com filtros já aplicados
        current_data = measured.data
        if filters:
            current_data = _apply_filters_to_response(measured.data, filters)

        # Cria resposta temporária para detecção
        temp_response = FrequencyResponse(label="temp", data=current_data)
        peaks = detect_peaks(temp_response, target, min_prominence_db, smooth_window)

        if not peaks:
            break

        worst = peaks[0]

        # Limita ganho
        gain = -worst.deviation_db  # Inverte: se pico de +5 dB, ganho = -5 dB
        gain = max(-max_gain_db, min(max_gain_db, gain))

        if abs(gain) < tolerance_db:
            break  # Já está dentro da tolerância

        # Estima Q baseado na largura da região
        # Q = fc / BW; para regiões largas, Q mais baixo (filtro amplo)
        # Para regiões estreitas, Q mais alto (filtro apertado)
        if worst.width_hz > 0 and worst.freq_hz > 0:
            q = worst.freq_hz / worst.width_hz
        else:
            q = 1.0
        q = max(0.3, min(10.0, q))

        # Snap para frequência preferida (1/3 oitava)
        freq = _snap_to_preferred_freq(worst.freq_hz) if snap_freq else worst.freq_hz

        # Limita ganho por iteração para evitar oscilação
        if abs(gain) > 12.0:
            gain = math.copysign(12.0, gain)

        filters.append(PEQFilter(
            filter_type=FilterType.PK,
            frequency_hz=round(freq, 1),
            gain_db=round(gain, 2),
            q=round(q, 3),
            enabled=True,
        ))

    return filters


# ── Aplicação de filtros ─────────────────────────────────────────────────────

def _apply_filters_to_response(
    base_data: list[tuple[float, float]],
    filters: list[PEQFilter],
) -> list[tuple[float, float]]:
    """Aplica filtros PEQ a uma curva de resposta."""
    result: list[tuple[float, float]] = []
    active = [f for f in filters if f.is_active]

    for freq, db in base_data:
        total_gain = sum(f.magnitude_at(freq) for f in active)
        result.append((freq, round(db + total_gain, 2)))

    return result


def apply_filters(
    response: FrequencyResponse,
    filters: list[PEQFilter],
) -> FrequencyResponse:
    """Retorna nova resposta com filtros aplicados."""
    corrected_data = _apply_filters_to_response(response.data, filters)
    return FrequencyResponse(
        label=f"{response.label} (corrigido)",
        data=corrected_data,
    )


def compute_correction_error(
    measured: FrequencyResponse,
    target: TargetCurve,
    filters: list[PEQFilter] | None = None,
) -> dict:
    """Calcula estatísticas de erro entre resposta e alvo.

    Retorna dict com: rms_error, max_error, mean_error, n_points.
    Se filters for fornecido, calcula o erro APÓS aplicar os filtros.
    """
    if not measured.data:
        return {"rms_error": 0.0, "max_error": 0.0, "mean_error": 0.0, "n_points": 0}

    data = measured.data
    if filters:
        data = _apply_filters_to_response(measured.data, [f for f in filters if f.is_active])

    errors: list[float] = []
    for freq, db in data:
        target_db = target.gain_at(freq)
        errors.append(db - target_db)

    if not errors:
        return {"rms_error": 0.0, "max_error": 0.0, "mean_error": 0.0, "n_points": 0}

    n = len(errors)
    mean_err = sum(errors) / n
    rms_err = math.sqrt(sum(e ** 2 for e in errors) / n)
    max_err = max(abs(e) for e in errors)

    return {
        "rms_error": round(rms_err, 3),
        "max_error": round(max_err, 3),
        "mean_error": round(mean_err, 3),
        "n_points": n,
    }


# ── Exportação ───────────────────────────────────────────────────────────────

def export_rew_text(
    filters: list[PEQFilter],
    filepath: str,
    notes: str = "",
    equaliser: str = "Generic",
    total_slots: int = 20,
) -> None:
    """Exporta filtros no formato REW (.txt).

    Formato idêntico ao gerado pelo REW:
      Filter Settings file
      Room EQ V5.31.3
      Dated: ...
      Notes: ...
      Equaliser: Generic
      Filter  1: ON  PK       Fc   50.90 Hz  Gain -19.60 dB  Q  2.389
      Filter  2: ON  None
      ...
    """
    from datetime import datetime

    os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)

    with open(filepath, "w", encoding="utf-8") as f:
        f.write("Filter Settings file\n\n")
        f.write("Room EQ V5.31.3\n")
        f.write(f"Dated: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}\n\n")
        if notes:
            f.write(f"Notes:{notes}\n\n")
        f.write(f"Equaliser: {equaliser}\n\n")

        for i in range(1, total_slots + 1):
            if i <= len(filters) and filters[i - 1].is_active:
                flt = filters[i - 1]
                f.write(
                    f"Filter {i:2d}: ON  {flt.filter_type.value:3s}   "
                    f"Fc {flt.frequency_hz:8.2f} Hz  "
                    f"Gain {flt.gain_db:+7.2f} dB  "
                    f"Q  {flt.q:.3f}\n"
                )
            else:
                f.write(f"Filter {i:2d}: ON  None\n")


def export_minidsp_csv(
    filters: list[PEQFilter],
    filepath: str,
) -> None:
    """Exporta filtros no formato miniDSP CSV.

    Formato miniDSP (parametric EQ):
      Type, Fc, Gain, Q
      PK, 50.90, -19.60, 2.389
      PK, 62.00, 3.30, 7.475
      ...
    """
    os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)

    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Type", "Fc", "Gain", "Q"])
        for flt in filters:
            if flt.is_active:
                writer.writerow([
                    flt.filter_type.value,
                    f"{flt.frequency_hz:.2f}",
                    f"{flt.gain_db:.2f}",
                    f"{flt.q:.3f}",
                ])


def export_peq_text(
    filters: list[PEQFilter],
    filepath: str,
    notes: str = "",
) -> None:
    """Exporta filtros em formato texto legível."""
    os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)

    with open(filepath, "w", encoding="utf-8") as f:
        f.write("=" * 60 + "\n")
        f.write("  AuroraCAD — Equalização Paramétrica (PEQ)\n")
        f.write("=" * 60 + "\n\n")
        if notes:
            f.write(f"  Notas: {notes}\n\n")

        active = [fl for fl in filters if fl.is_active]
        f.write(f"  Filtros ativos: {len(active)}\n\n")

        f.write(f"  {'#':>3s}  {'Tipo':>4s}  {'Fc (Hz)':>10s}  {'Ganho (dB)':>11s}  {'Q':>7s}\n")
        f.write(f"  {'---':>3s}  {'----':>4s}  {'----------':>10s}  {'-----------':>11s}  {'-------':>7s}\n")

        for i, flt in enumerate(filters, 1):
            if flt.is_active:
                f.write(
                    f"  {i:3d}  {flt.filter_type.value:>4s}  "
                    f"{flt.frequency_hz:10.1f}  "
                    f"{flt.gain_db:+11.2f}  "
                    f"{flt.q:7.3f}\n"
                )

        f.write("\n" + "=" * 60 + "\n")


def export_eq_csv(
    measured: FrequencyResponse,
    target: TargetCurve,
    filters: list[PEQFilter],
    filepath: str,
) -> None:
    """Exporta CSV com resposta original, alvo e corrigida."""
    os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)

    corrected = apply_filters(measured, filters)

    # Interpola todas as frequências em pontos comuns
    all_freqs = sorted(set(f for f, _ in measured.data) | set(f for f, _ in corrected.data))

    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Freq_Hz", "Measured_dB", "Target_dB", "Corrected_dB"])
        for freq in all_freqs:
            m_db = measured.db_at(freq)
            t_db = target.gain_at(freq)
            c_db = corrected.db_at(freq)
            writer.writerow([f"{freq:.1f}", f"{m_db:.2f}", f"{t_db:.2f}", f"{c_db:.2f}"])


# ── Resumo formatado ─────────────────────────────────────────────────────────

def format_filter_summary(filters: list[PEQFilter]) -> str:
    """Gera resumo textual dos filtros (estilo REW)."""
    lines: list[str] = []
    active = [f for f in filters if f.is_active]
    lines.append(f"  Filtros PEQ: {len(active)} ativos de {len(filters)} slots")
    lines.append("")

    for i, flt in enumerate(filters, 1):
        if flt.is_active:
            lines.append(
                f"  Filter {i:2d}: ON  {flt.filter_type.value:3s}   "
                f"Fc {flt.frequency_hz:8.2f} Hz  "
                f"Gain {flt.gain_db:+7.2f} dB  "
                f"Q  {flt.q:.3f}"
            )
        else:
            lines.append(f"  Filter {i:2d}: ON  None")

    return "\n".join(lines)


def format_correction_report(
    measured: FrequencyResponse,
    target: TargetCurve,
    filters: list[PEQFilter],
) -> str:
    """Gera relatório de correção (antes/depois)."""
    before = compute_correction_error(measured, target)
    after = compute_correction_error(measured, target, filters)

    lines = [
        "  -- Relatorio de Equalizacao --",
        "",
        f"  Curva alvo:   {target.name}",
        f"  Pontos:       {before['n_points']}",
        "",
        "  ANTES da correcao:",
        f"    Erro RMS:  {before['rms_error']:.2f} dB",
        f"    Erro max:  {before['max_error']:.2f} dB",
        f"    Erro med:  {before['mean_error']:+.2f} dB",
        "",
        f"  FILTROS: {len([f for f in filters if f.is_active])} PEQ ativos",
        "",
        "  DEPOIS da correcao:",
        f"    Erro RMS:  {after['rms_error']:.2f} dB",
        f"    Erro max:  {after['max_error']:.2f} dB",
        f"    Erro med:  {after['mean_error']:+.2f} dB",
        "",
    ]

    improvement = before["rms_error"] - after["rms_error"]
    if improvement > 0:
        pct = (improvement / before["rms_error"] * 100) if before["rms_error"] > 0 else 0
        lines.append(f"  Melhoria: {improvement:.2f} dB RMS ({pct:.0f}%)")
    else:
        lines.append("  Nenhuma melhoria obtida")

    return "\n".join(lines)
