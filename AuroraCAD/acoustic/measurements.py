"""Geração de sinais de teste, importação de medições e captura via microfone.

Gera sinais de teste para medição de resposta de frequência:
  - Pink noise (ruído rosa) — espectro plano em 1/3 de oitava
  - Sine sweep (varredura senoidal) — de freq_start a freq_end
  - Sine burst (tôno puro) — para calibração

Captura áudio via microfone (sounddevice) e calcula resposta em frequência
usando FFT. Suporta calibração por arquivo .csv.

Importa dados medidos em CSV (formato REW ou genérico) para cálculo
de equalização.

Todos os sinais são gerados como arrays NumPy e podem ser exportados
como WAV (16-bit, 44.1 kHz ou 48 kHz).
"""

from __future__ import annotations

import csv
import math
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import TextIO


@dataclass
class TestSignal:
    """Sinal de teste gerado."""
    data: list[float]
    sample_rate: int = 44100
    signal_type: str = ""  # "pink_noise", "sine_sweep", "sine_burst"
    duration_s: float = 0.0
    freq_start: float = 0.0
    freq_end: float = 0.0


def generate_pink_noise(
    duration_s: float = 10.0,
    sample_rate: int = 44100,
    seed: int | None = None,
) -> TestSignal:
    """Gera ruído rosa (pink noise) com espectro -3 dB/oct.

    Usa o algoritmo Voss-McCartney: soma de N fontes de ruído branco
    com diferentes taxas de atualização, resultando em espectro -3 dB/oct.

    Args:
        duration_s: Duração em segundos.
        sample_rate: Taxa de amostragem (Hz).
        seed: Semente aleatória (reprodutibilidade).

    Returns:
        TestSignal com dados normalizados [-1, 1].
    """
    n_samples = int(duration_s * sample_rate)

    # Voss-McCartney: 16 fontes de ruído branco com taxas decrescentes
    n_sources = 16
    rng_state = seed if seed is not None else 42
    sources = [0.0] * n_sources
    running_sum = 0.0
    data = []

    for i in range(n_samples):
        # Atualizar fontes: fonte k muda a cada 2^k amostras
        for k in range(n_sources):
            if i % (1 << k) == 0:
                rng_state = (rng_state * 1103515245 + 12345) & 0x7FFFFFFF
                sources[k] = (rng_state / 0x7FFFFFFF) * 2 - 1

        running_sum = sum(sources)
        # Normalizar para [-1, 1]
        sample = running_sum / math.sqrt(n_sources)
        sample = max(-1.0, min(1.0, sample))
        data.append(sample)

    return TestSignal(
        data=data,
        sample_rate=sample_rate,
        signal_type="pink_noise",
        duration_s=duration_s,
    )


def generate_sine_sweep(
    freq_start: float = 20.0,
    freq_end: float = 20000.0,
    duration_s: float = 10.0,
    sample_rate: int = 44100,
) -> TestSignal:
    """Gera varredura senoidal (sine sweep) logarítmica.

    A varredura percorre todas as frequências de freq_start a freq_end
    em tempo logarítmico (cada oitava leva o mesmo tempo).

    Args:
        freq_start: Frequência inicial (Hz).
        freq_end: Frequência final (Hz).
        duration_s: Duração total (segundos).
        sample_rate: Taxa de amostragem (Hz).

    Returns:
        TestSignal com sweep logarítmico.
    """
    try:
        import numpy as _np
    except ImportError:
        # Fallback sem numpy
        n_samples = int(duration_s * sample_rate)
        k = freq_end / freq_start
        data = []
        for i in range(n_samples):
            t = i / sample_rate
            phase = 2 * math.pi * freq_start * duration_s / math.log(k) * (k ** (t / duration_s) - 1)
            sample = math.sin(phase)
            fade = min(1.0, min(t / 0.01, (duration_s - t) / 0.01))
            sample *= fade
            data.append(sample)
        return TestSignal(data=data, sample_rate=sample_rate, signal_type="sine_sweep",
                          duration_s=duration_s, freq_start=freq_start, freq_end=freq_end)

    n_samples = int(duration_s * sample_rate)
    k = freq_end / freq_start
    t = _np.arange(n_samples, dtype=_np.float64) / sample_rate
    phase = 2 * _np.pi * freq_start * duration_s / _np.log(k) * (k ** (t / duration_s) - 1)
    samples = _np.sin(phase)
    fade = _np.minimum(1.0, _np.minimum(t / 0.01, (duration_s - t) / 0.01))
    samples = (samples * fade).astype(_np.float32)

    return TestSignal(
        data=samples.tolist(),
        sample_rate=sample_rate,
        signal_type="sine_sweep",
        duration_s=duration_s,
        freq_start=freq_start,
        freq_end=freq_end,
    )


def generate_sine_burst(
    frequency: float = 1000.0,
    duration_s: float = 0.1,
    sample_rate: int = 44100,
) -> TestSignal:
    """Gera um burst senoidal (tôno puro).

    Útil para calibração de nível e teste de fase.

    Args:
        frequency: Frequência do burst (Hz).
        duration_s: Duração (segundos).
        sample_rate: Taxa de amostragem (Hz).

    Returns:
        TestSignal com burst senoidal.
    """
    n_samples = int(duration_s * sample_rate)
    data = []

    for i in range(n_samples):
        t = i / sample_rate
        phase = 2 * math.pi * frequency * t
        # Janela Hann
        window = 0.5 * (1 - math.cos(2 * math.pi * t / duration_s))
        sample = math.sin(phase) * window
        data.append(sample)

    return TestSignal(
        data=data,
        sample_rate=sample_rate,
        signal_type="sine_burst",
        duration_s=duration_s,
        freq_start=frequency,
        freq_end=frequency,
    )


# ── Exportação WAV ──────────────────────────────────────────────────────────

def export_wav(
    signal: TestSignal,
    filepath: str | Path,
    bit_depth: int = 16,
    sample_rate: int | None = None,
) -> Path:
    """Exporta sinal de teste como arquivo WAV.

    Args:
        signal: Sinal gerado.
        filepath: Caminho do arquivo WAV.
        bit_depth: Profundidade de bits (16 ou 24).
        sample_rate: Taxa de amostragem (default: a do sinal).

    Returns:
        Path do arquivo salvo.
    """
    if sample_rate is None:
        sample_rate = signal.sample_rate

    filepath = Path(filepath)
    filepath.parent.mkdir(parents=True, exist_ok=True)

    n_channels = 1
    bits = bit_depth
    bytes_per_sample = bits // 8
    data_size = len(signal.data) * bytes_per_sample

    # Normalizar dados para [-1, 1]
    max_val = max(abs(s) for s in signal.data) if signal.data else 1.0
    if max_val < 1e-10:
        max_val = 1.0

    with open(filepath, "wb") as f:
        # Header WAV
        f.write(b"RIFF")
        f.write(struct.pack("<I", 36 + data_size))
        f.write(b"WAVE")

        # fmt chunk
        f.write(b"fmt ")
        f.write(struct.pack("<I", 16))  # Tamanho do fmt chunk
        f.write(struct.pack("<H", 1))   # PCM
        f.write(struct.pack("<H", n_channels))
        f.write(struct.pack("<I", sample_rate))
        f.write(struct.pack("<I", sample_rate * n_channels * bytes_per_sample))
        f.write(struct.pack("<H", n_channels * bytes_per_sample))
        f.write(struct.pack("<H", bits))

        # data chunk
        f.write(b"data")
        f.write(struct.pack("<I", data_size))

        for sample in signal.data:
            # Normalizar e converter
            normalized = sample / max_val
            if bit_depth == 16:
                val = int(normalized * 32767)
                val = max(-32768, min(32767, val))
                f.write(struct.pack("<h", val))
            elif bit_depth == 24:
                val = int(normalized * 8388607)
                val = max(-8388608, min(8388607, val))
                # 24-bit em little-endian (3 bytes)
                f.write(struct.pack("<i", val)[:3])

    return filepath


# ── Importação de medição CSV ───────────────────────────────────────────────

@dataclass
class MeasurementPoint:
    """Ponto de medição (frequência, SPL)."""
    frequency_hz: float
    spl_db: float


def import_measurement_csv(
    filepath: str | Path,
    freq_col: int = 0,
    spl_col: int = 1,
    delimiter: str = ",",
    has_header: bool = True,
    min_freq: float = 20.0,
    max_freq: float = 20000.0,
) -> list[MeasurementPoint]:
    """Importa dados de medição de um arquivo CSV.

    Suporta formatos:
      - REW export (Hz, dB)
      - Genérico (freq, spl)
      - Com coluna extra ignorada (freq, spl, phase)

    Args:
        filepath: Caminho do CSV.
        freq_col: Índice da coluna de frequência (0-based).
        spl_col: Índice da coluna de SPL (0-based).
        delimiter: Delimitador CSV.
        has_header: Se True, pula a primeira linha.
        min_freq: Frequência mínima a importar.
        max_freq: Frequência máxima a importar.

    Returns:
        Lista de MeasurementPoint ordenada por frequência.
    """
    points = []
    filepath = Path(filepath)

    with open(filepath, "r", encoding="utf-8-sig") as f:
        reader = csv.reader(f, delimiter=delimiter)

        if has_header:
            next(reader, None)

        for row in reader:
            try:
                if len(row) <= max(freq_col, spl_col):
                    continue
                freq = float(row[freq_col].strip().replace(",", "."))
                spl = float(row[spl_col].strip().replace(",", "."))
                if min_freq <= freq <= max_freq:
                    points.append(MeasurementPoint(frequency_hz=freq, spl_db=spl))
            except (ValueError, IndexError):
                continue

    points.sort(key=lambda p: p.frequency_hz)
    return points


def measurement_to_curve(
    points: list[MeasurementPoint],
    reference_freq: float = 1000.0,
) -> list[tuple[float, float]]:
    """Converte pontos de medição em curva normalizada (dB relativo a reference_freq).

    Args:
        points: Pontos medidos.
        reference_freq: Frequência de referência para normalização (0 dB).

    Returns:
        Lista de (freq, dB_normalizado) ordenada.
    """
    if not points:
        return []

    # Encontrar SPL na frequência de referência
    ref_spl = None
    for p in points:
        if abs(p.frequency_hz - reference_freq) < reference_freq * 0.1:
            ref_spl = p.spl_db
            break

    if ref_spl is None:
        # Usar a mediana como referência
        spls = sorted(p.spl_db for p in points)
        ref_spl = spls[len(spls) // 2]

    return [(p.frequency_hz, round(p.spl_db - ref_spl, 2)) for p in points]


# ── Formatação para equalização gráfica ────────────────────────────────────

def measurement_to_graphic_eq_bands(
    points: list[MeasurementPoint],
    band_frequencies: list[float] | None = None,
    reference_freq: float = 1000.0,
) -> list[tuple[float, float]]:
    """Converte medição em ajustes de equalização por banda.

    Para cada faixa do equalizador, calcula a diferença entre a
    resposta medida e a resposta plana (normalizada).

    Args:
        points: Pontos medidos (Hz, dB).
        band_frequencies: Centros das faixas (default: 31 bandas ISO).
        reference_freq: Frequência de referência.

    Returns:
        Lista de (freq, gain_db) — ganho necessário para equalizar.
    """
    if band_frequencies is None:
        from acoustic.system import get_band_frequencies
        band_frequencies = get_band_frequencies(31)

    curve = measurement_to_curve(points, reference_freq)
    if not curve:
        return []

    def _interp(freq: float) -> float:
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

    result = []
    for freq in band_frequencies:
        measured = _interp(freq)
        # Ganho necessário = -medido (para planificar)
        gain = round(-measured * 2) / 2  # Arredondar para 0.5 dB
        result.append((freq, gain))

    return result


# ── Captura via microfone (sounddevice) ─────────────────────────────────────

@dataclass
class AudioDevice:
    """Dispositivo de áudio disponível."""
    index: int
    name: str
    channels_in: int
    channels_out: int
    sample_rate: float


def list_audio_devices() -> list[AudioDevice]:
    """Lista dispositivos de áudio disponíveis (input e output).

    Returns:
        Lista de AudioDevice com informações de canais e sample rate.
    """
    try:
        import sounddevice as sd
    except ImportError:
        return []

    devices = sd.query_devices()
    result = []
    for i, dev in enumerate(devices):
        # Incluir dispositivos que têm canais de entrada OU saída
        ch_in = dev.get("max_input_channels", 0)
        ch_out = dev.get("max_output_channels", 0)
        if ch_in > 0 or ch_out > 0:
            result.append(AudioDevice(
                index=i,
                name=dev.get("name", f"Device {i}"),
                channels_in=ch_in,
                channels_out=ch_out,
                sample_rate=dev.get("default_samplerate", 44100),
            ))
    return result


def list_input_devices() -> list[AudioDevice]:
    """Lista apenas dispositivos de entrada (microfones)."""
    return [d for d in list_audio_devices() if d.channels_in > 0]


def list_output_devices() -> list[AudioDevice]:
    """Lista apenas dispositivos de saída (caixas/amplificador)."""
    return [d for d in list_audio_devices() if d.channels_out > 0]


@dataclass
class CaptureResult:
    """Resultado de uma medição via microfone."""
    frequency_hz: list[float] = field(default_factory=list)
    spl_db: list[float] = field(default_factory=list)
    phase_deg: list[float] = field(default_factory=list)
    signal_type: str = ""
    duration_s: float = 0.0
    sample_rate: int = 44100
    input_device: str = ""
    output_device: str = ""
    num_averages: int = 1
    raw_capture: list[float] = field(default_factory=list)


def _fft_analysis(
    signal_data: list[float],
    capture_data: list[float],
    sample_rate: int,
    num_averages: int = 1,
) -> tuple[list[float], list[float], list[float]]:
    """Calcula resposta em frequência via função de transferência H(f) = Capture/Reference.

    Método equivalente ao usado pelo REW: reproduce um sinal conhecido,
    captura o que o microfone recebe, e calcula a razão entre os dois.
    Isso cancela a coloração do sinal de teste e do microfone.

    Args:
        signal_data: Sinal de teste reproduzido (referência).
        capture_data: Áudio capturado pelo microfone.
        sample_rate: Taxa de amostragem.
        num_averages: Número de médias para redução de ruído.

    Returns:
        Tuple de (frequências, magnitude_dB, fase_graus).
    """
    try:
        import numpy as np
    except ImportError:
        return [], [], []

    n = min(len(signal_data), len(capture_data))
    if n < 64:
        return [], [], []

    ref = np.array(signal_data[:n], dtype=np.float64)
    cap = np.array(capture_data[:n], dtype=np.float64)

    # FFT da referência (RAW — sem janela, pois o sweep já tem fade in/out)
    # e da captura (com janela Hann para reduzir leakage)
    window = np.hanning(n)
    fft_ref = np.fft.rfft(ref)
    fft_cap = np.fft.rfft(cap * window)

    # Frequências correspondentes
    freqs = np.fft.rfftfreq(n, d=1.0 / sample_rate)

    # Função de transferência H(f) = Capture / Reference
    # O sweep logarítmico tem menos energia por bin linear nos agudos,
    # mas isso cancela na divisão Capture/Reference — a forma de H(f)
    # é a resposta real do sistema.
    # Usar threshold muito baixo (-80 dB) para não cortar dados válidos.
    ref_abs = np.abs(fft_ref)
    ref_peak = np.max(ref_abs)
    threshold = ref_peak * 1e-4 if ref_peak > 0 else 0  # -80 dB

    h = np.zeros_like(fft_cap, dtype=np.complex128)
    valid = ref_abs > threshold
    h[valid] = fft_cap[valid] / fft_ref[valid]

    # Magnitude em dB (normalizada pela janela)
    window_correction = np.mean(window)
    magnitude = np.abs(h) / window_correction
    eps = 1e-20
    magnitude_db = np.where(valid, 20 * np.log10(magnitude + eps), -100.0)

    # Fase em graus
    phase = np.where(valid, np.angle(h, deg=True), 0.0)

    # Suavizar com média de octave (1/6 de oitava)
    smoothed_freqs, smoothed_mag, smoothed_phase = _smooth_1_6_octave(
        freqs.tolist(), magnitude_db.tolist(), phase.tolist()
    )

    # Normalizar: 0 dB = pico (APÓS suavização)
    # Excluir frequências < 25 Hz da normalização (artefato de borda do FFT)
    if smoothed_freqs and smoothed_mag:
        mag_for_norm = [m for m, f in zip(smoothed_mag, smoothed_freqs) if f >= 25]
        if mag_for_norm:
            mag_peak = max(mag_for_norm)
            smoothed_mag = [m - mag_peak for m in smoothed_mag]

    return smoothed_freqs, smoothed_mag, smoothed_phase


def _smooth_1_6_octave(
    freqs: list[float],
    magnitude_db: list[float],
    phase_deg: list[float],
) -> tuple[list[float], list[float], list[float]]:
    """Suaviza curva em bandas de 1/6 de oitava.

    Agrupa pontos de FFT em bandas proporcionais ao log da frequência,
    reduzindo ruído de alta frequência sem perder resolução em graves.
    """
    if not freqs or len(freqs) < 2:
        return freqs, magnitude_db, phase_deg

    # Definir bandas de 1/6 de oitava (20 Hz a 20 kHz)
    bands = []
    f = 20.0
    while f < 20000.0:
        f_low = f / (2 ** (1 / 12))  # meia banda para baixo
        f_high = f * (2 ** (1 / 12))  # meia banda para cima
        bands.append((f, f_low, f_high))
        f *= 2 ** (1 / 6)

    smooth_freqs = []
    smooth_mag = []
    smooth_phase = []

    for center, f_low, f_high in bands:
        # Coletar pontos nesta banda
        indices = [i for i, f in enumerate(freqs) if f_low <= f <= f_high]
        if not indices:
            continue

        # Média ponderada pela potência (dB → linear → média → dB)
        mags_lin = [10 ** (magnitude_db[i] / 10) for i in indices]
        avg_mag_lin = sum(mags_lin) / len(mags_lin)
        avg_mag_db = 10 * math.log10(avg_mag_lin + 1e-20)

        # Média de fase (cuidado com wrapping)
        phases = [phase_deg[i] for i in indices]
        avg_phase = _circular_mean_deg(phases)

        smooth_freqs.append(center)
        smooth_mag.append(round(avg_mag_db, 2))
        smooth_phase.append(round(avg_phase, 1))

    return smooth_freqs, smooth_mag, smooth_phase


def _circular_mean_deg(angles: list[float]) -> float:
    """Média circular de ângulos em graus."""
    import math
    sin_sum = sum(math.sin(math.radians(a)) for a in angles)
    cos_sum = sum(math.cos(math.radians(a)) for a in angles)
    return math.degrees(math.atan2(sin_sum, cos_sum))


def _apply_calibration(
    freqs: list[float],
    magnitude_db: list[float],
    cal_points: list[MeasurementPoint] | None,
) -> list[float]:
    """Aplica calibração do microfone à curva medida.

    Subtrai a resposta do microfone (em dB) da curva capturada.
    """
    if not cal_points or not freqs:
        return magnitude_db

    # Interpolar calibração nas frequências medidas
    cal_curve = [(p.frequency_hz, p.spl_db) for p in cal_points]

    def _interp_cal(freq: float) -> float:
        if freq <= cal_curve[0][0]:
            return cal_curve[0][1]
        if freq >= cal_curve[-1][0]:
            return cal_curve[-1][1]
        for i in range(len(cal_curve) - 1):
            f1, c1 = cal_curve[i]
            f2, c2 = cal_curve[i + 1]
            if f1 <= freq <= f2:
                t = (math.log(freq) - math.log(f1)) / (math.log(f2) - math.log(f1)) if f2 != f1 else 0
                return c1 + t * (c2 - c1)
        return 0.0

    return [round(mag - _interp_cal(f), 2) for f, mag in zip(freqs, magnitude_db)]


def measure_response(
    signal_type: str = "sine_sweep",
    duration_s: float = 10.0,
    sample_rate: int = 44100,
    input_device: int | None = None,
    output_device: int | None = None,
    num_averages: int = 3,
    calibration_points: list[MeasurementPoint] | None = None,
    freq_start: float = 20.0,
    freq_end: float = 20000.0,
    progress_callback=None,
    output_gain: float = 1.0,
) -> CaptureResult:
    """Mede a resposta em frequência reproduzindo um sinal e capturando via microfone.

    Fluxo:
      1. Gera o sinal de teste (rosa ou sweep)
      2. Reproduz e captura simultaneamente via sd.playrec()
      3. Calcula FFT e resposta em frequência
      4. Aplica calibração (se fornecida)

    Args:
        signal_type: "sine_sweep" ou "pink_noise".
        duration_s: Duração do sinal em segundos.
        sample_rate: Taxa de amostragem (Hz).
        input_device: Índice do dispositivo de entrada (None = default).
        output_device: Índice do dispositivo de saída (None = default).
        num_averages: Número de repetições para média.
        calibration_points: Pontos de calibração do microfone.
        freq_start: Frequência inicial do sweep.
        freq_end: Frequência final do sweep.
        progress_callback: Função chamada com (current, total, message).
        output_gain: Ganho de saída (0.0 a 1.0). Default 1.0 (máximo).

    Returns:
        CaptureResult com curva de resposta em frequência.

    Raises:
        RuntimeError: Se sounddevice não disponível ou dispositivos inválidos.
    """
    try:
        import numpy as np
        import sounddevice as sd
    except ImportError:
        raise RuntimeError(
            "sounddevice e numpy são necessários para medição via microfone.\n"
            "Instale com: pip install sounddevice numpy"
        )

    def _progress(cur, total, msg):
        if progress_callback:
            progress_callback(cur, total, msg)

    _progress(0, num_averages * 3, "Gerando sinal de teste...")

    # 1. Gerar sinal de teste
    if "sweep" in signal_type.lower() or "varredura" in signal_type.lower():
        test_signal = generate_sine_sweep(
            freq_start=freq_start, freq_end=freq_end,
            duration_s=duration_s, sample_rate=sample_rate,
        )
        sig_label = "Sine Sweep"
    else:
        test_signal = generate_pink_noise(
            duration_s=duration_s, sample_rate=sample_rate,
        )
        sig_label = "Pink Noise"

    signal_data = test_signal.data
    n_samples = len(signal_data)

    # Converter para array numpy e aplicar ganho
    signal_np = np.array(signal_data, dtype=np.float32) * float(output_gain)

    # Diagnóstico: dispositivos selecionados
    try:
        dev_in = sd.query_devices(input_device) if input_device is not None else sd.query_devices(kind='input')
        dev_out = sd.query_devices(output_device) if output_device is not None else sd.query_devices(kind='output')
        _progress(0, num_averages * 3,
                  f"Entrada: {dev_in['name']} | Saída: {dev_out['name']}")
    except Exception:
        pass

    # 2. Preparar captura
    all_captures = []
    _progress(1, num_averages * 3, f"Medindo ({num_averages} médias)...")

    for avg in range(num_averages):
        _progress(avg * 3 + 1, num_averages * 3, f"Média {avg + 1}/{num_averages} — reproduzindo e capturando...")

        try:
            # sd.playrec: reproduz E captura simultaneamente (1 chamada atômica)
            # device=(input, output) — não usar keyword 'input'/'output' separados
            dev_pair = (input_device, output_device)
            recorded = sd.playrec(
                signal_np,
                samplerate=sample_rate,
                device=dev_pair,
                channels=1,
                blocking=True,
            )
            rec_data = recorded.flatten()

            # Diagnóstico: verificar nível do sinal capturado
            peak = float(np.max(np.abs(rec_data)))
            rms = float(np.sqrt(np.mean(rec_data ** 2)))
            _progress(avg * 3 + 2, num_averages * 3,
                      f"Média {avg + 1}/{num_averages} — pico: {peak:.4f} | RMS: {rms:.4f}")

            if peak < 0.001:
                raise RuntimeError(
                    f"Microfone não capturou áudio (pico={peak:.6f}).\n"
                    f"Verifique: 1) O microfone está selecionado corretamente?\n"
                    f"2) O microfone está mudo no Windows?\n"
                    f"3) Permissão de microfone habilitada nas Configurações do Windows?"
                )

            all_captures.append(rec_data)

        except Exception as e:
            # Fallback: tentar com dispositivos padrão (None, None)
            if input_device is not None or output_device is not None:
                try:
                    _progress(avg * 3 + 2, num_averages * 3,
                              f"Média {avg + 1}/{num_averages} — tentando dispositivos padrão...")
                    recorded = sd.playrec(
                        signal_np,
                        samplerate=sample_rate,
                        channels=1,
                        blocking=True,
                    )
                    rec_data = recorded.flatten()
                    peak = float(np.max(np.abs(rec_data)))
                    if peak < 0.001:
                        raise RuntimeError(
                            f"Microfone padrão também não capturou áudio (pico={peak:.6f}).\n"
                            "Verifique as permissões de microfone no Windows."
                        )
                    all_captures.append(rec_data)
                    continue
                except Exception as e2:
                    raise RuntimeError(
                        f"Erro na captura: {e}\n"
                        f"Fallback com dispositivos padrão também falhou: {e2}\n"
                        "Dica: se estiver usando Bluetooth, tente fios ou selecione 'Default Input/Output'."
                    )
            raise RuntimeError(f"Erro na captura: {e}")

    _progress(num_averages * 3 - 1, num_averages * 3, "Calculando FFT...")

    # 3. Média das capturas
    avg_capture = np.mean(all_captures, axis=0)

    # 4. FFT e resposta em frequência
    freqs, mag_db, phase_deg = _fft_analysis(
        signal_data, avg_capture.tolist(), sample_rate, num_averages,
    )

    # 5. Aplicar calibração
    if calibration_points:
        mag_db = _apply_calibration(freqs, mag_db, calibration_points)

    _progress(num_averages * 3, num_averages * 3, "Medição concluída!")

    # Obter nomes dos dispositivos
    try:
        dev_names = sd.query_devices()
        in_name = dev_names[input_device]["name"] if input_device is not None else "Default Input"
        out_name = dev_names[output_device]["name"] if output_device is not None else "Default Output"
    except Exception:
        in_name = "Desconhecido"
        out_name = "Desconhecido"

    return CaptureResult(
        frequency_hz=freqs,
        spl_db=mag_db,
        phase_deg=phase_deg,
        signal_type=sig_label,
        duration_s=duration_s,
        sample_rate=sample_rate,
        input_device=in_name,
        output_device=out_name,
        num_averages=num_averages,
        raw_capture=avg_capture.tolist(),
    )


def capture_to_measurement_points(result: CaptureResult) -> list[MeasurementPoint]:
    """Converte CaptureResult em MeasurementPoint para importação/eq."""
    return [
        MeasurementPoint(frequency_hz=f, spl_db=spl)
        for f, spl in zip(result.frequency_hz, result.spl_db)
    ]


def export_capture_csv(
    result: CaptureResult,
    filepath: str | Path,
) -> Path:
    """Exporta resultado de medição como CSV (formato REW-compatible).

    Colunas: Frequency, Magnitude, Phase
    """
    filepath = Path(filepath)
    filepath.parent.mkdir(parents=True, exist_ok=True)

    with open(filepath, "w", encoding="utf-8") as f:
        f.write("Frequency,Magnitude,Phase\n")
        for freq, mag, phase in zip(result.frequency_hz, result.spl_db, result.phase_deg):
            f.write(f"{freq:.1f},{mag:.2f},{phase:.1f}\n")

    return filepath
