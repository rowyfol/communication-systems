"""Blind analysis of complex IQ captures without transmitter or payload metadata."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .classifiers import best_phase_rotation, classify_modulation
from .modulation import demap_symbols


@dataclass(frozen=True)
class SourceEstimate:
    carrier_offset_hz: float
    bandwidth_3db_hz: float
    residual_cfo_hz: float
    modulation: str
    phase_rad: float
    timing_offset_samples: int
    symbol_count: int
    classifier: str
    classifier_scores: dict[str, float]
    detected_bits: list[int]
    corrected_symbols: np.ndarray = field(repr=False)

    def to_dict(self) -> dict[str, object]:
        return {
            "carrier_offset_hz": self.carrier_offset_hz,
            "bandwidth_3db_hz": self.bandwidth_3db_hz,
            "residual_cfo_hz": self.residual_cfo_hz,
            "modulation": self.modulation,
            "phase_rad": self.phase_rad,
            "timing_offset_samples": self.timing_offset_samples,
            "symbol_count": self.symbol_count,
            "classifier": self.classifier,
            "classifier_scores": {key: float(value) for key, value in self.classifier_scores.items()},
            "detected_bits": self.detected_bits,
        }


@dataclass(frozen=True)
class AnalysisResult:
    source_count: int
    sample_rate_hz: float
    samples_per_symbol: int
    sources: list[SourceEstimate]
    scan_frequencies_hz: list[float]
    scan_psd_db: list[float]

    def to_dict(self) -> dict[str, object]:
        return {
            "source_count": self.source_count,
            "sample_rate_hz": self.sample_rate_hz,
            "samples_per_symbol": self.samples_per_symbol,
            "sources": [source.to_dict() for source in self.sources],
        }


def estimate_power_spectrum(
    samples: np.ndarray,
    sample_rate_hz: float,
    segment_length: int = 8192,
) -> tuple[np.ndarray, np.ndarray]:
    """Estimate a two-sided Welch PSD using NumPy only."""
    values = np.asarray(samples, dtype=np.complex128).reshape(-1)
    if values.size < 256:
        raise ValueError("at least 256 IQ samples are required for a PSD estimate")
    if sample_rate_hz <= 0:
        raise ValueError("sample rate must be positive")
    segment_length = min(int(segment_length), values.size)
    if segment_length < 128:
        raise ValueError("PSD segment length must be at least 128")
    step = max(1, segment_length // 2)
    window = np.hanning(segment_length)
    normalization = sample_rate_hz * max(float(np.sum(window**2)), np.finfo(float).eps)
    fft_size = 1 << int(np.ceil(np.log2(segment_length * 2)))
    accumulated: np.ndarray | None = None
    segment_count = 0
    for start in range(0, values.size - segment_length + 1, step):
        block = values[start : start + segment_length]
        spectrum = np.fft.fftshift(np.fft.fft(block * window, n=fft_size))
        power = np.abs(spectrum) ** 2 / normalization
        accumulated = power if accumulated is None else accumulated + power
        segment_count += 1
    if segment_count == 0 or accumulated is None:
        raise ValueError("not enough IQ samples to form a PSD segment")
    frequencies = np.fft.fftshift(np.fft.fftfreq(fft_size, d=1.0 / sample_rate_hz))
    psd = accumulated / segment_count
    return frequencies, psd


def _local_maxima(values: np.ndarray) -> np.ndarray:
    if values.size < 3:
        return np.empty(0, dtype=np.int64)
    return np.flatnonzero((values[1:-1] >= values[:-2]) & (values[1:-1] > values[2:])) + 1


def scan_sources(
    samples: np.ndarray,
    sample_rate_hz: float,
    samples_per_symbol: int,
    max_sources: int = 5,
    peak_excess_db: float = 3.0,
) -> tuple[list[tuple[float, float]], np.ndarray, np.ndarray]:
    """Estimate source carrier centers and 3-dB widths from PSD local peaks.

    A source peak must rise above a robust median noise floor. A minimum
    separation suppresses rectangular-pulse sidelobes; the project assumes
    channels are spectrally separable, as required for identifiable source count.
    """
    if samples_per_symbol < 4:
        raise ValueError("samples_per_symbol must be at least 4")
    frequencies, psd = estimate_power_spectrum(samples, sample_rate_hz)
    smoothing_bins = 9
    symbol_rate_hz = sample_rate_hz / samples_per_symbol
    bin_spacing = float(frequencies[1] - frequencies[0])
    smoothing_bins = max(9, round(0.12 * symbol_rate_hz / bin_spacing))
    smooth = np.convolve(psd, np.ones(smoothing_bins, dtype=np.float64) / smoothing_bins, mode="same")
    integration_bins = max(3, round(2.0 * symbol_rate_hz / bin_spacing))
    integrated = np.convolve(smooth, np.ones(integration_bins, dtype=np.float64), mode="same")
    log_integrated = 10.0 * np.log10(np.maximum(integrated, np.finfo(float).tiny))
    baseline_db = float(np.percentile(log_integrated, 35.0))
    peak_indices = _local_maxima(log_integrated)
    if peak_excess_db < 0:
        raise ValueError("peak_excess_db must be non-negative")
    peak_indices = peak_indices[log_integrated[peak_indices] >= baseline_db + peak_excess_db]
    if peak_indices.size:
        strongest_db = float(np.max(log_integrated[peak_indices]))
        peak_indices = peak_indices[log_integrated[peak_indices] >= strongest_db - 15.0]
    if peak_indices.size == 0:
        return [], frequencies, 10.0 * np.log10(np.maximum(psd, np.finfo(float).tiny))

    minimum_separation_hz = max(3.0 * symbol_rate_hz, 0.012 * sample_rate_hz)
    ranked = sorted(peak_indices.tolist(), key=lambda index: log_integrated[index], reverse=True)
    selected: list[int] = []
    for index in ranked:
        if all(abs(frequencies[index] - frequencies[other]) >= minimum_separation_hz for other in selected):
            selected.append(index)
        if len(selected) >= max_sources:
            break

    estimates: list[tuple[float, float]] = []
    half_window = max(3, int(np.ceil(0.85 * symbol_rate_hz / bin_spacing)))
    floor_power = float(np.percentile(psd, 25.0))
    for index in selected:
        left = max(0, index - half_window)
        right = min(psd.size, index + half_window + 1)
        local_power = np.maximum(smooth[left:right] - floor_power, 0.0)
        total = float(np.sum(local_power))
        center = float(frequencies[index])
        if total > np.finfo(float).eps:
            center = float(np.sum(frequencies[left:right] * local_power) / total)
        peak_power = float(smooth[index])
        half_power = peak_power / (10.0 ** (3.0 / 10.0))
        left_edge = index
        right_edge = index
        while left_edge > 0 and smooth[left_edge - 1] >= half_power and index - left_edge < half_window:
            left_edge -= 1
        while right_edge + 1 < smooth.size and smooth[right_edge + 1] >= half_power and right_edge - index < half_window:
            right_edge += 1
        width = float(max(bin_spacing, frequencies[right_edge] - frequencies[left_edge] + bin_spacing))
        estimates.append((center, width))

    estimates.sort(key=lambda item: item[0])
    return estimates, frequencies, 10.0 * np.log10(np.maximum(psd, np.finfo(float).tiny))


def _bandpass_one_source(
    samples: np.ndarray,
    sample_rate_hz: float,
    center_hz: float,
    symbol_rate_hz: float,
) -> np.ndarray:
    values = np.asarray(samples, dtype=np.complex128).reshape(-1)
    sample_index = np.arange(values.size, dtype=np.float64)
    downconverted = values * np.exp(-2j * np.pi * center_hz * sample_index / sample_rate_hz)
    frequencies = np.fft.fftfreq(values.size, d=1.0 / sample_rate_hz)
    cutoff = min(2.60 * symbol_rate_hz, 0.45 * sample_rate_hz)
    transition = max(sample_rate_hz / values.size * 4.0, 0.25 * symbol_rate_hz)
    distance = np.abs(frequencies)
    mask = np.ones(values.size, dtype=np.float64)
    mask[distance >= cutoff + transition] = 0.0
    taper = (distance > cutoff) & (distance < cutoff + transition)
    mask[taper] = 0.5 * (1.0 + np.cos(np.pi * (distance[taper] - cutoff) / transition))
    return np.fft.ifft(np.fft.fft(downconverted) * mask)


def _estimate_residual_cfo(
    samples: np.ndarray,
    sample_rate_hz: float,
    samples_per_symbol: int,
    timing_offset: int,
) -> float:
    """Refine a PSD center from within-symbol autocorrelation only.

    Pairs that cross a symbol boundary carry data-dependent phase jumps and are
    excluded. A short multi-sample lag improves frequency sensitivity while
    staying inside the same rectangular symbol.
    """
    values = np.asarray(samples, dtype=np.complex128).reshape(-1)
    lag = max(1, samples_per_symbol // 4)
    if values.size <= lag:
        return 0.0
    indices = np.arange(lag, values.size, dtype=np.int64)
    phase_in_symbol = (indices - timing_offset) % samples_per_symbol
    guard = max(1, samples_per_symbol // 4)
    valid = (phase_in_symbol >= guard) & (phase_in_symbol + lag <= samples_per_symbol - guard)
    if not np.any(valid):
        valid = (phase_in_symbol + lag < samples_per_symbol)
    correlation = np.sum(values[indices[valid]] * np.conjugate(values[indices[valid] - lag]))
    if abs(correlation) <= np.finfo(float).eps:
        return 0.0
    return float(np.angle(correlation) * sample_rate_hz / (2.0 * np.pi * lag))


def _estimate_symbol_residual_cfo(
    symbols: np.ndarray,
    symbol_rate_hz: float,
    modulation: str,
) -> float:
    """Refine residual CFO by maximizing a data-cancelling moment's coherence.

    For M-PSK, the M-th power removes the symbol phase. Square 16-QAM also has
    a nonzero fourth moment. A zero-padded FFT locates the narrow coherence peak;
    a local grid then refines it without requiring an impractically dense global
    search.
    """
    values = np.asarray(symbols, dtype=np.complex128).reshape(-1)
    if values.size < 64:
        return 0.0
    order = {"BPSK": 2, "QPSK": 4, "8PSK": 8, "16QAM": 4}[modulation]
    powered = values**order
    indices = np.arange(values.size, dtype=np.float64)
    normalization = float(np.mean(np.abs(values) ** order))
    if normalization <= np.finfo(float).eps:
        return 0.0

    def coherence(offsets_hz: np.ndarray) -> np.ndarray:
        phase = (
            2.0 * np.pi * order / symbol_rate_hz
            * offsets_hz[:, None] * indices[None, :]
        )
        corrected_moment = np.exp(-1j * phase) @ powered
        return np.abs(corrected_moment) / (values.size * normalization)

    search_limit_hz = min(6_000.0, 0.49 * symbol_rate_hz / order)
    fft_size = 1 << int(np.ceil(np.log2(values.size * 16)))
    window = np.hanning(values.size)
    spectrum = np.abs(np.fft.fftshift(np.fft.fft(powered * window, n=fft_size)))
    frequencies_hz = (
        np.fft.fftshift(np.fft.fftfreq(fft_size)) * symbol_rate_hz / order
    )
    searchable = np.flatnonzero(np.abs(frequencies_hz) <= search_limit_hz)
    if searchable.size == 0:
        return 0.0
    peak_index = int(searchable[int(np.argmax(spectrum[searchable]))])
    best_offset = float(frequencies_hz[peak_index])
    frequency_step_hz = symbol_rate_hz / (fft_size * order)
    candidates = best_offset + np.linspace(-2.0, 2.0, 21) * frequency_step_hz
    scores = coherence(candidates)
    best_offset = float(candidates[int(np.argmax(scores))])
    return best_offset if float(np.max(scores)) > 0.03 else 0.0


def _estimate_timing_offset(samples: np.ndarray, samples_per_symbol: int) -> int:
    """Find the most likely rectangular-symbol boundary from sample differences."""
    values = np.asarray(samples, dtype=np.complex128).reshape(-1)
    differences = np.abs(values[1:] - values[:-1]) ** 2
    phases = np.arange(1, values.size, dtype=np.int64) % samples_per_symbol
    energy_by_phase = np.bincount(phases, weights=differences, minlength=samples_per_symbol)
    return int(np.argmax(energy_by_phase))


def _symbol_average(samples: np.ndarray, start: int, samples_per_symbol: int) -> np.ndarray:
    values = np.asarray(samples, dtype=np.complex128).reshape(-1)
    usable = (values.size - start) // samples_per_symbol
    if usable < 32:
        raise ValueError("not enough complete symbols after timing alignment")
    blocks = values[start : start + usable * samples_per_symbol].reshape(-1, samples_per_symbol)
    symbols = np.mean(blocks, axis=1)
    edge = min(8, max(0, symbols.size // 20))
    return symbols[edge : symbols.size - edge] if edge else symbols


def analyze_iq(
    samples: np.ndarray,
    sample_rate_hz: float,
    samples_per_symbol: int = 32,
    classifier: str = "constellation",
    peak_excess_db: float = 3.0,
) -> AnalysisResult:
    """Estimate source count/parameters and classify each separated IQ source.

    No transmitted bits, modulation labels, frame object, or preamble are
    accepted by this API. The configured samples-per-symbol is an explicit
    identifiability assumption for this assignment's synthetic waveform model.
    """
    values = np.asarray(samples, dtype=np.complex128).reshape(-1)
    if not np.all(np.isfinite(values)):
        raise ValueError("IQ input contains NaN or infinite values")
    if sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz must be positive")
    scans, frequencies, spectrum_db = scan_sources(
        values, sample_rate_hz, samples_per_symbol, peak_excess_db=peak_excess_db
    )
    return _analyze_iq_with_scans(
        values,
        sample_rate_hz,
        samples_per_symbol,
        scans,
        classifier,
        frequencies.astype(float).tolist(),
        spectrum_db.astype(float).tolist(),
    )


def analyze_iq_from_scans(
    samples: np.ndarray,
    sample_rate_hz: float,
    samples_per_symbol: int,
    scans: list[tuple[float, float]],
    classifier: str = "constellation",
) -> AnalysisResult:
    """Run parameter refinement and demodulation using already-detected sources.

    This split is used by the GNU Radio flowgraph: its first Python block runs
    the exact project source scan, and this function performs the unchanged
    per-source receiver stages without scanning the same capture a second time.
    The regular :func:`analyze_iq` API remains the single-call reference path.
    """
    values = np.asarray(samples, dtype=np.complex128).reshape(-1)
    if not np.all(np.isfinite(values)):
        raise ValueError("IQ input contains NaN or infinite values")
    if sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz must be positive")
    if samples_per_symbol < 4:
        raise ValueError("samples_per_symbol must be at least 4")
    normalized_scans = [(float(center), float(width)) for center, width in scans]
    if any(not np.isfinite(center) or not np.isfinite(width) or width <= 0 for center, width in normalized_scans):
        raise ValueError("scans must contain finite centers and positive bandwidths")
    return _analyze_iq_with_scans(
        values,
        sample_rate_hz,
        samples_per_symbol,
        normalized_scans,
        classifier,
        [],
        [],
    )


def _analyze_iq_with_scans(
    values: np.ndarray,
    sample_rate_hz: float,
    samples_per_symbol: int,
    scans: list[tuple[float, float]],
    classifier: str,
    scan_frequencies_hz: list[float],
    scan_psd_db: list[float],
) -> AnalysisResult:
    symbol_rate_hz = sample_rate_hz / samples_per_symbol
    source_estimates: list[SourceEstimate] = []
    sample_index = np.arange(values.size, dtype=np.float64)
    for carrier_hz, bandwidth_hz in scans:
        filtered = _bandpass_one_source(values, sample_rate_hz, carrier_hz, symbol_rate_hz)
        timing_offset = _estimate_timing_offset(filtered, samples_per_symbol)
        sample_lag_cfo_hz = _estimate_residual_cfo(
            filtered, sample_rate_hz, samples_per_symbol, timing_offset
        )
        sample_corrected = filtered * np.exp(
            -2j * np.pi * sample_lag_cfo_hz * sample_index / sample_rate_hz
        )
        initial_symbols = _symbol_average(sample_corrected, timing_offset, samples_per_symbol)
        initial_modulation, _ = classify_modulation(initial_symbols, "constellation")
        symbol_residual_hz = _estimate_symbol_residual_cfo(
            initial_symbols, symbol_rate_hz, initial_modulation
        )
        residual_cfo_hz = sample_lag_cfo_hz + symbol_residual_hz
        corrected = filtered * np.exp(-2j * np.pi * residual_cfo_hz * sample_index / sample_rate_hz)
        symbol_values = _symbol_average(corrected, timing_offset, samples_per_symbol)
        modulation, scores = classify_modulation(symbol_values, classifier)
        aligned, phase_rad = best_phase_rotation(symbol_values, modulation)
        detected_bits = demap_symbols(aligned, modulation).astype(np.uint8)
        source_estimates.append(
            SourceEstimate(
                carrier_offset_hz=float(carrier_hz + residual_cfo_hz),
                bandwidth_3db_hz=float(bandwidth_hz),
                residual_cfo_hz=float(residual_cfo_hz),
                modulation=modulation,
                phase_rad=phase_rad,
                timing_offset_samples=timing_offset,
                symbol_count=int(symbol_values.size),
                classifier=classifier,
                classifier_scores=scores,
                detected_bits=detected_bits.astype(int).tolist(),
                corrected_symbols=aligned,
            )
        )
    return AnalysisResult(
        source_count=len(source_estimates),
        sample_rate_hz=float(sample_rate_hz),
        samples_per_symbol=int(samples_per_symbol),
        sources=source_estimates,
        scan_frequencies_hz=scan_frequencies_hz,
        scan_psd_db=scan_psd_db,
    )
