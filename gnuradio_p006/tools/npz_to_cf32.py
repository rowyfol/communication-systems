"""Export an IQ file to GNU Radio's interleaved complex-float file format."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from rf_receiver.iqio import load_iq  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="NPZ, NPY, or I/Q CSV capture")
    parser.add_argument("--output", type=Path, help="output .cf32 path")
    parser.add_argument(
        "--sample-rate-hz",
        type=float,
        help="required for NPY/CSV when the rate is not embedded in an NPZ",
    )
    args = parser.parse_args()

    record = load_iq(args.input, sample_rate_hz=args.sample_rate_hz)
    destination = args.output or args.input.with_suffix(".cf32")
    destination.parent.mkdir(parents=True, exist_ok=True)
    samples = np.asarray(record.samples, dtype=np.complex64)
    samples.tofile(destination)

    metadata = {
        "source_file": str(args.input),
        "output_file": str(destination),
        "format": "GNU Radio complex float32 (interleaved float32 I/Q)",
        "sample_rate_hz": record.sample_rate_hz,
        "sample_count": int(samples.size),
        "samples_per_symbol": None,
    }
    destination.with_suffix(destination.suffix + ".json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Wrote {samples.size} complex samples to {destination}")
    print(f"Sample rate: {record.sample_rate_hz:g} Hz")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
