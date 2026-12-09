"""Run reproducible receiver trials and write CSV/JSON/constellation outputs."""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

import numpy as np

from .channel import pass_through_channel
from .metrics import evaluate
from .models import SimulationConfig
from .modulation import SUPPORTED_MODULATIONS, bits_per_symbol
from .receiver import receive
from .spectrum import coarse_frequency_estimate, power_spectrum
from .transmitter import create_frame


def run_trial(
    config: SimulationConfig,
) -> tuple[dict[str, float | str], np.ndarray, np.ndarray]:
    frame = create_frame(config)
    channel = pass_through_channel(frame.frame_symbols, config)
    receiver_output = receive(channel.received_samples, frame, config)
    result = evaluate(receiver_output, frame, config)
    result["spectral_estimate_hz"] = coarse_frequency_estimate(
        channel.received_samples,
        config.sample_rate_hz,
        config.symbol_rate_hz / 2,
        config.symbol_rate_hz,
    )
    result["spectral_scan_abs_error_hz"] = abs(
        float(result["spectral_estimate_hz"]) - config.carrier_offset_hz
    )
    return result, receiver_output.corrected_payload_symbols, channel.received_samples


def _write_spectrum_plot(
    path: Path,
    received_samples: np.ndarray,
    sample_rate_hz: float,
    estimated_cfo_hz: float,
) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    frequencies, power_db = power_spectrum(received_samples, sample_rate_hz)
    figure, axis = plt.subplots(figsize=(9, 4), constrained_layout=True)
    axis.plot(frequencies / 1_000.0, power_db, linewidth=0.8)
    axis.axvline(
        estimated_cfo_hz / 1_000.0,
        color="tab:red",
        linestyle="--",
        label="coarse spectral estimate",
    )
    axis.set_xlabel("Frequency (kHz, complex baseband)")
    axis.set_ylabel("Relative power (dB)")
    axis.set_title("Received IQ spectrum")
    axis.grid(True, alpha=0.25)
    axis.legend()
    figure.savefig(path, dpi=160)
    plt.close(figure)


def _write_constellation_plot(
    path: Path,
    constellations: dict[str, np.ndarray],
    snr_db: float,
) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axes = plt.subplots(2, 2, figsize=(9, 8), constrained_layout=True)
    for axis, modulation in zip(axes.flat, SUPPORTED_MODULATIONS):
        symbols = constellations[modulation]
        axis.scatter(symbols.real, symbols.imag, s=9, alpha=0.45, label="received symbols")
        axis.axhline(0.0, color="0.6", linewidth=0.7)
        axis.axvline(0.0, color="0.6", linewidth=0.7)
        axis.set_title(modulation)
        axis.set_xlabel("In-phase (I)")
        axis.set_ylabel("Quadrature (Q)")
        axis.grid(True, alpha=0.25)
        axis.set_aspect("equal", adjustable="datalim")
    figure.suptitle(f"Carrier-corrected received constellations at {snr_db:g} dB SNR")
    figure.savefig(path, dpi=160)
    plt.close(figure)


def run_experiment(
    snr_values: list[float],
    trials: int,
    seed: int,
    output_directory: Path,
    payload_bit_count: int = 4_096,
) -> tuple[list[dict[str, float | str]], list[dict[str, float | str]]]:
    if trials < 1:
        raise ValueError("trials must be at least 1")
    output_directory.mkdir(parents=True, exist_ok=True)

    records: list[dict[str, float | str]] = []
    representative_symbols: dict[str, np.ndarray] = {}
    representative_iq: np.ndarray | None = None
    representative_snr = max(snr_values)
    for snr_index, snr_db in enumerate(snr_values):
        for modulation_index, modulation in enumerate(SUPPORTED_MODULATIONS):
            for trial_index in range(trials):
                trial_seed = seed + snr_index * 10_000 + modulation_index * 1_000 + trial_index
                symbol_rate_hz = 1_000_000.0 / 8
                config = SimulationConfig(
                    modulation=modulation,
                    snr_db=snr_db,
                    carrier_offset_hz=0.017 * symbol_rate_hz,
                    payload_bit_count=(
                        payload_bit_count
                        - payload_bit_count % bits_per_symbol(modulation)
                    ),
                    seed=trial_seed,
                )
                result, corrected_symbols, received_samples = run_trial(config)
                result["snr_db"] = float(snr_db)
                result["trial"] = float(trial_index + 1)
                records.append(result)
                if snr_db == representative_snr and trial_index == 0:
                    representative_symbols[modulation] = corrected_symbols
                    if modulation == "QPSK":
                        representative_iq = received_samples

    grouped: dict[tuple[float, str], list[dict[str, float | str]]] = defaultdict(list)
    for record in records:
        grouped[(float(record["snr_db"]), str(record["true_modulation"]))].append(record)

    summary: list[dict[str, float | str]] = []
    for (snr_db, modulation), group in sorted(grouped.items()):
        summary.append(
            {
                "snr_db": snr_db,
                "modulation": modulation,
                "trials": float(len(group)),
                "modulation_accuracy": mean(float(row["modulation_correct"]) for row in group),
                "bit_accuracy_mean": mean(float(row["bit_accuracy"]) for row in group),
                "bit_f1_mean": mean(float(row["bit_f1"]) for row in group),
                "nmse_mean": mean(float(row["nmse"]) for row in group),
                "symbol_rmse_mean": mean(float(row["symbol_rmse"]) for row in group),
                "carrier_offset_rmse_hz": float(
                    np.sqrt(
                        mean(
                            (float(row["estimated_carrier_offset_hz"])
                             - float(row["true_carrier_offset_hz"])) ** 2
                            for row in group
                        )
                    )
                ),
                "spectral_scan_rmse_hz": float(
                    np.sqrt(
                        mean(float(row["spectral_scan_abs_error_hz"]) ** 2 for row in group)
                    )
                ),
            }
        )

    _write_csv(output_directory / "trial_metrics.csv", records)
    _write_csv(output_directory / "summary.csv", summary)
    with (output_directory / "metrics.json").open("w", encoding="utf-8") as file:
        json.dump({"trials": records, "summary": summary}, file, indent=2)
    if representative_symbols:
        _write_constellation_plot(
            output_directory / "constellations.png", representative_symbols, representative_snr
        )
    if representative_iq is not None:
        _write_spectrum_plot(
            output_directory / "spectrum.png",
            representative_iq,
            1_000_000.0,
            coarse_frequency_estimate(
                representative_iq, 1_000_000.0, 1_000_000.0 / 16, 1_000_000.0 / 8
            ),
        )
    return records, summary


def _write_csv(path: Path, rows: list[dict[str, float | str]]) -> None:
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--snr-db",
        type=float,
        nargs="+",
        default=[0.0, 10.0, 20.0],
        help="one or more SNR points to test (default: 0 10 20)",
    )
    parser.add_argument("--trials", type=int, default=3, help="trials per modulation/SNR point")
    parser.add_argument("--seed", type=int, default=7, help="base random seed")
    parser.add_argument("--bits", type=int, default=4_096, help="payload bit count per trial")
    parser.add_argument("--output", type=Path, default=Path("results"), help="output directory")
    args = parser.parse_args()

    _, summary = run_experiment(args.snr_db, args.trials, args.seed, args.output, args.bits)
    print(f"Wrote {len(summary)} summary rows and trial metrics to {args.output.resolve()}")
    print("SNR | modulation | mod acc. | bit acc. | bit F1 | NMSE | CFO RMSE | FFT scan RMSE (Hz)")
    for row in summary:
        print(
            f"{float(row['snr_db']):>4.0f} | {row['modulation']!s:>9} | "
            f"{float(row['modulation_accuracy']):>7.3f} | "
            f"{float(row['bit_accuracy_mean']):>8.4f} | "
            f"{float(row['bit_f1_mean']):>6.4f} | "
            f"{float(row['nmse_mean']):>8.5f} | "
            f"{float(row['carrier_offset_rmse_hz']):>9.3f} | "
            f"{float(row['spectral_scan_rmse_hz']):>17.3f}"
        )


if __name__ == "__main__":
    main()
