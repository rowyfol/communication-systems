"""Evaluation metrics for the known synthetic ground-truth frame."""

from __future__ import annotations

import numpy as np

from .models import ReceiverOutput, SimulationConfig, TransmittedFrame


def evaluate(
    receiver_output: ReceiverOutput,
    frame: TransmittedFrame,
    config: SimulationConfig,
) -> dict[str, float | str]:
    """Calculate bit, symbol, modulation, and carrier-estimation metrics."""
    expected_bits = frame.bits.astype(np.uint8)
    actual_bits = receiver_output.detected_bits[: expected_bits.size].astype(np.uint8)
    if actual_bits.size != expected_bits.size:
        raise ValueError("receiver output bit count does not match the transmitted payload")

    bit_errors = actual_bits != expected_bits
    true_positive = int(np.count_nonzero((actual_bits == 1) & (expected_bits == 1)))
    false_positive = int(np.count_nonzero((actual_bits == 1) & (expected_bits == 0)))
    false_negative = int(np.count_nonzero((actual_bits == 0) & (expected_bits == 1)))
    precision = true_positive / max(true_positive + false_positive, 1)
    recall = true_positive / max(true_positive + false_negative, 1)
    bit_f1 = 2.0 * precision * recall / max(precision + recall, np.finfo(float).eps)

    reference_symbols = frame.payload_symbols
    estimated_symbols = receiver_output.corrected_payload_symbols[: reference_symbols.size]
    symbol_error_power = float(np.mean(np.abs(estimated_symbols - reference_symbols) ** 2))
    reference_power = float(np.mean(np.abs(reference_symbols) ** 2))
    nmse = symbol_error_power / max(reference_power, np.finfo(float).eps)
    symbol_rmse = float(np.sqrt(symbol_error_power))
    residual_power = max(symbol_error_power, np.finfo(float).tiny)
    estimated_snr_db = float(10.0 * np.log10(reference_power / residual_power))

    return {
        "true_modulation": config.modulation,
        "estimated_modulation": receiver_output.estimated_modulation,
        "modulation_correct": float(receiver_output.estimated_modulation == config.modulation),
        "bit_accuracy": float(np.mean(actual_bits == expected_bits)),
        "bit_f1": float(bit_f1),
        "bit_error_rate": float(np.mean(bit_errors)),
        "nmse": float(nmse),
        "symbol_rmse": symbol_rmse,
        "true_carrier_offset_hz": float(config.carrier_offset_hz),
        "estimated_carrier_offset_hz": float(receiver_output.estimated_carrier_offset_hz),
        "carrier_offset_abs_error_hz": float(
            abs(receiver_output.estimated_carrier_offset_hz - config.carrier_offset_hz)
        ),
        "estimated_snr_db": estimated_snr_db,
    }
