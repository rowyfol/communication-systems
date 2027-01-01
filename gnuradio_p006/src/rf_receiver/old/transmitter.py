"""Synthetic frame generation and a simple rectangular-pulse transmitter."""

from __future__ import annotations

import numpy as np

from ..modulation import bits_per_symbol, map_bits
from .models import SimulationConfig, TransmittedFrame


def create_frame(config: SimulationConfig) -> TransmittedFrame:
    """Make a known-zero-symbol preamble followed by seeded random payload bits."""
    rng = np.random.default_rng(config.seed)
    bits = rng.integers(0, 2, size=config.payload_bit_count, dtype=np.uint8)
    payload_symbols = map_bits(bits, config.modulation)
    width = bits_per_symbol(config.modulation)
    preamble_bits = np.zeros(config.preamble_symbols * width, dtype=np.uint8)
    preamble = map_bits(preamble_bits, config.modulation)
    frame_symbols = np.concatenate((preamble, payload_symbols))
    return TransmittedFrame(
        bits=bits,
        payload_symbols=payload_symbols,
        frame_symbols=frame_symbols,
        preamble_symbols=config.preamble_symbols,
    )


def rectangular_pulse_shape(symbols: np.ndarray, samples_per_symbol: int) -> np.ndarray:
    """Repeat each symbol for one symbol period (a rectangular pulse)."""
    return np.repeat(np.asarray(symbols, dtype=np.complex128), samples_per_symbol)
