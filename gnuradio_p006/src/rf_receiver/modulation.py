"""Constellations and bit-to-symbol mappings used by the simulation."""

from __future__ import annotations

import numpy as np

SUPPORTED_MODULATIONS = ("BPSK", "QPSK", "8PSK", "16QAM")
_BITS_PER_SYMBOL = {"BPSK": 1, "QPSK": 2, "8PSK": 3, "16QAM": 4}


def bits_per_symbol(modulation: str) -> int:
    """Return the number of bits carried by one symbol."""
    _check_modulation(modulation)
    return _BITS_PER_SYMBOL[modulation]


def _check_modulation(modulation: str) -> None:
    if modulation not in SUPPORTED_MODULATIONS:
        raise ValueError(
            f"Unsupported modulation {modulation!r}; choose one of {SUPPORTED_MODULATIONS}."
        )


def _gray_to_binary(gray_value: int) -> int:
    binary_value = gray_value
    shift = gray_value >> 1
    while shift:
        binary_value ^= shift
        shift >>= 1
    return binary_value


def constellation(modulation: str) -> tuple[np.ndarray, np.ndarray]:
    """Return the ideal complex points and their corresponding bit labels.

    Labels are returned in the same order as the points. 16-QAM uses Gray-coded
    levels on each axis and is normalized to unit average symbol power.
    """
    _check_modulation(modulation)
    width = bits_per_symbol(modulation)
    labels = np.arange(2**width, dtype=np.uint32)
    bit_labels = ((labels[:, None] >> np.arange(width - 1, -1, -1)) & 1).astype(np.uint8)

    if modulation == "BPSK":
        points = np.where(labels == 0, 1.0, -1.0).astype(np.complex128)
    elif modulation == "QPSK":
        phase_by_label = {
            0b00: np.pi / 4,
            0b01: 3 * np.pi / 4,
            0b11: 5 * np.pi / 4,
            0b10: 7 * np.pi / 4,
        }
        points = np.array([np.exp(1j * phase_by_label[int(label)]) for label in labels])
    elif modulation == "8PSK":
        points = np.array(
            [np.exp(2j * np.pi * _gray_to_binary(int(label)) / 8) for label in labels]
        )
    else:
        gray_level = {0b00: -3.0, 0b01: -1.0, 0b11: 1.0, 0b10: 3.0}
        points = np.array(
            [
                complex(
                    gray_level[(int(label) >> 2) & 0b11],
                    gray_level[int(label) & 0b11],
                )
                / np.sqrt(10.0)
                for label in labels
            ]
        )

    return points.astype(np.complex128), bit_labels


def map_bits(bits: np.ndarray, modulation: str) -> np.ndarray:
    """Group bits and map each group to a constellation point."""
    points, _ = constellation(modulation)
    width = bits_per_symbol(modulation)
    bit_array = np.asarray(bits, dtype=np.uint8).reshape(-1)
    if bit_array.size == 0 or np.any(bit_array > 1):
        raise ValueError("bits must be a non-empty array containing only 0 and 1")
    if bit_array.size % width:
        raise ValueError(f"bit count must be a multiple of {width} for {modulation}")

    groups = bit_array.reshape(-1, width)
    labels = groups @ (1 << np.arange(width - 1, -1, -1, dtype=np.uint32))
    return points[labels.astype(np.int64)]


def demap_symbols(symbols: np.ndarray, modulation: str) -> np.ndarray:
    """Hard-decision demodulation by nearest ideal constellation point."""
    points, bit_labels = constellation(modulation)
    received = np.asarray(symbols, dtype=np.complex128).reshape(-1)
    if received.size == 0:
        raise ValueError("symbols must not be empty")
    nearest = np.abs(received[:, None] - points[None, :]).argmin(axis=1)
    return bit_labels[nearest].reshape(-1)


def classify_modulation(symbols: np.ndarray) -> tuple[str, dict[str, float]]:
    """Choose the modulation with the best penalized constellation fit.

    The small complexity penalty resolves the exact QPSK-as-a-subset-of-8PSK
    ambiguity in favor of the simpler model when both fit equally well.
    This is a teaching classifier, not a universal blind modulation recognizer.
    """
    received = np.asarray(symbols, dtype=np.complex128).reshape(-1)
    if received.size < 8:
        raise ValueError("at least 8 payload symbols are required for classification")

    power = float(np.mean(np.abs(received) ** 2))
    if power <= np.finfo(float).eps:
        raise ValueError("cannot classify a zero-power signal")

    scores: dict[str, float] = {}
    for modulation in SUPPORTED_MODULATIONS:
        points, _ = constellation(modulation)
        distances = np.abs(received[:, None] - points[None, :])
        mse = float(np.mean(np.min(distances**2, axis=1)) / power)
        complexity_penalty = 0.003 * np.log2(points.size)
        scores[modulation] = mse + complexity_penalty

    selected = min(scores, key=scores.get)
    return selected, scores
