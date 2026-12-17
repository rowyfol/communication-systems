"""Coarse frequency-domain scan of a received complex-IQ packet."""

from __future__ import annotations

import numpy as np


def power_spectrum(
    samples: np.ndarray,
    sample_rate_hz: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Return frequency bins and a relative, windowed periodogram in dB."""
    signal = np.asarray(samples, dtype=np.complex128).reshape(-1)
    if signal.size < 8:
        raise ValueError("at least 8 IQ samples are required for a spectrum")
    if sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz must be positive")

    window = np.hanning(signal.size)
    fft_size = 1 << int(np.ceil(np.log2(signal.size * 4)))
    transform = np.fft.fftshift(np.fft.fft(signal * window, n=fft_size))
    power = np.abs(transform) ** 2 / max(float(np.sum(window**2)), np.finfo(float).eps)
    frequencies = np.fft.fftshift(np.fft.fftfreq(fft_size, d=1.0 / sample_rate_hz))
    relative_db = 10.0 * np.log10(np.maximum(power, np.finfo(float).tiny) / np.max(power))
    return frequencies, relative_db


def coarse_frequency_estimate(
    samples: np.ndarray,
    sample_rate_hz: float,
    max_offset_hz: float,
    occupied_bandwidth_hz: float,
) -> float:
    """Estimate the spectral center after subtracting an out-of-band noise floor.

    `max_offset_hz` bounds the possible carrier offset. The wider integration
    region includes the signal's occupied bandwidth around that offset, rather
    than mistaking a random data-dependent PSD peak for the carrier frequency.
    """
    if max_offset_hz <= 0 or occupied_bandwidth_hz <= 0:
        raise ValueError("max_offset_hz and occupied_bandwidth_hz must be positive")
    frequencies, power_db = power_spectrum(samples, sample_rate_hz)
    linear_power = 10.0 ** (power_db / 10.0)
    scan_limit_hz = max_offset_hz + occupied_bandwidth_hz
    signal_region = np.abs(frequencies) <= scan_limit_hz
    noise_region = np.abs(frequencies) > scan_limit_hz
    if not np.any(signal_region) or not np.any(noise_region):
        raise ValueError("signal scan and out-of-band noise regions must both contain FFT bins")

    noise_floor = float(np.median(linear_power[noise_region]))
    weights = np.maximum(linear_power[signal_region] - noise_floor, 0.0)
    total_weight = float(np.sum(weights))
    if total_weight <= np.finfo(float).eps:
        raise ValueError("no measurable signal power found in the scan region")
    return float(np.sum(frequencies[signal_region] * weights) / total_weight)
