"""Three modulation classifiers: constellation fit, moment-GLRT, and linear SVM."""

from __future__ import annotations

from functools import lru_cache

import numpy as np

from .modulation import SUPPORTED_MODULATIONS, constellation


_FEATURE_COUNT = 6


def modulation_features(symbols: np.ndarray) -> np.ndarray:
    """Return phase/scale-robust moments used by GLRT and SVM classifiers."""
    values = np.asarray(symbols, dtype=np.complex128).reshape(-1)
    if values.size < 32:
        raise ValueError("at least 32 symbol samples are required for feature classification")
    power = float(np.mean(np.abs(values) ** 2))
    if power <= np.finfo(float).eps:
        raise ValueError("cannot classify a zero-power symbol sequence")
    normalized = values / np.sqrt(power)
    magnitude = np.abs(normalized)
    phase_only = normalized / np.maximum(magnitude, 1e-8)
    radial_fourth = float(np.mean(magnitude**4))
    radial_sixth = float(np.mean(magnitude**6))
    phase_moments = [
        abs(np.mean(phase_only**2)),
        abs(np.mean(phase_only**4)),
        abs(np.mean(phase_only**8)),
        abs(np.mean(phase_only**16)),
    ]
    return np.asarray([radial_fourth, radial_sixth, *phase_moments], dtype=np.float64)


def _noisy_feature_examples(
    seed: int, examples_per_class: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    features: list[np.ndarray] = []
    labels: list[int] = []
    conditions: list[int] = []
    snr_values = (-12.0, -6.0, 0.0, 6.0, 12.0, 18.0, 24.0, 30.0, 36.0)
    symbol_count = 512
    for class_index, modulation in enumerate(SUPPORTED_MODULATIONS):
        points, _ = constellation(modulation)
        for example_index in range(examples_per_class):
            condition = example_index % len(snr_values)
            symbols = rng.choice(points, size=symbol_count)
            snr_db = snr_values[condition]
            awgn_power = 10.0 ** (-snr_db / 10.0)
            if snr_db >= 12.0:
                interference_power = float(rng.choice((0.0, 10.0 ** (-18.0 / 10.0), 10.0 ** (-15.0 / 10.0))))
            else:
                interference_power = float(rng.choice((0.0, 10.0 ** (-18.0 / 10.0), 10.0 ** (-12.0 / 10.0))))
            noise_power = awgn_power + interference_power
            noise = np.sqrt(noise_power / 2.0) * (
                rng.standard_normal(symbol_count) + 1j * rng.standard_normal(symbol_count)
            )
            phase = rng.uniform(-np.pi, np.pi)
            samples = symbols * np.exp(1j * phase) + noise
            features.append(modulation_features(samples))
            labels.append(class_index)
            conditions.append(condition)
    return (
        np.asarray(features),
        np.asarray(labels, dtype=np.int64),
        np.asarray(conditions, dtype=np.int64),
    )


@lru_cache(maxsize=1)
def _glrt_parameters() -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(823)
    means = np.zeros((len(SUPPORTED_MODULATIONS), 1, _FEATURE_COUNT), dtype=np.float64)
    variances = np.zeros_like(means)
    variance_floor = np.asarray([0.025, 0.08, 0.03, 0.03, 0.03, 0.04])
    snr_values = (0.0, 6.0, 12.0, 18.0, 24.0, 30.0)
    for class_index, modulation in enumerate(SUPPORTED_MODULATIONS):
        points, _ = constellation(modulation)
        means[class_index, 0] = modulation_features(np.tile(points, 128))
        residuals: list[np.ndarray] = []
        for example_index in range(72):
            symbol_count = 1_024
            symbols = rng.choice(points, size=symbol_count)
            snr_db = snr_values[example_index % len(snr_values)]
            interference_power = float(rng.choice((0.0, 10.0 ** (-18.0 / 10.0), 10.0 ** (-15.0 / 10.0))))
            noise_power = 10.0 ** (-snr_db / 10.0) + interference_power
            noise = np.sqrt(noise_power / 2.0) * (
                rng.standard_normal(symbol_count) + 1j * rng.standard_normal(symbol_count)
            )
            phase = rng.uniform(-np.pi, np.pi)
            observed = symbols * np.exp(1j * phase) + noise
            residuals.append(modulation_features(observed) - means[class_index, 0])
        variances[class_index, 0] = np.maximum(np.mean(np.square(residuals), axis=0), variance_floor)
    return means, variances


@lru_cache(maxsize=1)
def _svm_parameters() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    features, labels, _ = _noisy_feature_examples(seed=1409, examples_per_class=108)
    mean = features.mean(axis=0)
    scale = features.std(axis=0)
    scale[scale < 1e-6] = 1.0
    standardized = (features - mean) / scale
    weights = np.zeros((len(SUPPORTED_MODULATIONS), _FEATURE_COUNT), dtype=np.float64)
    biases = np.zeros(len(SUPPORTED_MODULATIONS), dtype=np.float64)
    rng = np.random.default_rng(511)
    regularization = 0.015
    learning_rate = 0.025
    for class_index in range(len(SUPPORTED_MODULATIONS)):
        weight = np.zeros(_FEATURE_COUNT, dtype=np.float64)
        bias = 0.0
        binary_labels = np.where(labels == class_index, 1.0, -1.0)
        for _ in range(70):
            for row_index in rng.permutation(standardized.shape[0]):
                vector = standardized[row_index]
                target = binary_labels[row_index]
                weight *= 1.0 - learning_rate * regularization
                if target * (float(weight @ vector) + bias) < 1.0:
                    weight += learning_rate * target * vector
                    bias += learning_rate * target
        weights[class_index] = weight
        biases[class_index] = bias
    return mean, scale, weights, biases


def _constellation_fit(symbols: np.ndarray) -> tuple[str, dict[str, float]]:
    values = np.asarray(symbols, dtype=np.complex128).reshape(-1)
    power = float(np.mean(np.abs(values) ** 2))
    if power <= np.finfo(float).eps:
        raise ValueError("cannot classify a zero-power signal")
    normalized = values / np.sqrt(power)
    scores: dict[str, float] = {}
    phase_periods = {"BPSK": np.pi, "QPSK": np.pi / 2.0, "8PSK": np.pi / 4.0, "16QAM": np.pi / 2.0}
    for modulation in SUPPORTED_MODULATIONS:
        points, _ = constellation(modulation)
        period = phase_periods[modulation]
        best_phase = 0.0
        best_error = float("inf")
        step = period / 32.0
        candidate_phases = np.linspace(0.0, period, 32, endpoint=False)
        for phase in candidate_phases:
            rotated = normalized * np.exp(-1j * phase)
            distances = np.abs(rotated[:, None] - points[None, :]) ** 2
            error = float(np.mean(np.min(distances, axis=1)))
            if error < best_error:
                best_error, best_phase = error, float(phase)
        for _ in range(4):
            step /= 2.0
            for shift in (-2, -1, 0, 1, 2):
                phase = (best_phase + shift * step) % period
                rotated = normalized * np.exp(-1j * phase)
                distances = np.abs(rotated[:, None] - points[None, :]) ** 2
                error = float(np.mean(np.min(distances, axis=1)))
                if error < best_error:
                    best_error, best_phase = error, phase
        complexity_penalty = 0.01 * np.log2(points.size)
        scores[modulation] = best_error + complexity_penalty
    return min(scores, key=scores.get), scores


def classify_modulation(
    symbols: np.ndarray,
    method: str = "constellation",
) -> tuple[str, dict[str, float]]:
    """Classify one separated symbol stream with one of three named methods.

    ``constellation`` minimizes phase-invariant nearest-point error.
    ``glrt`` compares normalized moments with synthetic class-conditional
    Gaussian feature models. ``svm`` uses a one-vs-rest linear hinge-loss model
    trained on a deterministic, separate synthetic calibration set.
    """
    values = np.asarray(symbols, dtype=np.complex128).reshape(-1)
    if values.size < 32:
        raise ValueError("at least 32 symbols are required for classification")
    if method == "constellation":
        return _constellation_fit(values)

    features = modulation_features(values)
    if method == "glrt":
        means, variances = _glrt_parameters()
        standardized_error = (features[None, None, :] - means) ** 2 / variances
        likelihood = np.sum(standardized_error + np.log(variances), axis=2)
        scores_array = np.min(likelihood, axis=1)
        scores = {name: float(scores_array[index]) for index, name in enumerate(SUPPORTED_MODULATIONS)}
        return min(scores, key=scores.get), scores
    if method == "svm":
        mean, scale, weights, biases = _svm_parameters()
        standardized = (features - mean) / scale
        margins = weights @ standardized + biases
        scores = {name: float(margins[index]) for index, name in enumerate(SUPPORTED_MODULATIONS)}
        return max(scores, key=scores.get), scores
    raise ValueError("method must be 'constellation', 'glrt', or 'svm'")


def best_phase_rotation(symbols: np.ndarray, modulation: str) -> tuple[np.ndarray, float]:
    """Rotate symbols onto a candidate constellation and return its residual phase."""
    values = np.asarray(symbols, dtype=np.complex128).reshape(-1)
    points, _ = constellation(modulation)
    power = float(np.mean(np.abs(values) ** 2))
    if power <= np.finfo(float).eps:
        raise ValueError("cannot phase-align a zero-power signal")
    normalized = values / np.sqrt(power)
    best_phase = 0.0
    best_error = float("inf")
    phase_periods = {"BPSK": np.pi, "QPSK": np.pi / 2.0, "8PSK": np.pi / 4.0, "16QAM": np.pi / 2.0}
    period = phase_periods[modulation]
    step = period / 64.0
    for phase in np.linspace(0.0, period, 64, endpoint=False):
        rotated = normalized * np.exp(-1j * phase)
        distances = np.abs(rotated[:, None] - points[None, :]) ** 2
        error = float(np.mean(np.min(distances, axis=1)))
        if error < best_error:
            best_error = error
            best_phase = float(phase)
    for _ in range(5):
        step /= 2.0
        for shift in (-2, -1, 0, 1, 2):
            phase = (best_phase + shift * step) % period
            rotated = normalized * np.exp(-1j * phase)
            distances = np.abs(rotated[:, None] - points[None, :]) ** 2
            error = float(np.mean(np.min(distances, axis=1)))
            if error < best_error:
                best_error = error
                best_phase = float(phase)
    return values * np.exp(-1j * best_phase) / np.sqrt(power), best_phase
