"""File-based complex-IQ input and output helpers.

The blind receiver intentionally receives samples and the sample rate only.
Truth labels, when present in generated NPZ files, are read by the evaluator in
``synthetic.py`` and are never returned by :func:`load_iq`.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
import json
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class IQRecord:
    samples: np.ndarray
    sample_rate_hz: float
    source_path: Path


def load_iq(path: str | Path, sample_rate_hz: float | None = None) -> IQRecord:
    """Load complex samples from NPZ, NPY, or CSV without exposing truth labels.

    NPZ inputs must contain ``iq`` and may contain ``sample_rate_hz``. NPY and
    CSV inputs need ``sample_rate_hz`` supplied on the command line. CSV files
    use columns named ``i`` and ``q`` (case-insensitive).
    """
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(source)

    embedded_rate: float | None = None
    suffix = source.suffix.lower()
    if suffix == ".npz":
        with np.load(source, allow_pickle=False) as archive:
            if "iq" not in archive:
                raise ValueError("NPZ input must contain an 'iq' array")
            samples = np.asarray(archive["iq"], dtype=np.complex128).reshape(-1)
            if "sample_rate_hz" in archive:
                embedded_rate = float(np.asarray(archive["sample_rate_hz"]).reshape(()))
    elif suffix == ".npy":
        samples = np.asarray(np.load(source, allow_pickle=False), dtype=np.complex128).reshape(-1)
    elif suffix == ".csv":
        with source.open("r", newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file)
            if reader.fieldnames is None:
                raise ValueError("CSV input must have a header with I and Q columns")
            fields = {name.strip().lower(): name for name in reader.fieldnames}
            if "i" not in fields or "q" not in fields:
                raise ValueError("CSV input needs columns named 'i' and 'q'")
            pairs = [(float(row[fields["i"]]), float(row[fields["q"]])) for row in reader]
        samples = np.asarray([complex(real, imag) for real, imag in pairs], dtype=np.complex128)
    else:
        raise ValueError("supported IQ input formats are .npz, .npy, and .csv")

    resolved_rate = embedded_rate if sample_rate_hz is None else float(sample_rate_hz)
    if resolved_rate is None:
        raise ValueError("sample rate is missing; provide --sample-rate-hz")
    if not np.isfinite(resolved_rate) or resolved_rate <= 0:
        raise ValueError("sample rate must be a positive finite value")
    if samples.size < 256:
        raise ValueError("IQ input must contain at least 256 samples")
    if not np.all(np.isfinite(samples)):
        raise ValueError("IQ input contains NaN or infinite samples")
    return IQRecord(samples=samples, sample_rate_hz=resolved_rate, source_path=source)


def write_iq_npz(
    path: str | Path,
    samples: np.ndarray,
    sample_rate_hz: float,
    truth: dict[str, object] | None = None,
) -> None:
    """Write portable IQ samples; optional truth is reserved for evaluation."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    values: dict[str, object] = {
        "iq": np.asarray(samples, dtype=np.complex64),
        "sample_rate_hz": np.asarray(sample_rate_hz, dtype=np.float64),
    }
    if truth is not None:
        values["truth_json"] = np.asarray(json.dumps(truth, separators=(",", ":")))
    np.savez_compressed(destination, **values)


def read_truth(path: str | Path) -> dict[str, object] | None:
    """Read optional generator labels for scoring; never call this in a receiver."""
    with np.load(Path(path), allow_pickle=False) as archive:
        if "truth_json" not in archive:
            return None
        return json.loads(str(np.asarray(archive["truth_json"]).reshape(())))
