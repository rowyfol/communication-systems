"""Evaluation metrics for blind multi-source P006 experiments."""

from __future__ import annotations

from itertools import permutations
from math import sqrt

import numpy as np

from .blind_receiver import AnalysisResult
from .modulation import map_bits


def evaluate(receiver_output, frame, config) -> dict[str, float | str]:
    """Compatibility entry point for the archived known-preamble baseline."""
    from .old.metrics import evaluate as evaluate_known_preamble

    return evaluate_known_preamble(receiver_output, frame, config)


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
