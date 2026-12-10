"""Evaluation metrics for the known synthetic ground-truth frame."""

from __future__ import annotations

from itertools import permutations
from math import sqrt

import numpy as np

from .blind_receiver import AnalysisResult
from .modulation import map_bits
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


def match_sources(
    estimates: list[object], truth_sources: list[dict[str, object]]
) -> list[tuple[object, dict[str, object]]]:
    """Match detected and true sources by minimum carrier-frequency error."""
    if not estimates or not truth_sources:
        return []
    estimate_order = sorted(estimates, key=lambda item: float(item.carrier_offset_hz))
    truth_order = sorted(truth_sources, key=lambda item: float(item["carrier_offset_hz"]))
    pair_count = min(len(estimate_order), len(truth_order))
    best_pairs: list[tuple[object, dict[str, object]]] = []
    best_cost = float("inf")
    if len(estimate_order) <= len(truth_order):
        for selected_truth in permutations(truth_order, pair_count):
            pairs = list(zip(estimate_order, selected_truth))
            cost = sum(abs(float(est.carrier_offset_hz) - float(ref["carrier_offset_hz"])) for est, ref in pairs)
            if cost < best_cost:
                best_cost, best_pairs = cost, pairs
    else:
        for selected_estimates in permutations(estimate_order, pair_count):
            pairs = list(zip(selected_estimates, truth_order))
            cost = sum(abs(float(est.carrier_offset_hz) - float(ref["carrier_offset_hz"])) for est, ref in pairs)
            if cost < best_cost:
                best_cost, best_pairs = cost, pairs
    return best_pairs


def _f1_for_labels(true_labels: list[str], predicted_labels: list[str], classes: tuple[str, ...]) -> float:
    active_classes = tuple(label for label in classes if label in true_labels or label in predicted_labels)
    scores: list[float] = []
    for label in active_classes:
        tp = sum(t == label and p == label for t, p in zip(true_labels, predicted_labels))
        fp = sum(t != label and p == label for t, p in zip(true_labels, predicted_labels))
        fn = sum(t == label and p != label for t, p in zip(true_labels, predicted_labels))
        denominator = 2 * tp + fp + fn
        scores.append(2.0 * tp / denominator if denominator else 0.0)
    return float(np.mean(scores)) if scores else 0.0


def evaluate_blind_trial(
    result: AnalysisResult,
    truth: dict[str, object],
    processing_time_s: float,
) -> dict[str, float | str]:
    """Score a blind receiver result using labels kept outside its input path."""
    truth_sources = list(truth["sources"])
    pairs = match_sources(result.sources, truth_sources)
    carrier_errors: list[float] = []
    bandwidth_errors: list[float] = []
    nmse_values: list[float] = []
    true_modulations: list[str] = []
    predicted_modulations: list[str] = []

    for estimate, reference in pairs:
        carrier_errors.append(float(estimate.carrier_offset_hz) - float(reference["carrier_offset_hz"]))
        bandwidth_errors.append(float(estimate.bandwidth_3db_hz) - float(reference["bandwidth_hz"]))
        true_modulation = str(reference["modulation"])
        predicted_modulation = str(estimate.modulation)
        true_modulations.append(true_modulation)
        predicted_modulations.append(predicted_modulation)
        true_bits = np.asarray(reference["bits"], dtype=np.uint8)
        true_symbols = map_bits(true_bits, true_modulation)[8:]
        decoded_symbols = np.asarray(estimate.corrected_symbols, dtype=np.complex128)
        symbol_count = min(true_symbols.size, decoded_symbols.size)
        if symbol_count:
            reference_segment = true_symbols[:symbol_count]
            decoded_segment = decoded_symbols[:symbol_count]
            symmetry_order = {"BPSK": 2, "QPSK": 4, "8PSK": 8, "16QAM": 4}[true_modulation]
            error_power = min(
                float(np.mean(np.abs(decoded_segment - reference_segment * np.exp(2j * np.pi * rotation / symmetry_order)) ** 2))
                for rotation in range(symmetry_order)
            )
            reference_power = float(np.mean(np.abs(reference_segment) ** 2))
            nmse_values.append(error_power / max(reference_power, np.finfo(float).eps))

    classes = ("BPSK", "QPSK", "8PSK", "16QAM")
    modulation_accuracy = (
        float(np.mean([truth_label == pred_label for truth_label, pred_label in zip(true_modulations, predicted_modulations)]))
        if true_modulations else 0.0
    )
    return {
        "source_count_true": float(len(truth_sources)),
        "source_count_estimated": float(result.source_count),
        "source_count_abs_error": float(abs(len(truth_sources) - result.source_count)),
        "source_count_exact": float(len(truth_sources) == result.source_count),
        "matched_sources": float(len(pairs)),
        "modulation_accuracy": modulation_accuracy,
        "modulation_macro_f1": _f1_for_labels(true_modulations, predicted_modulations, classes),

        "carrier_rmse_hz": float(np.sqrt(np.mean(np.square(carrier_errors)))) if carrier_errors else float("nan"),
        "bandwidth_rmse_hz": float(np.sqrt(np.mean(np.square(bandwidth_errors)))) if bandwidth_errors else float("nan"),
        "nmse": float(np.mean(nmse_values)) if nmse_values else float("nan"),
        "processing_time_s": float(processing_time_s),
    }


def wilson_interval(successes: int, trials: int, z_score: float = 1.96) -> tuple[float, float]:
    """Wilson binomial interval, stable even when a rate is near zero or one."""
    if trials < 1:
        return float("nan"), float("nan")
    proportion = successes / trials
    denominator = 1.0 + z_score**2 / trials
    center = (proportion + z_score**2 / (2.0 * trials)) / denominator
    radius = z_score * sqrt(proportion * (1.0 - proportion) / trials + z_score**2 / (4.0 * trials**2)) / denominator
    return max(0.0, center - radius), min(1.0, center + radius)
