"""Complex-baseband channel: carrier offset, phase rotation, and AWGN."""

from __future__ import annotations

import numpy as np

from .models import ChannelOutput, SimulationConfig
from .transmitter import rectangular_pulse_shape


def pass_through_channel(symbols: np.ndarray, config: SimulationConfig) -> ChannelOutput:
    """Apply a frequency/phase offset and complex additive white Gaussian noise."""
    transmitted = rectangular_pulse_shape(symbols, config.samples_per_symbol)
    sample_index = np.arange(transmitted.size, dtype=np.float64)
    phase = (
        2.0 * np.pi * config.carrier_offset_hz * sample_index / config.sample_rate_hz
        + config.phase_offset_rad
    )
    clean_received = transmitted * np.exp(1j * phase)

    signal_power = float(np.mean(np.abs(clean_received) ** 2))
    noise_power = signal_power / (10.0 ** (config.snr_db / 10.0))
    rng = np.random.default_rng(config.seed + 1)
    noise = np.sqrt(noise_power / 2.0) * (
        rng.standard_normal(transmitted.size) + 1j * rng.standard_normal(transmitted.size)
    )
    return ChannelOutput(
        received_samples=clean_received + noise,
        transmitted_samples=transmitted,
        noise_power=noise_power,
    )
