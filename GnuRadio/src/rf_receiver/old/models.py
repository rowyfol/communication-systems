"""Small data structures shared by the transmitter and receiver."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..modulation import SUPPORTED_MODULATIONS, bits_per_symbol


@dataclass(frozen=True)
class SimulationConfig:
    modulation: str = "QPSK"
    snr_db: float = 15.0
    sample_rate_hz: float = 1_000_000.0
    samples_per_symbol: int = 8
    carrier_offset_hz: float = 1_500.0
    phase_offset_rad: float = 0.7
    payload_bit_count: int = 4_096
    preamble_symbols: int = 256
    seed: int = 7

    def __post_init__(self) -> None:
        if self.modulation not in SUPPORTED_MODULATIONS:
            raise ValueError(f"modulation must be one of {SUPPORTED_MODULATIONS}")
        if self.sample_rate_hz <= 0 or self.samples_per_symbol < 2:
            raise ValueError("sample rate must be positive and samples_per_symbol at least 2")
        if self.payload_bit_count < 8 * bits_per_symbol(self.modulation):
            raise ValueError("payload_bit_count is too small for reliable classification")
        if self.payload_bit_count % bits_per_symbol(self.modulation):
            raise ValueError("payload_bit_count must be a multiple of bits per symbol")
        if self.preamble_symbols < 8:
            raise ValueError("preamble_symbols must be at least 8")
        if abs(self.carrier_offset_hz) >= self.symbol_rate_hz / 2:
            raise ValueError("carrier offset must be below half the symbol rate")

    @property
    def symbol_rate_hz(self) -> float:
        return self.sample_rate_hz / self.samples_per_symbol


@dataclass
class TransmittedFrame:
    bits: np.ndarray
    payload_symbols: np.ndarray
    frame_symbols: np.ndarray
    preamble_symbols: int


@dataclass
class ChannelOutput:
    received_samples: np.ndarray
    transmitted_samples: np.ndarray
    noise_power: float


@dataclass
class ReceiverOutput:
    estimated_modulation: str
    estimated_carrier_offset_hz: float
    estimated_phase_rad: float
    corrected_payload_symbols: np.ndarray
    detected_bits: np.ndarray
    classification_scores: dict[str, float]
