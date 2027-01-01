"""Known-preamble carrier synchronizer and modulation/demodulation receiver."""

from __future__ import annotations

import numpy as np

from ..modulation import classify_modulation, constellation, demap_symbols
from .models import ReceiverOutput, SimulationConfig, TransmittedFrame


def integrate_symbol_samples(samples: np.ndarray, samples_per_symbol: int) -> np.ndarray:
    """Matched-filter equivalent for rectangular pulses: average each symbol block."""
    received = np.asarray(samples, dtype=np.complex128).reshape(-1)
    usable_count = received.size - received.size % samples_per_symbol
    if usable_count == 0:
        raise ValueError("not enough samples for one complete symbol")
    blocks = received[:usable_count].reshape(-1, samples_per_symbol)
    return np.mean(blocks, axis=1)


def estimate_carrier_offset(
    received_preamble: np.ndarray,
    known_preamble: np.ndarray,
    symbol_rate_hz: float,
) -> tuple[float, float, float]:
    """Estimate carrier offset and phase from the known training symbols.

    A straight line is fitted to the unwrapped phase of received/known pilot
    symbols. Its slope is the carrier phase change per symbol.
    """
    received = np.asarray(received_preamble, dtype=np.complex128).reshape(-1)
    known = np.asarray(known_preamble, dtype=np.complex128).reshape(-1)
    if received.size != known.size or received.size < 3:
        raise ValueError("received and known preambles must have equal length of at least 3")
    if np.any(np.abs(known) < np.finfo(float).eps):
        raise ValueError("known preamble symbols must be non-zero")

    phase_error = np.unwrap(np.angle(received / known))
    symbol_index = np.arange(phase_error.size, dtype=np.float64)
    slope, intercept = np.polyfit(symbol_index, phase_error, deg=1)
    offset_hz = float(slope * symbol_rate_hz / (2.0 * np.pi))
    return offset_hz, float(intercept), float(slope)


def receive(
    received_samples: np.ndarray,
    frame: TransmittedFrame,
    config: SimulationConfig,
) -> ReceiverOutput:
    """Synchronize, classify, and demodulate a simulated frame.

    Packet start, symbol timing, and the modulation-independent frame format
    are known by construction. Carrier frequency and phase are estimated from
    the training preamble; the payload modulation is selected from constellation
    fits and then hard-decision demodulated.
    """
    symbol_samples = integrate_symbol_samples(received_samples, config.samples_per_symbol)
    preamble_count = frame.preamble_symbols
    received_preamble = symbol_samples[:preamble_count]
    known_preamble = frame.frame_symbols[:preamble_count]
    offset_hz, phase_rad, phase_slope = estimate_carrier_offset(
        received_preamble, known_preamble, config.symbol_rate_hz
    )

    symbol_index = np.arange(symbol_samples.size, dtype=np.float64)
    corrected = symbol_samples * np.exp(-1j * (phase_rad + phase_slope * symbol_index))
    payload = corrected[preamble_count:]
    estimated_modulation, scores = classify_modulation(payload)
    detected_bits = demap_symbols(payload, estimated_modulation)

    return ReceiverOutput(
        estimated_modulation=estimated_modulation,
        estimated_carrier_offset_hz=offset_hz,
        estimated_phase_rad=phase_rad,
        corrected_payload_symbols=payload,
        detected_bits=detected_bits,
        classification_scores=scores,
    )
